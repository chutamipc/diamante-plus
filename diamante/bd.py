# Diamante+ - base de datos SQLite (modo WAL + escritura segura ante cortes de luz)

import sqlite3

from diamante.config import ruta_bd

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
    json_crudo      TEXT NOT NULL,          -- respuesta completa de HenrikDev v4
    importada_en    TEXT NOT NULL DEFAULT (datetime('now'))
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

CREATE INDEX IF NOT EXISTS idx_partidas_dia ON partidas(dia_local);
CREATE INDEX IF NOT EXISTS idx_muertes_partida ON muertes(match_id);
"""


def conectar():
    # Abre la BD con ajustes seguros para una Pi con fuente debil
    ruta_bd.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta_bd)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=FULL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(esquema)
    ruta_bd.chmod(0o600)
    return con
