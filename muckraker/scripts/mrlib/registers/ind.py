"""India: the Insolvency and Bankruptcy Board's public announcements (corporate insolvency, liquidation and
voluntary liquidation) and SEBI's enforcement orders, both searched by name. The Ministry of Corporate Affairs'
register refuses fetch tools, and the free copies of it (Tofler, Falcon Ebiz) forbid automated access in their
terms, so there is no profile here."""

import html
import re
import urllib.parse
from .. import common, gleif


IBBI = "https://ibbi.gov.in/public-announcement?title={name}"
SEBI = ("https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=2&ssid=0&smid=0&search={name}")
_NO_DATE = "01-01-1970"  # IBBI shows this for an announcement with no date
_FORM_WORDS = {"private", "pvt", "public", "opc"}  # Indian legal-form words beside gleif's


def _cell(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_ibbi(page):
    """The public announcements table: type, announcement and last-submission dates, debtor, applicant,
    insolvency professional, PDF link, remarks."""
    rows = []
    body = re.search(r"(?is)<tbody>(.*?)</tbody>", page)
    for tr in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", body.group(1) if body else ""):
        tr = re.sub(r"(?s)<!--.*?-->", "", tr)  # a commented-out address cell
        cells = re.findall(r"(?is)<td[^>]*>(.*?)</td>", tr)
        if len(cells) < 8:
            continue
        pdf = re.search(r"""href=["']?([^"'\s>]+)""", cells[6])
        dates = [None if _cell(c) in ("", _NO_DATE) else _cell(c) for c in cells[1:3]]
        rows.append({"announcement": _cell(cells[0]), "date": dates[0], "last_date_of_submission": dates[1],
                     "corporate_debtor": _cell(cells[3]), "applicant": _cell(cells[4]) or None,
                     "insolvency_professional": _cell(cells[5]) or None,
                     "pdf": html.unescape(pdf.group(1)) if pdf else None, "remarks": _cell(cells[7]) or None})
    return rows


def parse_sebi(page):
    """SEBI's enforcement orders listing: date, title, order page."""
    rows = []
    for tr in re.findall(r"(?is)<tr role='row'[^>]*>(.*?)</tr>", page):
        date = re.search(r"(?is)<td[^>]*>(.*?)</td>", tr)
        link = re.search(r"""(?is)<a href="([^"]+)"[^>]*>(.*?)</a>""", tr)
        if date and link:
            rows.append({"date": _cell(date.group(1)), "title": _cell(link.group(2)), "order": html.unescape(link.group(1))})
    return rows


def _names(text, words):
    """True when every distinctive word of the searched name is a whole word of `text`."""
    return bool(words) and words <= gleif.distinctive_words(text or "") - _FORM_WORDS


def ind_report(names, fetcher=None):
    """IBBI announcements and SEBI orders for each name (a company's current and former names)."""
    get = fetcher or (lambda u: common.fetch(u, None))
    counts = {"debtor": 0, "applicant": 0, "sebi_orders": 0}
    more_pages, seen = [], set()
    for name in names:
        words = gleif.distinctive_words(name) - _FORM_WORDS
        url = IBBI.format(name=urllib.parse.quote(name))
        try:
            page = get(url)
            if re.search(r"[?&]page=\d", page):
                more_pages.append(url)
            for r in parse_ibbi(page):
                role = ("debtor" if _names(r["corporate_debtor"], words)
                        else "applicant" if _names(r["applicant"], words) else None)
                key = (role, r["announcement"], r["date"], r["corporate_debtor"], r["pdf"])
                if not role or key in seen:
                    continue
                seen.add(key)
                counts[role] += 1
                yield {"type": "ind_ibbi_announcement", "role": role, **{k: v for k, v in r.items() if v}, "url": url}
                if role == "debtor":
                    yield {"type": "ind_flag", "severity": "major", "flag": r["announcement"],
                           "rule": "IBBI lists a public announcement with the company as the corporate debtor: a "
                                   "corporate insolvency resolution process, liquidation or voluntary liquidation",
                           "quote": " ".join(filter(None, (r["announcement"], r["date"], r["corporate_debtor"]))),
                           "url": url}
        except common.FetchError as e:
            yield {"type": "ind_unavailable", "part": "IBBI public announcements", "error": str(e), "url": url}
        url = SEBI.format(name=urllib.parse.quote(name))
        try:
            for r in parse_sebi(get(url)):
                if _names(r["title"], words) and r["order"] not in seen:
                    seen.add(r["order"])
                    counts["sebi_orders"] += 1
                    yield {"type": "ind_sebi_order", **r, "url": url}
        except common.FetchError as e:
            yield {"type": "ind_unavailable", "part": "SEBI enforcement orders", "error": str(e), "url": url}
    yield {"type": "ind_summary", "names": names, **counts, "more_pages": more_pages or None,
           "note": "a company named only as the applicant started another company's insolvency as its creditor, "
                   "which is a fact, not a red flag. Read each SEBI order before using it: an order in the matter of "
                   "the company may be a settlement, or against someone else. more_pages lists searches with "
                   "results past the first page, read only the first. Not covered: the MCA register and its "
                   "copies, NCLT case search, courts, RBI, CCI and the FSSAI register (see india.md)"}
