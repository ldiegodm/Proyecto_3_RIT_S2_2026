# Evaluación y métricas

*Sección para el documento final. Autor: Diego. Los números de la sección 5 salen de
`python herramientas/exportar_informe.py` (archivo `exportes/informe.md`) después de las sesiones con
evaluadores.*

## 1. Qué se evalúa

Se evalúa la **efectividad** de PaleoBusca: si los documentos que devuelve sirven para la necesidad
de información de la persona. Se sigue el método de colección de prueba de Cranfield que usa TREC
(Voorhees y Harman, 2005; Manning et al., 2008, §8.1), que tiene tres partes:

1. una colección de documentos: las páginas que descargó la araña (proyecto 1) e indexó el
   indexador manual (proyecto 2);
2. un conjunto de **necesidades de información**, cada una con una consulta. Las prepara Marlon a
   partir de lo que realmente se descargó;
3. **juicios de relevancia** binarios (relevante o no relevante) que dan personas reales con el modo de
   evaluación de la aplicación.

La relevancia se juzga contra la necesidad de información y no contra las palabras de la consulta: un
documento que contiene `stegosaurus` pero no dice cuándo vivió no es relevante para *¿cuándo vivió
Stegosaurus?* (Manning et al., 2008, §8.1). Por eso la página de juicios muestra la necesidad completa
arriba de los resultados.

## 2. Modo de evaluación

Es una ruta propia (`/evaluar`), separada de la búsqueda simple, como pide el enunciado.

**Flujo.** La persona escribe su nombre o un alias, elige una consulta de prueba y marca cada
resultado como *Relevante* o *No relevante*. Puede abrir la página original (`url_original` de
`arana.db`) en otra pestaña, y ve el mismo fragmento resaltado de la búsqueda simple para no tener que
abrir todas. Puede volver a una consulta y cambiar un juicio: se guarda el último. «Guardar y seguir»
lleva a la siguiente consulta de prueba que esa persona no ha juzgado.

**Búsqueda.** El modo de evaluación no tiene su propio buscador: usa el mismo `Buscador` de la
aplicación (coseno sobre el índice manual, con la expansión del tesauro), así que se evalúa
exactamente lo que ve quien busca. Cada consulta se busca en los tres índices (P1 base, P2 stemming y
P3 completo) y cada búsqueda queda en la tabla `busquedas` con `modo = "evaluacion"`, separada de las
búsquedas normales en las estadísticas de uso. Los perfiles, k, la profundidad y la expansión se
configuran en la sección `[evaluacion]` de `paleobusca.conf`.

**Decisiones y por qué:**

| Decisión | Por qué | Fuente |
|---|---|---|
| Juicios binarios (relevante / no relevante) | Son los que usan TREC y las métricas clásicas (P@k, MAP). Una escala graduada pide más tiempo y da menos acuerdo con evaluadores no expertos. | Voorhees y Harman (2005); Manning et al. (2008, §8.1) |
| Se juzgan los primeros k = 10 de cada perfil | Es la primera página de resultados, lo que una persona revisa de verdad. Las consultas web casi nunca pasan de la primera página. | Jansen y Spink (2006) |
| *Pooling*: se juntan los primeros 10 de cada perfil, sin repetir | Con una sola sesión se juzgan los tres perfiles a la vez, y los relevantes que encuentra un perfil sirven para medir el recall de los otros. Es el método de TREC. Como los perfiles coinciden en buena parte, quedan entre 13 y 19 páginas por consulta (medido con las 5 consultas de ejemplo), no 30. | Sparck Jones y van Rijsbergen (1975); Zobel (1998) |
| Los resultados del pool se muestran en un orden aleatorio fijo, sin puntaje ni perfil | El evaluador no sabe de qué sistema viene cada resultado ni en qué lugar quedó. Las personas tienden a creer que lo que está más arriba es más relevante (sesgo de posición). | Joachims et al. (2005) |
| El mismo orden para todos los evaluadores | Los juicios de distintas personas son comparables (acuerdo, kappa). | — |
| Se guarda el ranking de cada perfil (`resultados`) hasta la posición 100 | Todos juzgan la misma lista aunque se reconstruya el índice o cambie el tesauro, y las métricas saben qué salió aunque nadie lo haya juzgado. Con 100 posiciones, un documento que P1 puso 3.º y P3 puso 25.º cuenta como recuperado por P3 en su AP. | trec_eval (Voorhees y Harman, 2005) |

**Base de datos** (`instancia/paleobusca.db`, esquema en `paleobusca/esquema.sql`, contrato en
`CONTRATO.md`):

```
consultas(id, texto, necesidad, perfil, fecha)
juicios(id_consulta, id_doc, posicion, relevante, evaluador, fecha)   -- PRIMARY KEY(id_consulta, id_doc, evaluador)
resultados(id_consulta, posicion, id_doc, puntaje, titulo, url, dominio, fragmento)   -- tabla propia
```

Hay una fila de `consultas` por cada texto y perfil. Cuando alguien juzga un documento del pool, se
escribe un juicio en cada consulta (perfil) cuyo ranking guardado contiene ese documento, con la
posición que tuvo en ella. Así, con una sola tabla, se pueden calcular las métricas de cada perfil por
separado.

## 3. De varios juicios a uno

**Juicio final por mayoría.** Si varias personas juzgaron el mismo documento para la misma consulta,
gana la mayoría; en empate se considera relevante (basta que la mitad lo encontrara útil). Es la forma
más común de combinar juicios de varios evaluadores (Alonso y Mizzaro, 2012).

**Acuerdo entre evaluadores.** Las personas no siempre coinciden: en TREC, los conjuntos de
documentos relevantes de dos evaluadores distintos se solapan menos de la mitad, y aun así el orden
de los sistemas casi no cambia según quién juzgue (Voorhees, 2000). Se informa:

- el **acuerdo observado**: fracción de pares de juicios iguales sobre los documentos que juzgaron dos
  o más personas;
- el **kappa de Cohen** (Cohen, 1960), que descuenta el acuerdo que se daría por azar:
  `κ = (P(A) − P(E)) / (1 − P(E))`. Se promedia sobre todos los pares de evaluadores. Manning et al.
  (2008, §8.5) toman κ > 0,8 como buen acuerdo, entre 0,67 y 0,8 como aceptable y menos de 0,67 como
  dudoso.

## 4. Métricas

Notación: `rel_i` es 1 si el resultado en la posición `i` es relevante; `R` es la cantidad de
relevantes conocidos para la consulta. Lo que nadie juzgó cuenta como no relevante (convención de
TREC). R sale del pooling: son los documentos relevantes encontrados por cualquiera de los perfiles.

| Métrica | Fórmula | Qué responde | Fuente |
|---|---|---|---|
| **P@10** | `(Σ_{i≤10} rel_i) / 10` | ¿Cuántos de la primera página sirven? | Manning et al. (2008, §8.4) |
| **AP / MAP** | `AP = (1/R) Σ_{i: rel_i=1} P@i`; MAP es la media de AP | ¿Quedan arriba los relevantes y se encuentran todos? Es la métrica de referencia de TREC. | Manning et al. (2008, §8.4); Voorhees y Harman (2005) |
| **nDCG@10** | `DCG@10 = Σ_{i≤10} rel_i / log2(i+1)`, dividido entre el DCG del orden ideal | ¿Qué tan bueno es el orden? Un relevante en la posición 1 vale más que en la 8. | Järvelin y Kekäläinen (2002) |
| **MRR** | media de `1 / posición del primer relevante` | ¿Qué tan pronto aparece la primera respuesta útil? | Voorhees (1999) |
| **Recall relativo@10** | `(Σ_{i≤10} rel_i) / R` | ¿Qué fracción de lo relevante conocido se encontró? Es relativo: el total real de la colección no se conoce. | Manning et al. (2008, §8.5); Zobel (1998) |
| R-precisión | `P@R` | Complementa a MAP con un solo número | Manning et al. (2008, §8.4) |

La página de métricas (`/metricas`) muestra cada métrica por consulta y el promedio por perfil, con
estos gráficos (Chart.js 4.4.1, servido por la propia aplicación para que funcione sin internet):

1. barras con P@10, MAP, nDCG@10, MRR y recall relativo de cada perfil;
2. P@k para k = 1…10;
3. la curva precisión-recall interpolada en 11 puntos (Manning et al., 2008, fig. 8.3);
4. AP por consulta y perfil;
5. juicios por día (estadística de uso).

**Comparación justa entre perfiles.** Los promedios por perfil se dan también solo con las consultas
evaluadas en todos los perfiles. Las consultas sin ningún relevante conocido no entran en los promedios
(así lo hace `trec_eval`) y se listan aparte.

**Significancia.** Con pocas consultas, una diferencia de MAP puede ser casualidad. Para cada par de
perfiles (P1–P2, P1–P3, P2–P3) se usa la **prueba de aleatorización pareada** sobre los valores por consulta, recomendada para evaluación en RI por
Smucker et al. (2007): si los perfiles fueran equivalentes, en cada consulta daría igual cuál es cuál,
así que se cambia el signo de las diferencias de todas las formas posibles (exacta hasta 16 consultas)
y se cuenta cuántas veces se obtiene una diferencia tan grande como la observada. Un valor p menor que
0,05 indica una diferencia real.

**Exportación.** Todo se descarga en CSV desde la página (o con `herramientas/exportar_informe.py`):
juicios, métricas por consulta, resumen por perfil, curvas y estadísticas de uso.

## 5. Resultados

*(Pegar aquí las tablas de `exportes/informe.md`: resumen por perfil, prueba de significancia, por
consulta, estadísticas de uso y acuerdo; y las capturas de los gráficos de `/metricas`.)*

Preguntas que conviene responder con los números (sirven para las conclusiones):

- ¿Qué perfil tiene mejor MAP y nDCG@10? ¿La diferencia es significativa (valor p)?
- ¿P@10 es alto pero el recall relativo bajo, o al revés? ¿Qué dice eso del perfil?
- ¿En qué consultas falla PaleoBusca (AP bajo)? ¿Por qué: la colección no tiene el tema,
  la normalización separa formas que deberían unirse, o la consulta es ambigua?
- ¿El MRR es alto (la primera respuesta útil sale arriba) aunque P@10 sea bajo?
- ¿Cuánto coincidieron los evaluadores (kappa)? Si es bajo, ¿las necesidades eran ambiguas?

## 6. Limitaciones

- **Recall relativo**: solo cuenta los relevantes que encontró algún perfil. Un documento relevante
  que ninguno recuperó no se conoce (es la limitación conocida del pooling; Zobel, 1998).
- **Pocas consultas y evaluadores**: TREC usa 50 temas; con menos consultas la varianza es alta. Por
  eso se informa el valor p.
- **Evaluadores no expertos**: juzgan estudiantes y conocidos, no paleontólogos. Coincide con el
  colectivo meta de PaleoBusca (12 a 25 años), pero puede bajar el acuerdo.
- **Juicios binarios**: no distinguen una página excelente de una apenas útil (nDCG lo permitiría
  con relevancia graduada).

## Bibliografía

- Alonso, O. y Mizzaro, S. (2012). Using crowdsourcing for TREC relevance assessment. *Information Processing & Management*, 48(6), 1053–1066.
- Cohen, J. (1960). A coefficient of agreement for nominal scales. *Educational and Psychological Measurement*, 20(1), 37–46.
- Jansen, B. J. y Spink, A. (2006). How are we searching the World Wide Web? A comparison of nine search engine transaction logs. *Information Processing & Management*, 42(1), 248–263.
- Järvelin, K. y Kekäläinen, J. (2002). Cumulated gain-based evaluation of IR techniques. *ACM Transactions on Information Systems*, 20(4), 422–446.
- Joachims, T., Granka, L., Pan, B., Hembrooke, H. y Gay, G. (2005). Accurately interpreting clickthrough data as implicit feedback. *Proceedings of SIGIR 2005*, 154–161.
- Manning, C. D., Raghavan, P. y Schütze, H. (2008). *Introduction to Information Retrieval*, cap. 8 (Evaluation in information retrieval). Cambridge University Press.
- Smucker, M. D., Allan, J. y Carterette, B. (2007). A comparison of statistical significance tests for information retrieval evaluation. *Proceedings of CIKM 2007*, 623–632.
- Sparck Jones, K. y van Rijsbergen, C. J. (1975). *Report on the need for and provision of an "ideal" information retrieval test collection*. British Library Research and Development Report 5266, University of Cambridge.
- Voorhees, E. M. (1999). The TREC-8 question answering track report. *Proceedings of TREC-8*, 77–82.
- Voorhees, E. M. (2000). Variations in relevance judgments and the measurement of retrieval effectiveness. *Information Processing & Management*, 36(5), 697–716.
- Voorhees, E. M. y Harman, D. K. (Eds.) (2005). *TREC: Experiment and Evaluation in Information Retrieval*. MIT Press.
- Zobel, J. (1998). How reliable are the results of large-scale information retrieval experiments? *Proceedings of SIGIR 1998*, 307–314.
