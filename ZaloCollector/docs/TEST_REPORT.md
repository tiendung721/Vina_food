# Báo cáo kiểm thử

Ngày: 26/11/2026, giờ Việt Nam. Nguồn kiểm thử là dữ liệu giả lập tự tạo; không đọc hội thoại thật trong phiên triển khai này.

## Môi trường

Windows Python 3.12.10; Node 24.14.0; npm 11.9.0; Docker Desktop 4.97.0, Engine 29.9.2; Compose 5.6.1. Container MongoDB 8.0.16, Python 3.12.12-slim, Nginx 1.28.0-alpine. Chrome cài trên máy được Playwright mở bằng profile tạm.

PAD package Microsoft.PowerAutomateDesktop 11.2611.191.0 được phát hiện. Chưa có bằng chứng Designer nhận candidate Robin hoặc selector UI mở nhóm/header/scroll hoạt động trên Zalo thật.

## Các lệnh và kết quả

| Kiểm tra | Lệnh hoặc bằng chứng | Kết quả |
|---|---|---|
| Unit + integration Python | VINAFOOD_RUN_INTEGRATION=1; python -m pytest -q | PASS: 32 test, gồm 22 test unit/contract/Agent/helper và 10 integration |
| DOM JavaScript | frontend: npm.cmd test | PASS: 8 test bằng jsdom |
| Frontend production | npm.cmd run build và Docker multi-stage build | PASS; Vite 6.4.6; còn cảnh báo bundle lớn |
| Browser Dashboard | npm.cmd run test:e2e, Chrome headless profile riêng | PASS: login, overview, search, detail, export, monitoring, groups, events, audit, logout |
| Compose development | docker compose config --quiet; up -d --build | PASS: mongo/api/web healthy; chỉ web publish loopback 8080 |
| Compose production overlay | TLS_CERT_DIR đặt cho kiểm tra cấu hình; compose -f base -f prod config --quiet | PASS về cú pháp; chưa thử host/TLS thực |
| Root Agent thực | seed_demo -> ingest-once -> sync-once -> status | PASS: 3 tin giả lập ban đầu được lưu và ACK |
| Ngắt API rồi gửi | Dừng API, tạo thêm 3 tin, sync-once | PASS: sent=0, NETWORK_ERROR; giữ 3 ACKED cũ + 3 RETRY |
| Khởi động lại Compose | scripts/verify_restart.py; down không -v rồi up --wait | PASS: manifest dữ liệu/index không đổi, 34 messages tại thời điểm chụp |
| Gửi tiếp sau phục hồi | Agent sync-once và status | PASS: sent=3; local outbox có 6 ACKED, không mất 3 tin chờ |
| Agent chạy vòng lặp và stop flag | agent run rồi tạo data/agent.stop | PASS: dừng an toàn, giữ đủ 6 ACK |
| SQLite doctor | agent doctor | PASS: integrity_check=ok, backend_ready=true; PAD health chưa có lúc kiểm tra |
| Mongo backup/restore | scripts/backup_local.py --verify-restore | PASS: restore vào database riêng, counts/indexes/document hashes khớp |
| PAD/Zalo thật | Xem PAD_TEST.md | BLOCKED |
| Kiểm tra secrets trong source | So sánh secrets local với 64 file source/docs/contracts | PASS, không in giá trị secrets |
| Ubuntu deployment và unattended | Chưa có host/domain/certificate hoặc phiên test unattended | NOT_RUN |

Các test frontend ban đầu phát hiện selector accessibility menu/close và việc Vitest thu nhầm file Playwright. Đã sửa accessible menu labels, dùng đóng drawer bằng bàn phím và tách Vitest test include; kết quả PASS ở bảng là sau khi sửa.

## Phạm vi bằng chứng

Python integration dùng HTTP tới Nginx/FastAPI/MongoDB chạy Docker thật. Kiểm tra token/scope, partial response, thay đổi nội dung cùng identity, concurrent retry, concurrent alias conflict, escaped search tiếng Việt, date filter, statistics, JSONL, CSRF/Origin, request size và heartbeat Agent/PAD.

Unit Agent kiểm tra replay 10 lần, hai tin cùng text khác ID, full frame suffix, alias conflict, content changed, BOM/tmp/malformed/partial spool, crash sau commit trước archive, lease recovery, mất ACK, response thiếu/mâu thuẫn, HTTP 401/429/413/503 và retention giữ pending/biên nhận chống trùng.

Helper test hợp nhất các batch lịch sử giả lập bị virtualize, lấy đúng tối đa 50 theo timestamp ứng viên, dừng khi selector chưa xác minh, đổi nhóm quay về search và ghi possible_gap khi không gặp checkpoint. Đây không phải bằng chứng PAD thật tải được 50 tin.

Browser test dùng dữ liệu có marker DỮ LIỆU GIẢ LẬP và đoạn HTML/script làm nội dung. Tin được hiển thị như text, không thực thi. Screenshot audit ở data/exports/dashboard-audit.png là dữ liệu test.

## Backup và restart

Archive kiểm chứng: data/backups/vinafood_20261126T095537Z_a2cf9812.archive.gz. File verification JSON cùng tên nằm cạnh archive.

Restore test database: vinafood_zalo_restore_check_0e9072f8. Tại snapshot backup có 31 messages, 1 group, 1 collector, 1 admin. Script so sánh count, index và SHA-256 của document cho bốn collection ổn định. Database test và archive được giữ để kiểm tra; không tự drop hoặc restore đè.

Lần restart sau đó kiểm tra snapshot 34 messages. Các con số là trạng thái tại thời điểm từng phép thử, không phải tổng hiện tại của Dashboard sau các lần seed/test tiếp theo.

## Gate nghiệm thu

| Gate | Trạng thái | Lý do |
|---|---|---|
| Contracts, SQLite, retry/dedup và raw durability | PASS theo bộ test giả lập | Có test replay/crash/ACK và chạy Agent local |
| API/Mongo/auth/search/export/statistics | PASS theo integration đã liệt kê | Không đồng nghĩa đã kiểm mọi tình huống bảo mật |
| Dashboard các luồng chính | PASS | Browser test trên Chrome |
| Synthetic E2E | PASS | Spool -> SQLite -> HTTP -> Mongo -> Dashboard |
| PAD-01 paste/import | BLOCKED | Chưa thao tác Designer thực |
| PAD-02 tự mở PWS | BLOCKED | Thiếu selector hiện hành và test browser/PAD thật |
| E2E-02 tin thật PWS | BLOCKED | Chưa chạy flow trên tab Zalo được phép |
| E2E-03 30 phút trên nhóm thật | NOT_RUN | Chưa có phiên thu thật |
| OPS-01 giữ dữ liệu sau Compose restart | PASS | Manifest không đổi, pending gửi tiếp được |
| OPS-02 backup/restore | PASS | Restore sang DB riêng, kiểm tra manifest |
| OPS-03 Ubuntu/HTTPS | NOT_RUN | Mới xác minh cú pháp overlay |
| OPS-04 unattended/lock/RDP/reboot | NOT_RUN | Cần phiên test và license phù hợp |

Đổi mật khẩu/thu hồi phiên khác và token rotation có code/API nhưng chưa có phép thử browser đầy đủ trong báo cáo này. Chưa thử disk full thật, mất mạng đúng 5 phút, Chrome crash thật hoặc đổi UI Zalo thật.

Demo thu tin Zalo thật chưa đạt cổng nghiệm thu cuối cùng cho tới khi PAD-02 và E2E-02 PASS. Không dùng việc mở nhóm thủ công hoặc fixture để thay các gate này.

## Việc cần thực hiện tại máy thật

1. Theo PAD_SETUP.md để probe/capture selector và kiểm chứng trên đúng phiên bản Designer/Chrome.
2. Thử candidate Robin hoặc dựng từng action bằng UI, ghi lại flow export thật.
3. Chạy từ Welcome và nhóm khác; kiểm tra tên trùng/logout dừng an toàn.
4. Thu tin PWS hợp lệ, đối chiếu một event_id xuyên suốt và chạy thử 30 phút/restart.
5. Cập nhật bảng gate bằng bằng chứng thực tế. Không sửa thành PASS chỉ vì đã có source.

## Cập nhật PAD thật 02/12/2026

Bảng phía trên là snapshot kiểm thử ngày 26/11/2026. Lần PAD thật ngày 02/12/2026 (`run_id=253a8584-22fd-4679-a4d1-8b836b603b90`) đã tự mở đúng nhóm, cuộn và đọc DOM, ghi snapshot vào `data/spool/`, rồi chuyển sang `POLL` với `group_verified=true`, `error_code=null`. Báo cáo backfill ghi 12 tin chữ qua 2 lượt cuộn, dừng `NO_NEW_VISIBLE_TEXT`; không khẳng định đã lấy đủ 50 tin hoặc toàn bộ lịch sử. PAD-01/02 và chặng PAD -> spool của thu tin thật đã có bằng chứng PASS trong phiên này. E2E-02 tới SQLite/API/Mongo/Dashboard, phiên chạy 30 phút và restart trên nhóm thật vẫn chưa được kiểm chứng.

Sau thay đổi selector cuộn, kiểm tra local: 22 pytest PASS, 12 DOM test PASS, frontend build PASS. Mười integration test dùng Docker được skip vì Docker Engine không chạy trong lần kiểm tra này; kết quả integration PASS ở bảng ngày 26/11 vẫn là kết quả của phiên trước.

## Cập nhật giờ thu thập gần nhất 07/12/2026

Đã bổ sung `last_collected_at`. Một quan sát mới hơn của cùng tin được Agent gửi lại với cùng event_id; server chỉ tăng thời gian quan sát và giữ nguyên nội dung, collected_at và received_at ban đầu. Replay cũ không làm thời gian lùi. Nếu quan sát mới đến trong khi chờ ACK, outbox giữ việc cập nhật mới ở PENDING để gửi tiếp. Biên nhận sau retention giữ thời gian quan sát và có thể khôi phục payload khi tin thực sự được đọc lại.

Dashboard hiển thị “Thu thập gần nhất”, mặc định sắp xếp/lọc theo trường này, và giữ các thời điểm lần đầu trong chi tiết. Hợp đồng spool của PAD không đổi.

Kiểm tra: 34 pytest unit/contract PASS; 11 integration HTTP/Mongo PASS; 18 DOM test PASS; frontend build PASS; hai luồng browser PASS, gồm phép thử đọc lại cập nhật giờ trên cùng một dòng. Phép thử browser mới ban đầu dùng accessible name quá chặt cho nút có icon; đã sửa locator và chạy lại thành công.

Đã backup SQLite trước khi phục hồi thời gian từ archive. 122 archive được kiểm tra, không có file thiếu/không hợp lệ; 42 tin được phục hồi giờ quan sát mới hơn và được API ACK. Đối chiếu metadata MongoDB trước/sau xác nhận giờ thu/nhận lần đầu của toàn bộ 116 bản ghi có sẵn không thay đổi. Không dùng thời điểm bảo trì để giả lập giờ quét.

API và web đã rebuild/restart trên Docker local; Agent Windows đã được khởi động lại bằng mã mới. Không thay đổi logic chạy liên tục của flow PAD trong thay đổi này.
