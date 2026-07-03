#!/usr/bin/env python3
"""
Prysm — YouTube MP3/MP4 Downloader
UI/UX Pro Max • Design System Edition
"""

import sys, os, json, threading, shutil, time, io, re, urllib.request, math
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, asdict, field
from typing import Optional, List, Dict, Tuple, Callable
from concurrent.futures import ThreadPoolExecutor

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk, ImageOps, ImageFilter, ImageFont
import pystray
from yt_dlp import YoutubeDL

DND_AVAILABLE = False
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND_AVAILABLE = True
except Exception:
    pass

# ──────────────────────────────────────────────────────────────────────────────
# DESIGN SYSTEM
# ──────────────────────────────────────────────────────────────────────────────

class DS:
    BG_DEEP      = "#030305"
    BG_BASE      = "#08080c"
    BG_ELEVATED  = "#0c0c14"
    SURFACE      = "#111118"
    SURFACE_HOVER = "#1a1a24"
    CARD         = "#14141e"
    CARD_HOVER   = "#1e1e2a"
    CARD_GLASS   = "#0e0e18"
    A1           = "#5c6bc0"
    A1_HOVER     = "#4a56a8"
    A1_LIGHT     = "#7c8ce0"
    A2           = "#06b6d4"
    A2_HOVER     = "#0891b2"
    GREEN        = "#10b981"
    RED          = "#ef4444"
    AMBER        = "#f59e0b"
    TXT          = "#f1f5f9"
    TXT_MUTED    = "#94a3b8"
    TXT_DIM      = "#475569"
    TXT_INVERSE  = "#0a0a0c"
    BORDER       = "#2a2a35"
    BORDER_GLOW  = "#3a3280"
    BORDER_FOCUS = "#5c6bc0"
    S1=4; S2=8; S3=12; S4=16; S5=20
    S6=24; S7=32; S8=40; S9=48; S10=64
    R_SM=6; R_MD=10; R_LG=14; R_XL=20; R_FULL=999
    FONT = ("Segoe UI Variable Display", "Segoe UI", "sans-serif")
    FONT_MONO = ("Cascadia Code", "Consolas", "monospace")

# ──────────────────────────────────────────────────────────────────────────────
# DATA CLASSES
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class DownloadItem:
    url: str
    title: str = "Aguardando..."
    status: str = "pending"
    progress: float = 0.0
    speed: str = "0.0 MB/s"
    eta: str = "00:00"
    downloaded_size: str = "0.0 MB"
    total_size: str = "0.0 MB"
    format_type: str = "MP3"
    quality: str = "320"
    is_playlist: bool = False
    error_msg: str = ""
    filename: str = ""
    thumbnail_url: str = ""
    duration: str = ""
    channel: str = ""
    added_at: str = field(default_factory=lambda: datetime.now().isoformat())
    completed_at: str = ""
    estimated_size_mb: float = 0.0

@dataclass
class AppSettings:
    output_folder: str = str(Path.home() / "Music" / "Prysm")
    default_format: str = "MP3"
    default_quality: str = "320"
    max_concurrent: int = 2
    auto_start_queue: bool = True
    close_to_tray: bool = True
    show_notifications: bool = True
    embed_thumbnail: bool = True
    embed_metadata: bool = True
    window_geometry: str = "1100x740"
    speed_limit_kbps: int = 0
    last_search_query: str = ""


def fmt_duration(s):
    if not s: return "00:00"
    h, r = divmod(int(s), 3600); m, s2 = divmod(r, 60)
    return f"{h}:{m:02d}:{s2:02d}" if h else f"{m}:{s2:02d}"

def fmt_number(n):
    if n >= 1_000_000: return f"{n/1_000_000:.1f}M"
    if n >= 1_000: return f"{n/1_000:.1f}K"
    return str(n)

def est_size(dur_s, fmt, qual):
    if fmt == "MP3":
        kbps = {"128":128,"192":192,"256":256,"320":320}.get(qual,192)
        return (kbps*dur_s)/8/1024*1.05
    mb_m = {"480p":1.5,"720p":3.5,"1080p":8.0}.get(qual,3.5)
    return mb_m*(dur_s/60)*1.1


# ──────────────────────────────────────────────────────────────────────────────
# SETTINGS
# ──────────────────────────────────────────────────────────────────────────────

class SettingsManager:
    def __init__(self):
        self.cdir = Path.home()/".prysm"; self.cdir.mkdir(exist_ok=True)
        self.cfg = self.cdir/"settings.json"
        self.hfile = self.cdir/"history.json"
        self.settings = self._load()
        self.history: List[dict] = self._load_history()
    def _load(self) -> AppSettings:
        if self.cfg.exists():
            try: return AppSettings(**json.loads(self.cfg.read_text(encoding="utf-8")))
            except: pass
        return AppSettings()
    def save(self):
        self.cfg.write_text(json.dumps(asdict(self.settings), indent=2, ensure_ascii=False), encoding="utf-8")
    def _load_history(self) -> List[dict]:
        if self.hfile.exists():
            try: return json.loads(self.hfile.read_text(encoding="utf-8"))
            except: pass
        return []
    def save_history(self):
        self.hfile.write_text(json.dumps(self.history, indent=2, ensure_ascii=False), encoding="utf-8")
    def add_history(self, item: DownloadItem):
        d = asdict(item)
        self.history = [h for h in self.history if h.get("url")!=item.url]
        self.history.insert(0, d)
        self.history = self.history[:200]
        self.save_history()
    def clear_history(self):
        self.history.clear(); self.save_history()


# ──────────────────────────────────────────────────────────────────────────────
# WINDOW + TRAY
# ──────────────────────────────────────────────────────────────────────────────

if DND_AVAILABLE:
    class BaseWin(ctk.CTk, TkinterDnD.Tk):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.TkdndVersion = TkinterDnD.TkdndVersion
else:
    class BaseWin(ctk.CTk):
        pass

class Tray:
    def __init__(self, app):
        self.app = app; self.icon = None; self.running = False
    def _img(self):
        im = Image.new("RGBA", (64,64), (0,0,0,0)); d = ImageDraw.Draw(im)
        ac = DS.A1; d.ellipse([14,34,28,48],fill=ac); d.ellipse([34,24,48,38],fill=ac)
        d.rectangle([22,14,28,38],fill=ac); d.rectangle([42,4,48,28],fill=ac)
        d.polygon([(28,14),(48,4),(48,10),(28,20)],fill=ac); return im
    def start(self):
        if self.running: return
        m = pystray.Menu(pystray.MenuItem("Abrir", self.app.show_window, default=True),
                         pystray.Menu.SEPARATOR,
                         pystray.MenuItem("Sair", self.app.quit_app))
        self.icon = pystray.Icon("prysm", self._img(), "Prysm", m)
        self.running = True; threading.Thread(target=self.icon.run, daemon=True).start()
    def stop(self):
        if self.icon: self.icon.stop(); self.running = False
    def notify(self, t, m):
        if self.icon and self.app.sm.settings.show_notifications:
            try: self.icon.notify(m, t)
            except: pass


# ──────────────────────────────────────────────────────────────────────────────
# THUMBNAIL CACHE
# ──────────────────────────────────────────────────────────────────────────────

class TCache:
    def __init__(self, sz=80):
        self.cache: Dict[str,ctk.CTkImage] = {}; self.sz = sz
    def get(self, url):
        if url in self.cache: return self.cache[url]
        try:
            data = urllib.request.urlopen(url, timeout=3).read()
            im = Image.open(io.BytesIO(data))
            im = ImageOps.fit(im, (self.sz,self.sz), Image.LANCZOS)
            m = Image.new("L", (self.sz,self.sz), 0)
            ImageDraw.Draw(m).rounded_rectangle([0,0,self.sz-1,self.sz-1], radius=8, fill=255)
            r = Image.new("RGBA", (self.sz,self.sz), (0,0,0,0))
            r.paste(im, (0,0), m)
            ctk_img = ctk.CTkImage(light_image=r, dark_image=r, size=(self.sz,self.sz))
            self.cache[url] = ctk_img
            if len(self.cache) > 100:
                del self.cache[next(iter(self.cache))]
            return ctk_img
        except: return None
    def fetch(self, url, cb):
        threading.Thread(target=lambda: self._fetch(url, cb), daemon=True).start()
    def _fetch(self, url, cb):
        i = self.get(url)
        if i and cb:
            try: cb(i)
            except: pass

tcache = TCache()


# ──────────────────────────────────────────────────────────────────────────────
# DOWNLOAD WORKER
# ──────────────────────────────────────────────────────────────────────────────

class DWorker:
    def __init__(self, s, item, on_prog, on_log, on_done):
        self.s=s; self.item=item; self.on_prog=on_prog; self.on_log=on_log; self.on_done=on_done
        self.cancelled=False; self._ydl=None
    def cancel(self):
        self.cancelled=True; self.item.status="cancelled"; self.item.error_msg="Cancelado"; self.on_prog(self.item)
    def _hook(self, d):
        if self.cancelled: raise Exception("Cancelado")
        if d["status"]=="downloading":
            self.item.status="downloading"
            if "info_dict" in d and self.item.title=="Aguardando...":
                i=d["info_dict"]; self.item.title=i.get("title",self.item.title)
                self.item.channel=i.get("channel",i.get("uploader",""))
                self.item.duration=fmt_duration(i.get("duration",0))
                self.item.thumbnail_url=i.get("thumbnail","")
            dl=d.get("downloaded_bytes",0); tt=d.get("total_bytes")or d.get("total_bytes_estimate",0)
            if tt>0:
                self.item.progress=(dl/tt)*100
                self.item.downloaded_size=f"{dl/1024/1024:.1f}MB"
                self.item.total_size=f"{tt/1024/1024:.1f}MB"
            sp=d.get("speed")
            if sp: self.item.speed=f"{sp/1024/1024:.1f}MB/s" if sp>1024*1024 else f"{sp/1024:.0f}KB/s"
            eta=d.get("eta")
            if eta is not None: self.item.eta=f"{eta//60:02d}:{eta%60:02d}"
            self.on_prog(self.item)
        elif d["status"]=="finished":
            self.item.status="converting"; self.item.progress=95; self.item.speed="—"; self.item.eta="Convertendo..."
            self.on_prog(self.item)
    def run(self):
        od=Path(self.s.output_folder).expanduser().resolve(); od.mkdir(parents=True,exist_ok=True)
        if self.item.format_type=="MP3":
            pp=[{"key":"FFmpegExtractAudio","preferredcodec":"mp3","preferredquality":self.item.quality}]
            if self.s.embed_thumbnail: pp.append({"key":"EmbedThumbnail"})
            if self.s.embed_metadata: pp.append({"key":"FFmpegMetadata"})
            opts={"format":"bestaudio/best","outtmpl":str(od/"%(title)s.%(ext)s"),
                  "postprocessors":pp,"writethumbnail":self.s.embed_thumbnail,
                  "quiet":True,"no_warnings":True,"ignoreerrors":True,
                  "noplaylist":not self.item.is_playlist,"progress_hooks":[self._hook]}
        else:
            qm={"1080p":"bestvideo[height<=1080]+bestaudio/best[height<=1080]",
                "720p":"bestvideo[height<=720]+bestaudio/best[height<=720]",
                "480p":"bestvideo[height<=480]+bestaudio/best[height<=480]"}
            opts={"format":qm.get(self.item.quality,"bestvideo+bestaudio/best"),
                  "outtmpl":str(od/"%(title)s.%(ext)s"),"merge_output_format":"mp4",
                  "quiet":True,"no_warnings":True,"ignoreerrors":True,
                  "noplaylist":not self.item.is_playlist,"progress_hooks":[self._hook]}
        if self.s.speed_limit_kbps>0: opts["ratelimit"]=self.s.speed_limit_kbps*1024
        try:
            self.on_log(f"Download: {self.item.url}")
            with YoutubeDL(opts) as ydl:
                self._ydl=ydl
                inf=ydl.extract_info(self.item.url,download=False)
                if inf:
                    self.item.title=inf.get("title",self.item.title)
                    self.item.channel=inf.get("channel",inf.get("uploader",""))
                    self.item.duration=fmt_duration(inf.get("duration",0))
                    self.item.thumbnail_url=inf.get("thumbnail","")
                    self.item.estimated_size_mb=est_size(inf.get("duration",0),self.item.format_type,self.item.quality)
                    self.on_prog(self.item)
                ydl.download([self.item.url])
            if not self.cancelled:
                self.item.status="done"; self.item.progress=100
                self.item.completed_at=datetime.now().isoformat()
                self.on_prog(self.item); self.on_done(self.item,True)
                self.on_log(f"\u2705 {self.item.title}")
        except Exception as e:
            if not self.cancelled:
                self.item.status="error"; self.item.error_msg=str(e)
                self.on_prog(self.item); self.on_done(self.item,False,str(e))
                self.on_log(f"\u274c Erro: {e}")


# ──────────────────────────────────────────────────────────────────────────────
# QUEUE
# ──────────────────────────────────────────────────────────────────────────────

class QM:
    def __init__(self, s, on_prog, on_log, on_done):
        self.s=s; self.on_prog=on_prog; self.on_log=on_log; self.on_done=on_done
        self.queue:List[DownloadItem]=[]; self.workers:Dict[str,DWorker]={}
        self.pool=ThreadPoolExecutor(max_workers=self.s.max_concurrent); self.paused=False
    def add(self, item):
        self.queue.append(item); self.on_prog(item)
        if self.s.auto_start_queue and not self.paused: self._next()
    def _next(self):
        if self.paused: return
        ac=sum(1 for w in self.workers.values() if w.item.status in ("downloading","converting"))
        while ac<self.s.max_concurrent:
            ni=next((it for it in self.queue if it.status=="pending"),None)
            if not ni: break
            ni.status="downloading"; self.on_prog(ni)
            w=DWorker(self.s,ni,self.on_prog,self.on_log,self._done)
            self.workers[ni.url]=w; self.pool.submit(w.run); ac+=1
    def _done(self, item, ok, err=""):
        if item.url in self.workers: del self.workers[item.url]
        self.on_done(item,ok,err); self._next()
    def pause(self):
        self.paused=True; self.on_log("\u23f8\ufe0f Pausado")
        for u,w in list(self.workers.items()): w.cancel(); w.item.status="pending"; w.item.progress=0; self.on_prog(w.item)
        self.workers.clear()
    def resume(self):
        self.paused=False; self.on_log("\u25b6\ufe0f Retomado"); self._next()
    def remove(self, item):
        if item.url in self.workers: self.workers[item.url].cancel(); del self.workers[item.url]
        else: item.status="cancelled"; item.error_msg="Cancelado"; self.on_prog(item)
        if item in self.queue: self.queue.remove(item)
        self._next()
    def clear_done(self):
        self.queue=[it for it in self.queue if it.status not in ("done","error","cancelled")]
    @property
    def active_c(self): return sum(1 for w in self.workers.values() if w.item.status in ("downloading","converting"))
    @property
    def pending_c(self): return sum(1 for it in self.queue if it.status=="pending")
    @property
    def done_c(self): return sum(1 for it in self.queue if it.status=="done")


# ═════════════════════════════════════════════════════════════════════════════
# APPLICATION
# ═════════════════════════════════════════════════════════════════════════════

class App(BaseWin):
    def __init__(self):
        super().__init__()
        self.sm = SettingsManager()
        self.s = self.sm.settings
        self.title("Prysm")
        self.geometry(self.s.window_geometry)
        self.minsize(1100, 740)
        self.configure(fg_color=DS.BG_DEEP)
        self.dnd = False
        if DND_AVAILABLE:
            try: self.drop_target_register(DND_FILES); self.dnd_bind("<<Drop>>", self._on_drop); self.dnd = True
            except: pass
        self.qm = QM(self.s, self._on_prog, self._on_log, self._on_done)
        self.tray = Tray(self)
        self.url_v = ctk.StringVar()
        self.fmt_v = ctk.StringVar(value="MP3 (\u00c1udio)")
        self.qual_v = ctk.StringVar(value=self.s.default_quality)
        self.pl_v = ctk.BooleanVar(value=False)
        self.srch_v = ctk.StringVar(value=self.s.last_search_query)
        self.tab = "dashboard"
        self._last_clip = ""
        self._preview_data = None
        self._build_bg()
        self._build_sidebar()
        self._build_views()
        self._select("dashboard")
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._clip_monitor()
        self._session_start = datetime.now()

    # ──────────────────────────── BACKGROUND ────────────────────────────────

    def _build_bg(self):
        self._bg_label = ctk.CTkLabel(self, text="", fg_color="transparent")
        self._bg_label.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._update_bg(max(self.winfo_width(),1200), max(self.winfo_height(),800))
        self.bind("<Configure>", self._on_resize)
    def _update_bg(self, w, h):
        im = Image.new("RGBA", (w, h))
        for y in range(h):
            t = y / h
            r = int(3*(1-t) + 8*t)
            g = int(3*(1-t) + 8*t)
            b = int(8*(1-t) + 18*t)
            for x in range(w):
                im.putpixel((x, y), (r, g, b, 255))
        ctk_img = ctk.CTkImage(light_image=im, dark_image=im, size=(w, h))
        self._bg_label.configure(image=ctk_img)
    def _on_resize(self, e):
        if e.widget is self:
            w = max(e.width, 500); h = max(e.height, 400)
            self._update_bg(w, h)

    # ──────────────────────────── SIDEBAR ───────────────────────────────────

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=DS.BG_ELEVATED, border_width=0)
        sb.pack(side="left", fill="y"); sb.pack_propagate(False)
        self.sb = sb
        bf = ctk.CTkFrame(sb, fg_color="transparent")
        bf.pack(fill="x", padx=DS.S5, pady=(DS.S8, DS.S7))
        ctk.CTkLabel(bf, text="\u25c7\n\n", font=(DS.FONT[0], 24, "bold"),
                     text_color=DS.A1).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(bf, text="PRYSM", font=(DS.FONT[0], 16, "bold"),
                     text_color=DS.TXT, justify="left").pack(side="left")
        sep = ctk.CTkFrame(sb, height=1, fg_color=DS.BORDER)
        sep.pack(fill="x", padx=DS.S4)
        self.navs = {}
        items = [
            ("dashboard", "\u00a4 Dashboard", lambda: self._select("dashboard")),
            ("search",    "\u2315 Pesquisar",  lambda: self._select("search")),
            ("queue",     "\u25f7 Fila Ativa", lambda: self._select("queue")),
            ("history",   "\u25f7 Hist\u00f3rico",  lambda: self._select("history")),
            ("stats",     "\u2261 Estat\u00edsticas", lambda: self._select("stats")),
            ("settings",  "\u2699 Configurar", lambda: self._select("settings")),
            ("logs",      "\u25a4 Console",    lambda: self._select("logs")),
        ]
        for key, text, cmd in items:
            f = ctk.CTkFrame(sb, fg_color="transparent", height=36)
            f.pack(fill="x", padx=DS.S2, pady=2); f.pack_propagate(False)
            ind = ctk.CTkFrame(f, width=3, corner_radius=2, fg_color=DS.A1)
            ind.pack(side="left", padx=(4, 8), pady=8); ind.pack_forget()
            btn = ctk.CTkButton(f, text=text, height=36, font=(DS.FONT[0], 12, "bold"),
                                anchor="w", fg_color="transparent", text_color=DS.TXT_MUTED,
                                hover_color=DS.SURFACE_HOVER, corner_radius=8, command=cmd)
            btn.pack(side="left", fill="x", expand=True)
            self.navs[key] = (f, btn, ind)
        ctk.CTkLabel(sb, text="", fg_color="transparent").pack(fill="both", expand=True)
        stf = ctk.CTkFrame(sb, fg_color=DS.SURFACE, corner_radius=14)
        stf.pack(fill="x", padx=DS.S4, pady=(0, DS.S4), ipady=4)
        self.st_lbl = ctk.CTkLabel(stf, text="\u25cb Pronto", font=(DS.FONT[0], 10, "bold"),
                                   text_color=DS.TXT_MUTED)
        self.st_lbl.pack(anchor="w", padx=14, pady=(10, 4))
        self.st_bar = ctk.CTkProgressBar(stf, height=3, progress_color=DS.A1,
                                         fg_color=DS.SURFACE_HOVER, corner_radius=2)
        self.st_bar.pack(fill="x", padx=14, pady=(0, 10)); self.st_bar.set(0)
        ctk.CTkButton(sb, text="\U0001f4c2 Abrir Pasta", height=32,
                      font=(DS.FONT[0], 11, "bold"), fg_color=DS.SURFACE,
                      hover_color=DS.SURFACE_HOVER, text_color=DS.TXT,
                      corner_radius=10, command=self._open_dir
                      ).pack(fill="x", padx=DS.S4, pady=(0, DS.S4))

    # ──────────────────────────── VIEWS ─────────────────────────────────────

    def _build_views(self):
        self.cf = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.cf.pack(side="right", fill="both", expand=True, padx=28, pady=28)
        self.views = {k: ctk.CTkFrame(self.cf, fg_color="transparent")
                      for k in ["dashboard","search","queue","history","stats","settings","logs"]}
        self._build_dash(); self._build_search(); self._build_queue()
        self._build_hist(); self._build_stats(); self._build_settings(); self._build_logs()

    def _select(self, key):
        self.tab = key
        for k, v in self.views.items(): v.pack_forget()
        self.views[key].pack(fill="both", expand=True)
        for k, (f, btn, ind) in self.navs.items():
            if k == key:
                btn.configure(fg_color=DS.SURFACE_HOVER, text_color=DS.TXT)
                ind.pack(side="left", padx=(4, 8), pady=8)
            else:
                btn.configure(fg_color="transparent", text_color=DS.TXT_MUTED)
                ind.pack_forget()

    # ──────────────────────────── DASHBOARD ─────────────────────────────────

    def _build_dash(self):
        v = self.views["dashboard"]
        c = ctk.CTkFrame(v, fg_color=DS.CARD, corner_radius=DS.R_XL, border_width=1, border_color=DS.BORDER)
        c.pack(fill="x", pady=(0, DS.S4))
        ctk.CTkLabel(c, text="Prysm", font=(DS.FONT[0], 22, "bold"),
                     text_color=DS.TXT).pack(anchor="w", padx=DS.S6, pady=(DS.S6, 2))
        ctk.CTkLabel(c, text="\u00c1udio MP3 \u00b7 V\u00eddeo MP4 \u00b7 Playlists \u00b7 Pesquisa Integrada",
                     font=(DS.FONT[0], 11), text_color=DS.TXT_MUTED
                     ).pack(anchor="w", padx=DS.S6, pady=(0, DS.S5))
        ic = ctk.CTkFrame(v, fg_color=DS.CARD, corner_radius=DS.R_XL, border_width=1, border_color=DS.BORDER)
        ic.pack(fill="x")
        ctk.CTkLabel(ic, text="URL do YouTube", font=(DS.FONT[0], 11, "bold"),
                     text_color=DS.TXT_MUTED).pack(anchor="w", padx=DS.S6, pady=(DS.S5, DS.S2))
        row = ctk.CTkFrame(ic, fg_color="transparent")
        row.pack(fill="x", padx=DS.S6, pady=(0, DS.S3))
        self.url_e = ctk.CTkEntry(row, textvariable=self.url_v,
                                   placeholder_text="https://youtube.com/watch?v=...",
                                   height=46, font=(DS.FONT[0], 13),
                                   fg_color=DS.BG_ELEVATED, border_color=DS.BORDER,
                                   corner_radius=DS.R_LG)
        self.url_e.pack(side="left", fill="x", expand=True, padx=(0, DS.S3))
        self.url_e.bind("<KeyRelease>", self._url_key)
        ctk.CTkButton(row, text="\u25b6 Baixar", height=46, width=150,
                      font=(DS.FONT[0], 12, "bold"), fg_color=DS.A1,
                      hover_color=DS.A1_HOVER, corner_radius=DS.R_LG,
                      command=self._add).pack(side="right")
        opts = ctk.CTkFrame(ic, fg_color="transparent")
        opts.pack(fill="x", padx=DS.S6, pady=(0, DS.S5))
        ctk.CTkLabel(opts, text="Formato", font=(DS.FONT[0], 10, "bold"),
                     text_color=DS.TXT_DIM).pack(side="left", padx=(0, DS.S2))
        ctk.CTkOptionMenu(opts, variable=self.fmt_v,
                          values=["MP3 (\u00c1udio)", "MP4 (V\u00eddeo)"], width=140, height=28,
                          fg_color=DS.BG_ELEVATED, button_color=DS.A1,
                          dropdown_fg_color=DS.CARD, dropdown_hover_color=DS.SURFACE_HOVER,
                          font=(DS.FONT[0], 11, "bold"),
                          command=self._fmt_chg).pack(side="left", padx=(0, DS.S5))
        ctk.CTkLabel(opts, text="Qualidade", font=(DS.FONT[0], 10, "bold"),
                     text_color=DS.TXT_DIM).pack(side="left", padx=(0, DS.S2))
        self.qmnu = ctk.CTkOptionMenu(opts, variable=self.qual_v,
                                       values=["320","256","192","128"], width=90, height=28,
                                       fg_color=DS.BG_ELEVATED, button_color=DS.A1,
                                       dropdown_fg_color=DS.CARD, dropdown_hover_color=DS.SURFACE_HOVER,
                                       font=(DS.FONT[0], 11, "bold"))
        self.qmnu.pack(side="left", padx=(0, DS.S5))
        ctk.CTkCheckBox(opts, text="Playlist", variable=self.pl_v,
                        font=(DS.FONT[0], 10, "bold"), text_color=DS.TXT_MUTED,
                        checkbox_width=16, checkbox_height=16, border_color=DS.TXT_DIM,
                        fg_color=DS.A1, hover_color=DS.A1_HOVER
                        ).pack(side="left")
        self.toast = ctk.CTkFrame(v, fg_color="#141428", corner_radius=14,
                                  border_width=1, border_color="#2a2a50")
        self.toast_lbl = ctk.CTkLabel(self.toast, text="\U0001f4cb Link copiado detectado",
                                      font=(DS.FONT[0], 11, "bold"), text_color="#a5b4fc")
        self.toast_lbl.pack(side="left", padx=DS.S5, pady=10)
        ctk.CTkButton(self.toast, text="Colar", width=70, height=26,
                      font=(DS.FONT[0], 10, "bold"), fg_color="#3730a3",
                      hover_color="#312e81", corner_radius=DS.R_SM,
                      command=self._colar_clip).pack(side="right", padx=DS.S3)
        self.pc = ctk.CTkFrame(v, fg_color=DS.CARD, corner_radius=14,
                               border_width=1, border_color=DS.BORDER)
        self.pc_i = ctk.CTkFrame(self.pc, fg_color="transparent")
        self.pc_i.pack(fill="x", padx=DS.S5, pady=DS.S4)
        self.pc_t = ctk.CTkLabel(self.pc_i, text="", font=(DS.FONT[0], 12, "bold"),
                                 text_color=DS.TXT, anchor="w", justify="left")
        self.pc_t.pack(side="left", fill="x", expand=True)
        self.pc_m = ctk.CTkLabel(self.pc, text="", font=(DS.FONT[0], 10),
                                 text_color=DS.TXT_MUTED)
        self.pc_m.pack(anchor="w", padx=DS.S5, pady=(0, DS.S3))
        if self.dnd:
            dz = ctk.CTkFrame(v, fg_color="transparent", border_width=1,
                              border_color=DS.BORDER, corner_radius=20)
            dz.pack(fill="both", expand=True, pady=DS.S4)
            ctk.CTkLabel(dz, text="\U0001f4e5 Solte URLs ou arquivos .txt aqui",
                         font=(DS.FONT[0], 12, "bold"), text_color=DS.TXT_DIM).pack(expand=True)

    def _fmt_chg(self, c):
        if "MP3" in c:
            self.qmnu.configure(values=["320","256","192","128"]); self.qual_v.set("320")
        else:
            self.qmnu.configure(values=["1080p","720p","480p"]); self.qual_v.set("1080p")
    def _url_key(self, e):
        u = self.url_v.get().strip()
        if u and ("youtube.com/" in u or "youtu.be/" in u):
            self.after(600, self._fetch_preview)
        else:
            self.pc.pack_forget()
    def _fetch_preview(self):
        u = self.url_v.get().strip()
        if not u: return
        def f():
            try:
                with YoutubeDL({"quiet":True,"no_warnings":True,"noplaylist":True}) as ydl:
                    i = ydl.extract_info(u, download=False)
                if i:
                    t=i.get("title",""); d=fmt_duration(i.get("duration",0))
                    c=i.get("channel",i.get("uploader","")); th=i.get("thumbnail") or (i.get("thumbnails") or [{}])[0].get("url","")
                    v=fmt_number(i.get("view_count",0))
                    ft="MP3" if "MP3" in self.fmt_v.get() else "MP4"
                    q=self.qual_v.get()
                    es=est_size(i.get("duration",0),ft,q)
                    self.after(0, lambda: self._show_preview(t,d,c,v,th,ft,q,es))
            except: pass
        threading.Thread(target=f, daemon=True).start()
    def _show_preview(self, t, d, ch, v, th, ft, q, es):
        ell = '\u2026'
        self.pc_t.configure(text=f"\u25b6 {t[:60]}{ell if len(t)>60 else ''}")
        self.pc_m.configure(text=f"\U0001f4fa {ch}  \u00b7  \u23f1 {d}  \u00b7  \U0001f441 {v} views  \u00b7  \U0001f4e6 {ft} {q} ~{es:.1f}MB")
        if th:
            tcache.fetch(th, lambda img: self.pc_t.configure(image=img, compound="left", padx=10))
        self.pc.pack(fill="x", pady=DS.S4, before=self.toast if self.toast.winfo_ismapped() else None)

    # ──────────────────────────── SEARCH ────────────────────────────────────

    def _build_search(self):
        v = self.views["search"]
        h = ctk.CTkFrame(v, fg_color=DS.CARD, corner_radius=20, border_width=1, border_color=DS.BORDER)
        h.pack(fill="x", pady=(0, DS.S4))
        r = ctk.CTkFrame(h, fg_color="transparent")
        r.pack(fill="x", padx=DS.S5, pady=DS.S4)
        self.srch_e = ctk.CTkEntry(r, textvariable=self.srch_v,
                                    placeholder_text="Pesquisar no YouTube...",
                                    height=42, font=(DS.FONT[0], 13),
                                    fg_color=DS.BG_ELEVATED, border_color=DS.BORDER,
                                    corner_radius=14)
        self.srch_e.pack(side="left", fill="x", expand=True, padx=(0, DS.S3))
        self.srch_e.bind("<Return>", lambda e: self._do_search())
        ctk.CTkButton(r, text="\u2315 Buscar", height=42, width=120,
                     font=(DS.FONT[0], 12, "bold"), fg_color=DS.A1,
                     hover_color=DS.A1_HOVER, corner_radius=14,
                     command=self._do_search).pack(side="right")
        self.sr = ctk.CTkScrollableFrame(v, fg_color="transparent", corner_radius=0)
        self.sr.pack(fill="both", expand=True)

    def _do_search(self):
        q = self.srch_v.get().strip()
        if not q: return
        self.s.last_search_query = q; self.sm.save()
        for w in self.sr.winfo_children(): w.destroy()
        ld = ctk.CTkLabel(self.sr, text="\u2315 Buscando...", font=(DS.FONT[0], 13, "bold"),
                          text_color=DS.TXT_MUTED)
        ld.pack(pady=40)
        def s():
            try:
                ydl = YoutubeDL({"quiet":True,"no_warnings":True,"extract_flat":True,"ignoreerrors":True})
                r = ydl.extract_info(f"ytsearch10:{q}", download=False)
                e = r.get("entries",[])
                self.after(0, lambda: self._show_results(e, ld))
            except Exception as ex:
                self._on_log(f"Erro na busca: {ex}")
                self.after(0, lambda: ld.configure(text=f"\u274c {ex}"))
        threading.Thread(target=s, daemon=True).start()

    def _show_results(self, entries, ld):
        if ld: ld.destroy()
        if not entries:
            ctk.CTkLabel(self.sr, text="Nenhum resultado.", font=(DS.FONT[0], 13),
                        text_color=DS.TXT_MUTED).pack(pady=40); return
        for e in entries:
            if not e or not e.get("id"): continue
            self._result_card(e)

    def _result_card(self, e):
        c = ctk.CTkFrame(self.sr, fg_color=DS.CARD, corner_radius=14,
                         border_width=1, border_color=DS.BORDER)
        c.pack(fill="x", pady=4)
        c.configure(cursor="hand2")
        def oe(_): c.configure(fg_color=DS.CARD_HOVER)
        def ol(_): c.configure(fg_color=DS.CARD)
        c.bind("<Enter>", oe); c.bind("<Leave>", ol)
        th = e.get("thumbnail") or (e.get("thumbnails") or [{}])[0].get("url",""); ti = e.get("title",""); du = fmt_duration(e.get("duration",0))
        ch = e.get("channel",e.get("uploader","")); vi = fmt_number(e.get("view_count",0))
        url = f"https://youtube.com/watch?v={e['id']}"
        ti_ = ctk.CTkLabel(c, text="\u25b6", font=(DS.FONT[0], 20), width=60)
        ti_.pack(side="left", padx=DS.S3, pady=10)
        if th: tcache.fetch(th, lambda img, l=ti_: l.configure(image=img, text=""))
        inf = ctk.CTkFrame(c, fg_color="transparent")
        inf.pack(side="left", fill="both", expand=True, pady=8)
        ctk.CTkLabel(inf, text=ti[:70]+"\u2026" if len(ti)>70 else ti,
                    font=(DS.FONT[0], 12, "bold"), text_color=DS.TXT,
                    anchor="w", justify="left").pack(fill="x")
        ctk.CTkLabel(inf, text=f"\U0001f4fa {ch}  \u00b7  \u23f1 {du}  \u00b7  \U0001f441 {vi}",
                    font=(DS.FONT[0], 10), text_color=DS.TXT_MUTED).pack(anchor="w", pady=(2,0))
        ac = ctk.CTkFrame(c, fg_color="transparent")
        ac.pack(side="right", padx=DS.S3)
        def dl(fmt):
            self.url_v.set(url)
            self.fmt_v.set(f"MP3 (\u00c1udio)" if fmt=="MP3" else "MP4 (V\u00eddeo)")
            self._fmt_chg(self.fmt_v.get())
            self.qual_v.set("320" if fmt=="MP3" else "1080p")
            self._add()
        ctk.CTkButton(ac, text="MP3", width=54, height=28,
                     font=(DS.FONT[0], 10, "bold"), fg_color="#5b21b6",
                     hover_color="#4c1d95", corner_radius=6,
                     command=lambda: dl("MP3")).pack(side="left", padx=2)
        ctk.CTkButton(ac, text="MP4", width=54, height=28,
                     font=(DS.FONT[0], 10, "bold"), fg_color="#1d4ed8",
                     hover_color="#1e40af", corner_radius=6,
                     command=lambda: dl("MP4")).pack(side="left", padx=2)

    # ──────────────────────────── QUEUE ─────────────────────────────────────

    def _build_queue(self):
        v = self.views["queue"]
        h = ctk.CTkFrame(v, fg_color="transparent")
        h.pack(fill="x", pady=(0, DS.S4))
        self.qt = ctk.CTkLabel(h, text="Fila  \u00b7  0", font=(DS.FONT[0], 18, "bold"),
                               text_color=DS.TXT); self.qt.pack(side="left")
        cf = ctk.CTkFrame(h, fg_color="transparent"); cf.pack(side="right")
        self.pb = ctk.CTkButton(cf, text="\u23f8 Pausar", width=100, height=30,
                                font=(DS.FONT[0], 11, "bold"), fg_color=DS.SURFACE,
                                hover_color=DS.SURFACE_HOVER, corner_radius=DS.R_MD,
                                command=self._tog)
        self.pb.pack(side="left", padx=3)
        ctk.CTkButton(cf, text="Limpar", width=90, height=30,
                     font=(DS.FONT[0], 11, "bold"), fg_color="transparent",
                     border_width=1, border_color=DS.BORDER, corner_radius=DS.R_MD,
                     hover_color=DS.SURFACE_HOVER, command=self._clr_done
                     ).pack(side="left", padx=3)
        self.qs = ctk.CTkScrollableFrame(v, fg_color="transparent", corner_radius=0)
        self.qs.pack(fill="both", expand=True)
        self.qc: Dict[str,list] = {}

    def _bq_card(self, it):
        c = ctk.CTkFrame(self.qs, fg_color=DS.CARD, corner_radius=14,
                         border_width=1, border_color=DS.BORDER, height=90)
        c.pack(fill="x", pady=4); c.pack_propagate(False)
        ik = "\u266b" if it.format_type=="MP3" else "\u25b6"
        ctk.CTkLabel(c, text=ik, font=(DS.FONT[0], 20), width=40).pack(side="left", padx=DS.S3)
        i = ctk.CTkFrame(c, fg_color="transparent")
        i.pack(side="left", fill="both", expand=True, padx=6, pady=8)
        t = ctk.CTkLabel(i, text=it.title, font=(DS.FONT[0], 12, "bold"),
                         text_color=DS.TXT, anchor="w", justify="left"); t.pack(fill="x")
        pb = ctk.CTkProgressBar(i, height=4, progress_color=DS.A1,
                                fg_color=DS.SURFACE_HOVER, corner_radius=2)
        pb.pack(fill="x", pady=5); pb.set(0)
        s = ctk.CTkLabel(i, text="Aguardando", font=(DS.FONT[0], 10, "bold"),
                         text_color=DS.TXT_MUTED); s.pack(side="left")
        sp = ctk.CTkLabel(i, text=f"{it.format_type} ({it.quality})",
                         font=(DS.FONT[0], 10), text_color=DS.TXT_MUTED); sp.pack(side="right")
        a = ctk.CTkFrame(c, fg_color="transparent"); a.pack(side="right", padx=DS.S3)
        ctk.CTkButton(a, text="\u2715", width=28, height=28, corner_radius=14,
                     fg_color="transparent", hover_color=DS.SURFACE_HOVER,
                     text_color=DS.RED, font=(DS.FONT[0], 11, "bold"),
                     command=lambda u=it.url: self._rm(u)).pack(side="right")
        self.qc[it.url] = [c, t, pb, s, sp]

    def _uq(self, it):
        if it.url not in self.qc: self._bq_card(it)
        c, t, pb, s, sp = self.qc[it.url]
        t.configure(text=it.title); pb.set(it.progress/100)
        sty = {
            "pending": ("Aguardando", DS.TXT_MUTED, DS.A1),
            "downloading": (f"\u23ec {it.speed}  \u00b7  ETA {it.eta}  \u00b7  {it.downloaded_size}/{it.total_size}", DS.A1, DS.A1),
            "converting": ("\U0001f504 Convertendo", DS.AMBER, DS.AMBER),
            "done": ("\u2705 Conclu\u00eddo", DS.GREEN, DS.GREEN),
            "error": (f"\u274c {it.error_msg[:35]}", DS.RED, DS.RED),
            "cancelled": ("\u26d4 Cancelado", DS.TXT_DIM, DS.TXT_DIM),
        }
        tx, tc, bc = sty.get(it.status, ("", DS.TXT_MUTED, DS.A1))
        s.configure(text=tx, text_color=tc); pb.configure(progress_color=bc)
        if it.status=="done": sp.configure(text=f"{it.format_type}  \u00b7  {it.downloaded_size}")

    def _rm(self, url):
        for it in self.qm.queue:
            if it.url==url: self.qm.remove(it); break
        if url in self.qc:
            for w in self.qc[url]:
                try: w.destroy()
                except: pass
            del self.qc[url]
        self._upd_status()

    # ──────────────────────────── HISTORY ───────────────────────────────────

    def _build_hist(self):
        v = self.views["history"]
        h = ctk.CTkFrame(v, fg_color="transparent")
        h.pack(fill="x", pady=(0, DS.S4))
        ctk.CTkLabel(h, text="Hist\u00f3rico", font=(DS.FONT[0], 18, "bold"),
                    text_color=DS.TXT).pack(side="left")
        ctk.CTkButton(h, text="Limpar", width=90, height=30,
                     font=(DS.FONT[0], 11, "bold"), fg_color=DS.RED,
                     hover_color="#dc2626", corner_radius=DS.R_MD,
                     command=self._clr_hist).pack(side="right")
        self.hs = ctk.CTkScrollableFrame(v, fg_color="transparent", corner_radius=0)
        self.hs.pack(fill="both", expand=True)

    def _rend_hist(self):
        for w in self.hs.winfo_children(): w.destroy()
        h = self.sm.history
        if not h:
            ctk.CTkLabel(self.hs, text="Nenhum download ainda.", font=(DS.FONT[0], 13),
                        text_color=DS.TXT_MUTED).pack(pady=80); return
        for it in h:
            c = ctk.CTkFrame(self.hs, fg_color=DS.CARD, corner_radius=14,
                            border_width=1, border_color=DS.BORDER, height=65)
            c.pack(fill="x", pady=4); c.pack_propagate(False)
            ft = it.get("format_type","MP3"); ik = "\u266b" if ft=="MP3" else "\u25b6"
            ctk.CTkLabel(c, text=ik, font=(DS.FONT[0], 16), width=35).pack(side="left", padx=DS.S3)
            inf = ctk.CTkFrame(c, fg_color="transparent")
            inf.pack(side="left", fill="both", expand=True, pady=6)
            ctk.CTkLabel(inf, text=it.get("title","")[:60], font=(DS.FONT[0], 11, "bold"),
                        text_color=DS.TXT, anchor="w", justify="left").pack(fill="x")
            ct = it.get("completed_at","")
            try: dt = datetime.fromisoformat(ct).strftime("%d/%m/%Y %H:%M")
            except: dt = "Recentemente"
            ctk.CTkLabel(inf, text=f"{ft} ({it.get('quality')})  \u00b7  {dt}",
                        font=(DS.FONT[0], 10), text_color=DS.TXT_MUTED).pack(anchor="w")
            ctk.CTkButton(c, text="Copiar", width=70, height=26,
                         font=(DS.FONT[0], 10, "bold"), fg_color=DS.SURFACE,
                         hover_color=DS.SURFACE_HOVER, corner_radius=6,
                         command=lambda u=it.get("url",""): self._cp(u)
                        ).pack(side="right", padx=DS.S3)

    # ──────────────────────────── STATS ─────────────────────────────────────

    def _build_stats(self):
        v = self.views["stats"]
        ctk.CTkLabel(v, text="Estat\u00edsticas", font=(DS.FONT[0], 18, "bold"),
                    text_color=DS.TXT).pack(anchor="w", pady=(0, DS.S5))
        sc = ctk.CTkScrollableFrame(v, fg_color="transparent", corner_radius=0)
        sc.pack(fill="both", expand=True)
        self.scards = {}
        for key, icon, label in [
            ("total","\U0001f4e5","Total Downloads"), ("gb","\U0001f4be","Espa\u00e7o Total"),
            ("mp3","\u266b","MP3"), ("mp4","\u25b6","MP4"), ("sesh","\u23f1","Sess\u00e3o")
        ]:
            c = ctk.CTkFrame(sc, fg_color=DS.CARD, corner_radius=14,
                            border_width=1, border_color=DS.BORDER)
            c.pack(fill="x", pady=4, ipady=6)
            r = ctk.CTkFrame(c, fg_color="transparent")
            r.pack(fill="x", padx=DS.S5, pady=10)
            ctk.CTkLabel(r, text=icon, font=(DS.FONT[0], 16)).pack(side="left", padx=(0,10))
            ctk.CTkLabel(r, text=label, font=(DS.FONT[0], 12, "bold"),
                        text_color=DS.TXT).pack(side="left")
            vv = ctk.CTkLabel(r, text="\u2014", font=(DS.FONT[0], 18, "bold"),
                             text_color=DS.A1); vv.pack(side="right")
            self.scards[key] = vv

    def _ref_stats(self):
        h = self.sm.history; t = len(h)
        m3 = sum(1 for x in h if x.get("format_type")=="MP3")
        m4 = t - m3
        tm = 0
        for it in h:
            try:
                d = 180
                if it.get("duration"):
                    p = it["duration"].split(":")
                    d = int(p[0])*3600+int(p[1])*60+int(p[2]) if len(p)==3 else int(p[0])*60+int(p[1]) if len(p)==2 else 180
                tm += est_size(d, it.get("format_type","MP3"), it.get("quality","320"))
            except: tm+=3
        ss=(datetime.now()-self._session_start).total_seconds()
        hh, mm = int(ss//3600), int((ss%3600)//60)
        up = {"total":str(t), "gb":f"{tm/1024:.1f}GB" if tm>1024 else f"{tm:.0f}MB",
              "mp3":f"{round(m3/t*100) if t else 0}%", "mp4":f"{round(m4/t*100) if t else 0}%",
              "sesh":f"{hh}h{mm}min" if hh else f"{mm}min"}
        for k, v in up.items():
            if k in self.scards: self.scards[k].configure(text=v)

    # ──────────────────────────── SETTINGS ──────────────────────────────────

    def _build_settings(self):
        v = self.views["settings"]
        ctk.CTkLabel(v, text="Configura\u00e7\u00f5es", font=(DS.FONT[0], 18, "bold"),
                    text_color=DS.TXT).pack(anchor="w", pady=(0, DS.S5))
        sc = ctk.CTkScrollableFrame(v, fg_color="transparent", corner_radius=0)
        sc.pack(fill="both", expand=True)

        c1 = ctk.CTkFrame(sc, fg_color=DS.CARD, corner_radius=14, border_width=1, border_color=DS.BORDER)
        c1.pack(fill="x", pady=4, ipady=8)
        ctk.CTkLabel(c1, text="Limite de Velocidade", font=(DS.FONT[0], 12, "bold"),
                    text_color=DS.TXT).pack(anchor="w", padx=DS.S5, pady=(12, 6))
        sf = ctk.CTkFrame(c1, fg_color="transparent"); sf.pack(fill="x", padx=DS.S5)
        self.sv = ctk.StringVar(value=str(self.s.speed_limit_kbps))
        for vv, lbl in [("0","\u221e Ilimitado"),("1024","1 MB/s"),("2048","2 MB/s"),("5120","5 MB/s")]:
            ctk.CTkRadioButton(sf, text=lbl, variable=self.sv, value=vv,
                              font=(DS.FONT[0], 11), text_color=DS.TXT_MUTED,
                              fg_color=DS.A1, border_color=DS.TXT_DIM,
                              command=self._spd_chg).pack(side="left", padx=(0,12))

        c2 = ctk.CTkFrame(sc, fg_color=DS.CARD, corner_radius=14, border_width=1, border_color=DS.BORDER)
        c2.pack(fill="x", pady=4, ipady=8)
        ctk.CTkLabel(c2, text="Pasta de Destino", font=(DS.FONT[0], 12, "bold"),
                    text_color=DS.TXT).pack(anchor="w", padx=DS.S5, pady=(12, 6))
        fr = ctk.CTkFrame(c2, fg_color="transparent"); fr.pack(fill="x", padx=DS.S5)
        self.dl = ctk.CTkLabel(fr, text=self.s.output_folder, font=(DS.FONT[0], 11),
                               text_color=DS.TXT_MUTED, anchor="w")
        self.dl.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(fr, text="Procurar", width=100, height=28,
                     font=(DS.FONT[0], 11, "bold"), fg_color=DS.A1,
                     hover_color=DS.A1_HOVER, corner_radius=6,
                     command=self._pick_f).pack(side="right")

        c3 = ctk.CTkFrame(sc, fg_color=DS.CARD, corner_radius=14, border_width=1, border_color=DS.BORDER)
        c3.pack(fill="x", pady=4, ipady=8)
        ctk.CTkLabel(c3, text="Performance", font=(DS.FONT[0], 12, "bold"),
                    text_color=DS.TXT).pack(anchor="w", padx=DS.S5, pady=(12, 6))
        cr = ctk.CTkFrame(c3, fg_color="transparent"); cr.pack(fill="x", padx=DS.S5)
        ctk.CTkLabel(cr, text="Downloads simult\u00e2neos:", font=(DS.FONT[0], 11),
                    text_color=DS.TXT_MUTED).pack(side="left")
        self.cn = ctk.CTkOptionMenu(cr, values=["1","2","3","4"], width=70,
                                    fg_color=DS.BG_ELEVATED, button_color=DS.A1,
                                    dropdown_fg_color=DS.CARD, command=self._conc_chg)
        self.cn.pack(side="right"); self.cn.set(str(self.s.max_concurrent))

        c4 = ctk.CTkFrame(sc, fg_color=DS.CARD, corner_radius=14, border_width=1, border_color=DS.BORDER)
        c4.pack(fill="x", pady=4, ipady=8)
        ctk.CTkLabel(c4, text="Prefer\u00eancias", font=(DS.FONT[0], 12, "bold"),
                    text_color=DS.TXT).pack(anchor="w", padx=DS.S5, pady=(12, 6))
        self.togs = {}
        for key, desc in [("auto_start_queue","Iniciar automaticamente"),
                          ("embed_thumbnail","Inserir capa no MP3"),
                          ("embed_metadata","Tags ID3 autom\u00e1ticas"),
                          ("close_to_tray","Fechar \u2192 bandeja"),
                          ("show_notifications","Notifica\u00e7\u00f5es")]:
            vv = ctk.CTkCheckBox(c4, text=desc, font=(DS.FONT[0], 11),
                                 text_color=DS.TXT_MUTED, checkbox_width=18, checkbox_height=18,
                                 border_color=DS.TXT_DIM, fg_color=DS.A1, hover_color=DS.A1_HOVER,
                                 command=lambda k=key: self._tog_bool(k))
            vv.pack(anchor="w", padx=DS.S5, pady=3)
            self.togs[key] = vv
        self._sync_togs()

    def _sync_togs(self):
        for k, w in self.togs.items():
            try:
                if getattr(self.s, k): w.select()
                else: w.deselect()
            except: pass
    def _spd_chg(self):
        v = int(self.sv.get()); self.s.speed_limit_kbps = v; self.sm.save()
    def _conc_chg(self, v):
        self.s.max_concurrent = int(v); self.qm.s.max_concurrent = int(v); self.sm.save()
    def _tog_bool(self, k):
        setattr(self.s, k, not getattr(self.s, k)); self.sm.save()
    def _pick_f(self):
        f = ctk.filedialog.askdirectory(initialdir=self.s.output_folder)
        if f: self.s.output_folder = str(Path(f).resolve()); self.dl.configure(text=self.s.output_folder); self.sm.save()

    # ──────────────────────────── LOGS ──────────────────────────────────────

    def _build_logs(self):
        v = self.views["logs"]
        h = ctk.CTkFrame(v, fg_color="transparent")
        h.pack(fill="x", pady=(0, DS.S4))
        ctk.CTkLabel(h, text="Console", font=(DS.FONT[0], 18, "bold"),
                    text_color=DS.TXT).pack(side="left")
        ctk.CTkButton(h, text="Limpar", width=90, height=30,
                     font=(DS.FONT[0], 11, "bold"), fg_color=DS.SURFACE,
                     hover_color=DS.SURFACE_HOVER, corner_radius=DS.R_MD,
                     command=self._clr_log).pack(side="right")
        self.lb = ctk.CTkTextbox(v, font=(DS.FONT_MONO[0], 10), fg_color=DS.BG_ELEVATED,
                                 border_color=DS.BORDER, border_width=1, corner_radius=14,
                                 text_color=DS.TXT_MUTED)
        self.lb.pack(fill="both", expand=True)
        self.lb.configure(state="disabled")

    def _on_log(self, msg):
        self.lb.configure(state="normal")
        ts = datetime.now().strftime("%H:%M")
        self.lb.insert("end", f"[{ts}] {msg}\n"); self.lb.see("end")
        self.lb.configure(state="disabled")

    def _clr_log(self):
        self.lb.configure(state="normal"); self.lb.delete("1.0","end"); self.lb.configure(state="disabled")

    # ──────────────────────────── CALLBACKS ─────────────────────────────────

    def _add(self):
        u = self.url_v.get().strip()
        if not u: return
        f = "MP3" if "MP3" in self.fmt_v.get() else "MP4"
        it = DownloadItem(url=u, format_type=f, quality=self.qual_v.get(), is_playlist=self.pl_v.get())
        self.url_v.set(""); self.pc.pack_forget()
        self.qm.add(it); self._upd_status(); self._select("queue")

    def _on_prog(self, it):
        self.after(0, lambda: self._uq(it)); self.after(0, self._upd_status)

    def _on_done(self, it, ok, err=""):
        self.sm.add_history(it)
        if ok: self.tray.notify("Conclu\u00eddo", it.title)
        else: self.tray.notify("Erro", err[:50])
        self.after(0, self._upd_status)

    def _upd_status(self):
        t = len(self.qm.queue); a = self.qm.active_c; d = self.qm.done_c
        self.qt.configure(text=f"Fila  \u00b7  {t}")
        if a>0:
            self.st_lbl.configure(text=f"\u25cf Baixando ({a})", text_color=DS.A1)
            self.st_bar.set(d/t if t else 0); self.st_bar.configure(progress_color=DS.A1)
        else:
            self.st_lbl.configure(text="\u25cb Pronto", text_color=DS.TXT_MUTED)
            self.st_bar.set(1 if t and d==t else 0)
            self.st_bar.configure(progress_color=DS.GREEN if t and d==t else DS.A1)

    def _tog(self):
        if self.qm.paused: self.qm.resume(); self.pb.configure(text="\u23f8 Pausar")
        else: self.qm.pause(); self.pb.configure(text="\u25b6 Retomar")

    def _clr_done(self):
        urls = [u for u in self.qc if any(it.status in ("done","error","cancelled") for it in self.qm.queue if it.url==u)]
        for u in urls:
            for w in self.qc[u]:
                try: w.destroy()
                except: pass
            del self.qc[u]
        self.qm.clear_done(); self._upd_status()

    def _clr_hist(self):
        self.sm.clear_history(); self._rend_hist(); self._on_log("Hist\u00f3rico limpo")

    def _on_drop(self, e):
        d = e.data
        if d.startswith("{") and d.endswith("}"): d = d[1:-1]
        items = d.split()
        f = "MP3" if "MP3" in self.fmt_v.get() else "MP4"
        for l in items:
            l = l.strip()
            if l.startswith("http"):
                self.qm.add(DownloadItem(url=l, format_type=f, quality=self.qual_v.get()))
            elif l.endswith(".txt") and os.path.exists(l):
                try:
                    with open(l, "r", encoding="utf-8") as fl:
                        for ln in fl:
                            ll = ln.strip()
                            if ll.startswith("http"):
                                self.qm.add(DownloadItem(url=ll, format_type=f, quality=self.qual_v.get()))
                except Exception as ex: self._on_log(f"Erro: {ex}")
        self._upd_status(); self._select("queue")

    def _cp(self, txt):
        self.clipboard_clear(); self.clipboard_append(txt)

    def _clip_monitor(self):
        def c():
            while True:
                try:
                    t = self.clipboard_get().strip()
                    if ("youtube.com/" in t or "youtu.be/" in t) and t != self._last_clip:
                        self._last_clip = t
                        self.after(0, self._show_toast)
                except: pass
                time.sleep(1.5)
        threading.Thread(target=c, daemon=True).start()

    def _show_toast(self):
        self.toast.pack(fill="x", pady=DS.S4)
        self.toast_lbl.configure(text=f"\U0001f4cb {self._last_clip[:50]}\u2026")

    def _colar_clip(self):
        self.url_v.set(self._last_clip); self.toast.pack_forget()

    def _open_dir(self):
        p = Path(self.s.output_folder).expanduser().resolve(); p.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32": os.startfile(p)
        elif sys.platform == "darwin": os.system(f"open '{p}'")
        else: os.system(f"xdg-open '{p}'")

    def _close(self):
        if self.s.close_to_tray: self.withdraw(); self.tray.start()
        else: self.quit_app()

    def show_window(self):
        self.after(0, self.deiconify); self.after(0, self.focus_force); self.tray.stop()

    def quit_app(self):
        self.s.window_geometry = self.geometry(); self.sm.save(); self.tray.stop()
        self.quit(); sys.exit(0)


if __name__ == "__main__":
    if not shutil.which("ffmpeg"):
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk(); r.withdraw()
        messagebox.showerror("FFmpeg Ausente", "Instale: winget install ffmpeg")
        sys.exit(1)
    App().mainloop()
