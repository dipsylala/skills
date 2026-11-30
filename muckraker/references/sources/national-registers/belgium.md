# Belgium

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Belgium's registers.

## Profile and officers

Crossroads Bank for Enterprises (KBO/BCE): `https://kbopub.economie.fgov.be/kbopub/toonondernemingps.html?lang=en&ondernemingsnummer=<10-digit enterprise number>` (legal form, status, start date, registered seat, functions such as directors)

## Accounts

National Bank of Belgium accounts office, free JSON: `https://consult.cbso.nbb.be/api/rs-consult/published-deposits?page=0&size=20&enterpriseNumber=<number>` lists filings; each deposit has a PDF at `https://consult.cbso.nbb.be/api/external/broker/public/deposits/pdf/<deposit id>` and the figures as CSV at `.../deposits/consult/csv/<deposit id>`

## Insolvency and notices

Belgian Official Gazette (Moniteur belge / Belgisch Staatsblad) notices for the company: `https://www.ejustice.just.fgov.be/cgi_tsv/list.pl?language=fr&btw=<number>&page=1&view_numac=<number>`; the central insolvency register (RegSol) needs a login, so record it under Gaps
