"""SEPG: Presupuestos Generales del Estado consolidados, por política y programa de gasto."""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from ..descarga import Downloader, SourceError, parse_html
from ..informe import Informe, casi
from ..utiles import cell, clean, load_wb, num, r2, sheet_title

log = logging.getLogger("dinero_datos")

SEPG_PAGE = (
    "https://www.sepg.pap.hacienda.gob.es/sitios/sepg/es-ES/Presupuestos/"
    "DocumentacionEstadisticas/Estadisticas/Paginas/Estadisticas.aspx"
)


def _header_cols(row) -> list[tuple[int, str]]:
    return [(i, clean(v)) for i, v in enumerate(row) if re.fullmatch(r"\d{4}(-P)?", clean(v))]


def _leer_politicas(ws) -> tuple[list[str], list[dict]]:
    """Hoja 1.6: filas de programa seguidas del subtotal de su política («11 JUSTICIA»)."""
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    h = next(i for i, r in enumerate(rows) if r and clean(r[0]).lower().startswith("programas"))
    cols = _header_cols(rows[h])
    politicas, programas = [], []
    for r in rows[h + 1 :]:
        a, b = clean(cell(r, 0)), clean(cell(r, 1))
        vals = {lab: r2(num(cell(r, i)), 2) for i, lab in cols}
        if a and b:
            programas.append({"codigo": a, "programa": b, "valores": vals})
            continue
        m = re.fullmatch(r"(\d{2})\s+(.+)", b) if not a else None
        if m:
            nombre = m.group(2).strip()
            politicas.append(
                {
                    "codigo": m.group(1),
                    "politica": nombre[:1] + nombre[1:].lower(),
                    "valores": vals,
                    "programas": [p for p in programas if any(p["valores"].values())],
                }
            )
            programas = []
    return [lab for _, lab in cols], politicas


def _leer_nombres_y_total(ws) -> tuple[list[str], dict | None]:
    """Hoja 1.4: nombres de las políticas, con sus mayúsculas correctas, y el total de cada columna."""
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    h = next(i for i, r in enumerate(rows) if r and clean(r[0]).lower().startswith("pol"))
    cols = _header_cols(rows[h])
    nombres = []
    for r in rows[h + 1 :]:
        a = clean(cell(r, 0))
        if not a or a.lower().startswith("fuente"):
            break
        if a.upper().startswith(("CAPÍTULOS", "CAPITULOS")):
            return nombres, {lab: r2(num(cell(r, i)), 2) for i, lab in cols}
        nombres.append(a)
    return nombres, None


def _solo_letras(t: str) -> str:
    """Minúsculas, sin tildes, espacios ni signos, para comparar nombres."""
    return re.sub(r"[^a-z]", "", t.lower().translate(str.maketrans("áéíóúü", "aeiouu")))


def parse_pge(content: bytes) -> dict:
    wb = load_wb(content)
    columnas, politicas = _leer_politicas(next(s for s in wb.worksheets if sheet_title(s).startswith("1.6")))
    if not politicas:
        raise SourceError("No se encontraron políticas de gasto en el Excel de la SEPG")
    total = None
    ws14 = next((s for s in wb.worksheets if sheet_title(s).startswith("1.4")), None)
    if ws14 is not None:
        nombres, total = _leer_nombres_y_total(ws14)
        # Se emparejan por el comienzo del nombre (la 1.4 puede desdoblar alguna política).
        for p in politicas:
            comienzo = _solo_letras(p["politica"])[:14]
            iguales = [n for n in nombres if _solo_letras(n).startswith(comienzo)]
            if len(iguales) == 1:
                p["politica"] = iguales[0]
    return {"columnas": columnas, "total": total, "politicas": politicas}


def fetch_pge(dl: Downloader) -> dict:
    if dl.offline_dir is not None:
        files = sorted(dl.offline_dir.glob("pge_consolidados_*.xlsx"), reverse=True)
        if not files:
            raise SourceError("No hay pge_consolidados_*.xlsx en modo offline")
        etiqueta = files[0].stem.replace("pge_consolidados_", "")
        url, content = SEPG_PAGE, files[0].read_bytes()
    else:
        page = parse_html(dl.html(SEPG_PAGE))
        cands = []
        for href, _ in page.links:
            if re.search(r"01%20Presupuestos%20Generales%20del%20Estado%20Consolidados\.xlsx$", href, re.I) or \
               re.search(r"01 Presupuestos Generales del Estado Consolidados\.xlsx$", href, re.I):
                m = re.search(r"/Documents/(\d{4}(?:-P)?)/", href)
                if m:
                    cands.append((m.group(1), urljoin(SEPG_PAGE, href)))
        if not cands:
            raise SourceError("No se encontró el Excel de PGE consolidados en la página de la SEPG")
        # El más reciente: mayor año; a igualdad, la versión sin prorrogar no existe a la vez.
        cands.sort(key=lambda c: (int(c[0][:4]), c[0].endswith("-P") is False), reverse=True)
        etiqueta, url = cands[0]
        content = dl.xlsx(url, f"pge_consolidados_{etiqueta}.xlsx")
    d = parse_pge(content)
    d.update({"etiqueta": etiqueta, "prorrogado": etiqueta.endswith("-P"), "url": url, "fuente": SEPG_PAGE})
    log.info("  PGE %s: %d políticas", etiqueta, len(d["politicas"]))
    return d


def ejercicios_pge(pge: dict) -> list[dict]:
    """Año en que rige cada columna de la serie de la SEPG.

    «2025-P» es el presupuesto de 2025 prorrogado para 2026 (la SEPG lo publicó en
    enero de 2026): rige al año siguiente y procede del último presupuesto aprobado.
    """
    out, base = [], None
    for col in pge["columnas"]:
        m = re.fullmatch(r"(\d{4})(-P)?", col)
        if not m:
            continue
        y, prorr = int(m.group(1)), bool(m.group(2))
        if not prorr:
            base = y
        out.append({"columna": col, "anio": y + 1 if prorr else y, "prorrogado": prorr, "base": base if prorr else None})
    return out


def comprobar_pge(d: dict, inf: Informe):
    # En la serie reclasificada de la SEPG, algunas políticas tienen importe sin programas en años
    # antiguos (p. ej. la 28 en 2017-2020) y el total no las incluye: ese importe ya está contado en
    # otra política. Si la diferencia con el total es exactamente eso, es un aviso, no un fallo.
    sin_programas = lambda col: [p for p in d["politicas"] if p["valores"].get(col)
                                 and p.get("programas") and not any(g["valores"].get(col) for g in p["programas"])]
    fallos, avisos = [], []
    for col in d["columnas"]:
        suma = sum(p["valores"].get(col) or 0 for p in d["politicas"])
        tot = (d.get("total") or {}).get(col)
        if tot is None or casi(suma, tot, max(1.0, abs(tot) * 1e-4)):
            continue
        sp = sin_programas(col)
        if sp and casi(suma - sum(p["valores"][col] for p in sp), tot, max(1.0, abs(tot) * 1e-4)):
            avisos.append(f"{col}: el total no incluye {', '.join(p['codigo'] for p in sp)} ({sum(p['valores'][col] for p in sp):.2f} M€, sin programas en ese año)")
        else:
            fallos.append(f"{col}: políticas {suma:.2f} ≠ total {tot:.2f}")
    inf.prueba("pge", "La suma de las políticas coincide con el total de cada ejercicio", fallos, len(d["columnas"]), avisos)
    fallos, avisos = [], []
    for p in d["politicas"]:
        for col in d["columnas"]:
            v = p["valores"].get(col)
            s = sum(g["valores"].get(col) or 0 for g in p.get("programas", []))
            if not v or not p.get("programas") or casi(s, v, max(1.0, abs(v) * 1e-3)):
                continue
            (avisos if s == 0 else fallos).append(f"{p['codigo']} {col}: programas {s:.2f} ≠ política {v:.2f}")
    inf.prueba("pge", "La suma de los programas coincide con su política", fallos, len(d["politicas"]) * len(d["columnas"]), avisos)
    años = [e["anio"] for e in ejercicios_pge(d)]
    inf.prueba("pge", "Cada ejercicio corresponde a un año distinto", [f"año repetido: {y}" for y in set(años) if años.count(y) > 1], len(años))
