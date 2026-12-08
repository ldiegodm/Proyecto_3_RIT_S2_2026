# Pruebas manuales de PaleoBusca

Estas consultas sirven para dos cosas:

1. Para las pruebas manuales de la interfaz de búsqueda y resultados.
2. Como base de las **necesidades de información y consultas de prueba** que Marlon usa en las
   sesiones con evaluadores y en el documento.

## Necesidad de información (viene del Proyecto 1)

El tema son los dinosaurios no avianos y la paleontología que los estudia. Incluye el origen de las
aves, la geología histórica y la evolución. La colección está solo en inglés.

El público son personas de 12 a 25 años (colegio y primeros años de universidad), docentes y
aficionados, con un inglés de lectura medio.

Las consultas son sobre todo informativas: factuales, explicativas, comparativas o por
característica. Hay pocas navegacionales (Broder, 2002).

## Consultas de prueba

Cada consulta trae una necesidad escrita para el evaluador. Así se decide qué es "relevante".
El total de resultados se comprobó contra la colección con el perfil P2.

| # | Consulta | Tipo (Broder) | Necesidad (para el evaluador) | Resultados |
|--:|---|---|---|--:|
| 1 | `when did Stegosaurus live` | Informativa, factual | En qué período y hace cuántos millones de años vivió el *Stegosaurus*. | 18 500 |
| 2 | `how do fossils form` | Informativa, explicativa | Una explicación del proceso de fosilización, apta para colegio. | 36 262 |
| 3 | `T. rex vs Spinosaurus size` | Informativa, comparativa | Cuál era más grande y con qué medidas (largo, peso). | 18 353 |
| 4 | `why did the dinosaurs go extinct` | Informativa, explicativa | Las causas de la extinción del final del Cretácico (asteroide, volcanismo). | 29 005 |
| 5 | `what did Triceratops eat` | Informativa, factual | La dieta del *Triceratops* y cómo se sabe. | 4 638 |
| 6 | `are birds dinosaurs` | Informativa, explicativa | La evidencia de que las aves descienden de dinosaurios terópodos. | 19 852 |
| 7 | `Velociraptor feathers` | Informativa, por característica | Si el *Velociraptor* tenía plumas y qué evidencia lo respalda. | 3 275 |
| 8 | `largest sauropod` | Informativa, comparativa | Cuál es el saurópodo (o titanosaurio) más grande conocido. | 10 958 |
| 9 | `how do scientists date fossils` | Informativa, explicativa | Los métodos de datación (radiométrica, estratigrafía). | 37 880 |
| 10 | `Mary Anning` | Informativa, biográfica | Quién fue y qué aportó a la paleontología. | 2 671 |
| 11 | `Burgess Shale` | Informativa, geología histórica | Qué es el yacimiento y por qué es importante. | 6 652 |
| 12 | `Natural History Museum dinosaur gallery` | Navegacional | La página de la galería de dinosaurios del NHM de Londres. | 37 867 |

Sugerencia para Marlon: en la sesión, cada evaluador marca los **primeros 10 resultados** de cada
consulta (P@10). Así los juicios alcanzan para las métricas de Diego.

## Pruebas de la interfaz

El servidor de pruebas está en http://localhost:5001 y guarda su base aparte, para no ensuciar las
estadísticas reales. En la tabla de abajo, anotar **OK** o lo que pasó.

### A. Búsqueda simple

| # | Qué hacer | Qué se espera | Resultado |
|---|---|---|---|
| A1 | Buscar la consulta 1 desde la portada. | Lista de 10 resultados, con el conteo y el tiempo arriba. | |
| A2 | Mirar los fragmentos de A1. | Las palabras de la consulta salen resaltadas, con contexto alrededor. | |
| A3 | Mirar las "fichas" de términos de A1. | Se ven los términos normalizados (`stegosaurus`, `live`) con su df. | |
| A4 | Hacer clic en un resultado. | Abre la **página original** (no el `.txt`). | |
| A5 | Ir a la página 2 y luego a la última. | La paginación funciona y el conteo cambia ("resultados 11–20"). | |
| A6 | Cambiar a 20 y a 50 resultados por página. | Se muestran 20 o 50, y la paginación se ajusta. | |
| A7 | Buscar las consultas 2 a 12. | Para cada una, ¿el primer resultado sirve para la necesidad? Anotar sí o no. | |

### B. Búsqueda avanzada

| # | Qué hacer | Qué se espera | Resultado |
|---|---|---|---|
| B1 | Consulta 7, sitio `nhm.ac.uk`. | Solo resultados de nhm.ac.uk, y menos en total. | |
| B2 | Consulta 4, tipo "noticias". | Solo noticias, con su etiqueta. | |
| B3 | Consulta 6, excluir `wikipedia`. | Ningún resultado contiene esa palabra. | |
| B4 | Consulta 8, obligatoria `titanosaur`. | Todos los resultados contienen "titanosaur". | |
| B5 | Consulta 1 con los perfiles P1, P2 y P3. | Las fichas cambian: P1 conserva `when` y `did`; P2 y P3 las quitan, y `live` pasa de df 4 473 a unos 18 000 porque junta "lives" y "living". El orden también cambia. | |
| B6 | Combinar sitio, tipo, excluida y perfil. | Todo se respeta a la vez, y el panel avanzado queda abierto. | |

### C. Casos raros

| # | Qué hacer | Qué se espera | Resultado |
|---|---|---|---|
| C1 | Buscar vacío o solo espacios. | Vuelve a la portada sin error. | |
| C2 | Buscar `the of and is`. | Aviso de que todas son palabras vacías. | |
| C3 | Buscar `xyzzyqwv`. | "No encontramos…" con sugerencias de ayuda. | |
| C4 | Buscar `paleontología` y `paleontologia`. | El mismo total. | |
| C5 | Buscar `<script>alert(1)</script>`. | El texto sale escrito tal cual, sin ventana emergente. | |
| C6 | Buscar con emoji o con caracteres chinos. | No falla. | |

### D. Estética y uso

| # | Qué hacer | Qué se espera | Resultado |
|---|---|---|---|
| D1 | Achicar la ventana (o abrir en el celular). | Se adapta sin desbordes. | |
| D2 | Revisar el menú (Buscar, Evaluar, Métricas). | Se ve bien; Evaluar y Métricas aparecen cuando Diego las integre. | |
| D3 | Revisar la portada. | Los ejemplos de consulta funcionan al hacer clic. | |

## Observaciones ya conocidas (no hace falta reportarlas)

- **Títulos con HTML.** Unos 15 títulos traen etiquetas como `<i>` y unos 9 traen entidades
  como `&amp;`. Se arregla antes de la entrega.
- **Páginas "Category:" de Wikipedia.** Salen muy arriba (por ejemplo, en la consulta 6). Está
  pendiente decidir si se bajan.
- **Títulos y textos pegados.** Algunos títulos y textos traen palabras pegadas, como
  "…EmailFacebookTwitter" o "ofTyrannosaurus". Vienen de la extracción del Proyecto 1.
- **Títulos que son URL.** Algunos PDF no tienen título y muestran la URL (consulta 4).
- **Ortografía británica.** `palaeontology` y `paleontology` dan resultados distintos en P2. Lo
  resuelve el desarrollo adicional A (expansión con el tesauro).
- **Errores de tipeo.** `velociraptr` da casi nada. Lo resuelve el desarrollo adicional B
  ("¿quisiste decir…?").
