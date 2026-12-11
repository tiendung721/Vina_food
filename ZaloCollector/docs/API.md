# API của bộ thu

Mở rộng ngày 09/12/2026: `search_mode=all|phrase|literal` (mặc định `all`), hỗ trợ không dấu ở `all`/`phrase` khi bật search. Có `q`/`sender`: danh sách, export, overview và timeline dùng cùng query ES; chi tiết và danh sách không từ khóa đọc Mongo. `GET /analytics/status` yêu cầu admin, trả trạng thái và URL dashboard. `GET /analytics/authorize` dùng cho Nginx auth_request. Phân trang ES giới hạn `page*page_size <= 10000`; tổng nhất quán sau đồng bộ. Chi tiết: [SEARCH_KIBANA.md](SEARCH_KIBANA.md).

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

- GET/POST /groups; PATCH /groups/{group_id}; POST /groups/{group_id}/verify: quản trị nhóm động, tăng revision và audit. tracking_enabled điều khiển thu thập; enabled giữ vai trò chấp nhận ingest dữ liệu cũ. Xem [Multi-group PAD](MULTI_GROUP_PAD.md).
- GET /collector/config; POST /collector/runtime-status: cấu hình và xác nhận áp dụng từng nhóm cho Agent/PAD chung; cần token Collector.
- GET /collectors: heartbeat và trạng thái thực; không trả token hash.
- POST /collectors/{collector_id}/rotate-token: token mới trả một lần; cập nhật secret Windows và restart Agent. Không tự chạy trong quá trình test.
- POST /collector/heartbeat: contracts/heartbeat-v1.schema.json; sự kiện kỹ thuật giới hạn 20, chống ghi trùng theo event_id.
- GET /system/events: page, code, severity, date_from/date_to.
- GET /audit-logs: page, actor, action, date_from/date_to.

Health chỉ trả live/ready, không lộ cấu hình.

## Thùng rác

Các đường dẫn dưới đây có prefix `/api/v1`. Chi tiết hành vi và phạm vi dọn: [TRASH.md](TRASH.md).

| API | Nội dung |
|---|---|
| POST `/messages/trash` | Body `{"ids":["<message ObjectId>"]}`; đưa các tin đang hoạt động vào thùng rác |
| POST `/groups/{group_id}/trash` | Đưa nhóm vào thùng rác, tắt theo dõi, giữ các tin |
| GET `/trash/messages` | Cùng bộ lọc tìm kiếm tin; phân trang, sắp theo thời điểm xóa mới trước |
| GET `/trash/groups` | Danh sách nhóm trong thùng rác, phân trang |
| POST `/trash/messages/restore`, `/trash/messages/purge` | Body `ids` là message ObjectId; chỉ tác động tin trong thùng rác |
| POST `/trash/groups/restore`, `/trash/groups/purge` | Body `ids` là group_id; khôi phục ở trạng thái tắt hoặc xóa cấu hình, luôn giữ tin |
| GET `/trash/cleanup` | `pending_count`: số tin xóa vĩnh viễn đang chờ xác nhận dọn bản local |
| GET `/collector/deletions` | Token Collector; `known_version`, `version`, `after`, `limit` (mặc định 200, tối đa 500); snapshot nhất quán, sai phiên bản trả 409 |
| POST `/collector/deletions/ack` | Token Collector; `items` gồm `message_id`, `change_id`, `state` (`PENDING`, `DONE`, `ERROR`, `BACKUP_PENDING`), tối đa 200 |

POST quản trị yêu cầu cookie/CSRF. Mỗi body `ids` có 1–100 ID; lặp ID không nhân số lượng tác động. Chỉ xóa vĩnh viễn từ thùng rác; không tự dọn theo thời hạn. Kết quả có `changed`, `ids`; xóa nhóm có `messages_retained=true`. Tin trong thùng rác không xuất hiện ở các API danh sách/chi tiết/thống kê/xuất thường.

GET `/groups` thêm `options`, chứa cả các nhóm đã xóa còn tin lịch sử để lọc; `items` chỉ có cấu hình hoạt động. Ingest trả `status=deleted`, `retryable=false`, `error_code=MESSAGE_DELETED` hoặc `GROUP_DELETED` cho bản gửi lại đã bị chặn. Agent bỏ bản chờ này thay vì retry/dead-letter. Biên nhận identity không chứa nội dung được giữ để chống tái nhập.

## Lịch PAD và thu lại tin (09/12/2026)

- `PATCH /groups/{group_id}` nhận `tracking_enabled` bất kể trạng thái xác minh/máy thu; bật lại giữ `tracking_session_id`. Xác minh là điều kiện đọc tin, không phải điều kiện lưu công tắc.
- `GET /groups` thêm `message_count` (tin đang hoạt động) và `purged_count`; runtime thêm `WAITING`, `next_run_at`, `last_run_new_count`. `initial_history_count` là kết quả khởi tạo, không phải số tin hiện có.
- `GET /groups/{group_id}/recovery-candidates`: các biên nhận tin đã xóa vĩnh viễn của nhóm, không có nội dung; `page`, `page_size` (1–100).
- `POST /groups/{group_id}/recoveries`: Admin/CSRF, body `{"ids":["<deletion message_id>"]}` (1–100). Trả 201 và request ID. Tối đa một yêu cầu đang chuẩn bị/chạy cho mỗi nhóm. 409 khi lựa chọn thay đổi hoặc đã có yêu cầu chưa hoàn tất.
- `GET /groups/{group_id}/recoveries`: 20 yêu cầu gần nhất với `received_count`, `target_count`, trạng thái `QUEUED`, `RUNNING`, `SENDING`, `COMPLETED`, `PARTIAL`, `ERROR`.
- `GET /collector/config` thêm `recoveries`: request ID, nhóm/nguồn, tên/mã dòng, revision và danh sách biên nhận identity được phép đọc lại. Không chứa nội dung.
- `POST /collector/runtime-status` thêm `recoveries`, `next_run_at`, `schedule_seconds`, `launcher_error`; PAD có trạng thái `WAITING`. `found_ids` chỉ ghi tin tìm thấy, không thay thế xác nhận ingest thành công.
- Snapshot và Message thêm `recovery_request_id` optional; snapshot có `scan_mode=recovery`. Backend kiểm tra Collector, request, nhóm, identity và phiên bản biên nhận trước khi nhận lại. Payload mang quyền cũ sau lần xóa mới bị trả `deleted/RECOVERY_NOT_AUTHORIZED` hoặc `MESSAGE_DELETED`.

## Định dạng lỗi API

~~~json
{"error":{"code":"AUTH_REQUIRED","message":"AUTH_REQUIRED","request_id":"..."}}
~~~

Validation errors không phản chiếu full message text hoặc credentials. HTTP 413 do Nginx có thể trả trang lỗi mặc định; Agent xử lý theo status và không phụ thuộc JSON cho trường hợp này.
