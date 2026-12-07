"""Cálculo de todas las métricas a partir de la base de juicios.

Pasos:
1. Votos: por cada consulta (texto) y documento, el juicio 0/1 de cada evaluador. Un evaluador que
   juzgó el mismo documento en el grupo cuenta una sola vez, aunque el documento saliera en varios
   perfiles.
2. Juicio final por mayoría (empate = relevante).
3. R de cada texto = documentos con juicio final relevante, reunidos de todos los perfiles (pooling).
4. Para cada consulta (texto + perfil): su ranking guardado -> lista de relevantes -> métricas.
5. Promedios por perfil. Las consultas sin ningún relevante conocido (R = 0) no entran en los
   promedios, como hace trec_eval, y se informan aparte.
"""

from collections import Counter, defaultdict

from . import evaluacion as ev
from . import metricas as m

NOMBRES = {
    "p_k": "P@{k}",
    "ap": "AP",
    "ndcg": "nDCG@{k}",
    "rr": "RR",
    "recall": "Recall relativo@{k}",
    "rprec": "R-precisión",
}


def calcular(con, k=10, empate=1):
    consultas = ev.todas_las_consultas(con)
    juicios = ev.todos_los_juicios(con)

    votos = defaultdict(dict)        # (texto, id_doc) -> {evaluador: relevante}
    for j in juicios:
        votos[(j["texto"], j["id_doc"])][j["evaluador"]] = j["relevante"]
    final = {clave: m.relevancia_por_mayoria(list(v.values()), empate) for clave, v in votos.items()}
    R = Counter(texto for (texto, _), r in final.items() if r == 1)

    por_consulta = []
    for c in consultas:
        rk = ev.ranking(con, c["id"])
        rel = [final.get((c["texto"], id_doc)) == 1 for _, id_doc, _ in rk]
        juzgados = sum(1 for _, id_doc, _ in rk[:k] if (c["texto"], id_doc) in final)
        r = R[c["texto"]]
        por_consulta.append({
            "id": c["id"], "texto": c["texto"], "necesidad": c["necesidad"], "perfil": c["perfil"],
            "resultados": len(rk), "juzgados_k": juzgados, "cobertura_k": juzgados / min(k, len(rk)) if rk else 0.0,
            "relevantes_k": sum(rel[:k]), "R": r,
            "p_k": m.precision_en(rel, k) if r else None,
            "ap": m.precision_promedio(rel, r),
            "ndcg": m.ndcg_en(rel, k, r),
            "rr": m.rango_reciproco(rel) if r else None,
            "recall": m.recall_en(rel, k, r),
            "rprec": m.r_precision(rel, r),
            "p_en": [m.precision_en(rel, i) for i in range(1, k + 1)] if r else None,
            "curva11": m.curva_11_puntos(rel, r),
        })

    perfiles = sorted({c["perfil"] for c in consultas})
    textos_por_perfil = {p: {c["texto"] for c in por_consulta if c["perfil"] == p and c["R"]} for p in perfiles}
    comunes = set.intersection(*textos_por_perfil.values()) if perfiles else set()

    def resumir(filas):
        filas = [f for f in filas if f["R"]]
        out = {clave: m.promedio(f[clave] for f in filas) for clave in NOMBRES}
        out["consultas"] = len(filas)
        out["p_en"] = [m.promedio(f["p_en"][i] for f in filas) for i in range(k)] if filas else []
        out["curva11"] = [m.promedio(f["curva11"][i] for f in filas) for i in range(11)] if filas else []
        return out

    resumen = {p: resumir([f for f in por_consulta if f["perfil"] == p]) for p in perfiles}
    resumen_comunes = {p: resumir([f for f in por_consulta if f["perfil"] == p and f["texto"] in comunes])
                       for p in perfiles}
    general = resumir(por_consulta)

    # Diferencias entre cada par de perfiles sobre las consultas comunes (AP, P@k y nDCG@k)
    comparaciones = []
    for i, p1 in enumerate(perfiles):
        for p2 in perfiles[i + 1:]:
            fila = {"a": p1, "b": p2, "consultas": len(comunes)}
            for clave in ("ap", "p_k", "ndcg"):
                va = {f["texto"]: f[clave] for f in por_consulta if f["perfil"] == p1 and f["texto"] in comunes}
                vb = {f["texto"]: f[clave] for f in por_consulta if f["perfil"] == p2 and f["texto"] in comunes}
                orden = sorted(comunes)
                xa, xb = [va[t] for t in orden], [vb[t] for t in orden]
                fila[clave] = {"media_a": m.promedio(xa), "media_b": m.promedio(xb),
                               "p": m.prueba_aleatorizacion(xa, xb),
                               "gana_a": sum(x > y for x, y in zip(xa, xb)),
                               "gana_b": sum(y > x for x, y in zip(xa, xb))}
            comparaciones.append(fila)

    return {
        "k": k,
        "perfiles": perfiles,
        "por_consulta": por_consulta,
        "resumen": resumen,
        "resumen_comunes": resumen_comunes,
        "textos_comunes": sorted(comunes),
        "general": general,
        "comparaciones": comparaciones,
        "sin_relevantes": sorted({f["texto"] for f in por_consulta if not f["R"]}),
        "uso": uso(juicios, votos, final),
        "nombres": {clave: nombre.format(k=k) for clave, nombre in NOMBRES.items()},
    }


def uso(juicios, votos, final):
    """Estadísticas de uso del modo de evaluación (para el documento)."""
    unicos = {(j["texto"], j["id_doc"], j["evaluador"]): j for j in juicios}.values()
    por_evaluador = Counter(j["evaluador"] for j in unicos)
    por_dia = Counter(j["fecha"][:10] for j in unicos)
    relevantes = sum(1 for j in unicos if j["relevante"])
    textos_por_evaluador = defaultdict(set)
    for j in unicos:
        textos_por_evaluador[j["evaluador"]].add(j["texto"])
    return {
        "juicios": len(unicos),
        "filas_juicios": len(juicios),
        "evaluadores": len(por_evaluador),
        "consultas_juzgadas": len({j["texto"] for j in unicos}),
        "documentos_juzgados": len(final),
        "relevantes_pct": 100 * relevantes / len(unicos) if unicos else None,
        "documentos_relevantes": sum(1 for r in final.values() if r == 1),
        "por_evaluador": [{"evaluador": e, "juicios": n, "consultas": len(textos_por_evaluador[e])}
                          for e, n in por_evaluador.most_common()],
        "por_dia": sorted(por_dia.items()),
        "acuerdo": m.acuerdo(votos),
    }
