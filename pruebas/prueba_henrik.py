#!/usr/bin/env python3
# Diamante+ - prueba de la API de HenrikDev
# Requisito: HENRIK_API_KEY=... en ~/.config/diamante_plus/.env
# Uso: python3 prueba_henrik.py

import sys
import json
import urllib.parse
from pathlib import Path

import requests

ruta_env = Path.home() / ".config/diamante_plus/.env"
nombre = "God Velita"
tag = "ECU"
region = "latam"
url_base = "https://api.henrikdev.xyz/valorant"


def leer_clave():
    # Lee la clave sin imprimirla
    for linea in ruta_env.read_text().splitlines():
        if linea.startswith("HENRIK_API_KEY="):
            return linea.split("=", 1)[1].strip()
    sys.exit("Falta HENRIK_API_KEY en " + str(ruta_env))


def pedir(sesion, ruta):
    resp = sesion.get(url_base + ruta, timeout=60)
    print(f"  {ruta.split('?')[0]} -> {resp.status_code} | limite restante: {resp.headers.get('X-RateLimit-Remaining')}")
    resp.raise_for_status()
    return resp.json()["data"]


def main():
    sesion = requests.Session()
    sesion.headers["Authorization"] = leer_clave()
    nombre_url = urllib.parse.quote(nombre)

    # 1. Cuenta
    cuenta = pedir(sesion, f"/v2/account/{nombre_url}/{tag}")
    print("1. Cuenta OK, nivel:", cuenta.get("account_level"))

    # 2. Rango actual
    rango = pedir(sesion, f"/v3/mmr/{region}/pc/{nombre_url}/{tag}")
    actual = rango.get("current", {})
    print("2. Rango:", actual.get("tier", {}).get("name"), "| RR:", actual.get("rr"))

    # 3. Ultimas partidas competitivas
    partidas = pedir(sesion, f"/v4/matches/{region}/pc/{nombre_url}/{tag}?mode=competitive&size=5")
    print("3. Partidas competitivas recibidas:", len(partidas))
    if not partidas:
        return
    id_partida = partidas[0]["metadata"]["match_id"]

    # 4. Detalle completo de la ultima
    detalle = pedir(sesion, f"/v4/match/{region}/{id_partida}")
    yo = next(j for j in detalle["players"] if j["name"].lower() == nombre.lower())
    mis_muertes = [k for k in detalle["kills"] if k["victim"]["puuid"] == yo["puuid"]]
    print("4. Mapa:", detalle["metadata"]["map"]["name"], "| rondas:", len(detalle["rounds"]),
          "| kills totales:", len(detalle["kills"]), "| mis muertes:", len(mis_muertes))
    if mis_muertes:
        m = mis_muertes[0]
        print("   Ejemplo de muerte: ronda", m["round"], "| segundo de partida:",
              round(m["time_in_match_in_ms"] / 1000), "| arma:", m["weapon"].get("name"))

    # Guardar para analizar despues
    salida = Path(__file__).parent / f"henrik_{id_partida}.json"
    salida.write_text(json.dumps(detalle, indent=1))
    print("Guardado:", salida.name)


if __name__ == "__main__":
    main()
