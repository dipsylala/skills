"""Canada: Corporations Canada (federal CBCA corporations), open with no key.

Three routes on ised-isde.canada.ca, whose robots.txt allows them (the old www.ic.gc.ca path to the same API,
/app/scr/cc/CorporationsCanada, is disallowed there, so never use it):
- the legacy JSON API: names with dates, status, business number, address, annual returns, and activities
  (incorporation, amalgamations with their partners' numbers, amendments, continuances);
- the profile page: directors, individuals with significant control, the status of each year's annual filing,
  and the successor of an amalgamated corporation;
- the daily open-data CSVs (open.canada.ca "Federal Corporations"), for a name search across every company.
Provincial registers, the OSB's insolvency search, SEDAR+ and the securities regulators are not here.
"""

import csv
import datetime as dt
import io
import json
import re
import time
from .. import common, gleif


CA_JSON = "https://ised-isde.canada.ca/cc/lgcy/api/corporations/{n}.json?lang=eng"
CA_PAGE = "https://ised-isde.canada.ca/cc/lgcy/fdrlCrpDtls.html?corpId={n}"
CA_CSV = "https://d4bf66bykfyaf.cloudfront.net/corporations-{kind}-en.csv"
CA_CSV_KINDS = ("active-cbca", "inactive-or-dissolved-cbca")
CA_CSV_LIMIT = 400 * 1024 * 1024  # the inactive CBCA file is about 160 MB
CA_PAUSE = 2.0
_NUMBER_RE = re.compile(r"\s*(\d[\d\s-]{0,11}\d|\d)\s*")
_HIDDEN_RE = re.compile(r"<section[^>]*\bmfp-hide\b.*?</section>", re.S)  # glossary modals present on every page
_DISSOLVED_RE = re.compile(r"dissol|discontinued", re.I)  # "Dissolved", "Dissolution Pending", "Inactive - Discontinued"


def corporation_number(query):
    """The corporation number as digits, from "15634954", "1563495-4" (GLEIF's form) or "1563495 4"; else None.
    GLEIF and the profile page write the last digit, a check digit, after a hyphen; the API and the page's
    corpId take all digits run together."""
    m = _NUMBER_RE.fullmatch(query)
    if not m:
        return None
    digits = re.sub(r"\D", "", m.group(1))
    return digits if len(digits) <= 9 else None


def format_number(digits):
    return f"{digits[:-1]}-{digits[-1]}" if len(digits) > 1 else digits


def parse_json(text):
    """The API's corporation object, or None when it answers with its "could not find corporation" pair."""
    data = json.loads(text)
    first = data[0] if isinstance(data, list) and data else data
    return first if isinstance(first, dict) else None


def profile_from_json(obj):
    names = [n.get("CorporationName", {}) for n in obj.get("corporationNames") or []]
    current = next((n for n in names if n.get("current")), names[0] if names else {})
    address = next((a.get("address", {}) for a in obj.get("adresses") or [] if a.get("address", {}).get("current")),
                   {})
    returns = [r.get("annualReturn", {}) for r in obj.get("annualReturns") or []]
    latest = max(returns, key=lambda r: r.get("yearOfFiling") or "", default={})
    return {
        "number": obj.get("corporationId"),
        "name": current.get("name"),
        "status": obj.get("status"),
        "act": obj.get("act"),
        "business_number": (obj.get("businessNumbers") or {}).get("businessNumber"),
        "address": ", ".join(x for x in [*(address.get("addressLine") or []), address.get("city"),
                                         address.get("provinceCode"), address.get("postalCode"),
                                         address.get("countryCode")] if x) or None,
        "directors_min_max": [(obj.get("directorLimits") or {}).get(k) for k in ("minimum", "maximum")],
        "type_of_corporation": latest.get("typeOfCorporation"),
        "names": [{"name": n.get("name"), "effective": n.get("effectiveDate"), "current": n.get("current")}
                  for n in names],
    }


def _panel(page, heading):
    """The page text from a panel's h2 heading to the next panel's."""
    start = page.find(f'<span class="h2">{heading}')
    if start < 0:
        start = page.find(heading + "</span>")
    if start < 0:
        return ""
    end = page.find('<span class="h2">', start + len(heading) + 20)
    return page[start:end if end > 0 else len(page)]


def _fields(block):
    """`<strong>Label:</strong></p> <p>value</p>` pairs in an ISC block, keyed by the label without its colon."""
    out = {}
    for label, value in re.findall(r"<strong>([^<]+)</strong>\s*</p>\s*<p[^>]*>(.*?)</p>", block, re.S):
        out[common.text_of(label).rstrip(":").strip()] = common.text_of(value)
    return out


def parse_page(page):
    """Status (with an amalgamated corporation's successor), directors' names, current individuals with
    significant control, and each year's annual-filing status from a profile page. The page's hidden glossary
    modals say "Annual filings overdue" and "intent to dissolve" on every company, so they are removed first."""
    page = _HIDDEN_RE.sub("", page)
    out = {"status_text": None, "successor": None, "directors": [], "isc": [], "isc_confirmed": None,
           "annual_filings": [], "anniversary": None}
    m = re.search(r"<b>Status:</b>\s*</div>\s*<div[^>]*>(.*?)</div>", page, re.S)
    if m:
        out["status_text"] = common.text_of(m.group(1))
        succ = re.search(r'corpId=(\d+)">([^<]+)</a>(.*)', m.group(1), re.S)
        if succ and "amalgamated" in out["status_text"].lower():
            date = re.search(r"\d{4}-\d{2}-\d{2}", succ.group(3))
            out["successor"] = {"number": succ.group(1), "name": common.text_of(succ.group(2)),
                                "date": date.group(0) if date else None}
    directors = _panel(page, "Directors")
    out["directors"] = [common.text_of(n) for n in re.findall(r"<li[^>]*>\s*<b>(.*?)</b>", directors, re.S)]
    isc = _panel(page, "Individuals with significant control")
    confirmed = re.search(r"Last updated or confirmed[^<]*</b>\s*(\d{4}-\d{2}-\d{2})", isc)
    out["isc_confirmed"] = confirmed.group(1) if confirmed else None
    former = re.search(r"former individuals", isc, re.I)
    current = isc[:former.start()] if former else isc
    for block in re.split(r'<div class="row data-display-group">', current)[1:]:  # [0] is the panel heading
        name = re.search(r'<span class="h3">(.*?)</span>', block, re.S)
        if not name:
            continue
        f = _fields(block)
        out["isc"].append({"name": common.text_of(name.group(1)),
                           "interest": f.get("Type of interest or control"),
                           "holds_shares": f.get("This individual holds the shares"),
                           "control": f.get("This individual is an individual with significant control over the "
                                            "corporation"),
                           "share_band": f.get("This individual holds"),
                           "start": f.get("Start date (YYYY-MM-DD)")})
    filings = _panel(page, "Annual filings")
    anniversary = re.search(r"Anniversary date \(MM-DD\).*?<div class=\"col-sm-12\">\s*(\d{2}-\d{2})", filings, re.S)
    out["anniversary"] = anniversary.group(1) if anniversary else None
    for year, status in re.findall(r"<li>\s*(\d{4})\s*-\s*(.*?)</li>", filings, re.S):
        out["annual_filings"].append({"year": year, "status": common.text_of(status)})
    return out


def flags(status, filings):
    """Major: dissolved, dissolution pending, discontinued, or two consecutive annual filings overdue (the
    register: "Corporations Canada has sent a notice of its intent to dissolve the corporation"). Minor: one
    annual filing overdue (not filed within 60 days of the anniversary date). Review: any other inactive status
    except an amalgamation, which gives a successor instead."""
    out = []
    if status and _DISSOLVED_RE.search(status):
        out.append(("major", f"status: {status}", status))
    elif status and status.lower().startswith("inactive") and "amalgamated" not in status.lower():
        out.append(("review", f"status: {status}", status))
    overdue = sorted((f["year"] for f in filings if f["status"].lower() == "overdue"), reverse=True)
    consecutive = any(str(int(y) - 1) in overdue for y in overdue)
    if consecutive:
        out.append(("major", "two consecutive annual filings overdue: Corporations Canada sends a notice of its "
                             "intent to dissolve", f"{overdue[0]} - Overdue"))
    elif overdue:
        out.append(("minor", f"annual filing for {overdue[0]} overdue (not filed within 60 days of the "
                             "anniversary date)", f"{overdue[0]} - Overdue"))
    return out


def ca_report(query, inactive=False, fetcher=None, streamer=None, sleep=time.sleep):
    """A federal corporation's profile, directors, individuals with significant control, annual filings,
    corporate activities and flags; with a name instead of a number, the federal companies whose names contain
    every distinctive word of it, from the daily open-data CSVs."""
    get = fetcher or (lambda u: common.fetch(u, None))
    digits = corporation_number(query)
    if digits is None:
        yield from name_search(query, inactive, streamer)
        return
    api_url, page_url = CA_JSON.format(n=digits), CA_PAGE.format(n=digits)
    try:
        obj = parse_json(get(api_url))
    except (common.FetchError, ValueError) as e:
        yield {"type": "ca_unavailable", "part": "api", "number": digits, "error": str(e), "url": api_url}
        obj = None
    if obj is None:
        yield {"type": "ca_note", "number": digits, "note": f"Corporations Canada has no corporation {digits}: "
               "check the number (GLEIF writes it with a hyphen before the last digit), or search by name",
               "url": api_url}
        return
    prof = profile_from_json(obj)
    sleep(CA_PAUSE)
    try:
        page = parse_page(get(page_url))
    except common.FetchError as e:
        yield {"type": "ca_unavailable", "part": "profile page", "number": digits, "error": str(e), "url": page_url}
        page = None
    yield {"type": "ca_profile", **prof, "number_formatted": format_number(digits),
           "status_text": page["status_text"] if page else None,
           "anniversary": page["anniversary"] if page else None,
           "isc_confirmed": page["isc_confirmed"] if page else None, "url": page_url, "api_url": api_url,
           "note": "no accounts: federal corporations file annual returns, not financial statements"}
    if page and page["successor"]:
        s = page["successor"]
        yield {"type": "ca_successor", "number": digits, **{f"successor_{k}": v for k, v in s.items()},
               "successor_url": CA_PAGE.format(n=s["number"]),
               "note": "amalgamated: the successor holds the business now; run mr.py ca on its number "
                       "(GLEIF and older records may still give this one)", "url": page_url}
    for a in obj.get("activities") or []:
        act = a.get("activity", {})
        yield {"type": "ca_activity", "activity": act.get("activity"), "date": act.get("date"),
               "amalgamating_corporation": act.get("amalgamatingCorporation"), "url": api_url}
    for r in obj.get("annualReturns") or []:
        ar = r.get("annualReturn", {})
        yield {"type": "ca_annual_return", "year": ar.get("yearOfFiling"), "annual_meeting": ar.get("annualMeetingdate"),
               "type_of_corporation": ar.get("typeOfCorporation"), "url": api_url}
    filings = page["annual_filings"] if page else []
    for f in filings:
        yield {"type": "ca_annual_filing", **f, "quote": f"{f['year']} - {f['status']}", "url": page_url}
    for name in page["directors"] if page else []:
        yield {"type": "ca_director", "name": name, "url": page_url}
    for person in page["isc"] if page else []:
        yield {"type": "ca_isc", **person, "url": page_url}
    found = flags(prof["status"], filings)
    for severity, flag, quote in found:
        yield {"type": "ca_flag", "severity": severity, "flag": flag, "quote": quote, "url": page_url}
    yield {"type": "ca_summary", "number": digits, "name": prof["name"], "status": prof["status"],
           "directors": len(page["directors"]) if page else None, "isc": len(page["isc"]) if page else None,
           "flags": len(found),
           "note": "provincial registers, the OSB insolvency search, SEDAR+ and the securities regulators are "
                   "not read here (bot checks, robots.txt, fees): see national-registers/canada.md"}


def _stream_csv(url, on_line):
    """Feed each line of a large CSV to `on_line` without holding the file."""
    buf = [b""]

    def feed(chunk):
        data = buf[0] + chunk
        lines = data.split(b"\n")
        buf[0] = lines.pop()
        for line in lines:
            on_line(line)
    common.fetch_bytes(url, None, retries=0, limit=CA_CSV_LIMIT, sink=feed)  # no retry: lines already fed
    if buf[0]:
        on_line(buf[0])


def name_search(name, inactive=False, streamer=None):
    words = gleif.distinctive_words(name)
    if not words:
        yield {"type": "ca_note", "note": f"no distinctive word in {name!r} to search for"}
        return
    key = max(words, key=len).encode("utf-8")
    stream = streamer or _stream_csv
    kinds = CA_CSV_KINDS if inactive else CA_CSV_KINDS[:1]
    found, searched = 0, []
    for kind in kinds:
        url = CA_CSV.format(kind=kind)
        header, hits = [None], []

        def on_line(line):
            if header[0] is None:
                header[0] = next(csv.reader([line.decode("utf-8-sig", "replace")]))
            elif key in line.lower():
                hits.append(line)
        try:
            stream(url, on_line)
        except common.FetchError as e:
            yield {"type": "ca_unavailable", "part": f"open data ({kind})", "error": str(e), "url": url}
            continue
        searched.append(url)
        for row in csv.reader(io.StringIO("\n".join(h.decode("utf-8", "replace") for h in hits))):
            rec = dict(zip(header[0] or [], row))
            names = " ".join(rec.get(k, "") for k in ("Corporate name - form 1", "Corporate name - form 2"))
            if not words <= gleif.distinctive_words(names):
                continue
            found += 1
            number = rec.get("Corporation number")
            yield {"type": "ca_candidate", "number": number, "name": rec.get("Corporate name - form 1"),
                   "status": rec.get("Status"), "status_detail": rec.get("Status Detail") or None,
                   "act": rec.get("Governing legislation"), "business_number": rec.get("Business number (BN)"),
                   "anniversary": rec.get("Anniversary date"),
                   "last_annual_filing": rec.get("Year of last annual filing") or None,
                   "address": ", ".join(x for x in (rec.get("Street"), rec.get("City/town"),
                                                    rec.get("Province/territory")) if x) or None,
                   "url": CA_PAGE.format(n=number) if number else url}
    yield {"type": "ca_summary", "query": name, "candidates": found, "searched": searched,
           "searched_on": dt.date.today().isoformat(),
           "note": "open data is federal (CBCA) corporations only, updated daily; run again with a number for the "
                   "profile, directors and individuals with significant control"
                   + ("" if inactive else "; --inactive adds amalgamated, dissolved and discontinued ones")}
