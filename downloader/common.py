"""Lo que comparten varias fuentes: fechas y lectura de ficheros JSON y páginas web."""
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .downloader import Downloader, DownloaderError

TODAY = dt.date.today()
LAST_YEARS = range(TODAY.year, TODAY.year - 11, -1)  # el actual y los diez anteriores


def close(year: int) -> bool:
    """Un año cuyos datos ya no cambian: todos menos el actual y el anterior."""
    return year < TODAY.year - 1


def read_json(path: Path):
    """Lee un fichero JSON."""
    return json.loads(path.read_bytes())


def read_page(d: Downloader, url: str) -> BeautifulSoup:
    """Descarga y lee una página web."""
    return BeautifulSoup(d.request(url).content, "html.parser")


def search_links(d: Downloader, page: str, pattern: str) -> dict[str, str]:
    """{lo que captura el patrón: url} de los enlaces de una página que lo cumplen."""
    found: dict[str, str] = {}
    for link in read_page(d, page).select("a[href]"):
        href = str(link["href"])
        if match := re.search(pattern, href, re.IGNORECASE):
            found.setdefault(match[1], urljoin(page, href))
    if not found:
        raise DownloaderError(f"ningún enlace de {page} es el esperado: puede haber cambiado")
    return found
