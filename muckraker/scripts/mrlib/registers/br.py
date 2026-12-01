"""Brazil: Receita Federal CNPJ open data, Banco Central's supervised entities and sanctions (olinda OData), and
CVM's public offers."""

import csv
import datetime as dt
import io
import json
import re
import urllib.parse
import zipfile
from .. import common


# --------------------------------------------------------------- Brazil ----

MINHARECEITA = "https://minhareceita.org/"  # the Receita Federal's CNPJ open data; BrasilAPI's robots.txt bars /api/
BCB_ENTITIES = ("https://olinda.bcb.gov.br/olinda/servico/BcBase/versao/v2/odata/"
                "EntidadesSupervisionadas(dataBase=@dataBase)")
BCB_SANCTIONS = ("https://olinda.bcb.gov.br/olinda/servico/Gepad_QuadroPenalidades/versao/v1/odata/"
                 "QuadroGeralProcessoAdministrativoSancionador")
CVM_OFFERS = "https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip"  # daily; crawl-delay 10
FOREIGN = "Empresa Domiciliada no Exterior"
CHAIN_DEPTH = 5
# BcBase's TipoSituacaoPessoaJuridica codes: 3 is "Autorizada em Atividade"; these are special regimes or closure
BCB_MAJOR = {"5", "6", "7", "9", "10", "12", "13"}
# Gepad penalties that bar the company from acting, unlike a fine or a warning
BCB_BARS = ("INABILITA", "PROIBI")


def cnpj_from_root(root):
    """The head office's 14-digit CNPJ from an 8-digit root: root + 0001 + the two mod-11 check digits."""
    base = root + "0001"
    for weights in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
        r = sum(int(c) * w for c, w in zip(base, weights)) % 11
        base += str(0 if r < 2 else 11 - r)
    return base


def odata_url(base, filter_, params=None):
    q = dict(params or {})
    q.update({"$filter": filter_, "$format": "json"})
    return base + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def br_report(cnpj, fetcher=None, chain=False, regulators=True, offers=False, bytes_fetcher=None, today=None):
    """A Brazilian company from the Receita Federal's CNPJ open data: registration status, special situation
    (judicial recovery, bankruptcy), capital, activity, and partners and administrators. With `chain`, each
    corporate partner's own record up the ownership chain to a foreign parent; with `regulators`, its Banco
    Central authorisation and sanctions; with `offers`, its public offers of securities registered with CVM."""
    get = fetcher or (lambda u: common.fetch(u, None))
    number = re.sub(r"\D", "", cnpj)
    if len(number) != 14:
        yield {"type": "br_note", "note": "mr.py br takes a 14-digit CNPJ (with or without punctuation)"}
        return
    try:
        month = json.loads(get(MINHARECEITA + "updated")).get("message")
    except (common.FetchError, ValueError):
        month = None
    seen = set()
    queue = [(number, 0)]
    while queue:
        current, level = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        partners = []
        for r in _company(get, current, month, level):
            if r["type"] == "br_partner" and r.get("partner_cnpj"):
                partners.append(r["partner_cnpj"])
            yield r
        if chain and level < CHAIN_DEPTH:
            queue += [(p, level + 1) for p in partners]
    if regulators:
        yield from _regulators(get, number, today or dt.date.today())
    if offers:
        yield from _offers(bytes_fetcher or (lambda u: common.fetch_bytes(u, None)), number)


def _company(get, number, month, level):
    url = MINHARECEITA + number
    try:
        d = json.loads(get(url))
    except common.FetchError as e:
        if "HTTP 400" in str(e) or "HTTP 404" in str(e):
            yield {"type": "br_note", "url": url, "note": f"the CNPJ open data has no company {number}"}
            return
        raise
    status, special = d.get("descricao_situacao_cadastral"), (d.get("situacao_especial") or "").strip()
    level_field = {"chain_level": level} if level else {}
    if d.get("natureza_juridica") == FOREIGN:
        # a foreign company holding a Brazilian CNPJ: the record gives its country and city, not its register
        yield {"type": "br_foreign_parent", "cnpj": number, "name": d.get("razao_social"),
               "country": d.get("pais"), "city": d.get("nome_cidade_no_exterior"), "status": status,
               "registered": d.get("data_inicio_atividade"), **level_field, "url": url}
        return
    yield {"type": "br_company", "cnpj": number, "name": d.get("razao_social"), "trade_name": d.get("nome_fantasia") or None,
           "legal_form": d.get("natureza_juridica"), "size": d.get("porte"),
           "office": d.get("descricao_identificador_matriz_filial"), "status": status,
           "status_since": d.get("data_situacao_cadastral"), "status_reason": d.get("descricao_motivo_situacao_cadastral"),
           "special_situation": special or None, "special_since": d.get("data_situacao_especial"),
           "started": d.get("data_inicio_atividade"), "capital_brl": d.get("capital_social"),
           "activity": d.get("cnae_fiscal_descricao"), "city": ", ".join(filter(None, [d.get("municipio"), d.get("uf")])),
           "data_month": month, **level_field, "url": url}
    for p in d.get("qsa") or []:
        root = re.sub(r"\D", "", p.get("cnpj_cpf_do_socio") or "")
        # identificador_de_socio 1 is a company (its CNPJ root is given); 2 is a person (CPF masked)
        corporate = p.get("identificador_de_socio") == 1 and len(root) == 8
        yield {"type": "br_partner", "company_cnpj": number, "name": p.get("nome_socio"),
               "role": p.get("qualificacao_socio"), "since": p.get("data_entrada_sociedade"),
               **({"partner_cnpj": cnpj_from_root(root)} if corporate else {}),
               **({"country": p["pais"]} if p.get("pais") else {}),
               **({"representative": p["nome_representante_legal"],
                   "representative_role": p.get("qualificacao_representante_legal")}
                  if p.get("nome_representante_legal") else {}), "url": url}
    if status and status != "ATIVA":
        yield {"type": "br_flag", "flag": "not active", "severity": "major", "cnpj": number, "status": status,
               "since": d.get("data_situacao_cadastral"), "reason": d.get("descricao_motivo_situacao_cadastral"), "url": url}
    if special:
        yield {"type": "br_flag", "flag": "special situation", "severity": "major", "cnpj": number, "situation": special,
               "since": d.get("data_situacao_especial"),
               "rule": "the Receita records judicial recovery (recuperação judicial), bankruptcy (falência) or "
                       "liquidation as a special situation", "url": url}


def _regulators(get, number, today):
    month = today.replace(day=1).strftime("%m-%d-%Y")
    url = odata_url(BCB_ENTITIES, f"startswith(codigoCNPJ14,'{number}')", {"@dataBase": f"'{month}'"})
    try:
        rows = json.loads(get(url)).get("value") or []
        for r in rows:
            code = r.get("codigoTipoSituacaoPessoaJuridica")
            yield {"type": "br_regulated", "cnpj": number, "name": r.get("nomeEntidadeInteresse"),
                   "entity_type": r.get("descricaoTipoEntidadeSupervisionada"),
                   "status": r.get("descricaoTipoSituacaoPessoaJuridica"), "trade_name": r.get("nomeFantasia"),
                   "as_of": r.get("database"), "url": url}
            if code in BCB_MAJOR:
                yield {"type": "br_flag", "flag": "Banco Central special regime or closure", "severity": "major",
                       "cnpj": number, "status": r.get("descricaoTipoSituacaoPessoaJuridica"),
                       "rule": "Banco Central's register shows the institution under intervention, temporary special "
                               "administration, extrajudicial or ordinary liquidation, or bankruptcy",
                       "quote": f"{r.get('nomeEntidadeInteresse')} {r.get('descricaoTipoSituacaoPessoaJuridica')}",
                       "url": url}
            elif code != "3":
                yield {"type": "br_flag", "flag": "Banco Central authorisation not in activity", "severity": "review",
                       "cnpj": number, "status": r.get("descricaoTipoSituacaoPessoaJuridica"),
                       "rule": "an authorisation that is not 'Autorizada em Atividade' (paralysed, without activity, "
                               "cancelled or closed): check why", "url": url}
        if not rows:
            yield {"type": "br_note", "cnpj": number, "url": url,
                   "note": "not among the entities Banco Central supervises: a group company offering payments, "
                           "credit or e-money under the brand without its own authorisation goes under Facts"}
    except (common.FetchError, ValueError) as e:
        yield {"type": "br_unavailable", "part": "Banco Central supervised entities", "error": str(e), "url": url}
    url = odata_url(BCB_SANCTIONS, f"startswith(CPF_CNPJ,'{number}')")
    try:
        for r in json.loads(get(url)).get("value") or []:
            penalty = r.get("Tipo_penalidade_2_instancia") or r.get("Tipo_penalidade_1_instancia")
            fine = r.get("Valor_da_multa_2_instancia") or r.get("Valor_da_multa_1_instancia")
            yield {"type": "br_sanction", "cnpj": number, "pas": r.get("PAS"), "name": r.get("Nome"),
                   "cited": r.get("Data_da_citacao"), "decided": r.get("Data_da_decisao_2_instancia")
                   or r.get("Data_da_decisao_1_instancia"), "penalty": penalty, "fine_brl": fine,
                   "appealed": r.get("Apresentou_recurso"), "status": r.get("Situacao"), "url": url}
            if penalty and penalty.upper().startswith(BCB_BARS):
                yield {"type": "br_flag", "flag": "Banco Central barred the company", "severity": "major",
                       "cnpj": number, "penalty": penalty, "pas": r.get("PAS"),
                       "rule": "a sanction proceeding ended in a ban (inabilitação or proibição); a fine or warning "
                               "is a fact, not a red flag",
                       "quote": f"PAS {r.get('PAS')} {r.get('Nome')} {penalty}", "url": url}
    except (common.FetchError, ValueError) as e:
        yield {"type": "br_unavailable", "part": "Banco Central sanctions", "error": str(e), "url": url}


def _offers(get_bytes, number):
    try:
        z = zipfile.ZipFile(io.BytesIO(get_bytes(CVM_OFFERS)))
    except (common.FetchError, zipfile.BadZipFile) as e:
        yield {"type": "br_unavailable", "part": "CVM offers", "error": str(e), "url": CVM_OFFERS}
        return
    found = 0
    for name in z.namelist():
        if not name.endswith(".csv"):
            continue
        new_rule = "160" in name  # offers under CVM Resolution 160 (since 2023) have their own columns
        for r in csv.DictReader(io.StringIO(z.read(name).decode("latin-1")), delimiter=";"):
            if re.sub(r"\D", "", r.get("CNPJ_Emissor") or "") != number:
                continue
            found += 1
            if new_rule:
                rec = {"security": r.get("Valor_Mobiliario"), "status": r.get("Status_Requerimento"),
                       "registered": r.get("Data_Registro"), "closed": r.get("Data_Encerramento"),
                       "amount_brl": r.get("Valor_Total_Registrado"), "offered_to": r.get("Publico_alvo"),
                       "lead": r.get("Nome_Lider"), "trustee": r.get("Agente_fiduciario"),
                       "use_of_proceeds": r.get("Destinacao_recursos")}
            else:
                rec = {"security": r.get("Tipo_Ativo"), "registered": r.get("Data_Registro_Oferta"),
                       "closed": r.get("Data_Encerramento_Oferta"), "matures": r.get("Data_Vencimento"),
                       "amount_brl": r.get("Valor_Total"), "lead": r.get("Nome_Lider")}
            yield {"type": "br_offer", "cnpj": number, "issuer": r.get("Nome_Emissor"), "file": name,
                   **{k: v for k, v in rec.items() if v}, "url": CVM_OFFERS}
    yield {"type": "br_summary", "cnpj": number, "offers": found, "url": CVM_OFFERS,
           "note": "CVM's register of public offers (debêntures, notas comerciais, shares) by issuer CNPJ; the "
                   "trustee (agente fiduciário) reports a note's balance and defaults: leave those to Financials"}
