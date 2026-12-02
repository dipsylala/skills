# National registers

Company registers outside the UK and US, for the countries where a muckraker target, its parent, or a subsidiary is most often registered. Run the section for each country the entity record names. To find which countries those are, a company's own published statements often list every subsidiary with its country: a modern slavery statement, a tax strategy, the subsidiaries note in the accounts, or a regulatory filing. For a country with no file in the list below, follow [Countries without a file](#countries-without-a-file).

Read the register's own page or API response, not an aggregator. Where a register answers fetch tools with a bot check or a form, open it in a browser tool if you have one; if the page still shows a verification check, leave it and move on. Failing that, or for a country whose register you cannot find, use a copy of the register. For European companies, North Data's company pages are free with no login and combine register entries, officers, filed financials, and events (insolvency, shareholder agreements) into one page: search `https://www.northdata.com/search?query=<name>` and open the matching company. North Data answers fetch tools with HTTP 429, a rate limit rather than a refusal: open the page once in a browser tool instead. For any country, use OpenCorporates' copy: `https://opencorporates.com/companies?q=<name>&jurisdiction_code=<country code>` and the company page it links to, or the API as [us-state-registry.md](us-state-registry.md) describes when `OPENCORPORATES_API_TOKEN` is set. Say which facts came from the copy, and record what it hides behind a login under Gaps. When a register's API returns a large full-history extract (Poland's KRS full extract), save it to `<run folder>/downloads/` and pull the fields the checks need with a short script rather than reading it whole. Leave paid documents and sign-in pages alone, and list them under Gaps with their titles.

## Countries without a file

Work through these steps in order, citing each source you use and listing each one you could not use under Gaps. Do every step even when an earlier one seems to cover it: the checklist is what makes the result independent of how well you know the country. Done this way, a country without a file is covered almost as well as one with a file (the Bitpanda run found Austria's free publication platform and insolvency register unaided):

1. Find the registers in that country's section of Wikipedia's [list of official business registers](https://en.wikipedia.org/wiki/List_of_official_business_registers) (the page source, `?action=raw`, is plain text): the company register, and the insolvency and beneficial-ownership registers where the section lists them. Use the list only to find the registers; open each register itself and cite it, since the list is loosely sourced and some links are stale. When a link is dead, search for the register by name, or try OpenCorporates' list at `https://opencorporates.com/registers`.
2. Search by name for the country's official gazette or company publication platform, its insolvency register, its beneficial-ownership register, and its public court-judgments portal ("<country> insolvency register", "<country> official gazette company announcements", "<country> beneficial ownership register", "<country> court judgments search"), and open each. Search the judgments portal for the group companies' names: it takes one call where it exists (Poland's did). A free publication platform often shows the officers, shareholders and list of filed accounts that the register sells (Austria's EVI does).
3. The register itself, as the paragraph above says. Record paid extracts under Gaps.
4. For a licensed group company, the regulator and the EU-wide registers (see Checks).
5. North Data for a European company, OpenCorporates for any: publication texts, officer history and foreign branches that the register hides (in the Bitpanda run only North Data showed a cross-border merger plan and the officers who had left).

At subsidiary depth in such a country, stop once a register, GLEIF, or a regulator's register gives the company's status, and record the rest under Gaps.

## Records from mr.py

When your prompt gives `<cc>-<number>.jsonl` files, the coordinator has already read that country's register with `mr.py`: take that country's register facts from those records, citing their URLs, and do not query those APIs, notices, or filings again. `python <path to mr.py> <cc> --help` lists each record type the command prints and what it holds. Spend your searches on what the country's file says the records lack. A major `<cc>_flag` is a red flag: quote its `quote` where it has one and cite its `url`.

## Countries

Each country has its own file in [national-registers/](national-registers/), with its registers for the profile and officers, accounts, and insolvency and notices, and, where `mr.py` reads it, what its records mean. Read only the files for the countries your prompt names:

- [Australia](national-registers/australia.md)
- [Belgium](national-registers/belgium.md)
- [Brazil](national-registers/brazil.md)
- [Canada](national-registers/canada.md)
- [Denmark](national-registers/denmark.md)
- [Finland](national-registers/finland.md)
- [France](national-registers/france.md)
- [Germany](national-registers/germany.md)
- [Hong Kong](national-registers/hong-kong.md)
- [Iceland](national-registers/iceland.md)
- [India](national-registers/india.md)
- [Ireland](national-registers/ireland.md)
- [Israel](national-registers/israel.md)
- [Italy](national-registers/italy.md)
- [Luxembourg](national-registers/luxembourg.md)
- [Mexico](national-registers/mexico.md)
- [Netherlands](national-registers/netherlands.md)
- [New Zealand](national-registers/new-zealand.md)
- [Norway](national-registers/norway.md)
- [Singapore](national-registers/singapore.md)
- [Spain](national-registers/spain.md)
- [Sweden](national-registers/sweden.md)
- [Switzerland](national-registers/switzerland.md)

For a country with no file, use the Wikipedia list as above.

## Checks

Your prompt says which countries you cover at **subsidiary depth**: those where the group has only a subsidiary, not the entity or its parent. For those, do checks 1 (profile), 3 (only the latest accounts' period and filing date, unless the country's script records already give the filing history), and 4 (insolvency); take the officers only where the profile page shows them anyway, leave out court searches, and spend about eight tool calls per country. Stop at twelve for a country and list what is left under Gaps. When the only open question is whether a company belongs to the group and the answer is behind a paid extract (ASIC's officeholders, say), record it as unconfirmed (paid extract) and stop: the Halter run's Australia agent spent 29 calls on one such question. When the register refuses (HTTP 429 or 403, a bot check) before you have the company's status, look for it in the group's own published subsidiary list or a parent's filed organisation chart (a listed parent's annual report, or its exhibits on EDGAR) before recording it under Gaps: a subsidiary missing from a recent chart has probably been liquidated, which you report as unconfirmed. Registers that are browser forms (Germany's) cost more calls: try North Data's free company page first, and use the form only for what it leaves out. Answer open questions from the facts file only when they bear on a red flag. Use the country's script records where you have them. A subsidiary's red flags (insolvency, a status other than active, negative equity) count the same as a main company's.

For each other country the entity record names:

1. **Profile:** registered name and number, legal form, status, incorporation date, registered address.
2. **Officers:** directors, managers, or board members, with appointment dates where shown.
3. **Accounts:** the latest filed accounts' period, filing date, and URL, and the headline figures where the register gives them as data (revenue, profit or loss, equity, debt, auditor). Do not download or read the accounts documents themselves: the Financials agent does that.
4. **Insolvency:** any insolvency, liquidation, or winding-up notice, with its date and type.
5. **Courts:** where the country's file names a court or regulator search, run it for the group companies' names; otherwise say under Gaps that the country's courts were not searched. The Courts agent searches only US and UK courts.

For each group company that a financial regulator licenses (an e-money, payment, or investment firm, or a bank), also check that regulator's published sanctions and enforcement (the CSSF in Luxembourg, Banca d'Italia and CONSOB in Italy, the FCA in the UK, DNB and the AFM in the Netherlands, BaFin in Germany, the Bank of Canada's payment service provider registry and FINTRAC's penalties in Canada, the CNBV's register and sanctions and CONDUSEF's SIPRES in Mexico, SEBI's orders and the RBI in India, and a state FDA's actions for an Indian food business), as the country's file says: the Sanctions and offshore agent covers sanctions lists, not regulators. For a group company licensed in the EU, also look it up in the EU-wide registers and compare their LEI with GLEIF's: ESMA's interim MiCA register of crypto-asset service providers (five CSV files on `https://www.esma.europa.eu/esmas-activities/digital-finance-and-innovation/markets-crypto-assets-regulation-mica`), ESMA's register of MiFID entities and its sanctions register (`https://registers.esma.europa.eu/publication/`), and the EBA's payment institutions register (`https://euclid.eba.europa.eu/register/`). In the Bitpanda run the MiCA register still carried a retired LEI and named a Malta group company no other source had. Leave a regulator's media releases about the group (fines, infringement notices) to the Financials agent unless the country's file names them. Where two copies of register data disagree (on capital, the last accounts year, or headcount), report both under Facts and take capital history only from a register record.

Report as red flags, established by the register: an insolvency, liquidation, or winding-up proceeding, a status other than active (struck off, dissolved, in liquidation), and a negative equity figure in the latest filed accounts, each only for a company that a register, GLEIF, or the accounts show belongs to the group. A subsidiary funded by loans from its own group is the exception: its negative equity goes under Facts unless the group's support is in doubt, as financials.md says. A regulated subsidiary (an e-money or payment institution, a bank, a licensed lender) is different, since its capital is a condition of its licence: its negative equity is a red flag, ranked low when the accounts show the parent funding it and the auditor reports no material uncertainty. A company linked to the group only by press, such as an acquisition that may have been an asset purchase, goes under Facts with what links it.
