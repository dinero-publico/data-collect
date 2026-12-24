"""Presupuestos de las comunidades autónomas (SGCIEF)."""
from .comun import HOY, ULTIMOS_ANIOS, cerrado, leer_pagina
from .descarga import Descargador

SGCIEF = "https://serviciostelematicosext.hacienda.gob.es/SGCIEF/PublicacionPresupuestos/aspx"
CCAA_DOCUMENTOS = {"FuncionalCapDC": "politicas-y-capitulos", "GastosDC": "clasificacion-economica"}
CCAA_CODIGOS = {
    "01": "andalucia", "02": "aragon", "03": "asturias", "04": "illes-balears", "05": "canarias", "06": "cantabria",
    "07": "castilla-y-leon", "08": "castilla-la-mancha", "09": "cataluna", "10": "extremadura", "11": "galicia",
    "12": "madrid", "13": "murcia", "14": "navarra", "15": "pais-vasco", "16": "la-rioja",
    "17": "comunitat-valenciana",
}


def descargar_ccaa(d: Descargador) -> None:
    """Presupuestos de cada comunidad: dos Excel por comunidad y año. Los años cerrados no se repiten."""
    for anio in ULTIMOS_ANIOS:
        for documento, nombre_documento in CCAA_DOCUMENTOS.items():
            destinos = {codigo: f"ccaa/{anio}/{comunidad}-{nombre_documento}.xlsx"
                        for codigo, comunidad in CCAA_CODIGOS.items()}
            pendientes = {codigo: destino for codigo, destino in destinos.items()
                          if not (cerrado(anio) and (d.carpeta / destino).exists())}
            if pendientes:
                _elegir_documento_ccaa(d, anio, documento)
            for codigo, destino in pendientes.items():
                d.guardar(f"{SGCIEF}/Descarga{documento}.aspx?cdcdad={codigo}&ano={anio}", destino,
                          opcional=anio == HOY.year)


def _elegir_documento_ccaa(d: Descargador, anio: int, documento: str) -> None:
    """La aplicación solo deja descargar después de elegir el año y el documento en su formulario."""
    d.pedir(f"{SGCIEF}/inicio.aspx")
    seleccion = f"{SGCIEF}/SelDescargaDC.aspx"
    campos_ocultos = leer_pagina(d, seleccion).select("input[type=hidden][name]")
    d.pedir(seleccion, "POST", data={
        **{campo["name"]: campo.get("value", "") for campo in campos_ocultos},
        "ctl00$MainContent$ano": str(anio),
        "ctl00$MainContent$autonomia": "00",
        "ctl00$MainContent$tipoDescarga": f"../aspx/Descarga{documento}.aspx?cdcdad=",
        "ctl00$MainContent$botonAceptar.x": "5",
        "ctl00$MainContent$botonAceptar.y": "5",
    })
