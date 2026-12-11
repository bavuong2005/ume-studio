---
name: ume-demo-video
description: Quy trình tạo video demo sản phẩm chuẩn YouTube 16:9 (quay sạch bằng Playwright, lồng giọng AI bằng Edge-TTS, dựng auto-zoom và phụ đề bằng Remotion + FFmpeg) cho Ume Studio.
---

# Ume Studio — Demo Video Production Skill

## 1. Mục tiêu
Biến pipeline quay UI archive hiện có (`scripts/record_ui_archive.py` + `tests/migration_browser_app.py`) thành video showcase sản phẩm chuẩn 16:9 để đăng YouTube (lưu mốc phát triển dự án) và nhúng vào `README.md`.

## 2. Quy chuẩn đầu ra bắt buộc
- **Định dạng:** MP4 (`1920x1080`, 60fps hoặc 30fps ổn định, H.264, AAC).
- **Không trắng màn hình đầu:** Cắt bỏ hoàn toàn 2–4 giây trắng lúc Playwright khởi tạo trang.
- **Bản quay sạch (Clean Master):** Không burn-in `#archive-caption`, `#archive-badge` hay text đè lên UI trong lúc quay Playwright.
- **Dữ liệu mock tự nhiên:** Không để chuỗi test/debug (ví dụ `<script>unsafe-script</script>`) xuất hiện trên màn hình demo. Câu trả lời chat streaming phải mạch lạc, đúng ngữ cảnh Ume Studio.
- **Git hygiene:** Đảm bảo `artifacts/` (hoặc thư mục chứa video xuất ra) nằm trong `.gitignore`. Không commit file `.webm` hay `.mp4` vào Git.

## 3. Quy trình thực thi 4 pha

### Pha 1: Nâng cấp script quay sạch (`scripts/record_demo_clean.py`)
Tạo script mới dựa trên `scripts/record_ui_archive.py` (giữ nguyên file cũ nếu cần cho regression test):
1. Đổi viewport và `record_video_size` sang tỷ lệ **16:9** (`1920x1080` hoặc `1440x810` scale lên 1080p).
2. Bỏ hoàn toàn overlay `#archive-caption` và `#archive-badge`. Ẩn cursor mặc định nếu Remotion tự vẽ cursor, hoặc chỉ giữ vòng tròn nhấn chuột tinh gọn.
3. Chỉ bắt đầu tính mốc `t = 0` sau khi trang đã `networkidle` và `window.appReady` sẵn sàng; ghi lại `trim_start_seconds` để cắt đoạn trắng đầu bằng FFmpeg/Remotion.
4. Sửa nhịp độ:
   - Chờ đủ lâu (tối thiểu 1.8–2.0s) ở các thao tác chuyển trạng thái (ví dụ đổi ngôn ngữ EN -> VI, đổi theme Light -> Dark).
   - Đồng bộ thứ tự chapter với thao tác (không bị lệch caption/lời thoại so với hình).
5. Ghi ra 2 file metadata song song với `raw.webm`:
   - `chapters.json`: Danh sách phân cảnh kèm `id`, `start_sec`, `end_sec`, `title`.
   - `events.json`: Tọa độ tương tác chuột `{ "time_sec", "x", "y", "action": "click" | "drag", "selector", "zoom_scale" }` để Remotion tự động zoom/pan.

### Pha 2: Kịch bản lời thoại & Giọng AI (`Edge-TTS`)
1. Viết file `narration.json` ánh xạ theo từng phân cảnh trong `chapters.json`. Văn phong tự nhiên, ngắn gọn kiểu giới thiệu sản phẩm (không đọc máy móc tên nút).
2. Dùng `edge-tts` (Python, giọng `vi-VN-HoaiMyNeural` hoặc `vi-VN-NamMinhNeural`) sinh từng file audio `.mp3` riêng cho từng chapter.
3. Đo độ dài thực tế từng file audio (dùng `ffprobe` hoặc `mutagen`). Đồng bộ timing giữa video quay và audio (tăng thời gian `hold` khi quay hoặc điều chỉnh tốc độ/đóng băng nhẹ frame tĩnh trong Remotion) để giọng đọc không bị chồng chéo hoặc lệch cảnh.
4. **Đa ngôn ngữ (Multi-Language Audio cho YouTube):** Chạy `scripts/generate_multilang_dubs.py` sau khi có MP4 cuối để mở rộng lời thoại sang `en` (`en-US-AvaNeural`) và `ja` (`ja-JP-NanamiNeural`), tự điều chỉnh nhẹ `rate` chống tràn cảnh, rồi ghép bằng FFmpeg (`adelay` + `amix` + `atrim`, cộng offset Intro) thành `dub_en.mp3` và `dub_ja.mp3` khớp chính xác tổng thời lượng MP4.

### Pha 3: Dựng hậu kỳ bằng Remotion (`tools/demo-video/`)
Khởi tạo project Remotion riêng (tách biệt với code app chính) để nhận `raw.webm`, `events.json`, `chapters.json` và thư mục audio TTS:
1. **Khung hiển thị:** Đặt video vào khung cửa sổ bo góc (macOS/Pastel OS style) trên nền gradient pastel nhẹ, có bóng đổ mềm.
2. **Auto-zoom & Pan:** Đọc `events.json`, dùng `spring()` của Remotion để zoom mượt (1.15x – 1.35x) vào vùng tương tác quan trọng (tương tác avatar Vivi, chat streaming, Virtual Audience, Twitch Bot) rồi zoom out về toàn cảnh.
3. **Phụ đề & Intro/Outro:**
   - Intro 2 giây (tên dự án, version tag, ngày quay).
   - Phụ đề gọn ở mép dưới (nằm ngoài vùng UI chính hoặc trong thanh nền riêng để không che nút bấm).
   - Outro 2 giây (link repo / cảm ơn).
4. **Âm thanh:** Ghép giọng đọc TTS theo đúng timeline. Nếu có file nhạc nền lofi, trộn ở mức `-24dB` (nhỏ hơn giọng đọc rõ rệt).
5. Render ra `artifacts/demo/<DATE>/ume-studio-demo-<VERSION>.mp4`.

### Pha 4: Xuất tài nguyên YouTube & README
Sinh tự động trong cùng thư mục output:
1. `youtube_chapters.txt` (cùng `youtube_chapters_en.txt`, `youtube_chapters_ja.txt`): Format chuẩn YouTube (`00:00 Mở đầu`, `00:12 ...`) để copy dán thẳng vào phần mô tả và mục Ngôn ngữ của YouTube Studio.
2. `thumbnail.png`: Ảnh 1280x720 chụp khoảnh khắc đẹp nhất của Ume Studio (kèm tiêu đề gọn + badge phiên bản) để làm ảnh bìa YouTube và ảnh preview chèn vào `README.md`.
3. `dub_en.mp3`, `dub_ja.mp3` và `subtitles_vi.srt`, `subtitles_en.srt`, `subtitles_ja.srt`: Track lồng tiếng đa ngôn ngữ và phụ đề chuẩn SRT khớp timeline MP4 cuối để tải lên YouTube Multi-Language Audio / Subtitles.

## 4. Checklist tự kiểm tra trước khi báo hoàn thành
- [ ] Video mở đầu mượt, không còn màn hình trắng.
- [ ] Không có badge/caption đè lên nút điều khiển của app.
- [ ] Không còn dữ liệu test nhạy cảm/debug (`<script>...`) trên màn hình.
- [ ] Giọng đọc khớp với hành động trên màn hình, không bị cắt chữ.
- [ ] Đã xuất đủ: `.mp4`, `youtube_chapters.txt`, `thumbnail.png`.
- [ ] `git status` sạch, không track file video nặng.