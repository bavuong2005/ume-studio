"""Local UI. Only explicit chat or GPU checks contact Modal."""
import streamlit as st
from client import ChatbotError, ModalLLMClient
from ui import apply_theme, render_hero, render_theme_toggle, render_workspace_transition, set_matrix_visibility

st.set_page_config(page_title="Gemma | Terminal Studio", page_icon="◈", layout="wide", initial_sidebar_state="expanded")

@st.cache_resource
def get_client() -> ModalLLMClient:
    return ModalLLMClient()

if "messages" not in st.session_state:
    st.session_state.messages = []

def reset_audience_consent() -> None:
    # A saved LIVE configuration is not consent to a new public session.
    st.session_state.pop("audience_live_ack", None)


workspace_labels = {
    "Chatbot": "💬 AI Chatbot",
    "Virtual Audience": "🎭 Virtual Audience (3 AI)",
    "Twitch": "Twitch V1 · 1 tài khoản",
}

with st.sidebar:
    st.markdown('<div class="brand"><span>&gt;_</span> GEMMA STUDIO</div><div class="eyebrow">Personal AI workspace</div>', unsafe_allow_html=True)
    st.caption("Gemma 4 31B CRACK · GGUF")
    workspace = st.radio(
        "Không gian làm việc", ["Chatbot", "Virtual Audience", "Twitch"],
        format_func=workspace_labels.__getitem__, key="workspace",
        on_change=reset_audience_consent,
    )

apply_theme()
render_theme_toggle()
render_workspace_transition(workspace)

with st.sidebar:
    rain_enabled = st.toggle("Mưa mã Matrix", value=True, key="matrix_motion")
    if workspace == "Chatbot":
        st.markdown('<div class="section-line">01 / PHIÊN LÀM VIỆC</div>', unsafe_allow_html=True)
        if st.button("＋ Cuộc trò chuyện mới", key="clear_history", use_container_width=True):
            st.session_state.messages = []
            st.session_state.pop("draft_prompt", None)
            st.rerun()
        turns = sum(m["role"] == "assistant" for m in st.session_state.messages)
        st.markdown(f'<div class="session-count">{turns:02d} lượt trao đổi · phiên local</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-line">02 / ĐIỀU KHIỂN MODEL</div>', unsafe_allow_html=True)
        with st.expander("Tham số suy luận", expanded=False):
            temperature = st.slider("Temperature", 0.1, 1.5, 0.7, 0.05)
            top_p = st.slider("Top-P", 0.5, 1.0, 0.95, 0.01)
            repeat_penalty = st.slider("Repeat Penalty", 1.0, 1.5, 1.2, 0.05)
            max_tokens = st.slider("Max Output Tokens", 256, 4096, 2048, 128)
            st.caption("Trả lời trực tiếp · Thinking tắt trong request.")
        with st.expander("Chỉ dẫn hệ thống", expanded=False):
            system_prompt = st.text_area("System Prompt", value="Bạn là một trợ lý AI thông minh, trả lời súc tích, chính xác và tự nhiên.", height=150)
        st.markdown('<div class="section-line">03 / MODAL COMPUTE</div>', unsafe_allow_html=True)
        st.caption("L4 · Q4_K_M · Context 8192")
        if st.button("Kiểm tra / Đánh thức GPU", key="check_gpu", use_container_width=True):
            with st.spinner("Đang kiểm tra Modal (tối đa 150 giây)..."):
                try:
                    st.session_state.health_result = get_client().check_server_health()
                except ValueError as exc:
                    st.session_state.health_result = (False, str(exc))
        if "health_result" in st.session_state:
            ok, message = st.session_state.health_result
            (st.success if ok else st.warning)(message)
            st.caption("Kết quả lần kiểm tra gần nhất; không theo dõi liên tục.")
        else:
            st.caption("Chưa kiểm tra trạng thái GPU.")
        st.markdown('<div class="sidebar-note">Mở giao diện không đánh thức GPU. Gửi chat hoặc bấm kiểm tra sẽ gọi Modal và có thể phát sinh phí. Container được cấu hình tự tắt sau 120 giây không dùng.</div>', unsafe_allow_html=True)
    elif workspace == "Twitch":
        st.markdown('<div class="section-line">TWITCH / CONTROL ROOM</div>', unsafe_allow_html=True)
        st.caption("Kết nối và điều khiển worker ở bảng bên phải. Chỉ một kênh được chạy mỗi lần.")
        st.caption("Cấu hình Twitch độc lập với system prompt và tham số của tab Chatbot.")
    else:
        st.markdown('<div class="audience-sidebar-label">TWITCH DARK STUDIO</div>', unsafe_allow_html=True)
        st.caption("Ba nhân vật · Một phòng chat · Worker độc lập.")
        st.caption("Mở Studio không kết nối Twitch hoặc gọi GPU. Dùng Stop để dừng worker trước khi đóng ứng dụng.")
        st.caption("Hướng dẫn: docs/USER_GUIDE.md")

if workspace == "Virtual Audience":
    from audience_ui import render_audience
    render_audience()
    st.stop()

set_matrix_visibility(rain_enabled)
if workspace == "Twitch":
    from twitch_ui import render_twitch
    render_twitch()
    st.stop()
render_hero(rain_enabled=rain_enabled)
with st.container(key="chat_window"):
    st.markdown('<div class="section-line"><span>CHAT</span><span class="pastel-only chat-window-controls">− □ ×</span><span class="hacker-only">STREAMING ENABLED</span><span class="pastel-only">LIVE / STREAMING</span></div>', unsafe_allow_html=True)
    selected_prompt = None
    if not st.session_state.messages:
        st.markdown('<p class="intro"><strong>Bắt đầu từ một câu hỏi.</strong> Viết code, gỡ rối một vấn đề hoặc thử một hướng nghĩ mới. Chọn gợi ý để soạn tin nhắn.</p>', unsafe_allow_html=True)
        suggestions = [
            ("⌘  Viết & review code", "Hãy giúp tôi review code. Tôi nên cung cấp những thông tin gì để bạn bắt đầu?"),
            ("◇  Phân tích ý tưởng", "Giúp tôi phân tích một ý tưởng theo mục tiêu, giả định, rủi ro và bước thử nghiệm đầu tiên."),
            ("↗  Giải thích dễ hiểu", "Hãy hướng dẫn tôi cách chia một chủ đề phức tạp thành từng phần dễ hiểu, kèm ví dụ."),
        ]
        for column, (label, value) in zip(st.columns(3), suggestions):
            if column.button(label, use_container_width=True):
                st.session_state.draft_prompt = value
        if "draft_prompt" in st.session_state:
            selected_prompt = st.text_area("Soạn từ gợi ý", key="draft_prompt", height=100)
            if not st.button("Gửi tin nhắn", type="primary", key="send_draft"):
                selected_prompt = None
        st.caption("Tin nhắn chỉ được gửi khi bạn bấm Gửi hoặc nhấn Enter trong ô chat.")

    for message in st.session_state.messages:
        with st.chat_message(message["role"], avatar="assistant" if message["role"] == "assistant" else None):
            st.markdown(message["content"])

    prompt = st.chat_input("Nhập câu hỏi hoặc ý tưởng của bạn") or selected_prompt
    st.markdown('<div class="pastel-only chat-hearts" aria-hidden="true">♥ ♥ ♥ ♥ ♡</div>', unsafe_allow_html=True)
    if prompt and prompt.strip():
        try:
            llm_client = get_client()
        except ValueError as exc:
            st.error(str(exc))
            st.stop()
        payload = ([{"role": "system", "content": system_prompt.strip()}] if system_prompt.strip() else [])
        payload += st.session_state.messages + [{"role": "user", "content": prompt}]
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant", avatar="assistant"):
            output = st.empty()
            stream = llm_client.stream_chat_completion(payload, temperature=temperature, top_p=top_p, repeat_penalty=repeat_penalty, max_tokens=max_tokens)
            try:
                with st.spinner("Đang kết nối / đánh thức GPU (~30–45 giây lần đầu, có thể tới 180 giây)..."):
                    first = next(stream, "")
                if not first:
                    raise ChatbotError("Model chưa trả về nội dung. Hãy thử lại hoặc kiểm tra log server.")
                def combined_stream():
                    yield first
                    yield from stream
                with output.container():
                    answer = st.write_stream(combined_stream())
                st.session_state.messages.extend([{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}])
                st.session_state.pop("draft_prompt", None)
                st.rerun()
            except ChatbotError as exc:
                output.empty()
                st.error(str(exc))
                st.caption("Lượt lỗi chưa được lưu vào lịch sử; bạn có thể gửi lại tin nhắn.")
            except Exception:
                output.empty()
                st.error("Có lỗi khi nhận phản hồi. Kiểm tra log ứng dụng và thử lại.")
            finally:
                stream.close()




