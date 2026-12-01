# Cơ sở dữ liệu

## SQLite Windows

messages lưu UUID, group/aliases, payload JSON, content_hash và purged_at. message_aliases unique theo group_id/identity_kind/identity_value. outbox có PENDING, SENDING, RETRY, ACKED, DEAD_LETTER; SENDING có lease_until, attempts và retry time.

spool_files giữ ID collector/run/sequence, hash và đường dẫn raw; spool_members liên kết từng tin với file nguồn. File PARTIAL giữ raw trong quarantine. diagnostic_items chỉ giữ reason/raw_ref và thông tin đã gửi sự kiện, không đưa full text vào log.

collector_state giữ checkpoint và thông tin scan. schema_migrations ghi version. Kết nối thêm các cột bảo trì nếu database demo cũ thiếu; không xóa bảng.

Sau cleanup đủ điều kiện, messages chỉ còn biên nhận identity/content hash và purged_at; alias/outbox ACK vẫn giữ. Replay không tạo event mới. Export local chỉ xuất raw chưa purge.

## MongoDB

messages giữ raw/normalized, source, full frame ID, qid_hash, identity quality và UTC timestamps. received_at do server tạo. Không lưu raw qid, không có classification/processing.

groups/collectors quản lý allowlist và heartbeat. admin_users/sessions giữ hash mật khẩu/token. audit_logs/system_events chứa metadata thao tác/lỗi. login_limits giữ bucket rate limit có TTL.

Unique indexes: event_id; group_id+qid_hash và group_id+frame_id với partial filter kiểu string. Session token hash và group/collector/username unique. TTL index thu hồi session hết hạn và bucket rate limit.

Application Mongo user chỉ có readWrite trên database ứng dụng. Root credential không được truyền vào API service. Dữ liệu BSON date được serialize ISO UTC ở API.

Raw content không có API sửa. Các alias mới chỉ được nối khi không mâu thuẫn; concurrent enrichment được đọc lại để tránh ACK sai khi hai qid khác cùng tranh một frame.
