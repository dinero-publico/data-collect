"""Entregas a cuenta (SGFAL), con ficheros oficiales reales (tests/fixtures)."""
import re

import pytest

from conftest import leer_fixture
from dinero_datos.fuentes.entregas import parse_entregas


def test_entregas_2026():
    d = parse_entregas(leer_fixture("entregas-a-cuenta-2026.xlsx"))
    nombres = {f["comunidad"] for f in d["filas"]}
    assert {"Madrid", "Cataluña", "Andalucía", "Ceuta", "Melilla"} <= nombres
    assert "País Vasco" not in nombres
    total = sum(f["total"] for f in d["filas"])
    assert total == pytest.approx(157730.78, abs=1)
    mad = next(f for f in d["filas"] if f["comunidad"] == "Madrid")
    assert mad["total"] == pytest.approx(22061.27, abs=0.01)
    assert mad["fondo_garantia"] < 0


def test_entregas_2019_formato_antiguo():
    d = parse_entregas(leer_fixture("entregas-a-cuenta-2019.xlsx"))
    assert len(d["filas"]) == 17
    assert "Real Decreto" in d["norma"]
    assert sum(f["total"] for f in d["filas"]) == pytest.approx(102800, abs=1)
    for f in d["filas"]:
        assert f["irpf"] is not None and f["iva"] is not None


def test_enlace_entregas_nombres_antiguos():
    pat = r"entregas?[-_]a[-_]cuenta[-_](\d{4})[^/]*\.xlsx$"
    for href, y in [("x/entregas-a-cuenta-2026.xlsx", "2026"), ("x/entregas-a-cuenta-2024-actualizadas.xlsx", "2024"),
                    ("x/entrega-a-cuenta-2022.xlsx", "2022"), ("x/entrega_a_cuenta_2021.xlsx", "2021"),
                    ("x/financiacion_entregas_a_cuenta_2019.xlsx", "2019")]:
        assert re.search(pat, href, re.I).group(1) == y
    assert not re.search(pat, "x/prevision-liquidacion-2023.xlsx", re.I)
