
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

function Emitir([string]$Tipo, [object[]]$Campos) {
    $limpos = @($Campos | ForEach-Object { ("$_" -replace '[\r\n|]', ' ').Trim() })
    [Console]::Out.WriteLine("@@AUTOTEC|$Tipo|" + ($limpos -join '|'))
    [Console]::Out.Flush()
}

try {
    # Optional updates: apply only on a supported, locally managed Windows edition.
    try {
        $key = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate'
        $os = Get-CimInstance Win32_OperatingSystem
        $computer = Get-CimInstance Win32_ComputerSystem
        $join = (& dsregcmd.exe /status | Out-String)
        $local = (-not $computer.PartOfDomain) -and ($join -match 'AzureAdJoined\s*:\s*NO') -and ($join -match 'DomainJoined\s*:\s*NO') -and ($join -notmatch '(EnterpriseJoined|WorkplaceJoined)\s*:\s*YES')
        $enrollments = @(Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Enrollments' -ErrorAction SilentlyContinue | Where-Object { (Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction SilentlyContinue).ProviderID })
        $existing = Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue
        $supported = ([int]$os.BuildNumber -ge 19045) -and ($os.Caption -match 'Pro|Enterprise|Education|IoT')
        if ($local -and $enrollments.Count -eq 0 -and $supported -and $null -eq $existing.SetAllowOptionalContent -and $null -eq $existing.AllowOptionalContent -and $null -eq $existing.WUServer) {
            New-Item -Path $key -Force | Out-Null
            New-ItemProperty -LiteralPath $key -Name SetAllowOptionalContent -PropertyType DWord -Value 2 -Force | Out-Null
            Emitir 'POLITICA' @('Atualizacoes opcionais habilitadas localmente')
        } else {
            Emitir 'POLITICA' @('Politica existente preservada; buscando opcionais oferecidos')
        }
    } catch {
        Emitir 'POLITICA' @('Politica nao alterada; buscando opcionais oferecidos')
    }
    $sessao = New-Object -ComObject Microsoft.Update.Session
    try { $sessao.ClientApplicationID = 'AutoTEC Plus' } catch {}
    $buscador = $sessao.CreateUpdateSearcher()

    Emitir 'FASE' @('buscando')
    $busca = $buscador.Search("(IsInstalled=0 and IsHidden=0 and Type='Software') or (IsInstalled=0 and IsHidden=0 and Type='Driver') or (IsInstalled=0 and IsHidden=0 and BrowseOnly=1)")

    $lista = @()
    foreach ($u in $busca.Updates) {
        if ($u.InstallationBehavior.CanRequestUserInput) {
            Emitir 'IGNORADA' @($u.Title)
            continue
        }
        $lista += $u
    }
    $total = $lista.Count
    Emitir 'TOTAL' @($total)
    if ($total -eq 0) { Emitir 'FIM' @(0, 0, 0); exit 0 }

    $i = 0; $falhas = 0; $reiniciar = $false
    # Baixar antes de aguardar a fila de instalação de aplicativos.
    $downloads = New-Object -ComObject Microsoft.Update.UpdateColl
    foreach ($u in $lista) {
        if (-not $u.EulaAccepted) { try { $u.AcceptEula() } catch {} }
        if (-not $u.IsDownloaded) { [void]$downloads.Add($u) }
    }
    if ($downloads.Count -gt 0) {
        Emitir 'FASE' @('baixando')
        $baixador = $sessao.CreateUpdateDownloader()
        $baixador.Updates = $downloads
        try { [void]$baixador.Download() } catch { Emitir 'IGNORADA' @('Download em lote: tentando individualmente') }
    }
    if ($env:AUTOTEC_UPDATE_GATE) {
        Emitir 'FASE' @('aguardando')
        while (-not (Test-Path -LiteralPath $env:AUTOTEC_UPDATE_GATE)) { Start-Sleep -Seconds 1 }
    }
    foreach ($u in $lista) {
        $i++
        $titulo = $u.Title
        $mb = [math]::Round(([double]$u.MaxDownloadSize / 1MB), 1)
        try {
            if (-not $u.EulaAccepted) { try { $u.AcceptEula() } catch {} }
            $colecao = New-Object -ComObject Microsoft.Update.UpdateColl
            [void]$colecao.Add($u)

            if (-not $u.IsDownloaded) {
                Emitir 'ITEM' @($i, $total, 'baixando', $titulo, $mb)
                $baixador = $sessao.CreateUpdateDownloader()
                $baixador.Updates = $colecao
                $r = $baixador.Download()
                Emitir 'RESULTADO' @($i, 'download', [int]$r.ResultCode, ('0x{0:X8}' -f $r.HResult))
                if ($r.ResultCode -ne 2 -and $r.ResultCode -ne 3) { $falhas++; continue }
            }

            Emitir 'ITEM' @($i, $total, 'instalando', $titulo, $mb)
            $instalador = $sessao.CreateUpdateInstaller()
            try { $instalador.ForceQuiet = $true } catch {}
            $instalador.Updates = $colecao
            $r = $instalador.Install()
            Emitir 'RESULTADO' @($i, 'instalacao', [int]$r.ResultCode, ('0x{0:X8}' -f $r.HResult))
            if ($r.RebootRequired) { $reiniciar = $true; Emitir 'REINICIAR' @($i) }
            if ($r.ResultCode -ne 2 -and $r.ResultCode -ne 3) { $falhas++ }
        } catch {
            $falhas++
            Emitir 'RESULTADO' @($i, 'instalacao', 4, ('0x{0:X8}' -f $_.Exception.HResult))
        }
    }
    Emitir 'FIM' @($total, $falhas, [int]$reiniciar)
    if ($falhas -gt 0) { exit 1 }; exit 0
} catch {
    Emitir 'ERRO' @($_.Exception.Message, ('0x{0:X8}' -f $_.Exception.HResult))
    exit 1
}
