"""Comando «emitir»: recoge una fuente y la envía a la plataforma."""
from __future__ import annotations

from ..descarga import Downloader
from ..fuentes.contratos.descarga import DESDE
from .carga import Carga
from .contratos import emitir_contratos
from .poblacion import emitir_poblacion


def emitir(fuente: str, desde: str | None = None, delay: float = 1.0) -> None:
    if fuente == "poblacion":
        with Carga("ine_poblacion", "poblacion") as carga:
            emitir_poblacion(carga, Downloader(None, delay=delay))
    elif fuente == "contratos":
        with Carga("placsp", "contratos") as carga:
            emitir_contratos(carga, desde or DESDE)
    else:
        raise ValueError(f"Fuente sin emisión: {fuente}")
