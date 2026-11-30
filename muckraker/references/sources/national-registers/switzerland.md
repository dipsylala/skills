# Switzerland

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Switzerland's registers.

## Profile and officers

Start with the federal UID register. `mr.py chz` records, where your prompt gives them, have its profile (see "Records from mr.py"); otherwise fetch `https://www.uid.admin.ch/Detail.aspx?uid_id=<UID>` (name and official translations, legal form, status, VAT registration, address). The UID register's name search also lists the group's other Swiss companies and foreign group companies registered for Swiss VAT, with their foreign seat ("Climeworks Deutschland GmbH, Dresden/DE").

Officers, capital, the auditor, and the company's history are only in the cantonal commercial register's excerpt: `https://<canton>.chregister.ch/cr-portal/auszug/auszug.xhtml?uid=CHE-xxx.xxx.xxx`, with the canton's two letters from the UID record (zh, be, ag, and so on). It is a JavaServer Faces page whose robots.txt bars scripts and whose record fetch tools cannot see, so open it in a browser tool, and tick "with deleted entries" to see who left and when. The excerpt is in German, French, or Italian: quote it as the page shows it (the brief's rule on quotes).

Zefix (`zefix.ch`, `zefix.admin.ch`) bars everything but search engines in its robots.txt, and its public REST API needs registered credentials, which the skill does not have. Use the Zefix web search in a browser tool only when the UID record gives no canton.

## Accounts

A private AG or GmbH files no accounts publicly: record that under Gaps. Report the auditor named in the excerpt, or that the company opted out of a limited audit, as a fact.

## Insolvency and notices

The Swiss Official Gazette of Commerce (SOGC/SHAB) holds bankruptcy, liquidation, creditor-call, and register-change notices. Its robots.txt bars scripts, and so does its JSON API on amtsblattportal.ch: search `https://www.shab.ch/#!/search/publications?keyword=<name>` in a browser tool. The result list is enough to answer whether there is a notice; leave the terms banner unaccepted. Debt-enforcement records (Betreibungsregister) are not public online, since an extract needs proof of interest: record that under Gaps. There is no free federal index of commercial court cases: say so under Gaps.

## Records from mr.py (`chz-<UID>.jsonl`)

The federal UID register's public web service: `chz_profile` (names and translations, legal form, commercial register id, address, canton, UID status, commercial register status, VAT status and dates, and `excerpt_url`, the cantonal excerpt to open in a browser tool) and a `chz_sibling` for each entity whose name shares a distinctive word, foreign ones with `foreign_seat`. A sibling shares only a word of the name: match it to the group by address, the group's own list of companies, or GLEIF before adding it to the entity record. A `chz_flag` that is major (deleted, in liquidation) is a red flag established by the register; a `review` one goes under Facts. The service has no officers, capital, auditor, or notices: spend your searches on the cantonal excerpt and the SOGC.
