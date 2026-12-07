"""Acceso de solo lectura a la coleccion de la arana (arana.db y los .txt del repositorio).

Al arrancar se cargan en memoria los pocos datos que usan los filtros (dominio y tipo de pagina de
los 55 911 documentos, unos pocos MB). El titulo, la URL original y el texto se leen solo para los
resultados que se muestran.
"""

import re
import sqlite3
from collections import Counter
from pathlib import Path

# Paginas de Wikipedia que no son articulos: listas de categorias y discusiones entre editores.
# Tienen muchos terminos del tema (son listas de nombres), pero no responden la necesidad.
RE_NO_ARTICULO = re.compile(r"wikipedia\.org/wiki/(Category|Talk|Wikipedia|Portal|Template|User|Help|File|Draft)"
                            r"(_talk)?:", re.IGNORECASE)

COLUMNAS = ("id", "url_original", "titulo", "dominio", "host", "tipo_pagina",
            "fecha_descarga", "num_palabras", "ruta_archivo_txt")


class Coleccion:
    def __init__(self, ruta_bd):
        self.ruta_bd = Path(ruta_bd)
        self.carpeta = self.ruta_bd.parent
        with self._conectar() as con:
            filas = con.execute("SELECT id, dominio, tipo_pagina, url_original FROM documentos "
                                "WHERE ruta_archivo_txt IS NOT NULL").fetchall()
        self.filtros = {id_doc: (dominio, tipo) for id_doc, dominio, tipo, _ in filas}
        self.no_articulos = {id_doc for id_doc, _, _, url in filas if url and RE_NO_ARTICULO.search(url)}
        self.dominios = Counter(dominio for dominio, _ in self.filtros.values())
        self.tipos = Counter(tipo for _, tipo in self.filtros.values())

    def _conectar(self):
        # mode=ro: la aplicacion nunca escribe en la base de la arana
        return sqlite3.connect(self.ruta_bd.as_uri() + "?mode=ro", uri=True)

    @property
    def num_documentos(self):
        return len(self.filtros)

    def documentos(self, ids):
        """{id: {columna: valor}} para los ids pedidos (los de una pagina de resultados)."""
        if not ids:
            return {}
        marcas = ",".join("?" * len(ids))
        with self._conectar() as con:
            filas = con.execute(f"SELECT {', '.join(COLUMNAS)} FROM documentos WHERE id IN ({marcas})",
                                list(ids)).fetchall()
        return {fila[0]: dict(zip(COLUMNAS, fila)) for fila in filas}

    def documento(self, id_doc):
        return self.documentos([id_doc]).get(id_doc)

    def texto(self, ruta_rel, max_caracteres=300_000):
        """Texto extraido por la arana. Solo se usa para armar el fragmento del resultado; el enlace
        del resultado siempre va a la pagina original (url_original)."""
        try:
            with open(self.carpeta / ruta_rel, encoding="utf-8", errors="replace") as f:
                return f.read(max_caracteres)
        except OSError:
            return ""
