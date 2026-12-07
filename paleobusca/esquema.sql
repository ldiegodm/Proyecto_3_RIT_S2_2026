-- Base de datos propia de la aplicacion PaleoBusca (instancia/paleobusca.db).
-- Es el contrato entre la busqueda (Luis Diego), la evaluacion y las metricas (Diego).
-- Ver CONTRATO.md para el significado de cada columna y ejemplos de uso.
--
-- Todas las fechas son texto ISO 8601 en hora local, por ejemplo 2026-12-06T21:15:03.
-- id_doc siempre es el id de la tabla documentos de arana.db (no la posicion dentro del indice).

-- ------------------------------------------------------------------ evaluacion
-- Una consulta de prueba: el texto que se busca y la necesidad de informacion que la motiva.
CREATE TABLE IF NOT EXISTS consultas (
    id        INTEGER PRIMARY KEY,
    texto     TEXT NOT NULL,              -- lo que se escribe en el buscador, en ingles
    necesidad TEXT,                       -- descripcion de la necesidad de informacion
    perfil    TEXT NOT NULL,              -- p1_base | p2_stemming | p3_completo
    fecha     TEXT NOT NULL
);

-- Un juicio de relevancia: una persona dice si un documento sirve para una consulta.
CREATE TABLE IF NOT EXISTS juicios (
    id_consulta INTEGER NOT NULL REFERENCES consultas(id),
    id_doc      INTEGER NOT NULL,         -- id en arana.db
    posicion    INTEGER NOT NULL,         -- lugar en que salio el resultado: 1, 2, 3...
    relevante   INTEGER NOT NULL CHECK (relevante IN (0, 1)),
    evaluador   TEXT NOT NULL,            -- nombre o alias de la persona evaluadora
    fecha       TEXT NOT NULL,
    PRIMARY KEY (id_consulta, id_doc, evaluador)   -- si cambia de opinion, se reemplaza
);

-- Ranking que devolvio el buscador cuando se creo una consulta de prueba (tabla propia de la
-- evaluacion). Se guardan las primeras `profundidad` posiciones ([evaluacion] en paleobusca.conf);
-- titulo, url, dominio y fragmento solo en las primeras k, que son las que se muestran para juzgar.
-- Asi todos los evaluadores juzgan la misma lista y las metricas saben que salio aunque no se juzgue.
CREATE TABLE IF NOT EXISTS resultados (
    id_consulta INTEGER NOT NULL REFERENCES consultas(id),
    posicion    INTEGER NOT NULL,         -- 1, 2, 3...
    id_doc      INTEGER NOT NULL,         -- id en arana.db
    puntaje     REAL,
    titulo      TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL DEFAULT '', -- url_original
    dominio     TEXT NOT NULL DEFAULT '',
    fragmento   TEXT NOT NULL DEFAULT '', -- HTML del fragmento resaltado (lo arma fragmentos.py)
    PRIMARY KEY (id_consulta, posicion)
);

-- ------------------------------------------------------------------ uso (estadisticas)
-- Cada busqueda que se hace, en el modo de busqueda o en el de evaluacion.
CREATE TABLE IF NOT EXISTS busquedas (
    id             INTEGER PRIMARY KEY,
    texto          TEXT NOT NULL,         -- consulta tal como se escribio
    terminos       TEXT NOT NULL,         -- consulta normalizada, terminos separados por espacio
    perfil         TEXT NOT NULL,
    filtros        TEXT NOT NULL,         -- JSON con los filtros de la busqueda avanzada
    num_resultados INTEGER NOT NULL,      -- total de documentos que cumplieron
    tiempo_ms      REAL NOT NULL,         -- tiempo de la consulta en el indice y filtros
    modo           TEXT NOT NULL CHECK (modo IN ('busqueda', 'evaluacion')),
    fecha          TEXT NOT NULL
);

-- Cada vez que alguien abre una pagina original desde los resultados.
CREATE TABLE IF NOT EXISTS clics (
    id_busqueda INTEGER REFERENCES busquedas(id),
    id_doc      INTEGER NOT NULL,         -- id en arana.db
    posicion    INTEGER NOT NULL,         -- lugar del resultado en el ranking (1, 2, ...)
    fecha       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_juicios_doc ON juicios(id_doc);
CREATE INDEX IF NOT EXISTS idx_consultas_texto ON consultas(texto);
CREATE INDEX IF NOT EXISTS idx_clics_busqueda ON clics(id_busqueda);
