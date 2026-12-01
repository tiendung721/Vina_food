# Vận hành

## Mỗi lần bắt đầu

Kiểm tra Docker healthy, Agent doctor và Dashboard collector status. Mở PAD bằng user phù hợp, kiểm tra Zalo đăng nhập, chạy flow từ trạng thái không cần mở sẵn PWS. verified=false hoặc GROUP_UNVERIFIED phải ngăn đọc nội dung.

## Khi lỗi

| Mã hoặc hiện tượng | Hướng xử lý |
|---|---|
| LOGIN_REQUIRED | Đăng nhập Zalo hợp lệ thủ công; chạy lại sau khi xác minh |
| SELECTORS_UNVERIFIED | Hoàn tất probe/capture/test selector theo PAD_SETUP |
| GROUP_NOT_FOUND/GROUP_AMBIGUOUS | Kiểm tra tên và loại kết quả; không chọn bừa |
| GROUP_UNVERIFIED/DOM_CHANGED | Dừng đọc, khảo sát selector và kiểm thử lại |
| POSSIBLE_GAP | Kiểm tra đoạn thiếu; bounded catchup không bảo đảm khôi phục toàn bộ |
| API_UNAUTHORIZED | Kiểm tra token/collector và ENV, giữ outbox |
| GROUP_NOT_ALLOWED | Kiểm tra enabled/allowlist server; Agent giữ retry |
| NETWORK_ERROR/5xx | Chờ mạng/backend; Agent backoff và giữ pending |
| Disk/file lock | Giải phóng tài nguyên hợp lệ, giữ spool; không xóa pending |
| IDENTITY_CONFLICT/CONTENT_CHANGED | Giữ raw trong quarantine, kiểm tra bằng chứng identity; không merge mù |

Heartbeat 15 giây. Server dùng mốc 45/90 giây cho online/stale/offline; PAD scan >30 giây hoặc chưa xác minh nhóm => degraded. Không xem Agent online là bằng chứng đã thu tin thành công.

## Bảo trì

Chạy backup trước nâng cấp. Docker stop/down giữ named volume; down -v là thao tác xóa dữ liệu.

Dừng Agent trước CLI export/backup/cleanup để không tranh writer lock. cleanup mặc định preview, --apply mới tác động. Pending/dead-letter/quarantine không tự xóa; SQLite giữ biên nhận identity sau khi raw đã được purge để vẫn chống trùng.

Raw tạm của một phiên backfill chưa commit có thể còn trong data/pad nếu flow bị ngắt. Không tự xóa khi chưa xác minh đã vào spool. Đây cũng là dữ liệu riêng tư cần bảo vệ và sao lưu phù hợp.

## 24/7

Backend có restart policy. Unattended PAD cần môi trường/license/session phù hợp và kiểm thử reboot, lock, sleep, RDP, Chrome crash, logout, network và UI change. Hiện chưa nghiệm thu các điều kiện này.

Không cấu hình service/Task Scheduler thay đổi hệ thống tự động trong phiên triển khai demo. Hướng dẫn vận hành cần được áp dụng trên máy collector được tổ chức cấp phép.
