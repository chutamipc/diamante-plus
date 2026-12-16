#!/usr/bin/env python3
# Diamante+ - sube los clips mas importantes a Google Drive con rclone
# Requiere un remoto de rclone llamado config.drive_remoto (lo autoriza Daniel una vez).
# Los archivos quedan PRIVADOS: no se crean enlaces publicos (nunca se usa "rclone link").

import json
import logging
import subprocess
from pathlib import Path

from diamante import config

log = logging.getLogger("diamante.drive")


def rclone(*args, timeout=600):
    return subprocess.run(["rclone", *args], capture_output=True, text=True, timeout=timeout)


def remoto_configurado():
    try:
        r = rclone("listremotes", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and f"{config.drive_remoto}:" in r.stdout.split()


def elegir_destacados(con, match_id):
    # Errores: muertes mas importantes (evitable=si primero, luego prioridad). Jugadas: todas las 3K+/clutch
    muertes = con.execute("""
        SELECT c.id, c.ruta, c.tipo, c.descripcion FROM clips c LEFT JOIN analisis_clips a ON a.clip_id = c.id
        WHERE c.match_id = ? AND c.tipo = 'muerte' AND c.drive_id IS NULL AND c.ruta != ''
              AND (a.clip_valido IS NULL OR a.clip_valido = 1)
        ORDER BY CASE a.evitable WHEN 'si' THEN 0 WHEN 'dudoso' THEN 1 ELSE 2 END, c.prioridad DESC
        LIMIT ?""", (match_id, config.destacados_por_partida)).fetchall()
    jugadas = con.execute("""SELECT id, ruta, tipo, descripcion FROM clips WHERE match_id = ? AND tipo = 'jugada'
                             AND drive_id IS NULL AND ruta != '' ORDER BY prioridad DESC""", (match_id,)).fetchall()
    return list(muertes) + list(jugadas)


def subir_destacados(con, match_id):
    # Devuelve cuantos clips se subieron (0 si Drive no esta configurado)
    if not remoto_configurado():
        log.info("Drive sin configurar (falta el remoto rclone '%s'): no se suben clips", config.drive_remoto)
        return 0
    dia = con.execute("SELECT dia_local, mapa FROM partidas WHERE match_id = ?", (match_id,)).fetchone()
    subidos = 0
    for c in elegir_destacados(con, match_id):
        origen = Path(c["ruta"])
        if not origen.exists():
            continue
        sub = config.drive_subcarpeta_errores if c["tipo"] == "muerte" else config.drive_subcarpeta_jugadas
        carpeta = f"{config.drive_carpeta}/{sub}"
        nombre = f"{dia['dia_local']} {dia['mapa']} {origen.name}"
        destino = f"{config.drive_remoto}:{carpeta}/{nombre}"
        r = rclone("copyto", str(origen), destino)
        if r.returncode != 0:
            log.warning("No se pudo subir %s a Drive: %s", origen.name, r.stderr.strip()[:200])
            continue
        info = rclone("lsjson", "--original", f"{config.drive_remoto}:{carpeta}", "--include", nombre, timeout=120)
        drive_id = None
        if info.returncode == 0:
            for item in json.loads(info.stdout or "[]"):
                if item.get("Name") == nombre:
                    drive_id = item.get("ID")
        with con:
            con.execute("UPDATE clips SET drive_id = ?, drive_carpeta = ? WHERE id = ?",
                        (drive_id or "", carpeta, c["id"]))
        subidos += 1
    log.info("Partida %s: %s clips subidos a Drive", match_id, subidos)
    return subidos
