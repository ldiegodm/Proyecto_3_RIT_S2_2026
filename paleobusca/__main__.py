"""python -m paleobusca [--conf paleobusca.conf] [--puerto 5000] [--depurar]"""

import argparse

from . import crear_app
from .configuracion import CONF_PREDETERMINADA


def main():
    p = argparse.ArgumentParser(prog="paleobusca", description="Aplicacion web PaleoBusca")
    p.add_argument("--conf", default=CONF_PREDETERMINADA, help="archivo de configuracion")
    p.add_argument("--puerto", type=int, default=5000)
    p.add_argument("--depurar", action="store_true", help="modo debug de Flask (recarga plantillas)")
    args = p.parse_args()
    app = crear_app(args.conf)
    # use_reloader=False: el recargador arrancaria la app dos veces y cargaria los indices dos veces
    app.run(host="127.0.0.1", port=args.puerto, debug=args.depurar, use_reloader=False)


if __name__ == "__main__":
    main()
