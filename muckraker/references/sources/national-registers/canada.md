# Canada

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Canada's registers.

Most venture-backed Canadian companies are federal corporations under the Canada Business Corporations Act (CBCA). GLEIF's registration authority RA000072 is Corporations Canada, and GLEIF writes the corporation number with a hyphen before its last digit: `1563495-4` is corporation 15634954. An amalgamation creates a new corporation with a new number, and GLEIF and older records often keep the old one. The register shows the old number as "Inactive - Amalgamated into <name>" and links the successor; take the successor's number from there. A company incorporated in a province is in that province's register instead (see Provincial).

## Records from mr.py (`ca-<number>.jsonl`)

`mr.py ca <number>` reads Corporations Canada's API and profile page:
- `ca_profile`: names with dates, status, business number, registered office, type of corporation;
- `ca_successor`: for an amalgamated number, the company it became;
- `ca_activity`: incorporation, amalgamations with their partners' numbers, amendments, continuances;
- `ca_annual_filing`: each year's filing status;
- `ca_director`: directors' names, without appointment dates;
- `ca_isc`: individuals with significant control, with their share band and start date.

`mr.py ca "<name>"` lists every federal company whose name holds the name's distinctive words, from the daily open data, with its number and status; add `--inactive` for amalgamated and dissolved ones. Use it to find the group's other federal companies.

Flags:
- **Major `ca_flag`** (a red flag, established by the register): dissolved, dissolution pending, discontinued, or two consecutive annual filings overdue. For the last, the register says it "has sent a notice of its intent to dissolve the corporation".
- **Minor `ca_flag`**: one overdue annual filing. It goes under Facts.
- **"Inactive - Amalgamated" into a group company** is not a flag.

Without Python, open the profile page below; the API is `https://ised-isde.canada.ca/cc/lgcy/api/corporations/<number>.json?lang=eng`. Never use the old `www.ic.gc.ca/app/scr/cc/CorporationsCanada` path: that host's robots.txt disallows it.

## Profile and officers

- **Federal:** the Corporations Canada profile, `https://ised-isde.canada.ca/cc/lgcy/fdrlCrpDtls.html?corpId=<number, all digits>`, by fetch. It gives:
  - status, business number and registered office;
  - directors (no appointment dates);
  - individuals with significant control;
  - annual filings by year;
  - certificates (amalgamations, amendments, continuances).

  Every page carries hidden glossary text about overdue filings and intent to dissolve. Read the status only from the "Status" and "Status of annual filings" sections.
- **Group search:** the name search form at `https://ised-isde.canada.ca/cc/lgcy/fdrlCrpSrch.html` works in a browser tool. The open data on open.canada.ca ("Federal Corporations", daily CSVs) holds every federal company with its number, status, last annual filing year and address, but no directors.
- **Provincial:** Ontario Business Registry (a bot check: Gaps), Quebec's Registraire des entreprises (robots.txt bars all but its public search under `/RQAnonymeGR/GR/`: a browser tool only), BC Registry. Canada's Business Registries (`https://canadasbusinessregistries.ca`, linked from each federal profile) lists a federal company's extra-provincial registrations; it is a JavaScript app, so use a browser tool.
- **Regulated firms:** Wealthsimple's run found these:
  - The Bank of Canada's payment service provider registry (Retail Payments Activities Act), `https://www.bankofcanada.ca/regulatory-oversight/retail-payments/psp-registry/`, gives status, registration date, agents and a "Violations" column. It is built by JavaScript, so use a browser tool.
  - FINTRAC's administrative monetary penalties, `https://fintrac-canafe.canada.ca/pen/4-eng`, can be fetched.
  - The CSA National Registration Search, CIRO's dealer directory and enforcement pages, OSC decisions, and the FINTRAC MSB registry refused fetch tools (403, a Cloudflare check, a connection failure). Try each once in a browser tool. If it refuses, use search snippets marked `CHECKED: snippet` and record it under Gaps.

## Accounts

Private (non-distributing) corporations file no accounts publicly. The annual return records only the type of corporation (distributing or not, more than 50 shareholders or not): report the latest year filed and the type. Public issuers file on SEDAR+ (`https://www.sedarplus.ca`), which shows scripts a bot check; use a browser tool, else record it under Gaps. A private company controlled by a listed group is often described in its parent's or investors' filings (fair value, interest, consolidated results). Those belong to the Financials agent.

## Insolvency and notices

- **Federal status:** "Dissolved", "Dissolved for non-compliance", "Active - Dissolution Pending (Non-compliance)" or "Inactive - Discontinued" on a group company is a status other than active.
- **OSB:** the Office of the Superintendent of Bankruptcy's Bankruptcy and Insolvency Records Search needs a login and charges per search. Record it under Gaps.

## Courts

- **CanLII:** its robots.txt bars all but search engines, so do not script it. Open a search in a browser tool if it allows one; otherwise record Canadian courts under Gaps.
- **Ontario's court portal:** its terms forbid saving or sharing results, so do not use it.
- **Press instead:** search the press for the group's names with "class action" and "lawsuit", and cite the articles.
