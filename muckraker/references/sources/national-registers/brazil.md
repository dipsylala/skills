# Brazil

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Brazil's registers.

## Profile and officers

The Receita Federal's CNPJ open data, served free as JSON by minhareceita.org (`https://minhareceita.org/<14-digit CNPJ>`; it has no robots.txt bar, while BrasilAPI's robots.txt bars `/api/`, so do not use BrasilAPI): legal and trade name, status (ATIVA, BAIXADA, INAPTA, SUSPENSA), special situation (recuperação judicial, falência), capital, activity, address, and the QSA list of partners and administrators, which names a foreign parent. When your prompt gives `br-<CNPJ>.jsonl`, take these facts from it. The Receita's own comprovante and JUCESP's search sit behind a CAPTCHA: leave them; the contrato social and its amendments are paid certificates at the state Junta Comercial

## Accounts

A limitada publishes no accounts unless it is large (Lei 11.638/07): record them under Gaps

## Insolvency and notices

The special situation in the CNPJ data; court records belong to the Courts agent

## Records from mr.py (`br-<CNPJ>.jsonl`)

A foreign company among the `br_partner` records is usually the parent. Both kinds of `br_flag` are red flags.
