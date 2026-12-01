"""Singapore: ACRA's company register as published on data.gov.sg (Singapore Open Data Licence)."""

import datetime as dt
import json
import re
import time
import urllib.parse
from .. import common, gleif


# ------------------------------------------------------------ Singapore ----

SG_SEARCH = "https://data.gov.sg/api/action/datastore_search"
SG_COLLECTION = "https://api-production.data.gov.sg/v2/public/api/collections/2/metadata"
SG_BIZFILE = "https://www.bizfile.gov.sg"
# "Entities with Unique Entity Number": every entity with a UEN, from every issuing agency, one dataset
SG_UEN_DATASET = "d_3f960c10fed6145404ca7b821f263b87"
# "ACRA Information on Corporate Entities ('A')" ... ('Z'), ('Others'): split by the first letter of the
# current name. The IDs come from the collection's metadata (collections/2); fetched again if one goes stale.
SG_DETAIL_DATASETS = {
    "A": "d_8575e84912df3c28995b8e6e0e05205a", "B": "d_3a3807c023c61ddfba947dc069eb53f2",
    "C": "d_c0650f23e94c42e7a20921f4c5b75c24", "D": "d_acbc938ec77af18f94cecc4a7c9ec720",
    "E": "d_124a9bd407c7a25f8335b93b86e50fdd", "F": "d_4526d47d6714d3b052eed4a30b8b1ed6",
    "G": "d_b58303c68e9cf0d2ae93b73ffdbfbfa1", "H": "d_fa2ed456cf2b8597bb7e064b08fc3c7c",
    "I": "d_85518d970b8178975850457f60f1e738", "J": "d_478f45a9c541cbe679ca55d1cd2b970b",
    "K": "d_5573b0db0575db32190a2ad27919a7aa", "L": "d_a2141adf93ec2a3c2ec2837b78d6d46e",
    "M": "d_9af9317c646a1c881bb5591c91817cc6", "N": "d_67e99e6eabc4aad9b5d48663b579746a",
    "O": "d_5c4ef48b025fdfbc80056401f06e3df9", "P": "d_181005ca270b45408b4cdfc954980ca2",
    "Q": "d_4130f1d9d365d9f1633536e959f62bb7", "R": "d_2b8c54b2a490d2fa36b925289e5d9572",
    "S": "d_df7d2d661c0c11a7c367c9ee4bf896c1", "T": "d_72f37e5c5d192951ddc5513c2b134482",
    "U": "d_0cc5f52a1f298b916f317800251057f3", "V": "d_e97e8e7fc55b85a38babf66b0fa46b73",
    "W": "d_af2042c77ffaf0db5d75561ce9ef5688", "X": "d_1cd970d8351b42be4a308d628a6dd9d3",
    "Y": "d_31af23fdb79119ed185c256f03cb5773", "Z": "d_4e3db8955fdcda6f9944097bef3d2724",
    "Others": "d_300ddc8da4e8f7bdc1bfc62d0d99e2e7",
}
SG_PAUSE = 2.6  # data.gov.sg allows 4 datastore calls per 10 seconds without a key
SG_LIVE = {"live company", "live"}
_UEN_RE = re.compile(r"\d{8}[A-Z]|\d{9}[A-Z]|[TSR]\d{2}[A-Z]{2}\d{4}[A-Z]")


def _na(v):
    """None for the dataset's empty markers ("na", blank)."""
    v = (v or "").strip()
    return None if v.lower() in ("", "na", "n.a.", "-") else v


def sg_search_url(resource_id, filters, limit=None):
    q = {"resource_id": resource_id, "filters": json.dumps(filters, separators=(",", ":"))}
    if limit:
        q["limit"] = str(limit)
    return SG_SEARCH + "?" + urllib.parse.urlencode(q)


def sg_report(query, siblings=False, fetcher=None, today=None, sleep=time.sleep, limit=100):
    """A Singapore entity's ACRA profile from data.gov.sg: status, dates, address, activities, officer count
    and former names, with flags for a status other than live and accounts past their due date; with
    `siblings`, every entity registered at the same postal code."""
    get = fetcher or (lambda u: common.fetch(u, None))
    today = today or dt.date.today()
    calls = [0]

    def records(url):
        if calls[0]:
            sleep(SG_PAUSE)
        calls[0] += 1
        return (json.loads(get(url)).get("result") or {}).get("records") or []

    text = query.strip()
    if _UEN_RE.fullmatch(text.upper()):
        url = sg_search_url(SG_UEN_DATASET, {"uen": text.upper()})
    else:  # the datastore matches a name only exactly, as the register writes it
        url = sg_search_url(SG_UEN_DATASET, {"entity_name": text.upper()})
    found = records(url)
    if not found:
        yield {"type": "sg_note", "query": query, "url": url, "register_url": SG_BIZFILE,
               "note": "no entity with this UEN, or with exactly this registered name; find the UEN in Bizfile's free "
                       "search (a browser tool) or the GLEIF record, and run again with it"}
        return
    if len(found) > 1:
        for r in found:
            yield {"type": "sg_candidate", "uen": r.get("uen"), "name": r.get("entity_name"),
                   "status": r.get("uen_status_desc"), "agency": r.get("issuance_agency_desc"), "url": url}
        return
    base = found[0]
    uen, name = base.get("uen"), base.get("entity_name") or ""
    profile = {"type": "sg_profile", "uen": uen, "name": name, "agency": base.get("issuance_agency_desc"),
               "uen_status": base.get("uen_status_desc"), "entity_type": base.get("entity_type_desc"),
               "uen_issued": _na(base.get("uen_issue_date")),
               "address": " ".join(filter(None, [_na(base.get("reg_street_name")), _na(base.get("reg_postal_code"))])) or None,
               "postal_code": _na(base.get("reg_postal_code")), "url": url}
    detail = None
    if base.get("issuance_agency_desc") == "ACRA":
        letter = name[:1].upper() if name[:1].isalpha() else "Others"
        detail_url = sg_search_url(SG_DETAIL_DATASETS.get(letter, SG_DETAIL_DATASETS["Others"]), {"uen": uen})
        try:
            rows = records(detail_url)
            detail = rows[0] if rows else None
        except (common.FetchError, ValueError) as e:
            yield {"type": "sg_unavailable", "part": "detail", "error": str(e), "url": detail_url}
        if detail:
            d = detail
            profile.update({
                "company_type": _na(d.get("company_type_description")),
                "status": _na(d.get("entity_status_description")),
                "incorporated": _na(d.get("registration_incorporation_date")),
                "address": ", ".join(filter(None, [
                    " ".join(filter(None, [_na(d.get("block")), _na(d.get("street_name"))])),
                    f"#{d.get('level_no')}-{d.get('unit_no')}" if _na(d.get("level_no")) and _na(d.get("unit_no")) else None,
                    _na(d.get("building_name")), f"Singapore {d.get('postal_code')}" if _na(d.get("postal_code")) else None,
                ])) or profile["address"],
                "annual_return_date": _na(d.get("annual_return_date")),
                "account_due_date": _na(d.get("account_due_date")),
                "ssic": [c for c in (_na(d.get("primary_ssic_code")), _na(d.get("secondary_ssic_code"))) if c],
                "activity": _na(d.get("primary_user_described_activity")),
                "officers": int(d["no_of_officers"]) if (d.get("no_of_officers") or "").isdigit() else None,
                "former_names": [n for n in (_na(d.get(f"former_entity_name{i}")) for i in range(1, 16)) if n] or None,
                "auditors": [n for n in (_na(d.get(f"name_of_audit_firm{i}")) for i in range(1, 4)) if n] or None,
                "detail_url": detail_url})
        else:
            yield {"type": "sg_unavailable", "part": "detail", "url": detail_url,
                   "error": f"no detail record in the ('{letter}') dataset; the name may have changed since the last "
                            "monthly update, so look in the dataset for its former first letter"}
    try:
        meta = json.loads(get(SG_COLLECTION))["data"]["collectionMetadata"]
        profile["data_date"] = (meta.get("lastUpdatedAt") or "")[:10] or None
    except (common.FetchError, ValueError, KeyError, TypeError):
        pass
    yield {k: v for k, v in profile.items() if v not in (None, [])}

    flags = []
    status = profile.get("status") or ""
    if detail and "212(1)(d)" in status.lower():
        flags.append({"flag": "dissolved under a scheme", "severity": "minor", "status": status,
                      "rule": "Companies Act 1967 s.212(1)(d): the court dissolved the company without winding up, "
                              "as the transferor in a scheme of reconstruction or amalgamation, so its business went "
                              "to the transferee (often a group company abroad after a re-domicile); find the scheme "
                              "in the transferee's register or court records. Not distress by itself"})
    elif detail and status.lower() not in SG_LIVE:
        flags.append({"flag": "not live", "severity": "major", "status": status,
                      "rule": "ACRA shows the company as no longer live (struck off, in liquidation, dissolved, or "
                              "cancelled); check the date and reason in Bizfile"})
    elif not detail and base.get("uen_status_desc") not in (None, "Registered"):
        flags.append({"flag": "not registered", "severity": "major", "status": base.get("uen_status_desc"),
                      "rule": "the UEN is no longer registered"})
    due = profile.get("account_due_date")
    if due and status.lower() in SG_LIVE:
        try:
            if dt.date.fromisoformat(due) < today:
                flags.append({"flag": "accounts past due date", "severity": "review", "account_due_date": due,
                              "rule": "the next financial statements were due by this date; the data is monthly, so "
                                      "they may have been filed since: check Bizfile before calling them late"})
        except ValueError:
            pass
    for f in flags:
        yield {"type": "sg_flag", **f, "quote": status or base.get("uen_status_desc"), "url": profile.get("detail_url", url)}

    count = 0
    if siblings and profile.get("postal_code"):
        # registered entities only: a tower's postal code also holds hundreds of closed firms
        sib_url = sg_search_url(SG_UEN_DATASET, {"reg_postal_code": profile["postal_code"],
                                                 "uen_status_desc": "Registered"}, limit)
        try:
            rows = records(sib_url)
        except (common.FetchError, ValueError) as e:
            yield {"type": "sg_unavailable", "part": "siblings", "error": str(e), "url": sib_url}
            rows = []
        # the current name's words, and acronyms from former names ("A.F.T. SEA" gives AFT, for "AFT SG 2");
        # a former name's ordinary words ("Asia", "Sea") match half the building
        words = gleif.distinctive_words(name) | {w for f in (profile.get("former_names") or []) for w in gleif.initialisms(f)}
        rows = [r for r in rows if r.get("uen") != uen]
        rows.sort(key=lambda r: not (gleif.distinctive_words(r.get("entity_name") or "") & words))
        for r in rows:
            count += 1
            yield {"type": "sg_sibling", "uen": r.get("uen"), "name": r.get("entity_name"),
                   "shares_name": bool(gleif.distinctive_words(r.get("entity_name") or "") & words),
                   "status": r.get("uen_status_desc"), "entity_type": r.get("entity_type_desc"),
                   "uen_issued": _na(r.get("uen_issue_date")), "url": sib_url}
        if len(rows) >= limit - 1:
            yield {"type": "sg_note", "url": sib_url,
                   "note": f"the postal code has at least {limit} entities (a large office building), so the list is "
                           "cut short and mostly unrelated: use the names that share the company's words"}
    yield {"type": "sg_summary", "uen": uen, "flags": len(flags), "siblings": count if siblings else None,
           "data_date": profile.get("data_date"), "register_url": SG_BIZFILE,
           "note": "ACRA's open data on data.gov.sg (Singapore Open Data Licence), updated monthly: give its date. It "
                   "has no officer names, shareholders, paid-up capital, filings, or accounts: those are in Bizfile's "
                   "paid Business Profile and extracts. A sibling shares only the postal code: match it by name "
                   "and unit before adding it to the entity record"}
