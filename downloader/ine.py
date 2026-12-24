"""Instituto Nacional de Estadística (INE)."""
from .comun import leer_json
from .descarga import Descargador

INE = "https://servicios.ine.es/wstempus/js/ES"


def descargar_poblacion(d: Descargador) -> None:
    """Población por comunidad (INE): la tabla con todas las series y los datos de las de población total."""
    tabla = d.guardar(f"{INE}/DATOS_TABLA/56940?nult=1", "poblacion/tabla.json")
    if not tabla:
        return
    for serie in leer_json(tabla):
        # El nombre es como «Total. Todas las edades. Andalucía. Población. Número.»
        partes = {parte.strip() for parte in serie["Nombre"].split(".")}
        if "Todas las edades" in partes and partes.isdisjoint({"Hombres", "Mujeres"}):
            d.guardar(f"{INE}/DATOS_SERIE/{serie['COD']}?nult=120", f"poblacion/serie-{serie['COD']}.json")
