// Diamante+ - carga de datos: Firebase (produccion) o archivos locales (vista previa en localhost con ?local=1)
// La configuracion web de Firebase es publica por diseno; la proteccion real son las reglas de Firestore.

export const claves = ["meta", "resumen", "partidas", "clips", "coach", "percentiles", "tracker", "nota", "resumen_ia"];

const firebaseVersion = "10.14.1";
const firebaseConfig = {
  apiKey: "AIzaSyDE_RjOpcGaqMJ439e1OdQ9qisNfSVfKso",
  authDomain: "diamante-plus.firebaseapp.com",
  projectId: "diamante-plus",
  storageBucket: "diamante-plus.firebasestorage.app",
  messagingSenderId: "183737136709",
  appId: "1:183737136709:web:979dd2d7d356374e2e152c",
};
const coleccion = "diamante";

export function esLocal() {
  const host = location.hostname;
  return (host === "localhost" || host === "127.0.0.1") && new URLSearchParams(location.search).has("local");
}

export async function cargarLocal() {
  const datos = {};
  await Promise.all(claves.map(async (c) => {
    try {
      const r = await fetch(`./_local/${c}.json`, { cache: "no-store" });
      datos[c] = r.ok ? await r.json() : null;
    } catch (e) {
      datos[c] = null;
    }
  }));
  return datos;
}

// ---------- Firebase ----------
const fb = {};

export async function iniciarFirebase() {
  const base = `https://www.gstatic.com/firebasejs/${firebaseVersion}/`;
  const [app, auth, fs] = await Promise.all([
    import(base + "firebase-app.js"),
    import(base + "firebase-auth.js"),
    import(base + "firebase-firestore.js"),
  ]);
  fb.auth = auth;
  fb.fs = fs;
  fb.app = app.initializeApp(firebaseConfig, "diamante");
  fb.sesion = auth.getAuth(fb.app);
  fb.db = fs.getFirestore(fb.app);
  return fb;
}

export function alCambiarSesion(callback) {
  fb.auth.onAuthStateChanged(fb.sesion, callback);
}

export async function entrar() {
  const proveedor = new fb.auth.GoogleAuthProvider();
  try {
    await fb.auth.signInWithPopup(fb.sesion, proveedor);
  } catch (e) {
    const codigo = e && e.code;
    if (codigo === "auth/popup-blocked" || codigo === "auth/operation-not-supported-in-this-environment"
        || codigo === "auth/cancelled-popup-request") {
      return fb.auth.signInWithRedirect(fb.sesion, proveedor);
    }
    if (codigo === "auth/popup-closed-by-user") return null;
    throw e;
  }
}

export function salir() {
  return fb.auth.signOut(fb.sesion);
}

async function leerDocumento(clave) {
  const ref = fb.fs.doc(fb.db, coleccion, clave);
  const snap = await fb.fs.getDoc(ref);
  if (!snap.exists()) return null;
  const d = snap.data();
  if (d.partes) {
    let texto = "";
    for (let i = 1; i <= d.partes; i++) {
      const parte = await fb.fs.getDoc(fb.fs.doc(fb.db, coleccion, `${clave}__${i}`));
      texto += parte.exists() ? parte.data().json : "";
    }
    return JSON.parse(texto);
  }
  return d.json ? JSON.parse(d.json) : null;
}

export async function cargarFirestore() {
  const datos = {};
  // Primero meta: si falla por permisos, no vale la pena seguir
  datos.meta = await leerDocumento("meta");
  await Promise.all(claves.filter((c) => c !== "meta").map(async (c) => {
    datos[c] = await leerDocumento(c);
  }));
  return datos;
}
