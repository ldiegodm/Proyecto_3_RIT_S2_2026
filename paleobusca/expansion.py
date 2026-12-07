"""Expansion de la consulta con un tesauro manual (desarrollo adicional A).

Manning, Raghavan y Schutze (2008), sec. 9.2.2: la consulta se amplia con sinonimos o variantes
tomados de un tesauro; sube la exhaustividad (recall) a cambio de algo de precision. Para que los
terminos agregados no le ganen a los que escribio la persona, entran con un peso menor (peso_expansion).

Fuentes de los grupos de equivalencias:
  - tesauro.txt   (del proyecto 2): variantes britanicas/estadounidenses y formas coloquiales.
                   "a, b => c" va en UN sentido: si aparece a o b se agrega c (la forma canonica),
                   igual que hace P3 al indexar. Al reves no: "dinosaur" no debe agregar "dino".
  - expansion.txt (nuevo): sinonimos del dominio, "a, b, c" por linea, equivalentes en ambos
                   sentidos, cada grupo con su fuente.

Cada expresion se normaliza con el MISMO perfil del indice, asi que la expansion sirve en los tres
perfiles. En P3 las variantes del tesauro ya quedaron unidas al indexar, y esos grupos se descartan
solos porque todas sus expresiones dan los mismos terminos.
"""


def leer_grupos(ruta):
    """Lineas utiles del archivo como listas de (expresion, puede_disparar, se_puede_agregar)."""
    grupos = []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.split("#", 1)[0].strip()
            if not linea:
                continue
            if "=>" in linea:
                variantes, canonica = linea.split("=>", 1)
                formas = [(x, True, False) for x in variantes.split(",")] + [(canonica, False, True)]
            else:
                formas = [(x, True, True) for x in linea.split(",")]
            # En tesauro.txt los terminos de varias palabras se escriben con "_" (tyrannosaurus_rex)
            formas = [(x.strip().replace("_", " "), a, b) for x, a, b in formas if x.strip()]
            if len(formas) >= 2:
                grupos.append(formas)
    return grupos


def _contiene(terminos, frase):
    """La frase (tupla de terminos) aparece seguida dentro de la lista de terminos de la consulta."""
    n = len(frase)
    return any(tuple(terminos[i:i + n]) == frase for i in range(len(terminos) - n + 1))


class Expansor:
    def __init__(self, rutas, normalizador):
        # grupos: [[(expresion_original, terminos_normalizados, puede_disparar, se_puede_agregar)]]
        self.grupos = []
        self.por_termino = {}    # termino -> indices de los grupos donde aparece (para no recorrer todos)
        for ruta in rutas:
            for formas in leer_grupos(ruta):
                grupo, vistos = [], set()
                for forma, dispara, agrega in formas:
                    terminos = tuple(normalizador.terminos(forma))
                    if terminos and terminos not in vistos:
                        vistos.add(terminos)
                        grupo.append((forma, terminos, dispara, agrega))
                if len(grupo) < 2:
                    continue        # todas las formas normalizan igual: no hay nada que agregar
                for _, terminos, dispara, _ in grupo:
                    if not dispara:
                        continue
                    for t in terminos:
                        self.por_termino.setdefault(t, set()).add(len(self.grupos))
                self.grupos.append(grupo)

    def expandir(self, terminos):
        """Terminos que hay que agregar a la consulta: [(termino, expresion_que_lo_disparo)].
        No repite terminos que ya estan en la consulta."""
        presentes = set(terminos)
        candidatos = set()
        for t in presentes:
            candidatos |= self.por_termino.get(t, set())
        agregados = {}
        for g in sorted(candidatos):
            grupo = self.grupos[g]
            disparadores = [forma for forma, frase, dispara, _ in grupo
                            if dispara and _contiene(terminos, frase)]
            if not disparadores:
                continue
            for _, frase, _, agrega in grupo:
                if not agrega:
                    continue
                for t in frase:
                    if t not in presentes and t not in agregados:
                        agregados[t] = disparadores[0]
        return list(agregados.items())
