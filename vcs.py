"""
vcs.py — A lightweight, zero-dependency local Version Control System (VCS) for FluxDown.
Allows you to take snapshots, view history, and restore code when Git is not installed.
"""
import os
import sys
import shutil
import time
import json

BACKUP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".flux_vcs")
TRACKED_FILES = [
    "main.py",
    "downloader.py",
    "settings_manager.py",
    "history.py",
    "FluxDown.spec",
    "fluxdown_installer.iss"
]


def init():
    """Initialize the local backup repository."""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
        log_file = os.path.join(BACKUP_DIR, "log.json")
        with open(log_file, "w", encoding="utf-8") as f:
            json.dump([], f)
        print("[VCS] Local Flux VCS repository initialized successfully!")
    else:
        print("[VCS] Flux VCS is already initialized.")


def get_log() -> list:
    log_file = os.path.join(BACKUP_DIR, "log.json")
    if not os.path.exists(log_file):
        return []
    try:
        with open(log_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_log(log: list):
    log_file = os.path.join(BACKUP_DIR, "log.json")
    with open(log_file, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2, ensure_ascii=False)


def commit(message: str):
    """Save a snapshot of the current tracked files."""
    if not os.path.exists(BACKUP_DIR):
        print("[VCS] Error: VCS not initialized. Run 'python vcs.py init' first.")
        return

    # Check if tracked files exist
    files_to_copy = [f for f in TRACKED_FILES if os.path.isfile(f)]
    if not files_to_copy:
        print("[VCS] Warning: No tracked source files found to commit.")
        return

    timestamp = int(time.time())
    commit_name = f"commit_{timestamp}"
    commit_dir = os.path.join(BACKUP_DIR, commit_name)
    os.makedirs(commit_dir)

    for f in files_to_copy:
        shutil.copy2(f, os.path.join(commit_dir, f))

    log = get_log()
    commit_info = {
        "id": len(log),
        "folder": commit_name,
        "timestamp": timestamp,
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "message": message,
        "files": files_to_copy
    }
    log.insert(0, commit_info)  # Newest first
    save_log(log)

    print(f"[VCS] Commit #{commit_info['id']} created: '{message}'")
    print(f"      Saved {len(files_to_copy)} files at {commit_info['date']}")


def show_log():
    """Display commit history."""
    log = get_log()
    if not log:
        print("[VCS] No commits found yet. Use 'python vcs.py commit \"Message\"'")
        return

    print("--- FLUXDOWN VERSION HISTORY ---")
    print("=" * 55)
    for c in log:
        print(f" [Commit #{c['id']}]  Date: {c['date']}")
        print(f"   Message: '{c['message']}'")
        print(f"   Tracked Files: {', '.join(c['files'])}")
        print("-" * 55)


def restore(commit_id: int):
    """Restore code back to a specific commit ID."""
    log = get_log()
    target_commit = None
    for c in log:
        if c["id"] == commit_id:
            target_commit = c
            break

    if not target_commit:
        print(f"[VCS] Error: Commit #{commit_id} not found.")
        return

    commit_dir = os.path.join(BACKUP_DIR, target_commit["folder"])
    if not os.path.exists(commit_dir):
        print(f"[VCS] Error: Commit folder '{target_commit['folder']}' does not exist on disk.")
        return

    # Prompt user
    print(f"[VCS] WARNING: Restoring to Commit #{commit_id} will overwrite your current active files:")
    for f in target_commit["files"]:
        print(f"  - {f}")
    confirm = input("Are you absolutely sure you want to proceed? (yes/no): ").strip().lower()
    if confirm != "yes":
        print("[VCS] Restore cancelled.")
        return

    # Backup current state as an auto-save first
    auto_backup_dir = os.path.join(BACKUP_DIR, "pre_restore_autosave")
    if os.path.exists(auto_backup_dir):
        shutil.rmtree(auto_backup_dir)
    os.makedirs(auto_backup_dir)

    for f in TRACKED_FILES:
        if os.path.isfile(f):
            shutil.copy2(f, os.path.join(auto_backup_dir, f))

    # Perform restoration
    for f in target_commit["files"]:
        src = os.path.join(commit_dir, f)
        if os.path.isfile(src):
            shutil.copy2(src, f)

    print(f"[VCS] Code successfully restored to Commit #{commit_id} ('{target_commit['message']}')!")
    print("      A temporary autosave of your previous work was saved in .flux_vcs/pre_restore_autosave")


def print_help():
    print(" FluxDown Mini Version Control System (VCS)")
    print("=" * 45)
    print("Usage:")
    print("  python vcs.py init             -> Initialize the backup repository")
    print("  python vcs.py commit \"msg\"     -> Save a snapshot of the code")
    print("  python vcs.py log              -> Show commit history logs")
    print("  python vcs.py restore <id>     -> Restore files to a specific commit")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print_help()
        sys.exit(0)

    cmd = sys.argv[1].lower()

    if cmd == "init":
        init()
    elif cmd == "commit":
        if len(sys.argv) < 3:
            print("[VCS] Error: Missing commit message. Usage: python vcs.py commit \"My Message\"")
        else:
            commit(sys.argv[2])
    elif cmd == "log":
        show_log()
    elif cmd == "restore":
        if len(sys.argv) < 3:
            print("[VCS] Error: Missing commit ID. Usage: python vcs.py restore 0")
        else:
            try:
                cid = int(sys.argv[2])
                restore(cid)
            except ValueError:
                print("[VCS] Error: Commit ID must be an integer.")
    else:
        print_help()
