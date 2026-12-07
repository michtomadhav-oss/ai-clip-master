import os
import re
import json
import shutil
import subprocess
import uuid
from pathlib import Path

from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, HttpUrl

BASE = Path(__file__).resolve().parent
OUT = BASE / "output"
TMP = BASE / "tmp"
OUT.mkdir(exist_ok=True)
TMP.mkdir(exist_ok=True)
JOBS = {}
MODEL = os.getenv("WHISPER_MODEL", "base")

app = FastAPI(title="AI Clip Master Worker", version="0.2.0")
origins = [
    x.strip()
    for x in os.getenv(
        "ALLOWED_ORIGINS",
        "http://127.0.0.1:8765,http://localhost:8765"
    ).split(",")
    if x.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ProcessRequest(BaseModel):
    url: HttpUrl
    clip_count: int = 5
    clip_seconds: int = 40


def run(cmd):
    p = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    if p.returncode:
        raise RuntimeError(p.stdout[-3000:])
    return p.stdout


def timestamp(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def process_job(job_id, req):
    work = TMP / job_id
    work.mkdir(parents=True, exist_ok=True)
    try:
        JOBS[job_id]["status"] = "downloading"
        template = str(work / "source.%(ext)s")
        run([
            "yt-dlp", "--no-playlist",
            "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
            "--merge-output-format", "mp4",
            "-o", template, str(req.url)
        ])
        candidates = [
            p for p in work.glob("source.*")
            if p.suffix.lower() in [".mp4", ".mkv", ".webm", ".mov"]
        ]
        if not candidates:
            raise RuntimeError(
                "Downloaded video not found. Try another permitted video URL."
            )
        video = candidates[0]

        JOBS[job_id]["status"] = "transcribing"
        from faster_whisper import WhisperModel
        model = WhisperModel(MODEL, device="cpu", compute_type="int8")
        segments, info = model.transcribe(
            str(video), beam_size=3, vad_filter=True
        )
        transcript = [
            {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in segments
        ]
        if not transcript:
            raise RuntimeError("No speech detected. This MVP needs spoken audio.")

        JOBS[job_id]["status"] = "selecting moments"
        duration = max(15, min(int(req.clip_seconds), 60))
        step = max(10, duration // 2)
        max_end = max(x["end"] for x in transcript)
        expressive = [
            "हँ", "हाहा", "मजाक", "पागल", "अरे", "वाह", "क्यों",
            "क्या", "नहीं", "यार", "haha", "lol", "funny", "crazy",
            "wow", "no way", "what", "omg", "laugh"
        ]
        windows = []
        t = 0.0
        while t < max_end:
            end = min(t + duration, max_end)
            chunk = [
                x for x in transcript
                if x["end"] > t and x["start"] < end
            ]
            text = " ".join(x["text"] for x in chunk)
            if end - t >= min(12, duration * 0.55) and text.strip():
                low = text.lower()
                hits = sum(low.count(w.lower()) for w in expressive)
                punctuation = text.count("!") + text.count("?")
                density = len(text.split()) / max(1, end - t)
                score = hits * 3 + punctuation * 1.5 + min(density, 4)
                windows.append({
                    "start": t, "end": end, "text": text, "score": score
                })
            t += step

        windows.sort(key=lambda x: x["score"], reverse=True)
        chosen = []
        used = []
        for w in windows:
            if all(w["end"] <= a or w["start"] >= b for a, b in used):
                chosen.append(w)
                used.append((w["start"], w["end"]))
            if len(chosen) >= max(1, min(int(req.clip_count), 10)):
                break
        if not chosen:
            raise RuntimeError("Could not find suitable speech segments.")

        JOBS[job_id]["status"] = "rendering shorts"
        results = []
        for i, w in enumerate(sorted(chosen, key=lambda x: x["start"]), 1):
            clip_id = f"{job_id[:8]}_short_{i:02d}"
            ass = work / f"{clip_id}.ass"
            lines = [
                "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080",
                "PlayResY: 1920", "ScaledBorderAndShadow: yes", "",
                "[V4+ Styles]",
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
                "Style: Default,Arial,58,&H00FFFFFF,&H0000FFFF,&H00000000,&H90000000,1,0,1,4,1,2,80,80,220,1",
                "", "[Events]",
                "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
            ]
            for seg in transcript:
                a = max(seg["start"], w["start"])
                b = min(seg["end"], w["end"])
                if b > a:
                    caption = (
                        seg["text"].replace("{", "").replace("}", "")
                        .replace("\n", " ")
                    )
                    lines.append(
                        f"Dialogue: 0,{timestamp(a-w['start'])},"
                        f"{timestamp(b-w['start'])},Default,,0,0,0,,{caption}"
                    )
            ass.write_text("\n".join(lines), encoding="utf-8-sig")
            dest = OUT / f"{clip_id}.mp4"
            ass_path = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920,subtitles='{ass_path}'"
            )
            start = w["start"]
            length = w["end"] - w["start"]
            run([
                "ffmpeg", "-y", "-ss", str(start), "-i", str(video),
                "-t", str(length), "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                str(dest)
            ])
            results.append({
                "name": dest.name,
                "url": f"/api/download/{dest.name}",
                "score": round(w["score"], 1),
                "start": round(start, 1),
                "end": round(w["end"], 1),
                "transcript": w["text"][:500]
            })
        JOBS[job_id].update(status="completed", clips=results)
    except Exception as e:
        JOBS[job_id].update(status="error", error=str(e))
    finally:
        shutil.rmtree(work, ignore_errors=True)


@app.get("/api/health")
def health():
    return {"ok": True, "service": "AI Clip Master Worker", "model": MODEL}


@app.post("/api/jobs")
def create_job(req: ProcessRequest, bg: BackgroundTasks):
    job_id = str(uuid.uuid4())
    JOBS[job_id] = {"status": "queued", "clips": []}
    bg.add_task(process_job, job_id, req)
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found")
    return JOBS[job_id]


@app.get("/api/download/{filename}")
def download(filename: str):
    path = OUT / Path(filename).name
    if not path.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE.parent / "web" / "index.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
