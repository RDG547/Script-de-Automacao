# Compila o AutoTEC Plus v4 em .exe (mesmas opções do GitHub Actions)

Write-Host "========================================"
Write-Host "   COMPILANDO AUTOTEC PLUS v4 (EXE)"
Write-Host "========================================"
Write-Host ""

# Roda a partir da pasta deste arquivo (antes era um caminho fixo da Área de Trabalho)
Set-Location $PSScriptRoot

# Usa o Python 3.13 instalado, se existir; senão, o "python" do PATH
$pythonExe = "C:\Users\Admin\AppData\Local\Programs\Python\Python313\python.exe"
if (-not (Test-Path $pythonExe)) { $pythonExe = "python" }

Write-Host "Instalando dependências de compilação..."
# flet-cli é obrigatório: é ele que embute o cliente gráfico do Flet no .exe.
# Sem ele, o .exe tenta baixar o cliente na 1ª execução e fecha se estiver offline.
& $pythonExe -m pip install --upgrade pyinstaller "flet==1.1.4" "flet-desktop==1.1.4" "flet-cli==1.1.4" psutil colorama requests tqdm pyautogui pywinauto winshell elevate
if ($LASTEXITCODE -ne 0) {
    Write-Host "✗ Falha ao instalar as dependências." -ForegroundColor Red
    Read-Host "Pressione Enter para continuar"
    exit 1
}

Write-Host ""
Write-Host "Limpando arquivos de compilação anteriores..."
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist\AutoTEC_Plus_v4.exe") { Remove-Item -Force "dist\AutoTEC_Plus_v4.exe" }
if (Test-Path "AutoTEC_Plus_v4.spec") { Remove-Item -Force "AutoTEC_Plus_v4.spec" }

Write-Host ""
Write-Host "Iniciando compilação com PyInstaller..."
Write-Host ""

$arguments = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--onefile",
    "--console",
    "--uac-admin",
    "--icon=icon.ico",
    "--name=AutoTEC_Plus_v4",
    "--add-data=icon.ico;.",
    "--add-data=config_interface.json;.",
    "--add-data=audio_conclusao.wav;.",
    "--add-data=audioz.wav;.",
    "--add-data=recursos;recursos",
    "--collect-all", "flet",
    "--collect-all", "flet_desktop",
    "--hidden-import=psutil",
    "--hidden-import=pywinauto",
    "--hidden-import=pyautogui",
    "--hidden-import=colorama",
    "--hidden-import=winshell",
    "--hidden-import=elevate",
    "--hidden-import=comtypes",
    "--hidden-import=comtypes.stream",
    "main.py"
)

& $pythonExe $arguments

Write-Host ""
if (Test-Path "dist\AutoTEC_Plus_v4.exe") {
    $conteudo = & $pythonExe -m PyInstaller.utils.cliutils.archive_viewer -l -b "dist\AutoTEC_Plus_v4.exe"
    if (-not ($conteudo | Select-String -SimpleMatch "flet-windows.zip")) {
        Write-Host "⚠ O cliente do Flet NÃO foi embutido no .exe. Confira se o flet-cli foi instalado sem erros." -ForegroundColor Yellow
    }
    Write-Host "✓ COMPILAÇÃO CONCLUÍDA COM SUCESSO!" -ForegroundColor Green
    Write-Host "✓ Arquivo executável criado: dist\AutoTEC_Plus_v4.exe" -ForegroundColor Green
    Write-Host ""
    Write-Host "Informações do arquivo:"
    $fileInfo = Get-Item "dist\AutoTEC_Plus_v4.exe"
    Write-Host "  Tamanho: $([math]::Round($fileInfo.Length / 1MB, 2)) MB"
    Write-Host "  Criado em: $($fileInfo.CreationTime)"
} else {
    Write-Host "✗ ERRO NA COMPILAÇÃO!" -ForegroundColor Red
    Write-Host "Verifique os logs acima para mais detalhes." -ForegroundColor Red
}

Write-Host ""
Write-Host "Pressione Enter para continuar..."
Read-Host
