#!/usr/bin/env python3
# Diamante+ - importa partidas competitivas de HenrikDev a la BD local
# Uso (desde la raiz del proyecto):
#   .venv/bin/python -m diamante.importar            -> importa todo lo que falte
#   .venv/bin/python -m diamante.importar --max 5    -> solo 5 partidas nuevas (prueba)

import sys
import json
import time
import urllib.parse
from datetime import datetime, timedelta

import requests

from diamante import config
from diamante.bd import conectar
from diamante.metricas import calcular, lado_por_ronda, ventana_trade_ms


class ClienteHenrik:
    # Cliente con respeto del limite de 30 consultas por minuto
    def __init__(self):
        self.sesion = requests.Session()
        self.sesion.headers["Authorization"] = config.leer_clave("HENRIK_API_KEY")

    def pedir(self, ruta, intentos=5):
        for _ in range(intentos):
            resp = self.sesion.get(config.url_henrik + ruta, timeout=90)
            if resp.status_code == 429:
                espera = int(resp.headers.get("Retry-After") or resp.headers.get("X-RateLimit-Reset") or 30)
                print(f"   limite alcanzado, esperando {espera} s...")
                time.sleep(espera + 1)
                continue
            if resp.status_code >= 500:
                time.sleep(10)
                continue
            resp.raise_for_status()
            restante = int(resp.headers.get("X-RateLimit-Remaining", 10))
            if restante <= 3:
                espera = int(resp.headers.get("X-RateLimit-Reset", 20))
                time.sleep(espera + 1)
            return resp.json()
        raise RuntimeError("HenrikDev no respondio tras varios intentos: " + ruta)


def dia_local(inicio_utc):
    # Convierte la hora de inicio al "dia" Diamante+ (corte 04:00 Ecuador)
    fecha = datetime.fromisoformat(inicio_utc.replace("Z", "+00:00")).astimezone(config.zona_ecuador)
    return (fecha - timedelta(hours=config.hora_corte_dia)).date().isoformat()


def muertes_mias(partida, puuid):
    # Lista mis muertes con datos para el clip y el mapa de calor
    equipo_de = {j["puuid"]: j["team_id"] for j in partida["players"]}
    agente_de = {j["puuid"]: j["agent"]["name"] for j in partida["players"]}
    mi_equipo = equipo_de[puuid]
    lados = lado_por_ronda(partida, mi_equipo)
    resultado = []
    for r, ronda in enumerate(partida["rounds"]):
        kills = sorted([k for k in partida["kills"] if k["round"] == r], key=lambda k: k["time_in_round_in_ms"])
        for i, k in enumerate(kills):
            if k["victim"]["puuid"] != puuid:
                continue
            asesino = k["killer"]["puuid"]
            tradeada = any(
                k2["victim"]["puuid"] == asesino and equipo_de.get(k2["killer"]["puuid"]) == mi_equipo
                for k2 in kills[i + 1:]
                if k2["time_in_round_in_ms"] - k["time_in_round_in_ms"] <= ventana_trade_ms
            )
            mi_pos = next((p["location"] for p in k.get("player_locations") or []
                           if p["player"]["puuid"] == puuid), None) or k.get("location") or {}
            resultado.append({
                "ronda": r,
                "tiempo_partida_ms": k["time_in_match_in_ms"],
                "tiempo_ronda_ms": k["time_in_round_in_ms"],
                "lado": lados[r],
                "arma_rival": (k.get("weapon") or {}).get("name"),
                "agente_rival": agente_de.get(asesino),
                "x": mi_pos.get("x"), "y": mi_pos.get("y"),
                "primera_muerte": int(i == 0),
                "tradeada": int(tradeada),
                "ronda_ganada": int(ronda.get("winning_team") == mi_equipo),
            })
    return resultado


def guardar_partida(con, partida, puuid):
    meta = partida["metadata"]
    yo = next(j for j in partida["players"] if j["puuid"] == puuid)
    mi_equipo = next(t for t in partida["teams"] if t["team_id"] == yo["team_id"])
    ganadas, perdidas = mi_equipo["rounds"]["won"], mi_equipo["rounds"]["lost"]
    gano = None if ganadas == perdidas else int(mi_equipo["won"])

    stats = calcular(partida)
    mias = stats[puuid]
    otros = [s for p, s in stats.items() if p != puuid]
    prom = lambda c: round(sum(s[c] for s in otros) / len(otros), 1)

    with con:
        con.execute("""INSERT OR REPLACE INTO partidas
            (match_id, inicio_utc, dia_local, mapa, agente, gano, rondas_ganadas, rondas_perdidas,
             duracion_ms, rango_en_partida, json_crudo) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (meta["match_id"], meta["started_at"], dia_local(meta["started_at"]), meta["map"]["name"],
             yo["agent"]["name"], gano, ganadas, perdidas, meta.get("game_length_in_ms"),
             (yo.get("tier") or {}).get("name"), json.dumps(partida)))
        con.execute("""INSERT OR REPLACE INTO metricas VALUES
            (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (meta["match_id"], mias["kills"], mias["muertes"], mias["asistencias"], mias["adr"],
             mias["hs_pct"], mias["kast_pct"], mias["primeras_kills"], mias["primeras_muertes"],
             mias["trades_hechos"], mias["muertes_tradeadas"], mias["clutch_jugados"], mias["clutch_ganados"],
             mias["por_lado"]["ataque"]["kills"], mias["por_lado"]["ataque"]["muertes"], mias["por_lado"]["ataque"]["rondas"],
             mias["por_lado"]["defensa"]["kills"], mias["por_lado"]["defensa"]["muertes"], mias["por_lado"]["defensa"]["rondas"],
             prom("adr"), prom("hs_pct"), prom("kast_pct"), json.dumps(mias, ensure_ascii=False)))
        con.execute("DELETE FROM muertes WHERE match_id = ?", (meta["match_id"],))
        for m in muertes_mias(partida, puuid):
            con.execute("""INSERT OR IGNORE INTO muertes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (meta["match_id"], m["ronda"], m["tiempo_partida_ms"], m["tiempo_ronda_ms"], m["lado"],
                         m["arma_rival"], m["agente_rival"], m["x"], m["y"], m["primera_muerte"],
                         m["tradeada"], m["ronda_ganada"]))


def importar_rango(cliente, con, puuid):
    # Historial de RR por partida (para la grafica de progreso)
    datos = cliente.pedir(f"/v2/by-puuid/mmr-history/{config.region}/{config.plataforma}/{puuid}")["data"]
    with con:
        for h in datos.get("history", []):
            con.execute("""INSERT OR REPLACE INTO rango_historial VALUES (?,?,?,?,?,?)""",
                        (h.get("match_id"), h.get("date"), (h.get("tier") or {}).get("name"),
                         h.get("rr"), h.get("last_change"), h.get("elo")))
    return len(datos.get("history", []))


def main():
    maximo = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else None
    cliente = ClienteHenrik()
    con = conectar()
    nombre = urllib.parse.quote(config.nombre_jugador)

    cuenta = cliente.pedir(f"/v2/account/{nombre}/{config.tag_jugador}")["data"]
    puuid = cuenta["puuid"]

    # 1. Lista completa de partidas guardadas (paginada)
    ids, pagina = [], 1
    while True:
        datos = cliente.pedir(f"/v1/by-puuid/stored-matches/{config.region}/{puuid}"
                              f"?mode={config.modo}&page={pagina}&size=25")
        ids += [m["meta"]["id"] for m in datos.get("data", [])]
        if datos.get("results", {}).get("after", 0) <= 0:
            break
        pagina += 1
    existentes = {f["match_id"] for f in con.execute("SELECT match_id FROM partidas")}
    nuevas = [i for i in ids if i not in existentes]
    if maximo:
        nuevas = nuevas[:maximo]
    print(f"Partidas en HenrikDev: {len(ids)} | ya en la BD: {len(existentes)} | por importar: {len(nuevas)}")

    # 2. Detalle completo de cada una
    errores = 0
    for n, match_id in enumerate(nuevas, 1):
        try:
            partida = cliente.pedir(f"/v4/match/{config.region}/{match_id}")["data"]
            guardar_partida(con, partida, puuid)
            print(f"  [{n}/{len(nuevas)}] {partida['metadata']['map']['name']} {dia_local(partida['metadata']['started_at'])} OK")
        except Exception as e:
            errores += 1
            print(f"  [{n}/{len(nuevas)}] {match_id} ERROR: {e}")

    # 3. Historial de rango
    print("Historial de rango:", importar_rango(cliente, con, puuid), "registros")
    total = con.execute("SELECT COUNT(*) FROM partidas").fetchone()[0]
    print(f"Listo. Partidas en la BD: {total} | errores: {errores}")


if __name__ == "__main__":
    main()
