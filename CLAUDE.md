# Diamante+ (analizador de partidas de Valorant)

Creado: 2026-12-14

## Objetivo
Analizar las partidas competitivas de Daniel (Riot ID: God Velita#ECU, Diamante)
y decirle en que mejorar, con metricas y un resumen diario en una pagina publica de GitHub Pages.

## Decisiones tomadas (2026-12-14)
- Nombre: Diamante+ (carpeta Diamante_Plus).
- Envio MANUAL: al terminar de jugar, un programa en la PC manda las grabaciones a la Pi. Nada de consultar en bucle.
- Pagina publica en GitHub Pages: aceptado.
- Analisis de video con Gemini (propuesta de Daniel). Las metricas exactas salen de datos de la partida, no del video.
- PC: Windows 10.
- Disco NVMe: lo resuelve Daniel antes de terminar el proyecto.
- SIN Docker (2026-12-14): Python directo con venv propio + servicio systemd. Docker quedo apagado en la Pi.

## Arquitectura propuesta (pendiente de aprobar)
PC (NVIDIA graba) -> app "Enviar" -> Pi (recibe, reduce video con ffmpeg, pide stats, Gemini analiza) -> genera HTML -> push a GitHub Pages.

## Pendientes
- Aprobar arquitectura.
- API key Gemini (proyecto FREE) guardada en ~/.config/diamante_plus/.env (chmod 600). 2026-12-14 pruebas OK con gemini-3.5-flash-lite (2.5-flash ya no se da a cuentas nuevas; 3.5-flash tambien responde). Video 10 s 720p = ~680 tokens -> partida 40 min ~ 160k tokens (estimado). Conto mal numeros del video (confirma: numeros exactos NO de Gemini). Falta HenrikDev.
- Graba con NVIDIA (ShadowPlay/App), no OBS.
- GitHub: chutamipc, gh logueado + llave SSH diamante-plus-rpi5 (2026-12-14). Repo publico: github.com/chutamipc/diamante-plus. Commits con email noreply.

## Gemini gratis y video (investigado 2026-12-14)
- Modelos OK con key Free: gemini-3.5-flash-lite (principal), gemini-3.1-flash-lite, gemini-3-flash-preview. 3.5-flash y 3.8-flash dieron 503 (saturados, no confirmado si son gratis). 3.1-pro y gemini-4-neon: 429 (sin cuota gratis). 2.5-*: no disponibles para cuentas nuevas.
- Limites diarios del nivel Free: NO verificados (aistudio.google.com/rate-limit pide login; Daniel debe mirarlos).
- File API: max 2 GB por archivo en Free. Video a 1 FPS: ~100 tokens/s (resolucion baja) o ~300 (alta). Partida 40 min ~ 240k tokens.
- Modo "agentic" (3.5 flash lite, 3.8 flash): hasta 88% menos tokens en videos largos.
- Se puede recortar intervalo y fps (0-24] en la peticion; solo se cobran los tokens del recorte.
- Plan propuesto: la PC achica el video con NVENC al terminar (720p) y lo manda a la Pi; la Pi recorta los ~10 s antes de cada muerte (tiempos desde HenrikDev) y manda solo esos clips a Gemini.

## Decision 2026-12-14: la Pi recorta y prioriza
- Daniel configura bien NVIDIA para que el video llegue liviano (sin re-codificar en PC).
- La Pi corta con ffmpeg "-c copy" (sin re-codificar, rapido) los momentos clave y los ordena por prioridad; solo esos clips van a Gemini.
- Momentos clave salen de los datos de la partida (HenrikDev): primeras muertes, muertes, clutch perdidos, rondas perdidas. Tope de clips por partida.
- Tras procesar, borrar el video original (disco limitado).

## Avance 2026-12-14
- Conector GitHub de Claude OK (token via ~/.bashrc con gh auth token).
- diamante/metricas.py: K/D/A, ADR, HS%, KAST, FK/FD, trades (5 s), multikills, clutch, ataque/defensa, vs promedio del lobby. Probado con partida Haven (ADR 210 coincide sumando damage_events).

- PASO 2 HECHO: diamante/tendencias.py -> datos/resumen.json (periodos hoy/ultimo dia/7/30/total, agentes, mapas, serie diaria + RR, causas de muerte, mapa de calor 30 d, alertas por reglas).
- PASO 1 HECHO: datos/diamante.db con 160 partidas competitivas (2022-10-15 a 2026-12-13), 2528 muertes, 20 registros de rango. Importar nuevas: .venv/bin/python -m diamante.importar

- PERCENTILES (2026-12-15, verificados): datos/percentiles_2026-12-15.json. Vs duelistas Diamante/Ascendente (n=236), 365 d: ACS p35, ADR p39, KPR p36, FKPR p36, FDPR p58, KAST p40, HS p56, APR p75. Incluye partidas con agentes no duelistas (sesgo).

## Herramientas Claude (2026-12-14)
- pyright (revisar tipos en Python), playwright (probar y capturar la pagina en Chromium), security-guidance (avisar si se filtra una key), frontend-design + dataviz + ux-ui-audit (pagina bonita y accesible).

## Investigacion completa: notas/investigacion_2026-12-14.md

## Fuente de estadisticas (decidido 2026-12-14): HenrikDev API
- Gana HenrikDev Basic: PROBADA OK 2026-12-14 (key en .env como HENRIK_API_KEY, 30 req/min). Region latam, plataforma pc. Una prueba completa gasta ~11 del limite. Rango actual: Diamond 1, 83 RR.
- /valorant/v4/match/{affinity}/{match_id}: kills con time_in_match_in_ms y time_in_round_in_ms, posiciones, rondas, economia. Sirve para cortar clips.
- /valorant/v4/matches/{affinity}/{platform}/{name}/{tag} para buscar la ultima partida; mmr-history para rango.
- API oficial Riot descartada: no aprueba apps de uso personal y no hay personal keys para Valorant.
- Respaldo: API local del cliente Riot desde la PC (no oficial).

## Decisiones de datos y pagina (2026-12-14)
- BD: SQLite local (WAL + synchronous=FULL). Copia de seguridad: se define al final del proyecto.
- Solo partidas COMPETITIVAS. Importar todo el historial disponible en HenrikDev.
- Dia = de 04:00 a 04:00 hora Ecuador. Pagina en espanol.
- Meta: RADIANTE y competir profesionalmente (Daniel). La pagina mide el progreso hacia eso.
- Pagina publica pero con LOGIN de su cuenta Google principal, como chutamipc/rutina (Firebase Auth + Firestore). Los datos NO van en el repo publico: van en Firestore con reglas que solo dejan leer a su cuenta.
- Clips: TODAS las muertes. Guardar en la Pi + coleccion de los mas importantes en Google Drive de Daniel (100 GB).
- Firebase: MISMO proyecto que la rutina. Reglas por UID (no poner el correo en el repo publico).
- Sin avisos: Daniel entra a la pagina.
