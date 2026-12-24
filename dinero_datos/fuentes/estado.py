"""IGAE: operaciones no financieras del Estado, serie mensual (contabilidad nacional)."""
from __future__ import annotations

import logging
import re

from ..descarga import Downloader, SourceError
from ..informe import Informe
from ..utiles import cell, clean, load_wb, num, r2

log = logging.getLogger("dinero_datos")

IGAE_ESTADO_URL = (
    "https://www.igae.pap.hacienda.gob.es/sitios/igae/es-ES/Contabilidad/"
    "ContabilidadNacional/Publicaciones/Documents/Estado-M/M_ESTADO_{year}.xlsx"
)
IGAE_ESTADO_PAGE = (
    "https://www.igae.pap.hacienda.gob.es/sitios/igae/es-ES/Contabilidad/"
    "ContabilidadNacional/Publicaciones/Paginas/EstadoOperacionesNF.aspx"
)
SALDOS = {"B.9", "SALDO PRIMARIO", "B.8g"}


def parse_estado(content: bytes) -> dict:
    wb = load_wb(content)
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]

    anio, provisional, actualizado = None, False, None
    for r in rows[:6]:
        t = clean(r[0]) if r else ""
        m = re.search(r"Año\s+(\d{4})(\(P\))?", t)
        if m:
            anio, provisional = int(m.group(1)), bool(m.group(2))
        m = re.search(r"actualizaci[oó]n:\s*(\d{1,2}/\d{1,2}/\d{4})", t, re.I)
        if m:
            d, mth, y = m.group(1).split("/")
            actualizado = f"{y}-{int(mth):02d}-{int(d):02d}"

    hdr = next(i for i, r in enumerate(rows) if clean(cell(r, 1)).upper() == "CONCEPTOS")
    meses_all = [clean(v) for v in rows[hdr][2:] if v]

    partidas, bloque = [], None
    for r in rows[hdr + 1 :]:
        codigo, concepto = clean(cell(r, 0)), clean(cell(r, 1))
        if not codigo and not concepto:
            continue
        if concepto.lower().startswith("pro-memoria") or codigo.lower().startswith("pro-memoria"):
            break
        if codigo.lower().startswith("fuente"):
            break
        vals = [num(v) for v in r[2 : 2 + len(meses_all)]]
        if not concepto and codigo:  # filas de cabecera escritas en la columna A
            concepto, codigo = codigo, ""
        up = concepto.upper()
        if up.startswith("RECURSOS NO FINANCIEROS"):
            bloque, nivel = "recursos", 0
        elif up.startswith("EMPLEOS NO FINANCIEROS"):
            bloque, nivel = "empleos", 0
        elif up.startswith(("RECURSOS CORRIENTES", "RECURSOS DE CAPITAL", "EMPLEOS CORRIENTES", "EMPLEOS DE CAPITAL")):
            nivel = 1
        elif codigo in SALDOS or up.startswith("SALDO PRIMARIO"):
            bloque, nivel = "saldos", 0
            codigo = codigo or "SALDO PRIMARIO"
        else:
            nivel = 2
        if all(v is None for v in vals):
            continue
        partidas.append(
            {
                "codigo": codigo,
                "concepto": concepto[:1] + concepto[1:].lower() if concepto.isupper() else concepto,
                "bloque": bloque,
                "nivel": nivel,
                "valores": vals,
            }
        )

    # Meses con dato: los que tiene el total de recursos.
    total = next(p for p in partidas if p["bloque"] == "recursos" and p["nivel"] == 0)
    n = max((i + 1 for i, v in enumerate(total["valores"]) if v is not None), default=0)
    if n == 0:
        raise SourceError("El Excel del Estado no tiene ningún mes con datos")
    for p in partidas:
        p["valores"] = [r2(v, 1) for v in p["valores"][:n]]

    pib = None
    if len(wb.worksheets) > 1:
        for r in wb.worksheets[1].iter_rows(values_only=True):
            vals = [v for v in (r or ()) if v not in (None, "")]
            if len(vals) >= 2 and clean(vals[0]).upper() == "PIB":
                pib = num(vals[1])
    return {
        "anio": anio,
        "provisional": provisional,
        "actualizado": actualizado,
        "unidad": "millones de euros, acumulado desde enero",
        "meses": meses_all[:n],
        "pib": pib,
        "partidas": partidas,
    }


def fetch_estado(dl: Downloader, years: list[int]) -> dict:
    out = []
    for y in years:
        url = IGAE_ESTADO_URL.format(year=y)
        content = dl.xlsx(url, f"M_ESTADO_{y}.xlsx", missing_ok=True)
        if content is None:
            log.info("  Estado %s: aún no publicado", y)
            continue
        d = parse_estado(content)
        d["url"] = url
        out.append(d)
        log.info("  Estado %s: %d meses, %d partidas", d["anio"], len(d["meses"]), len(d["partidas"]))
    if not out:
        raise SourceError("No se encontró ningún año de la serie mensual del Estado")
    out.sort(key=lambda d: d["anio"], reverse=True)
    return {"fuente": IGAE_ESTADO_PAGE, "anios": out}


def comprobar_estado(d: dict, inf: Informe):
    fallos, n = [], 0
    for a in d["anios"]:
        n += 1
        meses = len(a["meses"])
        for p in a["partidas"]:
            if len(p["valores"]) != meses:
                fallos.append(f"{a['anio']} {p['codigo'] or p['concepto']}: {len(p['valores'])} valores para {meses} meses")
        if not any(p["codigo"] == "B.9" for p in a["partidas"]):
            fallos.append(f"{a['anio']}: falta el saldo B.9")
    inf.prueba("estado", "Cada partida tiene un valor por mes publicado y existe el saldo B.9", fallos, n)
    ys = sorted(a["anio"] for a in d["anios"])
    huecos = [str(y) for y in range(ys[0], ys[-1] + 1) if y not in ys]
    inf.prueba("estado", "Serie de años sin huecos", [f"falta {y}" for y in huecos], len(ys))
