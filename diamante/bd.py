# Diamante+ - base de datos SQLite (modo WAL + escritura segura ante cortes de luz)
# Esquema v2 (version 1.0): partidas, metricas, muertes, rango + videos, clips, analisis y cola de Gemini.

import sqlite3

from diamante.config import ruta_bd

version_esquema = 2

esquema = """
CREATE TABLE IF NOT EXISTS partidas (
    match_id        TEXT PRIMARY KEY,
    inicio_utc      TEXT NOT NULL,
    dia_local       TEXT NOT NULL,          -- fecha del "dia" Diamante+ (corte 04:00 Ecuador)
    mapa            TEXT,
    agente          TEXT,
    gano            INTEGER,                -- 1 gano, 0 perdio, NULL empate
    rondas_ganadas  INTEGER,
    rondas_perdidas INTEGER,
    duracion_ms     INTEGER,
    rango_en_partida TEXT,
    json_crudo      TEXT NOT NULL,          -- partida en formato HenrikDev v4 (o convertida a ese formato)
    importada_en    TEXT NOT NULL DEFAULT (datetime('now')),
    fuente          TEXT NOT NULL DEFAULT 'henrikdev'   -- henrikdev / riot_local
);

CREATE TABLE IF NOT EXISTS metricas (
    match_id         TEXT PRIMARY KEY REFERENCES partidas(match_id) ON DELETE CASCADE,
    kills INTEGER, muertes INTEGER, asistencias INTEGER,
    adr REAL, hs_pct REAL, kast_pct REAL,
    primeras_kills INTEGER, primeras_muertes INTEGER,
    trades_hechos INTEGER, muertes_tradeadas INTEGER,
    clutch_jugados INTEGER, clutch_ganados INTEGER,
    ataque_kills INTEGER, ataque_muertes INTEGER, ataque_rondas INTEGER,
    defensa_kills INTEGER, defensa_muertes INTEGER, defensa_rondas INTEGER,
    lobby_adr REAL, lobby_hs_pct REAL, lobby_kast_pct REAL,
    json_completo    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS muertes (
    match_id          TEXT NOT NULL REFERENCES partidas(match_id) ON DELETE CASCADE,
    ronda             INTEGER NOT NULL,
    tiempo_partida_ms INTEGER NOT NULL,     -- para cortar el clip
    tiempo_ronda_ms   INTEGER NOT NULL,
    lado              TEXT,                 -- ataque / defensa
    arma_rival        TEXT,
    agente_rival      TEXT,
    x INTEGER, y INTEGER,                   -- posicion donde mori (para el mapa de calor)
    primera_muerte    INTEGER NOT NULL DEFAULT 0,
    tradeada          INTEGER NOT NULL DEFAULT 0,
    ronda_ganada      INTEGER,
    PRIMARY KEY (match_id, ronda, tiempo_ronda_ms)
);

CREATE TABLE IF NOT EXISTS rango_historial (
    match_id   TEXT PRIMARY KEY,
    fecha_utc  TEXT NOT NULL,
    rango      TEXT,
    rr         INTEGER,
    cambio_rr  INTEGER,
    elo        INTEGER
);

-- Un video que llega desde la PC
CREATE TABLE IF NOT EXISTS videos (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    archivo              TEXT NOT NULL UNIQUE,      -- nombre original del archivo
    ruta                 TEXT NOT NULL,             -- ruta actual (trabajo/) o '' si ya se borro
    tamano_bytes         INTEGER,
    duracion_s           REAL,
    inicio_video_utc     TEXT,                      -- hora estimada en que empezo la grabacion
    match_id             TEXT REFERENCES partidas(match_id),
    offset_s             REAL,                      -- tiempo_video_s = tiempo_partida_ms/1000 + offset_s
    metodo_alineacion    TEXT,                      -- ocr_killfeed / inicio_partida / manual
    confianza_alineacion REAL,                      -- 0 a 1
    estado               TEXT NOT NULL DEFAULT 'recibido',
                         -- recibido / identificado / alineado / cortado / completo / error
    error                TEXT,
    recibido_en          TEXT NOT NULL DEFAULT (datetime('now')),
    actualizado_en       TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Un clip cortado del video: una muerte o una jugada destacada
CREATE TABLE IF NOT EXISTS clips (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id          INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    match_id          TEXT NOT NULL REFERENCES partidas(match_id),
    tipo              TEXT NOT NULL,           -- muerte / jugada
    ronda             INTEGER NOT NULL,        -- indice 0 (ronda 1 = 0)
    tiempo_partida_ms INTEGER NOT NULL,        -- momento del evento (muerte o ultima kill de la jugada)
    inicio_s          REAL NOT NULL,           -- inicio del clip dentro del video
    fin_s             REAL NOT NULL,
    ruta              TEXT,                    -- archivo del clip ('' si ya se borro)
    prioridad         REAL NOT NULL DEFAULT 0, -- mayor = mas importante
    descripcion       TEXT,                    -- texto corto: "Ronda 7, primera muerte contra Jett (Vandal)"
    drive_id          TEXT,                    -- id del archivo en Google Drive (si se subio)
    drive_carpeta     TEXT,
    creado_en         TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (video_id, tipo, ronda, tiempo_partida_ms)
);

-- Resultado del analisis de Gemini de un clip
CREATE TABLE IF NOT EXISTS analisis_clips (
    clip_id         INTEGER PRIMARY KEY REFERENCES clips(id) ON DELETE CASCADE,
    modelo          TEXT NOT NULL,
    clip_valido     INTEGER NOT NULL,      -- 0 si el clip no muestra la muerte (mala alineacion)
    error_principal TEXT,
    evitable        TEXT,                  -- si / no / dudoso
    explicacion     TEXT,
    consejo         TEXT,
    momento_clave   TEXT,                  -- MM:SS dentro del clip
    confianza       REAL,
    json_completo   TEXT NOT NULL,
    tokens_entrada  INTEGER,
    tokens_salida   INTEGER,
    analizado_en    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Cola de clips pendientes de analizar (sobrevive a reinicios y al limite diario)
CREATE TABLE IF NOT EXISTS cola_gemini (
    clip_id          INTEGER PRIMARY KEY REFERENCES clips(id) ON DELETE CASCADE,
    estado           TEXT NOT NULL DEFAULT 'pendiente',   -- pendiente / hecho / descartado
    intentos         INTEGER NOT NULL DEFAULT 0,
    proximo_intento  TEXT NOT NULL DEFAULT (datetime('now')),
    ultimo_error     TEXT,
    encolado_en      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Resumen diario escrito por IA
CREATE TABLE IF NOT EXISTS resumenes_ia (
    dia_local   TEXT PRIMARY KEY,
    texto       TEXT NOT NULL,
    modelo      TEXT NOT NULL,
    creado_en   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Uso diario de Gemini (para respetar el tope propio)
CREATE TABLE IF NOT EXISTS uso_gemini (
    dia_utc         TEXT PRIMARY KEY,
    peticiones      INTEGER NOT NULL DEFAULT 0,
    tokens_entrada  INTEGER NOT NULL DEFAULT 0,
    tokens_salida   INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_partidas_dia ON partidas(dia_local);
CREATE INDEX IF NOT EXISTS idx_muertes_partida ON muertes(match_id);
CREATE INDEX IF NOT EXISTS idx_clips_match ON clips(match_id);
CREATE INDEX IF NOT EXISTS idx_cola_estado ON cola_gemini(estado, proximo_intento);
"""


def migrar(con):
    # Agrega columnas nuevas a BD creadas con el esquema v1
    columnas = {f[1] for f in con.execute("PRAGMA table_info(partidas)")}
    if "fuente" not in columnas:
        con.execute("ALTER TABLE partidas ADD COLUMN fuente TEXT NOT NULL DEFAULT 'henrikdev'")
    con.execute(f"PRAGMA user_version = {version_esquema}")


def conectar():
    # Abre la BD con ajustes seguros para una Pi con fuente debil
    ruta_bd.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta_bd, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=FULL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript(esquema)
    migrar(con)
    con.commit()
    ruta_bd.chmod(0o600)
    return con
