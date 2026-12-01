# Kiểm thử PAD thật

Ngày lập: 26/11/2026. Package phát hiện: Microsoft.PowerAutomateDesktop 11.2611.191.0.

| Test | Trạng thái hiện tại | Cần thực hiện |
|---|---|---|
| Paste/import Robin | BLOCKED | Mở Designer, paste, lưu hoặc ghi chính xác lỗi action/enum |
| Từ Welcome tự mở PWS | BLOCKED | Capture selector, xác minh một kết quả nhóm đúng tên, bấm Run |
| Từ nhóm khác | BLOCKED | Không xuất dữ liệu nhóm khác trước khi mở PWS |
| Trùng tên/không tìm thấy/logout | BLOCKED | Dừng có mã lỗi; không ghi nội dung ngoài scope |
| Backfill 20–50 text | BLOCKED | Đối chiếu đủ mẫu qua virtualized DOM, đọc backfill_report |
| Tin mới -> Dashboard | BLOCKED | Trace event_id, đối chiếu nội dung và thời gian có bằng chứng |
| F5/chuyển nhóm/mất mạng | BLOCKED | Kiểm tra revalidation, catchup, outbox và chống trùng |
| Chạy 30 phút, restart | NOT_RUN | Đo lỗi/gap/duplicate thực tế |
| Lock/RDP/reboot/unattended | NOT_RUN | Cần môi trường và license phù hợp |

Lý do: phiên làm việc hiện tại không có công cụ thao tác PAD Designer hoặc DOM tab Chrome đã đăng nhập. Selectors UI mở nhóm/header/scroll chưa có bằng chứng hiện hành. Các unit test DOM dùng fixture không thay thế các test trên.

## Cập nhật 27/11/2026

Người vận hành xác nhận PAD Designer đã nhận toàn bộ action trong Zalo_Text_Collector_NO_SCRIPTS.robin.txt khi dán vào Main. Đây là PASS riêng cho việc dán scaffold không có PowerShell. Bản action text đầy đủ chứa Run PowerShell script không dán được nguyên khối; ba action PowerShell vẫn cần thêm bằng UI theo PAD_COPY_STEPS.md. Chưa chạy flow hoàn chỉnh, chưa xác minh selector Zalo thật, nên PAD-01 đầy đủ và các gate thu tin thật vẫn BLOCKED.
