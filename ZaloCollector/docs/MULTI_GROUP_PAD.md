# PAD dùng chung và quản trị nhiều nhóm

Ngày cập nhật: 09/12/2026.

Admin cấu hình nhóm trên Dashboard. Windows Agent giữ lịch 120 giây và checkpoint trong SQLite, tự gọi một lượt PAD dùng chung rồi cho flow thoát khi xong. Agent tiếp tục chạy nền để đồng bộ dữ liệu/nhận cấu hình. Không sinh flow riêng khi thêm nhóm. Chỉ thu văn bản bằng DOM hiển thị.

## Cài và chuyển đổi trên máy demo

1. Sao lưu dữ liệu và cấu hình trước khi nâng cấp. Dùng `python scripts/backup_local.py --verify-restore` khi Mongo đang chạy. Không dùng `docker compose down -v`.
2. Build và khởi động backend/Dashboard mới bằng `docker compose up -d --build api web`. Migration chỉ thêm các trường quản trị; giữ group_id cũ, tin nhắn, tên hiển thị, ingest switch và quyền gửi backlog. Nhóm cũ được đặt `tracking_enabled=false` để người vận hành chủ động chuyển flow.
3. Dừng flow PAD cũ và Agent cũ. Không chạy hai bộ điều khiển cùng một tab Zalo.
4. Từ project root chạy `.\.venv\Scripts\python.exe scripts/build_pad_managed.py`. File để dán là `data/exports/pad_managed/Zalo_Multi_Group_Common.robin.txt`. Thao tác này chỉ cần khi cài hoặc thay đổi cấu trúc flow, không cần khi thêm nhóm.
5. Có thể kiểm tra cú pháp bằng `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate_pad_flow.ps1 -Path data/exports/pad_managed/Zalo_Multi_Group_Common.robin.txt`.
6. Tạo một flow PAD tên `Zalo_Multi_Group_Common`, dán toàn bộ file vào Main và lưu. Mở duy nhất một tab `https://chat.zalo.me`, đăng nhập thủ công bằng tài khoản được phép truy cập các nhóm. Dành tab này cho bộ thu; thao tác chuột/phím trên tab sẽ làm mất bằng chứng xác minh và buộc bộ thu kiểm tra lại.
7. Trong PAD, flow phải tên `Zalo_Multi_Group_Common` hoặc cấu hình `pad_flow_id`/`pad_flow_name` tương ứng. Đăng nhập PAD và cấu hình **Display confirmation dialog when invoking flows externally** để không phải xác nhận mỗi lượt. Cách gọi được Microsoft hỗ trợ: https://learn.microsoft.com/en-us/power-automate/desktop-flows/run-desktop-flows-url-shortcuts . Với bản local attended, giữ phiên Windows/Chrome hợp lệ; không coi đây là cấu hình unattended khi máy khóa.
8. Chạy `collector_windows/run_agent.bat`. Agent tự gọi Run URL của flow khi có lượt đến hạn. Có thể bật/tắt **Theo dõi** trước khi Agent/PAD chạy. Nhóm chưa có dữ liệu lấy tối đa 50 tin, các lượt sau thu tin mới; xong hiện **Chờ lịch**. Thêm nhóm đang tắt không tự chạy PAD. **Kiểm tra nhóm** là yêu cầu riêng khi cần chẩn đoán, không phải điều kiện bật công tắc.

**Chuyển từ flow lặp cũ:** dừng Agent và flow cũ trước, sinh file ở bước 4 và thay toàn bộ Main của flow một lần. Không xóa DB, checkpoint, raw hay audit. Flow mới đọc `batch.id`, mang mã lượt vào JS, ghi kết quả cuối trước khi thoát; flow cũ không có mã này sẽ báo `PAD_FLOW_UPDATE_REQUIRED`. Chu kỳ `schedule_seconds=120`, `pad_auto_launch=true`, thời hạn khởi chạy 60 giây, thời hạn lượt 900 giây. `pad_auto_launch=false` chỉ dùng cho kiểm thử/khởi chạy thủ công, không đáp ứng lịch tự động.

Mã nhóm nội bộ được server sinh. Tên hiển thị và tên Zalo là hai trường riêng. Nếu trùng tên, bộ thu không chọn tùy ý; có thể cung cấp mã dòng DOM `group-item-...` đã kiểm chứng để phân biệt. Mã dòng được xác minh khi chạy và được ghim vào cấu hình lúc bật. Không cho đăng ký cùng một mã dòng cho hai nhóm nội bộ trên cùng máy thu.

## Quy tắc bật/tắt

- **Bật lần đầu khi chưa có dữ liệu:** máy thu xác minh, về cuối hội thoại, ghi mốc mới nhất rồi cuộn lên gom tối đa `history_target` (mặc định 50) tin văn bản. Các trang chồng nhau được gộp theo identity; giữ các tin mới nhất theo thứ tự DOM đã kiểm tra. Không dùng timestamp ứng viên để quyết định tin nào thuộc lượt lịch sử.
- **Tin đến trong khi tải lịch sử:** mốc cuối được giữ từ lần đọc đầu; sau khi hoàn tất, lần polling tiếp theo thu những tin mới hơn mốc đó.
- **Nhóm đã có dữ liệu:** cấu hình server cung cấp `has_messages`; Agent cũng kiểm tra SQLite và biên nhận khởi tạo. Giữ checkpoint đang có khi khởi động lại, không nhập lại 50 tin. Không tự lấy thêm lịch sử chỉ vì tổng số tin đang dưới 50.
- **Đã khởi tạo:** biên nhận `history_initialized:<group_id>` trong `runtime_meta` ghi số tin thực tế và lý do dừng, được commit cùng checkpoint/publication. Nhóm ít tin hoặc thực sự trống cũng có biên nhận để bật/tắt không lặp lại khởi tạo.
- **Xóa toàn bộ để test lại:** cần xóa cả tin server, tin/outbox local, snapshot chờ và checkpoint/biên nhận runtime. Sau đó nhóm được khởi tạo lịch sử lại. Xóa riêng một bản ghi hoặc tạm dừng không đặt lại biên nhận.
- **Mốc bắt đầu:** `effective_started_at` là lần đọc đầu thực tế, có thể muộn hơn lúc admin gửi yêu cầu; tin lịch sử là ngoại lệ được phép đọc trước mốc này. `collected_at` vẫn ghi giờ quan sát thực tế, không giả lập giờ thu trong quá khứ.
- **Hội thoại đang tải:** không coi DOM rỗng là nhóm không có lịch sử. Một nhóm thực sự trống chỉ được bắt đầu khi adapter có selector `emptyState` đã được kiểm chứng. Nếu chưa có bằng chứng, báo `CHAT_NOT_READY`/`BASELINE_UNVERIFIED` và thử lại.
- **Tắt:** yêu cầu được áp dụng ở chu kỳ đồng bộ cấu hình. UI phân biệt yêu cầu và trạng thái đã áp dụng. Dữ liệu đã thu vẫn tiếp tục gửi; không đổi ingest switch `enabled` để tạm dừng.
- **Bật lại:** giữ session/checkpoint, thu bù tin mới trong khoảng tắt. Nếu chưa bao giờ khởi tạo thì lấy tối đa 50 tin như lần đầu. Mỗi lượt lịch không tạo session mới.
- **Mất mạng backend:** Agent tiếp tục dùng cấu hình hợp lệ đã lưu và giữ dữ liệu chờ. Thay đổi admin chưa đến máy sẽ tiếp tục ở trạng thái chờ áp dụng.
- **Gián đoạn trong phiên đang bật:** dùng checkpoint đã lưu để thu bù. Không tự đổi sang baseline mới khi mất checkpoint.
- **Đổi tên nhận diện/máy thu/mã dòng:** phải tạm dừng, cấu hình mới cần xác minh lại. Đổi tên hiển thị không đổi khóa chống trùng.

## Điều phối

Agent là bên duy nhất sở hữu tiến độ. PAD chỉ đọc `data/pad_runtime/current.js`, thực hiện một công việc và trả JSON bằng cách ghi trong `pending/`, sau đó move sang `result.json` trên cùng volume. Không nhúng token vào PAD hoặc JavaScript trình duyệt.

Một công việc có version, UUID, deadline, nhóm, revision và session. Kết quả cũ, hết hạn hoặc thuộc cấu hình đã thay được bỏ qua. Script được ghép tự động từ **một** `core.js`, **một** `managed_driver.js` và JSON công việc; không có công việc build thủ công theo nhóm.

Các thao tác managed gồm `navigate`, `validate`, `bottom`, `scan`, `up`; `watch` còn trong contract để tương thích cũ nhưng không được lên lịch. Một lượt tìm/mở/xác minh/đọc được giữ cùng nhóm để tránh nhóm khác điều hướng chen ngang. Mỗi lượt thu bù đọc tối đa ba trang mới rồi nhường lượt. Khi quay lại, bộ thu tìm lại định danh trang đã đọc, không giả định offset cuộn được giữ khi đổi hội thoại.

Scheduler managed mới không phát `watch` giữa các lượt. Đến lịch, chốt danh sách nhóm đang bật, xử lý lần lượt và phát STOP khi tất cả hoàn tất hoặc có lỗi. Lỗi từng nhóm không chặn các nhóm khác; thử lại ở lượt sau. Nếu lượt cũ vượt mốc 2 phút thì bỏ các mốc bị trùng; không tạo hàng đợi lượt định kỳ. Mã lượt được kiểm tra trong JS để flow cũ đến muộn không điều khiển một lượt mới. Agent chờ xác nhận STOP; nếu thiếu thì ghi `PAD_STOP_TIMEOUT`, thu hồi lượt sau thời hạn, flow mang mã cũ chỉ được trả STOP.

Tiến độ và buffer thu bù được lưu SQLite. Chỉ xuất phần tin xác định nằm sau checkpoint. Nếu không tìm được checkpoint trong giới hạn hoặc không còn tiến triển, báo `CHECKPOINT_NOT_REACHED`, giữ cảnh báo khoảng trống và không xuất lịch sử chưa rõ phạm vi. Kết quả thu bù không bị cắt về 50 tin.

Lượt khởi tạo dùng cùng buffer bền vững, nhưng snapshot có `scan_mode=initial_backfill` và giới hạn tối đa 50 tin. Cuộn theo giới hạn `history_max_scrolls`; nếu thực tế ít tin, dừng với số đã lấy. Trường `initial_history_reason` phân biệt đủ mục tiêu, hết lịch sử, chạm giới hạn hoặc không xác minh được liên kết giữa các trang. Khi nhường lượt cho nhóm khác, lần quay lại tìm lại trang đã đọc trước khi tiếp tục lấy trang cũ hơn. Dữ liệu chưa hoàn tất được giữ qua restart; biên nhận hoàn tất ngăn xuất lịch sử lần thứ hai.

Checkpoint và các snapshot cần xuất được commit cùng một transaction. Sau crash, Agent phát lại các snapshot chưa xử lý với nguyên file ID/nội dung; pipeline spool/outbox hiện có chịu trách nhiệm chống trùng và ACK. Các phiên đã áp dụng được giữ để snapshot đang chờ vẫn hợp lệ sau khi admin tắt nhóm.

Mạng chạy trên worker riêng, không chặn lịch PAD khi request timeout. SQLite vẫn sử dụng WAL, transaction và khóa tiến trình Agent hiện có.

## API và dữ liệu

- `POST /api/v1/groups`: thêm nhóm, giao máy thu và tạo yêu cầu xác minh.
- `GET /api/v1/groups`: tất cả nhóm, không cắt ở 100 bản ghi; UI phân trang.
- `PATCH /api/v1/groups/{id}`: tên hiển thị, thông tin nhận diện, máy thu, tracking switch. Kiểm tra revision để tránh cập nhật chồng.
- `POST /api/v1/groups/{id}/verify`: yêu cầu kiểm tra lại khi đang tạm dừng.
- `GET /api/v1/collector/config`: chỉ cấu hình được giao cho token Collector hiện tại, kèm fingerprint.
- `POST /api/v1/collector/runtime-status`: trạng thái thực tế theo nhóm, session và revision. Report cũ không ghi đè trạng thái mới.

API admin tiếp tục dùng session, Origin và CSRF. Token Collector chỉ được dùng ở Agent. Quyền nhận dữ liệu dựa trên assignment hiện tại và allowlist lịch sử để không mất backlog sau chuyển máy; vô hiệu hóa Collector sẽ thu hồi toàn bộ token đó.

Các contract mới: `runtime-config-v1`, `runtime-report-v1`, `pad-job-v1`. Spool v1 thêm hai trường optional `tracking_session_id`, `config_revision`; file v1 cũ vẫn được kiểm tra theo cấu hình legacy. Snapshot managed phải khớp session và tên nhóm đã áp dụng trong SQLite. Contract ingest/heartbeat cũ vẫn được giữ để tương thích.

Các bảng thêm trong SQLite: `runtime_meta`, `runtime_groups`, `runtime_sessions`, `runtime_buffer`, `runtime_exports`, `runtime_recoveries`. Không xóa/ghi đè raw, audit, archive, tin nhắn hoặc outbox khi migration. `next_run_at` và batch hiện tại được lưu bền vững; checkpoint và dữ liệu chờ gửi được tiếp tục qua restart.

## Giám sát và mục tiêu độ trễ

Config sync mặc định 2 giây; status report 5 giây; Dashboard refresh 2 giây; lịch PAD dùng `schedule_seconds=120`. `poll_seconds` chỉ còn phục vụ tương thích legacy. Có trạng thái PAD **WAITING**, giờ lượt tiếp theo, số tin của lượt gần nhất và số tin hiện có trên server, tách riêng kết quả khởi tạo 50 tin.

Không giới hạn cứng số nhóm được đăng ký. Khả năng xử lý vẫn phụ thuộc số nhóm có hoạt động, thời gian UI và lượng tin. `lag_seconds` xét cả tuổi lượt thu chưa hoàn tất và tuổi dữ liệu đang chờ gửi; không phải phép đo chính xác thời điểm Zalo phát sinh tin.

Độ trễ dự kiến theo chu kỳ 120 giây cộng thời gian xử lý các nhóm và gửi dữ liệu. Bỏ cảnh báo cố định 15 giây; khoảng chờ hợp lệ không bị coi là mất PAD. Fixture/unit/API tests không chứng minh độ trễ thật; khi chưa bắt kịp checkpoint vẫn báo khoảng trống.

## Phục hồi và dừng

Flow có `On block error` cho vận chuyển, đánh dấu phải attach lại Chrome khi lỗi và thử ở lượt tiếp theo. Agent dùng timeout, bỏ kết quả muộn và thử lại nhóm lỗi sau backoff. Sau reload, browser proof mất; Agent phải điều hướng và xác minh lại, giữ checkpoint trong SQLite. Cần xác nhận hành vi recovery này trên PAD Designer thực tế.

Tham khảo hành vi xử lý lỗi chính thức: [Microsoft Learn — Handle errors in desktop flows](https://learn.microsoft.com/en-us/power-automate/desktop-flows/errors).

`stop_agent.bat` yêu cầu Agent dừng; Agent ghi lệnh STOP để PAD thoát khi còn kết nối trình duyệt. Nếu trình duyệt đã đóng hoặc Agent bị kill cứng, dùng Stop trong PAD. Khi bị kill cứng, trạng thái sẽ tự hết hạn thay vì báo đang thu mãi.

Chạy lại Agent sau khi mở/đăng nhập Zalo để tiếp tục; Agent gọi PAD theo lịch. Không xóa checkpoint hoặc session để xử lý lỗi thông thường. Tắt/bật lại giữ checkpoint và không bỏ qua khoảng trống.

## Thu lại tin đã xóa

Tin còn trong thùng rác: khôi phục trực tiếp từ Mongo, không cần PAD. Tin đã xóa vĩnh viễn: mở **Thu lại từ Zalo** tại nhóm, chọn định danh tin cần tìm lại. Danh sách không lưu nội dung đã xóa. Một yêu cầu tối đa 100 tin qua API; UI chọn theo từng trang. Có thể yêu cầu khi nhóm đang tắt theo dõi.

Yêu cầu dùng chung hàng đợi PAD với lượt định kỳ, có session riêng và không dịch checkpoint đang thu tin mới. PAD tìm lùi đến tin cần khôi phục hoặc giới hạn lịch sử/thời gian. Chỉ tin thuộc yêu cầu được vượt cơ chế chặn xóa, kiểm tra lại ở JS, Agent, spool và backend. Không xóa toàn bộ biên nhận chặn. Sau khi API nhận lại tin thành công, biên nhận tương ứng chuyển `restored`. Xóa lần nữa làm quyền thu lại cũ mất hiệu lực. Báo số đã nhập lại thực tế, chờ gửi hoặc thiếu tin; không hứa lấy lại tin đã biến mất khỏi Zalo.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:VINAFOOD_RUN_MANAGED_INTEGRATION='1'
.\.venv\Scripts\python.exe -m pytest backend/tests/test_managed_api.py -q
Remove-Item Env:VINAFOOD_RUN_MANAGED_INTEGRATION
```

Integration mới dùng database tên ngẫu nhiên `vinafood_managed_test_<uuid>`, chỉ tạo dữ liệu giả lập tại database đó và chỉ drop đúng database vừa tạo. Có thể đặt `VINAFOOD_TEST_MONGO_URI` tới Mongo kiểm thử riêng; nếu không đặt thì dùng Mongo local (27018). Không chạy bộ integration cũ vào demo đang có dữ liệu thật.

Từ `frontend/`: `npm.cmd test`, `npm.cmd run build`, `npx.cmd playwright test --config playwright.managed.config.ts`. Bộ browser mới dùng Vite tại 4174 và mock API, không sửa nhóm thật.

Các gate còn cần nghiệm thu trên PAD/Zalo thật: gọi Run URL không cần bấm xác nhận, Main mới dừng sau lượt, tự chạy lại sau 2 phút, định danh/DOM order, nhóm trống, tiếp tục sau reload, nhiều nhóm cùng có tin và thu lại tin đã xóa. Selector `verified=true` có sẵn là bằng chứng luồng cũ, không thay thế các kiểm tra này.

### Test quy tắc khởi tạo 50 tin

Chọn nhóm thử chưa có dữ liệu/biên nhận. Có thể bật nhóm trước khi Agent chạy. Agent tự gọi flow đã cập nhật; mong đợi **Đang tải lịch sử**, sau đó **Chờ lịch**, kèm `Khởi tạo: n/50 tin` và lý do dừng. Gửi thêm 3 tin, đợi lượt sau để tổng thành 53; gửi thêm 2 tin để thành 55. Xóa 3 tin trên phần mềm rồi chạy lượt tiếp theo: không nhập lại 3 tin đó. Khôi phục hoặc Thu lại từ Zalo là thao tác riêng. Restart và bật/tắt không được nhân đôi lịch sử.

Nhóm đã có dữ liệu tiếp tục từ checkpoint; không tự bù số lượng lên 50. Muốn test lại lượt đầu, dùng nhóm thử riêng chưa khởi tạo. Không xóa checkpoint/biên nhận của nhóm thật để khôi phục tin.

## Quay lại luồng cũ

Dừng Agent/PAD mới trước. Đặt `runtime_mode` thành `legacy` trong config Windows nếu cần chạy lại Agent cũ cùng flow cũ. Không xóa bảng runtime hoặc dữ liệu đã thu. Những nhóm mới sẽ không được flow cũ thu. Khi quay lại managed, kiểm tra cấu hình bật/tắt trên Dashboard trước khi chạy.
