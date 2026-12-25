"""Descarga los originales de uno o varios tipos de dato: python -m downloader pge entregas"""
import argparse
import logging
import os
import sys
from pathlib import Path

from .contratos import contracts
from .downloader import Downloader
from .hacienda import advance_payments, budget_execution, cofog, pge
from .ine import population
from .presupuestos_autonomicos import regional_budgets
from .subvenciones import subsidies, subsidy_awards

# Los nombres son los argumentos que usan los CronJobs.
SOURCES = {
    "estado": budget_execution,
    "pge": pge,
    "entregas": advance_payments,
    "ccaa": regional_budgets,
    "cofog": cofog,
    "poblacion": population,
    "subvenciones": subsidies,
    "concesiones": subsidy_awards,
    "contratos": contracts,
}

log = logging.getLogger("recoleccion")


def run(source: str, folder: Path) -> list[str]:
    """Descarga un tipo de dato y devuelve los errores."""
    log.info("▶ %s", source)
    d = Downloader(folder)
    try:
        SOURCES[source](d)
    except Exception as error:  # una fuente rota no debe impedir que se descarguen las demás
        log.error("  ✘ %s: %s: %s", source, type(error).__name__, error)
        d.errors.append(source)
    return d.errors


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m downloader", description=__doc__)
    parser.add_argument("sources", nargs="+", choices=SOURCES, metavar="tipo", help=", ".join(SOURCES))
    parser.add_argument("--carpeta", dest="folder", metavar="CARPETA", type=Path,
                        default=os.environ.get("ORIGINALES", "originales"),
                        help="dónde se guardan (por defecto, la variable ORIGINALES o «originales»)")
    options = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    errors = [error for source in options.sources for error in run(source, options.folder)]
    log.info("Terminado con %d errores", len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
