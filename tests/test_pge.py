"""Presupuestos Generales del Estado (SEPG), con ficheros oficiales reales (tests/fixtures)."""
import pytest

from conftest import leer_fixture
from dinero_datos.fuentes.pge import ejercicios_pge, parse_pge


def test_pge_consolidado():
    d = parse_pge(leer_fixture("pge_consolidados_2025-P.xlsx"))
    col = d["columnas"][-1]
    assert col == "2025-P"
    assert len(d["politicas"]) >= 25
    suma = sum(p["valores"][col] or 0 for p in d["politicas"])
    assert suma == pytest.approx(d["total"][col], rel=1e-6)
    pens = next(p for p in d["politicas"] if p["codigo"] == "21")
    assert pens["politica"] == "Pensiones"
    for p in d["politicas"]:
        progs = sum(g["valores"][col] or 0 for g in p["programas"])
        assert progs == pytest.approx(p["valores"][col] or 0, abs=0.1)


def test_ejercicios_pge_con_fixture():
    pge = parse_pge(leer_fixture("pge_consolidados_2025-P.xlsx"))
    ej = {e["columna"]: e for e in ejercicios_pge(pge)}
    assert ej["2018"] == {"columna": "2018", "anio": 2018, "prorrogado": False, "base": None}
    assert ej["2018-P"]["anio"] == 2019 and ej["2018-P"]["base"] == 2018
    assert ej["2019-P"]["anio"] == 2020
    assert ej["2025-P"] == {"columna": "2025-P", "anio": 2026, "prorrogado": True, "base": 2023}
    anios = [e["anio"] for e in ej.values()]
    assert len(anios) == len(set(anios))
