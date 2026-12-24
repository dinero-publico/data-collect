"""Población (INE), con ficheros oficiales reales (tests/fixtures)."""
import json

from conftest import leer_fixture
from dinero_datos.fuentes.poblacion import parse_serie_poblacion, series_poblacion
from dinero_datos.territorios import CCAA


def test_series_poblacion_ine():
    cods = series_poblacion(json.loads(leer_fixture("ine_tabla_poblacion.json")))
    assert set(CCAA.values()) | {"España", "Ceuta", "Melilla"} == set(cods)
    assert cods["Andalucía"] == "ECP115502" and cods["España"] == "ECP320"


def test_poblacion_andalucia_a_1_de_enero():
    valores, prov = parse_serie_poblacion(json.loads(leer_fixture("ine_poblacion_andalucia.json")), desde=2014)
    assert valores["2025"] == 8676713
    assert "2014" in valores and "2026" in valores
    assert all(8_000_000 < v < 9_500_000 for v in valores.values())
    assert "2024" not in prov
