"""Motor de busqueda de PaleoBusca sobre el indice manual del proyecto 2.

Flujo de una consulta (modelo vectorial, Manning, Raghavan y Schutze 2008, cap. 6):
  1. Normalizar el texto con el MISMO perfil de paleonorm con que se construyo el indice.
  2. Expandir la consulta con el tesauro (desarrollo adicional A, ver expansion.py).
  3. Rankear por coseno (pesos tf = 1 + log2 f, idf = log2 N/df, normas guardadas en el indice).
  4. Aplicar la busqueda avanzada: terminos obligatorios y excluidos (operaciones de conjuntos sobre
     las listas de postings, Manning cap. 1) y filtros por dominio y tipo de pagina.
  5. Bajar las paginas de Wikipedia que no son articulos (Category:, Category talk:...): su coseno
     se multiplica por factor_no_articulos, como un "prior" de calidad del documento independiente
     de la consulta (Manning, sec. 7.1.4).

Esta es la API que usan tanto la busqueda simple como el modo de evaluacion (ver CONTRATO.md).
"""

import html
import json
import math
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass, field

from indice.leer import Indice
from paleonorm import Normalizador

from .coleccion import Coleccion
from .expansion import Expansor
from .fragmentos import Resaltador, fragmento
from .ortografia import Corrector

FRACCION_MAXIMA_DF = 0.25     # ver buscar(): limite de df para un termino agregado por la expansion
RE_ETIQUETA = re.compile(r"<[^>]{1,40}>")


def limpiar_titulo(titulo):
    """Algunos titulos de arana.db traen etiquetas (<i>Triceratops</i>) o entidades (&amp;).
    Se convierten las entidades (hasta tres veces, porque hay titulos escapados mas de una vez,
    como &#x26;#x26;#x02010;), se quitan las etiquetas y los separadores que queden al inicio.
    Jinja vuelve a escapar al mostrar."""
    titulo = titulo or ""
    for _ in range(3):
        titulo = html.unescape(titulo)
    return " ".join(RE_ETIQUETA.sub("", titulo).split()).lstrip("-|:·– ")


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
    expandida: bool = True         # si se pidio expandir la consulta
    expansion: list = field(default_factory=list)   # [(termino, df, expresion_que_lo_agrego)]

    @property
    def total(self):
        return len(self.ranking)

    @property
    def terminos_texto(self):
        return " ".join(t for t, _ in self.terminos)

    def filtros_json(self):
        """Lo que se guarda en busquedas.filtros: la busqueda avanzada y la expansion."""
        datos = json.loads(self.filtros.como_json())
        if not self.expandida:
            datos["sin_expansion"] = True
        elif self.expansion:
            datos["expansion"] = [t for t, _, _ in self.expansion]
        return json.dumps(datos, ensure_ascii=False)


def coseno(ix, consulta, agregados=(), peso=1.0):
    """El mismo modelo vectorial de Indice.buscar (indice/leer.py, que se copio sin cambios), con
    un peso por termino de la consulta: los escritos valen 1 + log2 f y los agregados por la
    expansion valen `peso`. Sin agregados da exactamente el mismo ranking que Indice.buscar.
    Devuelve [(similitud, indice_documento)] de mayor a menor, completo."""
    pesos = {t: 1.0 + math.log2(f) for t, f in Counter(consulta).items()}
    for t in agregados:
        pesos.setdefault(t, peso)
    documentos = ix.documentos()
    puntajes = {}
    norma_q2 = 0.0
    for termino, w in pesos.items():
        datos = ix.postings(termino)
        if datos is None:
            continue
        _, idf, lista = datos
        wq = w * idf
        norma_q2 += wq * wq
        if wq == 0.0:
            continue
        for doc, tf in lista:
            puntajes[doc] = puntajes.get(doc, 0.0) + (1.0 + math.log2(tf)) * idf * wq
    if not puntajes or norma_q2 == 0.0:
        return []
    norma_q = math.sqrt(norma_q2)
    return sorted(((p / (documentos[d][2] * norma_q), d) for d, p in puntajes.items()), reverse=True)


class Buscador:
    def __init__(self, conf):
        self.conf = conf
        self.coleccion = Coleccion(conf.base_coleccion)
        self.indices = {}
        self.normalizadores = {}
        self.resaltadores = {}
        self.expansores = {}
        for perfil in conf.perfiles:
            self.indices[perfil] = Indice(str(conf.ruta_indice(perfil)))
            norm = Normalizador.desde_archivo(conf.ruta_perfil(perfil))
            self.normalizadores[perfil] = norm
            self.resaltadores[perfil] = Resaltador(norm)
            self.expansores[perfil] = Expansor(conf.archivos_expansion, norm)
        # "¿Quisiste decir...?": diccionario con las palabras completas del indice P1 (unos 2 s al arrancar)
        p = conf.perfil_diccionario
        self.corrector = (Corrector(self.indices[p], self.normalizadores[p], conf.df_minimo_diccionario)
                          if p in self.indices else None)

    def cerrar(self):
        for ix in self.indices.values():
            ix.cerrar()

    def perfil_valido(self, perfil):
        return perfil if perfil in self.indices else self.conf.perfil_predeterminado

    # ------------------------------------------------------------------ consulta
    def df(self, ix, termino):
        i = ix.buscar_termino(termino)
        return ix.entrada(i)[1] if i is not None else 0

    def buscar(self, texto, perfil=None, filtros=None, expandir=True):
        """Ranking completo (todas las coincidencias, ya filtradas). Tarda unos milisegundos;
        para mostrar una pagina se usa despues resultados(). Con expandir=False no se usa el tesauro."""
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

        expansion = []
        if expandir:
            for t, origen in self.expansores[perfil].expandir(consulta):
                df = self.df(ix, t)
                # Si no esta en el indice no aporta nada. Si esta en mas de la cuarta parte de la coleccion
                # (idf < 2, como "fossil", "dinosaur" o "cretac") casi no discrimina y solo infla el total.
                if 0 < df <= FRACCION_MAXIMA_DF * ix.n_docs:
                    expansion.append((t, df, origen))
        ranking = coseno(ix, consulta, [t for t, _, _ in expansion], self.conf.peso_expansion)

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
        no_articulos = self.coleccion.no_articulos
        factor = self.conf.factor_no_articulos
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
            if id_doc in no_articulos:
                puntaje *= factor
            salida.append((id_doc, puntaje))
        salida.sort(key=lambda par: par[1], reverse=True)   # estable: los empates conservan su orden
        tiempo_ms = (time.perf_counter() - t0) * 1000

        con_df = [(t, self.df(ix, t)) for t in dict.fromkeys(consulta)]
        return Respuesta(texto, perfil, filtros, con_df, salida, tiempo_ms,
                         expandida=expandir, expansion=expansion)

    def sugerencia(self, texto):
        """(consulta_corregida, [(palabra, correccion)]) o None. Ver ortografia.py."""
        return self.corrector.sugerir(texto) if self.corrector and texto else None

    # ------------------------------------------------------------------ presentacion
    def resultados(self, respuesta, desde=0, cuantos=10, con_fragmento=True):
        """Una pagina de resultados con lo necesario para mostrarlos:
        [{posicion, id_doc, puntaje, titulo, url, dominio, host, tipo, fecha, palabras, fragmento}]"""
        pagina = respuesta.ranking[desde:desde + cuantos]
        filas = self.coleccion.documentos([id_doc for id_doc, _ in pagina])
        resaltador = self.resaltadores[respuesta.perfil]
        # Tambien se resaltan los terminos que agrego la expansion, para que se vea por que salio
        terminos = [t for t, _ in respuesta.terminos] + [t for t, _, _ in respuesta.expansion]
        salida = []
        for pos, (id_doc, puntaje) in enumerate(pagina, start=desde + 1):
            fila = filas.get(id_doc, {})
            titulo = limpiar_titulo(fila.get("titulo"))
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
