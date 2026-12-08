"""Pruebas de herramientas/combinar_bases.py: juntar las bases de varios evaluadores."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "herramientas"))

from combinar_bases import combinar  # noqa: E402

from paleobusca.bd import crear  # noqa: E402
from paleobusca.calculo import calcular  # noqa: E402


def base(ruta, evaluador, relevantes, ranking=(1, 2, 3), fecha="2026-12-08T10:00:00"):
    """Una base con la consulta «t rex teeth» en el perfil a, juzgada por `evaluador`."""
    crear(ruta)
    con = sqlite3.connect(ruta)
    # Una consulta extra antes, para que los ids no coincidan entre bases
    con.execute("INSERT INTO consultas (texto, necesidad, perfil, fecha) VALUES (?, '', 'a', ?)",
                (f"solo de {evaluador}", fecha))
    id_c = con.execute("INSERT INTO consultas (texto, necesidad, perfil, fecha) VALUES ('t rex teeth', 'n', 'a', ?)",
                       (fecha,)).lastrowid
    for pos, d in enumerate(ranking, 1):
        con.execute("INSERT INTO resultados (id_consulta, posicion, id_doc, puntaje) VALUES (?, ?, ?, 1.0)",
                    (id_c, pos, d))
        con.execute("INSERT INTO juicios VALUES (?, ?, ?, ?, ?, ?)",
                    (id_c, d, pos, int(d in relevantes), evaluador, fecha))
    id_b = con.execute("INSERT INTO busquedas (texto, terminos, perfil, filtros, num_resultados, tiempo_ms, modo, fecha)"
                       " VALUES ('stegosaurus', 'stegosaurus', 'a', '{}', 5, 2.0, 'busqueda', ?)", (fecha,)).lastrowid
    con.execute("INSERT INTO clics VALUES (?, 7, 1, ?)", (id_b, fecha))
    con.commit()
    con.close()


def test_junta_juicios_de_dos_evaluadores(tmp_path):
    base(tmp_path / "ana.db", "Ana", {1, 2})
    base(tmp_path / "beto.db", "Beto", {1})
    salida = tmp_path / "junta.db"
    r = combinar([tmp_path / "ana.db", tmp_path / "beto.db"], salida)
    assert r["avisos"] == []
    con = sqlite3.connect(salida)
    con.row_factory = sqlite3.Row
    # «t rex teeth» queda una sola vez, con los juicios de los dos
    assert con.execute("SELECT COUNT(*) FROM consultas WHERE texto = 't rex teeth'").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM consultas").fetchone()[0] == 3
    assert con.execute("SELECT COUNT(DISTINCT evaluador) FROM juicios").fetchone()[0] == 2
    assert con.execute("SELECT COUNT(*) FROM busquedas").fetchone()[0] == 2
    assert con.execute("SELECT COUNT(*) FROM clics WHERE id_busqueda IS NOT NULL").fetchone()[0] == 2
    d = calcular(con, k=3)
    assert d["uso"]["evaluadores"] == 2 and d["uso_busqueda"]["clics"] == 2
    assert d["uso"]["acuerdo"]["items_con_varios"] == 3
    con.close()


def test_misma_persona_en_dos_bases_queda_el_juicio_mas_reciente(tmp_path):
    base(tmp_path / "viejo.db", "Ana", {1}, fecha="2026-12-08T09:00:00")
    base(tmp_path / "nuevo.db", "Ana", {2}, fecha="2026-12-08T11:00:00")
    salida = tmp_path / "junta.db"
    combinar([tmp_path / "nuevo.db", tmp_path / "viejo.db"], salida)
    con = sqlite3.connect(salida)
    relevantes = {d for (d,) in con.execute("SELECT id_doc FROM juicios WHERE relevante = 1")}
    assert relevantes == {2}
    con.close()


def test_avisa_si_el_ranking_es_distinto(tmp_path):
    base(tmp_path / "ana.db", "Ana", {1})
    base(tmp_path / "beto.db", "Beto", {1}, ranking=(3, 2, 1))
    r = combinar([tmp_path / "ana.db", tmp_path / "beto.db"], tmp_path / "junta.db")
    assert len(r["avisos"]) == 1 and "t rex teeth" in r["avisos"][0]
