"""BDNS (IGAE): grandes beneficiarios de subvenciones y subvenciones a partidos políticos."""
from __future__ import annotations

import logging

from ..descarga import Downloader, SourceError
from ..nif import NIF_TIPOS, PERSONA_FISICA, separar_beneficiario
from ..utiles import clean, r2

log = logging.getLogger("dinero_datos")

BDNS_API = "https://www.infosubvenciones.es/bdnstrans/api/"
BDNS_WEB = "https://www.infosubvenciones.es/bdnstrans/GE/es/"
BDNS_ORIGEN = "Intervención General de la Administración del Estado"
BDNS_UMBRAL = 100_000  # «grandes beneficiarios»: ayuda equivalente total en el año ≥ 100.000 €
BDNS_PAGINA = 10_000
BDNS_TOP_MOTIVOS = 1000  # beneficiarios por año de los que se consultan sus concesiones (el motivo)
BDNS_MAX_PETICIONES = 2500  # consultas de motivos por ejecución, para no abusar de la API
# De cada beneficiario se pide el detalle (finalidad, procedimiento, fondos) de las convocatorias que
# suman este porcentaje de lo que recibió; las demás (muchas, de importe pequeño) quedan con su título.
BDNS_COBERTURA_DETALLE = 0.98


def _bdns(dl: Downloader, ruta: str, **params) -> dict | list:
    return dl.json(BDNS_API + ruta, params={"vpd": "GE", **params})


def _bdns_todo(dl: Downloader, ruta: str, clave_id: str, **params) -> tuple[list[dict], int]:
    """Todas las páginas de una búsqueda; devuelve (filas sin duplicados, total que declara la API)."""
    filas, vistos, total, pagina = [], set(), 0, 0
    while True:
        d = _bdns(dl, ruta, page=pagina, pageSize=BDNS_PAGINA, **params)
        total = d.get("totalElements", 0)
        for x in d.get("content", []):
            if x.get(clave_id) not in vistos:
                vistos.add(x.get(clave_id))
                filas.append(x)
        if d.get("last", True) or not d.get("content"):
            return filas, total
        pagina += 1


def parse_grandes_beneficiarios(filas: list[dict]) -> list[list]:
    """Filas de la API → [[nif, nombre, euros], ...] ordenadas de mayor a menor importe."""
    out = []
    for x in filas:
        nif, nombre = separar_beneficiario(x.get("beneficiario", ""))
        out.append([nif, nombre, r2(float(x.get("ayudaETotal") or 0))])
    out.sort(key=lambda b: (-b[2], b[1]))
    return out


def parse_partidos(filas: list[dict]) -> dict:
    """Concesiones a partidos y grupos políticos de un año, agregadas por NIF y por administración."""
    por_nif: dict[str, dict] = {}
    niveles: dict[str, float] = {}
    organos: dict[tuple, float] = {}
    for x in filas:
        imp = float(x.get("importe") or 0)
        nif, nombre = separar_beneficiario(x.get("beneficiario", ""))
        b = por_nif.setdefault(nif or nombre, {"nif": nif, "nombres": {}, "importe": 0.0, "n": 0})
        b["importe"] += imp
        b["n"] += 1
        b["nombres"][nombre] = b["nombres"].get(nombre, 0) + imp
        nivel = clean(x.get("nivel1") or "") or "SIN DATO"
        niveles[nivel] = niveles.get(nivel, 0) + imp
        org = (nivel, clean(x.get("nivel2") or ""), clean(x.get("nivel3") or ""))
        organos[org] = organos.get(org, 0) + imp
    benef = [[b["nif"], max(b["nombres"], key=b["nombres"].get), r2(b["importe"]), b["n"]] for b in por_nif.values()]
    benef.sort(key=lambda b: (-b[2], b[1]))
    return {
        "concesiones": len(filas),
        "total": r2(sum(niveles.values())),
        "por_nivel": {k: r2(v) for k, v in sorted(niveles.items(), key=lambda kv: -kv[1])},
        "organos": [[*k, r2(v)] for k, v in sorted(organos.items(), key=lambda kv: -kv[1])[:25]],
        "beneficiarios": benef,
    }


def agrupar_concesiones(filas: list[dict]) -> tuple[list[list], dict[str, dict]]:
    """Concesiones de un beneficiario → [[convocatoria, instrumento, euros, n], ...] y {convocatoria: {titulo, organo}}.

    Se usa la ayuda equivalente, la misma medida que el total de grandes beneficiarios.
    """
    grupos: dict[tuple, list] = {}
    titulos = {}
    for x in filas:
        num = str(x.get("numeroConvocatoria") or "")
        instr = clean(x.get("instrumento") or "") or "SIN INFORMACIÓN"
        g = grupos.setdefault((num, instr), [num, instr, 0.0, 0])
        g[2] += float(x.get("ayudaEquivalente") or 0)
        g[3] += 1
        if num and num not in titulos:
            titulos[num] = {"titulo": clean(x.get("convocatoria") or ""),
                            "organo": [clean(x.get(k) or "") for k in ("nivel1", "nivel2", "nivel3")]}
    out = [[g[0], g[1], r2(g[2]), g[3]] for g in grupos.values()]
    out.sort(key=lambda g: -g[2])
    return out, titulos


def parse_convocatoria(d: dict | None, base: dict | None = None) -> dict:
    """Detalle de una convocatoria de la API → lo que se publica de ella.

    Sin detalle (d=None) queda el título y el órgano que traen las propias concesiones.
    """
    base = base or {}
    if not d:
        return {"titulo": base.get("titulo", ""), "finalidad": None, "organo": base.get("organo") or ["", "", ""],
                "tipo": None, "mrr": None, "detalle": False}
    org = d.get("organo") or {}
    return {
        "titulo": clean(d.get("descripcion") or "") or base.get("titulo", ""),
        "finalidad": clean(d.get("descripcionFinalidad") or "") or None,
        "organo": [clean(org.get(k) or "") for k in ("nivel1", "nivel2", "nivel3")],
        "tipo": clean(d.get("tipoConvocatoria") or "") or None,
        "mrr": bool(d.get("mrr")),
        "detalle": True,
    }


def _completar_convocatorias(dl: Downloader, grupos: list[list], titulos: dict, convocatorias: dict, limite: int) -> int:
    """Añade a `convocatorias` las de un beneficiario que falten, con detalle las más importantes.

    `limite` es el máximo de consultas. Devuelve las que ha hecho.
    """
    consultas = 0
    suma, acumulado = sum(g[2] for g in grupos), 0.0
    for num, _, eur, _ in grupos:  # de mayor a menor importe
        if not num:
            continue
        importante = acumulado < BDNS_COBERTURA_DETALLE * suma
        acumulado += eur
        sin_detalle = parse_convocatoria(None, titulos.get(num))
        # «detalle»: True, ya consultada; False, sin consultar; None, la BDNS no la devolvió.
        pendiente = convocatorias.get(num, {}).get("detalle", False) is False
        if not pendiente or not importante or consultas >= limite:
            convocatorias.setdefault(num, sin_detalle)
            continue
        r = dl.request("GET", BDNS_API + "convocatorias", params={"vpd": "GE", "numConv": num})
        consultas += 1
        d = r.json() if r.status_code == 200 and r.content else None
        convocatorias[num] = parse_convocatoria(d, titulos.get(num)) if d else {**sin_detalle, "detalle": None}
    return consultas


def fetch_motivos(dl: Downloader, grandes: dict, previo: dict | None, convocatorias: dict,
                  max_peticiones: int = BDNS_MAX_PETICIONES) -> dict:
    """Concesiones de los mayores beneficiarios de cada año, agrupadas por convocatoria.

    Solo se vuelve a consultar un beneficiario si su total ha cambiado desde la última vez.
    `convocatorias` (número → detalle) se completa aquí con las que falten.
    """
    previo = previo or {}
    peticiones = 0
    motivos = {}
    for anio in sorted(grandes, reverse=True):  # primero los años recientes
        antes = previo.get(anio, {})
        actual = {}
        con_nif = [b for b in grandes[anio]["lista"] if b[0]]
        for nif, _, total in con_nif[:BDNS_TOP_MOTIVOS]:
            guardado = antes.get(nif)
            if guardado and abs(guardado["total"] - total) < 0.5:
                actual[nif] = guardado
                continue
            if peticiones >= max_peticiones:
                if guardado:
                    actual[nif] = guardado  # desactualizado: se rehará en otra ejecución
                continue
            filas, _ = _bdns_todo(dl, "concesiones/busqueda", "id", nifCif=nif,
                                  fechaDesde=f"01/01/{anio}", fechaHasta=f"31/12/{anio}")
            peticiones += 1 + len(filas) // BDNS_PAGINA
            grupos, titulos = agrupar_concesiones(filas)
            actual[nif] = {"total": total, "c": grupos}
            # Margen para no dejar a medias al último beneficiario.
            peticiones += _completar_convocatorias(dl, grupos, titulos, convocatorias, max_peticiones * 2 - peticiones)
        motivos[anio] = actual
        log.info("  Motivos %s: %d beneficiarios (%d consultas acumuladas)", anio, len(actual), peticiones)
    for anio, v in previo.items():
        motivos.setdefault(anio, v)
    return motivos


def fetch_subvenciones(dl: Downloader, previo: dict | None = None, anio_actual: int | None = None,
                       max_peticiones: int = BDNS_MAX_PETICIONES) -> dict:
    """Grandes beneficiarios (lista completa por año) y subvenciones a partidos políticos.

    La BDNS retira las concesiones a los cuatro años; los años que ya no ofrece se
    conservan de la descarga anterior (`previo`, en el formato de unir_subvenciones).
    """
    if dl.offline_dir is not None:
        raise SourceError("La BDNS se consulta en su API; no hay modo offline")
    anios = sorted(int(a["id"]) for a in _bdns(dl, "grandesbeneficiarios/anios"))
    if not anios:
        raise SourceError("La BDNS no devolvió años de grandes beneficiarios")
    grandes, partidos = {}, {}
    for a in anios:
        filas, total = _bdns_todo(dl, "grandesbeneficiarios/busqueda", "idPersona", anios=a)
        if total and len(filas) < total:
            raise SourceError(f"Grandes beneficiarios {a}: {len(filas)} de {total} filas")
        grandes[str(a)] = {"total_fuente": total, "lista": parse_grandes_beneficiarios(filas)}
        filas, total = _bdns_todo(dl, "partidospoliticos/busqueda", "id", fechaDesde=f"01/01/{a}", fechaHasta=f"31/12/{a}")
        if total and len(filas) < total:
            raise SourceError(f"Partidos {a}: {len(filas)} de {total} concesiones")
        partidos[str(a)] = parse_partidos(filas)
        log.info("  BDNS %d: %d grandes beneficiarios, %d concesiones a partidos", a, len(grandes[str(a)]["lista"]), len(filas))
    if previo:
        for a, v in previo.get("grandes", {}).items():
            grandes.setdefault(a, v)
        for a, v in previo.get("partidos", {}).items():
            partidos.setdefault(a, v)
    actual = anio_actual or max(anios)
    convocatorias = dict((previo or {}).get("convocatorias", {}))
    motivos = fetch_motivos(dl, {a: grandes[a] for a in map(str, anios)}, (previo or {}).get("motivos"),
                            convocatorias, max_peticiones)
    usadas = {g[0] for m in motivos.values() for b in m.values() for g in b["c"]}
    return {
        "fuente": BDNS_WEB + "grandesbeneficiarios",
        "fuente_partidos": BDNS_WEB + "partidospoliticos",
        "api": BDNS_API,
        "origen": BDNS_ORIGEN,
        "aviso_legal": BDNS_WEB + "avisolegal",
        "disociacion": "Dinero Público no publica el nombre ni el NIF de las personas físicas: figuran como «"
                       + PERSONA_FISICA + "» y solo cuentan en los totales.",
        "umbral": BDNS_UMBRAL,
        "unidad": "euros; en grandes beneficiarios, ayuda equivalente total del año",
        "en_curso": [a for a in sorted(grandes) if int(a) >= actual],
        "tipos": NIF_TIPOS,
        "grandes": dict(sorted(grandes.items(), reverse=True)),
        "partidos": dict(sorted(partidos.items(), reverse=True)),
        "motivos": dict(sorted(motivos.items(), reverse=True)),
        "convocatorias": {k: convocatorias[k] for k in sorted(usadas) if k in convocatorias},
    }
