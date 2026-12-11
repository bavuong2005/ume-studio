"""Phase 4: Generate YouTube chapters and extract verification frames from rendered MP4.

Outputs to artifacts/demo-v0.1.0/ (or DEMO_OUT_DIR):
  - youtube_chapters.txt
  - verify_frames/*.png (key timestamps for visual QA)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
_out_env = os.environ.get("DEMO_OUT_DIR")
OUT = Path(_out_env) if _out_env and Path(_out_env).is_absolute() else ROOT / (_out_env or "artifacts/demo-v0.1.0")
REMOTION_DIR = ROOT / "tools" / "demo-video"
FRAMES_DIR = OUT / "verify_frames"
FRAMES_DIR.mkdir(parents=True, exist_ok=True)

INTRO_SEC = 2.0


def fmt_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def find_ffmpeg() -> Path:
    compositor_ffmpeg = (
        REMOTION_DIR
        / "node_modules"
        / "@remotion"
        / "compositor-win32-x64-msvc"
        / "ffmpeg.exe"
    )
    if compositor_ffmpeg.exists():
        return compositor_ffmpeg
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    raise FileNotFoundError("Could not find ffmpeg.exe")


def generate_chapters_txt() -> Path:
    chapters = json.loads((OUT / "chapters.json").read_text(encoding="utf-8"))
    meta = json.loads((OUT / "recording_meta.json").read_text(encoding="utf-8"))

    lines = ["00:00 Mở đầu · Ume Studio v0.1.0"]
    for ch in chapters:
        ts = fmt_ts(INTRO_SEC + float(ch["start_sec"]))
        # Avoid duplicate 00:00 if any
        if ts == "00:00":
            ts = "00:02"
        lines.append(f"{ts} {ch['title']}")

    outro_ts = fmt_ts(INTRO_SEC + float(meta["clean_duration_seconds"]))
    lines.append(f"{outro_ts} Tổng kết · Ume Studio v0.1.0")

    dest = OUT / "youtube_chapters.txt"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {dest}")
    return dest


def extract_verify_frames() -> None:
    mp4 = OUT / "ume-studio-demo-v0.1.0.mp4"
    if not mp4.exists():
        raise FileNotFoundError(f"Rendered MP4 not found: {mp4}")

    ffmpeg = find_ffmpeg()
    targets = [
        ("01_intro_00m01s.png", 1.0),
        ("02_landing_00m03s.png", 2.8),
        ("03_vivi_drag_00m19s.png", 19.5),
        ("04_chat_streaming_00m46s.png", 46.5),
        ("05_virtual_audience_01m01s.png", 61.0),
        ("06_twitch_end_01m16s.png", 76.0),
    ]
    for name, sec in targets:
        out_png = FRAMES_DIR / name
        subprocess.run(
            [
                str(ffmpeg),
                "-y",
                "-ss",
                f"{sec:.2f}",
                "-i",
                str(mp4),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(out_png),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"Extracted {out_png.name} @ {sec:.2f}s")


def main() -> None:
    generate_chapters_txt()
    extract_verify_frames()


if __name__ == "__main__":
    main()
