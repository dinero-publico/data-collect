"""Gasto por función, COFOG (IGAE), con ficheros oficiales reales (tests/fixtures)."""
import pytest

from conftest import leer_fixture
from dinero_datos.fuentes.cofog import parse_cofog_detalle, parse_cofog_serie
from dinero_datos.territorios import CCAA


def test_cofog_detalle_ccaa_2024():
    d = parse_cofog_detalle(leer_fixture("COFOG_A_Detalle_CCAA_2024.xlsx"))
    assert d["anio"] == 2024 and d["provisional"]
    nombres = {f["comunidad"] for f in d["filas"]}
    assert nombres == set(CCAA.values())
    and_ = next(f for f in d["filas"] if f["comunidad"] == "Andalucía")
    assert and_["divisiones"]["07"] == 14660
    for f in d["filas"]:
        assert sum(f["divisiones"].values()) == pytest.approx(f["total"], abs=5)


def test_cofog_serie_central():
    s = parse_cofog_serie(leer_fixture("cofog_serie_central.xlsx"), desde=2014)
    assert s[0]["anio"] == 2014 and s[-1]["anio"] >= 2024
    a = next(x for x in s if x["anio"] == 2024)
    assert a["total"] == 357732
    assert a["divisiones"]["07"] == 3585
    assert a["transferencias_aapp"] == 193390
    assert sum(a["divisiones"].values()) == pytest.approx(a["total"], abs=5)
