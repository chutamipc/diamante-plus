# Diamante+ - configuracion general (sin claves: las claves van en ~/.config/diamante_plus/.env)

from pathlib import Path
from datetime import timedelta, timezone

nombre_jugador = "God Velita"
tag_jugador = "ECU"
region = "latam"
plataforma = "pc"
modo = "competitive"

raiz_proyecto = Path(__file__).resolve().parent.parent
ruta_bd = raiz_proyecto / "datos" / "diamante.db"
ruta_env = Path.home() / ".config" / "diamante_plus" / ".env"

# Ecuador continental: UTC-5 sin horario de verano
zona_ecuador = timezone(timedelta(hours=-5))
hora_corte_dia = 4  # el "dia" va de 04:00 a 04:00

url_henrik = "https://api.henrikdev.xyz/valorant"


def leer_clave(nombre):
    # Lee una clave del archivo protegido sin imprimirla
    for linea in ruta_env.read_text().splitlines():
        if linea.startswith(nombre + "="):
            return linea.split("=", 1)[1].strip()
    raise RuntimeError(f"Falta {nombre} en {ruta_env}")
