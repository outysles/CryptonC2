#!/bin/bash
# =====================================================
#  CryptonC2 - Kali Linux Hizli Kurulum
#  Kullanim:  sudo bash install.sh
# =====================================================

BOLD='\033[1;32m'
NC='\033[0m'

echo -e "${BOLD}"
cat << 'EOF'
  ____ ____ ____ ____ ____ ____ ____ ____
 ||C |||R |||Y |||P |||T |||O |||N |||C2||
 ||__|||__|||__|||__|||__|||__|||__|||__||
 |/__\|/__\|/__\|/__\|/__\|/__\|/__\|/__\|
     Command & Control - Installer
EOF
echo -e "${NC}"

if [ "$(id -u)" -ne 0 ]; then
    echo "[!] Bu betik root yetkisi ister: sudo bash install.sh"
    exit 1
fi

echo "[*] Paket listesi guncelleniyor..."
apt-get update -qq

echo "[*] Gerekli paketler kuruluyor: openssl, python3-tk"
apt-get install -y openssl python3-tk

# cloudflared (uzaktan erisim tuneli) - GitHub'dan indir
CF=/usr/local/bin/cloudflared
if [ ! -x "$CF" ]; then
    echo "[*] cloudflared indiriliyor..."
    ARCH=$(uname -m)
    case "$ARCH" in
        x86_64|amd64) CF_URL="cloudflared-linux-amd64" ;;
        aarch64|arm64) CF_URL="cloudflared-linux-arm64" ;;
        *) CF_URL="cloudflared-linux-amd64" ;;
    esac
    curl -fsSL -o "$CF" "https://github.com/cloudflare/cloudflared/releases/latest/download/$CF_URL" \
        && chmod +x "$CF" && echo "[âœ“] cloudflared kuruldu: $CF" \
        || echo "[!] cloudflared indirilemedi (arac yoksa kendisi tekrar dener)"
fi

# Guvenlik duvarinda beacon/dosya portlarini ac (aktif ise)
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "active"; then
    echo "[*] ufw uzerinden 8443 ve 8080 aciliyor..."
    ufw allow 8443/tcp >/dev/null 2>&1
    ufw allow 8080/tcp >/dev/null 2>&1
fi

# Eski sonuc klasorlerini hazirla
mkdir -p files received payloads

echo
echo -e "${BOLD}[Ã¢Å“â€œ] Kurulum tamamlandi!${NC}"
echo "    openssl : $(command -v openssl || echo 'BULUNAMADI')"
echo
echo "[*] CryptonC2 baslatiliyor..."
echo "    - Panel acilinca 'SUNUCUYU BASLAT'a bas"
echo "    - Payload Uretici sekmesinden makro dokuman uret"
python3 "$(dirname "$0")/crypton_c2.py"
