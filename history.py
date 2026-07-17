"""
history.py — Download history manager. Stores completed downloads in a JSON file.
"""
import json, os, time

HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "download_history.json")


def _load_all() -> list:
    try:
        if os.path.isfile(HISTORY_FILE):
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return []


def _save_all(records: list):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def add_record(title: str, url: str, file_path: str, site: str = "",
               quality: str = "", thumbnail: str = "", duration: int = 0):
    """Add a completed download to history."""
    records = _load_all()
    records.insert(0, {
        "title": title,
        "url": url,
        "file_path": file_path,
        "site": site,
        "quality": quality,
        "thumbnail": thumbnail,
        "duration": duration,
        "timestamp": time.time(),
        "date": time.strftime("%Y-%m-%d %H:%M"),
    })
    # Keep last 500 entries
    _save_all(records[:500])


def get_history(limit: int = 100) -> list:
    """Get recent download history."""
    return _load_all()[:limit]


def clear_history():
    """Clear all history."""
    _save_all([])


def remove_record(index: int):
    """Remove a single record by index."""
    records = _load_all()
    if 0 <= index < len(records):
        records.pop(index)
        _save_all(records)
