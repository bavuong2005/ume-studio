"""Prepare Remotion inputs from artifacts/demo-v0.1.0/ (or DEMO_OUT_DIR) into tools/demo-video/.

- Copies timeline_sync.json, events.json, recording_meta.json into src/generated/
- Copies audio/*.mp3 and studio_hero_capture.png into public/media/
- Trims raw.webm (removing trim_start_seconds) into public/media/clean_master.mp4
  using Remotion's bundled ffmpeg.exe so there is zero white screen at t=0.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
_out_env = os.environ.get("DEMO_OUT_DIR")
ARTIFACT_DIR = Path(_out_env) if _out_env and Path(_out_env).is_absolute() else ROOT / (_out_env or "artifacts/demo-v0.1.0")
REMOTION_DIR = ROOT / "tools" / "demo-video"
GEN_DIR = REMOTION_DIR / "src" / "generated"
MEDIA_DIR = REMOTION_DIR / "public" / "media"
AUDIO_DEST = MEDIA_DIR / "audio"

GEN_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DEST.mkdir(parents=True, exist_ok=True)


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
    raise FileNotFoundError("Could not find ffmpeg.exe in Remotion compositor or PATH")


def resync_timeline_from_existing_tts() -> None:
    """Keep existing TTS mp3 files & narration.json, refresh chapter timestamps from chapters.json."""
    chapters = json.loads((ARTIFACT_DIR / "chapters.json").read_text(encoding="utf-8"))
    narration_list = json.loads((ARTIFACT_DIR / "narration.json").read_text(encoding="utf-8"))
    narration_by_id = {item["id"]: item for item in narration_list}

    sync_entries = []
    for ch in chapters:
        cid = ch["id"]
        nar = narration_by_id[cid]
        v_start = float(ch["start_sec"])
        v_end = float(ch["end_sec"])
        v_dur = round(v_end - v_start, 3)
        a_dur = float(nar["audio_duration_sec"])
        slack = round(v_dur - a_dur, 3)
        sync_entries.append(
            {
                "id": cid,
                "title": ch["title"],
                "video_start_sec": v_start,
                "video_end_sec": v_end,
                "video_duration_sec": v_dur,
                "audio_file": nar["audio_file"],
                "audio_duration_sec": a_dur,
                "slack_sec": slack,
                "needs_hold_sec": round(max(0.0, a_dur + 0.35 - v_dur), 3),
                "subtitle": nar["subtitle"],
            }
        )
        print(f"[sync:{cid}] video={v_dur:.2f}s | audio={a_dur:.2f}s | slack={slack:+.2f}s")

    (ARTIFACT_DIR / "timeline_sync.json").write_text(
        json.dumps(sync_entries, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main() -> None:
    resync_timeline_from_existing_tts()

    for name in ("timeline_sync.json", "events.json", "recording_meta.json"):
        shutil.copy2(ARTIFACT_DIR / name, GEN_DIR / name)

    for mp3 in (ARTIFACT_DIR / "audio").glob("*.mp3"):
        shutil.copy2(mp3, AUDIO_DEST / mp3.name)

    hero_png = ARTIFACT_DIR / "studio_hero_capture.png"
    if hero_png.exists():
        shutil.copy2(hero_png, MEDIA_DIR / hero_png.name)

    meta = json.loads((ARTIFACT_DIR / "recording_meta.json").read_text(encoding="utf-8"))
    trim_start = float(meta["trim_start_seconds"])
    ffmpeg = find_ffmpeg()

    clean_mp4 = MEDIA_DIR / "clean_master.mp4"
    cmd = [
        str(ffmpeg),
        "-y",
        "-ss",
        f"{trim_start:.3f}",
        "-i",
        str(ARTIFACT_DIR / "raw.webm"),
        "-fps_mode",
        "cfr",
        "-r",
        "60",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-g",
        "10",
        "-bf",
        "0",
        "-an",
        str(clean_mp4),
    ]
    print(f"Trimming raw.webm at {trim_start:.3f}s (60fps CFR, crf=15, g=10, bf=0) -> {clean_mp4}")
    subprocess.run(cmd, check=True)
    print(f"Prepared Remotion assets successfully: {clean_mp4} ({clean_mp4.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
