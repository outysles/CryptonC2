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

# Guvenlik duvarinda beacon/dosya portlarini ac (aktif ise)
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "active"; then
    echo "[*] ufw uzerinden 8443 ve 8080 aciliyor..."
    ufw allow 8443/tcp >/dev/null 2>&1
    ufw allow 8080/tcp >/dev/null 2>&1
fi

# Eski sonuc klasorlerini hazirla
mkdir -p files received payloads

echo
echo -e "${BOLD}[âœ“] Kurulum tamamlandi!${NC}"
echo "    openssl : $(command -v openssl || echo 'BULUNAMADI')"
echo
echo "[*] CryptonC2 baslatiliyor..."
echo "    - Panel acilinca 'SUNUCUYU BASLAT'a bas"
echo "    - Payload Uretici sekmesinden makro dokuman uret"
python3 "$(dirname "$0")/crypton_c2.py"
