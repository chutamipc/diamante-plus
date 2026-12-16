#!/usr/bin/env python3
# Diamante+ - identifica a que partida competitiva corresponde un video
# Compara el intervalo de tiempo del video con el de cada partida (inicio + duracion).

import re
import json
import logging
import subprocess
import urllib.parse
from pathlib import Path
from datetime import datetime, timedelta, timezone

from diamante import config

log = logging.getLogger("diamante.identificar")

# Nombre tipico de NVIDIA: "VALORANT 2026.12.15 - 21.03.12.01.mp4" (hora local). Formato No verificado.
patron_nombre_nvidia = re.compile(r"(\d{4})[.\-_](\d{2})[.\-_](\d{2})\D{1,4}(\d{2})[.\-_:](\d{2})[.\-_:](\d{2})")


def ahora_utc_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def a_datetime(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def ffprobe(ruta):
    # Devuelve la informacion de formato del video (duracion y etiquetas)
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", str(ruta)],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe no pudo leer {ruta}: {r.stderr.strip()[:200]}")
    return json.loads(r.stdout).get("format", {})


def datos_video(ruta):
    # Duracion y hora de inicio estimada de la grabacion
    ruta = Path(ruta)
    formato = ffprobe(ruta)
    duracion = float(formato.get("duration") or 0)
    etiquetas = {k.lower(): v for k, v in (formato.get("tags") or {}).items()}

    inicio, fuente = None, None
    if etiquetas.get("creation_time"):
        try:
            inicio = a_datetime(etiquetas["creation_time"])
            # Algunos programas ponen 1970 o la fecha de exportacion: descartar valores absurdos
            if inicio.year < 2020:
                inicio = None
            else:
                fuente = "creation_time"
        except ValueError:
            inicio = None
    if inicio is None:
        m = patron_nombre_nvidia.search(ruta.name)
        if m:
            a, me, d, h, mi, s = (int(x) for x in m.groups())
            try:
                inicio = datetime(a, me, d, h, mi, s, tzinfo=config.zona_ecuador).astimezone(timezone.utc)
                fuente = "nombre_archivo"
            except ValueError:
                inicio = None
    if inicio is None:
        # La hora de modificacion es el final de la grabacion
        fin = datetime.fromtimestamp(ruta.stat().st_mtime, tz=timezone.utc)
        inicio = fin - timedelta(seconds=duracion)
        fuente = "mtime"

    fin = inicio + timedelta(seconds=duracion)
    return {
        "duracion_s": round(duracion, 3),
        "inicio_video_utc": inicio.isoformat(timespec="seconds"),
        "fin_video_utc": fin.isoformat(timespec="seconds"),
        "fuente_hora": fuente,
    }


def solapamiento_s(a_ini, a_fin, b_ini, b_fin):
    return max(0.0, (min(a_fin, b_fin) - max(a_ini, b_ini)).total_seconds())


def mejor_partida(candidatas, ini_video, fin_video):
    # candidatas: lista de (match_id, inicio_dt, duracion_s). Devuelve (match_id, puntaje) o (None, 0)
    mejor, mejor_puntaje = None, 0.0
    for match_id, ini, dur in candidatas:
        fin = ini + timedelta(seconds=dur or 0)
        sol = solapamiento_s(ini_video, fin_video, ini, fin)
        diferencia_inicio = abs((ini - ini_video).total_seconds())
        if sol <= 0 and diferencia_inicio > config.tolerancia_identificacion_s:
            continue
        # Puntaje: fraccion de la partida cubierta por el video, penalizada por la diferencia de inicio
        cobertura = sol / max(dur or 1, 1)
        puntaje = cobertura - diferencia_inicio / 36000
        if sol <= 0:
            puntaje = 0.01 - diferencia_inicio / 1e6   # solo cercania, sin solapamiento
        if puntaje > mejor_puntaje:
            mejor, mejor_puntaje = match_id, puntaje
    return mejor, mejor_puntaje


def obtener_puuid(con, cliente=None):
    # Busca el puuid del jugador en una partida guardada; si no hay, lo pide a HenrikDev
    nombre = config.nombre_jugador.lower()
    for (crudo,) in con.execute("SELECT json_crudo FROM partidas ORDER BY inicio_utc DESC LIMIT 5"):
        for j in json.loads(crudo).get("players", []):
            if (j.get("name") or "").lower() == nombre:
                return j["puuid"]
    if cliente is None:
        from diamante.importar import ClienteHenrik
        cliente = ClienteHenrik()
    n = urllib.parse.quote(config.nombre_jugador)
    return cliente.pedir(f"/v2/account/{n}/{config.tag_jugador}")["data"]["puuid"]


def candidatas_bd(con, ini_video):
    desde = (ini_video - timedelta(hours=3)).isoformat()
    hasta = (ini_video + timedelta(hours=3)).isoformat()
    filas = con.execute("""SELECT match_id, inicio_utc, duracion_ms FROM partidas
                           WHERE inicio_utc BETWEEN ? AND ?""", (desde[:19], hasta[:19] + "Z")).fetchall()
    # inicio_utc viene como "2026-12-14T00:29:36.612Z": comparar como texto funciona por el formato ISO
    return [(f["match_id"], a_datetime(f["inicio_utc"]), (f["duracion_ms"] or 0) / 1000) for f in filas]


def buscar_en_henrik(con, ini_video, fin_video):
    # Pide las ultimas partidas competitivas y guarda la que coincida
    from diamante.importar import ClienteHenrik, guardar_partida
    cliente = ClienteHenrik()
    n = urllib.parse.quote(config.nombre_jugador)
    lista = cliente.pedir(f"/v4/matches/{config.region}/{config.plataforma}/{n}/{config.tag_jugador}"
                          f"?mode={config.modo}&size=10").get("data", [])
    candidatas = []
    for m in lista:
        meta = m.get("metadata", {})
        if not meta.get("match_id") or not meta.get("started_at"):
            continue
        candidatas.append((meta["match_id"], a_datetime(meta["started_at"]),
                           (meta.get("game_length_in_ms") or 0) / 1000))
    match_id, puntaje = mejor_partida(candidatas, ini_video, fin_video)
    if not match_id:
        return None
    existe = con.execute("SELECT 1 FROM partidas WHERE match_id = ?", (match_id,)).fetchone()
    if not existe:
        detalle = cliente.pedir(f"/v4/match/{config.region}/{match_id}")["data"]
        puuid = obtener_puuid(con, cliente)
        guardar_partida(con, detalle, puuid)
        log.info("Partida %s importada desde HenrikDev para el video", match_id)
    return match_id


def identificar_video(con, video_id):
    # Asigna match_id al video. Devuelve el match_id o None
    v = con.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    if v is None:
        raise ValueError(f"No existe el video {video_id}")
    datos = datos_video(v["ruta"])
    ini = a_datetime(datos["inicio_video_utc"])
    fin = a_datetime(datos["fin_video_utc"])
    with con:
        con.execute("""UPDATE videos SET duracion_s = ?, inicio_video_utc = ?, actualizado_en = datetime('now')
                       WHERE id = ?""", (datos["duracion_s"], datos["inicio_video_utc"], video_id))

    match_id, puntaje = mejor_partida(candidatas_bd(con, ini), ini, fin)
    origen = "bd"
    if not match_id:
        try:
            match_id = buscar_en_henrik(con, ini, fin)
            origen = "henrikdev"
        except Exception as e:  # sin internet o HenrikDev caido
            log.warning("No se pudo consultar HenrikDev: %s", e)
            match_id = None
    if not match_id:
        log.warning("Video %s sin partida que coincida (inicio %s, fuente %s)", video_id,
                    datos["inicio_video_utc"], datos["fuente_hora"])
        return None
    with con:
        con.execute("""UPDATE videos SET match_id = ?, estado = 'identificado', error = NULL,
                       actualizado_en = datetime('now') WHERE id = ?""", (match_id, video_id))
    log.info("Video %s -> partida %s (origen %s, hora por %s)", video_id, match_id, origen, datos["fuente_hora"])
    return match_id
