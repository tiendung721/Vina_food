# Thiết lập Windows

Đường dẫn mặc định D:\Work\Project\Vinafood\ZaloCollector. Có thể chuyển project; setup tạo config theo root hiện tại. Không đặt SQLite trên network share.

## Server local

1. Mở Docker Desktop, chọn Linux containers và chờ Engine sẵn sàng.
2. Từ project root chạy scripts/start_local.ps1 bằng PowerShell.
3. Mở http://127.0.0.1:8080. Xem thông tin Admin bootstrap trong .env tại máy, không chia sẻ file.
4. Nếu lỗi, dùng docker compose ps và docker compose logs api --tail 50. Không gửi output docker compose config đầy đủ vì có secrets; dùng config --quiet.

## Agent

Chạy collector_windows/setup.bat rồi run_agent.bat. setup không overwrite config đã có. Khi đổi project root, sửa root_dir trong collector.json. api_base_url local chỉ HTTP loopback; server ngoài máy phải HTTPS.

Agent tự đọc .env tại project root; ENV hiện có được ưu tiên. Nếu token sai, Agent tạm dừng upload theo backoff, giữ raw/outbox. Cập nhật đúng token, restart Agent hoặc retry item khi đã sửa; không xóa database.

## PAD

Xem PAD_SETUP.md: extension/WebDriver, cùng Windows user, capture selector, thử candidate Robin hoặc dựng UI từng action. Tài liệu này không cung cấp mật khẩu Zalo và không tự đăng nhập.

Chrome nên có tab/profile riêng cho Collector. Khi QR/login xuất hiện, đăng nhập hợp lệ thủ công. Không dùng profile/cookie trích xuất từ người khác.

Flow yêu cầu search đúng nhóm từ Welcome/nhóm khác và xác minh header. Mặc định selectors chưa verified nên chưa thu được tin thật.

## Dừng và mở lại

Agent: stop_agent.bat hoặc Ctrl+C. PAD: tạo data/stop.flag; xóa flag trước phiên Run mới. Nếu Designer bị ngắt đột ngột, chờ lease 120 giây hết trước init lại.

Server: docker compose stop; mở lại bằng docker compose up -d. Không dùng down -v khi muốn giữ dữ liệu.
