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
    # A saída dos gerenciadores vai só para o log; no console aparece apenas
    # "Instalando <programa>..." e o resultado (sem citar o método usado).
    $nome = $nomes[$id]
    if ($env:AUTOTEC_ANUNCIADO -ne '1') { Log 'INFO' "Instalando $nome..." }
    Detalhe "Instalando $nome"
    $tentados = @()
    $winget = Localizar-Winget
    if ($winget) {
        $tentados += 'Winget'
        try {
            Run $winget @('install', '--id', $ids[$id], '-e', '--silent', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity')
            [Console]::Out.WriteLine('@@METODO|Winget'); return
        } catch { "Winget: $($_.Exception.Message)" }
    }
    $chocoExe = (Get-Command choco -ErrorAction SilentlyContinue).Source
    if (-not $chocoExe -and (Test-Path 'C:\ProgramData\chocolatey\bin\choco.exe')) { $chocoExe = 'C:\ProgramData\chocolatey\bin\choco.exe' }
    if ($choco.ContainsKey($id) -and $chocoExe) {
        $tentados += 'Chocolatey'
        try { Run $chocoExe @('install', $choco[$id], '-y', '--ignore-detected-reboot'); [Console]::Out.WriteLine('@@METODO|Chocolatey'); return }
        catch { "Chocolatey: $($_.Exception.Message)" }
    }
    "Tentado: $(if ($tentados.Count) { $tentados -join ', ' } else { 'nenhum método disponível' })"
    throw "Não foi possível instalar $nome."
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
    # Um atalho por programa e a área de trabalho na ordem: Lixeira, Adobe,
    # Edge, Chrome, Firefox, Word, Excel e PowerPoint (os demais vêm depois).
    $shell = New-Object -ComObject WScript.Shell
    $publica = [Environment]::GetFolderPath('CommonDesktopDirectory')
    $usuario = [Environment]::GetFolderPath('DesktopDirectory')
    $grupos = @(
        @{ Nome = 'Adobe Acrobat Reader'; Exes = @('acrord32.exe', 'acrobat.exe'); Caminhos = @('Adobe\Acrobat DC\Acrobat\Acrobat.exe', 'Adobe\Acrobat Reader DC\Reader\AcroRd32.exe') },
        @{ Nome = 'Microsoft Edge'; Exes = @('msedge.exe'); Caminhos = @('Microsoft\Edge\Application\msedge.exe') },
        @{ Nome = 'Google Chrome'; Exes = @('chrome.exe'); Caminhos = @('Google\Chrome\Application\chrome.exe') },
        @{ Nome = 'Mozilla Firefox'; Exes = @('firefox.exe'); Caminhos = @('Mozilla Firefox\firefox.exe') },
        @{ Nome = 'Word'; Exes = @('winword.exe'); Caminhos = @('Microsoft Office\root\Office16\WINWORD.EXE') },
        @{ Nome = 'Excel'; Exes = @('excel.exe'); Caminhos = @('Microsoft Office\root\Office16\EXCEL.EXE') },
        @{ Nome = 'PowerPoint'; Exes = @('powerpnt.exe'); Caminhos = @('Microsoft Office\root\Office16\POWERPNT.EXE') },
        @{ Nome = 'VLC Media Player'; Exes = @('vlc.exe'); Caminhos = @('VideoLAN\VLC\vlc.exe') }
    )
    $grupoDoExe = @{}
    foreach ($g in $grupos) { foreach ($e in $g.Exes) { $grupoDoExe[$e] = $g.Nome } }
    $candidatos = @{}
    foreach ($pasta in @($publica, $usuario) | Select-Object -Unique) {
        if (-not $pasta -or -not (Test-Path -LiteralPath $pasta)) { continue }
        foreach ($file in Get-ChildItem -LiteralPath $pasta -Filter '*.lnk' -File) {
            try {
                $link = $shell.CreateShortcut($file.FullName)
                $alvo = [Environment]::ExpandEnvironmentVariables([string]$link.TargetPath)
                if (-not $alvo -or $link.Arguments) { continue }
                $nome = $grupoDoExe[[IO.Path]::GetFileName($alvo).ToLowerInvariant()]
                if (-not $nome) { continue }
                # Preferência: alvo existe, área de trabalho pública (do instalador), nome padrão
                $chave = '{0}{1}{2}{3}' -f [int](-not (Test-Path -LiteralPath $alvo)), [int]($pasta -ne $publica), [int]($file.BaseName -ne $nome), $file.Name.ToLowerInvariant()
                if (-not $candidatos.ContainsKey($nome)) { $candidatos[$nome] = @() }
                $candidatos[$nome] += , @($chave, $file.FullName)
            } catch { "Atalho não lido: $($file.Name)" }
        }
    }
    $mantidos = @{}
    foreach ($nome in @($candidatos.Keys)) {
        $lista = @($candidatos[$nome] | Sort-Object { $_[0] })
        $mantidos[$nome] = $lista[0][1]
        foreach ($item in ($lista | Select-Object -Skip 1)) {
            try { Remove-Item -LiteralPath $item[1] -Force; "Atalho duplicado removido: $($item[1])" } catch { "Não removido: $($item[1])" }
        }
    }
    foreach ($g in $grupos) {
        if ($mantidos.ContainsKey($g.Nome)) { continue }
        $alvo = $null
        foreach ($rel in $g.Caminhos) { foreach ($raiz in @($env:ProgramFiles, $pf86)) { if (-not $alvo -and $raiz) { $c = Join-Path $raiz $rel; if (Test-Path -LiteralPath $c) { $alvo = $c } } } }
        if (-not $alvo) { continue }
        $dest = Join-Path $usuario "$($g.Nome).lnk"
        $link = $shell.CreateShortcut($dest); $link.TargetPath = $alvo; $link.WorkingDirectory = Split-Path $alvo; $link.Save()
        $mantidos[$g.Nome] = $dest
        "Atalho criado: $($g.Nome)"
    }
    $ordem = @('::{645FF040-5081-101B-9F08-00AA002F954E}') + @($grupos | Where-Object { $mantidos.ContainsKey($_.Nome) } | ForEach-Object { $mantidos[$_.Nome] })
    try { Organizar-AreaDeTrabalho $ordem } catch { "Ícones não posicionados: $($_.Exception.Message)" }
}

function Organizar-AreaDeTrabalho([string[]]$Ordem) {
    # Mostra a Lixeira na área de trabalho e posiciona os ícones na ordem pedida
    # (coluna da esquerda, de cima para baixo); os demais ícones vêm em seguida.
    $chave = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons\NewStartPanel'
    try {
        if (-not (Test-Path -LiteralPath $chave)) { New-Item -Path $chave -Force | Out-Null }
        Set-ItemProperty -LiteralPath $chave -Name '{645FF040-5081-101B-9F08-00AA002F954E}' -Value 0 -Type DWord -Force
    } catch { }
    if (-not ('AutoTEC.AreaDeTrabalho' -as [type])) {
        Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace AutoTEC {
    [StructLayout(LayoutKind.Sequential)] public struct Ponto { public int X; public int Y; }
    [StructLayout(LayoutKind.Sequential)] public struct Retangulo { public int Left; public int Top; public int Right; public int Bottom; }

    [ComImport, Guid("85CB6900-4D95-11CF-960C-0080C7F4EE85"), InterfaceType(ComInterfaceType.InterfaceIsDual)]
    interface IShellWindows {
        void a1(); void a2(); void a3(); void a4(); void a5(); void a6(); void a7(); void a8();
        [return: MarshalAs(UnmanagedType.IDispatch)]
        object FindWindowSW([MarshalAs(UnmanagedType.Struct)] ref object local, [MarshalAs(UnmanagedType.Struct)] ref object raiz,
                            int classe, out int hwnd, int opcoes);
    }

    [ComImport, Guid("6D5140C1-7436-11CE-8034-00AA006009FA"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IProvedorServico {
        [return: MarshalAs(UnmanagedType.IUnknown)] object QueryService(ref Guid servico, ref Guid riid);
    }

    [ComImport, Guid("000214E2-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellBrowser {
        void b1(); void b2(); void b3(); void b4(); void b5(); void b6(); void b7(); void b8(); void b9(); void b10(); void b11(); void b12();
        void QueryActiveShellView([MarshalAs(UnmanagedType.IUnknown)] out object visao);
    }

    [ComImport, Guid("1af3a467-214f-4298-908e-06b03e0b39f9"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IFolderView2 {
        void GetCurrentViewMode(out uint modo);
        void SetCurrentViewMode(uint modo);
        void GetFolder(ref Guid riid, [MarshalAs(UnmanagedType.IUnknown)] out object pasta);
        void Item(int indice, out IntPtr pidl);
        void ItemCount(uint flags, out int total);
        void Items(uint flags, ref Guid riid, [MarshalAs(UnmanagedType.IUnknown)] out object itens);
        void GetSelectionMarkedItem(out int item);
        void GetFocusedItem(out int item);
        void GetItemPosition(IntPtr pidl, out Ponto ponto);
        void GetSpacing(ref Ponto ponto);
        void GetDefaultSpacing(out Ponto ponto);
        [PreserveSig] int GetAutoArrange();
        void SelectItem(int item, uint flags);
        void SelectAndPositionItems(uint quantidade, [MarshalAs(UnmanagedType.LPArray)] IntPtr[] pidls,
                                    [MarshalAs(UnmanagedType.LPArray)] Ponto[] pontos, uint flags);
        void c1(); void c2(); void c3(); void c4(); void c5(); void c6(); void c7();
        void SetCurrentFolderFlags(uint mascara, uint flags);
        void GetCurrentFolderFlags(out uint flags);
    }

    public static class AreaDeTrabalho {
        [DllImport("shell32.dll")] static extern int SHGetNameFromIDList(IntPtr pidl, uint sigdn, out IntPtr nome);
        [DllImport("shell32.dll")] static extern void SHChangeNotify(int evento, uint flags, IntPtr a, IntPtr b);
        [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint acao, uint param, ref Retangulo area, uint ini);
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

        class Icone { public IntPtr Pidl; public string Nome; public Ponto Posicao; }

        public static void Atualizar() { SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero); }

        static IFolderView2 Visao() {
            var janelas = (IShellWindows)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("9BA05972-F6A8-11CF-A442-00A0C90A8F39")));
            object local = 0, raiz = null; int hwnd;
            var provedor = (IProvedorServico)janelas.FindWindowSW(ref local, ref raiz, 8, out hwnd, 1);
            Guid sid = new Guid("4C96BE40-915C-11CF-99D3-00AA004AE837"), iid = new Guid("000214E2-0000-0000-C000-000000000046");
            var navegador = (IShellBrowser)provedor.QueryService(ref sid, ref iid);
            object visao; navegador.QueryActiveShellView(out visao);
            return (IFolderView2)visao;
        }

        // Retorna quantos itens de "ordem" ainda não apareceram na área de trabalho.
        public static int Organizar(string[] ordem) {
            try { SetProcessDPIAware(); } catch { }
            var visao = Visao();
            uint flags; visao.GetCurrentFolderFlags(out flags);
            if ((flags & 1) != 0) visao.SetCurrentFolderFlags(1, 0); // desliga "Organizar ícones automaticamente"

            int total; visao.ItemCount(2, out total);
            var icones = new List<Icone>();
            try {
                for (int i = 0; i < total; i++) {
                    var icone = new Icone(); visao.Item(i, out icone.Pidl);
                    IntPtr nome; icone.Nome = "";
                    if (SHGetNameFromIDList(icone.Pidl, 0x80028000, out nome) == 0) { icone.Nome = Marshal.PtrToStringUni(nome); Marshal.FreeCoTaskMem(nome); }
                    visao.GetItemPosition(icone.Pidl, out icone.Posicao);
                    icones.Add(icone);
                }
                if (icones.Count == 0) return ordem.Length;

                var espaco = new Ponto(); visao.GetSpacing(ref espaco);
                if (espaco.X <= 0 || espaco.Y <= 0) { espaco.X = 75; espaco.Y = 100; }
                var origem = new Ponto { X = int.MaxValue, Y = int.MaxValue };
                foreach (var ic in icones) { origem.X = Math.Min(origem.X, ic.Posicao.X); origem.Y = Math.Min(origem.Y, ic.Posicao.Y); }
                var area = new Retangulo();
                int linhas = SystemParametersInfo(0x30, 0, ref area, 0) ? Math.Max(1, (area.Bottom - area.Top - origem.Y) / espaco.Y) : 8;

                var final = new List<Icone>(); int faltando = 0;
                foreach (var nome in ordem) {
                    var achado = icones.Find(ic => !final.Contains(ic) && string.Equals(ic.Nome, nome, StringComparison.OrdinalIgnoreCase));
                    if (achado != null) final.Add(achado); else faltando++;
                }
                var resto = icones.FindAll(ic => !final.Contains(ic));
                resto.Sort((a, b) => {
                    int ca = (a.Posicao.X - origem.X + espaco.X / 2) / espaco.X, cb = (b.Posicao.X - origem.X + espaco.X / 2) / espaco.X;
                    return ca != cb ? ca.CompareTo(cb) : a.Posicao.Y.CompareTo(b.Posicao.Y);
                });
                final.AddRange(resto);

                var pidls = new IntPtr[final.Count]; var pontos = new Ponto[final.Count];
                for (int i = 0; i < final.Count; i++) {
                    pidls[i] = final[i].Pidl;
                    pontos[i] = new Ponto { X = origem.X + (i / linhas) * espaco.X, Y = origem.Y + (i % linhas) * espaco.Y };
                }
                visao.SelectAndPositionItems((uint)final.Count, pidls, pontos, 0x80);
                return faltando;
            } finally {
                foreach (var ic in icones) Marshal.FreeCoTaskMem(ic.Pidl);
            }
        }
    }
}
'@
    }
    [AutoTEC.AreaDeTrabalho]::Atualizar()
    for ($tentativa = 0; $tentativa -lt 10; $tentativa++) {
        Start-Sleep -Milliseconds 700
        if ([AutoTEC.AreaDeTrabalho]::Organizar($Ordem) -eq 0) { break }
    }
}

try {
    switch -Regex ($env:AUTOTEC_ACTION) {
        '^preflight$' {
            $os = Get-CimInstance Win32_OperatingSystem
            Msg 'CIANO' '📟 Sistema Operacional:'
            Msg 'BRANCO' "   • Sistema: $($os.Caption)"
            Msg 'BRANCO' "   • Versão: $($os.Version)"
            $edicao = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue).EditionID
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
            Msg 'CIANO' 'Verificando status de ativação do Windows...'
            if (Windows-Ativo) { Msg 'VERDE' '✓ Windows já está ativado.'; exit 0 }
            Msg 'AMARELO' '! Windows não está ativado.'
            if (Ativar-Licenca) { Msg 'VERDE' '✓ Windows ativado com sucesso!'; exit 0 }
            Msg 'VERMELHO' '✗ Não foi possível ativar o Windows com a licença instalada.'; exit 1
        }
        '^internet$' {
            $ok = $false
            foreach ($site in @('https://www.google.com', 'https://www.microsoft.com', 'https://www.github.com')) {
                try { Invoke-WebRequest -UseBasicParsing -Uri $site -TimeoutSec 5 | Out-Null; $ok = $true; break }
                catch { if ($_.Exception.Response) { $ok = $true; break } }
            }
            [Console]::Out.WriteLine("@@PASSO|Verificando conexão com a internet...|$(if ($ok) { 'ok' } else { 'falha' })")
            if (-not $ok) { exit 1 }
        }
        '^ativar_windows$' {
            Msg 'CIANO' 'Verificando status de ativação do Windows...'
            if (Windows-Ativo) { Msg 'VERDE' '✓ Windows já está ativado.'; exit 0 }
            Msg 'AMARELO' '! Windows não está ativado.'
            Msg 'CIANO' 'Iniciando processo de ativação...'
            if (Ativar-Licenca) { Msg 'VERDE' '✓ Windows ativado com sucesso!'; exit 0 }
            Msg 'VERMELHO' '✗ Não foi possível ativar o Windows. Verifique o log para mais detalhes.'
            exit 1
        }
        '^ativar_office$' {
            Msg 'CIANO' 'Verificando status de ativação do Office...'
            $path = @("$env:ProgramFiles\Microsoft Office\Office16\ospp.vbs", "$pf86\Microsoft Office\Office16\ospp.vbs", "$env:ProgramFiles\Microsoft Office\root\Office16\ospp.vbs", "$pf86\Microsoft Office\root\Office16\ospp.vbs") | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
            if (-not $path) { Msg 'VERMELHO' '✗ Office não encontrado. Instale o Office antes de ativar.'; exit 1 }
            $status = (& "$env:SystemRoot\System32\cscript.exe" //Nologo $path /dstatus | Out-String)
            if ($status -match '---LICENSED---') { Msg 'VERDE' '✓ Office já está ativado.'; exit 0 }
            Msg 'CIANO' 'Iniciando processo de ativação do Office...'
            & "$env:SystemRoot\System32\cscript.exe" //Nologo $path /act | ForEach-Object { "$_" }
            $status = (& "$env:SystemRoot\System32\cscript.exe" //Nologo $path /dstatus | Out-String)
            if ($status -match '---LICENSED---') { Msg 'VERDE' '✓ Office ativado com sucesso!'; exit 0 }
            Msg 'VERMELHO' '✗ Não foi possível ativar o Office. Verifique o log para mais detalhes.'
            exit 1
        }
        '^download-(chrome|firefox)$' {
            $id = $Matches[1]
            $url = if ($id -eq 'chrome') { 'https://dl.google.com/chrome/install/googlechromestandaloneenterprise64.msi' } else { 'https://download.mozilla.org/?product=firefox-latest-ssl&os=win64&lang=pt-BR' }
            $path = Join-Path $env:AUTOTEC_DIR $(if ($id -eq 'chrome') { 'setup.msi' } else { 'setup.exe' })
            Log 'INFO' "Baixando $($nomes[$id])..."
            Detalhe "Baixando $($nomes[$id])"
            Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $path
            if ((Get-AuthenticodeSignature -LiteralPath $path).Status -ne 'Valid') { throw 'Assinatura digital do instalador inválida.' }
            $mb = [string]::Format([Globalization.CultureInfo]::InvariantCulture, '{0:F1}', (Get-Item -LiteralPath $path).Length / 1MB)
            Log 'INFO' "Download concluído: $($nomes[$id]) ($mb MB)"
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
            $desc = 'Serviço SysMain (Superfetch)'
            $ok = $true
            try {
                if (Get-Service SysMain -ErrorAction SilentlyContinue) { Stop-Service SysMain -Force -ErrorAction SilentlyContinue; Set-Service SysMain -StartupType Disabled }
            } catch { $ok = $false }
            if ($ok) { [Console]::Out.WriteLine("@@SERVICO|$desc|ok") }
            else { [Console]::Out.WriteLine("@@SERVICO|$desc|falha") }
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
