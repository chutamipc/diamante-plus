#!/usr/bin/env python3
# Diamante+ - arma los documentos que lee la pagina (ver DISENO.md, "Forma de los documentos")
# Escribe datos/export/<clave>.json (o DIAMANTE_EXPORT) y los devuelve para publicarlos en Firestore.

import os
import json
import logging
from pathlib import Path
from datetime import datetime

from diamante import config, tendencias

log = logging.getLogger("diamante.exportar")


def carpeta_salida():
    return Path(os.environ.get("DIAMANTE_EXPORT", config.carpeta_export))


def ultimo_archivo(patron):
    archivos = sorted(config.carpeta_datos.glob(patron))
    return archivos[-1] if archivos else None


def leer_json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text())
    except (OSError, ValueError, TypeError):
        return defecto


def doc_partidas(con):
    filas = con.execute("""
        SELECT p.match_id, p.dia_local, p.inicio_utc, p.mapa, p.agente, p.gano, p.rondas_ganadas, p.rondas_perdidas,
               p.json_crudo, m.kills, m.muertes, m.asistencias, m.adr, m.hs_pct, m.kast_pct, m.primeras_kills,
               m.primeras_muertes,
               EXISTS(SELECT 1 FROM videos v WHERE v.match_id = p.match_id) AS tiene_video
        FROM partidas p JOIN metricas m USING(match_id) ORDER BY p.inicio_utc DESC""").fetchall()
    nombre = config.nombre_jugador.lower()
    lista = []
    for f in filas:
        crudo = json.loads(f["json_crudo"])
        rondas = len(crudo.get("rounds") or []) or 1
        yo = next((j for j in crudo["players"] if (j.get("name") or "").lower() == nombre), None)
        acs = round(yo["stats"]["score"] / rondas, 1) if yo else None
        lista.append({
            "match_id": f["match_id"], "dia_local": f["dia_local"], "inicio_utc": f["inicio_utc"],
            "mapa": f["mapa"], "agente": f["agente"], "gano": f["gano"],
            "marcador": f"{f['rondas_ganadas']}-{f['rondas_perdidas']}",
            "kills": f["kills"], "muertes": f["muertes"], "asistencias": f["asistencias"], "acs": acs,
            "adr": f["adr"], "hs_pct": f["hs_pct"], "kast_pct": f["kast_pct"],
            "primeras_kills": f["primeras_kills"], "primeras_muertes": f["primeras_muertes"],
            "tiene_video": bool(f["tiene_video"]),
        })
    return {"partidas": lista}


def doc_clips(con):
    filas = con.execute("""
        SELECT c.id, c.match_id, p.dia_local, p.mapa, p.agente, c.tipo, c.ronda, c.descripcion, c.prioridad,
               c.drive_id, a.json_completo
        FROM clips c JOIN partidas p ON p.match_id = c.match_id
        LEFT JOIN analisis_clips a ON a.clip_id = c.id
        ORDER BY p.inicio_utc DESC, c.tipo, c.ronda""").fetchall()
    clips, conteo = [], {}
    for f in filas:
        analisis = None
        if f["json_completo"]:
            a = json.loads(f["json_completo"])
            analisis = {k: a.get(k) for k in ("clip_valido", "que_paso", "error_principal", "evitable", "explicacion",
                                               "consejo", "momento_clave", "confianza", "aspectos")}
            if a.get("clip_valido"):
                conteo[a.get("error_principal")] = conteo.get(a.get("error_principal"), 0) + 1
        clips.append({
            "id": f["id"], "match_id": f["match_id"], "dia_local": f["dia_local"], "mapa": f["mapa"],
            "agente": f["agente"], "tipo": f["tipo"], "ronda": f["ronda"] + 1, "descripcion": f["descripcion"],
            "prioridad": f["prioridad"],
            "drive_url": f"https://drive.google.com/file/d/{f['drive_id']}/view" if f["drive_id"] else None,
            "analisis": analisis,
        })
    errores = [{"error_principal": k, "n": v} for k, v in sorted(conteo.items(), key=lambda x: -x[1])]
    return {"clips": clips, "errores_frecuentes": errores}


def doc_coach():
    ruta = ultimo_archivo("informe_coach_*.json")
    datos = leer_json(ruta, {}) if ruta else {}
    if ruta:
        datos = dict(datos)
        datos["fecha"] = ruta.stem.replace("informe_coach_", "")
    return datos


def doc_percentiles():
    actual = leer_json(config.carpeta_datos / "percentiles.json")
    if actual:
        return actual
    ruta = ultimo_archivo("percentiles_*.json")
    return leer_json(ruta, {}) if ruta else {}


def doc_resumen_ia(con):
    f = con.execute("SELECT dia_local, texto, modelo FROM resumenes_ia ORDER BY dia_local DESC LIMIT 1").fetchone()
    return {"dia": f["dia_local"], "texto": f["texto"], "modelo": f["modelo"]} if f else {}


def doc_meta(con, resumen):
    rango = (resumen.get("rango") or {}).get("actual") or {}
    return {
        "version": config.version,
        "actualizado": datetime.now(config.zona_ecuador).isoformat(timespec="seconds"),
        "jugador": f"{config.nombre_jugador}#{config.tag_jugador}",
        "rango_actual": rango.get("rango"),
        "rr_actual": rango.get("rr"),
        "meta_rango": config.meta_rango,
        "partidas_total": con.execute("SELECT COUNT(*) FROM partidas").fetchone()[0],
        "videos_total": con.execute("SELECT COUNT(*) FROM videos").fetchone()[0],
        "clips_analizados": con.execute("SELECT COUNT(*) FROM analisis_clips WHERE clip_valido = 1").fetchone()[0],
    }


def construir_documentos(con, resumen=None):
    resumen = resumen or tendencias.generar()
    tracker = ultimo_archivo("tracker_*.json")
    documentos = {
        "meta": doc_meta(con, resumen),
        "resumen": resumen,
        "partidas": doc_partidas(con),
        "clips": doc_clips(con),
        "coach": doc_coach(),
        "percentiles": doc_percentiles(),
        "tracker": leer_json(tracker, {}) if tracker else {},
        "nota": leer_json(config.carpeta_datos / "nota.json", {}),
        "resumen_ia": doc_resumen_ia(con),
    }
    salida = carpeta_salida()
    salida.mkdir(parents=True, exist_ok=True)
    for clave, doc in documentos.items():
        ruta = salida / f"{clave}.json"
        ruta.write_text(json.dumps(doc, ensure_ascii=False))
        ruta.chmod(0o600)
    log.info("Documentos exportados en %s: %s", salida, ", ".join(documentos))
    return documentos
