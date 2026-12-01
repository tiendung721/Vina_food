# Triển khai server lên Ubuntu

Trạng thái: chưa có host/domain/certificate được cung cấp; chưa triển khai Ubuntu thực tế. Overlay đã được kiểm tra cú pháp Compose, chưa được kiểm thử HTTPS trên server.

## Chuẩn bị

Cài Docker Engine/Compose theo chính sách hạ tầng, Compose >=2.24.4 để hỗ trợ ports !override. Chuyển source sạch, không mang venv Windows, browser profile, secrets demo hoặc dữ liệu raw không cần thiết.

Tạo .env server riêng, secrets ngẫu nhiên mới và APP_BASE_URL=https://domain-thuc. APP_ENV=production, SESSION_COOKIE_SECURE=true. MONGO_URI dùng host service mongo và app user; không dùng root.

Đặt TLS_CERT_DIR trỏ tới thư mục certificate gồm fullchain.pem và privkey.pem, hạn chế quyền private key. Nginx production lấy certificate từ thư mục mount read-only. Chưa có bộ cấp/gia hạn certificate tự động trong repository; dùng cơ chế của hạ tầng và reload Nginx sau khi gia hạn.

## Chạy

~~~sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
~~~

Mở firewall cho 80/443 cần thiết; Mongo/API vẫn không publish. Kiểm tra HTTPS/certificate hợp lệ, health, login và synthetic ingest trước khi nối dữ liệu thật.

Agent Windows đổi api_base_url sang domain HTTPS và token được cấp. Giữ SQLite/outbox/checkpoint. Không tắt TLS verification để xử lý lỗi certificate.

## Chuyển dữ liệu

Backup/restore có kiểm chứng trước migration; không copy volume Mongo trực tiếp giữa OS. Restore thử vào database riêng, so sánh counts/index/metadata. Dừng ghi trong cửa sổ chuyển đổi cuối và giữ phương án quay lại phiên bản tương thích.

## Nghiệm thu

Chỉ ghi deploy PASS khi đã thử host thật, certificate, firewall, auth, ingest và backup/restore. Chạy 24/7 PAD là bài kiểm tra Windows riêng, không đạt chỉ nhờ backend Ubuntu đang chạy.
