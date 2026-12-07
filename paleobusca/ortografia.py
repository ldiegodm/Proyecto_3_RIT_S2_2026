"""Correccion ortografica de la consulta: "¿Quisiste decir...?" (desarrollo adicional B).

Correccion de terminos aislados (Manning, Raghavan y Schutze 2008, sec. 3.3.2-3.3.4):
  1. Diccionario: el vocabulario del indice P1, que guarda las palabras completas (sin raices), asi
     que lo que se sugiere es una palabra real que la persona reconoce. Solo palabras alfabeticas que
     aparecen en al menos df_minimo documentos: los errores de tipeo de la propia coleccion
     ("velociraptr" esta en 1 pagina) no deben servir de diccionario.
  2. Candidatos con un indice de bigramas (k = 2, con $ al inicio y al final, sec. 3.3.4): se
     cuentan los bigramas en comun y se descartan los de coeficiente de Jaccard bajo.
  3. Distancia de edicion entre la palabra y cada candidato (sec. 3.3.3). Se usa la variante de
     Damerau (1964), que cuenta el intercambio de dos letras vecinas como UN error ("dinosuar"),
     porque es el error de tipeo mas comun junto con los de una sola letra.
  4. Gana la menor distancia y, si empatan, la palabra mas frecuente (mayor df), como sugiere
     Manning en la sec. 3.3.3.

Es correccion sin contexto: cada palabra se corrige por separado. La busqueda se sigue haciendo
con el perfil elegido (P2 por omision); solo el diccionario sale de P1. La sugerencia no reemplaza
la consulta: se muestra un enlace y la persona decide.
"""

import re

JACCARD_MINIMO = 0.3
# Una palabra que ya esta en muchos documentos no se corrige: es una palabra de verdad.
DF_PARA_NO_CORREGIR = 50
# El candidato tiene que ser mucho mas comun que la palabra escrita (que puede ser un error raro
# que igual aparece en un par de paginas).
VECES_MAS_COMUN = 10

RE_ALFABETICA = re.compile(r"[a-z]+")


def bigramas(palabra):
    p = f"${palabra}$"
    return {p[i:i + 2] for i in range(len(p) - 1)}


def distancia_maxima(palabra):
    """Palabras cortas: 1 error; si no, cualquier palabra de 4 letras tiene muchas vecinas."""
    return 1 if len(palabra) <= 4 else 2


def distancia(a, b, maximo):
    """Distancia de Damerau-Levenshtein (alineamiento optimo): insercion, borrado, sustitucion e
    intercambio de vecinas cuestan 1. Devuelve maximo + 1 en cuanto se sabe que lo supera."""
    if abs(len(a) - len(b)) > maximo:
        return maximo + 1
    anterior2 = None
    anterior = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        actual = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            costo = 0 if a[i - 1] == b[j - 1] else 1
            actual[j] = min(anterior[j] + 1, actual[j - 1] + 1, anterior[j - 1] + costo)
            if (i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]):
                actual[j] = min(actual[j], anterior2[j - 2] + 1)
        if min(actual) > maximo:
            return maximo + 1
        anterior2, anterior = anterior, actual
    return anterior[-1]


class Corrector:
    def __init__(self, indice, normalizador, df_minimo=3):
        """indice: el Indice de P1 (palabras completas); normalizador: su paleonorm."""
        self.indice = indice
        self.normalizador = normalizador
        self.palabras = []          # palabra por numero
        self.df = []                # df por numero
        self.num_bigramas = []      # cuantos bigramas distintos tiene cada palabra (para Jaccard)
        self.por_bigrama = {}       # (bigrama, largo de la palabra) -> [numeros de palabra]
        for i in range(indice.n_terminos):
            termino, df, _, _, _ = indice.entrada(i)
            if df < df_minimo or not RE_ALFABETICA.fullmatch(termino):
                continue
            n = len(self.palabras)
            self.palabras.append(termino)
            self.df.append(df)
            propios = bigramas(termino)
            self.num_bigramas.append(len(propios))
            for bg in propios:
                self.por_bigrama.setdefault((bg, len(termino)), []).append(n)

    def df_de(self, termino):
        i = self.indice.buscar_termino(termino)
        return self.indice.entrada(i)[1] if i is not None else 0

    def corregir(self, palabra):
        """La mejor correccion de una palabra (ya normalizada con P1), o None si no hace falta
        o no hay ninguna buena."""
        if not RE_ALFABETICA.fullmatch(palabra) or len(palabra) < 3:
            return None
        df_palabra = self.df_de(palabra)
        if df_palabra >= DF_PARA_NO_CORREGIR:
            return None
        maximo = distancia_maxima(palabra)
        propios = bigramas(palabra)
        en_comun = {}
        # Solo largos parecidos: con k errores el largo cambia a lo sumo en k
        for largo in range(len(palabra) - maximo, len(palabra) + maximo + 1):
            for bg in propios:
                for n in self.por_bigrama.get((bg, largo), ()):
                    en_comun[n] = en_comun.get(n, 0) + 1
        mejor = None
        for n, c in en_comun.items():
            candidato = self.palabras[n]
            jaccard = c / (len(propios) + self.num_bigramas[n] - c)
            if jaccard < JACCARD_MINIMO or candidato == palabra:
                continue
            if self.df[n] < VECES_MAS_COMUN * max(df_palabra, 1):
                continue
            d = distancia(palabra, candidato, maximo)
            if d > maximo:
                continue
            clave = (d, -self.df[n])
            if mejor is None or clave < mejor[0]:
                mejor = (clave, candidato)
        return mejor[1] if mejor else None

    def sugerir(self, texto):
        """Consulta corregida para "¿Quisiste decir...?": (texto_nuevo, [(original, correccion)])
        o None si no hay nada que corregir. Se reemplazan las palabras dentro del texto original,
        sin tocar lo demas."""
        cambios = {}
        for palabra in re.findall(r"[^\W\d_]+", texto):
            terminos = self.normalizador.terminos(palabra)
            if len(terminos) != 1:          # palabra vacia, muy corta o que se parte en varias
                continue
            correccion = self.corregir(terminos[0])
            if correccion:
                cambios[palabra.lower()] = correccion
        if not cambios:
            return None

        def reemplazar(m):
            palabra = m.group(0)
            correccion = cambios.get(palabra.lower())
            if correccion is None:
                return palabra
            return correccion.capitalize() if palabra[0].isupper() else correccion   # Tyranosaurus -> Tyrannosaurus

        return re.sub(r"[^\W\d_]+", reemplazar, texto), list(cambios.items())
