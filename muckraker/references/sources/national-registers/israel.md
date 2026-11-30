# Israel

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Israel's registers.

## Profile and officers

Israeli Corporations Authority (רשות התאגידים) free company search, `https://ica.justice.gov.il/GenericCorporarionInfo/SearchCorporation?unit=8`: a form in a browser tool only (its search call can answer with a CAPTCHA, so never script it); search the English name when the Hebrew one finds nothing. It gives the 9-digit company number (51… for companies), Hebrew and English names, type, status (פעילה active, מחוקה struck off, מחוסלת liquidated, בפירוק in liquidation), the violating flag (מפרה), the last annual report year, registration date, objects, registered address, and, in the row detail, the fee owed. When your prompt gives `il-<number>.jsonl`, take these facts from it. Officers, shareholders, share allotments, and annual reports are in the paid company file (תיק תאגיד); record them under Gaps. data.gov.il refuses scripts (robots.txt bars `/api/`, and its pages answer 403), and checkid.co.il bars AI agents in robots.txt: leave both

## Accounts

Private companies publish no accounts; record that under Gaps. Public companies file on MAGNA (`https://www.magna.isa.gov.il`)

## Insolvency and notices

Insolvency files database, `https://insolvency.justice.gov.il/poshtim/Main/Tikim/wfrmListTikim.aspx` (a form in a browser tool; put the company number in "ת.ז / ח.פ"; covers cases open or closed in the last three years): run a control search that should return rows first, since the form can return an empty grid for every search. The official gazette (Reshumot) bars automated access in robots.txt: search it only with a web search restricted to reshumot.justice.gov.il. Charges are in the paid pledges register (רשם המשכונות); record it under Gaps. A violating flag (מפרה) or a status other than active is a red flag

## Records from mr.py (`il-<company number>.jsonl`)

A violating company (מפרה) is one with unpaid annual fees or unfiled annual reports. The records are a copy: name them as one with `copy_date`, and confirm a red flag in the Authority's own search (its `register_url`, in a browser tool) before reporting it. Officers, shareholders, allotments, charges, and annual reports are in the paid company file: record them under Gaps.
