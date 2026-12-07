# Thiết lập PAD cho bộ thu văn bản

Tình trạng: UNVERIFIED_ON_PAD. Máy có package Microsoft.PowerAutomateDesktop 11.2611.215.0 (kiểm tra ngày 27/11/2026); chưa kiểm chứng Designer nhận action text hoặc flow chạy trên Zalo thật. Không coi file Robin là flow đã nghiệm thu.

## Chuẩn bị

1. Chạy scripts/setup_local.ps1 và collector_windows/setup.bat theo README.
2. Chạy Agent bằng run_agent.bat. Agent không tự mở Chrome.
3. Mở PAD bằng cùng Windows user đang chạy Chrome. Trong phần Extensions của Chrome, kiểm tra extension Power Automate theo hướng dẫn Microsoft; không tắt bảo vệ trình duyệt.
4. Dùng profile/tab dành cho Collector. Chỉ để một tab Zalo phù hợp, đăng nhập thủ công nếu cần. Không ghi thông tin đăng nhập vào flow.
5. Chạy python scripts/build_pad.py từ project root sau mỗi thay đổi core.js/selectors.json. Các file JS độc lập được sinh từ cùng core; không sửa trực tiếp các bản sinh.
6. Chạy trong collector_windows: ..\.venv\Scripts\python.exe -m agent prepare-pad. Runtime JS được đặt tại data/pad, không chứa token.

## Khảo sát các selector còn thiếu

Dùng Run JavaScript function on web page với nội dung collector_windows/javascript/probe.js trong một tab Zalo được phép. Chỉ trả cấu trúc input/header, không trả input value hoặc toàn bộ hội thoại.

Ghi selector vào collector_windows/javascript/selectors.json:

| Field | Vùng UI phải capture hoặc xác minh |
|---|---|
| searchInput | Ô tìm hội thoại tại sidebar |
| searchResults | Container kết quả hội thoại, không phải kết quả nội dung tin |
| resultRow | Từng dòng hội thoại trong container trên |
| resultName | Node chỉ chứa tên hội thoại trong mỗi dòng, không gồm preview |
| groupMarker | Dấu hiệu đã kiểm chứng phân biệt dòng nhóm với người dùng |
| header | Node chỉ chứa tên nhóm đang mở |
| chatRoot | Vùng chứa tin của hội thoại đang mở |
| scrollRoot | Container cuộn tải lịch sử tương ứng |
| login | Dấu hiệu màn hình đăng nhập nếu có selector rõ |
| groupEvidence/Attribute/expectedGroupEvidence | Bằng chứng UI công khai bổ sung nếu xác định được nhóm ổn định |

Trong Designer, mở UI elements > Add UI element, capture lần lượt ô search, dòng kết quả nhóm, tiêu đề và vùng cuộn. Dùng selector editor loại các giá trị biến động sau reload; không loại mất điều kiện phân biệt nhóm. Nếu action cần UI element thay vì JS, chọn đúng element đã capture từ repository của flow.

Selector tìm/mở nhóm và vùng cuộn đã được quan sát trong Chrome do PAD điều khiển; bằng chứng cấu trúc nằm trong docs/ZALO_DOM.md. `verified=true` hiện cho phép chạy thử bước cuộn và đọc tin; mã vẫn kiểm tra đúng nhóm và duy nhất một vùng cuộn hợp lệ trước khi thao tác. Chỉ đánh dấu các test PAD-02/03/04 là PASS sau khi có kết quả PAD thật, và không dùng fixture thay cho bằng chứng thu tin thật.

## Dựng Main bằng UI

Trên PAD hiện tại, bản Zalo_Text_Collector_NO_SCRIPTS.robin.txt đã dán được vào Main theo xác nhận của người vận hành ngày 27/11/2026. Dùng file này cho bước copy/paste rồi thêm ba action Run PowerShell script theo PAD_COPY_STEPS.md. Bản Zalo_Text_Collector_V1.robin.txt chứa cả PowerShell vẫn chưa dán được nguyên khối; không dùng bản đó làm đường triển khai chính. Cú pháp clipboard của PAD phụ thuộc phiên bản Designer.

Sau khi dán, kiểm tra biến RootFolder đúng vị trí project, các action Run PowerShell script trả về ControlJson/ScriptError, action Run JavaScript function on web page dùng JsSource và trả JsResult, và nhánh kết thúc gọi agent.pad stop. Chạy từ Welcome hoặc nhóm khác sau khi xác minh selector; chưa đặt verified=true chỉ để vượt qua lỗi SELECTORS_UNVERIFIED.

| Thứ tự | Action UI | Input và output |
|---|---|---|
| 1 | Set variable | RootFolder = đường dẫn project root |
| 2 | Run PowerShell script | Đặt PYTHONUTF8=1, Set-Location vào collector_windows; chạy Python venv -m agent.pad init. Output text ControlJson; nếu exit code khác 0 thì dừng |
| 3 | Convert JSON to custom object | ControlJson -> Control |
| 4 | Launch new Chrome | URL https://chat.zalo.me, không clear cookie/cache, lưu browser instance Browser. Hoặc attach bằng exact URL khi có đúng một tab được phép |
| 5 | Loop condition | Lặp khi Control.continue bằng True |
| 6 | Read text from file | RootFolder\data\pad\current.js, UTF-8 -> JsSource |
| 7 | Run JavaScript function on web page | Browser, function source JsSource -> JsResult; chờ action hoàn tất |
| 8 | Write text to file | RootFolder\data\pad\result.json, UTF-8, overwrite, không thêm newline tùy ý |
| 9 | Run PowerShell script | Chạy Python venv -m agent.pad consume từ collector_windows -> ControlJson |
| 10 | Convert JSON to custom object | ControlJson -> Control |
| 11 | Wait | Control.delay_seconds giây; phase history/search khoảng 1,5 giây, poll theo config |
| 12 | End loop | Quay lại bước 5 |
| 13 | Run PowerShell script | Chạy Python venv -m agent.pad stop |

PowerShell mẫu, thay đường dẫn nếu project chuyển chỗ:

~~~powershell
$env:PYTHONUTF8='1'
Set-Location -LiteralPath 'D:\Work\Project\Vinafood\ZaloCollector\collector_windows'
& '..\.venv\Scripts\python.exe' -m agent.pad init
if ($LASTEXITCODE -ne 0) { throw 'PAD_INIT_FAILED' }
~~~

Bước 9 dùng consume thay init; bước 13 dùng stop. Python không tự điều khiển browser: mỗi hành động search/click/scroll/scan đều do JS được PAD gọi trên Browser thực hiện. Agent mạng chạy độc lập.

## Xử lý lỗi và dừng

Trong Designer, đặt xử lý lỗi của block Main: khi action Chrome/JS/file/PowerShell thất bại, gọi subflow StopCollector chứa bước 13 rồi dừng flow. Không bật tùy chọn tiếp tục vô điều kiện sau lỗi.

Tạo file data/stop.flag để dừng PAD có kiểm soát ở chu kỳ tiếp theo. Xóa file này khi chủ động bắt đầu phiên mới. Nút Stop Designer có thể ngắt trước khi helper cleanup; heartbeat sẽ cũ và Dashboard chuyển suy giảm/offline. Sau crash, chờ lease 120 giây trước init mới; không xóa lock khi phiên cũ vẫn chạy.

Không đóng Chrome của người dùng khi dừng. stop_agent.bat dừng Agent riêng; PAD có stop flag riêng.

## Các phase tự điều phối

SEARCH -> VALIDATE -> BEGIN -> HISTORY/UP -> END -> POLL.

SEARCH nhập đầy đủ tên nhóm và chỉ click một kết quả đúng tên đã xác nhận là nhóm. VALIDATE kiểm tra header. HISTORY hợp nhất các batch DOM qua nhiều lần cuộn, tối đa target=50 khi thứ tự có đủ căn cứ; báo cáo số lượng/reason tại data/pad/backfill_report.json. END trở lại cuối. POLL xác minh lại trước/sau khi đọc; khi mất overlap, chạy catchup có giới hạn và cảnh báo gap nếu không gặp checkpoint.

Mỗi snapshot hoàn chỉnh được helper ghi và fsync vào file tạm rồi rename sang data/spool/*.json. result.json chỉ là trung gian của flow; Agent không đọc thư mục data/pad.

## Kiểm chứng thực tế

Phải thử từ Welcome hoặc nhóm khác. Việc mở PWS thủ công chỉ giúp debug extractor, không đạt yêu cầu tự mở nhóm. Ghi command, version, bằng chứng và kết quả vào PAD_TEST.md/docs/TEST_REPORT.md.
