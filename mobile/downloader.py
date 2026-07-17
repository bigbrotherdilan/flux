"""
downloader.py — Core download logic using yt-dlp.
Provides functions to fetch video info and download with progress callbacks.

Cookie Strategy:
    Chrome's "app-bound encryption" (2024+) blocks external cookie access on Windows.
    We try browsers in this order: Firefox → Edge → Chrome → Brave → Opera.
    Firefox is tried first because it still allows external cookie reads on Windows.
    If all browsers fail, we fall back to a cookies.txt file if one exists,
    and finally try without any cookies at all.
"""

import yt_dlp
import os
import re

# ─── Cookie configuration ────────────────────────────────────────────────────
# Firefox first — it's the most reliable on Windows since Chrome added
# app-bound encryption that blocks external cookie access.
BROWSERS_TO_TRY = ["firefox", "edge", "chrome", "brave", "opera"]

# Path to a cookies.txt file (Netscape format) — set by the GUI
_cookies_file_path: str | None = None


def set_cookies_file(path: str | None):
    """Set the path to a cookies.txt file. Called by the GUI."""
    global _cookies_file_path
    _cookies_file_path = path


def get_cookies_file() -> str | None:
    """Get the current cookies file path."""
    return _cookies_file_path


def detect_platform(url: str) -> str:
    """Detect the platform from the URL."""
    url = url.lower()
    if "youtube.com" in url or "youtu.be" in url:
        return "youtube"
    elif "tiktok.com" in url:
        return "tiktok"
    elif "instagram.com" in url:
        return "instagram"
    elif "facebook.com" in url or "fb.watch" in url:
        return "facebook"
    elif "twitter.com" in url or "x.com" in url:
        return "twitter"
    return "other"


def _is_cookie_error(error_msg: str) -> bool:
    """Check if an error message is related to cookie/browser issues."""
    keywords = [
        "cookie", "browser", "copy", "decrypt", "dpapi", 
        "sign in", "bot", "format is not available", "unavailable"
    ]
    msg_lower = error_msg.lower()
    return any(kw in msg_lower for kw in keywords)


def _run_with_cookie_fallback(ydl_opts: dict, action):
    """
    Try to run `action(ydl)` with cookies from multiple sources:
    1. cookies.txt file (if set by user)
    2. Each browser in BROWSERS_TO_TRY
    3. No cookies at all (last resort)

    Args:
        ydl_opts: Base yt-dlp options (cookies will be added automatically).
        action: A callable that receives a YoutubeDL instance.
    Returns:
        Whatever `action` returns.
    """
    last_error = None

    # Strategy 1: Use cookies.txt file if available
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

    # Strategy 2: Try each browser's cookies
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

    # Strategy 3: No cookies (will likely fail with bot detection)
    try:
        opts = dict(ydl_opts)
        with yt_dlp.YoutubeDL(opts) as ydl:
            return action(ydl)
    except Exception as e:
        if last_error is None:
            last_error = e

    # All strategies failed
    raise RuntimeError(
        "Could not access YouTube. All cookie sources failed.\n\n"
        "Fix: Install Firefox and log into YouTube on it,\n"
        "OR load a cookies.txt file using the button in the app.\n\n"
        f"Last error: {str(last_error)[:200] if last_error else 'Unknown'}"
    )


def sanitize_filename(title: str) -> str:
    """Remove characters that are invalid in Windows file names."""
    return re.sub(r'[\\/*?:"<>|]', "", title)


def fetch_video_info(url: str) -> dict:
    """
    Fetch metadata for a YouTube video without downloading it.

    Returns a dict with:
        - title: str
        - thumbnail: str (URL)
        - duration: int (seconds)
        - formats: list of dicts with keys: format_id, ext, resolution, filesize, note
    """
    base_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }

    info = _run_with_cookie_fallback(
        base_opts,
        lambda ydl: ydl.extract_info(url, download=False),
    )

    # Build a clean list of available formats
    seen = set()
    formats = []

    for f in info.get("formats", []):
        ext = f.get("ext", "")
        height = f.get("height")
        vcodec = f.get("vcodec", "none")
        acodec = f.get("acodec", "none")

        # Skip formats without video (except audio-only ones we'll handle separately)
        if vcodec == "none" and acodec == "none":
            continue

        # Video formats
        if height and vcodec != "none":
            label = f"{height}p"
            key = (label, "mp4")
            if key not in seen:
                seen.add(key)
                filesize = f.get("filesize") or f.get("filesize_approx") or 0
                formats.append({
                    "format_id": f.get("format_id", ""),
                    "ext": "mp4",
                    "resolution": label,
                    "filesize": filesize,
                    "note": f.get("format_note", ""),
                    "type": "video",
                    "height": height,
                    "has_audio": acodec != "none",
                })

    # Sort by resolution (highest first)
    formats.sort(key=lambda x: x.get("height", 0), reverse=True)

    # Add audio-only option
    formats.append({
        "format_id": "audio_only",
        "ext": "mp3",
        "resolution": "Audio Only",
        "filesize": 0,
        "note": "MP3 Audio",
        "type": "audio",
        "height": 0,
    })

    return {
        "title": info.get("title", "Unknown"),
        "thumbnail": info.get("thumbnail", ""),
        "duration": info.get("duration", 0),
        "channel": info.get("channel", "Unknown"),
        "formats": formats,
    }


def download_video(
    url: str,
    output_dir: str,
    format_choice: dict,
    progress_callback=None,
    title: str = "video",
):
    """
    Download a video or audio from YouTube.

    Args:
        url: YouTube video URL
        output_dir: Destination folder path
        format_choice: A dict from the formats list returned by fetch_video_info
        progress_callback: A callable(status_dict) called with download progress info.
            status_dict keys: status, downloaded_bytes, total_bytes, speed, eta, percentage
        title: Video title for the filename
    """

    safe_title = sanitize_filename(title)
    output_template = os.path.join(output_dir, f"{safe_title}.%(ext)s")

    def ydl_progress_hook(d):
        """Translate yt-dlp progress hooks into our callback format."""
        if progress_callback is None:
            return

        status = d.get("status", "")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes", 0)
            speed = d.get("speed") or 0
            eta = d.get("eta") or 0

            percentage = (downloaded / total * 100) if total > 0 else 0

            progress_callback({
                "status": "downloading",
                "downloaded_bytes": downloaded,
                "total_bytes": total,
                "speed": speed,
                "eta": eta,
                "percentage": min(percentage, 100),
            })

        elif status == "finished":
            progress_callback({
                "status": "finished",
                "downloaded_bytes": d.get("downloaded_bytes", 0),
                "total_bytes": d.get("total_bytes", 0),
                "speed": 0,
                "eta": 0,
                "percentage": 100,
            })

    is_audio = format_choice.get("type") == "audio"

    if is_audio:
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "format": "bestaudio/best",
            "outtmpl": output_template,
            "ffmpeg_location": os.getcwd(),  # Ensure it finds local ffmpeg.exe
            "progress_hooks": [ydl_progress_hook],
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        }
    else:
        height = format_choice.get("height", 720)
        fmt_id = format_choice.get("format_id", "")
        has_audio = format_choice.get("has_audio", False)

        # Build format string:
        # 1. Try exact format ID (if it has audio, use as is; if not, add bestaudio)
        # 2. Fallback to best video for that height + bestaudio
        # 3. Last resort: 'best'
        if has_audio:
            fmt_str = f"{fmt_id}/bestvideo[height<={height}]+bestaudio/best"
        else:
            fmt_str = f"{fmt_id}+bestaudio/bestvideo[height<={height}]+bestaudio/best"

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "format": fmt_str,
            "merge_output_format": "mp4",
            "outtmpl": output_template,
            "ffmpeg_location": os.getcwd(),  # Ensure it finds local ffmpeg.exe
            "progress_hooks": [ydl_progress_hook],
        }

    _run_with_cookie_fallback(ydl_opts, lambda ydl: ydl.extract_info(url, download=True))


def format_bytes(size_bytes: int) -> str:
    """Format bytes into a human-readable string."""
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
    """Format download speed into a human-readable string."""
    if speed_bytes <= 0:
        return "—"
    return f"{format_bytes(int(speed_bytes))}/s"


def format_eta(seconds: int) -> str:
    """Format ETA seconds into mm:ss."""
    if seconds <= 0:
        return "—"
    mins, secs = divmod(int(seconds), 60)
    return f"{mins:02d}:{secs:02d}"
