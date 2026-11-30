# Denmark

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Denmark's registers.

## Profile and officers

CVR, `https://datacvr.virk.dk/enhed/virksomhed/<CVR number>`: scripts and fetch tools get a Cloudflare bot check, but a browser tool opens it with no check or login (its robots.txt asks for 10 seconds between pages). It shows the status (including bankruptcy and dissolution), form, share capital, financial year, current officers and their history, founders, auditor, legal owners with 5% or more (in bands, with dates), and the registration history (capital increases with their price, name and officer changes); the capital increases are the funding cross-check for step 4. Beneficial owners need a MitID login: record them under Gaps. The CVR system-to-system access (`distribution.virk.dk/cvr-permanent`) answers 401 without a registered account, and cvrapi.dk's robots.txt forbids scripted use of its API: leave both. GLEIF's `registered_as` for a Danish entity (registration authority RA000170) is its CVR number

## Accounts

Filed annual reports, an open Elasticsearch index: `http://distribution.virk.dk/offentliggoerelser/_search?q=cvrNummer:<CVR number>&size=100` lists each filing with its period, approval date (`godkendelsesdato`), publication time, correction flag, and documents: the report as PDF or iXBRL, the XBRL, `AARSRAPPORT_ESEF` for an IFRS report, and `KONCERNREGNSKAB_FOR_OVERLIGGENDE_MODER`, the parent's group accounts filed by a subsidiary that prepares none of its own (ÅRL § 112), which names the parent. The index has no company names. The index and the documents on regnskaber.virk.dk are explicitly http, as the Business Authority's documentation gives them (`https://datacvr.virk.dk/artikel/system-til-system-adgang-til-regnskabsdata`): neither host answers https, and a browser that upgrades the address to https times out. Documents are sent gzip-compressed (use `curl --compressed`). The XBRL (Danish taxonomy: fsa figures, cmn officers and auditor, arr auditor's report, gsd report details) gives the figures, the executive and supervisory boards, the going-concern note, the auditor's remarks, and the subsidiaries note; group figures carry the consolidated member, and IFRS groups file iXBRL. Accounts must be received within 6 months of the year end, 4 for class D (ÅRL § 138; 5 months for years ending before 31 December 2020, with COVID-19 extensions for 2019 and 2020): a late year whose year end fell in the last three years is a red flag

## Insolvency and notices

Statstidende's robots.txt forbids automated access to all but its home and help pages: leave it. Bankruptcy, compulsory dissolution, and liquidation show in the status and registration history on datacvr

## Records from mr.py (`dk-<CVR>.jsonl`)

A `parent_group_accounts` link means the company has a parent. In a `dk_accounts_year` record from an IFRS report, `reported` holds the group's figures when the report is consolidated. A going-concern `dk_flag` (`severity: review`) needs reading: a material uncertainty, or reliance on a parent's letter of support, is a red flag. The index and reports are served over plain http only (each record's `transport`), so confirm a red flag from them on datacvr (in a browser tool, over https) before reporting it. The officers are those named at each year end: spend your effort on datacvr (the profile section above) for the current status, the current officers and their history, the owners, and the capital increases.
