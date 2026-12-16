// Diamante+ - dibuja cada seccion de la pagina a partir de los documentos (ver DISENO.md)

import { h, rangoEs, fechaCorta, haceCuanto, num, pct, erroresEs } from "./util.js?v=111";
import { graficaLinea, filaPercentil, mostrarTooltip, ocultarTooltip, miniLinea, barras } from "./graficas.js?v=111";
import { mapas, rangos, agentes } from "./catalogo.js?v=111";

const escalera = ["Diamond 1", "Diamond 2", "Diamond 3", "Ascendant 1", "Ascendant 2", "Ascendant 3",
  "Immortal 1", "Immortal 2", "Immortal 3", "Radiant"];
const corto = (r) => r === "Radiant" ? "R" : r.replace("Diamond ", "D").replace("Ascendant ", "A").replace("Immortal ", "I");

function titulo(id, texto, bajada) {
  return [h("h2", { id: `t-${id}` }, texto), bajada ? h("p", { class: "bajada" }, bajada) : null];
}
function poner(el, ...hijos) { el.replaceChildren(...hijos.flat().filter((x) => x !== null && x !== undefined && x !== false)); }
function vacio(...hijos) { return h("div", { class: "vacio" }, ...hijos); }
function cifra(valor, nombre, comparacion, clase) {
  return h("div", { class: "cifra" }, h("div", { class: "valor" }, valor), h("div", { class: "nombre" }, nombre),
    comparacion ? h("div", { class: `comparacion ${clase || ""}` }, comparacion) : null);
}
function chips(opciones, activa, alElegir) {
  const cont = h("div", { class: "chips", role: "group" });
  for (const [valor, texto] of opciones) {
    const b = h("button", { type: "button", class: "chip", "aria-pressed": String(valor === activa) }, texto);
    b.addEventListener("click", () => {
      cont.querySelectorAll(".chip").forEach((x) => x.setAttribute("aria-pressed", "false"));
      b.setAttribute("aria-pressed", "true");
      alElegir(valor);
    });
    cont.append(b);
  }
  return cont;
}

// ---------- Cabecera con escalera de rangos ----------
export function cabecera(el, d) {
  const meta = d.meta || {};
  const [nombre, tag] = String(meta.jugador || "Jugador#").split("#");
  const actual = meta.rango_actual || (d.resumen && d.resumen.rango && d.resumen.rango.actual && d.resumen.rango.actual.rango);
  const rr = meta.rr_actual;
  const picoTxt = d.tracker && d.tracker.rango && d.tracker.rango.pico ? String(d.tracker.rango.pico) : "";
  const pico = escalera.find((r) => picoTxt.startsWith(r)) || null;
  const iActual = escalera.indexOf(actual);
  const iPico = escalera.indexOf(pico);

  const sub = h("p", { class: "jugador-sub" });
  sub.append(h("b", {}, rangoEs(actual)), rr !== null && rr !== undefined ? ` con ${rr} RR. ` : ". ");
  if (iActual >= 0) {
    const faltan = escalera.length - 1 - iActual;
    sub.append(`Te faltan ${faltan} rangos para Radiante`);
    if (iPico > iActual) sub.append(` y ${iPico - iActual} para volver a tu pico (${rangoEs(pico)})`);
    sub.append(".");
  }

  const lista = h("ol", {});
  escalera.forEach((r, i) => {
    const clases = ["peldano"];
    if (iActual >= 0 && i < iActual) clases.push("hecho");
    if (i === iActual) clases.push("actual");
    if (i === iPico) clases.push("pico");
    if (r === "Radiant") clases.push("meta");
    const info = rangos[r] || {};
    const li = h("li", { class: clases.join(" "), title: rangoEs(r) + (i === iPico ? " (tu pico)" : "") },
      info.icono ? h("img", { src: info.icono, alt: "", width: "26", height: "26" }) : null, h("span", { class: "largo" }, rangoEs(r)), h("span", { class: "corto" }, corto(r)));
    if (i === iActual && rr !== null && rr !== undefined) li.append(h("div", { class: "rr", style: `width:${Math.max(0, Math.min(100, rr))}%` }));
    lista.append(li);
  });

  poner(el, 
    h("div", { class: "jugador" }, h("h1", {}, nombre), h("span", { class: "tag" }, `#${tag || ""}`)),
    sub,
    h("div", { class: "escalera", "aria-label": "Escalera de rangos de Diamante 1 a Radiante" }, lista,
      h("p", { class: "escalera-leyenda" },
        h("span", {}, h("i", { class: "l-actual" }), "Ahora (barra blanca = RR)"),
        pico ? h("span", {}, h("i", { class: "l-pico" }), `Tu pico: ${rangoEs(pico)}`) : null,
        h("span", {}, h("i", { class: "l-meta" }), "Meta: Radiante"),
        meta.actualizado ? h("span", {}, `Actualizado ${haceCuanto(meta.actualizado)}`) : null)),
  );
}

// ---------- Antes de jugar ----------
export function antes(el, d) {
  const n = d.nota;
  if (!n || !n.haz) { poner(el, ...titulo("antes", "Antes de jugar"), vacio("Todavía no hay nota.")); return; }
  const [frase, ...resto] = String(n.clave || "").split(". ");
  const bloque = (clase, tituloTxt, items) => h("div", { class: clase }, h("h3", {}, tituloTxt),
    h("ul", { class: "regla" }, ...items.map((x) => h("li", {}, h("b", {}, x.titulo), x.detalle ? h("small", {}, x.detalle) : null))));
  poner(el, 
    ...titulo("antes", "Antes de jugar"),
    h("details", { class: "plegable", open: true },
      h("summary", {}, "Mostrar u ocultar"),
      h("p", { class: "nota-clave" }, frase + (resto.length ? "." : ""), resto.length ? h("small", {}, resto.join(". ")) : null),
      h("div", { class: "reglas" }, bloque("si", "Haz esto", n.haz), bloque("no", "No hagas esto", n.no_hagas)),
      h("h3", {}, "Metas por partida"),
      h("div", { class: "metas" }, ...(n.metas || []).map((m) => h("div", { class: "meta-caja" }, h("strong", {}, m.valor), h("span", {}, m.texto))))));
}

// ---------- Ultimo dia jugado ----------
export function hoy(el, d) {
  const r = d.resumen || {};
  const per = r.periodos || {};
  const dia = per.ultimo_dia_jugado || {};
  const ref = per["30_dias"] && per["30_dias"].partidas ? per["30_dias"] : per.total || {};
  if (!dia.partidas) { poner(el, ...titulo("hoy", "Último día jugado"), vacio("Sin partidas todavía.")); return; }
  const serie = r.serie_diaria || [];
  const ultimo = serie.find((s) => s.dia === r.ultimo_dia_jugado) || {};
  const comp = (v, base, unidad = "", mejorAlto = true) => {
    if (v === null || v === undefined || base === null || base === undefined) return [null, ""];
    const dif = v - base;
    const bueno = mejorAlto ? dif >= 0 : dif <= 0;
    return [`${dif >= 0 ? "+" : ""}${dif.toFixed(1)}${unidad} vs tus 30 días`, bueno ? "sube" : "baja"];
  };
  const [cAdr, kAdr] = comp(dia.adr, ref.adr);
  const [cHs, kHs] = comp(dia.hs_pct, ref.hs_pct, " pts");
  const [cKast, kKast] = comp(dia.kast_pct, ref.kast_pct, " pts");
  const rr = ultimo.cambio_rr;
  const ia = d.resumen_ia && d.resumen_ia.texto && d.resumen_ia.dia === r.ultimo_dia_jugado ? d.resumen_ia : null;
  poner(el, 
    ...titulo("hoy", `Último día: ${fechaCorta(r.ultimo_dia_jugado)}`, "Comparado con tu promedio de los últimos 30 días."),
    h("div", { class: "cifras seis" },
      cifra(`${dia.ganadas || 0}-${dia.perdidas || 0}`, `Partidas (${dia.partidas})`),
      cifra(rr === null || rr === undefined ? "—" : `${rr > 0 ? "+" : ""}${rr}`, "RR del día", null),
      cifra(num(dia.adr, 0), "ADR", cAdr, kAdr),
      cifra(pct(dia.hs_pct), "Headshots", cHs, kHs),
      cifra(pct(dia.kast_pct, 0), "KAST", cKast, kKast),
      cifra(num(dia.kd, 2), "K/D", null)),
    ia ? h("div", { class: "texto-ia" }, h("span", { class: "autor" }, `Resumen del coach (IA, ${ia.modelo})`), ia.texto)
      : h("p", { class: "nota-pie" }, "El resumen escrito del coach aparece cuando la Pi procesa las partidas del día."),
    (r.alertas || []).length ? h("ul", { class: "alertas" }, ...r.alertas.map((a) => h("li", {}, a.texto))) : null,
  );
}

// ---------- Tendencias ----------
export function tendencias(el, d) {
  const r = d.resumen || {};
  const serie = r.serie_diaria || [];
  const total = (r.periodos || {}).total || {};
  const cont = h("div", { class: "graficas" });
  const dibujar = (periodo) => {
    let datos = serie;
    if (periodo !== "todo") {
      const dias = periodo === "7" ? 7 : 30;
      const desde = new Date(new Date(r.dia_actual + "T12:00:00").getTime() - (dias - 1) * 864e5).toISOString().slice(0, 10);
      datos = serie.filter((s) => s.dia >= desde);
    }
    const extra = (s) => `${s.partidas} partida${s.partidas === 1 ? "" : "s"}, ${s.ganadas} ganada${s.ganadas === 1 ? "" : "s"}`;
    const pts = (campo) => datos.map((s) => ({ x: fechaCorta(s.dia), y: s[campo], extra: extra(s) }));
    const wr = datos.map((s) => ({ x: fechaCorta(s.dia), y: s.partidas ? (100 * s.ganadas) / s.partidas : null, extra: extra(s) }));
    cont.replaceChildren(
      graficaLinea({ titulo: "ADR", puntos: pts("adr"), formato: (v) => v.toFixed(0), referencia: total.adr, refTexto: "promedio" }),
      graficaLinea({ titulo: "Headshots %", puntos: pts("hs_pct"), referencia: total.hs_pct, refTexto: "promedio" }),
      graficaLinea({ titulo: "KAST %", puntos: pts("kast_pct"), formato: (v) => v.toFixed(0), referencia: total.kast_pct, refTexto: "promedio" }),
      graficaLinea({ titulo: "% de victorias del día", puntos: wr, formato: (v) => v.toFixed(0), referencia: 50, refTexto: "", limites: [0, 100] }),
    );
  };
  poner(el, ...titulo("tendencias", "Tendencias", "Un punto por día jugado. Toca la gráfica para ver el detalle."),
    chips([["7", "7 días"], ["30", "30 días"], ["todo", "Todo"]], "30", dibujar), cont);
  dibujar("30");
}

// ---------- Percentiles ----------
export function percentiles(el, d) {
  const p = d.percentiles || {};
  const tablas = p.tablas || [];
  if (!tablas.length) { poner(el, ...titulo("percentiles", "Percentiles"), vacio("Sin datos de percentiles.")); return; }
  const pobs = [...new Set(tablas.map((t) => t.poblacion))];
  const nombrePob = (x) => x.startsWith("(d)") ? "Duelistas Diamante y Ascendente" : x.startsWith("(c)") ? "Diamante y Ascendente" : x.startsWith("(b)") ? "Rivales del último año" : "Todos tus rivales";
  const ordenadas = pobs.slice().sort((a, b) => (b.startsWith("(d)") - a.startsWith("(d)")));
  const lista = h("div", { class: "percentiles" });
  const nota = h("p", { class: "nota-pie" });
  let pob = ordenadas[0], periodo = 0;
  const descr = { ACS: "puntaje por ronda", ADR: "daño por ronda", KPR: "kills por ronda", DPR: "muertes por ronda (menos es mejor)",
    APR: "asistencias por ronda", "HS%": "headshots", "KAST%": "rondas con aporte", FKPR: "primeras kills por ronda", FDPR: "primeras muertes (menos es mejor)" };
  const dibujar = () => {
    const delPob = tablas.filter((t) => t.poblacion === pob);
    const t = delPob[Math.min(periodo, delPob.length - 1)];
    lista.replaceChildren(...t.metricas.map((m) => {
      const clave = m.metrica.split(" ")[0];
      return filaPercentil({ nombre: clave, detalle: descr[clave] || "", percentil: m.percentil,
        valor: `tú ${m.valor_jugador} / med. ${m.mediana_poblacion}` });
    }));
    nota.textContent = `Contra ${t.n_poblacion} jugadores-partida (${nombrePob(pob).toLowerCase()}); tus números: ${t.periodo_jugador}. La raya gris es la mediana: a la derecha estás mejor que la mitad.`;
  };
  poner(el, ...titulo("percentiles", "Percentiles", "Contra los jugadores de tus propias partidas. 70 = mejor que el 70%."),
    chips(ordenadas.map((x) => [x, nombrePob(x)]), pob, (v) => { pob = v; dibujar(); }),
    chips([[0, "Último año"], [1, "Últimos 30 días"]], 0, (v) => { periodo = v; dibujar(); }),
    lista, nota,
    (p.referencias_meta || []).length ? h("details", { class: "plegable" }, h("summary", {}, "Referencias: promedio de Ascendente e Inmortal"),
      h("ul", { class: "alertas" }, ...p.referencias_meta.map((x) => h("li", {}, x)))) : null);
  dibujar();
}

// ---------- Coach ----------
export function coach(el, d) {
  const c = d.coach || {};
  if (!c.fortalezas) { poner(el, ...titulo("coach", "Coach"), vacio("Todavía no hay informe del coach.")); return; }
  // Tarjeta compacta: titulo + lo accionable a la vista; el dato y la causa quedan plegados
  const tarjeta = (x, visible, etqVisible, plegados) => h("li", {},
    h("strong", {}, x.titulo),
    x[visible] ? h("p", { class: "accion" }, etqVisible ? h("b", {}, etqVisible + " ") : null, x[visible]) : null,
    h("details", { class: "mas" }, h("summary", {}, "Ver el dato"),
      ...plegados.map(([k, etq]) => x[k] ? h("p", {}, etq ? h("b", {}, etq + " ") : null, x[k]) : null)));
  const lista = (clase, items, visible, etq, plegados) => h("ul", { class: `tarjetas ${clase}` }, ...items.map((x) => tarjeta(x, visible, etq, plegados)));
  poner(el,
    ...titulo("coach", "Coach", `Informe del ${fechaCorta(c.fecha)}. Cada punto tiene su dato: tócalo para verlo.`),
    h("h3", {}, "Lo que hay que corregir"),
    lista("rojo-borde", c.debilidades || [], "consejo", "Qué hacer:", [["dato", ""], ["causa_probable", "Causa probable:"]]),
    h("h3", {}, "Lo que haces muy bien"),
    lista("verde-borde", c.fortalezas || [], "por_que_importa", "", [["dato", ""]]),
    h("h3", {}, "Patrones que no se ven a simple vista"),
    lista("azul-borde", c.patrones_ocultos || [], "que_hacer", "Qué hacer:", [["dato", ""]]),
    h("h3", {}, "Plan de 4 semanas"),
    h("ol", { class: "plan" }, ...(c.plan_4_semanas || []).map((s) => h("li", {}, h("strong", {}, s.foco),
      h("ul", {}, ...(s.ejercicios || []).map((e) => h("li", {}, e))), h("p", {}, "Cómo medir: ", s.como_medir)))),
    (c.limitaciones || []).length ? h("details", { class: "plegable" }, h("summary", {}, "Límites de este análisis"),
      h("ul", { class: "alertas" }, ...c.limitaciones.map((x) => h("li", {}, x)))) : null);
}

// ---------- Muertes analizadas ----------
export function muertes(el, d) {
  const datos = d.clips || {};
  const clips = (datos.clips || []).filter((c) => c.tipo === "muerte");
  const jugadas = (datos.clips || []).filter((c) => c.tipo === "jugada");
  const base = titulo("muertes", "Muertes analizadas", "Cada muerte de tus videos, revisada por Gemini con los datos de la partida.");
  if (!clips.length && !jugadas.length) {
    poner(el, ...base, vacio(h("strong", {}, "Todavía no hay videos analizados. "),
      "Graba una partida completa con NVIDIA y envíala con Diamante+ Enviar: aquí aparecerá cada muerte con su error y qué hacer distinto."));
    return;
  }
  const errores = datos.errores_frecuentes || [];
  const maxN = Math.max(1, ...errores.map((e) => e.n));
  const frec = errores.length ? h("div", { class: "errores-frec" }, h("h3", {}, "Tus errores más repetidos"),
    ...errores.slice(0, 6).map((e) => h("div", { class: "barra-error" }, h("span", {}, erroresEs[e.error_principal] || e.error_principal),
      h("div", { class: "pista" }, h("div", { class: "relleno", style: `width:${(100 * e.n) / maxN}%` })), h("span", { class: "n" }, e.n)))) : null;

  const partidas = [...new Map(clips.concat(jugadas).map((c) => [c.match_id, c])).values()];
  const selector = h("select", { class: "selector", "aria-label": "Elegir partida" },
    h("option", { value: "" }, "Todas las partidas"),
    ...partidas.map((c) => h("option", { value: c.match_id }, `${fechaCorta(c.dia_local)} · ${c.mapa} · ${c.agente}`)));
  const lista = h("div", { class: "clips" });
  const tarjeta = (c) => {
    const a = c.analisis;
    const cab = h("div", { class: "clip-cab" });
    if (c.ejemplo) cab.append(h("span", { class: "etiqueta ejemplo" }, "Ejemplo"));
    if (c.tipo === "jugada") cab.append(h("span", { class: "etiqueta no" }, "Buena jugada"));
    if (a && a.clip_valido) {
      cab.append(h("span", { class: "etiqueta error" }, erroresEs[a.error_principal] || a.error_principal));
      cab.append(h("span", { class: `etiqueta ${a.evitable}` }, a.evitable === "si" ? "Evitable" : a.evitable === "no" ? "No evitable" : "Dudoso"));
    } else if (a && !a.clip_valido) {
      cab.append(h("span", { class: "etiqueta dudoso" }, "Clip sin la muerte (revisar alineación)"));
    } else if (c.tipo === "muerte") {
      cab.append(h("span", { class: "etiqueta dudoso" }, "Análisis pendiente"));
    }
    const cuerpo = [h("h4", {}, c.descripcion || `Ronda ${c.ronda}`)];
    if (a && a.clip_valido) {
      cuerpo.push(h("p", {}, a.que_paso), h("p", {}, h("b", {}, "Por qué: "), a.explicacion), h("p", {}, h("b", {}, "Qué hacer: "), a.consejo));
    }
    const acciones = h("div", { class: "acciones" },
      h("span", {}, `${fechaCorta(c.dia_local)}, ${c.mapa}, ${c.agente}`),
      a && a.momento_clave ? h("span", {}, `Momento clave ${a.momento_clave}`) : null,
      a && a.confianza !== null && a.confianza !== undefined ? h("span", {}, `Confianza ${Math.round(a.confianza * 100)}%`) : null,
      c.drive_url ? h("a", { href: c.drive_url, target: "_blank", rel: "noopener" }, "Ver clip en Drive") : null);
    return h("article", { class: "clip" }, cab, ...cuerpo, acciones);
  };
  const dibujar = () => {
    const filtro = selector.value;
    const ver = clips.concat(jugadas).filter((c) => !filtro || c.match_id === filtro)
      .sort((x, y) => (y.dia_local || "").localeCompare(x.dia_local || "") || (y.prioridad || 0) - (x.prioridad || 0));
    lista.replaceChildren(...ver.slice(0, 40).map(tarjeta));
  };
  selector.addEventListener("change", dibujar);
  poner(el, ...base, frec, selector, lista);
  dibujar();
}

// ---------- Agentes y mapas ----------
function tablaCombinada({ filas30, filasTotal, tracker, tituloCol, icono, minimo = 0 }) {
  const todos = [...new Set([...(tracker || []).map((t) => t[0]), ...filasTotal.map((f) => f.nombre)])];
  const tr = Object.fromEntries((tracker || []).map((t) => [t[0], t]));
  const t30 = Object.fromEntries(filas30.map((f) => [f.nombre, f]));
  const tTot = Object.fromEntries(filasTotal.map((f) => [f.nombre, f]));
  todos.sort((a, b) => ((tr[b] || [])[1] || 0) - ((tr[a] || [])[1] || 0) || ((tTot[b] || {}).partidas || 0) - ((tTot[a] || {}).partidas || 0));
  const conMuestra = (n) => ((tr[n] || [])[1] || 0) >= minimo || ((tTot[n] || {}).partidas || 0) >= 5;
  const nombres = todos.filter(conMuestra);
  const ocultos = todos.filter((n) => !conMuestra(n));
  const celdaWr = (f) => f ? h("td", {}, pct(f.winrate, 0), f.partidas < 5 ? h("span", { class: "poca" }, ` (${f.partidas})`) : ` (${f.partidas})`) : h("td", {}, "—");
  const tabla = h("div", { class: "tabla-env" }, h("table", {},
    h("thead", {},
      h("tr", { class: "grupo" }, h("th", {}, ""), h("th", { colspan: "2" }, "Tracker (toda tu historia)"), h("th", { colspan: "2" }, "Diamante+ 30 días"), h("th", {}, "Diamante+ total")),
      h("tr", {}, h("th", {}, tituloCol), h("th", {}, "% vic. (partidas)"), h("th", {}, "ACS / ADR"), h("th", {}, "% vic. (partidas)"), h("th", {}, "ADR"), h("th", {}, "% vic. (partidas)"))),
    h("tbody", {}, ...nombres.map((n) => {
      const t = tr[n];
      const ic = icono ? icono(n) : null;
      return h("tr", {},
        h("td", {}, h("span", { class: "ag" }, ic ? h("img", { src: ic, alt: "", width: "26", height: "26" }) : null, n)),
        t ? h("td", {}, pct(t[2], 1), ` (${t[1]})`) : h("td", {}, "—"),
        t ? h("td", {}, t.length > 5 ? `${num(t[5], 0)} / ${num(t[4], 0)}` : "—") : h("td", {}, "—"),
        celdaWr(t30[n]), h("td", {}, t30[n] ? num(t30[n].adr, 0) : "—"), celdaWr(tTot[n]));
    }))));
  if (!ocultos.length) return tabla;
  return h("div", {}, tabla, h("p", { class: "nota-pie" }, `Sin mostrar por pocas partidas: ${ocultos.join(", ")}.`));
}

export function agentesMapas(el, d) {
  const r = d.resumen || {};
  const tk = d.tracker || {};
  const mapasTracker = (tk.mapas || []).map((m) => [m[0], m[2], m[1]]);   // [nombre, partidas, wr]
  poner(el, 
    ...titulo("agentes-mapas", "Agentes y mapas", "Tracker cuenta toda tu historia; Diamante+, las partidas que guarda HenrikDev. Entre paréntesis, cuántas partidas."),
    h("h3", {}, "Agentes"),
    tablaCombinada({ filas30: (r.agentes || {})["30_dias"] || [], filasTotal: (r.agentes || {}).total || [], tracker: tk.agentes, tituloCol: "Agente", minimo: 20,
      icono: (n) => (agentes[n] || {}).icono }),
    h("h3", {}, "Mapas"),
    tablaCombinada({ filas30: (r.mapas || {})["30_dias"] || [], filasTotal: (r.mapas || {}).total || [], tracker: mapasTracker, tituloCol: "Mapa", minimo: 20 }),
    tk.fuente ? h("p", { class: "nota-pie" }, `Fuente Tracker: ${tk.fuente}.`) : null);
}

// ---------- Mapa de calor ----------
export function calor(el, d) {
  const puntos = ((d.resumen || {}).mapa_de_calor) || {};
  const nombres = Object.keys(puntos).filter((n) => mapas[n]).sort((a, b) => puntos[b].length - puntos[a].length);
  const base = titulo("calor", "Mapa de calor de tus muertes", "Dónde mueres en los últimos 30 días.");
  if (!nombres.length) { poner(el, ...base, vacio("Sin muertes con posición en los últimos 30 días.")); return; }
  const marco = h("div", { class: "calor-mapa" });
  const resumen = h("div", { class: "calor-leyenda" });
  const dibujar = (nombre) => {
    const p = mapas[nombre];
    const img = h("img", { src: p.imagen, alt: `Mapa de ${nombre}` });
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 1000 1000");
    let ataque = 0, defensa = 0, primeras = 0, fuera = 0;
    for (const [x, y, lado, primera] of puntos[nombre]) {
      const u = y * p.xm + p.xs, v = x * p.ym + p.ys;   // formula de la comunidad; ~98.6% de puntos caen dentro
      if (u < -0.02 || u > 1.02 || v < -0.02 || v > 1.02) { fuera++; continue; }
      const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      c.setAttribute("cx", (u * 1000).toFixed(1)); c.setAttribute("cy", (v * 1000).toFixed(1));
      c.setAttribute("r", primera ? 13 : 9);
      c.setAttribute("fill", lado === "ataque" ? "var(--serie-2)" : "var(--serie-1)");
      c.setAttribute("fill-opacity", "0.85");
      if (primera) { c.setAttribute("stroke", "var(--hueso)"); c.setAttribute("stroke-width", "4"); primeras++; }
      const texto = `${lado === "ataque" ? "Ataque" : "Defensa"}${primera ? ", primera muerte de la ronda" : ""}`;
      c.addEventListener("pointerenter", (ev) => mostrarTooltip(ev.clientX, ev.clientY, [document.createTextNode(texto)]));
      c.addEventListener("pointerdown", (ev) => mostrarTooltip(ev.clientX, ev.clientY, [document.createTextNode(texto)]));
      c.addEventListener("pointerleave", ocultarTooltip);
      svg.append(c);
      if (lado === "ataque") ataque++; else defensa++;
    }
    marco.replaceChildren(img, svg);
    resumen.replaceChildren(
      h("h3", {}, nombre),
      h("span", {}, h("i", { class: "l-ataque" }), `Ataque: ${ataque}`),
      h("span", {}, h("i", { class: "l-defensa" }), `Defensa: ${defensa}`),
      h("span", {}, h("i", { class: "l-primera" }), `Con borde: primera muerte de la ronda (${primeras})`),
      h("p", { class: "nota-pie" }, `Posiciones aproximadas.${fuera ? ` ${fuera} punto(s) fuera del mapa descartados.` : ""}`),
      h("h3", {}, "Todos los mapas (30 días)"),
      h("table", { class: "mini" }, h("thead", {}, h("tr", {}, h("th", {}, "Mapa"), h("th", {}, "Muertes"), h("th", {}, "En ataque"), h("th", {}, "1.ª muerte"))),
        h("tbody", {}, ...nombres.map((n) => {
          const ps = puntos[n]; const at = ps.filter((x) => x[2] === "ataque").length; const pm = ps.filter((x) => x[3]).length;
          return h("tr", { class: n === nombre ? "activo" : null }, h("td", {}, n), h("td", {}, ps.length), h("td", {}, `${Math.round((100 * at) / ps.length)}%`), h("td", {}, pm));
        }))));
  };
  poner(el, ...base, chips(nombres.map((n) => [n, `${n} (${puntos[n].length})`]), nombres[0], dibujar),
    h("div", { class: "calor" }, marco, resumen));
  dibujar(nombres[0]);
}

// ---------- Historial ----------
export function historial(el, d) {
  const lista = ((d.partidas || {}).partidas) || [];
  if (!lista.length) { poner(el, ...titulo("historial", "Historial"), vacio("Sin partidas.")); return; }
  const cuerpo = h("tbody", {});
  let mostradas = 0;
  const fila = (p) => {
    const res = p.gano === 1 ? ["v", "Victoria"] : p.gano === 0 ? ["d", "Derrota"] : ["e", "Empate"];
    return h("tr", {},
      h("td", {}, fechaCorta(p.dia_local)),
      h("td", { style: "text-align:left" }, p.mapa),
      h("td", { style: "text-align:left" }, h("span", { class: "ag" }, (agentes[p.agente] || {}).icono ? h("img", { src: agentes[p.agente].icono, alt: "", width: "26", height: "26" }) : null, p.agente)),
      h("td", { style: "text-align:left" }, h("span", { class: `res ${res[0]}` }, `${res[1]} ${p.marcador}`)),
      h("td", {}, `${p.kills}/${p.muertes}/${p.asistencias}`),
      h("td", {}, num(p.acs, 0)), h("td", {}, num(p.adr, 0)), h("td", {}, pct(p.hs_pct, 0)), h("td", {}, pct(p.kast_pct, 0)),
      h("td", {}, `${p.primeras_kills}/${p.primeras_muertes}`), h("td", {}, p.tiene_video ? "Sí" : ""));
  };
  const boton = h("button", { type: "button", class: "boton" }, "Ver 20 más");
  const mas = () => {
    lista.slice(mostradas, mostradas + 20).forEach((p) => cuerpo.append(fila(p)));
    mostradas += 20;
    boton.hidden = mostradas >= lista.length;
  };
  boton.addEventListener("click", mas);
  poner(el, ...titulo("historial", "Historial de partidas", `${lista.length} partidas competitivas guardadas, la más reciente arriba.`),
    h("div", { class: "tabla-env" }, h("table", {},
      h("thead", {}, h("tr", {}, ...["Día", "Mapa", "Agente", "Resultado", "K/D/A", "ACS", "ADR", "HS", "KAST", "1.ª K/M", "Video"].map((x, i) =>
        h("th", { style: i > 0 && i < 4 ? "text-align:left" : null }, x)))), cuerpo)), boton);
  mas();
}

// ---------- Barra superior: rango actual ----------
export function barraRango(el, d) {
  const m = d.meta || {};
  const info = rangos[m.rango_actual] || {};
  poner(el, info.icono ? h("img", { src: info.icono, alt: "", width: "24", height: "24" }) : null,
    h("span", {}, h("b", {}, rangoEs(m.rango_actual)), m.rr_actual !== null && m.rr_actual !== undefined ? ` ${m.rr_actual} RR` : ""));
}

// ---------- Inicio: tablero con lo mas util ----------
function tarjeta(clases, tituloTxt, enlace, ...hijos) {
  return h("article", { class: `tarjeta ${clases}` },
    tituloTxt || enlace ? h("header", { class: "tarjeta-cab" }, tituloTxt ? h("h3", {}, tituloTxt) : null,
      enlace ? h("a", { href: enlace[0], class: "ver" }, enlace[1]) : null) : null,
    ...hijos);
}

function kpi(nombre, valor, delta, sparkValores, mejorAlto = true, unidad = "") {
  let comp = null;
  if (delta !== null && delta !== undefined && !Number.isNaN(delta)) {
    const bueno = mejorAlto ? delta >= 0 : delta <= 0;
    const flecha = delta >= 0 ? "▲" : "▼";
    comp = h("span", { class: `delta ${bueno ? "sube" : "baja"}` }, `${flecha} ${Math.abs(delta).toFixed(Math.abs(delta) < 1 ? 2 : 1)}${unidad}`, h("small", {}, " vs tu historial"));
  }
  return h("article", { class: "tarjeta kpi" },
    h("span", { class: "kpi-nombre" }, nombre),
    h("strong", { class: "kpi-valor" }, valor),
    comp, sparkValores ? miniLinea(sparkValores) : null);
}

export function inicio(el, d) {
  const r = d.resumen || {};
  const per = r.periodos || {};
  const p30 = per["30_dias"] && per["30_dias"].partidas ? per["30_dias"] : per.total || {};
  const tot = per.total || {};
  const serie = (r.serie_diaria || []).slice(-20);
  const dif = (a, b) => (a === null || a === undefined || b === null || b === undefined ? null : a - b);
  const wr = serie.map((s) => (s.partidas ? (100 * s.ganadas) / s.partidas : null));
  const elo = ((r.rango || {}).historial || []).map((x) => x.elo);
  const meta = d.meta || {};

  // Fila 1: jugador y escalera
  const hero = h("section", { class: "tarjeta hero c12" });
  cabecera(hero, d);

  // Fila 2: cifras clave (30 dias contra el historial)
  const kpis = h("section", { class: "kpis c12", "aria-label": "Cifras de los últimos 30 días" },
    kpi("Rango", `${meta.rr_actual ?? "—"} RR`, null, elo),
    kpi("Victorias 30 d", pct(p30.winrate, 0), dif(p30.winrate, tot.winrate), wr, true, " pts"),
    kpi("K/D 30 d", num(p30.kd, 2), dif(p30.kd, tot.kd), serie.map((s) => s.kd)),
    kpi("ADR 30 d", num(p30.adr, 0), dif(p30.adr, tot.adr), serie.map((s) => s.adr)),
    kpi("Headshots 30 d", pct(p30.hs_pct), dif(p30.hs_pct, tot.hs_pct), serie.map((s) => s.hs_pct), true, " pts"),
    kpi("KAST 30 d", pct(p30.kast_pct, 0), dif(p30.kast_pct, tot.kast_pct), serie.map((s) => s.kast_pct), true, " pts"));

  // Fila 3: ultimo dia, foco del coach, antes de jugar
  const dia = per.ultimo_dia_jugado || {};
  const ultimo = (r.serie_diaria || []).find((s) => s.dia === r.ultimo_dia_jugado) || {};
  const rr = ultimo.cambio_rr;
  const cardDia = tarjeta("c4 dia", `Último día · ${fechaCorta(r.ultimo_dia_jugado)}`, ["#stats", "Ver tendencias"],
    h("div", { class: "dia-marcador" },
      h("strong", { class: dia.ganadas >= dia.perdidas ? "v" : "d" }, `${dia.ganadas || 0}-${dia.perdidas || 0}`),
      h("span", { class: `rr ${rr > 0 ? "sube" : rr < 0 ? "baja" : ""}` }, rr === null || rr === undefined ? "" : `${rr > 0 ? "+" : ""}${rr} RR`)),
    h("dl", { class: "mini-cifras" },
      h("div", {}, h("dt", {}, "ADR"), h("dd", {}, num(dia.adr, 0))),
      h("div", {}, h("dt", {}, "HS"), h("dd", {}, pct(dia.hs_pct, 0))),
      h("div", {}, h("dt", {}, "K/D"), h("dd", {}, num(dia.kd, 2)))),
    h("ul", { class: "dia-partidas" }, ...((d.partidas || {}).partidas || []).filter((p) => p.dia_local === r.ultimo_dia_jugado).slice(0, 5).map((p) =>
      h("li", {}, h("span", {}, p.mapa), h("span", { class: "dia-ag" }, p.agente),
        h("span", { class: `u-res ${p.gano === 1 ? "v" : p.gano === 0 ? "d" : "e"}` }, p.marcador)))),
    d.resumen_ia && d.resumen_ia.texto && d.resumen_ia.dia === r.ultimo_dia_jugado
      ? h("p", { class: "dia-ia" }, d.resumen_ia.texto.split("\n").find((x) => x.trim()) || "") : null);

  const deb = ((d.coach || {}).debilidades || [])[0];
  const cardFoco = tarjeta("c4 foco", "Tu foco hoy", ["#coach", "Ver coach"],
    deb ? h("p", { class: "foco-titulo" }, deb.titulo) : h("p", {}, "Sin informe del coach todavía."),
    deb ? h("p", { class: "foco-accion" }, deb.consejo) : null,
    ((d.coach || {}).debilidades || []).length > 1 ? h("div", { class: "foco-tambien" }, h("span", {}, "También trabaja"),
      h("ul", {}, ...((d.coach || {}).debilidades || []).slice(1, 4).map((x) => h("li", {}, x.titulo)))) : null);

  const n = d.nota || {};
  const cardAntes = tarjeta("c4 antes", "Antes de jugar", ["#coach", "Ver todo"],
    h("ul", { class: "chequeo" },
      ...(n.haz || []).slice(0, 3).map((x) => h("li", { class: "si" }, x.titulo.split(".")[0])),
      ...(n.no_hagas || []).slice(0, 2).map((x) => h("li", { class: "no" }, x.titulo.split(".")[0]))));

  // Fila 4: grafica grande + percentiles
  const grafica = graficaLinea({ titulo: "ADR en tus últimos 20 días jugados", puntos: serie.map((s) => ({ x: fechaCorta(s.dia), y: s.adr,
    extra: `${s.partidas} partida${s.partidas === 1 ? "" : "s"}, ${s.ganadas} ganada${s.ganadas === 1 ? "" : "s"}` })),
    formato: (x) => x.toFixed(0), referencia: tot.adr, refTexto: "tu promedio" });
  const cardGrafica = tarjeta("c8 grafica-grande", null, null, grafica);

  const tablas = (d.percentiles || {}).tablas || [];
  const tDuel = tablas.find((t) => t.poblacion.startsWith("(d)")) || tablas[0];
  const clavesP = ["ACS", "ADR", "KPR", "DPR", "APR", "HS%", "KAST%", "FKPR", "FDPR"];
  const cardPct = tarjeta("c4", "Contra duelistas de tu rango", ["#stats", "Ver percentiles"],
    tDuel ? barras(tDuel.metricas.filter((m) => clavesP.includes(m.metrica.split(" ")[0])).map((m) => ({
      nombre: m.metrica.split(" ")[0], valor: m.percentil ?? 0, texto: m.percentil === null ? "—" : `p${Math.round(m.percentil)}` })),
      { maximo: 100, referencia: 50, refTexto: "mediana" }) : h("p", {}, "Sin percentiles."),
    h("p", { class: "nota-pie" }, "Barra = mejor que ese % de jugadores. Raya = mediana."));

  // Fila 5: agentes y mapas (historia completa de Tracker si existe)
  const tk = d.tracker || {};
  const ag = (tk.agentes || []).slice().sort((a, b) => b[1] - a[1]).slice(0, 8);
  const cardAg = tarjeta("c6", "Tus 8 agentes más jugados", ["#stats", "Ver tabla"],
    ag.length ? barras(ag.map((a) => ({ nombre: a[0], icono: (agentes[a[0]] || {}).icono, valor: a[2], texto: `${Math.round(a[2])}% (${a[1]})` })),
      { maximo: 100, referencia: 50, refTexto: "50%" })
      : barras(((r.agentes || {}).total || []).slice(0, 6).map((a) => ({ nombre: a.nombre, icono: (agentes[a.nombre] || {}).icono, valor: a.winrate, texto: `${Math.round(a.winrate)}% (${a.partidas})` })), { referencia: 50 }));
  const mp = (tk.mapas || []).slice().sort((a, b) => b[2] - a[2]).slice(0, 8).sort((a, b) => b[1] - a[1]);
  const cardMp = tarjeta("c6", "Tus 8 mapas más jugados", ["#stats", "Ver tabla"],
    barras(mp.map((m) => ({ nombre: m[0], valor: m[1], texto: `${Math.round(m[1])}% (${m[2]})` })), { maximo: 100, referencia: 50, refTexto: "50%" }));

  // Fila 6: mapa de calor en miniatura, errores, ultimas partidas
  const calorPts = r.mapa_de_calor || {};
  const mapaTop = Object.keys(calorPts).filter((x) => mapas[x]).sort((a, b) => calorPts[b].length - calorPts[a].length)[0];
  const miniCalor = h("a", { href: "#mapa", class: "calor-mini", "aria-label": "Abrir el mapa de calor" });
  if (mapaTop) {
    const p = mapas[mapaTop];
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 1000 1000");
    for (const [x, y, lado] of calorPts[mapaTop]) {
      const u = y * p.xm + p.xs, w = x * p.ym + p.ys;
      if (u < 0 || u > 1 || w < 0 || w > 1) continue;
      const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      c.setAttribute("cx", (u * 1000).toFixed(0)); c.setAttribute("cy", (w * 1000).toFixed(0)); c.setAttribute("r", "14");
      c.setAttribute("fill", lado === "ataque" ? "var(--serie-2)" : "var(--serie-1)");
      svg.append(c);
    }
    miniCalor.append(h("img", { src: p.imagen, alt: "", width: "400", height: "400" }), svg);
  }
  const cardCalor = tarjeta("c4", mapaTop ? `Dónde mueres en ${mapaTop}` : "Mapa de calor", ["#mapa", "Ver mapas"],
    mapaTop ? miniCalor : h("p", {}, "Sin datos de posición."),
    h("p", { class: "leyenda-mini" }, h("i", { class: "l-ataque" }), "Ataque ", h("i", { class: "l-defensa" }), "Defensa"));

  const clips = (d.clips || {}).clips || [];
  const errores = (d.clips || {}).errores_frecuentes || [];
  const cardMuertes = tarjeta("c4", "Muertes analizadas", ["#muertes", "Ver muertes"],
    errores.length ? barras(errores.slice(0, 4).map((e) => ({ nombre: erroresEs[e.error_principal] || e.error_principal, valor: e.n, texto: `${e.n}` })),
      { maximo: Math.max(...errores.map((e) => e.n)) })
      : h("div", { class: "vacio-mini" }, h("strong", {}, clips.length ? "Análisis pendiente" : "Todavía sin videos"),
        h("p", {}, "Envía una partida grabada con Diamante+ Enviar y aquí verás tus errores más repetidos.")));

  const partidas = ((d.partidas || {}).partidas || []).slice(0, 6);
  const cardPartidas = tarjeta("c4", "Últimas partidas", ["#historial", "Ver historial"],
    h("ul", { class: "ultimas" }, ...partidas.map((p) => h("li", {},
      (agentes[p.agente] || {}).icono ? h("img", { src: agentes[p.agente].icono, alt: p.agente, width: "32", height: "32" }) : h("span", {}, p.agente),
      h("span", { class: "u-mapa" }, p.mapa, h("small", {}, fechaCorta(p.dia_local))),
      h("span", { class: `u-res ${p.gano === 1 ? "v" : p.gano === 0 ? "d" : "e"}` }, p.marcador),
      h("span", { class: "u-kda" }, `${p.kills}/${p.muertes}/${p.asistencias}`)))));

  poner(el, h("div", { class: "tablero" }, hero, kpis, cardDia, cardFoco, cardAntes, cardGrafica, cardPct, cardAg, cardMp, cardCalor, cardMuertes, cardPartidas));
}

export function pie(el, d, alSalir) {
  const m = d.meta || {};
  poner(el, 
    h("p", {}, `Diamante+ ${m.version || ""}. Datos: HenrikDev API, capturas de tracker.gg y análisis de Gemini. ${m.partidas_total || 0} partidas, ${m.clips_analizados || 0} muertes analizadas.`),
    alSalir ? h("button", { type: "button", class: "boton", onclick: alSalir }, "Cerrar sesión") : null);
}

export function dibujarTodo(d, alSalir) {
  // Cada seccion por separado: si una falla (o falta su contenedor), las demas se muestran igual
  const partes = [
    ["barra-rango", (el) => barraRango(el, d)], ["v-inicio", (el) => inicio(el, d)],
    ["antes", (el) => antes(el, d)], ["coach", (el) => coach(el, d)], ["muertes", (el) => muertes(el, d)],
    ["tendencias", (el) => tendencias(el, d)], ["percentiles", (el) => percentiles(el, d)],
    ["agentes-mapas", (el) => agentesMapas(el, d)], ["calor", (el) => calor(el, d)],
    ["historial", (el) => historial(el, d)], ["pie", (el) => pie(el, d, alSalir)],
  ];
  for (const [id, dibujar] of partes) {
    const el = document.getElementById(id);
    if (!el) { console.warn(`Falta el contenedor #${id} (¿página en caché?)`); continue; }
    try { dibujar(el); }
    catch (e) {
      console.error(`Error dibujando #${id}:`, e);
      el.replaceChildren(h("div", { class: "vacio" }, "No se pudo mostrar esta sección. Recarga la página (Ctrl+F5)."));
    }
  }
}
