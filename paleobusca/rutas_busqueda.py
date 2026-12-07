"""Interfaz de busqueda y resultados.

  /                  portada con la caja de busqueda y la busqueda avanzada
  /buscar            resultados paginados
  /ir/<id_doc>       registra el clic y redirige a la pagina ORIGINAL (url_original de arana.db)
"""

from flask import Blueprint, abort, current_app, redirect, render_template, request

from . import bd
from .buscador import Filtros

bp = Blueprint("busqueda", __name__)

OPCIONES_POR_PAGINA = (10, 20, 50)


def _buscador():
    return current_app.config["BUSCADOR"]


def _entero(nombre, defecto, minimo=1):
    try:
        return max(minimo, int(request.args.get(nombre, defecto)))
    except ValueError:
        return defecto


def _formulario():
    """Lee los parametros de la URL (GET, para que los resultados se puedan compartir y volver atras)."""
    buscador = _buscador()
    a = request.args
    filtros = Filtros(
        dominio=a.get("dominio", "").strip(),
        tipo=a.get("tipo", "") if a.get("tipo", "") in ("estable", "noticia") else "",
        obligatorios=a.get("obligatorios", "").strip(),
        excluidos=a.get("excluidos", "").strip(),
    )
    por_pagina = _entero("n", buscador.conf.resultados_por_pagina)
    if por_pagina not in OPCIONES_POR_PAGINA:
        por_pagina = buscador.conf.resultados_por_pagina
    return {
        "q": a.get("q", "").strip(),
        "perfil": buscador.perfil_valido(a.get("perfil", "")),
        "filtros": filtros,
        "por_pagina": por_pagina,
        "pagina": _entero("pagina", 1),
        # expandir=0 en la URL desactiva la expansion con el tesauro (para comparar con y sin)
        "expandir": a.get("expandir", "1") != "0",
    }


def _contexto_formulario(form):
    buscador = _buscador()
    return {
        "form": form,
        "perfiles": buscador.conf.perfiles,
        "dominios": buscador.coleccion.dominios.most_common(),
        "opciones_por_pagina": OPCIONES_POR_PAGINA,
    }


@bp.route("/")
def inicio():
    return render_template("inicio.html", **_contexto_formulario(_formulario()))


@bp.route("/buscar")
def buscar():
    form = _formulario()
    if not form["q"] and not form["filtros"].obligatorios:
        return redirect("/")
    buscador = _buscador()
    respuesta = buscador.buscar(form["q"], form["perfil"], form["filtros"], form["expandir"])

    # Se registra solo la primera pagina, para no contar dos veces la misma busqueda.
    # Las paginas siguientes heredan el id por la URL (parametro b), y los clics lo usan.
    if form["pagina"] == 1 or not request.args.get("b"):
        id_busqueda = bd.registrar_busqueda(respuesta, modo="busqueda")
    else:
        id_busqueda = _entero("b", 0)

    total_paginas = max(1, -(-respuesta.total // form["por_pagina"]))
    pagina = min(form["pagina"], total_paginas)
    desde = (pagina - 1) * form["por_pagina"]
    resultados = buscador.resultados(respuesta, desde, form["por_pagina"])

    return render_template(
        "resultados.html",
        respuesta=respuesta,
        resultados=resultados,
        id_busqueda=id_busqueda,
        pagina=pagina,
        total_paginas=total_paginas,
        desde=desde,
        peso_expansion=buscador.conf.peso_expansion,
        sugerencia=buscador.sugerencia(form["q"]),
        **_contexto_formulario(form),
    )


@bp.route("/ir/<int:id_doc>")
def ir(id_doc):
    doc = _buscador().coleccion.documento(id_doc)
    if not doc or not doc["url_original"]:
        abort(404)
    id_busqueda = _entero("b", 0, minimo=0) or None
    bd.registrar_clic(id_busqueda, id_doc, _entero("p", 0, minimo=0))
    return redirect(doc["url_original"])
