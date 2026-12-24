"""Contratos (Plataforma de Contratación). Los originales contienen datos de personas físicas."""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .comun import HOY
from .descarga import Descargador

CONTRATOS = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643"
CONTRATOS_PRIMER_ANIO = 2025
CONTRATOS_CONEXIONES = 6  # el servidor es muy lento y cada ZIP pesa 110-300 MB
CONTRATOS_MARGEN_CIERRE = dt.timedelta(days=2)  # lo que tarda la Plataforma en cerrar un mes


def descargar_contratos(d: Descargador) -> None:
    """Licitaciones: un ZIP por mes. Los meses cerrados no se repiten."""
    meses = [dt.date(anio, mes, 1) for anio in range(CONTRATOS_PRIMER_ANIO, HOY.year + 1) for mes in range(1, 13)]
    pendientes = [mes for mes in meses if mes <= HOY and not _mes_definitivo(d.carpeta, mes)]

    def guardar(mes: dt.date) -> None:
        d.guardar(f"{CONTRATOS}/licitacionesPerfilesContratanteCompleto3_{mes:%Y%m}.zip", _zip_contratos(mes),
                  opcional=mes == HOY.replace(day=1))  # a principios de mes aún no está publicado

    with ThreadPoolExecutor(CONTRATOS_CONEXIONES) as hilos:
        list(hilos.map(guardar, reversed(pendientes)))  # del más reciente al más antiguo


def _mes_definitivo(carpeta: Path, mes: dt.date) -> bool:
    """Si ya está guardado y se descargó con el mes cerrado."""
    ruta = carpeta / _zip_contratos(mes)
    if not ruta.exists():
        return False
    mes_siguiente = (mes + dt.timedelta(days=32)).replace(day=1)
    return dt.date.fromtimestamp(ruta.stat().st_mtime) >= mes_siguiente + CONTRATOS_MARGEN_CIERRE


def _zip_contratos(mes: dt.date) -> str:
    return f"contratos/licitaciones-{mes:%Y%m}.zip"
