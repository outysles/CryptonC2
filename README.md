# CryptonC2 🔮

**Komuta ve Kontrol (C2) çerçevesi + AV dostu makro doküman üretici** — Crypton araç ailesinden. Kali Linux üzerinde çalışır, hedef Windows makineye makro doküman (Word/Excel/PowerPoint) ile sızar.

![preview](ui_preview.jpeg)

## Nasıl çalışır?

```
[Kali: crypton_c2.py]                [Hedef Windows VM]
  Operator paneli                       1) Makro doküman açılır
  ├─ HTTPS beacon (8443)   ◄──────────  2) VBA → gizli PowerShell
  ├─ HTTP dosya servisi    ◄──────────  3) implant.py iner, çalışır
  ├─ Payload Üretici                    4) implant beacon atmaya başlar
  └─ Komutlar: exec, PS, ekran          5) Panelden komut / veri / keylog
     görüntüsü, dosya, keylogger,
     kalıcılık (HKCU Run)
```

## Özellikler
- **Makro doküman üretici**: tek tıkla .docm/.xlsm/.pptm üretir; VBA makrosu C2 adresini dokümanın özel özelliğinden okur, gizli PowerShell ile implant'ı indirip çalıştırır ve kalıcılık kurar. `powershell`/`hidden` gibi imza kelimeleri runtime'da ters çevrilir (StrReverse), gömülü launcher WScript.Shell ile penceresiz çalışır.
- **Implant**: saf Python (Windows), harici kütüphane yok — komut çalıştırma, ekran görüntüsü, dosya çekme/gönderme, `ctypes` tabanlı keylogger, kayıt defteri kalıcılığı.
- **Beacon**: HTTPS + self-signed TLS (doğrulama yok), normal tarayıcı trafiği gibi görünür.
- **Operator paneli**: canlı implant tablosu, komut satırı, çıktı paneli, keylogger kayıtları, loglar — CamExp/EvilTwin ile aynı koyu tema.
- **VirusTotal entegrasyonu**: üretilen dokümanı VT'ye yükleyip motor sonuçlarını panelde gösterir (`vt_key.txt` gerekir, repoya dahil değildir).

## Kurulum (Kali)
```bash
git clone https://github.com/outysles/CryptonC2.git
cd CryptonC2
sudo bash install.sh
```
Panelden **▶ SUNUCUYU BAŞLAT** → **Payload Üretici** sekmesinden doküman üret.

## Hedefte (Windows)
1. Python 3 kurulu olmalı (`pythonw` yolu otomatik bulunur)
2. Makro dokümanı aç → makroları etkinleştir
3. İmplant `%APPDATA%\CryptonSvc\svchost32.py`'ye iner, sessizce beacon atmaya başlar

## Komutlar (panelde)
| Komut | İşlev |
|---|---|
| `dir`, `whoami`, ... | cmd komutu çalıştır |
| `PS> Get-Process` | PowerShell komutu |
| `download C:\path\file.txt` | hedeften dosya çek (→ `received/`) |
| 📸 butonu | ekran görüntüsü al |
| ⌨ butonları | keylogger başlat/durdur (→ Keylogger sekmesi) |
| 🔒 butonu | kalıcılık kur (HKCU Run) |
| 📤 butonu | C2'den hedefe dosya gönder |

## Dosyalar
| Dosya | Amaç |
|---|---|
| `crypton_c2.py` | Sunucu + operator paneli |
| `crypton_implant.py` | Windows implant (C2 dağıtırken IP gömer) |
| `docgen.py` | Makro doküman üretici (saf stdlib) |
| `templates/*.docm|.xlsm|.pptm` | Gerçek VBA gömülü Office şablonları |
| `macro_vba.bas` | VBA kaynağı (şablon üretiminde kullanılır) |
| `build_templates.ps1` | Şablonları Office COM ile yeniden üretir |
| `install.sh` | Kali hızlı kurulum |

⚠ **Uyarı:** Yalnızca kendi makinelerinizde/izniniz olan ortamlarda test için kullanın. Macro tabanlı dağıtım eğitim ve demo amaçlıdır.
