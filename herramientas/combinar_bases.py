"""Junta en una sola base las bases de la aplicacion de cada evaluador.

Cada persona evalua en su computadora (instancia/paleobusca.db), copia su base a
evaluaciones/<nombre>.db y la sube al repositorio. Cada quien sube SU archivo, asi que no hay
conflictos en git. Despues, una persona corre:

    python herramientas/combinar_bases.py                      # evaluaciones/*.db -> instancia/paleobusca.db
    python herramientas/combinar_bases.py a.db b.db --salida otra.db

y /metricas y herramientas/exportar_informe.py ya calculan con los juicios de todos.

La salida se crea de cero cada vez (si ya existe, se guarda una copia .respaldo), asi que se puede
correr de nuevo cuando llegue otra base sin duplicar nada.

Como se juntan (ver CONTRATO.md):
  - consultas: la misma consulta es el mismo (texto, perfil). Se queda la primera con su ranking
    guardado (tabla resultados); si en otra base el ranking es distinto, se avisa, porque quiere decir
    que esa persona tenia otro indice o otra configuracion.
  - juicios: se pasan a la consulta equivalente. Si la misma persona juzgo el mismo documento en dos
    bases, queda el juicio mas reciente.
  - busquedas y clics: se copian todos (cada base tiene sus propias busquedas), con ids nuevos.
"""

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from paleobusca.bd import crear  # noqa: E402

COMPARAR_PRIMEROS = 10      # posiciones del ranking que se comparan entre bases


def conectar(ruta):
    con = sqlite3.connect(Path(ruta).resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def ranking(con, id_consulta, n=COMPARAR_PRIMEROS):
    return [f["id_doc"] for f in con.execute(
        "SELECT id_doc FROM resultados WHERE id_consulta = ? ORDER BY posicion LIMIT ?", (id_consulta, n))]


def combinar(origenes, salida):
    """Escribe en `salida` (base nueva) el contenido de las bases `origenes`. Devuelve un resumen."""
    crear(salida)
    destino = sqlite3.connect(salida)
    destino.row_factory = sqlite3.Row
    resumen = {"bases": 0, "consultas": 0, "juicios": 0, "busquedas": 0, "clics": 0, "avisos": []}
    for ruta in origenes:
        origen = conectar(ruta)
        resumen["bases"] += 1
        mapa = {}            # id de consulta en el origen -> id en el destino
        for c in origen.execute("SELECT * FROM consultas ORDER BY id"):
            existe = destino.execute("SELECT id FROM consultas WHERE texto = ? AND perfil = ?",
                                     (c["texto"], c["perfil"])).fetchone()
            if existe:
                mapa[c["id"]] = existe["id"]
                if ranking(origen, c["id"]) != ranking(destino, existe["id"]):
                    resumen["avisos"].append(f"{Path(ruta).name}: «{c['texto']}» ({c['perfil']}) tiene otro "
                                             "ranking; ¿otro índice o configuración?")
                continue
            nuevo = destino.execute("INSERT INTO consultas (texto, necesidad, perfil, fecha) VALUES (?, ?, ?, ?)",
                                    (c["texto"], c["necesidad"], c["perfil"], c["fecha"])).lastrowid
            mapa[c["id"]] = nuevo
            resumen["consultas"] += 1
            destino.executemany(
                "INSERT INTO resultados (id_consulta, posicion, id_doc, puntaje, titulo, url, dominio, fragmento)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(nuevo, r["posicion"], r["id_doc"], r["puntaje"], r["titulo"], r["url"], r["dominio"],
                  r["fragmento"]) for r in origen.execute("SELECT * FROM resultados WHERE id_consulta = ?",
                                                         (c["id"],))])
        for j in origen.execute("SELECT * FROM juicios"):
            destino.execute(
                "INSERT INTO juicios (id_consulta, id_doc, posicion, relevante, evaluador, fecha)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT (id_consulta, id_doc, evaluador) DO UPDATE SET"
                " relevante = excluded.relevante, posicion = excluded.posicion, fecha = excluded.fecha"
                " WHERE excluded.fecha > juicios.fecha",
                (mapa[j["id_consulta"]], j["id_doc"], j["posicion"], j["relevante"], j["evaluador"], j["fecha"]))
            resumen["juicios"] += 1
        busquedas = {}       # id de busqueda en el origen -> id en el destino
        for b in origen.execute("SELECT * FROM busquedas ORDER BY id"):
            busquedas[b["id"]] = destino.execute(
                "INSERT INTO busquedas (texto, terminos, perfil, filtros, num_resultados, tiempo_ms, modo, fecha)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (b["texto"], b["terminos"], b["perfil"], b["filtros"], b["num_resultados"], b["tiempo_ms"],
                 b["modo"], b["fecha"])).lastrowid
            resumen["busquedas"] += 1
        for c in origen.execute("SELECT * FROM clics"):
            destino.execute("INSERT INTO clics (id_busqueda, id_doc, posicion, fecha) VALUES (?, ?, ?, ?)",
                            (busquedas.get(c["id_busqueda"]), c["id_doc"], c["posicion"], c["fecha"]))
            resumen["clics"] += 1
        origen.close()
    destino.commit()
    destino.close()
    return resumen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bases", nargs="*", help="bases a juntar (por defecto, evaluaciones/*.db)")
    ap.add_argument("--salida", default=str(RAIZ / "instancia" / "paleobusca.db"))
    a = ap.parse_args()
    salida = Path(a.salida).resolve()
    origenes = [Path(b).resolve() for b in a.bases] or sorted((RAIZ / "evaluaciones").glob("*.db"))
    origenes = [o for o in origenes if o != salida]
    if not origenes:
        sys.exit("No hay bases que juntar: copie cada base a evaluaciones/<nombre>.db")
    if salida.exists():
        respaldo = salida.with_name(f"{salida.stem}.respaldo-{datetime.now():%Y%m%d-%H%M%S}.db")
        shutil.move(salida, respaldo)
        print(f"La base anterior quedó en {respaldo}")
    r = combinar(origenes, salida)
    print(f"Se juntaron {r['bases']} bases en {salida}: {r['consultas']} consultas, {r['juicios']} juicios, "
          f"{r['busquedas']} búsquedas y {r['clics']} clics.")
    for aviso in r["avisos"]:
        print("Aviso:", aviso)


if __name__ == "__main__":
    main()
