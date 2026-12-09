# Xóa nhóm, xóa tin và thùng rác

## Sử dụng

- Trong **Nhóm theo dõi**, bấm **Xem tin nhắn** để mở danh sách đã lọc theo nhóm. **Xóa nhóm** đưa cấu hình vào thùng rác và ngừng thu sau khi Agent nhận cấu hình mới. Tin đã thu vẫn có trong **Tin nhắn**, kể cả sau khi xóa vĩnh viễn cấu hình nhóm; bộ lọc vẫn có tên nhóm kèm `[đã xóa]`.
- Trong **Tin nhắn**, bấm **Xóa** ở từng dòng hoặc tích chọn rồi bấm **Xóa tin đã chọn**. Chỉ các ID được chọn bị tác động; không áp dụng cho toàn bộ kết quả của bộ lọc. Tối đa 100 ID mỗi thao tác.
- **Thùng rác** có hai tab **Tin nhắn đã xóa**, **Nhóm đã xóa**. Có khôi phục/xóa vĩnh viễn từng dòng và nhiều dòng. Mọi thao tác đều có xác nhận ghi rõ đối tượng và số lượng.
- Nhóm khôi phục luôn có theo dõi **Tắt**; có thể bật lại bất cứ lúc nào. Tin khôi phục trở lại danh sách, thống kê và xuất JSONL.
- Không tự động dọn thùng rác. Không tác động tin gốc hay thành viên nhóm trên Zalo.

## Lưu dữ liệu và đồng bộ

Tin trong thùng rác giữ đầy đủ nội dung trong MongoDB để khôi phục, được đánh dấu `deleted_at`/`deleted_by`. Danh sách thường, chi tiết, thống kê, biểu đồ và xuất JSONL đều loại tin này. API quản trị yêu cầu phiên Admin và CSRF, có nhật ký thao tác chỉ ghi ID/số lượng.

Xóa vĩnh viễn tin thực hiện `delete_one` bản ghi nội dung trong MongoDB. Hệ thống giữ biên nhận không chứa nội dung: ID, nhóm, dấu nhận diện nguồn, hash QID, frame ID và phiên bản thay đổi. Biên nhận chặn gửi lại ngay tại API, kể cả Agent đang ngoại tuyến hoặc thêm lại cùng nhóm Zalo với mã nội bộ mới. Xóa tin cuối cùng không đặt lại lượt khởi tạo 50 tin.

Ngoại lệ do admin yêu cầu: tại **Nhóm theo dõi → Thu lại từ Zalo**, chọn các tin đã xóa vĩnh viễn để PAD tìm lại. Quyền đọc lại được giới hạn theo request ID, nhóm, định danh và phiên bản xóa; chỉ chuyển biên nhận sang `restored` sau khi backend nhận lại tin. Lượt định kỳ vẫn không nhập lại tin đã xóa. Việc thu lại không đặt lại checkpoint hay lấy lại toàn bộ 50 tin. Tin không còn trên Zalo hoặc ngoài giới hạn tải được báo chưa tìm thấy.

Agent managed lấy bản đầy đủ có phân trang, kiểm tra phiên bản nhất quán rồi lưu SQLite trong một transaction. Quyền nhận biên nhận theo các nhóm từng được gán/nguồn được gán cho Collector. Khôi phục thay biên nhận thành `restored`, cho phép nhận lại. Bộ đọc JS lọc nội dung đã xóa trước khi trả về PAD, đồng thời giữ mốc identity để không phá checkpoint; Agent và spool tiếp tục kiểm tra lần nữa.

Agent dọn chọn lọc SQLite (tin, aliases, outbox, spool members, buffer, publications), các JSON/JSONL thuộc `raw/`, `data/spool`, `archive`, `quarantine`, `pad_publish`, `pad`, `pad_runtime`, `exports`, cùng backup SQLite trong `data/backups`. Các tin khác và audit kỹ thuật giữ nguyên. Có kiểm tra đường dẫn, không đi qua symlink/junction, SQLite secure-delete/checkpoint/VACUUM và ghi file nguyên tử; nhật ký hash hỗ trợ phục hồi khi gián đoạn. Spool cũ cũng được lọc trước khi lưu lại. Khi đưa vào thùng rác, các bản local được dọn và MongoDB giữ bản khôi phục.

Agent xác nhận trạng thái dọn với server. Nếu ngoại tuyến, lỗi file hoặc còn backup Mongo dạng nhị phân `.archive.gz` trong thư mục backup Windows, Dashboard báo còn chờ dọn và không tuyên bố đã hoàn tất. Binary backup cần người vận hành xử lý riêng; Agent không xóa toàn bộ backup có dữ liệu khác. Lỗi được thử lại sau 30 giây. Bản xuất đã tải về máy khác, backup bên ngoài thư mục ứng dụng và bản trên Zalo nằm ngoài phạm vi tự động này.

Xóa vĩnh viễn **nhóm** chỉ xóa tài liệu cấu hình nhóm; giữ biên nhận cấu hình tối thiểu để seed khi khởi động không tự tạo nhóm trở lại. Không xóa hay đưa các tin của nhóm vào thùng rác theo.

## Kiểm tra

Chạy test với Mongo local trong database tạm, không ghi hội thoại giả vào database demo:

```powershell
$env:VINAFOOD_RUN_MANAGED_INTEGRATION='1'
.\.venv\Scripts\python.exe -m pytest -q
```

Frontend: `npm.cmd test`, `npm.cmd run build`, `npx.cmd playwright test --config playwright.managed.config.ts` tại `frontend/`. Browser tests dùng API giả lập và Chrome profile riêng. Chúng không thay thế nghiệm thu PAD/Zalo thật.

Khi chuyển sang lịch 2 phút cần restart Agent, rebuild API/web và thay Main của flow PAD một lần theo [MULTI_GROUP_PAD.md](MULTI_GROUP_PAD.md). Sau chuyển đổi, thêm nhóm/thu lại tin không cần dán lại flow. Chỉ vận hành khi đã đăng nhập Zalo đúng tài khoản.
