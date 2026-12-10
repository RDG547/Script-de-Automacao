$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$pf86=[Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
function Run([string]$exe,[string[]]$argv) {
 & $exe @argv
 if($LASTEXITCODE -notin @(0,1641,3010)){throw "$exe retornou $LASTEXITCODE"}
 if($LASTEXITCODE -in @(1641,3010)){Write-Output 'Reinicializacao necessaria.'}
}
$ids=@{reader='Adobe.Acrobat.Reader.64-bit';chrome='Google.Chrome';firefox='Mozilla.Firefox.pt-BR';winrar='RARLab.WinRAR';vlc='VideoLAN.VLC';office='Microsoft.Office'}
$choco=@{reader='adobereader';chrome='googlechrome';firefox='firefox';winrar='winrar';vlc='vlc'}
function Install-App([string]$id) {
 if(Get-Command winget -ErrorAction SilentlyContinue){try{Run 'winget' @('install','--id',$ids[$id],'-e','--silent','--accept-package-agreements','--accept-source-agreements','--disable-interactivity');return}catch{Write-Output $_.Exception.Message}}
 if($choco.ContainsKey($id) -and (Get-Command choco -ErrorAction SilentlyContinue)){Run 'choco' @('install',$choco[$id],'-y','--ignore-detected-reboot');return}
 throw "Instalacao indisponivel: $id"
}
function Links {
 $shell=New-Object -ComObject WScript.Shell
 $desktops=@([Environment]::GetFolderPath('CommonDesktopDirectory'),[Environment]::GetFolderPath('DesktopDirectory'))|Select-Object -Unique
 $names=@{'chrome.exe'='Google Chrome';'firefox.exe'='Mozilla Firefox';'AcroRd32.exe'='Adobe Acrobat Reader';'Acrobat.exe'='Adobe Acrobat Reader';'msedge.exe'='Microsoft Edge';'vlc.exe'='VLC Media Player';'WINWORD.EXE'='Word';'EXCEL.EXE'='Excel';'POWERPNT.EXE'='PowerPoint'}
 $paths=@('Google\Chrome\Application\chrome.exe','Mozilla Firefox\firefox.exe','Adobe\Acrobat Reader DC\Reader\AcroRd32.exe','Adobe\Acrobat DC\Acrobat\Acrobat.exe','Microsoft\Edge\Application\msedge.exe','VideoLAN\VLC\vlc.exe','Microsoft Office\root\Office16\WINWORD.EXE','Microsoft Office\root\Office16\EXCEL.EXE','Microsoft Office\root\Office16\POWERPNT.EXE')
 $targets=@{};$seen=@{}
 foreach($rel in $paths){foreach($root in @($env:ProgramFiles,$pf86,$env:LOCALAPPDATA)){if($root){$target=Join-Path $root $rel;if(Test-Path -LiteralPath $target){$targets[$target.ToLowerInvariant()]=$target}}}}
 foreach($desktop in $desktops){if(-not(Test-Path -LiteralPath $desktop)){continue};foreach($file in Get-ChildItem -LiteralPath $desktop -Filter '*.lnk' -File){try{$link=$shell.CreateShortcut($file.FullName);if(-not $link.TargetPath -or $link.Arguments){continue};$key=$link.TargetPath.ToLowerInvariant();if(-not $targets.ContainsKey($key)){continue};if($seen.ContainsKey($key)){Remove-Item -LiteralPath $file.FullName}else{$seen[$key]=$true}}catch{Write-Output "Atalho nao alterado: $($file.Name)"}}}
 foreach($key in $targets.Keys){if($seen.ContainsKey($key)){continue};$target=$targets[$key];$name=$names[[IO.Path]::GetFileName($target)];$dest=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) "$name.lnk";if(-not(Test-Path -LiteralPath $dest)){$link=$shell.CreateShortcut($dest);$link.TargetPath=$target;$link.WorkingDirectory=Split-Path $target;$link.Save()}}
}
try{
 switch -Regex ($env:AUTOTEC_ACTION){
 '^preflight$' {$disk=Get-PSDrive -Name ($env:SystemDrive.TrimEnd(':'));if($disk.Free -lt 5GB){throw 'Libere pelo menos 5 GB.'};if((Get-Service wuauserv).StartType -eq 'Disabled'){Set-Service wuauserv -StartupType Manual};Start-Service wuauserv}
 '^ativar_windows$' {Run "$env:SystemRoot\System32\cscript.exe" @('//Nologo',"$env:SystemRoot\System32\slmgr.vbs",'/ato');$ok=Get-CimInstance SoftwareLicensingProduct|Where-Object{$_.ApplicationID -eq '55c92734-d682-4d71-983e-d6ec3f16059f' -and $_.PartialProductKey -and $_.LicenseStatus -eq 1};if(-not $ok){throw 'Windows sem licenca ativa; utilize uma chave valida.'}}
 '^ativar_office$' {$path=@("$env:ProgramFiles\Microsoft Office\Office16\ospp.vbs","$pf86\Microsoft Office\Office16\ospp.vbs","$env:ProgramFiles\Microsoft Office\root\Office16\ospp.vbs","$pf86\Microsoft Office\root\Office16\ospp.vbs")|Where-Object{Test-Path -LiteralPath $_}|Select-Object -First 1;if(-not $path){throw 'Office nao encontrado ou exige conta Microsoft licenciada.'};Run "$env:SystemRoot\System32\cscript.exe" @('//Nologo',$path,'/act');Run "$env:SystemRoot\System32\cscript.exe" @('//Nologo',$path,'/dstatus')}
 '^download-(chrome|firefox)$' {$id=$Matches[1];$url=if($id -eq 'chrome'){'https://dl.google.com/chrome/install/googlechromestandaloneenterprise64.msi'}else{'https://download.mozilla.org/?product=firefox-latest-ssl&os=win64&lang=pt-BR'};$path=Join-Path $env:AUTOTEC_DIR $(if($id -eq 'chrome'){'setup.msi'}else{'setup.exe'});Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $path;if((Get-AuthenticodeSignature -LiteralPath $path).Status -ne 'Valid'){throw 'Assinatura invalida'}}
 '^direct-(chrome|firefox)$' {$id=$Matches[1];$path=Join-Path $env:AUTOTEC_DIR $(if($id -eq 'chrome'){'setup.msi'}else{'setup.exe'});if((Get-AuthenticodeSignature -LiteralPath $path).Status -ne 'Valid'){throw 'Assinatura invalida'};if($id -eq 'chrome'){for($i=0;$i -lt 12;$i++){$p=Start-Process msiexec.exe -ArgumentList ('/i "{0}" /qn /norestart' -f $path) -PassThru -Wait;if($p.ExitCode -in @(0,1641,3010)){exit 0};if($p.ExitCode -ne 1618){throw "MSI: $($p.ExitCode)"};Start-Sleep -Seconds 5};throw 'MSI ocupado'}else{$p=Start-Process -FilePath $path -ArgumentList '/S' -PassThru -Wait;if($p.ExitCode -notin @(0,1641,3010)){throw "Firefox: $($p.ExitCode)"}}}
 '^install-(reader|chrome|firefox|winrar|vlc|office)$' {Install-App $Matches[1]}
 '^atualizar_apps$' {Run 'winget' @('upgrade','--all','--silent','--accept-package-agreements','--accept-source-agreements','--disable-interactivity')}
 '^desativar_servicos$' {if(Get-Service SysMain -ErrorAction SilentlyContinue){Stop-Service SysMain;Set-Service SysMain -StartupType Disabled};Write-Output 'Windows Update permanece habilitado.'}
 '^aparencia$' {$p='HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects';New-Item -Path $p -Force|Out-Null;New-ItemProperty -Path $p -Name VisualFXSetting -PropertyType DWord -Value 2 -Force|Out-Null;Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class AutoTECVisual { [DllImport("user32.dll", SetLastError=true)] public static extern bool SystemParametersInfo(uint a,uint b,IntPtr c,uint d); }';foreach($a in @(0x1003,0x1005,0x1013,0x1015,0x1017,0x1019,0x103F)){[void][AutoTECVisual]::SystemParametersInfo($a,0,[IntPtr]::Zero,3)};if(-not [AutoTECVisual]::SystemParametersInfo(0x004B,1,[IntPtr]::Zero,3)){throw 'Falha ao habilitar suavizacao de fontes.'};New-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name ListviewShadow -PropertyType DWord -Value 1 -Force|Out-Null;Write-Output 'Algumas alteracoes exigem novo logon.'}
 '^atalhos$' {Links}
 default {throw 'Acao nao suportada'}
 };exit 0
}catch{Write-Output $_.Exception.Message;exit 1}
