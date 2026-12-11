# MIGRATION — Phase 4 / Stop & Verify Gate 4

> **Tài liệu lịch sử — lưu trữ ngày 11/12/2026.** Nội dung phản ánh thiết kế hoặc kiểm chứng tại thời điểm triển khai, không phải đặc tả hiện hành. Các yêu cầu giữ Hacker/Matrix và chuyển Hacker ↔ Pastel đã được thay thế bởi [đặc tả giao diện hiện hành](../UI_SPEC.md).

Ngày: 2026-12-08. **Dừng trước Phase 5.**

## Kết quả

Pastel OS đã có nền lưới 24px màu #B892FF, Sidebar #EFE6FF, cửa sổ #FAF6EB, titlebar #C7A8FF, chữ/viền/bóng cứng #3B235A, input #D7C4FA, điểm nhấn hồng/xanh pastel. Titlebar dùng flex trong luồng bình thường; không absolute đè nút. Accordion chỉ có một header. CHAT có badge 5 trái tim; Hero là SVG line-art riêng và không gọi GPU.

Files thêm: `web/css/theme-pastel.css`, `web/js/ui-pastel-sakuga.js`, 10 JS nguyên bản trong `web/vendor/sakuga/`, `manifest.json`, `tests/verify_migration_phase4.py`. Files frontend cập nhật: index, app/state/api và chatbot (ID Wake ổn định). Không sửa backend/lõi nghiệp vụ/config/secrets; không dọn Streamlit trước Phase 5.

## Vendor và token

Đã đọc lại đầy đủ skill: https://sakuga-vfx.vercel.app/skills/sakuga-vfx/SKILL.md, áp dụng Wire it in / Check it. Tải bằng HTTP nguyên bản, load từng file bằng script thường; không module, không gộp/chia/sửa vendor. Tải lại độc lập và đối chiếu SHA-256: **10/10 khớp**. Nguồn và hash tại `web/vendor/sakuga/manifest.json`.

Override đúng 21 tên thực tế: --sk-card, --sk-ink, --sk-dim, --sk-soft, --sk-pri, --sk-pri-ink, --sk-acc, --sk-track, --sk-r, --sk-bw, --sk-sh, --sk-btn-sh, --sk-btn-line, --sk-alt-sh, --sk-alt-line, --sk-tick, --sk-fill, --sk-on-pri, --sk-slider-width, --sk-input-width, --sk-progress-width.

Canvas dùng palette public `SakugaFX.P` tách biệt CSS, nên adapter ứng dụng đồng bộ P sang màu Pastel OS. Toggle chứa bitmap sprite nguyên bản, màu xanh tím trong hình vẽ không đổi chính xác theo --sk-*; giữ nguyên tài nguyên như yêu cầu, không có xanh neon. Có thể chỉnh style ngoài vendor nếu cần tinh chỉnh màu bitmap ở lượt review thiết kế.

## Vị trí component và event

| Component | Vị trí | Binding / listener |
|---|---|---|
| sakuga-button | Tất cả nút hành động trong Sidebar, Hero, gợi ý, Chat, VA, Twitch; nút phụ dùng secondary | click → cùng handler native; API adapter gắn action theo request, gọi done() chỉ khi API thành công, chat chỉ khi SSE done. Lỗi HTTP hoặc ok:false không done |
| sakuga-radio | Sidebar Không gian làm việc | change, đọc value → handler workspace chung; value được đồng bộ lại khi đổi theme |
| sakuga-slider | 4 inference parameters Sidebar | input/change, Number(value), bindDualControl; min/max/step/unit; rộng 100%, margin-top 35px |
| sakuga-tabs | VA Control Deck, đủ 3 panel | change/detail.value → handler tab chung; selected index đồng bộ từ AppState.va.tab |
| sakuga-input | Các text input ngắn: VA kênh/game/title/tên, Quick Cue; Twitch channel/command/câu hỏi preview | input/change → AppState; properties value, disabled; name cho form. Chat đa dòng giữ textarea riêng theo theme |
| sakuga-toggle | Nghe Twitch trong dry-run VA; dry-run Twitch | change, checked → boolean chung; chừa khoảng trống cho splash/sprite |
| sakuga-checkbox | enabled từng nhân vật, LIVE ack VA/Twitch, allow @mention | change/checked; giữ native counterpart và đồng bộ disabled |
| sakuga-progress | Panel tác vụ Wake GPU / Start worker | reset/set(0) khi chờ, set(1,true) sau kết quả thành công; sakuga:done cập nhật label và đóng panel. Không demo, không tạo phần trăm tiến độ giả. Panel chừa 70px trên/110px dưới |
| sakuga-toast | Góc phải dưới toàn trang, right/bottom 24px, z-index 9999 | UI.notice gọi show(text), thông báo cả thành công/lỗi; banner văn bản vẫn giữ để đọc nội dung dài |
| sakuga-tooltip | Bốn inference parameters | label/text; vendor xử lý hover/focus/tap/Escape |

Textarea, number input và color picker có bản native riêng cho hai theme vì Sakuga không cung cấp loại tương đương. Header theme/sidebar toggle dùng control chung để luôn chuyển theme được. Radio/tab có native hacker-only và Sakuga pastel-only; các cặp form/action dùng ctrl-hacker/ctrl-pastel. Không sửa AppState hoặc dựng lại workspace khi đổi theme.

## Cách ly motion / canvas

- HackerMotion dừng GSAP/Matrix khi sang pastel như Phase 3.
- Sakuga adapter dùng public paused/advance; hacker ẩn canvas.sakuga-fx và control pastel, expire hiệu ứng trang trí cũ để không replay khi quay lại. Không chỉnh mã core.
- Reduced motion: core calm loại bỏ phát sinh VFX; adapter pause clock, settle state bằng public advance khi tương tác, CSS ẩn front canvas và bỏ transform ở các control chính. State/form vẫn thay đổi.
- Front canvas nguyên bản là fixed toàn viewport, pointer-events:none. Back canvas của button nguyên bản có vùng rộng hơn control và tạo scroll overflow ở 390px. Adapter thêm stylesheet **của ứng dụng** trong shadow root để back canvas cũng fixed viewport; không sửa file vendor và không đặt overflow:hidden cắt hiệu ứng.
- Public paused ngừng advance/draw; core nguyên bản vẫn có thể giữ callback requestAnimationFrame nhẹ để kiểm tra paused. Không tuyên bố đã hủy rAF nội bộ Sakuga vì core không expose API đó. Matrix rAF được hủy hoàn toàn.

## Kiểm chứng thực tế

`.venv/Scripts/python.exe tests/verify_migration_phase4.py`: **PASS**, 7 nhóm chức năng + layout/color checks:

- **Pointer:** Chromium mouse press/drag slider, click radio/tabs/input/toggle/checkbox/button. Giá trị truyền qua AppState và native counterpart.
- **Touch:** CDP Input.dispatchTouchEvent touchStart/touchEnd trên preview Twitch, kết quả nhận từ API thật.
- **Keyboard:** focus slider + ArrowRight thay giá trị; Tab đi đến Sakuga control. Không tuyên bố đã kiểm tra mọi phím của mọi component.
- **Forms:** new FormData trên form Twitch chứa giá trị sakuga-input có name; checkbox đổi checked và AppState. Các form khác dùng JSON AppState như kiến trúc API, không phụ thuộc FormData.
- **Hai độ rộng:** 1440px và 390px, chụp đủ 3 workspace và riêng 3 tab Control Deck; không cuộn ngang. Quét computed background của article/metric/banner/textarea đang hiển thị không thấy surface tối.
- **API:** Chat SSE với client LLM giả; đổi theme trong stream vẫn hoàn tất. Save config VA/Twitch vào thư mục tạm; preview offline. API Wake giả trả ok:false không gọi done, ok:true có done. Progress nhận kết quả tác vụ, không demo.
- **Cách ly:** sang hacker canvas Sakuga ẩn và paused, các ctrl-pastel không hiện, Matrix chạy lại; draft/slider đồng bộ. Reduced motion ẩn VFX và checkbox vẫn hoạt động.
- **Console:** không pageerror/console.error. Backend regression: `tests/test_migration_backend.py` **7 PASS**.

Ảnh và log tại `artifacts/migration-phase4/`, kết quả `results.json`. Đã mở ảnh desktop Chat/VA, mobile Twitch/VA và khung phản ứng button để rà layout/effect vượt control. Khung phản ứng dùng pointer thật rồi public SakugaFX.advance với các bước .05/.12/.25/.45/.8 giây (cộng dồn), **không chạy look.mjs và không gọi đó là xem realtime**. Hit có lettering/burst lớn, settle thu nhỏ rồi rời đi; nhãn nút vẫn có text state độc lập. Toggle bitmap dùng sheet gốc nên không suy diễn mọi nét màu đã được CSS recolor.

Không gọi GPU/Twitch thật, không đăng nhập OAuth thật. Fixture FastAPI dùng config tạm và LLM/worker giả; các tiến trình kiểm thử đã dừng. Chưa đo FPS/hardware thấp, chưa chứng nhận hồi quy toàn diện Phase 5. Font khai báo Be Vietnam Pro/JetBrains Mono kèm system fallback, chưa đóng gói file font riêng.

## Stop & Verify Gate 4

- [x] Liệt kê vị trí và listener từng Sakuga component như bảng trên.
- [x] Vendor nguyên bản đã đối chiếu hash; fixed canvas không cắt bởi wrapper; palette CSS/P đồng bộ Pastel OS (bitmap toggle giữ gốc).
- [x] Sidebar + đủ 3 workspace không có hộp đen/neon, titlebar không đè nút, không double titlebar; ảnh và layout checks desktop/mobile.
- [x] Chuyển hacker ẩn control/VFX Sakuga và dừng draw; giữ state và chat stream.
- **DỪNG tại Gate 4. Người dùng kiểm tra trực tiếp trước khi duyệt Phase 5.**

Chạy bản thật:

```powershell
.\.venv\Scripts\python.exe -m uvicorn server:app --reload --host 127.0.0.1 --port 8000
```

Mở http://localhost:8000, chọn PASTEL OS và kiểm tra Sidebar, Chat, 3 tab Control Deck, Twitch. Nút Wake/Start/OAuth ở bản thật vẫn có tác dụng thật theo backend.
