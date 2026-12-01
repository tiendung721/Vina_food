# Kiến trúc thu thập tin nhắn

Nguồn là DOM hiển thị của Zalo Web, chỉ trong nhóm PWS được phép. PAD chạy JS do Agent helper chuẩn bị, thao tác search/click/scroll và đọc kết quả. Helper chỉ điều phối phase và ghi raw atomic; không dùng API nội bộ của Zalo.

Spool -> transaction SQLite -> outbox -> FastAPI -> MongoDB -> Dashboard.

PAD và Agent mạng là hai tiến trình độc lập. Khi mạng hỏng, PAD vẫn có thể ghi spool; Agent giữ pending để gửi lại. Khi PAD dừng, Agent vẫn gửi được dữ liệu đã lưu.

## Tính bền vững

SQLite WAL, foreign keys, synchronous FULL; raw chỉ được archive sau commit. File replay có file ID và hash để phân biệt replay với nội dung thay đổi.

Outbox claim dùng transaction BEGIN IMMEDIATE và lease 180 giây. Lock OS bảo đảm các lệnh Agent ghi cùng database không chạy chồng nhau. Sau crash, lease hết hạn được claim lại; UUID không thay đổi.

MongoDB dùng unique indexes và w:1/j:true. accepted chỉ sau ghi thành công. duplicate yêu cầu cùng group/identity và nội dung phù hợp. Alias conflict và nội dung thay đổi không bị merge.

## Hợp đồng

shared/models.py sinh JSON schemas qua scripts/generate_contracts.py. Spool/heartbeat/envelope dùng schema_version=1. Version phần mềm/tài liệu 2.0 là version phạm vi, không phải version JSON schema.

Spool cho phép validate item riêng trong Agent; contract JSON schema mô tả snapshot hoàn toàn hợp lệ. Ingest envelope kiểm tra trước, message kiểm tra riêng từng item để trả partial ACK.

## Dữ liệu hiển thị

Dashboard đọc dữ liệu Mongo đã lưu, poll 10 giây khi trang active. Request cũ bị abort và response cũ bị bỏ qua khi đổi trang/bộ lọc. Nội dung được render như text.

Thời gian server nhận là received_at. sent_at_candidate lấy từ identity DOM ứng viên; không được hiển thị như ngày gửi đã xác minh. Các thời điểm được lưu UTC và hiển thị Asia/Ho_Chi_Minh.

## Giới hạn nguồn

DOM có thể virtualize, UI thay đổi, logout hoặc không cung cấp người gửi. Thu thập lịch sử/backfill và catchup đều có giới hạn; khoảng trống không thể phục hồi được ghi possible_gap. Quy trình kiểm thử thật nằm trong PAD_TEST.md.
