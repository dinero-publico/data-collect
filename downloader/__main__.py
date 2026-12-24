"""Descarga los originales de uno o varios tipos de dato: python -m recoleccion pge entregas"""
import argparse
import logging
import os
import sys
from pathlib import Path

from .contratos import descargar_contratos
from .descarga import Descargador
from .hacienda import descargar_cofog, descargar_entregas, descargar_estado, descargar_pge
from .ine import descargar_poblacion
from .presupuestos_autonomicos import descargar_ccaa
from .subvenciones import descargar_concesiones, descargar_subvenciones

# Los nombres son los argumentos que usan los CronJobs.
FUENTES = {
    "estado": descargar_estado,
    "pge": descargar_pge,
    "entregas": descargar_entregas,
    "ccaa": descargar_ccaa,
    "cofog": descargar_cofog,
    "poblacion": descargar_poblacion,
    "subvenciones": descargar_subvenciones,
    "concesiones": descargar_concesiones,
    "contratos": descargar_contratos,
}

log = logging.getLogger("recoleccion")


def descargar(tipo: str, carpeta: Path) -> list[str]:
    """Descarga un tipo de dato y devuelve los errores."""
    log.info("▶ %s", tipo)
    d = Descargador(carpeta)
    try:
        FUENTES[tipo](d)
    except Exception as error:  # una fuente rota no debe impedir que se descarguen las demás
        log.error("  ✘ %s: %s: %s", tipo, type(error).__name__, error)
        d.errores.append(tipo)
    return d.errores


def main() -> int:
    argumentos = argparse.ArgumentParser(prog="python -m recoleccion", description=__doc__)
    argumentos.add_argument("tipos", nargs="+", choices=FUENTES, metavar="tipo", help=", ".join(FUENTES))
    argumentos.add_argument("--carpeta", type=Path, default=os.environ.get("ORIGINALES", "originales"),
                            help="dónde se guardan (por defecto, la variable ORIGINALES o «originales»)")
    opciones = argumentos.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    errores = [error for tipo in opciones.tipos for error in descargar(tipo, opciones.carpeta)]
    log.info("Terminado con %d errores", len(errores))
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
