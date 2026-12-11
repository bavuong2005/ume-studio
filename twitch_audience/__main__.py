"""Explicit local worker controls; status/stop never authenticate or call Modal."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

from . import service
from .config import ROOT


class _SafeParser(argparse.ArgumentParser):
    def error(self, message):
        # Unknown arguments could contain pasted secrets: never echo them.
        self.print_usage(sys.stderr)
        self.exit(2, "Tham số không hợp lệ; dùng --help để xem hướng dẫn.\n")


def _parser():
    parser = _SafeParser(prog="python -m twitch_audience",
                         description="Điều khiển Virtual Audience; mặc định dry-run offline.")
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="Root dữ liệu dự án (mặc định thư mục dự án hiện có).")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_SafeParser)
    run = commands.add_parser("run", help="Chạy foreground; mặc định mô phỏng offline theo cấu hình.")
    run.add_argument("--config", type=Path, default=None, help="Đường dẫn cấu hình non-secret.")
    run.add_argument("--listen", action="store_true",
                     help="Chủ động kết nối đọc Twitch; dry-run vẫn không gọi LLM/gửi tin.")
    run.add_argument("--live", action="store_true",
                     help="Cho phép LIVE đã lưu/xác nhận; không tự đổi dry_run trong file.")
    commands.add_parser("status", help="Đọc trạng thái local, không kiểm tra mạng.")
    commands.add_parser("stop", help="Gửi stop.marker, không kill tiến trình.")
    commands.add_parser("pause", help="Tạm dừng lượt mới bằng marker local.")
    commands.add_parser("resume", help="Tiếp tục worker đang tạm dừng.")
    cue = commands.add_parser("cue", help="Gửi Quick Cue cho worker đang chạy.")
    cue.add_argument("text", help="Tình huống công khai 1–600 ký tự; không nhập secret.")
    return parser


def _count(value, default=0):
    return value if type(value) is int and 0 <= value <= 1000000 else default


def _print_status(value):
    allowed = {"starting", "running", "burst", "resting", "paused", "stopping", "stopped", "error"}
    state = value.get("state", "stopped")
    if not isinstance(state, str) or state not in allowed:
        state = "stopped"
    mode = "LIVE" if value.get("mode") == "live" else "DRY-RUN"
    connection = "Twitch" if value.get("connection_mode") == "twitch" else "Offline"
    running = "yes" if value.get("running") is True else "no"
    channel = value.get("target_channel", "")
    if not isinstance(channel, str) or not re.fullmatch(r"[a-z0-9_]{1,25}", channel):
        channel = "(chưa đặt)"
    print(f"Worker: {state} | running={running}")
    print(f"Mode: {mode} | Connection: {connection}")
    print(f"Channel: {channel}")
    sent = _count(value.get("messages_session"))
    maximum = _count(value.get("max_messages_per_session"), 60)
    print(f"Messages: {sent}/{maximum}")
    error = value.get("last_error_code")
    if isinstance(error, str) and re.fullmatch(r"[a-z0-9_]{1,60}", error):
        print(f"Error code: {error}")


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        paths = service.WorkerPaths(root=args.root)
        if args.command == "run":
            return service.run_worker(paths, config_path=args.config,
                                      listen=args.listen, allow_live=args.live)
        if args.command == "status":
            _print_status(service.snapshot(paths))
            return 0
        action = {"stop": service.stop_worker, "pause": service.pause_worker,
                  "resume": service.resume_worker, "cue": service.submit_cue}[args.command]
        print(action(args.text, paths) if args.command == "cue" else action(paths))
        return 0
    except KeyboardInterrupt:
        print("Đã nhận yêu cầu ngắt từ bàn phím.")
        return 130
    except Exception:
        # Runtime/OS/provider errors never become raw CLI stack traces.
        print("Không thực hiện được thao tác. Kiểm tra mã lỗi local và docs/VIRTUAL_AUDIENCE_PHASE_4.md.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
