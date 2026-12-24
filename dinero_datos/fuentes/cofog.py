"""IGAE: gasto ejecutado por función (COFOG) de cada administración y de cada comunidad."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from ..descarga import Downloader, SourceError, parse_html
from ..informe import Informe, casi
from ..utiles import cell, clean, load_wb, num, r2

log = logging.getLogger("dinero_datos")

COFOG_BASE = (
    "https://www.igae.pap.hacienda.gob.es/sitios/igae/es-ES/Contabilidad/"
    "ContabilidadNacional/Publicaciones/Paginas/"
)
# Páginas de la IGAE con la clasificación funcional (COFOG) de cada subsector.
COFOG_PAGES = {
    "central": "iacofogAC.aspx",
    "regional": "iacofogCA.aspx",
    "local": "iacofogCL.aspx",
    "seguridad_social": "iacofog.aspx",
}
COFOG_DIVISIONES = {
    "01": "Servicios públicos generales",
    "02": "Defensa",
    "03": "Orden público y seguridad",
    "04": "Asuntos económicos",
    "05": "Protección del medio ambiente",
    "06": "Vivienda y servicios comunitarios",
    "07": "Sanidad",
    "08": "Ocio, cultura y religión",
    "09": "Educación",
    "10": "Protección social",
}
# Nombres de las hojas COFOG por comunidad -> nombre corto usado en la web.
COFOG_NOMBRES = {
    "baleares": "Illes Balears",
    "castilla - la mancha": "Castilla-La Mancha",
    "región de murcia": "Murcia",
    "comunidad foral de navarra": "Navarra",
    "comunitat valenciana": "C. Valenciana",
}


def _cofog_tabla(rows: list[list]) -> dict:
    """Lee una tabla COFOG: la fila «GASTO TOTAL» repartida por divisiones.

    Sirve para las hojas por comunidad (solo divisiones) y para las series
    (divisiones con sus grupos: se usan las columnas «Total 01» y el grupo 01.8,
    «Transferencias de carácter general entre administraciones públicas»).
    """
    def es_total(r):
        return any(clean(cell(r, i)).upper() == "GASTO TOTAL" for i in (0, 1))

    t = next((i for i, r in enumerate(rows) if es_total(r)), None)
    if t is None:
        raise SourceError("Tabla COFOG sin fila «GASTO TOTAL»")
    fila = rows[t]
    anio, provisional = None, False
    for r in rows[:t]:
        m = re.fullmatch(r"(\d{4})\s*(\(P\))?", clean(cell(r, 0)))
        if m:
            anio, provisional = int(m.group(1)), bool(m.group(2))
    divs, total, grupo018 = {}, None, None
    for r in rows[max(0, t - 3) : t]:
        for i, v in enumerate(r):
            s = clean(v)
            m = re.match(r"(?:Total\s+)?(\d{2})\.?\s*(?:\D|$)", s)
            if s.upper() == "TOTAL":
                total = num(cell(fila, i))
            elif re.fullmatch(r"Total\s+\d{2}", s):
                divs[s[-2:]] = num(cell(fila, i))
            elif s.startswith("01.8"):
                grupo018 = num(cell(fila, i))
            elif m and not re.match(r"\d{2}\.\d", s) and s[:2] not in divs:
                divs[m.group(1)] = num(cell(fila, i))
    divs = {k: r2(v, 1) for k, v in divs.items() if k in COFOG_DIVISIONES and v is not None}
    if len(divs) < 8:
        raise SourceError(f"Tabla COFOG con columnas inesperadas: {sorted(divs)}")
    if total is None:
        total = sum(divs.values())
    out = {"anio": anio, "provisional": provisional, "total": r2(total, 1), "divisiones": divs}
    if grupo018 is not None:
        out["transferencias_aapp"] = r2(grupo018, 1)
    return out


def parse_cofog_serie(content: bytes, desde: int | None = None) -> list[dict]:
    """Serie anual de un subsector (una hoja por año)."""
    wb = load_wb(content)
    out = []
    for ws in wb.worksheets:
        if not re.fullmatch(r"\d{4}", ws.title.strip()):
            continue
        if desde is not None and int(ws.title) < desde:
            continue
        d = _cofog_tabla([list(r) for r in ws.iter_rows(max_row=12, values_only=True)])
        d["anio"] = d["anio"] or int(ws.title)
        out.append(d)
    if not out:
        raise SourceError("La serie COFOG no tiene hojas de años")
    return sorted(out, key=lambda d: d["anio"])


def parse_cofog_detalle(content: bytes) -> dict:
    """Detalle por comunidad de un año (una hoja por comunidad)."""
    wb = load_wb(content)
    filas, anio, provisional = [], None, False
    for ws in wb.worksheets:
        if not ws.title.lower().startswith("tabla"):
            continue
        rows = [list(r) for r in ws.iter_rows(max_row=12, values_only=True)]
        nombre = clean(cell(rows[0], 0))
        if nombre.upper().startswith("ADMINISTRACI"):  # tabla del conjunto de comunidades
            continue
        d = _cofog_tabla(rows)
        anio, provisional = d["anio"] or anio, d["provisional"] or provisional
        corto = COFOG_NOMBRES.get(nombre.lower(), nombre)
        filas.append({"comunidad": corto, "foral": corto in ("Navarra", "País Vasco"), "total": d["total"], "divisiones": d["divisiones"]})
    if len(filas) < 17:
        raise SourceError(f"El detalle COFOG por comunidad solo tiene {len(filas)} comunidades")
    return {"anio": anio, "provisional": provisional, "filas": filas}


def _cofog_links(dl: Downloader, page: str) -> list[tuple[str, str]]:
    p = parse_html(dl.html(COFOG_BASE + page))
    return [(urljoin(COFOG_BASE + page, h), t) for h, t in p.links if re.search(r"\.xlsx$", h, re.I)]


def fetch_cofog(dl: Downloader, desde: int) -> dict:
    series = {}
    for sub, page in COFOG_PAGES.items():
        raw = f"cofog_serie_{sub}.xlsx"
        if dl.offline_dir is not None:
            content = dl.xlsx("", raw, missing_ok=True)
            url = COFOG_BASE + page
        else:
            links = [(u, t) for u, t in _cofog_links(dl, page) if "serie" in t.lower() and "detalle" not in u.lower()]
            if not links:
                log.warning("  COFOG %s: no se encontró la serie", sub)
                continue
            url = links[0][0]
            content = dl.xlsx(url, raw)
        if content is None:
            continue
        series[sub] = parse_cofog_serie(content, desde)
        log.info("  COFOG %s: %d–%d", sub, series[sub][0]["anio"], series[sub][-1]["anio"])
    if "central" not in series or "regional" not in series:
        raise SourceError("Faltan las series COFOG de la Administración central o regional")

    detalle = []
    if dl.offline_dir is not None:
        found = [(int(m.group(1)), f.name) for f in dl.offline_dir.glob("COFOG_A_Detalle_CCAA_*.xlsx")
                 for m in [re.search(r"(\d{4})", f.name)] if m]
        found = [(y, "", n) for y, n in found]
    else:
        found = []
        for u, _ in _cofog_links(dl, COFOG_PAGES["regional"]):
            m = re.search(r"COFOG_A_Detalle_CCAA_(\d{4})\.xlsx$", u, re.I)
            if m:
                found.append((int(m.group(1)), u, f"COFOG_A_Detalle_CCAA_{m.group(1)}.xlsx"))
    for y, url, raw in sorted(set(found), reverse=True):
        if y < desde:
            continue
        d = parse_cofog_detalle(dl.xlsx(url, raw))
        d["anio"] = d["anio"] or y
        detalle.append(d)
        log.info("  COFOG por comunidad %s: %d comunidades", d["anio"], len(d["filas"]))
    return {
        "fuente": COFOG_BASE + COFOG_PAGES["regional"],
        "fuente_central": COFOG_BASE + COFOG_PAGES["central"],
        "unidad": "millones de euros, gasto ejecutado (contabilidad nacional)",
        "divisiones": COFOG_DIVISIONES,
        "subsectores": series,
        "comunidades": sorted(detalle, key=lambda d: d["anio"], reverse=True),
    }


def comprobar_cofog(d: dict, inf: Informe):
    fallos, n = [], 0
    for sub, serie in d["subsectores"].items():
        for a in serie:
            n += 1
            s = sum(a["divisiones"].values())
            if not casi(s, a["total"], max(2.0, abs(a["total"]) * 1e-4)):
                fallos.append(f"{sub} {a['anio']}: divisiones {s:.0f} ≠ total {a['total']:.0f}")
    for a in d["comunidades"]:
        for f in a["filas"]:
            n += 1
            s = sum(f["divisiones"].values())
            if not casi(s, f["total"], max(2.0, abs(f["total"]) * 1e-4)):
                fallos.append(f"{f['comunidad']} {a['anio']}: divisiones {s:.0f} ≠ total {f['total']:.0f}")
    inf.prueba("cofog", "Las diez divisiones suman el total de cada administración y comunidad", fallos, n)
