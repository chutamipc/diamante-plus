// Diamante+ - graficas SVG livianas: linea con cruz y tooltip, barras de percentil
// Reglas: un eje por grafica, linea de 2px, rejilla discreta, etiqueta directa del ultimo valor, tabla accesible.

import { h } from "./util.js?v=111";

const ns = "http://www.w3.org/2000/svg";
function s(tag, attrs = {}) {
  const el = document.createElementNS(ns, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

const tooltip = () => document.getElementById("tooltip");

export function mostrarTooltip(x, y, nodos) {
  const t = tooltip();
  t.replaceChildren(...nodos);
  t.hidden = false;
  const ancho = t.offsetWidth, alto = t.offsetHeight;
  let left = x + 14, top = y - alto - 12;
  if (left + ancho > window.innerWidth - 8) left = x - ancho - 14;
  if (top < 8) top = y + 16;
  t.style.left = `${Math.max(8, left)}px`;
  t.style.top = `${top}px`;
}
export function ocultarTooltip() { tooltip().hidden = true; }

// puntos: [{x: etiqueta, y: numero, extra: texto opcional}]
export function graficaLinea({ titulo, puntos, formato = (v) => v.toFixed(1), referencia = null, refTexto = "", limites = null }) {
  const caja = h("div", { class: "grafica" });
  caja.append(h("h3", {}, titulo));
  const validos = puntos.filter((p) => p.y !== null && p.y !== undefined && !Number.isNaN(p.y));
  if (validos.length < 2) {
    caja.append(h("p", { class: "ultimo" }, "Pocos datos en este periodo."));
    return caja;
  }
  const ultimo = validos[validos.length - 1];
  caja.append(h("p", { class: "ultimo" }, `Último: ${formato(ultimo.y)} (${ultimo.x})`));

  const W = 600, H = 200, m = { i: 40, d: 14, a: 12, b: 26 };
  const ys = validos.map((p) => p.y).concat(referencia !== null ? [referencia] : []);
  let min = Math.min(...ys), max = Math.max(...ys);
  if (min === max) { min -= 1; max += 1; }
  const margen = (max - min) * 0.12;
  min -= margen; max += margen;
  if (limites) { min = Math.max(limites[0], min); max = Math.min(limites[1], max); }
  const px = (i) => m.i + (i / (validos.length - 1)) * (W - m.i - m.d);
  const py = (v) => m.a + (1 - (v - min) / (max - min)) * (H - m.a - m.b);

  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${titulo}: último valor ${formato(ultimo.y)}` });
  for (let k = 0; k <= 3; k++) {
    const v = min + (k / 3) * (max - min);
    svg.append(s("line", { class: "rejilla", x1: m.i, x2: W - m.d, y1: py(v), y2: py(v) }));
    const t = s("text", { class: "eje", x: m.i - 6, y: py(v) + 4, "text-anchor": "end" });
    t.textContent = formato(v);
    svg.append(t);
  }
  const t0 = s("text", { class: "eje", x: m.i, y: H - 6 });
  t0.textContent = validos[0].x;
  const t1 = s("text", { class: "eje", x: W - m.d, y: H - 6, "text-anchor": "end" });
  t1.textContent = ultimo.x;
  svg.append(t0, t1);
  if (referencia !== null) {
    svg.append(s("line", { class: "referencia", x1: m.i, x2: W - m.d, y1: py(referencia), y2: py(referencia) }));
    const rt = s("text", { class: "ref-texto", x: m.i + 4, y: py(referencia) - 6, "text-anchor": "start" });
    rt.textContent = `${refTexto} ${formato(referencia)}`;
    svg.append(rt);
  }
  const d = validos.map((p, i) => `${i ? "L" : "M"}${px(i).toFixed(1)},${py(p.y).toFixed(1)}`).join(" ");
  svg.append(s("path", { class: "linea", d }));
  svg.append(s("circle", { class: "punto", cx: px(validos.length - 1), cy: py(ultimo.y), r: 5 }));

  // Capa de interaccion: cruz + tooltip
  const cruz = s("line", { class: "cruz", y1: m.a, y2: H - m.b, visibility: "hidden" });
  const marca = s("circle", { class: "punto", r: 5, visibility: "hidden" });
  const capa = s("rect", { x: m.i, y: 0, width: W - m.i - m.d, height: H, fill: "transparent" });
  svg.append(cruz, marca, capa);
  const mover = (ev) => {
    const r = svg.getBoundingClientRect();
    const x = ((ev.clientX - r.left) / r.width) * W;
    const i = Math.max(0, Math.min(validos.length - 1, Math.round(((x - m.i) / (W - m.i - m.d)) * (validos.length - 1))));
    const p = validos[i];
    cruz.setAttribute("x1", px(i)); cruz.setAttribute("x2", px(i)); cruz.setAttribute("visibility", "visible");
    marca.setAttribute("cx", px(i)); marca.setAttribute("cy", py(p.y)); marca.setAttribute("visibility", "visible");
    const nodos = [h("b", {}, `${titulo}: ${formato(p.y)}`), h("br"), document.createTextNode(p.x)];
    if (p.extra) nodos.push(h("br"), document.createTextNode(p.extra));
    mostrarTooltip(ev.clientX, ev.clientY, nodos);
  };
  const salir = () => { cruz.setAttribute("visibility", "hidden"); marca.setAttribute("visibility", "hidden"); ocultarTooltip(); };
  capa.addEventListener("pointermove", mover);
  capa.addEventListener("pointerdown", mover);
  capa.addEventListener("pointerleave", salir);

  // Teclado: Tab para entrar a la grafica, flechas para recorrer los puntos (WCAG 2.1.1)
  let indice = validos.length - 1;
  svg.setAttribute("tabindex", "0");
  svg.setAttribute("aria-description", "Usa las flechas izquierda y derecha para recorrer los días");
  const mostrarIndice = () => {
    const p = validos[indice];
    const r = svg.getBoundingClientRect();
    const x = r.left + (px(indice) / W) * r.width, y = r.top + (py(p.y) / H) * r.height;
    cruz.setAttribute("x1", px(indice)); cruz.setAttribute("x2", px(indice)); cruz.setAttribute("visibility", "visible");
    marca.setAttribute("cx", px(indice)); marca.setAttribute("cy", py(p.y)); marca.setAttribute("visibility", "visible");
    const nodos = [h("b", {}, `${titulo}: ${formato(p.y)}`), h("br"), document.createTextNode(p.x)];
    if (p.extra) nodos.push(h("br"), document.createTextNode(p.extra));
    mostrarTooltip(x, y, nodos);
  };
  svg.addEventListener("focus", mostrarIndice);
  svg.addEventListener("blur", salir);
  svg.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowLeft") indice = Math.max(0, indice - 1);
    else if (ev.key === "ArrowRight") indice = Math.min(validos.length - 1, indice + 1);
    else if (ev.key === "Home") indice = 0;
    else if (ev.key === "End") indice = validos.length - 1;
    else if (ev.key === "Escape") { salir(); return; }
    else return;
    ev.preventDefault();
    mostrarIndice();
  });
  caja.append(svg);

  // Tabla accesible
  const filas = validos.slice(-30).reverse().map((p) => h("tr", {}, h("td", {}, p.x), h("td", {}, formato(p.y)), h("td", {}, p.extra || "")));
  caja.append(h("details", { class: "tabla-datos" }, h("summary", {}, "Ver los datos"),
    h("div", { class: "tabla-env" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Día"), h("th", {}, titulo), h("th", {}, ""))), h("tbody", {}, ...filas)))));
  return caja;
}

// Barra de percentil (0-100) con marca en la mediana (50)
export function filaPercentil({ nombre, detalle, percentil, valor }) {
  const p = percentil === null || percentil === undefined ? null : Math.max(0, Math.min(100, percentil));
  const fila = h("div", { class: "fila-p" });
  fila.append(h("div", { class: "nombre" }, nombre, h("small", {}, detalle)));
  const pista = h("div", { class: "pista", role: "img", "aria-label": p === null ? "sin dato" : `percentil ${Math.round(p)}` });
  if (p !== null) pista.append(h("div", { class: "relleno", style: `width:${p}%` }));
  pista.append(h("div", { class: "mediana", title: "Mediana (percentil 50)" }));
  fila.append(pista);
  fila.append(h("div", { class: "pct" }, p === null ? "—" : `${Math.round(p)}`, h("small", {}, valor)));
  return fila;
}

// Mini-grafica (sparkline) para las cifras del inicio: solo la forma de la tendencia, sin ejes
export function miniLinea(valores, { alto = 36 } = {}) {
  const v = valores.filter((x) => x !== null && x !== undefined && !Number.isNaN(x));
  const W = 120, H = alto;
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "mini-linea", "aria-hidden": "true", preserveAspectRatio: "none" });
  if (v.length < 2) return svg;
  let min = Math.min(...v), max = Math.max(...v);
  if (min === max) { min -= 1; max += 1; }
  const px = (i) => 2 + (i / (v.length - 1)) * (W - 6);
  const py = (x) => 3 + (1 - (x - min) / (max - min)) * (H - 6);
  const d = v.map((x, i) => `${i ? "L" : "M"}${px(i).toFixed(1)},${py(x).toFixed(1)}`).join(" ");
  svg.append(s("path", { d: `${d} L${px(v.length - 1)},${H} L${px(0)},${H} Z`, class: "mini-area" }));
  svg.append(s("path", { d, class: "mini-trazo" }));
  svg.append(s("circle", { cx: px(v.length - 1), cy: py(v[v.length - 1]), r: 3.2, class: "mini-punto" }));
  return svg;
}

// Barras horizontales con etiqueta directa y linea de referencia (ej. 50% de victorias)
// items: [{nombre, valor, texto, icono?}]  valor en la escala 0..maximo
export function barras(items, { maximo = 100, referencia = null, refTexto = "" } = {}) {
  const cont = h("div", { class: "barras" });
  for (const it of items) {
    const ancho = Math.max(0, Math.min(100, (100 * it.valor) / maximo));
    const pista = h("div", { class: "barra-pista" }, h("div", { class: "barra-relleno", style: `width:${ancho}%` }));
    if (referencia !== null) pista.append(h("div", { class: "barra-ref", style: `left:${(100 * referencia) / maximo}%`, title: refTexto }));
    cont.append(h("div", { class: "barra-fila" },
      h("span", { class: "barra-nombre" }, it.icono ? h("img", { src: it.icono, alt: "", width: "22", height: "22" }) : null, it.nombre),
      pista,
      h("span", { class: "barra-valor" }, it.texto)));
  }
  return cont;
}
