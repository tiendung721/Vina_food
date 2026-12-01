# Quyết định triển khai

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
