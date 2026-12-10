set -eu
action="$1"
pm=''
for p in apt-get pacman dnf zypper flatpak; do if command -v "$p" >/dev/null 2>&1; then pm="$p"; break; fi; done
[ -n "$pm" ] || { echo "Gerenciador de pacotes indisponivel"; exit 1; }
case "$action" in
 preflight) df -h / ;;
 atualizar_sistema)
 case "$pm" in
 apt-get) apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y full-upgrade ;;
 pacman) pacman -Syu --noconfirm ;;
 dnf) dnf upgrade --refresh -y ;;
 zypper) zypper --non-interactive update ;;
 flatpak) flatpak update -y ;;
 esac
 if [ "$pm" != flatpak ] && command -v flatpak >/dev/null 2>&1; then flatpak update -y; fi ;;
 install-*)
 app=$(printf '%s' "$action" | cut -c9-)
 case "$app" in
 chrome) if command -v flatpak >/dev/null; then flatpak install -y flathub com.google.Chrome; elif [ "$pm" = apt-get ]; then f=$(mktemp --suffix=.deb); trap 'rm -f "$f"' EXIT; wget -q -O "$f" https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb; apt-get install -y "$f"; else echo "Chrome requer Flatpak ou APT"; exit 1; fi; exit 0 ;;
 reader) pkg=evince; flat=org.gnome.Evince ;;
 firefox) pkg=firefox; flat=org.mozilla.firefox ;;
 winrar) pkg=unrar; flat= ;;
 vlc) pkg=vlc; flat=org.videolan.VLC ;;
 office) pkg=libreoffice; flat=org.libreoffice.LibreOffice; [ "$pm" != pacman ] || pkg=libreoffice-fresh; echo "Instalando LibreOffice (equivalente Linux)" ;;
 *) exit 1 ;;
 esac
 case "$pm" in
 apt-get) DEBIAN_FRONTEND=noninteractive apt-get install -y "$pkg" ;;
 pacman) pacman -S --needed --noconfirm "$pkg" ;;
 dnf) dnf install -y "$pkg" ;;
 zypper) zypper --non-interactive install "$pkg" ;;
 flatpak) [ -n "$flat" ] && flatpak install -y flathub "$flat" ;;
 esac ;;
 *) echo "Acao exclusiva do Windows"; exit 1 ;;
esac
