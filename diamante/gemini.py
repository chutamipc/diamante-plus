#!/usr/bin/env python3
# Diamante+ - analisis de clips de muertes con Gemini (nivel gratis)
# Cada clip va con el contexto exacto de HenrikDev; Gemini responde JSON con un esquema fijo.
# Pruebas sin gastar cuota: DIAMANTE_SIN_GEMINI=1

import os
import json
import math
import time
import logging
from pathlib import Path
from typing import Literal
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field

from diamante import config

log = logging.getLogger("diamante.gemini")

errores_posibles = ("sin_apoyo", "peek_sin_utilidad", "re_peek", "mira_mal_colocada", "disparo_en_movimiento",
                    "posicion_expuesta", "rotacion_o_timing", "superado_en_duelo", "utilidad_enemiga",
                    "inevitable", "otro")
max_intentos = 5


class Aspectos(BaseModel):
    posicionamiento: str = Field(description="Como estaba ubicado y si se expuso a mas de un angulo")
    uso_utilidad: str = Field(description="Si uso habilidades antes del duelo y si las tenia disponibles")
    mira: str = Field(description="Altura y colocacion de la mira antes del contacto")
    movimiento: str = Field(description="Si disparo quieto o en movimiento, counter-strafe")
    apoyo_equipo: str = Field(description="Si tenia companeros cerca para vengarlo o apoyarlo")


class AnalisisClip(BaseModel):
    clip_valido: bool = Field(description="false si el clip no muestra la muerte del jugador")
    que_paso: str = Field(description="Descripcion breve y concreta de lo que se ve, en espanol")
    error_principal: Literal["sin_apoyo", "peek_sin_utilidad", "re_peek", "mira_mal_colocada",
                             "disparo_en_movimiento", "posicion_expuesta", "rotacion_o_timing",
                             "superado_en_duelo", "utilidad_enemiga", "inevitable", "otro"]
    evitable: Literal["si", "no", "dudoso"]
    explicacion: str = Field(description="Por que murio, en 1-3 frases")
    consejo: str = Field(description="Que hacer distinto la proxima vez, accionable, 1-2 frases")
    momento_clave: str = Field(description="Segundo del clip donde se decide la muerte, formato MM:SS")
    confianza: float = Field(description="Confianza del analisis entre 0 y 1", ge=0, le=1)
    aspectos: Aspectos


def sin_gemini():
    return os.environ.get("DIAMANTE_SIN_GEMINI") == "1"


def obtener_cliente():
    from google import genai
    return genai.Client(api_key=config.leer_clave("GEMINI_API_KEY"))


def hoy_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def ahora_sql(desplazamiento_h=0.0):
    return (datetime.now(timezone.utc) + timedelta(hours=desplazamiento_h)).strftime("%Y-%m-%d %H:%M:%S")


def registrar_uso(con, tokens_entrada, tokens_salida):
    with con:
        con.execute("""INSERT INTO uso_gemini (dia_utc, peticiones, tokens_entrada, tokens_salida) VALUES (?, 1, ?, ?)
                       ON CONFLICT(dia_utc) DO UPDATE SET peticiones = peticiones + 1,
                       tokens_entrada = tokens_entrada + excluded.tokens_entrada,
                       tokens_salida = tokens_salida + excluded.tokens_salida""",
                    (hoy_utc(), tokens_entrada or 0, tokens_salida or 0))


def peticiones_hoy(con):
    f = con.execute("SELECT peticiones FROM uso_gemini WHERE dia_utc = ?", (hoy_utc(),)).fetchone()
    return f[0] if f else 0


# ---------- Contexto de la muerte desde HenrikDev ----------

def contexto_muerte(con, clip):
    partida = json.loads(con.execute("SELECT json_crudo FROM partidas WHERE match_id = ?",
                                     (clip["match_id"],)).fetchone()[0])
    nombre = config.nombre_jugador.lower()
    yo = next(j for j in partida["players"] if (j.get("name") or "").lower() == nombre)
    puuid, mi_equipo = yo["puuid"], yo["team_id"]
    equipo_de = {j["puuid"]: j["team_id"] for j in partida["players"]}
    agente_de = {j["puuid"]: j["agent"]["name"] for j in partida["players"]}
    r = clip["ronda"]
    kills = sorted([k for k in partida["kills"] if k["round"] == r], key=lambda k: k["time_in_round_in_ms"])
    muerte = next((k for k in kills if k["victim"]["puuid"] == puuid
                   and k["time_in_match_in_ms"] == clip["tiempo_partida_ms"]), None)
    fila_m = con.execute("""SELECT lado, primera_muerte, tradeada FROM muertes WHERE match_id = ? AND ronda = ?
                            AND tiempo_partida_ms = ?""", (clip["match_id"], r, clip["tiempo_partida_ms"])).fetchone()

    ganadas = sum(1 for x in partida["rounds"][:r] if x.get("winning_team") == mi_equipo)
    perdidas = r - ganadas
    mi_ronda = next((s for s in partida["rounds"][r].get("stats", []) if s["player"]["puuid"] == puuid), {})
    eco = mi_ronda.get("economy") or {}
    arma_propia = (eco.get("weapon") or {}).get("name") or "desconocida"
    escudo = (eco.get("armor") or {}).get("name") or "sin escudo"

    vivos_mios, vivos_rivales, distancia, mis_kills_antes = 5, 5, None, 0
    if muerte:
        antes = [k for k in kills if k["time_in_round_in_ms"] < muerte["time_in_round_in_ms"]]
        vivos_mios = 5 - sum(1 for k in antes if equipo_de.get(k["victim"]["puuid"]) == mi_equipo)
        vivos_rivales = 5 - sum(1 for k in antes if equipo_de.get(k["victim"]["puuid"]) != mi_equipo)
        mis_kills_antes = sum(1 for k in antes if k["killer"]["puuid"] == puuid)
        locs = {p["player"]["puuid"]: p["location"] for p in (muerte.get("player_locations") or [])}
        mi_pos = locs.get(puuid) or muerte.get("location")
        companeros = [locs[p] for p in locs if equipo_de.get(p) == mi_equipo and p != puuid]
        if mi_pos and companeros:
            distancia = min(math.dist((mi_pos["x"], mi_pos["y"]), (c["x"], c["y"])) for c in companeros) / 100
            if distancia > 120:   # posicion fuera del mapa (dato erroneo de la API, ~1.4% de los casos)
                distancia = None

    return {
        "mapa": partida["metadata"]["map"]["name"],
        "agente": yo["agent"]["name"],
        "lado": fila_m["lado"] if fila_m else "?",
        "ronda": r + 1,
        "marcador_antes": f"{ganadas}-{perdidas}",
        "segundo_ronda": (muerte["time_in_round_in_ms"] // 1000) if muerte else None,
        "arma_propia": arma_propia,
        "escudo": escudo,
        "arma_rival": ((muerte or {}).get("weapon") or {}).get("name") or "desconocida",
        "agente_rival": agente_de.get((muerte or {}).get("killer", {}).get("puuid"), "desconocido"),
        "vivos": f"{vivos_mios} de su equipo contra {vivos_rivales} rivales (antes de morir)",
        "companero_mas_cercano_m": round(distancia, 1) if distancia is not None else None,
        "kills_suyas_en_la_ronda_antes": mis_kills_antes,
        "primera_muerte_de_la_ronda": bool(fila_m["primera_muerte"]) if fila_m else None,
        "lo_vengaron_en_5s": bool(fila_m["tradeada"]) if fila_m else None,
    }


def armar_prompt(ctx):
    segundo_muerte = int(config.clip_antes_s)
    datos = "\n".join(f"- {k}: {v}" for k, v in ctx.items() if v is not None)
    return f"""Eres un coach exigente de Valorant. Analizas UNA muerte de un jugador duelista (entry) de rango Diamante
que quiere llegar a Radiante. El video es su propia pantalla. La muerte ocurre cerca del segundo {segundo_muerte}
del clip (puede variar 1-3 s por el corte).

Datos exactos de la partida (vienen de la API, son confiables):
{datos}
(distancia en metros aproximada; No verificado el factor de escala)

Instrucciones:
- Mira el clip completo antes de decidir. Describe solo lo que se ve; no inventes.
- Si el clip no muestra la muerte del jugador (pantalla de otra cosa, menu, cuadro negro), pon clip_valido=false,
  error_principal="otro", evitable="dudoso" y confianza baja.
- Elige el error_principal mas importante. Usa "inevitable" solo si hizo todo bien.
- El consejo debe ser accionable para la siguiente ronda (que hacer, no solo que evitar).
- momento_clave en formato MM:SS dentro del clip.
- Responde en espanol, de tu, directo."""


# ---------- Llamadas a Gemini ----------

class LimiteAlcanzado(Exception):
    pass


def esperar_activo(cliente, archivo, maximo_s=180):
    inicio = time.time()
    while getattr(archivo.state, "name", str(archivo.state)) == "PROCESSING":
        if time.time() - inicio > maximo_s:
            raise RuntimeError("Gemini tardo demasiado procesando el video")
        time.sleep(3)
        archivo = cliente.files.get(name=archivo.name or "")
    if getattr(archivo.state, "name", str(archivo.state)) != "ACTIVE":
        raise RuntimeError(f"El video no quedo activo en Gemini: {archivo.state}")
    return archivo


def llamar_modelo(cliente, modelo, archivo, prompt):
    from google.genai import types
    parte_video = types.Part(file_data=types.FileData(file_uri=archivo.uri, mime_type=archivo.mime_type),
                             video_metadata=types.VideoMetadata(fps=config.gemini_fps_clip))
    respuesta = cliente.models.generate_content(
        model=modelo,
        contents=[types.Content(role="user", parts=[parte_video, types.Part(text=prompt)])],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AnalisisClip,
            media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW,
            temperature=0.2,
        ),
    )
    datos = respuesta.parsed if isinstance(respuesta.parsed, AnalisisClip) else AnalisisClip.model_validate_json(respuesta.text or "{}")
    uso = respuesta.usage_metadata
    return datos, (getattr(uso, "prompt_token_count", 0) or 0), (getattr(uso, "candidates_token_count", 0) or 0)


def analizar_clip(con, clip_id, cliente=None):
    # Analiza un clip de muerte y guarda el resultado. Lanza LimiteAlcanzado si Gemini responde 429
    from google.genai import errors
    clip = con.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
    if clip is None or clip["tipo"] != "muerte":
        raise ValueError(f"Clip {clip_id} no existe o no es una muerte")
    if not clip["ruta"] or not Path(clip["ruta"]).exists():
        raise FileNotFoundError(f"El archivo del clip {clip_id} ya no existe")
    cliente = cliente or obtener_cliente()
    ctx = contexto_muerte(con, clip)
    prompt = armar_prompt(ctx)

    archivo = cliente.files.upload(file=clip["ruta"], config={"mime_type": "video/mp4"})
    try:
        archivo = esperar_activo(cliente, archivo)
        ultimo_error = None
        for modelo in [config.gemini_modelo] + list(config.gemini_modelos_respaldo):
            try:
                datos, t_in, t_out = llamar_modelo(cliente, modelo, archivo, prompt)
            except errors.APIError as e:
                if e.code == 429:
                    raise LimiteAlcanzado(str(e)[:200])
                if e.code in (404, 500, 503):
                    ultimo_error = e
                    log.warning("Modelo %s no disponible (%s), probando el siguiente", modelo, e.code)
                    continue
                raise
            registrar_uso(con, t_in, t_out)
            resultado = datos.model_dump()
            resultado["contexto"] = ctx
            with con:
                con.execute("""INSERT OR REPLACE INTO analisis_clips (clip_id, modelo, clip_valido, error_principal,
                               evitable, explicacion, consejo, momento_clave, confianza, json_completo,
                               tokens_entrada, tokens_salida) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (clip_id, modelo, int(datos.clip_valido), datos.error_principal, datos.evitable,
                             datos.explicacion, datos.consejo, datos.momento_clave, datos.confianza,
                             json.dumps(resultado, ensure_ascii=False), t_in, t_out))
            log.info("Clip %s analizado con %s: %s (evitable %s, tokens %s+%s)", clip_id, modelo,
                     datos.error_principal, datos.evitable, t_in, t_out)
            return resultado
        raise RuntimeError(f"Ningun modelo disponible: {ultimo_error}")
    finally:
        try:
            if archivo.name:
                cliente.files.delete(name=archivo.name)
        except Exception:
            pass


# ---------- Cola ----------

def encolar(con, clip_ids):
    n = 0
    with con:
        for cid in clip_ids:
            tipo = con.execute("SELECT tipo FROM clips WHERE id = ?", (cid,)).fetchone()
            if not tipo or tipo[0] != "muerte":
                continue
            ya = con.execute("SELECT 1 FROM analisis_clips WHERE clip_id = ?", (cid,)).fetchone()
            if ya:
                continue
            cur = con.execute("INSERT OR IGNORE INTO cola_gemini (clip_id) VALUES (?)", (cid,))
            n += cur.rowcount
    return n


def procesar_cola(con, maximo=None):
    # Analiza clips pendientes respetando el tope diario y el limite de Gemini
    stats = {"analizados": 0, "errores": 0, "pospuestos": 0, "descartados": 0, "saltado": False}
    if sin_gemini():
        stats["saltado"] = True
        return stats
    restante = config.gemini_max_clips_dia - peticiones_hoy(con)
    if maximo is not None:
        restante = min(restante, maximo)
    if restante <= 0:
        log.info("Tope diario de Gemini alcanzado (%s peticiones)", config.gemini_max_clips_dia)
        return stats
    pendientes = con.execute("""SELECT q.clip_id FROM cola_gemini q JOIN clips c ON c.id = q.clip_id
                                WHERE q.estado = 'pendiente' AND q.proximo_intento <= ?
                                ORDER BY c.prioridad DESC, c.id LIMIT ?""", (ahora_sql(), restante)).fetchall()
    if not pendientes:
        return stats
    cliente = obtener_cliente()
    for (cid,) in pendientes:
        try:
            analizar_clip(con, cid, cliente)
            with con:
                con.execute("UPDATE cola_gemini SET estado = 'hecho', ultimo_error = NULL WHERE clip_id = ?", (cid,))
            stats["analizados"] += 1
        except LimiteAlcanzado as e:
            with con:
                con.execute("""UPDATE cola_gemini SET proximo_intento = ?, ultimo_error = ?
                               WHERE estado = 'pendiente'""",
                            (ahora_sql(config.gemini_horas_reintento_429), "429: " + str(e)[:150]))
            stats["pospuestos"] += 1
            log.warning("Gemini respondio 429 (limite). Cola pospuesta %s h", config.gemini_horas_reintento_429)
            break
        except FileNotFoundError as e:
            with con:
                con.execute("UPDATE cola_gemini SET estado = 'descartado', ultimo_error = ? WHERE clip_id = ?",
                            (str(e)[:200], cid))
            stats["descartados"] += 1
        except Exception as e:
            with con:
                con.execute("""UPDATE cola_gemini SET intentos = intentos + 1, ultimo_error = ?,
                               proximo_intento = ?, estado = CASE WHEN intentos + 1 >= ? THEN 'descartado'
                               ELSE 'pendiente' END WHERE clip_id = ?""",
                            (str(e)[:200], ahora_sql(0.5), max_intentos, cid))
            stats["errores"] += 1
            log.warning("Error analizando el clip %s: %s", cid, e)
    return stats
