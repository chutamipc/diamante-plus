#!/usr/bin/env python3
# Diamante+ - pruebas sencillas de la API de Gemini
# Uso: python3 prueba_gemini.py texto | video <ruta_video>

import sys
import time
import json
import mimetypes
from pathlib import Path

import requests

ruta_env = Path.home() / ".config/diamante_plus/.env"
# Modelo configurable: GEMINI_MODELO=... python3 prueba_gemini.py
import os
modelo = os.environ.get("GEMINI_MODELO", "gemini-3.5-flash-lite")
url_base = "https://generativelanguage.googleapis.com"


def leer_clave():
    # Lee la clave del archivo protegido, nunca la imprime
    for linea in ruta_env.read_text().splitlines():
        if linea.startswith("GEMINI_API_KEY="):
            return linea.split("=", 1)[1].strip()
    sys.exit("No se encontro GEMINI_API_KEY en " + str(ruta_env))


def generar(clave, partes):
    # Llama a generateContent y devuelve texto + tokens usados
    resp = requests.post(
        f"{url_base}/v1beta/models/{modelo}:generateContent",
        headers={"x-goog-api-key": clave, "Content-Type": "application/json"},
        json={"contents": [{"parts": partes}]},
        timeout=300,
    )
    if resp.status_code == 429:
        sys.exit("429: se acabo la cuota gratis por ahora (no se cobra nada)")
    resp.raise_for_status()
    datos = resp.json()
    texto = datos["candidates"][0]["content"]["parts"][0]["text"]
    return texto, datos.get("usageMetadata", {})


def subir_archivo(clave, ruta):
    # Subida reanudable a la File API de Gemini
    tipo_mime = mimetypes.guess_type(ruta)[0] or "video/mp4"
    tamano = Path(ruta).stat().st_size
    inicio = requests.post(
        f"{url_base}/upload/v1beta/files",
        headers={
            "x-goog-api-key": clave,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(tamano),
            "X-Goog-Upload-Header-Content-Type": tipo_mime,
            "Content-Type": "application/json",
        },
        json={"file": {"display_name": Path(ruta).name}},
        timeout=60,
    )
    inicio.raise_for_status()
    url_subida = inicio.headers["X-Goog-Upload-URL"]
    with open(ruta, "rb") as archivo:
        fin = requests.post(
            url_subida,
            headers={"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
            data=archivo,
            timeout=600,
        )
    fin.raise_for_status()
    info = fin.json()["file"]
    # Esperar a que Gemini termine de procesar el video
    while info["state"] == "PROCESSING":
        time.sleep(3)
        info = requests.get(f"{url_base}/v1beta/{info['name']}",
                            headers={"x-goog-api-key": clave}, timeout=60).json()
    if info["state"] != "ACTIVE":
        sys.exit("El video no se proceso: " + json.dumps(info))
    return info


def main():
    clave = leer_clave()
    modo = sys.argv[1] if len(sys.argv) > 1 else "texto"

    if modo == "texto":
        texto, uso = generar(clave, [{"text": "En una frase en espanol: que es el KAST en Valorant?"}])
    elif modo == "video":
        info = subir_archivo(clave, sys.argv[2])
        print("Video subido:", info["name"])
        texto, uso = generar(clave, [
            {"file_data": {"mime_type": info["mimeType"], "file_uri": info["uri"]}},
            {"text": "Describe en espanol, en 3 lineas, que se ve en este video y que numeros aparecen."},
        ])
        # Borrar el video de Google al terminar
        requests.delete(f"{url_base}/v1beta/{info['name']}", headers={"x-goog-api-key": clave}, timeout=60)
    else:
        sys.exit("Modo desconocido: usa texto o video")

    print("Respuesta:", texto.strip())
    print("Tokens entrada:", uso.get("promptTokenCount"), "| salida:", uso.get("candidatesTokenCount"),
          "| total:", uso.get("totalTokenCount"))


if __name__ == "__main__":
    main()
