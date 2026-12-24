"""INE: población residente a 1 de enero por comunidad, para los euros por habitante."""
from __future__ import annotations

import logging

from ..descarga import Downloader, SourceError
from ..informe import Informe
from ..territorios import CCAA
from ..utiles import clean

log = logging.getLogger("dinero_datos")

# Estadística Continua de Población.
INE_API = "https://servicios.ine.es/wstempus/js/ES/"
INE_TABLA_POBLACION = 56940  # Población residente por fecha, sexo y edad (desde 1971), por comunidad
INE_PAGINA = "https://www.ine.es/jaxiT3/Tabla.htm?t=56940"
INE_NOMBRES = {
    "total nacional": "España",
    "asturias, principado de": "Asturias",
    "balears, illes": "Illes Balears",
    "castilla - la mancha": "Castilla-La Mancha",
    "comunitat valenciana": "C. Valenciana",
    "madrid, comunidad de": "Madrid",
    "murcia, región de": "Murcia",
    "navarra, comunidad foral de": "Navarra",
    "rioja, la": "La Rioja",
}


def series_poblacion(tabla: list[dict]) -> dict[str, str]:
    """De la tabla del INE, el código de la serie «total, todas las edades» de cada territorio."""
    out = {}
    for s in tabla:
        partes = [clean(p) for p in s.get("Nombre", "").split(".")]
        if "Todas las edades" not in partes or "Hombres" in partes or "Mujeres" in partes:
            continue
        territorio = next((p for p in partes if p and p not in ("Total", "Todas las edades", "Población", "Número")), None)
        if territorio:
            out[INE_NOMBRES.get(territorio.lower(), territorio)] = s["COD"]
    return out


def parse_serie_poblacion(serie: dict, desde: int) -> tuple[dict[str, int], list[str]]:
    """Valores a 1 de enero (periodo 19 del INE) por año; y los años provisionales."""
    valores, provisionales = {}, []
    for x in serie.get("Data", []):
        if x.get("FK_Periodo") != 19 or x.get("Valor") is None or x["Anyo"] < desde:
            continue
        valores[str(x["Anyo"])] = int(x["Valor"])
        if x.get("FK_TipoDato") == 2:
            provisionales.append(str(x["Anyo"]))
    return valores, provisionales


def fetch_poblacion(dl: Downloader, desde: int) -> dict:
    if dl.offline_dir is not None:
        raise SourceError("La población se consulta en la API del INE; no hay modo offline")

    codigos = series_poblacion(dl.json(f"{INE_API}DATOS_TABLA/{INE_TABLA_POBLACION}?nult=1"))
    faltan = [n for n in list(CCAA.values()) + ["España"] if n not in codigos]
    if faltan:
        raise SourceError(f"El INE no devolvió la población de: {', '.join(faltan)}")
    territorios, provisionales = {}, set()
    for nombre, cod in sorted(codigos.items()):
        valores, prov = parse_serie_poblacion(dl.json(f"{INE_API}DATOS_SERIE/{cod}?nult=120"), desde)
        if valores:
            territorios[nombre] = valores
            provisionales.update(prov)
    log.info("  Población: %d territorios, %s–%s", len(territorios), min(territorios["España"]), max(territorios["España"]))
    return {
        "fuente": INE_PAGINA,
        "fecha": "1 de enero de cada año",
        "provisionales": sorted(provisionales),
        "territorios": territorios,
    }


def comprobar_poblacion(d: dict, inf: Informe):
    t = d["territorios"]
    esp = t.get("España", {})
    partes = [k for k in t if k != "España"]
    fallos = []
    for y, v in esp.items():
        s = sum(t[k].get(y, 0) for k in partes)
        if abs(s - v) > 10:
            fallos.append(f"{y}: comunidades + Ceuta y Melilla = {s} ≠ España {v}")
    inf.prueba("poblacion", "Comunidades, Ceuta y Melilla suman la población de España", fallos, len(esp))
