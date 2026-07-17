"""
FluxDown Web API — Flask backend for the PWA version.
Endpoints:
  POST /api/fetch       — Fetch video metadata
  POST /api/download    — Start a download (returns task_id)
  GET  /api/status/<id> — Poll download progress
  GET  /api/file/<id>   — Download the finished file
  POST /api/webhook/stripe — Stripe payment webhook (placeholder)
"""
import os, re, time, uuid, json, threading, shutil
from flask import Flask, request, jsonify, send_file, send_from_directory
from flask_cors import CORS
import yt_dlp

import utils.transport
import utils.session
app = Flask(__name__, static_folder="../frontend", static_url_path="")
CORS(app)

DOWNLOADS_DIR = os.path.join(os.path.dirname(__file__), "..", "downloads")
FFMPEG_PATH = shutil.which("ffmpeg") or ""

tasks = {}
tasks_lock = threading.Lock()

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
}

def detect_site(url: str) -> str:
    for name, pattern in SITE_PATTERNS.items():
        if re.search(pattern, url, re.IGNORECASE):
            return name
    return "Other"

def sanitize_filename(title: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", title).strip() or "video"

def run_ydl(url: str, opts: dict):
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=opts.get("skip_download", True))
    except Exception as e:
        raise RuntimeError(str(e))

@app.route("/api/fetch", methods=["POST"])
def api_fetch():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "No URL provided"}), 400

    try:
        opts = {"quiet": True, "no_warnings": True, "skip_download": True}
        info = run_ydl(url, opts)

        site = detect_site(url)
        is_playlist = info.get("_type") == "playlist"

        if is_playlist:
            entries = info.get("entries", [])
            return jsonify({
                "title": info.get("title", "Playlist"),
                "thumbnail": "",
                "duration": 0,
                "channel": info.get("uploader", "Unknown"),
                "site": site,
                "is_playlist": True,
                "entry_count": len(entries),
                "formats": [
                    {"format_id": "best", "resolution": "Highest Quality", "ext": "mp4", "type": "video", "height": 2160, "has_audio": True, "filesize": 0},
                    {"format_id": "audio_only", "resolution": "Audio Only (MP3)", "ext": "mp3", "type": "audio", "height": 0, "has_audio": True, "filesize": 0},
                ]
            })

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
                        "resolution": label,
                        "ext": "mp4",
                        "type": "video",
                        "height": height,
                        "has_audio": acodec != "none",
                        "filesize": f.get("filesize") or f.get("filesize_approx") or 0,
                    })

        formats.sort(key=lambda x: x.get("height", 0), reverse=True)
        formats.append({"format_id": "audio_only", "resolution": "Audio Only (MP3)", "ext": "mp3", "type": "audio", "height": 0, "has_audio": True, "filesize": 0})

        return jsonify({
            "title": info.get("title", "Unknown"),
            "thumbnail": info.get("thumbnail", ""),
            "duration": info.get("duration", 0),
            "channel": info.get("channel") or info.get("uploader", "Unknown"),
            "site": site,
            "is_playlist": False,
            "formats": formats,
        })
    except Exception as e:
        return jsonify({"error": str(e)[:300]}), 500

def download_worker(task_id: str, url: str, fmt: dict):
    try:
        task = tasks.get(task_id)
        if not task:
            return

        safe_title = sanitize_filename(task["title"])
        task["status"] = "downloading"
        output_template = os.path.join(DOWNLOADS_DIR, task_id, f"{safe_title}.%(ext)s")
        os.makedirs(os.path.join(DOWNLOADS_DIR, task_id), exist_ok=True)

        def progress_hook(d):
            nonlocal task
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes", 0)
                pct = (downloaded / total * 100) if total > 0 else 0
                with tasks_lock:
                    if task_id in tasks:
                        tasks[task_id].update({
                            "progress": min(pct, 100),
                            "downloaded": downloaded,
                            "total": total,
                            "speed": d.get("speed") or 0,
                            "eta": d.get("eta") or 0,
                        })

        is_audio = fmt.get("type") == "audio"
        ydl_opts = {
            "quiet": True, "no_warnings": True,
            "outtmpl": output_template,
            "progress_hooks": [progress_hook],
        }

        if is_audio:
            ydl_opts["format"] = "bestaudio/best"
            ydl_opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
            if FFMPEG_PATH:
                ydl_opts["ffmpeg_location"] = os.path.dirname(FFMPEG_PATH)
        else:
            height = fmt.get("height", 720)
            has_audio = fmt.get("has_audio", False)
            if has_audio:
                fmt_str = f"bestvideo[height<={height}]+bestaudio/best"
            else:
                fmt_str = f"bestvideo[height<={height}]+bestaudio/best"
            ydl_opts["format"] = fmt_str
            ydl_opts["merge_output_format"] = "mp4"
            if FFMPEG_PATH:
                ydl_opts["ffmpeg_location"] = os.path.dirname(FFMPEG_PATH)

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.extract_info(url, download=True)

        # Find the downloaded file
        out_dir = os.path.join(DOWNLOADS_DIR, task_id)
        files = [f for f in os.listdir(out_dir) if os.path.isfile(os.path.join(out_dir, f))]
        if files:
            task["file"] = os.path.join(out_dir, files[0])

        with tasks_lock:
            if task_id in tasks:
                tasks[task_id]["status"] = "complete"
                tasks[task_id]["progress"] = 100

    except Exception as e:
        with tasks_lock:
            if task_id in tasks:
                tasks[task_id]["status"] = "error"
                tasks[task_id]["error"] = str(e)[:300]

@app.route("/api/download", methods=["POST"])
def api_download():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    fmt = data.get("format")
    title = (data.get("title") or "video").strip()

    if not url or not fmt:
        return jsonify({"error": "URL and format are required"}), 400

    task_id = str(uuid.uuid4())[:8]
    task = {
        "id": task_id,
        "url": url,
        "title": title,
        "format": fmt,
        "status": "queued",
        "progress": 0,
        "downloaded": 0,
        "total": 0,
        "speed": 0,
        "eta": 0,
        "file": None,
        "error": None,
    }
    with tasks_lock:
        tasks[task_id] = task

    threading.Thread(target=download_worker, args=(task_id, url, fmt), daemon=True).start()
    return jsonify({"task_id": task_id})

@app.route("/api/status/<task_id>")
def api_status(task_id: str):
    with tasks_lock:
        task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    return jsonify({
        "status": task["status"],
        "progress": task["progress"],
        "downloaded": task["downloaded"],
        "total": task["total"],
        "speed": task["speed"],
        "eta": task["eta"],
        "error": task.get("error"),
    })

@app.route("/api/file/<task_id>")
def api_file(task_id: str):
    with tasks_lock:
        task = tasks.get(task_id)
    if not task or not task.get("file"):
        return jsonify({"error": "File not found"}), 404
    if not os.path.isfile(task["file"]):
        return jsonify({"error": "File no longer available"}), 404
    return send_file(task["file"], as_attachment=True)

@app.route("/api/cleanup/<task_id>", methods=["DELETE"])
def api_cleanup(task_id: str):
    with tasks_lock:
        task = tasks.pop(task_id, None)
    if task and task.get("file"):
        try:
            shutil.rmtree(os.path.dirname(task["file"]), ignore_errors=True)
        except Exception:
            pass
    return jsonify({"ok": True})

@app.route("/api/plans")
def api_plans():
    return jsonify({
        "plans": [
            {"id": "free", "name": "Free", "price": 0, "downloads_per_day": 5, "speed_limit": 0, "features": ["5 downloads/day", "Standard speed"]},
            {"id": "basic", "name": "Basic", "price": 4.99, "downloads_per_day": 50, "speed_limit": 0, "features": ["50 downloads/day", "High speed", "No ads"]},
            {"id": "pro", "name": "Pro", "price": 9.99, "downloads_per_day": -1, "speed_limit": 0, "features": ["Unlimited downloads", "Max speed", "No ads", "Priority support"]},
        ]
    })

@app.route("/api/create-checkout-session", methods=["POST"])
def api_create_checkout():
    data = request.get_json(silent=True) or {}
    plan_id = data.get("plan_id")
    prices = {"basic": 499, "pro": 999}
    if plan_id not in prices:
        return jsonify({"error": "Invalid plan"}), 400
    # Stripe integration placeholder
    return jsonify({
        "url": f"/payment?plan={plan_id}&amount={prices[plan_id]}"
    })

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_frontend(path):
    if path and os.path.isfile(os.path.join(app.static_folder, path)):
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")

if __name__ == "__main__":
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
