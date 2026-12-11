# Báo cáo kiểm thử

## Thay trang Tổng quan bằng Kibana — 09/12/2026

Đã thay giao diện Tổng quan cũ bằng dashboard Kibana ngay sau đăng nhập, bỏ mục Thống kê Kibana riêng và các truy vấn/poll tổng quan cũ. Khung hiển thị dùng chiều rộng trang, thanh trạng thái gọn, bộ lọc trong Kibana và nút mở trình chỉnh sửa. Cập nhật hướng dẫn sử dụng.

Kiểm tra sau thay đổi: **72 Python PASS** (27 integration mặc định SKIP), **26 JavaScript PASS**, frontend production/Docker web build PASS; **8 browser PASS** gồm 6 luồng quản trị giả lập, 1 luồng xem tin quét lại và 1 luồng Tổng quan Kibana thực. Ca Tổng quan xác nhận mở ngay sau login, không còn mục menu/trường lọc cũ, không phát request thống kê/tin cũ, đủ 4 panel, tổng khớp Mongo, không pageerror và logout chặn Kibana. Đã xem screenshot `data/exports/kibana-dashboard.png` và cập nhật web container local; các dịch vụ hiện healthy. Không thay backend, dữ liệu hay luồng PAD trong lượt chỉnh giao diện này.

## Elasticsearch và Kibana — 09/12/2026

Đã triển khai local ES/Kibana 9.5.7, Mongo replica set một thành viên và worker Change Streams. Đã kiểm tra cả nâng cấp trên volume Mongo đang có và khởi tạo Mongo/replica set từ volume trống trong Compose project tạm; project tạm đã được dọn sau kiểm tra. Mongo/API/web/ES/Kibana healthy, worker chạy.

Kết quả: **72 Python unit PASS**, **13 API/Mongo integration PASS** trong database tạm, **3 Mongo CDC/Elasticsearch integration PASS** trong database/index tạm, **26 JavaScript PASS**, **6 browser managed PASS**, **1 browser Kibana PASS**. Frontend production build và Docker API/web build PASS. Không chạy 11 integration legacy vào database thật. Có cảnh báo dependency Starlette/httpx và kích thước bundle frontend; không có lỗi build.

Các ca ES kiểm tra: tìm không dấu/đúng cụm, người gửi, nhóm/ngày, thống kê/export cùng bộ lọc, giới hạn phân trang, thu lại không tăng số tin và giữ thời điểm thu đầu, xóa/khôi phục/purge, hydrate Mongo khi index còn trễ, replay không hồi sinh tin, bulk thất bại giữ checkpoint, retry không tạo bản trùng, đối soát bản mồ côi và dựng lại index bị mất. Browser thực xác nhận bốn panel, tổng số khớp Mongo với cùng khoảng thời gian, không có pageerror, chưa đăng nhập/logout đều bị chặn ở đường dẫn Kibana.

Đã backup Mongo và khôi phục thử thành công trước chuyển đổi. Công cụ kiểm chứng backup được sửa để so sánh indexes theo tên: thứ tự tạo index khi restore không phản ánh thay đổi dữ liệu. Sau triển khai, số tin vẫn **52**, hash nội dung/timestamps và indexes của collection messages khớp bản restore đã xác minh. Không sửa raw/audit, checkpoint hay outbox Windows. Screenshot local ở `data/exports/kibana-dashboard.png` (không đưa vào Git).

Giới hạn: cấu hình local một node, chưa benchmark tải lớn/HA; tìm kiếm/thống kê nhất quán sau đồng bộ. Không nghiệm thu thêm PAD/Zalo thật trong thay đổi này. Vận hành và quyền truy cập: [SEARCH_KIBANA.md](SEARCH_KIBANA.md).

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

## Bộ PAD dùng chung nhiều nhóm — 08/12/2026

Đã bổ sung quản trị nhóm động, config/report theo Collector, session bật/tắt, Agent điều phối và một flow PAD vận chuyển dùng chung. Không build flow theo từng nhóm. Hướng dẫn cài/chuyển đổi: [MULTI_GROUP_PAD.md](MULTI_GROUP_PAD.md).

| Kiểm tra | Kết quả |
|---|---|
| Python unit/contract và integration mới | 53 PASS, gồm 7 integration API/Mongo riêng biệt |
| Bộ integration cũ ghi vào demo | 11 SKIP; không chạy vào database có hội thoại thật |
| JavaScript DOM/driver | 24 PASS |
| Browser admin thêm/xác minh/bật/tắt nhóm, trạng thái lỗi/chậm | 2 PASS, API giả lập, Chrome headless tại 4174 |
| Frontend production build | PASS |
| Docker build API và web | PASS |
| PAD LangParser cho flow chung | PASS, 24 statement, 0 lỗi cú pháp |
| PAD Designer/Zalo thật và độ trễ 10–15 giây | Chưa nghiệm thu |

Integration mới dùng database ngẫu nhiên `vinafood_managed_test_<uuid>` rồi dọn đúng database đó. Có kiểm tra Agent chạy vòng lặp thực với PAD giả lập: tự lấy cấu hình, giao công việc, bỏ baseline, nhận tin mới, lưu SQLite và ACK vào MongoDB. Không gửi dữ liệu giả lập lên database demo. Unit tests gồm thu bù hơn 50 tin, restart, pause giữ backlog, loại kết quả cũ, timeout theo nhóm và cấu hình 550 nhóm chia report thành nhiều request.

Driver tests kiểm tra ghim nhóm trùng tên, proof sau khi click thực thi, cache job để không click lại, gợi ý hoạt động không xuất preview, vô hiệu proof khi có thao tác người dùng và từ chối thứ tự DOM đảo ngược. Kiểm thử này không chứng minh selector/DOM thật của danh sách hội thoại hoặc nhóm trống đã được xác minh cho bộ mới.

Chỉ build image và tạo file `data/exports/pad_managed/Zalo_Multi_Group_Common.robin.txt`; chưa khởi động API/web mới để áp migration vào database demo, chưa sửa bản flow đã lưu trong PAD, chưa chạy Agent managed trên dữ liệu thật. raw/audit/archive và dữ liệu demo được giữ nguyên. Cần thực hiện quy trình chuyển đổi trong hướng dẫn trước khi chạy bộ mới.

Các cảnh báo không chặn build: Starlette TestClient báo deprecation HTTPX; Vite báo kích thước bundle. Không đổi dependencies trong thay đổi này.

### Cập nhật triển khai local 08/12/2026

Theo yêu cầu chạy `docker compose up -d --build api web`, đã sao lưu và kiểm chứng restore trước khi cập nhật. Backup: `data/backups/vinafood_20261208T073508Z_004db65b.archive.gz`; 133 tin, 1 nhóm, 1 Collector và 1 admin. API/web mới đã được khởi động, Mongo/API/web đều healthy; `/health/ready` và `/` trả 200, OpenAPI có API thêm nhóm và cấu hình runtime. Sau migration vẫn có 133 tin và 1 nhóm; nhóm đã có trường quản trị managed. Chưa thay flow trong PAD hoặc nghiệm thu Zalo thật.

### Quy tắc lấy lịch sử lần đầu — 08/12/2026

Theo yêu cầu mới, nhóm chưa có dữ liệu/biên nhận được gom tối đa 50 tin văn bản gần nhất trước khi polling. Có `BACKFILLING`, số tin thực tế và lý do dừng. Mốc cuối được cố định từ lượt đầu để thu được tin mới đến trong khi đang đọc lịch sử. Biên nhận hoàn tất và publication/checkpoint được lưu bền vững, tránh khởi tạo lại sau restart hoặc pause; sau xóa toàn bộ cả biên nhận thì có thể khởi tạo lại. Nhóm đã có dữ liệu giữ checkpoint và không tự bù lên 50.

Kiểm tra: **64 Python PASS** (gồm 7 integration với Mongo riêng biệt), 11 integration cũ SKIP; **24 JavaScript PASS**; **3 browser PASS**. Các ca mới gồm gộp trang chồng nhau và chọn đúng 50 tin mới nhất, nhóm ít tin, restart giữa lượt đầu, tin đến sau mốc trong khi cuộn, hết giới hạn, trang chỉ có media, dữ liệu có sẵn trên server/local, nâng cấp nhóm trống từ quy tắc cũ và đặt lại sau purge toàn bộ. Browser kiểm tra nhãn tải lịch sử và hiển thị số thực tế khi dưới 50. Docker API/web build và khởi động thành công, các service healthy.

Đã khởi động lại Agent bằng mã mới; giữ nguyên dữ liệu demo hiện có (1 tin ở một nhóm, nhóm còn lại 0 tin). Trước cập nhật, PAD đang dừng nên không tự bấm Run. Flow PAD chung không đổi cấu trúc, không cần dán lại. Lượt cuộn lấy 50 tin bằng bản mới trên Zalo thật vẫn cần kiểm chứng khi người vận hành chạy flow và bật nhóm trống.

### Thùng rác và xóa có chọn lọc — 08/12/2026

Đã thêm Xem tin nhắn theo nhóm, xóa nhóm giữ tin, xóa từng/nhiều tin, hai tab thùng rác, khôi phục và xóa vĩnh viễn. Khôi phục nhóm luôn tắt theo dõi. Danh sách, chi tiết, xuất, thống kê và biểu đồ loại tin trong thùng rác; bộ lọc vẫn có nhóm đã xóa còn tin.

Kiểm tra: **75 Python PASS**, gồm **11 integration API/Mongo dùng database tạm**; **11 integration cũ SKIP** để không ghi vào demo. **26 JavaScript PASS**, **5 browser PASS**, frontend production build PASS. Sau lượt đầy đủ, bổ sung kiểm tra migration nguồn cho tin cũ và receipt đến muộn sau restore: 11 integration chạy lại PASS, rồi 4 ca thùng rác/receipt chạy lại PASS sau gia cố revision chống ghi đảo thứ tự.

Các ca xóa mới kiểm tra: soft delete/restore/hard delete, Mongo không còn tài liệu nội dung sau purge, giữ tin/nhóm khác cùng alias, không tái nhập từ UUID mới hay nhóm thêm lại, seed không hồi sinh nhóm đã purge, CSRF/phạm vi token, phân trang/version và ACK, giữ biên nhận khởi tạo 50 tin, lọc body trước khi trả PAD nhưng giữ frontier, cache JS theo phiên bản, SQLite/outbox/aliases/archive/JSONL/backup SQLite được dọn chọn lọc, replay spool không hồi sinh nội dung, phục hồi hash ledger và báo chờ khi còn backup nhị phân.

API/web đã rebuild và chạy trên Docker local; Mongo/API/web healthy, `/` và `/health/ready` trả 200. Agent Windows đã restart và nhận receipt version `0`; SQLite integrity `ok`. Kiểm tra API quản trị bằng phiên riêng xác nhận 2 nhóm, 51 tin, hai thùng rác trống, pending cleanup 0. Hash các ID, nội dung và thời gian trước/sau rollout bằng nhau. Chỉ bổ sung metadata nguồn còn thiếu ở bản ghi cũ; không test xóa dữ liệu thật.

PAD trước rollout đang dừng (Run bật, Stop tắt) và được giữ dừng. Không thay cấu trúc flow chung. Browser kiểm tra thao tác bằng API giả lập; chưa nghiệm thu lại PAD/Zalo thật cho tính năng xóa. Phạm vi dọn và giới hạn backup/bản xuất bên ngoài: [TRASH.md](TRASH.md).

### Chạy theo lịch và thu lại tin riêng — 09/12/2026

Agent đã có scheduler bền vững 120 giây, Run URL launcher và batch có điểm kết thúc/ACK STOP. Flow sinh mới mang batch ID để chặn flow đến muộn, không còn vòng lặp thường trực giữa các lượt. Công tắc luôn cho phép bật/tắt, session/checkpoint được giữ qua pause/resume. Lượt định kỳ chỉ nhận tin sau checkpoint; xóa một phần hoặc toàn bộ không tự khởi tạo lại 50 tin. Thêm UI/API yêu cầu thu lại theo identity cho tin đã purge; khôi phục trực tiếp từ thùng rác giữ nguyên.

Kiểm tra: **85 Python PASS**, trong đó **13 API/Mongo integration dùng database tạm**; **11 integration legacy SKIP** để tránh chạy vào demo. **26 JavaScript PASS**, **6 browser PASS**, frontend production build PASS. Flow mới qua parser PAD bản cài trên máy: **26 statements, 0 syntax errors**. Docker API/web build PASS.

Các ca mới kiểm tra 50 → thêm 3 → thêm 2 theo đúng mốc 120 giây bằng đồng hồ giả lập; PAD dừng giữa lượt, không launch trùng, trạng thái chờ không bị cảnh báo 15 giây; bật/tắt chưa xác minh; giữ checkpoint qua restart; xóa 3 tin không tự lấp lại; recovery session không dịch mốc live; tìm tin cũ hơn 50 tin gần nhất và báo thiếu; giới hạn request/identity; ACK ingest, chuyển phiên bản receipt khi nhập lại; xóa lần nữa làm quyền cũ mất hiệu lực và vẫn thu lại được bằng yêu cầu mới. Ca tích hợp cuối mô phỏng PAD qua giao thức job/file, xử lý SQLite/outbox và ingest Mongo thật, không đọc Zalo thật.

Mongo kiểm thử chạy trong container tạm với tmpfs, port loopback 27019, URI riêng qua `VINAFOOD_TEST_MONGO_URI`; mỗi test tạo/xóa database tên ngẫu nhiên. Không khởi động lại các container demo đã dừng, không chạy Agent thật và không sửa DB/checkpoint hội thoại thật. Chỉ bổ sung cấu hình local mặc định 120 giây và sinh file flow để dán.

**Chưa nghiệm thu trên PAD Designer/Zalo thật:** thay Main của flow một lần, bảo đảm Run URL không cần xác nhận và kiểm tra tự chạy/dừng qua hai chu kỳ thật. Parser PASS không chứng minh import/action/runtime PASS. File đã chuẩn bị: `data/exports/pad_managed/Zalo_Multi_Group_Common.robin.txt`; hướng dẫn tại [MULTI_GROUP_PAD.md](MULTI_GROUP_PAD.md).

### Dashboard Kibana theo UI Reference — 09/12/2026

Dashboard Tổng quan được thay bằng 13 panel Vega trên Kibana 9.5.7: 4 KPI, phân bổ nhóm, xu hướng giờ/ngày/tuần/tháng, phân loại AI, heatmap, top người gửi, chất lượng dữ liệu và 3 panel thông tin nghiệp vụ. Giao diện sáng, lưới 12 cột, card trắng bo góc, icon pastel và biểu đồ dùng dữ liệu Elasticsearch hiện tại. Sidebar, header chung và các trang nghiệp vụ giữ nguyên.

Phần AI/phân loại, ưu tiên và trạng thái xử lý hiện dùng empty state vì mapping không có các trường tương ứng. Không thêm AI, trường dữ liệu, backend API hoặc dữ liệu mẫu vào hệ thống. Heatmap tính theo lần thu đầu ở Việt Nam; giờ gửi được ghi rõ là ứng viên. Không hiển thị phần trăm so kỳ trước khi chưa có dữ liệu so sánh.

Kiểm tra hoàn tất:

- **72 Python PASS**, 27 integration mặc định SKIP; chạy riêng **13 API/Mongo integration PASS** và **3 Elasticsearch/CDC integration PASS**, đều dùng database/index tạm. 11 integration legacy không chạy vào dữ liệu hiện tại.
- **29 frontend unit/DOM PASS**; TypeScript và Vite production build PASS.
- **9 browser PASS**: 6 luồng quản trị dùng API fixture, 1 ca thời gian quét lại dùng fixture, 1 luồng xem/tìm/chi tiết/xuất dữ liệu và 1 ca Dashboard Kibana dùng dịch vụ đang chạy. Không thêm hội thoại thử vào database ứng dụng.
- Dashboard kiểm tra đủ 13 SVG, tổng số khớp API thống kê, lựa chọn nhóm thật, tên người gửi chứa dấu nháy/ký tự đặc biệt, tập rỗng, khoảng ngày tùy chọn theo UTC+7, click người gửi/donut/heatmap, kết hợp bộ lọc nhóm + người gửi + thời gian, đặt lại bộ lọc và trình chiếu.
- Xác nhận auto-refresh 15 giây thực sự render lại biểu đồ trong cùng document iframe; kiểm tra không xuất hiện lỗi JavaScript hoặc giá trị trục thời gian NaN. Các signal KPI không được giữ lại từ tập dữ liệu cũ; chỉ lựa chọn độ phân giải của biểu đồ xu hướng được giữ qua refresh.
- Kiểm tra kích thước 1920×1080 và 2560×1440, không tràn ngang; ảnh tại `data/exports/kibana-dashboard-1920.png` và `data/exports/kibana-dashboard-2560.png`. Đã xem ảnh và đối chiếu bố cục/màu sắc với reference; nội dung AI dùng trạng thái thiếu dữ liệu thay cho biểu đồ minh họa.

Script `scripts/redesign_dashboard.py` xuất saved objects hiện tại vào `data/backups/kibana/` trước khi import thiết kế mới, giữ data view cũ. Worker vẫn không ghi đè dashboard đã tồn tại khi khởi động. Chỉ áp cấu hình biểu đồ và frontend; không chạy PAD, không thay collector/checkpoint, MongoDB hay Elasticsearch mapping. Đây là kiểm chứng giao diện/dữ liệu thống kê, không phải nghiệm thu PAD/Zalo thật.

### Sửa phiên xem vẫn giữ Dashboard cũ — 09/12/2026

Ảnh người dùng cho thấy frontend mới nhưng iframe vẫn là bố cục 4 panel. Kiểm tra trực tiếp xác nhận saved object trên máy chủ đã có 13 panel, trong khi image API/search-worker đang chạy vẫn đóng gói template 4 panel. Kiểm thử bổ sung tái hiện việc phiên đã mở bố cục cũ tiếp tục giữ 4 panel sau thao tác tải lại/đổi link; các ca mở trình duyệt mới trước đó chưa bao phủ tình huống này.

Đã chuyển Dashboard sang ID theo phiên bản `vinafood-messages-overview-premium-v1`, khởi tạo lại iframe khi đổi ID, ép chế độ xem và kiểm tra đủ 13 ID panel trước khi đánh dấu sẵn sàng. URL nhúng đổi document path sang `/kibana/app/dashboards/` để phiên đang dùng bundle cũ cũng điều hướng document thay vì chỉ đổi hash. Script migration sao lưu Dashboard trước khi tạo ID mới. Rebuild image API/web và recreate cả API, worker, web; không thay nghiệp vụ tìm kiếm/thu thập hoặc mapping.

Kiểm tra sau sửa: **72 Python PASS**, **13 API/Mongo integration PASS**, **3 Elasticsearch/CDC integration PASS**, **32 frontend unit/DOM PASS**, production Docker builds PASS. **2 browser PASS** gồm ca Dashboard đầy đủ và ca nâng cấp trong cùng phiên: mở fixture bố cục 4 panel dùng biểu đồ cũ, kiểm tra cảnh báo, nhận bản mới đủ 13 SVG, xác nhận iframe cũ đã được thay còn document website giữ nguyên, tải lại trong cùng browser context vẫn đủ 13 panel. Fixture saved object được xóa sau kiểm tra, không tạo hội thoại thử.

Sau recreate, đọc trực tiếp runtime worker và saved object đều xác nhận cùng ID mới, template/saved layout cùng 13 panel; Elasticsearch vẫn có 52 tin. Ảnh kiểm chứng phiên cũ chuyển sang bản mới: `data/exports/kibana-dashboard-upgrade-existing-session.png`. Đây vẫn là kiểm chứng Dashboard, không chạy PAD/Zalo thật.
