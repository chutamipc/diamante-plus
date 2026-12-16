#!/usr/bin/env python3
# Diamante+ - orquestador: procesa los videos que llegan de la PC y publica los resultados
#
# Uso (desde la raiz del proyecto):
#   .venv/bin/python -m diamante.procesar entrada              procesa todo lo que haya en ~/diamante/entrada
#   .venv/bin/python -m diamante.procesar video <ruta>         procesa un video puntual
#   .venv/bin/python -m diamante.procesar realinear <id> <s>   corrige el desfase de un video y vuelve a cortar
#   .venv/bin/python -m diamante.procesar cola                 analiza clips pendientes, sube a Drive, limpia y publica
#   .venv/bin/python -m diamante.procesar importar             trae partidas nuevas de HenrikDev y publica
#   .venv/bin/python -m diamante.procesar publicar             recalcula y publica (sin APIs de video)
#   .venv/bin/python -m diamante.procesar limpiar              borra clips y videos viejos
#   .venv/bin/python -m diamante.procesar estado               resumen de videos, clips, cola y uso de Gemini

import sys
import time
import fcntl
import shutil
import logging
import logging.handlers
from pathlib import Path
from datetime import datetime, timedelta, timezone

from diamante import config
from diamante.bd import conectar

log = logging.getLogger("diamante.procesar")


def configurar_logging():
    config.crear_carpetas()
    raiz = logging.getLogger("diamante")
    if raiz.handlers:
        return
    raiz.setLevel(logging.INFO)
    formato = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    archivo = logging.handlers.RotatingFileHandler(config.carpeta_logs / "diamante.log", maxBytes=5_000_000,
                                                   backupCount=3, encoding="utf-8")
    archivo.setFormatter(formato)
    consola = logging.StreamHandler()
    consola.setFormatter(formato)
    raiz.addHandler(archivo)
    raiz.addHandler(consola)


class Candado:
    # Evita que dos procesos trabajen a la vez (el timer y la llegada de un video)
    def __enter__(self):
        self.archivo = open(config.carpeta_base / "procesar.lock", "w")
        fcntl.flock(self.archivo, fcntl.LOCK_EX)
        return self

    def __exit__(self, *args):
        fcntl.flock(self.archivo, fcntl.LOCK_UN)
        self.archivo.close()


def archivo_estable(ruta, espera_s=3):
    # True si el archivo no cambia de tamano (no se esta copiando)
    try:
        t1 = ruta.stat().st_size
        time.sleep(espera_s)
        return ruta.stat().st_size == t1 and t1 > 0
    except FileNotFoundError:
        return False


def publicar_todo(con):
    # Recalcula tendencias y percentiles, exporta y publica en Firestore
    from diamante import tendencias, percentiles, exportar, firestore
    resumen = tendencias.generar()
    try:
        percentiles.calcular_percentiles(con)
    except Exception as e:
        log.warning("No se pudieron recalcular los percentiles: %s", e)
    documentos = exportar.construir_documentos(con, resumen)
    publicado = firestore.publicar(documentos)
    log.info("Publicacion: %s", "Firestore OK" if publicado else "solo local (datos/export)")
    return publicado


def registrar_video(con, ruta):
    # Mueve el video a trabajo/ y crea su fila. Devuelve el id
    destino = config.carpeta_trabajo / ruta.name
    if destino.exists() or con.execute("SELECT 1 FROM videos WHERE archivo = ?", (ruta.name,)).fetchone():
        sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        destino = config.carpeta_trabajo / f"{ruta.stem}_{sello}{ruta.suffix}"
    shutil.move(str(ruta), destino)
    with con:
        cur = con.execute("INSERT INTO videos (archivo, ruta, tamano_bytes) VALUES (?, ?, ?)",
                          (destino.name, str(destino), destino.stat().st_size))
    log.info("Video recibido: %s (id %s, %.1f MB)", destino.name, cur.lastrowid, destino.stat().st_size / 1e6)
    return cur.lastrowid


def marcar_error(con, video_id, mensaje):
    with con:
        con.execute("UPDATE videos SET estado = 'error', error = ?, actualizado_en = datetime('now') WHERE id = ?",
                    (mensaje[:500], video_id))
    log.error("Video %s con error: %s", video_id, mensaje)


def terminar_video(con, video_id):
    # Analiza, sube destacados, resume el dia y borra el video original
    from diamante import gemini, drive, resumen_ia
    v = con.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    clips = [r[0] for r in con.execute("SELECT id FROM clips WHERE video_id = ?", (video_id,))]
    log.info("Video %s: %s clips encolados para Gemini", video_id, gemini.encolar(con, clips))
    log.info("Gemini: %s", gemini.procesar_cola(con))
    try:
        drive.subir_destacados(con, v["match_id"])
    except Exception as e:
        log.warning("Drive fallo: %s", e)
    dia = con.execute("SELECT dia_local FROM partidas WHERE match_id = ?", (v["match_id"],)).fetchone()[0]
    try:
        resumen_ia.generar_resumen_dia(con, dia)
    except Exception as e:
        log.warning("Resumen IA fallo: %s", e)
    Path(v["ruta"]).unlink(missing_ok=True)
    with con:
        con.execute("""UPDATE videos SET estado = 'completo', ruta = '', error = NULL, actualizado_en = datetime('now')
                       WHERE id = ?""", (video_id,))
    log.info("Video %s completo; original borrado", video_id)


def procesar_video(con, ruta, offset_manual=None):
    from diamante import identificar, alinear, cortar
    video_id = registrar_video(con, Path(ruta))
    try:
        match_id = identificar.identificar_video(con, video_id)
        if not match_id:
            marcar_error(con, video_id, "No se encontro la partida competitiva del video (revisar la hora de la PC)")
            return video_id
        alinear.alinear(con, video_id, offset_manual)
        cortar.cortar_clips(con, video_id)
        terminar_video(con, video_id)
    except Exception as e:
        marcar_error(con, video_id, f"{type(e).__name__}: {e}")
    return video_id


def cmd_entrada(con):
    from diamante import importar_riot
    hubo_algo = False
    if any(config.carpeta_historial.glob("*.json")):
        log.info("Historial local: %s", importar_riot.importar_carpeta(con))
        hubo_algo = True
    videos = sorted(p for p in config.carpeta_entrada.iterdir()
                    if p.is_file() and p.suffix.lower() in config.extensiones_video)
    for ruta in videos:
        if not archivo_estable(ruta):
            log.info("%s todavia se esta copiando; se procesara en la siguiente pasada", ruta.name)
            continue
        procesar_video(con, ruta)
        hubo_algo = True
    if hubo_algo:
        publicar_todo(con)
    else:
        log.info("Nada que procesar en %s", config.carpeta_entrada)


def cmd_realinear(con, video_id, offset):
    # Para cuando el OCR se equivoca: el video debe seguir en trabajo/ (estado error o recien cortado)
    from diamante import alinear, cortar
    v = con.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    if v is None or not v["ruta"] or not Path(v["ruta"]).exists():
        raise SystemExit("El video original ya no existe; no se puede volver a cortar")
    with con:
        con.execute("DELETE FROM clips WHERE video_id = ?", (video_id,))
    alinear.alinear(con, video_id, offset_manual=offset)
    cortar.cortar_clips(con, video_id)
    terminar_video(con, video_id)
    publicar_todo(con)


def cmd_cola(con):
    from diamante import gemini, drive
    stats = gemini.procesar_cola(con)
    log.info("Cola de Gemini: %s", stats)
    if stats["analizados"]:
        for (match_id,) in con.execute("""SELECT DISTINCT match_id FROM clips WHERE drive_id IS NULL AND ruta != ''
                                          """).fetchall():
            try:
                drive.subir_destacados(con, match_id)
            except Exception as e:
                log.warning("Drive fallo para %s: %s", match_id, e)
    cmd_limpiar(con)
    if stats["analizados"]:
        publicar_todo(con)


def cmd_limpiar(con):
    from diamante import cortar
    cortar.limpiar_clips_viejos(con)
    limite = (datetime.now(timezone.utc) - timedelta(days=config.dias_guardar_videos_con_error)).strftime(
        "%Y-%m-%d %H:%M:%S")
    for v in con.execute("""SELECT id, ruta FROM videos WHERE estado = 'error' AND ruta != ''
                            AND actualizado_en < ?""", (limite,)).fetchall():
        Path(v["ruta"]).unlink(missing_ok=True)
        with con:
            con.execute("UPDATE videos SET ruta = '' WHERE id = ?", (v["id"],))
        log.info("Video con error %s borrado por antiguedad", v["id"])


def cmd_estado(con):
    print(f"Diamante+ {config.version}")
    print("Partidas:", con.execute("SELECT COUNT(*), MAX(dia_local) FROM partidas").fetchone()[:])
    print("Videos por estado:", dict(con.execute("SELECT estado, COUNT(*) FROM videos GROUP BY estado").fetchall()))
    print("Clips por tipo:", dict(con.execute("SELECT tipo, COUNT(*) FROM clips GROUP BY tipo").fetchall()))
    print("Cola Gemini:", dict(con.execute("SELECT estado, COUNT(*) FROM cola_gemini GROUP BY estado").fetchall()))
    print("Analisis validos:", con.execute("SELECT COUNT(*) FROM analisis_clips WHERE clip_valido = 1").fetchone()[0])
    uso = con.execute("SELECT * FROM uso_gemini ORDER BY dia_utc DESC LIMIT 3").fetchall()
    print("Uso Gemini (ultimos dias):", [dict(u) for u in uso])
    for v in con.execute("SELECT id, archivo, estado, error FROM videos WHERE estado = 'error'").fetchall():
        print(f"  Video {v['id']} con error: {v['archivo']} -> {v['error']}")
    print("Firestore:", "configurado" if config.ruta_firebase_sa.exists() else "sin configurar")


def main(argv):
    configurar_logging()
    if len(argv) < 1:
        print(__doc__ or "Uso: python -m diamante.procesar <comando>")
        print(open(__file__).read().split("\n\n")[0])
        return 2
    comando = argv[0]
    con = conectar()
    if comando == "estado":
        cmd_estado(con)
        return 0
    with Candado():
        if comando == "entrada":
            cmd_entrada(con)
        elif comando == "video" and len(argv) >= 2:
            offset = float(argv[argv.index("--offset") + 1]) if "--offset" in argv else None
            procesar_video(con, Path(argv[1]), offset)
            publicar_todo(con)
        elif comando == "realinear" and len(argv) >= 3:
            cmd_realinear(con, int(argv[1]), float(argv[2]))
        elif comando == "cola":
            cmd_cola(con)
        elif comando == "importar":
            from diamante import importar
            sys.argv = [sys.argv[0]]
            importar.main()
            publicar_todo(con)
        elif comando == "publicar":
            publicar_todo(con)
        elif comando == "limpiar":
            cmd_limpiar(con)
        else:
            print("Comando no reconocido:", " ".join(argv))
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
