# Muckraker

Muckraker researches a company and writes a cited dossier: who the company is, what it has filed, what its lenders and rating agencies think of it, what the courts and press say about it, and where those sources disagree.

Run it by name with a company name, or several:

```text
/muckraker Greggs
/muckraker Greggs and Pret A Manger
```

It is manual-only. The agent never starts it on its own.

## How it works

1. **Pin down the entity.** Muckraker finds the legal entity behind the name and checks each identifier in its registry: the SEC CIK, the UK company number, the US state entity number, and so on. If several companies match, it asks you which one you mean.
2. **Ask for SEC contact details.** SEC asks automated clients to identify themselves, so Muckraker asks for a name and email to send in the `User-Agent` header. The format is a name, a space, then an email address, such as `Jane Smith jane@example.com`. It asks on every run, unless you set `MUCKRAKER_SEC_UA` (see [SEC contact](#sec-contact)), which it then uses without asking. If you decline, the SEC sources use only web fetch and search tools. You can also ask it to skip SEC entirely, which drops the SEC EDGAR and debt-marks sources.
3. **Send one agent per source, in parallel.** Each agent reads one source, writes its full report to a run folder outside your project, and replies with a single status line, so the main session isn't flooded with output.
4. **Check and write.** The coordinator reads the reports, opens the source behind every red flag to confirm it, compares facts that more than one source covers, and writes the dossier.

## Sources

| Source | What it covers |
| --- | --- |
| Press | Recent coverage, with one search per adverse term (lawsuit, fraud, layoffs, administration, and so on) |
| Company profile | Leadership, newsroom, careers, and product footprint (domain age, site history, GitHub activity) from the company's own site, with LinkedIn as a fallback; for US companies, leaders' other board seats (LittleSis) and US import records (ImportYeti) |
| SEC EDGAR | Filings, Form D private raises, mentions in other companies' filings, and enforcement actions |
| UK Companies House | Officers, persons with significant control, charges, filing health, insolvency, and for young companies share allotments, implied valuations, shareholder lists, and founders' earlier companies (when the company, its parent, or a subsidiary is UK-registered) |
| US state registry | Status (including suspensions), formation, registered agent, officers or managers, foreign registrations, and UCC liens where free (when the company, its parent, or a subsidiary is registered in a US state). Searches the registers five states publish as open data (Colorado, New York, Texas, Oregon, Connecticut) first, which often name a subsidiary's state of formation when Delaware's or California's search is closed to scripts; uses OpenCorporates with an API token |
| National registers | Profile, officers, filed accounts, and insolvency notices in France, Luxembourg, Germany, the Netherlands, Belgium, Switzerland, Ireland, Norway, Finland, Denmark, Sweden, Israel, Spain, Italy, Brazil, Mexico, Australia, New Zealand, Hong Kong, India, Singapore, Iceland, and Canada (when the company, its parent, or a subsidiary is registered there), with North Data and OpenCorporates as fallbacks |
| GLEIF ownership | The company's Legal Entity Identifier, its parent chain up to the ultimate parent, and its subsidiaries in every country |
| Sanctions and offshore | Sanctions and politically-exposed-person screening (OpenSanctions, the US Consolidated Screening List), US export-control, forced-labour, and procurement-exclusion lists (Entity List, UFLPA, Section 1260H, FCC Covered List, SAM.gov exclusions), and the ICIJ Offshore Leaks database, for the company, its group, and its leaders |
| Startup | Funding rounds from free startup databases and funding news, grants (UKRI, CORDIS, SBIR), crowdfunding, and accelerators (when the company is under seven years old or venture-backed) |
| S&P Global | Rating actions and tear sheets from S&P Global Ratings' public search |
| Financials | A multi-year table from filed accounts or SEC data, plus notes on going concern, debt, and events after the year end |
| Debt and valuation marks | How listed lenders (business development companies) and funds value the company's loans and shares, quarter by quarter |
| Courts and insolvency | US federal dockets, US federal and state opinions, US regulators' enforcement actions (DOJ, FTC, CFPB, OFAC, FinCEN, BIS, inspectors general, Violation Tracker), UK judgments, and UK Gazette insolvency notices. Courts elsewhere are searched by the National registers agent where the country's row names a court search |

The dossier has these sections: Entity, Red flags (each marked as an allegation, a filed claim, or an established finding), Financials, Key facts, Conflicts between sources, Gaps, and Sources. It appears in the chat and is saved as `dossier.md` in the run folder, beside the full source reports.

## Setup

Muckraker works without any setup, but some sources return much more with credentials.

### Credentials

Agents read API keys from environment variables. [`.env.example`](.env.example) lists them, each with where to get it. Copy it to `.env` in this folder and fill in the keys you have. Leave the others blank. `.env` is git-ignored, so keep real keys there and never in `.env.example`.

Nothing loads `.env` automatically, so get the keys into the environment Claude Code runs in. Either:

- add them to the `env` block of `~/.claude/settings.json`, which Claude Code passes to every command it runs:

  ```json
  { "env": { "COMPANIES_HOUSE_API_KEY": "<your key>" } }
  ```

- or load the file in your shell before starting Claude Code:

  ```bash
  set -a; source <(grep -E '^[A-Z_]+=.+' muckraker/.env); set +a
  ```

  ```powershell
  Get-Content muckraker/.env | Where-Object { $_ -match '^\s*[A-Z_]+=\S' } | ForEach-Object { $k, $v = $_ -split '=', 2; Set-Item "env:$k" $v }
  ```

Agents keep key values out of their reports and write `[REDACTED]` for any credential they come across.

### Python (for the fetcher script)

`scripts/mr.py` fetches EDGAR filings and XBRL figures, finds how lenders and funds value a company's loans and shares, reads GLEIF ownership chains, searches and reads UK Companies House records and accounts (scanned ones as page images, electronic forms as text), the French register with its BODACC notices, the Irish register's open data, the Norwegian register and its announcements, the Finnish register's open data (PRH), Danish annual reports from the Business Authority's open index and their XBRL, Luxembourg's filed accounts from the Centrale des Bilans open data (several companies in one pass), a daily copy of the Israeli register, Singapore's ACRA register from data.gov.sg, the Swiss UID register, Australia's ASIC company dataset and ABN Lookup, Spanish register acts from the BORME gazette, India's IBBI announcements and SEBI orders, Mexico's SAT lists and CNBV register, Brazil's CNPJ register data with Banco Central's supervision and sanction records and CVM's offers, and EU VAT numbers with their registered names (VIES), checks UK directors' other companies for insolvencies and disqualifications, searches the US state registers published as open data (Colorado, New York, Texas, Oregon, Connecticut), finds US WARN layoff notices (California and Texas), finds federal contracts, grants, and loans on USAspending.gov, screens names against the US Consolidated Screening List and the ICIJ Offshore Leaks database, reads Form D filings (state and year of incorporation, related persons, amounts raised), checks a domain's registration date, archived history, and GitHub activity, counts a company's open roles and their trend, and checks red-flag quotes against their sources. It needs Python 3.9 or later and nothing else. Agents use it when it runs and fall back to fetching pages themselves when it doesn't, which is slower and costs far more tokens.

`mr.py` is only the command line: the code lives in `scripts/mrlib/`, one module per domain (`sec`, `uk`, `us`, `gleif`, `screening`, `web`, `documents`, `verify`, `common`, and `registers/<country>`). Install or update the whole `scripts` folder together: `mr.py` checks that `mrlib` is from the same release and stops with an error if the two were copied at different times.

With Python, the coordinator also replaces up to three agents and most of its own checking with script calls. On a US company with a UK subsidiary:

- **UK Companies House** (needs `COMPANIES_HOUSE_API_KEY`): `ch` returned the UK subsidiary's register record in about a second, with 28 filings made after their statutory deadline worked out from the register's own dates, against about 92k tokens for an agent. `uk-accounts` read four sets of iXBRL accounts into a five-year table, with the accounts' notes on the parent chain and going concern, in under 3 seconds. When those UK accounts are the only filed accounts, as they were there, the coordinator writes the financials report from them too, instead of sending a roughly 110k-token agent.

- **Lender and fund marks:** `marks` took about 30 seconds and returned about 10k tokens of output, against 144k tokens for an agent using the script and about 167k for one working by hand.
- **GLEIF ownership:** `gleif` takes a few seconds, against about 100k tokens for an agent.
- **French register:** `fr` read GitGuardian SAS's register record and all 16 of its BODACC notices in about a second, flagging five financial years with no accounts-filing notice. On the run before it existed, three agents re-queried BODACC separately and hedged on that gap.
- **Red-flag checks:** `verify-report` checked all 16 red flags in a run's 13 reports in about 6 seconds, against about 30 tool calls when the coordinator opened each page itself. Pages that refuse scripts, such as S&P's, still need a browser.

Run its offline tests with:

```bash
python -m unittest muckraker/scripts/test_mr.py
```

### SEC contact

SEC asks automated clients to declare a name and a contact email in the `User-Agent` header. Muckraker sends it to sec.gov only, never to other sites. The format is a name, a space, then an email address:

```text
Jane Smith jane@example.com
```

To skip the question on every run, set it as `MUCKRAKER_SEC_UA` (see [Credentials](#credentials)), in quotes because of the spaces: `MUCKRAKER_SEC_UA="Jane Smith jane@example.com"`. `mr.py` takes the same value with `--user-agent "Jane Smith jane@example.com"`. It refuses to query sec.gov with a value in any other form, such as an email alone, and says so in an `error` record.

### Companies House API key

Without a key, the Companies House agent reads the public website. With one, it uses the Companies House API. To get a free key, follow the [Companies House developer hub](https://developer.company-information.service.gov.uk/): sign in, create an application, and add a REST API key to it. Set it as `COMPANIES_HOUSE_API_KEY` (see [Credentials](#credentials)).

### CourtListener

The courts agent tries these in order:

1. **The CourtListener MCP server.** Free Law Project hosts it at `https://mcp.courtlistener.com/` ([source and docs](https://github.com/freelawproject/courtlistener-mcp)). Add it to Claude Code with:

   ```bash
   claude mcp add --transport http courtlistener https://mcp.courtlistener.com/
   ```

   The first call opens a browser to sign in with a free CourtListener account. Muckraker uses only its search and read tools, never the ones that create alerts, tags, or subscriptions.
2. **A CourtListener API token** in `COURTLISTENER_API_TOKEN`, from your [CourtListener profile](https://www.courtlistener.com/profile/api/).
3. **Web search** of courtlistener.com. This is the weakest option: CourtListener blocks most direct page fetches, so the agent often works from search snippets.

### OpenCorporates API token

Without a token, the US state registry and national registers agents read OpenCorporates' public pages, which hide officers, dates, and filings behind a login and often answer 403; the US state registry agent then relies on the states' open data (`mr.py us-states`). With a token in `OPENCORPORATES_API_TOKEN`, they use its API for those details and search officers across companies. OpenCorporates data is open under a share-alike licence with attribution; heavier or commercial use needs a paid plan ([licence](https://opencorporates.com/legal/licence), [API accounts](https://opencorporates.com/api_accounts/new)).

### OpenSanctions API key

Without a key, the sanctions agent reads the OpenSanctions website search and the US Consolidated Screening List (`mr.py csl`). With a key in `OPENSANCTIONS_API_KEY`, it uses the OpenSanctions API. OpenSanctions data is free for non-commercial use; commercial use needs a licence from [OpenSanctions](https://www.opensanctions.org/licensing/).

### Browser tool

S&P Global Ratings' public search only loads in a real browser. If the agent can't open it, the coordinator opens it in its own browser tool. If neither has one, the S&P ratings go under Gaps.

## Country coverage

Each country below was tested by a full run on a VC-backed company registered there, and the skill includes that run's fixes.

| Country | Tested on | Register access |
| --- | --- | --- |
| United States | Two US companies | `mr.py edgar-*`, `formd`, and `marks` (SEC), `us-states` (CO, NY, TX, OR, CT open data); `usaspending` (federal awards) and `csl` (US screening list); other state registers by agent |
| United Kingdom | Their UK subsidiaries | `mr.py ch`, `ch-officers`, `uk-accounts`, `uk-pages` (Companies House API) |
| Belgium | Aikido | Agent: KBO, NBB accounts API, Belgian Official Gazette |
| France | GitGuardian | `mr.py fr` (company search API, BODACC) |
| Germany | n8n | Agent: Handelsregister, Unternehmensregister. Not scripted: CAPTCHA and rate limits |
| Netherlands | Weaviate | Agent: KvK in a browser. Not scripted: the KvK API is paid |
| Ireland | Tines | `mr.py ie` (CRO open data) |
| Luxembourg | Tadaweb | `mr.py lu` (Centrale des Bilans open data) |
| Norway | Sanity | `mr.py no` (Brønnøysund open APIs and announcements); `uk-pages` for the scanned accounts |
| Finland | Aiven | `mr.py fi` (PRH open data: profile, notice timeline, accounts dates); officers and figures from copies |
| Sweden | Lovable | No script for the register: Bolagsverket refuses automated access; `mr.py vat SE` confirms the organisation number and registered name, and hitta.se's copy gives the board and one year of figures |
| Denmark | Pleo | `mr.py dk` (filings index and XBRL: filing dates, figures, officers, notes); datacvr in a browser tool for status, owners, and capital history |
| Israel | Papaya Global | `mr.py il` (daily copy of the Corporations Authority register on obudget.org: status, violating flag, last annual report); the Authority's search in a browser for the company number. Not scripted: the search can answer with a CAPTCHA, and data.gov.il refuses scripts |
| Spain | Factorial | `mr.py es` (BORME section A PDFs: officers, capital, address, dissolution; the PDF list from empresia.es, or a daily scan); `mr.py br` for its Brazilian subsidiary (Receita CNPJ open data via minhareceita.org). Accounts and shareholders are paid at the Registro Mercantil |
| Singapore | Aspire | `mr.py sg` (ACRA open data on data.gov.sg: status, dates, officer count, former names, sister companies at the same address); officers, capital and accounts are paid in Bizfile |
| Switzerland | Climeworks | `mr.py chz` (the federal UID register's open web service: status, legal form, VAT, address, sibling companies); officers, capital and history from the cantonal excerpt in a browser tool. Not scripted: Zefix, the cantonal registers and the SOGC bar scripts in robots.txt, and ZefixPublicREST needs registered credentials |
| Canada | Wealthsimple | `mr.py ca` (Corporations Canada's API and profile page: status, amalgamations and successors, directors, individuals with significant control, annual filings; a name search over the daily federal open data). Not scripted: the provincial registers (Ontario's bot check, Quebec's robots.txt), SEDAR+, CIRO and the CSA registration search (bot checks, 403), the OSB insolvency search (login and fee), CanLII (robots.txt) |
| Mexico | Clip | `mr.py mx` (the SAT's 69-B and 69 lists by RFC, and the CNBV register of supervised entities by name). The IFPE's published statements by fetch and `pdf-text`; the PSM, CNBV sanctions and CONDUSEF's SIPRES in a browser tool. Not scripted: SIGER (account, CAPTCHA, terms), CNBV sanctions (an app whose key is not ours), SIPRES (robots.txt), courts and IFECOM (unreachable) |
| Brazil | EBANX | `mr.py br` (the Receita's CNPJ data via minhareceita.org, `--chain` up the partner list to the Cayman parent; Banco Central's supervised entities and sanctions; CVM's public offers with `--offers`). TJSP's case search by GET; TJPR's in a browser. Not scripted: the Juntas Comerciais (gov.br login and fees), JUCESP and the Receita's download site (robots.txt), JusBrasil (robots.txt), Escavador (Cloudflare), DataJud (key) |
| Australia | Canva | `mr.py au` (ASIC's weekly company dataset and its banned and licensee registers through data.gov.au's API, and ABN Lookup: status, former names, business names, and the ABN's former entity names, which caught the 2025 re-registration of the Delaware parent). ASIC Connect's free document list (lodgement dates) and published notices in a browser tool. Not scripted: ASIC Connect (paid documents), published notices (a challenge), the ATO tax transparency data (robots.txt), AustLII (robots.txt), the Federal Court (captcha) |
| Hong Kong | Klook | `mr.py hk` (the Companies Registry's open-data API: live local and non-Hong Kong companies by BRN or name, with HKMA stored-value and Customs money-service licences). The parent is a Cayman holding (BVI until 2025), whose registers are paid. Not scripted: e-Search officers and filings (terms, CAPTCHA, fees), the Official Receiver (fee), the e-Gazette (CAPTCHA), the SFC register (robots.txt), the Travel Industry Authority register (a browser form), the Insurance Authority (Cloudflare) |
| India | Zepto | `mr.py ind` (IBBI insolvency announcements, as debtor or applicant, and SEBI enforcement orders, by name). The UDRHP filed with SEBI by `pdf-text --pages` for the group, officers, accounts and litigation. Not scripted: MCA (403), its copies Tofler and Falcon Ebiz (their terms forbid automated access), NCLT case search (403), eCourts (CAPTCHA), Indian Kanoon (Cloudflare, paid API), RBI and FoSCoS (unreachable) |
| New Zealand | Halter | No script: the Companies Office register (profile, director and shareholder history, the document list) in a browser tool; its filed financial statements downloaded by the user and read with `pdf-text`; the insolvency register, Gazette, employment tribunal and Commerce Commission in a browser tool. Not scripted: the register and its documents, the Gazette search and the employment tribunal (robots.txt), the Companies Office and NZBN APIs (subscription key), bulk data (access agreement), PPSR (login), NZLII and the FMA (403) |
| Iceland | Controlant | No script: the Fyrirtækjaskrá register (board, beneficial owners, the accounts list with filing dates) in a browser tool; audited accounts from the company's own site, read with `pdf-text`; court judgments at island.is/domar in a browser tool. Not scripted: the register (robots.txt) and its documents (a cart that asks for personal data), Lögbirtingablaðið's notice search (login), the courts (JavaScript, 403), Skatturinn's web services and island.is X-Road (vendors and members only) |
| Italy | Satispay | No script: the Registro Imprese's free search is a session-bound browser form and its records are paid; `mr.py vat` (VIES) confirms the name and address and caught the parent's rename; free copies give accounts figures; `mr.py lu` for the Luxembourg e-money subsidiary |

### TODO: countries to test

Run Muckraker on a VC-backed company registered in the country. Note which routes worked, which agents duplicated each other, and what a deterministic `mr.py` command could do from an open API, then fix what the run shows.

None left: every country with a register file has been a run's main target. Add a country here before its first run.

## Limits

- LinkedIn and most of S&P Global sit behind logins or paywalls, so Muckraker reports only what is public and lists the rest under Gaps.
- National registers have direct entries for France, Luxembourg, Germany, the Netherlands, Belgium, Switzerland, Ireland, Norway, Finland, Denmark, Sweden, Israel, Spain, Italy, Brazil, Mexico, Australia, New Zealand, Hong Kong, India, Singapore, Iceland, and Canada. For other countries the agent follows a fixed checklist: Wikipedia's [list of official business registers](https://en.wikipedia.org/wiki/List_of_official_business_registers), the country's gazette and insolvency register by name, the register itself, the regulator and EU-wide registers, then North Data or OpenCorporates. Tested on Austria (Bitpanda), it found the free publication platform and insolvency register unaided, and its register agent cost less than recent ones that had a file. Add a file to `references/sources/national-registers/` (and a line to the list in `national-registers.md`) for any country you research often.
- Lenders and funds that don't file with the SEC are invisible, so debt totals from valuation marks are a floor.
- A private company's group accounts are often unpublished. The financial table then covers only subsidiaries that file accounts, such as a UK subsidiary.
- UK accounts are read from their iXBRL version where one exists. Scanned accounts with no text layer are read as page images through `mr.py uk-pages`, which costs more tokens; other countries' scans are listed as `needs OCR` unless the agent has an OCR tool.
- Each run sends one agent per source per company (about ten, more when the national registers work is split across countries), so research on several companies uses a lot of tokens: recent single-company runs used 0.9 to 1.4 million tokens.

## Privacy

Agents record people only in their company roles: name, role, appointment dates, and ownership share, as filed. They leave out home addresses, family, and personal social media. Claims are attributed to their source, and allegations are kept separate from established findings.
