# New Zealand

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives New Zealand's registers. Checked with a New Zealand main target (Halter, December 2026).

A venture-backed New Zealand company is often a "flip": its shares sit under a US holding company (usually in Delaware), the New Zealand company keeps the staff and R&D and bills the parent for services, and the register shows the US parent as 100% shareholder and "Ultimate holding company". Record both. The parent raises the rounds, so the New Zealand company's share capital never matches them.

## Profile and officers

The Companies Office register refuses all scripts (its robots.txt is `Disallow: /`), its documents included; use a browser tool:
- Detail page `https://app.companiesoffice.govt.nz/companies/app/ui/pages/companies/<company number>/detail`: status, NZBN, incorporation date, annual return month, financial reporting month (the balance month), directors with appointment dates, shareholders, ultimate holding company, and the document list. The `/directors`, `/shareholdings` and `/documents` tabs hold the history: click "Show History" (it opens in place; no URL parameter does it).
- Group companies: `https://app.companiesoffice.govt.nz/companies/app/ui/pages/companies/search?q=<name>&entityTypes=ALL&entityStatusGroups=ALL&mode=standard&type=entities`.
- Directors' other companies: `https://app.companiesoffice.govt.nz/companies/app/ui/pages/individual/search?q=<name>&roleType=ALL&indEntityTypes=ALL&indDirStatus=ALL&indEntityStatusGroups=ALL&indShrStatus=ALL&mode=standard` (`roleType=DDIR` lists disqualified directors).
- A shareholder history that moves to a US company on one date, with "Particulars of ultimate holding company" filed at the same time, dates the flip. A founder who left the shareholder list on that date has not by that alone left the company.
- The Companies Office and NZBN APIs (`api.business.govt.nz`) answer 401 without a registered subscription key, and the bulk data needs an access agreement: do not register or accept terms.

## Accounts

Only some companies file financial statements: large companies and Financial Markets Conduct (FMC) reporting entities. Since 29 September 2025 a New Zealand company that is a subsidiary of a company incorporated outside New Zealand is large if, in each of the 2 preceding accounting periods, its group's total assets were more than NZ$22 million or its total revenue more than NZ$11 million. For a company 25% or more owned overseas (by shares) the figures are NZ$66 million and NZ$33 million. Statements are due "5 months from the balance date for large companies" and 4 months for FMC reporting entities (`https://companies-register.companiesoffice.govt.nz/help-centre/financial-reporting/who-needs-to-submit-financial-statements/`, which scripts may fetch). Compare each Financial Statements date on the documents tab with the balance date plus the deadline: the register does not mark late filings. A company with no filed statements may simply be under the thresholds.

The statements are PDFs on the register's barred host, so neither a script nor an agent's browser may open them: the coordinator asks the user to download them (SKILL.md step 3) and gives you the local copies. Expect scans (`mr.py pdf-text` reports `pages_without_text`) and encrypted PDFs (`pdf_encrypted`); cite the register's documents tab and the local path.

## Insolvency and notices

- The register status (Registered, In Liquidation, In Receivership, Removed) and the document list.
- Insolvency and Trustee Service register, in a browser tool: `https://app.insolvency.govt.nz/ui/public/search/insolvency-register?insolvencyType=Company&insolvencySearchTerms=<name>&page=1&pageSize=20`. `Company` covers the Official Assignee's liquidations; `insolvencyType=Personal` covers directors' bankruptcies and no-asset procedures.
- NZ Gazette, in a browser tool (its search is barred to scripts): `https://gazette.govt.nz/home/search?keyword=%22<name>%22`, with the name in quotes, since the unquoted search is fuzzy. Private liquidators' and receivers' appointments and removals appear here. A notice page found this way (`/notice/id/<id>`) may be fetched.
- PPSR (security interests with the company as debtor) needs a RealMe login: record it under Gaps, and say so when the company guarantees a group facility.

## Courts and regulators

- Employment Relations Authority, in a browser tool (its robots.txt bars the determinations pages to scripts): `https://determinations.era.govt.nz/determinations/DeterminationSearchForm?Parties=<name>&action_doSearch=Search`.
- NZLII answers fetch tools with 403, and Judicial Decisions Online and the Courts of New Zealand search both bar their search pages: search the web with a site filter for nzlii.org, courtsofnz.govt.nz and justice.govt.nz, and record the court search itself under Gaps.
- Commerce Commission case register, in a browser tool: `https://www.comcom.govt.nz/case-register/?keywords=<name>&q=<name>` (fuzzy: read the first page).
- FMA (warnings, enforcement, licensed providers): only for a licensed financial firm. Its site search answers fetch tools with 403, so use a browser tool or a site-filtered search. The Disclose register of regulated offers is browser only (`app.mbieregisters.govt.nz` bars all scripts).
- Overseas Investment Office decisions: for an overseas-owned company that may have bought land, a site-filtered search of linz.govt.nz.
- NZX: only for a listed issuer.

No `mr.py` command covers New Zealand: every register route is barred to scripts or needs a key.
