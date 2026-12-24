"""Lectura y escritura de los JSON de publicado/v1/."""
from __future__ import annotations

import datetime as dt
import hashlib
import json

from ..config import SALIDA


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def leer(nombre: str) -> dict | None:
    p = SALIDA / nombre
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def _una_linea(x) -> str:
    return json.dumps(x, ensure_ascii=False)


def _un_elemento_por_linea(obj: dict) -> str:
    """JSON compacto con cada elemento de sus listas y diccionarios largos en su línea."""
    partes = []
    for k, v in obj.items():
        if isinstance(v, list) and len(v) > 50:
            valor = "[\n" + ",\n".join(_una_linea(x) for x in v) + "\n]"
        elif isinstance(v, dict) and len(v) > 50:
            valor = "{\n" + ",\n".join(f"{_una_linea(i)}: {_una_linea(x)}" for i, x in v.items()) + "\n}"
        else:
            valor = _una_linea(v)
        partes.append(f"{_una_linea(k)}: {valor}")
    return "{" + ",\n".join(partes) + "}"


def escribir(nombre: str, obj: dict) -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    # Las partes de una fuente («contratos-2026-04.json») son largas: así pesan poco y sus diffs se leen bien.
    texto = _un_elemento_por_linea(obj) if "-" in nombre else json.dumps(obj, ensure_ascii=False, indent=1)
    (SALIDA / nombre).write_text(texto + "\n", encoding="utf-8")


def ahora() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
