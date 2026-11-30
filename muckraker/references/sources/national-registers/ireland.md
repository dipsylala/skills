# Ireland

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Ireland's registers.

## Profile and officers

CRO open data, a free JSON API (CC-BY 4.0): `https://opendata.cro.ie/api/3/action/datastore_search?resource_id=3fef41bc-b8f4-4b10-8434-ce51c29b1bba&filters={"company_num":<CRO number>}` gives name, status, type, registered address, the last and next annual return dates, the latest accounts date, and the name's effective date; `mr.py ie` reads it (when your prompt gives `ie-<number>.jsonl`, take these facts from it). CORE, `https://core.cro.ie`, blocks scripts and shows a Cloudflare check in browsers; leave it. The open data names no officers, and the beneficial-ownership register (RBO) is closed to the public: record both under Gaps

## Accounts

Filed documents (annual return B1 and accounts) cost about €2.50 each; record them under Gaps. The open data's yearly financial-statements datasets give each accounts filing's received date against its annual return date, but lag by a year or more; SoloCheck's free company page lists the newer filings with their received dates (a copy: say so). An annual return and its accounts are due within 56 days of the annual return date (Companies Act 2014, s. 343): list each late or overdue return under Facts, and one whose annual return date fell in the last three years as a red flag

## Insolvency and notices

Iris Oifigiúil (`https://www.irisoifigiuil.ie`) for winding-up and examinership notices (issues are PDFs with no search; use a web search scoped to the site). Court judgments: `https://www.courts.ie/judgments` (search by party name in a browser tool)

## Records from mr.py (`ie-<CRO number>.jsonl`)

The CRO publishes accounts filings in yearly datasets that lag by a year or more, so when the `ie_summary` note says the profile's last return is newer than the filings, find that return's received date in a copy of the filing list. The open data names no officers: find them as the Ireland row says.
