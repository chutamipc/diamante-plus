#!/usr/bin/env python3
# Diamante+ - publica los documentos en Firestore (REST + cuenta de servicio)
# Cada documento: diamante/<clave> = {json: "<texto JSON>", actualizado: <fecha>}
# Si el JSON pasa de 900 KB se parte en diamante/<clave>__1, __2... y diamante/<clave> = {partes: N}.
# Sin cuenta de servicio (~/.config/diamante_plus/firebase-sa.json) no publica y devuelve False.

import json
import logging
from datetime import datetime, timezone

import requests

from diamante import config

log = logging.getLogger("diamante.firestore")

limite_bytes = 900_000
alcances = ["https://www.googleapis.com/auth/datastore"]


def url_documento(ruta_doc):
    return (f"https://firestore.googleapis.com/v1/projects/{config.firebase_proyecto}"
            f"/databases/(default)/documents/{config.firestore_coleccion}/{ruta_doc}")


def partir(texto, limite=limite_bytes):
    # Parte un texto en trozos de como maximo 'limite' bytes UTF-8 sin cortar caracteres
    partes, actual, tam = [], [], 0
    for ch in texto:
        b = len(ch.encode("utf-8"))
        if tam + b > limite:
            partes.append("".join(actual))
            actual, tam = [], 0
        actual.append(ch)
        tam += b
    if actual:
        partes.append("".join(actual))
    return partes or [""]


def campos(json_texto=None, partes=None):
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    f = {"actualizado": {"timestampValue": ahora}}
    if json_texto is not None:
        f["json"] = {"stringValue": json_texto}
    if partes is not None:
        f["partes"] = {"integerValue": str(partes)}
    return {"fields": f}


def obtener_token():
    if not config.ruta_firebase_sa.exists():
        return None
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    cred = service_account.Credentials.from_service_account_file(str(config.ruta_firebase_sa), scopes=alcances)
    cred.refresh(Request())
    return cred.token


def escribir(sesion, ruta_doc, cuerpo):
    r = sesion.patch(url_documento(ruta_doc), json=cuerpo, timeout=60)
    if r.status_code >= 300:
        raise RuntimeError(f"Firestore {r.status_code} en {ruta_doc}: {r.text[:200]}")


def publicar(documentos):
    # Publica todos los documentos. Devuelve True si se publico, False si no hay configuracion o hubo error
    try:
        token = obtener_token()
    except Exception as e:
        log.warning("No se pudo autenticar con la cuenta de servicio de Firebase: %s", e)
        return False
    if not token:
        log.info("Firestore sin configurar (falta %s): no se publica", config.ruta_firebase_sa)
        return False
    sesion = requests.Session()
    sesion.headers["Authorization"] = f"Bearer {token}"
    try:
        for clave, doc in documentos.items():
            texto = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
            if len(texto.encode("utf-8")) <= limite_bytes:
                escribir(sesion, clave, campos(json_texto=texto))
            else:
                trozos = partir(texto)
                for i, t in enumerate(trozos, 1):
                    escribir(sesion, f"{clave}__{i}", campos(json_texto=t))
                escribir(sesion, clave, campos(partes=len(trozos)))
                log.info("Documento %s publicado en %s partes", clave, len(trozos))
    except Exception as e:
        log.warning("Error publicando en Firestore: %s", e)
        return False
    log.info("Publicados %s documentos en Firestore (%s)", len(documentos), config.firebase_proyecto)
    return True
