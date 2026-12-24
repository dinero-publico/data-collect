"""Pasos de la publicación: descargar (o transformar sin red) y analizar."""
from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

from ..config import SALIDA
from ..descarga import Downloader
from ..fuentes.subvenciones import BDNS_MAX_PETICIONES
from ..informe import Informe
from .publicado import ahora, digest, escribir, leer
from .registro import FUENTES, Contexto, Publicada

log = logging.getLogger("dinero_datos")


def descargar(only: list[str] | None = None, offline: Path | None = None, year: int | None = None,
              delay: float = 1.0, max_peticiones: int = BDNS_MAX_PETICIONES) -> int:
    """Obtiene cada fuente y escribe sus JSON si han cambiado. Con `offline`, lee los originales de esa carpeta.

    Devuelve 1 si alguna fuente falla y no queda ningún JSON suyo anterior.
    """
    ctx = Contexto(Downloader(offline, delay=0 if offline else delay), year or dt.date.today().year, max_peticiones)
    meta = leer("meta.json") or {}
    fuentes_meta = meta.setdefault("fuentes", {})
    fatal = False
    for clave, fuente in FUENTES.items():
        if (only and clave not in only) or (not only and fuente.solo_a_peticion):
            continue
        log.info("▶ %s", clave)
        info = fuentes_meta.setdefault(clave, {})
        try:
            _actualizar(fuente, ctx, info)
            info.pop("error", None)
            info.pop("error_fecha", None)
            info["fichero"] = fuente.fichero
        except Exception as e:  # una fuente rota no debe tumbar las demás
            log.error("  ✘ %s: %s", clave, e)
            info["error"] = f"{type(e).__name__}: {e}"
            info["error_fecha"] = ahora()
            if not (SALIDA / fuente.fichero).exists():
                fatal = True
    escribir("meta.json", meta)
    return 1 if fatal else 0


def _actualizar(fuente: Publicada, ctx: Contexto, info: dict) -> None:
    obj = fuente.obtener(ctx)
    h = digest(obj)
    ficheros = fuente.ficheros(obj)
    if h == info.get("hash") and all((SALIDA / nombre).exists() for nombre in ficheros):
        log.info("  = sin cambios")
        return
    for nombre, contenido in ficheros.items():
        escribir(nombre, contenido)
    info["descargado"] = ahora()
    info["hash"] = h
    log.info("  ✔ actualizado %s", fuente.fichero)


def analizar() -> int:
    """Recalcula los datos derivados y comprueba la coherencia de cada fuente (informe.json)."""
    datos = {}
    for clave, fuente in FUENTES.items():
        obj = leer(fuente.fichero)
        if obj is None:
            continue
        nuevo = fuente.enriquecer(obj)
        if nuevo != obj:
            escribir(fuente.fichero, nuevo)
            log.info("  ✔ datos derivados actualizados en %s", fuente.fichero)
        datos[clave] = nuevo
    inf = informe(datos)
    anterior = leer("informe.json")
    # Solo se reescribe si cambian los resultados, para no generar commits vacíos cada día.
    if not anterior or anterior.get("pruebas") != inf["pruebas"]:
        escribir("informe.json", inf)
    r = inf["resumen"]
    log.info("Comprobaciones: %d de %d correctas", r["correctas"], r["pruebas"])
    for p in inf["pruebas"]:
        if not p["ok"]:
            log.warning("  ✘ %s · %s: %s", p["fuente"], p["prueba"], "; ".join(p["fallos"][:3]))
    return 0


def informe(datos: dict[str, dict]) -> dict:
    """Ejecuta las comprobaciones de todas las fuentes sobre {clave: json} y devuelve el informe."""
    inf = Informe()
    for clave, fuente in FUENTES.items():
        if clave not in datos:
            if not fuente.solo_a_peticion:
                inf.prueba(clave, "El fichero existe", [f"falta {fuente.fichero}"])
            continue
        try:
            fuente.comprobar(datos[clave], inf)
        except Exception as e:  # un formato inesperado es un fallo de la prueba, no del análisis
            inf.prueba(clave, "El fichero tiene el formato esperado", [f"{type(e).__name__}: {e}"])
    correctas = sum(p["ok"] for p in inf.pruebas)
    return {
        "generado": ahora(),
        "resumen": {"pruebas": len(inf.pruebas), "correctas": correctas, "con_fallos": len(inf.pruebas) - correctas},
        "pruebas": inf.pruebas,
    }
