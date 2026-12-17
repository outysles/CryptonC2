# CryptonC2 🔮

**Komuta ve kontrol (C2) çerçevesi + AV dostu makro doküman üretici** — Crypton araç ailesinden.

Kali üzerinde operator paneli çalışır; hedef Windows makineye Word / Excel / PowerPoint makro dokümanıyla sızarsın. İmplant HTTPS beacon ile geri bağlanır: komut, ekran görüntüsü, dosya, keylogger, kalıcılık.

![CryptonC2](assets/readme-banner.svg)

<p align="left">
  <img alt="platform" src="https://img.shields.io/badge/operator-Kali%20Linux-A855F7?style=flat-square&labelColor=121014" />
  <img alt="target" src="https://img.shields.io/badge/target-Windows-C4B5FD?style=flat-square&labelColor=121014" />
  <img alt="payload" src="https://img.shields.io/badge/payload-DOC%20%2F%20XLS%20%2F%20PPT-E4E4E7?style=flat-square&labelColor=121014" />
  <img alt="beacon" src="https://img.shields.io/badge/beacon-HTTPS%208443-A1A1AA?style=flat-square&labelColor=121014" />
</p>

## Ne işe yarar?

Yetkili sızma testlerinde “makro açıldı → implant geldi → panelden komut” zincirini uçtan uca göstermek için.

CRYPTON C2; doküman üretimini, HTTPS beacon’ı ve koyu operator arayüzünü tek pakette birleştirir. CamExp / EvilTwin ile aynı aile temasına oturur.

## Nasıl çalışır?

```
[Kali: crypton_c2.py]                [Hedef Windows VM]
  Operator paneli                       1) Makro doküman açılır
  ├─ HTTPS beacon (8443)   ◄──────────  2) VBA → gizli PowerShell
  ├─ HTTP dosya servisi    ◄──────────  3) implant iner, çalışır
  ├─ Payload Üretici                    4) implant beacon atmaya başlar
  └─ Komutlar: exec, PS, ekran          5) Panelden komut / veri / keylog
     görüntüsü, dosya, keylogger,
     kalıcılık (HKCU Run)
```

## Özellikler

- **Makro doküman üretici** — tek tıkla `.docm` / `.xlsm` / `.pptm`; VBA, C2 adresini doküman özelliğinden okur; imza kelimeleri runtime’da `StrReverse` ile çevrilir; WScript.Shell ile penceresiz launcher
- **Implant** — saf Python (Windows), harici kütüphane yok: komut, ekran görüntüsü, dosya çek/gönder, `ctypes` keylogger, HKCU Run kalıcılığı
- **Beacon** — HTTPS + self-signed TLS; tarayıcı trafiğine benzer görünüm
- **Operator paneli** — canlı implant tablosu, komut satırı, çıktı geçmişi, keylogger, loglar
- **VirusTotal** — üretilen dokümanı VT’ye yükleyip motor sonuçlarını panelde göster (`vt_key.txt` gerekir, repoya dahil değil)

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
3. İmplant `%APPDATA%\CryptonSvc\svchost32.py` konumuna iner, sessizce beacon atmaya başlar

## Komutlar (panelde)

| Komut / kontrol | İşlev |
|---|---|
| `dir`, `whoami`, … | cmd komutu |
| `PS> Get-Process` | PowerShell |
| `download C:\path\file.txt` | hedeften dosya çek (`received/`) |
| 📸 | ekran görüntüsü |
| ⌨ | keylogger başlat / durdur |
| 🔒 | kalıcılık (HKCU Run) |
| 📤 | C2’den hedefe dosya gönder |

## Dosyalar

| Dosya | Amaç |
|---|---|
| `crypton_c2.py` | Sunucu + operator paneli |
| `crypton_implant.py` | Windows implant (C2 dağıtırken IP gömer) |
| `docgen.py` | Makro doküman üretici (stdlib) |
| `templates/*` | VBA gömülü Office şablonları |
| `macro_vba.bas` | VBA kaynağı |
| `build_templates.ps1` | Şablonları Office COM ile yeniden üretir |
| `install.sh` | Kali hızlı kurulum |

## Not

Yalnızca kendi makinelerinde / iznin olan ortamlarda test için kullan. Macro tabanlı dağıtım eğitim ve demo amaçlıdır.
