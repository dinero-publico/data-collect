"""Cómo se descarga y se guarda un fichero, común a todas las fuentes: lo que envía el servidor, sin tocarlo."""
import json
import logging
import time
import zipfile
import zlib
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0 Safari/537.36 dinero-publico-datos")
TIMEOUT = 120  # segundos sin respuesta
RETRIES = 3
BLOCK_SIZE = 64 * 1024

# Sus avisos incluyen la URL completa, que en las concesiones lleva el NIF del beneficiario.
log = logging.getLogger("descargar")
logging.getLogger("urllib3").setLevel(logging.ERROR)

# Download Error Exception
class DownloaderError(Exception):
    """Error en la descarga"""

    def __str__(self) -> str:
        return f"Unable to download: {super().__str__()}"

# Downloader
class Downloader:
    """Descarga ficheros en `carpeta`, con reintentos, y anota los que fallan."""

    def __init__(self, carpeta: Path, espera: float = 1.0):
        self.carpeta = carpeta
        self.espera = espera  # segundos entre peticiones, para no saturar la fuente
        self.errores: list[str] = []
        self.espera_reintento = 5 * espera
        self.sesion = _crear_sesion(self.espera_reintento)

    def pedir(self, url: str, metodo: str = "GET", **opciones) -> requests.Response:
        time.sleep(self.espera)
        respuesta = self.sesion.request(metodo, url, timeout=TIMEOUT, **opciones)
        respuesta.raise_for_status()
        return respuesta

    def save(self, url: str, destino: str, *, parameters: dict | None = None,optional: bool = False) -> Path | None:
        """Guarda la respuesta y devuelve su ruta, o None si ha fallado.

        La copia anterior solo se sustituye cuando la nueva ha llegado entera. El fallo de un fichero
        `opcional`, que puede no estar publicado, no cuenta como error.
        """
        ruta = self.carpeta / destino
        ruta.parent.mkdir(parents=True, exist_ok=True)
        parcial = ruta.with_name(ruta.name + ".part")
        try:
            self._download(url, parcial, parametros)
            _comprobar_contenido(parcial, ruta.suffix)
        except (requests.RequestException, DownloaderError) as error:
            parcial.unlink(missing_ok=True)
            self._anotar_fallo(destino, error, opcional)
            return None
        parcial.replace(ruta)
        log.info("  ✔ %s (%d kB)", destino, ruta.stat().st_size // 1024)
        return ruta

    def _download(self, url: str, path: Path, parameters: dict | None) -> None:
        """La sesión reintenta las peticiones fallidas, pero no una respuesta cortada a medias: eso se hace aquí."""
        for retry in range(RETRIES + 1):
            with self.pedir(url, params=parameters, stream=True) as respuesta, path.open("wb") as file:
                try:
                    for bloque in respuesta.iter_content(BLOCK_SIZE):
                        file.write(bloque)
                    return
                except requests.RequestException as error:
                    if retry == RETRIES:
                        raise
                    log.warning("  %s: cortado (%s), reintento %d de %d", ruta.stem, _reason(error), retry + 1,RETRIES)
            time.sleep(self.espera_reintento * 2 ** retry)

    def _anotar_fallo(self, destino: str, error: Exception, opcional: bool) -> None:
        if opcional:
            log.info("  - %s: no disponible (%s)", destino, _motivo(error))
        else:
            log.error("  ✘ %s: %s", destino, _motivo(error))
            self.errores.append(destino)

def _create_session(backoff_factor: float) -> requests.Session:
    retries = Retry(total=RETRIES, backoff_factor=backoff_factor, allowed_methods=None,status_forcelist=(429, 500, 502, 503, 504), raise_on_status=False)
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retries))
    session.mount("http://", HTTPAdapter(max_retries=retries))
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "es-ES,es;q=0.9"})
    return session

def _check_content(path: Path, extension: str) -> None:
    """Falla si no ha llegado el tipo de fichero esperado, sino por ejemplo una página de error."""
    try:
        if extension == ".json":
            json.loads(path.read_bytes())
        else:  # .zip y .xlsx, que por dentro es un ZIP
            with zipfile.ZipFile(path) as compressed:
                if damaged_file := compressed.testzip():
                    raise DownloaderError(f"fichero dañado: {damaged_file}")
    except (ValueError, zipfile.BadZipFile, zlib.error) as error:
        raise DownloaderError(f"el contenido no es un '{extension}' válido") from error

def _reason(error: Exception) -> str:
    """El motivo sin la URL, que puede llevar el NIF de una persona."""
    if isinstance(error, requests.HTTPError):
        return f"HTTP {error.response.status_code}"
    if isinstance(error, requests.RequestException):
        return type(error).__name__
    return str(error)
