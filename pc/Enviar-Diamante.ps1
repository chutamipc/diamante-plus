# Diamante+ Enviar - manda las grabaciones de Valorant de esta PC a la Raspberry Pi
# Windows 10 / PowerShell 5.1. Requiere la llave SSH creada segun LEEME_PC.md (no usa contrasenas).
# Uso: clic derecho -> "Ejecutar con PowerShell", o el acceso directo del escritorio.

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# ---------- Configuracion ----------
$ip_pi = "192.168.1.100"
$usuario_pi = "admin"
$llave_ssh = Join-Path $env:USERPROFILE ".ssh\diamante_pi"
$carpeta_remota = "/home/admin/diamante/entrada"
$carpeta_videos = Join-Path $env:USERPROFILE "Videos"
$dias_a_mostrar = 3
$archivo_enviados = Join-Path $PSScriptRoot "enviados.txt"
$archivo_config = Join-Path $PSScriptRoot "carpeta_videos.txt"
$opciones_ssh = @("-i", $llave_ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=accept-new")

if (Test-Path $archivo_config) {
    $guardada = (Get-Content $archivo_config -Raw).Trim()
    if ($guardada -and (Test-Path $guardada)) { $carpeta_videos = $guardada }
}

function Nombre-Remoto([string]$nombre) {
    # Sin espacios ni caracteres raros: evita problemas de comillas en scp y ssh
    return ($nombre -replace '[^A-Za-z0-9._-]', '_')
}

function Leer-Enviados {
    if (Test-Path $archivo_enviados) { return @(Get-Content $archivo_enviados) }
    return @()
}

function Buscar-Videos {
    $limite = (Get-Date).AddDays(-$dias_a_mostrar)
    if (-not (Test-Path $carpeta_videos)) { return @() }
    return @(Get-ChildItem -Path $carpeta_videos -Recurse -File -Include *.mp4, *.mkv, *.mov -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -ge $limite } | Sort-Object LastWriteTime -Descending)
}

# ---------- Ventana ----------
$ventana = New-Object System.Windows.Forms.Form
$ventana.Text = "Diamante+ Enviar"
$ventana.Size = New-Object System.Drawing.Size(860, 520)
$ventana.StartPosition = "CenterScreen"
$ventana.BackColor = [System.Drawing.Color]::FromArgb(15, 20, 25)
$ventana.ForeColor = [System.Drawing.Color]::FromArgb(236, 232, 225)
$ventana.Font = New-Object System.Drawing.Font("Segoe UI", 10)

$etiqueta_carpeta = New-Object System.Windows.Forms.Label
$etiqueta_carpeta.Location = New-Object System.Drawing.Point(12, 12)
$etiqueta_carpeta.Size = New-Object System.Drawing.Size(820, 22)
$ventana.Controls.Add($etiqueta_carpeta)

$lista = New-Object System.Windows.Forms.ListView
$lista.Location = New-Object System.Drawing.Point(12, 40)
$lista.Size = New-Object System.Drawing.Size(820, 330)
$lista.View = "Details"
$lista.CheckBoxes = $true
$lista.FullRowSelect = $true
[void]$lista.Columns.Add("Video", 420)
[void]$lista.Columns.Add("Fecha", 150)
[void]$lista.Columns.Add("Tamano", 90)
[void]$lista.Columns.Add("Estado", 140)
$ventana.Controls.Add($lista)

$barra = New-Object System.Windows.Forms.ProgressBar
$barra.Location = New-Object System.Drawing.Point(12, 380)
$barra.Size = New-Object System.Drawing.Size(820, 14)
$barra.Style = "Continuous"
$ventana.Controls.Add($barra)

$estado = New-Object System.Windows.Forms.Label
$estado.Location = New-Object System.Drawing.Point(12, 400)
$estado.Size = New-Object System.Drawing.Size(820, 24)
$estado.Text = "Marca las partidas y presiona Enviar a la Pi."
$ventana.Controls.Add($estado)

function Nuevo-Boton([string]$texto, [int]$x, [int]$ancho) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $texto
    $b.Location = New-Object System.Drawing.Point($x, 432)
    $b.Size = New-Object System.Drawing.Size($ancho, 36)
    $b.FlatStyle = "Flat"
    $b.BackColor = [System.Drawing.Color]::FromArgb(27, 35, 44)
    $ventana.Controls.Add($b)
    return $b
}
$boton_enviar = Nuevo-Boton "Enviar a la Pi" 642 190
$boton_enviar.BackColor = [System.Drawing.Color]::FromArgb(255, 70, 85)
$boton_actualizar = Nuevo-Boton "Actualizar" 12 120
$boton_carpeta = Nuevo-Boton "Cambiar carpeta" 140 150
$boton_probar = Nuevo-Boton "Probar conexion" 298 150

function Cargar-Lista {
    $lista.Items.Clear()
    $etiqueta_carpeta.Text = "Carpeta: $carpeta_videos  (ultimos $dias_a_mostrar dias)"
    $enviados = Leer-Enviados
    foreach ($v in Buscar-Videos) {
        $item = New-Object System.Windows.Forms.ListViewItem($v.Name)
        [void]$item.SubItems.Add($v.LastWriteTime.ToString("yyyy-MM-dd HH:mm"))
        [void]$item.SubItems.Add(("{0:N1} GB" -f ($v.Length / 1GB)))
        if ($enviados -contains $v.FullName) { [void]$item.SubItems.Add("Enviado") } else { [void]$item.SubItems.Add("Nuevo"); $item.Checked = $true }
        $item.Tag = $v.FullName
        [void]$lista.Items.Add($item)
    }
    if ($lista.Items.Count -eq 0) { $estado.Text = "No hay videos recientes en la carpeta. Revisa la carpeta de NVIDIA." }
}

$boton_actualizar.Add_Click({ Cargar-Lista })

$boton_carpeta.Add_Click({
    $dialogo = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialogo.SelectedPath = $carpeta_videos
    if ($dialogo.ShowDialog() -eq "OK") {
        $script:carpeta_videos = $dialogo.SelectedPath
        Set-Content -Path $archivo_config -Value $script:carpeta_videos
        Cargar-Lista
    }
})

$boton_probar.Add_Click({
    if (-not (Test-Path $llave_ssh)) { [System.Windows.Forms.MessageBox]::Show("No existe la llave $llave_ssh. Sigue LEEME_PC.md."); return }
    $salida = & ssh.exe @opciones_ssh "$usuario_pi@$ip_pi" "echo conexion-ok" 2>&1
    if (($salida -join " ") -match "conexion-ok") { [System.Windows.Forms.MessageBox]::Show("Conexion con la Pi OK.") }
    else { [System.Windows.Forms.MessageBox]::Show("No se pudo conectar con la Pi:`n$($salida -join "`n")") }
})

# ---------- Envio en segundo plano (la ventana no se congela) ----------
$script:trabajo = $null
$script:pendientes = New-Object System.Collections.ArrayList
$script:actual = $null
$script:total = 0

$reloj = New-Object System.Windows.Forms.Timer
$reloj.Interval = 1000

function Iniciar-Siguiente {
    if ($script:pendientes.Count -eq 0) {
        $reloj.Stop()
        $barra.Style = "Continuous"; $barra.Value = 100
        $estado.Text = "Listo. La Pi ya esta procesando; revisa la pagina en unos minutos."
        $boton_enviar.Enabled = $true
        Cargar-Lista
        return
    }
    $script:actual = $script:pendientes[0]
    $script:pendientes.RemoveAt(0)
    $hecho = $script:total - $script:pendientes.Count
    $estado.Text = "Enviando $hecho de $($script:total): $(Split-Path $script:actual -Leaf) ..."
    $nombre = Nombre-Remoto (Split-Path $script:actual -Leaf)
    $script:trabajo = Start-Job -ArgumentList $script:actual, $nombre, $ip_pi, $usuario_pi, $carpeta_remota, $opciones_ssh -ScriptBlock {
        param($ruta, $nombre, $ip, $usuario, $remota, $opciones)
        # -p conserva la fecha del archivo: la Pi la usa para reconocer la partida
        $s1 = & scp.exe -p @opciones "$ruta" "${usuario}@${ip}:$remota/$nombre.part" 2>&1
        if ($LASTEXITCODE -ne 0) { return "ERROR scp: $($s1 -join ' ')" }
        $s2 = & ssh.exe @opciones "${usuario}@${ip}" "mv '$remota/$nombre.part' '$remota/$nombre'" 2>&1
        if ($LASTEXITCODE -ne 0) { return "ERROR ssh: $($s2 -join ' ')" }
        return "OK"
    }
}

$reloj.Add_Tick({
    if ($null -eq $script:trabajo) { return }
    if ($script:trabajo.State -eq "Running") { return }
    $resultado = (Receive-Job $script:trabajo) -join " "
    Remove-Job $script:trabajo
    $script:trabajo = $null
    if ($resultado -eq "OK") {
        Add-Content -Path $archivo_enviados -Value $script:actual
    } else {
        [System.Windows.Forms.MessageBox]::Show("No se pudo enviar $(Split-Path $script:actual -Leaf):`n$resultado")
    }
    Iniciar-Siguiente
})

$boton_enviar.Add_Click({
    if (-not (Test-Path $llave_ssh)) { [System.Windows.Forms.MessageBox]::Show("No existe la llave $llave_ssh. Sigue LEEME_PC.md."); return }
    $script:pendientes.Clear()
    foreach ($item in $lista.CheckedItems) { [void]$script:pendientes.Add($item.Tag) }
    if ($script:pendientes.Count -eq 0) { $estado.Text = "Marca al menos una partida."; return }
    $script:total = $script:pendientes.Count
    $boton_enviar.Enabled = $false
    $barra.Style = "Marquee"
    $reloj.Start()
    Iniciar-Siguiente
})

Cargar-Lista
[void]$ventana.ShowDialog()
