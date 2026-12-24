"""Presupuestos autonómicos (SGCIEF), con ficheros oficiales reales (tests/fixtures)."""
import pytest

from conftest import leer_fixture
from dinero_datos.fuentes.ccaa import parse_funcional, parse_gastos, prorrogados_ccaa


def test_funcional_madrid_2026():
    d = parse_funcional(leer_fixture("funcional_12_2026.xlsx"))
    assert d["anio"] == 2026
    assert d["total"] == pytest.approx(33271.72, abs=0.01)
    assert sum(p["importe"] for p in d["politicas"]) == pytest.approx(d["total"], abs=1)
    san = next(p for p in d["politicas"] if p["codigo"] == "31")
    assert san["politica"] == "Sanidad" and san["area"] == "Bienes públicos preferentes"


def test_funcional_por_capitulos_andalucia_2026():
    d = parse_funcional(leer_fixture("funcional_cap_01_2026.xlsx"))
    assert d["anio"] == 2026
    assert d["total"] == pytest.approx(51597.94, abs=0.01)
    assert d["capitulos"][0] == "Gastos de personal" and len(d["capitulos"]) == 9
    san = next(p for p in d["politicas"] if p["codigo"] == "31")
    assert san["importe"] == pytest.approx(15989.27, abs=0.01)
    assert san["capitulos"][0] == pytest.approx(7580.0, abs=0.01)  # personal
    for p in d["politicas"]:
        assert sum(p["capitulos"]) == pytest.approx(p["importe"], abs=0.1)


def test_desglose_gastos_andalucia_2026():
    d = parse_gastos(leer_fixture("gastos_01_2026.xlsx"))
    g = {p["codigo"]: p for p in d["partidas"]}
    assert d["total"] == pytest.approx(51597.94, abs=0.01)
    assert g["481"]["nombre"] == "Recetas médicas"
    assert g["481"]["importe"] == pytest.approx(2671.45, abs=0.01)
    # Los artículos suman su capítulo.
    assert g["20"]["importe"] + g["29"]["importe"] == pytest.approx(g["2"]["importe"], abs=0.1)
    assert all(p["importe"] for p in d["partidas"])


def _com(nombre, total, importes):
    return {"comunidad": nombre, "total": total, "politicas": [{"codigo": str(i), "importe": v} for i, v in enumerate(importes)]}


def test_prorrogados_ccaa():
    base = [100.0, 50.0, 30.0, 20.0, 10.0, 5.0, 1.0]
    nuevo = [v * 1.03 for v in base]
    casi = base[:5] + [6.0, 2.0]  # repite 5 políticas: prórroga con ajustes
    ccaa = {"anios": [
        {"anio": 2024, "comunidades": [_com("A", 216.0, base), _com("B", 216.0, base)]},
        {"anio": 2025, "comunidades": [_com("A", 216.0, base), _com("B", 222.48, nuevo)]},
        {"anio": 2026, "comunidades": [_com("A", 218.0, casi), _com("B", 222.48, [v * 1.01 for v in nuevo])]},
    ]}
    pr = prorrogados_ccaa(ccaa)
    assert pr["A"]["2025"]["base"] == 2024 and pr["A"]["2025"]["iguales"] == 7
    assert pr["A"]["2026"]["base"] == 2024  # sigue sin presupuesto propio desde 2024
    assert pr["A"]["2026"]["iguales"] == 5
    assert pr["B"] == {"2026": {"base": 2025, "iguales": 0, "politicas": 7, "mismo_total": True}}
