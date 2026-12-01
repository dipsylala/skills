# Mexico

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Mexico's registers.

A Mexican company's identifier is its RFC: 12 characters for a company (three letters from the name, the incorporation date as YYMMDD, three check characters). GLEIF's registration authority RA000449 is the SAT's Registro Federal de Contribuyentes, so a Mexican LEI's `registered_as` is the RFC. The letters come from the name at incorporation, so an RFC that does not match the current name points to a former name. Venture-backed Mexican companies usually sit under a Delaware or Cayman holding ("<name>, Inc."); the operating, licensed and lending companies are separate Mexican companies, listed in the group's privacy notices ("aviso de privacidad") and terms.

## Profile and officers

- **Registro Público de Comercio (SIGER 2.0, `https://rpc.economia.gob.mx/siger2/`)** needs a registered account, an image CAPTCHA and acceptance of its terms, even for its public search: record it under Gaps.
- **Regulated companies:** `mr.py mx "<name>"` (or `--name` with an RFC) reads the CNBV's Padrón de Entidades Supervisadas: each supervised company with its sector, such as Instituciones de Fondos de Pago Electrónico (IFPE), "Participantes en Redes de Medios de Disposición" (card acquirers and aggregators), or SOFOM ENR. A group lender missing from it is not supervised by the CNBV. CONDUSEF's SIPRES (`https://webapps.condusef.gob.mx/SIPRES/jsp/pub/index.jsp`; its robots.txt bars scripts, so a browser tool only, and it is sometimes down) gives a registered company's status, registration number, former names, officers, and the deeds and notices on file.

## Accounts

Private companies publish no accounts. An IFPE (and other institutions under the Ley Fintech) publishes its audited annual statements and quarterly statements with a director general's report: look for "estados financieros" on the company's own site and read them with `mr.py pdf-text`. They are that one company's figures, not the group's. A note that the company "ha perdido más de las dos terceras partes de su capital social" (has lost more than two-thirds of its share capital) means it could be dissolved at an interested party's request: report it with the equity figure.

## Insolvency and notices

- **SAT lists:** `mr.py mx <RFC>` searches the article 69-B list (taxpayers presumed or found to invoice simulated operations) and the article 69 lists (firm or enforceable tax debts, not located). The SAT updates them about once a year, so say what date they cover: `mx_sat_69b` gives it.
- **PSM (Publicaciones de Sociedades Mercantiles, `https://psm.economia.gob.mx/PSM/`)**, free and needing no e.firma, in a browser tool: use Búsqueda avanzada with the company's name as the keyword, and set "Búsqueda por periodo de" back to its incorporation year (the default covers only the last 30 days). It lists capital reductions, mergers ("Acuerdos sobre fusión"), dissolution and liquidation balances, meeting notices, and sometimes shareholding ("estructura accionaria") and beneficial-owner notices. Matching is fuzzy: search each name's most distinctive word, read the titles only, and stop once a page's titles no longer name the company. The texts are PDFs with no direct link, so record their titles and numbers.
- **DOF (the official gazette):** concurso mercantil sentences, court edicts and regulators' authorisations are published there. Search `https://sidof.segob.gob.mx` (a note's text is at `/dof/sidof/notas/nota/<code>`); `dof.gob.mx/nota_detalle.php` is barred by robots.txt. A search hit only mentions the name, so read the note before using it. IFECOM's site (concurso mercantil) did not resolve in the Clip run: record it under Gaps.

## Courts and regulators

- Federal (PJF, SISE) and Mexico City court sites refused automated access in the Clip run (403, Cloudflare, no DNS): record Mexican courts under Gaps.
- **CNBV sanctions**, `https://sanciones.cnbv.gob.mx/`, in a browser tool only (never a script): clear the default publication-date filter first, or it searches only the latest period. Search each group name and any former name. A fine for late reporting ("No entregar en el tiempo establecido una información") goes under Facts; a revoked authorisation, or a fine for anti-money-laundering or client-fund failures, is a red flag.
- Banxico publishes sanctions only for banks, casas de cambio, SOFOMs and similar intermediaries, not IFPEs or card acquirers (the CNBV sanctions those). Banxico's SPEI participant lists (PDFs) show whether an IFPE is a direct participant.
- CONDUSEF's Buró de Entidades Financieras (complaints, sanctions) was unreachable in the Clip run: try it once in a browser tool, else Gaps.

## Records from mr.py (`mx-<RFC>.jsonl`)

`mx_sat_69b` is an article 69-B entry with its status and notice dates; `mx_sat_69` an article 69 entry (FIRMES, EXIGIBLES, NO LOCALIZADOS) with its first publication date; `mx_cnbv_entity` a CNBV-supervised entity sharing a word with the name, with its sector and detail page (check it is the group's). `mx_flag` is major for 69-B Presunto or Definitivo and for any article 69 list; 69-B Desvirtuado (disproved) or Sentencia Favorable (won in court) goes under Facts. The command does not reach SIGER, the PSM, CNBV sanctions or SIPRES: spend your searches on those, the IFPE's published statements, and Gaps.
