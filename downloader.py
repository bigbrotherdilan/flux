"""
downloader.py — Core download logic using yt-dlp (supports 1800+ sites).
Provides functions to fetch video info and download with progress callbacks.

Cookie Strategy:
    Chrome's "app-bound encryption" (2024+) blocks external cookie access on Windows.
    We try browsers in this order: Firefox -> Edge -> Chrome -> Brave -> Opera.
    Firefox is tried first because it still allows external cookie reads on Windows.
    If all browsers fail, we fall back to a cookies.txt file if one exists,
    and finally try without any cookies at all.
"""
import yt_dlp
import os
import re
import io
import requests

# ─── Cookie configuration ────────────────────────────────────────────────────
BROWSERS_TO_TRY = ["edge", "firefox", "chrome", "brave", "opera"]
_cookies_file_path: str | None = None

# ─── Site detection patterns ─────────────────────────────────────────────────
SITE_PATTERNS = {
    "YouTube":    r"(youtube\.com|youtu\.be)",
    "TikTok":     r"tiktok\.com",
    "Instagram":  r"instagram\.com",
    "Twitter/X":  r"(twitter\.com|x\.com)",
    "Facebook":   r"facebook\.com",
    "Reddit":     r"reddit\.com",
    "Vimeo":      r"vimeo\.com",
    "Twitch":     r"twitch\.tv",
    "Dailymotion": r"dailymotion\.com",
    "SoundCloud": r"soundcloud\.com",
    "Bilibili":   r"bilibili\.com",
    "Pinterest":  r"pinterest\.com",
}

# ─── Filename cleanup patterns ───────────────────────────────────────────────
CLEANUP_PATTERNS = [
    r"\s*[\|\-–—]\s*Official\s*(Music\s*)?Video.*$",
    r"\s*[\|\-–—]\s*Official\s*Audio.*$",
    r"\s*[\|\-–—]\s*Official\s*Lyric\s*Video.*$",
    r"\s*\(Official\s*(Music\s*)?Video\).*$",
    r"\s*\(Official\s*Audio\).*$",
    r"\s*\[Official\s*(Music\s*)?Video\].*$",
    r"\s*\(HD\)\s*$", r"\s*\[HD\]\s*$",
    r"\s*\(HQ\)\s*$", r"\s*\[HQ\]\s*$",
    r"\s*\(4K\)\s*$", r"\s*\[4K\]\s*$",
    r"\s*\(Lyrics?\)\s*$", r"\s*\[Lyrics?\]\s*$",
    r"\s*\[FREE\s*DOWNLOAD\]\s*$",
    r"\s*#\w+\s*$",
]


def set_cookies_file(path: str | None):
    global _cookies_file_path
    _cookies_file_path = path

def get_cookies_file() -> str | None:
    return _cookies_file_path

def auto_extract_cookies(output_path: str | None = None) -> str | None:
    """Auto-extract cookies from browser and save to a cookies.txt file.
    Tries: Edge -> Firefox -> Chrome -> Brave -> Opera.
    Returns the path to the saved cookies file, or None if all failed."""
    import tempfile, subprocess, sys
    if output_path is None:
        output_path = os.path.join(tempfile.gettempdir(), "fluxdown_cookies.txt")

    for browser in BROWSERS_TO_TRY:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "yt_dlp",
                 "--cookies-from-browser", browser,
                 "--cookies", output_path,
                 "--skip-download", "--",
                 "https://www.youtube.com/watch?v=dQw4w9WgXcQ"],
                capture_output=True, text=True, timeout=30
            )
            if os.path.isfile(output_path) and os.path.getsize(output_path) > 100:
                _cookies_file_path = output_path
                return output_path
        except Exception:
            continue
    return None

def load_cookies_from_settings(settings: dict):
    """Load the saved cookies file path from settings and validate it."""
    path = settings.get("cookies_file", "")
    if path and os.path.isfile(path):
        set_cookies_file(path)
        return path
    return None

def save_cookies_to_settings(settings: dict) -> str | None:
    """Save the current cookies file path into a settings dict."""
    if _cookies_file_path:
        settings["cookies_file"] = _cookies_file_path
    return _cookies_file_path


def detect_site(url: str) -> str:
    """Detect which site a URL belongs to. Returns site name or 'Other'."""
    for name, pattern in SITE_PATTERNS.items():
        if re.search(pattern, url, re.IGNORECASE):
            return name
    return "Other"


def clean_filename(title: str, do_cleanup: bool = True) -> str:
    """Clean up a video title for use as a filename."""
    if do_cleanup:
        for pattern in CLEANUP_PATTERNS:
            title = re.sub(pattern, "", title, flags=re.IGNORECASE)
    title = title.strip(" -–—|")
    return sanitize_filename(title)


def _is_cookie_error(error_msg: str) -> bool:
    keywords = [
        "cookie", "browser", "copy", "decrypt", "dpapi",
        "sign in", "bot", "format is not available", "unavailable"
    ]
    msg_lower = error_msg.lower()
    return any(kw in msg_lower for kw in keywords)


def _run_with_cookie_fallback(ydl_opts: dict, action):
    last_error = None

    if _cookies_file_path and os.path.isfile(_cookies_file_path):
        opts = dict(ydl_opts)
        opts["cookiefile"] = _cookies_file_path
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                return action(ydl)
        except Exception as e:
            if _is_cookie_error(str(e)):
                last_error = e
            else:
                raise

    for browser in BROWSERS_TO_TRY:
        opts = dict(ydl_opts)
        opts["cookiesfrombrowser"] = (browser,)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                return action(ydl)
        except Exception as e:
            if _is_cookie_error(str(e)):
                last_error = e
                continue
            raise

    try:
        opts = dict(ydl_opts)
        with yt_dlp.YoutubeDL(opts) as ydl:
            return action(ydl)
    except Exception as e:
        if last_error is None:
            last_error = e

    raise RuntimeError(
        "Could not access the video. All cookie sources failed.\n\n"
        "Fix: Log into YouTube/TikTok in Edge, Firefox, or Chrome,\n"
        'then use the "Auto-detect Browser" button in Settings.\n'
        "OR load a cookies.txt file using the button in Settings.\n\n"
        f"Last error: {str(last_error)[:200] if last_error else 'Unknown'}"
    )


def sanitize_filename(title: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", title)


def fetch_video_info(url: str) -> dict:
    """Fetch metadata for a video/playlist without downloading."""
    base_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": "in_playlist",
    }

    info = _run_with_cookie_fallback(
        base_opts, lambda ydl: ydl.extract_info(url, download=False),
    )

    site = detect_site(url)
    is_playlist = info.get("_type") == "playlist"

    if is_playlist:
        entries = info.get("entries", [])
        return {
            "title": info.get("title", "Unknown Playlist"),
            "thumbnail": "",
            "duration": 0,
            "channel": info.get("uploader", info.get("channel", "Unknown")),
            "formats": [
                {"format_id": "best", "ext": "mp4", "resolution": "Highest Quality",
                 "filesize": 0, "note": "", "type": "video", "height": 2160, "has_audio": True},
                {"format_id": "audio_only", "ext": "mp3", "resolution": "Audio Only",
                 "filesize": 0, "note": "MP3", "type": "audio", "height": 0},
            ],
            "is_playlist": True,
            "entry_count": len(entries),
            "site": site,
        }

    seen, formats = set(), []
    for f in info.get("formats", []):
        height = f.get("height")
        vcodec = f.get("vcodec", "none")
        acodec = f.get("acodec", "none")
        if vcodec == "none" and acodec == "none":
            continue
        if height and vcodec != "none":
            label = f"{height}p"
            key = (label, "mp4")
            if key not in seen:
                seen.add(key)
                formats.append({
                    "format_id": f.get("format_id", ""),
                    "ext": "mp4", "resolution": label,
                    "filesize": f.get("filesize") or f.get("filesize_approx") or 0,
                    "note": f.get("format_note", ""), "type": "video",
                    "height": height, "has_audio": acodec != "none",
                })

    formats.sort(key=lambda x: x.get("height", 0), reverse=True)

    # Add thumbnail-only option
    formats.append({"format_id": "thumbnail_only", "ext": "jpg",
                     "resolution": "🖼 Thumbnail Only", "filesize": 0,
                     "note": "Image", "type": "thumbnail", "height": 0})
    # Add audio-only option
    formats.append({"format_id": "audio_only", "ext": "mp3",
                     "resolution": "Audio Only", "filesize": 0,
                     "note": "MP3", "type": "audio", "height": 0})

    return {
        "title": info.get("title", "Unknown"),
        "thumbnail": info.get("thumbnail", ""),
        "duration": info.get("duration", 0),
        "channel": info.get("channel", info.get("uploader", "Unknown")),
        "formats": formats,
        "is_playlist": False,
        "site": site,
    }


def download_thumbnail(url: str, output_dir: str, title: str) -> str:
    """Download just the video thumbnail as a JPG file."""
    base_opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    info = _run_with_cookie_fallback(
        base_opts, lambda ydl: ydl.extract_info(url, download=False),
    )
    thumb_url = info.get("thumbnail", "")
    if not thumb_url:
        raise RuntimeError("No thumbnail available for this video.")

    safe = sanitize_filename(title)
    out_path = os.path.join(output_dir, f"{safe}_thumbnail.jpg")
    resp = requests.get(thumb_url, timeout=15)
    resp.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(resp.content)
    return out_path


def tag_mp3(file_path: str, title: str, artist: str, thumb_url: str = ""):
    """Embed ID3 tags and cover art into an MP3 file."""
    try:
        from mutagen.mp3 import MP3
        from mutagen.id3 import ID3, TIT2, TPE1, APIC, ID3NoHeaderError
    except ImportError:
        return  # mutagen not installed, skip silently

    try:
        try:
            tags = ID3(file_path)
        except ID3NoHeaderError:
            tags = ID3()

        tags.add(TIT2(encoding=3, text=title))
        tags.add(TPE1(encoding=3, text=artist))

        if thumb_url:
            try:
                resp = requests.get(thumb_url, timeout=10)
                if resp.status_code == 200:
                    tags.add(APIC(encoding=3, mime="image/jpeg",
                                  type=3, desc="Cover", data=resp.content))
            except Exception:
                pass

        tags.save(file_path)
    except Exception:
        pass


def download_video(
    url: str, output_dir: str, format_choice: dict,
    progress_callback=None, title: str = "video",
    is_playlist: bool = False, fast_mode: bool = False,
    speed_limit: int = 0, sponsorblock: bool = False,
    subtitles: str = "none", embed_subs: bool = False,
    filename_cleanup: bool = True, smart_tags: bool = True,
):
    """Download a video/audio with all feature options."""
    safe_title = clean_filename(title, filename_cleanup)
    if is_playlist:
        output_template = os.path.join(output_dir, safe_title, "%(title)s.%(ext)s")
    else:
        output_template = os.path.join(output_dir, f"{safe_title}.%(ext)s")

    def ydl_progress_hook(d):
        if progress_callback is None:
            return
        status = d.get("status", "")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes", 0)
            speed = d.get("speed") or 0
            eta = d.get("eta") or 0
            percentage = (downloaded / total * 100) if total > 0 else 0
            filename = d.get("filename", "")
            if filename:
                filename = os.path.basename(filename)
            progress_callback({
                "status": "downloading", "downloaded_bytes": downloaded,
                "total_bytes": total, "speed": speed, "eta": eta,
                "percentage": min(percentage, 100), "filename": filename,
            })
        elif status == "finished":
            progress_callback({
                "status": "finished", "downloaded_bytes": d.get("downloaded_bytes", 0),
                "total_bytes": d.get("total_bytes", 0), "speed": 0, "eta": 0,
                "percentage": 100,
            })

    is_audio = format_choice.get("type") == "audio"

    if is_audio:
        ydl_opts = {
            "quiet": True, "no_warnings": True,
            "format": "bestaudio/best", "outtmpl": output_template,
            "ffmpeg_location": os.getcwd(),
            "progress_hooks": [ydl_progress_hook],
            "postprocessors": [{"key": "FFmpegExtractAudio",
                                "preferredcodec": "mp3", "preferredquality": "192"}],
        }
    elif fast_mode:
        ydl_opts = {
            "quiet": True, "no_warnings": True,
            "format": "best[ext=mp4]/best", "outtmpl": output_template,
            "ffmpeg_location": os.getcwd(),
            "progress_hooks": [ydl_progress_hook],
        }
    else:
        height = format_choice.get("height", 720)
        fmt_id = format_choice.get("format_id", "")
        has_audio = format_choice.get("has_audio", False)
        if fmt_id == "best":
            fmt_str = "bestvideo+bestaudio/best"
        elif has_audio:
            fmt_str = f"{fmt_id}/bestvideo[height<={height}]+bestaudio/best"
        else:
            fmt_str = f"{fmt_id}+bestaudio/bestvideo[height<={height}]+bestaudio/best"
        ydl_opts = {
            "quiet": True, "no_warnings": True,
            "format": fmt_str, "merge_output_format": "mp4",
            "outtmpl": output_template, "ffmpeg_location": os.getcwd(),
            "progress_hooks": [ydl_progress_hook],
        }

    # Speed limit
    if speed_limit and speed_limit > 0:
        ydl_opts["ratelimit"] = speed_limit

    # SponsorBlock (YouTube only)
    if sponsorblock:
        ydl_opts["sponsorblock_remove"] = {"sponsor", "intro", "outro", "selfpromo", "interaction"}

    # Subtitles
    if subtitles != "none":
        ydl_opts["writesubtitles"] = True
        if subtitles == "auto":
            ydl_opts["writeautomaticsub"] = True
            ydl_opts["subtitleslangs"] = ["en"]
        elif subtitles == "all":
            ydl_opts["writesubtitles"] = True
            ydl_opts["subtitleslangs"] = ["all"]
        else:
            ydl_opts["subtitleslangs"] = [subtitles]
        if embed_subs and not is_audio:
            ydl_opts.setdefault("postprocessors", []).append({"key": "FFmpegEmbedSubtitle"})

    if is_playlist:
        ydl_opts["extract_flat"] = False

    result = _run_with_cookie_fallback(ydl_opts, lambda ydl: ydl.extract_info(url, download=True))

    # Smart MP3 tagging (after download)
    if is_audio and smart_tags and not is_playlist:
        mp3_path = os.path.join(output_dir, f"{safe_title}.mp3")
        if os.path.isfile(mp3_path):
            channel = result.get("channel", result.get("uploader", "Unknown")) if result else "Unknown"
            thumb = result.get("thumbnail", "") if result else ""
            tag_mp3(mp3_path, title, channel, thumb)

    return result


def format_bytes(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "Unknown"
    units = ["B", "KB", "MB", "GB"]
    unit_index = 0
    size = float(size_bytes)
    while size >= 1024 and unit_index < len(units) - 1:
        size /= 1024
        unit_index += 1
    return f"{size:.1f} {units[unit_index]}"


def format_speed(speed_bytes: float) -> str:
    if speed_bytes <= 0:
        return "—"
    return f"{format_bytes(int(speed_bytes))}/s"


def format_eta(seconds: int) -> str:
    if seconds <= 0:
        return "—"
    mins, secs = divmod(int(seconds), 60)
    return f"{mins:02d}:{secs:02d}"
