# Diamante+ v1.0 - Diseno y contratos entre modulos

Documento tecnico (publico: NO poner datos personales, estadisticas ni claves).

## Flujo

```
[PC] Enviar-Diamante.ps1 --scp--> ~/diamante/entrada/<video>.mp4.part --rename--> <video>.mp4
[Pi] systemd diamante-entrada.path ve el .mp4 -> diamante-entrada.service -> python -m diamante.procesar entrada
     procesar_video():
       1. mover a ~/diamante/trabajo/ y registrar en tabla videos (estado recibido)
       2. identificar.identificar_video()  -> match_id (importa la partida de HenrikDev si falta)
       3. alinear.alinear()                -> offset_s  (tiempo_video_s = tiempo_partida_ms/1000 + offset_s)
       4. cortar.cortar_clips()            -> filas en clips (muertes + jugadas) y archivos en ~/diamante/clips/<match_id>/
       5. gemini.encolar() + gemini.procesar_cola()
       6. drive.subir_destacados()         (si rclone esta configurado)
       7. resumen_ia.generar_resumen_dia()
       8. exportar.construir_documentos() + firestore.publicar()  (si hay cuenta de servicio)
       9. borrar el video original si todo salio bien
     diamante-cola.timer (cada 3 h): procesar cola pendiente (limite diario/429) y republicar. Sale enseguida si no hay nada.
[Web] docs/ en GitHub Pages: login Google (Firebase Auth) -> lee Firestore coleccion "diamante" (reglas: solo la cuenta de Daniel).
```

## Reglas de codigo
- Python 3.13, entorno `.venv`, sin tildes en el codigo, comentarios en espanol, snake_case, archivos completos.
- Las claves solo se leen de `~/.config/diamante_plus/` (`.env`, `firebase-sa.json`). Nunca imprimirlas ni guardarlas en el repo.
- Pruebas: usar una copia de la BD con `DIAMANTE_BD=/ruta/copia.db` y carpeta de trabajo con `DIAMANTE_BASE=/ruta/tmp`.
- Todo modulo opcional (Drive, Firestore) debe degradar sin error si falta su configuracion (devolver False / 0 y registrar en el log).
- Logs: modulo `logging` con logger `diamante.<modulo>`; `procesar.py` configura el archivo `~/diamante/logs/diamante.log`.

## Modulos existentes (no cambiar su interfaz)
- `config.py`: rutas, parametros, `leer_clave(nombre)`, `crear_carpetas()`.
- `bd.py`: `conectar()` (esquema v2, ver tablas `videos`, `clips`, `analisis_clips`, `cola_gemini`, `resumenes_ia`, `uso_gemini`).
- `metricas.py`: `calcular(partida_v4) -> dict[puuid, stats]`, `lado_por_ronda(partida, equipo)`, `ventana_trade_ms`.
- `importar.py`: `ClienteHenrik().pedir(ruta)`, `dia_local(inicio_utc)`, `muertes_mias(partida, puuid)`, `guardar_partida(con, partida, puuid)`, `importar_rango(cliente, con, puuid)`, `main()`.
- `tendencias.py`: `generar() -> dict` (escribe `datos/resumen.json`).

## Contratos de los modulos nuevos

### identificar.py
- `datos_video(ruta) -> dict`: `{duracion_s, inicio_video_utc (ISO), fin_video_utc, fuente_hora}` con ffprobe
  (tag creation_time si existe; si no, hora de modificacion del archivo = fin de la grabacion) y nombre de archivo
  de NVIDIA si trae fecha (ej. `VALORANT 2026.12.15 - 21.03.12.01.mp4`, hora local Ecuador). No verificado el formato exacto.
- `identificar_video(con, video_id) -> str | None`: busca la partida competitiva cuyo intervalo [inicio, inicio+duracion]
  mas se solapa con el del video (tolerancia `config.tolerancia_identificacion_s`). Primero en la BD; si no, pide las
  ultimas partidas a HenrikDev (`/v4/matches/{region}/{plataforma}/{nombre}/{tag}?mode=competitive&size=5`), importa la
  que coincida con `importar.guardar_partida` y devuelve su match_id. Actualiza `videos` (match_id, estado identificado).

### alinear.py
- `alinear(con, video_id, offset_manual=None) -> dict`: `{offset_s, metodo, confianza, eventos_usados}`.
  Metodo principal `ocr_killfeed`: ffmpeg extrae 2 fps solo de la zona del killfeed (arriba a la derecha, configurable en
  proporciones del cuadro), OpenCV + Tesseract buscan el nombre del jugador; cada aparicion nueva es un evento; se empareja
  con las kills/muertes del jugador en HenrikDev y se toma la mediana de (t_video - t_partida). Respaldo `inicio_partida`:
  offset = (inicio_partida_utc - inicio_video_utc). Guarda en `videos` (offset_s, metodo_alineacion, confianza, estado alineado).

### cortar.py
- `cortar_clips(con, video_id) -> list[int]`: por cada fila de `muertes` de la partida crea un clip tipo `muerte`
  [t - clip_antes_s, t + clip_despues_s]; por cada ronda con 3+ kills del jugador o clutch ganado crea un clip `jugada`
  [primera kill - margen, ultima kill + margen]. ffmpeg `-ss` antes de `-i` y `-c copy` (rapido, sin recodificar).
  Archivo: `~/diamante/clips/<match_id>/<tipo>_r<ronda 2 digitos>_<tiempo_partida_ms>.mp4`. Calcula `prioridad`
  (muerte: primera muerte en ronda perdida > muerte no vengada > resto; jugada: mas kills/clutch) y `descripcion`.
  Estado del video -> cortado.
- `limpiar_clips_viejos(con) -> int`: borra archivos de clips con mas de `dias_guardar_clips` (deja la fila y el drive_id).

### gemini.py
- `encolar(con, clip_ids) -> int` (solo clips tipo muerte).
- `analizar_clip(con, clip_id) -> dict`: sube el clip (File API), pide salida JSON con esquema Pydantic
  (`clip_valido, que_paso, error_principal [enum], evitable [si/no/dudoso], explicacion, consejo, momento_clave MM:SS,
  confianza 0-1, aspectos {posicionamiento, uso_utilidad, mira, movimiento, apoyo_equipo}`), fps `config.gemini_fps_clip`,
  resolucion baja, contexto de HenrikDev en el prompt (mapa, agente, lado, ronda, marcador, segundo de la ronda, arma
  propia y del rival, agente rival, vivos por equipo, distancia al companero mas cercano, si fue primera muerte, si lo vengaron).
  Borra el archivo de Google al terminar. Guarda en `analisis_clips` y suma en `uso_gemini`.
- `procesar_cola(con, maximo=None) -> dict`: respeta `gemini_max_clips_dia`; 429 -> reprograma `gemini_horas_reintento_429`;
  503 -> prueba modelos de respaldo; errores repetidos (5) -> descartado.

### resumen_ia.py
- `generar_resumen_dia(con, dia=None) -> str | None`: texto corto tipo coach (espanol, de tu, sin relleno) del ultimo
  dia jugado con metricas + analisis de clips del dia. Gemini texto. Guarda en `resumenes_ia`.

### percentiles.py
- `calcular_percentiles(con) -> dict`: poblaciones (a) todos, (b) ultimos 365 dias, (c) Diamond/Ascendant,
  (d) duelistas Diamond/Ascendant; metricas ACS, ADR, KPR, DPR, APR, HS%, KAST%, FKPR, FDPR; periodos del jugador 365 d y 30 d;
  referencias Ascendant/Immortal. Escribe `datos/percentiles.json`.

### exportar.py
- `construir_documentos(con) -> dict[str, dict]` con claves: `resumen` (tendencias), `partidas` (lista corta por partida),
  `clips` (clips + analisis + drive_id), `coach` (ultimo `datos/informe_coach_*.json`), `percentiles`, `tracker`
  (ultimo `datos/tracker_*.json`), `resumen_ia`, `meta` (version, actualizado). Escribe `datos/export/<clave>.json`.

### firestore.py
- `publicar(documentos) -> bool`: REST de Firestore con la cuenta de servicio (google-auth). Cada documento en
  `diamante/<clave>` con campos `{json: stringValue, actualizado: timestampValue}`. Si un JSON pasa de 900 KB se parte en
  `diamante/<clave>__1`, `__2`... y `diamante/<clave>` guarda `{partes: N}`. Sin cuenta de servicio -> False.

### drive.py
- `subir_destacados(con, match_id) -> int`: si existe el remoto rclone `config.drive_remoto`, sube los
  `destacados_por_partida` clips de muerte con mayor prioridad (o con evitable=si) a `Diamante+/Errores para revisar/` y las
  jugadas a `Diamante+/Mejores jugadas/`; guarda `drive_id` (rclone lsjson, NO crear enlaces publicos).

### procesar.py (CLI)
`python -m diamante.procesar entrada | video <ruta> | cola | publicar | importar | limpiar | estado`

### Pagina (docs/)
- Firebase JS SDK 10.14.1 desde gstatic (proyecto propio diamante-plus). Lee `diamante/<clave>` y hace `JSON.parse(json)`.
- Vista previa local: en `localhost` con `?local=1` lee `./_local/<clave>.json` (carpeta ignorada por git).

## Forma de los documentos exportados (exportar.py -> Firestore -> pagina)
Todos se guardan como JSON. Fechas ISO. `ronda` en la pagina se muestra 1-based.
- `meta`: `{version, actualizado, jugador, rango_actual, rr_actual, meta_rango, partidas_total}`
- `resumen`: salida de `tendencias.generar()` (periodos, agentes, mapas, serie_diaria, rango, causas_de_muerte, mapa_de_calor, alertas).
- `partidas`: `{partidas: [{match_id, dia_local, inicio_utc, mapa, agente, gano, marcador, kills, muertes, asistencias, acs, adr, hs_pct, kast_pct, primeras_kills, primeras_muertes, tiene_video}]}` (mas reciente primero).
- `clips`: `{clips: [{id, match_id, dia_local, mapa, agente, tipo, ronda, descripcion, prioridad, drive_url|null, analisis|null}], errores_frecuentes: [{error_principal, n}]}`; `analisis` = `{clip_valido, que_paso, error_principal, evitable, explicacion, consejo, momento_clave, confianza, aspectos}`. `drive_url` = `https://drive.google.com/file/d/<drive_id>/view` (solo abre para el dueno).
- `coach`: `{fecha, fortalezas, debilidades, patrones_ocultos, plan_4_semanas, verificaciones, limitaciones}` (ultimo informe del coach).
- `percentiles`: `{generado_en, tablas: [{poblacion, periodo_jugador, n_poblacion, metricas: [{metrica, valor_jugador, mediana_poblacion, percentil}]}], referencias_meta, notas}`.
- `tracker`: ultimo `datos/tracker_*.json` tal cual (capturas manuales de tracker.gg).
- `nota`: `{haz: [{titulo, detalle}], no_hagas: [{titulo, detalle}], metas: [{valor, texto}]}` (la nota "Antes de jugar", desde `datos/nota.json`).
- `resumen_ia`: `{dia, texto, modelo}` o `{}`.
