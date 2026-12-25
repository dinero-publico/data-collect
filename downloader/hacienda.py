"""Ministerio de Hacienda: cuentas del Estado (IGAE), presupuestos (SEPG) y financiación autonómica (SGFAL)."""
from .common import TODAY, LAST_YEARS, search_links
from .downloader import Downloader

IGAE = "https://www.igae.pap.hacienda.gob.es/sitios/igae/es-ES/Contabilidad/ContabilidadNacional/Publicaciones"


def budget_execution(d: Downloader) -> None:
    """Ejecución mensual del Estado (IGAE): un Excel por año."""
    for year in LAST_YEARS:
        d.save(f"{IGAE}/Documents/Estado-M/M_ESTADO_{year}.xlsx", f"estado/estado-{year}.xlsx", optional=year == TODAY.year)


COFOG_PAGES = {
    "central": f"{IGAE}/Paginas/iacofogAC.aspx",
    "regional": f"{IGAE}/Paginas/iacofogCA.aspx",
    "local": f"{IGAE}/Paginas/iacofogCL.aspx",
    "seguridad_social": f"{IGAE}/Paginas/iacofog.aspx",
}


def cofog(d: Downloader) -> None:
    """Gasto por función, COFOG (IGAE): la serie de cada administración y el detalle anual por comunidad."""
    for administration, page in COFOG_PAGES.items():
        series = search_links(d, page, r"COFOG_A_([A-Z]+)\.xlsx$")
        d.save(next(iter(series.values())), f"cofog/serie-{administration}.xlsx")
    details = search_links(d, COFOG_PAGES["regional"], r"COFOG_A_Detalle_CCAA_(\d{4})\.xlsx$")
    for year, url in details.items():
        d.save(url, f"cofog/detalle-ccaa-{year}.xlsx")


PGE_PAGE = ("https://www.sepg.pap.hacienda.gob.es/sitios/sepg/es-ES/Presupuestos/DocumentacionEstadisticas/"
            "Estadisticas/Paginas/Estadisticas.aspx")
PGE_LINK = (r"/Documents/(\d{4}(?:-P)?)/.*01(?:%20| )Presupuestos(?:%20| )Generales(?:%20| )del(?:%20| )Estado"
            r"(?:%20| )Consolidados\.xlsx$")


def pge(d: Downloader) -> None:
    """Presupuestos Generales del Estado consolidados (SEPG): solo la edición más reciente."""
    editions = search_links(d, PGE_PAGE, PGE_LINK)
    # «2025-P» es el presupuesto de 2025 prorrogado: si también está «2025», se prefiere ese.
    edition = max(editions, key=lambda e: (e[:4], not e.endswith("-P")))
    d.save(editions[edition], f"pge/pge-consolidado-{edition}.xlsx")


ADVANCE_PAYMENTS_PAGE = ("https://www.hacienda.gob.es/es-es/cdi/paginas/sistemasfinanciaciondeuda/informacionccaas/"
                         "informes%20financiacion%20comunidades%20autonomas1.aspx")


def advance_payments(d: Downloader) -> None:
    """Entregas a cuenta de la financiación autonómica (SGFAL): un Excel por año. Solo responde desde España."""
    # El nombre cambia según el año: entregas-a-cuenta-2026, entrega_a_cuenta_2021…
    links = search_links(d, ADVANCE_PAYMENTS_PAGE, r"entregas?[-_]a[-_]cuenta[-_](\d{4})[^/]*\.xlsx$")
    for year, url in links.items():
        d.save(url, f"entregas/entregas-a-cuenta-{year}.xlsx")
