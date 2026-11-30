# Italy

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Italy's registers.

## Profile and officers

The Registro Imprese (InfoCamere), `https://www.registroimprese.it`: the free search (a form in a browser tool; it matches names, not the codice fiscale; untick "Solo imprese registrate" to include ceased companies) gives name, address, ATECO, status (Registrata or Cessata), and the year of the latest deposited accounts. The REA number, officers (amministratori, collegio sindacale, revisore), capital and its history, and the insolvency block are in the paid visura (€5–6) or fascicolo: record them under Gaps. `mr.py vat IT <11-digit P.IVA>` returns the registered name and address free, which confirms the entity and catches a rename. Free copies of register and accounts data: topaziende.quotidiano.net (multi-year revenue and net result; robots.txt allows all), aziende.it and companyreports.it (robots.txt allows named AI agents only, so read them with the web fetch tool, never a script), atoka.io's `/public/it/azienda/` pages, informazione-aziende.it, and reportaziende.it; name each as a copy. ufficiocamerale.it and registroaziende.it answer 403, and the Gazzetta Ufficiale's Parte II search refuses scripts: leave them

## Accounts

Accounts (bilanci) are deposited at the Registro Imprese and cost €2.50 each: record them under Gaps and take figures from copies or press, saying which perimeter each covers (parent only or consolidated). They are approved within 120 days of the year end (180 in some cases) and deposited within 30 days of approval (c.c. arts. 2364, 2435), so for a 31 December year end they are due by about the end of May, or the end of July with the extension. The free search shows which year was last deposited; the deposit date is in the paid record

## Insolvency and notices

The Ministry of Justice's insolvency portal, `https://procedureconcorsuali.giustizia.it` (when it answers), and the paid visura's "procedure concorsuali" block. A status of Cessata, liquidazione giudiziale, or concordato preventivo is a red flag Courts: the Cassazione's ItalgiureWeb (often unreachable) and giustizia-amministrativa.it (regional administrative courts and the Consiglio di Stato, where appeals against regulators' fines are heard; its search is dynamic, so use a web search restricted to the site). The competition and consumer authority (AGCM), the banking ombudsman (Arbitro Bancario Finanziario), and the data-protection authority (Garante) bar their decision PDFs and site searches in robots.txt: search them with a web search restricted to each site, and say the result rests on search results. First-instance courts have no free search
