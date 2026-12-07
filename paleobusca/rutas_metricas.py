"""Pagina de metricas (Blueprint `metricas`, prefijo /metricas).

  /metricas                     cifras, graficos (Chart.js) y tablas; ?k= cambia el corte
  /metricas/datos.json          los mismos datos en JSON
  /metricas/exportar/<t>.csv    juicios, metricas_por_consulta, metricas_resumen, curvas o uso

Las metricas se calculan en calculo.py a partir de los juicios (ver docs/seccion_evaluacion_metricas.md).
"""

from flask import Blueprint, Response, abort, current_app, jsonify, render_template, request

from . import bd
from .calculo import calcular
from .exportar import a_csv, exportar_tabla

bp = Blueprint("metricas", __name__, url_prefix="/metricas")


def _k():
    """Corte de las metricas: el k de [evaluacion] o el de la URL, hasta la profundidad guardada."""
    conf = current_app.config["CONF_EVALUACION"]
    defecto = conf.k
    try:
        return max(1, min(conf.profundidad, int(request.args.get("k", defecto))))
    except ValueError:
        return defecto


@bp.get("")
def inicio():
    return render_template("metricas/inicio.html", d=calcular(bd.obtener(), _k()),
                           profundidad=current_app.config["CONF_EVALUACION"].profundidad)


@bp.get("/datos.json")
def datos_json():
    return jsonify(calcular(bd.obtener(), _k()))


@bp.get("/exportar/<nombre>.csv")
def exportar(nombre):
    filas, columnas = exportar_tabla(bd.obtener(), nombre, _k())
    if filas is None:
        abort(404)
    return Response(a_csv(filas, columnas), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={nombre}.csv"})
