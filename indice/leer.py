"""Lectura del archivo .idx y consulta por similitud del coseno.

Sirve para comprobar que el indice escrito es correcto y para mostrar que con los datos guardados
(tf, idf y normas) se puede responder una consulta sin volver a leer la coleccion.
"""

import heapq
import math
import mmap
from collections import Counter

from . import formato


class Indice:
    def __init__(self, ruta):
        self.ruta = ruta
        self._archivo = open(ruta, "rb")
        self.datos = mmap.mmap(self._archivo.fileno(), 0, access=mmap.ACCESS_READ)
        (magia, version, self.codificacion, self.n_docs, self.n_terminos, _, self.n_postings,
         self.off_docs, self.off_vocab, self.off_cadenas, self.off_postings, self.tam_total,
         perfil) = formato.ENCABEZADO.unpack_from(self.datos, 0)
        if magia != formato.MAGIA or version != formato.VERSION:
            raise ValueError(f"{ruta} no es un indice de PaleoBusca version {formato.VERSION}")
        self.perfil = perfil.rstrip(b"\0").decode("ascii")
        self._documentos = None

    def cerrar(self):
        self.datos.close()
        self._archivo.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cerrar()

    # ------------------------------------------------------------ secciones
    def documentos(self):
        """[(id_bd, num_terminos, norma)] por indice de documento (se lee una sola vez)."""
        if self._documentos is None:
            fin = self.off_docs + self.n_docs * formato.DOCUMENTO.size
            self._documentos = list(formato.DOCUMENTO.iter_unpack(self.datos[self.off_docs:fin]))
        return self._documentos

    def entrada(self, i):
        """Registro i del vocabulario: (termino, df, idf, inicio_lista, fin_lista) absolutos."""
        off_cadena, df, idf, off_lista = formato.TERMINO.unpack_from(
            self.datos, self.off_vocab + i * formato.TERMINO.size)
        p = self.off_cadenas + off_cadena
        termino = self.datos[p + 1:p + 1 + self.datos[p]].decode("ascii")
        if i + 1 < self.n_terminos:
            siguiente = formato.TERMINO.unpack_from(
                self.datos, self.off_vocab + (i + 1) * formato.TERMINO.size)[3]
            fin = self.off_postings + siguiente
        else:
            fin = self.tam_total
        return termino, df, idf, self.off_postings + off_lista, fin

    def _termino_en(self, i):
        off_cadena = formato.TERMINO.unpack_from(self.datos, self.off_vocab + i * formato.TERMINO.size)[0]
        p = self.off_cadenas + off_cadena
        return self.datos[p + 1:p + 1 + self.datos[p]]

    def buscar_termino(self, termino):
        """Busqueda binaria en el vocabulario. Devuelve el numero de registro o None."""
        clave = termino.encode("ascii", errors="replace")
        bajo, alto = 0, self.n_terminos - 1
        while bajo <= alto:
            medio = (bajo + alto) // 2
            actual = self._termino_en(medio)
            if actual == clave:
                return medio
            if actual < clave:
                bajo = medio + 1
            else:
                alto = medio - 1
        return None

    def postings(self, termino):
        """(df, idf, [(indice_documento, tf), ...]) o None si el termino no esta."""
        i = self.buscar_termino(termino)
        if i is None:
            return None
        _, df, idf, inicio, fin = self.entrada(i)
        return df, idf, formato.decodificar_lista(self.datos, inicio, fin, self.codificacion)

    def vocabulario(self):
        """Recorre todo el vocabulario en orden: (termino, df, cf), con cf = suma de los tf de
        la lista. Es el formato que usa indexador_lucene/herramientas/comparar_vocabularios.py."""
        for i in range(self.n_terminos):
            termino, df, _, inicio, fin = self.entrada(i)
            lista = formato.decodificar_lista(self.datos, inicio, fin, self.codificacion)
            yield termino, df, sum(tf for _, tf in lista)

    # ------------------------------------------------------------ consulta
    def buscar(self, terminos_consulta, k=10):
        """Modelo vectorial: ranking por coseno entre la consulta y cada documento.
        Pesos w = (1 + log2 f) * idf en documento y consulta (clase 8). Devuelve
        [(similitud, indice_documento)] de mayor a menor."""
        documentos = self.documentos()
        puntajes = {}
        norma_q2 = 0.0
        for termino, fq in Counter(terminos_consulta).items():
            datos = self.postings(termino)
            if datos is None:
                continue
            _, idf, lista = datos
            wq = (1.0 + math.log2(fq)) * idf
            norma_q2 += wq * wq
            if wq == 0.0:
                continue
            for doc, tf in lista:
                puntajes[doc] = puntajes.get(doc, 0.0) + (1.0 + math.log2(tf)) * idf * wq
        if not puntajes or norma_q2 == 0.0:
            return []
        norma_q = math.sqrt(norma_q2)
        return heapq.nlargest(k, ((p / (documentos[d][2] * norma_q), d) for d, p in puntajes.items()))
