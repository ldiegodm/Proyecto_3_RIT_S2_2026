"""Formato del archivo binario del indice manual de PaleoBusca (.idx).

Todo el archivo usa orden de bytes big-endian ("orden de red"): asi los numeros se leen tal cual en
la salida de `hexdump -C` (el 0x0000da67 de N documentos se ve como "00 00 da 67").

El archivo tiene un encabezado fijo y cinco secciones, una detras de otra:

    +-------------+  desplazamiento 0
    | ENCABEZADO  |  96 bytes
    +-------------+  off_docs
    | DOCUMENTOS  |  N registros de 12 bytes
    +-------------+  off_vocab
    | VOCABULARIO |  V registros de 16 bytes, ordenados por termino
    +-------------+  off_cadenas
    | CADENAS     |  los terminos: 1 byte de largo + el texto en ASCII
    +-------------+  off_postings
    | POSTINGS    |  la lista de cada termino, en el mismo orden del vocabulario
    +-------------+  tam_total

ENCABEZADO (96 bytes)
    0   8  magia            b"PALEOIDX"
    8   2  version          1
    10  1  codificacion     0 = fija, 1 = vbyte (de las listas de postings)
    11  1  (relleno)        0
    12  4  N                cantidad de documentos
    16  4  V                cantidad de terminos del vocabulario
    20  4  (relleno)        0
    24  8  P                cantidad total de postings (pares documento-termino)
    32  8  off_docs         inicio de cada seccion, contado desde el byte 0 del archivo
    40  8  off_vocab
    48  8  off_cadenas
    56  8  off_postings
    64  8  tam_total        tamano del archivo en bytes
    72  24 perfil           nombre del perfil de normalizacion en ASCII, relleno con ceros

DOCUMENTOS (12 bytes por documento; el numero de registro es el "indice de documento")
    0   4  id_bd            id del documento en arana.db (tabla documentos)
    4   4  num_terminos     terminos del documento despues de normalizar
    8   4  norma            largo del vector del documento, float32 IEEE 754

VOCABULARIO (16 bytes por termino, ordenados por los bytes del termino para busqueda binaria)
    0   4  off_cadena       donde esta el termino, contado desde off_cadenas
    4   4  df               en cuantos documentos aparece (n_i)
    8   4  idf              log2(N / n_i), float32
    12  4  off_lista        donde empieza su lista, contado desde off_postings
    La lista de un termino termina donde empieza la del siguiente (o en tam_total para el ultimo).

CADENAS
    Por cada termino: 1 byte con su largo y luego sus bytes (los terminos son ASCII de 2 a 40
    caracteres). Es la tecnica de "diccionario como cadena" (Manning et al., 2008, sec. 5.2.1): el
    vocabulario guarda registros de tamano fijo y los textos de largo variable quedan aparte.

POSTINGS
    Por cada termino, df pares (documento, tf) ordenados por indice de documento.
    codificacion = fija:  cada par son dos uint32: indice de documento y tf (8 bytes por par).
    codificacion = vbyte: cada par son dos numeros en byte variable (Manning et al., 2008,
                          sec. 5.3.1): la distancia (gap) al documento anterior de la lista y tf.
                          Cada byte lleva 7 bits del numero; el bit alto en 1 marca el ultimo byte.
"""

import struct

MAGIA = b"PALEOIDX"
VERSION = 1

FIJA = 0
VBYTE = 1
CODIFICACIONES = {"fija": FIJA, "vbyte": VBYTE}
NOMBRE_CODIFICACION = {v: k for k, v in CODIFICACIONES.items()}

ENCABEZADO = struct.Struct(">8sHBxIIIQQQQQQ24s")
DOCUMENTO = struct.Struct(">IIf")
TERMINO = struct.Struct(">IIfI")
PAR_FIJO = struct.Struct(">II")

assert ENCABEZADO.size == 96 and DOCUMENTO.size == 12 and TERMINO.size == 16

LARGO_MAXIMO_TERMINO = 255   # el largo se guarda en 1 byte
LIMITE_U32 = 2 ** 32


# ---------------------------------------------------------------- byte variable (VByte)
def _vb_calcular(n):
    """Codifica n >= 0. Ejemplo de Manning: 824 -> 00000110 10111000 (0x06 0xb8)."""
    partes = []
    while True:
        partes.insert(0, n & 0x7F)
        if n < 128:
            break
        n >>= 7
    partes[-1] |= 0x80
    return bytes(partes)


# Los numeros pequenos (casi todos los gaps y tf) se toman de una tabla precalculada.
_TABLA_VB = [_vb_calcular(n) for n in range(1 << 14)]


def vb_codificar(n):
    return _TABLA_VB[n] if n < 16384 else _vb_calcular(n)


def vb_decodificar(datos, inicio=0, fin=None):
    """Devuelve la lista de numeros codificados en datos[inicio:fin]."""
    fin = len(datos) if fin is None else fin
    numeros = []
    n = 0
    for i in range(inicio, fin):
        b = datos[i]
        if b < 128:
            n = (n << 7) | b
        else:
            numeros.append((n << 7) | (b & 0x7F))
            n = 0
    return numeros


def codificar_lista(pares, codificacion):
    """pares = array('I') intercalado [doc0, tf0, doc1, tf1, ...] con documentos crecientes."""
    if codificacion == FIJA:
        copia = type(pares)(pares.typecode, pares)
        copia.byteswap()          # array guarda en el orden de la maquina (little-endian en x86)
        return copia.tobytes()
    tabla = _TABLA_VB
    partes = []
    anterior = 0
    for i in range(0, len(pares), 2):
        doc = pares[i]
        gap = doc - anterior
        tf = pares[i + 1]
        partes.append(tabla[gap] if gap < 16384 else _vb_calcular(gap))
        partes.append(tabla[tf] if tf < 16384 else _vb_calcular(tf))
        anterior = doc
    return b"".join(partes)


def decodificar_lista(datos, inicio, fin, codificacion):
    """Devuelve [(indice_documento, tf), ...] de la lista en datos[inicio:fin]."""
    if codificacion == FIJA:
        return [PAR_FIJO.unpack_from(datos, p) for p in range(inicio, fin, PAR_FIJO.size)]
    numeros = vb_decodificar(datos, inicio, fin)
    pares = []
    doc = 0
    for i in range(0, len(numeros), 2):
        doc += numeros[i]
        pares.append((doc, numeros[i + 1]))
    return pares
