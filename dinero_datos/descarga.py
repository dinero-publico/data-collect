"""Descarga con reintentos y lectura de las páginas donde se enlazan los ficheros."""
from __future__ import annotations

import logging
import time
from html.parser import HTMLParser
from pathlib import Path

import requests

from .config import RAW_DIR

log = logging.getLogger("dinero_datos")

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 dinero-publico-datos"
)
TIMEOUT = 60


class SourceError(RuntimeError):
    """Error recuperable de una fuente concreta."""


class _LinkInputParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.hidden: dict[str, str] = {}
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self._href = a["href"]
            self._text = []
        elif tag == "input" and (a.get("type") or "").lower() == "hidden" and a.get("name"):
            self.hidden[a["name"]] = a.get("value") or ""

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def parse_html(html: str) -> _LinkInputParser:
    p = _LinkInputParser()
    p.feed(html)
    return p


def is_xlsx(content: bytes) -> bool:
    return content[:2] == b"PK"


class Downloader:
    """Descarga con reintentos y, opcionalmente, guarda una copia en raw/."""

    def __init__(self, offline_dir: Path | None, save_raw: bool = True, delay: float = 1.0):
        self.offline_dir = offline_dir
        self.save_raw = save_raw and offline_dir is None
        self.delay = delay
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "es-ES,es;q=0.9"})

    def request(self, method: str, url: str, **kw) -> requests.Response:
        last: Exception | None = None
        for attempt in range(1, 4):
            try:
                r = self.session.request(method, url, timeout=TIMEOUT, **kw)
                time.sleep(self.delay)
                return r
            except requests.RequestException as e:  # red, DNS, timeout...
                last = e
                log.warning("  intento %d fallido para %s: %s", attempt, url, e)
                time.sleep(5 * attempt)
        raise SourceError(f"No se pudo conectar con {url}: {last}")

    def html(self, url: str) -> str:
        r = self.request("GET", url)
        if r.status_code != 200:
            raise SourceError(f"{url} respondió {r.status_code}")
        r.encoding = r.apparent_encoding or "utf-8"
        return r.text

    def json(self, url: str, **kw) -> dict | list:
        r = self.request("GET", url, **kw)
        if r.status_code != 200:
            raise SourceError(f"{url} respondió {r.status_code}")
        try:
            return r.json()
        except ValueError as e:
            raise SourceError(f"{url} no devolvió JSON") from e

    def xlsx(self, url: str, raw_name: str, *, missing_ok: bool = False, **kw) -> bytes | None:
        """Devuelve el contenido del Excel, o None si no existe y missing_ok."""
        if self.offline_dir is not None:
            path = self.offline_dir / raw_name
            if path.exists():
                return path.read_bytes()
            if missing_ok:
                return None
            raise SourceError(f"No existe {path} en modo offline")
        method = kw.pop("method", "GET")
        r = self.request(method, url, **kw)
        if r.status_code == 404 and missing_ok:
            return None
        if r.status_code != 200 or not is_xlsx(r.content):
            if missing_ok and r.status_code in (403, 404):
                return None
            raise SourceError(
                f"{url} no devolvió un Excel (HTTP {r.status_code}, {r.headers.get('content-type')})"
            )
        if self.save_raw:
            RAW_DIR.mkdir(parents=True, exist_ok=True)
            (RAW_DIR / raw_name).write_bytes(r.content)
        return r.content
