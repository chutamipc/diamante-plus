# Diamante+ - exporta el historial competitivo desde la API local del cliente de Riot y lo manda a la Pi
# Requisitos: Valorant ABIERTO (menu principal) y la llave SSH de LEEME_PC.md.
# La API local no es oficial: solo lee datos de tu propia cuenta. No verificado cuantas partidas devuelve Riot.
# Uso: clic derecho -> "Ejecutar con PowerShell"

$ErrorActionPreference = "Stop"

# ---------- Configuracion ----------
$ip_pi = "192.168.1.100"
$usuario_pi = "admin"
$llave_ssh = Join-Path $env:USERPROFILE ".ssh\diamante_pi"
$remota_subida = "/home/admin/diamante/entrada/historial_subida"
$remota_historial = "/home/admin/diamante/entrada/historial"
$carpeta_local = Join-Path $env:USERPROFILE "Documents\Diamante_Historial"
$shard = "na"        # LATAM usa el servidor "na" (No verificado)
$tamano_pagina = 20
$maximo_partidas = 1000
$opciones_ssh = @("-i", $llave_ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=accept-new")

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

function Pedir([string]$url, $cabeceras) {
    # GET con reintento si Riot pide esperar (429)
    for ($intento = 1; $intento -le 5; $intento++) {
        try { return Invoke-RestMethod -Uri $url -Headers $cabeceras }
        catch {
            $codigo = $null
            if ($_.Exception.Response) { $codigo = [int]$_.Exception.Response.StatusCode }
            if ($codigo -eq 429) { Write-Host "  Riot pide esperar, 30 s..." -ForegroundColor Yellow; Start-Sleep -Seconds 30; continue }
            throw
        }
    }
    throw "Riot no respondio tras varios intentos: $url"
}

try {
    New-Item -ItemType Directory -Force -Path $carpeta_local | Out-Null

    # 1. Tokens del cliente local
    $ruta_lockfile = Join-Path $env:LOCALAPPDATA "Riot Games\Riot Client\Config\lockfile"
    if (-not (Test-Path $ruta_lockfile)) { throw "No encontre el lockfile. Abre Valorant primero." }
    $partes = (Get-Content $ruta_lockfile -Raw).Split(":")
    $auth_local = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("riot:$($partes[3])"))
    $tokens = Invoke-RestMethod -Uri "https://127.0.0.1:$($partes[2])/entitlements/v1/token" -Headers @{ Authorization = "Basic $auth_local" }
    $puuid = $tokens.subject
    $version = (Invoke-RestMethod -Uri "https://valorant-api.com/v1/version").data.riotClientVersion
    $plataforma = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('{"platformType":"PC","platformOS":"Windows","platformOSVersion":"10.0.19042.1.256.64bit","platformChipset":"Unknown"}'))
    $cabeceras = @{
        "Authorization"           = "Bearer $($tokens.accessToken)"
        "X-Riot-Entitlements-JWT" = $tokens.token
        "X-Riot-ClientVersion"    = $version
        "X-Riot-ClientPlatform"   = $plataforma
    }
    Write-Host "[1] Cliente de Riot conectado (tokens no se muestran)" -ForegroundColor Green

    # 2. Historial competitivo paginado
    $ids = New-Object System.Collections.ArrayList
    $inicio = 0
    while ($ids.Count -lt $maximo_partidas) {
        $url = "https://pd.$shard.a.pvp.net/match-history/v1/history/$($puuid)?startIndex=$inicio&endIndex=$($inicio + $tamano_pagina)&queue=competitive"
        $pagina = Pedir $url $cabeceras
        $lote = @($pagina.History)
        if ($lote.Count -eq 0) { break }
        foreach ($p in $lote) { [void]$ids.Add($p.MatchID) }
        Write-Host "    ... $($ids.Count) partidas (Riot dice total: $($pagina.Total))"
        if ($pagina.Total -and $ids.Count -ge [int]$pagina.Total) { break }
        $inicio += $tamano_pagina
        Start-Sleep -Seconds 1
    }
    Write-Host "[2] Partidas competitivas en el historial: $($ids.Count)" -ForegroundColor Green

    # 3. Detalle de cada partida (solo las que no se bajaron antes)
    $nuevas = New-Object System.Collections.ArrayList
    $n = 0
    foreach ($id in $ids) {
        $n++
        $archivo = Join-Path $carpeta_local "$id.json"
        if (Test-Path $archivo) { continue }
        $detalle = Pedir "https://pd.$shard.a.pvp.net/match-details/v1/matches/$id" $cabeceras
        $detalle | ConvertTo-Json -Depth 40 -Compress | Out-File -Encoding utf8 $archivo
        [void]$nuevas.Add($archivo)
        Write-Host "    [$n/$($ids.Count)] $id"
        Start-Sleep -Seconds 1
    }
    Write-Host "[3] Partidas nuevas descargadas: $($nuevas.Count) (en $carpeta_local)" -ForegroundColor Green

    # 4. Enviar a la Pi: primero a una carpeta de subida y luego se mueven juntas (la Pi no lee archivos a medias)
    if ($nuevas.Count -gt 0) {
        if (-not (Test-Path $llave_ssh)) { throw "No existe la llave $llave_ssh. Sigue LEEME_PC.md." }
        & ssh.exe @opciones_ssh "$usuario_pi@$ip_pi" "mkdir -p '$remota_subida' '$remota_historial'"
        foreach ($archivo in $nuevas) {
            & scp.exe @opciones_ssh "$archivo" "${usuario_pi}@${ip_pi}:$remota_subida/"
            if ($LASTEXITCODE -ne 0) { throw "scp fallo con $archivo" }
        }
        & ssh.exe @opciones_ssh "$usuario_pi@$ip_pi" "mv $remota_subida/*.json '$remota_historial/'"
        Write-Host "[4] Enviadas a la Pi. Se importan solas en unos segundos." -ForegroundColor Cyan
    }
    Write-Host "RESULTADO: listo" -ForegroundColor Green
}
catch {
    Write-Host "RESULTADO: FALLO -> $($_.Exception.Message)" -ForegroundColor Red
}
Read-Host "Presiona Enter para cerrar"
