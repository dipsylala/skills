# Brazil

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Brazil's registers.

A venture-backed group's Brazilian companies often have no LEI (EBANX's had none), so GLEIF does not find them or their parent: climb the ownership chain through the Receita's partner list (QSA) instead, with `mr.py br <CNPJ> --chain`. The group often sits under a foreign holding company (Cayman, Delaware) that holds a Brazilian CNPJ of its own as an "Empresa Domiciliada no Exterior"; that CNPJ's record gives its country and city.

## Profile and officers

- **Receita Federal CNPJ** open data, served as JSON by minhareceita.org (`https://minhareceita.org/<14-digit CNPJ>`; it has no robots.txt bar, while BrasilAPI's robots.txt bars `/api/` and the Receita's own download site, arquivos.receitafederal.gov.br, bars every path, so use neither): legal and trade name, legal form, status (ATIVA, BAIXADA, INAPTA, SUSPENSA), special situation (recuperação judicial, falência), capital **in reais** (`capital_social` 1520841700 is R$1.52bn, not R$15.2m), activity, address, and the QSA list of partners and administrators with their entry dates. When your prompt gives `br-<CNPJ>.jsonl`, take these facts from it. The Receita's comprovante sits behind a CAPTCHA: leave it.
- **Junta Comercial** of the company's state (JUCEPAR in Paraná, JUCESP in São Paulo): the contrato social, its amendments (capital increases, a conversion from S.A. to Ltda, new partners) and the certificates need a gov.br login and a paid boleto, and JUCESP's robots.txt bars every path: record them under Gaps.
- **Regulated firms:** `mr.py br` reads Banco Central's supervised-entity register by CNPJ (`br_regulated`, with the authorisation status; "Autorizada em Atividade" is normal). A group company offering payments, credit or e-money under the brand that is not in it is not authorised by Banco Central itself: say so under Facts.

## Accounts

- A limitada usually publishes no accounts. Check SERPRO's Central de Balanços (`https://centraldebalancos.estaleiro.serpro.gov.br/centralbalancos/servicesapi/api/Participante/<CNPJ>`), where companies that publish deposit their statements, and record the accounts under Gaps when it has none.
- A Banco Central-supervised institution or payment institution reports quarterly figures in IF.data (total assets, equity, net profit, Basel ratio), on olinda.bcb.gov.br's `IFDATA` service (`IfDataCadastro(AnoMes=@AnoMes)` for the institution's code, then `IfDataValores(AnoMes=@AnoMes,TipoInstituicao=@TipoInstituicao,Relatorio=@Relatorio)` with report 1, the summary). Its filters can fail with a server error; if so, record it under Gaps. Leave the multi-year table to the Financials agent; report the latest equity.
- Public debt (debêntures, notas comerciais) is in CVM's offers data, which `mr.py br --offers` reads (`br_offer`: amount, lead, trustee, use of proceeds). The trustee's (agente fiduciário's) page for the note gives its status and remaining balance; leave the trustee's reports to the Financials agent.

## Insolvency and notices

The special situation in the CNPJ data shows recuperação judicial, falência or liquidation; Banco Central intervention or extrajudicial liquidation shows in `br_regulated`'s status.

## Courts and regulators

- **Courts are yours:** the Courts agent searches only US and UK courts.
  - TJSP's first-instance search (e-SAJ) by CNPJ or name works as a GET URL: `https://esaj.tjsp.jus.br/cpopg/search.do?conversationId=&cbPesquisa=DOCPARTE&dadosConsulta.valorConsulta=<CNPJ>&cdForo=-1`, or `cbPesquisa=NMPARTE` with the name. Fetch it or use a browser tool, a few searches only.
  - The state court where the company sits (TJPR's Projudi for Paraná, `https://consulta.tjpr.jus.br/projudi_consulta/`) has a reCAPTCHA: a browser tool only, never a script, and stop if a challenge appears.
  - Read each case's class: falência or recuperação judicial matters. A payments or consumer business has hundreds of small claims, which go under Facts as a count, not under Red flags.
  - JusBrasil (its robots.txt bars all), Escavador (Cloudflare), DataJud (needs CNJ's key, and has no party search) and DJEN (403): Gaps.
- **Regulators:**
  - Banco Central's sanction proceedings come from `mr.py br` (`br_sanction`, with the penalty and fine): a fine or warning goes under Facts, and a ban is a `br_flag`.
  - Banco Central's complaints ranking (`https://www3.bcb.gov.br/rdrweb/rest/ext/ranking/arquivo?ano=<YYYY>&periodicidade=TRIMESTRAL&periodo=<1-4>&tipo=Bancos+e+financeiras`, a CSV by institution name): report a large change in the index or in the number of clients Banco Central counts, under Facts.
  - CVM's sanction proceedings: `https://dados.cvm.gov.br/dados/PROCESSO/SANCIONADOR/DADOS/processo_sancionador.zip` (CVM's robots.txt allows `/dados/`, with a crawl delay of 10 seconds).

## Records from mr.py (`br-<CNPJ>.jsonl`)

`br_company` and `br_partner` come from the Receita; `capital_brl` is in reais. With `--chain`, each corporate partner's own record follows (`chain_level` 1, 2, ...), up to `br_foreign_parent`, a foreign holding with its country and city: add each holding and the foreign parent to the entity record. `br_regulated` and `br_sanction` come from Banco Central, and `br_offer` from CVM. `br_flag`:

- **Major:** a Receita status other than ATIVA, a special situation, a Banco Central special regime or closure (intervention, temporary special administration, liquidation, bankruptcy), or a Banco Central ban.
- **Review:** a Banco Central authorisation that is not in activity: check why.
