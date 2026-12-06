"""Motor de busqueda de PaleoBusca sobre el indice manual del proyecto 2.

Flujo de una consulta (modelo vectorial, Manning, Raghavan y Schutze 2008, cap. 6):
  1. Normalizar el texto con el MISMO perfil de paleonorm con que se construyo el indice.
  2. Rankear por coseno con Indice.buscar (pesos tf = 1 + log2 f, idf = log2 N/df, normas guardadas).
  3. Aplicar la busqueda avanzada: terminos obligatorios y excluidos (operaciones de conjuntos sobre
     las listas de postings, Manning cap. 1) y filtros por dominio y tipo de pagina.

Esta es la API que usan tanto la busqueda simple como el modo de evaluacion (ver CONTRATO.md).
"""

import json
import time
from dataclasses import asdict, dataclass

from indice.leer import Indice
from paleonorm import Normalizador

from .coleccion import Coleccion
from .fragmentos import Resaltador, fragmento

NOMBRES_PERFIL = {
    "p1_base": "P1 · base",
    "p2_stemming": "P2 · stemming",
    "p3_completo": "P3 · completo",
}


@dataclass
class Filtros:
    """Opciones de la busqueda avanzada. Vacio significa 'sin filtro'."""
    dominio: str = ""
    tipo: str = ""            # "", "estable" o "noticia"
    obligatorios: str = ""    # texto; cada termino normalizado debe estar en el documento
    excluidos: str = ""       # texto; ningun termino normalizado puede estar en el documento

    def activos(self):
        return any(asdict(self).values())

    def como_json(self):
        return json.dumps({k: v for k, v in asdict(self).items() if v}, ensure_ascii=False)


@dataclass
class Respuesta:
    texto: str
    perfil: str
    filtros: Filtros
    terminos: list                 # [(termino, df)] de la consulta normalizada; df 0 = no esta
    ranking: list                  # [(id_doc, puntaje)] ya filtrado, de mayor a menor
    tiempo_ms: float
    id_busqueda: int = None        # lo pone quien registra la busqueda en la base de la app

    @property
    def total(self):
        return len(self.ranking)

    @property
    def terminos_texto(self):
        return " ".join(t for t, _ in self.terminos)


class Buscador:
    def __init__(self, conf):
        self.conf = conf
        self.coleccion = Coleccion(conf.base_coleccion)
        self.indices = {}
        self.normalizadores = {}
        self.resaltadores = {}
        for perfil in conf.perfiles:
            self.indices[perfil] = Indice(str(conf.ruta_indice(perfil)))
            norm = Normalizador.desde_archivo(conf.ruta_perfil(perfil))
            self.normalizadores[perfil] = norm
            self.resaltadores[perfil] = Resaltador(norm)

    def cerrar(self):
        for ix in self.indices.values():
            ix.cerrar()

    def perfil_valido(self, perfil):
        return perfil if perfil in self.indices else self.conf.perfil_predeterminado

    # ------------------------------------------------------------------ consulta
    def buscar(self, texto, perfil=None, filtros=None):
        """Ranking completo (todas las coincidencias, ya filtradas). Tarda unos milisegundos;
        para mostrar una pagina se usa despues resultados()."""
        perfil = self.perfil_valido(perfil)
        filtros = filtros or Filtros()
        ix = self.indices[perfil]
        norm = self.normalizadores[perfil]
        t0 = time.perf_counter()

        terminos = norm.terminos(texto)
        obligatorios = norm.terminos(filtros.obligatorios)
        excluidos = norm.terminos(filtros.excluidos)
        # Los obligatorios tambien cuentan para el puntaje, como en "todas estas palabras"
        consulta = terminos + [t for t in obligatorios if t not in terminos]

        ranking = ix.buscar(consulta, k=ix.n_docs) if consulta else []

        permitidos = None
        for t in obligatorios:
            datos = ix.postings(t)
            docs = {d for d, _ in datos[2]} if datos else set()
            permitidos = docs if permitidos is None else permitidos & docs
        prohibidos = set()
        for t in excluidos:
            datos = ix.postings(t)
            if datos:
                prohibidos.update(d for d, _ in datos[2])

        documentos = ix.documentos()
        meta = self.coleccion.filtros
        salida = []
        for puntaje, d in ranking:
            if permitidos is not None and d not in permitidos:
                continue
            if d in prohibidos:
                continue
            id_doc = documentos[d][0]
            dominio, tipo = meta.get(id_doc, ("", ""))
            if filtros.dominio and dominio != filtros.dominio:
                continue
            if filtros.tipo and tipo != filtros.tipo:
                continue
            salida.append((id_doc, puntaje))
        tiempo_ms = (time.perf_counter() - t0) * 1000

        vistos, con_df = set(), []
        for t in consulta:
            if t not in vistos:
                vistos.add(t)
                i = ix.buscar_termino(t)
                con_df.append((t, ix.entrada(i)[1] if i is not None else 0))
        return Respuesta(texto, perfil, filtros, con_df, salida, tiempo_ms)

    # ------------------------------------------------------------------ presentacion
    def resultados(self, respuesta, desde=0, cuantos=10, con_fragmento=True):
        """Una pagina de resultados con lo necesario para mostrarlos:
        [{posicion, id_doc, puntaje, titulo, url, dominio, host, tipo, fecha, palabras, fragmento}]"""
        pagina = respuesta.ranking[desde:desde + cuantos]
        filas = self.coleccion.documentos([id_doc for id_doc, _ in pagina])
        resaltador = self.resaltadores[respuesta.perfil]
        terminos = [t for t, _ in respuesta.terminos]
        salida = []
        for pos, (id_doc, puntaje) in enumerate(pagina, start=desde + 1):
            fila = filas.get(id_doc, {})
            titulo = (fila.get("titulo") or "").strip()
            r = {
                "posicion": pos,
                "id_doc": id_doc,
                "puntaje": puntaje,
                "titulo": titulo or fila.get("url_original", f"Documento {id_doc}"),
                "url": fila.get("url_original", ""),
                "dominio": fila.get("dominio", ""),
                "host": fila.get("host", ""),
                "tipo": fila.get("tipo_pagina", ""),
                "fecha": (fila.get("fecha_descarga") or "")[:10],
                "palabras": fila.get("num_palabras") or 0,
                "fragmento": "",
            }
            if con_fragmento and fila.get("ruta_archivo_txt"):
                texto = self.coleccion.texto(fila["ruta_archivo_txt"])
                r["fragmento"] = fragmento(texto, terminos, resaltador,
                                           ancho=self.conf.ancho_fragmento, omitir_inicio=titulo)
            salida.append(r)
        return salida
