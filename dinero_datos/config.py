"""Carpetas de trabajo, configurables con variables de entorno (en el contenedor, sus volúmenes)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = Path(os.environ.get("DINERO_RAW") or ROOT / "raw")
PUBLICADO = Path(os.environ.get("DINERO_PUBLICADO") or ROOT / "publicado")
CURATED = Path(os.environ.get("DINERO_CURATED") or ROOT / "curated")
SALIDA = PUBLICADO / "v1"  # versión del formato: cambia si cambia la estructura de los JSON

YEARS_BACK = 10  # años de histórico que se guardan de cada fuente
