# Contrato entre búsqueda, evaluación y métricas

Este documento fija lo que comparten las tres partes de la aplicación, para que cada una se
desarrolle sin estorbar a las otras. La búsqueda ya está hecha y sigue este contrato. La evaluación
y las métricas se construyen encima.

## 1. Base de datos de la aplicación

Es un SQLite propio, en `instancia/paleobusca.db`. La aplicación lo crea al arrancar con
`paleobusca/esquema.sql`. Nunca se escribe en `arana.db`, que se abre en modo de solo lectura.

Convenciones:
- `id_doc` es **siempre** el `id` de la tabla `documentos` de `arana.db`. No es la posición del
  documento dentro del índice.
- `posicion` empieza en 1: es el lugar en que salió el resultado en el ranking.
- Las fechas son texto ISO 8601 en hora local, por ejemplo `2026-12-06T21:15:03`.

### `consultas`: consultas de prueba de la evaluación

| Columna | Tipo | Significado |
|---|---|---|
| `id` | INTEGER PK | |
| `texto` | TEXT | Lo que se escribe en el buscador, en inglés |
| `necesidad` | TEXT | Descripción de la necesidad de información (la redacta Marlon) |
| `perfil` | TEXT | `p1_base`, `p2_stemming` o `p3_completo` |
| `fecha` | TEXT | Cuándo se creó |

### `juicios`: juicios de relevancia

| Columna | Tipo | Significado |
|---|---|---|
| `id_consulta` | INTEGER | Referencia a `consultas.id` |
| `id_doc` | INTEGER | `id` en `arana.db` |
| `posicion` | INTEGER | Lugar del documento en el ranking del perfil de esa consulta (1, 2, …) |
| `relevante` | INTEGER | 1 si es relevante y 0 si no lo es |
| `evaluador` | TEXT | Nombre o alias de la persona |
| `fecha` | TEXT | Cuándo se juzgó |

La llave primaria es `(id_consulta, id_doc, evaluador)`. Si una persona cambia de opinión, se
reemplaza su juicio (`INSERT ... ON CONFLICT DO UPDATE`) y no se duplica.

Hay una fila de `consultas` por texto y perfil. El modo de evaluación juzga los tres perfiles juntos
(*pooling*): muestra mezclados los primeros k de cada uno, en orden aleatorio, y escribe cada juicio
en cada consulta (perfil) cuyo ranking guardado contiene el documento, con la posición que tuvo ahí.
Por eso `posicion` es el lugar en el ranking del perfil, no el lugar en la página de juicios.

### `resultados`: ranking guardado (propia de la evaluación)

| Columna | Tipo | Significado |
|---|---|---|
| `id_consulta`, `posicion` | INTEGER | Llave primaria: consulta y lugar en su ranking (1, 2, …) |
| `id_doc`, `puntaje` | INTEGER, REAL | Documento y su coseno |
| `titulo`, `url`, `dominio`, `fragmento` | TEXT | Lo que se mostró para juzgar (solo en las primeras k) |

Se llena cuando se crea una consulta de prueba, hasta `profundidad` posiciones (`[evaluacion]` en
`paleobusca.conf`). Así todos los evaluadores juzgan la misma lista aunque cambie el índice o el
tesauro, y las métricas saben qué documentos salieron aunque nadie los haya juzgado.

### `busquedas` y `clics`: registro de uso

Los llena la búsqueda y sirven para la sección "Estadísticas de uso" del documento.

| `busquedas` | Significado |
|---|---|
| `texto`, `terminos` | Consulta tal como se escribió y ya normalizada |
| `perfil`, `filtros` | Índice usado y filtros de la búsqueda avanzada (JSON). Si la consulta se expandió con el tesauro, el JSON trae `"expansion": [términos agregados]`; si se desactivó, `"sin_expansion": true` |
| `num_resultados`, `tiempo_ms` | Total de documentos que cumplieron y tiempo de la consulta |
| `modo` | `busqueda` o `evaluacion`: el modo de evaluación debe registrar sus búsquedas con `modo="evaluacion"` |

| `clics` | Significado |
|---|---|
| `id_busqueda`, `id_doc`, `posicion` | Qué resultado se abrió, de cuál búsqueda y en qué lugar estaba |

## 2. API de Python para buscar

El modo de evaluación **no** tiene que reimplementar la búsqueda. Usa el mismo `Buscador`, que ya
está cargado en la aplicación:

```python
from flask import current_app
from paleobusca import bd
from paleobusca.buscador import Filtros

buscador = current_app.config["BUSCADOR"]
respuesta = buscador.buscar("feathered dinosaurs", perfil="p2_stemming", filtros=Filtros())
respuesta.ranking        # [(id_doc, puntaje)] completo, de mayor a menor
respuesta.terminos       # [(termino, df)] de la consulta normalizada
respuesta.tiempo_ms
respuesta.expansion      # [(termino, df, expresion)] agregados por el tesauro (expandir=False los quita)

# Los primeros 10, con título, URL original y fragmento resaltado, listos para la plantilla:
resultados = buscador.resultados(respuesta, desde=0, cuantos=10)
# [{posicion, id_doc, puntaje, titulo, url, dominio, host, tipo, fecha, palabras, fragmento}]

bd.registrar_busqueda(respuesta, modo="evaluacion")   # para las estadísticas de uso
conexion = bd.obtener()                               # conexión sqlite3 a instancia/paleobusca.db
```

Para las métricas, el ranking completo de una consulta (`respuesta.ranking`) más los juicios
alcanzan para calcular P@10, MAP, nDCG@10, MRR y el *recall* relativo con *pooling*.

## 3. Cómo se integra cada parte

- Cada parte es un *Blueprint* de Flask en su propio archivo dentro de `paleobusca/`:
  `rutas_evaluacion.py` (Blueprint `evaluacion`, prefijo `/evaluar`) y `rutas_metricas.py`
  (Blueprint `metricas`, prefijo `/metricas`).
- La vista principal de cada Blueprint se llama `inicio`. El menú superior muestra
  "Evaluar" y "Métricas" en cuanto existan los *endpoints* `evaluacion.inicio` y `metricas.inicio`.
- Se registran en `crear_app()`, en `paleobusca/__init__.py`, junto al de búsqueda.
- Las plantillas extienden `base.html` (`{% extends "base.html" %}` y `{% block contenido %}`) y
  usan las variables de color de `static/estilo.css`, para que la estética sea la misma.
- Chart.js se puede servir desde `paleobusca/static/` para que la aplicación funcione sin internet.
