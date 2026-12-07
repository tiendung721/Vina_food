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

## Cập nhật 01/12/2026

Người vận hành cung cấp ảnh DevTools của ô tìm kiếm, kết quả nhóm và tiêu đề nhóm đang mở. Selector mở nhóm đã được cấu hình và có fixture kiểm tra. Sau khi mở nhóm, flow dự kiến dừng với `SELECTORS_UNVERIFIED` ở bước cuộn vì selector thu thập vẫn chưa được kiểm chứng.

Lần chạy PAD sau thay đổi đã nhập tên nhóm và hiển thị đúng dòng kết quả, nhưng chưa mở nhóm. Trong lúc chạy, `state.json` ghi `SEARCH` sau 11 lần và Designer tô sáng action Run JavaScript function on web page. Sau đó trạng thái kết thúc tại `GROUP_NOT_FOUND` sau 15 lần: action JS vẫn trả về, nên giả thuyết click làm treo action chưa được xác nhận. Lần chạy tiếp theo dùng callback click sau 2,5 giây và ưu tiên kiểm tra kết quả nhóm đã hiển thị trước khi so khớp giá trị ô tìm kiếm. `state.json` sẽ ghi `last_search_reason` và `search_candidates` để phân biệt nguyên nhân nếu vẫn không mở được nhóm. Chưa có kiểm chứng PAD thật cho bản này.

## Cập nhật 02/12/2026

Lần chạy PAD sau đó vẫn ghi `RESULTS_MISSING`. Người vận hành kiểm tra trong chính Chrome do PAD mở: `document.querySelectorAll('#searchResultList').length` trả 2; vùng đầu có 0 dòng nhóm, vùng thứ hai có 1 dòng nhóm, cả hai báo `visible: true`. `core.js` trước đó dùng `one(s.searchResults)` nên coi hai vùng là không tìm thấy. Đã sửa bước tìm nhóm để duyệt cả hai vùng và chỉ bấm khi đúng một dòng nhóm khớp tên. Bài kiểm tra DOM giả lập trường hợp trùng ID; kết quả PAD thật cần ghi sau lần Run tiếp theo.

Lần Run PAD kế tiếp dừng `GROUP_AMBIGUOUS` sau khi nhập tên tìm kiếm. Chưa có dữ liệu phân biệt nhiều dòng trùng tên hay thiếu `.avatar-multi`. Mã đã được điều chỉnh để xem hai dòng có cùng ID `group-item-...` là một nhóm và dùng chính tiền tố ID này để xác nhận dòng nhóm; khác ID cùng tên vẫn dừng. Fixture kiểm tra cả hai trường hợp. Cần thử lại trên PAD thật.

Lần PAD sau cùng đã tự mở và xác nhận đúng nhóm, rồi dừng `SELECTORS_UNVERIFIED` ở phase `BEGIN`; `sequence=0`, chưa lưu tin. Người vận hành chạy probe cấu trúc trên chính Chrome do PAD mở: 15 frame, 12 text node và một `.transform-gpu` có nội dung dài hơn viewport, CSS `overflowY` auto/scroll. Đã cấu hình selector cuộn, bật gate thu tin và thêm guard duy nhất trong khung chat; fixture DOM và pytest đạt. Chưa có lần PAD thật sau thay đổi này, nên chưa ghi PASS cho thu tin/backfill.

Lần PAD thật sau thay đổi: `run_id=253a8584-22fd-4679-a4d1-8b836b603b90` đã mở đúng nhóm, cuộn lịch sử, tạo `data/pad/backfill_report.json`, ghi snapshot vào `data/spool/` và chuyển sang `POLL` với `stop=false`, `error_code=null`, `group_verified=true`. Báo cáo backfill có `count=12`, `scrolls=2`, `reason=NO_NEW_VISIBLE_TEXT`; `sequence=4` khi kiểm tra. PASS cho điều hướng, selector cuộn/đọc tin và ghi spool trong phiên này. Chưa kết luận đã lấy đủ 50 tin hoặc toàn bộ lịch sử; các test trùng tên/logout/restart/chạy dài vẫn chưa được nghiệm thu.
