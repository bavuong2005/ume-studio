"""Non-secret, offline configuration for the three-slot Twitch orchestrator.

Loading never authenticates, starts a worker, or writes a missing/corrupt file.
The specification's 350-character hard reply limit takes precedence over the
plan's looser <=450 validation example. Authentication belongs to Phase 2.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
import json
import os
from pathlib import Path
import re
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config/twitch_audience.json"
SLOT_IDS = ("slot_1", "slot_2", "slot_3")
MAX_REPLY_CHARS = 350


def _number(name: str, value: object, low: float, high: float, *, integer: bool = False) -> None:
    allowed = (int,) if integer else (int, float)
    # Bounds also reject NaN/Infinity, without overflowing on very large ints.
    if type(value) not in allowed or not low <= value <= high:
        raise ValueError(f"{name} phải là số {'nguyên ' if integer else ''}trong khoảng {low}–{high}.")


def _text(name: str, value: object, maximum: int, *, required: bool = False) -> None:
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError(f"{name} không hợp lệ hoặc dài quá {maximum} ký tự.")


@dataclass(frozen=True)
class BotSlotConfig:
    slot_id: str
    display_name: str
    color_hex: str
    personality: str
    enabled: bool = True
    weight: float = 1.0

    def validated(self) -> BotSlotConfig:
        if not isinstance(self.slot_id, str) or self.slot_id not in SLOT_IDS:
            raise ValueError("slot_id phải là slot_1, slot_2 hoặc slot_3.")
        _text("display_name", self.display_name, 60, required=True)
        _text("personality", self.personality, 2000, required=True)
        if not isinstance(self.color_hex, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", self.color_hex):
            raise ValueError("color_hex phải có dạng #RRGGBB.")
        if type(self.enabled) is not bool:
            raise ValueError("enabled phải là boolean.")
        _number("weight", self.weight, 0, 100)
        if self.weight == 0:
            raise ValueError("weight phải lớn hơn 0; dùng enabled=false để tắt slot.")
        return self


def default_slots() -> list[BotSlotConfig]:
    return [
        BotSlotConfig("slot_1", "Minh Chill", "#00E676",
                      "Thân thiện, tích cực, nói tiếng Việt tự nhiên. Hỏi han và cổ vũ đúng ngữ cảnh; không bịa diễn biến stream."),
        BotSlotConfig("slot_2", "Khang Cà Khịa", "#FF6B6B",
                      "Hài hước, cà khịa nhẹ tình huống trong game. Không công kích cá nhân, xúc phạm hay nhắm vào đặc điểm riêng tư."),
        BotSlotConfig("slot_3", "Linh Phân Tích", "#38BDF8",
                      "Bình tĩnh, thích phân tích chiến thuật game, góp ý ngắn gọn. Chỉ dựa trên ngữ cảnh được cung cấp, nói rõ khi chưa biết."),
    ]


def _default_blocked_terms() -> list[str]:
    # Basic literal terms, not an exhaustive moderation system.
    return ["địt mẹ", "đụ má", "fuck", "nigger"]


@dataclass(frozen=True)
class AudienceConfig:
    target_channel: str = ""
    game_name: str = ""
    stream_title: str = ""
    dry_run: bool = True
    live_confirmed: bool = False
    burst_min_msgs: int = 3
    burst_max_msgs: int = 6
    min_interval_s: float = 20
    max_interval_s: float = 45
    rest_min_minutes: float = 4
    rest_max_minutes: float = 8
    max_messages_per_session: int = 60
    max_duration_minutes: float = 90
    max_reply_chars: int = MAX_REPLY_CHARS
    llm_max_tokens: int = 90
    blocked_terms: list[str] = field(default_factory=_default_blocked_terms)
    slots: list[BotSlotConfig] = field(default_factory=default_slots)

    def validated(self) -> AudienceConfig:
        if type(self.dry_run) is not bool or type(self.live_confirmed) is not bool:
            raise ValueError("dry_run và live_confirmed phải là boolean.")
        _text("target_channel", self.target_channel, 25)
        if self.target_channel:
            if not re.fullmatch(r"[a-z0-9_]{1,25}", self.target_channel):
                raise ValueError("Tên kênh chỉ gồm chữ thường, số và dấu gạch dưới; không dùng URL hoặc @.")
        elif not self.dry_run:
            raise ValueError("LIVE cần target_channel; chỉ bản nháp dry-run được để trống.")
        _text("game_name", self.game_name, 200)
        _text("stream_title", self.stream_title, 500)
        for name in ("burst_min_msgs", "burst_max_msgs"):
            _number(name, getattr(self, name), 1, 20, integer=True)
        for name in ("min_interval_s", "max_interval_s"):
            _number(name, getattr(self, name), 15, 3600)
        for name in ("rest_min_minutes", "rest_max_minutes"):
            _number(name, getattr(self, name), 2, 120)
        for minimum, maximum in (("burst_min_msgs", "burst_max_msgs"),
                                 ("min_interval_s", "max_interval_s"),
                                 ("rest_min_minutes", "rest_max_minutes")):
            if getattr(self, minimum) > getattr(self, maximum):
                raise ValueError(f"{minimum} không được lớn hơn {maximum}.")
        _number("max_messages_per_session", self.max_messages_per_session, 1, 200, integer=True)
        _number("max_duration_minutes", self.max_duration_minutes, 1, 1440)
        _number("max_reply_chars", self.max_reply_chars, 1, MAX_REPLY_CHARS, integer=True)
        _number("llm_max_tokens", self.llm_max_tokens, 1, 90, integer=True)
        if (not isinstance(self.blocked_terms, list) or len(self.blocked_terms) > 200
                or any(not isinstance(term, str) or not term.strip() or len(term) > 100
                       for term in self.blocked_terms)):
            raise ValueError("blocked_terms phải là list tối đa 200 literal terms không rỗng, mỗi mục tối đa 100 ký tự.")
        if not isinstance(self.slots, list) or len(self.slots) != 3:
            raise ValueError("Cấu hình phải có đúng 3 slot độc lập.")
        for slot in self.slots:
            if type(slot) is not BotSlotConfig:
                raise ValueError("Mỗi slot phải là BotSlotConfig.")
            slot.validated()
        if {slot.slot_id for slot in self.slots} != set(SLOT_IDS):
            raise ValueError("Cần mỗi slot_1, slot_2, slot_3 đúng một lần.")
        return self


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON field")
        value[key] = item
    return value


def _reject_constant(value: str) -> None:
    raise ValueError("Non-finite JSON number")


def _from_dict(raw: object) -> AudienceConfig:
    if not isinstance(raw, dict) or set(raw) - {item.name for item in fields(AudienceConfig)}:
        raise ValueError("Unsupported audience configuration")
    values = dict(raw)
    if "slots" in values:
        raw_slots = values["slots"]
        slot_fields = {item.name for item in fields(BotSlotConfig)}
        if not isinstance(raw_slots, list) or len(raw_slots) != 3:
            raise ValueError("Three slots required")
        slots = []
        for slot in raw_slots:
            if not isinstance(slot, dict) or set(slot) - slot_fields:
                raise ValueError("Unsupported slot configuration")
            slots.append(BotSlotConfig(**slot))
        values["slots"] = slots
    return AudienceConfig(**values).validated()


def load_config(path: str | Path = CONFIG_PATH, *, fallback: bool = False) -> AudienceConfig:
    """Missing file -> safe draft. Invalid file -> error, or explicit safe fallback.

    A fallback never preserves LIVE flags or writes over the user's broken file.
    Unknown/duplicate fields are rejected, including any credentials in JSON.
    """
    if type(fallback) is not bool:
        raise ValueError("fallback phải là boolean.")
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"),
                         object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        return _from_dict(raw)
    except FileNotFoundError:
        return AudienceConfig()
    except (OSError, TypeError, ValueError):
        if fallback:
            return AudienceConfig()
        raise ValueError("Không đọc được cấu hình Virtual Audience. Kiểm tra file JSON; không đặt token hoặc password trong cấu hình.") from None


def atomic_write(path: str | Path, text: str) -> None:
    """Unique sibling temp file, five replace attempts, short Windows retries."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        for attempt in range(5):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(.02)
    finally:
        temporary.unlink(missing_ok=True)


def save_config(config: AudienceConfig, path: str | Path = CONFIG_PATH) -> None:
    """Validate before any filesystem mutation; serialize only non-secret schema."""
    if type(config) is not AudienceConfig:
        raise ValueError("Cần AudienceConfig hợp lệ.")
    config.validated()
    encoded = json.dumps(asdict(config), ensure_ascii=False, indent=2, allow_nan=False)
    atomic_write(path, encoded + "\n")
