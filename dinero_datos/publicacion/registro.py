"""Fuentes que se publican: cómo se obtiene, se completa, se comprueba y se reparte cada una.

Para publicar una fuente nueva basta con añadir aquí su Publicada.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..config import YEARS_BACK
from ..descarga import Downloader
from ..fuentes import ccaa, cofog, entregas, estado, pge, poblacion
from ..fuentes.subvenciones import BDNS_MAX_PETICIONES, fetch_subvenciones
from ..informe import Informe
from . import contratos, subvenciones
from .publicado import leer


@dataclass(frozen=True)
class Contexto:
    """Lo que necesita una fuente para obtener sus datos en una ejecución."""

    dl: Downloader
    anio: int
    max_peticiones: int = BDNS_MAX_PETICIONES

    @property
    def anios(self) -> list[int]:
        """El año en curso y los diez anteriores, del más reciente al más antiguo."""
        return list(range(self.anio, self.anio - YEARS_BACK - 1, -1))

    @property
    def desde(self) -> int:
        return self.anio - YEARS_BACK - 2


@dataclass(frozen=True)
class Publicada:
    clave: str
    descripcion: str
    obtener: Callable[[Contexto], dict]
    comprobar: Callable[[dict, Informe], None]
    # Datos calculados que se añaden al JSON en claves propias.
    derivar: Callable[[dict], dict] | None = None
    # Fuentes en varios ficheros: {nombre: contenido}, con el principal y sus «<clave>-<parte>.json».
    partir: Callable[[dict], dict[str, dict]] | None = None
    describir_parte: Callable[[str], str] | None = None
    # Solo se procesa si se pide con --only, y su ausencia no es un fallo.
    solo_a_peticion: bool = False

    @property
    def fichero(self) -> str:
        return f"{self.clave}.json"

    def enriquecer(self, obj: dict) -> dict:
        """Copia de obj con sus datos derivados recalculados."""
        return {**obj, **self.derivar(obj)} if self.derivar else obj

    def ficheros(self, obj: dict) -> dict[str, dict]:
        """Los ficheros que se publican, ya con sus datos derivados."""
        return self.partir(obj) if self.partir else {self.fichero: self.enriquecer(obj)}


def _obtener_ccaa(ctx: Contexto) -> dict:
    return ccaa.fetch_ccaa(ctx.dl, ctx.anios, leer("ccaa.json"), reuse_before=ctx.anio - 1)


def _obtener_subvenciones(ctx: Contexto) -> dict:
    previo = subvenciones.unir_subvenciones(leer("subvenciones.json"), leer)
    return fetch_subvenciones(ctx.dl, previo, ctx.anio, ctx.max_peticiones)


FUENTES = {p.clave: p for p in (
    Publicada(
        clave="estado",
        descripcion="Ejecución mensual del Estado en contabilidad nacional (IGAE)",
        obtener=lambda ctx: estado.fetch_estado(ctx.dl, ctx.anios),
        comprobar=estado.comprobar_estado,
    ),
    Publicada(
        clave="pge",
        descripcion="Presupuestos Generales del Estado consolidados por política y programa (SEPG)",
        obtener=lambda ctx: pge.fetch_pge(ctx.dl),
        derivar=lambda obj: {"ejercicios": pge.ejercicios_pge(obj)},
        comprobar=pge.comprobar_pge,
    ),
    Publicada(
        clave="entregas",
        descripcion="Entregas a cuenta del sistema de financiación autonómica (SGFAL)",
        obtener=lambda ctx: entregas.fetch_entregas(ctx.dl),
        comprobar=entregas.comprobar_entregas,
    ),
    Publicada(
        clave="ccaa",
        descripcion="Presupuestos iniciales de las comunidades por política, capítulo y clasificación económica (SGCIEF)",
        obtener=_obtener_ccaa,
        derivar=lambda obj: {"prorrogados": ccaa.prorrogados_ccaa(obj)},
        comprobar=ccaa.comprobar_ccaa,
    ),
    Publicada(
        clave="cofog",
        descripcion="Gasto ejecutado por función (COFOG) de cada administración y comunidad (IGAE)",
        obtener=lambda ctx: cofog.fetch_cofog(ctx.dl, desde=ctx.desde),
        comprobar=cofog.comprobar_cofog,
    ),
    Publicada(
        clave="poblacion",
        descripcion="Población residente a 1 de enero por comunidad (INE)",
        obtener=lambda ctx: poblacion.fetch_poblacion(ctx.dl, desde=ctx.desde),
        comprobar=poblacion.comprobar_poblacion,
    ),
    Publicada(
        clave="subvenciones",
        descripcion="Grandes beneficiarios de subvenciones y ayudas (100.000 € o más en el año) "
                    "y subvenciones a partidos políticos (BDNS, IGAE)",
        obtener=_obtener_subvenciones,
        partir=subvenciones.partir_subvenciones,
        describir_parte=subvenciones.describir_parte,
        comprobar=subvenciones.comprobar_subvenciones,
    ),
    Publicada(
        clave="contratos",
        descripcion="Adjudicaciones de contratos públicos de la Plataforma de Contratación del Sector Público: "
                    "resúmenes por año",
        obtener=lambda ctx: contratos.fetch_contratos(offline=ctx.dl.offline_dir is not None),
        partir=lambda ficheros: ficheros,  # fetch_contratos ya los devuelve repartidos
        describir_parte=contratos.describir_parte,
        comprobar=contratos.comprobar_contratos,
        # La Plataforma limita mucho la velocidad de descarga y sus ficheros ocupan varios GB,
        # así que se actualiza desde un ordenador local (ver README).
        solo_a_peticion=True,
    ),
)}
