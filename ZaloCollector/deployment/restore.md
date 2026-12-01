# Backup và restore

Windows có scripts/backup_local.py; Ubuntu có deployment/backup.sh. Backup chứa dữ liệu và hash tài khoản, phải được bảo vệ bằng ACL/mã hóa theo hạ tầng. Không gửi archive lên chat hoặc commit vào Git.

## Thử restore trên Windows development

~~~powershell
.\.venv\Scripts\python.exe scripts\backup_local.py --verify-restore
~~~

Script tạo file .archive.gz trong data/backups, restore sang database mới có hậu tố restore_check và kiểm tra counts, indexes, hash toàn bộ document của messages/groups/collectors/admin_users. Không restore đè database đang dùng.

Sessions, audit và các collection khác vẫn có trong archive. Phép so sánh tự động dùng các collection ổn định để tránh TTL/rate-limit thay đổi trong lúc test. Database restore_check được giữ để người vận hành kiểm tra; script không tự drop.

## Restore dữ liệu thật

1. Xác minh đúng archive, database đích, quyền truy cập và mục đích.
2. Dừng Agent/ingest hoặc có cửa sổ không ghi; backup dữ liệu đích trước.
3. Copy archive vào Mongo container, dùng mongorestore với tài khoản phù hợp và nsFrom/nsTo để restore thử vào database mới.
4. Kiểm tra counts, unique indexes và mẫu raw/timestamp/identity.
5. Chỉ chuyển ứng dụng sang dữ liệu đã khôi phục sau khi xác nhận. Không dùng --drop vào database đang hoạt động như bước mặc định.

Secrets được truyền từ ENV trong container, không chép literal vào lệnh hoặc báo cáo chia sẻ.

## SQLite

Dừng Agent để chạy lệnh backup qua sqlite3 backup API. Không chỉ copy collector.db trong khi WAL đang hoạt động. Đích backup phải là file mới, có thư mục cha tồn tại. Test restore bằng bản sao database riêng trước khi thay file làm việc.
