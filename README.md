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
- **«¿Quisiste decir…?»** (desarrollo adicional): corrige errores de tipeo palabra por palabra
  (`velociraptr` → `velociraptor`) con el vocabulario de P1 como diccionario. Es una sugerencia, no
  reemplaza la consulta. Corrigió bien 23 de 25 errores de prueba, sin falsas alarmas en las 12
  consultas de evaluación.
- **Registro de uso**: cada búsqueda y cada clic quedan en `instancia/paleobusca.db`.
- **Modo de evaluación** (`/evaluar`), separado de la búsqueda: la persona escribe su nombre, elige una
  consulta de prueba y marca cada resultado como relevante o no según la necesidad de información.
  Se juzgan juntos los primeros 10 de P1, P2 y P3 (*pooling*), mezclados y sin puntaje ni perfil.
  Los juicios quedan en `instancia/paleobusca.db` con evaluador y fecha.
- **Métricas** (`/metricas`): P@10, MAP, nDCG@10, MRR, recall relativo y R-precisión por consulta y
  por perfil, con gráficos (Chart.js), prueba de significancia entre perfiles, acuerdo entre
  evaluadores (kappa de Cohen), uso del buscador (búsquedas, consultas más frecuentes, búsquedas
  sin resultados, clics por posición) y exportación a CSV. Detalle y justificación en
  [docs/seccion_evaluacion_metricas.md](docs/seccion_evaluacion_metricas.md).

## Cómo ejecutarla

Requisitos: Python 3.11 o superior.

```
pip install -r requirements.txt
python -m paleobusca            # http://127.0.0.1:5000
python -m paleobusca --depurar  # recarga las plantillas al editarlas
```

Evaluación y métricas:

```
# consultas_prueba.csv (UTF-8, columnas texto,necesidad): consultas de prueba; si no existe, se usa
# consultas_prueba.ejemplo.csv. Opciones en la sección [evaluacion] de paleobusca.conf.
python herramientas/exportar_informe.py     # -> exportes/*.csv y exportes/informe.md para el documento
pip install pytest && python -m pytest -q   # pruebas de las métricas y del modo de evaluación
```

La aplicación necesita dos carpetas que no van en git porque pesan cientos de MB. Las rutas se
configuran en `paleobusca.conf`:

| Carpeta | Contenido | Origen |
|---|---|---|
| `datos/` | `arana.db` y `repositorio/` con los .txt | Proyecto 1 (araña) |
| `indices/manual/` | `p1_base_vbyte.idx`, `p2_stemming_vbyte.idx`, `p3_completo_vbyte.idx` | Proyecto 2 (indexador manual) |

Las dos van en el tar.gz de la entrega. Son copias de las del Proyecto 2; de `indices/` solo se
necesita `manual/`, con los índices de la colección completa de 55 911 documentos.

## Evaluar entre varias personas

Cada persona evalúa en su computadora y guarda los juicios en su propia base. Para juntarlos:

1. **Antes de empezar**, renombrar o borrar `instancia/paleobusca.db`. Así la base solo tiene la sesión
   de evaluación y no las pruebas de desarrollo. La aplicación la crea de nuevo al arrancar.
2. Evaluar en http://127.0.0.1:5000/evaluar, cada quien con su nombre. Todos deben usar los mismos
   `datos/` e `indices/manual/`; si no, los rankings no coinciden.
3. Al terminar, cerrar la aplicación y copiar `instancia/paleobusca.db` a `evaluaciones/<nombre>.db`
   (por ejemplo, `evaluaciones/marlon.db`). Subir ese archivo al repositorio. Como cada quien sube su
   propio archivo, no hay conflictos.
4. Quien arma el informe hace `git pull` y corre:

```
python herramientas/combinar_bases.py       # evaluaciones/*.db -> instancia/paleobusca.db
python herramientas/exportar_informe.py     # -> exportes/informe.md
```

Después de eso, `/metricas` muestra los juicios de todos. Si `instancia/paleobusca.db` ya existía, queda
un respaldo al lado. Se puede volver a correr cuando llegue otra base, sin duplicar nada.

## Estructura

```
paleobusca/            aplicación Flask
  buscador.py          normaliza la consulta, rankea por coseno y aplica la búsqueda avanzada
  fragmentos.py        fragmento dinámico con los términos resaltados
  coleccion.py         lectura de arana.db (solo lectura) y de los .txt
  bd.py, esquema.sql   base propia: consultas, juicios, resultados, búsquedas y clics
  rutas_busqueda.py    interfaz de búsqueda y resultados
  rutas_evaluacion.py  modo de evaluación (/evaluar)
  evaluacion.py        consultas de prueba, ranking guardado y juicios
  rutas_metricas.py    página de métricas (/metricas) y exportación a CSV
  metricas.py          P@k, AP, nDCG, RR, recall relativo, kappa de Cohen, prueba de aleatorización
  calculo.py           de los juicios a las métricas por consulta y por perfil
  exportar.py          CSV e informe en Markdown
  templates/, static/  plantillas HTML, estilos y Chart.js
herramientas/          exportar_informe.py: juicios y métricas para el documento;
                       combinar_bases.py: junta las bases de cada evaluador
evaluaciones/          una base por evaluador (<nombre>.db)
tests/                 pruebas (pytest)
docs/                  sección del documento sobre evaluación y métricas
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
| «¿Quisiste decir…?» con el vocabulario de P1 (palabras alfabéticas con df ≥ 3, 226 507) como diccionario, aunque se busque en P2 | P1 no recorta raíces, así que la sugerencia es una palabra real. Con df ≥ 3 quedan fuera los errores de la propia colección (`velociraptr` está en 1 página) | Manning et al. (2008), §3.3.2 |
| Candidatos por bigramas con Jaccard ≥ 0,3; distancia de edición ≤ 1 (palabras de hasta 4 letras) o ≤ 2; gana la menor distancia y luego el mayor df | Filtrar con bigramas evita calcular la distancia contra 226 000 palabras (unos 26 ms por palabra). Se usa la distancia de Damerau, que cuenta como un solo error el intercambio de letras vecinas (`dinosuar`) | Manning et al. (2008), §3.3.3–3.3.4; Damerau (1964) |
| Solo se corrige una palabra con df < 50, y solo si el candidato es al menos 10 veces más común | Una palabra frecuente es una palabra de verdad (`mosasaur` no se toca) | Manning et al. (2008), §3.3.3 |
| Las páginas de Wikipedia que no son artículos (`Category:`, `Category talk:`, `Wikipedia talk:`…; 2 288 en la colección) rankean con su coseno × 0,5 | Son listas de nombres con muchos términos del tema, pero no responden la necesidad. Medido en 16 consultas de prueba: había 19 en los 10 primeros (2 en el primer lugar); con × 0,5, ninguna. Siguen apareciendo más abajo | Manning et al. (2008), §7.1.4 (puntaje de calidad estático) |
| Registrar búsquedas y clics | Datos para las estadísticas de uso del documento | Joachims (2002) |

## Referencias

- Manning, C. D., Raghavan, P. y Schütze, H. (2008). *Introduction to Information Retrieval*.
  Cambridge University Press. https://nlp.stanford.edu/IR-book/
- Damerau, F. J. (1964). A technique for computer detection and correction of spelling errors.
  *Communications of the ACM*, 7(3), 171–176. https://doi.org/10.1145/363958.363994
- Joachims, T. (2002). Optimizing search engines using clickthrough data. *Proceedings of KDD '02*,
  133–142. https://doi.org/10.1145/775047.775067
- Documentación de Flask 3.1: https://flask.palletsprojects.com/en/stable/
