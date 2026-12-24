"""Ministerio de Hacienda: cuentas del Estado (IGAE), presupuestos (SEPG) y financiación autonómica (SGFAL)."""
from .comun import HOY, ULTIMOS_ANIOS, buscar_enlaces
from .descarga import Descargador

IGAE = "https://www.igae.pap.hacienda.gob.es/sitios/igae/es-ES/Contabilidad/ContabilidadNacional/Publicaciones"


def descargar_estado(d: Descargador) -> None:
    """Ejecución mensual del Estado (IGAE): un Excel por año."""
    for anio in ULTIMOS_ANIOS:
        d.guardar(f"{IGAE}/Documents/Estado-M/M_ESTADO_{anio}.xlsx", f"estado/estado-{anio}.xlsx",
                  opcional=anio == HOY.year)


COFOG_PAGINAS = {
    "central": f"{IGAE}/Paginas/iacofogAC.aspx",
    "regional": f"{IGAE}/Paginas/iacofogCA.aspx",
    "local": f"{IGAE}/Paginas/iacofogCL.aspx",
    "seguridad_social": f"{IGAE}/Paginas/iacofog.aspx",
}


def descargar_cofog(d: Descargador) -> None:
    """Gasto por función, COFOG (IGAE): la serie de cada administración y el detalle anual por comunidad."""
    for administracion, pagina in COFOG_PAGINAS.items():
        series = buscar_enlaces(d, pagina, r"COFOG_A_([A-Z]+)\.xlsx$")
        d.guardar(next(iter(series.values())), f"cofog/serie-{administracion}.xlsx")
    detalles = buscar_enlaces(d, COFOG_PAGINAS["regional"], r"COFOG_A_Detalle_CCAA_(\d{4})\.xlsx$")
    for anio, url in detalles.items():
        d.guardar(url, f"cofog/detalle-ccaa-{anio}.xlsx")


PGE_PAGINA = ("https://www.sepg.pap.hacienda.gob.es/sitios/sepg/es-ES/Presupuestos/DocumentacionEstadisticas/"
              "Estadisticas/Paginas/Estadisticas.aspx")
PGE_ENLACE = (r"/Documents/(\d{4}(?:-P)?)/.*01(?:%20| )Presupuestos(?:%20| )Generales(?:%20| )del(?:%20| )Estado"
              r"(?:%20| )Consolidados\.xlsx$")


def descargar_pge(d: Descargador) -> None:
    """Presupuestos Generales del Estado consolidados (SEPG): solo la edición más reciente."""
    ediciones = buscar_enlaces(d, PGE_PAGINA, PGE_ENLACE)
    # «2025-P» es el presupuesto de 2025 prorrogado: si también está «2025», se prefiere ese.
    edicion = max(ediciones, key=lambda e: (e[:4], not e.endswith("-P")))
    d.guardar(ediciones[edicion], f"pge/pge-consolidado-{edicion}.xlsx")


ENTREGAS_PAGINA = ("https://www.hacienda.gob.es/es-es/cdi/paginas/sistemasfinanciaciondeuda/informacionccaas/"
                   "informes%20financiacion%20comunidades%20autonomas1.aspx")


def descargar_entregas(d: Descargador) -> None:
    """Entregas a cuenta de la financiación autonómica (SGFAL): un Excel por año. Solo responde desde España."""
    # El nombre cambia según el año: entregas-a-cuenta-2026, entrega_a_cuenta_2021…
    enlaces = buscar_enlaces(d, ENTREGAS_PAGINA, r"entregas?[-_]a[-_]cuenta[-_](\d{4})[^/]*\.xlsx$")
    for anio, url in enlaces.items():
        d.guardar(url, f"entregas/entregas-a-cuenta-{anio}.xlsx")
