"""Offline tests for mr.py parsers, run with: python -m unittest muckraker/scripts/test_mr.py"""

import base64
import contextlib
import datetime as dt
import gzip
import io
import json
import os
import pathlib
import re
import struct
import sys
import tempfile
import time
import unittest
import urllib.parse
import urllib.request
import zipfile
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import mr  # noqa: E402
from mrlib import common, documents, gleif, registers, screening, sec, uk, us, verify, web  # noqa: E402
from mrlib.registers import au, br, ca, chz, dk, es, fi, fr, hk, ie, il, ind, lu, mx, no, sg, vat  # noqa: E402

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


class IxbrlHoldings(unittest.TestCase):
    def setUp(self):
        self.doc = fixture("bdc_schedule.htm")

    def test_loan_values_scale_and_mark(self):
        rows = sec.parse_ixbrl_holdings(self.doc, ["veracode"])
        latest = next(r for r in rows if r["as_of"] == "2026-09-30")
        self.assertEqual(latest["principal"], 8448000)
        self.assertEqual(latest["fair_value"], 1812096)
        self.assertEqual(latest["mark"], 21.4)
        self.assertEqual(latest["interest_rate"], 8.67)
        self.assertEqual(latest["spread"], 4.75)
        self.assertEqual(latest["maturity"], "5/2/2029")
        earlier = next(r for r in rows if r["as_of"] == "2025-12-31")
        self.assertEqual(earlier["mark"], 65.4)

    def test_flagged_footnotes_attach_to_their_row_only(self):
        rows = {r["as_of"]: r for r in sec.parse_ixbrl_holdings(self.doc, ["veracode"])}
        self.assertEqual(rows["2026-09-30"]["flagged_footnotes"],
                         ["Loan was on non-accrual status as of September 30, 2026."])
        self.assertNotIn("flagged_footnotes", rows["2025-12-31"])  # footnote is linked to the 2026 fact only

    def test_thousands_scale_and_duration_facts_merge(self):
        rows = sec.parse_ixbrl_holdings(self.doc, ["TA Aggregator"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cost"], 5249000)
        self.assertEqual(rows[0]["fair_value"], 1050000)
        self.assertEqual(rows[0]["maturity"], "n/a")  # from the duration context
        self.assertNotIn("mark", rows[0])  # no principal on an equity stake

    def test_negative_fair_value_gets_note_not_mark(self):
        rows = sec.parse_ixbrl_holdings(self.doc, ["revolving"])
        self.assertEqual(rows[0]["fair_value"], -2031000)
        self.assertNotIn("mark", rows[0])
        self.assertTrue(any("unfunded" in n for n in rows[0]["notes"]))

    def test_revolver_and_joint_venture_notes(self):
        self.assertEqual(sec.holding_notes("Acme | First lien senior secured revolving loan", 61.4), [sec.REVOLVER_NOTE])
        self.assertEqual(sec.holding_notes("Acme Purchaser, Inc. | Emerald JV LP", 21.5), [sec.JV_NOTE])
        self.assertEqual(sec.holding_notes("Acme First Lien Term Loan", 21.4), [])

    def test_other_borrowers_ignored(self):
        names = {r["identifier"] for r in sec.parse_ixbrl_holdings(self.doc, ["veracode", "mitnick"])}
        self.assertFalse(any("Red Planet" in n for n in names))


class NportHoldings(unittest.TestCase):
    def test_matching_holding_with_mark(self):
        rows = sec.parse_nport_holdings(fixture("nport.xml"), ["Mitnick"])
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["fund"], "Columbia Floating Rate Fund")
        self.assertEqual(r["as_of"], "2026-07-31")
        self.assertEqual(r["mark"], 30.1)
        self.assertEqual(r["isDefault"], "N")
        self.assertEqual(r["maturityDt"], "2029-05-02")

    def test_quote_keeps_values_as_written(self):
        r = sec.parse_nport_holdings(fixture("nport.xml"), ["Mitnick"])[0]
        self.assertIn("<balance>1162621.57000000</balance> <valUSD>350449.02000000</valUSD>", r["quote"])
        self.assertTrue(r["quote"].startswith("<name>"))
        self.assertNotIn("value_per_share", r)  # a loan (units PA), not shares

    def test_share_holding_gets_value_per_share(self):
        doc = fixture("nport.xml").replace("<units>PA</units>", "<units>NS</units>")
        r = sec.parse_nport_holdings(doc, ["Mitnick"])[0]
        self.assertEqual(r["value_per_share"], round(350449.02 / 1162621.57, 4))


class TableRows(unittest.TestCase):
    def test_keeps_holding_rows_only(self):
        rows = sec.parse_table_rows(fixture("table_rows.htm"), ["mitnick"])
        self.assertEqual(len(rows), 1)
        self.assertIn("5,194,288", rows[0]["row"])
        self.assertNotIn("$", rows[0]["row"].split(" | "))
        self.assertEqual(rows[0]["header"], "Borrower | Rate | Maturity | Principal | Value")


class CompanyFacts(unittest.TestCase):
    def test_full_year_values_latest_filing_wins(self):
        rows = list(sec.parse_companyfacts(json.loads(fixture("companyfacts.json")), years=5))
        by_year = {r["period_end"]: r for r in rows}
        self.assertEqual(by_year["2025-12-31"]["figures"], {"revenue": 1200, "cash": 40})
        # the 2024 revenue restated in the 2026 filing replaces the original, and the
        # quarter-length value filed with the same 10-K is ignored
        self.assertEqual(by_year["2024-12-31"]["figures"]["revenue"], 1010)
        self.assertEqual(rows[0]["period_end"], "2025-12-31")


class Search(unittest.TestCase):
    def test_hits_and_filing_choice(self):
        hits = list(sec.parse_search_hits(json.loads(fixture("search.json"))))
        self.assertEqual(hits[0]["url"], "https://www.sec.gov/Archives/edgar/data/1812554/000181255426000060/ocicslf-09302026.htm")
        chosen, notes = sec.choose_filings(hits, per_filer=2)
        accessions = [h["accession"] for h in chosen]
        # both documents of the latest filing, plus the filing closest to a year earlier
        self.assertEqual(accessions.count("0001812554-26-000060"), 2)
        self.assertIn("0001812554-25-000070", accessions)
        self.assertNotIn("0001812554-26-000040", accessions)
        self.assertEqual(notes, [])

    @staticmethod
    def hit(cik, acc, filed, name):
        return {"type": "search_hit", "filer": "Trust", "cik": cik, "form": "NPORT-P", "filed": filed,
                "period_ending": None, "accession": acc, "url": f"https://www.sec.gov/{acc}/{name}"}

    def test_trust_funds_compared_fund_with_fund(self):
        # one trust files a separate N-PORT per fund, a few days apart
        hits = [self.hit("1", "a1", "2026-10-29", "x.xml"), self.hit("1", "a2", "2026-10-27", "y.xml"),
                self.hit("1", "b1", "2025-10-30", "x.xml"), self.hit("1", "b2", "2025-10-28", "y.xml")]
        chosen, notes = sec.choose_filings(hits, per_filer=2)
        self.assertEqual(sorted(h["accession"] for h in chosen), ["a1", "a2", "b1", "b2"])

    def test_no_year_earlier_filing_is_reported_not_substituted(self):
        hits = [self.hit("2", "a", "2026-08-25", "x.xml"), self.hit("2", "b", "2026-05-26", "x.xml")]
        chosen, notes = sec.choose_filings(hits, per_filer=2)
        self.assertEqual([h["accession"] for h in chosen], ["a"])
        self.assertEqual(notes[0]["type"], "no_earlier_filing")

    def test_search_summary_flags_truncation(self):
        data = json.loads(fixture("search.json"))
        original = common.fetch
        common.fetch = lambda url, ua: json.dumps(data)
        try:
            hits, summary = sec.edgar_search("x", [], None, None, "ua", 2)
        finally:
            common.fetch = original
        self.assertEqual(len(hits), 2)
        self.assertEqual(summary["total"], 3)
        self.assertTrue(summary["truncated"])


class QuoteCheck(unittest.TestCase):
    def run_check(self, page, quote):
        original, out = common.fetch_bytes, []
        common.fetch_bytes, emit = (lambda url, ua: page.encode("utf-8")), common.emit
        common.emit = out.append
        try:
            no.quote_check("https://example.test/doc", quote, None, 20)
        finally:
            common.fetch_bytes, common.emit = original, emit
        return out[0]["found"]

    def test_nport_quote_with_tags_matches(self):
        page = fixture("nport.xml")
        self.assertTrue(self.run_check(page, "<name>MITNICK CORPORATE PURCHASER INC</name> <balance>1162621.57000000</balance>"))
        self.assertFalse(self.run_check(page, "<name>MITNICK CORPORATE PURCHASER INC</name> <balance>999</balance>"))

    def test_table_quote_matches_cell_by_cell(self):
        page = fixture("table_rows.htm")
        self.assertTrue(self.run_check(page, "Mitnick Corporate Purchaser, Inc. (e)(f) | 3M SOFR + 4.75%, 0.50% Floor | 5/3/2029"))


class VerifyReport(unittest.TestCase):
    PAGES = {
        "https://example.test/rating": "<h1>Acme Parent L.P. Downgraded To &#39;CCC&#39; From &#39;CCC+&#39;</h1>",
        "https://example.test/schedule": "<table><tr><td>Acme Purchaser, Inc. (6)</td><td>First Lien</td>"
                                         "<td>8,448,000</td><td>1,812,096</td></tr></table>",
        "https://example.test/nport.xml": "<invstOrSec><name>ACME PURCHASER INC</name><lei>X</lei>"
                                          "<balance>1162621.57</balance></invstOrSec>",
    }

    def fetcher(self, url):
        if url in self.PAGES:
            return self.PAGES[url]
        raise common.FetchError(f"HTTP 403 for {url}")

    def test_parses_only_red_flags_section(self):
        flags = verify.parse_red_flags(fixture("report.md"))
        self.assertEqual(len(flags), 6)
        self.assertEqual(flags[0]["title"], "Downgrade to CCC.")
        self.assertEqual(flags[1]["urls"], ["https://example.test/schedule"])
        self.assertTrue(flags[2]["quote"].startswith("<name>"))
        self.assertEqual(flags[3]["quote"], "Jane Doe serves as Acme’s Interim Chief Executive Officer.")
        self.assertIsNone(flags[5]["quote"])

    def test_results(self):
        path = str(FIXTURES / "report.md")
        records = list(verify.verify_reports([path], None, fetcher=self.fetcher))
        results = [r["result"] for r in records if r["type"] == "red_flag_check"]
        self.assertEqual(results, ["confirmed", "confirmed", "confirmed", "unreachable", "not_found", "no_quote"])
        summary = records[-1]
        self.assertEqual((summary["confirmed"], summary["not_found"], summary["unreachable"], summary["no_quote"]), (3, 1, 1, 1))

    def test_each_page_fetched_once(self):
        calls = []

        def counting(url):
            calls.append(url)
            return self.fetcher(url)
        list(verify.verify_reports([str(FIXTURES / "report.md")], None, fetcher=counting))
        self.assertEqual(calls.count("https://example.test/schedule"), 1)

    def test_soft_hyphens_ignored(self):
        page = common.text_of("<p>ter&shy;mi&shy;na&shy;tion: 09/05/2023 · liq­ui­da­tion: voluntaria</p>").lower()
        self.assertGreaterEqual(no.find_quote(page, "Termination: 09/05/2023 · Liquidation: Voluntaria")[0], 0)


class Gleif(unittest.TestCase):
    @staticmethod
    def record(lei, name, jurisdiction):
        return {"attributes": {"lei": lei, "entity": {"legalName": {"name": name}, "jurisdiction": jurisdiction,
                                                      "legalAddress": {"city": "X", "country": jurisdiction[:2]}},
                               "registration": {"status": "ISSUED"}}}

    def fetcher(self, routes):
        def get(url):
            path = url[len(gleif.GLEIF):]
            for prefix, body in routes.items():
                if path.split("?")[0] == prefix:
                    return json.dumps(body)
            raise common.FetchError(f"HTTP 404 for {url}")
        return get

    def test_chain_offshore_flag_and_children(self):
        child = self.record("CHILD000000000000001", "Acme Ltd", "GB")
        parent = self.record("PARENT00000000000002", "Acme Holdings", "KY")
        sub = self.record("SUB00000000000000003", "Acme GmbH", "DE")
        routes = {
            "/lei-records/CHILD000000000000001": {"data": child},
            "/lei-records/CHILD000000000000001/direct-parent": {"data": parent},
            "/lei-records/PARENT00000000000002/direct-parent-reporting-exception":
                {"data": {"attributes": {"reason": "NATURAL_PERSONS"}}},
            "/lei-records/CHILD000000000000001/direct-children": {"data": [sub], "meta": {"pagination": {"lastPage": 1}}},
            "/lei-records/CHILD000000000000001/ultimate-children": {"data": [sub], "meta": {"pagination": {"lastPage": 1}}},
        }
        out = list(gleif.gleif_report("CHILD000000000000001", fetcher=self.fetcher(routes)))
        types = [r["type"] for r in out]
        self.assertEqual(types, ["gleif_entity", "gleif_parent", "gleif_chain_end", "gleif_flag", "gleif_child", "gleif_summary"])
        self.assertEqual(out[2]["exception_reason"], "NATURAL_PERSONS")
        self.assertEqual(out[3]["country_name"], "Cayman Islands")
        self.assertEqual(out[-1]["child_countries_outside_us_uk"], ["DE"])

    def test_no_parent_reports_exception(self):
        routes = {
            "/lei-records/SOLO0000000000000001": {"data": self.record("SOLO0000000000000001", "Solo Inc", "US-DE")},
            "/lei-records/SOLO0000000000000001/direct-parent-reporting-exception":
                {"data": {"attributes": {"reason": "NATURAL_PERSONS"}}},
            "/lei-records/SOLO0000000000000001/ultimate-parent-reporting-exception":
                {"data": {"attributes": {"reason": "NATURAL_PERSONS"}}},
        }
        out = list(gleif.gleif_report("SOLO0000000000000001", fetcher=self.fetcher(routes)))
        self.assertIn({"type": "gleif_no_ultimate_parent", "exception_reason": "NATURAL_PERSONS"}, out)
        self.assertEqual(out[-1]["parents"], 0)


class RowQuotes(unittest.TestCase):
    def test_loan_row_carries_page_text_quote_with_figures(self):
        rows = sec.parse_ixbrl_holdings(fixture("bdc_schedule.htm"), ["veracode"])
        latest = next(r for r in rows if r["as_of"] == "2026-09-30")
        self.assertTrue(latest["quote"].startswith("Veracode | 8.67"))
        self.assertTrue(latest["quote"].endswith("8,448,000 | 8,431,553 | 1,812,096"))
        # the quote is found on the page the way verify-report searches it
        page = common.text_of(fixture("bdc_schedule.htm")).lower()
        self.assertGreaterEqual(no.find_quote(page, latest["quote"])[0], 0)

    def test_hidden_fact_gets_no_quote(self):
        doc = ('<ix:header><ix:hidden><ix:nonFraction contextRef="C" name="us-gaap:InvestmentOwnedAtFairValue" '
               'decimals="0">5</ix:nonFraction></ix:hidden></ix:header><table><tr><td>Acme</td></tr></table>')
        self.assertIsNone(sec.enclosing_row(doc, doc.find("<ix:nonFraction")))


class TableRowHeaderAndDate(unittest.TestCase):
    DOC = ("<p>Schedule of Investments as of December 31, 2025</p><p>Schedule of Investments as of "
           "September 30, 2026</p><table><tr><td>Interest</td></tr>"
           "<tr><td>Company</td><td>Investment</td><td>Interest</td><td>Par</td><td>Fair Value</td></tr>"
           "<tr><td>Mitnick Corporate Purchaser, Inc.(6)</td><td>First lien senior secured loan</td>"
           "<td>S+ 4.75%</td><td>2,957</td><td>575</td></tr></table>")

    def test_header_skips_one_word_heading_row_and_date_comes_from_heading(self):
        rows = sec.parse_table_rows(self.DOC, ["mitnick"])
        self.assertEqual(rows[0]["header"], "Company | Investment | Interest | Par | Fair Value")
        self.assertEqual(rows[0]["table_date"], "2026-09-30")


class FundTrend(unittest.TestCase):
    @staticmethod
    def row(fund, as_of):
        return {"filer": "SEI Trust", "cik": "939934", "fund": fund, "as_of": as_of}

    def test_fund_without_its_own_earlier_point_is_reported(self):
        holdings = [self.row("SIIT High Yield Bond Fund", "2026-08-31"),
                    self.row("SIIT Opportunistic Income Fund", "2025-08-31"),
                    self.row("SIIT Core Fund", "2026-08-31"), self.row("SIIT Core Fund", "2025-08-31")]
        notes = sec.fund_trend_notes(holdings, per_filer=2)
        self.assertEqual([n["fund"] for n in notes], ["SIIT High Yield Bond Fund"])  # the exited fund is not a gap

    def test_renamed_fund_matched_by_series_id(self):
        holdings = [{**self.row("NYLIM Floating Rate Fund", "2026-07-31"), "series_id": "S1"},
                    {**self.row("NYLI Floating Rate Fund", "2025-07-31"), "series_id": "S1"}]
        self.assertEqual(sec.fund_trend_notes(holdings, per_filer=2), [])

    def test_closed_end_fund_renamed_and_to_ampersand(self):
        # closed-end funds file no series id; BlackRock renamed "and" to "&" between filings
        holdings = [self.row("BlackRock Science & Technology Term Trust", "2026-06-30"),
                    self.row("BlackRock Science and Technology Term Trust", "2025-06-30")]
        self.assertEqual(sec.fund_trend_notes(holdings, per_filer=2), [])

    def test_mark_change_per_share_line(self):
        def line(fund, as_of, shares, value):
            return {**self.row(fund, as_of), "name": "SNYK LIMITED", "balance": shares, "url": as_of,
                    "value_per_share": round(value / shares, 4)}
        holdings = [line("BST & Co", "2026-06-30", 1267643.0, 3422636.1),
                    line("BST & Co", "2026-06-30", 2663936.0, 7192627.2),
                    line("BST and Co", "2025-06-30", 2663936.0, 15397550.08),
                    line("BST and Co", "2025-06-30", 1267643.0, 7326976.54)]
        changes = sorted(sec.fund_mark_changes(holdings), key=lambda c: c["shares"])
        self.assertEqual([(c["shares"], c["from_per_share"], c["to_per_share"], c["change_pct"]) for c in changes],
                         [(1267643.0, 5.78, 2.7, -53.3), (2663936.0, 5.78, 2.7, -53.3)])
        self.assertEqual(changes[0]["from_as_of"], "2025-06-30")


class MarksOutput(unittest.TestCase):
    def test_no_holdings_found_cites_the_searches(self):
        out, saved = [], (sec.edgar_search, common.emit)
        sec.edgar_search = lambda *a: ([], {"type": "search_summary", "truncated": False, "total": 0})
        common.emit = out.append
        try:
            sec.marks(["Sanity"], "ua", "2025-08-25", 2, 20)
        finally:
            sec.edgar_search, common.emit = saved
        none = next(r for r in out if r["type"] == "no_holdings_found")
        self.assertEqual(len(none["urls"]), 2)  # lender forms and fund forms
        self.assertTrue(none["urls"][0].startswith("https://www.sec.gov/edgar/search/#/q=%22Sanity%22"))
        self.assertIn("forms=10-K%2C10-Q", none["urls"][0])

    def test_trend_notes_only_for_holders(self):
        hits = [{"type": "search_hit", "filer": f, "cik": c, "form": "10-Q", "filed": "2026-08-07",
                 "period_ending": "2026-06-30", "accession": c, "url": f"https://www.sec.gov/{c}/doc.htm"}
                for f, c in (("Holder BDC", "1"), ("Customer Co", "2"))]
        docs = {"https://www.sec.gov/1/doc.htm": fixture("table_rows.htm"),
                "https://www.sec.gov/2/doc.htm": "<p>Our customers include Mitnick.</p>"}
        out, saved = [], (sec.edgar_search, common.fetch, common.emit)
        sec.edgar_search = lambda *a: (hits if a[1] == ["10-K", "10-Q"] else [],
                                      {"type": "search_summary", "truncated": False})
        common.fetch, common.emit = (lambda url, ua: docs[url]), out.append
        try:
            sec.marks(["Mitnick"], "ua", "2025-08-01", 2, 20)
        finally:
            sec.edgar_search, common.fetch, common.emit = saved
        no_earlier = [r["filer"] for r in out if r["type"] == "no_earlier_filing"]
        self.assertEqual(no_earlier, ["Holder BDC"])

    def test_skip_seen_end_to_end(self):
        # a second run appending to the first run's file prints nothing it already has
        hits = [{"type": "search_hit", "filer": "Holder BDC", "cik": "1", "form": "10-Q", "filed": "2026-08-07",
                 "period_ending": "2026-06-30", "accession": "1", "url": "https://www.sec.gov/1/doc.htm"}]
        saved = (sec.edgar_search, common.fetch, common.emit)
        sec.edgar_search = lambda *a: (hits if a[1] == ["10-K", "10-Q"] else [],
                                      {"type": "search_summary", "truncated": False})
        common.fetch = lambda url, ua: fixture("table_rows.htm")
        try:
            first, second = [], []
            common.emit = first.append
            sec.marks(["Mitnick"], "ua", "2025-08-01", 2, 20)
            seen = {sec.record_key(r) for r in first}
            common.emit = second.append
            sec.marks(["Mitnick"], "ua", "2025-08-01", 2, 20, False, seen)
        finally:
            sec.edgar_search, common.fetch, common.emit = saved
        self.assertTrue(any(r["type"] == "table_row" for r in first))
        self.assertFalse(any(r["type"] == "table_row" for r in second))
        self.assertEqual(next(r for r in second if r["type"] == "already_seen")["skipped"], 1)

    def test_broader_alias_in_same_run_covers_longer_ones(self):
        searched, out, saved = [], [], (sec.edgar_search, common.emit)

        def search(alias, forms, *a):
            searched.append(alias)
            return [], {"type": "search_summary", "truncated": alias == "Falcon"}
        sec.edgar_search, common.emit = search, out.append
        try:
            sec.marks(["Snyk Limited", "Snyk", "Snyk, Inc.", "Falcon Purchaser", "Falcon"], "ua", "2025-08-01", 2, 20)
        finally:
            sec.edgar_search, common.emit = saved
        # "Falcon" was cut short, so the longer Falcon name still gets its own search
        self.assertEqual(sorted(set(searched)), ["Falcon", "Falcon Purchaser", "Snyk"])
        self.assertEqual(sorted((r["alias"], r["covered_by"]) for r in out if r["type"] == "already_searched"),
                         [("Snyk Limited", "Snyk"), ("Snyk, Inc.", "Snyk")])


    def test_skip_seen_skips_covered_aliases(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "marks.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "marks_search", "aliases": ["Veracode", "Mitnick"]}) + chr(10))
            out, saved = [], common.emit
            common.emit = out.append
            try:
                left = sec.skip_covered(["Mitnick Corp. Purchaser, Inc.", "Mitnickson Holdings"],
                                       sec.load_searched(path))
            finally:
                common.emit = saved
        self.assertEqual(left, ["Mitnickson Holdings"])
        self.assertEqual([(r["alias"], r["covered_by"]) for r in out],
                         [("Mitnick Corp. Purchaser, Inc.", "Mitnick")])


class GleifNoMatch(unittest.TestCase):
    def test_no_candidate_is_reported(self):
        out = list(gleif.gleif_search("Mitnick Parent", 10, fetcher=lambda url: json.dumps({"data": []})))
        self.assertEqual([r["type"] for r in out], ["gleif_no_match"])
        self.assertEqual(out[0]["query"], "Mitnick Parent")


class VerifyWarnings(unittest.TestCase):
    def test_short_and_repeated_quotes_warn(self):
        page = "veracode first lien 8.69% veracode first lien 8.67%"
        self.assertEqual(len(verify.quote_warnings(page, "Veracode", "veracode")), 2)
        self.assertEqual(verify.quote_warnings(page, "Veracode first lien 8.67%", "veracode first lien 8.67%"), [])

    def test_missing_url_counted_as_no_url(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write('## Red flags\n\n1. **Fund mark.** Quote: "<name>ACME</name> <balance>1</balance>"\n')
        try:
            records = list(verify.verify_reports([f.name], None, fetcher=lambda u: ""))
        finally:
            pathlib.Path(f.name).unlink()
        self.assertEqual(records[0]["result"], "no_url")
        self.assertEqual((records[-1]["no_url"], records[-1]["no_quote"]), (1, 0))


class CompaniesHouseLateFilings(unittest.TestCase):
    def test_officer_psc_and_confirmation_windows(self):
        tm01 = {"type": "TM01", "date": "2026-11-17", "action_date": "2026-10-15"}
        self.assertEqual(uk.late_filing(tm01, "ltd")["days_late"], 19)
        on_time = {"type": "AP01", "date": "2026-01-10", "action_date": "2025-12-29"}
        self.assertIsNone(uk.late_filing(on_time, "ltd"))
        psc = {"type": "PSC01", "date": "2024-05-09", "action_date": "2024-04-12"}  # 27 days: within 28
        self.assertIsNone(uk.late_filing(psc, "ltd"))
        cs = {"type": "CS01", "date": "2026-04-28", "action_date": "2026-04-09"}
        self.assertEqual(uk.late_filing(cs, "ltd")["days_late"], 5)

    def test_accounts_deadline_by_company_type(self):
        aa = {"type": "AA", "date": "2024-10-31", "description_values": {"made_up_date": "2023-12-31"}}
        self.assertEqual(uk.late_filing(aa, "ltd")["due"], "2024-09-30")
        self.assertEqual(uk.late_filing(aa, "plc")["due"], "2024-06-30")
        early = {"type": "AA", "date": "2024-09-15", "description_values": {"made_up_date": "2023-12-31"}}
        self.assertIsNone(uk.late_filing(early, "ltd"))
        amended = {"type": "AAMD", "date": "2022-02-04", "description_values": {"made_up_date": "2020-12-31"}}
        self.assertIsNone(uk.late_filing(amended, "ltd"))

    def test_report_from_api(self):
        api = {
            "/company/01234567": {"company_name": "ACME LTD", "company_status": "active", "type": "ltd",
                                  "accounts": {"overdue": True}, "confirmation_statement": {"overdue": False},
                                  "has_charges": False, "has_insolvency_history": False},
            "/company/01234567/officers": {"items": [
                {"name": "DOE, Jane", "officer_role": "director", "appointed_on": "2026-01-02",
                 "date_of_birth": {"month": 1, "year": 1970}, "address": {"premises": "1"}}]},
            "/company/01234567/persons-with-significant-control": {"items": []},
            "/company/01234567/persons-with-significant-control-statements": {"items": [
                {"statement": "no-individual-or-entity-with-signficant-control", "notified_on": "2020-01-01"}]},
            "/company/01234567/filing-history": {"total_count": 3, "items": [
                {"type": "GAZ1", "date": "2026-10-01", "category": "gazette", "transaction_id": "t1",
                 "description": "gazette-notice-compulsory"},
                {"type": "TM01", "date": "2026-09-30", "action_date": "2026-08-01", "transaction_id": "t2",
                 "description": "termination-director"},
                {"type": "AP01", "date": "2026-01-05", "action_date": "2026-01-02", "transaction_id": "t3",
                 "description": "appoint-director"}]},
        }

        def fake(url, accept=None):
            path = url[len(uk.CH_API):].split("?")[0]
            if path in api:
                return json.dumps(api[path])
            raise common.FetchError(f"HTTP 404 for {url}")
        api["/company/01234567/persons-with-significant-control-statements"]["items"].append(
            dict(api["/company/01234567/persons-with-significant-control-statements"]["items"][0]))  # duplicate
        api["/company/01234567/filing-history"]["items"].append(  # details change dated on the appointment day
            {"type": "CH01", "date": "2026-06-01", "action_date": "2026-01-02", "transaction_id": "t4",
             "description": "change-person-director"})
        api["/company/01234567/filing-history"]["total_count"] = 4
        out = list(uk.ch_report("01234567", uk.CompaniesHouse(None, fetcher=fake),
                                today=dt.date(2026, 11, 22), list_filings=2))
        self.assertEqual(sum(1 for r in out if r["type"] == "ch_psc_statement"), 1)
        gazette = next(r for r in out if r.get("flag") == "gazette notice")
        self.assertEqual(gazette["quote"], "01 Oct 2026 GAZ1")
        self.assertTrue(gazette["url"].endswith("/filing-history?page=1"))
        flags = [r["flag"] for r in out if r["type"] == "ch_flag"]
        self.assertEqual(flags, ["accounts overdue", "gazette notice", "late filing"])
        officer = next(r for r in out if r["type"] == "ch_officer")
        self.assertNotIn("date_of_birth", officer)  # people only in their company roles
        self.assertNotIn("address", officer)
        self.assertEqual(sum(1 for r in out if r["type"] == "ch_filing"), 2)  # listed, though all 4 were checked
        self.assertEqual(out[-1]["filings_read"], 4)

    def test_charges_read_even_when_profile_says_none(self):
        api = {
            "/company/09677925": {"company_name": "S LTD", "type": "ltd", "accounts": {}, "confirmation_statement": {},
                                  "has_charges": False},
            "/company/09677925/charges": {"items": [
                {"status": "outstanding", "created_on": "2026-04-14", "charge_code": "096779250007",
                 "persons_entitled": [{"name": "HSBC Bank USA, National Association"}]}]},
        }

        def fake(url, accept=None):
            path = url[len(uk.CH_API):].split("?")[0]
            if path in api:
                return json.dumps(api[path])
            raise common.FetchError(f"HTTP 404 for {url}")
        charges = [r for r in uk.ch_report("09677925", uk.CompaniesHouse(None, fetcher=fake)) if r["type"] == "ch_charge"]
        self.assertEqual([c["persons_entitled"] for c in charges], [["HSBC Bank USA, National Association"]])

    def test_late_accounts_note_possible_extension(self):
        api = {
            "/company/07654321": {"company_name": "B LTD", "type": "ltd", "accounts": {}, "confirmation_statement": {}},
            "/company/07654321/filing-history": {"total_count": 2, "items": [
                {"type": "AA", "date": "2024-12-20", "transaction_id": "a", "description_values": {"made_up_date": "2023-12-31"}},
                {"type": "AA01", "date": "2024-03-01", "transaction_id": "b", "description": "change-account-reference-date"}]},
        }

        def fake(url, accept=None):
            path = url[len(uk.CH_API):].split("?")[0]
            if path in api:
                return json.dumps(api[path])
            raise common.FetchError(f"HTTP 404 for {url}")
        flag = next(r for r in uk.ch_report("07654321", uk.CompaniesHouse(None, fetcher=fake)) if r.get("flag") == "late accounts")
        self.assertIn("2024-03-01", flag["possible_extension"])
        self.assertNotIn("COVID", flag["possible_extension"])

    def test_covid_extension_hint(self):
        self.assertIn("automatic", uk.covid_extension(dt.date(2020, 9, 30)))
        self.assertIn("on application", uk.covid_extension(dt.date(2021, 9, 30)))
        self.assertIsNone(uk.covid_extension(dt.date(2022, 9, 30)))
        self.assertIsNone(uk.covid_extension(dt.date(2019, 9, 30)))


def g4(bits):
    """Bytes from a string of CCITT bits, padded to whole bytes."""
    bits += "0" * (-len(bits) % 8)
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


# 8 pixels wide: row 1 is horizontal mode (white 2, black 3) then V0; row 2 copies it with V0 x3;
# row 3 is pass mode then V0, so all white; then EOFB.
G4_SAMPLE = g4("001" + "0111" + "10" + "1" + "111" + "0001" + "1" + "000000000001" * 2)


class PageImages(unittest.TestCase):
    def test_g4_decode(self):
        self.assertEqual(list(documents.g4_rows(G4_SAMPLE, 8, 3)), [[2, 5, 8], [2, 5, 8], [8]])
        with self.assertRaises(ValueError):
            list(documents.g4_rows(G4_SAMPLE, 8, 4))  # EOFB before the fourth row

    def test_png_rows(self):
        png = documents.png_1bit(documents.g4_rows(G4_SAMPLE, 8, 3), 8, 3)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        idat = png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]
        self.assertEqual(zlib.decompress(idat), b"\x00\xc7\x00\xc7\x00\xff")  # 1 is white

    def test_scanned_pdf_pages(self):
        pdf = (b"%PDF-1.1\n4 0 obj\n<< /Type /XObject /Subtype /Image /Width 8 /Height 3 /Length 5 0 R "
               b"/Filter /CCITTFaxDecode /DecodeParms << /K -1 /Columns 8 /Rows 3 >> >>\nstream\n" + G4_SAMPLE +
               b"\nendstream\nendobj\n5 0 obj\n%d\nendobj\n6 0 obj\n<< /Subtype /Image /Width 1 /Height 1 "
               b"/Filter /JPXDecode /Length 1 >>\nstream\nx\nendstream\nendobj\n" % len(G4_SAMPLE))
        with tempfile.TemporaryDirectory() as tmp:
            out = list(documents.page_images(pdf, tmp))
            self.assertEqual([r["type"] for r in out],
                             ["uk_accounts_page", "uk_accounts_page_unsupported", "uk_accounts_pages"])
            with open(out[0]["path"], "rb") as f:
                self.assertTrue(f.read().startswith(b"\x89PNG"))
            self.assertEqual(out[-1]["images"], 2)
            self.assertEqual((out[0]["width"], out[0]["height"]), (8, 3))
            self.assertEqual(len(list(documents.page_images(pdf, tmp, documents.parse_pages("2")))), 2)
            halved = next(documents.page_images(pdf, tmp, scale=2))  # the record gives the saved size
            with open(halved["path"], "rb") as f:
                saved = struct.unpack(">II", f.read(24)[16:24])
            self.assertEqual((halved["width"], halved["height"]), saved)
            self.assertEqual(saved, (4, 2))
        self.assertEqual(documents.parse_pages("1-3, 7"), {1, 2, 3, 7})

    def test_oversized_image_is_refused(self):
        # A few bytes of "V0" codes claiming 100000 x 100000 pixels must not build a 1.25 GB bitmap.
        with self.assertRaises(ValueError):
            documents.png_1bit(documents.g4_rows(g4("1" * 64), 100000, 100000), 100000, 100000)
        pdf = (b"1 0 obj\n<< /Subtype /Image /Width 100000 /Height 100000 /Length 8 /Filter /CCITTFaxDecode "
               b"/DecodeParms << /K -1 >> >>\nstream\n" + g4("1" * 64) + b"\nendstream\nendobj\n")
        with tempfile.TemporaryDirectory() as tmp:
            out = list(documents.page_images(pdf, tmp))
        self.assertEqual([r["type"] for r in out], ["error", "uk_accounts_pages"])

    def test_flate_1bit_pages(self):
        # Brønnøysund's accounts copies: 1-bit DeviceGray bitmaps under FlateDecode, 0 is black
        bitmap = bytes([0b00111000, 0xFF, 0b11000111])  # 8 x 3: one black run per row except the middle
        data = zlib.compress(bitmap)
        pdf = (b"%%PDF-1.4\n1 0 obj\n<< /Type /XObject /Subtype /Image /Filter /FlateDecode /BitsPerComponent 1 "
               b"/Width 8 /Height 3 /ColorSpace /DeviceGray /Length %d >>\nstream\n" % len(data) + data
               + b"\nendstream\nendobj\n")
        with tempfile.TemporaryDirectory() as tmp:
            [page, summary] = list(documents.page_images(pdf, tmp))
            self.assertEqual((page["type"], summary["written"]), ("uk_accounts_page", 1))
            with open(page["path"], "rb") as f:
                png = f.read()
        idat = png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]
        self.assertEqual(zlib.decompress(idat), b"\x00" + bitmap[:1] + b"\x00\xff\x00" + bitmap[2:])  # PNG: 1 is white
        with self.assertRaises(ValueError):  # data shorter than the claimed size
            list(documents.flate_1bit_rows(b"\x00", 8, 3))


class UkAccounts(unittest.TestCase):
    def test_entity_totals_texts_and_signs(self):
        figures, texts = uk.parse_uk_ixbrl(fixture("uk_accounts.xhtml"))
        y25 = figures["2025-12-31"]
        self.assertEqual(y25["turnover"], 10578415)  # not the US segment's 999
        self.assertEqual(y25["employees"], 53)  # after a self-closing text fact
        self.assertEqual(y25["cash"], 1435903)
        # printed 613,886 but tagged sign="-": the printed sign wins and the mismatch is reported
        self.assertEqual(y25["operating_cash_flow"], 613886)
        self.assertEqual(y25["sign_mismatch"], ["operating_cash_flow"])
        self.assertEqual(y25["director_remuneration"], 0)  # a dash for zero is not a mismatch
        y24 = figures["2024-12-31"]
        self.assertEqual(y24["operating_cash_flow"], -92485)  # printed in brackets, tagged positive
        self.assertEqual(y24["sign_mismatch"], ["operating_cash_flow"])
        self.assertEqual(y24["employees"], 63)
        self.assertEqual(texts["going_concern_basis"], "true")
        self.assertEqual(texts["auditor"], "Zome (Statutory Auditor)")
        self.assertNotIn("audited", texts)  # the self-closing fact has no value

    def test_notes_sentences(self):
        notes = uk.extract_notes(fixture("uk_accounts.xhtml"))
        parent = " ".join(notes["parent_and_control"])
        self.assertIn("Mitnick Corporate Holdco, Inc", parent)
        self.assertIn("Mitnick Parent LP", parent)
        self.assertIn("confirmed its support", notes["going_concern"][0])
        self.assertIn("no subsequent events", " ".join(notes["events_after_year_end"]))

    def test_older_accounts_fill_gaps_newer_ones_lack(self):
        newer = '<xbrli:context id="a"><xbrli:period><xbrli:instant>2023-12-31</xbrli:instant></xbrli:period></xbrli:context>' \
                '<ix:nonFraction contextRef="a" name="c:NetAssetsLiabilities" decimals="0">3,359,475</ix:nonFraction>'
        older = fixture("uk_accounts.xhtml").replace("2025", "2023").replace("2024", "2022")
        docs = {"m1": newer, "m2": older}
        filings = {"items": [
            {"type": "AA", "date": "2025-09-12", "transaction_id": "t1", "links": {"document_metadata": "m1"},
             "description_values": {"made_up_date": "2024-12-31"}},
            {"type": "AA", "date": "2024-10-31", "transaction_id": "t2", "links": {"document_metadata": "m2"},
             "description_values": {"made_up_date": "2023-12-31"}}]}

        class FakeCH:
            def get(self, path):
                return filings

            def metadata(self, url):
                return {"resources": {"application/xhtml+xml": {}}}

            def document(self, url, accept):
                return docs[url]
        out = list(uk.uk_accounts("07217991", FakeCH(), sets=2))
        y23 = next(r for r in out if r["type"] == "uk_accounts_year" and r["period_end"] == "2023-12-31")
        self.assertEqual(y23["figures"]["net_assets"], 3359475)  # from the newer filing
        self.assertEqual(y23["figures"]["turnover"], 10578415)  # filled from the older filing
        self.assertEqual(len(y23["sources"]), 2)

    def test_scanned_latest_accounts_are_reported(self):
        filings = {"items": [
            {"type": "AA", "date": "2026-09-30", "transaction_id": "t0", "links": {"document_metadata": "m0"},
             "description_values": {"made_up_date": "2025-12-31"}},
            {"type": "AA", "date": "2019-09-30", "transaction_id": "t1", "links": {"document_metadata": "m1"},
             "description_values": {"made_up_date": "2018-12-31"}}]}

        class FakeCH:
            def get(self, path):
                return filings

            def metadata(self, url):
                return {"resources": {"application/pdf": {}} if url == "m0" else {"application/xhtml+xml": {}}}

            def document(self, url, accept):
                return fixture("uk_accounts.xhtml")
        out = list(uk.uk_accounts("09677925", FakeCH()))
        types = [r["type"] for r in out]
        self.assertLess(types.index("uk_accounts_latest_scanned"), types.index("uk_accounts_notes"))
        r = next(r for r in out if r["type"] == "uk_accounts_latest_scanned")
        self.assertEqual((r["scanned_made_up_dates"], r["notes_from"]), (["2025-12-31"], "2018-12-31"))

    def test_reference_date_change_is_not_accounts(self):
        # AA01 sits in the accounts category but changes the accounting reference date
        filings = {"items": [
            {"type": "AA01", "date": "2026-05-12", "transaction_id": "t0", "links": {"document_metadata": "m0"},
             "description_values": {"made_up_date": "2027-04-30", "new_date": "2027-01-31"}}]}

        class FakeCH:
            def get(self, path):
                return filings

            def metadata(self, url):
                return {"resources": {"application/pdf": {}}, "pages": 1}
        out = list(uk.uk_accounts("17147597", FakeCH()))
        self.assertEqual([r["type"] for r in out], ["uk_accounts_none"])


class RunSixFixes(unittest.TestCase):
    def test_severity_on_flags(self):
        officer = uk.late_filing({"type": "TM01", "date": "2026-11-17", "action_date": "2026-10-15"}, "ltd")
        accounts = uk.late_filing({"type": "AA", "date": "2024-10-31", "description_values": {"made_up_date": "2023-12-31"}}, "ltd")
        self.assertEqual((officer["severity"], accounts["severity"]), ("minor", "major"))

    def test_auditor_and_type_changes(self):
        used = [  # newest first, as uk_accounts collects them
            {"made_up_date": "2025-12-31", "auditor": "Zome (Statutory Auditor)", "accounts_type": "medium", "url": "u3"},
            {"made_up_date": "2024-12-31", "auditor": "Zome Audit Limited (Statutory Auditor)", "accounts_type": "medium", "url": "u2"},
            {"made_up_date": "2023-12-31", "auditor": "WD Audit Limited (Statutory Auditor)", "accounts_type": "full", "url": "u1"},
        ]
        changes = [(c["change"], c["from"], c["to"]) for c in uk.accounts_changes(used)]
        self.assertEqual(changes, [("auditor", "WD Audit Limited (Statutory Auditor)", "Zome Audit Limited (Statutory Auditor)"),
                                   ("accounts type", "full", "medium")])  # Zome -> Zome is the same firm

    def test_group_balances_note(self):
        doc = "<p>Amounts owed by group undertakings are interest free, unsecured and repayable on demand.</p>"
        self.assertIn("interest free", uk.extract_notes(doc)["group_balances"][0])

    def test_skip_seen_key(self):
        r = {"url": "u", "identifier": "Acme loan", "as_of": "2026-09-30", "mark": 21.4}
        self.assertEqual(sec.record_key(r), sec.record_key(dict(r, mark=99)))  # same holding, same period

    def test_pdf_page_is_no_text_layer(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write('## Red flags\n\n1. **Revoked.** https://example.test/scan.pdf CHECKED: opened\n   Quote: "revoked"\n')
        out = list(verify.verify_reports([f.name], None, fetcher=lambda u: "%PDF-1.4 binary"))
        os.unlink(f.name)
        self.assertEqual(out[0]["result"], "no_text_layer")
        self.assertEqual(out[-1]["no_text_layer"], 1)



class RunSevenFixes(unittest.TestCase):
    @staticmethod
    def loan(fund, as_of, principal, mark, cusip="C1"):
        return {"filer": "UBS Trust", "cik": "946110", "fund": fund, "as_of": as_of, "name": "Mitnick Corporate Purchaser",
                "title": "Term Loan", "cusip": cusip, "balance": principal, "mark": mark, "url": as_of}

    def test_loan_mark_change(self):
        # the fund more than doubled its holding, so principal changes; CUSIP pairs the loan
        holdings = [self.loan("Floating Rate High Income", "2025-07-31", 1000.0, 70.5),
                    self.loan("Floating Rate High Income", "2026-07-31", 2500.0, 31.6)]
        [c] = sec.fund_mark_changes(holdings)
        self.assertEqual((c["from_mark"], c["to_mark"], c["change_points"], c["principal"], c["from_principal"]),
                         (70.5, 31.6, -38.9, 2500.0, 1000.0))

    def test_two_loans_paired_by_cusip(self):
        holdings = [self.loan("F", "2025-07-31", 10.0, 90.0, "TL"), self.loan("F", "2025-07-31", 5.0, 95.0, "RV"),
                    self.loan("F", "2026-07-31", 10.0, 30.0, "TL"), self.loan("F", "2026-07-31", 5.0, 60.0, "RV")]
        got = sorted((c["from_mark"], c["to_mark"]) for c in sec.fund_mark_changes(holdings))
        self.assertEqual(got, [(90.0, 30.0), (95.0, 60.0)])

    def test_nport_distress_flags(self):
        doc = fixture("nport.xml").replace("<isPaidKind>N</isPaidKind>", "<isPaidKind>Y</isPaidKind>", 1)
        rows = sec.parse_nport_holdings(doc, ["Mitnick"])
        self.assertEqual(rows[0]["fund_flags"], ["paid in kind"])
        self.assertNotIn("fund_flags", sec.parse_nport_holdings(fixture("nport.xml"), ["Mitnick"])[0])

    def test_covered_alias_note_names_the_phrase(self):
        out, saved = [], common.emit
        common.emit = out.append
        try:
            sec.skip_covered(["Mitnick Corp"], ["Mitnick"])
        finally:
            common.emit = saved
        self.assertIn('"Mitnick"', out[0]["note"])

    def test_none_then_bullets_is_no_red_flags(self):
        md = "## Red flags\n\nNone.\n\n- No crowdfunding round failed, because none was found.\n\n## Facts\n"
        self.assertEqual(verify.parse_red_flags(md), [])

    def test_bad_form_name_falls_back_to_each_form(self):
        calls, saved = [], common.fetch

        def fake(url, ua):
            forms = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("forms", [""])[0]
            calls.append(forms)
            total = 38 if forms == "DEF 14A" else 0
            hits = [{"_id": "0001-26-000001:p.htm", "_source": {"ciks": ["876167"], "form": "DEF 14A",
                                                                 "file_date": "2026-03-01"}}] if total else []
            return json.dumps({"hits": {"total": {"value": total}, "hits": hits}})
        common.fetch = fake
        try:
            hits, summary = sec.edgar_search("Veracode", ["DEF 14A", "SC 13D"], None, None, "ua", 1)
        finally:
            common.fetch = saved
        self.assertEqual(calls, ["DEF 14A,SC 13D", "DEF 14A", "SC 13D"])
        self.assertEqual((len(hits), summary["total"], summary["forms_with_no_hits"]), (1, 38, ["SC 13D"]))

    def test_cik_rejects_names(self):
        self.assertEqual(common.cik10("CIK1358559"), "0001358559")
        with self.assertRaisesRegex(common.FetchError, "edgar-search"):
            common.cik10("3M Company")

    def test_no_charges_is_reported(self):
        profile = {"company_name": "X LTD", "company_number": "07217991", "type": "ltd", "links": {}}

        class FakeCH:
            def get(self, path):
                return profile if path == "/company/07217991" else None
        out = list(uk.ch_report("07217991", FakeCH(), today=dt.date(2026, 11, 22)))
        self.assertEqual([r["count"] for r in out if r["type"] == "ch_charges"], [0])

    def test_owed_by_named_parent_is_a_group_balance(self):
        doc = "<p>At the year end, £3,240,355 (2024 - £2,572,241) was owed to the Company by Veracode Inc.</p>"
        self.assertIn("3,240,355", uk.extract_notes(doc)["group_balances"][0])


class SnykRunTwoFixes(unittest.TestCase):
    def test_scale_halves_page_and_keeps_thin_strokes(self):
        # 4x2 page: one black pixel at (1, 1) survives a 2x shrink as pixel (0, 0)
        png = documents.png_1bit([[], [1, 2]], 4, 2, scale=2)
        w, h = struct.unpack(">II", png[16:24])
        self.assertEqual((w, h), (2, 1))
        rows = zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8])
        self.assertEqual(rows, b"\x00\x7f")  # filter byte, then 0 (black) and 1 (white) in the top two bits

    def test_scanned_accounts_record_and_dates(self):
        filings = {"items": [
            {"type": "AAMD", "date": "2022-02-04", "transaction_id": "t0", "links": {"document_metadata": "m0"},
             "description_values": {"made_up_date": "2020-12-31"}},
            {"type": "AA", "date": "2022-01-10", "transaction_id": "t1", "links": {"document_metadata": "m1"},
             "description_values": {"made_up_date": "2020-12-31"}},
            {"type": "AA", "date": "2019-09-30", "transaction_id": "t2", "links": {"document_metadata": "m2"},
             "description_values": {"made_up_date": "2018-12-31"}}]}

        class FakeCH:
            def get(self, path):
                return filings

            def metadata(self, url):
                return {"pages": 63, "resources": {"application/pdf": {}}} if url != "m2" \
                    else {"resources": {"application/xhtml+xml": {}}}

            def document(self, url, accept):
                return fixture("uk_accounts.xhtml")
        out = list(uk.uk_accounts("09677925", FakeCH()))
        scans = [r for r in out if r["type"] == "uk_accounts_scanned"]
        self.assertEqual([r["pages"] for r in scans], [63, 63])
        self.assertIn("uk-pages", scans[0]["note"])
        latest = next(r for r in out if r["type"] == "uk_accounts_latest_scanned")
        self.assertEqual(latest["scanned_made_up_dates"], ["2020-12-31"])

    def test_gleif_drops_loose_matches(self):
        def rec(lei, name):
            return {"id": lei, "attributes": {"lei": lei, "entity": {"legalName": {"name": name}, "jurisdiction": "US",
                                                                       "legalAddress": {}, "status": "ACTIVE"},
                                              "registration": {"status": "ISSUED"}}}
        data = {"data": [rec("A" * 20, "SNYK LIMITED"), rec("B" * 20, "PotNetwork Holdings, Inc."),
                         rec("C" * 20, "Rafferty Subaru Inc")]}
        out = list(gleif.gleif_search("Snyk, Inc.", 10, fetcher=lambda path: json.dumps(data)))
        self.assertEqual([r["legal_name"] for r in out], ["SNYK LIMITED"])
        none = list(gleif.gleif_search("Snyk Switzerland AG", 10, fetcher=lambda path: json.dumps({"data": data["data"][1:]})))
        self.assertEqual(none[0]["type"], "gleif_no_match")
        self.assertIn("2 loose matches", none[0]["note"])

    def test_gleif_search_by_registration_number(self):
        seen = []
        rec = {"id": "D" * 20, "attributes": {"lei": "D" * 20, "entity": {
            "legalName": {"name": "Van Luijt Holding B.V."}, "jurisdiction": "NL", "registeredAs": "60994800",
            "legalAddress": {}, "status": "ACTIVE"}, "registration": {"status": "ISSUED"}}}

        def fetcher(path):
            seen.append(path)
            return json.dumps({"data": [rec]})
        out = list(gleif.gleif_search(None, 10, fetcher=fetcher, registered_as="60994800"))
        self.assertIn("filter%5Bentity.registeredAs%5D=60994800", seen[0])
        self.assertEqual(out[0]["registered_as"], "60994800")
        none = list(gleif.gleif_search(None, 10, fetcher=lambda path: json.dumps({"data": []}), registered_as="75231824"))
        self.assertEqual(none[0]["type"], "gleif_no_match")
        self.assertEqual(none[0]["query"], "75231824")

    def test_profile_charges_mismatch(self):
        profile = {"company_name": "X LTD", "company_number": "09677925", "type": "ltd", "has_charges": False,
                   "links": {}}
        charges = {"items": [{"status": "outstanding", "persons_entitled": [{"name": "J.P. Morgan"}]}]}

        class FakeCH:
            def get(self, path):
                return profile if path == "/company/09677925" else charges if "/charges" in path else None
        out = list(uk.ch_report("09677925", FakeCH(), today=dt.date(2026, 11, 22)))
        mismatch = [r for r in out if r["type"] == "ch_profile_mismatch"]
        self.assertEqual([(r["field"], r["register_count"]) for r in mismatch], [("has_charges", 1)])

    def test_run_folder_skips_files_without_source_line(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("press.md", "SOURCE: Press\nSTATUS: FOUND\n"), ("entity.md", "# Entity\n"),
                               ("dossier.md", "SOURCE: x\n")):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(text)
            self.assertEqual([os.path.basename(x) for x in verify.report_paths([d])], ["press.md"])

    def test_mark_change_says_how_lines_were_paired(self):
        def line(as_of, shares, value):
            return {"filer": "T", "cik": "1", "fund": "F", "as_of": as_of, "name": "SNYK", "balance": shares,
                    "url": as_of, "value_per_share": value}
        [c] = sec.fund_mark_changes([line("2025-06-30", 10.0, 5.0), line("2026-06-30", 10.0, 2.0)])
        self.assertEqual(c["paired_by"], "share_count")
        [c] = sec.fund_mark_changes([line("2025-06-30", 10.0, 5.0), line("2026-06-30", 12.0, 2.0)])
        self.assertEqual(c["paired_by"], "only_line")

    def test_mark_change_lists_the_quarters_between(self):
        def line(as_of, value):
            return {"filer": "T", "cik": "1", "fund": "F", "as_of": as_of, "name": "AIVEN", "balance": 10.0,
                    "url": as_of, "value_per_share": value}
        [c] = sec.fund_mark_changes([line("2025-06-30", 50.65), line("2026-03-31", 50.0), line("2026-06-30", 12.2)])
        self.assertEqual([p["value"] for p in c["path"]], [50.65, 50.0, 12.2])
        [c] = sec.fund_mark_changes([line("2025-06-30", 50.65), line("2026-06-30", 12.2)])
        self.assertNotIn("path", c)


def tiny_text_pdf():
    """A one-page PDF like Companies House's electronic forms: a subset font whose
    two-byte glyph codes only make sense through its ToUnicode map, one glyph per Td."""
    cmap = (b"begincmap 1 begincodespacerange <0000> <FFFF> endcodespacerange "
            b"2 beginbfchar <0001> <0053> <0002> <0048> endbfchar "
            b"1 beginbfrange <0003> <0004> <0030> endbfrange endcmap")
    content = zlib.compress(b"BT /F1 12 Tf 0 0 Td <0001> Tj 8 0 Td <0002> Tj 8 0 Td [<0003> -500 <0004>] TJ "
                               b"0 -14 Td <0002> Tj ET")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type0 /ToUnicode 6 0 R >>",
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"]
    return b"%PDF-1.7\n" + b"".join(b"%d 0 obj\n" % (i + 1) + o + b"\nendobj\n" for i, o in enumerate(objs))


class AikidoRunFixes(unittest.TestCase):
    def test_pdf_text_through_tounicode(self):
        blocks = documents.pdf_text(tiny_text_pdf())
        self.assertEqual(blocks, ["SH0 1\nH"])

    def test_pdf_text_records_and_scan(self):
        [r] = documents.pdf_text_records(tiny_text_pdf(), "f.pdf")
        self.assertEqual(r["type"], "pdf_text")
        [r] = documents.pdf_text_records(b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj", "scan.pdf")
        self.assertEqual(r["type"], "pdf_no_text")

    def test_pdf_decompression_total_is_capped(self):
        # many small streams that each inflate well under the per-stream cap
        bomb = zlib.compress(b"\0" * 1_000_000)
        objs = b"".join(b"%d 0 obj\n<< /Filter /FlateDecode >>\nstream\n" % i + bomb + b"\nendstream\nendobj\n"
                        for i in range(1, 30))
        saved = documents.MAX_PDF_DECODED
        documents.MAX_PDF_DECODED = 10_000_000
        try:
            with self.assertRaises(ValueError):
                documents.pdf_text(b"%PDF-1.7\n" + objs)
        finally:
            documents.MAX_PDF_DECODED = saved

    def test_long_digit_run_tokenizes_quickly(self):
        start = time.monotonic()
        documents.pdf_content_text(b"BT " + b"1" * 200000 + b" ET")
        self.assertLess(time.monotonic() - start, 2)

    def test_uk_pages_points_to_pdf_text(self):
        with tempfile.TemporaryDirectory() as d:
            out = list(documents.page_images(tiny_text_pdf(), d))
        self.assertIn("pdf-text", out[-1]["note"])

    def test_skip_seen_covers_only_from_searched_aliases(self):
        # round 1 skipped "Aikido Security" (covered by "Aikido"), so round 2 must name "Aikido"
        out, saved = [], (sec.edgar_search, common.emit)
        sec.edgar_search = lambda *a: ([], {"type": "search_summary", "truncated": False})
        common.emit = out.append
        try:
            sec.marks(["Aikido Security", "Aikido"], "ua", "2025-08-01", 2, 20)
        finally:
            sec.edgar_search, common.emit = saved
        search = next(r for r in out if r["type"] == "marks_search")
        self.assertEqual(search["searched"], ["Aikido"])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "marks.jsonl")
            with open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps(search) + chr(10))
            self.assertEqual(sec.covering_alias("Aikido Security Corp", sec.load_searched(path)), "Aikido")

def bodacc_notice(family, date, **fields):
    return {"id": "X" + date, "dateparution": date, "familleavis": family,
            **{k: json.dumps(v) if isinstance(v, dict) else v for k, v in fields.items()}}


def capital_person(amount, administration=None):
    p = {"personne": {"capital": {"montantCapital": amount, "devise": "EUR"}}}
    if administration:
        p["personne"]["administration"] = administration
    return p


class FranceRunFixes(unittest.TestCase):
    def fr(self, notices, finances=None, today=dt.date(2026, 11, 22)):
        company = {"siren": "123456789", "nom_complet": "ACME", "etat_administratif": "A",
                   "date_creation": "2017-11-20", "finances": finances,
                   "dirigeants": [{"nom": "DUPONT", "prenoms": "JEAN", "qualite": "Président de SAS"}]}

        def fetcher(url):
            if url.startswith(fr.FR_SEARCH):
                return json.dumps({"results": [company]})
            return json.dumps({"total_count": len(notices), "results": notices})
        return list(fr.fr_report("123456789", fetcher, today))

    def test_missing_accounts_years_are_flagged(self):
        dpc = {"dateCloture": "2019-12-31", "typeDepot": "Comptes annuels et rapports",
               "descriptif": "déclaration de confidentialité ... article L. 232-25."}
        out = self.fr([bodacc_notice("dpc", "2020-10-01", depot=dpc)])
        filed = next(r for r in out if r["type"] == "fr_accounts_filed")
        self.assertTrue(filed["confidential"])
        gaps = [r["year_end"] for r in out if r["type"] == "fr_flag"]
        self.assertEqual(gaps, ["2020-12-31", "2021-12-31", "2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"])

    def test_year_not_yet_due_is_not_flagged(self):
        dpc = {"dateCloture": "2024-12-31", "typeDepot": "Comptes annuels"}
        out = self.fr([bodacc_notice("dpc", "2025-07-01", depot=dpc)], today=dt.date(2026, 8, 1))
        self.assertFalse([r for r in out if r["type"] == "fr_flag"])

    def test_unpublished_finances_said_explicitly(self):
        out = self.fr([])
        fin = next(r for r in out if r["type"] == "fr_finances")
        self.assertFalse(fin["published"])
        self.assertIn("L. 232-25", fin["note"])
        self.assertEqual(next(r for r in out if r["type"] == "fr_officer")["name"], "JEAN DUPONT")

    def test_capital_and_officer_changes(self):
        out = self.fr([
            bodacc_notice("modification", "2022-04-28", modificationsgenerales={"descriptif": "modification survenue sur le capital (augmentation)"},
                          listepersonnes=capital_person("2523.61")),
            bodacc_notice("modification", "2023-03-30", modificationsgenerales={"descriptif": "modification survenue sur le capital (diminution)"},
                          listepersonnes=capital_person("2389.51")),
            # filed the same day, still showing the old capital
            bodacc_notice("modification", "2023-03-30", modificationsgenerales={"descriptif": "modification survenue sur l'administration"},
                          listepersonnes=capital_person("2523.61", "Directeur général partant : Thomas")),
            bodacc_notice("modification", "2024-04-14", modificationsgenerales={"descriptif": "modification survenue sur le capital (augmentation)"},
                          listepersonnes=capital_person("2391.39")),
        ])
        caps = [(r["direction"], r["previous_capital_eur"], r["capital_eur"]) for r in out if r["type"] == "fr_capital"]
        self.assertEqual(caps, [("increase", None, 2523.61), ("reduction", 2523.61, 2389.51), ("increase", 2389.51, 2391.39)])
        self.assertEqual(next(r for r in out if r["type"] == "fr_officer_change")["quote"], "Directeur général partant : Thomas")

    def test_insolvency_notice(self):
        j = {"nature": "Jugement d'ouverture de liquidation judiciaire", "date": "2026-11-05", "complementJugement": "..."}
        out = self.fr([bodacc_notice("collective", "2026-11-20", jugement=j, tribunal="Greffe de Sedan")])
        r = next(r for r in out if r["type"] == "fr_insolvency")
        self.assertEqual((r["nature"], r["judgment_date"]), (j["nature"], "2026-11-05"))

    def test_quote_check_matches_escaped_json(self):
        inner = json.dumps({"personne": {"administration": "Directeur général partant : Thomas"}})
        body = json.dumps({"results": [{"listepersonnes": inner}]})  # ensure_ascii: \\u00e9 twice over
        self.assertIn("\\\\u00e9", body)
        page = no.searchable_text(body).lower()
        self.assertGreaterEqual(no.find_quote(page, "Directeur général partant : Thomas")[0], 0)



def fake_ch(api):
    def fake(url, accept=None):
        path = url[len(uk.CH_API):].split("?")[0]
        if path in api:
            return json.dumps(api[path])
        raise common.FetchError(f"HTTP 404 for {url}")
    return uk.CompaniesHouse(None, fetcher=fake)


OVERSEAS = {"company_name": "N8N GMBH", "company_status": "active", "type": "oversea-company",
            "date_of_creation": "2025-05-01", "accounts": {"next_made_up_to": "2026-05-31"},
            "foreign_company_details": {"accounting_requirement": {
                "foreign_account_type": "accounting-requirements-of-originating-country-do-not-apply"}}}


class GermanyRunFixes(unittest.TestCase):
    def test_overseas_establishment_and_late_registration(self):
        ch = fake_ch({"/company/FC043684": OVERSEAS,
                      "/company/FC043684/uk-establishments": {"items": [
                          {"company_number": "BR028805", "company_name": "N8N GMBH - UK ESTABLISHMENT",
                           "company_status": "open", "locality": "London"}]},
                      "/company/FC043684/filing-history": {"total_count": 1, "items": [
                          {"type": "OSIN01", "date": "2026-10-29", "transaction_id": "t1",
                           "description": "register-overseas-company"}]}})
        out = list(uk.ch_report("FC043684", ch, today=dt.date(2026, 11, 22)))
        self.assertEqual(next(r for r in out if r["type"] == "ch_uk_establishment")["branch_number"], "BR028805")
        flag = next(r for r in out if r.get("flag") == "late overseas registration")
        self.assertEqual((flag["severity"], flag["days_late"]), ("minor", 515))
        self.assertEqual(out[-1]["minor_late_filings"], 1)

    def test_overseas_registered_in_time_is_not_flagged(self):
        ch = fake_ch({"/company/FC043684": OVERSEAS, "/company/FC043684/filing-history": {"total_count": 1, "items": [
            {"type": "OSIN01", "date": "2025-05-20", "transaction_id": "t1"}]}})
        out = list(uk.ch_report("FC043684", ch, today=dt.date(2026, 11, 22)))
        self.assertFalse([r for r in out if r["type"] == "ch_flag"])

    def test_overseas_no_accounts_note(self):
        ch = fake_ch({"/company/FC043684": OVERSEAS, "/company/FC043684/filing-history": {"items": []}})
        [r] = uk.uk_accounts("FC043684", ch)
        self.assertIn("13 months", r["note"])
        self.assertNotIn("21 months", r["note"])
        published = dict(OVERSEAS, foreign_company_details={"accounting_requirement": {
            "foreign_account_type": "accounting-requirements-of-originating-country-apply"}})
        self.assertIn("3 months of their publication", uk.uk_no_accounts_note(published))
        self.assertIn("21 months", uk.uk_no_accounts_note({"type": "ltd"}))

    def test_ch_search(self):
        ch = fake_ch({"/search/companies": {"items": [
            {"company_number": "FC043684", "title": "N8N GMBH", "company_type": "oversea-company"}]}})
        out = list(uk.ch_search("n8n", ch))
        self.assertEqual((out[0]["company_number"], out[0]["company_type"]), ("FC043684", "oversea-company"))
        self.assertEqual(out[-1]["results"], 1)


class IrelandRunFixes(unittest.TestCase):
    def ie(self, company, filings, today=dt.date(2026, 11, 22)):
        def fetcher(url):
            if "package_show" in url:
                return json.dumps({"result": {"resources": [
                    {"id": "fs2024", "name": "Financial Statements 2024", "datastore_active": True}]}})
            params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            records = [company] if params["resource_id"][0] == ie.CRO_COMPANIES else filings
            return json.dumps({"result": {"records": records}})
        return list(ie.ie_report("621010", fetcher, today))

    COMPANY = {"company_num": 621010, "company_name": "Tines LIMITED", "company_status": "Normal ",
               "last_ar_date": "2025-09-30T00:00:00", "nard": "2026-09-30T00:00:00"}

    def test_late_return_is_flagged(self):
        late = {"submission_rec_date": "2026-05-28T00:00:00", "submission_eff_date": "2025-09-30T00:00:00",
                "submissions_accounts_to_date": "2025-01-31T00:00:00"}
        on_time = {"submission_rec_date": "2024-11-19T00:00:00", "submission_eff_date": "2024-09-30T00:00:00",
                   "submissions_accounts_to_date": "2024-01-31T00:00:00"}
        out = self.ie(self.COMPANY, [on_time, late])
        flags = [r for r in out if r["type"] == "ie_flag"]
        self.assertEqual([(f["flag"], f["accounts_to"], f["days_late"]) for f in flags],
                         [("late annual return", "2025-01-31", 184)])
        self.assertEqual(out[0]["status"], "Normal")

    def test_overdue_return_and_stale_dataset_note(self):
        overdue = dict(self.COMPANY, last_ar_date="2024-09-30T00:00:00", nard="2025-09-30T00:00:00")
        out = self.ie(overdue, [])
        self.assertEqual(next(r for r in out if r["type"] == "ie_flag")["flag"], "annual return overdue")
        self.assertIn("newer than the latest filing", out[-1]["note"])
        not_yet = self.ie(self.COMPANY, [])  # next return date 2026-09-30, due 2026-11-25
        self.assertFalse([r for r in not_yet if r["type"] == "ie_flag"])

    def test_name_search_escapes_quotes(self):
        seen = []

        def fetcher(url):
            seen.append(urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["sql"][0])
            return json.dumps({"result": {"records": [{"company_num": "1", "company_name": "O'BRIEN LTD"}]}})
        out = list(ie.ie_report("O'Brien%", fetcher))
        self.assertIn("ILIKE 'O''Brien%'", seen[0])
        self.assertEqual(out[0]["type"], "ie_candidate")

    def test_read_timeout_becomes_fetch_error(self):
        def urlopen(request, timeout):
            raise TimeoutError("The read operation timed out")
        original, urllib.request.urlopen = urllib.request.urlopen, urlopen
        out, saved, sleep = [], common.emit, time.sleep
        common.emit, time.sleep = out.append, lambda s: None
        try:
            with self.assertRaises(common.FetchError):
                common.fetch("https://www.businesswire.com/x", None, retries=0)
            no.quote_check("https://www.businesswire.com/x", "anything", None, 50)
        finally:
            urllib.request.urlopen, common.emit, time.sleep = original, saved, sleep
        self.assertIsNone(out[0]["found"])
        self.assertIn("TimeoutError", out[0]["unreachable"])

    def test_lapsed_lei_is_noted(self):
        rec = {"attributes": {"lei": "L1", "entity": {"legalName": {"name": "OLD NAME LTD"}, "jurisdiction": "IE"},
                              "registration": {"status": "LAPSED", "lastUpdateDate": "2026-10-26"}}}

        def get(url):
            path = url[len(gleif.GLEIF):].split("?")[0]
            if path == "/lei-records/L1":
                return json.dumps({"data": rec})
            raise common.FetchError(f"HTTP 404 for {url}")
        out = list(gleif.gleif_report("L1", fetcher=get))
        self.assertEqual(next(r for r in out if r["type"] == "gleif_lapsed")["legal_name"], "OLD NAME LTD")

    def test_psc_statement_against_named_parent(self):
        ch = fake_ch({"/company/16441456/persons-with-significant-control-statements": {"items": [
            {"statement": "no-individual-or-entity-with-signficant-control", "notified_on": "2025-05-08"}]}})
        [r] = uk.psc_parent_mismatch("16441456", ch, ["The immediate parent undertaking is Tines Limited."])
        self.assertEqual(r["severity"], "minor")
        ceased = fake_ch({"/company/1/persons-with-significant-control-statements": {"items": [
            {"statement": "no-individual-or-entity-with-signficant-control", "ceased_on": "2025-06-01"}]}})
        self.assertEqual(list(uk.psc_parent_mismatch("1", ceased, ["parent"])), [])


def tiny_xlsx(rows):
    """An .xlsx with one sheet of inline-number and shared-string cells."""
    import zipfile
    strings, sheet = [], []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in zip("ABCDEFGH", row):
            if isinstance(value, int):
                cells.append(f'<c r="{c}{r}"><v>{value}</v></c>')
            else:
                strings.append(value)
                cells.append(f'<c r="{c}{r}" t="s"><v>{len(strings) - 1}</v></c>')
        sheet.append(f'<row r="{r}">{"".join(cells)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>" + "".join(f"<si><t>{x}</t></si>" for x in strings) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{''.join(sheet)}</sheetData></worksheet>")
    return buf.getvalue()


class OfficersLayoffsHiring(unittest.TestCase):
    def officers_api(self, appointments, disqualified=()):
        return {
            "/company/01234567/officers": {"items": [
                {"name": "DOE, Jane", "officer_role": "director", "date_of_birth": {"month": 6, "year": 1980},
                 "links": {"officer": {"appointments": "/officers/abc/appointments"}}},
                {"name": "ACME SECRETARIES LTD", "officer_role": "corporate-secretary",
                 "links": {"officer": {"appointments": "/officers/sec/appointments"}}}]},
            "/officers/abc/appointments": {"total_results": len(appointments), "items": appointments},
            "/company/09999999": {"has_insolvency_history": True},
            "/company/09999999/insolvency": {"cases": [{"type": "compulsory-liquidation"}]},
            "/company/02222222/insolvency": {"cases": [{"type": "creditors-voluntary-liquidation"}]},
            "/company/04444444": {"has_insolvency_history": True},
            "/company/04444444/insolvency": {"cases": [{"type": "members-voluntary-liquidation"}]},
            "/search/disqualified-officers": {"items": list(disqualified)},
        }

    @staticmethod
    def appt(number, status, appointed_on="2015-01-01"):
        return {"appointed_to": {"company_number": number, "company_name": f"CO {number}", "company_status": status},
                "officer_role": "director", "appointed_on": appointed_on}

    def test_phoenix_pattern_and_privacy(self):
        api = self.officers_api([self.appt("01234567", "active"), self.appt("02222222", "liquidation"),
                                 self.appt("09999999", "dissolved", "2018-05-01"), self.appt("03333333", "active"),
                                 self.appt("04444444", "dissolved")])  # a solvent members' liquidation
        out = list(uk.ch_officers("01234567", fake_ch(api)))
        bad = [r["company_number"] for r in out if r["type"] == "ch_officer_insolvent_company"]
        self.assertEqual(bad, ["02222222", "09999999"])  # the dissolved one had an insolvency
        flag = next(r for r in out if r["type"] == "ch_flag")
        self.assertEqual((flag["flag"], flag["severity"]), ("director of insolvent companies", "major"))
        self.assertEqual(out[-1]["directors"], 1)  # the corporate secretary is skipped
        self.assertNotIn("date_of_birth", json.dumps(out))

    def test_one_insolvency_is_minor_and_disqualification_needs_birth_month(self):
        same = {"title": "Jane DOE", "date_of_birth": "1980-06-03T00:00:00", "description": "Born on 3 June 1980 - Disqualified",
                "links": {"self": "/disqualified-officers/natural/x"}}
        other = dict(same, date_of_birth="1975-02-01T00:00:00")
        api = self.officers_api([self.appt("02222222", "administration")], [other, same])
        flags = [r for r in uk.ch_officers("01234567", fake_ch(api)) if r["type"] == "ch_flag"]
        self.assertEqual([(f["flag"], f["severity"]) for f in flags],
                         [("director of an insolvent company", "minor"), ("disqualified director", "major")])

    def test_warn_california_and_texas(self):
        xlsx = tiny_xlsx([["WARN REPORT"],
                          ["County/Parish", "Notice\nDate", "Processed\nDate", "Effective \nDate", "Company",
                           "Layoff/\nClosure", "No. Of\nEmployees", "Address"],
                          ["San Mateo County", 46199, 46204, 46232, "Acme Robotics, Inc.", "Layoff Permanent", "103", "1 Way"],
                          ["Los Angeles County", 46203, 46204, 46266, "Acme Bakery", "Closure Permanent", "2", "2 St"]])
        tx = [{"job_site_name": "ACME ROBOTICS INC", "notice_date": "2026-06-23T00:00:00.000",
               "layoff_date": "2026-08-21T00:00:00.000", "total_layoff_number": "40", "city_name": "Austin"}]
        out = list(us.warn_report("Acme Robotics Inc", lambda u: xlsx if u == us.CA_WARN else json.dumps(tx).encode()))
        notices = [(r["state"], r["company"], r["notice_date"], r["employees"]) for r in out if r["type"] == "warn_notice"]
        self.assertEqual(notices, [("CA", "Acme Robotics, Inc.", "2026-06-26", 103), ("TX", "ACME ROBOTICS INC", "2026-06-23", 40)])
        self.assertEqual(len(out[-1]["states_searched"]), 2)

    def test_us_states_open_registers(self):
        rows = {
            "colorado": [{"entityid": "2021", "entityname": "Acme Robotics, Inc., Delinquent June 1, 2024", "entitystatus": "Delinquent",
                          "jurisdictonofformation": "DE", "entityformdate": "2021-09-15T00:00:00.000"}],
            "texas": [{"taxpayer_name": "ACME ROBOTICS INC", "taxpayer_number": "32", "right_to_transact_business_code": "U"}],
            "oregon": [{"registry_number": "187", "business_name": "ACME ROBOTICS INC", "jurisdiction": "DE",
                        "associated_name_type": "PRINCIPAL PLACE OF BUSINESS", "city": "BOSTON", "state": "MA"},
                       {"registry_number": "187", "business_name": "ACME ROBOTICS INC",
                        "associated_name_type": "REGISTERED AGENT", "entity_of_record_name": "CSC"}],
            "ct": [],
        }
        urls = []

        def get(url):
            urls.append(url)
            if "data.ny.gov" in url:
                raise common.FetchError("HTTP 503")
            return json.dumps(next(v for k, v in rows.items() if k in url)).encode()
        out = list(us.us_states_report(["Acme Robotics", "O'Neil Labs"], fetcher=get))
        ents = {r["state"]: r for r in out if r["type"] == "us_state_entity"}
        self.assertEqual((ents["CO"]["name"], ents["CO"]["status"]), ("Acme Robotics, Inc.", "Delinquent"))
        self.assertEqual(ents["CO"]["formed_in"], "DE")
        self.assertEqual(ents["TX"]["status"], "not established")
        self.assertEqual([(r["state"], r["severity"]) for r in out if r["type"] == "us_state_flag"], [("CO", "minor")])
        self.assertEqual((ents["OR"]["address"], ents["OR"]["agent"]), ("BOSTON, MA", "CSC"))
        self.assertEqual(sum(r["type"] == "us_state_entity" and r["state"] == "OR" for r in out), 1)
        self.assertEqual([r["state"] for r in out if r["type"] == "us_state_unavailable"], ["NY"])
        self.assertIn("O%27%27NEIL+LABS%25", urls[0])
        self.assertEqual([s["state"] for s in out[-1]["searched"]], ["CO", "TX", "OR", "CT"])

    def test_usaspending_filters_loose_matches_and_totals_by_uei(self):
        calls = []

        def post(path, body):
            calls.append((path, body))
            if path == "/search/spending_over_time/":
                return {"results": [{"time_period": {"fiscal_year": "2025"}, "aggregated_amount": 900.0,
                                     "Contract_Obligations": 800.0, "Grant_Obligations": 100.0, "Loan_Obligations": 0},
                                    {"time_period": {"fiscal_year": "2026"}, "aggregated_amount": -300.0}]}
            if body["filters"]["award_type_codes"] == us.USA_IDV_CODES:
                return {"results": [{"Award ID": "IDIQ1", "Recipient Name": "ACME ROBOTICS INC", "Start Date": "2025-12-29",
                                     "Awarding Sub Agency": "Missile Defense Agency", "generated_internal_id": "CONT_IDV_1"}]}
            group = body["filters"]["award_type_codes"]
            if group == ["A", "B", "C", "D"]:
                return {"results": [
                    {"Award ID": "W1", "Recipient Name": "ACME ROBOTICS INC", "Recipient UEI": "U1", "Award Amount": 750.0,
                     "Awarding Agency": "Department of Defense", "generated_internal_id": "CONT_AWD_W1", "recipient_id": "r1-C"},
                    {"Award ID": "W2", "Recipient Name": "ACMEROBOT HOLDINGS", "Recipient UEI": "U9", "Award Amount": 5.0,
                     "generated_internal_id": "CONT_AWD_W2"}],
                    "page_metadata": {"hasNext": True}}
            if group == ["07", "08"]:
                return {"results": [{"Award ID": "L1", "Recipient Name": "Acme Robotics, Inc.", "Recipient UEI": None,
                                     "Loan Value": 150000.0, "Subsidy Cost": 1000.0, "Issued Date": "2020-05-01",
                                     "Awarding Agency": "Small Business Administration",
                                     "generated_internal_id": "ASST_NON_L1"}]}
            if group == ["02", "03", "04", "05"]:
                raise common.FetchError("HTTP 503")
            return {"results": []}
        out = list(us.usaspending_report(["Acme Robotics"], poster=post, today=dt.date(2026, 11, 24)))
        loan_call = next(b for p, b in calls if b.get("filters", {}).get("award_type_codes") == ["07", "08"])
        self.assertEqual(loan_call["filters"]["time_period"][0]["start_date"], "2020-04-01")
        self.assertEqual(out[-1]["no_uei"], ["Acme Robotics, Inc."])
        self.assertIn("Other Transaction", out[-1]["note"])
        awards = [r for r in out if r["type"] == "usa_award"]
        self.assertEqual([a["award_id"] for a in awards], ["W1", "L1"])
        self.assertEqual(awards[0]["url"], "https://www.usaspending.gov/award/CONT_AWD_W1")
        self.assertEqual((awards[1]["group"], awards[1]["amount"], awards[1]["issued"]), ("loans", 150000.0, "2020-05-01"))
        self.assertEqual([r["group"] for r in out if r["type"] == "usa_unavailable"], ["grants"])
        self.assertEqual(calls[-1][1]["filters"]["recipient_search_text"], ["U1"])
        self.assertEqual(calls[0][1]["filters"]["time_period"][0]["start_date"], "2021-11-25")
        year = next(r for r in out if r["type"] == "usa_year")
        self.assertEqual((year["fiscal_year"], year["contract"], year["grant"]), (2025, 800.0, 100.0))
        summary = out[-1]
        self.assertEqual(summary["agencies"], [{"agency": "Department of Defense", "share": 1.0}])
        self.assertEqual(summary["other_recipients"], ["ACMEROBOT HOLDINGS"])
        self.assertEqual(summary["truncated"], [{"query": "Acme Robotics", "group": "contracts", "pages_read": 1}])
        self.assertEqual(summary["recipients"][0]["page"], "https://www.usaspending.gov/recipient/r1-C/latest")
        self.assertEqual(next(r for r in out if r["type"] == "usa_vehicles")["vehicles"][0]["award_id"], "IDIQ1")
        self.assertEqual(next(r for r in out if r["type"] == "usa_flag")["fiscal_year"], 2026)

    def test_csl_matches_names_and_aliases(self):
        rows = [
            {"source": "Entity List (EL) - Bureau of Industry and Security", "name": "Acme Robotics Co., Ltd.",
             "type": "Entity", "addresses": "Shenzhen, CN", "alt_names": "", "start_date": "2024-05-01"},
            {"source": "Specially Designated Nationals (SDN) - Treasury Department", "name": "Volga Trading LLC",
             "type": "Entity", "alt_names": "ACME ROBOTICS FZE; Volga Trade", "programs": "RUSSIA-EO14024"},
            {"source": "Specially Designated Nationals (SDN) - Treasury Department", "name": "Acme Shipping",
             "type": "Entity", "alt_names": ""},
            {"source": "Non-SDN Chinese Military-Industrial Complex Companies List (CMIC) - Treasury Department",
             "name": "Acme Robotics Holdings", "type": "Entity", "alt_names": "",
             "ids": "Target Type, Private Company; Listing Date (CMIC), 2021-06-03; Effective Date (CMIC), 2021-08-02"},
        ]
        buf = io.StringIO()
        import csv
        w = csv.DictWriter(buf, fieldnames=["source", "name", "type", "programs", "addresses", "alt_names", "start_date", "ids"])
        w.writeheader()
        w.writerows(rows)
        out = list(screening.csl_report(["Acme Robotics Inc"], fetcher=lambda u: buf.getvalue().encode()))
        matches = [r for r in out if r["type"] == "csl_match"]
        self.assertEqual([m["name"] for m in matches], ["Acme Robotics Co., Ltd.", "Volga Trading LLC", "Acme Robotics Holdings"])
        self.assertEqual(matches[2]["start_date"], "2021-06-03")
        self.assertEqual((matches[0]["entity_type"], matches[0]["start_date"]), ("Entity", "2024-05-01"))
        self.assertEqual(matches[1]["alt_names"], ["ACME ROBOTICS FZE", "Volga Trade"])
        self.assertEqual((out[-1]["entries_searched"], out[-1]["matches"]), (4, 3))

    FORM_D = """<?xml version="1.0"?>
<edgarSubmission xmlns="http://www.sec.gov/edgar/formd">
  <primaryIssuer>
    <cik>0001900001</cik><entityName>Acme Robotics, Inc.</entityName>
    <issuerAddress><street1>1 Main St</street1><city>Boston</city><stateOrCountry>MA</stateOrCountry></issuerAddress>
    <jurisdictionOfInc>DELAWARE</jurisdictionOfInc>
    <issuerPreviousNameList><value>Acme Labs Inc.</value></issuerPreviousNameList>
    <edgarPreviousNameList><value>None</value></edgarPreviousNameList>
    <entityType>Corporation</entityType>
    <yearOfInc><withinFiveYears>true</withinFiveYears><value>2021</value></yearOfInc>
  </primaryIssuer>
  <relatedPersonsList>
    <relatedPersonInfo>
      <relatedPersonName><firstName>Jane</firstName><lastName>Doe</lastName></relatedPersonName>
      <relatedPersonAddress><street1>2 Home Rd</street1></relatedPersonAddress>
      <relatedPersonRelationshipList><relationship>Executive Officer</relationship><relationship>Director</relationship></relatedPersonRelationshipList>
      <relationshipClarification>CEO</relationshipClarification>
    </relatedPersonInfo>
  </relatedPersonsList>
  <offeringData>
    <industryGroup><industryGroupType>Other Technology</industryGroupType></industryGroup>
    <issuerSize><revenueRange>Decline to Disclose</revenueRange></issuerSize>
    <federalExemptionsExclusions><item>06b</item></federalExemptionsExclusions>
    <typeOfFiling><newOrAmendment><isAmendment>true</isAmendment></newOrAmendment><dateOfFirstSale><value>2023-03-01</value></dateOfFirstSale></typeOfFiling>
    <typesOfSecuritiesOffered><isEquityType>true</isEquityType><isOptionToAcquireType>false</isOptionToAcquireType></typesOfSecuritiesOffered>
    <offeringSalesAmounts><totalOfferingAmount>Indefinite</totalOfferingAmount><totalAmountSold>25000000</totalAmountSold><totalRemaining>Indefinite</totalRemaining><clarificationOfResponse>Includes $9.6m of SAFEs converted and cancelled.</clarificationOfResponse></offeringSalesAmounts>
    <investors><hasNonAccreditedInvestors>false</hasNonAccreditedInvestors><totalNumberAlreadyInvested>12</totalNumberAlreadyInvested></investors>
  </offeringData>
</edgarSubmission>"""

    def test_footprint_sets_aside_an_earlier_owners_captures(self):
        def get(url):
            if url == web.RDAP_BOOTSTRAP:
                return json.dumps({"services": [[["com"], ["https://rdap.example/"]]]}).encode()
            if "rdap.example" in url:
                return json.dumps({"events": [{"eventAction": "registration", "eventDate": "2018-10-13T00:00:00Z"}]}).encode()
            return json.dumps([["timestamp", "statuscode"], ["20130601000000", "200"], ["20161007000000", "200"],
                               ["20190525000000", "200"]]).encode()
        out = {r["type"]: r for r in web.footprint_report("acme.com", founded=2012, fetcher=get)}
        w = out["footprint_wayback"]
        self.assertEqual((w["first_capture"], w["prior_owner_captures"]["first"], w["prior_owner_captures"]["months"]),
                         ("2019-05-25", "2013-06-01", 2))
        self.assertEqual(out["footprint_flag"]["first_capture"], 2019)  # the 2013 captures no longer hide a padded claim

    def test_formd_parses_issuer_people_and_amounts(self):
        hits = [{"accession": "0001900001-24-000001", "cik": "0001900001", "form": "D/A", "filed": "2024-02-01",
                 "url": "https://www.sec.gov/Archives/edgar/data/1900001/000190000124000001/primary_doc.xml"},
                {"accession": "0001900001-24-000001", "form": "D/A", "filed": "2024-02-01",
                 "url": "https://www.sec.gov/Archives/edgar/data/1900001/000190000124000001/primary_doc.xml"},
                {"accession": "0001900001-23-000009", "cik": "0001900001", "form": "D", "filed": "2023-03-10",
                 "url": "https://www.sec.gov/Archives/edgar/data/1900001/000190000123000009/xslFormDX01/primary_doc.htm"}]
        got = []

        def get(url):
            got.append(url)
            return self.FORM_D
        out = list(sec.formd_report(["Jane Doe"], None, search=lambda q: (hits, {"total": 2, "truncated": False}), get=get))
        filings = [r for r in out if r["type"] == "formd_filing"]
        self.assertEqual(len(filings), 2)
        self.assertEqual(got[1], "https://www.sec.gov/Archives/edgar/data/1900001/000190000123000009/primary_doc.xml")
        f = filings[0]
        self.assertEqual((f["issuer"], f["jurisdiction"], f["year_of_inc"], f["address"]),
                         ("Acme Robotics, Inc.", "DELAWARE", "2021", "Boston, MA"))
        self.assertEqual(f["previous_names"], ["Acme Labs Inc."])
        self.assertEqual(f["related_persons"], [{"name": "Jane Doe", "relationships": ["Executive Officer", "Director"],
                                                 "clarification": "CEO"}])
        self.assertNotIn("Home Rd", json.dumps(f))
        self.assertEqual((f["total_sold"], f["total_offering"], f["investors"]), (25000000.0, "Indefinite", 12))
        self.assertEqual(f["sales_clarification"], "Includes $9.6m of SAFEs converted and cancelled.")
        self.assertEqual((f["amendment"], f["first_sale"], f["securities"], f["pooled_fund"]),
                         (True, "2023-03-01", ["Equity"], False))
        issuer = out[-1]["issuers"][0]
        self.assertEqual((issuer["filings"], issuer["first_filed"], issuer["last_filed"], issuer["people"]),
                         (2, "2023-03-10", "2024-02-01", ["Jane Doe"]))

    def test_formd_searches_form_d_family_and_names_vehicles(self):
        asked = []
        saved = sec.edgar_search
        sec.edgar_search = lambda q, forms, *a: asked.append(forms) or ([], {"total": 0, "truncated": False})
        try:
            out = list(sec.formd_report(["Hermeus"], "ua", get=lambda u: ""))
        finally:
            sec.edgar_search = saved
        self.assertEqual(asked, [["D"]])  # "D,D/A" returns only amendments
        self.assertIn("forms=D&", out[-1]["searched"][0]["url"] + "&")
        doc = self.FORM_D.replace("<entityName>Acme Robotics, Inc.</entityName>",
                                  "<entityName>Acme C a Series of What If Ventures Master LLC</entityName>").replace(
            "<relatedPersonName><firstName>Jane</firstName><lastName>Doe</lastName></relatedPersonName>",
            "<relatedPersonName><firstName>LLC</firstName><lastName>Sydecar</lastName></relatedPersonName>")
        d = sec.parse_form_d(doc)
        self.assertEqual((d["investor_vehicle"], d["pooled_fund"]), (True, False))
        self.assertEqual(d["related_persons"][0]["name"], "Sydecar, LLC")
        d = sec.parse_form_d(self.FORM_D.replace(
            "<firstName>Jane</firstName><lastName>Doe</lastName>",
            "<firstName>-</firstName><lastName>Fundamental Ventures Fund I GP, LLC</lastName>"))
        self.assertEqual(d["related_persons"][0]["name"], "Fundamental Ventures Fund I GP, LLC")
        self.assertFalse(sec.parse_form_d(self.FORM_D)["investor_vehicle"])

    def test_icij_keeps_name_matches_with_node_details(self):
        reply = {"q0": {"result": [
            {"id": "1", "name": "ACME ROBOTICS LIMITED", "description": "Entity node extracted from the Panama Papers data.",
             "types": [{"name": "Entity"}]},
            {"id": "2", "name": "ACME GARDENS, NASSAU", "types": [{"name": "Address"}]},
            {"id": "3", "name": "ROBOTICS HOLDINGS", "types": [{"name": "Entity"}]}]},
            "q1": {"result": [{"id": "1", "name": "ACME ROBOTICS LIMITED", "types": [{"name": "Entity"}]}]}}
        bodies = []
        out = list(screening.icij_report(["Acme Robotics", "Acme Robotics Ltd"], poster=lambda b: bodies.append(b) or reply,
                                  fetcher=lambda u: json.dumps({"properties": {"data_source": "Panama Papers",
                                                                               "country_codes": ["PA"],
                                                                               "incorporation_date": "2009-01-02"}}).encode()))
        nodes = [r for r in out if r["type"] == "icij_node"]
        self.assertEqual([(n["id"], n["query"]) for n in nodes], [("1", ["Acme Robotics", "Acme Robotics Ltd"])])
        self.assertEqual((nodes[0]["leak"], nodes[0]["countries"], nodes[0]["incorporated"]), ("Panama Papers", ["PA"], "2009-01-02"))
        self.assertEqual(out[-1]["loose_results_dropped"], 2)
        self.assertEqual(bodies[0]["queries"]["q1"]["query"], "Acme Robotics Ltd")
        self.assertNotIn("extra_words", nodes[0])
        out = list(screening.icij_report(["Sameer Rao"], poster=lambda b: {"q0": {"result": [
            {"id": "9", "name": "Vuppala Rao - Sameer", "types": [{"name": "Officer"}]}]}},
            fetcher=lambda u: b"{}"))
        self.assertEqual(out[0]["extra_words"], ["vuppala"])

    def test_footprint_linkedin_history_from_wayback_captures(self):
        def page(count=None, visible=None):
            ld = ('<script type="application/ld+json">{"@type":"Organization","numberOfEmployees":{"value":%d,'
                  '"@type":"QuantitativeValue"}}</script>' % count) if count else ""
            seen = "<a>View all %s employees</a>" % visible if visible else ""
            return (ld + "<h1>Acme</h1><p>Burlington, Massachusetts 1,234 followers</p>" + seen +
                    "<dl><dt>Company size</dt><dd>501-1,000 employees</dd><dt>Headquarters</dt>"
                    "<dd>Burlington, Massachusetts</dd><dt>Type</dt><dd>Privately Held</dd>"
                    "<dt>Founded</dt><dd>2006</dd></dl>").encode()
        wall = b"<title>Sign Up | LinkedIn</title><p>Join now to see who you already know</p>"
        cdx = [["timestamp", "original"],
               ["20250310000000", "https://www.linkedin.com/company/acme?trk=b"],  # grouped by variant, not date
               ["20240115000000", "https://www.linkedin.com/company/acme?trk=a"],
               ["20240120000000", "https://www.linkedin.com/company/acme?trk=a"],   # same month: the later one is read
               ["20250601000000", "https://www.linkedin.com/company/acme-foods/"],  # a longer slug: another company
               ["20260105000000", "https://www.linkedin.com/company/acme/"]]
        pages = {"20240120000000": page(count=600), "20250310000000": wall, "20260105000000": page(visible="540")}
        fetched, sleeps = [], []

        def get(url):
            fetched.append(url)
            if "/cdx/" in url:
                self.assertIn("filter=statuscode%3A200", url)
                return json.dumps(cdx).encode()
            if "/wayback/available" in url:
                return json.dumps({"archived_snapshots": {}}).encode()  # nothing newer than CDX lists
            return pages[re.search(r"/web/(\d+)id_/", url).group(1)]
        def other(url):
            raise common.FetchError("not under test")
        out = list(web.footprint_report("acme.com", linkedin="https://www.linkedin.com/company/acme/",
                                       fetcher=lambda u: get(u) if "linkedin" in u else other(u), sleep=sleeps.append))
        snaps = [r for r in out if r["type"] == "linkedin_snapshot"]
        self.assertEqual([(s["date"], s["employees"]) for s in snaps], [("2026-01-05", 540), ("2024-01-20", 600)])
        self.assertEqual((snaps[1]["followers"], snaps[1]["size_band"], snaps[1]["headquarters"], snaps[1]["founded"]),
                         (1234, "501-1,000 employees", "Burlington, Massachusetts", 2006))
        self.assertEqual(snaps[1]["quote"], '"numberOfEmployees":{"value":600')  # structured data first
        self.assertEqual(snaps[0]["quote"], "View all 540 employees")            # visible text when it is missing
        self.assertTrue(snaps[0]["url"].startswith("https://web.archive.org/web/20260105000000/"))
        self.assertFalse(any("acme-foods" in u or "20240115" in u for u in fetched))
        self.assertTrue(any("/wayback/available" in u for u in fetched))
        summary = next(r for r in out if r["type"] == "linkedin_summary")
        self.assertEqual((summary["captures_listed"], summary["readable"], summary["login_walls"]), (3, 2, 1))
        self.assertEqual(summary["employees_change"]["percent"], -10.0)
        self.assertEqual(sleeps, [1.5, 1.5])

    def test_footprint_linkedin_adds_the_newest_capture_from_the_availability_api(self):
        page = lambda n: ('<script>{"numberOfEmployees":{"value":%d}}</script>'
                          "<dt>Company size</dt><dd>2-10 employees</dd>" % n).encode()
        old = ["20251006152832", "https://www.linkedin.com/company/acme/"]
        closest = {"archived_snapshots": {"closest": {"status": "200", "available": True, "timestamp": "20261126013741",
                   "url": "http://web.archive.org/web/20261126013741/https://www.linkedin.com/company/acme"}}}
        asked = []

        def get(url, cdx_body):
            asked.append(url)
            if "/cdx/" in url:
                return cdx_body
            if "/wayback/available" in url:
                self.assertIn("timestamp=20261126", url)
                return json.dumps(closest).encode()
            return page({"20251006152832": 1, "20261126013741": 8}[re.search(r"/web/(\d+)id_/", url).group(1)])
        # the CDX index lags: it lists only last year's capture
        out = list(web.linkedin_history("acme", lambda u: get(u, json.dumps([["timestamp", "original"], old]).encode()),
                                       sleep=lambda s: None, today=dt.date(2026, 11, 26)))
        self.assertEqual([(r["date"], r["employees"]) for r in out if r["type"] == "linkedin_snapshot"],
                         [("2026-11-26", 8), ("2025-10-06", 1)])
        summary = out[-1]
        self.assertIn("latest_from_availability_api", summary)
        self.assertEqual((summary["captures_listed"], summary["employees_change"]["to"]), (2, 8))
        # the CDX index is offline (an HTML page): the closest capture is still read
        out = list(web.linkedin_history("acme", lambda u: get(u, b"<html>Temporarily Offline</html>"),
                                       sleep=lambda s: None, today=dt.date(2026, 11, 26)))
        self.assertEqual([(r["date"], r["employees"]) for r in out if r["type"] == "linkedin_snapshot"],
                         [("2026-11-26", 8)])
        self.assertIn("cdx_unavailable", out[-1])
        # a capture CDX already lists is not added twice
        listed = ["20261126013741", "https://www.linkedin.com/company/acme"]
        out = list(web.linkedin_history("acme", lambda u: get(u, json.dumps([["timestamp", "original"], old, listed]).encode()),
                                       sleep=lambda s: None, today=dt.date(2026, 11, 26)))
        self.assertNotIn("latest_from_availability_api", out[-1])
        self.assertEqual(out[-1]["captures_listed"], 2)

    def test_footprint_linkedin_stops_after_repeated_refusals_and_rejects_non_company_urls(self):
        cdx = [["timestamp", "original"]] + [[f"2026{m:02d}01000000", "https://www.linkedin.com/company/acme/"]
                                             for m in range(1, 7)]

        def get(url):
            if "/cdx/" in url:
                return json.dumps(cdx).encode()
            raise common.FetchError("Connection refused")
        out = list(web.linkedin_history("acme", get, sleep=lambda s: None))
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["fetch_errors"], out[0]["readable"]), (3, 0))
        self.assertIn("stopped_early", out[0])
        out = list(web.linkedin_history("https://www.linkedin.com/in/someone/", get, sleep=lambda s: None))
        self.assertEqual((out[0]["type"], out[0]["part"]), ("footprint_unavailable", "linkedin"))
        out = list(web.linkedin_history("acme", lambda u: b"[]", sleep=lambda s: None))
        self.assertEqual((out[0]["type"], out[0]["captures_listed"]), ("linkedin_summary", 0))

    def test_footprint_rdap_wayback_github_and_whois_fallback(self):
        boot = {"services": [[["com"], ["https://rdap.example/com/v1/"]]]}

        def get(url):
            if url == web.RDAP_BOOTSTRAP:
                return json.dumps(boot).encode()
            if url.startswith("https://rdap.example/com/v1/domain/acme.com"):
                return json.dumps({"events": [{"eventAction": "registration", "eventDate": "2019-04-01T00:00:00Z"}],
                                   "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", "Gandi"]]]}]}).encode()
            if "web.archive.org" in url:
                return json.dumps([["timestamp", "statuscode"], ["20190501000000", "200"], ["20190601000000", "301"],
                                   ["20240101000000", "200"]]).encode()
            if url.endswith("/orgs/acme"):
                return json.dumps({"name": "Acme", "created_at": "2019-05-01T00:00:00Z", "public_repos": 3}).encode()
            if "/orgs/acme/repos" in url:
                return json.dumps([{"name": "sdk", "pushed_at": "2026-10-01T00:00:00Z", "stargazers_count": 40},
                                   {"name": "old", "pushed_at": "2022-01-01T00:00:00Z", "stargazers_count": 5},
                                   {"name": "fork", "fork": True, "pushed_at": "2026-11-01T00:00:00Z", "stargazers_count": 900}]).encode()
            raise AssertionError(url)
        out = list(web.footprint_report("https://www.acme.com/about", github="acme", founded=2010, fetcher=get,
                                       today=dt.date(2026, 11, 24)))
        by = {r["type"]: r for r in out}
        self.assertEqual((by["footprint_domain"]["registered"], by["footprint_domain"]["registrar"]), ("2019-04-01", "Gandi"))
        self.assertEqual(by["footprint_wayback"]["first_capture"], "2019-05-01")
        self.assertEqual(by["footprint_wayback"]["by_year"]["2019"], {"months": 2, "months_ok": 1})
        self.assertEqual((by["footprint_github"]["last_push"], by["footprint_github"]["repos_pushed_last_6_months"],
                          by["footprint_github"]["stars"]), ("2026-10-01", 1, 45))
        self.assertEqual(by["footprint_flag"]["founded"], 2010)
        self.assertNotIn("prior_owner_captures", by["footprint_wayback"])

        def whois(server, q):
            return {"whois.iana.org": "refer: whois.nic.io\nwhois:        whois.nic.io\n",
                    "whois.nic.io": "Domain Name: acme.io\nCreation Date: 2015-10-07T12:43:38Z\nRegistrar: Gandi SAS\n"}[server]
        out = list(web.footprint_report("acme.io", founded=2014, fetcher=lambda u: json.dumps(boot).encode()
                                       if u == web.RDAP_BOOTSTRAP else b"", whois=whois))
        d = next(r for r in out if r["type"] == "footprint_domain")
        self.assertEqual((d["registered"], d["registrar"], d["url"]), ("2015-10-07", "Gandi SAS", "whois://whois.nic.io/acme.io"))
        self.assertFalse(any(r["type"] == "footprint_flag" for r in out))

    def fi_fetcher(self, notices, situations=(), periods=()):
        company = {"companies": [{"businessId": {"value": "1234567-8", "registrationDate": "2016-11-18"},
                                  "names": [{"name": "Acme Oy", "type": "1"}, {"name": "Acme Ltd", "type": "2"}],
                                  "companyForms": [{"descriptions": [{"languageCode": "3", "description": "Limited company"}]}],
                                  "companySituations": list(situations), "status": "2",
                                  "registeredEntries": [{"register": "1", "type": "1",
                                                         "descriptions": [{"languageCode": "3", "description": "Registered"}]}]}]}

        def get(url):
            if "description?code=EC" in url:
                return b"TASE\t\tFINANCIAL STATEMENTS\nKOROI\t\tCAPITAL INCREASE\nHAL\t\tBOARD OF DIRECTORS\n"
            if "description?code=NRT" in url:
                return b"M\t\tAmendment notification\nTA\t\tFinancial statements\n"
            if "opendata-ytj-api" in url:
                return json.dumps(company).encode()
            if "opendata-xbrl-api" in url:
                return json.dumps({"financials": [{"financialDate": p} for p in periods]}).encode()
            return json.dumps({"publicNotices": notices}).encode()
        return get

    def test_fi_notices_deduplicated_and_late_accounts(self):
        tase = lambda d, n: {"registrationDate": d, "recordNumber": n, "typeOfRegistration": "TA", "entryCodes": ["TASE"]}
        notices = [tase("2018-08-09", "1"), tase("2019-09-19", "2"), tase("2021-01-15", "3"), tase("2022-08-10", "4"),
                   {"registrationDate": "2026-09-09", "recordNumber": "5", "typeOfRegistration": "M", "entryCodes": ["KOROI", "HAL"]},
                   {"registrationDate": "2026-09-09", "recordNumber": "5", "typeOfRegistration": "M", "entryCodes": ["KOROI", "HAL"]}]
        out = list(fi.fi_report("1234567-8", fy_end="03-31", fetcher=self.fi_fetcher(notices), today=dt.date(2024, 1, 10)))
        self.assertEqual(out[0]["other_names"], ["Acme Ltd"])
        kor = [r for r in out if r["type"] == "fi_notice" and r["record"] == "5"]
        self.assertEqual(len(kor), 1)
        self.assertEqual(kor[0]["entries"], ["KOROI (capital increase)", "HAL (board of directors)"])
        self.assertEqual(kor[0]["kind"], "Amendment notification")
        flags = [(r["flag"], r["period_end"]) for r in out if r["type"] == "fi_flag"]
        # FY 2020 registered 2021-01-15, after its 2020-11-30 deadline; nothing for FY 2021; FY 2023 was due 2023-11-30
        self.assertEqual(flags, [("late accounts", "2020-03-31"), ("accounts not registered", "2021-03-31"),
                                 ("accounts not registered", "2023-03-31")])
        self.assertEqual(out[-1]["capital_events"], ["2026-09-09"])

    def test_fi_situation_flag_and_year_end_from_digital_accounts(self):
        get = self.fi_fetcher([], situations=[{"type": "KONK", "registrationDate": "2025-02-01"}],
                              periods=["2023-12-31", "2024-12-31"])
        out = list(fi.fi_report("1234567-8", fetcher=get, today=dt.date(2025, 3, 1)))
        self.assertEqual([r["flag"] for r in out if r["type"] == "fi_flag"][0], "bankruptcy")
        self.assertTrue(out[-1]["financial_year_end"].startswith("12-31 (from the periods"))
        self.assertEqual(len([r for r in out if r["type"] == "fi_accounts_digital"]), 2)

    def test_job_board_found_on_page_and_counted(self):
        page = '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>'
        api = {"departments": [{"name": "Engineering", "jobs": [{"title": "SRE", "location": {"name": "Dublin"}}] * 2},
                               {"name": "Sales", "jobs": [{"title": "AE", "location": {"name": "Boston"}}]}]}

        def get(url):
            return json.dumps(api) if "boards-api.greenhouse.io/v1/boards/acme" in url else page
        [r] = list(web.jobs_report("https://acme.example/careers", fetcher=get))
        self.assertEqual((r["board"], r["open_roles"]), ("acme", 3))
        self.assertEqual(r["by_department"], {"Engineering": 2, "Sales": 1})

    def test_board_guessed_from_domain(self):
        def get(url):
            if "api.ashbyhq.com/posting-api/job-board/acme" in url:
                return json.dumps({"jobs": [{"title": "PM", "department": "Product", "location": "Paris"}]})
            if "greenhouse" in url:
                raise common.FetchError("HTTP 404")
            return "<html>jobs load here</html>"
        out = list(web.jobs_report("https://www.acme.com/careers", fetcher=get))
        self.assertEqual([r["type"] for r in out], ["jobs_board_guessed", "jobs_openings"])

    def test_board_found_from_api_url_in_script(self):
        page = '<script>fetch("https://api.lever.co/v0/postings/hermeus?mode=json")</script>'
        self.assertEqual(web.find_job_board(page), ("lever", "hermeus"))
        self.assertEqual(web.find_job_board('x="https://boards-api.greenhouse.io/v1/boards/acme/jobs"'), ("greenhouse", "acme"))
        self.assertEqual(web.find_job_board('u="https://api.ashbyhq.com/posting-api/job-board/acme"'), ("ashby", "acme"))

    def test_single_guessed_board_shows_office_matches(self):
        def get(url):
            if "api.ashbyhq.com/posting-api/job-board/acme" in url:
                return json.dumps({"jobs": [{"title": "PM", "department": "Product", "location": "Paris"}]})
            if "greenhouse" in url or "lever" in url:
                raise common.FetchError("HTTP 404")
            return "<html>jobs load here</html>"
        guess = list(web.jobs_report("https://www.acme.com/careers", fetcher=get, offices=["Boston"]))[0]
        self.assertEqual((guess["type"], guess["office_matches"]), ("jobs_board_guessed", 0))
        self.assertIn("another company", guess["note"])

    def test_board_guess_picks_the_board_with_the_offices(self):
        def get(url):
            if "boards-api.greenhouse.io/v1/boards/acme" in url:
                return json.dumps({"departments": [{"name": "Negozi", "jobs": [{"title": "Commessa", "location": {"name": "Milano"}}] * 3}]})
            if "api.ashbyhq.com/posting-api/job-board/acme" in url:
                return json.dumps({"jobs": [{"title": "Engineer", "department": "Eng", "location": "Stockholm, Sweden"}] * 2})
            if "lever" in url:
                raise common.FetchError("HTTP 404")
            return "<html>jobs load here</html>"
        out = list(web.jobs_report("https://acme.dev/careers", fetcher=get, offices=["Stockholm", "Boston"]))
        self.assertEqual([r["type"] for r in out], ["jobs_board_candidates", "jobs_board_guessed", "jobs_openings"])
        self.assertEqual([(c["provider"], c["office_matches"]) for c in out[0]["candidates"]], [("greenhouse", 0), ("ashby", 2)])
        self.assertEqual((out[-1]["provider"], out[-1]["open_roles"]), ("ashby", 2))
        out = list(web.jobs_report("https://acme.dev/careers", fetcher=get))
        self.assertEqual([r["type"] for r in out], ["jobs_board_candidates", "jobs_board_ambiguous"])

    def test_job_history_counts_archived_links(self):
        board = "https://job-boards.greenhouse.io/acme"
        cdx = [["timestamp", "original"], ["20250201000000", board], ["20250101000000", board]]  # out of date order
        snaps = {"20250101000000": '<a href="/acme/jobs/1">a</a><a href="/acme/jobs/2">b</a><a href="/acme/jobs/2">b</a>',
                 "20250201000000": '<a href="/acme/jobs/3">c</a><a href="/other/jobs/9">x</a>',
                 "20250315000000": '<a href="/acme/jobs/4">d</a>'}
        newest = {"archived_snapshots": {"closest": {"available": True, "status": "200",
                                                     "url": f"http://web.archive.org/web/20250315000000/{board}"}}}

        def get(url):
            if "/cdx/" in url:
                return json.dumps(cdx)
            if "/wayback/available" in url:
                return json.dumps(newest)
            return snaps[re.search(r"/web/(\d+)id_/", url).group(1)]
        out = list(web.job_history("greenhouse", "acme", get, sleep=lambda s: None, today=dt.date(2025, 3, 20)))
        self.assertEqual([(r["date"], r["open_roles"]) for r in out],
                         [("2025-01-01", 2), ("2025-02-01", 1), ("2025-03-15", 1)])  # sorted; newest from Availability
        self.assertEqual(next(web.job_history("ashby", "acme", get))["type"], "jobs_history_unavailable")

        def refusing(url):
            if "/cdx/" in url:
                return json.dumps([["timestamp", "original"]] + [[f"2025{m:02d}01000000", board] for m in range(1, 7)])
            if "/wayback/available" in url:
                return json.dumps({"archived_snapshots": {}})
            raise common.FetchError("Connection refused")
        out = list(web.job_history("greenhouse", "acme", refusing, sleep=lambda s: None))
        self.assertEqual([r["type"] for r in out], ["jobs_snapshot_unreadable"] * 4)
        self.assertIn("refused three requests", out[-1]["error"])


def cdb_block(rcs, end, deposited, fields, form="CA_BILANABR"):
    rows = "".join(f'<Field id="x"><Label>{label}</Label><Data>{value}</Data><PreviousData>0</PreviousData>'
                   f'<Reference xsi:nil="true"/>' for label, value in fields)
    return (f"<Declarer><RcsNumber>{rcs}</RcsNumber><LegalUnitName>Acme S.A.</LegalUnitName>"
            f'<Declaration language="FR" model="2" type="{form}"><StartDate>{end[:4]}-01-01</StartDate>'
            f"<EndDate>{end}</EndDate><YearRef>{end[:4]}</YearRef><RCSDepositDate>{deposited}T09:00:00Z</RCSDepositDate>"
            f"<ID_Doc>{end}{form}</ID_Doc><Currency>EUR</Currency><FormData>{rows}</FormData></Declaration></Declarer>")


class LuxembourgRunFixes(unittest.TestCase):
    def lu(self, blocks_by_url, today=dt.date(2026, 11, 22)):
        dataset = {"resources": [{"title": "deposit-2026q3.xml", "url": "u/2026q3"},
                                 {"title": "deposit-2025q3.xml", "url": "u/2025q3"},
                                 {"title": "notes.pdf", "url": "u/x"}]}
        return list(lu.lu_report("b 165616", quarters=12, fetcher=lambda u: json.dumps(dataset),
                                 streamer=lambda url, rcs: blocks_by_url.get(url, []), today=today))

    def test_figures_late_filing_and_negative_equity(self):
        fy24 = cdb_block("B165616", "2024-12-31", "2025-11-30", [
            ("TOTAL DU BILAN (ACTIF)", "2500000.00"), ("Capitaux propres", "-5670000.00"),
            ("Capital souscrit", "100000.00"), ("Avoirs en banques, avoirs en compte de chèques postaux", "113000.00"),
            ("Dettes", "8000000.00"), ("Emprunts convertibles", "6300000.00")])
        fy24_pl = cdb_block("B165616", "2024-12-31", "2025-11-30", [
            ("Chiffre d&apos;affaires net", "4000000.00"), ("Résultat de l&apos;exercice", "-9600000.00")], form="CA_COMPABR")
        fy25 = cdb_block("B165616", "2025-12-31", "2026-07-15", [("Capitaux propres", "-1270000.00")])
        out = self.lu({"u/2025q3": [fy24, fy24_pl], "u/2026q3": [fy25]})
        years = {r["year_end"]: r for r in out if r["type"] == "lu_accounts_year"}
        self.assertEqual((years["2024-12-31"]["equity"], years["2024-12-31"]["cash"], years["2024-12-31"]["turnover"],
                          years["2024-12-31"]["net_result"], years["2024-12-31"]["convertible_loans"]),
                         (-5670000.0, 113000.0, 4000000.0, -9600000.0, 6300000.0))
        self.assertNotIn("debts", {k for k, v in years["2024-12-31"].items() if v == 100000.0})  # capital is not equity
        flags = [(r["flag"], r["year_end"]) for r in out if r["type"] == "lu_flag"]
        self.assertEqual(flags, [("late accounts", "2024-12-31"), ("negative equity", "2025-12-31")])
        late = next(r for r in out if r.get("flag") == "late accounts")
        self.assertEqual((late["due"], late["days_late"], late["recent"]), ("2025-07-31", 122, True))
        self.assertEqual(out[-1]["quarters_searched"], ["2026q3", "2025q3"])

    def test_unreadable_quarter_is_reported(self):
        def streamer(url, rcs):
            raise common.FetchError("HTTP 503")
        dataset = {"resources": [{"title": "deposit-2026q3.xml", "url": "u/2026q3"}]}
        out = list(lu.lu_report("B1", fetcher=lambda u: json.dumps(dataset), streamer=streamer))
        self.assertEqual(out[0]["type"], "lu_quarter_unreadable")

    def test_gleif_fund_is_labelled(self):
        rec = {"attributes": {"lei": "F1", "entity": {"legalName": {"name": "TADAWEB"}, "jurisdiction": "LU",
                                                       "category": "FUND", "legalForm": {"id": "9999", "other": "SUB-FUND"}},
                              "registration": {"status": "ISSUED"}}}
        umbrella = {"attributes": {"lei": "U1", "entity": {"legalName": {"name": "Expansion 17 S.C.A., FIAR"}},
                                   "registration": {"status": "ISSUED"}}}

        def get(url):
            path = url[len(gleif.GLEIF):].split("?")[0]
            if path == "/lei-records/F1":
                return json.dumps({"data": rec})
            if path == "/lei-records/F1/umbrella-fund":
                return json.dumps({"data": umbrella})
            raise common.FetchError(f"HTTP 404 for {url}")
        out = list(gleif.gleif_report("F1", fetcher=get))
        fund = next(r for r in out if r["type"] == "gleif_fund")
        self.assertEqual((fund["legal_form_other"], fund["umbrella_fund"]), ("SUB-FUND", "Expansion 17 S.C.A., FIAR"))

    def test_psc_mismatch_when_corporate_psc_ceased(self):
        ch = fake_ch({"/company/11574511/persons-with-significant-control": {"items": [
            {"name": "Tadaweb S.A.", "kind": "corporate-entity-person-with-significant-control",
             "notified_on": "2018-09-13", "ceased_on": "2018-09-13"},
            {"name": "Jane Doe", "kind": "individual-person-with-significant-control"}]}})
        [r] = uk.psc_parent_mismatch("11574511", ch, ["The parent undertaking is Tadaweb S.A."])
        self.assertEqual((r["statement"], r["last_corporate_psc"]), ("no current corporate PSC", "Tadaweb S.A."))
        current = fake_ch({"/company/1/persons-with-significant-control": {"items": [
            {"name": "Parent Ltd", "kind": "corporate-entity-person-with-significant-control"}]}})
        self.assertEqual(list(uk.psc_parent_mismatch("1", current, ["parent"])), [])

    def test_psc_mismatch_quotes_the_sentence_naming_the_parent(self):
        ch = fake_ch({"/company/13812276/persons-with-significant-control-statements": {"items": [
            {"statement": "no-individual-or-entity-with-signficant-control", "notified_on": "2021-12-21"}]}})
        sentences = ["Related party transactions The company has taken advantage of the exemption available under "
                     "paragraph 33.1A of FRS 102 for transactions with the ultimate parent company.",
                     "Controlling party The immediate parent undertaking is Sanity Inc, a company incorporate in "
                     "United States of America."]
        [r] = uk.psc_parent_mismatch("13812276", ch, sentences)
        self.assertIn("immediate parent undertaking is Sanity Inc", r["accounts_say"])

    def test_too_large_page_and_local_quote_check(self):
        with tempfile.TemporaryDirectory() as d:
            report = os.path.join(d, "financials.md")
            with open(report, "w", encoding="utf-8") as f:
                f.write("## Red flags\n1. **Negative equity** https://data.public.lu/big.xml Quote: \"Capitaux propres -5670000.00\"\n")
            def fetcher(url):
                raise common.FetchError("response larger than 104857600 bytes")
            records = list(verify.verify_reports([report], None, fetcher=fetcher))
            self.assertEqual(records[0]["result"], "too_large")
            extract = os.path.join(d, "cdb.xml")
            with open(extract, "w", encoding="utf-8") as f:
                f.write("<Field><Label>Capitaux propres</Label><Data>-5670000.00</Data></Field>")
            out, saved = [], common.emit
            common.emit = out.append
            try:
                no.quote_check(extract, "Capitaux propres -5670000.00", None, 20)
            finally:
                common.emit = saved
            self.assertTrue(out[0]["found"])


class SnykAfterRunFixes(unittest.TestCase):
    def test_common_word_alias_is_dropped(self):
        # "Fugue" (an acquired product) matched 1,274 unrelated fund filings; "Snyk" about 40
        hit = lambda cik: {"cik": cik, "form": "NPORT-P", "filed": "2026-06-30", "filer": "F", "accession": cik,
                           "url": f"https://www.sec.gov/{cik}.xml", "period_ending": "2026-06-30"}
        totals = {"Snyk": 40, "Fugue": 1274}

        def search(alias, forms, *a):
            n = totals[alias] if forms == ["NPORT-P"] else 0
            found = [hit(f"{alias}{i}") for i in range(min(n, 3))]
            return found, {"type": "search_summary", "total": n, "truncated": False}
        fetched, out, saved = [], [], (sec.edgar_search, common.emit, sec.fetch_nport_holdings)
        sec.edgar_search, common.emit = search, out.append
        sec.fetch_nport_holdings = lambda url, ua, aliases: fetched.append(url) or []
        try:
            sec.marks(["Snyk", "Fugue"], "ua", "2025-08-01", 2, 20)
        finally:
            sec.edgar_search, common.emit, sec.fetch_nport_holdings = saved
        dropped = [r for r in out if r["type"] == "generic_alias" and r.get("dropped")]
        self.assertEqual([r["alias"] for r in dropped], ["Fugue"])
        self.assertEqual(next(r for r in out if r["type"] == "marks_search")["searched"], ["Snyk"])
        self.assertFalse([u for u in fetched if "Fugue" in u])
        self.assertTrue([u for u in fetched if "Snyk" in u])

    def test_alias_skips_loan_codes_and_longer_words(self):
        self.assertTrue(sec.alias_in("Pleo", "Pleo Technologies A/S Term Loan"))
        self.assertTrue(sec.alias_in("Acme", "ACME-HOLDINGS LLC First Lien"))
        self.assertFalse(sec.alias_in("Pleo", "Affirm loan PLEO-MZHJ"))
        self.assertFalse(sec.alias_in("Pleo", "PLEO-7K2Q consumer receivable"))
        self.assertFalse(sec.alias_in("Pleo", "Pleorama Inc"))
        self.assertTrue(sec.alias_in("Falcon Purchaser", "FALCON PURCHASER-XYZ"))  # long aliases keep codes
        doc = ("<edgarSubmission><formData><genInfo><regName>Trust</regName><repPdDate>2026-06-30</repPdDate></genInfo>"
               "<invstOrSecs><invstOrSec><name>PLEO-MZHJ</name><title>Affirm loan</title><balance>12</balance></invstOrSec>"
               "<invstOrSec><name>Pleo Technologies A/S</name><title>Term loan</title><balance>1000</balance>"
               "<valUSD>950</valUSD><units>PA</units></invstOrSec></invstOrSecs></formData></edgarSubmission>")
        rows = sec.parse_nport_holdings(doc, ["Pleo"])
        self.assertEqual([(r["name"], r["mark"], r["fund"]) for r in rows], [("Pleo Technologies A/S", 95.0, "Trust")])

    def test_nport_streamed_in_pieces(self):
        doc = ("<edgarSubmission xmlns='http://www.sec.gov/edgar/nport'><formData><genInfo><seriesName>Fund A</seriesName>"
               "<repPdDate>2026-06-30</repPdDate></genInfo><invstOrSecs>"
               + "<invstOrSec><name>Other Co</name><balance>1</balance></invstOrSec>" * 500
               + "<invstOrSec><name>Acme Robotics Inc</name><balance>10</balance><valUSD>5</valUSD><units>NS</units>"
                 "</invstOrSec></invstOrSecs></formData></edgarSubmission>").encode()
        scan = sec.NportScan(["Acme Robotics"])
        for i in range(0, len(doc), 1000):
            scan.feed(doc[i:i + 1000])
        [row] = scan.close()
        self.assertEqual((row["fund"], row["value_per_share"]), ("Fund A", 0.5))

    def test_no_holdings_found_is_partial_when_a_filing_failed(self):
        hit = {"cik": "1", "form": "NPORT-P", "filed": "2026-06-30", "filer": "Stone Ridge", "accession": "a",
               "url": "https://www.sec.gov/big.xml", "period_ending": "2026-06-30"}
        out, saved = [], (sec.edgar_search, common.emit, sec.fetch_nport_holdings)
        sec.edgar_search = lambda alias, forms, *a: (([hit], {"total": 1, "truncated": False}) if forms == ["NPORT-P"]
                                                     else ([], {"total": 0, "truncated": False}))
        common.emit = out.append

        def fail(url, ua, aliases):
            raise common.FetchError("decompressed response larger than 2147483648 bytes")
        sec.fetch_nport_holdings = fail
        try:
            sec.marks(["Pleo"], "ua", "2025-08-01", 2, 20)
        finally:
            sec.edgar_search, common.emit, sec.fetch_nport_holdings = saved
        last = next(r for r in out if r["type"] == "no_holdings_found")
        self.assertTrue(last["partial"])
        self.assertEqual(last["unread"], ["https://www.sec.gov/big.xml"])
        self.assertNotIn("nothing failed", last["note"])

    def test_tagged_xbrl_fact_quote_needs_no_extra_words(self):
        self.assertEqual(verify.quote_warnings("x", "<fsa:Equity>-760000000</fsa:Equity>", "760000000"), [])
        self.assertTrue(verify.quote_warnings("x", "equity was", "equity was"))

    def test_single_alias_is_never_dropped(self):
        def search(alias, forms, *a):
            return [], {"type": "search_summary", "total": 900, "truncated": False}
        out, saved = [], (sec.edgar_search, common.emit)
        sec.edgar_search, common.emit = search, out.append
        try:
            sec.marks(["SpaceX"], "ua", "2025-08-01", 2, 20)
        finally:
            sec.edgar_search, common.emit = saved
        self.assertFalse([r for r in out if r.get("dropped")])

class Fetch(unittest.TestCase):
    def test_gzip_body_round_trips(self):
        body = b"<html>schedule</html>" * 100
        self.assertEqual(common.read_body(io.BytesIO(gzip.compress(body)), True, limit=10_000), body)

    def test_gzip_bomb_is_refused(self):
        bomb = gzip.compress(b"\0" * 5_000_000)  # ~5 KB compressed, 5 MB expanded
        with self.assertRaises(common.FetchError):
            common.read_body(io.BytesIO(bomb), True, limit=1_000_000)

    def test_oversized_plain_body_is_refused(self):
        with self.assertRaises(common.FetchError):
            common.read_body(io.BytesIO(b"x" * 200_000), False, limit=100_000)

    def test_sec_requires_user_agent(self):
        with self.assertRaises(common.FetchError):
            common.fetch("https://data.sec.gov/submissions/CIK0000000001.json", None)

    def test_sec_contact_format(self):
        for good in ("Jane Smith jane@example.com", "Acme Research Ltd ops@acme.co.uk", "  Jane j@x.io  ",
                     '"Jane Smith jane@example.com"'):
            self.assertIsNone(common.sec_contact_problem(good), good)
        for bad in (None, "", "   ", "jane@example.com", "Jane Smith", "Jane Smith jane@example",
                    "Jane Smith @example.com", "jane@example.com Jane Smith"):
            self.assertIn("needs --user-agent", common.sec_contact_problem(bad), repr(bad))

    def test_quoted_contact_sent_without_quotes(self):
        # PowerShell's .env loader in the README keeps the quotes as part of the value
        self.assertEqual(common.clean_sec_contact('"Jane Smith jane@example.com"'), "Jane Smith jane@example.com")

    def test_malformed_contact_refused_without_echoing_it(self):
        with self.assertRaises(common.FetchError) as caught:
            common.fetch("https://data.sec.gov/submissions/CIK0000000001.json", "secretname")
        self.assertIn("Name email", str(caught.exception))
        self.assertNotIn("secretname", str(caught.exception))

    def test_sec_command_stops_before_any_request(self):
        out = io.StringIO()
        original, common.fetch = common.fetch, lambda *a, **k: self.fail("fetched with a malformed contact")
        try:
            with contextlib.redirect_stdout(out):
                code = mr.main(["--user-agent", "jane@example.com", "edgar-filings", "1"])
        finally:
            common.fetch = original
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out.getvalue())["type"], "error")

    def test_sec_contact_goes_to_sec_gov_only(self):
        sent = {}

        class Response(io.BytesIO):
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def urlopen(request, timeout):
            # urllib's merge order differs by version (3.15+ lets ordinary headers win), so
            # the request must give the same User-Agent under either order
            older = {**request.headers, **request.unredirected_hdrs}
            newer = {**request.unredirected_hdrs, **request.headers}
            self.assertEqual(older.get("User-agent"), newer.get("User-agent"))
            sent[urllib.parse.urlparse(request.full_url).hostname] = newer.get("User-agent")
            return Response(b"ok")
        contact = "Jane Doe jane@example.com"
        original, urllib.request.urlopen = urllib.request.urlopen, urlopen
        try:
            for url in ("https://www.sec.gov/x", "https://efts.sec.gov/x",
                        "https://find-and-update.company-information.service.gov.uk/x",
                        "https://tech.eu/x", "https://notsec.gov/x"):
                common.fetch(url, contact, retries=0)
        finally:
            urllib.request.urlopen = original
        self.assertEqual(sent["www.sec.gov"], contact)
        self.assertEqual(sent["efts.sec.gov"], contact)
        for host in ("find-and-update.company-information.service.gov.uk", "tech.eu", "notsec.gov"):
            self.assertEqual(sent[host], "muckraker")

    def test_sec_contact_dropped_on_redirect(self):
        captured = []

        class Response(io.BytesIO):
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def urlopen(request, timeout):
            captured.append(request)
            return Response(b"ok")
        original, urllib.request.urlopen = urllib.request.urlopen, urlopen
        try:
            common.fetch("https://www.sec.gov/x", "Jane Doe jane@example.com", retries=0)
        finally:
            urllib.request.urlopen = original
        # urllib's own redirect handling builds the next request from the ordinary headers only
        followed = urllib.request.HTTPRedirectHandler().redirect_request(
            captured[0], None, 302, "Found", {}, "https://elsewhere.example/y")
        self.assertNotIn("Jane", str(followed.header_items()))

    def test_missing_contact_explained(self):
        def fetcher(url):
            raise common.FetchError("sec.gov needs --user-agent or MUCKRAKER_SEC_UA")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sec.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("SOURCE: SEC\n## Red flags\n1. **X** https://www.sec.gov/a QUOTE: \"one two three four five\"\n")
            out = list(verify.verify_reports([path], None, fetcher=fetcher))
        self.assertIn("--user-agent", out[0]["note"])


class DecodeBody(unittest.TestCase):
    def test_latin1_page_keeps_norwegian_letters(self):
        # w2.brreg.no serves windows-1252; decoding it as UTF-8 lost every å, so quotes with it never matched
        raw = '<meta charset="windows-1252"><p>mottatt komplett\xa0årsregnskap</p>'.encode("cp1252")
        self.assertIn("komplett\xa0årsregnskap", common.decode_body(raw))
        self.assertGreaterEqual(no.find_quote(no.searchable_text(common.decode_body(raw)).lower(),
                                              "mottatt komplett årsregnskap")[0], 0)

    def test_utf8_and_undeclared_bodies(self):
        self.assertEqual(common.decode_body("årsregnskap".encode("utf-8")), "årsregnskap")
        self.assertEqual(common.decode_body("årsregnskap".encode("cp1252")), "årsregnskap")  # no charset: cp1252
        self.assertEqual(common.decode_body(b"charset=nonsense \xe5"), "charset=nonsense å")  # unknown charset



NO_ORG = "918714529"
NO_NOTICES = "https://w2.brreg.no/kunngjoring"


def no_notice_row(date, kind, kid):
    return (f"<tr><td>{date}</td><td>&nbsp;</td><td><a href=\"hent_en.jsp?kid={kid}&amp;sokeverdi={NO_ORG}&amp;spraak=nb\">"
            f"{kind}</a></td></tr>")


def no_notice_page(body, register="Foretaksregisteret", date="01.01.2024"):
    # the real pages put a style block and the search form before the notice
    return (f"<html><head><style>.altova{{filter: x}}</style></head><body><p>Kunngj&oslash;ring for:</p>"
            f"<p><strong>Organisasjonsnummer</strong> <strong>918 714 529</strong> (SANITY AS)</p>"
            f"<h3>Notice</h3>{body}<br><span>{register} {date}</span><p>Kontakt oss</p></body></html>")


def no_accounts_notice(received, start, end):
    return no_notice_page(f"Regnskapsregisteret har den {received} mottatt komplett &aring;rsregnskap for "
                          f"regnskaps&aring;ret 2024 fra: <table><tr><td>&Aring;rsregnskapet omfatter perioden fra "
                          f"{start} til {end}.</td></tr></table> Foretaket er i denne perioden ikke registrert som "
                          "morselskap i konsern.", "Regnskapsregisteret")


def no_fetcher(pages):
    def get(url):
        if url not in pages:
            raise common.FetchError(f"HTTP 404 for {url}")
        return pages[url]
    return get


def no_pages(equity=1124934.0, konkurs=False, notices=None, extra=None):
    api = no.BRREG_API
    entity = {"organisasjonsnummer": NO_ORG, "navn": "SANITY AS", "organisasjonsform": {"kode": "AS"},
              "stiftelsesdato": "2017-02-14", "registreringsdatoEnhetsregisteret": "2017-03-16",
              "forretningsadresse": {"adresse": ["Trondheimsveien 2K"], "postnummer": "0560", "poststed": "OSLO"},
              "kapital": {"belop": 1000000.0, "antallAksjer": 1, "innfortDato": "2025-07-15"},
              "konkurs": konkurs, "underAvvikling": False, "underTvangsavviklingEllerTvangsopplosning": False}
    if konkurs:
        entity["konkursdato"] = "2025-09-12"
    roles = {"rollegrupper": [{"sistEndret": "2023-03-30", "roller": [
        {"type": {"beskrivelse": "Styrets leder"}, "person": {"navn": {"fornavn": "Magnus", "mellomnavn": "Kongsli",
                                                                        "etternavn": "Hillestad"},
                                                         "fodselsdato": "1981-04-15"}, "fratraadt": False},
        {"type": {"beskrivelse": "Revisor"}, "enhet": {"organisasjonsnummer": "935416779", "navn": ["CEDRA NORGE AS"]}}]}]}
    accounts = [{"regnskapsperiode": {"fraDato": "2023-02-01", "tilDato": "2024-01-31"}, "valuta": "NOK",
                 "revisjon": {"ikkeRevidertAarsregnskap": False, "fravalgRevisjon": False},
                 "egenkapitalGjeld": {"egenkapital": {"sumEgenkapital": equity},
                                      "gjeldOversikt": {"sumGjeld": 154503912.0, "langsiktigGjeld": {"sumLangsiktigGjeld": 117807682.0}}},
                 "eiendeler": {"sumBankinnskuddOgKontanter": 29268173.0, "sumEiendeler": 155628846.0},
                 "resultatregnskapResultat": {"aarsresultat": -16696663.0, "driftsresultat": {
                     "driftsresultat": -20699999.0, "driftsinntekter": {"sumDriftsinntekter": 56297466.0}},
                     "finansresultat": {"finanskostnad": {"rentekostnadSammeKonsern": 2600574.0}}}}]
    rows = notices if notices is not None else [
        ("23.09.2024", "Godkjente årsregnskap", "1"),
        ("16.08.2024", "Nedsettelse av kapital", "2"),
        ("29.04.2024", "Meldepliktig avtale", "3"),
        ("", "Vedtektsdato", "4"),
        ("03.03.2018", "Styre", "5")]
    pages = {
        f"{api}/enheter/{NO_ORG}": json.dumps(entity),
        f"{api}/enheter/{NO_ORG}/roller": json.dumps(roles),
        f"{api}/underenheter?overordnetEnhet={NO_ORG}": json.dumps({"_embedded": {"underenheter": [
            {"organisasjonsnummer": "818817452", "navn": "SANITY AS", "antallAnsatte": 39}]}}),
        f"{no.BRREG_ACCOUNTS}/{NO_ORG}": json.dumps(accounts),
        f"{NO_NOTICES}/hent_nr.jsp?orgnr={NO_ORG}": "<table>" + "".join(no_notice_row(*r) for r in rows) + "</table>",
        f"{NO_NOTICES}/hent_en.jsp?kid=1&sokeverdi={NO_ORG}&spraak=nb": no_accounts_notice("23.09.2024", "01.02.2023", "31.01.2024"),
        f"{NO_NOTICES}/hent_en.jsp?kid=2&sokeverdi={NO_ORG}&spraak=nb": no_notice_page(
            "Kreditorvarsel Kapitalnedsettelse I generalforsamling 05.06.2024 ble aksjekapitalen besluttet nedsatt fra "
            "NOK 40.169.417,50 til NOK 1.000.000,00. Nedsettelsesbel&oslash;pet skal anvendes til: Avsetning til fond."),
        f"{NO_NOTICES}/hent_en.jsp?kid=3&sokeverdi={NO_ORG}&spraak=nb": no_notice_page(
            "Foretaksregisteret har mottatt redegj&oslash;relse datert 24.01.2024 for inng&aring;else av avtale etter "
            "aksjeloven &sect; 3-8 mellom selskapet og Sanity, Inc. N&aelig;rmere opplysninger finnes i dokumentet."),
    }
    pages.update(extra or {})
    return pages


class Norway(unittest.TestCase):
    TODAY = dt.date(2026, 11, 23)

    def run_no(self, pages, query=NO_ORG, today=None):
        return list(no.no_report(query, fetcher=no_fetcher(pages), today=today or self.TODAY))

    def test_profile_officers_accounts_and_notices(self):
        out = self.run_no(no_pages())
        company = next(r for r in out if r["type"] == "no_company")
        self.assertEqual((company["name"], company["shares"], company["bankrupt"]), ("SANITY AS", 1, False))
        self.assertTrue(any(r["type"] == "no_note" and "single shareholder" in r["note"] for r in out))
        officers = {r["name"]: r for r in out if r["type"] == "no_officer"}
        self.assertEqual(officers["Magnus Kongsli Hillestad"]["role"], "Styrets leder")
        self.assertEqual(officers["Magnus Kongsli Hillestad"]["born"], "1981-04")  # month and year only
        self.assertEqual((officers["CEDRA NORGE AS"]["orgnr"], officers["CEDRA NORGE AS"]["born"]), ("935416779", None))
        [year] = [r for r in out if r["type"] == "no_accounts_year"]
        self.assertEqual((year["revenue"], year["equity"], year["group_interest"]), (56297466.0, 1124934.0, 2600574.0))
        self.assertTrue(year["pdf"].endswith(f"/aarsregnskap/kopi/{NO_ORG}/2024"))
        [reduction] = [r for r in out if r["type"] == "no_capital"]
        self.assertEqual((reduction["change"], reduction["from"], reduction["to"]), ("reduction", 40169417.5, 1000000.0))
        [agreement] = [r for r in out if r["type"] == "no_agreement"]
        self.assertEqual(agreement["counterparty"], "Sanity, Inc")
        # a row with no date shares the row above's; an old board notice is listed, not opened
        notices = {r["notice"]: r for r in out if r["type"] == "no_notice"}
        self.assertEqual(notices["Vedtektsdato"]["date"], "2024-04-29")
        self.assertNotIn("text", notices["Styre"])
        self.assertEqual(out[-1]["type"], "no_summary")

    def test_late_accounts(self):
        out = self.run_no(no_pages())
        [filed] = [r for r in out if r["type"] == "no_accounts_filed"]
        self.assertEqual((filed["received"], filed["due"], filed["days_late"]), ("2024-09-23", "2024-08-31", 23))
        [late] = [r for r in out if r.get("flag") == "late accounts"]
        self.assertEqual((late["severity"], late["recent"]), ("major", True))
        self.assertEqual(late["quote"], "Regnskapsregisteret har den 23.09.2024 mottatt komplett")
        # the same filing seen four years on is old: minor, for Facts
        old = self.run_no(no_pages(), today=dt.date(2028, 6, 1))
        self.assertEqual(next(r for r in old if r.get("flag") == "late accounts")["severity"], "minor")
        self.assertEqual(no._add_months_end(dt.date(2025, 12, 31), 7), dt.date(2026, 7, 31))
        self.assertEqual(no._add_months_end(dt.date(2024, 1, 31), 7), dt.date(2024, 8, 31))
        # Brreg sometimes lists one filing under two notices: report and flag it once
        twice = no_pages(notices=[("23.09.2024", "Godkjente årsregnskap", "1"), ("", "Godkjente årsregnskap", "1b")],
                         extra={f"{NO_NOTICES}/hent_en.jsp?kid=1b&sokeverdi={NO_ORG}&spraak=nb":
                                no_accounts_notice("23.09.2024", "01.02.2023", "31.01.2024")})
        out = self.run_no(twice)
        self.assertEqual(len([r for r in out if r["type"] == "no_accounts_filed"]), 1)
        self.assertEqual(len([r for r in out if r.get("flag") == "late accounts"]), 1)

    def test_missing_accounts_and_negative_equity(self):
        # latest filed year ends 31.01.2024; the next (to 31.01.2025) was due 31.08.2025 and is absent
        out = self.run_no(no_pages(equity=-5.0))
        flags = {r["flag"]: r for r in out if r["type"] == "no_flag"}
        self.assertEqual(flags["negative equity"]["equity"], -5.0)
        self.assertEqual((flags["accounts not filed"]["period_end"], flags["accounts not filed"]["due"]),
                         ("2025-01-31", "2025-08-31"))
        on_time = self.run_no(no_pages(), today=dt.date(2025, 8, 1))
        self.assertFalse(any(r.get("flag") == "accounts not filed" for r in on_time))

    def test_bankruptcy(self):
        konkurs = no_notice_page("Konkurs - &aring;pning Ved VESTFOLD TINGRETT er det &aring;pnet konkurs i boet til: "
                                 "SANITY AS", "Konkursregisteret", "12.09.2025")
        pages = no_pages(konkurs=True, notices=[("12.09.2025", "Konkursåpning", "9")],
                         extra={f"{NO_NOTICES}/hent_en.jsp?kid=9&sokeverdi={NO_ORG}&spraak=nb": konkurs})
        out = self.run_no(pages)
        flags = [r for r in out if r["type"] == "no_flag"]
        self.assertEqual(flags[0]["flag"], "bankruptcy proceedings opened (konkurs)")
        self.assertEqual(flags[0]["since"], "2025-09-12")
        notice = next(r for r in flags if r["flag"] == "announcement: Konkursåpning")
        self.assertEqual(notice["severity"], "major")
        self.assertTrue(notice["quote"].startswith("Notice Konkurs - åpning Ved VESTFOLD TINGRETT"))
        self.assertNotIn("filter", notice["quote"])  # the style block is not text
        self.assertFalse(any(r.get("flag") == "accounts not filed" for r in out))  # a bankrupt company files none

    def test_name_search_and_missing_unit(self):
        url = f"{no.BRREG_API}/enheter?navn=sanity&size=20"
        out = self.run_no({url: json.dumps({"_embedded": {"enheter": [
            {"organisasjonsnummer": NO_ORG, "navn": "SANITY AS", "organisasjonsform": {"kode": "AS"}}]}})}, query="sanity")
        self.assertEqual([(r["type"], r.get("orgnr")) for r in out], [("no_candidate", NO_ORG), ("no_note", None)])
        gone = self.run_no({}, query="918 714 529")
        self.assertEqual([r["type"] for r in gone], ["no_note"])


DK_GAAP_XML = """<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:e="http://xbrl.dcca.dk/fsa"
 xmlns:d="http://xbrl.dcca.dk/cmn" xmlns:g="http://xbrl.dcca.dk/arr" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">
<context id="d"><entity><identifier scheme="http://www.dcca.dk/cvr">12345678</identifier></entity>
 <period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>
<context id="i"><entity><identifier scheme="http://www.dcca.dk/cvr">12345678</identifier></entity>
 <period><instant>2025-12-31</instant></period></context>
<context id="p"><entity><identifier scheme="http://www.dcca.dk/cvr">12345678</identifier></entity>
 <period><instant>2024-12-31</instant></period></context>
<context id="b1"><entity><identifier scheme="http://www.dcca.dk/cvr">12345678</identifier></entity>
 <period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period>
 <scenario><xbrldi:typedMember dimension="d:IdentificationOfMemberOfExecutiveBoardDimension"><d:id>1</d:id></xbrldi:typedMember></scenario></context>
<unit id="DKK"><measure>iso4217:DKK</measure></unit>
<e:Revenue contextRef="d" unitRef="DKK" decimals="-3">553621000</e:Revenue>
<e:ProfitLoss contextRef="d" unitRef="DKK" decimals="-3">-537956000</e:ProfitLoss>
<e:Equity contextRef="i" unitRef="DKK" decimals="-3">-760211000</e:Equity>
<e:Equity contextRef="p" unitRef="DKK" decimals="-3">-222255000</e:Equity>
<e:ClassOfReportingEntity contextRef="d">Reporting class C, large enterprise</e:ClassOfReportingEntity>
<e:DisclosureOfUncertaintiesRelatingToGoingConcern contextRef="d">&lt;p&gt;Going concern: the parent has issued a letter of support of up to EUR 85m.&lt;/p&gt;</e:DisclosureOfUncertaintiesRelatingToGoingConcern>
<g:SupplementaryInformationOnAudit contextRef="d">The Company has lost more than half of its share capital, contrary to the Danish Companies Act.</g:SupplementaryInformationOnAudit>
<g:TypeOfModifiedOpinionOnAuditedFinancialStatements contextRef="d">Opinion</g:TypeOfModifiedOpinionOnAuditedFinancialStatements>
<d:NameAndSurnameOfMemberOfExecutiveBoard contextRef="b1">Jane Doe</d:NameAndSurnameOfMemberOfExecutiveBoard>
<d:TitleOfMemberOfExecutiveBoard contextRef="b1">CEO</d:TitleOfMemberOfExecutiveBoard>
</xbrl>"""

DK_COVER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:fsa="http://xbrl.dcca.dk/fsa"
 xmlns:cmn="http://xbrl.dcca.dk/cmn" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">
<xbrli:context id="g"><xbrli:entity><xbrli:identifier scheme="http://www.dcca.dk/cvr">87654321</xbrli:identifier></xbrli:entity>
 <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period>
 <xbrli:scenario><xbrldi:explicitMember dimension="cmn:ConsolidatedSoloDimension">cmn:ConsolidatedMember</xbrldi:explicitMember></xbrli:scenario></xbrli:context>
<xbrli:unit id="pure"><xbrli:measure>xbrli:pure</xbrli:measure></xbrli:unit>
<fsa:AverageNumberOfEmployees contextRef="g" unitRef="pure" decimals="0">856</fsa:AverageNumberOfEmployees>
<cmn:NameAndSurnameOfMemberOfSupervisoryBoard contextRef="g">Ann Chair</cmn:NameAndSurnameOfMemberOfSupervisoryBoard>
</xbrli:xbrl>"""

DK_IFRS_XHTML = """<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
 xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:ifrs-full="https://xbrl.ifrs.org/taxonomy/2024-03-27/ifrs-full"><body>
<ix:header><ix:resources>
<xbrli:context id="c1"><xbrli:entity><xbrli:identifier scheme="x">87654321</xbrli:identifier></xbrli:entity>
 <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="c2"><xbrli:entity><xbrli:identifier scheme="x">87654321</xbrli:identifier></xbrli:entity>
 <xbrli:period><xbrli:instant>2025-12-31</xbrli:instant></xbrli:period></xbrli:context>
<xbrli:unit id="EUR"><xbrli:measure>iso4217:EUR</xbrli:measure></xbrli:unit>
</ix:resources></ix:header>
<p>Revenue <ix:nonFraction name="ifrs-full:Revenue" contextRef="c1" unitRef="EUR" scale="3" decimals="-3" format="ixt:num-dot-decimal">129,904</ix:nonFraction></p>
<p>Loss (<ix:nonFraction name="ifrs-full:ProfitLoss" contextRef="c1" unitRef="EUR" scale="3" sign="-" decimals="-3">45,765</ix:nonFraction>)</p>
<p>Equity <ix:nonFraction name="ifrs-full:Equity" contextRef="c2" unitRef="EUR" scale="3" format="ixt:num-comma-decimal">105.139</ix:nonFraction></p>
<p><ix:nonNumeric name="ifrs-full:NameOfParentEntity" contextRef="c1">Top <span>Holding</span> <ix:nonNumeric name="ifrs-full:NameOfUltimateParentOfGroup" contextRef="c1">Ultimate ApS</ix:nonNumeric></ix:nonNumeric></p>
</body></html>"""


class Denmark(unittest.TestCase):
    def filings(self, cvr, hits):
        return json.dumps({"hits": {"hits": [{"_source": {"cvrNummer": cvr, **h}} for h in hits]}}).encode()

    @staticmethod
    def filing(start, end, published, docs):
        return {"offentliggoerelsestype": "regnskab", "offentliggoerelsesTidspunkt": published + "T10:00:00Z",
                "omgoerelse": False, "regnskab": {"regnskabsperiode": {"startDato": start, "slutDato": end}},
                "dokumenter": [{"dokumentType": t, "dokumentMimeType": m, "dokumentUrl": u} for t, m, u in docs]}

    def test_deadlines(self):
        # 6 months from the year end, moved off a weekend (30 June 2024 was a Sunday); 4 for class D;
        # 2019 years had 5 months plus the COVID-19 extension of 3
        self.assertEqual(dk.dk_deadline(dt.date(2024, 12, 31))[0], dt.date(2025, 6, 30))
        self.assertEqual(dk.dk_deadline(dt.date(2023, 12, 31))[0], dt.date(2024, 7, 1))
        self.assertEqual(dk.dk_deadline(dt.date(2025, 12, 31), "Reporting class D")[0], dt.date(2026, 4, 30))
        self.assertEqual(dk.dk_deadline(dt.date(2019, 12, 31))[0], dt.date(2020, 8, 31))
        self.assertEqual(dk.dk_deadline(dt.date(2018, 12, 31))[0], dt.date(2019, 5, 31))

    def test_danish_gaap_report_filings_and_flags(self):
        hits = [self.filing("2023-01-01", "2023-12-31", "2024-07-30", [("AARSRAPPORT", "application/pdf", "http://regnskaber.virk.dk/23.pdf")]),
                self.filing("2025-01-01", "2025-12-31", "2026-03-30",
                            [("AARSRAPPORT", "application/xml", "http://regnskaber.virk.dk/25.xml"), ("AARSRAPPORT", "application/pdf", "http://regnskaber.virk.dk/25.pdf"),
                             ("KONCERNREGNSKAB_FOR_OVERLIGGENDE_MODER", "application/xhtml+xml", "http://regnskaber.virk.dk/parent.xhtml")])]

        def get(url):
            return self.filings(12345678, hits) if "offentliggoerelser" in url else DK_GAAP_XML.encode()
        out = list(dk.dk_report("12345678", fetcher=get, today=dt.date(2026, 11, 24)))
        filed = [r for r in out if r["type"] == "dk_accounts_filed"]
        self.assertEqual(filed[1]["parent_group_accounts"], "http://regnskaber.virk.dk/parent.xhtml")
        self.assertEqual(filed[1]["report"], "http://regnskaber.virk.dk/25.pdf")
        flags = {r["flag"]: r for r in out if r["type"] == "dk_flag"}
        self.assertEqual((flags["late accounts"]["days_late"], flags["late accounts"]["severity"]), (29, "major"))
        self.assertIn("gap between filed periods", flags)  # FY2024 is missing
        self.assertEqual(flags["negative equity"]["equity"], -760211000.0)
        self.assertIn("letter of support", flags["going-concern note"]["quote"])
        self.assertNotIn("<p>", flags["going-concern note"]["quote"])
        self.assertIn("share capital", flags["auditor remark"]["quote"])
        self.assertNotIn("modified audit opinion", flags)  # "Opinion" is the section heading, not a modification
        self.assertNotIn("accounts not published", flags)  # FY2026 is not due yet
        [year] = [r for r in out if r["type"] == "dk_accounts_year"]
        self.assertEqual((year["scope"], year["currency"], year["revenue"], year["equity"]),
                         ("entity", "DKK", 553621000.0, -760211000.0))
        [officers] = [r for r in out if r["type"] == "dk_officers"]
        self.assertEqual(officers["executive_board"], [{"name": "Jane Doe", "title": "CEO"}])
        self.assertEqual(out[-1]["reporting_class"], "Reporting class C, large enterprise")
        self.assertTrue(all(r["transport"].startswith("unauthenticated http") for r in out))

    def test_ifrs_group_report_merged_with_danish_cover_file(self):
        hits = [self.filing("2025-01-01", "2025-12-31", "2026-03-27",
                            [("AARSRAPPORT", "application/xml", "http://regnskaber.virk.dk/cover.xml"),
                             ("AARSRAPPORT", "application/xhtml+xml", "http://regnskaber.virk.dk/group.xhtml"),
                             ("AARSRAPPORT_ESEF", "application/xml", "http://regnskaber.virk.dk/esef.xml")])]

        def get(url):
            if "offentliggoerelser" in url:
                return self.filings(87654321, hits)
            return (DK_COVER_XML if url.endswith("cover.xml") else DK_IFRS_XHTML).encode()
        out = list(dk.dk_report("87654321", fetcher=get, today=dt.date(2027, 7, 15)))
        [year] = [r for r in out if r["type"] == "dk_accounts_year"]
        self.assertEqual((year["scope"], year["currency"], year["revenue"], year["net_profit"], year["equity"],
                          year["employees"], year["url"]),
                         ("group", "EUR", 129904000.0, -45765000.0, 105139000.0, 856.0, "http://regnskaber.virk.dk/group.xhtml"))
        self.assertEqual([r["supervisory_board"] for r in out if r["type"] == "dk_officers"], [[{"name": "Ann Chair"}]])
        [notes] = [r for r in out if r["type"] == "dk_notes"]
        self.assertEqual(notes["parent_and_related_parties"], ["Ultimate ApS", "Top Holding Ultimate ApS"])  # inner fact closes first
        self.assertEqual([r["flag"] for r in out if r["type"] == "dk_flag"], ["accounts not published"])

    def test_document_links_off_the_register_host_are_not_followed(self):
        hits = [self.filing("2025-01-01", "2025-12-31", "2026-03-30",
                            [("AARSRAPPORT", "application/xml", "http://attacker.example/25.xml")])]
        fetched = []

        def get(url):
            fetched.append(url)
            return self.filings(12345678, hits) if "offentliggoerelser" in url else DK_GAAP_XML.encode()
        out = list(dk.dk_report("12345678", fetcher=get, today=dt.date(2026, 5, 1)))
        self.assertEqual(len(fetched), 1)
        self.assertIsNone([r for r in out if r["type"] == "dk_accounts_filed"][0]["xbrl"])

    def test_name_lists_danish_lei_candidates(self):
        def get(url):
            rec = lambda lei, name, jur, reg: {"attributes": {"lei": lei, "entity": {
                "legalName": {"name": name}, "jurisdiction": jur, "registeredAs": reg, "status": "ACTIVE"},
                "registration": {}}}
            return json.dumps({"data": [rec("A" * 20, "Acme Holding ApS", "DK", "39114127"),
                                        rec("B" * 20, "Acme AB", "SE", "556")]}).encode()
        out = list(dk.dk_report("Acme", fetcher=get))
        self.assertEqual([(r["type"], r.get("cvr")) for r in out], [("dk_candidate", "39114127"), ("dk_note", None)])


class IsraelRunFixes(unittest.TestCase):
    def il(self, details, number="515433167", today=dt.date(2026, 11, 24), missing=False):
        urls = []

        def get(url):
            urls.append(url)
            if missing:
                raise common.FetchError(f"HTTP 404 for {url}")
            return json.dumps({"key": "x", "value": {"name": "פאפאיה גלובל בע״מ", "name_en": "PAPAYA GLOBAL LTD",
                                                     "__last_modified_at": "2026-11-22T04:36:15Z", "details": details}})
        return list(il.il_report(number, get, today)), urls

    ACTIVE = {"status": "פעילה", "sub_status": None, "is_mafera": None, "last_report_year": 2025,
              "registration_date": "2016-04-04", "address_lines": ["המדע 14, הרצליה"], "type": "ישראלית חברה פרטית"}

    def test_active_company_has_no_flags(self):
        out, urls = self.il(self.ACTIVE)
        self.assertEqual(urls, ["https://next.obudget.org/get/org/company/515433167"])
        self.assertEqual((out[0]["status_en"], out[0]["violating"], out[0]["copy_date"]), ("active", False, "2026-11-22"))
        self.assertEqual([r["type"] for r in out], ["il_company", "il_summary"])

    def test_violating_and_lagging_company(self):
        out, _ = self.il(dict(self.ACTIVE, is_mafera=True, last_report_year=2004))
        flags = [(r["flag"], r["severity"]) for r in out if r["type"] == "il_flag"]
        self.assertEqual(flags, [("violating company", "major"), ("annual report lagging", "minor")])

    def test_status_flags(self):
        out, _ = self.il(dict(self.ACTIVE, status="מחוסלת מרצון", last_report_year=None))
        self.assertEqual([(r["flag"], r["severity"]) for r in out if r["type"] == "il_flag"], [("not active", "minor")])
        out, _ = self.il(dict(self.ACTIVE, status="מחוקה"))
        self.assertEqual([(r["flag"], r["severity"], r["status_en"]) for r in out if r["type"] == "il_flag"],
                         [("not active", "major", "struck off")])

    def test_name_and_unknown_number(self):
        out, urls = self.il(self.ACTIVE, number="Papaya Global")
        self.assertEqual((out[0]["type"], urls), ("il_note", []))
        out, _ = self.il(self.ACTIVE, missing=True)
        self.assertIn("has no company 515433167", out[0]["note"])

    def test_jobs_falls_back_and_names_unsupported_board(self):
        def refused(url):
            raise common.FetchError(f"HTTP 403 for {url}")
        out = list(web.jobs_report("https://www.acme.test/careers/", fetcher=refused))
        self.assertEqual([r["type"] for r in out], ["jobs_page_unreadable", "jobs_board_unknown"])

        def comeet(url):
            if "careers" in url:
                return '<script src="https://www.comeet.co/careers-api/api.js"></script>'
            raise common.FetchError(f"HTTP 404 for {url}")
        out = list(web.jobs_report("https://www.acme.test/careers/", fetcher=comeet))
        self.assertEqual((out[-1]["type"], out[-1]["provider"]), ("jobs_board_unsupported", "comeet"))

    def test_texas_forfeited_is_a_major_flag(self):
        rows = {"texas": [{"taxpayer_name": "ACME INC", "taxpayer_number": "32", "right_to_transact_business_code": "N"}]}

        def get(url):
            return json.dumps(next((v for k, v in rows.items() if k in url), [])).encode()
        out = list(us.us_states_report(["Acme"], fetcher=get))
        flag = next(r for r in out if r["type"] == "us_state_flag")
        self.assertEqual((flag["state"], flag["status"], flag["severity"]), ("TX", "forfeited", "major"))

    def test_quote_label_in_brackets(self):
        md = ("## Red flags\n- **Runway.** URL: https://example.test/a\n"
              "  Quote (table row): \"Net cash from operating activities (129) 1,243\"\n"
              "2. **Allegation.** https://example.test/b Quote (statement to N12): \"לא מכירים קשר\"\n## Gaps\n")
        self.assertEqual([f["quote"] for f in verify.parse_red_flags(md)],
                         ["Net cash from operating activities (129) 1,243", "לא מכירים קשר"])

    def test_javascript_page_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "national-registers.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("## Red flags\n- **Missing accounts.** https://kvk.test/app Quote: \"2023 - Jaarrekening\"\n")
            shell = "<html><head><script src='app.js'></script></head><body>Even geduld alsjeblieft</body></html>"
            out = list(verify.verify_reports([path], None, fetcher=lambda u: shell))
        self.assertEqual((out[0]["result"], out[-1]["js_page"]), ("js_page", 1))

    def test_bot_check_page_is_unreachable(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "press.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("## Red flags\n1. **Allegation.** https://news.test/a Quote: \"no such instructions were given\"\n")
            block = "<html><head><title>Radware Block Page</title></head><body>" + "x " * 400 + "</body></html>"
            out = list(verify.verify_reports([path], None, fetcher=lambda u: block))
        self.assertEqual(out[0]["result"], "unreachable")
        self.assertIn("bot check", out[0]["errors"][0])

    def test_one_word_alias_on_another_company_is_marked(self):
        aliases = ["Papaya Global", "Papaya", "Azimo"]
        self.assertEqual(sec.name_mismatch({"name": "Papaya Growth Opportunity Corp I"}, aliases), ["Papaya Global"])
        self.assertEqual(sec.name_mismatch({"name": "Papaya Global Ltd"}, aliases), [])
        self.assertEqual(sec.name_mismatch({"identifier": "Azimo Ltd, term loan"}, aliases), [])

    def test_usaspending_reads_past_a_page_of_other_recipients(self):
        def post(path, body):
            if path == "/search/spending_over_time/":
                return {"results": []}
            if body["filters"]["award_type_codes"] != ["A", "B", "C", "D"]:
                return {"results": []}
            if body["page"] == 1:
                return {"results": [{"Recipient Name": "AARON AZIMOV", "generated_internal_id": "x1"}],
                        "page_metadata": {"hasNext": True}}
            return {"results": [{"Award ID": "C9", "Recipient Name": "AZIMO INC", "Recipient UEI": "U", "Award Amount": 9.0,
                                 "generated_internal_id": "c9"}], "page_metadata": {"hasNext": False}}
        out = list(us.usaspending_report(["Azimo"], poster=post, today=dt.date(2026, 11, 24)))
        self.assertEqual([r["award_id"] for r in out if r["type"] == "usa_award"], ["C9"])
        self.assertNotIn("truncated", out[-1])


class SpainRunFixes(unittest.TestCase):
    # text as documents.pdf_text gives it for a BORME section A PDF, with a page header in the middle of an entry and
    # the words the text layer runs together ("ResultanteSuscrito", "Datosregistrales")
    PAGE1 = ("BOLETÍN OFICIAL DEL REGISTRO MERCANTIL\nNúm. 57\nJueves 25 de marzo de 2021\nPág. 1\n"
             "cve: BORME-A-2021-57-08\nVerificable en https://www.boe.es\nSECCIÓN PRIMERA\nEmpresarios\n"
             "Actos inscritos\nBARCELONA\n"
             "138541 - EVERYDAY SOFTWARE SOLUTIONS SL.\nNombramientos. ADM.UNICO: OTRA PERSONA. Datos registrales. "
             "T 1 , F 1, S 8, H B 1, I/A 2 ( 1.03.21).\n"
             "138542 - EVERYDAY SOFTWARE SL.\nRevocaciones. CONSEJERO: SIMON SEBASTIAN SCHMINCKE. Nombramientos. "
             "CONSEJERO: REID MUELLER CHRISTIAN;PETER SPECHT. Ampliación de capital. Capital: 33.310,50 Euros.\n")
    PAGE2 = ("BOLETÍN OFICIAL DEL REGISTRO MERCANTIL\nNúm. 57\nJueves 25 de marzo de 2021\nPág. 2\n"
             "cve: BORME-A-2021-57-08\nVerificable en https://www.boe.es\n"
             "ResultanteSuscrito: 116.314,95 Euros. Datosregistrales. T 46340 , F 75, S 8, H B 493653, I/A 8 (16.03.21).\n"
             "138558 - EVERYDAY SOFTWARE SL.\nReducción de capital. Importe reducción: 9.336,45 Euros. Resultante "
             "Suscrito: 106.978,50 Euros. Datos registrales. T 47437 , F 11,S 8, H B 493653, I/A 10 (16.03.21).\n")
    FIRST = ("75997 - EVERYDAY SOFTWARE SL.\nConstitución. Comienzo de operaciones: 16.09.16. Domicilio: CL ALABA "
             "NUM.61 (BARCELONA). Capital: 15.000,00 Euros. Nombramientos. CONSEJERO: ROMERO VENTURES SL. REPR.143 RRM: "
             "ROMERO DE VILLALONGA JORDI. CONSEJERO: SIMON SEBASTIAN SCHMINCKE. Datos registrales. T 45613 , F 156, S 8, "
             "H B 493653, I/A 1 ( 7.11.16).\n")

    def es(self, pages, **kw):
        texts = {"https://www.boe.es/borme/dias/2016/11/15/pdfs/BORME-A-2016-217-08.pdf": self.FIRST,
                 "https://www.boe.es/borme/dias/2021/03/25/pdfs/BORME-A-2021-57-08.pdf": self.PAGE1 + "\n\n" + self.PAGE2}
        return list(es.es_report("Everyday Software, S.L.", pages, fetcher=lambda u, accept=None: u.encode(),
                                 pdf_reader=lambda raw: texts[raw.decode()], **kw))

    def test_entries_parsed_across_a_page_break(self):
        out = self.es(["https://www.boe.es/borme/dias/2016/11/15/pdfs/BORME-A-2016-217-08.pdf",
                       "https://www.boe.es/borme/dias/2021/03/25/pdfs/BORME-A-2021-57-08.pdf"])
        entries = [r for r in out if r["type"] == "es_entry"]
        self.assertEqual([e["inscription"] for e in entries], [1, 8, 10])  # SOLUTIONS SL is another company
        self.assertEqual((entries[0]["inscribed"], entries[0]["address"]), ("2016-11-07", "CL ALABA NUM.61 (BARCELONA)"))
        self.assertEqual(entries[1]["capital"], [{"change": 33310.5, "resulting": 116314.95}])
        self.assertEqual(entries[2]["capital"], [{"change": -9336.45, "resulting": 106978.5}])
        self.assertEqual(entries[1]["cve"], "BORME-A-2021-57-08")
        summary = next(r for r in out if r["type"] == "es_summary")
        self.assertEqual(summary["capital"], 106978.5)
        board = {(o["role"], o["name"]) for o in summary["current_officers"]}
        self.assertIn(("CONSEJERO", "PETER SPECHT"), board)
        self.assertNotIn(("CONSEJERO", "SIMON SEBASTIAN SCHMINCKE"), board)  # appointed in 1, removed in 8
        self.assertIn(("REPR.143 RRM", "ROMERO DE VILLALONGA JORDI"), board)
        gap = next(r for r in out if r["type"] == "es_flag")
        self.assertEqual((gap["flag"], gap["missing"][:2]), ("inscriptions missing", [2, 3]))

    def test_dissolution_is_a_major_flag(self):
        body = ("Disolución. Voluntaria. Extinción. Datos registrales. T 1 , F 2, S 8, H B 9, I/A 3 (2.11.21).")
        acts, people, capital, reg = es.borme_parse(body)
        self.assertEqual((acts[:2], reg["inscription"]), (["Disolución", "Extinción"], 3))
        text = "1 - ACME SL.\n" + body + "\n"
        out = list(es.es_report("Acme", ["u"], fetcher=lambda u, accept=None: b"", pdf_reader=lambda raw: text))
        self.assertEqual([r["flag"] for r in out if r["type"] == "es_flag"], ["dissolution", "extinction"])

    def test_empresia_pages_and_daily_scan(self):
        pages = {"https://www.empresia.es/empresa/acme/":
                 '<a href="https://www.boe.es/borme/dias/2021/03/25/pdfs/BORME-A-2021-57-08.pdf">x</a>'
                 '<a href="/async/?t=EventosEntidad&amp;te=empresa&amp;x=1&amp;offset=30">more</a>',
                 "https://www.empresia.es/async/?t=EventosEntidad&te=empresa&x=1&offset=30":
                 '<a href="https://www.boe.es/borme/dias/2016/11/15/pdfs/BORME-A-2016-217-08.pdf">y</a>'}
        self.assertEqual(len(es.empresia_borme_pdfs("https://www.empresia.es/empresa/acme/", pages.get)), 2)
        sumario = {"data": {"sumario": {"diario": [{"seccion": [
            {"codigo": "A", "item": [{"identificador": "BORME-A-2026-1-08", "url_pdf": {"texto": "https://b/a.pdf"}},
                                     {"identificador": "BORME-A-2026-1-28", "url_pdf": {"texto": "https://b/m.pdf"}}]},
            {"codigo": "C", "apartado": [{"nombre": "BALANCES", "item": {"titulo": "ACME, S.L. (EN LIQUIDACIÓN)",
                                                                         "url_pdf": {"texto": "https://b/c.pdf"}}}]}]}]}}}

        def get(url, accept=None):
            if "sumario/20260105" in url:
                return json.dumps(sumario).encode()
            if "sumario" in url:
                raise common.FetchError(f"HTTP 404 for {url}")
            return b""
        out = list(es.es_report("Acme SL", scan_from="2026-01-04", scan_to="2026-01-05", fetcher=get,
                                pdf_reader=lambda raw: "", pause=0))
        notice = next(r for r in out if r["type"] == "es_notice")
        self.assertEqual((notice["apartado"], notice["date"]), ("BALANCES", "2026-01-05"))
        self.assertEqual(next(r for r in out if r["type"] == "es_scan")["borme_days"], 1)

    def test_brazil_partners_and_special_situation(self):
        company = {"razao_social": "OI S.A. - EM RECUPERACAO JUDICIAL", "descricao_situacao_cadastral": "ATIVA",
                   "situacao_especial": "RECUPERACAO JUDICIAL", "data_situacao_especial": "2016-06-29",
                   "qsa": [{"nome_socio": "EVERYDAY SOFTWARE, S.L.", "pais": "ESPANHA", "cnpj_cpf_do_socio": "43637458",
                            "qualificacao_socio": "Sócio Pessoa Jurídica Domiciliado no Exterior",
                            "data_entrada_sociedade": "2021-11-16", "faixa_etaria": "Não se aplica",
                            "nome_representante_legal": "JOSE ROGERIO", "cpf_representante_legal": "***976708**",
                            "qualificacao_representante_legal": "Procurador"}]}

        def get(url):
            return json.dumps({"message": "2026-11"} if url.endswith("/updated") else company)
        out = list(br.br_report("76.535.764/0001-43", get, regulators=False))
        self.assertEqual((out[0]["cnpj"], out[0]["data_month"]), ("76535764000143", "2026-11"))
        partner = out[1]
        self.assertEqual((partner["country"], partner["representative"]), ("ESPANHA", "JOSE ROGERIO"))
        self.assertNotIn("cpf_representante_legal", json.dumps(partner))  # no personal identifiers
        self.assertEqual(out[-1]["flag"], "special situation")
        self.assertEqual(list(br.br_report("123", get))[0]["type"], "br_note")

    def test_factorial_ats_named_and_us_flag_says_match_first(self):
        page = '<link href="https://assets.factorialhr.com/ats/packs/css/CompanyPages/index.css">'

        def get(url):
            if "careers" in url:
                return page
            raise common.FetchError(f"HTTP 404 for {url}")
        out = list(web.jobs_report("https://careers.acme.test/", fetcher=get))
        self.assertEqual((out[-1]["type"], out[-1]["provider"]), ("jobs_board_unsupported", "factorial"))
        flag = us.us_state_flag("CO", {"name": "Acme ! Inc", "status": "Delinquent"})
        self.assertIn("matched to the company", flag["match_first"])


class ItalyRunFixes(unittest.TestCase):
    def test_closed_company_has_no_overdue_flags(self):
        api = {"/company/09502116": {"company_name": "SATISPAY LIMITED", "company_status": "converted-closed",
                                     "type": "converted-or-closed", "date_of_cessation": "2019-05-17",
                                     "accounts": {"overdue": True}, "confirmation_statement": {"overdue": True}}}

        def fake(url, accept=None):
            path = url[len(uk.CH_API):].split("?")[0]
            if path in api:
                return json.dumps(api[path])
            raise common.FetchError(f"HTTP 404 for {url}")
        out = list(uk.ch_report("09502116", uk.CompaniesHouse(None, fetcher=fake), today=dt.date(2026, 11, 25)))
        self.assertFalse([r for r in out if r.get("flag") in ("accounts overdue", "confirmation statement overdue")])
        self.assertTrue(out[0]["accounts_overdue"])  # the profile still says so; only the flag is held back

    def test_lu_reads_each_quarter_once_for_several_companies(self):
        def block(rcs, end, equity):
            return (f"<Declarer><RcsNumber>{rcs}</RcsNumber><LegalUnitName>{rcs} SA</LegalUnitName>"
                    f"<Declaration type=\"CA_BILAN\"><StartDate>{end[:4]}-01-01</StartDate><EndDate>{end}</EndDate>"
                    f"<RCSDepositDate>{end[:4]}-05-31</RCSDepositDate><ID_Doc>{rcs}{end}</ID_Doc><Currency>EUR</Currency>"
                    f"<Label>Capitaux propres</Label><Data>{equity}</Data></Declaration></Declarer>")
        calls = []

        def streamer(url, rcs):
            calls.append((url, rcs))
            return [block("B1", "2025-12-31", 10), block("B2", "2025-12-31", -5)]
        dataset = {"resources": [{"title": "deposit-2026q2.xml", "url": "u/2026q2"}]}
        out = list(lu.lu_report(["B1", "b 2"], fetcher=lambda u: json.dumps(dataset), streamer=streamer,
                                today=dt.date(2026, 11, 25)))
        self.assertEqual(calls, [("u/2026q2", ("B1", "B2"))])
        summaries = [r for r in out if r["type"] == "lu_summary"]
        self.assertEqual([(s["rcs"], s["flags"]) for s in summaries], [("B1", 0), ("B2", 1)])
        flag = next(r for r in out if r["type"] == "lu_flag")
        self.assertEqual((flag["rcs"], flag["flag"]), ("B2", "negative equity"))

    def test_ashby_posting_ages(self):
        today = dt.date.today()
        recent, old = (today - dt.timedelta(days=10)).isoformat(), (today - dt.timedelta(days=400)).isoformat()
        board = {"jobs": [{"title": "A", "department": "Tech", "location": "Milan", "publishedAt": recent + "T08:00:00Z"},
                          {"title": "B", "department": "Tech", "location": "Milan", "publishedAt": old + "T08:00:00Z"}]}
        out = list(web.jobs_report("ashby:acme", fetcher=lambda u: json.dumps(board)))
        ages = next(r for r in out if r["type"] == "jobs_posting_ages")
        self.assertEqual((ages["dated_roles"], ages["oldest"], ages["newest"]), (2, old, recent))
        self.assertEqual(ages["posted_by_month"], {recent[:7]: 1})  # only the last 12 months are tallied

    def test_vat_name_or_hidden(self):
        italy = {"isValid": True, "name": "MOMENTUM S.P.A.", "address": "PIAZZA FIDIA 1 \n20159 MILANO MI\n",
                 "requestDate": "2026-11-25T00:00:00Z"}
        out = list(vat.vat_report("it", "IT 109 2736 0015", fetcher=lambda u: json.dumps(italy)))
        self.assertEqual((out[0]["vat_number"], out[0]["name"], out[0]["address"]),
                         ("IT10927360015", "MOMENTUM S.P.A.", "PIAZZA FIDIA 1, 20159 MILANO MI"))
        spain = {"isValid": True, "name": "---", "address": "---"}
        rec = list(vat.vat_report("ES", "B66854530", fetcher=lambda u: json.dumps(spain)))[0]
        self.assertIsNone(rec["name"])
        self.assertIn("does not disclose", rec["note"])
        self.assertEqual(list(vat.vat_report("US", "1"))[0]["type"], "vat_note")


class EntryPoint(unittest.TestCase):
    def test_mismatched_mrlib_stops_with_an_error(self):
        out, saved, version = [], common.emit, mr.mrlib.VERSION
        common.emit, mr.mrlib.VERSION = out.append, "0"
        try:
            code = mr.main(["gleif", "x"])
        finally:
            common.emit, mr.mrlib.VERSION = saved, version
        self.assertEqual(code, 1)
        self.assertEqual(out[0]["type"], "error")
        self.assertIn("mix of two releases", out[0]["error"])
        self.assertIsNone(mr.check_mrlib())

    def test_runs_from_another_directory_in_isolated_mode(self):
        import subprocess
        script = pathlib.Path(mr.__file__).resolve()
        with tempfile.TemporaryDirectory() as d:
            done = subprocess.run([sys.executable, "-I", str(script), "fr", "--help"], cwd=d,
                                  capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("fr_flag", done.stdout)


class RegisterRecordsHelp(unittest.TestCase):
    def printed_types(self, cc):
        """Record types the country's own module prints (mrlib/registers/<cc>.py)."""
        source = (pathlib.Path(registers.__file__).parent / f"{cc}.py").read_text(encoding="utf-8")
        return set(re.findall(r'"type": "(%s_[a-z_]+)"' % cc, source))

    def test_help_lists_exactly_the_record_types_each_command_prints(self):
        modules = {p.stem for p in pathlib.Path(registers.__file__).parent.glob("*.py")} - {"__init__", "vat"}
        self.assertEqual(set(registers.REGISTER_RECORDS), modules)  # every country module has a help entry
        for cc in registers.REGISTER_RECORDS:
            own = set(re.findall(r"^  (%s_[a-z_]+)\s" % cc, registers.REGISTER_RECORDS[cc], re.M))
            shared = set(re.findall(r"^  (%s_[a-z_]+)\s" % cc, registers.register_help(cc), re.M)) - own
            printed = self.printed_types(cc)
            self.assertEqual(own - printed, set(), "%s --help lists records mr.py never prints" % cc)
            self.assertEqual(printed - own - shared, set(), "%s prints records its --help leaves out" % cc)

    def test_each_country_command_shows_its_records(self):
        for cc in registers.REGISTER_RECORDS:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                mr.main([cc, "--help"])
            self.assertIn("%s_flag" % cc, out.getvalue())


class SingaporeRunFixes(unittest.TestCase):
    UEN_ROW = {"uen": "201928362E", "issuance_agency_desc": "ACRA", "uen_status_desc": "Registered",
               "entity_name": "ASPIRE FT HOLDING PTE. LTD.", "entity_type_desc": "Local Company",
               "uen_issue_date": "2019-08-28", "reg_street_name": "CECIL STREET", "reg_postal_code": "069545"}
    DETAIL = {"uen": "201928362E", "entity_name": "ASPIRE FT HOLDING PTE. LTD.",
              "company_type_description": "Private Company Limited by Shares", "entity_status_description": "Live Company",
              "registration_incorporation_date": "2019-08-28", "block": "158", "street_name": "CECIL STREET",
              "level_no": "09", "unit_no": "01", "building_name": "na", "postal_code": "069545",
              "account_due_date": "2027-07-31", "annual_return_date": "2026-09-28", "primary_ssic_code": "62021",
              "secondary_ssic_code": "64201", "primary_user_described_activity": "na", "no_of_officers": "14",
              "former_entity_name1": "A.F.T. SEA", "former_entity_name2": "ASPIRE SOUTH EAST ASIA",
              "former_entity_name3": "na", "name_of_audit_firm1": "na"}

    def sg(self, detail=None, siblings=(), uen_rows=None, query="201928362E", today=dt.date(2026, 11, 30)):
        urls, slept = [], []

        def get(url):
            urls.append(url)
            if "collections/2/metadata" in url:
                return json.dumps({"data": {"collectionMetadata": {"lastUpdatedAt": "2026-11-16T10:11:51+08:00"}}})
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            filters = json.loads(q["filters"][0])
            if q["resource_id"][0] == sg.SG_UEN_DATASET and "reg_postal_code" in filters:
                rows = [self.UEN_ROW] + list(siblings)
            elif q["resource_id"][0] == sg.SG_UEN_DATASET:
                rows = [self.UEN_ROW] if uen_rows is None else uen_rows
            else:
                rows = [detail if detail is not None else self.DETAIL]
            return json.dumps({"success": True, "result": {"records": rows}})
        return list(sg.sg_report(query, siblings=bool(siblings), fetcher=get, today=today, sleep=slept.append)), urls, slept

    def test_profile_from_both_datasets_paced(self):
        out, urls, slept = self.sg()
        p = out[0]
        self.assertEqual((p["status"], p["incorporated"], p["officers"], p["account_due_date"], p["data_date"]),
                         ("Live Company", "2019-08-28", 14, "2027-07-31", "2026-11-16"))
        self.assertEqual(p["address"], "158 CECIL STREET, #09-01, Singapore 069545")
        self.assertEqual(p["former_names"], ["A.F.T. SEA", "ASPIRE SOUTH EAST ASIA"])
        self.assertIn(sg.SG_DETAIL_DATASETS["A"], urls[1])  # the detail dataset for the name's first letter
        self.assertEqual(slept, [sg.SG_PAUSE])  # 4 datastore calls per 10 seconds
        self.assertFalse([r for r in out if r["type"] == "sg_flag"])

    def test_struck_off_and_overdue_accounts_flags(self):
        out, _, _ = self.sg(detail={**self.DETAIL, "entity_status_description": "Struck Off"})
        self.assertEqual([(f["flag"], f["severity"]) for f in out if f["type"] == "sg_flag"], [("not live", "major")])
        out, _, _ = self.sg(detail={**self.DETAIL, "account_due_date": "2026-07-31"})
        self.assertEqual([(f["flag"], f["severity"]) for f in out if f["type"] == "sg_flag"],
                         [("accounts past due date", "review")])

    def test_siblings_registered_only_and_name_sharing_first(self):
        sibs = [{"uen": "1", "entity_name": "GRAYLING ASIA PTE LIMITED", "uen_status_desc": "Registered"},
                {"uen": "2", "entity_name": "AFT SG 2 PTE. LTD.", "uen_status_desc": "Registered"},
                {"uen": "3", "entity_name": "ASPIRE FT PTE. LTD.", "uen_status_desc": "Registered"}]
        out, urls, _ = self.sg(siblings=sibs)
        got = [(r["name"], r["shares_name"]) for r in out if r["type"] == "sg_sibling"]
        # "Asia" from a former name does not count; the former name's initials (AFT) do
        self.assertEqual(got, [("AFT SG 2 PTE. LTD.", True), ("ASPIRE FT PTE. LTD.", True),
                               ("GRAYLING ASIA PTE LIMITED", False)])
        self.assertIn("Registered", urllib.parse.unquote(urls[-1]))

    def test_name_lookup_and_unknown(self):
        out, urls, _ = self.sg(query="Aspire FT Holding Pte. Ltd.")
        self.assertIn("ASPIRE FT HOLDING PTE. LTD.", urllib.parse.unquote_plus(urls[0]))
        out, _, _ = self.sg(uen_rows=[])
        self.assertEqual(out[0]["type"], "sg_note")

    def test_share_allotment_due_within_a_month(self):
        late = {"type": "SH01", "date": "2026-07-14", "description_values": {"date": "2025-10-31"}}
        f = uk.late_filing(late, "ltd")
        self.assertEqual((f["flag"], f["severity"], f["event_date"]), ("late filing", "minor", "2025-10-31"))
        self.assertEqual(f["days_late"], (dt.date(2026, 7, 14) - dt.date(2025, 11, 30)).days)
        self.assertIsNone(uk.late_filing({"type": "SH01", "date": "2025-11-20",
                                          "description_values": {"date": "2025-10-31"}}, "ltd"))

    def test_dotted_initials_are_one_word(self):
        self.assertEqual(gleif.distinctive_words("A.F.T. SEA"), {"aft", "sea"})
        self.assertFalse(us._name_match("A.F.T. SEA", "Sevastopol Sea Port"))
        self.assertTrue(us._name_match("A.F.T. SEA", "AFT SEA PTE. LTD."))
        self.assertTrue(us._name_match("AFT SEA", "A.F.T. SEA"))

    def test_warn_takes_several_names(self):
        tx = [{"job_site_name": "AFT US LLC", "notice_date": "2026-03-01T00:00:00.000", "total_layoff_number": "60",
               "city_name": "Austin"}]
        asked = []

        def get(url):
            asked.append(url)
            if url == us.CA_WARN:
                raise common.FetchError("HTTP 503")
            return json.dumps(tx).encode()
        out = list(us.warn_report(["Aspire", "AFT US LLC"], get))
        self.assertEqual([r["company"] for r in out if r["type"] == "warn_notice"], ["AFT US LLC"])
        self.assertEqual(asked.count(us.CA_WARN), 1)
        self.assertEqual(out[-1]["query"], ["Aspire", "AFT US LLC"])

    def test_board_names_from_company_name_and_unknown_jobs_host(self):
        self.assertEqual(web.board_labels("https://aspireapp.com/careers", ["Aspire"]), ["aspireapp", "aspire"])

        def get(url):
            if url.startswith("https://aspireapp.com"):
                return '<a href="https://people-jobs.com/public/careers/aspire">Open roles</a>'
            raise common.FetchError("HTTP 404")
        out = list(web.jobs_report("https://aspireapp.com/careers", fetcher=get, names=["Aspire"]))
        self.assertEqual((out[-1]["type"], out[-1]["provider"]), ("jobs_board_unsupported", "people-jobs.com"))


class SwitzerlandRunFixes(unittest.TestCase):
    ORG = ('<organisation xmlns="http://www.ech.ch/xmlns/eCH-0108/5"><organisationIdentification '
           'xmlns="http://www.ech.ch/xmlns/eCH-0098/5"><uid xmlns="http://www.ech.ch/xmlns/eCH-0097/5">'
           '<uidOrganisationIdCategorie>CHE</uidOrganisationIdCategorie><uidOrganisationId>{digits}'
           '</uidOrganisationId></uid><OtherOrganisationId xmlns="http://www.ech.ch/xmlns/eCH-0097/5">'
           '<organisationIdCategory>CH.HR</organisationIdCategory><organisationId>CH02040413776</organisationId>'
           '</OtherOrganisationId><organisationName xmlns="http://www.ech.ch/xmlns/eCH-0097/5">{name}'
           '</organisationName><legalForm xmlns="http://www.ech.ch/xmlns/eCH-0097/5">{form}</legalForm>'
           '</organisationIdentification><address xmlns="http://www.ech.ch/xmlns/eCH-0098/5"><street>Thurgauerstrasse'
           '</street><houseNumber>132</houseNumber><town>Glattpark (Opfikon)</town><swissZipCode>8152</swissZipCode>'
           '<cantonAbbreviation>ZH</cantonAbbreviation><countryIdISO2>CH</countryIdISO2></address></organisation>'
           '<uidregInformation xmlns="http://www.ech.ch/xmlns/eCH-0108/5"><uidregStatusEnterpriseDetail>{uid_status}'
           '</uidregStatusEnterpriseDetail></uidregInformation><commercialRegisterInformation '
           'xmlns="http://www.ech.ch/xmlns/eCH-0108/5"><commercialRegisterStatus>2</commercialRegisterStatus>'
           '<commercialRegisterEntryStatus>{hr_entry}</commercialRegisterEntryStatus></commercialRegisterInformation>'
           '<vatRegisterInformation xmlns="http://www.ech.ch/xmlns/eCH-0108/5"><vatStatus>2</vatStatus>'
           '<vatEntryDate>2012-01-01</vatEntryDate></vatRegisterInformation>')

    def org(self, digits="115234406", name="Climeworks AG", form="0106", uid_status="3", hr_entry="1"):
        return self.ORG.format(digits=digits, name=name, form=form, uid_status=uid_status, hr_entry=hr_entry)

    def poster(self, profile, hits):
        def post(action, body):
            if action == "GetByUID":
                return ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><GetByUIDResponse '
                        'xmlns="http://www.uid.admin.ch/xmlns/uid-wse"><GetByUIDResult><organisationType>'
                        + profile + '</organisationType></GetByUIDResult></GetByUIDResponse></s:Body></s:Envelope>')
            self.assertIn("climeworks</v5:organisationname>", body.lower())
            items = "".join('<uidEntitySearchResultItem xmlns="http://www.uid.admin.ch/xmlns/uid-wse/5"><organisation>'
                            + h + '</organisation><rating>99</rating></uidEntitySearchResultItem>' for h in hits)
            return ('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><SearchResponse '
                    'xmlns="http://www.uid.admin.ch/xmlns/uid-wse"><SearchResult>' + items
                    + '</SearchResult></SearchResponse></s:Body></s:Envelope>')
        return post

    def test_chz_profile_and_siblings(self):
        hits = [self.org(), self.org("339035229", "Climeworks International AG"),
                self.org("203560934", "Climeworks Deutschland GmbH, Dresden/DE", "0312", "5"),
                self.org("999999999", "Unrelated Carbon AG")]
        out = list(chz.chz_report("CHE-115.234.406", poster=self.poster(self.org(), hits), sleep=lambda s: None))
        profile = out[0]
        self.assertEqual((profile["type"], profile["uid"], profile["legal_form"], profile["uid_status"],
                          profile["commercial_register_entry"], profile["vat"], profile["canton"]),
                         ("chz_profile", "CHE-115.234.406", "Aktiengesellschaft (AG)", "definitive", "active",
                          "entered", "ZH"))
        self.assertEqual(profile["excerpt_url"],
                         "https://zh.chregister.ch/cr-portal/auszug/auszug.xhtml?uid=CHE-115.234.406")
        siblings = [r for r in out if r["type"] == "chz_sibling"]
        self.assertEqual([(r["uid"], r["foreign_seat"]) for r in siblings],
                         [("CHE-339.035.229", None), ("CHE-203.560.934", "Dresden, DE")])
        self.assertFalse([r for r in out if r["type"] == "chz_flag"])

    def test_chz_flags_deleted_and_liquidating(self):
        profile = self.org(name="Climeworks AG in Liquidation", uid_status="5", hr_entry="2")
        out = list(chz.chz_report("CHE115234406", siblings=False, poster=self.poster(profile, []),
                                  sleep=lambda s: None))
        flags = [r for r in out if r["type"] == "chz_flag"]
        self.assertEqual(len(flags), 3)
        self.assertTrue(all(r["severity"] == "major" for r in flags))

    def test_chz_name_lists_candidates(self):
        out = list(chz.chz_report("climeworks", poster=self.poster("", [self.org()])))
        self.assertEqual([r["type"] for r in out], ["chz_candidate", "chz_summary"])

    def test_month_end_deadline(self):
        self.assertEqual(uk._add_months(dt.date(2025, 11, 30), 9), dt.date(2026, 8, 31))
        self.assertEqual(uk._add_months(dt.date(2024, 2, 29), 12), dt.date(2025, 2, 28))
        self.assertEqual(uk._add_months(dt.date(2025, 1, 15), 1), dt.date(2025, 2, 15))

    def test_first_accounts_due_21_months_after_incorporation(self):
        aa = {"type": "AA", "date": "2025-03-01", "description_values": {"made_up_date": "2024-11-30"}}
        inc = dt.date(2023, 6, 7)
        # a first period of almost 18 months: due 21 months after incorporation (7 Mar 2025)
        self.assertIsNone(uk.late_filing(aa, "ltd", inc, dt.date(2024, 11, 30)))
        late = uk.late_filing({**aa, "date": "2025-03-20"}, "ltd", inc, dt.date(2024, 11, 30))
        self.assertEqual((late["due"], late["days_late"]), ("2025-03-07", 13))
        self.assertIn("s442(3)", late["rule"])
        # a later year keeps the 9-month rule, ending on the month's last day
        second = {"type": "AA", "date": "2026-09-16", "description_values": {"made_up_date": "2025-11-30"}}
        self.assertEqual(uk.late_filing(second, "ltd", inc, dt.date(2024, 11, 30))["due"], "2026-08-31")

    def test_shortened_period_gives_three_months_from_aa01(self):
        aa = {"type": "AA", "date": "2025-02-20", "description_values": {"made_up_date": "2024-06-30"}}
        # a plc's 6-month deadline is 31 Dec 2024; an AA01 filed 1 Dec 2024 gives until 1 Mar 2025
        self.assertIsNone(uk.late_filing(aa, "plc", None, None, [dt.date(2024, 12, 1)]))
        late = uk.late_filing({**aa, "date": "2025-03-10"}, "plc", None, None, [dt.date(2024, 12, 1)])
        self.assertEqual(late["due"], "2025-03-01")
        self.assertIn("s442(4)", late["rule"])

    def test_closed_end_fund_renamed_without_master_fund(self):
        holdings = [{"filer": "PG", "cik": "1", "fund": "Partners Group Private Equity (Master Fund), LLC",
                     "as_of": "2025-09-30"},
                    {"filer": "PG", "cik": "1", "fund": "Partners Group Private Equity Fund, LLC",
                     "as_of": "2026-09-30"}]
        self.assertEqual(sec.fund_trend_notes(holdings, per_filer=2), [])

    def test_jsf_page_is_reported_as_js_page(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "national-registers.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("## Red flags\n- **CFO left.** https://zh.chregister.ch/cr-portal/auszug/auszug.xhtml?uid=x "
                        "Quote: \"Aepli, Christoph\"\n")
            page = ("<html><body>" + "Handelsregister des Kantons Zuerich Dokumente " * 20
                    + "<input name='javax.faces.ViewState' value='1'/></body></html>")
            out = list(verify.verify_reports([path], None, fetcher=lambda u: page))
        self.assertEqual(out[0]["result"], "js_page")


def ca_page(status_html, filings, directors=("Jane Example",), isc=()):
    """A Corporations Canada profile page cut down to the parts ca.parse_page reads, in the page's own markup,
    with one of the hidden glossary modals that every real page carries."""
    modal = ('<section id="annualfilingTwoInRowOverdue" class="mfp-hide modal-dialog modal-content overlay-def">'
             '<h2 class="modal-title">Annual filings overdue</h2><p>Two consecutive annuals filings are overdue. '
             'Corporations Canada has sent a notice of its intent to dissolve the corporation.</p></section>')
    people = "".join(f'<li class="pad-bttm-md pad-rght-lg list-inline-block" ><b>{d}\n</b><br>1 Main St<br />'
                     'Toronto ON<hr class="brdr-bttm"/></li>' for d in directors)
    blocks = "".join(
        f'<div class="mrgn-bttm-sm mrgn-tp-md"><div class="row data-display-group"><div class="col-sm-3">'
        f'<p><span class="h3">{name}\n</span></p><p>1 Square<br />Montreal QC</p></div><div class="col-sm-9">'
        '<p style=margin-top:-5px;><strong>Type of interest or control:</strong></p>'
        '<p style=margin-top:-5px;>Owns, controls or directs 25% or more of shares </p>'
        '<p><strong>This individual holds the shares:</strong></p><p style=margin-top:-5px;>Indirectly </p>'
        '<p><strong>This individual is an individual with significant control over the corporation:</strong></p>'
        '<p style=margin-top:-5px;>Jointly </p><p><strong>This individual holds:</strong></p>'
        '<p style=margin-top:-5px;>More than 50% and up to 75% of the shares </p>'
        f'<p><strong>Start date (YYYY-MM-DD):</strong></p><p style=margin-top:-5px;>{start}</p></div></div></div>'
        for name, start in isc)
    items = "".join(f'<li>{y} -\n<span class="text-{"success" if st == "Filed" else "danger"}"><b>{st}</b></span>'
                    '</li>' for y, st in filings)
    return ('<main><div class="row"><div class="col-sm-3  text-left"><b>Status:</b></div>'
            f'<div class="col-sm-9 text-left">{status_html}</div></div>{modal}'
            '<header><span class="h2">Directors</span></header><section class="panel-body"><ul>' + people
            + '</ul></section><header class="panel-heading"><div class="row data-display-group"><div class="col-sm-6">'
            '<span class="h2">Individuals with significant control</span></div><div class="col-sm-6">'
            '<span><b>Last updated or confirmed (YYYY-MM-DD):</b> 2026-01-13</span></div></div></header>'
            '<div><span class="h3 mrgn-rght-sm">Current individuals with significant control: 1</span></div>'
            + blocks + '<header><span class="h2">Annual filings</span></header><b>Anniversary date (MM-DD):</b>'
            '</div></div><div class="row"><div class="col-sm-12">\n 01-01\n</div></div>'
            '<b>Status of annual filings:</b><ul class="list-styled">' + items + '</ul>'
            '<span class="h2">Corporate history</span></main>')


def ca_json(number, name, status, returns=(("2026", "2025-10-30"),), activities=()):
    return json.dumps([{"corporationId": number, "act": "Canada Business Corporations Act", "status": status,
                        "corporationNames": [{"CorporationName": {"name": name, "nameType": "Primary", "current": True,
                                                                  "effectiveDate": "2024-01-01"}}],
                        "adresses": [{"address": {"addressLine": ["1 Main St"], "city": "Toronto", "postalCode": "M5V",
                                                  "provinceCode": "ON", "countryCode": "CA", "current": True}}],
                        "directorLimits": {"minimum": 1, "maximum": 10}, "businessNumbers": {"businessNumber": "1"},
                        "annualReturns": [{"annualReturn": {"annualMeetingdate": m, "yearOfFiling": y,
                                                            "typeOfCorporation": "Non-distributing corporation with "
                                                                                 "50 or fewer shareholders"}}
                                          for y, m in returns],
                        "activities": [{"activity": {"activity": a, "date": d, "amalgamatingCorporation": c}}
                                       for a, d, c in activities]}, None])


class CanadaRegister(unittest.TestCase):
    def run_ca(self, number, api, page):
        def get(url):
            return api if "/api/corporations/" in url else page
        return list(ca.ca_report(number, fetcher=get, sleep=lambda s: None))

    def test_number_forms(self):
        self.assertEqual(ca.corporation_number("1563495-4"), "15634954")
        self.assertEqual(ca.corporation_number(" 15634954 "), "15634954")
        self.assertIsNone(ca.corporation_number("Example Corp."))
        self.assertIsNone(ca.corporation_number("1234 Canada Inc."))
        self.assertEqual(ca.format_number("15634954"), "1563495-4")

    def test_active_company_hidden_modal_is_not_a_flag(self):
        page = ca_page("Active", [("2026", "Filed"), ("2025", "Filed")], ("Jane Example", "John Sample"),
                       [("Pat Owner", "2024-01-01")])
        api = ca_json("15634954", "Example Financial Corp.", "Active",
                      activities=[("Amalgamation", "2024-01-01", "9540296")])
        out = self.run_ca("1563495-4", api, page)
        prof = out[0]
        self.assertEqual((prof["type"], prof["number"], prof["number_formatted"], prof["anniversary"],
                          prof["isc_confirmed"]), ("ca_profile", "15634954", "1563495-4", "01-01", "2026-01-13"))
        self.assertEqual([r["name"] for r in out if r["type"] == "ca_director"], ["Jane Example", "John Sample"])
        isc = next(r for r in out if r["type"] == "ca_isc")
        self.assertEqual((isc["name"], isc["holds_shares"], isc["control"], isc["share_band"], isc["start"]),
                         ("Pat Owner", "Indirectly", "Jointly", "More than 50% and up to 75% of the shares",
                          "2024-01-01"))
        self.assertEqual(next(r for r in out if r["type"] == "ca_activity")["amalgamating_corporation"], "9540296")
        self.assertFalse([r for r in out if r["type"] == "ca_flag"])  # the modal's "overdue" text is ignored

    def test_amalgamated_gives_successor(self):
        page = ca_page('Inactive - Amalgamated into\n<a href="fdrlCrpDtls.html?corpId=17577761">Example Tech Inc.'
                       '</a><br>\non 2026-01-01', [("2025", "Filed")])
        out = self.run_ca("10041092", ca_json("10041092", "Example Tech Inc.", "Inactive - Amalgamated"), page)
        succ = next(r for r in out if r["type"] == "ca_successor")
        self.assertEqual((succ["successor_number"], succ["successor_name"], succ["successor_date"]),
                         ("17577761", "Example Tech Inc.", "2026-01-01"))
        self.assertFalse([r for r in out if r["type"] == "ca_flag"])

    def test_dissolution_pending_and_overdue_filings(self):
        status = ('<span class="red">Active - Dissolution Pending (Non-compliance)</span><br/>'
                  '<a href="#annualfilingId" class="text-danger"><span class="text-danger">Annual filings overdue'
                  '</span></a>')
        page = ca_page(status, [("2026", "Overdue"), ("2025", "Overdue"), ("2024", "Filed")])
        out = self.run_ca("8284083", ca_json("8284083", "Example HVAC Inc.",
                                             "Active - Dissolution Pending (Non-compliance)"), page)
        flags = [(r["severity"], r["quote"]) for r in out if r["type"] == "ca_flag"]
        self.assertEqual(flags, [("major", "Active - Dissolution Pending (Non-compliance)"),
                                 ("major", "2026 - Overdue")])

    def test_one_overdue_filing_is_minor(self):
        self.assertEqual([f[0] for f in ca.flags("Active", [{"year": "2026", "status": "Due to be filed"},
                                                           {"year": "2025", "status": "Overdue"}])], ["minor"])
        self.assertEqual([f[0] for f in ca.flags("Dissolved for non-compliance", [])], ["major"])
        self.assertEqual(ca.flags("Inactive - Amalgamated", []), [])

    def test_unknown_number(self):
        out = self.run_ca("99999999", '["could not find corporation 99999999","Corporation 99999999 est inconnu."]',
                          "")
        self.assertEqual([r["type"] for r in out], ["ca_note"])

    def test_name_search_streams_open_data(self):
        rows = ["﻿Corporation number,Business number (BN),Corporate name - form 1,Corporate name - form 2,"
                "Governing legislation,Status,Status Detail,Anniversary date,Year of last annual filing,"
                "Date of last annual meeting,Street,Street 2,City/town,Province/territory,Country,Postal code,"
                "Minimum number of directors,Maximum number of directors",
                '15634954,887213023,Example Financial Corp.,,Canada Business Corporations Act,Active,,2024-01-01,'
                '2026,2025-10-30,"400 - 80 Spadina Avenue",,Toronto,ON,CA,M5V 2J4,1,13',
                "11111111,1,Examples Unrelated Inc.,,Canada Business Corporations Act,Active,,2020-01-01,2026,,"
                "1 St,,Calgary,AB,CA,T2P,1,10",
                "22222222,2,Example Payments Inc.,,Canada Business Corporations Act,Active,"
                "Active - Dissolution Pending (non-compliance),2019-08-06,2024,,1 St,,Toronto,ON,CA,M5V,1,10"]

        def streamer(url, on_line):
            self.assertIn("active-cbca", url)
            for r in rows:
                on_line(r.encode("utf-8"))
        out = list(ca.ca_report("Example", streamer=streamer))
        cands = [(r["number"], r["status_detail"]) for r in out if r["type"] == "ca_candidate"]
        self.assertEqual(cands, [("15634954", None), ("22222222", "Active - Dissolution Pending (non-compliance)")])
        self.assertEqual(out[-1]["candidates"], 2)


class RunFixesWealthsimple(unittest.TestCase):
    def test_lu_flags_a_missing_year_past_its_deadline(self):
        dataset = {"resources": [{"title": f"deposit-{q}.xml", "url": f"u/{q}"} for q in ("2026q3", "2024q3")]}
        fy23 = cdb_block("B216954", "2023-12-31", "2024-07-16", [("Capitaux propres", "330810.20")])
        out = list(lu.lu_report("B216954", fetcher=lambda u: json.dumps(dataset),
                                streamer=lambda url, rcs: [fy23] if url == "u/2024q3" else [],
                                today=dt.date(2026, 11, 30)))
        missing = next(r for r in out if r.get("flag") == "accounts not filed")
        self.assertEqual((missing["year_end"], missing["due"], missing["severity"]),
                         ("2024-12-31", "2025-07-31", "major"))

    def test_lu_does_not_flag_a_year_not_yet_due_in_the_quarters_read(self):
        dataset = {"resources": [{"title": "deposit-2025q2.xml", "url": "u/2025q2"}]}
        fy23 = cdb_block("B1", "2023-12-31", "2024-07-16", [("Capitaux propres", "1.00")])
        out = list(lu.lu_report("B1", fetcher=lambda u: json.dumps(dataset), streamer=lambda url, rcs: [fy23],
                                today=dt.date(2026, 11, 30)))
        self.assertFalse([r for r in out if r.get("flag") == "accounts not filed"])  # 2025q2 ends before 31 Jul 2025

    def test_gazette_after_solvent_wind_down_is_minor(self):
        self.assertIn("members'", uk.solvent_wind_down("GAZ2", ["members-voluntary-liquidation"]))
        self.assertIsNone(uk.solvent_wind_down("GAZ2", ["creditors-voluntary-liquidation"]))
        self.assertIsNone(uk.solvent_wind_down("GAZ2", []))
        self.assertIn("voluntary", uk.solvent_wind_down("GAZ2(A)", []))
        self.assertIsNone(uk.solvent_wind_down("GAZ1", []))  # a compulsory strike-off notice stays major


class HongKongTest(unittest.TestCase):
    LOCAL = [{"Brn": "63303940", "Chinese_Company_Name": "客路旅遊科技有限公司",
              "English_Company_Name": "Klook Travel Technology Limited",
              "Address_of_Registered_Office": "22/F, KINWICK CENTRE,, 32 HOLLYWOOD ROAD,, CENTRAL, HONG KONG",
              "Company_Type": "Private company limited by shares", "Date_of_Incorporation": "02-05-2014",
              "Re-domiciliation_Date": None}]
    FOREIGN = [{"Brn": "76050413", "Corporate_Name": "Hutchison Whampoa International (03/33) Limited",
                "Approved_name_for_carrying_on_business_in_H.K._Corporate": None, "Other_Corporate_Name_s": None,
                "Principal_Place_of_Business_in_H.K.": "48/F CHEUNG KONG CTR, 2 QUEEN'S RD CENTRAL, HONG KONG",
                "Place_of_Incorporation": "CAYMAN ISLANDS", "Company_Type": "Registered non-Hong Kong company",
                "Date_of_Registration": "21-12-2023"}]
    NO_MATCH = '<!DOCTYPE html><html><head><meta name="description" content="Maintenance Page For CR Portal"></head></html>'
    SVF = {"header": {"success": True}, "result": {"datasize": 2, "records": [
        {"name": "Klook Pay Limited", "local_address": "Central", "licence_no": "SVF0099", "effective_date": "2026-01-02"},
        {"name": "Travel Wallet Limited", "local_address": "Kowloon", "licence_no": "SVF0098", "effective_date": "2020-01-02"}]}}
    MSO = ("﻿Name of Licensee (English),Name of Licensee (Chinese),Branch Name (English),Branch Name (Chinese),"
           "Address (English only),Address Type (English),Address Type (Chinese),As at (Date)\n"
           "KLOOK FX LIMITED,,KLOOK,,\"1 QUEEN'S RD, CENTRAL\",Specified Premises,指明處所,30/11/2026\n"
           "KLOOK FX LIMITED,,KLOOK,,\"2 NATHAN RD, KOWLOON\",Specified Premises,指明處所,30/11/2026\n"
           "KLOOKUP EXCHANGE LIMITED,,X,,\"3 RD\",Specified Premises,指明處所,30/11/2026\n")

    def run_hk(self, query, local=None, foreign=None, licences=True):
        urls = []

        def get(url):
            urls.append(url)
            if url == hk.HKMA_SVF:
                return json.dumps(self.SVF)
            if url == hk.MSO_CSV:
                return self.MSO
            rows = local if "/local/" in url else foreign
            if not rows:  # the API answers no match with an HTML page and HTTP 400
                raise common.FetchError(f"HTTP 400 for {url}")
            return json.dumps(rows)
        return list(hk.hk_report(query, fetcher=get, licences=licences)), urls

    def test_brn_profile_and_licences_by_brand_word(self):
        out, urls = self.run_hk("63303940", local=self.LOCAL)
        p = out[0]
        self.assertEqual((p["type"], p["name_zh"], p["incorporated"], p["status"]),
                         ("hk_company", "客路旅遊科技有限公司", "2014-05-02", "live"))
        self.assertNotIn("redomiciled", p)
        self.assertIn("key3%5D=63303940", urls[0])
        self.assertEqual([r["licence_no"] for r in out if r["type"] == "hk_svf_licence"], ["SVF0099"])
        # one record per licensee, not per branch; "KLOOKUP" does not share the word "klook"
        self.assertEqual([r["name"] for r in out if r["type"] == "hk_mso_licence"], ["KLOOK FX LIMITED"])
        self.assertEqual(out[-1]["licences"], 2)

    def test_foreign_company_when_not_local(self):
        out, urls = self.run_hk("76050413", foreign=self.FOREIGN, licences=False)
        self.assertEqual((out[0]["type"], out[0]["place_of_incorporation"], out[0]["registered"]),
                         ("hk_foreign_company", "CAYMAN ISLANDS", "2023-12-21"))
        self.assertEqual(len(urls), 2)

    def test_brn_on_neither_register_is_flagged(self):
        out, _ = self.run_hk("99999998")
        self.assertEqual([(r["flag"], r["severity"]) for r in out if r["type"] == "hk_flag"],
                         [("not on the live register", "major")])

    def test_html_no_match_page_is_empty(self):
        self.assertEqual(hk.cr_rows(lambda u: self.NO_MATCH, "x"), [])

        def down(url):
            raise common.FetchError("HTTP 503 for x")
        with self.assertRaises(common.FetchError):
            hk.cr_rows(down, "x")

    def test_name_candidates_and_old_cr_number(self):
        two = self.LOCAL + [{**self.LOCAL[0], "Brn": "74733687", "English_Company_Name": "KLOOKUP LIMITED",
                             "Chinese_Company_Name": "NULL"}]
        out, urls = self.run_hk("KLOOK", local=two)
        self.assertEqual([r["brn"] for r in out if r["type"] == "hk_candidate"], ["63303940", "74733687"])
        self.assertIsNone(out[1]["name_zh"])
        self.assertIn("begins_with", urls[0])
        out, urls = self.run_hk("2092911")
        self.assertEqual((out[0]["type"], urls), ("hk_note", []))

    def test_brand_word(self):
        self.assertEqual(hk.brand_word("Klook Travel Technology Limited"), "klook")


class LateAccountsMaterialityTest(unittest.TestCase):
    def report(self, filings, today=dt.date(2026, 11, 30)):
        api = {"/company/12058758": {"company_name": "K LTD", "type": "ltd", "date_of_creation": "2019-06-19",
                                     "accounts": {}, "confirmation_statement": {}},
               "/company/12058758/filing-history": {"total_count": len(filings), "items": filings}}

        def fake(url, accept=None):
            path = url[len(uk.CH_API):].split("?")[0]
            if path in api:
                return json.dumps(api[path])
            raise common.FetchError(f"HTTP 404 for {url}")
        return {r["made_up_date"]: r for r in uk.ch_report("12058758", uk.CompaniesHouse(None, fetcher=fake), today=today)
                if r.get("flag") == "late accounts"}

    @staticmethod
    def aa(filed, made_up):
        return {"type": "AA", "date": filed, "transaction_id": filed, "description_values": {"made_up_date": made_up}}

    def test_a_few_days_late_once_is_minor(self):
        flags = self.report([self.aa("2025-10-01", "2024-12-31"), self.aa("2024-10-09", "2023-12-31"),
                             self.aa("2023-09-20", "2022-12-31"), self.aa("2022-09-20", "2021-12-31"),
                             self.aa("2021-09-20", "2020-12-31"), self.aa("2020-09-20", "2019-12-31")])
        self.assertEqual({k: v["severity"] for k, v in flags.items()}, {"2024-12-31": "minor", "2023-12-31": "minor"})
        self.assertIn("9 days late", flags["2023-12-31"]["materiality"])

    def test_over_thirty_days_or_repeated_is_major(self):
        flags = self.report([self.aa("2025-11-15", "2024-12-31"), self.aa("2023-09-20", "2022-12-31"),
                             self.aa("2022-09-20", "2021-12-31"), self.aa("2021-09-20", "2020-12-31"),
                             self.aa("2020-09-20", "2019-12-31")])
        self.assertEqual(flags["2024-12-31"]["severity"], "major")  # 46 days
        flags = self.report([self.aa("2025-10-12", "2024-12-31"), self.aa("2024-10-10", "2023-12-31"),
                             self.aa("2022-09-20", "2021-12-31"), self.aa("2021-09-20", "2020-12-31"),
                             self.aa("2020-09-20", "2019-12-31")])
        self.assertEqual({k: v["severity"] for k, v in flags.items()}, {"2024-12-31": "major", "2023-12-31": "major"})


class AustraliaRunFixes(unittest.TestCase):
    """Fixes from the Canva (Australia) run. Company names and numbers are made up."""

    VIEW = ('<table><caption><span></span>ABN details <span class="help"><a>help</a></span></caption><tbody>'
            '<tr><th>Entity name:</th><td><span itemprop="legalName">EXAMPLE HOLDINGS PTY. LTD.</span></td></tr>'
            '<tr><th>ABN status:</th><td>Active from 28&nbsp;Jun&nbsp;2012</td></tr>'
            '<tr><th>Entity type:</th><td><a>Australian Private Company</a></td></tr>'
            '<tr><th>Goods &amp; Services Tax (GST):</th><td>Registered from 01&nbsp;Jul&nbsp;2012</td></tr>'
            '<tr><th>Main business location:</th><td><span>NSW 2010</span></td></tr></tbody></table>'
            '<table><caption><span></span>Business name(s) <span class="help"><a>help</a></span></caption>'
            '<tr><td colspan="2">A business name is ...</td></tr><tr><th>Business name</th><th>From</th></tr>'
            '<tr><td><a href="x">EXAMPLE <img/></a></td><td>30&nbsp;Jul&nbsp;2019</td></tr></table>'
            '<table><caption><span></span>ASIC registration - ACN or ARBN or ARSN or ARFN</caption>'
            '<tr><td>684 000 001 <a href="x">View record on the ASIC website</a></td></tr></table>')
    HISTORY = ('<table><caption><span></span>ABN details <span class="help"><a>help</a></span></caption>'
               '<tr><th>Entity name</th><th>From</th><th>To</th></tr>'
               '<tr><td>EXAMPLE HOLDINGS PTY. LTD.</td><td>25&nbsp;Mar&nbsp;2025</td><td>(current)</td></tr>'
               '<tr><td>Example Inc.</td><td>28&nbsp;Jun&nbsp;2012</td><td>25&nbsp;Mar&nbsp;2025</td></tr>'
               '<tr><th>ABN Status</th><th>From</th><th>To</th></tr>'
               '<tr><td>Active</td><td>28&nbsp;Jun&nbsp;2012</td><td>(current)</td></tr></table>')

    @staticmethod
    def row(acn="684000001", name="EXAMPLE HOLDINGS PTY. LTD.", status="REGD", abn="13640000101", current="Y",
            current_name=None, since=None):
        return {"_id": int(acn), "Company Name": name, "ACN": acn, "Type": "APTY", "Class": "LMSH",
                "Sub Class": "PROP", "Status": status, "Date of Registration": "12/03/2025",
                "Date of Deregistration": None, "Current Name Indicator": current, "ABN": abn,
                "Current Name": current_name, "Current Name Start Date": since}

    def fetcher(self, companies, banned=(), credit=()):
        def get(url):
            if "abr.business.gov.au/ABN/View" in url:
                return self.VIEW
            if "AbnHistory" in url:
                return self.HISTORY
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            records = {au.COMPANIES: companies, au.BANNED_ORGS: list(banned),
                       au.CREDIT_LICENSEES: list(credit)}.get(q["resource_id"][0], [])
            return json.dumps({"success": True, "result": {"records": records}})
        return get

    def test_moved_abn_former_names_and_business_names(self):
        rows = [self.row(), self.row(name="EXAMPLE OLD NAME PTY LTD", current=None,
                                     current_name="EXAMPLE HOLDINGS PTY. LTD.", since="20/03/2025")]
        out = list(au.au_report("684 000 001", fetcher=self.fetcher(rows), today=dt.date(2026, 12, 1),
                                sleep=lambda s: None))
        company = out[0]
        self.assertEqual((company["type"], company["status"], company["registered"]),
                         ("au_company", "registered", "2025-03-12"))
        self.assertEqual(next(r for r in out if r["type"] == "au_former_name")["until"], "2025-03-20")
        abn = next(r for r in out if r["type"] == "au_abn")
        self.assertEqual((abn["entity_name"], abn["gst"], abn["acn"]),
                         ("EXAMPLE HOLDINGS PTY. LTD.", "Registered from 01 Jul 2012", "684000001"))
        self.assertEqual([(r["name"], r["from"]) for r in out if r["type"] == "au_business_name"],
                         [("EXAMPLE", "2019-07-30")])
        self.assertEqual([(r["entity_name"], r["to"]) for r in out if r["type"] == "au_abn_history"],
                         [("Example Inc.", "2025-03-25")])
        flags = {r["flag"]: r["severity"] for r in out if r["type"] == "au_flag"}
        self.assertEqual(flags, {"entity renamed in the last 24 months": "minor",
                                 "ABN does not end in the ACN": "info"})
        self.assertEqual((out[-1]["type"], out[-1]["flags"]), ("au_summary", 1))

    def test_strike_off_banned_and_suspended_licence(self):
        rows = [self.row(status="SOFF", abn="51684000001")]
        banned = [{"_id": 1, "BD_ORG_NAME": "EXAMPLE HOLDINGS PTY. LTD.", "BD_ORG_TYPE": "Credit banning",
                   "BD_ORG_START_DT": "10/04/2021", "BD_ORG_END_DT": None}]
        credit = [{"_id": 2, "CRED_LIC_NUM": "123456", "CRED_LIC_NAME": "EXAMPLE HOLDINGS PTY. LTD.",
                   "CRED_LIC_STATUS": "SUSP", "CRED_LIC_START_DT": "04/10/2010",
                   "CRED_LIC_STATUS_HISTORY": "Suspended 24/09/2024"}]
        out = list(au.au_report("684000001", fetcher=self.fetcher(rows, banned, credit), today=dt.date(2030, 1, 1),
                                sleep=lambda s: None))
        flags = sorted((r["severity"], r["flag"]) for r in out if r["type"] == "au_flag")
        self.assertEqual(flags, [("major", "ASIC status: strike-off action in progress"),
                                 ("major", "banned or disqualified organisation"),
                                 ("review", "credit licence status SUSP")])
        # looked up by ACN and by ABN, reported once
        self.assertEqual(len([r for r in out if r["type"] == "au_credit_licence"]), 1)

    def test_abn_finds_the_acn_and_name_lists_candidates(self):
        out = list(au.au_report("13 640 000 101", fetcher=self.fetcher([self.row()]), licences=False,
                                sleep=lambda s: None))
        self.assertEqual(out[0]["acn"], "684000001")
        rows = [self.row(), self.row("600000002", "EXAMPLE TRADING PTY LTD"),
                self.row("600000003", "UNRELATED PTY LTD")]
        out = list(au.au_report("Example", fetcher=self.fetcher(rows)))
        self.assertEqual([r["acn"] for r in out if r["type"] == "au_candidate"], ["684000001", "600000002"])

    def test_pdf_glyph_per_block_text_is_rejoined(self):
        text = documents.pdf_content_text(b"BT (M) Tj ET BT (o) Tj ET BT (d) Tj ET BT ( ) Tj ET BT (S) Tj ET "
                                          b"BT (l) Tj ET BT (a) Tj ET BT (v) Tj ET BT (e) Tj ET BT (Next line) Tj ET")
        self.assertEqual(text, "Mod Slave\nNext line")
        self.assertEqual(documents.pdf_content_text(b"BT (Note 1) Tj ET BT (a) Tj ET BT (b) Tj ET"), "Note 1\na\nb")

    def test_page_that_fetches_its_record_is_js_page(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "us-state-registry.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write('## Red flags\n- **Forfeited.** https://example.test/account/1 Quote: "Right to Transact '
                        'Business in Texas: FORFEITED"\n')
            page = ("<html><body>" + "Menu Taxes Transparency Economy Purchasing Programs About " * 40
                    + "<script>var apiUrl = '/data/1'; function load() { fetch(apiUrl).then(r => r.json()); }"
                    + "</script></body></html>")
            out = list(verify.verify_reports([path], None, fetcher=lambda u: page))
        self.assertEqual(out[0]["result"], "js_page")

    def test_same_day_insolvencies_are_one_event(self):
        base = OfficersLayoffsHiring
        api = base.officers_api(None, [base.appt("02222222", "liquidation", "2016-03-01"),
                                       base.appt("09999999", "dissolved", "2016-03-01")])
        out = list(uk.ch_officers("01234567", fake_ch(api)))
        flag = next(r for r in out if r["type"] == "ch_flag")
        self.assertEqual((flag["flag"], flag["severity"], flag["insolvency_events"]),
                         ("director of insolvent companies", "minor", 1))

class BrazilRunFixes(unittest.TestCase):
    """Fixes from the EBANX (Brazil) run. Companies, people and numbers are made up, except the check-digit cases."""

    def test_cnpj_from_root(self):
        self.assertEqual(br.cnpj_from_root("33000167"), "33000167000101")  # Petrobras's head office
        self.assertEqual(br.cnpj_from_root("44348262"), "44348262000117")

    def api(self, entities=(), sanctions=()):
        sub = {"razao_social": "ACME BRASIL LTDA", "natureza_juridica": "Sociedade Empresária Limitada",
               "descricao_situacao_cadastral": "ATIVA", "capital_social": 1520841700,
               "qsa": [{"nome_socio": "ACME HOLDING LTDA", "cnpj_cpf_do_socio": "33000167", "identificador_de_socio": 1,
                        "qualificacao_socio": "Sócio"},
                       {"nome_socio": "FULANO DE TAL", "cnpj_cpf_do_socio": "***123456**", "identificador_de_socio": 2,
                        "qualificacao_socio": "Administrador"}]}
        holding = {"razao_social": "ACME HOLDING LTDA", "natureza_juridica": "Sociedade Empresária Limitada",
                   "descricao_situacao_cadastral": "ATIVA",
                   "qsa": [{"nome_socio": "ACME GLOBAL LLC", "cnpj_cpf_do_socio": "44348262",
                            "identificador_de_socio": 1, "qualificacao_socio": "Sócio"}]}
        foreign = {"razao_social": "ACME GLOBAL LLC", "natureza_juridica": "Empresa Domiciliada no Exterior",
                   "descricao_situacao_cadastral": "ATIVA", "pais": "CAYMAN,ILHAS",
                   "nome_cidade_no_exterior": "GEORGETOWN", "qsa": []}
        pages = {"76535764000143": sub, "33000167000101": holding, "44348262000117": foreign}

        def get(url):
            if url.endswith("/updated"):
                return json.dumps({"message": "2026-11"})
            if "EntidadesSupervisionadas" in url:
                return json.dumps({"value": list(entities)})
            if "Gepad" in url:
                return json.dumps({"value": list(sanctions)})
            return json.dumps(pages[url.rsplit("/", 1)[1]])
        return get

    def test_chain_climbs_to_the_foreign_parent(self):
        out = list(br.br_report("76.535.764/0001-43", self.api(), chain=True, regulators=False))
        partner = next(r for r in out if r["type"] == "br_partner")
        self.assertEqual(partner["partner_cnpj"], "33000167000101")
        person = [r for r in out if r["type"] == "br_partner" and r["name"] == "FULANO DE TAL"][0]
        self.assertNotIn("partner_cnpj", person)
        self.assertEqual([(r["type"], r.get("chain_level")) for r in out if r["type"] in ("br_company", "br_foreign_parent")],
                         [("br_company", None), ("br_company", 1), ("br_foreign_parent", 2)])
        parent = out[-1]
        self.assertEqual((parent["country"], parent["city"]), ("CAYMAN,ILHAS", "GEORGETOWN"))
        self.assertEqual(out[0]["capital_brl"], 1520841700)  # reais, not centavos

    def test_bcb_regime_ban_and_fine(self):
        entities = [{"codigoTipoSituacaoPessoaJuridica": "7", "descricaoTipoSituacaoPessoaJuridica":
                     "Em Liquidação Extrajudicial", "nomeEntidadeInteresse": "ACME BRASIL LTDA",
                     "descricaoTipoEntidadeSupervisionada": "Instituição de Pagamento", "database": "2026-12-01"}]
        sanctions = [{"PAS": "1", "Nome": "ACME BRASIL LTDA", "Tipo_penalidade_1_instancia": "MULTA",
                      "Valor_da_multa_1_instancia": 25000.0, "Situacao": "MULTA PAGA"},
                     {"PAS": "2", "Nome": "ACME BRASIL LTDA", "Tipo_penalidade_1_instancia": "PROIBIÇÃO PARA ATUAR",
                      "Situacao": "EM CUMPRIMENTO"}]
        out = list(br.br_report("76535764000143", self.api(entities, sanctions), today=dt.date(2026, 12, 15)))
        self.assertEqual(next(r for r in out if r["type"] == "br_regulated")["status"], "Em Liquidação Extrajudicial")
        self.assertIn("12-01-2026", urllib.parse.unquote(next(r for r in out if r["type"] == "br_regulated")["url"]))
        self.assertEqual([r["fine_brl"] for r in out if r["type"] == "br_sanction"], [25000.0, None])
        flags = [(r["flag"], r["severity"]) for r in out if r["type"] == "br_flag"]
        self.assertEqual(flags, [("Banco Central special regime or closure", "major"),
                                 ("Banco Central barred the company", "major")])

    def test_cvm_offers_by_issuer_cnpj(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("oferta_resolucao_160.csv",
                       "CNPJ_Emissor;Nome_Emissor;Valor_Mobiliario;Valor_Total_Registrado;Agente_fiduciario\n"
                       "76.535.764/0001-43;Acme;Notas Comerciais;100000000.00;TRUSTEE S.A.\n"
                       "11.111.111/0001-11;Other;Debêntures;5.00;X\n".encode("latin-1"))
            z.writestr("oferta_distribuicao.csv", "CNPJ_Emissor;Nome_Emissor;Tipo_Ativo\n".encode("latin-1"))
        out = list(br.br_report("76535764000143", self.api(), regulators=False, offers=True,
                                bytes_fetcher=lambda u: buf.getvalue()))
        offer = next(r for r in out if r["type"] == "br_offer")
        self.assertEqual((offer["security"], offer["amount_brl"], offer["trustee"]),
                         ("Notas Comerciais", "100000000.00", "TRUSTEE S.A."))
        self.assertEqual(out[-1]["offers"], 1)

class MexicoRunFixes(unittest.TestCase):
    """Fixes from the Clip (Mexico) run. Companies and RFCs are made up."""

    B69 = ('"Información actualizada al 31 de diciembre de 2025; los listados ...",,,\n'
           'Listado completo de contribuyentes (Artículo 69-B del CFF),,,\n'
           'No,RFC,Nombre del Contribuyente,Situación del contribuyente,Publicación DOF definitivos\n'
           '1,ACM120101AB1,"ACME PAGOS, S.A. DE C.V.",Definitivo,25/06/2018\n'
           '2,OTR120101AB2,"OTRA, S.A. DE C.V.",Desvirtuado,\n').encode("cp1252")
    FIRMES = ("RFC,RAZON SOCIAL,TIPO PERSONA,SUPUESTO,FECHA DE PRIMERA PUBLICACION,ENTIDAD FEDERATIVA\n"
              "ACM120101AB1,ACME PAGOS SA DE CV,M,FIRMES,01/01/2014,CIUDAD DE MEXICO\n").encode("cp1252")
    EMPTY = b"RFC,RAZON SOCIAL,TIPO PERSONA,SUPUESTO,FECHA DE PRIMERA PUBLICACION,ENTIDAD FEDERATIVA\n"
    PES = ('<table id="GridViewEntidad"><tr id="GridViewEntidad_DXDataRow0"><td>65-999</td>'
           '<td>ACME AI, S.A. DE C.V., INSTITUCI&#211;N DE FONDOS DE PAGO ELECTR&#211;NICO</td><td>ACME</td>'
           '<td>INSTITUCIONES DE FONDOS DE PAGO ELECTR&#211;NICO</td><td><a href="/DetalleEntidad?q=abc&amp;x=1">'
           'DETALLE</a></td></tr><tr id="GridViewEntidad_DXDataRow1"><td>0695049</td><td>ACMEX SOFOM</td><td></td>'
           '<td>SOFOM</td><td>DETALLE</td></tr></table>')

    def bytes_get(self, url):
        if url.endswith("69-B.csv"):
            return self.B69
        return self.FIRMES if url.endswith("Firmes.csv") else self.EMPTY

    def test_sat_lists_by_rfc(self):
        out = list(mx.mx_report("acm120101ab1", fetcher=lambda u: "", bytes_fetcher=self.bytes_get))
        b = next(r for r in out if r["type"] == "mx_sat_69b")
        self.assertEqual((b["status"], b["list_as_of"]), ("Definitivo", "31 de diciembre de 2025"))
        self.assertEqual(next(r for r in out if r["type"] == "mx_sat_69")["list"], "FIRMES")
        self.assertEqual([r["flag"] for r in out if r["type"] == "mx_flag"],
                         ["SAT 69-B list: Definitivo", "SAT article 69 list: FIRMES"])
        self.assertEqual(out[-1]["flags"], 2)
        clean = list(mx.mx_report("OTR120101AB2", fetcher=lambda u: "", bytes_fetcher=self.bytes_get))
        self.assertEqual([r["status"] for r in clean if r["type"] == "mx_sat_69b"], ["Desvirtuado"])
        self.assertEqual(clean[-1]["flags"], 0)  # disproved: a fact, not a flag

    def test_cnbv_register_by_name(self):
        out = list(mx.mx_report("Acme", fetcher=lambda u: self.PES, bytes_fetcher=self.bytes_get))
        entity = next(r for r in out if r["type"] == "mx_cnbv_entity")
        self.assertEqual((entity["casfim"], entity["short_name"], entity["detail"]),
                         ("65-999", "ACME", "https://pes.cnbv.gob.mx/DetalleEntidad?q=abc"))
        self.assertIn("INSTITUCIÓN", entity["name"])
        self.assertEqual(out[-1]["cnbv_entities"], 1)  # ACMEX shares no whole word
        self.assertIsNone(out[-1]["rfc"])

    def test_verify_report_searches_a_pdf_text_layer(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "financials.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write('## Red flags\n- **Negative equity.** https://example.test/q3.pdf Quote: "SH0 1"\n')
            out = list(verify.verify_reports([path], None, fetcher=lambda u: tiny_text_pdf()))
        self.assertEqual(out[0]["result"], "confirmed")

    def test_quote_check_reads_a_local_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "q3.pdf")
            with open(path, "wb") as f:
                f.write(tiny_text_pdf())
            out, emit = [], common.emit
            common.emit = out.append
            try:
                no.quote_check(path, "SH0 1", None, 10)
                with open(path, "wb") as f:
                    f.write(b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj")
                no.quote_check(path, "SH0 1", None, 10)
            finally:
                common.emit = emit
        self.assertTrue(out[0]["found"])
        self.assertTrue(out[1]["no_text_layer"])


def objstm_pdf():
    """A PDF 1.5 file like a large offer document: the page tree, both pages and the font sit inside an object
    stream, the page tree lists page 2's object first, a page's words are split across text blocks placed by Tm,
    text carries marked-content property lists, and an image stream inflates past the decompression cap."""
    page_b = zlib.compress(b"/Span <</Lang (en-GB)>> BDC BT /F1 10 Tf 1 0 0 1 72 700 Tm (Excep) Tj ET EMC "
                           b"BT /F1 10 Tf 1 0 0 1 98 700 Tm (t as disclosed) Tj ET "
                           b"BT /F1 10 Tf 1 0 0 1 72 680 Tm (next line) Tj ET")
    page_a = zlib.compress(b"BT /F1 10 Tf 1 0 0 1 72 700 Tm (Cover) Tj ET")
    image = zlib.compress(b"\0" * 50_000)
    inner = [b"<< /Type /Pages /Kids [4 0 R 3 0 R] /Count 2 >>",
             b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 8 0 R >>",
             b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >>",
             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    offsets, body = [], b""
    for o in inner:
        offsets.append(len(body))
        body += o + b"\n"
    header = b" ".join(b"%d %d" % (n, off) for n, off in zip((2, 3, 4, 5), offsets)) + b"\n"
    objstm = zlib.compress(header + body)
    objs = [(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (6, b"<< /Type /ObjStm /N 4 /First %d /Length %d /Filter /FlateDecode >>\nstream\n" % (len(header), len(objstm))
             + objstm + b"\nendstream"),
            (7, b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(page_a) + page_a + b"\nendstream"),
            (8, b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(page_b) + page_b + b"\nendstream"),
            (9, b"<< /Type /XObject /Subtype /Image /Width 500 /Height 100 /BitsPerComponent 8 /Filter /FlateDecode "
                b"/Length %d >>\nstream\n" % len(image) + image + b"\nendstream")]
    return b"%PDF-1.7\n" + b"".join(b"%d 0 obj\n" % n + o + b"\nendobj\n" for n, o in objs)


class IndiaRunFixes(unittest.TestCase):
    """Fixes from the Zepto (India) run. Companies and announcements are made up."""

    IBBI = """<table><thead><tr><th>Type of PA</th></tr></thead><tbody>
      <tr><td> Public Announcement of Corporate Insolvency Resolution Process </td><td> 12-05-2025 </td>
      <td style="width:10%"> 26-05-2025 </td><td> Shelfco Retail Private Limited </td>
      <td> ACMEKART TECHNOLOGIES PRIVATE LIMITED </td><td> Mr. A. Professional </td>
      <!----<td>1 Road, Delhi</td>---->
      <td style="text-align:center"><a href=https://ibbi.gov.in//uploads/announcement/abc.pdf download>(7 KB)</a></td>
      <td> </td></tr>
      <tr><td> Public Announcement of Liquidation Process </td><td> 01-01-1970 </td><td> 01-01-1970 </td>
      <td> ACMEKART WHOLESALE PRIVATE LIMITED </td><td> </td><td> B. Liquidator </td>
      <td><a href=https://ibbi.gov.in//uploads/announcement/def.pdf download>(6 MB)</a></td><td></td></tr>
      <tr><td> Public Announcement of Corporate Insolvency Resolution Process </td><td> 01-02-2024 </td>
      <td> 15-02-2024 </td><td> Acmekartel Foods Private Limited </td><td> X Bank </td><td> C. IP </td>
      <td></td><td></td></tr>
    </tbody></table>"""
    SEBI = """<table id='sample_1'><tbody>
      <tr role='row' class='odd'><td>Jun 30, 2026</td>
      <td><a href="https://www.sebi.gov.in/enforcement/orders/jun-2026/order-in-the-matter-of-acmekart-wholesale_1.html"
      title="x" class="points"> Order in the matter of Acmekart Wholesale Private Limited </a></tr>
      <tr role='row' class='odd'><td>Jan 2, 2026</td>
      <td><a href="https://www.sebi.gov.in/enforcement/orders/jan-2026/other_2.html"> Order in the matter of Other Ltd </a></tr>
    </tbody></table>"""

    def test_ibbi_debtor_and_applicant_roles_and_sebi_orders(self):
        out = list(ind.ind_report(["Acmekart Technologies Pvt Ltd", "Acmekart Wholesale"],
                                  fetcher=lambda u: self.IBBI if "ibbi" in u else self.SEBI))
        anns = [(r["role"], r["corporate_debtor"]) for r in out if r["type"] == "ind_ibbi_announcement"]
        self.assertEqual(anns, [("applicant", "Shelfco Retail Private Limited"),
                                ("debtor", "ACMEKART WHOLESALE PRIVATE LIMITED")])  # Acmekartel shares no whole word
        liquidation = next(r for r in out if r.get("role") == "debtor")
        self.assertNotIn("date", liquidation)  # IBBI's 01-01-1970 means no date
        self.assertEqual(liquidation["pdf"], "https://ibbi.gov.in//uploads/announcement/def.pdf")
        flags = [r for r in out if r["type"] == "ind_flag"]
        self.assertEqual([(f["severity"], f["quote"]) for f in flags],
                         [("major", "Public Announcement of Liquidation Process ACMEKART WHOLESALE PRIVATE LIMITED")])
        orders = [r["title"] for r in out if r["type"] == "ind_sebi_order"]
        self.assertEqual(orders, ["Order in the matter of Acmekart Wholesale Private Limited"])
        self.assertEqual((out[-1]["debtor"], out[-1]["applicant"], out[-1]["sebi_orders"]), (1, 1, 1))

    def test_ibbi_unreachable_is_reported_not_fatal(self):
        def get(url):
            raise common.FetchError("HTTP 503")
        out = list(ind.ind_report(["Acmekart"], fetcher=get))
        self.assertEqual([r["part"] for r in out if r["type"] == "ind_unavailable"],
                         ["IBBI public announcements", "SEBI enforcement orders"])

    def test_pdf_text_reads_object_streams_in_page_order(self):
        saved = documents.MAX_PDF_DECODED
        documents.MAX_PDF_DECODED = 20_000  # the image alone inflates past this; it must be skipped, not decoded
        try:
            pages = documents.pdf_pages(objstm_pdf())
        finally:
            documents.MAX_PDF_DECODED = saved
        self.assertEqual(pages, ["Cover", "Except as disclosed\nnext line"])
        [r] = documents.pdf_text_records(objstm_pdf(), "udrhp.pdf", pages={2})
        self.assertEqual((r["type"], r["page"], r["of"]), ("pdf_page", 2, 2))
        self.assertTrue(no.find_quote(r["text"].lower(), "Except as disclosed")[0] >= 0)

    def test_verify_report_survives_a_socket_error_on_one_url(self):
        def get(url):
            if "big.pdf" in url:
                raise FileNotFoundError(2, "No such file or directory")  # as ssl raised mid-stream in the run
            return "<p>The board approved the plan on 1 May.</p>"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "financials.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write('## Red flags\n1. **A.** https://example.test/big.pdf Quote: "the auditor qualified its opinion"\n'
                        '2. **B.** https://example.test/p Quote: "The board approved the plan"\n')
            out = list(verify.verify_reports([path], None, fetcher=get))
        self.assertEqual([r.get("result") for r in out[:2]], ["unreachable", "confirmed"])
        self.assertEqual(out[-1]["unreachable"], 1)

    def test_fetch_turns_any_socket_error_into_a_fetch_error(self):
        saved = urllib.request.urlopen

        def broken(*args, **kwargs):
            raise FileNotFoundError(2, "No such file or directory")
        urllib.request.urlopen = broken
        try:
            with self.assertRaises(common.FetchError):
                common.fetch_bytes("https://example.test/big.pdf", None, retries=0)
        finally:
            urllib.request.urlopen = saved

    def test_sg_scheme_dissolution_is_minor(self):
        detail = {**SingaporeRunFixes.DETAIL, "entity_status_description": "Dissolved - Pursuant to Section 212(1)(D)"}
        out, _, _ = SingaporeRunFixes("sg").sg(detail=detail)
        self.assertEqual([(f["flag"], f["severity"]) for f in out if f["type"] == "sg_flag"],
                         [("dissolved under a scheme", "minor")])

    def test_darwinbox_board_is_named_unsupported(self):
        self.assertEqual(web.unsupported_board('<a href="https://acme.darwinbox.in/ms/candidate/careers">Jobs</a>'),
                         "darwinbox")


def two_page_pdf(encrypt=None):
    """Page 1 has a text layer; page 2 has none (a scanned page). With `encrypt`, a trailer naming that dictionary."""
    content = b"BT /F1 12 Tf 1 0 0 1 72 700 Tm (Disposal of assets 31,812) Tj ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>",
            b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 6 0 R >> >> /Contents 4 0 R >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Type /Page /Parent 2 0 R >>",
            b"<< /Type /Font /Subtype /Type1 >>"]
    if encrypt:
        objs.append(encrypt)
    body = b"%PDF-1.7\n" + b"".join(b"%d 0 obj\n" % (i + 1) + o + b"\nendobj\n" for i, o in enumerate(objs))
    trailer = b"trailer\n<< /Root 1 0 R" + (b" /Encrypt %d 0 R" % len(objs) if encrypt else b"") + b" >>\n%%EOF"
    return body + trailer


class NewZealandRunFixes(unittest.TestCase):
    def test_encrypted_pdf_is_named_not_misreported(self):
        pdf = two_page_pdf(b"<< /Filter /Standard /V 5 /R 6 /Length 256 >>")
        [r] = documents.pdf_text_records(pdf, "fs.pdf")
        self.assertEqual((r["type"], r["handler"], r["version"], r["revision"]), ("pdf_encrypted", "Standard", 5, 6))
        with self.assertRaises(ValueError):
            documents.pdf_pages(pdf)
        self.assertEqual(documents.pdf_plain_text(pdf), "")
        self.assertIsNone(documents.pdf_encryption(two_page_pdf()))

    def test_pages_without_text_are_named(self):
        [r] = documents.pdf_text_records(two_page_pdf(), "fs.pdf")
        self.assertEqual((r["type"], r["pages_without_text"]), ("pdf_text", "2"))
        p1, p2 = documents.pdf_text_records(two_page_pdf(), "fs.pdf", pages={1, 2})
        self.assertNotIn("no_text_layer", p1)
        self.assertTrue(p2["no_text_layer"])
        self.assertEqual(documents._page_ranges([1, 2, 3, 7, 9, 10]), "1-3,7,9-10")

    def test_verify_report_checks_a_cited_local_file_and_a_labelled_quote(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "run", "downloads", "nz-fs"))
            with open(os.path.join(d, "run", "downloads", "nz-fs", "fs24.pdf"), "wb") as f:
                f.write(two_page_pdf())
            with open(os.path.join(d, "outside.txt"), "w", encoding="utf-8") as f:
                f.write("Disposal of assets 31,812")
            path = os.path.join(d, "run", "financials.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("## Red flags\n"
                        "1. **Write-off.** Register documents list; local copy downloads/nz-fs/fs24.pdf\n"
                        '   Quote, from mr.py pdf-text page 1 as extracted (`mr.py quote-check` found it):"Disposal of assets 31,812"\n'
                        "2. **Outside the run folder.** `../outside.txt`\n"
                        '   Quote: "Disposal of assets 31,812"\n')
            out = list(verify.verify_reports([path], None, fetcher=lambda u: self.fail(u)))
        first, second = out[0], out[1]
        self.assertEqual(first["result"], "confirmed")
        self.assertTrue(first["matched_url"].endswith("fs24.pdf"))
        self.assertEqual(second["result"], "no_url")  # a file outside the report's folder is never read


def word_truetype_pdf():
    """A Word-style export: a simple TrueType font (one-byte codes) whose ToUnicode map declares a two-byte code
    space and leaves out a digit the page draws."""
    cmap = (b"begincmap 1 begincodespacerange <0000> <FFFF> endcodespacerange "
            b"3 beginbfchar <0041> <0041> <0042> <0042> <0031> <0031> endbfchar endcmap")
    content = b"BT /TT0 1 Tf 9 0 0 9 40 700 Tm [(AB)-3 (17)]TJ ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /TT0 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /TrueType /Encoding /WinAnsiEncoding /ToUnicode 6 0 R >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"]
    return b"%PDF-1.7\n" + b"".join(b"%d 0 obj\n" % (i + 1) + o + b"\nendobj\n" for i, o in enumerate(objs))


class IcelandRunFixes(unittest.TestCase):
    def test_simple_font_reads_one_byte_codes_whatever_its_map_declares(self):
        # read two bytes at a time, "AB" and "17" were one code each and came out empty (Controlant FS 2022-24)
        self.assertEqual(documents.pdf_pages(word_truetype_pdf()), ["AB17"])

    def report(self, d, url):
        path = os.path.join(d, "press.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'## Red flags\n1. **Convertible.** {url}\n   Quote: "the company is renegotiating its loan"\n')
        return path

    def test_verify_report_skips_a_path_robots_txt_bars_for_claude(self):
        fetched = []

        def get(url):
            fetched.append(url)
            if url.endswith("/robots.txt"):
                return "User-agent: Claude-User\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
            return "<p>The company is renegotiating its loan with its largest lender.</p>"
        with tempfile.TemporaryDirectory() as d:
            out = list(verify.verify_reports([self.report(d, "https://news.example.test/g/1")], None, fetcher=get))
        self.assertEqual(out[0]["result"], "robots_barred")
        self.assertEqual(out[-1]["robots_barred"], 1)
        self.assertEqual(fetched, ["https://news.example.test/robots.txt"])  # the article itself was never fetched

    def test_verify_report_fetches_when_robots_txt_allows_or_is_missing(self):
        def get(url):
            if url.endswith("/robots.txt"):
                raise common.FetchError(f"HTTP 404 for {url}")
            return "<p>The company is renegotiating its loan with its largest lender.</p>"
        with tempfile.TemporaryDirectory() as d:
            out = list(verify.verify_reports([self.report(d, "https://news.example.test/g/1")], None, fetcher=get))
        self.assertEqual(out[0]["result"], "confirmed")


class PdfLayoutText(unittest.TestCase):
    """pdf-text reads placed text by its place on the page (the Controlant financial statements)."""
    # a simple font whose digits are 556 wide and punctuation 278, like Univers in the Controlant files
    FONTS = {b"F1": (1, None, {**{c: 556.0 for c in range(48, 58)}, **{c: 278.0 for c in b"()., "},
                               **{c: 500.0 for c in range(65, 123)}}, None)}

    def text(self, content):
        return documents.pdf_content_text(content, self.FONTS)

    def test_words_drawn_as_separate_blocks_keep_their_spaces(self):
        content = (b"BT /F1 8.76 Tf 1 0 0 1 79.584 661.3 Tm (In) Tj ET "
                   b"BT 1 0 0 1 90.984 661.3 Tm (July) Tj ET BT 1 0 0 1 110.54 661.3 Tm (2023,) Tj ET")
        self.assertEqual(self.text(content), "In July 2023,")

    def test_figures_drawn_before_their_labels_follow_them(self):
        content = (b"BT /F1 9 Tf 1 0 0 1 406 674 Tm (80.611.741) Tj ET "
                   b"BT 1 0 0 1 470 674 Tm (184.890.281) Tj ET "
                   b"BT 1 0 0 1 47 674 Tm (Sales) Tj ET BT 1 0 0 1 47 650 Tm (Costs) Tj ET")
        self.assertEqual(self.text(content), "Sales 80.611.741 184.890.281\nCosts")

    def test_right_aligned_negative_stays_one_figure(self):
        # the figure, then a move back to draw "(" with padding and a lone space, all in one block
        content = (b"BT /F1 1 Tf 9 0 0 9 406.44 564.24 Tm [(31.)2 (551.)2 (973\\))]TJ "
                   b"-1.64 0 Td (\\(     )Tj ( )Tj ET")
        self.assertEqual(self.text(content), "( 31.551.973)")

    def test_a_drawn_space_survives_when_widths_overrun_the_next_block(self):
        # estimated widths run past where the next block is placed; the space the block drew still counts
        content = (b"BT /F1 10 Tf 1 0 0 1 72 700 Tm (no outstanding ) Tj ET "
                   b"BT 1 0 0 1 130 700 Tm (\\(i\\) criminal) Tj ET")
        self.assertEqual(self.text(content), "no outstanding (i) criminal")

    def test_font_widths_come_from_the_font_dictionaries(self):
        objects = {1: (b"<< /Subtype /TrueType /FirstChar 48 /Widths 2 0 R >>", None), 2: (b"[556 500]", None),
                   3: (b"<< /Subtype /Type0 /DescendantFonts [4 0 R] >>", None),
                   4: (b"<< /DW 1000 /W [3 [250 333] 10 12 500] >>", None)}
        self.assertEqual(documents._pdf_font_widths(objects, objects[1][0]), ({48: 556.0, 49: 500.0}, None))
        self.assertEqual(documents._pdf_font_widths(objects, objects[3][0]),
                         ({3: 250.0, 4: 333.0, 10: 500.0, 11: 500.0, 12: 500.0}, 1000.0))


def reportlab_pdf():
    """A ReportLab-style page: its content stream is ASCII85 over Flate, written as a filter array, and its font
    is a one-byte TrueType subset with its own ToUnicode map (code 1 is "a umlaut")."""
    cmap = b"begincmap 1 begincodespacerange <00> <7F> endcodespacerange 1 beginbfchar <01> <00E4> endbfchar endcmap"
    content = base64.a85encode(zlib.compress(b"BT 1 0 0 1 105 694 Tm /F3+0 7 Tf (Ertr\\001ge 7,894.51) Tj ET")) + b"~>"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F3+0 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /TrueType /FirstChar 0 /LastChar 127 /ToUnicode 6 0 R >>",
            b"<< /Length %d /Filter [ /ASCII85Decode /FlateDecode ] >>\nstream\n" % len(content) + content
            + b"\nendstream",
            b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"]
    return b"%PDF-1.3\n" + b"".join(b"%d 0 obj\n" % (i + 1) + o + b"\nendobj\n" for i, o in enumerate(objs))


class FallbackRunFixes(unittest.TestCase):
    """Fixes from the Bitpanda (Austria) fallback run."""

    def test_reportlab_filter_chain_is_decoded(self):
        self.assertEqual(documents.pdf_pages(reportlab_pdf()), ["Erträge 7,894.51"])

    def test_overseas_company_accounts_are_not_held_to_the_uk_deadline(self):
        item = {"type": "AA", "date": "2025-02-10", "description_values": {"made_up_date": "2023-12-31"}}
        self.assertIsNone(uk.late_filing(item, "oversea-company"))
        self.assertEqual(uk.late_filing(item, "ltd")["flag"], "late accounts")

    def test_quote_with_a_lost_apostrophe_still_matches(self):
        page = no.searchable_text("<p>The company’s investors sent a demand letter.</p>").lower()
        self.assertGreaterEqual(no.find_quote(page, "The company�s investors sent a demand letter")[0], 0)

    def test_quote_cut_short_with_its_own_full_stop_still_matches(self):
        page = no.searchable_text("<p>some of the issues were not resolved, and warned managers</p>").lower()
        self.assertGreaterEqual(no.find_quote(page, "some of the issues were not resolved.")[0], 0)

    def test_json_quote_with_keys_matches_its_values(self):
        body = json.dumps({"data": {"attributes": {"entity": {"status": "ACTIVE"},
                                                   "registration": {"status": "ISSUED", "corroborationLevel":
                                                                    "FULLY_CORROBORATED"}}}})
        page = no.searchable_text(body).lower()
        self.assertGreaterEqual(no.find_quote(page, '"status": "ACTIVE", "status": "ISSUED"')[0], 0)
        self.assertLess(no.find_quote(page, '"status": "LAPSED"')[0], 0)


if __name__ == "__main__":
    unittest.main()
