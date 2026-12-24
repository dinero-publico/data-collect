"""Rutas y ficheros de prueba comunes."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # para que funcione también «pytest» a secas


def leer_fixture(nombre: str) -> bytes:
    return (ROOT / "tests" / "fixtures" / nombre).read_bytes()
