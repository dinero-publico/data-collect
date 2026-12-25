"""Contratos (Plataforma de Contratación). Los originales contienen datos de personas físicas."""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .common import TODAY
from .downloader import Downloader

CONTRACTS = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643"
CONTRACTS_FIRST_YEAR = 2025
CONTRACTS_CONNECTIONS = 6  # el servidor es muy lento y cada ZIP pesa 110-300 MB
CONTRACTS_CLOSING_MARGIN = dt.timedelta(days=2)  # lo que tarda la Plataforma en cerrar un mes


def contracts(d: Downloader) -> None:
    """Licitaciones: un ZIP por mes. Los meses cerrados no se repiten."""
    months = [dt.date(year, month, 1) for year in range(CONTRACTS_FIRST_YEAR, TODAY.year + 1) for month in range(1, 13)]
    pending = [month for month in months if month <= TODAY and not _is_month_final(d.folder, month)]

    def save(month: dt.date) -> None:
        d.save(f"{CONTRACTS}/licitacionesPerfilesContratanteCompleto3_{month:%Y%m}.zip", _zip(month),
               optional=month == TODAY.replace(day=1))  # a principios de mes aún no está publicado

    with ThreadPoolExecutor(CONTRACTS_CONNECTIONS) as threads:
        list(threads.map(save, reversed(pending)))  # del más reciente al más antiguo


def _is_month_final(folder: Path, month: dt.date) -> bool:
    """Si ya está guardado y se descargó con el mes cerrado."""
    path = folder / _zip(month)
    if not path.exists():
        return False
    next_month = (month + dt.timedelta(days=32)).replace(day=1)
    return dt.date.fromtimestamp(path.stat().st_mtime) >= next_month + CONTRACTS_CLOSING_MARGIN


def _zip(month: dt.date) -> str:
    return f"contratos/licitaciones-{month:%Y%m}.zip"
