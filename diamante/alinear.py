#!/usr/bin/env python3
# Diamante+ - alinea el tiempo del video con el tiempo de la partida
# Convencion: tiempo_video_s = tiempo_partida_ms / 1000 + offset_s
#
# Metodo principal (ocr_killfeed): busca el nombre del jugador en el killfeed (arriba a la derecha)
# solo en ventanas alrededor de sus kills y muertes, y empareja las apariciones con los datos.
# Respaldo (inicio_partida): offset = inicio de la partida - inicio del video (segun las horas).

import json
import logging
import statistics
import subprocess
from difflib import SequenceMatcher
from datetime import datetime

import numpy as np
import cv2
import pytesseract

from diamante import config

log = logging.getLogger("diamante.alinear")

# Zona del killfeed en proporciones del cuadro (x0, y0, x1, y1). No verificado: calibrar con el primer video real.
zona_killfeed = (0.70, 0.05, 1.00, 0.35)
fps_ocr = 2                 # cuadros por segundo a revisar dentro de cada ventana
ventana_s = 45              # segundos antes y despues del momento esperado de cada evento
max_eventos = 8             # cuantos eventos del jugador usar
umbral_pixel = 30           # diferencia de un pixel para contarlo como cambiado
umbral_cambio = 0.004       # fraccion de pixeles cambiados para considerar que el killfeed cambio
similitud_nombre = 0.75     # parecido minimo entre el texto leido y el nombre
dispersion_max_s = 2.0      # eventos que coinciden dentro de esta diferencia cuentan como apoyo


def a_datetime(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def tamano_video(ruta):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "json", str(ruta)], capture_output=True, text=True, timeout=60)
    s = json.loads(r.stdout)["streams"][0]
    return int(s["width"]), int(s["height"])


def eventos_jugador(partida, puuid):
    # Kills y muertes del jugador en orden (segundos de partida)
    evs = []
    for k in partida.get("kills", []):
        if k["killer"]["puuid"] == puuid or k["victim"]["puuid"] == puuid:
            evs.append(k["time_in_match_in_ms"] / 1000)
    return sorted(evs)


def contiene_nombre(texto, nombre):
    # Busca el nombre en el texto OCR con tolerancia a errores de lectura
    limpio = "".join(c for c in texto.lower() if c.isalnum() or c.isspace())
    junto = limpio.replace(" ", "")
    objetivo = nombre.lower().replace(" ", "")
    if objetivo in junto:
        return True
    # Ventana deslizante sobre el texto sin espacios
    n = len(objetivo)
    for i in range(0, max(1, len(junto) - n + 1)):
        if SequenceMatcher(None, junto[i:i + n], objetivo).ratio() >= similitud_nombre:
            return True
    # Palabra mas larga del nombre sola (ej. "velita")
    clave = max(nombre.lower().split(), key=len)
    for palabra in limpio.split():
        if len(palabra) >= 4 and SequenceMatcher(None, palabra, clave).ratio() >= 0.85:
            return True
    return False


def preparar_para_ocr(gris):
    grande = cv2.resize(gris, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    _, binaria = cv2.threshold(grande, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # Tesseract lee mejor texto oscuro sobre fondo claro: el killfeed tiene texto claro
    return 255 - binaria


def apariciones_en_ventana(ruta, ancho, alto, inicio_s, duracion_s, nombre):
    # Devuelve los segundos (del video) donde el nombre APARECE en el killfeed
    x0, y0, x1, y1 = zona_killfeed
    cw, ch = int(ancho * (x1 - x0)) // 2 * 2, int(alto * (y1 - y0)) // 2 * 2
    cx, cy = int(ancho * x0) // 2 * 2, int(alto * y0) // 2 * 2
    cw = min(cw, ancho - cx)
    filtro = f"fps={fps_ocr},crop={cw}:{ch}:{cx}:{cy},format=gray"
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, inicio_s):.3f}", "-t", f"{duracion_s:.3f}",
           "-i", str(ruta), "-vf", filtro, "-f", "rawvideo", "-"]
    proc = subprocess.run(cmd, capture_output=True, timeout=900)
    datos = np.frombuffer(proc.stdout, dtype=np.uint8)
    tam = cw * ch
    n = len(datos) // tam if tam else 0
    apariciones, anterior, visto_antes, ocr_hechos = [], None, False, 0
    for i in range(n):
        cuadro = datos[i * tam:(i + 1) * tam].reshape(ch, cw)
        t = max(0.0, inicio_s) + i / fps_ocr
        cambio = 1.0 if anterior is None else float(np.count_nonzero(cv2.absdiff(cuadro, anterior) > umbral_pixel)) / tam
        anterior = cuadro
        if cambio < umbral_cambio and not visto_antes:
            continue          # el killfeed no cambio y el nombre no estaba: no vale la pena leer
        texto = pytesseract.image_to_string(preparar_para_ocr(cuadro), config="--psm 6")
        ocr_hechos += 1
        esta = contiene_nombre(texto, nombre)
        if esta and not visto_antes:
            apariciones.append(t)
        visto_antes = esta
    return apariciones, ocr_hechos


def offset_por_ocr(ruta, eventos, offset_aprox, duracion_video, nombre):
    ancho, alto = tamano_video(ruta)
    candidatos = []   # (indice_evento, offset)
    total_ocr = 0
    usados = eventos[:max_eventos]
    for idx, t_ev in enumerate(usados):
        centro = t_ev + offset_aprox
        ini = max(0.0, centro - ventana_s)
        fin = min(duracion_video, centro + ventana_s)
        if fin - ini < 5:
            continue
        apariciones, n_ocr = apariciones_en_ventana(ruta, ancho, alto, ini, fin - ini, nombre)
        total_ocr += n_ocr
        for a in apariciones:
            candidatos.append((idx, a - t_ev))
    if not candidatos:
        return None, 0, total_ocr
    # Elegir el offset con apoyo de mas eventos distintos
    mejor_offset, mejor_apoyo, mejor_grupo = None, 0, []
    for _, o in candidatos:
        grupo = [(i, x) for i, x in candidatos if abs(x - o) <= dispersion_max_s]
        apoyo = len({i for i, _ in grupo})
        if apoyo > mejor_apoyo:
            mejor_offset, mejor_apoyo, mejor_grupo = o, apoyo, grupo
    # Mediana con una sola aparicion por evento (la mas cercana)
    por_evento = {}
    for i, x in mejor_grupo:
        if i not in por_evento or abs(x - mejor_offset) < abs(por_evento[i] - mejor_offset):
            por_evento[i] = x
    offset = statistics.median(por_evento.values())
    return offset, mejor_apoyo, total_ocr


def alinear(con, video_id, offset_manual=None):
    v = con.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    if v is None or not v["match_id"]:
        raise ValueError(f"El video {video_id} no tiene partida identificada")
    p = con.execute("SELECT inicio_utc, json_crudo FROM partidas WHERE match_id = ?", (v["match_id"],)).fetchone()
    partida = json.loads(p["json_crudo"])
    nombre = config.nombre_jugador
    yo = next(j for j in partida["players"] if (j.get("name") or "").lower() == nombre.lower())

    if offset_manual is not None:
        resultado = {"offset_s": float(offset_manual), "metodo": "manual", "confianza": 1.0, "eventos_usados": 0}
    else:
        offset_aprox = (a_datetime(p["inicio_utc"]) - a_datetime(v["inicio_video_utc"])).total_seconds()
        eventos = eventos_jugador(partida, yo["puuid"])
        offset, apoyo, n_ocr = (None, 0, 0)
        try:
            offset, apoyo, n_ocr = offset_por_ocr(v["ruta"], eventos, offset_aprox, v["duracion_s"] or 0, nombre)
        except Exception as e:
            log.warning("OCR del killfeed fallo en el video %s: %s", video_id, e)
        usados = min(len(eventos), max_eventos)
        if offset is not None and apoyo >= 2:
            confianza = round(min(1.0, apoyo / max(3, usados) + 0.2), 2)
            resultado = {"offset_s": round(offset, 2), "metodo": "ocr_killfeed", "confianza": confianza,
                         "eventos_usados": apoyo}
        else:
            resultado = {"offset_s": round(offset_aprox, 2), "metodo": "inicio_partida", "confianza": 0.3,
                         "eventos_usados": 0}
        log.info("Video %s: offset %.2f s por %s (apoyo %s de %s eventos, %s lecturas OCR, aprox %.1f s)",
                 video_id, resultado["offset_s"], resultado["metodo"], apoyo, usados, n_ocr, offset_aprox)

    with con:
        con.execute("""UPDATE videos SET offset_s = ?, metodo_alineacion = ?, confianza_alineacion = ?,
                       estado = 'alineado', actualizado_en = datetime('now') WHERE id = ?""",
                    (resultado["offset_s"], resultado["metodo"], resultado["confianza"], video_id))
    return resultado
