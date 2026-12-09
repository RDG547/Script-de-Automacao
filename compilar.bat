@echo off
echo ========================================
echo    COMPILANDO AUTOTEC PLUS v4 (EXE)
echo ========================================
echo.

rem Roda a partir da pasta deste arquivo (antes era um caminho fixo da Area de Trabalho)
cd /d "%~dp0"

rem Usa o Python 3.13 instalado, se existir; senao, o "python" do PATH
set "PYTHON_EXE=C:\Users\Admin\AppData\Local\Programs\Python\Python313\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"

echo Instalando dependencias de compilacao...
rem flet-cli e obrigatorio: e ele que embute o cliente grafico do Flet no .exe.
rem Sem ele, o .exe tenta baixar o cliente na 1a execucao e fecha se estiver offline.
"%PYTHON_EXE%" -m pip install --upgrade pyinstaller "flet==1.1.4" "flet-desktop==1.1.4" "flet-cli==1.1.4" psutil colorama requests tqdm pyautogui pywinauto winshell elevate
if errorlevel 1 goto erro

echo.
echo Limpando arquivos de compilacao anteriores...
if exist build rmdir /s /q build
if exist dist\AutoTEC_Plus_v4.exe del dist\AutoTEC_Plus_v4.exe
if exist AutoTEC_Plus_v4.spec del AutoTEC_Plus_v4.spec

echo.
echo Iniciando compilacao com PyInstaller (mesmas opcoes do GitHub Actions)...
echo.

"%PYTHON_EXE%" -m PyInstaller --noconfirm --onefile --console --uac-admin ^
    --icon=icon.ico ^
    --name=AutoTEC_Plus_v4 ^
    --add-data="icon.ico;." ^
    --add-data="config_interface.json;." ^
    --add-data="audio_conclusao.wav;." ^
    --add-data="audioz.wav;." ^
    --add-data="recursos;recursos" ^
    --collect-all flet ^
    --collect-all flet_desktop ^
    --hidden-import=psutil ^
    --hidden-import=pywinauto ^
    --hidden-import=pyautogui ^
    --hidden-import=colorama ^
    --hidden-import=winshell ^
    --hidden-import=elevate ^
    --hidden-import=comtypes ^
    --hidden-import=comtypes.stream ^
    main.py
if not exist dist\AutoTEC_Plus_v4.exe goto erro

"%PYTHON_EXE%" -m PyInstaller.utils.cliutils.archive_viewer -l -b dist\AutoTEC_Plus_v4.exe | findstr /C:"flet-windows.zip" >nul
if errorlevel 1 (
    echo.
    echo [AVISO] O cliente do Flet NAO foi embutido no .exe.
    echo         Confira se o flet-cli foi instalado sem erros.
)

echo.
echo [OK] COMPILACAO CONCLUIDA: dist\AutoTEC_Plus_v4.exe
dir dist\AutoTEC_Plus_v4.exe | findstr "AutoTEC_Plus_v4.exe"
goto fim

:erro
echo.
echo [ERRO] A compilacao falhou. Verifique as mensagens acima.

:fim
echo.
echo Pressione qualquer tecla para continuar...
pause >nul
