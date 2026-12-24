"""SGFAL: entregas a cuenta del sistema de financiación autonómica, por comunidad."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from ..config import YEARS_BACK
from ..descarga import Downloader, SourceError, parse_html
from ..informe import Informe, casi
from ..utiles import cell, clean, load_wb, num, r2

log = logging.getLogger("dinero_datos")

ENTREGAS_PAGE = (
    "https://www.hacienda.gob.es/es-es/cdi/paginas/sistemasfinanciaciondeuda/"
    "informacionccaas/informes%20financiacion%20comunidades%20autonomas1.aspx"
)
# Nombres tal y como aparecen en el Excel de entregas a cuenta -> nombre corto.
ENTREGAS_NOMBRES = {
    "cataluña": "Cataluña",
    "galicia": "Galicia",
    "andalucía": "Andalucía",
    "principado de asturias": "Asturias",
    "cantabria": "Cantabria",
    "la rioja": "La Rioja",
    "región de murcia": "Murcia",
    "c. valenciana": "C. Valenciana",
    "comunitat valenciana": "C. Valenciana",
    "comunidad valenciana": "C. Valenciana",
    "aragón": "Aragón",
    "castilla-la mancha": "Castilla-La Mancha",
    "canarias": "Canarias",
    "extremadura": "Extremadura",
    "illes balears": "Illes Balears",
    "comunidad de madrid": "Madrid",
    "castilla y león": "Castilla y León",
    "melilla": "Melilla",
    "ceuta": "Ceuta",
}
CONCEPTOS_ENTREGAS = ("irpf", "iva", "impuestos_especiales", "fondo_suficiencia", "fondo_garantia")

def parse_entregas(content: bytes) -> dict:
    wb = load_wb(content)
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    titulo = " ".join(clean(r[0]) for r in rows[:4] if r and r[0])
    h = next(i for i, r in enumerate(rows) if r and clean(r[0]).lower().startswith("comunidad"))
    hdr = [clean(v).lower() for v in rows[h]]

    def col(pred):
        for i, t in enumerate(hdr):
            if pred(t):
                return i
        return None

    c = {
        "irpf": col(lambda t: "irpf" in t),
        "iva": col(lambda t: "valor añadido" in t),
        "impuestos_especiales": col(lambda t: t.startswith("total ii.ee")),
        "fondo_suficiencia": col(lambda t: "suficiencia" in t),
        "fondo_garantia": col(lambda t: "garantía" in t or "garantia" in t),
        "total": col(lambda t: t.startswith("total entregas a cuenta") and "impuestos" not in t),
    }
    if c["total"] is None:
        c["total"] = len(hdr) - 1 - hdr[::-1].index(next(t for t in hdr[::-1] if t))
    filas = []
    for r in rows[h + 1 :]:
        nombre = clean(cell(r, 0))
        if not nombre:
            continue
        low = nombre.lower()
        if low.startswith("total general") or low.startswith("fuente"):
            break
        if low.startswith("total"):
            continue
        corto = ENTREGAS_NOMBRES.get(low.strip(), nombre.strip())
        fila = {"comunidad": corto}
        for k, i in c.items():
            fila[k] = r2(num(cell(r, i)) if i is not None else None, 2)
        filas.append(fila)
    if not filas:
        raise SourceError("El Excel de entregas a cuenta no tiene filas de comunidades")
    m = re.search(r"Real Decreto[- ]Ley[^)]*|Ley[^)]*", titulo)
    return {"norma": m.group(0).strip() if m else None, "filas": filas}


def fetch_entregas(dl: Downloader, max_years: int = YEARS_BACK) -> dict:
    anios = []
    if dl.offline_dir is not None:
        found = []
        for f in dl.offline_dir.glob("entregas-a-cuenta-*.xlsx"):
            m = re.search(r"(\d{4})", f.name)
            if m:
                found.append((int(m.group(1)), f.name, ENTREGAS_PAGE))
    else:
        page = parse_html(dl.html(ENTREGAS_PAGE))
        found, seen = [], set()
        for href, _ in page.links:
            # Los nombres cambian según el año: entregas-a-cuenta-2026.xlsx,
            # entrega_a_cuenta_2021.xlsx, financiacion_entregas_a_cuenta_2019.xlsx…
            m = re.search(r"entregas?[-_]a[-_]cuenta[-_](\d{4})[^/]*\.xlsx$", href, re.I)
            if m and int(m.group(1)) not in seen:
                seen.add(int(m.group(1)))
                found.append((int(m.group(1)), f"entregas-a-cuenta-{m.group(1)}.xlsx", urljoin(ENTREGAS_PAGE, href)))
    found.sort(reverse=True)
    for year, raw_name, url in found[:max_years]:
        content = dl.xlsx(url, raw_name)
        d = parse_entregas(content)
        d.update({"anio": year, "url": url})
        anios.append(d)
        log.info("  Entregas %s: %d filas", year, len(d["filas"]))
    if not anios:
        raise SourceError("No se encontró ningún Excel de entregas a cuenta")
    return {"fuente": ENTREGAS_PAGE, "anios": anios}


def comprobar_entregas(d: dict, inf: Informe):
    fallos, n = [], 0
    for a in d["anios"]:
        for f in a["filas"]:
            n += 1
            partes = [f.get(k) for k in CONCEPTOS_ENTREGAS]
            if f.get("total") is not None and all(v is not None for v in partes) and not casi(sum(partes), f["total"], 0.05):
                fallos.append(f"{a['anio']} {f['comunidad']}: conceptos {sum(partes):.2f} ≠ total {f['total']:.2f}")
    inf.prueba("entregas", "Los conceptos de cada comunidad suman su total", fallos, n)
    fallos = [f"{a['anio']}: {len(a['filas'])} territorios" for a in d["anios"] if len(a["filas"]) != 17]
    inf.prueba("entregas", "Cada año tiene las 15 comunidades de régimen común más Ceuta y Melilla", fallos, len(d["anios"]))
