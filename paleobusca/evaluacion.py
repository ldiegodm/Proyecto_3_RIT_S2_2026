"""Datos del modo de evaluacion: consultas de prueba, ranking guardado y juicios de relevancia.

Usa las tablas del contrato (consultas, juicios; ver CONTRATO.md y esquema.sql) y una tabla propia,
`resultados`, con el ranking que devolvio el buscador cuando se creo cada consulta. Hace falta porque
las metricas necesitan saber que documentos salieron aunque nadie los haya juzgado todavia, y porque
asi todos los evaluadores juzgan exactamente la misma lista aunque se reconstruya el indice o cambie
la expansion de la consulta.

Todas las funciones reciben la conexion sqlite3 (con row_factory = sqlite3.Row): en la aplicacion es
bd.obtener(); en herramientas/exportar_informe.py, una conexion propia.
"""

import configparser
import csv
from dataclasses import dataclass
from pathlib import Path

from .bd import ahora


# ------------------------------------------------------------------ configuracion ([evaluacion])

@dataclass
class ConfigEvaluacion:
    consultas_prueba: Path        # CSV de Marlon: texto,necesidad
    consultas_ejemplo: Path       # se usa si el anterior no existe
    k: int                        # resultados de cada perfil que se muestran para juzgar
    profundidad: int              # posiciones del ranking que se guardan para las metricas
    perfiles: list                # perfiles que se juzgan juntos (pooling)
    expandir: bool                # usar la expansion con el tesauro, igual que la busqueda simple

    @classmethod
    def desde_archivo(cls, ruta, perfiles_disponibles):
        ruta = Path(ruta).resolve()
        cp = configparser.ConfigParser(inline_comment_prefixes=None)
        with open(ruta, encoding="utf-8") as f:
            cp.read_file(f)
        s = "evaluacion"
        base = ruta.parent
        perfiles = [p.strip() for p in cp.get(s, "perfiles", fallback="").split(",") if p.strip()]
        perfiles = perfiles or list(perfiles_disponibles)
        faltan = [p for p in perfiles if p not in perfiles_disponibles]
        if faltan:
            raise ValueError(f"{ruta}: [evaluacion] perfiles {faltan} no estan en [indices] perfiles")
        k = cp.getint(s, "k", fallback=10)
        return cls(
            consultas_prueba=(base / cp.get(s, "consultas_prueba", fallback="consultas_prueba.csv")).resolve(),
            consultas_ejemplo=(base / cp.get(s, "consultas_ejemplo",
                                             fallback="consultas_prueba.ejemplo.csv")).resolve(),
            k=k,
            profundidad=max(k, cp.getint(s, "profundidad", fallback=100)),
            perfiles=perfiles,
            expandir=_si_no(cp.get(s, "expandir", fallback="si"), f"{ruta}: [evaluacion] expandir"),
        )

    def ruta_consultas(self):
        if self.consultas_prueba.is_file():
            return self.consultas_prueba
        return self.consultas_ejemplo if self.consultas_ejemplo.is_file() else None


def _si_no(valor, donde):
    v = valor.strip().lower()
    if v in ("si", "sí", "s", "true", "1", "yes", "on"):
        return True
    if v in ("no", "n", "false", "0", "off"):
        return False
    raise ValueError(f"{donde}: se esperaba si o no, no {valor!r}")


def normalizar_texto(texto):
    """Clave para reconocer la misma consulta escrita con otros espacios o mayusculas."""
    return " ".join((texto or "").lower().split())


def cargar_consultas_prueba(ruta):
    """[{texto, necesidad}] del CSV de consultas de prueba (UTF-8, columnas texto,necesidad)."""
    if not ruta or not Path(ruta).is_file():
        return []
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return [{"texto": normalizar_texto(fila["texto"]), "necesidad": (fila.get("necesidad") or "").strip()}
                for fila in csv.DictReader(f) if (fila.get("texto") or "").strip()]


# ------------------------------------------------------------------ consultas

def buscar_consulta(con, texto, perfil):
    fila = con.execute("SELECT * FROM consultas WHERE texto = ? AND perfil = ? ORDER BY id LIMIT 1",
                       (normalizar_texto(texto), perfil)).fetchone()
    return dict(fila) if fila else None


def crear_consulta(con, texto, necesidad, perfil, resultados):
    """Guarda la consulta y su ranking. resultados: lista ordenada de dict con id_doc, puntaje y,
    para los que se muestran al evaluador, titulo, url, dominio y fragmento."""
    cur = con.execute("INSERT INTO consultas (texto, necesidad, perfil, fecha) VALUES (?, ?, ?, ?)",
                      (normalizar_texto(texto), (necesidad or "").strip(), perfil, ahora()))
    id_consulta = cur.lastrowid
    con.executemany(
        "INSERT INTO resultados (id_consulta, posicion, id_doc, puntaje, titulo, url, dominio, fragmento) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [(id_consulta, i, int(r["id_doc"]), r.get("puntaje"), r.get("titulo") or "", r.get("url") or "",
          r.get("dominio") or "", str(r.get("fragmento") or "")) for i, r in enumerate(resultados, 1)])
    con.commit()
    return id_consulta


def consulta(con, id_consulta):
    fila = con.execute("SELECT * FROM consultas WHERE id = ?", (id_consulta,)).fetchone()
    return dict(fila) if fila else None


def consultas_del_grupo(con, texto):
    """Todas las consultas con el mismo texto (una por perfil): forman un solo grupo de juicios."""
    return [dict(f) for f in con.execute("SELECT * FROM consultas WHERE texto = ? ORDER BY perfil, id",
                                         (normalizar_texto(texto),))]


def todas_las_consultas(con):
    return [dict(f) for f in con.execute("SELECT * FROM consultas ORDER BY id")]


def resultados_mostrados(con, id_consulta, k):
    """Los primeros k resultados guardados, con lo necesario para dibujar la pagina de juicios."""
    return [dict(f) for f in con.execute(
        "SELECT * FROM resultados WHERE id_consulta = ? AND posicion <= ? ORDER BY posicion", (id_consulta, k))]


def ranking(con, id_consulta):
    """[(posicion, id_doc, puntaje)] en orden. Si la consulta no tiene ranking guardado (por ejemplo,
    la creo otra parte de la aplicacion), se reconstruye con las posiciones de los juicios."""
    filas = con.execute("SELECT posicion, id_doc, puntaje FROM resultados WHERE id_consulta = ? ORDER BY posicion",
                        (id_consulta,)).fetchall()
    if filas:
        return [tuple(f) for f in filas]
    filas = con.execute("SELECT DISTINCT posicion, id_doc FROM juicios WHERE id_consulta = ? ORDER BY posicion",
                        (id_consulta,)).fetchall()
    return [(f[0], f[1], None) for f in filas]


# ------------------------------------------------------------------ juicios

def guardar_juicios(con, texto, evaluador, relevancia):
    """Guarda los juicios de un evaluador sobre los documentos de un grupo.

    relevancia: {id_doc: 0 o 1}. Un documento puede estar en el ranking guardado de varias consultas
    del grupo (una por perfil): se escribe una fila en cada una, con la posicion que tuvo en esa
    consulta. Si el evaluador ya habia juzgado ese documento, se reemplaza su juicio (llave primaria
    del contrato). Devuelve la cantidad de filas escritas.
    """
    fecha = ahora()
    filas = []
    for c in consultas_del_grupo(con, texto):
        for posicion, id_doc, _ in ranking(con, c["id"]):
            if id_doc in relevancia:
                filas.append((c["id"], id_doc, posicion, int(relevancia[id_doc]), evaluador, fecha))
    con.executemany(
        "INSERT INTO juicios (id_consulta, id_doc, posicion, relevante, evaluador, fecha) VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (id_consulta, id_doc, evaluador) DO UPDATE SET "
        "relevante = excluded.relevante, posicion = excluded.posicion, fecha = excluded.fecha", filas)
    con.commit()
    return len(filas)


def juicios_de(con, texto, evaluador):
    """{id_doc: relevante} que ya dio este evaluador en el grupo (para volver a mostrarlos marcados)."""
    filas = con.execute(
        "SELECT j.id_doc, j.relevante FROM juicios j JOIN consultas c ON c.id = j.id_consulta "
        "WHERE c.texto = ? AND j.evaluador = ?", (normalizar_texto(texto), evaluador))
    return {f[0]: f[1] for f in filas}


def todos_los_juicios(con):
    return [dict(f) for f in con.execute(
        "SELECT j.id_consulta, c.texto, c.perfil, c.necesidad, j.id_doc, j.posicion, j.relevante, "
        "j.evaluador, j.fecha FROM juicios j JOIN consultas c ON c.id = j.id_consulta "
        "ORDER BY j.id_consulta, j.posicion, j.evaluador")]
