"""Fragmentos de resultado con los terminos de la consulta resaltados.

Es un resumen dinamico (query-dependent snippet, Manning, Raghavan y Schutze 2008, seccion 8.7):
se elige la ventana de texto que contiene mas terminos distintos de la consulta y, en empate, mas
apariciones.

Para decidir si una palabra del texto coincide con la consulta, la palabra se normaliza con el
MISMO perfil que el indice. Asi, con P2 la consulta "fossil" resalta tambien "fossils" y
"Fossilized" si comparten la raiz. Como cada palabra se normaliza sola, las expresiones de varias
palabras de P3 (tyrannosaurus_rex) se resaltan por sus partes.
"""

import re
from collections import Counter

from markupsafe import Markup, escape

# Palabra: letras o digitos, con apostrofos o guiones internos (dinosaur's, duck-billed)
RE_PALABRA = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")


class Resaltador:
    """Normaliza palabras sueltas con un perfil y recuerda el resultado (las palabras se repiten
    mucho, asi que la cache evita normalizar miles de veces la misma)."""

    def __init__(self, normalizador):
        self.normalizador = normalizador
        self._cache = {}

    def terminos_de(self, palabra):
        clave = palabra.lower()
        t = self._cache.get(clave)
        if t is None:
            t = frozenset(self.normalizador.terminos(palabra))
            if len(self._cache) < 200_000:
                self._cache[clave] = t
        return t


def _componentes(terminos_consulta):
    """Terminos de la consulta y, para las expresiones de varias palabras, sus partes."""
    salida = set()
    for t in terminos_consulta:
        salida.add(t)
        if "_" in t:
            salida.update(p for p in t.split("_") if p)
    return salida


def fragmento(texto, terminos_consulta, resaltador, ancho=32, omitir_inicio=""):
    """Devuelve un Markup con la ventana de `ancho` palabras mas relevante y <mark> en cada
    coincidencia. `omitir_inicio` es el titulo, que la arana escribe como primera linea del .txt."""
    if omitir_inicio and texto.startswith(omitir_inicio):
        texto = texto[len(omitir_inicio):]
    buscados = _componentes(terminos_consulta)
    palabras = []                 # (inicio, fin, termino que coincide o None)
    for m in RE_PALABRA.finditer(texto):
        comunes = resaltador.terminos_de(m.group(0)) & buscados
        palabras.append((m.start(), m.end(), min(comunes) if comunes else None))
    if not palabras:
        return Markup("")

    # Ventana deslizante: cuenta de terminos distintos y de apariciones dentro de la ventana
    cuenta = Counter()
    mejor, inicio_mejor = (-1, -1), 0
    for i, (_, _, termino) in enumerate(palabras):
        if termino:
            cuenta[termino] += 1
        if i >= ancho:
            saliente = palabras[i - ancho][2]
            if saliente:
                cuenta[saliente] -= 1
                if cuenta[saliente] == 0:
                    del cuenta[saliente]
        if i >= ancho - 1 or i == len(palabras) - 1:
            puntaje = (len(cuenta), sum(cuenta.values()))
            if puntaje > mejor:
                mejor, inicio_mejor = puntaje, max(0, i - ancho + 1)

    ventana = palabras[inicio_mejor:inicio_mejor + ancho]
    partes = ["… " if inicio_mejor > 0 else ""]
    pos = ventana[0][0]
    for ini, fin, termino in ventana:
        partes.append(escape(texto[pos:ini]))
        trozo = escape(texto[ini:fin])
        partes.append(Markup(f"<mark>{trozo}</mark>") if termino else trozo)
        pos = fin
    if inicio_mejor + ancho < len(palabras):
        partes.append(" …")
    # Los saltos de linea del .txt se muestran como espacios
    return Markup(re.sub(r"\s+", " ", "".join(str(p) for p in partes)))
