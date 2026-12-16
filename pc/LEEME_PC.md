# Diamante+ en la PC (Windows 10)

Tres cosas se hacen **una sola vez**: configurar la grabacion de NVIDIA, crear la llave SSH y permitir los scripts.
Despues, el uso diario es: jugar -> abrir **Diamante+ Enviar** -> **Enviar a la Pi**.

## 1. Grabacion con NVIDIA App (una vez)

1. Abre la superposicion con **Alt+Z** -> **Ajustes** (engranaje) -> **Captura de video** (o "Grabacion").
2. Ajustes recomendados:
   - Resolucion: **1080p**
   - Velocidad de fotogramas: **60 FPS**
   - Codec: **H.264** (no HEVC ni AV1: la Pi corta los clips sin recodificar y H.264 es el mas compatible)
   - Velocidad de bits: **15 a 20 Mbps**
3. En **Archivos / Ubicacion de videos** deja la carpeta por defecto (`Videos`) o una fija. El programa busca dentro.
4. Para grabar la partida completa: **Alt+F9** al empezar (en la seleccion de agentes) y **Alt+F9** al terminar.
   Graba desde ANTES de la ronda 1: asi la Pi encuentra todas tus muertes.
5. La hora de la PC debe estar bien (Configuracion -> Hora e idioma -> "Establecer hora automaticamente").
   La Pi usa la hora del video para saber que partida es.

## 2. Llave SSH para enviar sin contrasena (una vez)

Abre **PowerShell** (no hace falta como administrador) y ejecuta:

```powershell
ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\diamante_pi
```

Cuando pida una frase de paso, presiona **Enter** dos veces (sin frase, para que el envio sea automatico).
Luego copia la llave publica a la Pi (te pedira la contrasena de la Pi **solo esta vez**):

```powershell
type $env:USERPROFILE\.ssh\diamante_pi.pub | ssh admin@192.168.1.100 "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

Prueba que entra sin contrasena:

```powershell
ssh -i $env:USERPROFILE\.ssh\diamante_pi admin@192.168.1.100 "echo conexion-ok"
```

Si responde `conexion-ok`, listo.

## 3. Permitir los scripts (una vez)

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Responde **S** (Si). Si Windows marca los archivos descargados como bloqueados: clic derecho -> Propiedades ->
**Desbloquear**.

## 4. Copiar los programas

Descarga la carpeta `pc` del repositorio (o los archivos sueltos) a, por ejemplo, `Documentos\Diamante+`:
- `Enviar-Diamante.ps1` -> manda las grabaciones a la Pi.
- `Exportar-Historial.ps1` -> manda tu historial competitivo (con Valorant abierto).
- `prueba_api_local.ps1` -> prueba rapida de la API local.

**Acceso directo en el escritorio:** clic derecho en el escritorio -> Nuevo -> Acceso directo, y como ubicacion:

```
powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "%USERPROFILE%\Documents\Diamante+\Enviar-Diamante.ps1"
```

Nombre: **Diamante+ Enviar**.

## 5. Uso diario

1. Juega con la grabacion activa (Alt+F9).
2. Al terminar, abre **Diamante+ Enviar**: aparecen los videos de los ultimos 3 dias; los nuevos ya vienen marcados.
3. Presiona **Enviar a la Pi**. Por cable de red tarda 1-2 min por partida; por WiFi, mas.
4. La Pi procesa sola (identifica la partida, corta tus muertes, las analiza con Gemini) y actualiza la pagina.
   Gemini gratis tiene limite diario: si se llena, termina en las siguientes horas.

Boton **Probar conexion**: revisa que la llave SSH funcione. **Cambiar carpeta**: si NVIDIA guarda en otra carpeta.

## 6. Historial completo (opcional, una vez y cada tanto)

Con **Valorant abierto** en el menu, ejecuta `Exportar-Historial.ps1`. Baja tus partidas competitivas de la API local
del cliente (No verificado cuantas devuelve Riot) y las manda a la Pi, que las importa sola.
Es una API no oficial: solo lee datos de tu cuenta y no toca el juego.

## Problemas comunes

| Mensaje | Que hacer |
|---|---|
| "No existe la llave" | Paso 2 |
| "Permission denied (publickey)" | Repite la copia de la llave publica del paso 2 |
| "No hay videos recientes" | Boton Cambiar carpeta y elige donde guarda NVIDIA |
| En la pagina dice "No se encontro la partida" | Revisa la hora de la PC (paso 1.5) y que el video sea de una competitiva |
