"""Exporta los juicios y las metricas para el documento, sin abrir la aplicacion.

    python herramientas/exportar_informe.py [--conf paleobusca.conf] [--bd ...] [--salida exportes] [--k 10]

La base es la de [aplicacion] base_datos en paleobusca.conf (instancia/paleobusca.db), salvo que se
de --bd. Escribe en la carpeta de salida:
    juicios.csv, metricas_por_consulta.csv, metricas_resumen.csv, curvas.csv, uso.csv
    informe.md   tablas listas para copiar al documento (resumen, significancia, por consulta, uso, acuerdo)
"""

import argparse
import sqlite3
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from paleobusca.calculo import calcular  # noqa: E402
from paleobusca.configuracion import CONF_PREDETERMINADA, Configuracion  # noqa: E402
from paleobusca.exportar import TABLAS, a_csv, exportar_tabla, informe  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--conf", default=str(CONF_PREDETERMINADA))
    ap.add_argument("--bd", help="base SQLite de la aplicacion (por defecto, la de paleobusca.conf)")
    ap.add_argument("--salida", default=str(RAIZ / "exportes"))
    ap.add_argument("--k", type=int, default=10)
    a = ap.parse_args()
    ruta_bd = Path(a.bd) if a.bd else Configuracion.desde_archivo(a.conf).base_aplicacion
    if not ruta_bd.is_file():
        sys.exit(f"No existe la base {ruta_bd}")
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta_bd.as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    for nombre in TABLAS:
        filas, columnas = exportar_tabla(con, nombre, a.k)
        (salida / f"{nombre}.csv").write_text(a_csv(filas, columnas), encoding="utf-8")
    (salida / "informe.md").write_text(informe(calcular(con, a.k)), encoding="utf-8")
    con.close()
    print(f"Exportado en {salida}: {', '.join(t + '.csv' for t in TABLAS)}, informe.md")


if __name__ == "__main__":
    main()
