#!/usr/bin/env bash
set -e

echo "========================================================"
echo "  COMPILANDO AUTOTEC PLUS v4.0 PARA LINUX (.AppImage)"
echo "========================================================"

APP_NAME="AutoTEC_Plus_v4"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d "venv" ]; then
echo "[1/5] Criando ambiente virtual (venv)..."
/usr/bin/python3 -m venv venv
fi
source venv/bin/activate

echo "[2/5] Instalando/atualizando PyInstaller, Flet e Psutil..."
pip install --upgrade pyinstaller flet flet-desktop==1.1.4 psutil colorama requests tqdm

rm -rf build dist AppDir "${APP_NAME}.spec"

echo "[3/5] Gerando binario Linux com PyInstaller..."
pyinstaller \
--noconfirm \
--onedir \
--console \
--name="${APP_NAME}" \
--add-data="icon.ico:." \
--add-data="config_interface.json:." \
--add-data="audio_conclusao.wav:." \
--add-data="audioz.wav:." \
--add-data="recursos:recursos" \
--collect-all flet \
--collect-all flet_desktop \
--hidden-import=psutil \
--hidden-import=colorama \
--hidden-import=requests \
--hidden-import=tqdm \
main.py

echo "[4/5] Montando estrutura AppDir..."
mkdir -p AppDir/usr/bin
cp -r "dist/${APP_NAME}"/* AppDir/usr/bin/

if [ -f "recursos/app_icon.png" ]; then
cp "recursos/app_icon.png" "AppDir/${APP_NAME}.png"
else
cp "icon.ico" "AppDir/${APP_NAME}.png"
fi

cat > "AppDir/${APP_NAME}.desktop" <<DESKTOP_EOF
[Desktop Entry]
Type=Application
Name=AutoTEC Plus v4.0
Exec=AppRun
Icon=${APP_NAME}
Categories=System;
Terminal=true
DESKTOP_EOF

cat > AppDir/AppRun <<'RUN_EOF'
#!/usr/bin/env bash
HERE="$(dirname "$(readlink -f "${0}")")"
if [ -z "$APPIMAGE_EXTRACT_AND_RUN" ]; then
export APPIMAGE_EXTRACT_AND_RUN=1
exec "${APPIMAGE:-${HERE}/AppRun}" "$@"
fi
exec "${HERE}/usr/bin/AutoTEC_Plus_v4" "$@"
RUN_EOF

chmod -R a+rX AppDir
chmod 0755 AppDir/AppRun "AppDir/usr/bin/${APP_NAME}"

echo "[5/5] Empacotando ${APP_NAME}-x86_64.AppImage..."
if [ ! -f "appimagetool-x86_64.AppImage" ]; then
wget -q --show-progress -O appimagetool-x86_64.AppImage \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
chmod +x appimagetool-x86_64.AppImage
fi

ARCH=x86_64 ./appimagetool-x86_64.AppImage AppDir "${APP_NAME}-x86_64.AppImage"
chmod +x "${APP_NAME}-x86_64.AppImage"

echo ""
echo "✓ CONCLUIDO! Arquivo portatil gerado:"
echo "  ${SCRIPT_DIR}/${APP_NAME}-x86_64.AppImage"
