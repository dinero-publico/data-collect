"""Subvenciones (BDNS). Los originales contienen datos de personas físicas."""
import logging
import random
import re
from pathlib import Path
from typing import NamedTuple

from .common import close, read_json
from .downloader import Downloader, DownloaderError

BDNS = "https://www.infosubvenciones.es/bdnstrans/api"
BDNS_PORTAL = {"vpd": "GE"}  # la API lo exige en todas las consultas
BENEFICIARIES_PER_YEAR = 1000
MAX_REQUESTS = 2500  # por ejecución, para no abusar de la API; la siguiente sigue donde se quedó

log = logging.getLogger("recoleccion")


def subsidies(d: Downloader) -> None:
    """Grandes beneficiarios de subvenciones y subvenciones a partidos, por año.

    La BDNS retira las concesiones a los cuatro años: los años cerrados no se repiten, porque la respuesta
    nueva podría traer menos datos que la copia guardada.
    """
    years = d.save(f"{BDNS}/grandesbeneficiarios/anios", "subvenciones/anios.json", parameters=BDNS_PORTAL)
    if not years:
        return
    for year in (item["id"] for item in read_json(years)):
        for api_path, target, filters in (
            ("grandesbeneficiarios", f"subvenciones/grandes-beneficiarios-{year}", {"anios": year}),
            ("partidospoliticos", f"subvenciones/partidos-{year}", _whole_year(year)),
        ):
            if not (close(year) and _is_search_complete(d.folder, target)):
                _save_search(d, api_path, target, filters)


class Beneficiary(NamedTuple):
    year: int
    person: int  # id en la BDNS
    nif: str

    @property
    def target(self) -> str:
        """Con el id y no con el NIF, que puede ser el DNI de una persona."""
        return f"concesiones/{self.year}/{self.person}"


def subsidy_awards(d: Downloader) -> None:
    """Concesiones de los mayores beneficiarios de cada año y las convocatorias de las que proceden.

    Necesita los listados de «subvenciones». Son miles de peticiones: cada ejecución hace una parte.
    """
    beneficiaries = _top_beneficiaries(d.folder)
    if not beneficiaries:
        raise DownloaderError("faltan los listados de grandes beneficiarios: descarga antes «subvenciones»")

    # Primero las que faltan (fecha 0) y después las más antiguas.
    dates = {b: _saved_at(d.folder, b.target) for b in beneficiaries}
    pending = [b for b in beneficiaries if not (close(b.year) and dates[b])]
    pending.sort(key=lambda b: (dates[b], -b.year))
    for b in pending[:MAX_REQUESTS]:
        _save_search(d, "concesiones", b.target, {"nifCif": b.nif, **_whole_year(b.year)})

    _funding_calls(d)


def _funding_calls(d: Downloader) -> None:
    """Las convocatorias que citan las concesiones guardadas y que aún no se tienen."""
    cited = {award.get("numeroConvocatoria") for path in d.folder.glob("concesiones/*/*.json")
             for award in read_json(path).get("content", [])}
    targets = {number: f"convocatorias/{number}.json" for number in cited if number}
    missing = [number for number, target in targets.items() if not (d.folder / target).exists()]
    # Al azar, para que las que la BDNS no devuelve no ocupen siempre los primeros puestos.
    for number in random.sample(missing, min(len(missing), MAX_REQUESTS)):
        d.save(f"{BDNS}/convocatorias", targets[number], parameters={**BDNS_PORTAL, "numConv": number},
               optional=True)
    log.info("  convocatorias para la próxima ejecución: %d", max(0, len(missing) - MAX_REQUESTS))


def _top_beneficiaries(folder: Path) -> list[Beneficiary]:
    """Los que más dinero han recibido cada año, según los listados ya descargados."""
    by_year: dict[int, dict[int, dict]] = {}
    for path in folder.glob("subvenciones/grandes-beneficiarios-*.json"):
        year = int(path.stem.split("-")[2])
        for row in read_json(path).get("content", []):
            by_year.setdefault(year, {})[row["idPersona"]] = row

    top = []
    for year, rows in by_year.items():
        by_amount = sorted(rows.values(), key=lambda row: float(row.get("ayudaETotal") or 0), reverse=True)
        for row in by_amount[:BENEFICIARIES_PER_YEAR]:
            nif, _, name = row["beneficiario"].strip().partition(" ")  # «B12345678 NOMBRE, S.L.»
            if name and re.search(r"\d", nif):
                top.append(Beneficiary(year, row["idPersona"], nif))
    return top


def _whole_year(year: int) -> dict[str, str]:
    return {"fechaDesde": f"01/01/{year}", "fechaHasta": f"31/12/{year}"}


def _save_search(d: Downloader, api_path: str, target: str, filters: dict) -> None:
    """Guarda todas las páginas de una búsqueda, cada una en su fichero: target-0.json, target-1.json…"""
    page, is_last = 0, False
    while not is_last:
        path = d.save(f"{BDNS}/{api_path}/busqueda", f"{target}-{page}.json",
                      parameters={**BDNS_PORTAL, "page": page, "pageSize": 10000, **filters})
        if not path:
            return
        response = read_json(path)
        is_last = response.get("last", True) or not response.get("content")
        page += 1
    # Si ahora hay menos páginas que la última vez, las que sobran ya no valen.
    while (leftover := d.folder / f"{target}-{page}.json").exists():
        leftover.unlink()
        page += 1


def _is_search_complete(folder: Path, target: str) -> bool:
    """Si están guardadas todas las páginas, hasta la última."""
    page = 0
    while (path := folder / f"{target}-{page}.json").exists():
        if read_json(path).get("last", True):
            return True
        page += 1
    return False


def _saved_at(folder: Path, target: str) -> float:
    """Cuándo se guardó una búsqueda, o 0 si no está completa."""
    return (folder / f"{target}-0.json").stat().st_mtime if _is_search_complete(folder, target) else 0
