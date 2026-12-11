"""Twitch control panel: explicit actions only, no render-time remote calls."""
from dataclasses import replace
from datetime import datetime
from pathlib import Path
import sys
import streamlit as st

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from twitch_bot.config import BotConfig, load_config, save_config
from twitch_bot.engine import format_reply
from twitch_bot.service import snapshot, start_worker, stop_worker
from twitch_bot.auth import AuthSettings, AuthManager, AuthError

@st.cache_resource
def auth_manager():
    return AuthManager(AuthSettings.from_env())

def render_twitch():
    st.markdown('<div class="twitch-workspace-anchor" aria-hidden="true"></div>', unsafe_allow_html=True)
    st.markdown('<div class="eyebrow">INTEGRATIONS / TWITCH</div>',unsafe_allow_html=True)
    st.title("Trợ lý trên kênh Twitch")
    st.caption("Một tài khoản bot · Một kênh · Chỉ phản hồi khi được gọi. Mở trang này không kết nối Twitch hoặc đánh thức GPU.")
    state=snapshot()
    c1,c2,c3=st.columns(3)
    c1.metric("Worker",state.get("phase","stopped"))
    c2.metric("Chế độ", "Dry-run" if state.get("dry_run",True) else "LIVE")
    c3.metric("Tài khoản",state.get("bot_login") or "Chưa kết nối")
    if state.get("message"):st.info(state["message"])
    st.caption("Worker chạy riêng. Đóng tab hoặc tắt Streamlit không dừng bot; dùng nút Dừng hoặc lệnh CLI trong hướng dẫn.")
    left,right=st.columns([1,1])
    if left.button("Cập nhật trạng thái",key="twitch_refresh",use_container_width=True):st.rerun()
    if right.button("Dừng bot",key="twitch_stop",use_container_width=True):
        st.session_state.twitch_notice=stop_worker();st.rerun()
    if st.session_state.get("twitch_notice"):st.info(st.session_state.twitch_notice)
    with st.expander("1 / Kết nối tài khoản bot",expanded=True):
        manager=None
        try:
            manager=auth_manager();auth=manager.snapshot()
            st.write("Tài khoản OAuth:",auth.get("login") or "Chưa đăng nhập")
            if auth.get("message"):st.caption(auth["message"])
            if st.button("Chuẩn bị đăng nhập Twitch",key="twitch_connect",disabled=bool(state.get("running"))):
                try:
                    st.session_state.twitch_auth_url=manager.begin()
                except (AuthError,OSError):st.error("Không mở được callback OAuth. Kiểm tra port và cấu hình .env.")
            url=st.session_state.get("twitch_auth_url") if auth.get("status")!="connected" else None
            if url:
                st.link_button("Mở Twitch để đăng nhập bằng tài khoản BOT",url)
                st.caption("Hoàn tất trong trình duyệt, quay lại và bấm Cập nhật trạng thái. Không gửi mật khẩu/token vào chat.")
            if st.button("Hủy đăng nhập / Xóa kết nối local",key="twitch_disconnect",disabled=bool(state.get("running"))):
                manager.disconnect();st.session_state.pop("twitch_auth_url",None);st.rerun()
        except AuthError as exc:
            st.warning(str(exc))
            st.code("TWITCH_CLIENT_ID=<client-id>\nTWITCH_REDIRECT_URI=http://localhost:8765/callback",language="dotenv")
        st.caption("Thiết lập một lần theo docs/USER_GUIDE.md. Snapshot OAuth chỉ đọc local; token chỉ được xác minh với Twitch khi kết nối hoặc chạy bot.")
    try:
        config=load_config()
        if config.channel:config.validated()
    except ValueError as exc:
        st.error(str(exc));config=BotConfig()
    with st.expander("2 / Kênh, cá tính và giới hạn",expanded=True):
        with st.form("twitch_config_form"):
            channel=st.text_input("Tên kênh Twitch",value=config.channel,placeholder="ten_kenh",key="tw_channel")
            command=st.text_input("Lệnh gọi bot",value=config.command,max_chars=21)
            persona=st.text_area("Cá tính trợ lý",value=config.persona,height=100,max_chars=2000)
            context=st.text_area("Thông tin kênh / FAQ",value=config.channel_context,height=130,max_chars=4000)
            allow_mention=st.checkbox("Cho phép gọi bot bằng @mention",value=config.allow_mention)
            terms=st.text_area("Từ/cụm từ chặn đầu ra (mỗi dòng một mục literal)",value="\n".join(config.blocked_terms),height=100)
            token_limit=st.number_input("Giới hạn output tokens Twitch",min_value=32,max_value=300,value=config.max_tokens)
            dry=st.checkbox("Dry-run: chỉ nghe và tạo preview, KHÔNG gọi Gemma, KHÔNG gửi chat",value=config.dry_run,key="tw_dry")
            a,b=st.columns(2)
            global_cd=a.number_input("Cooldown toàn kênh (giây)",min_value=0,max_value=3600,value=int(config.global_cooldown))
            user_cd=b.number_input("Cooldown mỗi người (giây)",min_value=0,max_value=3600,value=int(config.user_cooldown))
            a,b=st.columns(2)
            hour=a.number_input("Tối đa yêu cầu được nhận / giờ",min_value=1,max_value=120,value=config.max_hourly)
            session=b.number_input("Tối đa lượt gọi model / phiên worker",min_value=1,max_value=60,value=config.max_session)
            st.caption("Queue 3 yêu cầu, hết hạn sau 90 giây, tối đa 150 output tokens mặc định; một câu trả lời ≤450 ký tự. Lưu thay đổi chỉ áp dụng lần chạy tiếp theo.")
            saved=st.form_submit_button("Lưu cấu hình Twitch")
            if saved:
                try:
                    config=replace(config,channel=channel.strip().lower(),command=command.strip(),persona=persona,channel_context=context,dry_run=dry,global_cooldown=global_cd,user_cooldown=user_cd,max_hourly=hour,max_session=session,allow_mention=allow_mention,blocked_terms=[t.strip() for t in terms.splitlines() if t.strip()],max_tokens=token_limit,live_confirmed=False)
                    save_config(config);st.success("Đã lưu cấu hình cho lần chạy tiếp theo.")
                except (ValueError,OSError) as exc:st.error(str(exc) if isinstance(exc,ValueError) else "Không lưu được cấu hình.")
    with st.expander("3 / Thử luồng gọi bot offline",expanded=False):
        preview_question=st.text_input("Câu hỏi thử",value="Lịch stream của kênh là gì?",key="tw_preview_q")
        if st.button("Xem preview offline",key="twitch_preview"):
            st.session_state.twitch_offline_preview=format_reply("[DRY-RUN] Đã nhận câu hỏi: "+preview_question)
        if "twitch_offline_preview" in st.session_state:st.code(st.session_state.twitch_offline_preview,language=None)
        st.caption("Preview là mẫu xác định, không phải câu trả lời của Gemma. Không dùng mạng hoặc token.")
    live_ack=st.checkbox("Tôi cho phép bot gửi câu trả lời công khai vào kênh đã lưu và gọi GPU khi tắt dry-run.",key="tw_live_ack")
    if st.button("Bắt đầu bot",key="twitch_start",type="primary",disabled=bool(state.get("running"))):
        try:
            current=load_config().validated()
            if not current.dry_run and not live_ack:st.error("Cần xác nhận gửi công khai trước khi bật LIVE.")
            else:
                # Read local OAuth state only; worker performs actual remote validation.
                if not auth_manager().snapshot().get("login"):raise AuthError("Hãy kết nối tài khoản bot trước.")
                if not current.dry_run:save_config(replace(current,live_confirmed=True))
                st.session_state.twitch_notice=start_worker();st.rerun()
        except (ValueError,AuthError) as exc:st.error(str(exc))
        except (OSError,RuntimeError):st.error("Không khởi động được worker. Kiểm tra cấu hình và quyền thư mục.")
    stats=state.get("stats",{})
    if stats:
        st.write("Thống kê phiên worker")
        st.json(stats)
    if state.get("preview"):st.code(state["preview"],language=None)
    events=state.get("events",[])
    if events:
        st.write("Nhật ký metadata gần nhất (không lưu nội dung chat)")
        st.dataframe([{"Giờ":datetime.fromtimestamp(e["at"]).strftime("%H:%M:%S"),"Sự kiện":e["kind"]} for e in events[-20:]],hide_index=True,use_container_width=True)
    st.warning("Blocklist chỉ giảm rủi ro, không bảo đảm nội dung phù hợp Twitch. LIVE yêu cầu tắt Shared Chat. Model CRACK vẫn có thể bị prompt injection.\n\nLIVE có thể đánh thức GPU và phát sinh phí; tin nhắn lạ có thể kích hoạt bot nếu biết lệnh. Cooldown/giới hạn giảm tần suất, không thay thế spending limit Modal.")
