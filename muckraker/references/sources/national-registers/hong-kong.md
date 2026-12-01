# Hong Kong

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Hong Kong's registers.

Since 27 December 2023 the Companies Registry identifies companies by their 8-digit Business Registration Number (BRN, the "Unique Business Identifier") instead of the old CR number (7 digits, or "F" and digits for a non-Hong Kong company). GLEIF's `registered_as` for a Hong Kong LEI (RA000388) is usually the BRN. The CR's mapping lists (`https://www.cr.gov.hk/en/electronic/e-servicesportal/e-search/lists_for_the_mapping.htm`; the local-company list is a 277 MB CSV) give the old CR number for companies registered before that date. Many Hong Kong-headquartered startups sit under a Cayman or BVI holding company: the Hong Kong company is then the operating subsidiary, and the holding's registers are paid (Cayman's General Registry needs an account; BVI's VIRRGIN needs registration). Record those under Gaps and take the holding's facts from GLEIF and its SEC filings.

## Profile and officers

- **Profile, free:** the CR's open-data API for live local companies. Query it by BRN, `https://data.cr.gov.hk/cr/api/api/v1/api_builder/json/local/search?query[0][key1]=Brn&query[0][key2]=equal&query[0][key3]=<BRN>`, or by name prefix, with `key1=Comp_name&key2=begins_with&key3=<name>` (English or Chinese).
  - It returns the English and Chinese names, registered office, company type, incorporation date and re-domiciliation date, and is updated daily.
  - It lists live companies only: a company present is live, and a company absent is not live or not local. When nothing matches, it answers with an HTML "Maintenance Page" and HTTP 400.
  - Registered non-Hong Kong companies are at `.../json/foreign/search`, by BRN.
  - `mr.py hk` reads both (see "Records from mr.py").
- **Officers, paid:** the CR's e-Search, `https://www.e-services.cr.gov.hk/ICRIS3EP/`.
  - Some items are free (name search, Document Index, Charges Index), but an unregistered user reaches them only after accepting terms, behind a CAPTCHA.
  - Company Particulars cost HK$22 and the Directors Index HK$11 per company.
  - Do not accept the terms or pay: record officers and the filing history under Gaps.
- **Licensed businesses:**
  - **Travel agents:** the Travel Industry Authority's register, `https://www.tia.org.hk/en/travel-agents.html`, with a detail page at `travel-agent-details.html?id=<licence no.>` (a browser tool). It gives licence status, validity periods, business permits, suspensions and revocations. Its disciplinary results page, `https://www.tia.org.hk/en/compliance/disciplinary-proceedings/recent-disciplinary-results.html` (a browser tool; rows load by JavaScript), lists every decision of the last three years with breach and penalty. Put small fines under Key facts; a suspension or revocation is a red flag.
  - **Stored value facilities:** the HKMA's register, as JSON, at `https://api.hkma.gov.hk/public/bank-svf-info/register-svf-licensees?lang=en&segment=SVFLic`.
  - **Money service operators:** Customs' daily CSV, `https://eservices.customs.gov.hk/MSOS/wsrh/003s1?request_locale=en&format=csv` (names and addresses, no licence numbers).
  - **Securities:** the SFC public register, `https://apps.sfc.hk/publicregWeb/searchByName`. Its robots.txt bars `/publicregWeb/`, so use a browser tool only.
  - **Insurance:** the Insurance Authority's register (`https://iir.ia.org.hk`) showed a Cloudflare challenge to scripts and browsers in the Klook run; record it under Gaps if it does again.

## Accounts

Private companies file no accounts publicly; record that under Gaps. A group that filed an F-1 or 20-F has consolidated figures there; those belong to the Financials agent.

## Insolvency and notices

- The Official Receiver's compulsory winding-up search costs HK$80 per name and asks for personal details: record it under Gaps.
- The e-Gazette (`https://egazette.gld.gov.hk/en/search-gazette`; the old gld.gov.hk address redirects there) sends searches to a terms page with a CAPTCHA: record it under Gaps.
- Presence in the CR's live-companies data is the free evidence that a company has not been dissolved; say that it does not rule out a pending winding-up petition.

## Courts

- HKLII (`https://www.hklii.hk`): search by company name, in English and Chinese, in a browser tool, or fetch case pages with the web fetch tool. Its robots.txt bars `/api`, so do not script the search.
- The Judiciary's Legal Reference System (`legalref.judiciary.hk`) bars all crawling in robots.txt: a browser tool only.
- The Judiciary's daily cause lists cover only a few days: skip them unless a case is already known.

## Records from mr.py (`hk-<BRN>.jsonl`)

The CR's open data, updated daily: `hk_company`, or `hk_foreign_company` for a registered non-Hong Kong company, with names in both languages, company type, incorporation or registration date, registered office or principal place of business, and re-domiciliation date. `status: live` comes from the dataset holding live companies only. With a name, `hk_candidate` lists each live company whose name begins with it: run again with the BRN of the one you mean. `hk_svf_licence` and `hk_mso_licence` are HKMA and Customs licences held under the name's first distinctive word: check each is the group's before using it. An `hk_flag` "not on the live register" (a BRN on neither register) is major, but confirm it before reporting a dissolution, since a BRN can also belong to a business that is not a company. An old CR number gives an `hk_note` pointing to the mapping lists. The open data has no officers, filings, charges or accounts, and the script does not read the TIA, SFC or Insurance Authority registers: spend your searches on those, on HKLII, and on Gaps for the paid searches above.
