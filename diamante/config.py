# Diamante+ - configuracion general (sin claves: las claves van en ~/.config/diamante_plus/)
# Para pruebas se puede cambiar la BD y la carpeta de trabajo con variables de entorno:
#   DIAMANTE_BD=/ruta/prueba.db  DIAMANTE_BASE=/ruta/carpeta_prueba

import os
from pathlib import Path
from datetime import timedelta, timezone

version = "1.0.0"

# --- Jugador ---
nombre_jugador = "God Velita"
tag_jugador = "ECU"
region = "latam"
plataforma = "pc"
modo = "competitive"

# --- Rutas ---
raiz_proyecto = Path(__file__).resolve().parent.parent
ruta_bd = Path(os.environ.get("DIAMANTE_BD", raiz_proyecto / "datos" / "diamante.db"))
carpeta_datos = raiz_proyecto / "datos"
carpeta_export = carpeta_datos / "export"

# Carpeta de trabajo de video (en la USB por ahora; cambiar a NVMe cuando este instalado)
carpeta_base = Path(os.environ.get("DIAMANTE_BASE", Path.home() / "diamante"))
carpeta_entrada = carpeta_base / "entrada"          # aqui llegan los videos desde la PC (.part -> .mp4)
carpeta_historial = carpeta_entrada / "historial"   # JSON de la API local del cliente Riot
carpeta_trabajo = carpeta_base / "trabajo"          # videos en proceso
carpeta_clips = carpeta_base / "clips"              # clips cortados (se borran a los dias_guardar_clips)
carpeta_logs = carpeta_base / "logs"

# --- Claves (archivos protegidos, nunca en el repo) ---
carpeta_claves = Path.home() / ".config" / "diamante_plus"
ruta_env = carpeta_claves / ".env"
ruta_firebase_sa = carpeta_claves / "firebase-sa.json"   # cuenta de servicio (la crea Daniel en la consola)

# --- Tiempo ---
zona_ecuador = timezone(timedelta(hours=-5))   # Ecuador continental: UTC-5 sin horario de verano
hora_corte_dia = 4                             # el "dia" va de 04:00 a 04:00

# --- HenrikDev ---
url_henrik = "https://api.henrikdev.xyz/valorant"

# --- Video y clips ---
extensiones_video = (".mp4", ".mkv", ".mov")
clip_antes_s = 10.0          # segundos antes de la muerte
clip_despues_s = 2.0         # segundos despues de la muerte
jugada_margen_s = 3.0        # margen alrededor de una jugada destacada (3K+, clutch)
dias_guardar_clips = 7
dias_guardar_videos_con_error = 3
tolerancia_identificacion_s = 900   # diferencia maxima (s) entre el video y la partida para emparejarlos

# --- Gemini ---
gemini_modelo = "gemini-3.5-flash-lite"
gemini_modelos_respaldo = ["gemini-3.1-flash-lite", "gemini-3-flash-preview"]
gemini_fps_clip = 5            # imagenes por segundo que mira Gemini en cada clip
gemini_max_clips_dia = 60      # tope propio por dia (el limite real del nivel gratis no esta verificado)
gemini_horas_reintento_429 = 3

# --- Publicacion ---
firebase_proyecto = "diamante-plus"
firestore_coleccion = "diamante"
drive_remoto = "diamante_drive"            # nombre del remoto de rclone (lo autoriza Daniel)
drive_carpeta = "Diamante+"
drive_subcarpeta_errores = "Errores para revisar"
drive_subcarpeta_jugadas = "Mejores jugadas"
destacados_por_partida = 3

# --- Meta ---
meta_rango = "Radiante"


def leer_clave(nombre):
    # Lee una clave del archivo protegido sin imprimirla
    for linea in ruta_env.read_text().splitlines():
        if linea.startswith(nombre + "="):
            return linea.split("=", 1)[1].strip()
    raise RuntimeError(f"Falta {nombre} en {ruta_env}")


def crear_carpetas():
    # Crea las carpetas de trabajo si no existen
    for c in (carpeta_entrada, carpeta_historial, carpeta_trabajo, carpeta_clips, carpeta_logs, carpeta_export):
        c.mkdir(parents=True, exist_ok=True)
