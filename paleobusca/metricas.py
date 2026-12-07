"""Métricas de evaluación de recuperación de información.

Funciones puras sobre una lista de booleanos ``rel`` (rel[i] es True si el resultado en la posición
i+1 es relevante) y ``R``, la cantidad de documentos relevantes conocidos para la consulta.

Juicios incompletos: lo que nadie juzgó cuenta como no relevante, que es la convención de TREC
(Voorhees y Harman, 2005). R sale del *pooling*: la unión de los documentos juzgados relevantes en
todas las listas que se mostraron para la misma consulta (todos los perfiles), así que el recall es
**relativo** a lo que encontró alguno de los sistemas, no al total real de la colección
(Manning et al., 2008, §8.5; Zobel, 1998).
"""

import math
from itertools import combinations


def precision_en(rel, k):
    """P@k: fracción de relevantes entre los primeros k. Si salieron menos de k resultados, los que
    faltan cuentan como no relevantes (se divide entre k, como trec_eval)."""
    if k <= 0:
        raise ValueError("k debe ser positivo")
    return sum(1 for r in rel[:k] if r) / k


def recall_en(rel, k, R):
    """Recall relativo en k: relevantes recuperados en los primeros k entre los relevantes conocidos."""
    if R == 0:
        return None
    return sum(1 for r in rel[:k] if r) / R


def precision_promedio(rel, R):
    """AP: promedio de P@i en cada posición i donde hay un relevante, dividido entre R (los relevantes
    que no se recuperaron aportan precisión 0). Manning et al. (2008), §8.4."""
    if R == 0:
        return None
    aciertos, suma = 0, 0.0
    for i, r in enumerate(rel, 1):
        if r:
            aciertos += 1
            suma += aciertos / i
    return suma / R


def rango_reciproco(rel):
    """RR: 1/posición del primer relevante, 0 si no hay ninguno (Voorhees, 1999)."""
    for i, r in enumerate(rel, 1):
        if r:
            return 1.0 / i
    return 0.0


def dcg_en(ganancias, k):
    """DCG@k = Σ g_i / log2(i + 1) (Järvelin y Kekäläinen, 2002; formulación de Manning et al., 2008, §8.4)."""
    return sum(g / math.log2(i + 1) for i, g in enumerate(ganancias[:k], 1))


def ndcg_en(rel, k, R):
    """nDCG@k con relevancia binaria: DCG@k del ranking entre el DCG@k ideal, que pone primero los
    R relevantes conocidos."""
    if R == 0:
        return None
    ideal = dcg_en([1] * min(R, k), k)
    return dcg_en([1 if r else 0 for r in rel], k) / ideal


def r_precision(rel, R):
    """Precisión en la posición R (Manning et al., 2008, §8.4)."""
    if R == 0:
        return None
    return sum(1 for r in rel[:R] if r) / R


def curva_11_puntos(rel, R):
    """Precisión interpolada en recall 0.0, 0.1, ..., 1.0: la máxima precisión en cualquier recall
    mayor o igual (Manning et al., 2008, §8.4, fig. 8.3). None si R = 0."""
    if R == 0:
        return None
    puntos = []  # (recall, precision) en cada posición
    aciertos = 0
    for i, r in enumerate(rel, 1):
        if r:
            aciertos += 1
        puntos.append((aciertos / R, aciertos / i))
    curva = []
    for j in range(11):
        nivel = j / 10
        precisiones = [p for (rc, p) in puntos if rc >= nivel - 1e-12]
        curva.append(max(precisiones) if precisiones else 0.0)
    return curva


def promedio(valores):
    """Media de los valores definidos (se ignoran los None). None si no queda ninguno."""
    v = [x for x in valores if x is not None]
    return sum(v) / len(v) if v else None


# ------------------------------------------------------------------ acuerdo entre evaluadores

def kappa_cohen(a, b):
    """Kappa de Cohen (1960) entre dos listas de juicios 0/1 sobre los mismos documentos.
    Devuelve None si hay menos de 2 juicios o si el acuerdo esperado es 1 (todos iguales)."""
    n = len(a)
    if n < 2 or n != len(b):
        return None
    observado = sum(1 for x, y in zip(a, b) if x == y) / n
    pa, pb = sum(a) / n, sum(b) / n
    esperado = pa * pb + (1 - pa) * (1 - pb)
    if esperado >= 1.0:
        return None
    return (observado - esperado) / (1 - esperado)


def acuerdo(juicios_por_item):
    """Acuerdo entre evaluadores.

    juicios_por_item: {item: {evaluador: 0/1}}. Devuelve un dict con el acuerdo observado (fracción de
    pares de juicios iguales sobre los ítems con 2 o más evaluadores), el kappa de Cohen promedio de
    todos los pares de evaluadores con al menos 2 ítems en común, y los conteos usados.
    """
    pares_iguales = pares_totales = items = 0
    for votos in juicios_por_item.values():
        v = list(votos.values())
        if len(v) < 2:
            continue
        items += 1
        for x, y in combinations(v, 2):
            pares_totales += 1
            pares_iguales += x == y
    evaluadores = sorted({e for votos in juicios_por_item.values() for e in votos})
    kappas = []
    for e1, e2 in combinations(evaluadores, 2):
        comunes = [votos for votos in juicios_por_item.values() if e1 in votos and e2 in votos]
        k = kappa_cohen([v[e1] for v in comunes], [v[e2] for v in comunes])
        if k is not None:
            kappas.append(k)
    return {
        "items_con_varios": items,
        "acuerdo_observado": pares_iguales / pares_totales if pares_totales else None,
        "kappa_promedio": promedio(kappas),
        "pares_de_evaluadores": len(kappas),
    }


def relevancia_por_mayoria(votos, empate=1):
    """Juicio final de un documento a partir de los votos 0/1 de los evaluadores. Gana la mayoría;
    en empate se usa ``empate`` (por defecto relevante: basta con que la mitad lo considere útil)."""
    if not votos:
        return None
    s = sum(votos)
    if 2 * s > len(votos):
        return 1
    if 2 * s < len(votos):
        return 0
    return empate


# ------------------------------------------------------------------ significancia

def prueba_aleatorizacion(a, b, muestras=100_000, semilla=2026):
    """Prueba de aleatorización pareada de dos colas sobre la diferencia de medias (Smucker, Allan y
    Carterette, 2007). a y b son los valores por consulta de dos sistemas, en el mismo orden.

    Bajo la hipótesis nula los dos sistemas son intercambiables, así que en cada consulta se puede
    cambiar el signo de la diferencia. Con 16 consultas o menos se recorren las 2^n combinaciones
    (prueba exacta); con más, se toman ``muestras`` al azar. Devuelve el valor p, o None si hay
    menos de 2 consultas.
    """
    import random

    dif = [x - y for x, y in zip(a, b)]
    n = len(dif)
    if n < 2:
        return None
    observada = abs(sum(dif))
    tolerancia = 1e-12
    if n <= 16:
        extremos = 0
        for mascara in range(1 << n):
            s = sum(-d if mascara >> i & 1 else d for i, d in enumerate(dif))
            extremos += abs(s) >= observada - tolerancia
        return extremos / (1 << n)
    rnd = random.Random(semilla)
    extremos = sum(abs(sum(d if rnd.random() < 0.5 else -d for d in dif)) >= observada - tolerancia
                   for _ in range(muestras))
    return (extremos + 1) / (muestras + 1)
