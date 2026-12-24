"""Ejecución mensual del Estado (IGAE), con ficheros oficiales reales (tests/fixtures)."""
import pytest

from conftest import leer_fixture
from dinero_datos.fuentes.estado import parse_estado


def test_estado_2026():
    d = parse_estado(leer_fixture("M_ESTADO_2026.xlsx"))
    assert d["anio"] == 2026
    assert d["meses"][-1] == "Septiembre"
    rec = next(p for p in d["partidas"] if p["bloque"] == "recursos" and p["nivel"] == 0)
    emp = next(p for p in d["partidas"] if p["bloque"] == "empleos" and p["nivel"] == 0)
    b9 = next(p for p in d["partidas"] if p["codigo"] == "B.9")
    assert rec["valores"][-1] == 247062
    assert emp["valores"][-1] == 286096
    assert b9["valores"][-1] == pytest.approx(rec["valores"][-1] - emp["valores"][-1])
    # Las partidas de detalle suman el total de su bloque.
    for bloque, tot in (("recursos", rec), ("empleos", emp)):
        det = sum(p["valores"][-1] for p in d["partidas"] if p["bloque"] == bloque and p["nivel"] == 2)
        assert det == pytest.approx(tot["valores"][-1], abs=5)
    assert d["pib"] and d["pib"] > 1_000_000
