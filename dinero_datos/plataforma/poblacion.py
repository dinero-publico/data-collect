"""Registros brutos de población: Estadística Continua de Población del INE (API JSON)."""
from __future__ import annotations

from dinero_publico.bruto.v1 import poblacion_pb2

from ..descarga import Downloader, SourceError
from ..fuentes.poblacion import INE_API, INE_TABLA_POBLACION, series_poblacion
from .carga import Carga


def emitir_poblacion(carga: Carga, dl: Downloader) -> None:
    """Cada dato de las series «total, todas las edades» de cada territorio (tabla 56940)."""
    def pedir(ruta: str):
        url = f"{INE_API}{ruta}"
        r = dl.request("GET", url)
        if r.status_code != 200:
            raise SourceError(f"{url} respondió {r.status_code}")
        return url, r.content, r.json()

    _, _, tabla = pedir(f"DATOS_TABLA/{INE_TABLA_POBLACION}?nult=1")
    series = series_poblacion(tabla)
    if "España" not in series:
        raise SourceError("El INE no devolvió la serie de España")
    for _, cod in sorted(series.items()):
        peticion = f"DATOS_SERIE/{cod}?nult=120"
        url, crudo, serie = pedir(peticion)
        anio = max((x.get("Anyo", 0) for x in serie.get("Data", [])), default=0)
        proc = carga.original(crudo, url=url, extension="json", anio=anio)
        nombre = serie.get("Nombre", "")
        # El territorio, tal como lo escribe el INE: el tramo del nombre que no es «Total»,
        # «Todas las edades», «Población» ni «Número» (p. ej. «Total Nacional», «País Vasco»).
        territorio = next((t for t in (x.strip() for x in nombre.split("."))
                           if t and t not in ("Total", "Todas las edades", "Población", "Número")), "")
        for i, x in enumerate(serie.get("Data", [])):
            if x.get("Valor") is None:
                continue
            clave = f"{serie.get('COD', cod)}:{x['Fecha']}"
            carga.emitir(poblacion_pb2.DatoPoblacion(
                cabecera=carga.cabecera(clave, proc, api={"peticion": peticion, "posicion": i}),
                serie_codigo=serie.get("COD", cod), serie_nombre=nombre, territorio=territorio,
                fecha_ms=int(x["Fecha"]), anio=int(x.get("Anyo", 0)), periodo_id=int(x.get("FK_Periodo", 0)),
                tipo_dato_id=int(x.get("FK_TipoDato", 0)), unidad_id=int(serie.get("FK_Unidad", 0)),
                escala_id=int(serie.get("FK_Escala", 0)), valor=float(x["Valor"]), secreto=bool(x.get("Secreto"))))
