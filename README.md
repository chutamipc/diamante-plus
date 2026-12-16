# Diamante+

Analizador personal de partidas competitivas de Valorant que corre en una Raspberry Pi 5.

La PC manda la grabacion de la partida a la Pi; la Pi reconoce que partida es, corta un clip por cada muerte,
le pide a Gemini (nivel gratis) que explique el error con los datos exactos de la partida, calcula metricas
y percentiles, y publica todo en una pagina privada (login con Google).

Version: **1.0.0**

## Partes

| Carpeta | Que hay |
|---|---|
| `diamante/` | Codigo Python de la Pi (ver `DISENO.md` para el flujo y los contratos) |
| `docs/` | Pagina web (GitHub Pages). No contiene datos: los lee de Firestore despues del login |
| `pc/` | Programas para Windows: `Enviar-Diamante.ps1`, `Exportar-Historial.ps1` y `LEEME_PC.md` |
| `sistema/` | Servicios systemd: vigilar la carpeta de entrada y revisar la cola cada 3 horas |
| `pruebas/` | Pruebas sueltas de las APIs |

## Fuentes de datos
- [HenrikDev API](https://docs.henrikdev.xyz/) (no oficial): partidas, kills con tiempo exacto, rango.
- API local del cliente de Riot (opcional, desde la PC): historial que HenrikDev no guarda.
- Gemini (Google AI Studio, nivel gratis): analisis de clips y resumen diario.
- [valorant-api.com](https://valorant-api.com/): mapas, agentes y rangos para la pagina.

## Comandos en la Pi

```bash
cd ~/Desktop/Diamante_Plus
.venv/bin/python -m diamante.procesar estado      # como esta todo
.venv/bin/python -m diamante.procesar importar    # traer partidas nuevas y publicar
.venv/bin/python -m diamante.procesar entrada     # procesar videos que llegaron
.venv/bin/python -m diamante.procesar cola        # analizar clips pendientes
.venv/bin/python -m diamante.procesar realinear <id_video> <segundos>   # si el OCR se equivoco
```

Las claves viven en `~/.config/diamante_plus/` y nunca en el repositorio. Los datos personales
(`datos/`, `notas/`, `docs/_local/`) estan en `.gitignore`.
