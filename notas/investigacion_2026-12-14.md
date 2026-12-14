# Investigacion Diamante+ (2026-12-14)

## Plan priorizado
1. Arreglar alimentacion de la Pi (fuente 27W) y almacenamiento antes de procesar video. [V]
2. HenrikDev v4 fuente principal: matches -> match -> mmr-history; guardar JSON en SQLite (no repetir pedidos). El v4 ya trae first_blood, trades, kill_impact, rating, grade. [V]
3. Piloto con 1 partida real: scp, sincronizar (OCR del killfeed, mediana del desfase), cortar -c copy con 2 s de margen, medir tokens. [NV]
4. Gemini: modo static, fps 5-10 en clips, media_resolution low (high solo para zonas recortadas), salida JSON con schema Pydantic, pasar datos de HenrikDev en el prompt. [V]
5. Nivel gratis: Google usa los datos para mejorar productos. Medir limites reales; cola con reintentos ante 429. [V]
6. Metricas propias (ADR, KAST, FB/FD, trades, clutch, por lado); linea base = otros 9 jugadores del lobby. HS% Diamante ~25.4% (fuente tracker.gg/insights, NV). [NV]
7. Heatmaps con valorant-api.com/v1/maps (xMultiplier...), probar cruce de ejes. [NV]
8. Programa Enviar: PowerShell + WinForms + scp/ssh con llave SSH; subir como .part y renombrar. [V]
9. GitHub Pages desde main/docs con .nojekyll. [V]
10. API local del cliente Riot solo como respaldo, no usar hasta conocer riesgo con Vanguard. [NV]

## Referencias
- Gemini video: https://ai.google.dev/gemini-api/docs/video-understanding (fps (0,24], start_offset/end_offset)
- Media resolution: https://ai.google.dev/gemini-api/docs/media-resolution (video low/medium 70 tok/frame, high 280)
- Repo referencia OCR killfeed: https://github.com/WRDeadman10/valorant-video-kill-tracker
- NVIDIA App graba por defecto en %USERPROFILE%\Videos\<juego>. Grabar H.264 (no HEVC/AV1) para cortes faciles.

## Analisis de rol duelista (2026-12-14, 160 partidas; 30 dias = 17)
- Muertes con companero a <=15 m: 49% (30 d); de esas sin venganza: 75% (30 d) vs 67% historico -> el equipo no refragea (respalda a Daniel).
- Muertes solo (>15 m del companero mas cerca): 51% -> la otra mitad es entrar sin apoyo cerca.
- Rondas con su primera kill ganadas: 52% (30 d) vs 70% historico -> el equipo no convierte sus entradas.
- Rondas con su primera muerte ganadas: 24% (30 d). Duelos de entrada ganados 53%. Sobrevive 22% de rondas.
- Iso > Reyna: entrada 53% vs 49%, WR 58% vs 42%, mas habilidades por ronda (2.2 vs 1.8).
- Supuestos NO verificados: coordenadas en cm (100 = 1 m); umbral de 15 m es arbitrario; "cerca" no implica linea de vision.
