"""Cada fuente que se puede emitir tiene su CronJob en deploy/, y al revés."""
import pytest

from conftest import ROOT
from dinero_datos.plataforma import FUENTES

DEPLOY = ROOT / "deploy"
pytestmark = pytest.mark.skipif(not DEPLOY.exists(), reason="deploy/ no va en la imagen")


def test_un_cronjob_por_fuente():
    assert {p.stem for p in (DEPLOY / "cronjobs").glob("*.yaml")} == set(FUENTES)


@pytest.mark.parametrize("fuente", FUENTES)
def test_el_cronjob_emite_su_fuente(fuente):
    cronjob = (DEPLOY / "cronjobs" / f"{fuente}.yaml").read_text("utf-8")
    assert f"name: emitir-{fuente}\n" in cronjob
    assert f"args: [emitir, --fuente, {fuente}]" in cronjob
    assert f"cronjobs/{fuente}.yaml" in (DEPLOY / "kustomization.yaml").read_text("utf-8")
