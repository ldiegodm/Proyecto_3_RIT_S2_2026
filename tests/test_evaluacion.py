"""Flujo completo del modo de evaluacion y de las metricas, dentro de la aplicacion real
(crear_app) pero con un buscador falso de dos perfiles, para no cargar los indices."""

import csv
import io
import sqlite3

import pytest
from markupsafe import Markup

from paleobusca import crear_app
from paleobusca import evaluacion as ev
from paleobusca.buscador import Respuesta
from paleobusca.calculo import calcular

CONF = """
[coleccion]
base_datos = no_se_usa.db
[indices]
carpeta = indices
codificacion = vbyte
perfiles = a, b
predeterminado = a
[normalizacion]
carpeta_perfiles = perfiles
[aplicacion]
base_datos = instancia/paleobusca.db
resultados_por_pagina = 10
ancho_fragmento = 32
factor_no_articulos = 0.5
[expansion]
archivos =
peso = 0.5
[correccion]
perfil_diccionario = a
df_minimo = 3
[evaluacion]
consultas_prueba = prueba.csv
k = 5
profundidad = 8
"""


class ColeccionFalsa:
    num_documentos = 10
    dominios = {}


class BuscadorFalso:
    # perfil a: 1..7 ; perfil b: 3, 9, 1, 8, 7, 2  (en los 5 primeros comparten 1 y 3)
    LISTAS = {"a": [1, 2, 3, 4, 5, 6, 7], "b": [3, 9, 1, 8, 7, 2]}
    coleccion = ColeccionFalsa()

    def __init__(self):
        self.llamadas = []

    def buscar(self, texto, perfil=None, filtros=None, expandir=True):
        self.llamadas.append((texto, perfil, expandir))
        ranking = [(d, 1.0 / (i + 1)) for i, d in enumerate(self.LISTAS[perfil])]
        return Respuesta(texto, perfil, filtros, [], ranking, 1.5)

    def resultados(self, respuesta, desde=0, cuantos=10, con_fragmento=True):
        return [{"posicion": i, "id_doc": d, "puntaje": p, "titulo": f"Doc {d}", "url": f"https://x.org/{d}",
                 "dominio": "x.org", "host": "www.x.org", "fragmento": Markup(f"texto <mark>{d}</mark>")}
                for i, (d, p) in enumerate(respuesta.ranking[desde:desde + cuantos], desde + 1)]

    def sugerencia(self, texto):
        return None


@pytest.fixture
def entorno(tmp_path):
    (tmp_path / "paleobusca.conf").write_text(CONF, encoding="utf-8")
    (tmp_path / "prueba.csv").write_text("texto,necesidad\nT Rex Teeth,Dientes de T. rex\nsegunda,Otra\n",
                                         encoding="utf-8")
    buscador = BuscadorFalso()
    app = crear_app(tmp_path / "paleobusca.conf", buscador=buscador)
    app.config["TESTING"] = True
    with app.test_client() as cliente:
        yield cliente, tmp_path / "instancia" / "paleobusca.db", buscador


def conectar(ruta):
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    return con


def juzgar(cliente, id_consulta, relevantes, todos, accion="guardar"):
    datos = {f"rel_{d}": "1" if d in relevantes else "0" for d in todos}
    datos["accion"] = accion
    return cliente.post(f"/evaluar/{id_consulta}", data=datos)


def test_flujo_completo(entorno):
    cliente, ruta_bd, buscador = entorno
    inicio = cliente.get("/evaluar")
    assert inicio.status_code == 200
    html = inicio.get_data(as_text=True)
    assert 'href="/evaluar"' in html and 'href="/metricas"' in html     # el menu muestra las dos secciones
    cliente.post("/evaluar/evaluador", data={"evaluador": "Ana"})
    assert "t rex teeth" in cliente.get("/evaluar").get_data(as_text=True)   # consulta de prueba del CSV

    r = cliente.post("/evaluar/consulta", data={"texto": "t rex   TEETH", "perfil": "todos"})
    assert r.status_code == 302
    id_c = int(r.headers["Location"].rsplit("/", 1)[1])
    assert buscador.llamadas == [("t rex teeth", "a", True), ("t rex teeth", "b", True)]

    pagina = cliente.get(f"/evaluar/{id_c}").get_data(as_text=True)
    assert "Dientes de T. rex" in pagina          # necesidad tomada del CSV de prueba
    assert "Evaluando como" in pagina and "Ana" in pagina
    for d in (1, 2, 3, 4, 5, 9, 8, 7):            # union sin repetir de los 5 primeros de cada perfil
        assert f'name="rel_{d}"' in pagina
    assert 'name="rel_6"' not in pagina           # el 6 esta en la posicion 6 de a: no se muestra
    assert "<mark>3</mark>" in pagina             # fragmento resaltado, sin escapar dos veces
    assert "coseno" not in pagina.lower()         # el evaluador no ve el puntaje

    con = conectar(ruta_bd)
    # las busquedas del modo de evaluacion quedan registradas con modo="evaluacion" (contrato)
    assert [tuple(f) for f in con.execute("SELECT perfil, modo FROM busquedas ORDER BY id")] == [
        ("a", "evaluacion"), ("b", "evaluacion")]
    # se guarda el ranking hasta la profundidad (8), con datos de presentacion solo en los k = 5 primeros
    assert con.execute("SELECT COUNT(*) FROM resultados WHERE id_consulta = ?", (id_c,)).fetchone()[0] == 7
    assert con.execute("SELECT titulo FROM resultados WHERE id_consulta = ? AND posicion = 6",
                       (id_c,)).fetchone()[0] == ""

    juzgar(cliente, id_c, relevantes={1, 3, 9}, todos=[1, 2, 3, 4, 5, 9, 8, 7])

    consultas = ev.todas_las_consultas(con)
    assert [(c["texto"], c["perfil"]) for c in consultas] == [("t rex teeth", "a"), ("t rex teeth", "b")]
    filas = con.execute("SELECT c.perfil, j.id_doc, j.posicion, j.relevante FROM juicios j "
                        "JOIN consultas c ON c.id = j.id_consulta ORDER BY c.perfil, j.posicion").fetchall()
    # cada juicio se escribe en cada perfil donde salio el documento (hasta la profundidad guardada),
    # con su posicion en ese perfil: el 7 salio 5.o en b y 7.o en a; el 2, 2.o en a y 6.o en b
    assert [tuple(f) for f in filas] == [
        ("a", 1, 1, 1), ("a", 2, 2, 0), ("a", 3, 3, 1), ("a", 4, 4, 0), ("a", 5, 5, 0), ("a", 7, 7, 0),
        ("b", 3, 1, 1), ("b", 9, 2, 1), ("b", 1, 3, 1), ("b", 8, 4, 0), ("b", 7, 5, 0), ("b", 2, 6, 0)]

    d = calcular(con, k=5)
    a = next(f for f in d["por_consulta"] if f["perfil"] == "a")
    b = next(f for f in d["por_consulta"] if f["perfil"] == "b")
    assert a["R"] == b["R"] == 3                  # pooling: {1, 3, 9}
    assert a["p_k"] == pytest.approx(2 / 5)
    assert a["ap"] == pytest.approx((1 + 2 / 3) / 3)
    assert b["ap"] == pytest.approx(1.0)
    assert a["recall"] == pytest.approx(2 / 3)
    assert b["rr"] == 1.0

    # segundo evaluador, que no esta de acuerdo en el doc 9
    cliente.post("/evaluar/evaluador", data={"evaluador": "Beto"})
    juzgar(cliente, id_c, relevantes={1, 3}, todos=[1, 2, 3, 4, 5, 9, 8, 7])
    d = calcular(con, k=5)
    assert d["uso"]["evaluadores"] == 2
    assert d["uso"]["juicios"] == 16
    assert d["uso"]["acuerdo"]["acuerdo_observado"] == pytest.approx(7 / 8)
    # empate en el doc 9 (1 a 1) -> relevante
    assert next(f for f in d["por_consulta"] if f["perfil"] == "a")["R"] == 3
    con.close()

    metricas = cliente.get("/metricas")
    assert metricas.status_code == 200
    assert "chart.umd.min.js" in metricas.get_data(as_text=True)    # Chart.js servido por la aplicacion
    assert cliente.get("/metricas?k=3").status_code == 200
    assert cliente.get("/metricas/datos.json").get_json()["k"] == 5
    assert cliente.get("/metricas/datos.json?k=500").get_json()["k"] == 8   # no pasa de la profundidad
    for nombre in ("juicios", "metricas_por_consulta", "metricas_resumen", "curvas", "uso"):
        r = cliente.get(f"/metricas/exportar/{nombre}.csv")
        assert r.status_code == 200 and r.mimetype == "text/csv"
        assert list(csv.reader(io.StringIO(r.get_data(as_text=True))))[0]
    assert cliente.get("/metricas/exportar/otra.csv").status_code == 404


def test_siguiente_crea_la_proxima_consulta_de_prueba(entorno):
    cliente, ruta_bd, buscador = entorno
    cliente.post("/evaluar/evaluador", data={"evaluador": "Ana"})
    r = cliente.post("/evaluar/consulta", data={"texto": "t rex teeth", "perfil": "todos"})
    id_c = int(r.headers["Location"].rsplit("/", 1)[1])
    r = juzgar(cliente, id_c, {1}, [1, 2], accion="siguiente")
    id_sig = int(r.headers["Location"].rsplit("/", 1)[1])
    con = conectar(ruta_bd)
    assert ev.consulta(con, id_sig)["texto"] == "segunda"
    assert ev.consulta(con, id_sig)["necesidad"] == "Otra"
    con.close()


def test_cambiar_de_opinion_reemplaza(entorno):
    cliente, ruta_bd, _ = entorno
    cliente.post("/evaluar/evaluador", data={"evaluador": "Ana"})
    r = cliente.post("/evaluar/consulta", data={"texto": "x", "perfil": "a"})
    id_c = int(r.headers["Location"].rsplit("/", 1)[1])
    juzgar(cliente, id_c, {1}, [1])
    juzgar(cliente, id_c, set(), [1])
    con = conectar(ruta_bd)
    assert [tuple(f) for f in con.execute("SELECT relevante FROM juicios")] == [(0,)]
    con.close()


def test_sin_nombre_no_guarda(entorno):
    cliente, ruta_bd, _ = entorno
    r = cliente.post("/evaluar/consulta", data={"texto": "x", "perfil": "a"})
    id_c = int(r.headers["Location"].rsplit("/", 1)[1])
    juzgar(cliente, id_c, {1}, [1])
    con = conectar(ruta_bd)
    assert con.execute("SELECT COUNT(*) FROM juicios").fetchone()[0] == 0
    con.close()


def test_redireccion_solo_interna(entorno):
    cliente, _, _ = entorno
    r = cliente.post("/evaluar/evaluador", data={"evaluador": "Ana", "siguiente": "https://otro.sitio/"})
    assert r.headers["Location"].endswith("/evaluar")


def test_metricas_vacias(entorno):
    cliente, _, _ = entorno
    assert "Todavía no hay consultas" in cliente.get("/metricas").get_data(as_text=True)


def test_uso_del_buscador(entorno):
    cliente, ruta_bd, _ = entorno
    assert "Todavía no hay búsquedas" in cliente.get("/metricas").get_data(as_text=True)
    con = conectar(ruta_bd)
    filas = [  # texto, perfil, filtros, resultados, modo
        ("T Rex teeth", "a", '{"expansion": ["tyrannosaurus"]}', 40, "busqueda"),
        ("t rex  TEETH", "a", '{"dominio": "nhm.ac.uk"}', 5, "busqueda"),
        ("xyzzy", "b", '{"sin_expansion": true}', 0, "busqueda"),
        ("de la evaluacion", "a", "{}", 9, "evaluacion"),      # no cuenta: es del modo de evaluacion
    ]
    for texto, perfil, filtros, total, modo in filas:
        con.execute("INSERT INTO busquedas (texto, terminos, perfil, filtros, num_resultados, tiempo_ms, modo, fecha)"
                    " VALUES (?, '', ?, ?, ?, 2.0, ?, '2026-12-07')", (texto, perfil, filtros, total, modo))
    for id_b, pos in ((1, 1), (1, 3), (2, 15), (4, 1)):
        con.execute("INSERT INTO clics (id_busqueda, id_doc, posicion, fecha) VALUES (?, 1, ?, '2026-12-07')", (id_b, pos))
    con.commit()
    b = calcular(con)["uso_busqueda"]
    con.close()
    assert b["busquedas"] == 3 and b["consultas_distintas"] == 2
    assert b["mas_frecuentes"][0] == ("t rex teeth", 2)
    assert round(b["sin_resultados_pct"]) == 33 and round(b["avanzada_pct"]) == 33
    assert round(b["con_expansion_pct"]) == 33 and round(b["sin_expansion_pct"]) == 33
    assert b["clics"] == 3 and round(b["con_clic_pct"]) == 67
    assert b["posicion_promedio"] == (1 + 3 + 15) / 3
    assert dict(b["clics_por_posicion"])[11] == 1             # la posicion 15 va a "11 o mas"
    html = cliente.get("/metricas").get_data(as_text=True)
    assert "Uso del buscador" in html and "t rex teeth" in html
