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

selectors.json mặc định verified=false và các selector UI thiếu là null. probe.js chỉ mô tả cấu trúc input/header; không dump toàn bộ chat, input value hoặc dữ liệu phiên.

core.js là nguồn chung. scripts/build_pad.py sinh các file JS standalone; Agent prepare-pad sinh runtime từ cùng nguồn/config. Chỉ thay source hoặc selectors rồi generate lại, không sửa tay bản sinh.

Khi khảo sát thật, ghi thêm ngày, phiên bản Chrome/Designer, primary/fallback selector, bằng chứng đã che thông tin và test bắt đầu từ Welcome/nhóm khác/trùng tên/logout. Không thay trạng thái bảng này thành verified chỉ vì unit test đã pass.
