#!/usr/bin/env python3
# Diamante+ - importa partidas exportadas desde la API local del cliente de Riot (PC)
# Convierte el formato "match-details" de Riot al formato HenrikDev v4 que usa el resto del sistema.
# Uso: .venv/bin/python -m diamante.importar_riot [carpeta]   (por defecto ~/diamante/entrada/historial)
# Formato de Riot segun documentacion de la comunidad: No verificado con datos reales hasta el primer export.

import sys
import json
import shutil
import logging
from pathlib import Path
from datetime import datetime, timezone

import requests

from diamante import config
from diamante.bd import conectar
from diamante.importar import guardar_partida

log = logging.getLogger("diamante.importar_riot")

ruta_cache = config.carpeta_datos / "cache_valorant_api.json"
colas_competitivas = {"competitive"}


def cargar_catalogo():
    # Nombres de mapas, agentes, armas y rangos desde valorant-api.com (con cache local)
    if ruta_cache.exists():
        try:
            return json.loads(ruta_cache.read_text())
        except ValueError:
            pass
    base = "https://valorant-api.com/v1"
    mapas = {m["mapUrl"]: m["displayName"] for m in requests.get(f"{base}/maps", timeout=60).json()["data"]
             if m.get("mapUrl")}
    agentes = {a["uuid"].lower(): a["displayName"] for a in
               requests.get(f"{base}/agents?isPlayableCharacter=true", timeout=60).json()["data"]}
    armas = {w["uuid"].lower(): w["displayName"] for w in requests.get(f"{base}/weapons", timeout=60).json()["data"]}
    rangos = {}
    for temporada in requests.get(f"{base}/competitivetiers", timeout=60).json()["data"][-1:]:
        for t in temporada["tiers"]:
            rangos[str(t["tier"])] = t["tierName"].title()
    catalogo = {"mapas": mapas, "agentes": agentes, "armas": armas, "rangos": rangos}
    ruta_cache.write_text(json.dumps(catalogo, ensure_ascii=False))
    return catalogo


def convertir(riot, cat):
    # match-details de Riot -> estructura HenrikDev v4 (solo los campos que usa Diamante+)
    info = riot["matchInfo"]
    equipo_de = {p["subject"]: p["teamId"] for p in riot["players"]}
    nombre_de = {p["subject"]: p.get("gameName") or "" for p in riot["players"]}

    # Disparos y dano por jugador sumando todas las rondas
    dano_hecho, dano_recibido, tiros = {}, {}, {}
    kills, rondas = [], []
    for rr in riot.get("roundResults") or []:
        n = rr["roundNum"]
        stats_ronda = []
        for ps in rr.get("playerStats") or []:
            s = ps["subject"]
            eventos = []
            for d in ps.get("damage") or []:
                dano_hecho[s] = dano_hecho.get(s, 0) + d.get("damage", 0)
                dano_recibido[d["receiver"]] = dano_recibido.get(d["receiver"], 0) + d.get("damage", 0)
                t = tiros.setdefault(s, [0, 0, 0])
                t[0] += d.get("headshots", 0)
                t[1] += d.get("bodyshots", 0)
                t[2] += d.get("legshots", 0)
                eventos.append({"player": {"puuid": d["receiver"], "team": equipo_de.get(d["receiver"])},
                                "damage": d.get("damage", 0), "headshots": d.get("headshots", 0),
                                "bodyshots": d.get("bodyshots", 0), "legshots": d.get("legshots", 0)})
            eco = ps.get("economy") or {}
            stats_ronda.append({
                "player": {"puuid": s, "name": nombre_de.get(s), "team": equipo_de.get(s)},
                "damage_events": eventos,
                "stats": {"score": ps.get("score", 0), "kills": len(ps.get("kills") or []),
                          "headshots": sum(e["headshots"] for e in eventos),
                          "bodyshots": sum(e["bodyshots"] for e in eventos),
                          "legshots": sum(e["legshots"] for e in eventos)},
                "economy": {"loadout_value": eco.get("loadoutValue"), "remaining": eco.get("remaining"),
                            "weapon": {"name": cat["armas"].get((eco.get("weapon") or "").lower())},
                            "armor": {"name": None}},
            })
            for k in ps.get("kills") or []:
                item = ((k.get("finishingDamage") or {}).get("damageItem") or "").lower()
                kills.append({
                    "round": n,
                    "time_in_round_in_ms": k.get("roundTime", 0),
                    "time_in_match_in_ms": k.get("gameTime", 0),
                    "killer": {"puuid": k["killer"], "team": equipo_de.get(k["killer"])},
                    "victim": {"puuid": k["victim"], "team": equipo_de.get(k["victim"])},
                    "assistants": [{"puuid": a} for a in (k.get("assistants") or [])],
                    "location": k.get("victimLocation") or {},
                    "player_locations": [{"player": {"puuid": pl["subject"]}, "location": pl.get("location") or {}}
                                         for pl in (k.get("playerLocations") or [])],
                    "weapon": {"name": cat["armas"].get(item) or (k.get("finishingDamage") or {}).get("damageType")},
                })
        plant = None
        if rr.get("bombPlanter"):
            plant = {"player": {"puuid": rr["bombPlanter"], "team": equipo_de.get(rr["bombPlanter"])},
                     "site": rr.get("plantSite"), "round_time_in_ms": rr.get("plantRoundTime")}
        defuse = None
        if rr.get("bombDefuser"):
            defuse = {"player": {"puuid": rr["bombDefuser"], "team": equipo_de.get(rr["bombDefuser"])},
                      "round_time_in_ms": rr.get("defuseRoundTime")}
        rondas.append((n, {"winning_team": rr.get("winningTeam"), "result": rr.get("roundResult"),
                           "plant": plant, "defuse": defuse, "stats": stats_ronda}))
    rondas = [r for _, r in sorted(rondas, key=lambda x: x[0])]
    kills.sort(key=lambda k: (k["round"], k["time_in_round_in_ms"]))

    jugadores = []
    for p in riot["players"]:
        s, st = p["subject"], p.get("stats") or {}
        hs, bs, ls = tiros.get(s, [0, 0, 0])
        casts = st.get("abilityCasts") or {}
        jugadores.append({
            "puuid": s, "name": p.get("gameName"), "tag": p.get("tagLine"), "team_id": p["teamId"],
            "party_id": p.get("partyId"),
            "agent": {"id": p.get("characterId"), "name": cat["agentes"].get((p.get("characterId") or "").lower())},
            "tier": {"id": p.get("competitiveTier"), "name": cat["rangos"].get(str(p.get("competitiveTier")))},
            "stats": {"score": st.get("score", 0), "kills": st.get("kills", 0), "deaths": st.get("deaths", 0),
                      "assists": st.get("assists", 0), "headshots": hs, "bodyshots": bs, "legshots": ls,
                      "damage": {"dealt": dano_hecho.get(s, 0), "received": dano_recibido.get(s, 0)}},
            "ability_casts": {"grenade": casts.get("grenadeCasts"), "ability1": casts.get("ability1Casts"),
                              "ability2": casts.get("ability2Casts"), "ultimate": casts.get("ultimateCasts")},
        })
    equipos = []
    for t in riot.get("teams") or []:
        jugadas = t.get("roundsPlayed") or len(rondas)
        equipos.append({"team_id": t["teamId"], "won": bool(t.get("won")),
                        "rounds": {"won": t.get("roundsWon", 0), "lost": jugadas - t.get("roundsWon", 0)}})
    inicio = datetime.fromtimestamp(info["gameStartMillis"] / 1000, tz=timezone.utc)
    return {
        "metadata": {
            "match_id": info["matchId"],
            "map": {"name": cat["mapas"].get(info.get("mapId"), info.get("mapId"))},
            "started_at": inicio.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "game_length_in_ms": info.get("gameLengthMillis"),
            "queue": {"id": info.get("queueID")},
            "fuente": "riot_local",
        },
        "players": jugadores, "teams": equipos, "rounds": rondas, "kills": kills,
    }


def importar_carpeta(con, carpeta=None):
    carpeta = Path(carpeta or config.carpeta_historial)
    procesados = carpeta / "procesados"
    resultado = {"leidos": 0, "importados": 0, "ya_existian": 0, "no_competitivos": 0, "errores": 0}
    archivos = sorted(carpeta.glob("*.json"))
    if not archivos:
        return resultado
    cat = cargar_catalogo()
    nombre = config.nombre_jugador.lower()
    procesados.mkdir(parents=True, exist_ok=True)
    for ruta in archivos:
        resultado["leidos"] += 1
        try:
            riot = json.loads(ruta.read_text(encoding="utf-8-sig"))   # PowerShell 5.1 guarda con BOM
            info = riot.get("matchInfo") or {}
            if info.get("queueID") not in colas_competitivas:
                resultado["no_competitivos"] += 1
            elif con.execute("SELECT 1 FROM partidas WHERE match_id = ?", (info.get("matchId"),)).fetchone():
                resultado["ya_existian"] += 1
            else:
                v4 = convertir(riot, cat)
                yo = next((j for j in v4["players"] if (j.get("name") or "").lower() == nombre), None)
                if yo is None:
                    raise ValueError("el jugador no esta en la partida")
                guardar_partida(con, v4, yo["puuid"])
                with con:
                    con.execute("UPDATE partidas SET fuente = 'riot_local' WHERE match_id = ?", (info["matchId"],))
                resultado["importados"] += 1
            shutil.move(str(ruta), procesados / ruta.name)
        except Exception as e:
            resultado["errores"] += 1
            log.warning("No se pudo importar %s: %s", ruta.name, e)
            # Se aparta para que el vigilante de la carpeta no lo vuelva a intentar sin fin
            errores = carpeta / "errores"
            errores.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ruta), errores / ruta.name)
    log.info("Historial local: %s", resultado)
    return resultado


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    print(importar_carpeta(conectar(), sys.argv[1] if len(sys.argv) > 1 else None))
