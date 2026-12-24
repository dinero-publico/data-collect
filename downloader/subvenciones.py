"""Subvenciones (BDNS). Los originales contienen datos de personas físicas."""
import logging
import random
import re
from pathlib import Path
from typing import NamedTuple

from .comun import cerrado, leer_json
from .descarga import Descargador, ErrorDescarga

BDNS = "https://www.infosubvenciones.es/bdnstrans/api"
BDNS_PORTAL = {"vpd": "GE"}  # la API lo exige en todas las consultas
BENEFICIARIOS_POR_ANIO = 1000
MAX_PETICIONES = 2500  # por ejecución, para no abusar de la API; la siguiente sigue donde se quedó

log = logging.getLogger("recoleccion")


def descargar_subvenciones(d: Descargador) -> None:
    """Grandes beneficiarios de subvenciones y subvenciones a partidos, por año.

    La BDNS retira las concesiones a los cuatro años: los años cerrados no se repiten, porque la respuesta
    nueva podría traer menos datos que la copia guardada.
    """
    lista_anios = d.guardar(f"{BDNS}/grandesbeneficiarios/anios", "subvenciones/anios.json", parametros=BDNS_PORTAL)
    if not lista_anios:
        return
    for anio in (elemento["id"] for elemento in leer_json(lista_anios)):
        for ruta_api, destino, filtro in (
            ("grandesbeneficiarios", f"subvenciones/grandes-beneficiarios-{anio}", {"anios": anio}),
            ("partidospoliticos", f"subvenciones/partidos-{anio}", _todo_el_anio(anio)),
        ):
            if not (cerrado(anio) and _busqueda_completa(d.carpeta, destino)):
                _guardar_busqueda(d, ruta_api, destino, filtro)


class Beneficiario(NamedTuple):
    anio: int
    persona: int  # id en la BDNS
    nif: str

    @property
    def destino(self) -> str:
        """Con el id y no con el NIF, que puede ser el DNI de una persona."""
        return f"concesiones/{self.anio}/{self.persona}"


def descargar_concesiones(d: Descargador) -> None:
    """Concesiones de los mayores beneficiarios de cada año y las convocatorias de las que proceden.

    Necesita los listados de «subvenciones». Son miles de peticiones: cada ejecución hace una parte.
    """
    beneficiarios = _mayores_beneficiarios(d.carpeta)
    if not beneficiarios:
        raise ErrorDescarga("faltan los listados de grandes beneficiarios: descarga antes «subvenciones»")

    # Primero las que faltan (fecha 0) y después las más antiguas.
    fechas = {b: _fecha_descarga(d.carpeta, b.destino) for b in beneficiarios}
    pendientes = [b for b in beneficiarios if not (cerrado(b.anio) and fechas[b])]
    pendientes.sort(key=lambda b: (fechas[b], -b.anio))
    for b in pendientes[:MAX_PETICIONES]:
        _guardar_busqueda(d, "concesiones", b.destino, {"nifCif": b.nif, **_todo_el_anio(b.anio)})

    _descargar_convocatorias(d)


def _descargar_convocatorias(d: Descargador) -> None:
    """Las convocatorias que citan las concesiones guardadas y que aún no se tienen."""
    citadas = {concesion.get("numeroConvocatoria") for ruta in d.carpeta.glob("concesiones/*/*.json")
               for concesion in leer_json(ruta).get("content", [])}
    destinos = {numero: f"convocatorias/{numero}.json" for numero in citadas if numero}
    faltan = [numero for numero, destino in destinos.items() if not (d.carpeta / destino).exists()]
    # Al azar, para que las que la BDNS no devuelve no ocupen siempre los primeros puestos.
    for numero in random.sample(faltan, min(len(faltan), MAX_PETICIONES)):
        d.guardar(f"{BDNS}/convocatorias", destinos[numero], parametros={**BDNS_PORTAL, "numConv": numero},
                  opcional=True)
    log.info("  convocatorias para la próxima ejecución: %d", max(0, len(faltan) - MAX_PETICIONES))


def _mayores_beneficiarios(carpeta: Path) -> list[Beneficiario]:
    """Los que más dinero han recibido cada año, según los listados ya descargados."""
    por_anio: dict[int, dict[int, dict]] = {}
    for ruta in carpeta.glob("subvenciones/grandes-beneficiarios-*.json"):
        anio = int(ruta.stem.split("-")[2])
        for fila in leer_json(ruta).get("content", []):
            por_anio.setdefault(anio, {})[fila["idPersona"]] = fila

    mayores = []
    for anio, filas in por_anio.items():
        por_importe = sorted(filas.values(), key=lambda fila: float(fila.get("ayudaETotal") or 0), reverse=True)
        for fila in por_importe[:BENEFICIARIOS_POR_ANIO]:
            nif, _, nombre = fila["beneficiario"].strip().partition(" ")  # «B12345678 NOMBRE, S.L.»
            if nombre and re.search(r"\d", nif):
                mayores.append(Beneficiario(anio, fila["idPersona"], nif))
    return mayores


def _todo_el_anio(anio: int) -> dict[str, str]:
    return {"fechaDesde": f"01/01/{anio}", "fechaHasta": f"31/12/{anio}"}


def _guardar_busqueda(d: Descargador, ruta_api: str, destino: str, filtro: dict) -> None:
    """Guarda todas las páginas de una búsqueda, cada una en su fichero: destino-0.json, destino-1.json…"""
    pagina, es_ultima = 0, False
    while not es_ultima:
        ruta = d.guardar(f"{BDNS}/{ruta_api}/busqueda", f"{destino}-{pagina}.json",
                         parametros={**BDNS_PORTAL, "page": pagina, "pageSize": 10000, **filtro})
        if not ruta:
            return
        respuesta = leer_json(ruta)
        es_ultima = respuesta.get("last", True) or not respuesta.get("content")
        pagina += 1
    # Si ahora hay menos páginas que la última vez, las que sobran ya no valen.
    while (sobrante := d.carpeta / f"{destino}-{pagina}.json").exists():
        sobrante.unlink()
        pagina += 1


def _busqueda_completa(carpeta: Path, destino: str) -> bool:
    """Si están guardadas todas las páginas, hasta la última."""
    pagina = 0
    while (ruta := carpeta / f"{destino}-{pagina}.json").exists():
        if leer_json(ruta).get("last", True):
            return True
        pagina += 1
    return False


def _fecha_descarga(carpeta: Path, destino: str) -> float:
    """Cuándo se guardó una búsqueda, o 0 si no está completa."""
    return (carpeta / f"{destino}-0.json").stat().st_mtime if _busqueda_completa(carpeta, destino) else 0
