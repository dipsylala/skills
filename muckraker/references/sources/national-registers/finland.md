# Finland

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Finland's registers.

## Profile and officers

PRH open data, free JSON APIs with no key (CC BY 4.0): `https://avoindata.prh.fi/opendata-ytj-api/v3/companies?businessId=<business ID>` (`?name=<name>` searches; the matching is fuzzy) gives names with their dates, company form, main line of business, website, addresses, trade register status, and `companySituations` (bankruptcy, restructuring, liquidation). It has no officers, share capital, or financial year. Code lists: `https://avoindata.prh.fi/opendata-registerednotices-api/v3/description?code=EC&lang=EN` (the language must be upper case). Officers and their entry months appear in copies such as Asiakastieto (its company pages allow fetching); name it as a copy. Virre (`https://virre.prh.fi/yritys/<business ID>`) is free with no login but a JavaScript app: in a browser it shows the financial year, the list of filed accounts, and the notice subjects; the trade register extract and the accounts themselves cost a fee. Kauppalehti and Finder refuse automated use in their robots.txt; leave them out. Shareholders and beneficial owners are not public

## Accounts

Accounts filed digitally are free XBRL at `https://avoindata.prh.fi/opendata-xbrl-api/v3/financials?businessId=<business ID>` (periods) and `/financial?businessId=<business ID>&financialDate=<YYYY-MM-DD>` (the statement), coded in the Finnish taxonomy; most larger companies file on paper, so there are none. Otherwise the accounts are paid in Virre; Asiakastieto, Luottoriskit, and Vainu show copies of the main figures. Accounts are due eight months after the year end (adopted within six months, OYL 5:3, and filed within two months, KPL 3:9); a year registered late whose year end fell in the last three years is a red flag

## Insolvency and notices

Registered notices: `https://avoindata.prh.fi/opendata-registerednotices-api/v3/<business ID>` lists every notice with its registration date, record number, type, and entry codes (such as TASE accounts, HAL board, KOROI capital increase, OSMIT share cancellation, VAIPA options or convertibles, KONALK bankruptcy), with no text or amounts; rows repeat once per entry code. The Official Gazette (Virallinen lehti) and the bankruptcy and restructuring register have no free search; the YTJ `companySituations` field carries their status

## Records from mr.py (`fi-<business ID>.jsonl`)

A capital increase with a share cancellation (`KOROI` with `OSMIT`) or a new option or convertible issue (`VAIPA`) after a valuation markdown suggests a recapitalisation, which is an inference until a source says so. The open data has no officer names, share capital amount, notice text, or shareholders: spend your searches on the officers and their entry months, the share capital, and the financial year (Virre in a browser, or a copy such as Asiakastieto), and the owners.
