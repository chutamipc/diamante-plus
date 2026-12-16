// Diamante+ - utilidades: crear elementos sin innerHTML (los datos nunca se interpretan como HTML), formatos

export function h(tag, attrs = {}, ...hijos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;   // CSSOM: permitido por la CSP (el atributo style no)
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    el.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return el;
}

const rangosEs = { Iron: "Hierro", Bronze: "Bronce", Silver: "Plata", Gold: "Oro", Platinum: "Platino",
  Diamond: "Diamante", Ascendant: "Ascendente", Immortal: "Inmortal", Radiant: "Radiante", Unrated: "Sin rango" };

export function rangoEs(nombre) {
  if (!nombre) return "—";
  const [base, num] = String(nombre).split(" ");
  return `${rangosEs[base] || base}${num ? " " + num : ""}`;
}

export function fechaCorta(iso) {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return d.toLocaleDateString("es-EC", { day: "numeric", month: "short" });
}

export function haceCuanto(iso) {
  if (!iso) return "";
  const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 2) return "hace un momento";
  if (min < 60) return `hace ${min} min`;
  const horas = Math.round(min / 60);
  if (horas < 48) return `hace ${horas} h`;
  return `hace ${Math.round(horas / 24)} días`;
}

export const num = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(d));
export const pct = (v, d = 1) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(d)}%`);

export const erroresEs = {
  sin_apoyo: "Sin apoyo del equipo",
  peek_sin_utilidad: "Asomarse sin habilidad",
  re_peek: "Re-asomar el mismo ángulo",
  mira_mal_colocada: "Mira mal colocada",
  disparo_en_movimiento: "Disparar en movimiento",
  posicion_expuesta: "Posición expuesta",
  rotacion_o_timing: "Rotación o timing",
  superado_en_duelo: "Perdió el duelo",
  utilidad_enemiga: "Habilidad enemiga",
  inevitable: "Inevitable",
  otro: "Otro",
};
