"""
settings_manager.py — Persistent app settings stored as JSON.
"""
import json, os

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fluxdown_settings.json")

DEFAULTS = {
    "download_path": os.path.join(os.path.expanduser("~"), "Downloads"),
    "speed_limit": 0,           # 0 = unlimited, else bytes/sec
    "fast_mode": False,
    "sponsorblock": False,
    "subtitles": "none",        # "none", "en", "auto", "all"
    "embed_subtitles": False,
    "smart_mp3_tags": True,
    "filename_cleanup": True,
    "max_concurrent": 3,
    "theme": "dark",            # "dark", "light", "midnight", "forest", "sunset"
    "accent_color": "#6c5ce7",
    "cookies_file": "",         # path to cookies.txt (persisted across restarts)
}


def load_settings() -> dict:
    """Load settings from disk, falling back to defaults."""
    settings = dict(DEFAULTS)
    try:
        if os.path.isfile(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            settings.update(saved)
    except Exception:
        pass
    return settings


def save_settings(settings: dict):
    """Save settings to disk."""
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def get_setting(key: str, default=None):
    """Get a single setting value."""
    s = load_settings()
    return s.get(key, default if default is not None else DEFAULTS.get(key))


def set_setting(key: str, value):
    """Set and persist a single setting value."""
    s = load_settings()
    s[key] = value
    save_settings(s)
