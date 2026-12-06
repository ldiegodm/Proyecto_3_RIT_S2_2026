"""Base SQLite propia de la aplicacion (instancia/paleobusca.db). El esquema esta en esquema.sql
y su significado en CONTRATO.md. Una conexion por peticion, guardada en flask.g."""

import sqlite3
from datetime import datetime
from pathlib import Path

from flask import current_app, g

ESQUEMA = Path(__file__).with_name("esquema.sql")


def ahora():
    return datetime.now().isoformat(timespec="seconds")


def crear(ruta):
    """Crea la carpeta y las tablas si no existen (CREATE TABLE IF NOT EXISTS)."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(ruta) as con:
        con.executescript(ESQUEMA.read_text(encoding="utf-8"))


def obtener():
    """Conexion de la peticion actual. Las filas se pueden leer por nombre: fila["texto"]."""
    if "bd" not in g:
        g.bd = sqlite3.connect(current_app.config["BD_APLICACION"])
        g.bd.row_factory = sqlite3.Row
        g.bd.execute("PRAGMA foreign_keys = ON")
    return g.bd


def cerrar(_=None):
    bd = g.pop("bd", None)
    if bd is not None:
        bd.close()


def registrar_busqueda(respuesta, modo="busqueda"):
    """Guarda una busqueda (para las estadisticas de uso) y devuelve su id."""
    bd = obtener()
    cur = bd.execute(
        "INSERT INTO busquedas (texto, terminos, perfil, filtros, num_resultados, tiempo_ms, modo, fecha)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (respuesta.texto, respuesta.terminos_texto, respuesta.perfil, respuesta.filtros.como_json(),
         respuesta.total, round(respuesta.tiempo_ms, 2), modo, ahora()))
    bd.commit()
    return cur.lastrowid


def registrar_clic(id_busqueda, id_doc, posicion):
    bd = obtener()
    bd.execute("INSERT INTO clics (id_busqueda, id_doc, posicion, fecha) VALUES (?, ?, ?, ?)",
               (id_busqueda, id_doc, posicion, ahora()))
    bd.commit()
