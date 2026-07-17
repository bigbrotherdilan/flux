import flet as ft
import threading
import os
import requests
from downloader import (
    fetch_video_info,
    download_video,
    format_bytes,
    format_speed,
    format_eta,
    detect_platform,
)

# ─── Color Palette (Premium Dark) ──────────────────────────────────────────
BG_DARK = "#0d0f1a"
BG_CARD = "#161929"
BG_INPUT = "#1c2038"
ACCENT = "#6c5ce7"
ACCENT_GREEN = "#00cec9"
ERROR_RED = "#ff6b6b"
SUCCESS_GREEN = "#2ecc71"

# ─── Icons & Branding ──────────────────────────────────────────────────────
PLATFORM_ICONS = {
    "youtube": "play_circle_filled",
    "tiktok": "music_note",
    "instagram": "camera_alt",
    "facebook": "facebook",
    "twitter": "link",
    "other": "link"
}

PLATFORM_COLORS = {
    "youtube": "#FF0000",
    "tiktok": "#00f2ea",
    "instagram": "#E1306C",
    "facebook": "#1877F2",
    "twitter": "#000000",
    "other": ACCENT
}

def main(page: ft.Page):
    page.title = "FluxDown Mobile"
    page.bgcolor = BG_DARK
    page.padding = 20
    page.theme_mode = ft.ThemeMode.DARK
    
    # State
    video_info = None
    selected_format = None
    download_path = os.path.join(os.path.expanduser("~"), "Downloads")
    is_downloading = False

    # ── UI Components ──────────────────────────────────────────────────
    
    header = ft.Row(
        [
            ft.Icon("file_download", color=ACCENT, size=30),
            ft.Text("FluxDown", size=24, weight="bold", color="#ffffff"),
        ],
        alignment=ft.MainAxisAlignment.CENTER,
    )

    # Platform Icon Badge
    platform_icon = ft.Icon("link", color=ACCENT, size=40)
    platform_name = ft.Text("Universal Downloader", size=14, color="#b3ffffff")

    platform_indicator = ft.Container(
        content=ft.Row([platform_icon, platform_name], spacing=10, alignment=ft.MainAxisAlignment.CENTER),
        padding=ft.Padding(top=10, bottom=10, left=0, right=0),
    )

    url_input = ft.TextField(
        hint_text="Paste your link here...",
        border_color=BG_INPUT,
        bgcolor=BG_INPUT,
        border_radius=15,
        content_padding=20,
        suffix_icon="content_paste",
        on_change=lambda e: update_platform_indicator(e.control.value),
    )

    fetch_btn = ft.ElevatedButton(
        content=ft.Text("Fetch Video"),
        bgcolor=ACCENT,
        color="#ffffff",
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
        on_click=lambda _: start_fetch(),
    )

    # Info Card (Hidden by default)
    info_card = ft.Container(
        visible=False,
        bgcolor=BG_CARD,
        padding=20,
        border_radius=15,
        width=600, # Max width for tablets/desktop
        content=ft.Column([
            ft.Image(src="", border_radius=10),
            ft.Text("", size=18, weight="bold", max_lines=2),
            ft.Text("", color="#b3ffffff"),
            ft.Divider(color="#1affffff"),
            ft.Text("Choose Quality:", size=14, weight="bold"),
            ft.Dropdown(
                border_radius=10,
                options=[],
                on_select=lambda e: on_quality_change(e.data),
            ),
            ft.ElevatedButton(
                content=ft.Text("Download Now"),
                bgcolor=SUCCESS_GREEN,
                color="#ffffff",
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                on_click=lambda _: start_download(),
            )
        ])
    )

    # Progress Section (Hidden)
    progress_section = ft.Container(
        visible=False,
        bgcolor=BG_CARD,
        padding=20,
        border_radius=15,
        content=ft.Column([
            ft.Text("Downloading...", weight="bold"),
            ft.ProgressBar(value=0, color=ACCENT, bgcolor=BG_INPUT, height=10),
            ft.Row([
                ft.Text("0%", size=12),
                ft.Text("", size=12, text_align=ft.TextAlign.RIGHT),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        ])
    )

    # ── Logic ─────────────────────────────────────────────────────────

    def update_platform_indicator(url):
        platform = detect_platform(url)
        color = PLATFORM_COLORS.get(platform, ACCENT)
        icon = PLATFORM_ICONS.get(platform, "link")
        
        platform_icon.icon = icon
        platform_icon.color = color
        platform_name.value = f"{platform.capitalize()} detected"
        platform_name.color = color
        page.update()

    def start_fetch():
        url = url_input.value.strip()
        if not url: return
        
        fetch_btn.disabled = True
        fetch_btn.text = "Fetching..."
        info_card.visible = False
        page.update()
        
        threading.Thread(target=fetch_thread, args=(url,), daemon=True).start()

    def fetch_thread(url):
        nonlocal video_info
        try:
            video_info = fetch_video_info(url)
            
            # Update UI on main thread
            def update_ui():
                info_card.visible = True
                col = info_card.content
                col.controls[0].src = video_info["thumbnail"]
                col.controls[1].value = video_info["title"]
                col.controls[2].value = f"🎬 {video_info['channel']}"
                
                # Dropdown options
                dropdown = col.controls[5]
                dropdown.options = []
                for f in video_info["formats"]:
                    label = f"🎵 Audio Only" if f["type"] == "audio" else f"🎥 {f['resolution']} (MP4)"
                    dropdown.options.append(ft.dropdown.Option(key=label, text=label))
                
                if dropdown.options:
                    dropdown.value = dropdown.options[0].key
                    on_quality_change(dropdown.value)
                
                fetch_btn.disabled = False
                fetch_btn.text = "Fetch Video"
                page.update()
            
            page.run_task(update_ui)
        except Exception as e:
            page.show_snack_bar(ft.SnackBar(content=ft.Text(f"Error: {str(e)}"), bgcolor=ERROR_RED))
            fetch_btn.disabled = False
            fetch_btn.text = "Fetch Video"
            page.update()

    def on_quality_change(choice):
        nonlocal selected_format
        for f in video_info["formats"]:
            label = f"🎵 Audio Only" if f["type"] == "audio" else f"🎥 {f['resolution']} (MP4)"
            if label == choice:
                selected_format = f
                break

    def start_download():
        nonlocal is_downloading
        if is_downloading: return
        
        is_downloading = True
        progress_section.visible = True
        page.update()
        
        threading.Thread(target=download_thread, daemon=True).start()

    def download_thread():
        try:
            download_video(
                url=url_input.value.strip(),
                output_dir=download_path,
                format_choice=selected_format,
                progress_callback=progress_callback,
                title=video_info["title"],
            )
            page.run_task(download_complete)
        except Exception as e:
            page.show_snack_bar(ft.SnackBar(content=ft.Text(f"Download Error: {str(e)}"), bgcolor=ERROR_RED))
            is_downloading = False
            page.update()

    def progress_callback(data):
        pct = data.get("percentage", 0)
        speed = format_speed(data.get("speed", 0))
        eta = format_eta(data.get("eta", 0))
        
        col = progress_section.content
        col.controls[1].value = pct / 100
        col.controls[2].controls[0].value = f"{pct:.1f}%"
        col.controls[2].controls[1].value = f"{speed} • {eta}"
        page.update()

    def download_complete():
        nonlocal is_downloading
        is_downloading = False
        col = progress_section.content
        col.controls[0].value = "✅ Download Complete!"
        col.controls[0].color = SUCCESS_GREEN
        page.show_snack_bar(ft.SnackBar(content=ft.Text("Saved to Downloads folder!"), bgcolor=SUCCESS_GREEN))
        page.update()

    # Add components to page
    page.add(
        ft.Column([
            header,
            ft.Container(height=10),
            url_input,
            platform_indicator,
            fetch_btn,
            ft.Container(height=20),
            info_card,
            ft.Container(height=20),
            progress_section,
        ], scroll=ft.ScrollMode.AUTO)
    )

if __name__ == "__main__":
    # Run as a web app for testing responsiveness
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=8560)
