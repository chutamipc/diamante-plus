#!/usr/bin/env python3
# Diamante+ - calculo de metricas de una partida (JSON de HenrikDev v4)
# Uso: python3 metricas.py <archivo_partida.json> [nombre_jugador]

import sys
import json
from collections import defaultdict

ventana_trade_ms = 5000  # una muerte se considera tradeada si vengan al asesino en 5 s


def lado_por_ronda(partida, equipo):
    # Devuelve "ataque"/"defensa" por ronda para un equipo, usando las plantas de spike
    total = len(partida["rounds"])
    lado_primera_mitad = None
    for i, ronda in enumerate(partida["rounds"][:12]):
        planta = ronda.get("plant")
        if planta and planta.get("player"):
            ataca = planta["player"]["team"] == equipo
            lado_primera_mitad = "ataque" if ataca else "defensa"
            break
    if lado_primera_mitad is None:
        return ["?"] * total
    otro = "defensa" if lado_primera_mitad == "ataque" else "ataque"
    lados = []
    for i in range(total):
        if i < 12:
            lados.append(lado_primera_mitad)
        elif i < 24:
            lados.append(otro)
        else:
            # Tiempo extra: se alterna cada ronda
            lados.append(lado_primera_mitad if (i - 24) % 2 == 0 else otro)
    return lados


def calcular(partida):
    rondas = partida["rounds"]
    total_rondas = len(rondas)
    equipo_de = {j["puuid"]: j["team_id"] for j in partida["players"]}
    nombre_de = {j["puuid"]: j["name"] for j in partida["players"]}
    kills_por_ronda = defaultdict(list)
    for k in partida["kills"]:
        kills_por_ronda[k["round"]].append(k)
    for lista in kills_por_ronda.values():
        lista.sort(key=lambda k: k["time_in_round_in_ms"])

    stats = {}
    for j in partida["players"]:
        p = j["puuid"]
        s = j["stats"]
        disparos = s["headshots"] + s["bodyshots"] + s["legshots"]
        stats[p] = {
            "nombre": j["name"], "equipo": j["team_id"], "agente": j["agent"]["name"],
            "kills": s["kills"], "muertes": s["deaths"], "asistencias": s["assists"],
            "adr": round(s["damage"]["dealt"] / total_rondas, 1),
            "hs_pct": round(100 * s["headshots"] / disparos, 1) if disparos else 0.0,
            "rondas_kast": 0, "primeras_kills": 0, "primeras_muertes": 0,
            "muertes_tradeadas": 0, "trades_hechos": 0,
            "multikills": {"2k": 0, "3k": 0, "4k": 0, "5k": 0},
            "clutch_ganados": 0, "clutch_jugados": 0,
            "por_lado": {"ataque": {"rondas": 0, "kills": 0, "muertes": 0},
                         "defensa": {"rondas": 0, "kills": 0, "muertes": 0}},
        }

    lados = {eq: lado_por_ronda(partida, eq) for eq in set(equipo_de.values())}

    for r, ronda in enumerate(rondas):
        kills = kills_por_ronda.get(r, [])
        ganador = ronda.get("winning_team")
        if kills:
            stats[kills[0]["killer"]["puuid"]]["primeras_kills"] += 1
            stats[kills[0]["victim"]["puuid"]]["primeras_muertes"] += 1

        mato, asistio, murio, tradeado = set(), set(), set(), set()
        conteo_kills = defaultdict(int)
        for i, k in enumerate(kills):
            asesino, victima = k["killer"]["puuid"], k["victim"]["puuid"]
            mato.add(asesino)
            conteo_kills[asesino] += 1
            murio.add(victima)
            for a in k.get("assistants") or []:
                asistio.add(a["puuid"])
            # Trade: un companero de la victima mata al asesino dentro de la ventana
            for k2 in kills[i + 1:]:
                if k2["time_in_round_in_ms"] - k["time_in_round_in_ms"] > ventana_trade_ms:
                    break
                if k2["victim"]["puuid"] == asesino and equipo_de.get(k2["killer"]["puuid"]) == equipo_de.get(victima):
                    tradeado.add(victima)
                    stats[k2["killer"]["puuid"]]["trades_hechos"] += 1
                    break

        for p, n in conteo_kills.items():
            if n >= 2 and p in stats:
                stats[p]["multikills"][f"{min(n, 5)}k"] += 1

        # Clutch: ultimo vivo de su equipo contra 1 o mas enemigos
        vivos = {eq: {p for p in equipo_de if equipo_de[p] == eq} for eq in set(equipo_de.values())}
        clutch_de = {}
        for k in kills:
            victima = k["victim"]["puuid"]
            eq = equipo_de.get(victima)
            if eq is None:
                continue
            vivos[eq].discard(victima)
            if len(vivos[eq]) == 1:
                ultimo = next(iter(vivos[eq]))
                enemigos = [e for e in vivos if e != eq]
                if enemigos and vivos[enemigos[0]] and ultimo not in clutch_de:
                    clutch_de[ultimo] = eq
        for p, eq in clutch_de.items():
            stats[p]["clutch_jugados"] += 1
            if ganador == eq:
                stats[p]["clutch_ganados"] += 1

        for p in stats:
            if p in mato or p in asistio or p not in murio or p in tradeado:
                stats[p]["rondas_kast"] += 1
            if p in tradeado:
                stats[p]["muertes_tradeadas"] += 1
            lado = lados[stats[p]["equipo"]][r]
            if lado in ("ataque", "defensa"):
                stats[p]["por_lado"][lado]["rondas"] += 1
                stats[p]["por_lado"][lado]["kills"] += conteo_kills.get(p, 0)
                stats[p]["por_lado"][lado]["muertes"] += 1 if p in murio else 0

    for p in stats:
        stats[p]["kast_pct"] = round(100 * stats[p]["rondas_kast"] / total_rondas, 1)
    return stats


def resumen(partida, nombre):
    stats = calcular(partida)
    yo = next(s for s in stats.values() if s["nombre"].lower() == nombre.lower())
    otros = [s for s in stats.values() if s is not yo]
    promedio = lambda campo: round(sum(s[campo] for s in otros) / len(otros), 1)
    equipo_gano = next(t for t in partida["teams"] if t["team_id"] == yo["equipo"])
    return {
        "mapa": partida["metadata"]["map"]["name"],
        "resultado": f'{equipo_gano["rounds"]["won"]}-{equipo_gano["rounds"]["lost"]}',
        "gano": equipo_gano["won"],
        "yo": yo,
        "promedio_lobby": {c: promedio(c) for c in ("adr", "hs_pct", "kast_pct", "kills", "muertes",
                                                     "primeras_kills", "primeras_muertes")},
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Uso: python3 metricas.py <partida.json> [nombre]")
    datos = json.load(open(sys.argv[1]))
    print(json.dumps(resumen(datos, sys.argv[2] if len(sys.argv) > 2 else "God Velita"),
                     indent=1, ensure_ascii=False))
