# Luxembourg

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Luxembourg's registers.

## Profile and officers

Luxembourg Business Register, `https://www.lbr.lu` (RCS): search by name or RCS number (B followed by digits) for the profile, managers, and shareholders where filed. It rate-limits automated use (HTTP 429): try once in a browser tool, and if it refuses, record it under Gaps. North Data's free company page lists the company's publications with dates (accounts, officers, capital, auditor); name it as a copy. The beneficial-owner register (RBE) has been closed to the public since 2022

## Accounts

Filed accounts: when your prompt gives `lu-<RCS>.jsonl`, take them from it (`mr.py lu` reads the Centrale des Bilans open data on data.public.lu, which holds every filing's balance sheet, profit and loss account, and deposit date). Accounts are due within 7 months of the year end (approval within 6 months, filing within 1 month): give each year's deposit date against that deadline, and a late year whose year end fell in the last three years is a red flag. Abridged accounts leave turnover out

## Insolvency and notices

RESA, the official gazette, on lbr.lu, for liquidation and other notices; REGINSOL, on lbr.lu, for insolvency proceedings. For a CSSF-licensed company (an e-money, payment, or investment firm), the CSSF's administrative sanctions: the sanctions and warnings list pages load by script and robots.txt bars the site search, so read the sanction documents listed in `https://www.cssf.lu/en/wp-sitemap.xml` (each document's file name carries the sanctioned firm's name). The CSSF entity register (edesk.apps.cssf.lu) bars all robots: take the licence number from the company's own legal pages and say so

## Records from mr.py (`lu-<RCS number>.jsonl`, with the extract `cdb-<RCS>.xml`)

A late-accounts `lu_flag` with `recent: true`, an `accounts not filed` `lu_flag` (the year after the latest one filed, past its deadline inside the quarters searched), and a negative-equity `lu_flag` are red flags; for accounts not filed, first check lbr.lu or RESA for a liquidation or striking-off, which explains the gap but is itself a status other than active; quote the `quotes` text and cite the extract file. Years deposited before the oldest quarter searched are missing (`--quarters 24` reaches further back).
