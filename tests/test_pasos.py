"""Pasos de la publicación: informe de coherencia, datos derivados y actualización de los JSON."""
import json

import pytest

from dinero_datos.publicacion import pasos, publicado
from dinero_datos.publicacion.pasos import informe
from dinero_datos.publicacion.registro import FUENTES, Publicada


def test_informe_detecta_descuadres():
    entregas = {"anios": [{"anio": 2026, "filas": [
        {"comunidad": "X", "irpf": 1, "iva": 1, "impuestos_especiales": 1, "fondo_suficiencia": 1, "fondo_garantia": 1, "total": 5},
        {"comunidad": "Y", "irpf": 1, "iva": 1, "impuestos_especiales": 1, "fondo_suficiencia": 1, "fondo_garantia": 1, "total": 9},
    ]}]}
    inf = informe({"entregas": entregas})
    p = next(q for q in inf["pruebas"] if q["fuente"] == "entregas" and "suman" in q["prueba"])
    assert not p["ok"] and p["n_fallos"] == 1 and "Y" in p["fallos"][0]
    assert any(q["prueba"] == "El fichero existe" for q in inf["pruebas"])  # faltan las demás fuentes


def test_enriquecer_no_modifica_el_original():
    pge = {"columnas": ["2023", "2023-P"], "politicas": []}
    assert FUENTES["pge"].enriquecer(pge)["ejercicios"][1]["anio"] == 2024
    assert "ejercicios" not in pge


@pytest.fixture
def salida(tmp_path, monkeypatch):
    monkeypatch.setattr(pasos, "SALIDA", tmp_path)
    monkeypatch.setattr(publicado, "SALIDA", tmp_path)
    return tmp_path


def test_una_fuente_rota_no_tumba_las_demas_ni_borra_lo_anterior(salida, monkeypatch):
    def falla(ctx):
        raise RuntimeError("no responde")

    def fuentes(obtener_b):
        return {"a": Publicada("a", "", lambda ctx: {"v": 1}, lambda d, inf: None),
                "b": Publicada("b", "", obtener_b, lambda d, inf: None)}

    monkeypatch.setattr(pasos, "FUENTES", fuentes(falla))
    assert pasos.descargar() == 1  # «b» falla y no hay ningún JSON anterior
    assert json.loads((salida / "a.json").read_text("utf-8")) == {"v": 1}
    monkeypatch.setattr(pasos, "FUENTES", fuentes(lambda ctx: {"v": 2}))
    assert pasos.descargar() == 0
    monkeypatch.setattr(pasos, "FUENTES", fuentes(falla))
    assert pasos.descargar() == 0  # se conserva el último válido y el error queda anotado
    assert json.loads((salida / "b.json").read_text("utf-8")) == {"v": 2}
    assert "no responde" in json.loads((salida / "meta.json").read_text("utf-8"))["fuentes"]["b"]["error"]
