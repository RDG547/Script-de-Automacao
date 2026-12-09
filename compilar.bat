@echo off
echo ========================================
echo    COMPILANDO SCRIPT DE AUTOMACAO
echo ========================================
echo.

cd /d "C:\Users\Admin\Desktop\Script Atualizado"

echo Limpando arquivos de compilação anteriores...
if exist build rmdir /s /q build
if exist dist\AutomacaoWindows.exe del dist\AutomacaoWindows.exe
if exist AutomacaoWindows.spec del AutomacaoWindows.spec

echo.
echo Iniciando compilação com PyInstaller...
echo.

"C:\Users\Admin\AppData\Local\Programs\Python\Python313\python.exe" -m PyInstaller ^
    --onefile ^
    --console ^
    --icon=icon.ico ^
    --name="AutomacaoWindows" ^
    --add-data="icon.ico;." ^
    --add-data="recursos;recursos" ^
    --add-data="audio_conclusao.wav;." ^
    --add-data="audioz.wav;." ^
    --add-data="config_interface.json;." ^
    --hidden-import=pywinauto ^
    --hidden-import=pyautogui ^
    --hidden-import=colorama ^
    --hidden-import=logging ^
    --hidden-import=subprocess ^
    --hidden-import=time ^
    --hidden-import=os ^
    --hidden-import=sys ^
    script.py

echo.
if exist dist\AutomacaoWindows.exe (
    echo ✓ COMPILAÇÃO CONCLUÍDA COM SUCESSO!
    echo ✓ Arquivo executável criado: dist\AutomacaoWindows.exe
    echo.
    echo Tamanho do arquivo:
    dir dist\AutomacaoWindows.exe | findstr "AutomacaoWindows.exe"
) else (
    echo ✗ ERRO NA COMPILAÇÃO!
    echo Verifique os logs acima para mais detalhes.
)

echo.
echo Pressione qualquer tecla para continuar...
pause >nul
