# FluxDown — The Automated Content Factory (Master Vision & Roadmap)

*This document serves as the master blueprint for the evolution of the FluxDown project. It synthesizes our brainstorming and the strategic research provided by Google's NotebookLM.*

## 1. The Core Vision
We are evolving FluxDown from a simple video downloader into a **disruptive, AI-driven micro-SaaS**. 
The goal is to build an **Automated Content Factory / Faceless Channel Engine**. This software will allow individuals to compete with larger media companies by automating video production using AI scriptwriting, voice cloning, and visual generation with minimal human labor.

## 2. The Tech Stack (Zero Budget / Local Processing)
To ensure we have $0 in API costs and absolute privacy/control, we are building a 100% local, open-source stack:
*   **Data Ingestion:** `yt-dlp` (Video/Audio extraction) + `CustomTkinter` (GUI)
*   **Transcription Layer:** `Whisper-Streaming` / Local OpenAI Whisper (Real-time subtitle generation)
*   **AI Brain / Logic:** `Ollama` running **Llama 3** (Scriptwriting, curation, summarizing)
*   **Assembly & Video Editing:** `FFmpeg` (Auto-cropping, splicing B-roll, hardcoding captions)

## 3. The Development Roadmap (Phases)

### Phase 1: Data Ingestion Engine (✅ COMPLETED)
- Build core downloader using Python and `yt-dlp`.
- Implement robust Windows DPAPI bypass (via `cookies.txt`).
- Establish seamless downloading of 1080p/4K content via local `FFmpeg` merging.

### Phase 2: The Local AI Brain (Next Up)
- **Task 1:** Integrate the local **Whisper AI** model into the Python backend to automatically generate perfectly timed `.srt` files for downloaded videos.
- **Task 2:** Install and integrate **Ollama (Llama 3)**. Build a bridge so the Python app can send the Whisper transcripts to Llama 3 to find "viral moments" or rewrite scripts.
- **Task 3:** Update the GUI to include a "Transcribe & Analyze" dashboard.

### Phase 3: The Assembly Line (Video Automation)
- **Task 1:** Use FFmpeg to automatically hard-code the generated AI captions onto the video (Alex Hormozi style).
- **Task 2:** Build an "Auto-Cropper" that takes 16:9 videos and crops them to 9:16 (Shorts/TikTok format), using OpenCV to keep the speaker centered.
- **Task 3:** Implement timestamp-based clipping (B-Roll extractor) so the app downloads and cuts only the exact 30-second clips requested by the AI.

### Phase 4: Go-To-Market (Zero Budget Strategy)
- Package the software into a freemium desktop app.
- Market organically to solo-entrepreneurs, agencies, and faceless channel creators as a "Business in a Box" that runs on their own hardware.
