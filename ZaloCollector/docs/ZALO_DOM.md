# Tình trạng DOM Zalo

Ngày cập nhật: 26/11/2026. PAD package phát hiện: 11.2611.191.0. Chưa xác minh DOM của tab Zalo thật trong phiên triển khai này.

| Thành phần | Căn cứ | Tình trạng |
|---|---|---|
| Frame/text/sender/quote/media | Quan sát trong đặc tả gốc, có fixture tự tạo kiểm tra extractor | OBSERVED + FIXTURE_TESTED |
| Full frame ID và timestamp ứng viên | Giữ suffix, regex và null/unknown khi không hợp lệ | FIXTURE_TESTED, REAL_NOT_VERIFIED |
| qid ổn định/unique qua reload | Chưa có toàn chuỗi so sánh thực tế | REAL_NOT_VERIFIED |
| Search/input/result/type group | Chưa có selector hiện hành | BLOCKED_REAL_PAD |
| Header/chat root/scroll root | Chưa có selector hiện hành | BLOCKED_REAL_PAD |
| Paste/import Robin | Package được phát hiện, không có Designer automation trong phiên | UNVERIFIED_ON_PAD |

## Cập nhật 01/12/2026

Ảnh DevTools do người vận hành cung cấp cho thấy ô tìm kiếm `#contact-search-input`, vùng kết quả `#searchResultList`, dòng nhóm có ID bắt đầu bằng `group-item-`, tên kết quả `.conv-item-title__name`, avatar nhóm `.avatar-multi`, tiêu đề nhóm `#header .header-title` và vùng chat `#chatViewContainer`. ID số của dòng nhóm không được dùng nguyên vì thay đổi theo nhóm. Các selector này đã được thêm vào `selectors.json` để thử tự mở nhóm và kiểm tra tiêu đề. Đây là bằng chứng DOM qua ảnh, chưa phải kết quả chạy PAD tự động.

`verified` vẫn là `false` vì selector cuộn và phần thu tin thật chưa được kiểm chứng. Tìm nhóm và xác nhận tên nhóm được phép chạy; bước cuộn/đọc tin vẫn trả `SELECTORS_UNVERIFIED` cho đến khi kiểm thử PAD và DOM hoàn tất.

## Cập nhật 02/12/2026

DevTools trong cửa sổ Chrome do PAD điều khiển trả về hai phần tử `#searchResultList`: phần tử đầu có 0 dòng `group-item-`, phần tử thứ hai có 1 dòng. Cả hai đều có `getClientRects().length > 0`, nên không thể chọn theo trạng thái hiển thị. Bước tìm nhóm nay duyệt cả hai vùng, chỉ bấm khi có đúng một dòng có tên nhóm khớp hoàn toàn và dấu hiệu avatar nhóm. Nếu có nhiều dòng khớp thì dừng `GROUP_AMBIGUOUS`. Chưa có lần chạy PAD thật sau thay đổi này.

Lần chạy PAD tiếp theo trả `GROUP_AMBIGUOUS`; chưa phân biệt được trường hợp nhiều dòng cùng tên với trường hợp thiếu dấu hiệu avatar. Mã hiện dùng tiền tố ID `group-item-` đã quan sát trong DevTools làm dấu hiệu nhóm. Nếu hai vùng chứa hai bản sao cùng ID, coi là cùng một nhóm; nếu ID khác nhau dù tên giống nhau, vẫn dừng `GROUP_AMBIGUOUS`. Cần kiểm chứng bằng PAD thật sau lần sửa này.

probe.js chỉ mô tả cấu trúc input/header; không dump toàn bộ chat, input value hoặc dữ liệu phiên.

Ảnh Console từ Chrome do PAD mở ngày 02/12/2026 cho thấy `#chatViewContainer` có 15 phần tử `[data-component="message-content-view"]`, 12 phần tử `[data-component="message-text-content"]` và một vùng `.transform-gpu` có `clientHeight=170`, `scrollHeight=2619`, `overflowY` là `auto` hoặc `scroll`. Selector cuộn được đặt là `#chatViewContainer .transform-gpu`; bước cuộn yêu cầu đúng một ứng viên thuộc khung chat, có chiều cao dương, CSS cho phép cuộn và chứa frame tin nhắn. `verified=true` đã được kiểm chứng bằng lần PAD thật bên dưới; nếu DOM khác, bước cuộn dừng `DOM_CHANGED`.

Lần PAD thật ngày 02/12/2026 đã xác nhận nhóm, cuộn lịch sử, ghi snapshot vào `data/spool/` và chuyển sang `POLL` không lỗi. Báo cáo backfill: 12 tin chữ, 2 lượt cuộn, lý do `NO_NEW_VISIBLE_TEXT`. Kết quả này chứng minh selector hoạt động trên phiên hiện tại; chưa chứng minh đã lấy hết lịch sử nhóm.

core.js là nguồn chung. scripts/build_pad.py sinh các file JS standalone; Agent prepare-pad sinh runtime từ cùng nguồn/config. Chỉ thay source hoặc selectors rồi generate lại, không sửa tay bản sinh.

Khi khảo sát thật, ghi thêm ngày, phiên bản Chrome/Designer, primary/fallback selector, bằng chứng đã che thông tin và test bắt đầu từ Welcome/nhóm khác/trùng tên/logout. Không thay trạng thái bảng này thành verified chỉ vì unit test đã pass.
