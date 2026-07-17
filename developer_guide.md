# FluxDown v3.0 — Comprehensive Developer Guide & Codebase Documentation

Welcome to the **FluxDown v3.0** developer documentation. This guide details the codebase architecture, data flow, advanced features (like SponsorBlock, local VCS, and pause/resume mechanisms), and compilation/deployment procedures.

---

## 📂 Codebase Directory Structure

```
videodownload/
│
├── main.py                 # Application entrypoint & CustomTkinter Tabbed UI
├── downloader.py           # Core download, metadata fetching, & tagger engine (yt-dlp wrapper)
├── settings_manager.py     # JSON-based persistent application settings
├── history.py              # Persistent download history logger
├── vcs.py                  # Custom mini offline Version Control System
│
├── .gitignore              # Rules for Git tracking
├── FluxDown.spec           # PyInstaller executable build specification
├── fluxdown_installer.iss  # Inno Setup professional Windows Installer script
│
├── ffmpeg.exe              # Embedded FFmpeg binary (for merging video + audio streams)
├── ffprobe.exe             # Embedded FFprobe binary (for stream parsing)
├── fluxdown.ico            # Main application icon
├── README.txt              # Standard end-user troubleshooting & guide (packaged in installer)
│
└── venv/                   # Local Python Virtual Environment (ignored in Git)
```

---

## 🏗️ Architecture & Component Details

### 1. `main.py` (UI & Orchestration)
*   **Role**: Entrypoint of the application. It creates the modern dark-themed window and structures it into three high-performance tabs (`Download`, `History`, `Settings`).
*   **Key Classes**:
    *   `VideoDownloaderApp(ctk.CTk)`: The main window class. Manages the global state, thread pools, active download counters, tabviews, and handles clean window exits.
    *   `FetchedVideoCard(ctk.CTkFrame)`: Instantiated dynamically when video info is loaded. Each card displays its own thumbnail, site title, video details, quality options menu, and download command trigger.
    *   `DownloadItemCard(ctk.CTkFrame)`: Visualizes a running download with an animated progress bar, real-time speed, ETA, and completed status. Includes a custom pause/resume button.
    *   `HistoryItemCard(ctk.CTkFrame)`: Populated on the history tab showing completed files with options to open them or reveal them in Windows Explorer.
*   **Clipboard Auto-Detection**:
    *   Polled safely when the application window receives focus (`<FocusIn>` event bound directly to Tkinter).
    *   Does a lightweight pattern match against known sites (via `downloader.SITE_PATTERNS`). If a match is found, it slides open a visual banner asking the user to one-click fetch it.

### 2. `downloader.py` (The Heavy-Lifter Engine)
*   **Role**: Interfaces with `yt-dlp` to fetch metadata, compile custom download configs, and post-process output files using embedded FFmpeg tools.
*   **Key Workflows**:
    *   **Universal Support**: Leverages `yt-dlp` to download from 1800+ sites. Dynamically identifies URLs via `detect_site(url)` and maps them to clean site tags.
    *   **Advanced Cookie Extraction**: Avoids modern Windows app-bound browser encryption by automatically attempting to extract session cookies in an order of reliability: `Firefox` ➔ `Edge` ➔ `Chrome` ➔ `Brave` ➔ `Opera` ➔ `cookies.txt` (local file) ➔ No cookies (fallback).
    *   **SponsorBlock Integration**: Passes community API categories directly to `yt-dlp`'s `--sponsorblock-remove` processor to slice out sponsors, self-promos, and intros.
    *   **Subtitle Integration**: Fetches requested languages and utilizes FFmpeg post-processors to embed subtitles directly into the `.mp4` container.
    *   **Bandwidth Limiting**: Restricts the maximum download speed using `ratelimit` options.
    *   **Smart MP3 Tagging**:
        *   Uses `mutagen.mp3` and `mutagen.id3` to write metadata headers.
        *   Downloads the video thumbnail, crops it, and writes it directly inside the MP3 metadata header as visual **Cover Art**.

### 3. `settings_manager.py` (Persistent Configuration)
*   **Role**: Handles loading, updating, and saving all customization options.
*   **Mechanism**: Stores values in a clean local `fluxdown_settings.json` file in the root. 
*   **Configuration Keys**:
    *   `download_path` (string)
    *   `speed_limit` (integer, bytes per second)
    *   `fast_mode` (boolean)
    *   `sponsorblock` (boolean)
    *   `subtitles` (string: `"none"`, `"en"`, `"auto"`, `"all"`)
    *   `embed_subtitles` (boolean)
    *   `smart_mp3_tags` (boolean)
    *   `filename_cleanup` (boolean)
    *   `theme` (string: `"dark"`, `"light"`)

### 4. `history.py` (Download Log Persistence)
*   **Role**: Tracks completed downloads so users can find their files later.
*   **Mechanism**: Appends new logs to `download_history.json`. It is capped at `500` entries to prevent database bloating, auto-rotating older records out.

---

## ⏸️ Thread Pause & Resume Mechanism

Because `yt-dlp` runs synchronously on its download thread, standard execution is difficult to interrupt without killing the thread. FluxDown implements a highly elegant, non-intrusive **Event-based Thread Pause**:

1.  Each `DownloadItemCard` instantiates a `threading.Event()` called `pause_event` which is set to `True` by default (`self.pause_event.set()`).
2.  When the user clicks the pause button `⏸`, the card calls `self.pause_event.clear()`, which blocks the event.
3.  Inside the `downloader.py` download progress hook, the progress callback runs periodically:
    ```python
    def cb(data):
        card.pause_event.wait()  # Blocks the yt-dlp execution thread here if paused!
        self.after(0, lambda d=data: card.update_progress(d))
    ```
4.  When `pause_event.wait()` is called while the event is cleared, it suspends execution of the yt-dlp download thread, pausing the download.
5.  When the user resumes `▶`, `self.pause_event.set()` is called, unblocking the thread instantly.

---

## 🚀 Build, Packaging, & Deployment

Follow these steps to package the application for distribution:

### 1. Rebuild the Executable (PyInstaller)
Compile all Python files into a single, standalone Windows `.exe` with embedded FFmpeg binaries:
```powershell
.\venv\Scripts\pyinstaller.exe FluxDown.spec --noconfirm
```
*   This reads the `FluxDown.spec` instructions and packages `main.py` along with `ffmpeg.exe` and `ffprobe.exe` into a single binary file located at `dist/FluxDown.exe`.

### 2. Package the Windows Installer (Inno Setup)
To compile the professional Windows Setup Wizard (`FluxDown_Setup.exe`):
1.  Open the **Inno Setup Compiler** on your Windows PC.
2.  Open the file: `c:\Users\BIG BROTHER\videodownload\fluxdown_installer.iss`.
3.  Click **Build ➔ Compile** (or press `Ctrl+F9`).
4.  Inno Setup will output the finalized `FluxDown_Setup.exe` installer file in the root directory.

---

## 🔄 Custom Version Control System (`vcs.py`) Reference

If standard Git is unavailable, you can use the lightweight, zero-dependency `vcs.py` built for this workspace.

*   **Initialize VCS**:
    ```powershell
    python vcs.py init
    ```
*   **Commit Changes**:
    ```powershell
    python vcs.py commit "Your message describing what you changed"
    ```
*   **Show Logs**:
    ```powershell
    python vcs.py log
    ```
*   **Restore to a past Commit ID**:
    ```powershell
    python vcs.py restore <commit_id>
    ```

---

## 📝 Key Developer Contacts & Notes
*   **yt-dlp Upgrades**: If video downloads ever fail due to sudden changes in YouTube's API, simply update the core engine within the virtual environment:
    ```powershell
    .\venv\Scripts\python.exe -m pip install --upgrade yt-dlp
    ```
*   **Styling & CustomTkinter**: Modern widgets are custom-tailored with a rich glassmorphism color palette configured directly in `main.py` to maintain consistent colors across light and dark settings.
