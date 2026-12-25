"""Instituto Nacional de Estadística (INE)."""
from .common import read_json
from .downloader import Downloader

INE = "https://servicios.ine.es/wstempus/js/ES"

def population(d: Downloader) -> None:
    """Población por comunidad (INE): la tabla con todas las series y los datos de las de población total."""
    table = d.save(f"{INE}/DATOS_TABLA/56940?nult=1", "poblacion/tabla.json")

    if not table:
        return

    for series in read_json(table):
        # El nombre es como «Total. Todas las edades. Andalucía. Población. Número.»
        parts = {part.strip() for part in series["Nombre"].split(".")}
        if "Todas las edades" in parts and parts.isdisjoint({"Hombres", "Mujeres"}):
            d.save(f"{INE}/DATOS_SERIE/{series['COD']}?nult=120", f"poblacion/serie-{series['COD']}.json")
