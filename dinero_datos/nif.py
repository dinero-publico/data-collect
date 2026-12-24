"""Tipos de NIF y disociación de personas físicas (nunca se publica su nombre ni su NIF)."""
from __future__ import annotations

import re

from .utiles import clean

# Tipo de entidad según la primera letra del NIF (Orden EHA/451/2008).
NIF_TIPOS = {
    "A": "Sociedades anónimas", "B": "Sociedades limitadas", "C": "Sociedades colectivas",
    "D": "Sociedades comanditarias", "E": "Comunidades de bienes", "F": "Cooperativas",
    "G": "Asociaciones y fundaciones", "H": "Comunidades de propietarios", "J": "Sociedades civiles",
    "N": "Entidades extranjeras", "P": "Ayuntamientos y entidades locales", "Q": "Organismos públicos",
    "R": "Entidades religiosas", "S": "Órganos de la Administración", "U": "Uniones temporales de empresas",
    "V": "Otras entidades", "W": "Establecimientos de no residentes",
    "fisica": "Personas físicas", "otro": "Otros identificadores (sobre todo extranjeros)",
}
PERSONA_FISICA = "Persona física (nombre no publicado)"
_DNI_LETRAS = "TRWAGMYFPDXBNJZSQVHLCKE"


def es_persona_fisica(nif: str) -> bool:
    """NIF de persona física: DNI o NIE con letra de control válida, o NIF K/L/M.

    Ante un número de 8 cifras sin letra se asume también persona física, por prudencia.
    """
    nif = nif.upper().replace("-", "")
    if re.fullmatch(r"\d{8}", nif) or re.fullmatch(r"[KLM]\d{7}[A-Z0-9]", nif):
        return True
    m = re.fullmatch(r"([XYZ]?)(\d{7,8})([A-Z])", nif)
    if not m:
        return False
    pre, digitos, letra = m.groups()
    if pre:
        if len(digitos) != 7:
            return False
        digitos = str("XYZ".index(pre)) + digitos
    return _DNI_LETRAS[int(digitos) % 23] == letra


def tipo_nif(nif: str) -> str:
    if not nif or es_persona_fisica(nif):
        return "fisica"
    c = nif[:1].upper()
    return c if c in NIF_TIPOS and len(c) == 1 and not c.isdigit() else "otro"


def separar_beneficiario(texto: str) -> tuple[str, str]:
    """«B12345678 NOMBRE, S.L.» → («B12345678», «NOMBRE, S.L.»). Las personas físicas se disocian."""
    nif, _, nombre = (texto or "").strip().partition(" ")
    if not nombre:
        nif, nombre = "", nif
    if tipo_nif(nif) == "fisica":
        return "", PERSONA_FISICA
    return nif.upper(), clean(nombre)
