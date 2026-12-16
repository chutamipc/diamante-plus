#!/usr/bin/env python3
# Diamante+ - percentiles estilo Tracker contra los demas jugadores de las partidas del jugador
# Uso: .venv/bin/python -m diamante.percentiles [AAAA-MM-DD]   (fecha de referencia, por defecto hoy)

import sys
import json
import logging
from datetime import date, datetime, timedelta

from diamante import config
from diamante.bd import conectar

log = logging.getLogger("diamante.percentiles")

duelistas = {"Reyna", "Jett", "Raze", "Phoenix", "Neon", "Yoru", "Iso", "Waylay"}
ventana_trade_ms = 5000
# (clave, nombre visible, menor_es_mejor)
metricas_def = [
    ("acs", "ACS", False), ("adr", "ADR", False), ("kpr", "KPR", False), ("dpr", "DPR (menor es mejor)", True),
    ("apr", "APR", False), ("hs", "HS%", False), ("kast", "KAST%", False), ("fkpr", "FKPR", False),
    ("fdpr", "FDPR (menor es mejor)", True),
]


def stats_partida(p):
    # Metricas por ronda de cada jugador en una partida (formato HenrikDev v4)
    rondas = len(p.get("rounds") or [])
    if not rondas:
        return {}
    equipo_de = {j["puuid"]: j["team_id"] for j in p["players"]}
    fk, fd, kast = {}, {}, {}
    for r in range(rondas):
        ks = sorted([k for k in p["kills"] if k["round"] == r], key=lambda k: k["time_in_round_in_ms"])
        if ks:
            fk[ks[0]["killer"]["puuid"]] = fk.get(ks[0]["killer"]["puuid"], 0) + 1
            fd[ks[0]["victim"]["puuid"]] = fd.get(ks[0]["victim"]["puuid"], 0) + 1
        mato, asistio, murio, vengado = set(), set(), set(), set()
        for i, k in enumerate(ks):
            asesino, victima = k["killer"]["puuid"], k["victim"]["puuid"]
            mato.add(asesino)
            murio.add(victima)
            for a in k.get("assistants") or []:
                asistio.add(a["puuid"])
            for k2 in ks[i + 1:]:
                if k2["time_in_round_in_ms"] - k["time_in_round_in_ms"] > ventana_trade_ms:
                    break
                if k2["victim"]["puuid"] == asesino and equipo_de.get(k2["killer"]["puuid"]) == equipo_de.get(victima):
                    vengado.add(victima)
                    break
        for pu in equipo_de:
            if pu in mato or pu in asistio or pu not in murio or pu in vengado:
                kast[pu] = kast.get(pu, 0) + 1
    salida = {}
    for j in p["players"]:
        s = j["stats"]
        disparos = (s.get("headshots") or 0) + (s.get("bodyshots") or 0) + (s.get("legshots") or 0)
        salida[j["puuid"]] = {
            "nombre": (j.get("name") or "").lower(),
            "agente": j["agent"]["name"],
            "tier": (j.get("tier") or {}).get("name") or "",
            "acs": s["score"] / rondas,
            "adr": s["damage"]["dealt"] / rondas,
            "kpr": s["kills"] / rondas,
            "dpr": s["deaths"] / rondas,
            "apr": s["assists"] / rondas,
            "hs": 100 * s["headshots"] / disparos if disparos else None,
            "kast": 100 * kast.get(j["puuid"], 0) / rondas,
            "fkpr": fk.get(j["puuid"], 0) / rondas,
            "fdpr": fd.get(j["puuid"], 0) / rondas,
        }
    return salida


def percentil(valor, poblacion, menor_es_mejor):
    # % de la poblacion que queda por debajo (empates cuentan la mitad); invertido si menor es mejor
    datos = [x for x in poblacion if x is not None]
    if not datos or valor is None:
        return None
    if menor_es_mejor:
        peores = sum(1 for x in datos if x > valor)
    else:
        peores = sum(1 for x in datos if x < valor)
    iguales = sum(1 for x in datos if x == valor)
    return round(100 * (peores + iguales / 2) / len(datos), 1)


def mediana(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def promedio(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def redondear(clave, v):
    if v is None:
        return None
    return round(v, 3) if clave in ("kpr", "dpr", "apr", "fkpr", "fdpr") else round(v, 1)


def calcular_percentiles(con, referencia=None):
    referencia = referencia or (datetime.now(config.zona_ecuador) - timedelta(hours=config.hora_corte_dia)).date()
    desde_365 = (referencia - timedelta(days=365)).isoformat()
    desde_30 = (referencia - timedelta(days=29)).isoformat()
    nombre = config.nombre_jugador.lower()

    otros, mias = [], []   # (dia, stats)
    for dia, crudo in con.execute("SELECT dia_local, json_crudo FROM partidas WHERE dia_local <= ?",
                                  (referencia.isoformat(),)):
        for pu, s in stats_partida(json.loads(crudo)).items():
            (mias if s["nombre"] == nombre else otros).append((dia, s))

    poblaciones = {
        "(a) Todos los demas jugadores de sus partidas": [s for _, s in otros],
        "(b) Demas jugadores, solo partidas de los ultimos 365 dias": [s for d, s in otros if d >= desde_365],
        "(c) Demas jugadores Diamond o Ascendant": [s for _, s in otros if "Diamond" in s["tier"] or "Ascendant" in s["tier"]],
        "(d) Duelistas Diamond o Ascendant": [s for _, s in otros
                                              if ("Diamond" in s["tier"] or "Ascendant" in s["tier"]) and s["agente"] in duelistas],
    }
    periodos = {
        f"ultimos 365 dias ({sum(1 for d, _ in mias if d >= desde_365)} partidas)": [s for d, s in mias if d >= desde_365],
        f"ultimos 30 dias ({sum(1 for d, _ in mias if d >= desde_30)} partidas)": [s for d, s in mias if d >= desde_30],
    }
    tablas = []
    for nombre_pob, pob in poblaciones.items():
        for nombre_per, propias in periodos.items():
            if not propias:
                continue
            filas = []
            for clave, visible, menor in metricas_def:
                valor = promedio([s[clave] for s in propias])
                filas.append({
                    "metrica": visible,
                    "valor_jugador": redondear(clave, valor),
                    "mediana_poblacion": redondear(clave, mediana([s[clave] for s in pob])),
                    "percentil": percentil(valor, [s[clave] for s in pob], menor),
                })
            tablas.append({"poblacion": nombre_pob, "periodo_jugador": nombre_per, "n_poblacion": len(pob),
                           "metricas": filas})

    referencias = []
    pob_c = poblaciones["(c) Demas jugadores Diamond o Ascendant"]
    for rango in ("Ascendant", "Immortal"):
        grupo = [s for _, s in otros if rango in s["tier"]]
        if not grupo:
            continue
        partes = []
        for clave, visible, menor in metricas_def:
            v = promedio([s[clave] for s in grupo])
            partes.append(f"{visible.split(' ')[0]} {redondear(clave, v)} (p{percentil(v, [s[clave] for s in pob_c], menor)})")
        aviso = " (muestra chica)" if len(grupo) < 30 else ""
        referencias.append(f"Promedio {rango} (n={len(grupo)}){aviso}: " + ", ".join(partes))

    resultado = {
        "generado_en": datetime.now(config.zona_ecuador).isoformat(timespec="seconds"),
        "referencia": referencia.isoformat(),
        "tablas": tablas,
        "referencias_meta": referencias,
        "notas": [
            "Percentil = % de la poblacion por debajo del jugador; empates cuentan la mitad. En DPR y FDPR menos es mejor.",
            "Poblacion = los demas 9 jugadores de cada partida guardada (por jugador-partida). El rango es el que tenian en esa partida.",
            "Incluye partidas del jugador con agentes que no son duelistas.",
        ],
    }
    salida = config.carpeta_datos / "percentiles.json"
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=1))
    salida.chmod(0o600)
    return resultado


if __name__ == "__main__":
    ref = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None
    r = calcular_percentiles(conectar(), ref)
    for t in r["tablas"]:
        print(t["poblacion"], "|", t["periodo_jugador"], "| n =", t["n_poblacion"])
        print("   ", ", ".join(f"{m['metrica'].split(' ')[0]} {m['valor_jugador']} p{m['percentil']}" for m in t["metricas"]))
