# Streamlit archive

Các file UI cũ được chuyển nguyên nội dung từ local_app/ vào đây trong Phase 5: app.py, ui.py, audience_ui.py, twitch_ui.py, assets/ và .streamlit/. Hash gốc nằm trong archive-manifest.json. local_app/client.py vẫn là client nghiệp vụ đang dùng.

Archive phục vụ đối chiếu/khôi phục, không phải entry point hỗ trợ hiện hành. Test UI Streamlit trong tests/ là lịch sử, không thuộc bộ kiểm tra FastAPI. Dependency Streamlit chỉ còn trong optional extra legacy; môi trường .venv-fastapi không cài nó. Không xóa hoặc dừng tiến trình Streamlit người dùng đang mở.

Dùng README.md ở root và run.bat để mở giao diện FastAPI hiện tại.
