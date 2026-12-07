"""Lectura de paleobusca.conf (formato INI, rutas relativas a la carpeta del archivo)."""

import configparser
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONF_PREDETERMINADA = RAIZ / "paleobusca.conf"


@dataclass
class Configuracion:
    base_coleccion: Path
    carpeta_indices: Path
    codificacion: str
    perfiles: list
    perfil_predeterminado: str
    carpeta_perfiles: Path
    base_aplicacion: Path
    resultados_por_pagina: int
    ancho_fragmento: int
    archivos_expansion: list
    peso_expansion: float
    factor_no_articulos: float
    perfil_diccionario: str
    df_minimo_diccionario: int

    def ruta_indice(self, perfil):
        return self.carpeta_indices / f"{perfil}_{self.codificacion}.idx"

    def ruta_perfil(self, perfil):
        return self.carpeta_perfiles / f"{perfil}.conf"

    @classmethod
    def desde_archivo(cls, ruta=CONF_PREDETERMINADA):
        ruta = Path(ruta).resolve()
        cp = configparser.ConfigParser(inline_comment_prefixes=None)
        with open(ruta, encoding="utf-8") as f:
            cp.read_file(f)
        base = ruta.parent

        def r(seccion, clave):
            return (base / cp.get(seccion, clave).strip()).resolve()

        perfiles = [p.strip() for p in cp.get("indices", "perfiles").split(",") if p.strip()]
        predeterminado = cp.get("indices", "predeterminado").strip()
        if predeterminado not in perfiles:
            raise ValueError(f"{ruta}: el perfil predeterminado {predeterminado!r} no esta en perfiles")
        return cls(
            base_coleccion=r("coleccion", "base_datos"),
            carpeta_indices=r("indices", "carpeta"),
            codificacion=cp.get("indices", "codificacion").strip(),
            perfiles=perfiles,
            perfil_predeterminado=predeterminado,
            carpeta_perfiles=r("normalizacion", "carpeta_perfiles"),
            base_aplicacion=r("aplicacion", "base_datos"),
            resultados_por_pagina=cp.getint("aplicacion", "resultados_por_pagina"),
            ancho_fragmento=cp.getint("aplicacion", "ancho_fragmento"),
            archivos_expansion=[(base / x.strip()).resolve()
                                for x in cp.get("expansion", "archivos").split(",") if x.strip()],
            peso_expansion=cp.getfloat("expansion", "peso"),
            factor_no_articulos=cp.getfloat("aplicacion", "factor_no_articulos"),
            perfil_diccionario=cp.get("correccion", "perfil_diccionario").strip(),
            df_minimo_diccionario=cp.getint("correccion", "df_minimo"),
        )
