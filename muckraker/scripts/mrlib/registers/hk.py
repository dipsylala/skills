"""Hong Kong: the Companies Registry's open-data API (live local companies and registered non-Hong Kong companies),
the HKMA's register of stored value facility licensees, and Customs' list of money service operators."""

import csv
import io
import json
import re
import urllib.parse
from .. import common, gleif


CR_API = "https://data.cr.gov.hk/cr/api/api/v1/api_builder/json/{kind}/search"
CR_MAPPING = "https://www.cr.gov.hk/en/electronic/e-servicesportal/e-search/lists_for_the_mapping.htm"
CR_ESEARCH = "https://www.e-services.cr.gov.hk/ICRIS3EP/"
HKMA_SVF = "https://api.hkma.gov.hk/public/bank-svf-info/register-svf-licensees?lang=en&segment=SVFLic"
MSO_CSV = "https://eservices.customs.gov.hk/MSOS/wsrh/003s1?request_locale=en&format=csv"
_BRN_RE = re.compile(r"\d{8}")
_CRN_RE = re.compile(r"F?\d{1,7}", re.I)


def cr_url(kind, key, op, value):
    """The CR API takes its query as query[0][key1..3]; `equal` works for Brn, `begins_with` for Comp_name."""
    q = {"query[0][key1]": key, "query[0][key2]": op, "query[0][key3]": value}
    return CR_API.format(kind=kind) + "?" + urllib.parse.urlencode(q)


def cr_rows(get, url):
    """The API's JSON list, or [] for its no-match answer: an HTML "Maintenance Page" served with HTTP 400 (the
    only status it uses for no match, so a 400 here is not an error; other failures still raise)."""
    try:
        body = get(url)
    except common.FetchError as e:
        if str(e).startswith("HTTP 400 "):
            return []
        raise
    text = (body or "").lstrip("﻿").lstrip()
    if not text.startswith("["):
        return []
    return json.loads(text)


def _null(v):
    return None if v in (None, "", "NULL") else v


def _iso(d):
    """The API writes dates as DD-MM-YYYY."""
    m = re.fullmatch(r"(\d{2})-(\d{2})-(\d{4})", d or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else _null(d)


def _local(r, url):
    return {"type": "hk_company", "brn": r.get("Brn"), "name": r.get("English_Company_Name"),
            "name_zh": _null(r.get("Chinese_Company_Name")), "company_type": r.get("Company_Type"),
            "incorporated": _iso(r.get("Date_of_Incorporation")),
            "registered_office": _null(r.get("Address_of_Registered_Office")),
            "redomiciled": _iso(r.get("Re-domiciliation_Date")), "status": "live", "url": url}


def _foreign(r, url):
    return {"type": "hk_foreign_company", "brn": r.get("Brn"), "name": r.get("Corporate_Name"),
            "hk_business_name": _null(r.get("Approved_name_for_carrying_on_business_in_H.K._Corporate")),
            "other_names": _null(r.get("Other_Corporate_Name_s")),
            "place_of_incorporation": _null(r.get("Place_of_Incorporation")),
            "principal_place_of_business": _null(r.get("Principal_Place_of_Business_in_H.K.")),
            "company_type": r.get("Company_Type"), "registered": _iso(r.get("Date_of_Registration")), "url": url}


def brand_word(name):
    """The name's first distinctive word ("klook" for "Klook Travel Technology Limited"), used to find the group's
    licences; the later words ("travel", "technology") match half of any register."""
    words = gleif.distinctive_words(name)
    for w in re.findall(r"\w+", gleif.collapse_initials(name).lower()):
        if w in words:
            return w
    return None


def _has_word(text, word):
    return word in re.findall(r"\w+", (text or "").lower())


def hk_report(query, fetcher=None, licences=True):
    """A Hong Kong company's register profile from the CR's open data, by BRN or name prefix, and the HKMA SVF and
    Customs MSO licences held under its name, with a flag when a BRN is not on the live-companies register."""
    get = fetcher or (lambda u: common.fetch(u, None))
    text = query.strip()
    found, brand = [], None
    if _BRN_RE.fullmatch(text):
        local_url = cr_url("local", "Brn", "equal", text)
        rows = cr_rows(get, local_url)
        found = [_local(r, local_url) for r in rows]
        if not found:
            foreign_url = cr_url("foreign", "Brn", "equal", text)
            found = [_foreign(r, foreign_url) for r in cr_rows(get, foreign_url)]
            if not found:
                yield {"type": "hk_flag", "flag": "not on the live register", "severity": "major", "brn": text,
                       "rule": "the BRN is in neither the CR's live local companies nor its registered non-Hong Kong "
                               "companies: the company may be dissolved or deregistered, or the number may be a "
                               "business registration that is not a company; confirm in e-Search before calling it "
                               "dissolved",
                       "quote": text, "url": local_url}
                yield {"type": "hk_summary", "query": query, "flags": 1, "register_url": CR_ESEARCH}
                return
    elif _CRN_RE.fullmatch(text):
        yield {"type": "hk_note", "query": query, "url": CR_MAPPING,
               "note": "this looks like an old CR number; since 27 December 2023 the register is searched by the "
                       "8-digit BRN. Find the BRN in the CR's mapping lists (large CSVs) or in GLEIF's "
                       "registered_as, or run again with the company's name"}
        return
    else:
        local_url = cr_url("local", "Comp_name", "begins_with", text)
        found = [_local(r, local_url) for r in cr_rows(get, local_url)]
        if not found:
            yield {"type": "hk_note", "query": query, "url": local_url, "register_url": CR_ESEARCH,
                   "note": "no live local company's English or Chinese name begins with this; try a shorter prefix or "
                           "the BRN (a dissolved or non-Hong Kong company is not in this search)"}
            return
        if len(found) > 1:
            for r in found:
                yield {"type": "hk_candidate", **{k: r[k] for k in ("brn", "name", "name_zh", "incorporated", "url")}}
            yield {"type": "hk_summary", "query": query, "candidates": len(found), "register_url": CR_ESEARCH,
                   "note": "several live companies begin with this name: run again with the BRN of the one you mean"}
            return
    company = found[0]
    yield {k: v for k, v in company.items() if v is not None}
    brand = brand_word(company.get("name") or "")

    held = 0
    if licences and brand:
        try:
            data = json.loads(get(HKMA_SVF))
            for r in (data.get("result") or {}).get("records") or []:
                if _has_word(r.get("name"), brand):
                    held += 1
                    yield {"type": "hk_svf_licence", "name": r.get("name"), "licence_no": r.get("licence_no"),
                           "effective_date": r.get("effective_date"), "address": r.get("local_address"),
                           "url": HKMA_SVF}
        except (common.FetchError, ValueError) as e:
            yield {"type": "hk_unavailable", "part": "HKMA SVF register", "error": str(e), "url": HKMA_SVF}
        try:
            seen = set()
            for r in csv.DictReader(io.StringIO(get(MSO_CSV).lstrip("﻿"))):
                name = r.get("Name of Licensee (English)") or ""
                if _has_word(name, brand) and name not in seen:
                    seen.add(name)
                    held += 1
                    yield {"type": "hk_mso_licence", "name": name, "name_zh": r.get("Name of Licensee (Chinese)") or None,
                           "address": r.get("Address (English only)"), "as_at": r.get("As at (Date)"), "url": MSO_CSV}
        except (common.FetchError, ValueError, csv.Error) as e:
            yield {"type": "hk_unavailable", "part": "Customs MSO list", "error": str(e), "url": MSO_CSV}
    yield {"type": "hk_summary", "query": query, "brn": company.get("brn"), "flags": 0,
           "licences_searched_for": brand if licences else None, "licences": held if licences else None,
           "register_url": CR_ESEARCH,
           "note": "the CR's open data (updated daily) lists live companies only, with no officers, filings, charges "
                   "or accounts: those are in e-Search (particulars HK$22, behind terms and a CAPTCHA) and go under "
                   "Gaps. Licences are matched on the name's first distinctive word: check each one is the group's. "
                   "Travel agent licences (TIA), the SFC register and the Insurance Authority are not covered"}
