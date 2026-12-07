# API của bộ thu

Base URL local: http://127.0.0.1:8080. Prefix /api/v1; health không dùng prefix. OpenAPI tại /api/openapi.json và trang tham chiếu /api/docs.

## Xác thực

Admin POST /auth/login bằng username/password, nhận cookie HttpOnly và csrf_token. GET /auth/me phục hồi CSRF token sau reload. Các POST/PATCH Admin dùng X-CSRF-Token và Origin hợp lệ. Logout thu hồi session. Đổi mật khẩu qua /auth/change-password, thu hồi các phiên khác.

Collector chỉ dùng Authorization: Bearer với token riêng. Không dùng session Admin để ingest và không dùng token Collector đọc tin.

Không đưa secrets thật vào ví dụ hoặc log chia sẻ.

## Ingest

POST /collector/messages/batch theo contracts/ingest-v1.schema.json. Envelope sai -> 422; body quá 2 MiB -> 413. Envelope hợp lệ xử lý độc lập từng message, tối đa 100.

Response 200 có batch_id, schema_version và results gồm item_index, event_id, status, server_message_id, error_code, retryable. accepted/duplicate mới được ACK khi đúng batch/index/UUID và có server ID. rejected giữ local raw; retry giữ pending. Mỗi item ngoài group trả GROUP_NOT_ALLOWED và không insert.

`collected_at` và `received_at` giữ thời điểm thu/nhận lần đầu. `last_collected_at` là thời điểm thu gần nhất; payload cũ không có trường này được suy ra từ `collected_at`. Khi đọc lại cùng định danh và cùng nội dung, Agent gửi cập nhật với cùng event_id, server tăng `last_collected_at` theo thời điểm quan sát lớn nhất mà không tạo bản ghi khác. Gửi lại quan sát cũ không làm thời gian lùi hoặc biến thành giờ gửi request.

401 token sai, 403 collector_id không khớp, 429 rate limit, 503 DB unavailable. Giao tiếp Agent không tự follow redirect và luôn xác minh TLS.

## Danh sách và xuất

GET /messages: q, group_id, collector_id, sender, date_from, date_to, time_field, sort, page, page_size. q/sender tối đa 200 ký tự; page_size tối đa 100, page tối đa 10.000.

time_field: received_at (mặc định API), collected_at, last_collected_at, sent_at_candidate. Ngày có timezone; khoảng [date_from,date_to). sort cho received_at, collected_at, last_collected_at, sent_at_candidate, sender_name; mặc định -last_collected_at, tiền tố - là giảm dần, _id là tie-break. Dashboard mặc định lọc thời gian và sắp xếp theo lần thu gần nhất.

GET /messages/{id} trả một bản ghi. ID sai/không có -> 404.

GET /messages/export dùng cùng bộ lọc, limit tối đa 10.000, JSONL. Header X-Matching-Count là tổng phù hợp; X-Export-Limit là giới hạn lượt xuất. Nếu tổng vượt giới hạn, UI cảnh báo thu hẹp bộ lọc.

GET /statistics/overview: total, today, missing_time, time_field, updated_at. Today áp dụng bộ lọc hiện tại và ngày Việt Nam theo trường thời gian được chọn.

GET /statistics/timeline: mặc định 30 ngày, tối đa 366 bucket ngày; UI ghi rõ giới hạn này.

## Quản trị và giám sát

- GET /groups; PATCH /groups/{group_id}: display_name/enabled, tăng revision và audit. Không đẩy cấu hình xuống Windows.
- GET /collectors: heartbeat và trạng thái thực; không trả token hash.
- POST /collectors/{collector_id}/rotate-token: token mới trả một lần; cập nhật secret Windows và restart Agent. Không tự chạy trong quá trình test.
- POST /collector/heartbeat: contracts/heartbeat-v1.schema.json; sự kiện kỹ thuật giới hạn 20, chống ghi trùng theo event_id.
- GET /system/events: page, code, severity, date_from/date_to.
- GET /audit-logs: page, actor, action, date_from/date_to.

Health chỉ trả live/ready, không lộ cấu hình.

## Lỗi

~~~json
{"error":{"code":"AUTH_REQUIRED","message":"AUTH_REQUIRED","request_id":"..."}}
~~~

Validation errors không phản chiếu full message text hoặc credentials. HTTP 413 do Nginx có thể trả trang lỗi mặc định; Agent xử lý theo status và không phụ thuộc JSON cho trường hợp này.
