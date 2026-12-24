"""Subvenciones: resúmenes, comprobaciones y reparto en ficheros (y la operación inversa)."""
from __future__ import annotations

from ..fuentes.subvenciones import BDNS_TOP_MOTIVOS
from ..informe import Informe, casi
from ..nif import tipo_nif
from ..utiles import clean, r2

BDNS_TOP = 100  # beneficiarios por año en el fichero principal; la lista completa va aparte
SIN_CLASIFICAR = "Sin clasificar (convocatorias pequeñas)"


def nombre_lista_subvenciones(anio: str) -> str:
    return f"subvenciones-{anio}.json"


def nombre_motivos_subvenciones(anio: str) -> str:
    return f"subvenciones-motivos-{anio}.json"


def procedimiento(tipo: str | None) -> str:
    """«Concesión directa - instrumental» → «Concesión directa»."""
    return clean((tipo or "").split(" - ")[0]) or "Sin información"


def resumen_beneficiarios(benef: list[list]) -> dict:
    por_tipo: dict[str, list] = {}
    for nif, _, imp in benef:
        t = por_tipo.setdefault(tipo_nif(nif), [0, 0.0])
        t[0] += 1
        t[1] += imp
    total = sum(b[2] for b in benef)
    return {
        "beneficiarios": len(benef),
        "total": r2(total),
        "minimo": benef[-1][2] if benef else None,
        "por_tipo": {k: [v[0], r2(v[1])] for k, v in sorted(por_tipo.items(), key=lambda kv: -kv[1][1])},
        "top": benef[:BDNS_TOP],
    }


def resumen_motivos(motivos: dict, convocatorias: dict, total_anio: float) -> dict:
    """Para qué se dieron las ayudas de los beneficiarios consultados: sumas por finalidad, etc."""
    sumas = {k: {} for k in ("por_finalidad", "por_instrumento", "por_administracion", "por_procedimiento")}
    conv: dict[str, list] = {}
    mrr = importe = 0.0
    for b in motivos.values():
        for num, instr, eur, _ in b["c"]:
            c = convocatorias.get(num) or {}
            importe += eur
            sin = SIN_CLASIFICAR if c.get("detalle") is False else "Sin información"
            for k, v in (("por_finalidad", c.get("finalidad") or sin), ("por_instrumento", instr),
                         ("por_administracion", (c.get("organo") or [""])[0] or "Sin información"),
                         ("por_procedimiento", procedimiento(c.get("tipo")) if c.get("tipo") else sin)):
                sumas[k][v] = sumas[k].get(v, 0) + eur
            if c.get("mrr"):
                mrr += eur
            x = conv.setdefault(num, [num, 0.0, set()])
            x[1] += eur
    for nif, b in motivos.items():
        for num, *_ in b["c"]:
            conv[num][2].add(nif)
    top = sorted(conv.values(), key=lambda x: -x[1])[:30]
    return {
        "beneficiarios": len(motivos),
        # Puestos de la lista del año cuyo desglose se consulta (la web solo ofrece el desglose para ellos).
        "puestos": BDNS_TOP_MOTIVOS,
        "importe": r2(importe),
        "cobertura": round(importe / total_anio, 4) if total_anio else None,
        **{k: {n: r2(v) for n, v in sorted(s.items(), key=lambda kv: -kv[1])} for k, s in sumas.items()},
        "mrr": r2(mrr),
        "convocatorias": [[n, (convocatorias.get(n) or {}).get("titulo", ""), r2(e), len(s)] for n, e, s in top],
    }


def partir_subvenciones(obj: dict) -> dict[str, dict]:
    """El JSON completo → fichero principal (resúmenes), una lista completa por año y,
    por año, las concesiones de los mayores beneficiarios agrupadas por convocatoria."""
    principal = {k: v for k, v in obj.items() if k not in ("grandes", "motivos", "convocatorias")}
    principal["grandes"] = {}
    ficheros = {}
    convs = obj.get("convocatorias", {})
    for a, g in obj["grandes"].items():
        nombre = nombre_lista_subvenciones(a)
        res = resumen_beneficiarios(g["lista"])
        principal["grandes"][a] = {"total_fuente": g["total_fuente"], "lista": nombre, **res}
        ficheros[nombre] = {"anio": int(a), "origen": obj["origen"], "unidad": obj["unidad"],
                            "campos": ["nif", "nombre", "euros"], "beneficiarios": g["lista"]}
        m = obj.get("motivos", {}).get(a)
        if m:
            nm = nombre_motivos_subvenciones(a)
            principal["grandes"][a]["motivos"] = {"fichero": nm, **resumen_motivos(m, convs, res["total"])}
            usadas = sorted({c[0] for b in m.values() for c in b["c"]})
            ficheros[nm] = {"anio": int(a), "origen": obj["origen"],
                            "campos": ["convocatoria", "instrumento", "euros", "concesiones"],
                            "beneficiarios": m, "convocatorias": {k: convs[k] for k in usadas if k in convs}}
    return {"subvenciones.json": principal, **ficheros}


def unir_subvenciones(principal: dict | None, leer) -> dict | None:
    """Inversa de partir_subvenciones, a partir de lo publicado (leer(nombre) → dict | None)."""
    if not principal:
        return None
    obj = {k: v for k, v in principal.items() if k != "grandes"}
    obj["grandes"], motivos, convs = {}, {}, {}
    for a, g in principal.get("grandes", {}).items():
        lista = leer(g.get("lista") or nombre_lista_subvenciones(a))
        if lista:
            obj["grandes"][a] = {"total_fuente": g.get("total_fuente"), "lista": lista["beneficiarios"]}
        m = leer((g.get("motivos") or {}).get("fichero") or nombre_motivos_subvenciones(a))
        if m:
            motivos[a] = m["beneficiarios"]
            convs.update(m.get("convocatorias", {}))
    if motivos:
        obj["motivos"] = motivos
        obj["convocatorias"] = dict(sorted(convs.items()))
    return obj


def comprobar_subvenciones(d: dict, inf: Informe):
    g = d["grandes"]
    fallos = []
    for a, x in g.items():
        if x["total_fuente"] is not None and x["beneficiarios"] != x["total_fuente"]:
            fallos.append(f"{a}: {x['beneficiarios']} beneficiarios, la BDNS declara {x['total_fuente']}")
    inf.prueba("subvenciones", "Están todos los grandes beneficiarios que declara la BDNS", fallos, len(g))
    fallos = []
    for a, x in g.items():
        s = sum(v[1] for v in x["por_tipo"].values())
        n = sum(v[0] for v in x["por_tipo"].values())
        if n != x["beneficiarios"] or not casi(s, x["total"], 1.0):
            fallos.append(f"{a}: tipos {n} / {s:.0f} € ≠ total {x['beneficiarios']} / {x['total']:.0f} €")
        if x["minimo"] is not None and x["minimo"] < d["umbral"]:
            fallos.append(f"{a}: hay beneficiarios por debajo de {d['umbral']} € ({x['minimo']})")
    inf.prueba("subvenciones", "Los tipos de entidad suman el total y nadie queda por debajo del umbral", fallos, len(g))
    fallos = []
    for a, x in d["partidos"].items():
        s = sum(b[2] for b in x["beneficiarios"])
        n = sum(b[3] for b in x["beneficiarios"])
        if n != x["concesiones"] or not casi(s, x["total"], 1.0):
            fallos.append(f"{a}: beneficiarios {n} / {s:.0f} € ≠ {x['concesiones']} / {x['total']:.0f} €")
    inf.prueba("subvenciones", "Las subvenciones a partidos por beneficiario suman el total", fallos, len(d["partidos"]))
    fallos, n = [], 0
    for a, x in g.items():
        m = x.get("motivos")
        if not m:
            continue
        n += 1
        for k in ("por_finalidad", "por_instrumento", "por_administracion", "por_procedimiento"):
            if not casi(sum(m[k].values()), m["importe"], 1.0):
                fallos.append(f"{a}: {k} suma {sum(m[k].values()):.0f} € ≠ {m['importe']:.0f} €")
        if m["cobertura"] is not None and not 0 < m["cobertura"] <= 1.01:
            fallos.append(f"{a}: cobertura {m['cobertura']}")
    if n:
        inf.prueba("subvenciones", "Los motivos (finalidad, instrumento, administración, procedimiento) suman lo consultado", fallos, n)


def describir_parte(parte: str) -> str:
    """Descripción para el catálogo de subvenciones-<parte>.json."""
    if parte.startswith("motivos-"):
        anio = parte.removeprefix("motivos-")
        return f"Concesiones de los mayores beneficiarios de {anio}, agrupadas por convocatoria, con su finalidad (BDNS, IGAE)"
    return f"Lista completa de grandes beneficiarios de {parte} (BDNS, IGAE)"
