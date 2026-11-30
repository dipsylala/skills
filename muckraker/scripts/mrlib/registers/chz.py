"""Switzerland: the federal UID register's public web service (Federal Statistical Office), open with no key.

The commercial register's own sources (Zefix, the cantonal excerpts, the SOGC) bar scripts in robots.txt, and
ZefixPublicREST needs registered credentials, so officers, capital and notices stay with the agent's browser.
"""

import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from .. import common, gleif


UID_WSE = "https://www.uid-wse.admin.ch/V5.0/PublicServices.svc"
UID_ACTION = "http://www.uid.admin.ch/xmlns/uid-wse/IPublicServices/"
UID_DETAIL = "https://www.uid.admin.ch/Detail.aspx?uid_id="
CHZ_PAUSE = 3.1  # the public services allow 20 requests a minute, then block the caller for a while
_UID_RE = re.compile(r"CHE[-.\s]?(\d{3})[.\s]?(\d{3})[.\s]?(\d{3})", re.I)

# eCH-0108 V5.1 code lists
UID_STATUS = {"1": "provisional", "2": "in reactivation", "3": "definitive", "4": "in mutation", "5": "deleted",
              "6": "definitively deleted", "7": "cancelled (duplicate)"}
REGISTER_STATUS = {"1": "unknown", "2": "entered", "3": "not entered"}  # commercial register and VAT register
REGISTER_ENTRY_STATUS = {"1": "active", "2": "deleted", "3": "provisional"}
LEGAL_FORMS = {"0106": "Aktiengesellschaft (AG)", "0107": "Gesellschaft mit beschränkter Haftung (GmbH)"}
_LIQUIDATION_RE = re.compile(r"\b(in|en) liquida(tion|zione)\b", re.I)

_GET = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:uid="http://www.uid.admin.ch/xmlns/uid-wse" xmlns:ech="http://www.ech.ch/xmlns/eCH-0097/5">'
        '<s:Body><uid:GetByUID><uid:uid><ech:uidOrganisationIdCategorie>CHE</ech:uidOrganisationIdCategorie>'
        '<ech:uidOrganisationId>{digits}</ech:uidOrganisationId></uid:uid></uid:GetByUID></s:Body></s:Envelope>')
_SEARCH = ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:uid="http://www.uid.admin.ch/xmlns/uid-wse" xmlns:v5="http://www.uid.admin.ch/xmlns/uid-wse/5">'
           '<s:Body><uid:Search><uid:searchParameters><v5:uidEntitySearchParameters>'
           '<v5:organisationName>{name}</v5:organisationName></v5:uidEntitySearchParameters></uid:searchParameters>'
           '</uid:Search></s:Body></s:Envelope>')


def soap_post(action, body, retries=1):
    """POST a SOAP request to the UID service and return the reply. A SOAP fault (HTTP 500) is not retried."""
    for attempt in range(retries + 1):
        request = urllib.request.Request(UID_WSE, data=body.encode("utf-8"), headers={
            "User-Agent": "muckraker", "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f'"{UID_ACTION}{action}"'})
        try:
            with urllib.request.urlopen(request, timeout=60) as r:
                return common.decode_body(common.read_body(r, False))
        except urllib.error.HTTPError as e:
            if e.code == 500:
                fault = re.search(r"<faultstring[^>]*>([^<]*)", common.decode_body(e.read()))
                raise common.FetchError(f"UID service fault: {fault.group(1) if fault else 'HTTP 500'}") from e
            if e.code in (429, 502, 503, 504) and attempt < retries:
                time.sleep(20)
                continue
            raise common.FetchError(f"HTTP {e.code} for {UID_WSE}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < retries:
                time.sleep(5)
                continue
            raise common.FetchError(f"{type(e).__name__} for {UID_WSE}") from e


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _find(el, name):
    """The first descendant with this local name (the reply mixes eight eCH namespaces)."""
    return next((e for e in el.iter() if _local(e.tag) == name), None)


def _text(el, name):
    e = _find(el, name) if el is not None else None
    return e.text.strip() if e is not None and e.text and e.text.strip() else None


def format_uid(digits):
    return f"CHE-{digits[:3]}.{digits[3:6]}.{digits[6:]}"


def parse_organisation(item):
    """One organisationType (GetByUID) or search result item as a flat dict."""
    ident = _find(item, "organisationIdentification")
    digits = _text(_find(ident, "uid"), "uidOrganisationId")
    other = _find(ident, "OtherOrganisationId")
    address = _find(item, "address")
    uidreg, hr, vat = (_find(item, n) for n in ("uidregInformation", "commercialRegisterInformation",
                                               "vatRegisterInformation"))
    legal_form = _text(ident, "legalForm")
    street = " ".join(x for x in (_text(address, "street"), _text(address, "houseNumber")) if x)
    town = " ".join(x for x in (_text(address, "swissZipCode") or _text(address, "foreignZipCode"),
                                _text(address, "town")) if x)
    return {
        "uid": format_uid(digits) if digits else None,
        "name": _text(ident, "organisationName"),
        "legal_name": _text(ident, "organisationLegalName"),
        "name_translations": _text(hr, "commercialRegisterNameTranslation"),
        "legal_form_code": legal_form,
        "legal_form": LEGAL_FORMS.get(legal_form),
        "commercial_register_id": _text(other, "organisationId") if _text(other, "organisationIdCategory") == "CH.HR"
        else None,
        "address": ", ".join(x for x in (street, town, _text(address, "countryIdISO2")) if x) or None,
        "canton": _text(address, "cantonAbbreviation"),
        "uid_status": UID_STATUS.get(_text(uidreg, "uidregStatusEnterpriseDetail")),
        "uid_liquidation_date": _text(uidreg, "uidregLiquidationDate"),
        "commercial_register": REGISTER_STATUS.get(_text(hr, "commercialRegisterStatus")),
        "commercial_register_entry": REGISTER_ENTRY_STATUS.get(_text(hr, "commercialRegisterEntryStatus")),
        "commercial_register_entry_date": _text(hr, "commercialRegisterEntryDate"),
        "commercial_register_liquidation_date": _text(hr, "commercialRegisterLiquidationDate"),
        "vat": REGISTER_STATUS.get(_text(vat, "vatStatus")),
        "vat_entry_date": _text(vat, "vatEntryDate"),
        "vat_liquidation_date": _text(vat, "vatLiquidationDate"),
        "rating": _text(item, "rating"),
    }


def flags(org):
    """Major: deleted from the UID or commercial register, a liquidation date, or "in Liquidation" in the name.
    Review: a provisional entry."""
    out = []
    if org["uid_status"] in ("deleted", "definitively deleted", "cancelled (duplicate)"):
        out.append(("major", f"UID register status: {org['uid_status']}"))
    if org["commercial_register_entry"] == "deleted":
        out.append(("major", "deleted from the commercial register"))
    if org["commercial_register_liquidation_date"]:
        out.append(("major", f"commercial register liquidation date {org['commercial_register_liquidation_date']}"))
    if _LIQUIDATION_RE.search(org["name"] or ""):
        out.append(("major", "the name says the company is in liquidation"))
    if "provisional" in (org["uid_status"], org["commercial_register_entry"]):
        out.append(("review", "provisional entry: the UID or commercial register has not confirmed it yet"))
    if org["vat_liquidation_date"]:
        out.append(("review", f"VAT registration ended {org['vat_liquidation_date']}"))
    return out


def extract_url(org):
    """The cantonal commercial register excerpt (a JavaServer Faces page: a browser tool, not scripts)."""
    if org.get("canton") and org.get("uid"):
        return f"https://{org['canton'].lower()}.chregister.ch/cr-portal/auszug/auszug.xhtml?uid={org['uid']}"
    return None


def search(name, post):
    root = ET.fromstring(post("Search", _SEARCH.format(name=escape(name))))
    return [parse_organisation(i) for i in root.iter() if _local(i.tag) == "uidEntitySearchResultItem"]


def chz_report(query, siblings=True, poster=None, sleep=time.sleep):
    """A Swiss company's UID register entry: names, legal form, address, UID, commercial register and VAT
    status, with flags for a deleted or liquidating company; with `siblings`, every entity whose name shares a
    distinctive word, including foreign group companies registered for Swiss VAT."""
    post = poster or soap_post
    m = _UID_RE.search(query)
    if not m:
        try:
            hits = search(query, post)
        except (common.FetchError, ET.ParseError) as e:
            yield {"type": "chz_unavailable", "part": "search", "error": str(e)}
            return
        for h in hits:
            yield {"type": "chz_candidate", **{k: h[k] for k in ("uid", "name", "address", "uid_status", "rating")},
                   "url": UID_DETAIL + h["uid"] if h["uid"] else None}
        yield {"type": "chz_summary", "candidates": len(hits),
               "note": "run again with the company's UID (CHE-xxx.xxx.xxx) for its profile"}
        return
    digits = "".join(m.groups())
    try:
        root = ET.fromstring(post("GetByUID", _GET.format(digits=digits)))
    except (common.FetchError, ET.ParseError) as e:
        yield {"type": "chz_unavailable", "part": "profile", "uid": format_uid(digits), "error": str(e)}
        return
    item = _find(root, "organisationType")
    if item is None:
        yield {"type": "chz_unavailable", "part": "profile", "uid": format_uid(digits), "error": "no entry returned"}
        return
    org = parse_organisation(item)
    org.pop("rating")
    url = UID_DETAIL + org["uid"]
    yield {"type": "chz_profile", **org, "url": url, "excerpt_url": extract_url(org),
           "note": "officers, capital, auditor and history are in the cantonal excerpt (excerpt_url, a browser "
                   "tool; tick 'with deleted entries'); notices are in the SOGC"}
    found = flags(org)
    for severity, flag in found:
        yield {"type": "chz_flag", "severity": severity, "flag": flag, "url": url}
    sibling_count = 0
    if siblings:
        words = gleif.distinctive_words(org["name"] or "")
        if words:
            sleep(CHZ_PAUSE)
            try:
                hits = search(" ".join(sorted(words, key=len, reverse=True)[:1]), post)
            except (common.FetchError, ET.ParseError) as e:
                yield {"type": "chz_unavailable", "part": "siblings", "error": str(e)}
                hits = []
            for h in hits:
                if h["uid"] == org["uid"] or not words & gleif.distinctive_words(h["name"] or ""):
                    continue
                sibling_count += 1
                foreign = re.search(r",\s*([^,/]+)/([A-Z]{2})$", h["name"] or "")
                yield {"type": "chz_sibling", **{k: h[k] for k in ("uid", "name", "legal_form_code", "address",
                                                                   "uid_status", "commercial_register", "vat")},
                       "foreign_seat": f"{foreign.group(1)}, {foreign.group(2)}" if foreign else None,
                       "url": UID_DETAIL + h["uid"] if h["uid"] else None}
    yield {"type": "chz_summary", "uid": org["uid"], "name": org["name"], "flags": len(found),
           "siblings": sibling_count if siblings else None}
