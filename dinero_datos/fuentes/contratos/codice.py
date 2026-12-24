"""Lectura de los ATOM de la Plataforma (formato CODICE) y sus listas de códigos."""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree.ElementTree import iterparse

from ...nif import PERSONA_FISICA, tipo_nif
from ...utiles import clean

# Listas de códigos CODICE (contrataciondelestado.es/codice/cl/...)
TIPOS = {
    "1": "Suministros", "2": "Servicios", "3": "Obras", "21": "Gestión de servicios públicos",
    "22": "Concesión de servicios", "31": "Concesión de obras públicas", "32": "Concesión de obras",
    "40": "Colaboración público-privada", "7": "Administrativo especial", "8": "Privado",
    "50": "Patrimonial", "999": "Otros",
}
# SyndicationTenderingProcessCode 2.07
PROCEDIMIENTOS = {
    "1": "Abierto", "2": "Restringido", "3": "Negociado sin publicidad", "4": "Negociado con publicidad",
    "5": "Diálogo competitivo", "6": "Contrato menor", "7": "Derivado de acuerdo marco",
    "8": "Concurso de proyectos", "9": "Abierto simplificado", "10": "Asociación para la innovación",
    "11": "Derivado de asociación para la innovación", "12": "Basado en sistema dinámico de adquisición",
    "13": "Licitación con negociación", "100": "Normas internas", "999": "Otros",
}
# ContractingSystemTypeCode 2.08. Establecer un acuerdo marco o un sistema dinámico de adquisición fija
# un valor máximo para varios años y empresas, no un gasto: no se suma al importe adjudicado. Los
# contratos basados en ellos (3 y 4) sí son gasto.
SISTEMAS = {"0": "Contrato", "1": "Acuerdo marco", "2": "Sistema dinámico de adquisición",
            "3": "Basado en acuerdo marco", "4": "Basado en sistema dinámico de adquisición"}
SISTEMAS_VALOR_MAXIMO = {"1", "2"}
# TenderResultCode 2.09: 1 y 2 adjudicado (provisional y definitivo), 8 adjudicado, 9 formalizado.
# Los desiertos, desistimientos y renuncias no cuentan.
RESULTADOS_ADJUDICADOS = {"1", "2", "8", "9"}

NS = {
    "a": "http://www.w3.org/2005/Atom",
    "cbc": "urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2",
    "pe": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonAggregateComponents-2",
    "pb": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonBasicComponents-2",
    "at": "http://purl.org/atompub/tombstones/1.0",
}
ENTRADA = f"{{{NS['a']}}}entry"
ENTRADA_BORRADA = f"{{{NS['at']}}}deleted-entry"
_SIN_TILDES = str.maketrans("ÁÉÍÓÚÜÑáéíóúüñ", "AEIOUUNaeiouun")


def _num(t: str | None) -> float | None:
    try:
        return float(t) if t not in (None, "") else None
    except ValueError:
        return None


def _txt(e, ruta: str) -> str:
    x = e.find(ruta, NS) if e is not None else None
    return clean(x.text) if x is not None and x.text else ""


def administracion(cadena: list[str]) -> str:
    """Cadena de ParentLocatedParty (de abajo arriba, termina en «Sector Público») → administración.

    Bajo «Sector Público» cuelgan ENTIDADES LOCALES, COMUNIDADES Y CIUDADES AUTÓNOMAS,
    OTRAS ENTIDADES DEL SECTOR PÚBLICO (sociedades, fundaciones y consorcios de cada
    administración, universidades, mutuas…) y, directamente, los ministerios y demás
    órganos del Estado. Las sociedades, fundaciones y consorcios cuentan con su administración.
    """
    k = [n.upper().translate(_SIN_TILDES) for n in cadena]
    if k and k[-1] == "SECTOR PUBLICO":
        k = k[:-1]
    if not k:
        return "Otras entidades"
    n1, n2 = k[-1], (k[-2] if len(k) > 1 else "")
    if n1 == "ENTIDADES LOCALES":
        return "Entidades locales"
    if n1.startswith("COMUNIDADES Y CIUDADES"):
        return "Comunidades autónomas"
    if n1.startswith("OTRAS ENTIDADES"):
        if "ESTATAL" in n2:
            return "Estado"
        if "ENTIDADES LOCALES" in n2:
            return "Entidades locales"
        if "COMUNIDADES" in n2:
            return "Comunidades autónomas"
        if "UNIVERSIDAD" in n2:
            return "Universidades"
        return "Otras entidades"
    return "Estado"


def leer_entrada(e) -> dict | None:
    """Un <entry> → {id, updated, adjudicaciones: [...], organo: [...]} (None si no es una licitación)."""
    cfs = e.find("pe:ContractFolderStatus", NS)
    if cfs is None:
        return None
    ident = _txt(e, "a:id").rsplit("/", 1)[-1]
    link = e.find("a:link", NS)
    lcp = cfs.find("pe:LocatedContractingParty", NS)
    party = lcp.find("cac:Party", NS) if lcp is not None else None
    nif_org = ""
    if party is not None:
        for pid in party.findall("cac:PartyIdentification/cbc:ID", NS):
            if pid.get("schemeName") == "NIF":
                nif_org = clean(pid.text).upper()
    cadena, p = [], lcp
    while p is not None:
        p = p.find("pe:ParentLocatedParty", NS)
        if p is not None:
            cadena.append(_txt(p, "cac:PartyName/cbc:Name"))
    organo = [_txt(party, "cac:PartyName/cbc:Name"), nif_org, administracion(cadena)]
    pp = cfs.find("cac:ProcurementProject", NS)
    titulo = _txt(pp, "cbc:Name") or _txt(e, "a:title")
    tipo = _txt(pp, "cbc:TypeCode")
    cpv = _txt(pp, "cac:RequiredCommodityClassification/cbc:ItemClassificationCode")
    nuts = _txt(pp, "cac:RealizedLocation/cbc:CountrySubentityCode")
    lotes = {_txt(l, "cbc:ID"): _txt(l, "cac:ProcurementProject/cbc:Name")
             for l in cfs.findall("cac:ProcurementProjectLot", NS)}
    proc = _txt(cfs, "cac:TenderingProcess/cbc:ProcedureCode")
    sistema = _txt(cfs, "cac:TenderingProcess/cbc:ContractingSystemCode") or "0"
    ue = _txt(cfs, "cac:TenderingTerms/cbc:FundingProgramCode")
    adj, vistos = [], set()
    for tr in cfs.findall("cac:TenderResult", NS):
        if _txt(tr, "cbc:ResultCode") not in RESULTADOS_ADJUDICADOS:
            continue
        fecha = _txt(tr, "cbc:AwardDate")[:10]
        ganadores = tr.findall("cac:WinningParty", NS)
        if not fecha or not ganadores:
            continue
        tot = tr.find("cac:AwardedTenderedProject/cac:LegalMonetaryTotal", NS)
        sin_iva = _num(_txt(tot, "cbc:TaxExclusiveAmount"))
        con_iva = _num(_txt(tot, "cbc:PayableAmount"))
        lote = _txt(tr, "cac:AwardedTenderedProject/cbc:ProcurementProjectLotID")
        ofertas = _num(_txt(tr, "cbc:ReceivedTenderQuantity"))
        pyme = _txt(tr, "cbc:SMEAwardedIndicator")
        # Varios adjudicatarios de un mismo lote (sobre todo en acuerdos marco): la Plataforma repite en
        # cada uno el importe del conjunto, así que solo cuenta una vez; los demás quedan «compartidos».
        repetido = bool(sin_iva) and (lote, sin_iva) in vistos
        vistos.add((lote, sin_iva))
        for i, g in enumerate(ganadores):
            nif = _txt(g, "cac:PartyIdentification/cbc:ID").upper().replace(" ", "").replace("-", "")
            nombre = _txt(g, "cac:PartyName/cbc:Name")
            if tipo_nif(nif) == "fisica" and nif:
                nif, nombre = "", PERSONA_FISICA
            adj.append({
                "expediente": _txt(cfs, "cbc:ContractFolderID"),
                "titulo": (lotes.get(lote) if lote and lotes.get(lote) else titulo),
                "lote": lote, "nif": nif, "nombre": nombre,
                "sin_iva": None if i or repetido else sin_iva, "con_iva": None if i or repetido else con_iva,
                "comparte": len(ganadores) > 1 or repetido,
                "fecha": fecha, "tipo": tipo, "procedimiento": proc, "sistema": sistema,
                "ofertas": int(ofertas) if ofertas is not None else None,
                "pyme": {"true": True, "false": False}.get(pyme), "cpv": cpv[:8], "nuts": nuts, "ue": ue,
            })
    return {"id": ident, "updated": _txt(e, "a:updated"), "url": link.get("href") if link is not None else "",
            "organo": organo, "adjudicaciones": adj}


def leer_atom(f):
    """Recorre un fichero ATOM sin cargarlo entero: genera ("entrada", dict) y ("borrada", id, cuando)."""
    for ev, el in iterparse(f, events=("end",)):
        if el.tag == ENTRADA:
            d = leer_entrada(el)
            if d:
                yield ("entrada", d)
            el.clear()
        elif el.tag == ENTRADA_BORRADA:
            yield ("borrada", el.get("ref", "").rsplit("/", 1)[-1], el.get("when", ""))
            el.clear()


def leer_mes(ruta: Path) -> tuple[dict, dict]:
    """ZIP de un mes → ({id: última versión de la entrada en ese mes}, {id: fecha de borrado})."""
    entradas, borradas = {}, {}
    with zipfile.ZipFile(ruta) as z:
        for n in z.namelist():
            if not n.endswith(".atom"):
                continue
            with z.open(n) as f:
                for ev in leer_atom(f):
                    if ev[0] == "entrada":
                        d = ev[1]
                        if d["id"] not in entradas or d["updated"] > entradas[d["id"]]["updated"]:
                            entradas[d["id"]] = d
                    else:
                        borradas[ev[1]] = max(ev[2], borradas.get(ev[1], ""))
    return entradas, borradas
