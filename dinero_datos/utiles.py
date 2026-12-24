"""Utilidades de lectura de Excel y limpieza de valores, comunes a todas las fuentes."""
from __future__ import annotations

import io

import openpyxl


def load_wb(content: bytes):
    return openpyxl.load_workbook(io.BytesIO(content), data_only=True)


def num(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def sheet_title(ws) -> str:
    """Primer texto no vacío de la hoja (su título)."""
    for r in ws.iter_rows(max_row=5, values_only=True):
        for v in r:
            if v not in (None, ""):
                return clean(v)
    return ""


def cell(r, i):
    return r[i] if r is not None and i < len(r) else None


def clean(s) -> str:
    return " ".join(str(s or "").split())


def r2(v: float | None, nd: int = 2) -> float | None:
    return None if v is None else round(v, nd)
