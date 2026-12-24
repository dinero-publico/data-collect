"""SGCIEF: presupuestos iniciales de las comunidades por política, capítulo y clasificación económica."""
from __future__ import annotations

import logging
import re

from ..descarga import Downloader, SourceError, parse_html
from ..informe import Informe, casi
from ..territorios import CCAA, FORALES
from ..utiles import cell, clean, load_wb, num, r2

log = logging.getLogger("dinero_datos")

CCAA_BASE = "https://serviciostelematicosext.hacienda.gob.es/SGCIEF/PublicacionPresupuestos/aspx/"
AREAS_FUNCIONALES = {
    "1": "Servicios públicos básicos",
    "2": "Protección y promoción social",
    "3": "Bienes públicos preferentes",
    "4": "Actuaciones económicas",
    "9": "Actuaciones de carácter general",
}
# Un presupuesto autonómico se considera prorrogado si repite el total exacto o al menos
# este número de políticas al céntimo respecto al año anterior. Con presupuesto nuevo casi
# nunca coinciden más de 2 o 3 (comprobado con 2016-2026).
MIN_POLITICAS_IGUALES = 5

def parse_funcional(content: bytes) -> dict:
    """Presupuesto por política de gasto.

    Acepta la «Clasificación funcional» (una columna de importe) y la
    «Clasificación funcional por capítulos» (una columna por capítulo y un total);
    en este segundo caso cada política lleva su reparto por capítulos.
    """
    wb = load_wb(content)
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    anio = None
    for r in rows[:12]:
        m = re.search(r"Ejercicio\s+(\d{4})", clean(r[0]) if r else "")
        if m:
            anio = int(m.group(1))
    # El título del documento también empieza por «Áreas y políticas…»: la cabecera
    # de la tabla es la última fila así antes de los datos.
    cands = [i for i, r in enumerate(rows[:25]) if r and clean(r[0]).lower().startswith("áreas y pol")]
    if not cands:
        raise SourceError("Formato inesperado en el Excel de presupuestos autonómicos")
    h = cands[-1]
    etiquetas = [(i, clean(v)) for i, v in enumerate(rows[h]) if i > 0 and clean(v) and clean(v) != "None"]
    col_total = next((i for i, t in etiquetas if t.lower() == "total"), 1)
    caps = [(i, t) for i, t in etiquetas if i != col_total] if len(etiquetas) > 1 else []
    politicas, total = [], None
    for r in rows[h + 1 :]:
        a = clean(cell(r, 0))
        if not a:
            continue
        v = num(cell(r, col_total))
        if a.lower().startswith("total"):
            total = v
            break
        m = re.fullmatch(r"(\d{1,2})\.\s*(.+)", a)
        if not m or len(m.group(1)) != 2 or v is None:
            continue
        p = {
            "codigo": m.group(1),
            "politica": m.group(2).strip(),
            "area": AREAS_FUNCIONALES.get(m.group(1)[0], "Otras"),
            # El Excel da miles de euros; lo pasamos a millones.
            "importe": r2(v / 1000, 2),
        }
        if caps:
            p["capitulos"] = [r2((num(cell(r, i)) or 0) / 1000, 2) for i, _ in caps]
        politicas.append(p)
    out = {"anio": anio, "total": r2(total / 1000, 2) if total is not None else None, "politicas": politicas}
    if caps:
        out["capitulos"] = [t for _, t in caps]
    return out


def parse_gastos(content: bytes) -> dict:
    """Desglose económico de los gastos: capítulo, artículo, concepto y subconcepto."""
    wb = load_wb(content)
    rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    partidas, total = [], None
    for r in rows:
        a = str(cell(r, 0) or "")
        v = num(cell(r, 1))
        if clean(a).lower().startswith("total gastos"):
            total = v
            break
        m = re.fullmatch(r"\s*(\d{1,4}|\dt)\.\s*(.+?)\s*", a)
        if not m or v is None or v == 0:
            continue
        partidas.append({"codigo": m.group(1), "nombre": m.group(2), "importe": r2(v / 1000, 2)})
    if not partidas or total is None:
        raise SourceError("Formato inesperado en el desglose de gastos autonómico")
    caps = sum(p["importe"] for p in partidas if len(p["codigo"]) == 1)
    if abs(caps - total / 1000) > 1:
        raise SourceError(f"El desglose de gastos no cuadra: capítulos {caps:.0f} frente a total {total / 1000:.0f}")
    return {"total": r2(total / 1000, 2), "partidas": partidas}


class CcaaSession:
    """La aplicación de Hacienda exige abrir sesión antes de descargar."""

    # Tipo de descarga -> prefijo del fichero guardado en raw/.
    TIPOS = {"FuncionalCapDC": "funcional", "GastosDC": "gastos"}

    def __init__(self, dl: Downloader):
        self.dl = dl
        self.ready = False
        self.clave = None

    def start(self, year: int, tipo: str) -> None:
        s = self.dl
        s.request("GET", CCAA_BASE + "inicio.aspx")
        page = parse_html(s.html(CCAA_BASE + "SelDescargaDC.aspx"))
        data = dict(page.hidden)
        data.update(
            {
                "ctl00$MainContent$ano": str(year),
                "ctl00$MainContent$autonomia": "00",
                "ctl00$MainContent$tipoDescarga": f"../aspx/Descarga{tipo}.aspx?cdcdad=",
                "ctl00$MainContent$botonAceptar.x": "5",
                "ctl00$MainContent$botonAceptar.y": "5",
            }
        )
        s.request("POST", CCAA_BASE + "SelDescargaDC.aspx", data=data)
        self.ready, self.clave = True, (year, tipo)

    def get(self, code: str, year: int, tipo: str = "FuncionalCapDC") -> bytes | None:
        raw = f"{self.TIPOS[tipo]}_{code}_{year}.xlsx"
        if self.dl.offline_dir is not None:
            return self.dl.xlsx("", raw, missing_ok=True)
        url = f"{CCAA_BASE}Descarga{tipo}.aspx?cdcdad={code}&ano={year}"
        for intento in range(2):
            if not self.ready or self.clave != (year, tipo):
                self.start(year, tipo)
            try:
                return self.dl.xlsx(url, raw)
            except SourceError:
                if intento == 0:  # la sesión puede haber caducado
                    self.ready = False
                    continue
                raise
        return None


def fetch_ccaa(dl: Downloader, years: list[int], previo: dict | None = None, reuse_before: int | None = None) -> dict:
    """Presupuestos por política de cada comunidad.

    Los presupuestos iniciales de años cerrados no cambian: los años anteriores a
    `reuse_before` se toman de `previo` (el JSON ya guardado) si están completos,
    para no repetir cientos de descargas cada día.
    """
    sess = CcaaSession(dl)
    previo = previo or {}
    guardados = {a["anio"]: a for a in previo.get("anios", [])}
    capitulos = previo.get("capitulos")
    economica = dict(previo.get("economica", {}))

    def completo(a):
        cs = a.get("comunidades", [])
        return len(cs) >= len(CCAA) and all("gastos" in c and "capitulos" in c["politicas"][0] for c in cs)

    out = []
    for y in years:
        if reuse_before is not None and y < reuse_before and completo(guardados.get(y, {})):
            out.append(guardados[y])
            log.info("  CCAA %s: reutilizado", y)
            continue
        comunidades = []
        for code, nombre in CCAA.items():
            try:
                content = sess.get(code, y)
            except SourceError as e:
                log.warning("  %s %s: %s", nombre, y, e)
                continue
            if content is None:
                continue
            d = parse_funcional(content)
            if not d["politicas"] or d["total"] is None:
                continue
            capitulos = d.get("capitulos") or capitulos
            comunidades.append(
                {"codigo": code, "comunidad": nombre, "foral": code in FORALES, "total": d["total"], "politicas": d["politicas"]}
            )
        # Desglose económico (segunda pasada: la aplicación pide abrir sesión por tipo de descarga).
        for c in comunidades:
            try:
                content = sess.get(c["codigo"], y, "GastosDC")
                g = parse_gastos(content) if content else None
            except SourceError as e:
                log.warning("  %s %s (desglose): %s", c["comunidad"], y, e)
                g = None
            if g:
                for p in g["partidas"]:
                    economica.setdefault(p["codigo"], p["nombre"])
                c["gastos"] = {p["codigo"]: p["importe"] for p in g["partidas"]}
        if comunidades:
            out.append({"anio": y, "comunidades": comunidades})
            log.info("  CCAA %s: %d comunidades, %d con desglose", y, len(comunidades), sum("gastos" in c for c in comunidades))
    if not out:
        raise SourceError("No se pudo descargar ningún presupuesto autonómico")
    out.sort(key=lambda a: a["anio"], reverse=True)
    return {
        "fuente": CCAA_BASE + "inicio.aspx",
        "unidad": "millones de euros",
        "capitulos": capitulos,
        "economica": dict(sorted(economica.items(), key=lambda kv: (kv[0].replace("t", "~"),))),
        "anios": out,
    }


def prorrogados_ccaa(ccaa: dict) -> dict:
    """{comunidad: {año: {"base", "iguales", "politicas", "mismo_total"}}} de los presupuestos prorrogados."""
    por_anio = {a["anio"]: {c["comunidad"]: c for c in a["comunidades"]} for a in ccaa["anios"]}
    out: dict[str, dict[str, dict]] = {}
    for y in sorted(por_anio):
        for com, c in por_anio[y].items():
            p = por_anio.get(y - 1, {}).get(com)
            if not p:
                continue
            prev = {q["codigo"]: q["importe"] for q in p["politicas"]}
            pols = [q for q in c["politicas"] if q["importe"]]
            iguales = sum(1 for q in pols if q["codigo"] in prev and abs(prev[q["codigo"]] - q["importe"]) < 0.01)
            mismo_total = abs(c["total"] - p["total"]) < 1e-4 * abs(p["total"])
            if iguales >= MIN_POLITICAS_IGUALES or mismo_total:
                ant = out.get(com, {}).get(str(y - 1))
                out.setdefault(com, {})[str(y)] = {
                    "base": ant["base"] if ant else y - 1,  # último año con presupuesto propio
                    "iguales": iguales,
                    "politicas": len(pols),
                    "mismo_total": mismo_total,
                }
    return out


def comprobar_ccaa(d: dict, inf: Informe):
    f_pol, f_cap, f_eco, n_pol, n_cap, n_eco = [], [], [], 0, 0, 0
    for a in d["anios"]:
        for c in a["comunidades"]:
            n_pol += 1
            s = sum(p["importe"] for p in c["politicas"])
            if not casi(s, c["total"], 0.05):
                f_pol.append(f"{a['anio']} {c['comunidad']}: políticas {s:.2f} ≠ total {c['total']:.2f}")
            for p in c["politicas"]:
                if p.get("capitulos"):
                    n_cap += 1
                    sc = sum(v or 0 for v in p["capitulos"])
                    if not casi(sc, p["importe"], 0.05):
                        f_cap.append(f"{a['anio']} {c['comunidad']} {p['codigo']}: capítulos {sc:.2f} ≠ {p['importe']:.2f}")
            g = c.get("gastos")
            if g:
                n_eco += 1
                caps = sum(v for k, v in g.items() if len(k) == 1 and k.isdigit())
                if not casi(caps, c["total"], 0.05):
                    f_eco.append(f"{a['anio']} {c['comunidad']}: capítulos económicos {caps:.2f} ≠ total {c['total']:.2f}")
    inf.prueba("ccaa", "Las políticas de cada comunidad suman su presupuesto", f_pol, n_pol)
    inf.prueba("ccaa", "Los capítulos de cada política suman su importe", f_cap, n_cap)
    inf.prueba("ccaa", "La clasificación económica suma el presupuesto", f_eco, n_eco)
    fallos = [f"{a['anio']}: {len(a['comunidades'])} comunidades" for a in d["anios"] if len(a["comunidades"]) < 17]
    inf.prueba("ccaa", "Cada año tiene las 17 comunidades", fallos, len(d["anios"]))
