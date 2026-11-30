# France

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives France's registers.

## Profile and officers

`https://recherche-entreprises.api.gouv.fr/search?q=<name or SIREN>` (free JSON API): SIREN, legal form, status, creation date, head office, headcount band, `dirigeants` (officers and their roles), and `finances` (revenue and net income by year). Human-readable page: `https://annuaire-entreprises.data.gouv.fr/entreprise/<SIREN>`

## Accounts

Full filed accounts are on `https://data.inpi.fr` (INPI); downloads need a free account, so record them under Gaps and use the API's `finances` figures. `finances: null` means no figures are published: the accounts were filed with a confidentiality declaration (art. L. 232-25) or not filed, and BODACC's accounts notices (`familleavis` `dpc`) show which. BODACC publishes a notice for every filing, confidential ones included, so a financial year with none, once its accounts are more than eight months overdue, is a signal of unfiled accounts, not an indexing gap. INPI needs an account and annuaire-entreprises' documents page puts up a CAPTCHA: record both under Gaps without retrying

## Insolvency and notices

BODACC, free API: `https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/records?where=registre like "<SIREN>"`; `familleavis` `collective` is an insolvency proceeding (sauvegarde, redressement, liquidation judiciaire)

## Records from mr.py (`fr-<SIREN>.jsonl`)

The `fr_capital` records are the capital-increase timeline for the funding cross-check. A `fr_flag` means the accounts were probably not filed, not that they certainly were not: BODACC publishes about two million accounts-filing notices a year, confidential filings included, but INPI would confirm it and needs an account, and a change of year end can also produce one, so check the next filed year end before calling it unfiled. A `fr_flag` is a red flag when its year ended within the last three years, quoting the latest `fr_accounts_filed` record's year end as the evidence and citing the `fr_flag` URL; list older ones under Facts.
