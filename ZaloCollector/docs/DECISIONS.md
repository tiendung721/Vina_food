# Quyết định triển khai

## Trang Tổng quan dùng Kibana — 09/12/2026

Theo yêu cầu tiếp theo: thay toàn bộ nội dung Tổng quan cũ bằng dashboard Kibana, hiển thị ngay sau đăng nhập. Bỏ mục Thống kê Kibana riêng, dùng bộ lọc trong iframe và mở rộng vùng hiển thị. Tổng quan không gọi/poll các API thống kê, danh sách tin hay collector cũ; trạng thái đồng bộ do component dashboard theo dõi. Chức năng giám sát và xem nội dung vẫn ở các trang tương ứng. Giữ nguyên dashboard/saved objects đã lưu.

## Bổ sung ngày 09/12/2026: Elasticsearch và Kibana

Theo yêu cầu mới của chủ dự án: thêm Elasticsearch/Kibana và dashboard nhúng. Mở rộng tìm kiếm/thống kê, thay thế quyết định chỉ tìm literal bằng Mongo. Giữ nguyên thu văn bản, không AI/nhãn/phân loại/Redis. Mongo là dữ liệu chính; replica set một thành viên local cung cấp Change Streams cho một worker bulk có checkpoint. ES/Kibana 9.5.7 chỉ ở network nội bộ; Nginx xác minh phiên quản trị trước mọi đường dẫn `/kibana/`. Dashboard đếm theo `collected_at`, giờ Việt Nam; group label kèm mã để không gộp nhóm trùng tên. Chế độ literal, dữ liệu gốc, checkpoint thu tin và outbox giữ nguyên. Vận hành và giới hạn: [SEARCH_KIBANA.md](SEARCH_KIBANA.md).

## Bổ sung ngày 08/12/2026: thùng rác

Theo yêu cầu mới của chủ dự án: xóa nhóm giữ toàn bộ tin cũ; tin và cấu hình nhóm được đưa vào thùng rác, khôi phục hoặc xóa vĩnh viễn tại đó. Không tự hết hạn. Khôi phục nhóm để theo dõi tắt. Purge tin xóa tài liệu nội dung khỏi MongoDB và dọn chọn lọc các bản Windows do Agent quản lý; biên nhận không chứa nội dung được giữ để chống tái nhập và không reset lượt lịch sử 50 tin. Đánh dấu rồi dọn thay cho thao tác xóa trực tiếp nhằm có khả năng khôi phục và xác nhận rõ số lượng. Backup nhị phân/bản xuất bên ngoài cần xử lý theo phạm vi trong [TRASH.md](TRASH.md); không báo hoàn tất local khi còn bản cần xử lý.

## Quyết định ban đầu

Ngày: 26/11/2026. Phạm vi chủ dự án xác nhận: chỉ thu văn bản; không phân loại. Đặc tả V2 là nguồn yêu cầu.

| Nội dung | Quyết định và lý do |
|---|---|
| Cổng local | 127.0.0.1:8080, chỉ mở loopback trong demo |
| Container | mongo, api, web; frontend static + Nginx chung image |
| Hàng đợi | SQLite outbox ở Windows; API lưu Mongo trực tiếp |
| Redis/worker | Không thêm vì không có xử lý sau ingest trong phạm vi |
| Tổ chức backend | API nhỏ tập trung app/main.py; Mongo repository tách riêng; startup tạo index/seed idempotent |
| Shared contracts | Pydantic làm nguồn sinh JSON schemas; frontend có types; contract examples/test kiểm tra nhất quán |
| Danh tính | UUID lưu một lần ở SQLite; qid hash và full frame là aliases theo nhóm |
| Raw | Giữ content_raw, chỉ normalize bản tìm kiếm; không sửa theo quan sát sau |
| Metadata mới | Local có thể bổ sung alias; server bổ sung alias có kiểm tra conflict; giữ metadata sender đầu tiên |
| Cleanup | Bảo trì bằng CLI có preview và --apply; không bật lịch xóa tự động trong demo để người vận hành kiểm soát |
| Biên nhận sau cleanup | Giữ event_id, group/aliases, content hash và ACK; xóa raw đủ hạn để không mất khả năng dedup |
| Giữ file lỗi | Quarantine/PARTIAL/dead-letter không áp dụng tự xóa 30 ngày |
| Search | Literal có dấu, escaped và case-insensitive; không có tìm theo nghĩa/không dấu mặc định |
| Sort/date | received_at mặc định, tie-break _id; ngày UI dùng Việt Nam, API khoảng [from,to) UTC |
| Export | JSONL stream tối đa 10.000 bản ghi/lượt, báo tổng số phù hợp để người dùng thu hẹp bộ lọc |
| Auth | Cookie HttpOnly/SameSite strict, CSRF header và Origin check; một Admin |
| Bootstrap | Secrets ngẫu nhiên tại setup; restart không reset tài khoản/token |
| Rate limit | Mongo fixed windows; collector 240 request/phút, login 10 lần/15 phút; không cần Redis |
| PAD helper | Flow gọi cùng JS source qua Browser của PAD; Python helper lưu phase/backfill/spool, không điều khiển browser ngoài PAD |
| JS source | core.js là nguồn; các file named JS được sinh bằng scripts/build_pad.py; runtime current.js nằm trong data/pad |
| UI selectors | verified=false mặc định, các field thiếu để null; không đoán selector production |
| PAD lock | OS lock cho helper, lease toàn phiên 120 giây; scan/health vẫn có thời hạn riêng |
| Backfill | 50 text, 12 lần cuộn, chờ khoảng 1,5 giây; khi thứ tự thiếu bằng chứng ghi possible_gap |
| Readiness | API chỉ ready sau kết nối Mongo và initialize index/seed; DB write concern bật journaling |
| Dependencies | Các requirements được khóa từ môi trường demo; lock hiện bao gồm công cụ test để dễ tái lập |
| Production overlay | Compose hỗ trợ !override; yêu cầu Compose >=2.24.4, TLS cert được provision ngoài source |
| Seed | Tin giả lập có marker rõ trong text và frame ID, không tự chèn trên UI production |
| Dữ liệu cũ | raw và audit đã tồn tại trước triển khai; giữ nguyên |

Package PAD được phát hiện không chứng minh action text import được. Candidate Robin và các selector còn cần kiểm chứng Designer/Zalo thật. Không đánh dấu các gate đó PASS.

## Yêu cầu đã chốt ngày 09/12/2026: lịch 2 phút và thu lại có chủ đích

- Agent chạy nền, giữ lịch/checkpoint trong SQLite và gọi PAD qua Run URL. PAD phục vụ một batch hữu hạn, ACK lệnh STOP rồi thoát; mặc định 120 giây. Lượt trùng khi đang bận bị bỏ qua. Một flow dùng chung cho mọi nhóm; không thêm cloud scheduler hay dịch vụ mới.
- Bật/tắt theo dõi lưu ý định của admin, không yêu cầu PAD đang chạy/nhóm đã xác minh. Mỗi lần đọc vẫn phải xác minh đúng nhóm. Bật lại giữ session và checkpoint, thu bù tin trong thời gian tắt. Thay thế quy tắc cũ tạo baseline mới khi bật lại.
- Lần đầu tối đa 50 tin, lần sau chỉ nhập phần sau checkpoint, kể cả vượt 50 tin mới. Xóa tin không đặt lại checkpoint và không tự nạp lại lịch sử.
- Tin trong thùng rác được khôi phục trực tiếp. Tin đã xóa vĩnh viễn có yêu cầu Thu lại từ Zalo theo identity, session riêng, không dịch mốc đang thu tin mới. Quyền đọc lại gắn với request và change ID; không xóa toàn bộ tombstone hay bỏ chống trùng.
- UI tách số tin hiện có, kết quả khởi tạo, kết quả lượt gần nhất và lịch tiếp theo. Khoảng nghỉ theo lịch là WAITING, bỏ ngưỡng cảnh báo 15 giây cũ.
- Migration chỉ thêm schema/index/cấu hình; giữ dữ liệu thật, raw/audit, outbox và checkpoint. Cần dán lại Main của flow PAD một lần và kiểm chứng Run URL/PAD/Zalo thật riêng với test mô phỏng.
