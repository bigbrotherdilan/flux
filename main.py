"""
main.py — FluxDown: Universal Video Downloader with multi-URL, playlist,
concurrent downloads, pause/resume, individual progress tracking, and tabbed UI.
Supports YouTube, TikTok, Instagram, Twitter/X, Facebook, Vimeo, Reddit, and 1800+ sites via yt-dlp.
"""
import customtkinter as ctk
import threading, os, io, requests, time, re
from tkinter import filedialog, messagebox
from PIL import Image

from downloader import (
    fetch_video_info, download_video, download_thumbnail, format_bytes,
    format_speed, format_eta, set_cookies_file, get_cookies_file,
    auto_extract_cookies, load_cookies_from_settings,
    save_cookies_to_settings, SITE_PATTERNS
)
import settings_manager
import history

# ─── Load Settings ──────────────────────────────────────────────────────────
settings = settings_manager.load_settings()
ctk.set_appearance_mode(settings.get("theme", "dark"))
ctk.set_default_color_theme("blue")

# ─── Color Palette ──────────────────────────────────────────────────────────
BG_DARK = "#0d0f1a" if settings.get("theme") == "dark" else "#f0f0f5"
BG_CARD = "#161929" if settings.get("theme") == "dark" else "#ffffff"
BG_INPUT = "#1c2038" if settings.get("theme") == "dark" else "#e2e2e9"
ACCENT = settings.get("accent_color", "#6c5ce7")
ACCENT_HOVER = "#8577ed"
ACCENT_GREEN = "#00cec9"
TEXT_PRIMARY = "#f0f0f5" if settings.get("theme") == "dark" else "#1a1a2e"
TEXT_SECONDARY = "#8a8fa8" if settings.get("theme") == "dark" else "#5a5a7a"
BORDER_COLOR = "#2a2e45" if settings.get("theme") == "dark" else "#d0d0db"
ERROR_RED = "#ff6b6b"
SUCCESS_GREEN = "#2ecc71"
WARN_YELLOW = "#fdcb6e"


class FetchedVideoCard(ctk.CTkFrame):
    """Card for a fetched video — shows info, quality picker, download button."""
    def __init__(self, master, info, on_download, **kw):
        super().__init__(master, fg_color=BG_CARD, corner_radius=10,
                         border_width=1, border_color=BORDER_COLOR, **kw)
        self.info = info
        self.on_download = on_download
        self._fmt_map = {}
        self.selected_format = None
        
        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x")

        self.thumb_lbl = ctk.CTkLabel(top, text="🎬", width=80, height=45)
        self.thumb_lbl.pack(side="left", padx=(0, 10))

        det = ctk.CTkFrame(top, fg_color="transparent")
        det.pack(side="left", fill="x", expand=True)
        t = info["title"]
        prefix = "📂 " if info.get("is_playlist") else ""
        ctk.CTkLabel(det, text=f"{prefix}{t[:50]}{'…' if len(t)>50 else ''}",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=TEXT_PRIMARY, anchor="w").pack(anchor="w")
        
        site = info.get("site", "Unknown")
        meta = f"🌐 {site}  •  🎬 {info.get('channel','?')}"
        if info.get("is_playlist"):
            meta += f"  •  📂 {info.get('entry_count',0)} videos"
        elif info.get("duration"):
            m, s = divmod(info["duration"], 60)
            meta += f"  •  ⏱ {m:02d}:{s:02d}"
        ctk.CTkLabel(det, text=meta, font=ctk.CTkFont(size=10),
                     text_color=TEXT_SECONDARY, anchor="w").pack(anchor="w")

        self.dl_btn = ctk.CTkButton(top, text="⬇", width=38, height=38,
            font=ctk.CTkFont(size=15), fg_color=ACCENT,
            hover_color=ACCENT_HOVER, corner_radius=8, command=self._click_dl)
        self.dl_btn.pack(side="right", padx=(6, 0))

        # Quality selector
        labels = []
        for f in info.get("formats", []):
            if f["type"] == "audio":
                lb = "🎵 Audio Only (MP3)"
            elif f["type"] == "thumbnail":
                lb = "🖼 Thumbnail Only (JPG)"
            else:
                sz = format_bytes(f["filesize"]) if f.get("filesize") else ""
                lb = f"🎥 {f.get('resolution', 'Unknown')} — {f.get('ext', 'mp4').upper()}"
                if sz and sz != "Unknown": lb += f" (~{sz})"
            labels.append(lb)
            self._fmt_map[lb] = f
            
        self.quality_var = ctk.StringVar(value=labels[0] if labels else "")
        if labels: self.selected_format = self._fmt_map[labels[0]]
        
        if labels:
            ctk.CTkOptionMenu(inner, variable=self.quality_var, values=labels,
                font=ctk.CTkFont(size=11), height=28, fg_color=BG_INPUT,
                button_color=ACCENT, button_hover_color=ACCENT_HOVER,
                dropdown_fg_color=BG_CARD, dropdown_hover_color=ACCENT,
                corner_radius=6, command=self._qchange).pack(fill="x", pady=(8, 0))
            
        self._load_thumb(info.get("thumbnail", ""))

    def _qchange(self, c): 
        self.selected_format = self._fmt_map.get(c)
        
    def _click_dl(self):
        if self.selected_format:
            self.dl_btn.configure(state="disabled", text="✓", fg_color=SUCCESS_GREEN)
            self.on_download(self.info, self.selected_format, self.quality_var.get())
            
    def _load_thumb(self, url):
        if not url: return
        def _t():
            try:
                r = requests.get(url, timeout=10)
                pil = Image.open(io.BytesIO(r.content)).resize((80, 45), Image.LANCZOS)
                img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(80, 45))
                self.after(0, lambda: self.thumb_lbl.configure(image=img, text=""))
                self._ref = img
            except: pass
        threading.Thread(target=_t, daemon=True).start()


class DownloadItemCard(ctk.CTkFrame):
    """Progress card for one download with pause/resume."""
    def __init__(self, master, title, quality_label, **kw):
        super().__init__(master, fg_color=BG_CARD, corner_radius=10,
                         border_width=1, border_color=BORDER_COLOR, **kw)
        self.paused = False
        self.pause_event = threading.Event()
        self.pause_event.set()
        self.done = False

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text=f"📥 {title[:42]}{'…' if len(title)>42 else ''}",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=TEXT_PRIMARY,
            anchor="w").pack(side="left", fill="x", expand=True)

        self.pause_btn = ctk.CTkButton(top, text="⏸", width=30, height=26,
            font=ctk.CTkFont(size=12), fg_color=BG_INPUT,
            hover_color=BORDER_COLOR, corner_radius=6, command=self._toggle_pause)
        self.pause_btn.pack(side="right", padx=(4, 0))
        ctk.CTkLabel(top, text=quality_label, font=ctk.CTkFont(size=9),
                     text_color=TEXT_SECONDARY).pack(side="right")

        self.pbar = ctk.CTkProgressBar(inner, height=10, corner_radius=5,
            fg_color=BG_INPUT, progress_color=ACCENT)
        self.pbar.pack(fill="x", pady=(8, 4))
        self.pbar.set(0)

        stats = ctk.CTkFrame(inner, fg_color="transparent")
        stats.pack(fill="x")
        self.pct_lbl = ctk.CTkLabel(stats, text="0%", font=ctk.CTkFont(size=12, weight="bold"), text_color=ACCENT)
        self.pct_lbl.pack(side="left")
        self.eta_lbl = ctk.CTkLabel(stats, text="", font=ctk.CTkFont(size=10), text_color=TEXT_SECONDARY)
        self.eta_lbl.pack(side="right")
        self.spd_lbl = ctk.CTkLabel(stats, text="", font=ctk.CTkFont(size=10), text_color=TEXT_SECONDARY)
        self.spd_lbl.pack(side="right", padx=(0, 10))
        self.stat_lbl = ctk.CTkLabel(inner, text="Starting...", font=ctk.CTkFont(size=10),
            text_color=TEXT_SECONDARY, anchor="w")
        self.stat_lbl.pack(anchor="w", pady=(2, 0))

    def _toggle_pause(self):
        if self.done: return
        if self.paused:
            self.paused = False
            self.pause_event.set()
            self.pause_btn.configure(text="⏸")
            self.stat_lbl.configure(text="Resumed...", text_color=ACCENT_GREEN)
        else:
            self.paused = True
            self.pause_event.clear()
            self.pause_btn.configure(text="▶")
            self.stat_lbl.configure(text="⏸ Paused", text_color=WARN_YELLOW)
            self.spd_lbl.configure(text="")
            self.eta_lbl.configure(text="")

    def update_progress(self, data):
        pct = data.get("percentage", 0)
        self.pbar.set(pct / 100)
        self.pct_lbl.configure(text=f"{pct:.1f}%")
        st = data.get("status", "")
        if st == "downloading":
            fn = data.get("filename", "")
            self.spd_lbl.configure(text=f"🚀 {format_speed(data.get('speed', 0))}")
            self.eta_lbl.configure(text=f"⏱ {format_eta(data.get('eta', 0))}")
            self.stat_lbl.configure(text=fn if fn else "Downloading...", text_color=TEXT_SECONDARY)
            if pct > 75: self.pbar.configure(progress_color=SUCCESS_GREEN)
            elif pct > 40: self.pbar.configure(progress_color=ACCENT_GREEN)
        elif st == "finished":
            self.pbar.configure(progress_color=SUCCESS_GREEN)
            self.stat_lbl.configure(text="Processing...", text_color=ACCENT_GREEN)

    def mark_complete(self):
        self.done = True
        self.pbar.set(1); self.pct_lbl.configure(text="100%")
        self.spd_lbl.configure(text=""); self.eta_lbl.configure(text="")
        self.pbar.configure(progress_color=SUCCESS_GREEN)
        self.stat_lbl.configure(text="✅ Complete", text_color=SUCCESS_GREEN)
        self.pause_btn.configure(state="disabled", text="✓", fg_color=SUCCESS_GREEN)

    def mark_error(self, msg):
        self.done = True
        self.pbar.configure(progress_color=ERROR_RED)
        self.spd_lbl.configure(text=""); self.eta_lbl.configure(text="")
        self.stat_lbl.configure(text=f"❌ {msg[:60]}", text_color=ERROR_RED)
        self.pause_btn.configure(state="disabled", text="✕", fg_color=ERROR_RED)


class HistoryItemCard(ctk.CTkFrame):
    """Card for a history item."""
    def __init__(self, master, record, on_delete, **kw):
        super().__init__(master, fg_color=BG_CARD, corner_radius=8,
                         border_width=1, border_color=BORDER_COLOR, **kw)
        
        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=8)
        
        self.thumb_lbl = ctk.CTkLabel(inner, text="🎬", width=60, height=34)
        self.thumb_lbl.pack(side="left", padx=(0, 10))
        
        det = ctk.CTkFrame(inner, fg_color="transparent")
        det.pack(side="left", fill="x", expand=True)
        
        t = record.get("title", "Unknown")
        ctk.CTkLabel(det, text=f"{t[:45]}{'…' if len(t)>45 else ''}",
                     font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=TEXT_PRIMARY, anchor="w").pack(anchor="w")
                     
        site = record.get("site", "Unknown")
        date = record.get("date", "")
        q = record.get("quality", "")
        meta = f"{date}  •  {site}  •  {q}"
        ctk.CTkLabel(det, text=meta, font=ctk.CTkFont(size=9),
                     text_color=TEXT_SECONDARY, anchor="w").pack(anchor="w")
                     
        btn_frame = ctk.CTkFrame(inner, fg_color="transparent")
        btn_frame.pack(side="right")
        
        # open file
        ctk.CTkButton(btn_frame, text="▶", width=28, height=28, font=ctk.CTkFont(size=12),
                      fg_color=BG_INPUT, hover_color=ACCENT_HOVER, corner_radius=6,
                      command=lambda: self._open_file(record.get("file_path"))).pack(side="left", padx=(0, 4))
        # open folder
        ctk.CTkButton(btn_frame, text="📁", width=28, height=28, font=ctk.CTkFont(size=12),
                      fg_color=BG_INPUT, hover_color=ACCENT_HOVER, corner_radius=6,
                      command=lambda: self._open_folder(record.get("file_path"))).pack(side="left", padx=(0, 4))
        # delete from history
        ctk.CTkButton(btn_frame, text="✕", width=28, height=28, font=ctk.CTkFont(size=12),
                      fg_color=BG_INPUT, hover_color=ERROR_RED, corner_radius=6,
                      command=lambda: on_delete(self)).pack(side="left")
                      
        self._load_thumb(record.get("thumbnail", ""))

    def _open_file(self, path):
        if path and os.path.exists(path):
            os.startfile(path)
        else:
            messagebox.showwarning("File Not Found", "The downloaded file could not be found.")

    def _open_folder(self, path):
        if path and os.path.exists(path):
            os.startfile(os.path.dirname(path))
        else:
            messagebox.showwarning("Folder Not Found", "The download folder could not be found.")
            
    def _load_thumb(self, url):
        if not url: return
        def _t():
            try:
                r = requests.get(url, timeout=10)
                pil = Image.open(io.BytesIO(r.content)).resize((60, 34), Image.LANCZOS)
                img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(60, 34))
                self.after(0, lambda: self.thumb_lbl.configure(image=img, text=""))
                self._ref = img
            except: pass
        threading.Thread(target=_t, daemon=True).start()


class VideoDownloaderApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("⬇  FluxDown — Universal Video Downloader")
        self.geometry("780x900")
        self.minsize(700, 600)
        self.configure(fg_color=BG_DARK)
        
        # Prevent accidental closure during downloads
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        
        self.active_downloads = 0
        self.fetched_cards = []
        self.last_clipboard = ""
        
        # Load active settings
        self.s_download_path = settings.get("download_path")
        
        # ── Initialize cookies ─────────────────────────────────────────
        self._init_cookies()
        
        self._build_ui()
        self._update_history_tab()
        
        # Start clipboard monitor
        self.bind("<FocusIn>", self._check_clipboard)

    def _build_ui(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=20, pady=(16, 8))
        ctk.CTkLabel(hdr, text="⬇  FluxDown", font=ctk.CTkFont(family="Segoe UI", size=26, weight="bold"), text_color=ACCENT).pack(side="left")
        ctk.CTkLabel(hdr, text="Universal Video Downloader", font=ctk.CTkFont(size=12), text_color=TEXT_SECONDARY).pack(side="left", padx=(10, 0), pady=(6, 0))

        # Clipboard Banner (hidden by default)
        self.clip_banner = ctk.CTkFrame(self, fg_color=ACCENT, corner_radius=8)
        self.clip_lbl = ctk.CTkLabel(self.clip_banner, text="🔗 Link detected!", font=ctk.CTkFont(size=12, weight="bold"), text_color="white")
        self.clip_lbl.pack(side="left", padx=16, pady=8)
        ctk.CTkButton(self.clip_banner, text="Paste & Fetch", height=28, width=100, fg_color="white", text_color=ACCENT, 
                      hover_color="#f0f0f0", font=ctk.CTkFont(weight="bold"), command=self._fetch_from_clipboard).pack(side="right", padx=10, pady=6)
        ctk.CTkButton(self.clip_banner, text="✕", height=28, width=28, fg_color="transparent", text_color="white", 
                      hover_color=ACCENT_HOVER, command=self._hide_clipboard_banner).pack(side="right")

        # Tabs
        self.tabs = ctk.CTkTabview(self, fg_color="transparent", segmented_button_selected_color=ACCENT, segmented_button_selected_hover_color=ACCENT_HOVER)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        
        self.tab_dl = self.tabs.add("⬇ Download")
        self.tab_hist = self.tabs.add("📁 History")
        self.tab_set = self.tabs.add("⚙ Settings")
        
        self._build_download_tab()
        self._build_history_tab()
        self._build_settings_tab()

    # ─── Clipboard Monitor ──────────────────────────────────────────────────
    def _check_clipboard(self, event=None):
        try:
            content = self.clipboard_get().strip()
            if content == self.last_clipboard:
                return
                
            self.last_clipboard = content
            # Quick regex check for valid URL
            if content.startswith("http") and "://" in content:
                for site, pattern in SITE_PATTERNS.items():
                    if re.search(pattern, content, re.IGNORECASE):
                        # Show banner
                        self.clip_lbl.configure(text=f"🔗 {site} link detected in clipboard")
                        self.clip_banner.pack(fill="x", padx=20, pady=(0, 10), before=self.tabs)
                        return
        except Exception:
            pass

    def _hide_clipboard_banner(self):
        self.clip_banner.pack_forget()
        
    def _fetch_from_clipboard(self):
        self._hide_clipboard_banner()
        self.tabs.set("⬇ Download")
        self.url_box.delete("0.0", "end")
        self.url_box.insert("0.0", self.last_clipboard)
        self._on_fetch()

    # ─── Download Tab ────────────────────────────────────────────────────────
    def _build_download_tab(self):
        self.scroll_dl = ctk.CTkScrollableFrame(self.tab_dl, fg_color="transparent")
        self.scroll_dl.pack(fill="both", expand=True)

        # URL Input
        uc = ctk.CTkFrame(self.scroll_dl, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER_COLOR)
        uc.pack(fill="x", pady=(0, 12))
        ui = ctk.CTkFrame(uc, fg_color="transparent")
        ui.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(ui, text="🔗  Paste Video URLs (one per line)", font=ctk.CTkFont(size=12, weight="bold"), text_color=TEXT_PRIMARY).pack(anchor="w")
        
        self.url_box = ctk.CTkTextbox(ui, height=80, font=ctk.CTkFont(size=12), fg_color=BG_INPUT, border_color=BORDER_COLOR, text_color=TEXT_PRIMARY, corner_radius=8, border_width=1)
        self.url_box.pack(fill="x", pady=(8, 0))

        br = ctk.CTkFrame(ui, fg_color="transparent")
        br.pack(fill="x", pady=(10, 0))
        self.fetch_btn = ctk.CTkButton(br, text="🔍  Fetch All", height=38, font=ctk.CTkFont(size=12, weight="bold"), fg_color=ACCENT, hover_color=ACCENT_HOVER, corner_radius=8, command=self._on_fetch)
        self.fetch_btn.pack(side="left", padx=(0, 8))
        
        self.cookies_lbl = ctk.CTkLabel(br, text="", font=ctk.CTkFont(size=10), text_color=TEXT_SECONDARY)
        self.cookies_lbl.pack(side="right", padx=(0, 6))

        self.status_lbl = ctk.CTkLabel(self.scroll_dl, text="", font=ctk.CTkFont(size=11), text_color=TEXT_SECONDARY)
        self.status_lbl.pack(anchor="w", pady=(0, 4))

        # Fetched + Downloads containers
        self.dl_all_frame = ctk.CTkFrame(self.scroll_dl, fg_color="transparent")
        self.dl_all_btn = ctk.CTkButton(self.dl_all_frame, text="⬇  Download All", height=40, font=ctk.CTkFont(size=13, weight="bold"), fg_color=ACCENT, hover_color=ACCENT_HOVER, corner_radius=8, command=self._on_download_all)
        self.dl_all_btn.pack(fill="x")
        
        self.fetched_hdr = ctk.CTkLabel(self.scroll_dl, text="", font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_PRIMARY, anchor="w")
        self.fetched_box = ctk.CTkFrame(self.scroll_dl, fg_color="transparent")
        
        self.dl_hdr = ctk.CTkLabel(self.scroll_dl, text="📦  Downloads", font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_PRIMARY, anchor="w")
        self.dl_box = ctk.CTkFrame(self.scroll_dl, fg_color="transparent")

    # ─── History Tab ─────────────────────────────────────────────────────────
    def _build_history_tab(self):
        top = ctk.CTkFrame(self.tab_hist, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        
        ctk.CTkLabel(top, text="Recent Downloads", font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")
        ctk.CTkButton(top, text="Clear History", width=100, height=30, fg_color=BG_INPUT, hover_color=ERROR_RED, 
                      command=self._clear_history).pack(side="right")
                      
        self.scroll_hist = ctk.CTkScrollableFrame(self.tab_hist, fg_color="transparent")
        self.scroll_hist.pack(fill="both", expand=True)
        self.hist_cards = []

    def _update_history_tab(self):
        for c in self.hist_cards:
            c.destroy()
        self.hist_cards.clear()
        
        records = history.get_history(limit=50)
        if not records:
            lbl = ctk.CTkLabel(self.scroll_hist, text="No download history yet.", text_color=TEXT_SECONDARY)
            lbl.pack(pady=40)
            self.hist_cards.append(lbl)
            return
            
        for idx, rec in enumerate(records):
            def make_deleter(i):
                return lambda card: self._delete_hist_record(i, card)
            c = HistoryItemCard(self.scroll_hist, rec, on_delete=make_deleter(idx))
            c.pack(fill="x", pady=(0, 8))
            self.hist_cards.append(c)

    def _delete_hist_record(self, index, card):
        history.remove_record(index)
        card.destroy()
        self._update_history_tab() # Refresh indices

    def _clear_history(self):
        if messagebox.askyesno("Clear History", "Are you sure you want to clear all download history?"):
            history.clear_history()
            self._update_history_tab()

    # ─── Settings Tab ────────────────────────────────────────────────────────
    def _build_settings_tab(self):
        self.scroll_set = ctk.CTkScrollableFrame(self.tab_set, fg_color="transparent")
        self.scroll_set.pack(fill="both", expand=True)

        def make_section(title):
            frm = ctk.CTkFrame(self.scroll_set, fg_color=BG_CARD, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
            frm.pack(fill="x", pady=(0, 16))
            ctk.CTkLabel(frm, text=title, font=ctk.CTkFont(size=14, weight="bold"), text_color=ACCENT).pack(anchor="w", padx=16, pady=(12, 4))
            inner = ctk.CTkFrame(frm, fg_color="transparent")
            inner.pack(fill="x", padx=16, pady=(0, 16))
            return inner

        # 1. General Settings
        s1 = make_section("📂 General")
        
        r_dest = ctk.CTkFrame(s1, fg_color="transparent")
        r_dest.pack(fill="x", pady=(4, 8))
        ctk.CTkLabel(r_dest, text="Download Folder", font=ctk.CTkFont(size=12, weight="bold")).pack(anchor="w")
        
        b_dest = ctk.CTkFrame(r_dest, fg_color="transparent")
        b_dest.pack(fill="x", pady=(4, 0))
        self.lbl_dest = ctk.CTkLabel(b_dest, text=self.s_download_path, font=ctk.CTkFont(size=11), text_color=TEXT_SECONDARY)
        self.lbl_dest.pack(side="left", fill="x", expand=True, anchor="w")
        ctk.CTkButton(b_dest, text="Browse", width=80, height=28, command=self._browse_dest, fg_color=BG_INPUT).pack(side="right")
        
        cookies_row = ctk.CTkFrame(s1, fg_color="transparent")
        cookies_row.pack(fill="x", pady=(8,0))
        ctk.CTkButton(cookies_row, text="🍪 Load cookies.txt", height=32, command=self._on_load_cookies, fg_color=BG_INPUT).pack(side="left", padx=(0, 8))
        ctk.CTkButton(cookies_row, text="🔄 Auto-detect Browser", height=32, command=self._on_auto_cookies, fg_color=BG_INPUT).pack(side="left")

        # 2. Download Options
        s2 = make_section("⚡ Download Options")
        
        self.v_fast = ctk.BooleanVar(value=settings.get("fast_mode"))
        ctk.CTkSwitch(s2, text="Fast Mode (No Merging, Max 720p)", variable=self.v_fast, progress_color=ACCENT_GREEN, command=self._save_settings).pack(anchor="w", pady=6)
        
        self.v_sponsor = ctk.BooleanVar(value=settings.get("sponsorblock"))
        ctk.CTkSwitch(s2, text="Auto-skip Sponsors & Intros (SponsorBlock)", variable=self.v_sponsor, progress_color=ACCENT_GREEN, command=self._save_settings).pack(anchor="w", pady=6)
        
        self.v_tags = ctk.BooleanVar(value=settings.get("smart_mp3_tags"))
        ctk.CTkSwitch(s2, text="Smart MP3 Tagging (Add Cover Art & Metadata)", variable=self.v_tags, progress_color=ACCENT_GREEN, command=self._save_settings).pack(anchor="w", pady=6)
        
        self.v_clean = ctk.BooleanVar(value=settings.get("filename_cleanup"))
        ctk.CTkSwitch(s2, text="Clean Filenames (Remove '[Official Video]' etc.)", variable=self.v_clean, progress_color=ACCENT_GREEN, command=self._save_settings).pack(anchor="w", pady=6)

        # 3. Subtitles
        s3 = make_section("💬 Subtitles")
        r_sub = ctk.CTkFrame(s3, fg_color="transparent")
        r_sub.pack(fill="x")
        ctk.CTkLabel(r_sub, text="Download Subtitles:", font=ctk.CTkFont(size=12)).pack(side="left")
        
        self.v_sub = ctk.StringVar(value=settings.get("subtitles"))
        sub_opts = {"none": "None", "en": "English", "auto": "Auto-Generated", "all": "All Languages"}
        inv_sub_opts = {v: k for k, v in sub_opts.items()}
        
        def sub_changed(val):
            self.v_sub.set(inv_sub_opts[val])
            self._save_settings()
            
        cur_sub_val = sub_opts.get(self.v_sub.get(), "None")
        ctk.CTkOptionMenu(r_sub, values=list(sub_opts.values()), command=sub_changed, fg_color=BG_INPUT).set(cur_sub_val)
        ctk.CTkOptionMenu(r_sub, values=list(sub_opts.values()), command=sub_changed, fg_color=BG_INPUT).pack(side="right")

        self.v_sub_embed = ctk.BooleanVar(value=settings.get("embed_subtitles"))
        ctk.CTkSwitch(s3, text="Embed subtitles into video file", variable=self.v_sub_embed, progress_color=ACCENT_GREEN, command=self._save_settings).pack(anchor="w", pady=(10, 0))

        # 4. Limits
        s4 = make_section("🐢 Bandwidth & Limits")
        r_speed = ctk.CTkFrame(s4, fg_color="transparent")
        r_speed.pack(fill="x")
        ctk.CTkLabel(r_speed, text="Speed Limit:", font=ctk.CTkFont(size=12)).pack(side="left")
        
        speed_opts = {
            0: "Unlimited", 
            10485760: "10 MB/s", 
            5242880: "5 MB/s", 
            2097152: "2 MB/s", 
            1048576: "1 MB/s", 
            512000: "500 KB/s"
        }
        inv_speed_opts = {v: k for k, v in speed_opts.items()}
        self.v_speed = ctk.IntVar(value=settings.get("speed_limit"))
        
        def speed_changed(val):
            self.v_speed.set(inv_speed_opts[val])
            self._save_settings()
            
        cur_speed_val = speed_opts.get(self.v_speed.get(), "Unlimited")
        ctk.CTkOptionMenu(r_speed, values=list(speed_opts.values()), command=speed_changed, fg_color=BG_INPUT).set(cur_speed_val)
        ctk.CTkOptionMenu(r_speed, values=list(speed_opts.values()), command=speed_changed, fg_color=BG_INPUT).pack(side="right")

    def _browse_dest(self):
        p = filedialog.askdirectory(initialdir=self.s_download_path, title="Choose Folder")
        if p:
            self.s_download_path = p
            self.lbl_dest.configure(text=p)
            self._save_settings()

    def _save_settings(self, *_):
        settings["download_path"] = self.s_download_path
        settings["fast_mode"] = self.v_fast.get()
        settings["sponsorblock"] = self.v_sponsor.get()
        settings["smart_mp3_tags"] = self.v_tags.get()
        settings["filename_cleanup"] = self.v_clean.get()
        settings["subtitles"] = self.v_sub.get()
        settings["embed_subtitles"] = self.v_sub_embed.get()
        settings["speed_limit"] = self.v_speed.get()
        settings_manager.save_settings(settings)

    # ─── Event Handlers ──────────────────────────────────────────────────────
    def _init_cookies(self):
        """Initialize cookies: load saved file, or auto-extract from browser."""
        # 1. Try loading saved cookies path from settings
        saved = load_cookies_from_settings(settings)
        if saved:
            self.cookies_lbl.configure(text=f"🍪 {os.path.basename(saved)}", text_color=SUCCESS_GREEN)
            return

        # 2. Try auto-extracting from Edge then Firefox
        extracted = auto_extract_cookies()
        if extracted:
            save_cookies_to_settings(settings)
            settings_manager.save_settings(settings)
            self.cookies_lbl.configure(text=f"🍪 {os.path.basename(extracted)}", text_color=SUCCESS_GREEN)
            return

        # 3. No cookies found — will try browser on each fetch anyway
        self.cookies_lbl.configure(text="🍪 Log into Edge/Firefox/Chrome on YouTube", text_color=WARN_YELLOW)

    def _on_load_cookies(self):
        p = filedialog.askopenfilename(title="Select cookies.txt", filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if p:
            set_cookies_file(p)
            save_cookies_to_settings(settings)
            settings_manager.save_settings(settings)
            self.cookies_lbl.configure(text=f"🍪 {os.path.basename(p)}", text_color=SUCCESS_GREEN)
            messagebox.showinfo("Cookies Loaded", "Cookies loaded and saved! It will be remembered next time you open FluxDown.")

    def _on_auto_cookies(self):
        """Auto-extract cookies from Edge/Firefox/Chrome and save."""
        self.cookies_lbl.configure(text="⏳ Detecting browser cookies...", text_color=TEXT_SECONDARY)
        self.update_idletasks()

        import threading
import utils.transport
import utils.session
        def _do():
            path = auto_extract_cookies()
            if path:
                save_cookies_to_settings(settings)
                settings_manager.save_settings(settings)
                self.after(0, lambda: self.cookies_lbl.configure(
                    text=f"🍪 Browser cookies loaded!", text_color=SUCCESS_GREEN))
                self.after(0, lambda: messagebox.showinfo(
                    "Success", "Cookies extracted from your browser! You can now download videos."))
            else:
                self.after(0, lambda: self.cookies_lbl.configure(
                    text="🍪 No browser cookies — log into YouTube in Edge/Firefox/Chrome", text_color=WARN_YELLOW))
                self.after(0, lambda: messagebox.showwarning(
                    "Could Not Detect",
                    "FluxDown couldn't extract cookies from any browser.\n\n"
                    "Make sure you are logged into YouTube/TikTok/etc. in Edge, Firefox, or Chrome.\n\n"
                    "Alternatively, use 'Load cookies.txt' to manually load a cookies file."))
        threading.Thread(target=_do, daemon=True).start()

    def _on_fetch(self):
        text = self.url_box.get("0.0", "end").strip()
        if not text:
            self.status_lbl.configure(text="⚠ Paste at least one URL.", text_color=ERROR_RED); return
        urls = [u.strip() for u in text.splitlines() if u.strip()]
        if not urls:
            self.status_lbl.configure(text="⚠ No valid URLs.", text_color=ERROR_RED); return
            
        self.fetch_btn.configure(state="disabled", text="⏳ Fetching...")
        self.status_lbl.configure(text=f"⏳ Fetching {len(urls)} URL(s)...", text_color=TEXT_SECONDARY)
        
        for c in self.fetched_cards: c.destroy()
        self.fetched_cards.clear()
        
        self.fetched_hdr.pack_forget()
        self.fetched_box.pack_forget()
        self.dl_all_frame.pack_forget()
        
        threading.Thread(target=self._fetch_thread, args=(urls,), daemon=True).start()

    def _fetch_thread(self, urls):
        results = []
        for i, url in enumerate(urls):
            self.after(0, lambda i=i, n=len(urls): self.status_lbl.configure(text=f"⏳ Fetching {i+1}/{n}...", text_color=TEXT_SECONDARY))
            try:
                info = fetch_video_info(url)
                info["_url"] = url
                results.append(info)
            except Exception as e:
                results.append({"_error": str(e)[:100], "_url": url})
                
        self.after(0, lambda: self._show_fetched(results))
        self.after(0, lambda: self.fetch_btn.configure(state="normal", text="🔍  Fetch All"))

    def _show_fetched(self, results):
        valid = [r for r in results if "_error" not in r]
        errs = [r for r in results if "_error" in r]
        
        if errs:
            self.status_lbl.configure(text=f"⚠ {len(errs)} URL(s) failed to fetch.", text_color=ERROR_RED)
        if not valid:
            if not errs: self.status_lbl.configure(text="❌ No videos fetched.", text_color=ERROR_RED)
            return

        if not errs:
            self.status_lbl.configure(text=f"✅ Fetched {len(valid)} video(s)!", text_color=SUCCESS_GREEN)

        self.dl_hdr.pack_forget()
        self.dl_box.pack_forget()
        
        self.fetched_hdr.configure(text=f"🎬  Fetched Videos ({len(valid)})")
        self.fetched_hdr.pack(fill="x", pady=(8, 8))
        self.fetched_box.pack(fill="x", pady=(0, 12))
        self.dl_all_frame.pack(fill="x", pady=(0, 16))

        for info in valid:
            card = FetchedVideoCard(self.fetched_box, info, on_download=self._start_one_download)
            card.pack(fill="x", pady=(0, 6))
            self.fetched_cards.append(card)

        if self.dl_box.winfo_children():
            self.dl_hdr.pack(fill="x", pady=(8, 8))
            self.dl_box.pack(fill="x", pady=(0, 12))

    def _on_download_all(self):
        for card in self.fetched_cards:
            if card.selected_format and card.dl_btn.cget("state") != "disabled":
                card._click_dl()

    def _start_one_download(self, info, fmt, quality_label):
        url = info.get("_url", "")
        if not url: return
        if not os.path.isdir(self.s_download_path):
            self.status_lbl.configure(text="⚠ Invalid destination folder in settings.", text_color=ERROR_RED)
            return

        card = DownloadItemCard(self.dl_box, title=info["title"], quality_label=quality_label)
        card.pack(fill="x", pady=(0, 6))

        if not self.dl_hdr.winfo_ismapped():
            self.dl_hdr.pack(fill="x", pady=(8, 8))
            self.dl_box.pack(fill="x", pady=(0, 12))

        self.active_downloads += 1
        self.status_lbl.configure(text=f"⬇ {self.active_downloads} active download(s)", text_color=ACCENT_GREEN)

        # Grab settings snapshot for this download thread
        dl_kwargs = {
            "url": url,
            "output_dir": self.s_download_path,
            "format_choice": fmt,
            "title": info["title"],
            "is_playlist": info.get("is_playlist", False),
            "fast_mode": self.v_fast.get(),
            "speed_limit": self.v_speed.get(),
            "sponsorblock": self.v_sponsor.get(),
            "subtitles": self.v_sub.get(),
            "embed_subs": self.v_sub_embed.get(),
            "filename_cleanup": self.v_clean.get(),
            "smart_tags": self.v_tags.get()
        }

        threading.Thread(target=self._dl_thread, args=(card, dl_kwargs, info), daemon=True).start()

    def _dl_thread(self, card, kwargs, info):
        def cb(data):
            card.pause_event.wait()
            self.after(0, lambda d=data: card.update_progress(d))
            
        kwargs["progress_callback"] = cb
        
        try:
            # Special case for Thumbnail Only mode
            if kwargs["format_choice"].get("type") == "thumbnail":
                out_path = download_thumbnail(kwargs["url"], kwargs["output_dir"], kwargs["title"])
                self.after(0, lambda: self._dl_done(card, info, kwargs["format_choice"]["resolution"], out_path))
                return
                
            result = download_video(**kwargs)
            
            # Figure out saved file path
            file_path = kwargs["output_dir"] # fallback
            # We would need to parse yt-dlp output accurately to get the exact file path, 
            # for now, we just pass the directory to history.
            
            self.after(0, lambda: self._dl_done(card, info, kwargs["format_choice"]["resolution"], file_path))
        except Exception as e:
            self.after(0, lambda m=str(e)[:150]: self._dl_fail(card, m))

    def _dl_done(self, card, info, quality_label, file_path):
        self.active_downloads = max(0, self.active_downloads - 1)
        card.mark_complete()
        
        # Add to history
        history.add_record(
            title=info["title"],
            url=info.get("_url", ""),
            file_path=file_path,
            site=info.get("site", "Unknown"),
            quality=quality_label,
            thumbnail=info.get("thumbnail", ""),
            duration=info.get("duration", 0)
        )
        self._update_history_tab()
        
        if self.active_downloads == 0:
            self.status_lbl.configure(text="✅ All downloads complete!", text_color=SUCCESS_GREEN)
        else:
            self.status_lbl.configure(text=f"⬇ {self.active_downloads} download(s) active", text_color=ACCENT_GREEN)

    def _dl_fail(self, card, msg):
        self.active_downloads = max(0, self.active_downloads - 1)
        card.mark_error(msg)
        
        popup = ctk.CTkToplevel(self)
        popup.title("Download Error"); popup.geometry("500x250"); popup.attributes("-topmost", True)
        ctk.CTkLabel(popup, text="Error details:", text_color=ERROR_RED, font=ctk.CTkFont(weight="bold")).pack(pady=(15, 5), padx=20, anchor="w")
        tb = ctk.CTkTextbox(popup, wrap="word", font=ctk.CTkFont(family="Consolas", size=12))
        tb.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        tb.insert("0.0", msg); tb.configure(state="disabled")

    def _on_close(self):
        if self.active_downloads > 0:
            resp = messagebox.askyesno(
                "Active Downloads", 
                f"You have {self.active_downloads} download(s) currently running.\n\n"
                "If you close FluxDown now, they will be cancelled.\n\n"
                "Are you sure you want to exit?"
            )
            if not resp:
                return
        self.destroy()

if __name__ == "__main__":
    VideoDownloaderApp().mainloop()
