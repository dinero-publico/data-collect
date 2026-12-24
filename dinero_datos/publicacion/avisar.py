"""Aviso al cargador de la plataforma, que compara los hashes y carga solo lo que cambió."""
from __future__ import annotations

import logging

import requests

from .publicado import leer

log = logging.getLogger("dinero_datos")


def avisar(url: str | None) -> int:
    if not url:
        log.error("Falta la URL del cargador (--cargador o DINERO_CARGADOR)")
        return 2
    meta = (leer("meta.json") or {}).get("fuentes", {})
    cuerpo = {"fuentes": {k: {"hash": v.get("hash"), "fichero": v.get("fichero"), "descargado": v.get("descargado")}
                          for k, v in meta.items() if v.get("hash")}}
    r = requests.post(url.rstrip("/") + "/cargas", json=cuerpo, timeout=30)
    log.info("Cargador: %s %s", r.status_code, r.text[:200])
    return 0 if r.ok else 1
