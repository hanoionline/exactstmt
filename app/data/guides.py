from __future__ import annotations

from typing import Any

SEO_GUIDES: list[dict[str, Any]] = [
    {
        "slug": "why-smallpdf-breaks-bank-statements",
        "lang_primary": "en",
        "published": "2026-12-01",
        "read_minutes": 4,
        "related_bank": "chase",
        "title_en": "Why Smallpdf & iLovePDF Break Bank Statement Tables (And How to Fix It)",
        "title_vi": "Tại sao Smallpdf & iLovePDF làm vỡ bảng sao kê ngân hàng (Và cách xử lý trong 3 giây)",
        "summary_en": "Generic PDF-to-Excel tools treat bank statements like ordinary documents — splitting multi-line descriptions into broken rows and scrambling debit/credit columns.",
        "summary_vi": "Các công cụ chuyển PDF chung chung tách nội dung chuyển khoản dài thành nhiều dòng rời rạc, làm lệch cột Thu/Chi và sai số dư khi làm sổ kế toán.",
        "sections_en": [
            (
                "The 3 Hidden Bugs in Generic PDF Converters",
                "1) Multi-line descriptions get split into orphan Excel rows with blank dates. 2) Page headers and footers repeat every 30 rows, breaking SUM formulas. 3) No mathematical verification — a single misread digit silently corrupts your reconciliation.",
            ),
            (
                "How Purpose-Built Financial Parsers Solve This",
                "ExactStmt uses a 3-layer financial pipeline: geometric table extraction, multi-line description stitching, and automated row-by-row balance verification (Previous Balance + Credit - Debit = Current Balance). Every verified row receives a green checkmark while any OCR discrepancy is flagged instantly.",
            ),
            (
                "Export Straight to Your Accounting Stack",
                "Instead of spending 45 minutes cleaning columns manually, export directly to a 3-sheet Excel workbook with live SUM/SUMIF formulas, QuickBooks Online CSV, Xero CSV, or Vietnamese MISA templates.",
            ),
        ],
        "sections_vi": [
            (
                "3 lỗi kinh điển khi dùng tool chuyển PDF thông thường cho sao kê",
                "1) Diễn giải chuyển khoản dài bị ngắt xuống 2–3 dòng trống ngày, không lọc được bằng Excel. 2) Tiêu đề trang và số trang bị chèn lẫn vào giữa bảng làm hỏng công thức SUM. 3) Không có cơ chế kiểm tra khớp số dư nên lệch 1 con số cũng rất khó phát hiện.",
            ),
            (
                "Cách ExactStmt giải quyết triệt để trong 3 giây",
                "Hệ thống kết hợp đọc bảng hình học pdfplumber, thuật toán tự gộp dòng diễn giải và đối soát toán học từng dòng (Số dư trước + Thu - Chi = Số dư sau). Dòng nào khớp báo xanh 100%, dòng nào lệch do bản scan mờ sẽ được bôi vàng để sửa ngay trên trình duyệt.",
            ),
            (
                "Xuất thẳng định dạng chuẩn Kế toán",
                "Tải ngay file Excel 3 sheet có sẵn công thức SUM/SUMIF, CSV UTF-8 không lỗi font tiếng Việt, mẫu nhập liệu MISA, QuickBooks hoặc Xero mà không cần định dạng lại.",
            ),
        ],
    },
    {
        "slug": "convert-vietcombank-techcombank-pdf-to-misa",
        "lang_primary": "vi",
        "published": "2026-12-03",
        "read_minutes": 5,
        "related_bank": "vietcombank",
        "title_en": "How to Convert Vietcombank & Techcombank PDF Statements to Excel & MISA",
        "title_vi": "Hướng dẫn chuyển sao kê PDF Vietcombank, Techcombank sang Excel & nhập MISA trong 3 giây",
        "summary_en": "Step-by-step guide for Vietnamese accountants to convert VCB Digibank, Techcombank, and MB Bank PDF statements into clean UTF-8 Excel and MISA vouchers.",
        "summary_vi": "Hướng dẫn chi tiết cho kế toán doanh nghiệp và kế toán dịch vụ chuyển đổi sao kê PDF Vietcombank, Techcombank, MB Bank sang Excel sạch đẹp và mẫu chứng từ tiền gửi MISA.",
        "sections_en": [
            (
                "Why Vietnamese Bank Statements Break Global Tools",
                "Vietnamese banks format thousands with dots (15.500.000), include accented UTF-8 transfer memos spanning 3-4 lines, and often password-protect emailed statements.",
            ),
            (
                "3-Step Workflow to Ready-to-Import MISA Vouchers",
                "1) Upload your Vietcombank, Techcombank, or MB Bank PDF (enter PDF password if encrypted). 2) Review the 100% mathematically verified ledger and auto-suggested debit/credit accounts (TK 1121, 5111, 6425, 6427). 3) Click 'MISA (.xlsx)' to download a clean bank voucher workbook.",
            ),
        ],
        "sections_vi": [
            (
                "Vì sao sao kê ngân hàng Việt Nam hay bị lỗi khi dùng web nước ngoài?",
                "Sao kê Vietcombank, Techcombank, BIDV, MB Bank dùng dấu chấm phân cách hàng nghìn (15.500.000), nội dung tiếng Việt có dấu kéo dài 3–4 dòng và thường có mật khẩu bảo vệ file PDF gửi qua email.",
            ),
            (
                "Quy trình 3 bước ra file nhập MISA chuẩn chỉnh",
                "Bước 1: Kéo thả file sao kê PDF vào ExactStmt (hệ thống hỗ trợ mở khóa mật khẩu trong RAM không lưu lại). Bước 2: Kiểm tra huy hiệu 'Khớp số dư 100%' và sửa nhanh nếu cần. Bước 3: Bấm nút 'MISA (.xlsx)' để tải file chứng từ tiền gửi ngân hàng đã gợi ý sẵn TK Nợ / TK Có (1121, 5111, 6417, 6425, 6427).",
            ),
        ],
    },
    {
        "slug": "merge-12-months-bank-statements-excel",
        "lang_primary": "en",
        "published": "2026-12-05",
        "read_minutes": 4,
        "related_bank": "bank-of-america",
        "title_en": "How to Merge 12 Months of PDF Bank Statements into One Reconciled Excel File",
        "title_vi": "Cách gộp 12 tháng sao kê PDF thành 1 file Excel duy nhất có tổng hợp dòng tiền",
        "summary_en": "Stop copying and pasting twelve separate monthly spreadsheets for year-end tax prep or loan underwriting. Merge an entire fiscal year in one upload.",
        "summary_vi": "Không còn cảnh copy-paste 12 file sao kê riêng lẻ dịp quyết toán thuế cuối năm hay làm hồ sơ vay vốn. Gộp trọn cả năm chỉ trong 1 lần tải lên.",
        "sections_en": [
            (
                "Why Year-End Bookkeeping Takes So Long",
                "When clients send 12 individual monthly PDFs at tax season, manually converting and stitching them together introduces duplicate headers and month-boundary balance breaks.",
            ),
            (
                "Continuous Cross-Month Reconciliation",
                "ExactStmt Bulk Merge lets you select all 12 monthly PDFs simultaneously, sorts transactions chronologically, verifies closing-to-opening continuity across months, and outputs a unified 3-sheet Excel report with automated SUMIF category totals.",
            ),
        ],
        "sections_vi": [
            (
                "Nỗi ám ảnh mùa quyết toán thuế & thẩm định vay vốn",
                "Mỗi dịp cuối năm tài chính hoặc làm hồ sơ vay ngân hàng/visa, việc xử lý 12 file sao kê PDF rời rạc rồi ghép tay dễ gây lặp tiêu đề, sai thứ tự ngày và lệch số dư nối giữa các tháng.",
            ),
            (
                "Gộp đa file & đối soát liên tục xuyên suốt 12 tháng",
                "Tính năng Bulk Merge trên ExactStmt cho phép kéo thả cùng lúc 12 file PDF, tự sắp xếp theo đúng trình tự thời gian, kiểm tra số dư cuối tháng trước khớp đầu tháng sau và xuất ra 1 file Excel tổng hợp cả năm.",
            ),
        ],
    },
    {
        "slug": "unlock-password-protected-bank-statement-pdf",
        "lang_primary": "en",
        "published": "2026-12-06",
        "read_minutes": 3,
        "related_bank": "vpbank",
        "title_en": "How to Safely Convert Password-Protected Bank Statement PDFs to Excel",
        "title_vi": "Cách chuyển sao kê ngân hàng PDF có mật khẩu sang Excel an toàn tuyệt đối",
        "summary_en": "Many banks encrypt emailed PDF statements using your date of birth or ID number. Learn how to convert encrypted statements without exposing sensitive financial data.",
        "summary_vi": "Nhiều ngân hàng (Techcombank, VPBank, Shinhan, HSBC, DBS...) đặt mật khẩu cho sao kê gửi qua email. Xem cách giải mã an toàn trong RAM không lưu lại mật khẩu.",
        "sections_en": [
            (
                "Zero-Retention In-Memory Decryption",
                "Never upload encrypted bank statements to sketchy free PDF unlockers that keep permanent copies. ExactStmt prompts for your PDF password only when encryption is detected, unlocks pages strictly in volatile memory, never stores your password, and auto-purges all extracted data within 15 minutes.",
            ),
        ],
        "sections_vi": [
            (
                "Giải mã trong RAM & Tự xóa sau 15 phút",
                "Tuyệt đối không gửi sao kê có mật khẩu lên các trang phá khóa PDF miễn phí không rõ nguồn gốc. ExactStmt chỉ mở khóa tạm trong bộ nhớ RAM, không bao giờ lưu mật khẩu và tự động xóa sạch dữ liệu sau 15 phút (hoặc bấm nút Xóa ngay lập tức).",
            ),
        ],
    },
    {
        "slug": "import-pdf-bank-statement-into-quickbooks-xero",
        "lang_primary": "en",
        "published": "2026-12-08",
        "read_minutes": 4,
        "related_bank": "hsbc",
        "title_en": "Convert Any PDF Bank Statement to QuickBooks Online & Xero CSV Format",
        "title_vi": "Hướng dẫn chuyển sao kê PDF sang định dạng chuẩn QuickBooks Online & Xero CSV",
        "summary_en": "Avoid QuickBooks 'Invalid CSV column' errors. Export exact 4-column QuickBooks CSV and 5-column Xero Bank Feed CSV files directly from any bank PDF.",
        "summary_vi": "Tránh lỗi sai định dạng cột khi import vào QuickBooks Online và Xero. Xuất thẳng file CSV đúng chuẩn cột bắt buộc từ bất kỳ sao kê PDF nào.",
        "sections_en": [
            (
                "Exact Column Schemas Required by QuickBooks & Xero",
                "QuickBooks Online requires clean Date, Description, Credit, Debit columns without currency symbols or thousands commas inside amounts. Xero expects *Date, *Amount (signed), Payee, Description, Reference. ExactStmt formats both automatically with one click.",
            ),
        ],
        "sections_vi": [
            (
                "Cấu trúc cột bắt buộc của QuickBooks và Xero",
                "QuickBooks Online yêu cầu chuẩn 4 cột Date, Description, Credit, Debit sạch ký tự tiền tệ; Xero yêu cầu 5 cột *Date, *Amount (dương/âm), Payee, Description, Reference. ExactStmt tự động chuẩn hóa và xuất đúng định dạng chỉ bằng 1 cú click.",
            ),
        ],
    },
    {
        "slug": "excel-power-query-vs-ai-bank-statement-converter",
        "lang_primary": "en",
        "published": "2026-12-09",
        "read_minutes": 5,
        "related_bank": "dbs",
        "title_en": "Excel Power Query vs Automated Bank Statement Converters: Accuracy & Speed Test",
        "title_vi": "So sánh Excel Power Query với công cụ chuyển sao kê AI: Tốc độ & Độ chính xác thực tế",
        "summary_en": "When is Excel's built-in Power Query enough, and when does a dedicated hybrid balance-verified converter save hours of accounting work?",
        "summary_vi": "Khi nào dùng tính năng Get Data (Power Query) có sẵn trong Excel là đủ, và khi nào công cụ chuyên dụng có AI OCR & đối soát số dư tiết kiệm hàng giờ làm việc?",
        "sections_en": [
            (
                "Where Excel Power Query Works vs Where It Fails",
                "Excel Power Query works decently on simple single-page digital PDFs, but fails completely on scanned/photographed bank statements, password-protected PDFs, multi-page header drift, and provides zero balance-continuity verification.",
            ),
            (
                "The Hybrid Advantage",
                "ExactStmt combines deterministic sub-second table parsing for digital PDFs with Gemini Vision OCR for scanned statements — plus mathematical row-by-row balance verification on every export.",
            ),
        ],
        "sections_vi": [
            (
                "Điểm mạnh và giới hạn của Excel Power Query",
                "Power Query có sẵn trong Excel 365 xử lý ổn các file PDF văn bản đơn giản 1–2 trang, nhưng bó tay hoàn toàn với bản scan đóng dấu ngân hàng, file có mật khẩu, sao kê nhiều trang bị lệch cột và không có chức năng tự đối soát số dư.",
            ),
            (
                "Lợi thế của bộ xử lý lai Hybrid + AI OCR",
                "ExactStmt kết hợp tốc độ < 1 giây của bộ đọc bảng hình học với AI Vision OCR cho bản scan, kèm kiểm tra khớp số dư toán học từng dòng giúp kế toán yên tâm tuyệt đối.",
            ),
        ],
    },
]


def list_guides() -> list[dict[str, Any]]:
    return SEO_GUIDES


def get_guide(slug: str) -> dict[str, Any] | None:
    clean = slug.strip().lower()
    for g in SEO_GUIDES:
        if g["slug"] == clean:
            return g
    return None
