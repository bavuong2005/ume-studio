"""Phase 2: Generate Vietnamese AI voiceover (Edge-TTS) and sync timeline metadata.

Reads artifacts/demo-v0.1.0/chapters.json (or DEMO_OUT_DIR) and generates:
  - narration.json
  - audio/<chapter_id>.mp3
  - timeline_sync.json
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import edge_tts
from mutagen.mp3 import MP3

ROOT = Path(__file__).resolve().parents[1]
_out_env = os.environ.get("DEMO_OUT_DIR")
OUT = Path(_out_env) if _out_env and Path(_out_env).is_absolute() else ROOT / (_out_env or "artifacts/demo-v0.1.0")
AUDIO_DIR = OUT / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

VOICE = "vi-VN-HoaiMyNeural"
RATE = "+8%"

NARRATION_BY_ID: dict[str, dict[str, str]] = {
    "landing_intro": {
        "text": (
            "Chào mừng đến với Ume Studio v0.1.0, "
            "không gian trợ lý AI dành cho streamer và nhà sáng tạo."
        ),
        "subtitle": "Ume Studio v0.1.0 — Không gian trợ lý AI dành cho streamer và nhà sáng tạo.",
    },
    "landing_theme": {
        "text": (
            "Giao diện chuyển đổi mượt mà giữa chế độ sáng pastel và tối midnight, "
            "sẵn sàng mở thẳng vào không gian Studio."
        ),
        "subtitle": "Chuyển mượt giữa Pastel Sáng & Midnight Tối, mở thẳng vào không gian Studio.",
    },
    "studio_vivi": {
        "text": (
            "Bên trong Studio là trợ lý Vivi đầy sinh động. "
            "Bạn có thể chạm để nhận phản hồi nhanh, hoặc kéo ngang để lật avatar và mở khung trò chuyện."
        ),
        "subtitle": "Tương tác trực tiếp cùng trợ lý Vivi: chạm nhận phản hồi, kéo ngang lật avatar & mở pop chat.",
    },
    "studio_theme_lang": {
        "text": (
            "Mọi thao tác chuyển giao diện sáng tối hay đổi ngôn ngữ giữa tiếng Anh và tiếng Việt "
            "đều diễn ra tức thì, không cần tải lại trang."
        ),
        "subtitle": "Đổi giao diện Midnight tối và chuyển ngôn ngữ EN / VI tức thì.",
    },
    "chat_streaming": {
        "text": (
            "Bạn dễ dàng tinh chỉnh nhiệt độ suy luận, thiết lập system prompt "
            "và trò chuyện trực tiếp với phản hồi streaming rõ ràng, mạch lạc."
        ),
        "subtitle": "Tinh chỉnh tham số suy luận, System Prompt và trải nghiệm AI Chat streaming mượt mà.",
    },
    "virtual_audience": {
        "text": (
            "Chuyển sang Virtual Audience, Ume Studio cho phép giả lập phòng chat khán giả thông minh "
            "với nhiều tính cách khác nhau. Bạn có thể chạy thử dry-run, gửi tín hiệu điều hướng kịch bản, "
            "tạm dừng hoặc kết thúc phiên tập duyệt ngay trên một bảng điều khiển."
        ),
        "subtitle": "Virtual Audience: giả lập khán giả ảo, chạy thử dry-run và điều khiển phiên tập duyệt.",
    },
    "twitch_bot": {
        "text": (
            "Cuối cùng là Twitch Bot tích hợp sẵn chế độ xem trước offline, "
            "giúp kiểm tra toàn bộ cấu hình an toàn trước khi lên sóng."
        ),
        "subtitle": "Twitch Bot: cấu hình tự động và xem trước offline an toàn trước khi lên sóng.",
    },
}


async def synth_one(chapter_id: str, text: str, dest: Path) -> float:
    last_err: Exception | None = None
    for attempt in range(1, 6):
        try:
            communicate = edge_tts.Communicate(text=text, voice=VOICE, rate=RATE)
            await communicate.save(str(dest))
            info = MP3(str(dest)).info
            return round(float(info.length), 3)
        except Exception as exc:
            last_err = exc
            wait_s = 1.5 * attempt
            print(f"[{chapter_id}] retry {attempt}/5 after error: {exc} (wait {wait_s:.1f}s)")
            await asyncio.sleep(wait_s)
    raise RuntimeError(f"Failed TTS for {chapter_id}: {last_err}")


async def main() -> None:
    chapters = json.loads((OUT / "chapters.json").read_text(encoding="utf-8"))
    narration_list = []
    sync_entries = []

    for idx, ch in enumerate(chapters):
        if idx > 0:
            await asyncio.sleep(0.8)
        cid = ch["id"]
        spec = NARRATION_BY_ID[cid]
        mp3_path = AUDIO_DIR / f"{cid}.mp3"
        audio_sec = await synth_one(cid, spec["text"], mp3_path)

        video_start = float(ch["start_sec"])
        video_end = float(ch["end_sec"])
        video_dur = round(video_end - video_start, 3)
        slack_sec = round(video_dur - audio_sec, 3)

        narration_list.append(
            {
                "id": cid,
                "title": ch["title"],
                "voice": VOICE,
                "rate": RATE,
                "text": spec["text"],
                "subtitle": spec["subtitle"],
                "audio_file": f"audio/{cid}.mp3",
                "audio_duration_sec": audio_sec,
            }
        )
        sync_entries.append(
            {
                "id": cid,
                "title": ch["title"],
                "video_start_sec": video_start,
                "video_end_sec": video_end,
                "video_duration_sec": video_dur,
                "audio_file": f"audio/{cid}.mp3",
                "audio_duration_sec": audio_sec,
                "slack_sec": slack_sec,
                "needs_hold_sec": round(max(0.0, audio_sec + 0.35 - video_dur), 3),
                "subtitle": spec["subtitle"],
            }
        )
        print(
            f"[{cid}] video={video_dur:.2f}s | audio={audio_sec:.2f}s | slack={slack_sec:+.2f}s"
        )

    (OUT / "narration.json").write_text(
        json.dumps(narration_list, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT / "timeline_sync.json").write_text(
        json.dumps(sync_entries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Generated {len(narration_list)} TTS audio files in {AUDIO_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
