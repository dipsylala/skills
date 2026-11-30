# Sweden

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Sweden's registers.

## Profile and officers

Bolagsverket (`bolagsverket.se`, its company search, and its gazette Post- och Inrikes Tidningar) answers scripts and fetch tools with a human-verification check, even for robots.txt; leave it alone and list it under Gaps. Confirm the organisation number first, since aggregator sites mix up companies with similar names: the EU VAT register's free API, `https://ec.europa.eu/taxation_customs/vies/rest-api/ms/SE/vat/<organisation number>01` (a Swedish VAT number is SE, the 10-digit organisation number, and 01), returns the registered name, address, and whether the VAT number is valid now. hitta.se company pages (`https://www.hitta.se/företagsinformation/<name>/<organisation number>`, copies of D&B data; its robots.txt bars its search and annual-report pages, so open company pages only) show the board (some names hidden), auditor, signing rules, tax registrations, and one year of figures; name them as a copy. Bolagsverket's bulk file of every company (names, form, registration and deregistration dates, winding-up flag) is mirrored on Hugging Face (`PierreMesure/oppna-bolagsdata-bolagsverket`), a snapshot that can be a year old: give its date. allabolag.se, bolagsfakta.se, ratsit.se, merinfo.se, proff.se, and OpenCorporates refuse automated use. Owners are not public

## Accounts

Annual reports are filed with Bolagsverket within a month of the AGM and must arrive within seven months of the year end (ÅRL 8:3; a late fee of SEK 7,500 for a private AB under 8:6); a report received late, or a year past that deadline with no report, is a red flag where a source shows it. Bolagsverket's free API for filed annual reports needs registered credentials, so do not use it: take one year's figures from hitta.se and say the filing date is unknown

## Insolvency and notices

Bankruptcy and liquidation notices are in Post- och Inrikes Tidningar (refused, see the profile column); the hitta.se page and the VAT register's validity show whether the company still trades; search the press for "konkurs" with the company name
