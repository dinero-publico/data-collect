"""Descarga de los ZIP mensuales de la Plataforma de Contratación.

El servidor limita la velocidad de cada conexión (unos 20 kB/s), así que los meses se
descargan en paralelo, se guardan en raw/contratos/ y solo se vuelven a pedir el mes en
curso y el anterior. La primera descarga tarda horas; las siguientes, una o dos.
"""
from __future__ import annotations

import datetime as dt
import logging
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

from ...config import RAW_DIR
from ...descarga import SourceError

log = logging.getLogger("dinero_datos")

PLACSP_BASE = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/"
PLACSP_FICHERO = "licitacionesPerfilesContratanteCompleto3_{mes}.zip"
DESDE = "202501"  # primer mes que se descarga
CONEXIONES = 6
RAW_CONTRATOS = RAW_DIR / "contratos"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0 Safari/537.36 dinero-publico-datos")


def meses(desde: str = DESDE, hoy: dt.date | None = None) -> list[str]:
    hoy = hoy or dt.date.today()
    y, m = int(desde[:4]), int(desde[4:])
    out = []
    while (y, m) <= (hoy.year, hoy.month):
        out.append(f"{y}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _fin_de_mes(mes: str) -> dt.datetime:
    y, m = int(mes[:4]), int(mes[4:])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return dt.datetime(y, m, 1)


def hay_que_descargar(mes: str, carpeta: Path = RAW_CONTRATOS) -> bool:
    """Los meses cerrados no cambian: solo se vuelve a pedir un mes si su copia es de
    antes de que terminara (más dos días de margen, lo que tarda la Plataforma en cerrarlo)."""
    p = carpeta / PLACSP_FICHERO.format(mes=mes)
    if not p.exists():
        return True
    return dt.datetime.fromtimestamp(p.stat().st_mtime) < _fin_de_mes(mes) + dt.timedelta(days=2)


def _bajar(mes: str, carpeta: Path) -> tuple[str, int]:
    nombre = PLACSP_FICHERO.format(mes=mes)
    url = PLACSP_BASE + nombre
    parte = carpeta / (nombre + ".part")
    ultimo: Exception | None = None
    for intento in range(1, 4):
        try:
            with requests.get(url, headers={"User-Agent": UA}, timeout=120, stream=True) as r:
                if r.status_code == 404:
                    return mes, 0
                if r.status_code != 200:
                    raise SourceError(f"{url} respondió {r.status_code}")
                n = 0
                with open(parte, "wb") as f:
                    for c in r.iter_content(1 << 16):
                        f.write(c)
                        n += len(c)
            with zipfile.ZipFile(parte) as z:  # comprueba que está completo
                if z.testzip() is not None:
                    raise SourceError(f"{nombre}: ZIP dañado")
            parte.replace(carpeta / nombre)
            return mes, n
        except (requests.RequestException, zipfile.BadZipFile, SourceError) as e:
            ultimo = e
            log.warning("  %s: intento %d fallido (%s)", nombre, intento, e)
            time.sleep(30 * intento)
    raise SourceError(f"No se pudo descargar {url}: {ultimo}")


def descargar(desde: str = DESDE, conexiones: int = CONEXIONES, carpeta: Path = RAW_CONTRATOS) -> list[str]:
    """Descarga los meses que faltan (del más reciente al más antiguo). Devuelve los errores."""
    carpeta.mkdir(parents=True, exist_ok=True)
    pendientes = [m for m in reversed(meses(desde)) if hay_que_descargar(m, carpeta)]
    log.info("  Contratos: %d meses por descargar con %d conexiones", len(pendientes), conexiones)
    errores = []
    with ThreadPoolExecutor(conexiones) as ex:
        futuros = {ex.submit(_bajar, m, carpeta): m for m in pendientes}
        for fu in as_completed(futuros):
            try:
                mes, n = fu.result()
                log.info("  ✔ contratos %s: %.1f MB", mes, n / 1e6)
            except Exception as e:
                errores.append(f"{futuros[fu]}: {e}")
                log.error("  ✘ contratos %s: %s", futuros[fu], e)
    return errores
