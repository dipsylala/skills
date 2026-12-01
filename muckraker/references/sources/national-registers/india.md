# India

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives India's registers.

An Indian company's Corporate Identification Number (CIN, 21 characters, such as `U46909MH2020PLC351339`) reads: listed (`L`) or unlisted (`U`), a five-digit industry code, the state (`MH`), the year of incorporation, the class (`PTC` private, `PLC` public), and the six-digit registration number. The CIN changes when the company becomes public or changes its main activity, but the registration number stays: Zepto's ran `U72900MH2020PTC351339`, `U46909MH2020PTC351339`, then `U46909MH2020PLC351339`. Match old and new CINs on the last six digits. GLEIF's `registered_as` for RA000394 is the CIN.

A company that moved its holding company to India from Singapore or the US merged the foreign parent into the Indian company under a scheme the NCLT approved. The foreign parent's register then shows it dissolved (in Singapore, "Dissolved - Pursuant to Section 212(1)(D)", which `mr.py sg` flags as minor): that is the merger, not distress.

## Profile and officers

- The Ministry of Corporate Affairs' portal (`https://www.mca.gov.in`) answers fetch tools with 403, robots.txt included; data.gov.in's company master data needs a registered API key. Record the MCA master data, charges and filings under Gaps.
- The free copies are closed to agents too. Tofler's terms forbid crawlers and scraping, and Falcon Ebiz's forbid access by "automated" means, so fetch neither, even where robots.txt allows a page. Zaubacorp and The Company Check answer with bot checks.
- A company that has filed a draft or updated draft red herring prospectus (DRHP or UDRHP) with SEBI lists every subsidiary with its ownership and dates in the restated financial statements' notes, and its directors and key managerial personnel with their appointment dates: use it as the group list and the officer list. The coordinator saves it once (SKILL.md step 3). Otherwise it is at `https://www.sebi.gov.in/sebi_data/attachdocs/<mon-yyyy>/<id>.pdf` (robots.txt allows it) or on a lead manager's site: read the chapters you need with `mr.py pdf-text <url or file> --pages <range>` (page numbers as a PDF reader counts them, which can run ahead of the printed ones).
- An abridged prospectus summarises the offer document: take audit opinions, litigation and figures from the full DRHP or UDRHP.

## Accounts

Filed financial statements (AOC-4) and annual returns (MGT-7) are paid documents on MCA. Under the Companies Act 2013 section 96, a company holds its first AGM within nine months of its first financial year end, and later AGMs within six months of the year end (by 30 September for a 31 March year), with no more than 15 months between two AGMs. A DRHP or UDRHP holds three years of restated consolidated accounts with the auditor's reports: leave those to the Financials agent. Charges registered to banks while the accounts report nil borrowings usually secure undrawn working-capital lines: check the borrowings note before treating them as hidden debt.

## Insolvency and notices

- IBBI public announcements (corporate insolvency, liquidation, voluntary liquidation): `mr.py ind` reads them (see "Records from mr.py"). Each names the corporate debtor and the applicant: a group company named only as the applicant is the creditor that started another company's insolvency, which is a fact, not a red flag.
- NCLT orders: `nclt.gov.in` answers fetch tools with 403. Orders that a web search finds are often on `efiling.nclt.gov.in/nclt/public/order_view.php?path=...`, which serves the PDF: read it with `mr.py pdf-text`.
- MCA's strike-off notices (STK-5, STK-7) are unreachable: record them under Gaps.

## Courts and regulators

- Courts: eCourts needs a CAPTCHA for every search, and Indian Kanoon answers with a Cloudflare challenge (its API is paid and needs registration): record Indian courts under Gaps. For a company with a DRHP or UDRHP, its chapter "Outstanding Litigation and Material Developments" lists criminal proceedings, regulatory actions, tax claims and material civil cases involving the company, its subsidiaries, promoters and directors, as of the document's date: read it and cite its pages. The coordinator says which agent reads it.
- SEBI enforcement orders: `mr.py ind` searches them by name. Read each order before using it: an order "in the matter of" the company may be a settlement or against someone else.
- Central Consumer Protection Authority (dark patterns, misleading advertising): its orders are listed at `https://ccpa.doca.gov.in/ccpa-orders` (title, date, order PDF).
- CCI: the order list is a form that needs a token: use a browser tool, or a web search limited to cci.gov.in.
- RBI (`rbi.org.in`, which refuses fetch tools) and the FSSAI licence register (FoSCoS, which did not answer): record under Gaps. A food business's state FDA actions (licence suspensions, a warehouse sealed) appear in the press and in the offer document's litigation chapter.

## Records from mr.py (`ind-<name>.jsonl`)

`mr.py ind "<name>" ["<former name>" ...]` searches each name on IBBI's public announcements and SEBI's enforcement orders (the first page of each search). Give the current name and every former name: Zepto was Kiranakart Technologies, and its IBBI record is under the old name.

- `ind_ibbi_announcement`: role (`debtor` or `applicant`), announcement type, dates, debtor, applicant, insolvency professional, and the announcement PDF.
- `ind_sebi_order`: date, title and order page.
- `ind_flag` (major): an IBBI announcement with the group company as the corporate debtor.
- `ind_unavailable`: a search that could not be read; search it in a browser tool.
- `ind_summary`: counts, and `more_pages` for a search with results past the first page (open those in a browser tool).
