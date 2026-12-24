"""Catálogo de lo publicado: catalogo.json (para máquinas) e index.html (para personas)."""
from __future__ import annotations

import hashlib
import html
import logging
from pathlib import Path

from ..config import PUBLICADO, SALIDA
from .publicado import escribir, leer
from .registro import FUENTES

log = logging.getLogger("dinero_datos")

URL_PUBLICA = "https://dinero-publico.github.io/datos/v1/"
PLANTILLA = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Datos · Dinero Público</title>
<meta name="description" content="Datos abiertos de Dinero Público: presupuestos y gasto público de España normalizados a JSON a partir de Hacienda e INE.">
<style>
:root{{--bg:#fbfaf7;--fg:#1d1d1b;--muted:#6b6a65;--line:#e4e1d8;--a:#2f6db5;color-scheme:light dark;font-family:system-ui,sans-serif}}
@media (prefers-color-scheme:dark){{:root{{--bg:#161614;--fg:#ecebe6;--muted:#a3a29b;--line:#34332f;--a:#6aa1e0}}}}
body{{margin:0;background:var(--bg);color:var(--fg);line-height:1.5}}main{{max-width:960px;margin:0 auto;padding:24px 16px}}
a{{color:var(--a)}}h1{{font-family:Georgia,serif;font-weight:400}}.muted{{color:var(--muted)}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:.92rem}}td,th{{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--muted);font-weight:500}}code{{font-size:.9em}}
</style></head><body><main>
<h1>Datos de Dinero Público</h1>
<p>Presupuestos, gasto público y subvenciones de España, descargados cada día de las fuentes oficiales (Ministerio de Hacienda, IGAE e INE), comprobados y normalizados a JSON. Son los datos que usa <a href="https://dinero-publico.github.io/">dinero-publico.github.io</a>.</p>
<p class="muted">{informe} · <a href="v1/informe.json">informe</a> · <a href="v1/catalogo.json">catálogo</a> · <a href="v1/meta.json">estado de las descargas</a> · <a href="https://github.com/dinero-publico/datos">código de la herramienta</a></p>
<div class="scroll"><table><thead><tr><th>Fichero</th><th>Contenido</th><th>Actualizado</th><th>Tamaño</th></tr></thead><tbody>{filas}</tbody></table></div>
<p class="muted">Formato estable bajo <code>/datos/v1/</code>. Los datos proceden del Ministerio de Hacienda y del INE y se reutilizan según sus condiciones. Subvenciones: origen de los datos, Intervención General de la Administración del Estado (BDNS); Dinero Público no publica los nombres de las personas físicas. Detalle de cada fuente en <a href="https://dinero-publico.github.io/fuentes.html">Fuentes y metodología</a>.</p>
</main></body></html>
"""


def _entrada(ruta: Path, descripcion: str, meta: dict) -> dict:
    return {
        "fichero": ruta.name, "url": URL_PUBLICA + ruta.name, "descripcion": descripcion,
        "bytes": ruta.stat().st_size, "sha256": hashlib.sha256(ruta.read_bytes()).hexdigest(),
        "actualizado": meta.get("descargado"),
        "ultimo_error": meta.get("error_fecha") if meta.get("error") else None,
    }


def _ficheros() -> dict[str, dict]:
    """Cada fichero publicado: el principal de cada fuente y, si las tiene, sus partes."""
    meta = (leer("meta.json") or {}).get("fuentes", {})
    ficheros = {}
    for clave, fuente in FUENTES.items():
        principal = SALIDA / fuente.fichero
        if not principal.exists():
            continue
        m = meta.get(clave, {})
        ficheros[clave] = _entrada(principal, fuente.descripcion, m)
        if fuente.describir_parte:
            for ruta in sorted(SALIDA.glob(f"{clave}-*.json"), reverse=True):
                parte = ruta.stem.removeprefix(f"{clave}-")
                ficheros[ruta.stem] = _entrada(ruta, fuente.describir_parte(parte), m)
    return ficheros


def _fila_html(x: dict) -> str:
    fichero = html.escape(x["fichero"])
    return (f'<tr><td><a href="v1/{fichero}">{fichero}</a></td><td>{html.escape(x["descripcion"])}</td>'
            f'<td>{(x["actualizado"] or "—")[:10]}</td><td>{x["bytes"] // 1024} kB</td></tr>')


def publicar() -> int:
    ficheros = _ficheros()
    catalogo = {"version": 1, "proyecto": "https://dinero-publico.github.io/", "ficheros": ficheros,
                "informe": URL_PUBLICA + "informe.json", "meta": URL_PUBLICA + "meta.json"}
    if catalogo != leer("catalogo.json"):
        escribir("catalogo.json", catalogo)
    r = (leer("informe.json") or {}).get("resumen", {})
    informe = f"{r.get('correctas', '—')} de {r.get('pruebas', '—')} comprobaciones de coherencia correctas"
    pagina = PLANTILLA.format(filas="".join(_fila_html(x) for x in ficheros.values()), informe=informe)
    (PUBLICADO / "index.html").write_text(pagina, encoding="utf-8")
    log.info("Catálogo: %d ficheros", len(ficheros))
    return 0
