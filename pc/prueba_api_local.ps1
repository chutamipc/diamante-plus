# Diamante+ - prueba de la API local del cliente de Riot (Windows 10, PowerShell 5.1)
# Requisito: Valorant ABIERTO (en el menu principal basta).
# Uso: clic derecho -> "Ejecutar con PowerShell"
# No muestra ni guarda tokens. Guarda la ultima partida en el Escritorio para analizarla.

$ErrorActionPreference = "Stop"

# Aceptar el certificado propio del cliente de Riot SOLO en 127.0.0.1; el resto de conexiones se validan normal
Add-Type @"
using System.Net;
using System.Net.Security;
using System.Security.Cryptography.X509Certificates;
public static class ValidacionLocal {
    public static bool Validar(object remitente, X509Certificate cert, X509Chain cadena, SslPolicyErrors errores) {
        if (errores == SslPolicyErrors.None) return true;
        HttpWebRequest peticion = remitente as HttpWebRequest;
        if (peticion != null && (peticion.RequestUri.Host == "127.0.0.1" || peticion.RequestUri.Host == "localhost")) return true;
        return false;
    }
    public static void Activar() { ServicePointManager.ServerCertificateValidationCallback = Validar; }
}
"@
[ValidacionLocal]::Activar()
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12

try {
    # 1. Leer el lockfile (puerto y clave local del cliente)
    $ruta_lockfile = Join-Path $env:LOCALAPPDATA "Riot Games\Riot Client\Config\lockfile"
    if (-not (Test-Path $ruta_lockfile)) { throw "No encontre el lockfile. Abre Valorant primero." }
    $partes = (Get-Content $ruta_lockfile -Raw).Split(":")
    $puerto = $partes[2]
    $clave_local = $partes[3]
    $auth_local = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("riot:$clave_local"))
    Write-Host "[1] Cliente de Riot encontrado (puerto $puerto)" -ForegroundColor Green

    # 2. Pedir los tokens al cliente local
    $tokens = Invoke-RestMethod -Uri "https://127.0.0.1:$puerto/entitlements/v1/token" -Headers @{ Authorization = "Basic $auth_local" }
    $puuid = $tokens.subject
    Write-Host "[2] Tokens obtenidos (no se muestran)" -ForegroundColor Green

    # 3. Version del cliente (la piden los servidores de Riot)
    $version = (Invoke-RestMethod -Uri "https://valorant-api.com/v1/version").data.riotClientVersion
    $plataforma = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('{"platformType":"PC","platformOS":"Windows","platformOSVersion":"10.0.19042.1.256.64bit","platformChipset":"Unknown"}'))
    $cabeceras = @{
        "Authorization"          = "Bearer $($tokens.accessToken)"
        "X-Riot-Entitlements-JWT" = $tokens.token
        "X-Riot-ClientVersion"    = $version
        "X-Riot-ClientPlatform"   = $plataforma
    }
    Write-Host "[3] Version del cliente: $version" -ForegroundColor Green

    # 4. Historial competitivo (LATAM usa el servidor "na"; No verificado)
    $shard = "na"
    $historial = Invoke-RestMethod -Uri "https://pd.$shard.a.pvp.net/match-history/v1/history/$($puuid)?startIndex=0&endIndex=5&queue=competitive" -Headers $cabeceras
    $cantidad = @($historial.History).Count
    Write-Host "[4] Partidas competitivas encontradas: $cantidad" -ForegroundColor Green
    if ($cantidad -eq 0) { throw "No hay partidas competitivas recientes." }

    # 5. Detalle de la ultima partida
    $id_partida = $historial.History[0].MatchID
    $detalle = Invoke-RestMethod -Uri "https://pd.$shard.a.pvp.net/match-details/v1/matches/$id_partida" -Headers $cabeceras
    $rondas = @($detalle.roundResults).Count
    $kills = @($detalle.kills).Count
    $con_tiempo = @($detalle.kills | Where-Object { $_.gameTime -ne $null }).Count
    Write-Host "[5] Ultima partida: mapa $($detalle.matchInfo.mapId.Split('/')[-1]), $rondas rondas, $kills kills ($con_tiempo con tiempo exacto)" -ForegroundColor Green

    # 6. Guardar el JSON en el Escritorio para pasarlo a la Pi
    $salida = Join-Path ([Environment]::GetFolderPath("Desktop")) "diamante_api_local_$id_partida.json"
    $detalle | ConvertTo-Json -Depth 30 | Out-File -Encoding utf8 $salida
    Write-Host "[6] Guardado en: $salida" -ForegroundColor Cyan
    Write-Host "RESULTADO: la API local FUNCIONA" -ForegroundColor Green
}
catch {
    Write-Host "RESULTADO: FALLO -> $($_.Exception.Message)" -ForegroundColor Red
}
Read-Host "Presiona Enter para cerrar"
