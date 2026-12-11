# Tìm kiếm và thống kê tin nhắn

## Sử dụng

Mở `http://127.0.0.1:8080`, đăng nhập bằng tài khoản quản trị hiện tại. Trang **Tổng quan** hiển thị dashboard Kibana gồm 13 panel Vega, với thanh lọc thời gian, nhóm, người gửi và chế độ trình chiếu. Bộ lọc AI hiện vô hiệu hóa vì mapping chưa có dữ liệu phân loại. Liên kết **Phân tích trong Kibana** ở cuối trang mở dashboard gốc; các lần khởi động sau giữ chỉnh sửa đã lưu. Tình trạng bộ thu xem tại **Giám sát Collector**, nội dung tin tại **Tin nhắn**.

### Thiết kế Dashboard

- Bốn KPI: tổng tin trong khoảng chọn, tin thu hôm nay trong cùng bộ lọc, số nhóm có tin trong khoảng chọn, tỷ lệ AI (chưa có dữ liệu). Sparkline được tổng hợp từ ES, không sinh số hoặc xu hướng minh họa. Không hiển thị phần trăm so kỳ trước khi chưa truy vấn được kỳ so sánh.
- Phân bổ nhóm, xu hướng theo giờ/ngày/tuần/tháng, heatmap 7×24, top tên người gửi và chất lượng dữ liệu đều là Vega gốc trong Kibana, truy vấn alias `vinafood-messages`. Xu hướng hiển thị tối đa 6 nhóm nhiều tin nhất. Donut gồm tối đa 5 nhóm và phần còn lại; tỷ lệ tính trên toàn bộ tập đã lọc.
- Heatmap dùng **thời gian thu lần đầu** theo `Asia/Ho_Chi_Minh`. Chỉ số có giờ gửi dùng `sent_at_candidate` và được ghi rõ là giờ gửi ứng viên, không khẳng định đã xác minh thời gian gửi.
- Phân loại AI, nội dung ưu tiên, AI Insights và trạng thái vấn đề dùng empty state. Không suy diễn sự cố từ từ khóa, không bổ sung AI hoặc trường dữ liệu mới.
- Click nhóm, người gửi, ô heatmap hoặc điểm xu hướng tạo bộ lọc Kibana dùng chung. Điểm xu hướng lọc khoảng thời gian tương ứng bên trong khoảng đã chọn trên thanh công cụ. Bộ lọc do biểu đồ tạo hiển thị trong thanh filter gốc; **Đặt lại bộ lọc** xóa các bộ lọc và về 30 ngày qua.
- Kibana tự refresh 15 giây; cập nhật bộ lọc chỉ thay URL hash trong iframe. Không reload website hoặc iframe theo chu kỳ. **Làm mới** là thao tác tải lại iframe có chủ đích.
- `frontend/src/analyticsTheme.ts` chỉ áp CSS vào iframe cùng origin, dựa trên selector ngữ nghĩa của Kibana 9.5.7. Không thay theme sidebar, header chung hoặc các trang khác. Cần chạy browser checks khi nâng cấp Kibana.

Dashboard mới được tạo tự động khi cài lần đầu. Với dashboard đang tồn tại, worker tiếp tục giữ cấu hình đã lưu. Áp thiết kế mới cho môi trường development đang chạy bằng:

```powershell
.\.venv\Scripts\python.exe scripts/redesign_dashboard.py
docker compose build api web
docker compose up -d --no-deps --wait api search-worker web
```

Script chỉ cập nhật saved objects qua kết nối Docker nội bộ; không thay index, mapping, MongoDB, API hoặc dữ liệu tin nhắn. Trước mỗi lần cập nhật, script xuất dashboard cùng các tham chiếu vào `data/backups/kibana/before-redesign-*.ndjson`; giữ nguyên data view hiện có. Có thể khôi phục bố cục cũ bằng cách import bản xuất trước lần redesign đầu tiên trong Kibana Saved Objects, chọn overwrite. Không đưa bản xuất hoặc screenshot chứa thông tin thực vào Git.

Dashboard hiện tại có ID riêng `vinafood-messages-overview-premium-v1`. ID trước đó vẫn được giữ; khi chuyển lần đầu, script sao lưu ID trước nếu ID mới chưa tồn tại. Cần rebuild image API và triển khai cả `api`, `search-worker`, `web`, vì worker dùng chung image API và cung cấp template Dashboard cho lần khởi tạo sau.

URL nhúng hiện dùng `/kibana/app/dashboards/#/view/...`, với dấu `/` trước `#`, để phiên website đang chạy bundle trước đó thực hiện điều hướng document iframe khi nhận URL mới. Frontend mới khởi tạo lại iframe theo ID Dashboard, ép chế độ xem và chỉ báo sẵn sàng khi đủ 13 panel đúng ID; nếu bố cục cũ được khôi phục thì hiển thị cảnh báo kèm **Tải lại Dashboard**. Lọc và auto-refresh không khởi tạo lại iframe.

Ảnh kiểm tra trình duyệt được lưu ở `data/exports/kibana-dashboard-1920.png` và `data/exports/kibana-dashboard-2560.png`.

Ví dụ thanh tìm kiếm Kibana (KQL):

```text
content_normalized.folded: "may in"
group_id: "pws_demo"
sender_name.folded: "nguyen"
```

Trang **Tin nhắn** có ba cách tìm: **Đủ từ · có/không dấu** (mọi token phải xuất hiện), **Đúng cụm từ** (đúng thứ tự token) và **Chứa nguyên chuỗi** (Mongo literal có dấu như trước). Hai chế độ đầu dùng Elasticsearch, áp dụng cùng query cho danh sách, xuất JSONL và thống kê có từ khóa. Không có từ khóa/người gửi thì website tiếp tục đọc Mongo trực tiếp. Chi tiết luôn đọc Mongo.

KQL có cú pháp riêng; để đối chiếu cùng tập kết quả, dùng chế độ **Đúng cụm từ** trên website, truy vấn `content_normalized.folded: "..."` trên Kibana và cùng bộ lọc/thời gian. Phân trang tìm kiếm giới hạn 10.000 kết quả đầu; thu hẹp bộ lọc nếu vượt giới hạn. Export tối đa 10.000 tin dùng PIT/search_after, không tăng `max_result_window`.

## Ý nghĩa số liệu

- Một Mongo `_id` tương ứng một ES `_id`; thu lại cùng tin không tăng số bản ghi.
- Kibana mặc định dùng `collected_at` (thu lần đầu), múi giờ `Asia/Ho_Chi_Minh`. Không dùng lần thu gần nhất để đếm tin mới vì quét lại sẽ dịch tin cũ sang ngày mới.
- `sent_at_candidate` vẫn là giờ gửi ứng viên, chưa phải giờ gửi đã xác minh.
- `group_label` gồm tên và mã nhóm để không gộp các nhóm trùng tên.
- Người gửi có thể thiếu hoặc trùng tên: biểu đồ đếm theo tên hiển thị, không khẳng định số người duy nhất.
- Đếm tin chứa “lỗi” không phải đếm sự cố. Không thêm AI, nhãn hay phân loại.
- Tin trong thùng rác/purge bị xóa hoàn toàn khỏi chỉ mục. Xóa cấu hình nhóm vẫn giữ tin theo quy tắc hiện có.
- Thống kê phản ánh các tin đã thu được, không chứng minh thu đủ tin trên Zalo.

## Kiến trúc và khởi động

`PAD → SQLite/outbox → FastAPI → MongoDB → Change Streams → search-worker → Elasticsearch → Website/Kibana`.

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail 30 search-worker
```

Mongo chuyển sang replica set `rs0` một thành viên trên volume cũ để cung cấp CDC. Key nội bộ được tạo ngẫu nhiên và giữ ở volume `mongo_config`; giữ nguyên tài khoản/mật khẩu đang có. `mongo-replica-init` khởi tạo idempotent và chờ primary. Một thành viên chưa cung cấp HA.

ES/Kibana khóa cùng phiên bản 9.5.7. ES khởi đầu một primary, không replica, heap 1 GiB; giới hạn container ES 2 GiB, Kibana 1,5 GiB. Đã kiểm tra local trên Docker khoảng 7,4 GiB RAM; chưa benchmark/sizing production. Không tự xóa dữ liệu theo tuổi, không chia index theo nhóm/ngày, không Redis/Kafka.

ES/Kibana không publish cổng host, nằm trong Docker network nội bộ. Nginx xác minh cookie quản trị qua API trước mọi tài nguyên/API ở `/kibana/`; logout chặn các request tiếp theo. Iframe cùng origin. Elastic security bên trong network hiện tắt: quyền truy cập dựa trên Nginx và mô hình một Admin. Không publish 9200/5601 hoặc thêm container không tin cậy vào network. Khi cần nhiều vai trò, phải thiết kế quyền ES/Kibana tương ứng.

## Đồng bộ và phục hồi

Chạy đúng một worker. Nó xử lý thay đổi theo thứ tự, đọc lại Mongo hiện hành, gom bulk và chỉ ghi resume token sau khi mọi item thành công. Lỗi batch được retry và giữ checkpoint. Không ghi nội dung tin hoặc request body vào log.

Khi chưa có checkpoint, projection đổi hoặc UUID index đổi: mở change stream trước, quét Mongo, dọn bản mồ côi rồi phát lại thay đổi trong lúc quét. Nếu token vượt cửa sổ oplog, đối soát lại. Collection `search_state` giữ checkpoint/heartbeat. Không scale nhiều consumer cùng checkpoint.

Độ trễ bình thường gồm xử lý cộng refresh ES 2 giây; Kibana tự refresh 15 giây, website tìm kiếm 10 giây. Có thể chậm hơn khi tải cao/lỗi. API hydrate từ Mongo nên không trả nội dung đã xóa trong lúc index còn trễ. Tổng số, biểu đồ và trang phân trang có thể tạm lệch trong khoảng đồng bộ.

`GET /api/v1/analytics/status` trả trạng thái và link dashboard. Worker đang phục hồi hoặc heartbeat quá 30 giây: full-text trả 503 `SEARCH_SYNC_PENDING`. ES lỗi: 503 `SEARCH_UNAVAILABLE`. Ingest, danh sách Mongo và chế độ chứa nguyên chuỗi không phụ thuộc ES.

Để dựng lại index: dừng worker, sao lưu cấu hình biểu đồ, xóa đúng index ứng dụng `vinafood-messages-v1` bằng công cụ quản trị nếu thực sự cần, khởi động lại worker. UUID đổi sẽ kích hoạt dựng lại. Không xóa `.kibana*`, Mongo hay volume. Dashboard dùng alias ổn định `vinafood-messages`. Thay analyzer cần index phiên bản mới và chuyển alias riêng, không sửa analyzer tại chỗ.

Backup Mongo không bao gồm các biểu đồ đã chỉnh trong Kibana: export Saved Objects hoặc bổ sung ES snapshots. Purge đồng bộ khỏi index đang hoạt động; backup/bản xuất bên ngoài theo phạm vi `TRASH.md`.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:VINAFOOD_RUN_MANAGED_INTEGRATION='1'
.\.venv\Scripts\python.exe -m pytest backend/tests/test_managed_api.py -q
.\.venv\Scripts\python.exe scripts/verify_search.py
Set-Location frontend
npm.cmd test
npm.cmd run build
npx.cmd playwright test --config playwright.managed.config.ts
npx.cmd playwright test e2e/analytics.spec.ts
```

`verify_search.py` tạo database/index tên ngẫu nhiên, chỉ dùng tin giả lập rồi dọn đúng tài nguyên đó; không publish cổng ES. API/Mongo test local dùng `directConnection=true` qua 27018 vì hostname `mongo` chỉ phân giải trong Docker. Không chạy integration legacy vào hội thoại thật.

Thay đổi này không sửa PAD, checkpoint hay outbox Windows.
