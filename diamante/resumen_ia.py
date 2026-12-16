#!/usr/bin/env python3
# Diamante+ - resumen diario tipo coach escrito por Gemini (solo texto, gasta pocos tokens)

import json
import logging

from diamante import config
from diamante.gemini import obtener_cliente, registrar_uso, sin_gemini

log = logging.getLogger("diamante.resumen_ia")


def datos_del_dia(con, dia):
    partidas = con.execute("""
        SELECT p.mapa, p.agente, p.gano, p.rondas_ganadas, p.rondas_perdidas, m.kills, m.muertes, m.asistencias,
               m.adr, m.hs_pct, m.kast_pct, m.primeras_kills, m.primeras_muertes, m.muertes_tradeadas,
               m.lobby_adr, m.ataque_kills, m.ataque_muertes, m.defensa_kills, m.defensa_muertes
        FROM partidas p JOIN metricas m USING(match_id) WHERE p.dia_local = ? ORDER BY p.inicio_utc""",
                           (dia,)).fetchall()
    analisis = con.execute("""
        SELECT a.error_principal, a.evitable, a.consejo, c.descripcion FROM analisis_clips a
        JOIN clips c ON c.id = a.clip_id JOIN partidas p ON p.match_id = c.match_id
        WHERE p.dia_local = ? AND a.clip_valido = 1 ORDER BY c.prioridad DESC LIMIT 20""", (dia,)).fetchall()
    rr = con.execute("""SELECT SUM(cambio_rr) FROM rango_historial r JOIN partidas p ON p.match_id = r.match_id
                        WHERE p.dia_local = ?""", (dia,)).fetchone()[0]
    return [dict(p) for p in partidas], [dict(a) for a in analisis], rr


def armar_prompt(dia, partidas, analisis, rr):
    return f"""Eres el coach personal de un duelista de Valorant (rango Diamante, meta Radiante y jugar profesional).
Escribe el resumen del dia {dia} en espanol, de tu, directo y sin relleno. Entre 120 y 200 palabras.
Estructura: 1 frase de veredicto del dia; lo que hizo bien (con un numero); lo que mas le costo (con un numero);
y "Para la proxima sesion:" con exactamente 3 prioridades accionables en lista.
No inventes datos: usa solo estos. Si hay pocas partidas, dilo.

Partidas del dia (una por fila; gano 1=si 0=no):
{json.dumps(partidas, ensure_ascii=False)}
Cambio total de RR del dia: {rr if rr is not None else 'sin dato'}
Analisis de sus muertes en video (error principal, si era evitable, consejo):
{json.dumps(analisis, ensure_ascii=False) if analisis else 'no hay videos analizados este dia'}"""


def generar_resumen_dia(con, dia=None):
    # Genera y guarda el resumen del ultimo dia jugado (o del dia indicado). Devuelve el texto o None
    if sin_gemini():
        return None
    dia = dia or con.execute("SELECT MAX(dia_local) FROM partidas").fetchone()[0]
    if not dia:
        return None
    partidas, analisis, rr = datos_del_dia(con, dia)
    if not partidas:
        return None
    from google.genai import types, errors
    cliente = obtener_cliente()
    prompt = armar_prompt(dia, partidas, analisis, rr)
    for modelo in [config.gemini_modelo] + list(config.gemini_modelos_respaldo):
        try:
            r = cliente.models.generate_content(model=modelo, contents=prompt,
                                                config=types.GenerateContentConfig(temperature=0.4))
        except errors.APIError as e:
            if e.code in (404, 500, 503):
                log.warning("Modelo %s no disponible (%s) para el resumen", modelo, e.code)
                continue
            log.warning("No se pudo generar el resumen del dia: %s", e)
            return None
        texto = (r.text or "").strip()
        if not texto:
            continue
        uso = r.usage_metadata
        registrar_uso(con, getattr(uso, "prompt_token_count", 0), getattr(uso, "candidates_token_count", 0))
        with con:
            con.execute("INSERT OR REPLACE INTO resumenes_ia (dia_local, texto, modelo) VALUES (?, ?, ?)",
                        (dia, texto, modelo))
        log.info("Resumen IA del dia %s generado con %s", dia, modelo)
        return texto
    return None
