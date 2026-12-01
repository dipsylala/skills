# Australia

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Australia's registers.

An Australian company has a 9-digit ACN and usually an 11-digit ABN. The ABN usually ends in the ACN, but not always: a company that re-registered from abroad keeps the ABN its earlier self held under a new ACN (Canva, Inc. became Canva Australia Holdings Pty Ltd in 2025, with ACN 684 850 075 and the old ABN 13 640 855 101). Take the ACN from the ABN record or from `mr.py au`, never from the ABN's last digits. GLEIF's registration authority RA000014 is ASIC's Register of Companies, and its `registered_as` is the ACN.

## Profile and officers

- **`mr.py au <ACN>`** (see below) reads ASIC's weekly company dataset and ABN Lookup: status, type, registration and deregistration dates, former names, ABN and GST status, business names, and the ABN's former entity names, which show a renamed or re-registered parent. `mr.py au "<name>"` lists the companies whose current or former name shares a word with it: run it to find the group's other Australian companies. Registered foreign companies (ARBNs) are not in the dataset.
- **ASIC Connect** (a browser tool): `https://connectonline.asic.gov.au/RegistrySearch/faces/landing/panelSearch.jspx?searchTab=search&searchText=<ACN>&searchType=OrgAndBusNm` shows the current status, registered office locality, and the full list of documents lodged with their form names and dates, free. Read the list for financial reports and their lodgement dates, auditor resignations or appointments, deeds of cross guarantee (a wholly-owned company covered by one stops lodging its own report), and insolvency forms. The link works for the first search in a tab: open a new tab for each further company. Officers, shareholders, extracts and the documents themselves are paid: Gaps.
- **Regulated firms:** `mr.py au` checks ASIC's banned and disqualified organisations register and its AFS and credit licensee registers. AUSTRAC refused scripts in the Canva run (403): try its register in a browser only for a remitter or other reporting entity.

## Accounts

Large proprietary companies (two of: consolidated revenue of A$50m or more, gross assets of A$25m or more, 100 or more employees) lodge an audited financial report with ASIC within four months of the financial year end, unless ASIC has granted relief ([ASIC](https://www.asic.gov.au/regulatory-resources/financial-reporting-and-audit/preparers-of-financial-reports/large-proprietary-companies-that-are-not-disclosing-entities)). The reports are paid documents, so list them under Gaps, but compare each report's lodgement date in ASIC Connect's document list with its year end: one lodged more than four months after it is late. Search ASIC's media releases (`site:asic.gov.au "<company name>"`) too: ASIC publishes the infringement notices it issues for late lodgement (the Canva group paid A$792,000 in 2026). The press often reports the figures in filed reports (revenue, result): leave them to the Financials agent.

The ATO's Corporate Tax Transparency report (total income, taxable income and tax payable for large companies) is on data.gov.au as yearly spreadsheets, under a path its robots.txt bars to scripts: record it under Gaps unless the user supplies the file.

## Insolvency and notices

- The ASIC status from `mr.py au` or ASIC Connect: external administration, strike-off action or deregistration of a group company.
- ASIC Published Notices (a browser tool; it answered a script with a challenge): `https://publishednotices.asic.gov.au/browsesearch-notices?appointment=All&companynameoracn=<ACN>&noticestate=All&archvd=0` lists insolvency, winding-up and deregistration notices by ACN.

## Courts

Record Australian courts under Gaps unless a browser search opens. In the Canva run, the Federal Court's judgment search was behind a captcha and Cloudflare, AustLII's robots.txt barred Claude's crawlers and its site showed a verification page, the Commonwealth Courts Portal's robots.txt barred everything, and NSW Caselaw did not respond. Search the press for the group's names with "Federal Court" instead, and mark what you find as snippets.

## Records from mr.py (`au-<ACN>.jsonl`)

`au_company` is the dataset's row: ACN, name, type, class and sub-class codes, the status code and its meaning (ASIC's code table: REGD registered, EXAD under external administration and/or controller appointed, SOFF strike-off action in progress, DRGD deregistered), registration and deregistration dates, and ABN. `au_former_name` is an earlier company name, with the date the current one started. `au_abn` gives ABN Lookup's entity name, ABN status, entity type, GST and location; `au_business_name` each business name held; `au_abn_history` each former entity name on the ABN with its dates. `au_banned_org`, `au_afs_licence` and `au_credit_licence` are register entries found by ACN or ABN. `au_flag`:

- **Major:** an ASIC status other than registered (check the reason in ASIC Connect: a planned deregistration of a dormant group company is routine), or a banned or disqualified organisation.
- **Minor:** ABN cancelled, or the entity renamed in the last 24 months: check for a re-registration or a change of parent (see SKILL.md step 1).
- **Review:** a credit licence that is not approved and current; the record's history says why.
- **Info:** an ABN that does not end in the ACN: the ABN came from an earlier entity, which `au_abn_history` names.

The dataset is a weekly snapshot with no officers, documents or accounts: spend your searches on ASIC Connect's document list, ASIC's media releases, published notices, and Gaps.
