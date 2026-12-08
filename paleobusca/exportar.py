"""Exportacion de juicios y metricas: CSV (pagina /metricas y herramientas/exportar_informe.py) e
informe en Markdown con las tablas listas para el documento."""

import csv
import io

from . import evaluacion as ev
from .calculo import calcular

TABLAS = ["juicios", "metricas_por_consulta", "metricas_resumen", "curvas", "uso"]


def exportar_tabla(con, nombre, k=10):
    """(filas, columnas) de una tabla exportable, o (None, None) si el nombre no existe."""
    if nombre == "juicios":
        filas = ev.todos_los_juicios(con)
        return filas, ["id_consulta", "texto", "perfil", "necesidad", "id_doc", "posicion", "relevante",
                       "evaluador", "fecha"]
    d = calcular(con, k)
    if nombre == "metricas_por_consulta":
        cols = ["id", "texto", "perfil", "resultados", "juzgados_k", "cobertura_k", "relevantes_k", "R",
                "p_k", "ap", "ndcg", "rr", "recall", "rprec"]
        return [{c: f.get(c) for c in cols} for f in d["por_consulta"]], cols
    if nombre == "metricas_resumen":
        cols = ["conjunto", "perfil", "consultas", "p_k", "ap", "ndcg", "rr", "recall", "rprec"]
        filas = [{"conjunto": "todas", "perfil": p, **{c: r.get(c) for c in cols[2:]}} for p, r in d["resumen"].items()]
        filas += [{"conjunto": "comunes", "perfil": p, **{c: r.get(c) for c in cols[2:]}}
                  for p, r in d["resumen_comunes"].items()]
        filas.append({"conjunto": "todas", "perfil": "general", **{c: d["general"].get(c) for c in cols[2:]}})
        return filas, cols
    if nombre == "curvas":
        cols = ["perfil", "curva", "x", "precision"]
        filas = []
        for p, r in d["resumen"].items():
            filas += [{"perfil": p, "curva": "P@k", "x": i + 1, "precision": v} for i, v in enumerate(r["p_en"])]
            filas += [{"perfil": p, "curva": "11 puntos", "x": i / 10, "precision": v}
                      for i, v in enumerate(r["curva11"])]
        return filas, cols
    if nombre == "uso":
        u = d["uso"]
        filas = [{"medida": c, "valor": u[c]} for c in ("juicios", "filas_juicios", "evaluadores",
                                                         "consultas_juzgadas", "documentos_juzgados",
                                                         "documentos_relevantes", "relevantes_pct")]
        filas += [{"medida": f"acuerdo.{c}", "valor": v} for c, v in u["acuerdo"].items()]
        filas += [{"medida": f"evaluador.{e['evaluador']}.juicios", "valor": e["juicios"]} for e in u["por_evaluador"]]
        filas += [{"medida": f"dia.{dia}.juicios", "valor": n} for dia, n in u["por_dia"]]
        b = d["uso_busqueda"]
        filas += [{"medida": f"busqueda.{c}", "valor": v} for c, v in b.items() if not isinstance(v, list)]
        filas += [{"medida": f"busqueda.clics_posicion.{p}", "valor": v} for p, v in b.get("clics_por_posicion", [])]
        filas += [{"medida": f"busqueda.perfil.{p}", "valor": v} for p, v in b.get("por_perfil", [])]
        filas += [{"medida": f"busqueda.consulta.{t}", "valor": v} for t, v in b.get("mas_frecuentes", [])]
        return filas, ["medida", "valor"]
    return None, None


def a_csv(filas, columnas):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=columnas, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for f in filas:
        w.writerow({c: (f"{v:.4f}" if isinstance(v, float) else ("" if v is None else v))
                    for c, v in f.items() if c in columnas})
    return out.getvalue()


def n(v, dec=3):
    return "—" if v is None else f"{v:.{dec}f}"


def informe(d):
    k, nom = d["k"], d["nombres"]
    u = d["uso"]
    lineas = [f"# Evaluación de PaleoBusca: resultados (k = {k})", ""]
    lineas += ["## Resumen por perfil", "",
               f"| Perfil | Consultas | {nom['p_k']} | MAP | {nom['ndcg']} | MRR | {nom['recall']} | R-precisión |",
               "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for p in d["perfiles"]:
        r = d["resumen"][p]
        lineas.append(f"| {p} | {r['consultas']} | {n(r['p_k'])} | {n(r['ap'])} | {n(r['ndcg'])} | {n(r['rr'])} "
                      f"| {n(r['recall'])} | {n(r['rprec'])} |")
    g = d["general"]
    lineas.append(f"| **general** | {g['consultas']} | {n(g['p_k'])} | {n(g['ap'])} | {n(g['ndcg'])} | {n(g['rr'])} "
                  f"| {n(g['recall'])} | {n(g['rprec'])} |")
    if len(d["perfiles"]) > 1:
        lineas += ["", f"Solo las {len(d['textos_comunes'])} consultas evaluadas en todos los perfiles:", "",
                   f"| Perfil | {nom['p_k']} | MAP | {nom['ndcg']} | MRR | {nom['recall']} |", "|---|---:|---:|---:|---:|---:|"]
        for p in d["perfiles"]:
            r = d["resumen_comunes"][p]
            lineas.append(f"| {p} | {n(r['p_k'])} | {n(r['ap'])} | {n(r['ndcg'])} | {n(r['rr'])} | {n(r['recall'])} |")
    for c in d["comparaciones"]:
        lineas += ["", f"Diferencia entre {c['a']} y {c['b']} (prueba de aleatorización pareada, "
                   f"{c['consultas']} consultas comunes):", "",
                   f"| Métrica | {c['a']} | {c['b']} | Gana {c['a']} | Gana {c['b']} | Valor p |",
                   "|---|---:|---:|---:|---:|---:|"]
        for clave, nombre in (("ap", "MAP"), ("p_k", nom["p_k"]), ("ndcg", nom["ndcg"])):
            x = c[clave]
            lineas.append(f"| {nombre} | {n(x['media_a'])} | {n(x['media_b'])} | {x['gana_a']} | {x['gana_b']} "
                          f"| {n(x['p'])} |")
    if d["sin_relevantes"]:
        lineas += ["", "Consultas sin ningún relevante (no entran en los promedios): "
                   + ", ".join(f"`{t}`" for t in d["sin_relevantes"]) + "."]
    lineas += ["", "## Por consulta", "",
               f"| Consulta | Perfil | Juzgados top {k} | R | {nom['p_k']} | AP | {nom['ndcg']} | RR | {nom['recall']} |",
               "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for f in d["por_consulta"]:
        lineas.append(f"| {f['texto']} | {f['perfil']} | {f['juzgados_k']}/{min(k, f['resultados'])} | {f['R']} "
                      f"| {n(f['p_k'])} | {n(f['ap'])} | {n(f['ndcg'])} | {n(f['rr'])} | {n(f['recall'])} |")
    a = u["acuerdo"]
    lineas += ["", "## Estadísticas de uso", "",
               "| Medida | Valor |", "|---|---:|",
               f"| Evaluadores | {u['evaluadores']} |",
               f"| Consultas juzgadas | {u['consultas_juzgadas']} |",
               f"| Juicios (documento × evaluador) | {u['juicios']} |",
               f"| Documentos distintos juzgados | {u['documentos_juzgados']} |",
               f"| Documentos relevantes (por mayoría) | {u['documentos_relevantes']} |",
               f"| Juicios «relevante» | {n(u['relevantes_pct'], 1)} % |",
               f"| Documentos juzgados por 2 o más personas | {a['items_con_varios']} |",
               f"| Acuerdo observado | {n(a['acuerdo_observado'])} |",
               f"| Kappa de Cohen promedio ({a['pares_de_evaluadores']} pares) | {n(a['kappa_promedio'])} |",
               "", "| Evaluador | Juicios | Consultas |", "|---|---:|---:|"]
    lineas += [f"| {e['evaluador']} | {e['juicios']} | {e['consultas']} |" for e in u["por_evaluador"]]
    lineas += ["", "| Día | Juicios |", "|---|---:|"] + [f"| {dia} | {c} |" for dia, c in u["por_dia"]]
    lineas += informe_busqueda(d["uso_busqueda"])
    return "\n".join(lineas) + "\n"


def informe_busqueda(b):
    """Tablas del uso del buscador (busquedas y clics fuera del modo de evaluacion)."""
    lineas = ["", "## Uso del buscador", ""]
    if not b["busquedas"]:
        return lineas + ["Todavía no hay búsquedas registradas fuera del modo de evaluación."]
    lineas += ["| Medida | Valor |", "|---|---:|",
               f"| Búsquedas | {b['busquedas']} |",
               f"| Consultas distintas | {b['consultas_distintas']} |",
               f"| Palabras por consulta (promedio) | {n(b['palabras_promedio'], 1)} |",
               f"| Búsquedas sin resultados | {n(b['sin_resultados_pct'], 1)} % |",
               f"| Con búsqueda avanzada | {n(b['avanzada_pct'], 1)} % |",
               f"| Con sinónimos agregados | {n(b['con_expansion_pct'], 1)} % |",
               f"| Repetidas sin sinónimos | {n(b['sin_expansion_pct'], 1)} % |",
               f"| Tiempo mediano de una consulta | {n(b['tiempo_mediana_ms'], 0)} ms |",
               f"| Clics | {b['clics']} |",
               f"| Búsquedas con algún clic | {n(b['con_clic_pct'], 1)} % |",
               f"| Posición promedio del clic | {n(b['posicion_promedio'], 1)} |",
               "", "| Consulta más frecuente | Veces |", "|---|---:|"]
    lineas += [f"| {t} | {v} |" for t, v in b["mas_frecuentes"]]
    lineas += ["", "| Posición del clic | Clics |", "|---|---:|"]
    lineas += [f"| {p if p <= 10 else '11 o más'} | {v} |" for p, v in b["clics_por_posicion"]]
    lineas += ["", "| Índice | Búsquedas |", "|---|---:|"] + [f"| {p} | {v} |" for p, v in b["por_perfil"]]
    return lineas
