"""Mexico: the SAT's lists of non-compliant taxpayers (articles 69-B and 69 of the Código Fiscal de la Federación,
open CSVs) by RFC, and the CNBV's register of supervised entities (Padrón de Entidades Supervisadas) by name."""

import csv
import html
import io
import re
import urllib.parse
from .. import common, gleif


SAT_LISTS = "http://omawww.sat.gob.mx/cifras_sat/Documents/"  # served over http only
SAT_69B = "Listado_Completo_69-B.csv"
SAT_69 = ("Firmes.csv", "Exigibles.csv", "No%20localizados.csv")
PES = "https://pes.cnbv.gob.mx/Consulta/ConsultaEntidad?entidad={name}&nombreCorto=&subsectorName=NULL"
PES_HOST = "https://pes.cnbv.gob.mx"
_RFC_RE = re.compile(r"[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}")
# 69-B: Presunto (presumed to invoice simulated operations) and Definitivo are red flags; Desvirtuado (disproved)
# and Sentencia Favorable (won in court) are facts
MAJOR_69B = {"presunto", "definitivo"}


def _decode(raw):
    return raw.decode("utf-8") if raw[:3] == b"\xef\xbb\xbf" else raw.decode("cp1252", errors="replace")


def _cells(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_pes(page):
    """The CNBV register's result rows: CASFIM, legal name, short name, sector, and the detail page link."""
    rows = []
    for r in re.finditer(r'(?is)<tr[^>]*id="GridViewEntidad_DXDataRow\d+"[^>]*>(.*?)</tr>', page):
        cells = [_cells(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", r.group(1))]
        link = re.search(r'href="(/DetalleEntidad\?q=[^"&]+)', r.group(1))
        if len(cells) >= 4:
            rows.append({"casfim": cells[0] or None, "name": cells[1], "short_name": cells[2] or None,
                         "sector": cells[3], "detail": PES_HOST + html.unescape(link.group(1)) if link else None})
    return rows


def mx_report(query, name=None, fetcher=None, bytes_fetcher=None):
    """A Mexican company on the SAT's 69-B and 69 lists, by RFC, and its entries in the CNBV register, by name
    (the query when it is not an RFC, or --name)."""
    get = fetcher or (lambda u: common.fetch(u, None))
    get_bytes = bytes_fetcher or (lambda u: common.fetch_bytes(u, None))
    text = query.strip().upper()
    rfc = text if _RFC_RE.fullmatch(text) else None
    flags, dates = 0, {}
    if rfc:
        url = SAT_LISTS + SAT_69B
        try:
            lines = _decode(get_bytes(url)).splitlines()
            m = re.search(r"actualizada al ([^;\"]+)", lines[0] if lines else "")
            dates[SAT_69B] = m.group(1).strip() if m else None
            reader = csv.reader(lines[2:])
            header = next(reader, [])
            for row in reader:
                if len(row) > 3 and row[1].strip().upper() == rfc:
                    rec = {h: v for h, v in zip(header, row) if v and h not in ("No", "RFC")}
                    status = row[3].strip()
                    yield {"type": "mx_sat_69b", "rfc": rfc, "name": row[2], "status": status, "detail": rec,
                           "list_as_of": dates[SAT_69B], "url": url}
                    if status.lower() in MAJOR_69B:
                        flags += 1
                        yield {"type": "mx_flag", "severity": "major", "flag": f"SAT 69-B list: {status}",
                               "rule": "article 69-B CFF lists taxpayers the SAT presumes (Presunto) or has found "
                                       "(Definitivo) to invoice simulated operations",
                               "quote": f"{rfc} {row[2]} {status}", "url": url}
        except (common.FetchError, csv.Error) as e:
            yield {"type": "mx_unavailable", "part": "SAT 69-B list", "error": str(e), "url": url}
        for name_ in SAT_69:
            url = SAT_LISTS + name_
            try:
                for row in csv.DictReader(io.StringIO(_decode(get_bytes(url)))):
                    if (row.get("RFC") or "").strip().upper() == rfc:
                        flags += 1
                        yield {"type": "mx_sat_69", "rfc": rfc, "name": row.get("RAZON SOCIAL"),
                               "list": row.get("SUPUESTO"), "first_published": row.get("FECHA DE PRIMERA PUBLICACION"),
                               "state": row.get("ENTIDAD FEDERATIVA"), "url": url}
                        yield {"type": "mx_flag", "severity": "major", "flag": f"SAT article 69 list: {row.get('SUPUESTO')}",
                               "rule": "article 69 CFF lists taxpayers with firm (FIRMES) or enforceable (EXIGIBLES) tax "
                                       "debts, or that the SAT could not find at their address (NO LOCALIZADOS)",
                               "quote": f"{rfc} {row.get('RAZON SOCIAL')} {row.get('SUPUESTO')}", "url": url}
            except (common.FetchError, csv.Error) as e:
                yield {"type": "mx_unavailable", "part": f"SAT list {urllib.parse.unquote(name_)}", "error": str(e),
                       "url": url}
    search = name or (None if rfc else query.strip())
    entities = 0
    if search:
        url = PES.format(name=urllib.parse.quote(search))
        try:
            words = gleif.distinctive_words(search)
            for r in parse_pes(get(url)):
                if words & gleif.distinctive_words(r["name"] + " " + (r["short_name"] or "")):
                    entities += 1
                    yield {"type": "mx_cnbv_entity", **{k: v for k, v in r.items() if v}, "url": url}
        except common.FetchError as e:
            yield {"type": "mx_unavailable", "part": "CNBV register", "error": str(e), "url": url}
    yield {"type": "mx_summary", "query": query, "rfc": rfc, "flags": flags,
           "sat_lists": [urllib.parse.unquote(n) for n in (SAT_69B,) + SAT_69] if rfc else None,
           "sat_69b_as_of": dates.get(SAT_69B), "cnbv_entities": entities if search else None,
           "note": "the SAT lists are updated about once a year (69-B says its date; newer presumptions are only in "
                   "the SAT's PDF notices), so say what date they cover. A company the CNBV register does not list is "
                   "not supervised by the CNBV. Not covered: SIGER (account, CAPTCHA, terms), the PSM notices, CNBV "
                   "sanctions and CONDUSEF's SIPRES (browser tools)"}
