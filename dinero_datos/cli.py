"""Recolección de datos de Dinero Público.

Hacia el servidor propio (lo que ejecuta cada CronJob de deploy/):
  emitir      Recoge una fuente y la envía a la plataforma: originales a Garage y registros
              brutos a Kafka en Protobuf (--fuente poblacion | contratos).

Publicación actual en GitHub Pages:
  descargar   Descarga los originales de cada fuente (copia en raw/) y los transforma a JSON.
  transformar Vuelve a transformar los originales guardados en raw/, sin usar la red.
  analizar    Añade los datos derivados (prórrogas, años de cada ejercicio) y comprueba
              la coherencia de cada fuente (informe.json).
  publicar    Escribe el catálogo (catalogo.json e index.html) de lo publicado.
  curar       Reparte lo publicado en tablas Parquet para análisis (curated/).
  avisar      Avisa al cargador de la plataforma (DINERO_CARGADOR) del hash de cada fuente.
  todo        descargar + analizar + publicar (lo que hace el workflow cada día).

Ejemplos:
  python -m dinero_datos emitir --fuente poblacion
  python -m dinero_datos todo
  python -m dinero_datos descargar --only entregas
  python -m dinero_datos transformar && python -m dinero_datos analizar

Los JSON se escriben en publicado/v1/ y los Parquet en curated/. Las carpetas se pueden
cambiar con DINERO_RAW, DINERO_PUBLICADO y DINERO_CURATED (así se usan en el contenedor).
Cada fuente se procesa por separado: si una falla, se conserva su último JSON válido y el error queda anotado en meta.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
from pathlib import Path

from . import plataforma
from .config import CURATED, RAW_DIR, SALIDA
from .fuentes.subvenciones import BDNS_MAX_PETICIONES
from .publicacion.avisar import avisar
from .publicacion.catalogo import publicar
from .publicacion.pasos import analizar, descargar
from .publicacion.registro import FUENTES

PASOS = ["descargar", "transformar", "analizar", "publicar", "curar", "avisar", "emitir", "todo"]


def _argumentos() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m dinero_datos", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paso", choices=PASOS)
    ap.add_argument("--only", choices=list(FUENTES), action="append",
                    help="procesar solo estas fuentes (descargar/transformar/todo)")
    ap.add_argument("--year", type=int, default=dt.date.today().year, help="año de referencia (por defecto, el actual)")
    ap.add_argument("--delay", type=float, default=1.0, help="segundos de espera entre peticiones")
    ap.add_argument("--max-peticiones", type=int, default=BDNS_MAX_PETICIONES,
                    help="consultas a la BDNS por ejecución para los motivos de las subvenciones")
    ap.add_argument("--cargador", default=os.environ.get("DINERO_CARGADOR"),
                    help="URL del cargador para «avisar» (por defecto, DINERO_CARGADOR)")
    ap.add_argument("--fuente", choices=plataforma.FUENTES, help="fuente para «emitir»")
    ap.add_argument("--desde", default=None, help="primer mes AAAAMM de contratos para «emitir»")
    ap.add_argument("--raw", type=Path, default=RAW_DIR,
                    help="carpeta de originales para «transformar» (por defecto raw/)")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = _argumentos()
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    match a.paso:
        case "emitir":
            if not a.fuente:
                ap.error("«emitir» necesita --fuente")
            from .plataforma.emitir import emitir  # sus dependencias solo están en la imagen
            emitir(a.fuente, a.desde, a.delay)
        case "descargar":
            return descargar(a.only, None, a.year, a.delay, a.max_peticiones)
        case "transformar":
            return descargar(a.only, a.raw, a.year, a.delay)
        case "analizar":
            return analizar()
        case "publicar":
            return publicar()
        case "avisar":
            return avisar(a.cargador)
        case "curar":
            from .publicacion.curado import exportar  # pyarrow solo está en la imagen
            exportar(SALIDA, CURATED)
        case "todo":
            rc = descargar(a.only, None, a.year, a.delay, a.max_peticiones)
            analizar()
            publicar()
            return rc
    return 0
