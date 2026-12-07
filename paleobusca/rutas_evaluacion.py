"""Modo de evaluacion (Blueprint `evaluacion`, prefijo /evaluar), separado de la busqueda simple.

  /evaluar                 eleccion del evaluador y de la consulta de prueba
  /evaluar/evaluador       (POST) nombre o alias de la persona, guardado en la sesion
  /evaluar/consulta        (POST) crea la consulta (una por perfil) y su ranking
  /evaluar/<id>            (GET) pagina de juicios; (POST) guarda los juicios

Flujo (ver docs/seccion_evaluacion_metricas.md):
- La persona escribe su nombre (queda como `evaluador` en cada juicio) y elige una consulta de prueba
  de Marlon (consultas_prueba.csv) o escribe otra con su necesidad de informacion.
- Se buscan con el mismo Buscador de la aplicacion todos los perfiles de [evaluacion] (pooling, como
  TREC): se juntan los primeros k de cada perfil, sin repetir, y se muestran en un orden aleatorio
  fijo, sin puntaje ni perfil, para que el evaluador no sepa de que sistema viene cada resultado ni en
  que lugar quedo (sesgo de posicion, Joachims et al., 2005). Cada juicio se guarda en todas las
  consultas (perfiles) donde salio ese documento, con su posicion en cada una.
- Se juzga contra la necesidad de informacion, no contra las palabras (Manning et al., 2008, sec. 8.1).
"""

import os
import random
import secrets
from pathlib import Path

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request, session,
                   url_for)
from markupsafe import Markup

from . import bd
from . import evaluacion as ev
from .buscador import Filtros

bp = Blueprint("evaluacion", __name__, url_prefix="/evaluar")

TODOS = "todos"


@bp.record_once
def _configurar(estado):
    """La sesion guarda el nombre del evaluador, asi que la aplicacion necesita una clave secreta.
    Se toma de PALEOBUSCA_CLAVE o de instancia/clave_secreta (se crea la primera vez), para que el
    nombre no se pierda al reiniciar la aplicacion."""
    app = estado.app
    if app.secret_key:
        return
    clave = os.environ.get("PALEOBUSCA_CLAVE")
    if not clave:
        archivo = Path(app.config["BD_APLICACION"]).parent / "clave_secreta"
        if not archivo.is_file():
            archivo.parent.mkdir(parents=True, exist_ok=True)
            archivo.write_text(secrets.token_hex(32), encoding="ascii")
        clave = archivo.read_text(encoding="ascii").strip()
    app.secret_key = clave


def _conf():
    return current_app.config["CONF_EVALUACION"]


def consultas_prueba():
    return ev.cargar_consultas_prueba(_conf().ruta_consultas())


@bp.app_template_filter("html_guardado")
def _html_guardado(valor):
    """El fragmento se guarda como el HTML que arma fragmentos.py (texto escapado + <mark>)."""
    return Markup(valor or "")


# ------------------------------------------------------------------ vistas

@bp.get("")
def inicio():
    conf = _conf()
    con = bd.obtener()
    evaluador = session.get("evaluador")
    grupos = {}
    for c in ev.todas_las_consultas(con):
        gr = grupos.setdefault(c["texto"], {"texto": c["texto"], "necesidad": c["necesidad"], "id": c["id"],
                                            "perfiles": []})
        gr["perfiles"].append(c["perfil"])
    conteo = {f[0]: (f[1], f[2]) for f in con.execute(
        "SELECT c.texto, COUNT(DISTINCT j.id_doc || '|' || j.evaluador), COUNT(DISTINCT j.evaluador) "
        "FROM juicios j JOIN consultas c ON c.id = j.id_consulta GROUP BY c.texto")}
    for gr in grupos.values():
        gr["juicios"], gr["evaluadores"] = conteo.get(gr["texto"], (0, 0))
        gr["mios"] = len(ev.juicios_de(con, gr["texto"], evaluador)) if evaluador else 0
    prueba = consultas_prueba()
    for p in prueba:
        gr = grupos.get(p["texto"])
        p["id"] = gr["id"] if gr else None
        p["mios"] = gr["mios"] if gr else 0
    ruta = conf.ruta_consultas()
    return render_template("evaluacion/inicio.html", prueba=prueba, grupos=list(grupos.values()),
                           perfiles=conf.perfiles, todos=TODOS, k=conf.k,
                           archivo_prueba=ruta.name if ruta else None,
                           es_ejemplo=ruta is not None and ruta == conf.consultas_ejemplo)


@bp.post("/evaluador")
def fijar_evaluador():
    nombre = " ".join(request.form.get("evaluador", "").split())[:60]
    if nombre:
        session["evaluador"] = nombre
    else:
        session.pop("evaluador", None)
    siguiente = request.form.get("siguiente", "")
    # solo rutas internas, para no redirigir a otro sitio
    if not siguiente.startswith("/") or siguiente.startswith("//"):
        siguiente = url_for("evaluacion.inicio")
    return redirect(siguiente)


def _crear(texto, necesidad, perfil):
    """Busca el texto con un perfil, registra la busqueda (modo evaluacion) y guarda el ranking."""
    conf = _conf()
    buscador = current_app.config["BUSCADOR"]
    respuesta = buscador.buscar(texto, perfil, Filtros(), expandir=conf.expandir)
    bd.registrar_busqueda(respuesta, modo="evaluacion")
    mostrados = buscador.resultados(respuesta, desde=0, cuantos=conf.k)
    filas = [dict(r) for r in mostrados]
    for id_doc, puntaje in respuesta.ranking[len(filas):conf.profundidad]:
        filas.append({"id_doc": id_doc, "puntaje": puntaje})
    for f in filas[:conf.k]:
        f["dominio"] = f.get("host") or f.get("dominio") or ""
    return ev.crear_consulta(bd.obtener(), texto, necesidad, perfil, filas)


@bp.post("/consulta")
def nueva_consulta():
    conf = _conf()
    texto = ev.normalizar_texto(request.form.get("texto", ""))
    necesidad = request.form.get("necesidad", "").strip()
    perfil = request.form.get("perfil", TODOS)
    if not texto:
        flash("Escriba una consulta.", "error")
        return redirect(url_for("evaluacion.inicio"))
    if not necesidad:
        necesidad = next((p["necesidad"] for p in consultas_prueba() if p["texto"] == texto), "")
    perfiles = conf.perfiles if perfil == TODOS else [perfil]
    if any(p not in conf.perfiles for p in perfiles):
        abort(400, "perfil desconocido")
    return redirect(url_for("evaluacion.juzgar", id_consulta=_grupo(texto, necesidad, perfiles)))


def _grupo(texto, necesidad, perfiles):
    """Id de la primera consulta del grupo; crea las que falten (una por perfil)."""
    con = bd.obtener()
    primero = None
    for p in perfiles:
        c = ev.buscar_consulta(con, texto, p)
        id_c = c["id"] if c else _crear(texto, necesidad, p)
        primero = primero or id_c
    return primero


@bp.get("/<int:id_consulta>")
def juzgar(id_consulta):
    con = bd.obtener()
    c = ev.consulta(con, id_consulta)
    if c is None:
        abort(404)
    grupo = ev.consultas_del_grupo(con, c["texto"])
    documentos = {}
    for cg in grupo:
        for r in ev.resultados_mostrados(con, cg["id"], _conf().k):
            documentos.setdefault(r["id_doc"], r)
    lista = list(documentos.values())
    if len(grupo) > 1:
        # orden aleatorio, pero el mismo para todos los evaluadores de esta consulta
        random.Random(c["texto"]).shuffle(lista)
    evaluador = session.get("evaluador")
    previos = ev.juicios_de(con, c["texto"], evaluador) if evaluador else {}
    necesidad = next((cg["necesidad"] for cg in grupo if cg["necesidad"]), "")
    return render_template("evaluacion/juzgar.html", consulta=c, necesidad=necesidad, lista=lista,
                           previos=previos, perfiles=[cg["perfil"] for cg in grupo])


@bp.post("/<int:id_consulta>")
def guardar(id_consulta):
    con = bd.obtener()
    c = ev.consulta(con, id_consulta)
    if c is None:
        abort(404)
    evaluador = session.get("evaluador")
    if not evaluador:
        flash("Antes de juzgar, escriba su nombre.", "error")
        return redirect(url_for("evaluacion.juzgar", id_consulta=id_consulta))
    relevancia = {}
    for clave, valor in request.form.items():
        if clave.startswith("rel_") and clave[4:].isdigit() and valor in ("0", "1"):
            relevancia[int(clave[4:])] = int(valor)
    ev.guardar_juicios(con, c["texto"], evaluador, relevancia)
    flash(f"Se guardaron {len(relevancia)} juicios. ¡Gracias!", "ok")
    if request.form.get("accion") == "siguiente":
        siguiente = _siguiente_pendiente(evaluador, c["texto"])
        if siguiente:
            return redirect(url_for("evaluacion.juzgar", id_consulta=siguiente))
        flash("No quedan consultas pendientes para usted.", "ok")
        return redirect(url_for("evaluacion.inicio"))
    return redirect(url_for("evaluacion.juzgar", id_consulta=id_consulta))


def _siguiente_pendiente(evaluador, actual):
    """Primera consulta que este evaluador no ha juzgado: primero las de prueba, en el orden del CSV
    (se crean si nadie las habia abierto), y despues las que escribieron otras personas."""
    con = bd.obtener()
    prueba = consultas_prueba()
    todas = ev.todas_las_consultas(con)
    for t in dict.fromkeys([p["texto"] for p in prueba] + [x["texto"] for x in todas]):
        if t == actual or ev.juicios_de(con, t, evaluador):
            continue
        ids = [x["id"] for x in todas if x["texto"] == t]
        if ids:
            return ids[0]
        necesidad = next(p["necesidad"] for p in prueba if p["texto"] == t)
        return _grupo(t, necesidad, _conf().perfiles)
    return None
