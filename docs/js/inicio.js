// Diamante+ - arranque: vista previa local o Firebase (login con Google -> Firestore)

import { esLocal, cargarLocal, iniciarFirebase, alCambiarSesion, entrar, salir, cargarFirestore } from "./datos.js?v=111";
import { dibujarTodo } from "./vistas.js?v=111";
import { h } from "./util.js?v=111";

const $ = (id) => document.getElementById(id);

function mostrar(pantalla) {
  $("pantalla-carga").hidden = pantalla !== "carga";
  $("pantalla-acceso").hidden = pantalla !== "acceso";
  $("app").hidden = pantalla !== "app";
  document.body.dataset.estado = pantalla;
}

function mensajeAcceso(texto, detalle) {
  $("acceso-texto").textContent = texto;
  const caja = $("acceso-detalle");
  if (detalle) { caja.replaceChildren(...detalle); caja.hidden = false; } else { caja.hidden = true; }
}

// Navegacion entre vistas con el hash (#inicio, #coach, ...): una vista visible a la vez
const vistas = ["inicio", "coach", "muertes", "stats", "mapa", "historial"];
function mostrarVista() {
  const pedida = location.hash.replace("#", "");
  const vista = vistas.includes(pedida) ? pedida : "inicio";
  document.querySelectorAll(".vista").forEach((v) => { v.hidden = v.dataset.vista !== vista; });
  document.querySelectorAll("a[data-vista]").forEach((a) => {
    if (a.dataset.vista === vista) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
}
function iniciarNavegacion() {
  window.addEventListener("hashchange", mostrarVista);
  mostrarVista();
}

function hayDatos(d) {
  return d && Object.values(d).some((x) => x && Object.keys(x).length);
}

async function arrancarLocal() {
  mostrar("carga");
  const d = await cargarLocal();
  if (!hayDatos(d)) { $("carga-texto").textContent = "No hay datos en docs/_local/."; return; }
  dibujarTodo(d, null);
  mostrar("app");
  iniciarNavegacion();
}

async function arrancarFirebase() {
  mostrar("carga");
  try {
    await iniciarFirebase();
  } catch (e) {
    $("carga-texto").textContent = "No se pudo cargar Firebase. Revisa tu conexión y recarga la página.";
    return;
  }
  $("boton-entrar").addEventListener("click", async () => {
    try { await entrar(); }
    catch (e) { mensajeAcceso("No se pudo iniciar sesión.", [document.createTextNode(e && e.message ? e.message : String(e))]); }
  });
  alCambiarSesion(async (usuario) => {
    if (!usuario) { mostrar("acceso"); return; }
    mostrar("carga");
    $("carga-texto").textContent = "Cargando tus datos…";
    try {
      const d = await cargarFirestore();
      if (!hayDatos(d)) {
        mensajeAcceso("Entraste, pero todavía no hay datos publicados.", [
          document.createTextNode("La Pi publica los datos cuando tiene configurada la cuenta de servicio de Firebase."),
          h("br"), h("strong", {}, "Cuenta: "), document.createTextNode(usuario.email || "")]);
        mostrar("acceso");
        botonSalir();
        return;
      }
      dibujarTodo(d, () => salir());
      mostrar("app");
      iniciarNavegacion();
    } catch (e) {
      const sinPermiso = e && (e.code === "permission-denied" || String(e.message || "").includes("permission"));
      mensajeAcceso(sinPermiso
        ? "Tu cuenta no tiene acceso a estos datos."
        : "No se pudieron leer los datos.", [
        sinPermiso
          ? document.createTextNode("Si eres el dueño, agrega esta cuenta a las reglas de Firestore (colección diamante).")
          : document.createTextNode(e && e.message ? e.message : String(e)),
        h("br"), h("strong", {}, "Cuenta: "), document.createTextNode(usuario.email || ""),
        h("br"), h("strong", {}, "UID: "), document.createTextNode(usuario.uid || "")]);
      mostrar("acceso");
      botonSalir();
    }
  });
}

function botonSalir() {
  // Reemplaza el boton para quitarle el evento de "entrar"
  const viejo = $("boton-entrar");
  const b = viejo.cloneNode(true);
  viejo.replaceWith(b);
  b.textContent = "Cerrar sesión y entrar con otra cuenta";
  b.addEventListener("click", async () => { await salir(); location.reload(); });
}

if (esLocal()) arrancarLocal(); else arrancarFirebase();
