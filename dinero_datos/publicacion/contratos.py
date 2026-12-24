"""Contratos: de los ZIP mensuales a contratos.json y sus ficheros por mes y por adjudicatario."""
from __future__ import annotations

import datetime as dt
import gzip
import json
import logging
import zipfile
from pathlib import Path

from ..descarga import SourceError
from ..fuentes.contratos.codice import PROCEDIMIENTOS, SISTEMAS, SISTEMAS_VALOR_MAXIMO, TIPOS, leer_mes
from ..fuentes.contratos.descarga import CONEXIONES, DESDE, PLACSP_FICHERO, RAW_CONTRATOS, descargar, meses
from ..informe import Informe, casi
from ..nif import NIF_TIPOS, PERSONA_FISICA
from ..territorios import NUTS2
from ..utiles import r2

log = logging.getLogger("dinero_datos")

PLACSP_PAGINA = "https://www.hacienda.gob.es/es-ES/GobiernoAbierto/Datos%20Abiertos/Paginas/LicitacionesContratante.aspx"
PLACSP_ORIGEN = "Plataforma de Contratación del Sector Público (Ministerio de Hacienda)"
TOP = 100  # mayores adjudicatarios por año en el resumen
ADMINISTRACION_ORDEN = ["Estado", "Comunidades autónomas", "Entidades locales", "Universidades", "Otras entidades"]
# Una fila por adjudicación. «adjudicatario» y «organo» son posiciones en las listas del mismo fichero.
CAMPOS = ["id", "enlace", "organo", "expediente", "lote", "titulo", "adjudicatario", "sin_iva", "con_iva",
          "fecha", "tipo", "procedimiento", "sistema", "ofertas", "pyme", "cpv", "nuts", "ue", "comparte"]
COL = {campo: i for i, campo in enumerate(CAMPOS)}
ENLACE = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl="
VERSION_CACHE = 2


def _mes_en_cache(zip_path: Path) -> tuple[dict, dict]:
    """leer_mes con una copia ya procesada al lado (raw/contratos/AAAAMM.json.gz)."""
    cache = zip_path.with_suffix(".json.gz")
    if cache.exists() and cache.stat().st_mtime >= zip_path.stat().st_mtime:
        d = json.loads(gzip.decompress(cache.read_bytes()))
        if d.get("v") == VERSION_CACHE:
            return d["entradas"], d["borradas"]
    entradas, borradas = leer_mes(zip_path)
    cache.write_bytes(gzip.compress(json.dumps({"v": VERSION_CACHE, "entradas": entradas, "borradas": borradas},
                                               ensure_ascii=False).encode(), 6))
    return entradas, borradas


def consolidar(carpeta: Path = RAW_CONTRATOS, desde: str = DESDE) -> tuple[dict, list[str]]:
    """Última versión de cada licitación en todos los meses descargados, sin las anuladas."""
    ultimas, borradas, leidos = {}, {}, []
    for mes in meses(desde):
        z = carpeta / PLACSP_FICHERO.format(mes=mes)
        if not z.exists():
            continue
        try:
            entradas, borr = _mes_en_cache(z)
        except zipfile.BadZipFile:
            log.warning("  contratos %s: ZIP dañado, se omite", mes)
            continue
        for i, d in entradas.items():
            if i not in ultimas or d["updated"] > ultimas[i]["updated"]:
                ultimas[i] = d
        for i, w in borr.items():
            borradas[i] = max(w, borradas.get(i, ""))
        leidos.append(mes)
        log.info("  contratos %s: %d licitaciones (%d acumuladas)", mes, len(entradas), len(ultimas))
    for i, w in borradas.items():
        if i in ultimas and w >= ultimas[i]["updated"]:
            del ultimas[i]
    return ultimas, leidos


def desde_continuo(leidos: list[str], desde: str = DESDE, hoy: dt.date | None = None) -> str:
    """Primer mes del tramo sin huecos que llega hasta hoy: las adjudicaciones anteriores
    no se publican porque su cobertura estaría incompleta (los meses se descargan del más
    reciente al más antiguo)."""
    hechos, primero = set(leidos), None
    for m in reversed(meses(desde, hoy)):
        if m not in hechos:
            break
        primero = m
    return primero or max(leidos)


def comunidad(nuts: str) -> str:
    return NUTS2.get((nuts or "")[:4], "Varias o sin especificar")


def _suma(d: dict, k: str, eur: float | None) -> None:
    x = d.setdefault(k, [0, 0.0])
    x[0] += 1
    x[1] += eur or 0


def _ordenar(d: dict) -> dict:
    return {k: [v[0], r2(v[1])] for k, v in sorted(d.items(), key=lambda kv: -kv[1][1])}


class _Lista:
    """Lista sin repetidos: posicion() devuelve el lugar de cada elemento y lo añade si es nuevo."""

    def __init__(self):
        self.elementos: list[list] = []
        self._posiciones: dict[tuple, int] = {}

    def posicion(self, elemento: tuple) -> int:
        if elemento not in self._posiciones:
            self._posiciones[elemento] = len(self.elementos)
            self.elementos.append(list(elemento))
        return self._posiciones[elemento]


def _adjudicaciones_por_anio(ultimas: dict, inicio: str, fin: str) -> dict[str, list[tuple[int, dict, dict]]]:
    """{año: [(id, licitación, adjudicación)]} de lo adjudicado entre dos fechas, de mayor a menor importe."""
    por_anio: dict[str, list] = {}
    for ident in sorted(ultimas, key=int):
        lic = ultimas[ident]
        for a in lic["adjudicaciones"]:
            if inicio <= a["fecha"] <= fin:
                por_anio.setdefault(a["fecha"][:4], []).append((int(ident), lic, a))
    for items in por_anio.values():
        items.sort(key=lambda x: (-(x[2]["sin_iva"] or 0), x[0]))
    return dict(sorted(por_anio.items(), reverse=True))


def _filas(items: list[tuple[int, dict, dict]]) -> tuple[list[list], list[list], list[list]]:
    """Adjudicaciones de un año → (filas con las columnas de CAMPOS, órganos, adjudicatarios)."""
    organos, adjudicatarios, filas = _Lista(), _Lista(), []
    for ident, lic, a in items:
        _, _, enlace = (lic.get("url") or "").partition("idEvl=")
        filas.append([
            ident, enlace, organos.posicion(tuple(lic["organo"])), a["expediente"], a["lote"], a["titulo"],
            adjudicatarios.posicion((a["nif"], a["nombre"])), r2(a["sin_iva"]), r2(a["con_iva"]),
            a["fecha"], a["tipo"], a["procedimiento"], a.get("sistema", "0"), a["ofertas"],
            None if a["pyme"] is None else int(a["pyme"]), a["cpv"], a["nuts"], a["ue"], int(bool(a.get("comparte"))),
        ])
    return filas, organos.elementos, adjudicatarios.elementos


def _reindexar(filas: list[list], campo: str, elementos: list[list]) -> list[list]:
    """Cambia en las filas la posición en `elementos` por la que tienen entre los usados, que devuelve."""
    usados = sorted({f[COL[campo]] for f in filas})
    nueva = {vieja: i for i, vieja in enumerate(usados)}
    for f in filas:
        f[COL[campo]] = nueva[f[COL[campo]]]
    return [elementos[i] for i in usados]


def _fichero_mes(mes: str, filas: list[list], organos: list[list], adjudicatarios: list[list]) -> dict:
    filas = [list(f) for f in filas]
    return {
        "mes": mes, "origen": PLACSP_ORIGEN, "unidad": "euros", "enlace": ENLACE,
        "campos": CAMPOS, "campos_organo": ["nombre", "nif", "administracion"],
        "campos_adjudicatario": ["nif", "nombre"],
        "organos": _reindexar(filas, "organo", organos),
        "adjudicatarios": _reindexar(filas, "adjudicatario", adjudicatarios),
        "adjudicaciones": filas,
    }


def _fichero_adjudicatarios(anio: str, filas: list[list], adjudicatarios: list[list]) -> dict:
    por_nif: dict[str, list] = {}
    for f in filas:
        nif = adjudicatarios[f[COL["adjudicatario"]]][0]
        if nif and f[COL["sistema"]] not in SISTEMAS_VALOR_MAXIMO:
            _suma(por_nif, nif, f[COL["sin_iva"]])
    return {
        "anio": int(anio), "origen": PLACSP_ORIGEN, "campos": ["adjudicaciones", "euros_sin_iva"],
        "nota": "Sin el valor máximo de los acuerdos marco y sistemas dinámicos de adquisición.",
        "adjudicatarios": _ordenar(por_nif),
    }


def construir(ultimas: dict, leidos: list[str], desde: str = DESDE, hoy: dt.date | None = None) -> dict[str, dict]:
    """Licitaciones consolidadas → contratos.json (resúmenes), contratos-AAAA-MM.json (cada adjudicación,
    por mes de adjudicación) y contratos-adjudicatarios-AAAA.json (totales por NIF, para cruzar con otras fuentes)."""
    hoy = hoy or dt.date.today()
    inicio = f"{desde[:4]}-{desde[4:]}-01"
    ficheros, resumen = {}, {}
    for anio, items in _adjudicaciones_por_anio(ultimas, inicio, hoy.isoformat()).items():
        filas, organos, adjudicatarios = _filas(items)
        # Un fichero por mes de adjudicación: cada uno pesa unos 5 MB y, al actualizar, solo cambian los
        # meses recientes (el historial de git del repositorio de datos crece poco).
        por_mes: dict[str, list] = {}
        for f in filas:
            por_mes.setdefault(f[COL["fecha"]][:7], []).append(f)
        nombres_mes = []
        for mes, filas_mes in sorted(por_mes.items()):
            nombre = f"contratos-{mes}.json"
            nombres_mes.append(nombre)
            ficheros[nombre] = _fichero_mes(mes, filas_mes, organos, adjudicatarios)
        nombre_adj = f"contratos-adjudicatarios-{anio}.json"
        ficheros[nombre_adj] = _fichero_adjudicatarios(anio, filas, adjudicatarios)
        resumen[anio] = {"ficheros": nombres_mes, "fichero_adjudicatarios": nombre_adj,
                         **resumir(filas, organos, adjudicatarios)}
    principal = {
        "fuente": PLACSP_PAGINA, "origen": PLACSP_ORIGEN,
        "cobertura": {"desde": inicio, "meses": leidos,
                      "hasta": max((d["updated"] for d in ultimas.values()), default="")[:10]},
        "ambito": "Licitaciones de los perfiles del contratante alojados en la Plataforma de Contratación del "
                  "Sector Público. No incluye las plataformas autonómicas agregadas (Cataluña, Madrid, Andalucía, "
                  "País Vasco, Galicia, Navarra, La Rioja…) ni los contratos menores.",
        "disociacion": "Dinero Público no publica el nombre ni el NIF de los adjudicatarios que son personas físicas: "
                       "figuran como «" + PERSONA_FISICA + "» y solo cuentan en los totales.",
        "unidad": "euros; importe de adjudicación sin IVA salvo que se indique",
        "valor_maximo": "Los acuerdos marco y sistemas dinámicos de adquisición no suman al importe adjudicado: "
                        "su importe es un máximo para varios años y empresas. Van aparte en «valor_maximo».",
        "en_curso": [a for a in resumen if int(a) >= hoy.year],
        "tipos": TIPOS, "procedimientos": PROCEDIMIENTOS, "sistemas": SISTEMAS, "nif_tipos": NIF_TIPOS,
        "comunidades": NUTS2, "administraciones": ADMINISTRACION_ORDEN,
        "anios": resumen,
    }
    return {"contratos.json": principal, **ficheros}


def _nombre_codigo(lista: dict[str, str], codigo: str) -> str:
    return lista.get(codigo, "Otros") if codigo else "Sin información"


def resumir(filas: list[list], organos: list[list], adjud: list[list]) -> dict:
    """Totales del año. Solo cuentan los contratos (no el valor máximo de acuerdos marco y SDA)."""
    por_tipo, por_procedimiento, por_sistema, por_administracion, por_comunidad, por_mes = {}, {}, {}, {}, {}, {}
    por_organo, por_adjudicatario, totales = {}, {}, {}
    con_iva = 0
    for fila in filas:
        a = dict(zip(CAMPOS, fila))
        eur = a["sin_iva"] or 0
        if a["sistema"] in SISTEMAS_VALOR_MAXIMO:
            _suma(totales, "valor_maximo", eur)
            continue
        _suma(totales, "contratos", eur)
        con_iva += a["con_iva"] or 0
        _suma(por_tipo, _nombre_codigo(TIPOS, a["tipo"]), eur)
        _suma(por_procedimiento, _nombre_codigo(PROCEDIMIENTOS, a["procedimiento"]), eur)
        _suma(por_sistema, SISTEMAS.get(a["sistema"], "Contrato"), eur)
        _suma(por_administracion, organos[a["organo"]][2], eur)
        _suma(por_comunidad, comunidad(a["nuts"]), eur)
        _suma(por_mes, a["fecha"][:7], eur)
        _suma(por_organo, a["organo"], eur)
        if adjud[a["adjudicatario"]][0]:
            _suma(por_adjudicatario, a["adjudicatario"], eur)
        if a["ofertas"] == 1:
            _suma(totales, "una_oferta", eur)
        if a["pyme"] == 1:
            _suma(totales, "pyme", eur)
        if a["ue"] and a["ue"] != "NO-EU":
            _suma(totales, "fondos_ue", eur)

    def total(clave: str) -> list:
        n, eur = totales.get(clave, (0, 0.0))
        return [n, r2(eur)]

    n, importe = total("contratos")
    return {
        "adjudicaciones": n, "importe": importe, "con_iva": r2(con_iva),
        "adjudicatarios": len(por_adjudicatario), "organos": len(por_organo),
        "valor_maximo": total("valor_maximo"),
        "una_oferta": total("una_oferta"), "pyme": total("pyme"), "fondos_ue": total("fondos_ue"),
        "por_tipo": _ordenar(por_tipo), "por_procedimiento": _ordenar(por_procedimiento),
        "por_sistema": _ordenar(por_sistema), "por_administracion": _ordenar(por_administracion),
        "por_comunidad": _ordenar(por_comunidad),
        "por_mes": {k: [v[0], r2(v[1])] for k, v in sorted(por_mes.items())},
        "mayores": [[*adjud[i], eur, n] for i, (n, eur) in _mayores(por_adjudicatario)],
        "mayores_organos": [[organos[i][0], organos[i][2], eur, n] for i, (n, eur) in _mayores(por_organo)],
    }


def _mayores(d: dict) -> list[tuple]:
    return list(_ordenar(d).items())[:TOP]


def fetch_contratos(offline: bool = False, desde: str = DESDE, conexiones: int = CONEXIONES) -> dict:
    """Descarga los meses que faltan (salvo offline), consolida y devuelve {fichero: obj}."""
    errores = [] if offline else descargar(desde, conexiones)
    ultimas, leidos = consolidar(RAW_CONTRATOS, desde)
    if not leidos:
        raise SourceError("No hay ningún mes de contratos descargado" + (f": {errores[0]}" if errores else ""))
    salida = construir(ultimas, leidos, desde_continuo(leidos, desde))
    if errores:
        salida["contratos.json"]["errores_descarga"] = errores
    return salida


def comprobar_contratos(d: dict, inf: Informe):
    fallos = []
    for a, x in d["anios"].items():
        for k in ("por_tipo", "por_procedimiento", "por_administracion", "por_comunidad", "por_mes"):
            n = sum(v[0] for v in x[k].values())
            s = sum(v[1] for v in x[k].values())
            if n != x["adjudicaciones"] or not casi(s, x["importe"], 1.0):
                fallos.append(f"{a}: {k} suma {n} / {s:.0f} € ≠ {x['adjudicaciones']} / {x['importe']:.0f} €")
    inf.prueba("contratos", "Las adjudicaciones por tipo, procedimiento, administración, comunidad y mes suman el total", fallos, len(d["anios"]))
    fallos = []
    for a in d["anios"]:
        meses_a = [m for m in d["cobertura"]["meses"] if m.startswith(a)]
        if a >= d["cobertura"]["desde"][:4] and not meses_a:
            fallos.append(f"{a}: no se ha descargado ningún mes")
    inf.prueba("contratos", "Hay meses descargados para cada año publicado", fallos, len(d["anios"]))


def describir_parte(parte: str) -> str:
    """Descripción para el catálogo de contratos-<parte>.json."""
    if parte.startswith("adjudicatarios-"):
        anio = parte.removeprefix("adjudicatarios-")
        return f"Lo adjudicado a cada adjudicatario (NIF) en {anio}: número de adjudicaciones e importe sin IVA"
    return f"Cada adjudicación de contratos de {parte} (año-mes de adjudicación; Plataforma de Contratación del Sector Público)"
