"""Australia: ASIC's company dataset and registers on data.gov.au (through the CKAN API, the only path its
robots.txt allows), and ABN Lookup's current and historical details (abr.business.gov.au, which allows it)."""

import datetime as dt
import html
import json
import re
import time
import urllib.parse
from .. import common, gleif


CKAN = "https://data.gov.au/data/api/3/action/datastore_search"
COMPANIES = "5c3914e6-413e-4a2c-b890-bf8efe3eabf2"  # ASIC Company Dataset - Current (weekly)
BANNED_ORGS = "ced03961-e6f7-4263-895a-0fd1d7996043"
AFS_LICENSEES = "d98a113d-6b50-40e6-b65f-2612efc877f4"
CREDIT_LICENSEES = "35953a01-a9a8-4609-8566-c9fa7de465d3"
ABN_VIEW = "https://abr.business.gov.au/ABN/View?abn={abn}"
ABN_HISTORY = "https://abr.business.gov.au/AbnHistory/View?id={abn}"
ASIC_CONNECT = ("https://connectonline.asic.gov.au/RegistrySearch/faces/landing/panelSearch.jspx?searchTab=search"
                "&searchText={acn}&searchType=OrgAndBusNm")
AU_PAUSE = 1.0  # data.gov.au's datastore is a shared service

# ASIC Datastream Messages Specification v2.80, code tables 0013 (organisation status) and 0002 (type)
STATUS = {"REGD": "registered", "EXAD": "under external administration and/or controller appointed",
          "SOFF": "strike-off action in progress", "DRGD": "deregistered", "CNCL": "cancelled",
          "DISS": "dissolved by special act of parliament", "NOAC": "not active", "NRGD": "not registered",
          "DIV3": "transferred registration via Div 3", "CONV": "converted"}
TYPES = {"APTY": "Australian proprietary company", "APUB": "Australian public company"}
MAJOR_STATUS = {"EXAD", "SOFF", "DRGD", "CNCL", "DISS", "NOAC", "NRGD"}


def ckan_url(resource, filters=None, q=None, limit=None):
    params = {"resource_id": resource}
    if filters:
        params["filters"] = json.dumps(filters, separators=(",", ":"))
    if q:
        params["q"] = q
    if limit:
        params["limit"] = str(limit)
    return CKAN + "?" + urllib.parse.urlencode(params)


def ckan_rows(get, url):
    data = json.loads(get(url))
    if not data.get("success"):
        raise common.FetchError(f"CKAN error: {data.get('error')}")
    return (data.get("result") or {}).get("records") or []


def _iso(d):
    """CKAN writes DD/MM/YYYY; ABN Lookup writes '25 Mar 2025'."""
    d = (d or "").replace("\xa0", " ").strip()
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", d)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    try:
        return dt.datetime.strptime(d, "%d %b %Y").date().isoformat()
    except ValueError:
        return d or None


def _digits(s):
    return re.sub(r"\D", "", s or "")


def _cell(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment)).replace("\xa0", " ")).strip()


def _tables(page):
    """Each table on an ABN Lookup page as (caption, rows), each row a list of (tag, text) cells."""
    out = []
    for t in re.finditer(r"(?is)<table\b.*?</table>", page):
        cap = re.search(r"(?is)<caption>(.*?)</caption>", t.group(0))
        caption = re.sub(r"\bhelp\b", "", _cell(cap.group(1))).strip() if cap else ""
        rows = [[(c.group(1).lower(), _cell(c.group(2)))
                 for c in re.finditer(r"(?is)<(th|td)\b[^>]*>(.*?)</\1>", r.group(1))]
                for r in re.finditer(r"(?is)<tr\b[^>]*>(.*?)</tr>", t.group(0))]
        out.append((caption, [r for r in rows if r]))
    return out


def parse_abn_view(page):
    """The current-details page: label/value rows, the ACN, and business names with their start dates."""
    rec, names = {}, []
    for caption, rows in _tables(page):
        if caption.startswith("Business name"):
            names = [{"name": r[0][1], "from": _iso(r[1][1])} for r in rows
                     if len(r) == 2 and r[0][0] == "td" and r[1][0] == "td"]
        elif caption.startswith("ASIC registration"):
            m = re.search(r"\d{3} \d{3} \d{3}", rows[0][0][1]) if rows else None
            rec["acn"] = m.group(0).replace(" ", "") if m else None
        for r in rows:
            if len(r) == 2 and r[0][0] == "th" and r[0][1].endswith(":"):
                rec[r[0][1][:-1].lower()] = r[1][1]
    return rec, names


def parse_abn_history(page):
    """The historical-details page's sections ("Entity name", "ABN Status", ...), each a list of
    (value, from, to) rows; to is None for the current one."""
    sections, current = {}, None
    for caption, rows in _tables(page):
        if not caption.startswith("ABN details"):
            continue
        for r in rows:
            if r[0][0] == "th":
                current = sections.setdefault(r[0][1], [])
            elif current is not None and len(r) == 3:
                current.append((r[0][1], _iso(r[1][1]), None if "current" in r[2][1] else _iso(r[2][1])))
    return sections


def _company(row):
    code = row.get("Status")
    return {"type": "au_company", "acn": row.get("ACN"), "name": row.get("Company Name"),
            "company_type": TYPES.get(row.get("Type"), row.get("Type")), "class": row.get("Class"),
            "sub_class": row.get("Sub Class"), "status_code": code, "status": STATUS.get(code, code),
            "registered": _iso(row.get("Date of Registration")),
            "deregistered": _iso(row.get("Date of Deregistration")),
            "abn": None if row.get("ABN") in (None, "", "0") else row.get("ABN"),
            "previous_state": row.get("Previous State of Registration"),
            "asic_connect": ASIC_CONNECT.format(acn=row.get("ACN"))}


def _strip(rec):
    return {k: v for k, v in rec.items() if v not in (None, "", [])}


def au_report(query, fetcher=None, today=None, sleep=time.sleep, licences=True):
    """An Australian company from ASIC's weekly dataset (status, type, dates, former names) and ABN Lookup (ABN
    status, GST, business names, former entity names), with ASIC's banned-organisation, AFS and credit licence
    registers; a name lists candidates. Flags: an ASIC status other than registered, a banned organisation, an
    ABN cancelled, a renamed entity, a suspended credit licence, and an ABN that does not end in the ACN."""
    get = fetcher or (lambda u: common.fetch(u, None))
    today = today or dt.date.today()
    text = query.strip()
    digits = _digits(text)
    acn = abn = None
    if len(digits) == 9 and not re.search(r"[A-Za-z]", text):
        acn = digits
    elif len(digits) == 11 and not re.search(r"[A-Za-z]", text):
        abn = digits
    else:
        yield from _name_search(get, text)
        return

    flags = []

    def flag(severity, what, rule, quote, url):
        flags.append(severity)
        return {"type": "au_flag", "severity": severity, "flag": what, "rule": rule, "quote": quote, "url": url}

    view = history = None
    if abn:
        url = ABN_VIEW.format(abn=abn)
        try:
            view = get(url)
        except common.FetchError as e:
            yield {"type": "au_unavailable", "part": "ABN Lookup", "error": str(e), "url": url}
        acn = parse_abn_view(view)[0].get("acn") if view else None
        if not acn:
            yield {"type": "au_note", "query": query, "url": url,
                   "note": "ABN Lookup shows no ASIC registration (ACN) for this ABN: it may be a trust, sole "
                           "trader or partnership, or the ABN may be wrong"}
            return

    url = ckan_url(COMPANIES, {"ACN": acn})
    try:
        rows = ckan_rows(get, url)
    except (common.FetchError, ValueError) as e:
        yield {"type": "au_unavailable", "part": "ASIC company dataset", "error": str(e), "url": url}
        return
    if not rows:
        yield {"type": "au_note", "query": query, "url": url,
               "note": "no company with this ACN in ASIC's weekly dataset: check the number, or ASIC Connect for a "
                       "company registered this week; registered foreign companies (ARBN) are not in it",
               "asic_connect": ASIC_CONNECT.format(acn=acn)}
        return
    current = next((r for r in rows if r.get("Current Name Indicator") == "Y"), rows[0])
    company = _company(current)
    company["dataset_url"] = url
    yield _strip(company)
    for r in rows:
        if r is not current and r.get("Company Name"):
            yield _strip({"type": "au_former_name", "acn": acn, "name": r.get("Company Name"),
                          "until": _iso(r.get("Current Name Start Date")), "url": url})
    code = current.get("Status")
    if code in MAJOR_STATUS:
        yield flag("major", f"ASIC status: {STATUS.get(code, code)}",
                   "an ASIC status other than registered (ASIC code table 0013); deregistration of a group "
                   "company after a planned wind-up may be routine, so check the reason in ASIC Connect's documents",
                   f"{current.get('Company Name')} {acn} {code}", url)
    abn = abn or company.get("abn")

    if abn:
        sleep(AU_PAUSE)
        view_url, history_url = ABN_VIEW.format(abn=abn), ABN_HISTORY.format(abn=abn)
        try:
            view = view or get(view_url)
            sleep(AU_PAUSE)
            history = get(history_url)
        except common.FetchError as e:
            yield {"type": "au_unavailable", "part": "ABN Lookup", "error": str(e), "url": view_url}
        if view:
            rec, names = parse_abn_view(view)
            yield _strip({"type": "au_abn", "abn": abn, "entity_name": rec.get("entity name"),
                          "abn_status": rec.get("abn status"), "entity_type": rec.get("entity type"),
                          "gst": rec.get("goods & services tax (gst)"),
                          "location": rec.get("main business location"), "acn": rec.get("acn"), "url": view_url})
            for n in names:
                yield {"type": "au_business_name", "abn": abn, **n, "url": view_url}
            status = rec.get("abn status") or ""
            if status.lower().startswith("cancelled"):
                yield flag("minor", "ABN cancelled", "the ABN is no longer active in the Australian Business Register",
                           status, view_url)
        if history:
            for name, start, end in parse_abn_history(history).get("Entity name", []):
                if end is None:
                    continue
                yield {"type": "au_abn_history", "abn": abn, "entity_name": name, "from": start, "to": end,
                       "url": history_url}
                if end >= (today - dt.timedelta(days=730)).isoformat():
                    yield flag("minor", "entity renamed in the last 24 months",
                               "the ABN's entity name changed: check for a re-registration, a change of parent or a "
                               "rebrand", f"{name} {start} {end}", history_url)
        if abn[-9:] != acn:
            yield flag("info", "ABN does not end in the ACN",
                       "a company's ABN usually ends in its ACN; when it does not, the ABN was issued to an earlier "
                       "entity (a company that re-registered from abroad, for example) and the history tab shows "
                       "what it was", f"ABN {abn} ACN {acn}", history_url if history else ABN_VIEW.format(abn=abn))

    held = 0
    if licences:
        # the banned register is keyed by ACN; the licensee registers by ABN or ACN, whichever the licensee gave
        for resource, part, key, numbers in ((BANNED_ORGS, "banned and disqualified organisations", "BD_ORG_ACN",
                                              [acn]),
                                             (AFS_LICENSEES, "AFS licensees", "AFS_LIC_ABN_ACN", [acn, abn]),
                                             (CREDIT_LICENSEES, "credit licensees", "CRED_LIC_ABN_ACN", [acn, abn])):
            seen = set()
            for number in [n for n in numbers if n]:
                sleep(AU_PAUSE)
                lurl = ckan_url(resource, {key: number})
                try:
                    found = ckan_rows(get, lurl)
                except (common.FetchError, ValueError) as e:
                    yield {"type": "au_unavailable", "part": part, "error": str(e), "url": lurl}
                    continue
                for r in found:
                    if r.get("_id") in seen:
                        continue
                    seen.add(r.get("_id"))
                    held += 1
                    if resource == BANNED_ORGS:
                        yield _strip({"type": "au_banned_org", "name": r.get("BD_ORG_NAME"), "acn": acn,
                                      "banning": r.get("BD_ORG_TYPE"), "from": _iso(r.get("BD_ORG_START_DT")),
                                      "to": _iso(r.get("BD_ORG_END_DT")), "comment": r.get("BD_ORG_COMMENT"),
                                      "url": lurl})
                        yield flag("major", "banned or disqualified organisation",
                                   "on ASIC's register of banned and disqualified organisations",
                                   f"{r.get('BD_ORG_NAME')} {r.get('BD_ORG_TYPE')}", lurl)
                    elif resource == AFS_LICENSEES:
                        yield _strip({"type": "au_afs_licence", "licence": r.get("AFS_LIC_NUM"),
                                      "name": r.get("AFS_LIC_NAME"), "from": _iso(r.get("AFS_LIC_START_DT")),
                                      "url": lurl})
                    else:
                        yield _strip({"type": "au_credit_licence", "licence": r.get("CRED_LIC_NUM"),
                                      "name": r.get("CRED_LIC_NAME"), "status": r.get("CRED_LIC_STATUS"),
                                      "from": _iso(r.get("CRED_LIC_START_DT")),
                                      "to": _iso(r.get("CRED_LIC_END_DT")),
                                      "history": r.get("CRED_LIC_STATUS_HISTORY"), "url": lurl})
                        if r.get("CRED_LIC_STATUS") not in (None, "APPR"):
                            yield flag("review", f"credit licence status {r.get('CRED_LIC_STATUS')}",
                                       "a credit licence that is not approved and current (SUSP: suspended); "
                                       "the history says why", r.get("CRED_LIC_STATUS_HISTORY")
                                       or r.get("CRED_LIC_STATUS"), lurl)
    yield {"type": "au_summary", "query": query, "acn": acn, "abn": abn,
           "flags": sum(1 for f in flags if f in ("major", "minor")), "licence_records": held if licences else None,
           "asic_connect": ASIC_CONNECT.format(acn=acn),
           "note": "ASIC's dataset is a weekly snapshot with no officers, shareholders, documents or accounts. "
                   "ASIC Connect (a browser tool) lists every document lodged with its date, free: financial "
                   "reports, auditor changes (315A), deeds of cross guarantee, insolvency forms. Officers, "
                   "extracts and the documents themselves are paid: Gaps"}


def _name_search(get, name):
    url = ckan_url(COMPANIES, q=name, limit=50)
    try:
        rows = ckan_rows(get, url)
    except (common.FetchError, ValueError) as e:
        yield {"type": "au_unavailable", "part": "ASIC company dataset", "error": str(e), "url": url}
        return
    words = gleif.distinctive_words(name)
    kept = [r for r in rows if words & gleif.distinctive_words(r.get("Company Name") or "")]
    for r in kept:
        c = _company(r)
        former = r.get("Current Name Indicator") != "Y"
        yield _strip({"type": "au_candidate", "acn": c["acn"], "name": c["name"], "status": c["status"],
                      "registered": c["registered"], "abn": c["abn"],
                      "current_name": r.get("Current Name") if former else None, "url": url})
    yield {"type": "au_summary", "query": name, "candidates": len(kept), "url": url,
           "note": "companies whose current or former name shares a word with the query (former names show "
                   "current_name): run again with the ACN of each group company. Registered foreign companies "
                   "(ARBN) are not in the dataset"}
