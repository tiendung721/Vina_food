# Thu tin PAD và cập nhật Dashboard

Ngày cập nhật: 07/12/2026.

Flow thử người vận hành cung cấp chỉ quét bốn lượt, lưu `raw/pws_*.jsonl` và ghi nhật ký tải file vào `audit/`. Các file này không phải hợp đồng spool của Windows Agent. Việc hoàn thành flow thử không đồng nghĩa tin đã được đồng bộ tới Dashboard.

## Flow liên tục

Chạy `python scripts/build_pad_live.py` từ project root để tạo `data/exports/pad_group_fix/PWS_DASHBOARD_LIVE.robin.txt`. Nội dung sinh từ `core.js`, `live_bridge.js`, selectors và các trường cấu hình không chứa secrets trong `collector.json`.

Mở file, sao chép toàn bộ và dán vào Main của một flow PAD mới. Giữ Chrome đã đăng nhập Zalo; flow attach tab hiện có, tự tìm nhóm được cấu hình, xác minh rồi mới đọc. Không chạy đồng thời với flow thử. File trên ổ đĩa không tự cập nhật một flow đã lưu trong Designer.

Trên Windows có PAD, kiểm tra cú pháp clipboard trước khi dán bằng `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate_pad_flow.ps1 -Path data/exports/pad_group_fix/PWS_DASHBOARD_LIVE.robin.txt`. Công cụ chỉ gọi LangParser của PAD đã cài, không chạy flow. Các biến bên trong chuỗi dùng `%LiveResult.code%` và `%LiveResult.file_name%`; không escape dấu nháy của một biểu thức index bên trong chuỗi nội suy.

Flow dùng action PAD gốc, không yêu cầu chèn PowerShell. Nó lấy lịch sử theo giới hạn cấu hình, trở về cuối hội thoại và tiếp tục polling. Snapshot được ghi hoàn chỉnh ở `data/pad_publish/` rồi chuyển sang `data/spool/` trên cùng volume. Agent lưu SQLite, chống trùng và gửi API/MongoDB. Health được cập nhật riêng để Dashboard phân biệt đang đồng bộ với thực sự đang đọc tin.

Chỉ thu văn bản; không có action tải ảnh/file. Khi nhóm thay đổi, selector không khớp hoặc trạng thái mất sau reload, flow dừng với mã lỗi. Để dừng bình thường, dùng Stop trong PAD; trạng thái thu sẽ được Dashboard nhận diện là cũ khi quá ngưỡng last_scan_at. Agent có thể tiếp tục gửi dữ liệu đang chờ.

Agent phải chạy riêng bằng `collector_windows/run_agent.bat`. Có thể dừng Agent bằng `collector_windows/stop_agent.bat`. Dashboard đang mở tự tải lại dữ liệu mỗi 10 giây.

## Nhập dữ liệu đã thu bằng flow thử

`python scripts/import_pad_raw.py --source <file.jsonl> [<file2.jsonl>]` kiểm tra và báo số lượng; thêm `--apply` để xuất spool. Công cụ kiểm tra toàn bộ các file được chọn trước khi ghi, yêu cầu tên nhóm khớp cấu hình, chỉ chuyển phần văn bản có định danh hợp lệ và giữ nguyên nguồn. Sau đó dùng Agent để ingest/sync. Không dùng công cụ này cho file không rõ nguồn hoặc nhóm ngoài phạm vi.

## Bằng chứng ngày 07/12/2026

Ba file thử do người vận hành vừa chạy gồm 12 snapshot, 444 lượt quan sát văn bản và 36 lượt không có văn bản. Import qua Agent đã tạo 35 tin mới, nhận diện 409 lượt trùng và không có diagnostic. API xác nhận ACK cho cả 35 tin mới. Kiểm tra trực tiếp MongoDB xác nhận 47 định danh tin riêng biệt từ các file nhập đều có trên server, gồm các tin đã tồn tại trước lần nhập.

Kiểm tra Python: 28 PASS; 10 integration opt-in không chạy lại. Kiểm tra DOM: 18 PASS, gồm sáu bài kiểm tra live bridge. Frontend production build PASS. Kiểm tra bổ sung nối JavaScript giả lập tới hợp đồng Snapshot/Message, SQLite, chống trùng và HTTP ACK/heartbeat bằng mock transport được thực hiện riêng, không gửi dữ liệu giả lập lên server đang sử dụng.

Flow native LIVE mới vẫn cần kiểm chứng paste/run trên PAD thật. Việc import các file vừa thu và ACK thành công không thay thế nghiệm thu flow liên tục hoặc phiên chạy dài.

Bản sửa clipboard ngày 07/12/2026 đã qua LangParser của PAD 11.2611.215.0: 61 statement, không có lỗi cú pháp. Bản để thử dán lại là `data/exports/pad_group_fix/PWS_DASHBOARD_LIVE_PASTE_FIXED.robin.txt`. Kết quả parser không thay thế xác nhận dán và chạy trên Designer.

## Giờ trên từng dòng tin

Dashboard dùng `last_collected_at` để hiển thị “Thu thập gần nhất”. Khi một snapshot mới đọc lại cùng định danh với cùng nội dung, Agent cập nhật trường này, gửi lại bằng event_id cũ và server áp dụng giá trị lớn nhất. Chỉ các tin có mặt trong snapshot đó được cập nhật. `collected_at` và `received_at` lần đầu vẫn được giữ. Các snapshot cũ gửi lại do retry không làm giờ quan sát tiến lên thành giờ gửi request hoặc lùi về quá khứ.

Các archive đã có có thể được kiểm tra bằng `python scripts/backfill_collection_times.py`; thêm `--apply` để phục hồi giờ quan sát có bằng chứng và đưa cập nhật vào outbox. Dừng Agent trước khi chạy công cụ, sau đó khởi động lại để đồng bộ. Công cụ không sửa raw/audit hay gán giờ hiện tại cho tin không được quét.
