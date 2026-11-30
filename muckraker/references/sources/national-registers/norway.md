# Norway

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Norway's registers.

## Profile and officers

Brønnøysund, free JSON APIs with no key: `https://data.brreg.no/enhetsregisteret/api/enheter/<orgnr>` (form, founding and registration dates, address, headcount, share capital with the date it was entered, and the `konkurs`, `underAvvikling`, and `underTvangsavviklingEllerTvangsopplosning` flags; `/enheter?navn=<name>` searches by name, `/underenheter?overordnetEnhet=<orgnr>` lists establishments) and `/enheter/<orgnr>/roller` (current officers, auditor, and accountant only). Shareholders are in Aksjonærregisteret (Skatteetaten), which has no open access: a company with one share has one owner, and its accounts' notes or a § 3-8 agreement notice (below) usually name it; copies such as 1881.no and Proff are commercial (Proff answers scripts with 403), so name either as a copy. The new virksomhet.brreg.no page is a JavaScript app; the old `https://w2.brreg.no/enhet/sok/detalj.jsp?orgnr=<orgnr>` page shows signing rights and prokura

## Accounts

`https://data.brreg.no/regnskapsregisteret/regnskap/<orgnr>`: the last three filed years as structured figures (revenue, staff costs, operating and net result, equity, debt split long and short term, cash, receivables, interest paid to group companies, whether audited), free, with no filing date and no notes. The filed accounts themselves, notes and auditor's report included, are free scanned PDFs at `https://data.brreg.no/regnskapsregisteret/regnskap/aarsregnskap/kopi/<orgnr>/<year>` (the year the financial year ends; `/aar` lists the years): save their pages with `mr.py uk-pages <url> <folder>` and read the notes for the parent company, group loans, and going concern. Accounts are due seven months after the year end at the latest (adopted within six months, aksjeloven § 5-5, and filed within one month of adoption, regnskapsloven § 8-2): take each year's receipt date from its "Godkjent årsregnskap" notice ("Regnskapsregisteret har den <date> mottatt komplett årsregnskap"), and a late year whose year end fell in the last three years is a red flag

## Insolvency and notices

Kunngjøringer (announcements), free HTML pages: `https://w2.brreg.no/kunngjoring/hent_nr.jsp?orgnr=<orgnr>` lists every notice with its date and type, and each links to its full text (`hent_en.jsp?kid=<id>&sokeverdi=<orgnr>&spraak=nb`); bankruptcy (konkurs), winding-up (avvikling), and compulsory dissolution (tvangsoppløsning) notices, capital changes, capital reductions with their creditor notices, auditor and board changes, and § 3-8 agreements, which name the shareholder or a party close to one. Also the flags in the entity record

## Records from mr.py (`no-<organisasjonsnummer>.jsonl`)

A `late accounts` flag is major only with `recent: true`. The filed PDF linked from each `no_accounts_year` record has notes that name the parent and group loans. Shareholders are not open data: spend your searches on the owner, from a `no_agreement` counterparty, the parent named in the filed accounts' notes, or a copy of the shareholder register.
