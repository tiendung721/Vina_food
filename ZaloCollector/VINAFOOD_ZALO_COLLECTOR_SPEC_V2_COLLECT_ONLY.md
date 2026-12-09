# Đặc tả Vinafood Zalo Collector thu thập tin nhắn văn bản

Phiên bản tài liệu: 2.0  
Ngày cập nhật: 26/11/2026  
Thư mục dự án: D:\Work\Project\Vinafood  
Thư mục module: D:\Work\Project\Vinafood\ZaloCollector

## 1. Mục tiêu và phạm vi

Xây dựng phần mềm thu thập tin nhắn văn bản từ nhóm Zalo được phép theo dõi, lưu dữ liệu gốc tại máy Windows, chống trùng, đồng bộ lên server và hiển thị trên Web Dashboard để xem, tìm kiếm, xuất dữ liệu và giám sát hoạt động thu thập.

Yêu cầu hiện tại của chủ dự án là thu được tin nhắn về hệ thống. Phiên bản này không phân loại nội dung tin nhắn, không gán nhãn và không dùng AI.

Tài liệu này thay thế phạm vi chức năng trong bản VINAFOOD_ZALO_COLLECTOR_CODEX_SPEC.md phiên bản 1.0 đối với công việc triển khai tiếp theo. Nếu hai bản khác nhau thì áp dụng phiên bản 2.0 này. Việc viết lại đặc tả không đồng nghĩa đã bắt đầu triển khai hoặc đã nghiệm thu phần mềm.

### 1.1. Các yêu cầu đã chốt

| Hạng mục | Yêu cầu |
|---|---|
| Dữ liệu V1 | Chỉ tin nhắn văn bản |
| Nhóm thử nghiệm | Nhóm kiểm soát issue PWS (Tạm thời) |
| Nguồn dữ liệu | Zalo Web tại https://chat.zalo.me trên Chrome, bằng tài khoản được phép sử dụng |
| Bộ thu trên Windows | Power Automate Desktop (PAD), JavaScript đọc DOM và Python 3.12 |
| Mở nhóm | PAD tự tìm kiếm, mở đúng nhóm và xác minh trước khi đọc tin |
| Lịch sử ban đầu | Cố gắng lấy tối đa 50 tin văn bản gần nhất có thể truy cập; mong muốn lấy được ít nhất 20 nếu lịch sử và giao diện cho phép |
| Thu tin mới | Từ yêu cầu chốt ngày 09/12/2026: mỗi 120 giây chạy một lượt có điểm kết thúc; chỉ lấy tin mới theo checkpoint, không chạy chồng |
| Khởi chạy demo | Agent chạy nền và tự gọi flow PAD theo lịch; PAD hoàn tất lượt rồi dừng |
| Công tắc theo dõi | Bật/tắt bất cứ lúc nào; không yêu cầu PAD đang chạy hoặc đã xác minh. Bật lại giữ checkpoint và thu bù tin trong thời gian tắt |
| Tin đã xóa | Lượt định kỳ không nhập lại. Khôi phục trực tiếp từ thùng rác hoặc tạo yêu cầu Thu lại từ Zalo cho các tin đã xóa vĩnh viễn |
| Lưu tại Windows | SQLite, file JSON/JSONL gốc và log |
| Đồng bộ | Tự gửi dữ liệu lên backend, giữ dữ liệu chờ khi mất mạng |
| Backend | FastAPI và MongoDB |
| Dashboard | Giao diện tiếng Việt để xem tin, tìm kiếm, lọc, xuất dữ liệu, thống kê số lượng và giám sát |
| Tài khoản Dashboard | Một Admin; không đăng ký công khai, không xây nhiều vai trò |
| Môi trường demo | Windows; các dịch vụ server chạy bằng Docker Desktop Linux containers |
| Triển khai sau demo | Collector tiếp tục ở Windows; backend, database và Dashboard chuyển lên Ubuntu bằng Docker Compose |
| Vận hành dài hạn | Có giám sát, phát hiện lỗi và tự phục hồi các lỗi có thể xử lý |

### 1.2. Chức năng ngoài phạm vi

Chi tiết thay đổi vận hành ngày 09/12/2026 ở `docs/MULTI_GROUP_PAD.md` và `docs/DECISIONS.md` thay thế các mô tả vòng lặp 5 giây/Run thủ công trong phần thiết kế legacy bên dưới. Các yêu cầu xác minh đúng nhóm, bảo toàn dữ liệu và chống trùng vẫn áp dụng.

- Không gán nhãn, danh mục nội dung, phân loại tự động hay phân loại thủ công.
- Không xây Rule Engine, cấu hình quy tắc, hàng đợi phân loại hoặc màn hình duyệt kết quả phân loại.
- Không tích hợp OpenAI hoặc nhà cung cấp AI khác. Không cần API key, model, prompt, ngân sách hay chỉ tiêu độ đúng của phân loại.
- Không tự tóm tắt, suy luận trạng thái lỗi, độ ưu tiên, người phụ trách, SLA hoặc gộp tin thành ticket.
- Không tải ảnh, file, video, audio, sticker; không OCR hoặc xử lý tài liệu đính kèm.
- Không tự gửi, trả lời, sửa hoặc thu hồi tin nhắn trên Zalo.
- Không cam kết thu toàn bộ lịch sử, thu tuyệt đối không bỏ sót hoặc xác định được người gửi khi giao diện không cung cấp.
- Không chạy nhiều tài khoản Zalo hoặc nhiều collector cùng thu một nhóm trong demo.
- Không xây chức năng điều khiển máy Windows từ Dashboard.

Với tin có văn bản kèm media hoặc trích dẫn, chỉ lưu phần văn bản mới do người gửi nhập. Không gộp phần trích dẫn vào nội dung mới. Tin chỉ có ảnh, file hoặc reaction không tạo thành bản ghi văn bản rỗng.

### 1.3. Những thay đổi so với bản 1.0

| Nội dung | Phạm vi phiên bản 2.0 |
|---|---|
| Thu tin, lưu gốc, chống trùng, gửi lại | Giữ |
| Backend, MongoDB, Dashboard | Giữ |
| Đăng nhập, tìm kiếm, xuất dữ liệu, giám sát, backup | Giữ |
| Nhãn, danh mục, quy tắc và kết quả phân loại | Bỏ khỏi phiên bản này |
| OpenAI, cấu hình AI, usage và ngân sách AI | Bỏ khỏi phiên bản này |
| Worker và Redis phục vụ phân loại | Không triển khai |
| Trạng thái xử lý | Chỉ theo dõi thu thập, lưu và đồng bộ; không có trạng thái phân loại |

Các giá trị ghi là mặc định kỹ thuật có thể được điều chỉnh khi có lý do rõ ràng và phải ghi vào docs/DECISIONS.md. Không tự thay đổi phạm vi chức năng đã chốt.

## 2. Luồng hoạt động và kiến trúc

~~~text
Zalo Web
  -> PAD tự mở và xác minh nhóm
  -> JavaScript đọc tin văn bản từ DOM
  -> PAD ghi file JSON hoàn chỉnh
  -> Python Agent kiểm tra, chống trùng và lưu SQLite
  -> Outbox bền vững chờ gửi
  -> FastAPI nhận và lưu MongoDB
  -> Dashboard hiển thị dữ liệu đã lưu
~~~

Outbox là danh sách tin đã lưu tại Windows nhưng chưa được server xác nhận. Agent gửi lại các tin này sau lỗi mạng hoặc sau khi khởi động lại.

Spool là thư mục nhận các file JSON do PAD ghi. Agent chỉ đọc file đã ghi xong. Archive giữ các file gốc đã được xử lý; quarantine giữ dữ liệu có lỗi hoặc chưa xác minh được để kiểm tra kỹ thuật.

### 2.1. Nguyên tắc lưu và xác nhận

1. PAD ghi xong file tạm rồi đổi tên sang JSON trong cùng filesystem.
2. Agent kiểm tra và ghi tin, identity, outbox bằng transaction SQLite.
3. Agent chỉ chuyển file sang archive sau khi transaction thành công.
4. API chỉ trả accepted sau khi MongoDB đã xác nhận ghi bền vững theo cấu hình.
5. Agent chỉ đánh dấu ACKED khi nhận đúng xác nhận cho tin tương ứng.
6. Dashboard đọc trực tiếp dữ liệu đã lưu trong MongoDB; không có bước phân loại hoặc xử lý AI trước khi hiển thị.

Nếu server đã ghi nhưng phản hồi bị mất, Agent gửi lại cùng event_id. Server phải nhận ra bản trùng và trả xác nhận phù hợp.

Mục tiêu là gửi ít nhất một lần từ dữ liệu đã được lưu bền vững, đồng thời không tạo bản ghi trùng cho identity đủ tin cậy. Không tuyên bố exactly-once hoặc không mất dữ liệu từ phía giao diện Zalo trong mọi tình huống.

### 2.2. Công nghệ

| Thành phần | Công nghệ |
|---|---|
| Tự động hóa Windows | PAD, Chrome và extension/WebDriver tương thích phiên bản |
| JavaScript | Đọc DOM hiển thị, trả JSON cho PAD |
| Agent | Python 3.12, sqlite3, HTTP client, Pydantic, rotating logs |
| Backend | Python 3.12, FastAPI, Pydantic v2, PyMongo, Uvicorn |
| Database server | MongoDB |
| Frontend | React, TypeScript, Vite, Ant Design |
| Web server | Nginx; Dashboard và API cùng origin |
| Kiểm thử | pytest, DOM fixture bằng jsdom hoặc tương đương, frontend unit/smoke test |
| Đóng gói | Docker Compose v2, named volumes, healthchecks, restart policy |

Không thêm Redis, worker hoặc dịch vụ xử lý nền khi chưa có nhu cầu thuộc phạm vi hiện tại. Vòng lặp đồng bộ nằm trong Agent Windows.

## 3. Cấu trúc mã nguồn và dữ liệu

~~~text
ZaloCollector/
  README.md
  AGENTS.md
  VINAFOOD_ZALO_COLLECTOR_SPEC_V2_COLLECT_ONLY.md
  .gitignore
  .env.example
  docker-compose.yml
  docker-compose.prod.yml
  contracts/
    spool-v1.schema.json
    ingest-v1.schema.json
    heartbeat-v1.schema.json
    examples/
  collector_windows/
    pad/
      Zalo_Text_Collector_V1.robin.txt
      PAD_SETUP.md
      PAD_TEST.md
    javascript/
      probe.js
      group_search.js
      group_validate.js
      scan_messages.js
      history_scroll.js
      selectors.json
    agent/
      __init__.py
      __main__.py
      config.py
      spool.py
      normalizer.py
      identity.py
      database.py
      outbox.py
      uploader.py
      heartbeat.py
      cli.py
    config/
      collector.example.json
    setup.bat
    run_agent.bat
    stop_agent.bat
    requirements.txt
    tests/
  backend/
    app/
      main.py
      config.py
      auth.py
      api/
      schemas/
      repositories/
      services/
      indexes.py
      seed.py
    Dockerfile
    requirements.txt
    tests/
  frontend/
    src/
      pages/
      components/
      api/
    tests/
    package.json
    package-lock.json
    Dockerfile
  deployment/
    nginx.conf
    nginx.prod.conf
    backup.sh
    restore.md
  scripts/
    setup_local.ps1
    smoke_test.ps1
    seed_demo.py
  docs/
    ARCHITECTURE.md
    DECISIONS.md
    API.md
    DATABASE.md
    WINDOWS_SETUP.md
    UBUNTU_DEPLOY.md
    OPERATIONS.md
    TEST_REPORT.md
    ZALO_DOM.md
  tests/
    fixtures/
    integration/
  data/
    spool/
    archive/
    quarantine/
    exports/
    logs/
    collector.db
~~~

Cây trên là cấu trúc bàn giao khi triển khai, không phải xác nhận các file đã tồn tại. Có thể tổ chức lại package nếu giữ đủ chức năng và ghi rõ đường dẫn thực tế trong README.

Trước khi triển khai, kiểm tra git status, README, AGENTS.md và nội dung module hiện có. Không ghi đè hoặc xóa các thư mục khác, kể cả dữ liệu đang nằm trong audit hoặc raw. Tìm và đọc flow PAD cũ nếu tồn tại, chẳng hạn Zalo_PWS_PAD_Robin_Vinafood.txt hoặc Zalo_PWS_PAD_Robin_v1.txt, trước khi tái sử dụng.

Mọi đường dẫn được tính từ project root hoặc cấu hình, không phụ thuộc thư mục hiện hành của terminal. Không đưa secrets, SQLite thật, spool thật, browser profile, log có dữ liệu riêng tư hoặc hội thoại thật vào Git.

Phiên bản tài liệu là 2.0; các hợp đồng spool/ingest/heartbeat dùng schema_version bằng 1. Hai loại phiên bản có ý nghĩa khác nhau.

## 4. Căn cứ DOM Zalo và giới hạn truy cập

### 4.1. Các quan sát được ghi nhận trong đặc tả gốc

Các selector dưới đây xuất phát từ khảo sát của chủ dự án ngày 27/10/2026. Đây là căn cứ để kiểm thử, chưa phải xác nhận chúng hoạt động với Chrome/PAD hiện tại.

| Thành phần | Selector hoặc thuộc tính quan sát | Trạng thái |
|---|---|---|
| Khung tin | [data-component="message-content-view"] | Đã quan sát trong mẫu |
| Frame ID | id bắt đầu bằng message-frame_ | Có mẫu ổn định sau F5; phải kiểm tra thêm |
| Identity ứng viên | data-qid | Chưa xác minh toàn chuỗi qua reload và backfill |
| Người gửi | .message-sender-name-content .truncate | Có thể thiếu |
| Nội dung văn bản | [data-component="message-text-content"] | Đã đọc trong mẫu |
| Mention | a.mention-name | Phải giữ trong nội dung mới |
| Trích dẫn | .message-quote-fragment__container | Phải loại khỏi phần văn bản mới |
| Media | [data-component="photo"], .album, .file-message-v2 | Chỉ phục vụ cờ nhận biết, không tải file |
| Reaction | img.default-react-icon-thumb | Không coi là ảnh được gửi |
| Search nhóm | Chưa xác nhận | Phải khảo sát |
| Kết quả search nhóm | Chưa xác nhận | Phải khảo sát |
| Header hội thoại | Chưa xác nhận selector | Phải khảo sát |
| Vùng cuộn tin | Chưa xác nhận | Phải khảo sát |

probe.js chỉ khảo sát cấu trúc UI cần thiết: search, kết quả tìm nhóm, header, chat root, vùng cuộn và nguồn thời gian hiển thị. Không dump toàn bộ HTML, nội dung nhóm khác hoặc dữ liệu phiên đăng nhập.

docs/ZALO_DOM.md phải ghi selector chính/dự phòng, ngày thử, Chrome/PAD version, bằng chứng và test case. Tách rõ observed với verified on current PAD.

### 4.2. Giới hạn truy cập

Chỉ thao tác UI và DOM hiển thị bằng tài khoản, nhóm được cho phép. Không đọc cookie, token, localStorage/IndexedDB nội bộ, API/WebSocket không công khai hoặc dùng kỹ thuật vượt cơ chế đăng nhập.

Khi gặp QR, OTP, MFA, CAPTCHA hoặc hết phiên, dừng hoặc chờ người dùng đăng nhập hợp lệ. Không tự vượt qua các bước này. Không yêu cầu tắt bảo vệ trình duyệt.

Tên hiển thị giống nhau chưa đủ chứng minh đó là cùng một nhóm. Nếu có nhóm trùng tên hoặc UI không cho phép xác minh chắc chắn nhóm đích, dừng an toàn và yêu cầu xác minh cấu hình; không đọc tin chỉ vì header trùng tên.

## 5. PAD và JavaScript

### 5.1. Cấu hình dùng chung

PAD và Agent đọc cùng cấu hình local, hoặc biến PAD được sinh từ cấu hình đó bằng cơ chế có tài liệu. Không duy trì hai bộ ID/tên nhóm khác nhau.

| Biến | Mặc định kỹ thuật |
|---|---|
| RootFolder | D:\Work\Project\Vinafood\ZaloCollector |
| TargetGroupName | Nhóm kiểm soát issue PWS (Tạm thời) |
| TargetGroupId | pws_demo, ID nội bộ |
| CollectorId | vinafood-win-01 |
| ZaloUrl | https://chat.zalo.me |
| PollIntervalSeconds | 5 |
| HistoryTarget | 50 tin văn bản |
| HistoryMaxScrolls | 12 |
| HistoryWaitMs | 1500, chờ bằng PAD |
| GroupOpenTimeoutSeconds | 30 |
| GroupOpenMaxAttempts | 3 |
| MaxConsecutiveScanErrors | 3 |
| SpoolFolder | RootFolder\data\spool |
| StopFlag | RootFolder\data\stop.flag |

Dùng profile Chrome riêng cho collector nếu có thể, cùng Windows user với PAD. Chỉ attach khi xác định được đúng tab Zalo. Không lưu mật khẩu Zalo trong cấu hình hoặc action text.

### 5.2. Luồng PAD bắt buộc

1. Init: đọc và kiểm tra cấu hình, tạo thư mục idempotent, tạo run_id, kiểm tra stop flag và lấy lock ngăn hai flow chạy đồng thời. Lock phải có cách phát hiện và phục hồi sau crash.
2. AttachOrLaunchBrowser: attach tab Zalo phù hợp hoặc mở URL bằng profile được phép. Xác minh origin. Khi có nhiều tab mơ hồ hoặc chưa đăng nhập thì dừng/chờ với mã lỗi rõ.
3. OpenTargetGroup: tìm trong vùng search hội thoại, nhập đầy đủ tên nhóm, chờ kết quả và chọn đúng nhóm. So khớp Unicode NFC, trim và khoảng trắng; không fuzzy match, không lấy preview/body làm tên nhóm. Chỉ chọn khi có đúng một kết quả nhóm đã xác minh. Sau click, kiểm tra lại header và định danh UI bổ sung nếu có.
4. InitialBackfill: về cuối danh sách, đọc các batch DOM rồi cuộn lên có giới hạn. Hợp nhất các tin theo identity ứng viên qua nhiều batch vì DOM có thể bị virtualize. Chọn tối đa 50 tin văn bản gần nhất trong phạm vi xác định được. Ghi số lượng thực và lý do nếu thiếu; không tự tạo dữ liệu cho đủ. Sau đó trở lại cuối hội thoại.
5. ScanLoop: mỗi chu kỳ xác minh lại nhóm rồi quét chồng lấn các tin đang hiển thị. Không chỉ đọc tin cuối và không phụ thuộc badge chưa đọc. Sau reconnect hoặc có dấu hiệu khoảng trống, cố gắng quét bù có giới hạn tới checkpoint; nếu không chạm được thì ghi POSSIBLE_GAP.
6. WriteSpool: ghi UTF-8 vào file scan_<run_id>_<sequence>.tmp, đóng file rồi rename trong cùng filesystem sang .json. Không append vào file JSON chung. Ghi lỗi rõ nếu không lưu được; không đánh dấu đã lưu khi ghi chưa thành công.
7. HealthAndStop: ghi heartbeat local mỗi chu kỳ kể cả không có tin mới, kiểm tra stop flag, cleanup lock khi dừng. Khi lỗi selector liên tiếp hoặc không xác minh được nhóm/login, dừng an toàn. Không đóng Chrome của người dùng.

Xác minh nhóm trước và sau mỗi extraction; nếu nhóm đã thay đổi thì hủy snapshot nội dung đó. Khi người dùng chuyển sang nhóm khác, không đọc nội dung nhóm khác; thử mở lại nhóm đích có giới hạn hoặc dừng.

Với backfill, phải giữ được các batch quan sát qua nhiều lần cuộn trước khi chọn tập kết quả cuối. Nếu không xác định được thứ tự đủ tin cậy, ghi hạn chế thay vì khẳng định đã lấy chính xác 50 tin mới nhất.

### 5.3. Quy tắc lấy nội dung

- Chỉ đọc trong chat root đã xác minh, không đọc sidebar, pinned preview, quote preview, ô soạn tin hoặc modal.
- Bỏ frame lồng nhau bị đếm trùng; lấy text node thuộc đúng frame.
- Giữ tiếng Việt, mention, emoji, dấu câu và xuống dòng. Không lấy innerHTML làm văn bản.
- Loại nội dung quote khỏi nội dung mới; không biến reaction/media thành tin văn bản.
- Sender thiếu thì để null và sender_source bằng unknown. Không lấy tên người gửi của tin trước hoặc tên trong mention để gán.
- Giữ nguyên full frame_id, kể cả hậu tố. Giữ raw qid ở dữ liệu gốc cục bộ; Agent băm trước khi gửi server.
- Timestamp ứng viên lấy theo regex ^message-frame_(\d{13})(?:_|$) rồi kiểm tra hợp lệ. Không đồng nhất giờ này với thời gian gửi đã xác minh.
- Nếu UI chỉ có giờ mà thiếu ngày, không tự gán ngày hiện tại. display_time có thể lưu riêng dưới dạng text.
- group_name trong snapshot phải lấy từ header thật; không chỉ sao chép tên cấu hình rồi đặt group_verified bằng true.
- Nếu không có tin text thì trả snapshot hợp lệ với messages rỗng. Phân biệt EMPTY_OK với lỗi selector.
- Nếu thiếu identity hoặc có identity mâu thuẫn thì giữ dữ liệu gốc để kiểm tra kỹ thuật; không tự bỏ tin hoặc dùng nội dung làm identity chính.

Mỗi script chạy qua function ExecuteScript và trả JSON bằng JSON.stringify. Script không gọi backend, không đọc file local, không có busy loop; chờ UI do PAD điều phối. Chỉ script mở nhóm/cuộn được thao tác UI theo mục đích đã nêu.

### 5.4. Bàn giao flow PAD

Cung cấp action text/Robin trong Zalo_Text_Collector_V1.robin.txt, JS source riêng và hướng dẫn dựng flow bằng UI trong PAD_SETUP.md.

Phải kiểm tra phiên bản PAD cài thực tế hoặc flow mẫu copy/export từ máy trước khi khẳng định action text có thể paste/import. Kiểm tra tên action, tham số, dấu %, quote, newline, Unicode và đường dẫn Windows.

Nếu thiếu môi trường PAD, bàn giao candidate Robin có ghi UNVERIFIED_ON_PAD và chỉ dẫn lắp từng action bằng UI. Không gọi pseudocode là Robin đã chạy được.

Hướng dẫn phải nêu input/output variable, retry, điều kiện dừng và cách capture UI element nếu action cần repository element. Kiểm thử từ trang Welcome hoặc nhóm khác; mở nhóm đích thủ công chỉ được dùng để debug riêng extractor.

## 6. Hợp đồng dữ liệu

Tất cả nội dung dùng UTF-8. Ưu tiên không BOM; Agent chấp nhận BOM do PAD tạo. Thời gian API dùng ISO 8601 UTC có Z; Mongo dùng BSON UTC date; Dashboard hiển thị giờ Việt Nam theo Asia/Ho_Chi_Minh.

Shared JSON schemas là nguồn thống nhất cho JavaScript, Python, FastAPI và TypeScript. Ví dụ dưới đây hoàn toàn giả lập.

### 6.1. PAD gửi snapshot cho Agent

~~~json
{
  "schema_version": 1,
  "collector_id": "vinafood-win-01",
  "run_id": "synthetic-run-001",
  "sequence": 1,
  "group_id": "pws_demo",
  "group_name": "Nhóm kiểm soát issue PWS (Tạm thời)",
  "group_verified": true,
  "scan_mode": "poll",
  "collected_at": "2026-11-26T08:30:00Z",
  "messages": [
    {
      "frame_id": "message-frame_1795681800000",
      "qid": "SYNTHETIC_QID_001",
      "sender_name": "Thành viên A",
      "sender_source": "displayed",
      "timestamp_ms": 1795681800000,
      "timestamp_source": "frame_id_candidate",
      "display_time": null,
      "content_raw": "Nội dung tin nhắn thử nghiệm.\nDòng thứ hai.",
      "has_quote": false,
      "has_media": false
    }
  ],
  "diagnostics": {
    "frame_count": 1,
    "text_count": 1,
    "skipped_non_text": 0,
    "possible_gap": false
  }
}
~~~

scan_mode nhận initial_backfill, poll hoặc catchup. sender_source nhận displayed, verified_inferred hoặc unknown; chỉ dùng verified_inferred khi có bằng chứng DOM đã kiểm chứng. timestamp_source nhận frame_id_candidate, ui_verified hoặc unknown.

sender_name, display_time, timestamp_ms và các cờ có thể null khi chưa xác định được. Snapshot có group_verified bằng false hoặc sai allowlist không được ingest nội dung. Tin không có identity được lưu trong quarantine, không gửi như tin hợp lệ.

### 6.2. Identity và chống trùng

event_id là UUID tạo một lần khi ghi SQLite, giữ nguyên qua mọi lần gửi lại.

group_id là mã nội bộ bất biến. Tên nhóm có thể thay đổi và không được dùng làm khóa chống trùng.

Ưu tiên qid_hash là SHA-256 của raw qid sau khi đã kiểm tra tính ổn định và tính phân biệt của qid trên môi trường thật. frame_id đầy đủ là alias ứng viên thứ hai; chỉ dùng làm fallback khi có kiểm chứng phù hợp. Nếu chưa có môi trường thật, kiểm thử bằng fixture và giữ nguyên trạng thái chưa xác minh cho các giả định DOM.

SQLite giữ mapping alias theo group_id. Hai tin cùng nội dung nhưng identity khác phải được giữ thành hai tin.

Các trường hợp phải giữ raw và ghi lỗi kỹ thuật:

| Trường hợp | Cách xử lý |
|---|---|
| Một alias đã trỏ tới hai event khác nhau | IDENTITY_CONFLICT, không tự merge |
| Cùng frame nhưng qid mâu thuẫn | IDENTITY_CONFLICT |
| Cùng identity nhưng nội dung thay đổi | Giữ bản gốc, ghi CONTENT_CHANGED |
| Thiếu cả qid và frame | MISSING_IDENTITY, đưa quarantine |
| Cùng run_id/sequence nhưng hash file khác | SPOOL_CONFLICT, không coi là replay hợp lệ |

Nếu một bản quan sát sau bổ sung sender hoặc alias, chỉ cập nhật khi có nguồn và không mâu thuẫn; phải có audit. Demo có thể giữ bản đầu và ghi rõ metadata bổ sung chưa được đồng bộ. Không tự sửa nội dung gốc.

identity_quality dùng candidate_qid, candidate_frame hoặc ambiguous. Đây là chất lượng identity kỹ thuật, không phải nhãn phân loại nội dung. Tin ambiguous không tự gửi như bản đã xác minh.

### 6.3. Agent gửi batch lên server

POST /api/v1/collector/messages/batch  
Authorization: Bearer <collector_token>

~~~json
{
  "schema_version": 1,
  "collector_id": "vinafood-win-01",
  "batch_id": "2cfb6287-e03f-4d12-a40e-34928a606e23",
  "messages": [
    {
      "event_id": "e92735e3-d74b-4206-a3da-4b2c543a31b6",
      "group_id": "pws_demo",
      "group_name": "Nhóm kiểm soát issue PWS (Tạm thời)",
      "message_type": "text",
      "frame_id": "message-frame_1795681800000",
      "qid_hash": null,
      "identity_quality": "candidate_frame",
      "sender_name": "Thành viên A",
      "sender_source": "displayed",
      "sent_at_candidate": "2026-11-26T08:30:00Z",
      "timestamp_source": "frame_id_candidate",
      "display_time": null,
      "collected_at": "2026-11-26T08:30:00Z",
      "content_raw": "Nội dung tin nhắn thử nghiệm.\nDòng thứ hai.",
      "content_normalized": "Nội dung tin nhắn thử nghiệm.\nDòng thứ hai.",
      "has_quote": false,
      "has_media": false
    }
  ]
}
~~~

Các giới hạn kỹ thuật ban đầu:

- Tối đa 100 tin và 2 MiB mỗi request; Agent chia batch theo cả số lượng và số byte.
- content_raw không rỗng sau trim, tối đa 32.768 ký tự. Tin vượt giới hạn giữ nguyên trong quarantine, không cắt âm thầm.
- qid_hash null hoặc chuỗi 64 hex. frame_id null hoặc chuỗi hợp lệ; tin được chấp nhận phải có ít nhất một identity ứng viên.
- content_normalized dùng Unicode NFC và chuẩn hóa newline/khoảng trắng có kiểm soát. Backend tự chuẩn hóa lại để tìm kiếm; content_raw không bị thay thế.
- Thời gian gửi ứng viên có thể null hoặc cũ do backfill. Không drop chỉ vì khác xa thời gian thu.
- Envelope sai version hoặc sai cấu trúc thì từ chối cả request. Khi envelope hợp lệ, validate từng item để hỗ trợ phản hồi một phần; không để một item sai làm mất ACK của các item khác.

### 6.4. Phản hồi và ACK

~~~json
{
  "schema_version": 1,
  "batch_id": "2cfb6287-e03f-4d12-a40e-34928a606e23",
  "results": [
    {
      "item_index": 0,
      "event_id": "e92735e3-d74b-4206-a3da-4b2c543a31b6",
      "status": "accepted",
      "server_message_id": "synthetic-server-id",
      "error_code": null,
      "retryable": false
    }
  ]
}
~~~

item_index là vị trí từ 0 trong request. event_id phản hồi là event_id của item được gửi; có thể null với item không có UUID hợp lệ. Agent chỉ ACK accepted/duplicate khi batch, vị trí và event_id khớp đúng tin đang gửi, kèm server_message_id hợp lệ.

| status | Ý nghĩa |
|---|---|
| accepted | Đã lưu MongoDB và nhận xác nhận ghi |
| duplicate | Đã có cùng identity, nội dung phù hợp; trả ID bản đã lưu |
| rejected | Lỗi không thể tự gửi lại thành công; giữ raw, đưa dead-letter/quarantine |
| retry | Lỗi tạm thời; giữ outbox để gửi lại |

Không báo duplicate chỉ vì trùng một trường bất kỳ. Phải kiểm tra group, event_id/alias và nội dung; cùng event_id nhưng payload mâu thuẫn cũng phải bị từ chối với mã lỗi rõ.

Response thiếu item, sai cấu trúc hoặc timeout thì chỉ retry các item chưa được xác nhận. Không ACK cả batch chỉ vì nhận HTTP 200.

HTTP 401/403: tạm dừng gửi, cảnh báo quyền/token; giữ outbox. HTTP 413: chia batch; một item vẫn quá lớn thì giữ raw và chuyển lỗi kỹ thuật. HTTP 429: tôn trọng Retry-After. Network/5xx: backoff có jitter. HTTP 400/422: phân biệt envelope sai với lỗi item, giữ nguyên dữ liệu và ghi reason.

## 7. Python Agent Windows

### 7.1. Chức năng

Agent chạy độc lập với PAD. PAD tiếp tục xuất file khi mạng/API lỗi nếu ổ đĩa còn đủ để ghi; Agent tiếp tục xử lý dữ liệu đã lưu khi PAD dừng.

Agent quét spool mỗi 1–2 giây, chỉ đọc .json hoàn chỉnh. Bỏ qua .tmp; validate, xác minh allowlist, chuẩn hóa, chống trùng và ghi SQLite theo transaction. Chỉ archive sau commit. Nếu crash sau commit trước archive, replay không tạo event mới.

File JSON lỗi chuyển quarantine kèm reason. Với file có cả tin hợp lệ và không hợp lệ, ghi rõ từng item đã xử lý và từng item bị giữ để kiểm tra, không âm thầm bỏ phần lỗi. Retry khi file bị khóa trên Windows.

### 7.2. SQLite tối thiểu

| Bảng | Mục đích |
|---|---|
| messages | event_id, group_id, identity, payload gốc gửi server, timestamps |
| message_aliases | group_id, identity_kind, identity_value, event_id; unique theo group và alias |
| outbox | Trạng thái gửi, attempts, next_retry_at, lease_until, server_message_id, lỗi và ACK |
| spool_files | run_id, sequence, collector_id, file hash, trạng thái và số lượng xử lý |
| collector_state | Checkpoint nhóm, last scan, last sequence, possible_gap |
| diagnostic_items | Lỗi identity/dữ liệu, raw_ref, reason và trạng thái xử lý kỹ thuật |
| schema_migrations | Phiên bản schema và thời điểm áp dụng |

Bật foreign keys, WAL, busy_timeout và synchronous phù hợp durability; mặc định đề xuất FULL. SQLite ở ổ NTFS local, không đặt trên network share. Chỉ một Agent writer hoặc có cơ chế locking rõ ràng.

Checkpoint chỉ tiến sau khi dữ liệu tương ứng đã được ghi bền vững hoặc đã được giữ để kiểm tra. Không cập nhật chỉ vì vừa nhìn thấy tin trên DOM.

### 7.3. Trạng thái đồng bộ

~~~text
PENDING -> SENDING -> ACKED
             |
             +-> RETRY -> SENDING
             |
             +-> DEAD_LETTER
~~~

SENDING có lease; sau restart, lease hết hạn được đưa về retry. Auth error tạm dừng upload, không tự biến toàn bộ outbox thành dead-letter.

Backoff mặc định từ 2 giây tới tối đa 5 phút, có jitter. Không retry dồn dập khi lỗi kéo dài. Cho phép thử lại dead-letter bằng CLI sau khi sửa nguyên nhân.

ACKED nghĩa là đã được server xác nhận; không có nghĩa đã phân loại. Không có processing.status, category hoặc classification trong message server.

### 7.4. CLI và cấu hình

Cung cấp python -m agent với các lệnh init, run, ingest-once, sync-once, status, export --format jsonl, retry-dead-letter --id và doctor. Có --dry-run phục vụ fixture; mô tả rõ lệnh nào có thể ghi dữ liệu/gọi mạng.

setup.bat tạo venv, cài dependencies được khóa phiên bản, tạo thư mục và config nếu chưa có. Không overwrite config/secrets. run_agent.bat khởi động Agent; stop_agent.bat dừng an toàn Agent bằng cơ chế riêng với stop flag PAD.

~~~json
{
  "schema_version": 1,
  "collector_id": "vinafood-win-01",
  "group_id": "pws_demo",
  "group_name": "Nhóm kiểm soát issue PWS (Tạm thời)",
  "root_dir": "D:\\Work\\Project\\Vinafood\\ZaloCollector",
  "zalo_url": "https://chat.zalo.me",
  "poll_seconds": 5,
  "history_target": 50,
  "history_max_scrolls": 12,
  "api_base_url": "http://127.0.0.1:8080",
  "collector_token_env": "VINAFOOD_COLLECTOR_TOKEN",
  "batch_size": 50,
  "request_timeout_seconds": 15,
  "heartbeat_seconds": 15,
  "local_acked_retention_days": 30
}
~~~

doctor kiểm tra Python, config, quyền ghi, SQLite, backend health và heartbeat PAD; không in secret hoặc nội dung hội thoại.

## 8. Backend và MongoDB

### 8.1. Lưu tin

API xác thực collector và group trước khi ghi. Bản ghi xuất hiện trên Dashboard sau khi MongoDB lưu thành công và Dashboard tải lại dữ liệu. Không có worker, hàng đợi xử lý server hoặc bước chờ AI.

Với MongoDB standalone phục vụ demo, dùng write concern có journaling, chẳng hạn w:1 và j:true nếu cấu hình hỗ trợ. Readiness phải phát hiện cấu hình không đáp ứng yêu cầu ghi. Khi chuyển production, ghi rõ lựa chọn write concern/topology và giới hạn tương ứng.

### 8.2. Collections và index

| Collection | Mục đích |
|---|---|
| messages | Văn bản gốc, metadata nguồn, identity, thời điểm nhận |
| groups | group_id, display_name, enabled và phiên bản mapping |
| collectors | collector_id, token hash, enabled, allowed_group_ids và heartbeat |
| admin_users | Một Admin, password hash |
| sessions | Session token hash, expiry, revoked_at |
| audit_logs | Đăng nhập và các thao tác quản trị/xuất dữ liệu cần ghi nhận |
| system_events | Lỗi kỹ thuật, gap, trạng thái collector; không chứa full text |

messages có unique event_id và partial unique compound index cho group_id + qid_hash, group_id + frame_id khi giá trị là string hợp lệ. Kiểm tra alias conflict trước khi xác nhận duplicate.

Index tìm kiếm/lọc tối thiểu: group_id + received_at + _id, group_id + sent_at_candidate + _id và các index bổ sung theo truy vấn thực tế. sessions có TTL index trên expiry.

Tạo index idempotent. Nếu dữ liệu conflict, fail readiness và hướng dẫn migration; không drop dữ liệu hoặc bỏ unique index để che lỗi.

### 8.3. Document tin nhắn

~~~json
{
  "event_id": "e92735e3-d74b-4206-a3da-4b2c543a31b6",
  "collector_id": "vinafood-win-01",
  "group_id": "pws_demo",
  "group_name": "Nhóm kiểm soát issue PWS (Tạm thời)",
  "message_type": "text",
  "frame_id": "message-frame_1795681800000",
  "qid_hash": null,
  "identity_quality": "candidate_frame",
  "sender_name": "Thành viên A",
  "sender_source": "displayed",
  "sent_at_candidate": "2026-11-26T08:30:00Z",
  "timestamp_source": "frame_id_candidate",
  "display_time": null,
  "collected_at": "2026-11-26T08:30:00Z",
  "received_at": "2026-11-26T08:30:02Z",
  "content_raw": "Nội dung tin nhắn thử nghiệm.\nDòng thứ hai.",
  "content_normalized": "Nội dung tin nhắn thử nghiệm.\nDòng thứ hai.",
  "has_quote": false,
  "has_media": false,
  "created_at": "2026-11-26T08:30:02Z",
  "updated_at": "2026-11-26T08:30:02Z"
}
~~~

Trong database, các trường thời gian được lưu BSON date; ví dụ JSON thể hiện dạng API trả ra. received_at do server tạo. API serialize _id thành id string và không lộ dữ liệu xác thực.

Raw content bất biến trong V1. Không cung cấp chức năng sửa nội dung tin Zalo trên Dashboard. Xóa dữ liệu thuộc quy trình quản trị có phạm vi, xác nhận và audit; không tự chạy trong demo.

### 8.4. Endpoint

Prefix /api/v1, trừ health.

| Method và path | Chức năng và quyền |
|---|---|
| GET /health/live | Liveness tối thiểu |
| GET /health/ready | MongoDB và điều kiện nhận ghi |
| POST /collector/messages/batch | Collector token; lưu tin theo từng item |
| POST /collector/heartbeat | Collector token; cập nhật trạng thái |
| POST /auth/login | Admin login, rate limit |
| POST /auth/logout | Thu hồi session |
| GET /auth/me | Thông tin session Admin |
| POST /auth/change-password | Đổi mật khẩu, thu hồi session khác |
| GET /messages | Admin; tìm kiếm, lọc, sort và phân trang |
| GET /messages/export | Admin; export JSONL theo bộ lọc, có giới hạn/stream và audit |
| GET /messages/{id} | Admin; xem raw và metadata |
| GET /statistics/overview | Admin; số lượng tin theo bộ lọc |
| GET /statistics/timeline | Admin; số lượng theo thời gian |
| GET /groups | Admin; danh sách nhóm được cấu hình |
| PATCH /groups/{id} | Admin; tên mapping, enable/disable |
| GET /collectors | Admin; trạng thái Agent/PAD, outbox, lỗi |
| POST /collectors/{id}/rotate-token | Admin; hoặc CLI thay thế có hướng dẫn |
| GET /system/events | Admin; lỗi và sự kiện kỹ thuật |
| GET /audit-logs | Admin; lịch sử quản trị |

Định tuyến /messages/export trước route động /messages/{id}. Không có endpoint categories, rules, classification hoặc reprocess nội dung.

API lỗi thống nhất:

~~~json
{
  "error": {
    "code": "GROUP_NOT_ALLOWED",
    "message": "Nhóm không nằm trong phạm vi được phép.",
    "request_id": "synthetic-request-id"
  }
}
~~~

Có thể giữ FastAPI 422 chuẩn nếu tài liệu và frontend thống nhất. docs/API.md và OpenAPI phải mô tả đúng contract đã triển khai.

### 8.5. Tìm kiếm và thống kê

Bộ lọc: q, group_id, collector_id, sender, date_from, date_to, time_field, page, page_size, sort. page_size tối đa 100. sort dùng allowlist và _id làm tie-break ổn định.

time_field mặc định received_at. Có thể chọn collected_at hoặc sent_at_candidate; phải ghi rõ thời gian gửi là ứng viên và số tin thiếu thời gian. Date range dùng [from,to) UTC sau khi Dashboard chuyển giờ Việt Nam.

Tìm kiếm V1 là chuỗi literal có giới hạn độ dài, escape trước khi tạo truy vấn, có timeout và bộ lọc phù hợp. Hỗ trợ tiếng Việt có dấu; không mặc định cam kết tìm không dấu hoặc tìm theo nghĩa. Không nhận regex/Mongo operator tùy ý từ client.

Thống kê chỉ gồm số lượng tin đã lưu và tình trạng thu thập/đồng bộ. Không có biểu đồ nhóm nhãn, loại lỗi hoặc kết quả phân loại. Tổng phải khớp dữ liệu cùng bộ lọc; không dùng số giả.

## 9. Giám sát thu thập và đồng bộ

### 9.1. Heartbeat

PAD ghi heartbeat local theo cơ chế atomic tại data/collector_health.json. Agent đọc file này và gửi heartbeat server mỗi 15 giây mặc định.

Body gồm schema_version, collector_id, agent_version, agent_state, pad_state, group_id, group_verified, last_scan_at, last_ingest_at, outbox_pending, outbox_dead_letter, diagnostic_count, possible_gap, last_error_code và sent_at. Các trường chưa có giá trị để null theo schema.

Server tạo last_heartbeat_at bằng giờ server. Không lấy sent_at của client làm bằng chứng duy nhất cho trạng thái online. Việc Agent gửi được heartbeat không có nghĩa PAD đang thu được tin.

### 9.2. Trạng thái hiển thị

| Trạng thái | Điều kiện mặc định |
|---|---|
| Hoạt động bình thường | Heartbeat không quá 45 giây, PAD đang quét, nhóm đúng, last_scan không quá 30 giây và không có lỗi chặn |
| Suy giảm hoặc cần xử lý | Agent còn heartbeat nhưng PAD dừng/lỗi, nhóm chưa xác minh, đăng nhập hết hạn hoặc có lỗi chặn |
| Mất tín hiệu tạm thời | Heartbeat quá 45 đến 90 giây |
| Ngoại tuyến | Heartbeat quá 90 giây hoặc chưa từng nhận; phân biệt rõ hai trường hợp |

Các ngưỡng cấu hình được. Nếu last_scan báo thời gian bất thường hoặc không hợp lệ, không coi là khỏe. Dashboard hiển thị thời điểm cụ thể của heartbeat, last scan và lần đồng bộ thành công.

Mã lỗi tối thiểu: LOGIN_REQUIRED, GROUP_NOT_FOUND, GROUP_AMBIGUOUS, GROUP_UNVERIFIED, DOM_CHANGED, POSSIBLE_GAP, DISK_FULL, API_UNAUTHORIZED, NETWORK_ERROR, IDENTITY_CONFLICT, CONTENT_CHANGED và MISSING_IDENTITY.

Sự kiện kỹ thuật có thể được chuyển qua heartbeat theo danh sách giới hạn, có event ID và chống ghi trùng, hoặc cơ chế có tài liệu tương đương. Không gửi full text/raw qid trong heartbeat hoặc log. Nội dung cần kiểm tra vẫn được giữ trong dữ liệu gốc cục bộ.

## 10. Web Dashboard

Giao diện tiếng Việt, ưu tiên desktop, dùng Ant Design. Có loading, empty, error, retry và thông báo session hết hạn. Tất cả API calls cùng origin qua /api/v1.

| Trang | Chức năng |
|---|---|
| Đăng nhập | Admin login/logout và đổi mật khẩu |
| Tổng quan | Tổng tin, tin nhận hôm nay, biểu đồ số tin theo thời gian, số tin chờ đồng bộ theo heartbeat, trạng thái collector |
| Danh sách tin nhắn | Người gửi, tên nhóm, thời gian, text preview; tìm kiếm, lọc, sort và phân trang server-side |
| Chi tiết tin nhắn | Văn bản gốc xuống dòng đúng; thời gian gửi ứng viên/thu thập/server nhận; source, identity quality, cờ quote/media |
| Nhóm theo dõi | Hiển thị PWS, tên mapping, bật/tắt nhận dữ liệu và ghi chú đồng bộ local config |
| Giám sát Collector | Phân biệt Agent/PAD, last scan, outbox, dead-letter, lỗi và cảnh báo gap |
| Nhật ký và Audit | Lọc sự kiện kỹ thuật, export và các thay đổi quản trị |

Không có cột nhãn, màn hình phân loại, cấu hình AI hoặc nút xử lý lại nội dung.

Các yêu cầu hiển thị:

- Khi server có bản ghi mới, Dashboard đang mở tự cập nhật trong chu kỳ poll 5–15 giây. Tổng độ trễ còn gồm thời gian Zalo đưa tin vào DOM, scan, upload và mạng.
- “Hôm nay” tính theo received_at và ngày Việt Nam mặc định. Khi đổi trường thời gian, tiêu đề và số liệu phải phản ánh lựa chọn đó.
- Số tin chờ đồng bộ do Agent báo là số tại thời điểm heartbeat gần nhất; không giả vờ là phép đo trực tiếp thời gian thực.
- Trường sender thiếu hiển thị “Không có thông tin”; không tự gán từ tin trước.
- Không render HTML từ tin nhắn, không dùng dangerouslySetInnerHTML. Không lưu nội dung tin trong localStorage hoặc analytics bên thứ ba.
- Export JSONL sử dụng cùng bộ lọc với danh sách, có auth, giới hạn dung lượng/số lượng và audit.
- Dữ liệu seed giả lập phải được đánh dấu rõ, có cách xóa riêng dữ liệu seed. Không dùng dữ liệu giả làm số liệu vận hành thật.

Bật/tắt nhận trên server không tự điều khiển PAD. Nếu server tắt nhóm, Agent phải giữ dữ liệu chờ và hiển thị lỗi quyền/phạm vi phù hợp; việc dừng thu tại Windows do người vận hành hoặc cấu hình local thực hiện. V1 không tự tải cấu hình nhóm mới từ server.

## 11. Bảo mật và lưu trữ

### 11.1. Xác thực và quyền

- Một Admin bootstrap từ ENV/CLI, password hash bằng Argon2id hoặc tương đương; không có mật khẩu cố định trong source.
- Session token ngẫu nhiên, DB chỉ lưu hash, cookie HttpOnly, SameSite phù hợp và Secure khi HTTPS. TTL mặc định 8 giờ.
- Kiểm tra CSRF/Origin cho thao tác đổi trạng thái bằng cookie; login rate limit, logout/revoke session và đổi mật khẩu.
- Collector token riêng, entropy cao, hash server-side; chỉ có quyền ingest/heartbeat cho collector_id và allowed_group_ids.
- Token bị disable/rotate phải hết hiệu lực. Không dùng token Admin cho Agent hoặc đưa token Collector vào browser bundle.
- MongoDB không publish ra Internet; production dùng HTTPS và giới hạn cổng theo cấu hình.
- Validate input, giới hạn request, escape search và output. Không thực thi lệnh, code hoặc URL lấy từ nội dung tin.

Không có dữ liệu được gửi sang nhà cung cấp AI trong phiên bản này. Việc đồng bộ từ Windows lên backend vẫn phải giới hạn đúng server và phạm vi được tổ chức cho phép.

### 11.2. Secrets và log

Token Collector lưu ENV, Windows credential store hoặc file được ACL phù hợp. Không đưa vào PAD action text, Git hoặc URL. Không yêu cầu gửi mật khẩu/token qua chat.

Log mặc định chỉ ghi metadata và correlation ID; không ghi Authorization, cookie, full text, raw qid hoặc password. Bảo vệ ổ local và backup theo hạ tầng của tổ chức.

### 11.3. Retention và backup

Mặc định local giữ dữ liệu đã ACK 30 ngày. Cleanup chỉ được xóa phần có bằng chứng đã ACK và đã qua thời gian giữ. File archive chứa cả tin ACK và dữ liệu chưa giải quyết thì không được xóa cả file.

Không tự xóa pending, dead-letter, quarantine hoặc lỗi identity theo lịch 30 ngày. Khi ổ gần đầy, cảnh báo; khi không thể ghi, dừng thu an toàn thay vì giả vờ lưu thành công.

Server không tự xóa tin trong demo. Trước vận hành chính thức, xác định chính sách giữ/xóa và phạm vi backup. Cung cấp quy trình xóa có xác nhận và audit; không xây nút xóa tùy tiện.

Backup Mongo bằng công cụ phù hợp, bảo vệ file backup và test restore vào database riêng. SQLite backup bằng API backup hoặc cơ chế snapshot nhất quán, không chỉ copy file .db đang WAL. Ghi kết quả kiểm tra counts, index và mẫu dữ liệu sau restore.

## 12. Docker Compose và cấu hình môi trường

### 12.1. Dịch vụ

| Service | Chức năng |
|---|---|
| mongo | MongoDB có auth, named volume, healthcheck và user ứng dụng đủ quyền cần thiết |
| api | FastAPI, startup retry, readiness/liveness và restart policy |
| web | Build React rồi serve bằng Nginx, proxy /api và health về API |

Có thể tách frontend/nginx thành hai service nếu cần, nhưng không thêm chức năng ngoài phạm vi. Không có redis hoặc worker.

Demo chỉ publish 127.0.0.1:8080:80. Ubuntu production dùng overlay, HTTPS và cấu hình Nginx phù hợp. Mongo/API ở mạng nội bộ, named volumes, log rotation và restart unless-stopped.

Dependencies và image phải khóa phiên bản thực tế đã kiểm thử; không dùng latest cho production. Không khẳng định phiên bản nào đã chạy nếu chưa có bằng chứng test.

### 12.2. ENV mẫu

~~~dotenv
APP_ENV=development
APP_TIMEZONE=Asia/Ho_Chi_Minh
APP_BASE_URL=http://127.0.0.1:8080
MONGO_ROOT_USERNAME=replace_with_local_root_username
MONGO_ROOT_PASSWORD=replace_with_random_secret
MONGO_APP_USERNAME=vinafood_app
MONGO_APP_PASSWORD=replace_with_random_secret
MONGO_DB=vinafood_zalo
MONGO_URI=replace_with_authenticated_uri_using_service_host_mongo
ADMIN_USERNAME=admin
ADMIN_BOOTSTRAP_PASSWORD=replace_with_strong_password
COLLECTOR_ID=vinafood-win-01
VINAFOOD_COLLECTOR_TOKEN=replace_with_random_secret
SESSION_COOKIE_SECURE=false
SESSION_TTL_HOURS=8
~~~

Các giá trị trên là placeholders, không phải credentials có thể dùng nguyên để chạy. Setup tạo secrets an toàn hoặc hướng dẫn nhập qua môi trường local, không in ra log chia sẻ.

Compose phải khởi tạo Mongo application user/URI thật, encode password an toàn và không dùng root credential cho ứng dụng. Seed Admin/Collector idempotent; restart không reset password/token. Production từ chối insecure defaults.

Không cần OPENAI_API_KEY, OPENAI_MODEL, AI_ENABLED hoặc REDIS_URL.

## 13. Chạy demo Windows và chuyển Ubuntu

### 13.1. Demo Windows

1. Kiểm tra repo, quyền ghi, Python 3.12, Docker Desktop Linux containers, Compose, Chrome, PAD và extension/WebDriver. Không tự cài thay đổi hệ thống lớn ngoài phạm vi được phép.
2. Tạo cấu hình local và secrets, chạy docker compose config ở chế độ không làm lộ secrets, rồi docker compose up -d --build.
3. Tạo index/seed idempotent. Kiểm tra health và Admin login tại http://127.0.0.1:8080.
4. Chạy setup.bat cho Agent, cấu hình token đúng, chạy doctor và khởi động Agent.
5. Cho fixture giả lập đi qua spool -> SQLite -> API -> MongoDB -> Dashboard. Đối chiếu cùng event_id và nội dung.
6. Kiểm tra flow PAD đúng phiên bản. Từ Welcome hoặc nhóm khác, bấm Run để flow tự mở PWS, đọc lịch sử và tiếp tục thu tin mới.
7. Kiểm tra mất mạng, khởi động lại, chuyển nhóm, F5, logout và chống trùng. Không tự gửi tin vào nhóm thật nếu chưa được yêu cầu.
8. Dừng PAD/Agent an toàn, lưu báo cáo và giữ nguyên dữ liệu chưa đồng bộ.

README phải có lệnh cụ thể, hướng dẫn từng bước cho người không chuyên và cách xử lý group opener thất bại.

### 13.2. Chuyển backend lên Ubuntu

Giữ collector ở Windows và giữ nguyên API contract. Chuẩn bị Docker Engine/Compose, host/domain, secrets, HTTPS, firewall và volume trước khi triển khai thật.

Nếu chuyển dữ liệu đang có, backup/restore bằng công cụ phù hợp và kiểm tra counts/index. Không copy volume trực tiếp giữa OS mà không có quy trình.

Đổi api_base_url của Agent sang HTTPS server được xác minh; giữ SQLite, pending và checkpoint. Không xóa outbox khi đổi URL. Test fixture giả lập trước khi đồng bộ dữ liệu thật.

Có backup và phương án quay lại phiên bản tương thích trước migration. Không tuyên bố đã deploy Ubuntu nếu chưa có host và quyền triển khai thực tế.

### 13.3. Vận hành lâu dài

Demo là attended: người dùng bấm Run và duy trì môi trường desktop/Zalo phù hợp. Backend có thể tiếp tục phục vụ dữ liệu đã lưu khi Collector offline.

Mục tiêu 24/7 cần kiểm tra riêng licensing/session của PAD, reboot, sleep/lock, RDP, Chrome crash, logout, mất mạng và thay đổi UI. Không coi Task Scheduler hoặc restart process là bằng chứng đủ cho unattended.

Cấu hình Agent tự khởi động lại phù hợp môi trường, giới hạn retry PAD, cảnh báo trạng thái và hướng dẫn đăng nhập lại. Không bypass đăng nhập.

## 14. Các bước triển khai khi được yêu cầu xây dựng

| Mốc | Công việc | Điều kiện hoàn tất |
|---|---|---|
| M0 | Kiểm tra repo/tool/PAD cũ; ghi quyết định; tạo contracts và fixture | Không đè dữ liệu có sẵn, contract nhất quán |
| M1 | Probe, tự mở nhóm, xác minh header, đọc text, backfill và flow PAD | Fixture pass; ghi rõ phần cần PAD thật |
| M2 | Agent, SQLite, spool, identity, outbox, heartbeat, CLI/bat | Replay/retry/restart không làm mất dữ liệu đã commit |
| M3 | API, Mongo, auth, batch ingest, heartbeat, nhóm và collector | Lưu bền vững, partial ACK, chống trùng và đúng scope |
| M4 | Dashboard, tìm kiếm, export, thống kê và giám sát | Build pass, chức năng dùng API thật |
| M5 | Docker Windows và synthetic E2E | Trace được tin từ spool tới Dashboard |
| M6 | Zalo/PAD E2E thật và các tình huống lỗi | Tự mở đúng PWS, thu tin mới, không thu nhóm khác |
| M7 | Tài liệu Ubuntu, backup/restore và vận hành | Có quy trình; deploy thật chỉ khi có môi trường và quyền |

Nếu thiếu PAD/Zalo thật, vẫn có thể triển khai phần độc lập bằng fixture khi chủ dự án yêu cầu bắt đầu. Gate PAD thật giữ trạng thái BLOCKED; không thay bằng kiểm thử mở nhóm thủ công.

Không triển khai thêm nhãn, AI, Rule Engine, worker hoặc Redis để “chuẩn bị sẵn”. Chỉ giữ hợp đồng message_type/version đủ rõ để mở rộng sau nếu có yêu cầu mới.

## 15. Tiêu chí nghiệm thu

Mỗi test phải ghi PASS, FAIL, BLOCKED hoặc NOT_RUN, kèm ngày, môi trường, phiên bản, lệnh/cách thử và bằng chứng. Có code chưa đủ để đánh dấu PASS.

| ID | Tình huống | Kết quả bắt buộc |
|---|---|---|
| PAD-01 | Paste/import flow vào PAD thực | Designer nhận actions; nếu chưa thử phải ghi chưa xác minh |
| PAD-02 | Chạy từ Zalo Welcome | Tự tìm, mở và xác minh đúng PWS trước khi đọc tin |
| PAD-03 | Chạy từ nhóm khác hoặc tên gần giống | Mở đúng hoặc dừng an toàn; không thu nhóm khác |
| PAD-04 | Không tìm thấy, trùng tên, logout | Mã lỗi rõ, không snapshot nội dung ngoài scope |
| PAD-05 | Text có mention, emoji, xuống dòng, quote | Giữ đúng text mới, không gộp quote/reaction |
| PAD-06 | Không có sender | Null, không gán nhầm |
| PAD-07 | Có 50 text đủ điều kiện trong lịch sử truy cập được | Backfill tối đa 50 gần nhất; thiếu phải có số thực và reason |
| PAD-08 | Có tin mới trong khi poll | Thu khi tin có trong DOM, có số đo độ trễ thực tế |
| PAD-09 | F5, chuyển nhóm, virtualized DOM | Xác minh lại nhóm, overlap/catchup và cảnh báo gap nếu có |
| PAD-10 | Tin chỉ ảnh/file/reaction | Bỏ qua bản ghi text rỗng, tăng skipped count |
| PAD-11 | Stop flag hoặc lỗi selector liên tiếp | Dừng sạch, Agent tiếp tục xử lý dữ liệu đã commit |
| ID-01 | Replay cùng snapshot 10 lần | Một event/outbox/server record cho cùng identity |
| ID-02 | Hai tin cùng nội dung, khác identity | Giữ hai bản ghi |
| ID-03 | Frame có suffix, timestamp giống nhau | Không merge chỉ theo timestamp |
| ID-04 | Alias conflict hoặc ID thiếu | Giữ raw, quarantine và cảnh báo |
| ID-05 | Cùng identity nhưng nội dung đổi | Giữ bản gốc, ghi CONTENT_CHANGED |
| AG-01 | File .tmp hoặc JSON hỏng | Bỏ qua tmp, giữ file lỗi, Agent không crash toàn bộ |
| AG-02 | Crash sau SQLite commit trước archive | Replay idempotent |
| AG-03 | Mất mạng 5 phút và restart | Pending tồn tại, gửi tiếp khi mạng trở lại |
| AG-04 | Server ghi xong nhưng mất ACK | Retry nhận duplicate, không thêm bản ghi |
| AG-05 | Batch mixed valid/invalid, ACK thiếu hoặc sai | Chỉ ACK đúng item được xác nhận |
| AG-06 | Token sai, 429 hoặc 413 | Pause/backoff/split phù hợp, không xóa outbox |
| AG-07 | Disk full, file lock | Lỗi rõ, không báo lưu thành công khi chưa commit |
| API-01 | Token và group đúng | Mongo ghi xong trước accepted, Dashboard đọc được |
| API-02 | Token sai hoặc group ngoài allowlist | Từ chối, không insert |
| API-03 | Retry đồng thời cùng identity/event | Unique/atomic write, một bản ghi |
| API-04 | Request vượt giới hạn hoặc sai schema | Từ chối có kiểm soát, không crash |
| API-05 | Một event_id bị dùng với nội dung khác | Conflict, không báo duplicate hợp lệ |
| UI-01 | Anonymous truy cập tin/API/export | Bị chặn; login/logout/đổi mật khẩu hoạt động |
| UI-02 | Search tiếng Việt, filter ngày và phân trang | Kết quả đúng, sort ổn định, UTC/VN nhất quán |
| UI-03 | Nội dung có HTML/script | Hiển thị text, không thực thi |
| UI-04 | Xem chi tiết và export | Đúng raw, newline, metadata và cùng bộ lọc |
| UI-05 | Thống kê | Counts khớp dữ liệu đã lưu và bộ lọc |
| UI-06 | Agent còn chạy nhưng PAD dừng/logout | Hiển thị suy giảm, không báo đang thu bình thường |
| UI-07 | Kiểm tra giao diện | Không có chức năng nhãn/phân loại/AI |
| SEC-01 | Kiểm tra source, log, bundle | Không chứa secrets hoặc hội thoại thật |
| SEC-02 | Kiểm tra network và token scope | Mongo không public, Collector không đọc dữ liệu Admin |
| E2E-01 | Fixture -> spool -> SQLite -> API -> Mongo -> Dashboard | Trace cùng event_id và đúng nội dung |
| E2E-02 | Tin PWS thật mới khi flow chạy | Dashboard hiện đúng text/metadata đọc được, không thu nhóm khác |
| E2E-03 | Demo 30 phút và restart | Không crash ngoài dự kiến, không duplicate mẫu, ghi gap/error |
| OPS-01 | Compose down không -v rồi up | Dữ liệu Mongo còn, Agent tiếp tục đồng bộ |
| OPS-02 | Backup và restore vào DB test | Counts/index/mẫu dữ liệu khớp |
| OPS-03 | Cấu hình Windows và Ubuntu | Có hướng dẫn đủ; triển khai thật chỉ ghi PASS khi đã thử |
| OPS-04 | Unattended, lock, RDP, reboot | Chỉ ghi PASS sau test thực tế với môi trường/license phù hợp |

Điều kiện đạt demo: PAD-02 và E2E-02 phải PASS trên Zalo/PAD thật; synthetic E2E, auth, lưu bền vững, chống trùng, retry, tìm kiếm và Dashboard cũng phải PASS. Không có điều kiện nghiệm thu AI hoặc độ đúng phân loại.

Ubuntu production và unattended là gate triển khai sau. Thiếu môi trường thì ghi rõ BLOCKED/NOT_RUN, không dùng fixture để thay cho bằng chứng thực tế.

## 16. Bàn giao

Khi hoàn tất triển khai, bàn giao mã nguồn, dependency lock files, contracts, config examples, Docker Compose, JS source, flow PAD, Python CLI/bat, Dashboard, tests và tài liệu vận hành.

README phải hướng dẫn thiết lập secrets an toàn, chạy Windows, URL Dashboard local, import/capture PAD, chạy từ Welcome, kiểm tra một tin từ nguồn đến Dashboard, dừng an toàn và xử lý lỗi phổ biến.

docs/TEST_REPORT.md ghi kết quả thật; docs/ZALO_DOM.md ghi tình trạng selector; docs/DECISIONS.md ghi các mặc định và thay đổi kỹ thuật. Không ghi đã chạy thành công khi chưa có bằng chứng.

Báo cáo bàn giao bằng tiếng Việt, nêu file quan trọng, lệnh khởi chạy, test results, hạn chế và việc cần thực hiện trên máy thật. Không in secrets và không đưa hội thoại thật vào báo cáo công khai.

### 16.1. Tài liệu tham khảo cho PAD

Các tài liệu dưới đây phục vụ kiểm tra cơ chế và yêu cầu môi trường theo phiên bản triển khai; không xác nhận các selector Zalo.

- Microsoft Learn, Browser automation actions: https://learn.microsoft.com/power-automate/desktop-flows/actions-reference/webautomation
- Microsoft Learn, Automate webpages: https://learn.microsoft.com/power-automate/desktop-flows/automation-web
- Microsoft Learn, Run unattended desktop flows: https://learn.microsoft.com/en-ie/power-automate/desktop-flows/run-unattended-desktop-flows

### 16.2. Lệnh triển khai để dùng khi chủ dự án yêu cầu bắt đầu

> Đọc toàn bộ đặc tả phiên bản 2.0 và kiểm tra repository tại D:\Work\Project\Vinafood. Xây dựng module ZaloCollector chỉ để thu thập tin nhắn văn bản từ nhóm PWS, lưu gốc ở Windows, chống trùng, đồng bộ FastAPI/MongoDB và xem, tìm kiếm, xuất dữ liệu, giám sát trên Dashboard. PAD bắt buộc tự tìm, mở và xác minh đúng nhóm. Không triển khai nhãn, danh mục nội dung, Rule Engine, phân loại, OpenAI, worker hoặc Redis. Giữ an toàn dữ liệu và secrets; không thu nhóm ngoài scope. Nếu chưa có môi trường PAD/Zalo thật, làm các phần độc lập bằng fixture, ghi rõ gate còn bị chặn và không tuyên bố nghiệm thu thật. Thực hiện các kiểm thử phù hợp, ghi bằng chứng và bàn giao theo tài liệu này.

Lệnh trên là nội dung bàn giao để sử dụng cho giai đoạn xây dựng. Việc tạo tài liệu hiện tại chỉ là viết lại đặc tả theo phạm vi mới.
