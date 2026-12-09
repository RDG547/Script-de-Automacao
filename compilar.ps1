# Script de compilação PyInstaller
# Automação Windows - Compilação para EXE

Write-Host "========================================"
Write-Host "   COMPILANDO SCRIPT DE AUTOMACAO"
Write-Host "========================================"
Write-Host ""

Set-Location "C:\Users\Admin\Desktop\Script Atualizado"

Write-Host "Limpando arquivos de compilação anteriores..."
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist\AutomacaoWindows.exe") { Remove-Item -Force "dist\AutomacaoWindows.exe" }
if (Test-Path "AutomacaoWindows.spec") { Remove-Item -Force "AutomacaoWindows.spec" }

Write-Host ""
Write-Host "Iniciando compilação com PyInstaller..."
Write-Host ""

$pythonExe = "C:\Users\Admin\AppData\Local\Programs\Python\Python313\python.exe"

$arguments = @(
    "-m", "PyInstaller",
    "--onefile",
    "--console",
    "--icon=icon.ico",
    "--name=AutomacaoWindows",
    "--add-data=icon.ico;.",
    "--add-data=recursos;recursos",
    "--add-data=audio_conclusao.wav;.",
    "--add-data=audioz.wav;.",
    "--add-data=config_interface.json;.",
    "--hidden-import=pywinauto",
    "--hidden-import=pyautogui",
    "--hidden-import=colorama",
    "--hidden-import=logging",
    "--hidden-import=subprocess",
    "--hidden-import=time",
    "--hidden-import=os",
    "--hidden-import=sys",
    "script.py"
)

& $pythonExe $arguments

Write-Host ""
if (Test-Path "dist\AutomacaoWindows.exe") {
    Write-Host "✓ COMPILAÇÃO CONCLUÍDA COM SUCESSO!" -ForegroundColor Green
    Write-Host "✓ Arquivo executável criado: dist\AutomacaoWindows.exe" -ForegroundColor Green
    Write-Host ""
    Write-Host "Informações do arquivo:"
    $fileInfo = Get-Item "dist\AutomacaoWindows.exe"
    Write-Host "  Tamanho: $([math]::Round($fileInfo.Length / 1MB, 2)) MB"
    Write-Host "  Criado em: $($fileInfo.CreationTime)"
} else {
    Write-Host "✗ ERRO NA COMPILAÇÃO!" -ForegroundColor Red
    Write-Host "Verifique os logs acima para mais detalhes." -ForegroundColor Red
}

Write-Host ""
Write-Host "Pressione Enter para continuar..."
Read-Host
