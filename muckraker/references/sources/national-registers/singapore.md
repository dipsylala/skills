# Singapore

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Singapore's registers.

## Profile and officers

ACRA's register is published as open data on data.gov.sg, free with no key (Singapore Open Data Licence; robots.txt allows all; about 4 requests per 10 seconds): `mr.py sg <UEN>` reads it (see "Records from mr.py"). By hand: `https://data.gov.sg/api/action/datastore_search?resource_id=d_3f960c10fed6145404ca7b821f263b87&filters={"uen":"<UEN>"}` gives every entity's name, status, issue date, and address (filter on `reg_postal_code` to list every entity at the group's address, which finds sister companies GLEIF lacks), and the "ACRA Information on Corporate Entities" dataset for the first letter of the name adds the company type, status ("Live Company", "Struck Off", "In Liquidation"), incorporation date, annual return and accounts due dates, activity codes, the number of officers (a count, no names), and up to 15 former names. It is monthly, so give the data date. Bizfile's free search (`https://www.bizfile.gov.sg`) is a JavaScript app (a browser tool) with the same basics; officers, shareholders, and paid-up capital are in its paid Business Profile (S$5.50). RecordOwl's company pages are a free copy with paid-up capital (often years old), the auditor, and officer and shareholder counts; name it as a copy. sgpbusiness.com and companies.sg refuse automated use. For a payments company, check MAS's Financial Institutions Directory (`https://eservices.mas.gov.sg/fid/institution?term=<name>`), and MAS's list of entities operating under the Payment Services Act's temporary exemption: such an entity is neither licensed nor supervised while its application is reviewed. MAS's own site answers scripts with a maintenance page, so read the list with the web fetch tool

## Accounts

Financial statements are filed in XBRL and sold through Bizfile (extracts from S$11); none are free. An exempt private company (at most 20 shareholders, none of them a company) need not file, so a subsidiary always files. The open data's `account_due_date` shows the next deadline; one in the past suggests overdue accounts. Preqin and EMIS show partial figures as copies (see financials.md)

## Insolvency and notices

Government Gazette (`https://www.egazette.gov.sg`): its robots.txt bars `/search`, so search it with a web search limited to egazette.gov.sg. The Ministry of Law Insolvency Office's corporate insolvency search is paid. The status in the open data shows striking off and liquidation. eLitigation (`https://www.elitigation.sg/gd/Home/Index?SearchPhrase="<name>"`) searches published Supreme Court and State Courts judgments free

## Records from mr.py (`sg-<UEN>.jsonl`)

ACRA's open data on data.gov.sg, updated monthly: `sg_profile` (status, incorporation date, address, annual return and accounts due dates, activity codes, the number of officers as a count, former names, and the data date) and, with `--siblings`, an `sg_sibling` for each registered entity at the same postal code, those sharing a word of the company's name or an acronym from a former name first (`shares_name`). A sibling shares only the postal code: match it by name and unit before adding it to the entity record. An `sg_flag` with status other than live is major; an accounts-past-due flag is `review`, since the data is monthly and the accounts may have been filed since: confirm in Bizfile before reporting it. The open data has no officer names, shareholders, capital, filings, or accounts: spend your searches on those (copies such as RecordOwl), on the MAS licences of any payments subsidiary, and on the Gazette.
