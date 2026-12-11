"""Generate YouTube Multi-Language Audio dubs (EN, JA), SRT subtitles (VI, EN, JA),
and translated YouTube chapters without re-rendering the master MP4.

Reads from artifacts/demo-v0.1.0/ (or DEMO_OUT_DIR):
  - ume-studio-demo-v0.1.0.mp4 (exact target duration via ffprobe)
  - timeline_sync.json
  - recording_meta.json

Outputs to artifacts/demo-v0.1.0/ (or DEMO_OUT_DIR):
  - audio_en/<chapter_id>.mp3, audio_ja/<chapter_id>.mp3
  - dub_en.mp3, dub_ja.mp3 (exact duration matching MP4)
  - subtitles_vi.srt, subtitles_en.srt, subtitles_ja.srt
  - youtube_chapters_en.txt, youtube_chapters_ja.txt
  - multilang_meta.json
"""
from __future__ import annotations

import asyncio
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import edge_tts
from mutagen.mp3 import MP3

ROOT = Path(__file__).resolve().parents[1]
_out_env = os.environ.get("DEMO_OUT_DIR")
OUT = Path(_out_env) if _out_env and Path(_out_env).is_absolute() else ROOT / (_out_env or "artifacts/demo-v0.1.0")
REMOTION_DIR = ROOT / "tools" / "demo-video"

INTRO_SEC = 2.0
LEAD_IN_SEC = 8 / 60  # Matches Math.round(0.13 * 60) / 60 in DemoVideo.tsx
MP4_NAME = "ume-studio-demo-v0.1.0.mp4"

VOICES = {
    "en": "en-US-AvaNeural",
    "ja": "ja-JP-NanamiNeural",
}

MULTILANG_SCRIPTS: dict[str, dict[str, dict[str, str]]] = {
    "landing_intro": {
        "vi": {
            "title": "Mở đầu · Landing Page & Trợ lý Vivi",
            "text": (
                "Chào mừng đến với Ume Studio v0.1.0, "
                "không gian trợ lý AI dành cho streamer và nhà sáng tạo."
            ),
        },
        "en": {
            "title": "Intro · Landing Page & Vivi Assistant",
            "text": (
                "Welcome to Ume Studio, "
                "a Pastel OS AI workspace for streamers and creators."
            ),
        },
        "ja": {
            "title": "オープニング・ランディングページ＆アシスタント Vivi",
            "text": (
                "Ume Studio へようこそ。"
                "配信者向けの Pastel OS AI ワークスペースです。"
            ),
        },
    },
    "landing_theme": {
        "vi": {
            "title": "Chuyển giao diện Sáng / Tối & Mở Studio",
            "text": (
                "Giao diện chuyển đổi mượt mà giữa chế độ sáng pastel và tối midnight, "
                "sẵn sàng mở thẳng vào không gian Studio."
            ),
        },
        "en": {
            "title": "Light / Dark Theme & Launching Studio",
            "text": (
                "Switch effortlessly between pastel light and midnight dark modes, "
                "then jump straight into the Studio workspace."
            ),
        },
        "ja": {
            "title": "ライト／ダーク切替＆Studio 起動",
            "text": (
                "パステルライトとミッドナイトダークを滑らかに切り替え、"
                "そのまま Studio へ入れます。"
            ),
        },
    },
    "studio_vivi": {
        "vi": {
            "title": "Không gian Studio & Tương tác avatar Vivi",
            "text": (
                "Bên trong Studio là trợ lý Vivi đầy sinh động. "
                "Bạn có thể chạm để nhận phản hồi nhanh, hoặc kéo ngang để lật avatar và mở khung trò chuyện."
            ),
        },
        "en": {
            "title": "Studio Workspace & Vivi Avatar Interaction",
            "text": (
                "Inside Studio, meet your interactive companion Vivi with crisp Sakuga VFX. "
                "Click for instant reactions, or drag horizontally to flip her avatar and pop open chat."
            ),
        },
        "ja": {
            "title": "Studio 空間＆Vivi アバター操作",
            "text": (
                "Studio では Sakuga VFX 付きの Vivi が迎えてくれます。"
                "クリックで反応し、横ドラッグで反転とチャットが開きます。"
            ),
        },
    },
    "studio_theme_lang": {
        "vi": {
            "title": "Chế độ Midnight tối & Đổi ngôn ngữ EN / VI",
            "text": (
                "Mọi thao tác chuyển giao diện sáng tối hay đổi ngôn ngữ giữa tiếng Anh và tiếng Việt "
                "đều diễn ra tức thì, không cần tải lại trang."
            ),
        },
        "en": {
            "title": "Midnight Dark Mode & Instant Language Switch",
            "text": (
                "Toggle midnight dark mode or switch languages between English and Vietnamese "
                "instantly, without ever reloading the page."
            ),
        },
        "ja": {
            "title": "ミッドナイトダーク＆多言語即時切替",
            "text": (
                "ダークモードの切り替えや英語・ベトナム語の言語変更も、"
                "ページを再読み込みせずに一瞬で反映されます。"
            ),
        },
    },
    "chat_streaming": {
        "vi": {
            "title": "Tham số suy luận & Chat streaming với AI",
            "text": (
                "Bạn dễ dàng tinh chỉnh nhiệt độ suy luận, thiết lập system prompt "
                "và trò chuyện trực tiếp với phản hồi streaming rõ ràng, mạch lạc."
            ),
        },
        "en": {
            "title": "Inference Controls & Streaming AI Chat",
            "text": (
                "Fine-tune inference temperature, customize your system prompt, "
                "and chat live with clean, responsive streaming replies."
            ),
        },
        "ja": {
            "title": "推論パラメータ調整＆AI ストリーミングチャット",
            "text": (
                "推論の温度やシステムプロンプトを自在に調整し、"
                "見やすいストリーミング応答で AI と対話できます。"
            ),
        },
    },
    "virtual_audience": {
        "vi": {
            "title": "Virtual Audience · Khán giả ảo & Dry-run",
            "text": (
                "Chuyển sang Virtual Audience, Ume Studio cho phép giả lập phòng chat khán giả thông minh "
                "với nhiều tính cách khác nhau. Bạn có thể chạy thử dry-run, gửi tín hiệu điều hướng kịch bản, "
                "tạm dừng hoặc kết thúc phiên tập duyệt ngay trên một bảng điều khiển."
            ),
        },
        "en": {
            "title": "Virtual Audience · Simulated Viewers & Dry-run",
            "text": (
                "In Virtual Audience, Ume Studio simulates a lively chat room with multiple AI viewer personas. "
                "Run safe dry-run rehearsals, send live host cues to steer the conversation, "
                "and pause or stop your session from one unified control deck."
            ),
        },
        "ja": {
            "title": "Virtual Audience・仮想視聴者＆dry-run 演習",
            "text": (
                "Virtual Audience では、個性豊かな AI 視聴者によるチャット欄を再現できます。"
                "安全な dry-run でリハーサルを行い、ホストのキューで話題を誘導しながら、"
                "一時停止や終了も一つのパネルで管理できます。"
            ),
        },
    },
    "twitch_bot": {
        "vi": {
            "title": "Twitch Bot · Cấu hình & Xem trước Offline",
            "text": (
                "Cuối cùng là Twitch Bot tích hợp sẵn chế độ xem trước offline, "
                "giúp kiểm tra toàn bộ cấu hình an toàn trước khi lên sóng."
            ),
        },
        "en": {
            "title": "Twitch Bot · Configuration & Offline Preview",
            "text": (
                "Finally, the built-in Twitch Bot includes an offline preview mode, "
                "letting you verify every setting safely before going live."
            ),
        },
        "ja": {
            "title": "Twitch Bot・設定＆オフラインプレビュー",
            "text": (
                "最後に Twitch Bot はオフラインプレビュー機能を搭載しており、"
                "本番配信前にすべての設定を安全に確認できます。"
            ),
        },
    },
}

INTRO_OUTRO_TITLES = {
    "en": ("Intro · Ume Studio v0.1.0", "Outro · Ume Studio v0.1.0"),
    "ja": ("イントロ・Ume Studio v0.1.0", "エンディング・Ume Studio v0.1.0"),
}


def find_bin(name: str) -> Path:
    compositor = (
        REMOTION_DIR
        / "node_modules"
        / "@remotion"
        / "compositor-win32-x64-msvc"
        / f"{name}.exe"
    )
    if compositor.exists():
        return compositor
    found = shutil.which(name)
    if found:
        return Path(found)
    raise FileNotFoundError(f"Could not find {name}")


def probe_duration(media_path: Path) -> float:
    ffprobe = find_bin("ffprobe")
    out = subprocess.check_output(
        [
            str(ffprobe),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return float(out)


async def synth_with_retry(voice: str, text: str, rate: str, dest: Path) -> float:
    last_err: Exception | None = None
    for attempt in range(1, 6):
        try:
            communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            await communicate.save(str(dest))
            return round(float(MP3(str(dest)).info.length), 3)
        except Exception as exc:
            last_err = exc
            wait_s = 1.5 * attempt
            print(f"  [retry {attempt}/5] {dest.name} ({rate}): {exc} -> wait {wait_s:.1f}s", flush=True)
            await asyncio.sleep(wait_s)
    raise RuntimeError(f"TTS failed for {dest.name}: {last_err}")


async def generate_lang_chapters(lang: str, timeline: list[dict]) -> list[dict]:
    voice = VOICES[lang]
    audio_dir = OUT / f"audio_{lang}"
    audio_dir.mkdir(parents=True, exist_ok=True)
    results = []

    for idx, ch in enumerate(timeline):
        if idx > 0:
            await asyncio.sleep(0.7)
        cid = ch["id"]
        text = MULTILANG_SCRIPTS[cid][lang]["text"]
        video_dur = float(ch["video_duration_sec"])
        max_allowed = max(1.0, video_dur - 0.25)
        dest = audio_dir / f"{cid}.mp3"

        rate_pct = 2
        dur = await synth_with_retry(voice, text, f"+{rate_pct}%", dest)

        # Auto-adjust rate upward if chapter audio exceeds available slot
        for _ in range(3):
            if dur <= max_allowed:
                break
            needed = math.ceil(((dur / max_allowed) - 1.0) * 100.0) + rate_pct + 4
            rate_pct = min(30, max(rate_pct + 4, needed))
            await asyncio.sleep(0.6)
            dur = await synth_with_retry(voice, text, f"+{rate_pct}%", dest)

        slack = round(video_dur - dur, 3)
        print(
            f"[{lang}:{cid}] video={video_dur:.2f}s | audio={dur:.2f}s | rate=+{rate_pct}% | slack={slack:+.2f}s",
            flush=True,
        )
        results.append(
            {
                "id": cid,
                "voice": voice,
                "rate": f"+{rate_pct}%",
                "audio_path": str(dest),
                "audio_duration_sec": dur,
                "video_start_sec": float(ch["video_start_sec"]),
                "video_end_sec": float(ch["video_end_sec"]),
                "video_duration_sec": video_dur,
                "slack_sec": slack,
                "text": text,
            }
        )
    return results


def build_dub_track(lang: str, entries: list[dict], target_sec: float) -> Path:
    ffmpeg = find_bin("ffmpeg")
    out_mp3 = OUT / f"dub_{lang}.mp3"

    cmd = [
        str(ffmpeg),
        "-y",
        "-f",
        "lavfi",
        "-t",
        f"{target_sec:.3f}",
        "-i",
        "anullsrc=r=48000:cl=stereo",
    ]
    for item in entries:
        cmd.extend(["-i", item["audio_path"]])

    filters = []
    mix_labels = ["[0:a]"]
    for idx, item in enumerate(entries, start=1):
        start_ms = round((INTRO_SEC + item["video_start_sec"] + LEAD_IN_SEC) * 1000)
        filters.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"adelay={start_ms}|{start_ms}[a{idx}]"
        )
        mix_labels.append(f"[a{idx}]")

    n_inputs = len(entries) + 1
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={n_inputs}:duration=first:dropout_transition=0:normalize=0,"
        f"atrim=0:{target_sec:.3f},asetpts=PTS-STARTPTS[out]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_mp3),
        ]
    )
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    actual_dur = probe_duration(out_mp3)
    print(f"Built {out_mp3.name}: duration={actual_dur:.3f}s (target MP4={target_sec:.3f}s)", flush=True)
    return out_mp3


def fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def split_sentences(text: str, lang: str) -> list[str]:
    if lang == "ja":
        parts = [p.strip() for p in re.split(r"(?<=。)", text) if p.strip()]
    else:
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return parts if parts else [text.strip()]


def write_srt(lang: str, entries: list[dict], target_sec: float) -> Path:
    dest = OUT / f"subtitles_{lang}.srt"
    blocks = []
    cue_num = 1

    for item in entries:
        start = INTRO_SEC + item["video_start_sec"] + LEAD_IN_SEC
        hard_end = min(target_sec - 0.1, INTRO_SEC + item["video_end_sec"] - 0.08)
        spoken_end = min(hard_end, start + item["audio_duration_sec"] + 0.15)
        span = max(0.8, spoken_end - start)

        sentences = split_sentences(item["text"], lang)
        total_chars = sum(len(s) for s in sentences)
        cursor = start
        for idx, sent in enumerate(sentences):
            weight = len(sent) / max(1, total_chars)
            seg_end = spoken_end if idx == len(sentences) - 1 else cursor + span * weight
            blocks.append(
                f"{cue_num}\n"
                f"{fmt_srt_time(cursor)} --> {fmt_srt_time(seg_end)}\n"
                f"{sent}\n"
            )
            cue_num += 1
            cursor = seg_end

    dest.write_text("\n".join(blocks), encoding="utf-8")
    print(f"Wrote {dest.name} ({cue_num - 1} cues)", flush=True)
    return dest


def fmt_yt_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def write_yt_chapters(lang: str, timeline: list[dict], clean_dur: float) -> Path:
    intro_title, outro_title = INTRO_OUTRO_TITLES[lang]
    lines = [f"00:00 {intro_title}"]
    for ch in timeline:
        ts = fmt_yt_ts(INTRO_SEC + float(ch["video_start_sec"]))
        if ts == "00:00":
            ts = "00:02"
        title = MULTILANG_SCRIPTS[ch["id"]][lang]["title"]
        lines.append(f"{ts} {title}")
    lines.append(f"{fmt_yt_ts(INTRO_SEC + clean_dur)} {outro_title}")

    dest = OUT / f"youtube_chapters_{lang}.txt"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {dest.name}", flush=True)
    return dest


async def main() -> None:
    mp4_path = OUT / MP4_NAME
    if not mp4_path.exists():
        raise FileNotFoundError(f"Master MP4 not found: {mp4_path}")

    target_sec = probe_duration(mp4_path)
    timeline = json.loads((OUT / "timeline_sync.json").read_text(encoding="utf-8"))
    meta = json.loads((OUT / "recording_meta.json").read_text(encoding="utf-8"))
    clean_dur = float(meta["clean_duration_seconds"])

    print(f"Target MP4: {mp4_path.name} ({target_sec:.3f}s)", flush=True)

    en_entries = await generate_lang_chapters("en", timeline)
    ja_entries = await generate_lang_chapters("ja", timeline)

    build_dub_track("en", en_entries, target_sec)
    build_dub_track("ja", ja_entries, target_sec)

    # Build VI entries from existing timeline_sync.json for subtitles_vi.srt
    vi_entries = [
        {
            "id": ch["id"],
            "video_start_sec": float(ch["video_start_sec"]),
            "video_end_sec": float(ch["video_end_sec"]),
            "audio_duration_sec": float(ch["audio_duration_sec"]),
            "text": MULTILANG_SCRIPTS[ch["id"]]["vi"]["text"],
        }
        for ch in timeline
    ]

    write_srt("vi", vi_entries, target_sec)
    write_srt("en", en_entries, target_sec)
    write_srt("ja", ja_entries, target_sec)

    write_yt_chapters("en", timeline, clean_dur)
    write_yt_chapters("ja", timeline, clean_dur)

    summary = {
        "master_mp4": MP4_NAME,
        "target_duration_sec": round(target_sec, 3),
        "intro_offset_sec": INTRO_SEC,
        "lead_in_sec": round(LEAD_IN_SEC, 4),
        "en": en_entries,
        "ja": ja_entries,
    }
    (OUT / "multilang_meta.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Multi-language dubs, SRTs, and YouTube chapters generated successfully!", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
