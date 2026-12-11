# Vinafood Zalo Collector

## Tìm kiếm Elasticsearch và thống kê Kibana

Đã tích hợp tìm đủ từ/cụm có dấu hoặc không dấu; trang **Tổng quan** hiển thị trực tiếp dashboard Kibana sau đăng nhập. Khởi động bằng `docker compose up -d --build`, mở Dashboard và dùng tài khoản quản trị hiện tại. Hướng dẫn sử dụng, ý nghĩa biểu đồ, đồng bộ và phục hồi: [SEARCH_KIBANA.md](docs/SEARCH_KIBANA.md).

## Bộ thu nhiều nhóm bằng một flow PAD chung

Admin có thể bật/tắt theo dõi bất cứ lúc nào, kể cả khi máy thu chưa chạy hoặc nhóm chưa xác minh. `run_agent.bat` chạy nền ở chế độ `managed`, tự khởi chạy một lượt PAD mỗi 120 giây. Lượt đầu lấy tối đa 50 tin văn bản gần nhất; các lượt sau chỉ thu tin mới từ checkpoint đã lưu, rồi kết thúc flow. Bật lại tiếp tục checkpoint và thu bù tin trong thời gian tắt. Không chạy chồng các lượt.

Xóa tin không đặt lại checkpoint hay tự lấy lại lịch sử. Tin còn trong **Thùng rác** được khôi phục trực tiếp. Với tin đã xóa vĩnh viễn, dùng **Thu lại từ Zalo** ở nhóm và chọn các tin cần tìm lại; đây là công việc riêng, giữ nguyên mốc thu tin mới. Xem [hướng dẫn thùng rác](docs/TRASH.md).

Đọc **[hướng dẫn cài, chuyển đổi và vận hành](docs/MULTI_GROUP_PAD.md)**. Khi chuyển từ flow lặp sang chạy theo lịch, **cần thay nội dung Main của flow PAD một lần** bằng file sinh từ `.\.venv\Scripts\python.exe scripts/build_pad_managed.py`: `data/exports/pad_managed/Zalo_Multi_Group_Common.robin.txt`. Flow phải đúng tên `Zalo_Multi_Group_Common` hoặc cấu hình `pad_flow_id`/`pad_flow_name`. Thêm nhóm về sau không cần dán lại.

Các hướng dẫn PWS/flow một nhóm bên dưới là luồng legacy. Bộ chạy theo lịch chưa được nghiệm thu trên PAD/Zalo thật; kết quả fixture/API và parser được ghi riêng. Độ trễ thu tin theo chu kỳ 2 phút cộng thời gian xử lý, thay cho mục tiêu 10–15 giây cũ.

Bộ thu tin nhắn văn bản từ nhóm PWS: PAD đọc Zalo Web, Python lưu gốc và chống trùng tại Windows, FastAPI nhận dữ liệu vào MongoDB, Dashboard cho phép xem, tìm kiếm, xuất JSONL và giám sát.

Bản hiện tại đã chạy pipeline giả lập và Dashboard bằng Docker trên máy Windows này. Flow PAD/selector Zalo thật còn UNVERIFIED_ON_PAD; chưa nghiệm thu thu tin từ nhóm thật. Chi tiết nằm trong docs/TEST_REPORT.md và collector_windows/pad/PAD_TEST.md.

Phạm vi theo VINAFOOD_ZALO_COLLECTOR_SPEC_V2_COLLECT_ONLY.md. Không có nhãn, phân loại hoặc dịch vụ AI. Hai thư mục raw và audit có sẵn được giữ nguyên.

## Chạy Dashboard trên Windows

Cần Docker Desktop chạy Linux containers, Python 3.12, Node/npm để phát triển frontend, Chrome và PAD để thu tin thật.

Mở PowerShell tại thư mục project:

~~~powershell
Set-Location -LiteralPath 'D:\Work\Project\Vinafood\ZaloCollector'
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_local.ps1
~~~

Lần đầu, setup tạo venv và file .env chứa các secrets ngẫu nhiên; không ghi đè secrets hoặc config có sẵn. Chờ Docker tải image/build xong. Sau đó mở http://127.0.0.1:8080.

Tên đăng nhập mặc định: admin. Mở file .env bằng trình soạn thảo tại máy và xem ADMIN_BOOTSTRAP_PASSWORD để lấy mật khẩu được sinh. Không gửi file .env, token hoặc mật khẩu vào chat. Có thể đổi mật khẩu sau khi đăng nhập bằng nút khóa ở thanh trên.

Dịch vụ chỉ lắng nghe loopback cổng 8080; MongoDB/API không publish trực tiếp. Lệnh start_local chỉ khởi chạy server/Dashboard, chưa chạy PAD hoặc Agent.

## Chạy Agent

~~~powershell
.\collector_windows\setup.bat
.\collector_windows\run_agent.bat
~~~

Agent đọc config tại collector_windows/config/collector.json và secrets từ ENV hoặc file .env local. Không đặt token trong action PAD. Nếu bạn đã đặt VINAFOOD_COLLECTOR_TOKEN trong ENV, giá trị đó được ưu tiên so với file .env; cần giữ đúng token server.

Dừng Agent bằng collector_windows/stop_agent.bat hoặc Ctrl+C trong cửa sổ Agent. Agent hoàn thành request hiện tại rồi dừng. Stop flag PAD là data/stop.flag và độc lập với Agent.

Các lệnh dưới chạy từ collector_windows:

~~~powershell
..\.venv\Scripts\python.exe -m agent doctor
..\.venv\Scripts\python.exe -m agent status
..\.venv\Scripts\python.exe -m agent ingest-once
..\.venv\Scripts\python.exe -m agent sync-once
..\.venv\Scripts\python.exe -m agent export --format jsonl
..\.venv\Scripts\python.exe -m agent retry-dead-letter --id EVENT_UUID
..\.venv\Scripts\python.exe -m agent prepare-pad
~~~

doctor kiểm tra Python, SQLite, quyền/config cơ bản, backend readiness và sự hiện diện heartbeat PAD. token_configured chỉ cho biết có token đủ dài, chưa chứng minh token đúng. Khi Agent còn chạy, lệnh khác muốn giữ lock writer sẽ báo AGENT_ALREADY_RUNNING; dừng Agent trước khi bảo trì.

## Thử bằng dữ liệu giả lập

Chỉ dùng khi đang thử môi trường development. Mỗi lần seed tạo ba tin có tiền tố DỮ LIỆU GIẢ LẬP.

~~~powershell
.\.venv\Scripts\python.exe .\scripts\seed_demo.py
Set-Location collector_windows
..\.venv\Scripts\python.exe -m agent ingest-once
..\.venv\Scripts\python.exe -m agent sync-once
~~~

Mở Dashboard để xem. Agent đang chạy thì không cần chạy ingest-once/sync-once riêng.

scripts/remove_demo.py mặc định chỉ liệt kê kế hoạch xóa các bản seed khớp điều kiện giới hạn. Chỉ thêm --confirm-synthetic-only sau khi xem xét kế hoạch. Script không xóa local outbox và không dùng để xóa hội thoại thật.

## Thiết lập PAD và thu Zalo thật

1. Đọc collector_windows/pad/PAD_SETUP.md.
2. Mở Chrome/PAD bằng cùng Windows user; dùng tab/profile được phép, đăng nhập Zalo thủ công.
3. Chạy probe.js qua action Run JavaScript function on web page. Capture và kiểm chứng selector search, kết quả nhóm, header, chat root, scroll root theo bảng trong PAD_SETUP.md.
4. Cập nhật selectors.json, ghi bằng chứng và chỉ đặt verified=true sau khi xác minh. Chạy scripts/build_pad.py để sinh lại các script standalone từ core.js.
5. Paste collector_windows/pad/Zalo_Text_Collector_NO_SCRIPTS.robin.txt vào Main, sau đó thêm ba action Run PowerShell script theo collector_windows/pad/PAD_COPY_STEPS.md. Bản đầy đủ có PowerShell chưa dán được nguyên khối trên PAD hiện tại.
6. Từ trang Welcome hoặc nhóm khác, bấm Run. Flow phải tự mở đúng PWS rồi mới đọc. Thử từ nhóm đã mở sẵn không thay thế kiểm thử tự mở.
7. Giữ Agent chạy để đồng bộ; kiểm tra Dashboard và ghi kết quả theo PAD_TEST.md.

Chưa có selector UI mở nhóm/header/scroll được kiểm chứng trên máy này. Với cấu hình mặc định verified=false, flow dừng an toàn và không đọc tin. Đây là cổng nghiệm thu còn bị chặn, không phải luồng thu thật đã chạy.

## Kiểm tra

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
Set-Location frontend
npm.cmd ci
npm.cmd test
npm.cmd run build
npm.cmd run test:e2e
~~~

pytest mặc định bỏ qua integration. Để chạy integration với Docker local đã lên:

~~~powershell
$env:VINAFOOD_RUN_INTEGRATION='1'
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:VINAFOOD_RUN_INTEGRATION
~~~

scripts/smoke_test.ps1 chạy các kiểm tra chính. Browser test dùng Chrome cài trên máy với profile tạm riêng, không dùng profile Zalo cá nhân. Các test integration tạo dữ liệu giả lập trên server development và không tự xóa dữ liệu đang có.

## Dữ liệu và backup

data/spool giữ file hoàn chỉnh đang chờ xử lý; archive giữ raw đã đọc; quarantine giữ raw có lỗi; collector.db giữ identity và outbox; logs chỉ có metadata.

Chính sách 30 ngày áp dụng cho raw local đã ACK. Lệnh cleanup mặc định chỉ báo kế hoạch; --apply thực sự xóa file archive đủ điều kiện và rút gọn raw SQLite thành biên nhận identity/content hash. Không xóa pending, dead-letter hoặc quarantine. Chạy dưới quyền người vận hành sau khi dừng Agent:

~~~powershell
Set-Location collector_windows
..\.venv\Scripts\python.exe -m agent cleanup
..\.venv\Scripts\python.exe -m agent cleanup --apply
..\.venv\Scripts\python.exe -m agent backup --output D:\SafeBackup\collector.db
~~~

Server không auto-delete trong demo. Backup và kiểm tra restore:

~~~powershell
.\.venv\Scripts\python.exe .\scripts\backup_local.py --verify-restore
~~~

Lệnh trên tạo archive trong data/backups và restore vào database mới có hậu tố restore_check; không restore đè database đang dùng. Xem deployment/restore.md.

Không dùng docker compose down -v cho thao tác dừng hoặc nâng cấp vì sẽ xóa volume database. Dùng docker compose down hoặc docker compose stop.

## Cấu trúc chính

~~~text
shared/                  Models, normalize và kiểm tra identity dùng chung
contracts/               JSON schemas và ví dụ giả lập
collector_windows/       Agent, JavaScript, candidate PAD và hướng dẫn
backend/                 FastAPI, MongoDB repository và xác thực
frontend/                Dashboard React/Ant Design và browser tests
deployment/              Nginx, cấu hình HTTPS, backup/restore
scripts/                 Setup, seed, smoke test, backup, sinh JS/contracts
docs/                    Thiết kế, API, quyết định và kết quả kiểm thử
data/                    Dữ liệu runtime local, không đưa vào Git
~~~

## Phiên bản đã dùng

Windows: Python 3.12.10, Node 24.14.0, npm 11.9.0, Docker Desktop 4.97.0, Engine 29.9.2, Compose 5.6.1. PAD package 11.2611.191.0 được phát hiện; chưa kiểm chứng Designer.

Container: Python 3.12.12-slim, MongoDB 8.0.16, Node 24.14.0-alpine, Nginx 1.28.0-alpine. FastAPI 0.165.0, Pydantic 2.14.4, PyMongo 4.20.2. Frontend lock file ghi phiên bản chính xác. Xem báo cáo cho các giới hạn kiểm chứng.

Ubuntu/HTTPS/unattended chưa triển khai thật; xem docs/UBUNTU_DEPLOY.md và docs/OPERATIONS.md.
