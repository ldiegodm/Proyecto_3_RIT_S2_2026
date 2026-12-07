# PaleoBusca: búsqueda y evaluación (Proyecto 3)

Aplicación web de búsqueda sobre la colección de PaleoBusca: 55 911 páginas en inglés sobre
dinosaurios no avianos y paleontología, descargadas en el Proyecto 1 e indexadas en el Proyecto 2.

Curso Recuperación de Información Textual, TEC, II semestre 2026. Equipo: Luis Diego, Diego y Marlon.

## Qué hace

- **Búsqueda y resultados** (`/`, `/buscar`): modelo vectorial con similitud del coseno sobre el
  índice manual del Proyecto 2. Los resultados enlazan a la **página original**, no al .txt.
- **Búsqueda avanzada**:
  - términos obligatorios y excluidos;
  - filtro por sitio y por tipo de página (estable o noticia);
  - elección del índice: P1, P2 o P3;
  - cantidad de resultados por página.
- **Fragmentos** con los términos de la consulta resaltados, elegidos según la consulta.
- **Expansión de la consulta** (desarrollo adicional): agrega variantes y sinónimos del tesauro
  (`palaeontology` → `paleontology`, `duck-billed dinosaur` → `hadrosaur`) con peso 0,5. La línea
  «También buscamos» los muestra, y un enlace permite repetir la búsqueda sin ellos.
- **Registro de uso**: cada búsqueda y cada clic quedan en `instancia/paleobusca.db`.
- Evaluación y métricas: en desarrollo, según el [contrato](CONTRATO.md).

## Cómo ejecutarla

Requisitos: Python 3.11 o superior.

```
pip install -r requirements.txt
python -m paleobusca            # http://127.0.0.1:5000
python -m paleobusca --depurar  # recarga las plantillas al editarlas
```

La aplicación necesita dos carpetas que no van en git porque pesan cientos de MB. Las rutas se
configuran en `paleobusca.conf`:

| Carpeta | Contenido | Origen |
|---|---|---|
| `datos/` | `arana.db` y `repositorio/` con los .txt | Proyecto 1 (araña) |
| `indices/manual/` | `p1_base_vbyte.idx`, `p2_stemming_vbyte.idx`, `p3_completo_vbyte.idx` | Proyecto 2 (indexador manual) |

En la máquina de desarrollo son enlaces (*junction*) a las carpetas del Proyecto 2:

```
mklink /J datos   C:\tareas_rit\Progra01\Proyecto_2_RIT_S2_2026\datos
mklink /J indices C:\tareas_rit\Progra01\Proyecto_2_RIT_S2_2026\indices
```

## Estructura

```
paleobusca/            aplicación Flask
  buscador.py          normaliza la consulta, rankea por coseno y aplica la búsqueda avanzada
  fragmentos.py        fragmento dinámico con los términos resaltados
  coleccion.py         lectura de arana.db (solo lectura) y de los .txt
  bd.py, esquema.sql   base propia: consultas, juicios, búsquedas y clics
  rutas_busqueda.py    interfaz de búsqueda y resultados
  templates/, static/  plantillas HTML y estilos
paleonorm/             normalizador del Proyecto 2, copiado tal cual
indice/                lector del índice .idx del Proyecto 2 (leer.py y formato.py), copiado tal cual
normalizacion/         perfiles (.conf) y recursos (stopwords, tesauro, lemas) de paleonorm
paleobusca.conf        rutas y opciones
CONTRATO.md            tablas y API que comparten búsqueda, evaluación y métricas
```

La aplicación es **independiente de la araña y del indexador**. Solo lee lo que ellos produjeron:
`arana.db`, los .txt y los .idx. No incluye el código que construye los índices. Del Proyecto 2 se
copiaron el lector del índice y el normalizador, sin cambios, desde el commit `e12c813`.

## Decisiones

| Decisión | Por qué | Fuente |
|---|---|---|
| Índice base: P2 (stemming), con P1 y P3 seleccionables | P2 junta las variantes morfológicas (`feathers` → `feather`) sin las reglas de P3. Así, P3 queda como comparación y la expansión de consulta tiene sentido sobre P2. | Manning et al. (2008), §2.2.4 |
| Normalizar la consulta con el mismo perfil del índice | Si no, los términos de la consulta no coinciden con el vocabulario | Manning et al. (2008), §2.2 |
| Ranking por coseno con tf = 1 + log2 f e idf = log2(N/df) | Es el modelo del índice del Proyecto 2: las normas ya están guardadas y no hay que leer la colección para consultar | Manning et al. (2008), §6.3–6.4 |
| Términos obligatorios y excluidos como intersección y resta de listas de postings | La búsqueda avanzada se resuelve con el mismo índice, sin otra estructura | Manning et al. (2008), §1.3 |
| Fragmento: la ventana de 32 palabras con más términos distintos de la consulta | Un resumen dinámico muestra por qué el documento coincide | Manning et al. (2008), §8.7 |
| Resaltado normalizando cada palabra con el perfil | Resalta también las formas flexionadas: con P2, `lived` coincide con `live` | Manning et al. (2008), §2.2.4 |
| Expansión de la consulta con un tesauro manual: `tesauro.txt` del Proyecto 2 (variante → forma canónica, en un solo sentido) y `expansion.txt` (20 grupos de sinónimos del dominio, cada uno con una página de la colección como fuente) | Sube la exhaustividad sin reindexar. En P2 la consulta `palaeontology` no encuentra las páginas que dicen `paleontology` | Manning et al. (2008), §9.2.2 |
| Términos agregados con peso 0,5 y solo si están en menos de la cuarta parte de la colección | Los términos de la persona deben pesar más. Un término muy común (idf < 2, como `fossil`) solo infla el total. Medido: agregar `dino` a toda consulta con «dinosaur» cambiaba 9 de los 10 primeros resultados | Manning et al. (2008), §6.2.1 y §9.2.2 |
| Registrar búsquedas y clics | Datos para las estadísticas de uso del documento | Joachims (2002) |

## Referencias

- Manning, C. D., Raghavan, P. y Schütze, H. (2008). *Introduction to Information Retrieval*.
  Cambridge University Press. https://nlp.stanford.edu/IR-book/
- Joachims, T. (2002). Optimizing search engines using clickthrough data. *Proceedings of KDD '02*,
  133–142. https://doi.org/10.1145/775047.775067
- Documentación de Flask 3.1: https://flask.palletsprojects.com/en/stable/
