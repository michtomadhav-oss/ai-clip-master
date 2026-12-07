# AI Clip Master — MICHTOMADHAV (Starter MVP)

A zero-cost hybrid prototype:
- Website UI can be hosted as a free static site.
- A Windows PC runs the processing worker.
- The browser UI talks to the worker at http://127.0.0.1:8765.

## Features
- Accepts a video URL through yt-dlp where downloading is permitted and technically available.
- Transcribes Hindi/English speech with faster-whisper.
- Ranks candidate sections with a simple transcript heuristic (not a trained funny-moment or virality detector).
- Renders 9:16 MP4 clips with burned-in speech subtitles.
- Saves exports under worker/output.

## Windows setup
1. Install Python 3.10 or 3.11 (enable Add Python to PATH).
2. Install FFmpeg and add its bin folder to PATH.
3. Double-click start_windows.bat.
4. On first run, wait for Python packages and the Whisper model to download.
5. Open http://127.0.0.1:8765 in your browser.
6. Paste an authorized video URL and click Create Shorts.

## Online hosting
The web/ folder can be deployed as a free static site (for example GitHub Pages). The worker remains on your PC in this MVP. A hosted HTTPS page may be prevented by browser security rules from calling a local HTTP worker; for the most reliable first test, open the local worker URL above. A free static host does not provide a reliable always-on video-processing backend.

## Limitations
This is a prototype, not a finished SaaS. It does not include a trained comedy classifier, face tracking, speaker diarization, karaoke captions, login, cloud processing, or automatic publishing. Clip scoring is heuristic and does not predict views.

Only process videos you own or have permission to edit and republish. Follow YouTube's terms and applicable copyright law. This project does not bypass DRM, private-video restrictions, or access controls.
