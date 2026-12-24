"""Resultado de las comprobaciones de coherencia de cada fuente (informe.json)."""
from __future__ import annotations


class Informe:
    def __init__(self):
        self.pruebas: list[dict] = []

    def prueba(self, fuente: str, nombre: str, fallos: list[str], total: int | None = None, avisos: list[str] | None = None):
        """Los avisos son diferencias explicadas por la propia fuente: no cuentan como fallo."""
        p = {"fuente": fuente, "prueba": nombre, "ok": not fallos, "casos": total, "fallos": fallos[:20], "n_fallos": len(fallos)}
        if avisos:
            p["avisos"] = avisos[:20]
        self.pruebas.append(p)


def casi(a, b, tol) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol
