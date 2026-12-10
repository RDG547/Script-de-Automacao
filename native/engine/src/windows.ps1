$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$pf86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')

# Mensagens para o motor (que mostra igual ao Python: hora + texto colorido).
function Log([string]$nivel, [string]$texto) { [Console]::Out.WriteLine("@@LOG|$nivel|$texto"); [Console]::Out.Flush() }
function Msg([string]$cor, [string]$texto) { [Console]::Out.WriteLine("@@MSG|$cor|$texto"); [Console]::Out.Flush() }
function Detalhe([string]$texto) { [Console]::Out.WriteLine("@@DETALHE|$texto"); [Console]::Out.Flush() }

function Run([string]$exe, [string[]]$argv) {
    & $exe @argv | ForEach-Object { "$_" }
    if ($LASTEXITCODE -notin @(0, 1641, 3010)) { throw "$exe retornou $LASTEXITCODE" }
    if ($LASTEXITCODE -in @(1641, 3010)) { Log 'AVISO' 'Reinicialização necessária para concluir.' }
}

$ids = @{ reader = 'Adobe.Acrobat.Reader.64-bit'; chrome = 'Google.Chrome'; firefox = 'Mozilla.Firefox.pt-BR'; winrar = 'RARLab.WinRAR'; vlc = 'VideoLAN.VLC'; office = 'Microsoft.Office' }
$choco = @{ reader = 'adobereader'; chrome = 'googlechrome'; firefox = 'firefox'; winrar = 'winrar'; vlc = 'vlc' }
$nomes = @{ reader = 'Adobe Acrobat Reader'; chrome = 'Google Chrome'; firefox = 'Mozilla Firefox'; winrar = 'WinRAR'; vlc = 'VLC Media Player'; office = 'Microsoft Office' }

function Localizar-Winget {
    $cmd = Get-Command winget -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $p = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\winget.exe'
    if (Test-Path -LiteralPath $p) { return $p }
    $pasta = Get-ChildItem "$env:ProgramFiles\WindowsApps" -Filter 'Microsoft.DesktopAppInstaller_*_x64__8wekyb3d8bbwe' -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
    if ($pasta) { $p = Join-Path $pasta.FullName 'winget.exe'; if (Test-Path -LiteralPath $p) { return $p } }
    return $null
}

function Install-App([string]$id) {
    $nome = $nomes[$id]
    $tentados = @()
    $winget = Localizar-Winget
    if ($winget) {
        $tentados += 'Winget'
        Log 'INFO' "Instalando $nome via Winget..."
        try {
            Run $winget @('install', '--id', $ids[$id], '-e', '--silent', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity')
            [Console]::Out.WriteLine('@@METODO|Winget'); return
        } catch { Log 'AVISO' "Winget não instalou $nome ($($_.Exception.Message))." }
    }
    $chocoExe = (Get-Command choco -ErrorAction SilentlyContinue).Source
    if (-not $chocoExe -and (Test-Path 'C:\ProgramData\chocolatey\bin\choco.exe')) { $chocoExe = 'C:\ProgramData\chocolatey\bin\choco.exe' }
    if ($choco.ContainsKey($id) -and $chocoExe) {
        $tentados += 'Chocolatey'
        Log 'INFO' "Instalando $nome via Chocolatey..."
        try { Run $chocoExe @('install', $choco[$id], '-y', '--ignore-detected-reboot'); [Console]::Out.WriteLine('@@METODO|Chocolatey'); return }
        catch { Log 'AVISO' "Chocolatey não instalou $nome ($($_.Exception.Message))." }
    }
    $lista = if ($tentados.Count) { $tentados -join ', ' } else { 'nenhum método disponível' }
    throw "Não foi possível instalar $nome (tentado: $lista)."
}

function Windows-Ativo {
    $ok = Get-CimInstance SoftwareLicensingProduct -Filter "ApplicationID='55c92734-d682-4d71-983e-d6ec3f16059f'" |
        Where-Object { $_.PartialProductKey -and $_.LicenseStatus -eq 1 }
    return [bool]$ok
}

function Ativar-Licenca {
    Log 'INFO' 'Solicitando ativação oficial da licença instalada no Windows.'
    & "$env:SystemRoot\System32\cscript.exe" //Nologo "$env:SystemRoot\System32\slmgr.vbs" /ato | ForEach-Object { "$_" }
    return (Windows-Ativo)
}

function Links {
    $shell = New-Object -ComObject WScript.Shell
    $desktops = @([Environment]::GetFolderPath('CommonDesktopDirectory'), [Environment]::GetFolderPath('DesktopDirectory')) | Select-Object -Unique
    $names = @{ 'chrome.exe' = 'Google Chrome'; 'firefox.exe' = 'Mozilla Firefox'; 'AcroRd32.exe' = 'Adobe Acrobat Reader'; 'Acrobat.exe' = 'Adobe Acrobat Reader'; 'msedge.exe' = 'Microsoft Edge'; 'vlc.exe' = 'VLC Media Player'; 'WINWORD.EXE' = 'Word'; 'EXCEL.EXE' = 'Excel'; 'POWERPNT.EXE' = 'PowerPoint' }
    $paths = @('Google\Chrome\Application\chrome.exe', 'Mozilla Firefox\firefox.exe', 'Adobe\Acrobat Reader DC\Reader\AcroRd32.exe', 'Adobe\Acrobat DC\Acrobat\Acrobat.exe', 'Microsoft\Edge\Application\msedge.exe', 'VideoLAN\VLC\vlc.exe', 'Microsoft Office\root\Office16\WINWORD.EXE', 'Microsoft Office\root\Office16\EXCEL.EXE', 'Microsoft Office\root\Office16\POWERPNT.EXE')
    $targets = @{}; $seen = @{}
    foreach ($rel in $paths) { foreach ($root in @($env:ProgramFiles, $pf86, $env:LOCALAPPDATA)) { if ($root) { $target = Join-Path $root $rel; if (Test-Path -LiteralPath $target) { $targets[$target.ToLowerInvariant()] = $target } } } }
    foreach ($desktop in $desktops) {
        if (-not (Test-Path -LiteralPath $desktop)) { continue }
        foreach ($file in Get-ChildItem -LiteralPath $desktop -Filter '*.lnk' -File) {
            try {
                $link = $shell.CreateShortcut($file.FullName)
                if (-not $link.TargetPath -or $link.Arguments) { continue }
                $key = $link.TargetPath.ToLowerInvariant()
                if (-not $targets.ContainsKey($key)) { continue }
                if ($seen.ContainsKey($key)) { Remove-Item -LiteralPath $file.FullName; Log 'INFO' "Atalho duplicado removido: $($file.BaseName)" } else { $seen[$key] = $true }
            } catch { Log 'AVISO' "Atalho não alterado: $($file.Name)" }
        }
    }
    foreach ($key in $targets.Keys) {
        if ($seen.ContainsKey($key)) { continue }
        $target = $targets[$key]; $name = $names[[IO.Path]::GetFileName($target)]
        $dest = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) "$name.lnk"
        if (-not (Test-Path -LiteralPath $dest)) { $link = $shell.CreateShortcut($dest); $link.TargetPath = $target; $link.WorkingDirectory = Split-Path $target; $link.Save(); Log 'INFO' "Atalho criado: $name" }
    }
}

try {
    switch -Regex ($env:AUTOTEC_ACTION) {
        '^preflight$' {
            $os = Get-CimInstance Win32_OperatingSystem
            Log 'INFO' "Sistema: $($os.Caption)"
            Log 'INFO' "Versão: $($os.Version) (build $($os.BuildNumber))"
            Msg 'CIANO' '📟 Sistema Operacional:'
            Msg 'BRANCO' "   • Sistema: $($os.Caption)"
            Msg 'BRANCO' "   • Versão: $($os.Version)"
            $edicao = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue).EditionID
            Log 'INFO' "Edição: $edicao"
            Msg 'BRANCO' "   • Edição: $edicao"
            Msg '' ''
            Log 'INFO' 'Verificando espaço em disco disponível...'
            $disk = Get-PSDrive -Name ($env:SystemDrive.TrimEnd(':'))
            $livre = [string]::Format([Globalization.CultureInfo]::InvariantCulture, '{0:F2}', $disk.Free / 1GB)
            Log 'INFO' "Espaço livre no disco ${env:SystemDrive}: $livre GB"
            if ($disk.Free -lt 5GB) { throw 'Espaço insuficiente: libere pelo menos 5 GB antes de continuar.' }
            Log 'INFO' "Espaço em disco suficiente: $livre GB"
            if ((Get-Service wuauserv).StartType -eq 'Disabled') { Set-Service wuauserv -StartupType Manual }
            Start-Service wuauserv
            Log 'INFO' 'Serviço Windows Update pronto.'
        }
        '^licenca$' {
            if (Windows-Ativo) { Log 'INFO' 'Windows já está ativado.'; exit 0 }
            if (Ativar-Licenca) { Log 'INFO' 'Windows ativado com sucesso.'; exit 0 }
            Log 'AVISO' 'Windows sem licença ativa: utilize uma chave válida.'; exit 1
        }
        '^ativar_windows$' {
            Log 'INFO' 'Verificando ativação do Windows...'
            Msg 'CIANO' 'Verificando status de ativação do Windows...'
            if (Windows-Ativo) { Log 'INFO' 'Windows já está ativado.'; Msg 'VERDE' '✓ Windows já está ativado.'; exit 0 }
            Log 'INFO' 'Windows não está ativado.'
            Msg 'AMARELO' '! Windows não está ativado.'
            Log 'INFO' 'Ativando o Windows...'
            Msg 'CIANO' 'Iniciando processo de ativação...'
            if (Ativar-Licenca) { Log 'INFO' 'Windows ativado com sucesso.'; Msg 'VERDE' '✓ Windows ativado com sucesso!'; exit 0 }
            Log 'ERRO' 'Falha ao ativar o Windows.'
            Msg 'VERMELHO' '✗ Não foi possível ativar o Windows. Verifique o log para mais detalhes.'
            exit 1
        }
        '^ativar_office$' {
            Log 'INFO' 'Verificando instalação do Microsoft Office...'
            Msg 'CIANO' 'Verificando status de ativação do Office...'
            $path = @("$env:ProgramFiles\Microsoft Office\Office16\ospp.vbs", "$pf86\Microsoft Office\Office16\ospp.vbs", "$env:ProgramFiles\Microsoft Office\root\Office16\ospp.vbs", "$pf86\Microsoft Office\root\Office16\ospp.vbs") | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
            if (-not $path) { Log 'ERRO' 'Microsoft Office não encontrado (ou exige conta Microsoft licenciada).'; Msg 'VERMELHO' '✗ Office não encontrado. Instale o Office antes de ativar.'; exit 1 }
            $status = (& "$env:SystemRoot\System32\cscript.exe" //Nologo $path /dstatus | Out-String)
            if ($status -match '---LICENSED---') { Log 'INFO' 'Office já está ativado.'; Msg 'VERDE' '✓ Office já está ativado.'; exit 0 }
            Msg 'CIANO' 'Iniciando processo de ativação do Office...'
            & "$env:SystemRoot\System32\cscript.exe" //Nologo $path /act | ForEach-Object { "$_" }
            $status = (& "$env:SystemRoot\System32\cscript.exe" //Nologo $path /dstatus | Out-String)
            if ($status -match '---LICENSED---') { Log 'INFO' 'Office ativado com sucesso.'; Msg 'VERDE' '✓ Office ativado com sucesso!'; exit 0 }
            Log 'ERRO' 'Falha ao ativar o Office.'
            Msg 'VERMELHO' '✗ Não foi possível ativar o Office. Verifique o log para mais detalhes.'
            exit 1
        }
        '^download-(chrome|firefox)$' {
            $id = $Matches[1]
            $url = if ($id -eq 'chrome') { 'https://dl.google.com/chrome/install/googlechromestandaloneenterprise64.msi' } else { 'https://download.mozilla.org/?product=firefox-latest-ssl&os=win64&lang=pt-BR' }
            $path = Join-Path $env:AUTOTEC_DIR $(if ($id -eq 'chrome') { 'setup.msi' } else { 'setup.exe' })
            Log 'INFO' "Baixando o instalador oficial de $($nomes[$id])..."
            Detalhe "Baixando $($nomes[$id])"
            Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $path
            if ((Get-AuthenticodeSignature -LiteralPath $path).Status -ne 'Valid') { throw 'Assinatura digital do instalador inválida.' }
            Log 'INFO' "Download concluído e assinatura verificada: $($nomes[$id])."
        }
        '^direct-(chrome|firefox)$' {
            $id = $Matches[1]
            $path = Join-Path $env:AUTOTEC_DIR $(if ($id -eq 'chrome') { 'setup.msi' } else { 'setup.exe' })
            if ((Get-AuthenticodeSignature -LiteralPath $path).Status -ne 'Valid') { throw 'Assinatura digital do instalador inválida.' }
            Detalhe "Instalando $($nomes[$id])"
            if ($id -eq 'chrome') {
                for ($i = 0; $i -lt 12; $i++) {
                    $p = Start-Process msiexec.exe -ArgumentList ('/i "{0}" /qn /norestart' -f $path) -PassThru -Wait
                    if ($p.ExitCode -in @(0, 1641, 3010)) { [Console]::Out.WriteLine('@@METODO|download direto'); exit 0 }
                    if ($p.ExitCode -ne 1618) { throw "MSI retornou $($p.ExitCode)" }
                    Detalhe 'Aguardando outro instalador terminar'
                    Start-Sleep -Seconds 5
                }
                throw 'Windows Installer ocupado por outra instalação.'
            } else {
                $p = Start-Process -FilePath $path -ArgumentList '/S' -PassThru -Wait
                if ($p.ExitCode -notin @(0, 1641, 3010)) { throw "Instalador do Firefox retornou $($p.ExitCode)" }
                [Console]::Out.WriteLine('@@METODO|download direto')
            }
        }
        '^install-(reader|chrome|firefox|winrar|vlc|office)$' { Install-App $Matches[1] }
        '^desativar_servicos$' {
            $desc = 'SysMain (Superfetch)'
            Log 'INFO' "Desativando $desc..."
            $ok = $true
            try {
                if (Get-Service SysMain -ErrorAction SilentlyContinue) { Stop-Service SysMain -Force -ErrorAction SilentlyContinue; Set-Service SysMain -StartupType Disabled }
            } catch { $ok = $false }
            if ($ok) { [Console]::Out.WriteLine("@@SERVICO|$desc|ok"); Log 'INFO' "$desc foi desativado com sucesso." }
            else { [Console]::Out.WriteLine("@@SERVICO|$desc|falha"); Log 'ERRO' "Falha ao desativar $desc" }
            Log 'INFO' 'Windows Update permanece habilitado.'
            if (-not $ok) { exit 1 }
        }
        '^aparencia$' {
            Log 'INFO' 'Configurando aparência para melhor desempenho...'
            $p = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects'
            New-Item -Path $p -Force | Out-Null
            New-ItemProperty -Path $p -Name VisualFXSetting -PropertyType DWord -Value 2 -Force | Out-Null
            Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class AutoTECVisual { [DllImport("user32.dll", SetLastError=true)] public static extern bool SystemParametersInfo(uint a,uint b,IntPtr c,uint d); }'
            foreach ($a in @(0x1003, 0x1005, 0x1013, 0x1015, 0x1017, 0x1019, 0x103F)) { [void][AutoTECVisual]::SystemParametersInfo($a, 0, [IntPtr]::Zero, 3) }
            if (-not [AutoTECVisual]::SystemParametersInfo(0x004B, 1, [IntPtr]::Zero, 3)) { throw 'Falha ao habilitar a suavização de fontes.' }
            New-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name ListviewShadow -PropertyType DWord -Value 1 -Force | Out-Null
            Msg 'VERDE' '✓ Aparência ajustada para melhor desempenho.'
            Log 'AVISO' 'Algumas alterações exigem novo logon.'
        }
        '^atalhos$' { Links }
        default { throw 'Ação não suportada' }
    }
    exit 0
} catch {
    Log 'ERRO' $_.Exception.Message
    exit 1
}
