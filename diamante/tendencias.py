#!/usr/bin/env python3
# Diamante+ - tendencias e historial a partir de la BD local
# Genera datos/resumen.json, que luego usara la pagina.
# Uso: .venv/bin/python -m diamante.tendencias

import json
from datetime import datetime, timedelta

from diamante import config
from diamante.bd import conectar

# Umbral minimo de partidas para sacar conclusiones de un agente o mapa
min_partidas_confiable = 5


def dia_actual():
    ahora = datetime.now(config.zona_ecuador) - timedelta(hours=config.hora_corte_dia)
    return ahora.date()


def agregar(con, filtro_sql="1=1", params=()):
    # Promedios de un conjunto de partidas
    f = con.execute(f"""
        SELECT COUNT(*) partidas, SUM(p.gano=1) ganadas, SUM(p.gano=0) perdidas,
               ROUND(AVG(m.adr),1) adr, ROUND(AVG(m.lobby_adr),1) lobby_adr,
               ROUND(AVG(m.hs_pct),1) hs_pct, ROUND(AVG(m.lobby_hs_pct),1) lobby_hs_pct,
               ROUND(AVG(m.kast_pct),1) kast_pct, ROUND(AVG(m.lobby_kast_pct),1) lobby_kast_pct,
               SUM(m.kills) kills, SUM(m.muertes) muertes, SUM(m.asistencias) asistencias,
               SUM(m.primeras_kills) primeras_kills, SUM(m.primeras_muertes) primeras_muertes,
               SUM(m.clutch_jugados) clutch_jugados, SUM(m.clutch_ganados) clutch_ganados,
               SUM(m.ataque_kills) ataque_kills, SUM(m.ataque_muertes) ataque_muertes,
               SUM(m.defensa_kills) defensa_kills, SUM(m.defensa_muertes) defensa_muertes
        FROM partidas p JOIN metricas m USING(match_id) WHERE {filtro_sql}""", params).fetchone()
    d = dict(f)
    if not d["partidas"]:
        return d
    div = lambda a, b: round(a / b, 2) if b else None
    d["winrate"] = round(100 * (d["ganadas"] or 0) / d["partidas"], 1)
    d["kd"] = div(d["kills"], d["muertes"])
    d["kd_ataque"] = div(d["ataque_kills"], d["ataque_muertes"])
    d["kd_defensa"] = div(d["defensa_kills"], d["defensa_muertes"])
    d["balance_entrada"] = (d["primeras_kills"] or 0) - (d["primeras_muertes"] or 0)
    t = con.execute(f"""SELECT ROUND(100.0*SUM(x.tradeada)/COUNT(*),1) FROM muertes x
                        JOIN partidas p USING(match_id) WHERE {filtro_sql}""", params).fetchone()[0]
    d["pct_muertes_tradeadas"] = t
    return d


def por_grupo(con, columna, filtro_sql="1=1", params=()):
    filas = con.execute(f"""
        SELECT p.{columna} nombre, COUNT(*) partidas, ROUND(100.0*SUM(p.gano=1)/COUNT(*),1) winrate,
               ROUND(AVG(m.adr),1) adr, ROUND(AVG(m.hs_pct),1) hs_pct, ROUND(AVG(m.kast_pct),1) kast_pct,
               ROUND(1.0*SUM(m.kills)/MAX(SUM(m.muertes),1),2) kd
        FROM partidas p JOIN metricas m USING(match_id) WHERE {filtro_sql}
        GROUP BY p.{columna} ORDER BY partidas DESC""", params).fetchall()
    return [dict(f) | {"confiable": f["partidas"] >= min_partidas_confiable} for f in filas]


def serie_diaria(con):
    filas = con.execute("""
        SELECT p.dia_local dia, COUNT(*) partidas, SUM(p.gano=1) ganadas,
               ROUND(AVG(m.adr),1) adr, ROUND(AVG(m.hs_pct),1) hs_pct, ROUND(AVG(m.kast_pct),1) kast_pct,
               ROUND(1.0*SUM(m.kills)/MAX(SUM(m.muertes),1),2) kd
        FROM partidas p JOIN metricas m USING(match_id) GROUP BY p.dia_local ORDER BY p.dia_local""").fetchall()
    serie = [dict(f) for f in filas]
    # Cambio de RR por dia (solo dias con registro de rango)
    rr = {}
    for f in con.execute("SELECT fecha_utc, cambio_rr FROM rango_historial"):
        from diamante.importar import dia_local
        rr[dia_local(f["fecha_utc"])] = rr.get(dia_local(f["fecha_utc"]), 0) + (f["cambio_rr"] or 0)
    for d in serie:
        d["cambio_rr"] = rr.get(d["dia"])
    return serie


def causas_de_muerte(con, filtro_sql="1=1", params=()):
    armas = con.execute(f"""SELECT arma_rival nombre, COUNT(*) n FROM muertes x JOIN partidas p USING(match_id)
        WHERE {filtro_sql} AND arma_rival IS NOT NULL GROUP BY arma_rival ORDER BY n DESC LIMIT 6""", params).fetchall()
    agentes = con.execute(f"""SELECT agente_rival nombre, COUNT(*) n FROM muertes x JOIN partidas p USING(match_id)
        WHERE {filtro_sql} AND agente_rival IS NOT NULL GROUP BY agente_rival ORDER BY n DESC LIMIT 6""", params).fetchall()
    momento = con.execute(f"""SELECT
        SUM(tiempo_ronda_ms < 20000) primeros_20s, SUM(tiempo_ronda_ms BETWEEN 20000 AND 60000) de_20_a_60s,
        SUM(tiempo_ronda_ms > 60000) despues_60s FROM muertes x JOIN partidas p USING(match_id) WHERE {filtro_sql}""",
        params).fetchone()
    return {"armas": [dict(a) for a in armas], "agentes": [dict(a) for a in agentes], "momento": dict(momento)}


def mapa_de_calor(con, filtro_sql="1=1", params=()):
    puntos = {}
    for f in con.execute(f"""SELECT p.mapa, x.x, x.y, x.lado, x.primera_muerte FROM muertes x
                             JOIN partidas p USING(match_id) WHERE {filtro_sql} AND x.x IS NOT NULL""", params):
        puntos.setdefault(f["mapa"], []).append([f["x"], f["y"], f["lado"], f["primera_muerte"]])
    return puntos


def rango(con):
    filas = con.execute("SELECT fecha_utc, rango, rr, cambio_rr, elo FROM rango_historial ORDER BY fecha_utc").fetchall()
    return {"actual": dict(filas[-1]) if filas else None, "historial": [dict(f) for f in filas]}


def alertas(reciente, total):
    # Reglas simples y explicables; el analisis fino lo hara Gemini con los clips
    a = []
    if not reciente.get("partidas"):
        return a
    if reciente["hs_pct"] is not None and reciente["hs_pct"] <= reciente["lobby_hs_pct"]:
        a.append({"tipo": "punteria", "texto": f"Tu % de headshots ({reciente['hs_pct']}%) no supera al de tu lobby "
                  f"({reciente['lobby_hs_pct']}%). Para Radiante tiene que estar claramente arriba."})
    if (reciente["pct_muertes_tradeadas"] or 0) < 25:
        a.append({"tipo": "trades", "texto": f"Solo el {reciente['pct_muertes_tradeadas']}% de tus muertes fue vengada: "
                  "mueres lejos de tu equipo o antes de que puedan apoyarte."})
    if reciente["balance_entrada"] < 0:
        a.append({"tipo": "entradas", "texto": f"Mueres primero mas veces de las que matas primero "
                  f"({reciente['primeras_muertes']} contra {reciente['primeras_kills']})."})
    if reciente["kd_ataque"] and reciente["kd_defensa"] and reciente["kd_ataque"] < reciente["kd_defensa"] - 0.1:
        a.append({"tipo": "ataque", "texto": f"En ataque rindes menos (K/D {reciente['kd_ataque']}) que en defensa "
                  f"(K/D {reciente['kd_defensa']})."})
    return a


def generar():
    con = conectar()
    hoy = dia_actual()
    desde_7 = (hoy - timedelta(days=6)).isoformat()
    desde_30 = (hoy - timedelta(days=29)).isoformat()
    f_hoy, f_7, f_30 = "p.dia_local = ?", "p.dia_local >= ?", "p.dia_local >= ?"
    ultimo_dia = con.execute("SELECT MAX(dia_local) FROM partidas").fetchone()[0]

    reciente = agregar(con, f_30, (desde_30,))
    total = agregar(con)
    resumen = {
        "generado_en": datetime.now(config.zona_ecuador).isoformat(timespec="seconds"),
        "jugador": f"{config.nombre_jugador}#{config.tag_jugador}",
        "meta": "Radiante",
        "dia_actual": hoy.isoformat(),
        "ultimo_dia_jugado": ultimo_dia,
        "periodos": {
            "hoy": agregar(con, f_hoy, (hoy.isoformat(),)),
            "ultimo_dia_jugado": agregar(con, f_hoy, (ultimo_dia,)),
            "7_dias": agregar(con, f_7, (desde_7,)),
            "30_dias": reciente,
            "total": total,
        },
        "agentes": {"30_dias": por_grupo(con, "agente", f_30, (desde_30,)), "total": por_grupo(con, "agente")},
        "mapas": {"30_dias": por_grupo(con, "mapa", f_30, (desde_30,)), "total": por_grupo(con, "mapa")},
        "serie_diaria": serie_diaria(con),
        "rango": rango(con),
        "causas_de_muerte": {"30_dias": causas_de_muerte(con, f_30, (desde_30,)), "total": causas_de_muerte(con)},
        "mapa_de_calor": mapa_de_calor(con, f_30, (desde_30,)),
        "alertas": alertas(reciente if reciente.get("partidas") else total, total),
    }
    salida = config.raiz_proyecto / "datos" / "resumen.json"
    salida.write_text(json.dumps(resumen, ensure_ascii=False, indent=1))
    salida.chmod(0o600)
    return resumen


if __name__ == "__main__":
    r = generar()
    for nombre, p in r["periodos"].items():
        if p.get("partidas"):
            print(f"{nombre:18} partidas={p['partidas']:3}  wr={p['winrate']}%  adr={p['adr']}  hs={p['hs_pct']}%  "
                  f"kast={p['kast_pct']}%  kd={p['kd']}  tradeadas={p['pct_muertes_tradeadas']}%")
    print("Rango actual:", r["rango"]["actual"])
    print("Alertas:")
    for a in r["alertas"]:
        print(" -", a["texto"])
    print("Causas 30 dias:", r["causas_de_muerte"]["30_dias"]["armas"][:3], r["causas_de_muerte"]["30_dias"]["momento"])
    print("Mapas con puntos de calor (30 dias):", {k: len(v) for k, v in r["mapa_de_calor"].items()})
