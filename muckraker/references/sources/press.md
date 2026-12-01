# Press

Find what has been reported about the company, with the emphasis on trouble.

## Checks

1. **Overview:** search the legal name and trading name for recent coverage (last 3 years) and note the main events: acquisitions, leadership changes, launches, layoffs, and funding rounds missing from the facts file (do not search again for the rounds it lists).
2. **Adverse coverage:** run one search per term, the name together with that term alone, since combined OR queries return results for only the strongest terms: lawsuit, fraud, investigation, regulator, fine, settlement, whistleblower, data breach, bankruptcy, scandal. Add administration and liquidation when a group company is registered in the UK or the EU, and recall when the company makes physical products. Leave out the terms other checks already cover: layoffs (check 4), sanctions (the Sanctions and offshore agent), and the near-synonyms sued, penalty, and complaint, which in earlier runs found nothing that lawsuit, fine, and regulator had not. Include an **Adverse terms** table in your report with every term you ran, each with its result: the URLs of relevant hits, or "no relevant results".
3. **Leadership:** confirm the current CEO and chair on the company's own leadership or about page, since it changes before aggregators catch up. Note an interim or acting title, and any CEO, CFO, or chair who left in the last two years. A departure the facts file already lists, or that the register shows, needs one line and one search for the reason, not a chase; search `"<name>" "<company>"` with steps down, departs, and replaced for the reason they left. Then search the current CEO, and each of them who left in the last two years, with these terms, one search per term: lawsuit, fraud, investigation. Search a person with settlement and fired as well only when one of those searches found something about them. Leave the chair, founders, and other officers to the Sanctions and offshore agent unless a search above names them. Keep to their role at this company or at earlier companies they led.
4. **Layoffs:** search layoffs.fyi (`https://layoffs.fyi`) and the press for the company's layoffs in the last three years, with the date, number or share of staff, and teams affected. For each US state where the company has an office, other than California and Texas (the coordinator's `mr.py warn` covers those), search that state's WARN notice page for the company. Leave the company's own hiring figures to the coordinator.
5. **Trade and local press:** for each serious item, look for the trade publication or local paper that covered it first; it often has the detail national outlets drop. Some national business papers refuse search and fetch tools (in Spain, El Confidencial and Expansión): note the refusal under Gaps and use the outlets that answer (in Spain, Ara, Merca2, Xataka, and El Referente, which report figures from companies' deposited accounts). In Iceland, visir.is (which carries Innherji) bars Claude-User in its robots.txt, so read it in a browser tool; vb.is and mbl.is answer 403, and ff7.is is paywalled.

## Spending

Open at most ten articles in all (one more is allowed for a CEO, CFO, chair, or co-founder change whose date decides whether it falls in the last 24 months), one per story where you can: the original report, then only a source that adds a fact the first one lacks. When a site refuses fetch tools (403, a bot check, a paywall), note it once under Gaps and do not open its other articles. The facts file's unconfirmed items get one search each: if it finds nothing, say so under Facts and move on.

## Weighing sources

- Prefer original reporting (the outlet that broke the story, with named sources or documents) over aggregators and rewrites. Cite the original.
- Treat press releases and sponsored content as the company's own claims.
- Follow a story to its end where you can: an allegation later dropped, settled, or upheld changes its status.
