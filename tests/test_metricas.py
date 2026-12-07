"""Métricas contra valores calculados a mano."""

import math

import pytest

from paleobusca import metricas as m

REL = [True, False, True, False, False, True]   # relevantes en las posiciones 1, 3 y 6


def test_precision():
    assert m.precision_en(REL, 1) == 1.0
    assert m.precision_en(REL, 3) == pytest.approx(2 / 3)
    # si salen menos de k resultados, los que faltan cuentan como no relevantes
    assert m.precision_en([True], 10) == 0.1


def test_precision_promedio():
    assert m.precision_promedio(REL, 3) == pytest.approx((1 / 1 + 2 / 3 + 3 / 6) / 3)
    # un relevante conocido que no salio aporta 0
    assert m.precision_promedio([True, False, False], 2) == pytest.approx(0.5)
    assert m.precision_promedio([False, False], 0) is None


def test_rango_reciproco():
    assert m.rango_reciproco(REL) == 1.0
    assert m.rango_reciproco([False, False, True]) == pytest.approx(1 / 3)
    assert m.rango_reciproco([False, False]) == 0.0


def test_ndcg():
    assert m.ndcg_en([False, True], 2, 1) == pytest.approx(1 / math.log2(3))
    assert m.ndcg_en([True, True, False], 3, 2) == pytest.approx(1.0)
    ideal = 1 + 1 / math.log2(3) + 0.5
    assert m.ndcg_en(REL, 3, 3) == pytest.approx((1 + 0.5) / ideal)


def test_recall_y_r_precision():
    assert m.recall_en(REL, 3, 4) == pytest.approx(0.5)
    assert m.r_precision(REL, 3) == pytest.approx(2 / 3)


def test_curva_11_puntos():
    curva = m.curva_11_puntos([True, False, True], 2)
    assert curva[:6] == [1.0] * 6
    assert curva[6:] == pytest.approx([2 / 3] * 5)


def test_kappa():
    assert m.kappa_cohen([1, 1, 0, 0], [1, 0, 0, 0]) == pytest.approx(0.5)
    assert m.kappa_cohen([1, 0, 1, 0], [1, 0, 1, 0]) == pytest.approx(1.0)
    assert m.kappa_cohen([1, 1], [1, 1]) is None   # acuerdo esperado 1: no se puede calcular


def test_mayoria():
    assert m.relevancia_por_mayoria([1, 0]) == 1
    assert m.relevancia_por_mayoria([1, 0], empate=0) == 0
    assert m.relevancia_por_mayoria([1, 0, 0]) == 0
    assert m.relevancia_por_mayoria([]) is None


def test_acuerdo():
    a = m.acuerdo({"d1": {"ana": 1, "beto": 1}, "d2": {"ana": 0, "beto": 1}, "d3": {"ana": 1}})
    assert a["items_con_varios"] == 2
    assert a["acuerdo_observado"] == pytest.approx(0.5)


def test_prueba_aleatorizacion():
    # identicos: p = 1
    assert m.prueba_aleatorizacion([0.5, 0.2, 0.9], [0.5, 0.2, 0.9]) == 1.0
    # 5 consultas, b siempre 0.1 mayor: solo las combinaciones todo + y todo - igualan -> 2/32
    a = [0.1, 0.2, 0.3, 0.4, 0.5]
    assert m.prueba_aleatorizacion(a, [x + 0.1 for x in a]) == pytest.approx(2 / 32)
    assert m.prueba_aleatorizacion([0.1], [0.2]) is None
    # version por muestreo (mas de 16 consultas) da un valor cercano al exacto esperado (2/2^20 ~ 0)
    a = [i / 40 for i in range(20)]
    assert m.prueba_aleatorizacion(a, [x + 0.1 for x in a], muestras=2000) < 0.01
