"""PaleoBusca: aplicacion web de busqueda, evaluacion y metricas (proyecto 3 de RIT).

Cada parte es un Blueprint de Flask:
  * busqueda   (rutas_busqueda.py): /, /buscar, /ir/<id_doc>
  * evaluacion (rutas_evaluacion.py): /evaluar, juicios de relevancia
  * metricas   (rutas_metricas.py): /metricas, graficos y exportacion a CSV

El Buscador (indices, normalizadores y coleccion) se crea una sola vez al arrancar y se comparte
en current_app.config["BUSCADOR"].
"""

from flask import Flask

from . import bd
from .buscador import NOMBRES_PERFIL, Buscador
from .configuracion import CONF_PREDETERMINADA, Configuracion
from .evaluacion import ConfigEvaluacion


MENU = [
    ("Buscar", "busqueda.inicio"),
    ("Evaluar", "evaluacion.inicio"),
    ("Métricas", "metricas.inicio"),
]


def crear_app(ruta_conf=CONF_PREDETERMINADA, buscador=None):
    """buscador: solo para las pruebas (tests/), que usan uno falso en vez de cargar los indices."""
    conf = Configuracion.desde_archivo(ruta_conf)
    app = Flask(__name__)
    app.config["CONF"] = conf
    app.config["CONF_EVALUACION"] = ConfigEvaluacion.desde_archivo(ruta_conf, conf.perfiles)
    app.config["BUSCADOR"] = buscador or Buscador(conf)
    app.config["BD_APLICACION"] = str(conf.base_aplicacion)
    bd.crear(conf.base_aplicacion)
    app.teardown_appcontext(bd.cerrar)

    @app.template_filter("miles")
    def miles(n):
        """1234567 -> '1 234 567' (espacio fino, como en el documento)."""
        return f"{n:,}".replace(",", " ")

    @app.context_processor
    def globales():
        # El menu muestra solo las secciones que ya estan registradas. Evaluacion y metricas deben
        # llamar a su vista principal "inicio" dentro de sus Blueprints (ver CONTRATO.md).
        menu = [(nombre, endpoint) for nombre, endpoint in MENU if endpoint in app.view_functions]
        return {"NOMBRES_PERFIL": NOMBRES_PERFIL,
                "PERFIL_PREDETERMINADO": conf.perfil_predeterminado,
                "NUM_DOCUMENTOS": app.config["BUSCADOR"].coleccion.num_documentos,
                "MENU": menu}

    from .rutas_busqueda import bp as bp_busqueda
    from .rutas_evaluacion import bp as bp_evaluacion
    from .rutas_metricas import bp as bp_metricas
    app.register_blueprint(bp_busqueda)
    app.register_blueprint(bp_evaluacion)
    app.register_blueprint(bp_metricas)
    return app
