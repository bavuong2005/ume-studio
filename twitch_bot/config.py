"""Non-secret Twitch channel configuration with bounded inference settings."""
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
import os
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config/twitch_bot.json"

@dataclass(frozen=True)
class BotConfig:
    channel: str = ""
    command: str = "!ai"
    persona: str = "Bạn là trợ lý thân thiện của kênh Twitch. Trả lời bằng tiếng Việt, ngắn gọn, tự nhiên."
    channel_context: str = "Chưa có thông tin riêng về kênh. Không tự bịa lịch stream hoặc thông tin streamer."
    dry_run: bool = True
    global_cooldown: float = 15
    user_cooldown: float = 60
    queue_limit: int = 3
    queue_ttl: float = 90
    max_hourly: int = 120
    max_session: int = 60
    max_tokens: int = 150
    history_turns: int = 2
    allow_mention: bool = True
    live_confirmed: bool = False
    max_reply_chars: int = 450
    llm_timeout_s: float = 110
    blocked_terms: list[str] = field(default_factory=lambda: ["địt mẹ", "đụ má", "fuck", "nigger"])


    def validated(self):
        if not isinstance(self.channel,str) or not re.fullmatch(r"[a-z0-9_]{1,25}", self.channel):
            raise ValueError("Tên kênh chỉ gồm chữ thường, số, dấu gạch dưới; không nhập URL hoặc @.")
        if not isinstance(self.command,str) or not re.fullmatch(r"![a-zA-Z][a-zA-Z0-9_]{0,19}", self.command):
            raise ValueError("Lệnh phải có dạng !ai, tối đa 20 ký tự sau dấu !.")
        if not all(isinstance(v,bool) for v in (self.dry_run,self.allow_mention,self.live_confirmed)):
            raise ValueError("dry_run phải là boolean.")
        for name, low, high in [("global_cooldown",0,3600),("user_cooldown",0,3600),("queue_limit",1,10),("queue_ttl",5,300),("max_hourly",1,120),("max_session",1,60),("max_tokens",32,300),("history_turns",0,2),("max_reply_chars",40,450),("llm_timeout_s",90,120)]:
            value=getattr(self,name)
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not low <= value <= high:
                raise ValueError(f"{name} nằm ngoài giới hạn {low}–{high}.")
            if name not in ("global_cooldown","user_cooldown","queue_ttl","llm_timeout_s") and not isinstance(value,int):
                raise ValueError(f"{name} phải là số nguyên.")
        if not isinstance(self.persona,str) or not self.persona.strip() or len(self.persona)>2000:
            raise ValueError("Cá tính bot cần 1–2000 ký tự.")
        if not isinstance(self.channel_context,str) or len(self.channel_context)>4000:
            raise ValueError("Thông tin kênh tối đa 4000 ký tự.")
        if not isinstance(self.blocked_terms,list) or len(self.blocked_terms)>200 or any(not isinstance(term,str) or not term.strip() or len(term)>100 for term in self.blocked_terms):
            raise ValueError("blocked_terms cần list tối đa 200 cụm từ không rỗng, mỗi cụm ≤100 ký tự.")
        return self

# Canonical disk schema; Python field names retained for existing callers.
DISK_NAMES={"channel":"channel_login","command":"bot_prefix","global_cooldown":"global_cooldown_s","user_cooldown":"viewer_cooldown_s","queue_limit":"queue_max","queue_ttl":"queue_ttl_s","max_hourly":"max_req_per_hour","max_session":"max_gen_per_session","max_tokens":"llm_max_tokens","persona":"persona_prompt"}

def atomic_write(path, text):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+f".{uuid.uuid4().hex}.tmp")
    try:
        temp.write_text(text,encoding="utf-8")
        for attempt in range(5):
            try:os.replace(temp,path);break
            except PermissionError:
                if attempt==4:raise
                time.sleep(.02)
    finally:
        temp.unlink(missing_ok=True)

def atomic_json(path, data):
    atomic_write(path,json.dumps(data,ensure_ascii=False,indent=2))

def load_config(path=CONFIG_PATH):
    path=Path(path)
    if not path.exists():return BotConfig()
    try:
        raw=json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw,dict):raise ValueError("object required")
        reverse={v:k for k,v in DISK_NAMES.items()};values={}
        for name,value in raw.items():
            field_name=reverse.get(name,name)
            if field_name in values:raise ValueError("duplicate aliases")
            values[field_name]=value
        return BotConfig(**values)
    except (TypeError,ValueError,OSError):
        raise ValueError("Không đọc được cấu hình Twitch. Sửa hoặc đổi tên config/twitch_bot.json.") from None

def save_config(config, path=CONFIG_PATH):
    config.validated()
    atomic_json(path,{DISK_NAMES.get(k,k):v for k,v in asdict(config).items()})
