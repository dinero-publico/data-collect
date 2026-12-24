"""Lectura de las páginas donde se enlazan los ficheros, con ficheros oficiales reales (tests/fixtures)."""
from dinero_datos.descarga import parse_html


def test_parse_html_links_and_hidden():
    p = parse_html('<form><input type="hidden" name="__VIEWSTATE" value="abc"></form>'
                      '<a href="/x/entregas-a-cuenta-2026.xlsx">Excel</a>')
    assert p.hidden == {"__VIEWSTATE": "abc"}
    assert p.links == [("/x/entregas-a-cuenta-2026.xlsx", "Excel")]
