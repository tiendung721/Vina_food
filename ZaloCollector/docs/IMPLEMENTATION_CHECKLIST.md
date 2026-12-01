# Tiến độ triển khai

| Mốc | Trạng thái | Bằng chứng |
|---|---|---|
| M0 kiểm tra repo, môi trường, contracts, quyết định | Hoàn thành phần local | Không có Git repo; giữ nguyên raw/audit; shared models + schemas |
| M1 JS/group opener/history/PAD | Code và fixture hoàn thành; gate thật bị chặn | core.js, named scripts, candidate Robin, PAD_SETUP/PAD_TEST |
| M2 Agent/SQLite/outbox/CLI | Hoàn thành các luồng chính | Unit tests, Agent root 6 ACK, restart/network simulation |
| M3 API/Mongo/auth | Hoàn thành các luồng chính | Docker healthy và HTTP integration |
| M4 Dashboard | Hoàn thành các luồng chính | Production build và Chrome browser test |
| M5 synthetic E2E/Docker | PASS | TEST_REPORT, smoke script |
| M6 Zalo/PAD thật | BLOCKED | Selector/Designer chưa được xác minh |
| M7 tài liệu/backup/production config | Tài liệu/config và backup test có; deploy thật NOT_RUN | Ubuntu/Operations/restore docs, prod config --quiet |

Các trường hợp chưa chạy được liệt kê riêng trong TEST_REPORT.md. Không có nhãn/phân loại/AI được triển khai.
