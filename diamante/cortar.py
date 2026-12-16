#!/usr/bin/env python3
# Diamante+ - corta clips del video: cada muerte del jugador y sus jugadas destacadas (3K+ y clutch ganado)
# Usa ffmpeg sin recodificar (-c copy): es rapido aunque el video pese varios GB.

import json
import logging
import subprocess
from pathlib import Path
from datetime import datetime, timedelta, timezone

from diamante import config

log = logging.getLogger("diamante.cortar")


def cortar_archivo(origen, destino, inicio_s, duracion_s):
    # Corta [inicio, inicio + duracion] sin recodificar
    destino.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{inicio_s:.3f}", "-i", str(origen), "-t", f"{duracion_s:.3f}",
           "-map", "0:v:0", "-map", "0:a?", "-c", "copy", "-avoid_negative_ts", "make_zero",
           "-movflags", "+faststart", str(destino)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not destino.exists() or destino.stat().st_size == 0:
        raise RuntimeError(f"ffmpeg no pudo cortar {destino.name}: {r.stderr.strip()[:200]}")


def jugadas_destacadas(partida, puuid):
    # Rondas con 3+ kills del jugador o clutch ganado. Devuelve lista de dicts
    equipo_de = {j["puuid"]: j["team_id"] for j in partida["players"]}
    mi_equipo = equipo_de[puuid]
    resultado = []
    for r, ronda in enumerate(partida["rounds"]):
        kills = sorted([k for k in partida["kills"] if k["round"] == r], key=lambda k: k["time_in_round_in_ms"])
        mias = [k for k in kills if k["killer"]["puuid"] == puuid]
        gano = ronda.get("winning_team") == mi_equipo
        # Clutch: quedo ultimo vivo de su equipo con enemigos vivos y su equipo gano
        vivos = {eq: {p for p, e in equipo_de.items() if e == eq} for eq in set(equipo_de.values())}
        inicio_clutch, rivales_clutch = None, 0
        for k in kills:
            v = k["victim"]["puuid"]
            if v in equipo_de:
                vivos[equipo_de[v]].discard(v)
            if inicio_clutch is None and vivos[mi_equipo] == {puuid}:
                rivales = sum(len(s) for e, s in vivos.items() if e != mi_equipo)
                if rivales >= 1:
                    inicio_clutch, rivales_clutch = k["time_in_match_in_ms"], rivales
        es_clutch = inicio_clutch is not None and gano and rivales_clutch >= 1
        if len(mias) >= 3 or (es_clutch and mias):
            t_ini = min([mias[0]["time_in_match_in_ms"]] + ([inicio_clutch] if es_clutch else []))
            t_fin = mias[-1]["time_in_match_in_ms"]
            partes = []
            if len(mias) >= 3:
                partes.append(f"{len(mias)}K")
            if es_clutch:
                partes.append(f"clutch 1v{rivales_clutch} ganado")
            resultado.append({
                "ronda": r, "t_ini_ms": t_ini, "t_fin_ms": t_fin,
                "prioridad": len(mias) * 2 + (rivales_clutch * 3 if es_clutch else 0),
                "descripcion": f"Ronda {r + 1}: " + " y ".join(partes),
            })
    return resultado


def prioridad_muerte(m):
    p = 1.0
    if m["primera_muerte"] and not m["ronda_ganada"]:
        p += 3
    elif m["primera_muerte"]:
        p += 1.5
    if not m["tradeada"]:
        p += 2
    if not m["ronda_ganada"]:
        p += 1
    return p


def descripcion_muerte(m):
    lado = m["lado"] if m["lado"] in ("ataque", "defensa") else "lado ?"
    rival = m["agente_rival"] or "rival"
    arma = f" ({m['arma_rival']})" if m["arma_rival"] else ""
    extra = []
    if m["primera_muerte"]:
        extra.append("primera muerte")
    if not m["tradeada"]:
        extra.append("sin venganza")
    seg = m["tiempo_ronda_ms"] // 1000
    texto = f"Ronda {m['ronda'] + 1} · {lado} · muere contra {rival}{arma} al segundo {seg}"
    return texto + (" · " + ", ".join(extra) if extra else "")


def cortar_clips(con, video_id):
    v = con.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    if v is None or v["offset_s"] is None:
        raise ValueError(f"El video {video_id} no esta alineado")
    match_id, offset, duracion = v["match_id"], v["offset_s"], v["duracion_s"] or 0
    partida = json.loads(con.execute("SELECT json_crudo FROM partidas WHERE match_id = ?", (match_id,)).fetchone()[0])
    yo = next(j for j in partida["players"] if (j.get("name") or "").lower() == config.nombre_jugador.lower())
    carpeta = config.carpeta_clips / match_id
    creados = []

    def registrar(tipo, ronda, t_evento_ms, ini, fin, prioridad, descripcion):
        ini, fin = max(0.0, ini), min(duracion, fin)
        if fin - ini < 3:
            log.info("Clip %s ronda %s fuera del video (%.1f-%.1f), se omite", tipo, ronda + 1, ini, fin)
            return
        destino = carpeta / f"{tipo}_r{ronda + 1:02d}_{t_evento_ms}.mp4"
        cortar_archivo(Path(v["ruta"]), destino, ini, fin - ini)
        with con:
            con.execute("""INSERT INTO clips (video_id, match_id, tipo, ronda, tiempo_partida_ms, inicio_s, fin_s,
                           ruta, prioridad, descripcion) VALUES (?,?,?,?,?,?,?,?,?,?)
                           ON CONFLICT(video_id, tipo, ronda, tiempo_partida_ms) DO UPDATE SET
                           inicio_s = excluded.inicio_s, fin_s = excluded.fin_s, ruta = excluded.ruta,
                           prioridad = excluded.prioridad, descripcion = excluded.descripcion""",
                        (video_id, match_id, tipo, ronda, t_evento_ms, round(ini, 3), round(fin, 3), str(destino),
                         prioridad, descripcion))
            fila = con.execute("""SELECT id FROM clips WHERE video_id = ? AND tipo = ? AND ronda = ?
                                  AND tiempo_partida_ms = ?""", (video_id, tipo, ronda, t_evento_ms)).fetchone()
        creados.append(fila[0])

    for m in con.execute("SELECT * FROM muertes WHERE match_id = ? ORDER BY tiempo_partida_ms", (match_id,)).fetchall():
        t = m["tiempo_partida_ms"] / 1000 + offset
        registrar("muerte", m["ronda"], m["tiempo_partida_ms"], t - config.clip_antes_s, t + config.clip_despues_s,
                  prioridad_muerte(m), descripcion_muerte(m))

    for j in jugadas_destacadas(partida, yo["puuid"]):
        ini = j["t_ini_ms"] / 1000 + offset - config.jugada_margen_s
        fin = j["t_fin_ms"] / 1000 + offset + config.jugada_margen_s
        registrar("jugada", j["ronda"], j["t_fin_ms"], ini, fin, j["prioridad"], j["descripcion"])

    with con:
        con.execute("UPDATE videos SET estado = 'cortado', actualizado_en = datetime('now') WHERE id = ?", (video_id,))
    log.info("Video %s: %s clips cortados en %s", video_id, len(creados), carpeta)
    return creados


def limpiar_clips_viejos(con):
    # Borra los archivos de clips viejos; la fila, el analisis y el enlace de Drive se quedan
    limite = (datetime.now(timezone.utc) - timedelta(days=config.dias_guardar_clips)).strftime("%Y-%m-%d %H:%M:%S")
    borrados = 0
    for c in con.execute("SELECT id, ruta FROM clips WHERE ruta != '' AND ruta IS NOT NULL AND creado_en < ?",
                         (limite,)).fetchall():
        try:
            Path(c["ruta"]).unlink(missing_ok=True)
        except OSError as e:
            log.warning("No se pudo borrar %s: %s", c["ruta"], e)
            continue
        with con:
            con.execute("UPDATE clips SET ruta = '' WHERE id = ?", (c["id"],))
        borrados += 1
    # Carpetas vacias
    if config.carpeta_clips.exists():
        for d in config.carpeta_clips.iterdir():
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
    if borrados:
        log.info("Clips viejos borrados: %s", borrados)
    return borrados
