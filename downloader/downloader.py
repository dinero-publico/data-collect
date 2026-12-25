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

USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36 dinero-publico-datos")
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
        return f"No se ha podido descargar: {super().__str__()}"

# Downloader
class Downloader:
    """Descarga ficheros en `folder`, con reintentos, y anota los que fallan."""

    def __init__(self, folder: Path, wait: float = 1.0):
        self.folder = folder
        self.wait = wait  # segundos entre peticiones, para no saturar la fuente
        self.wait_retry = 5 * wait
        self.errors: list[str] = []
        self.session = _create_session(self.wait_retry)

    def request(self, url: str, http_method: str = "GET", **options) -> requests.Response:
        time.sleep(self.wait)
        response = self.session.request(http_method, url, timeout=TIMEOUT, **options)
        response.raise_for_status()
        return response

    def save(self, url: str, target: str, *, parameters: dict | None = None,optional: bool = False) -> Path | None:
        """Guarda la respuesta y devuelve su ruta, o None si ha fallado.

        La copia anterior solo se sustituye cuando la nueva ha llegado entera. El fallo de un fichero
        `optional`, que puede no estar publicado, no cuenta como error.
        """
        path = self.folder / target
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".part")
        try:
            self._download(url, partial, parameters)
            _check_content(partial, path.suffix)
        except (requests.RequestException, DownloaderError) as error:
            partial.unlink(missing_ok=True)
            self._fail(target, error, optional)
            return None
        partial.replace(path)
        log.info("  ✔ %s (%d kB)", target, path.stat().st_size // 1024)
        return path


    def _download(self, url: str, path: Path, parameters: dict | None) -> None:
        """La sesión reintenta las peticiones fallidas, pero no una respuesta cortada a medias: eso se hace aquí."""
        for retry in range(RETRIES + 1):
            with self.request(url, params=parameters, stream=True) as response, path.open("wb") as file:
                try:
                    for block in response.iter_content(BLOCK_SIZE):
                        file.write(block)
                    return
                except requests.RequestException as error:
                    if retry == RETRIES:
                        raise
                    log.warning("  %s: cortado (%s), reintento %d de %d", path.stem, _reason(error), retry + 1,RETRIES)
            time.sleep(self.wait_retry * 2 ** retry)


    def _fail(self, target: str, error: Exception, optional: bool) -> None:
        if optional:
            log.info("  - %s: no disponible (%s)", target, _reason(error))
        else:
            log.error("  ✘ %s: %s", target, _reason(error))
            self.errors.append(target)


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
    if isinstance(error, requests.HTTPError) and error.response is not None:
        return f"HTTP {error.response.status_code}"
    if isinstance(error, requests.RequestException):
        return type(error).__name__
    return str(error)
