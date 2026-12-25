"""Presupuestos de las comunidades autónomas (SGCIEF)."""
from .common import TODAY, LAST_YEARS, close, read_page
from .downloader import Downloader

SGCIEF = "https://serviciostelematicosext.hacienda.gob.es/SGCIEF/PublicacionPresupuestos/aspx"
REGIONAL_DOCUMENTS = {"FuncionalCapDC": "politicas-y-capitulos", "GastosDC": "clasificacion-economica"}
REGION_CODES = {
    "01": "andalucia", "02": "aragon", "03": "asturias", "04": "illes-balears", "05": "canarias", "06": "cantabria",
    "07": "castilla-y-leon", "08": "castilla-la-mancha", "09": "cataluna", "10": "extremadura", "11": "galicia",
    "12": "madrid", "13": "murcia", "14": "navarra", "15": "pais-vasco", "16": "la-rioja",
    "17": "comunitat-valenciana",
}


def regional_budgets(d: Downloader) -> None:
    """Presupuestos de cada comunidad: dos Excel por comunidad y año. Los años cerrados no se repiten."""
    for year in LAST_YEARS:
        for document, document_name in REGIONAL_DOCUMENTS.items():
            targets = {code: f"ccaa/{year}/{region}-{document_name}.xlsx"
                       for code, region in REGION_CODES.items()}
            pending = {code: target for code, target in targets.items()
                       if not (close(year) and (d.folder / target).exists())}
            if pending:
                _select_document(d, year, document)
            for code, target in pending.items():
                d.save(f"{SGCIEF}/Descarga{document}.aspx?cdcdad={code}&ano={year}", target,
                       optional=year == TODAY.year)


def _select_document(d: Downloader, year: int, document: str) -> None:
    """La aplicación solo deja descargar después de elegir el año y el documento en su formulario."""
    d.request(f"{SGCIEF}/inicio.aspx")
    selection = f"{SGCIEF}/SelDescargaDC.aspx"
    hidden_fields = read_page(d, selection).select("input[type=hidden][name]")
    d.request(selection, "POST", data={
        **{field["name"]: field.get("value", "") for field in hidden_fields},
        "ctl00$MainContent$ano": str(year),
        "ctl00$MainContent$autonomia": "00",
        "ctl00$MainContent$tipoDescarga": f"../aspx/Descarga{document}.aspx?cdcdad=",
        "ctl00$MainContent$botonAceptar.x": "5",
        "ctl00$MainContent$botonAceptar.y": "5",
    })
