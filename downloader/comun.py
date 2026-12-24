"""Lo que comparten varias fuentes: fechas y lectura de ficheros JSON y páginas web."""
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .descarga import Descargador, ErrorDescarga

HOY = dt.date.today()
ULTIMOS_ANIOS = range(HOY.year, HOY.year - 11, -1)  # el actual y los diez anteriores


def cerrado(anio: int) -> bool:
    """Un año cuyos datos ya no cambian: todos menos el actual y el anterior."""
    return anio < HOY.year - 1


def leer_json(ruta: Path):
    return json.loads(ruta.read_bytes())


def leer_pagina(d: Descargador, url: str) -> BeautifulSoup:
    return BeautifulSoup(d.pedir(url).content, "html.parser")


def buscar_enlaces(d: Descargador, pagina: str, patron: str) -> dict[str, str]:
    """{lo que captura el patrón: url} de los enlaces de una página que lo cumplen."""
    encontrados: dict[str, str] = {}
    for enlace in leer_pagina(d, pagina).select("a[href]"):
        if coincidencia := re.search(patron, enlace["href"], re.IGNORECASE):
            encontrados.setdefault(coincidencia[1], urljoin(pagina, enlace["href"]))
    if not encontrados:
        raise ErrorDescarga(f"ningún enlace de {pagina} es el esperado: puede haber cambiado")
    return encontrados
