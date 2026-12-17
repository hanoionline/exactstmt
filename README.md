# ExactStmt.com — Technical Architecture, Directory Map & AI Maintenance Guide (v2.0)

> **Single Source of Truth cho cả chủ sản phẩm và AI Coding Agent.**
> Đọc file này trước khi chỉnh sửa giao diện, thêm ngân hàng pSEO, viết thêm bài `/guides`, chỉnh luật đọc PDF hoặc thay đổi cổng thanh toán.

---

## 1. Tổng quan Hệ thống & Tech Stack

**ExactStmt.com** là nền tảng Micro-SaaS chuẩn Fintech giúp chuyển đổi **Sao kê Ngân hàng PDF → Excel / CSV / QuickBooks / Xero / MISA**, tích hợp **Đối soát Số dư Toán học 100%**, **52+ trang Programmatic SEO Ngân hàng SSR**, **Chuyên mục Hướng dẫn SEO `/guides`**, **Trang Bảo mật `/security`**, và **Thanh toán tự động kép (Lemon Squeezy USD + VietQR VNĐ)**.

* **Thư mục mã nguồn phát triển:** `/Users/sonnt9/Documents/Code/exactstmt`
* **Thư mục chạy Docker Production trên máy:** `/Users/sonnt9/Docker/exactstmt`
* **Container Docker:** `exactstmt` (cổng `0.0.0.0:8000->8000/tcp`)
* **Backend:** Python 3.12, FastAPI (kèm `GZipMiddleware` & Cache/Security headers), Uvicorn, Jinja2 SSR, Pydantic v2
* **PDF Engine v2:** `pdfplumber` geometric table extractor + `pypdf` layout fallback & RAM-only password unlock + **Gemini 2.5 Flash Multimodal OCR** cho bản scan
* **Excel & Kế toán:** `openpyxl` (Excel 3 Sheet có công thức `SUM`/`SUMIF` + Mẫu nhập liệu MISA), CSV UTF-8 BOM, QuickBooks CSV, Xero CSV
* **Database:** SQLite (`data/exactstmt.db`)
* **Auth & Billing:** `bcrypt` + `PyJWT` (`ex_session`), API Key (`ex_live_...`), Order Code (`EX...`), Lemon Squeezy HMAC-SHA256 + VietQR (SePay/PayOS)

---

## 2. Cây Thư mục Đầy đủ & Vai trò Từng File

```text
exactstmt/
├── README.md                          # Tài liệu kiến trúc & sổ tay bảo trì cho AI (file này)
├── Dockerfile                         # Build image Python 3.12 + pdfplumber + pypdf + openpyxl + FastAPI
├── docker-compose.yml                 # Chạy container `exactstmt`, mount ./.env, ./data, ./tmp_uploads
├── requirements.txt                   # Danh sách thư viện Python
├── .env.example                       # Mẫu biến môi trường (copy sang .env khi chạy)
├── .gitignore
├── data/                              # [Runtime] Chứa SQLite DB: exactstmt.db
├── tmp_uploads/                       # [Runtime] Thư mục tạm (tự xóa sau 15 phút)
├── tests/
│   └── test_exactstmt.py              # Bộ kiểm thử End-to-End 7 kịch bản v2.0
└── app/
    ├── __init__.py
    ├── config.py                      # Settings, PLAN_CATALOG (Free/Starter/Pro), ghi/đọc .env
    ├── database.py                    # SQLite 4 bảng: users, guest_usage, conversions, payment_orders
    ├── auth.py                        # JWT cookie `ex_session`, guest key `ex_guest`, Bearer `ex_live_...`
    ├── main.py                        # SSR pages, GZip/Cache headers, REST API, Webhooks, Sitemap/Robots
    ├── data/
    │   ├── __init__.py
    │   ├── seo_banks.json             # 52+ ngân hàng (17 VN + 35 Mỹ/Anh/Châu Âu/Úc/Canada/Sing) cho pSEO
    │   ├── guides.py                  # 6 bài hướng dẫn SEO song ngữ EN/VI cho `/guides` (Topic Cluster)
    │   └── i18n.py                    # Bộ từ điển song ngữ EN/VI + helper quản lý seo_banks.json
    ├── services/
    │   ├── __init__.py
    │   ├── pdf_engine.py              # Hybrid Parser v2: pdfplumber Table -> Text Layout -> Gemini Vision OCR
    │   ├── reconciler.py              # Đối soát liên hoàn Số dư trước + Thu - Chi = Số dư sau
    │   ├── categorizer.py             # Tự động phân loại dòng tiền (EN & VI)
    │   ├── exporter.py                # Xuất 5 định dạng: Excel 3-Sheet, CSV BOM, QuickBooks, Xero, MISA
    │   ├── sample_generator.py        # Tạo PDF sao kê thật (Vietcombank VND & Chase USD) cho nút Dùng thử
    │   ├── billing.py                 # Lemon Squeezy HMAC + VietQR động & SePay/PayOS Webhook (`EX...`)
    │   └── cleanup.py                 # Worker nền tự động xóa dữ liệu sao kê sau 15 phút
    ├── templates/                     # Jinja2 SSR Templates (hreflang, canonical, OG/Twitter, JSON-LD)
    │   ├── base.html                  # Layout Fintech (Plus Jakarta Sans, Inter, JetBrains Mono, Favicon SVG)
    │   ├── home.html                  # Trang chủ `/` & `/vi`: Hero grid, Workbench, 3-Step, Bảng so sánh, Guides
    │   ├── bank_landing.html          # Trang pSEO `/convert/{slug}` + FAQPage Schema + Related Banks
    │   ├── banks_directory.html       # Danh bạ `/banks` lọc nhanh theo tên/quốc gia
    │   ├── guides.html                # Danh sách bài viết SEO `/guides`
    │   ├── guide_detail.html          # Chi tiết bài viết `/guides/{slug}` + Article JSON-LD + CTA
    │   ├── security.html              # Trang cam kết bảo mật Zero-Retention `/security` (Google E-E-A-T)
    │   ├── pricing.html               # Bảng giá USD / VietQR VNĐ + Modal QR tự động polling
    │   ├── login.html                 # Đăng nhập & Đăng ký (`noindex, nofollow`)
    │   ├── dashboard.html             # Cổng người dùng: lịch sử, ví trang, API Key (`noindex, nofollow`)
    │   ├── admin.html                 # Quản trị chủ sở hữu `/admin` (`noindex, nofollow`)
    │   └── partials/
    │       └── workbench.html         # Dropzone + Password Modal + Bảng sửa inline (Swap Dr/Cr, +Row, Copy TSV, 5 Export)
    └── static/
        ├── favicon.svg                # Logo & Favicon vector ExactStmt
        ├── og-card.svg                # Ảnh chia sẻ mạng xã hội OpenGraph / Twitter Card
        ├── css/styles.css             # Fintech Design System (dot-grid hero, comparison table, tabular-nums)
        └── js/workbench.js            # Logic Upload đa file, Password PDF, Inline Edit, Swap Dr/Cr, Copy Table, Purge
```

---

## 3. Toàn bộ 6 Luồng Hoạt động (End-to-End Flows)

### Flow 1: Hybrid PDF Engine v2 → Đối soát Toán học → Workbench Sửa Inline
```mermaid
flowchart TD
    A["User tải 1–12 file PDF (workbench.js)"] --> B["POST /api/convert"]
    B --> C{"PDF khóa mật khẩu?"}
    C -->|"Thiếu/Sai mật khẩu"| C1["422 PASSWORD_REQUIRED / INVALID_PASSWORD -> Modal nhập pass"]
    C -->|"Mở khóa trong RAM"| D["Chạy song song pdfplumber_table_v2 & hybrid_deterministic"]
    D --> E{"So sánh số dòng khớp toán học"}
    E -->|"PDF Scan / text < 60 ký tự"| F["Gemini 2.5 Flash Multimodal OCR (application/pdf)"]
    E -->|"PDF Điện tử"| G["Chọn kết quả có số dòng khớp cao nhất"]
    F --> H["reconciler.reconcile_transactions() + categorizer"]
    G --> H
    H --> I["Trừ Quota (Guest 3 trang/ngày hoặc User Credits) -> Lưu conversions (+15m)"]
    I --> J["Workbench: Sửa ô / Đảo Thu-Chi / Thêm-Xóa dòng / Copy TSV / Xuất 5 định dạng"]
```

### Flow 2: Xuất 5 Định dạng Kế toán (`GET /api/conversions/{id}/export?format=...`)
* `xlsx`: Excel 3 Sheet (`Summary & Cashflow` có công thức `SUM`/`SUMIF`, `Transactions`, `Audit Log`) mang tiêu đề `EXACTSTMT`.
* `csv`: UTF-8 BOM CSV (không lỗi font tiếng Việt trên Excel).
* `quickbooks`: `Date,Description,Credit,Debit`.
* `xero`: `*Date,*Amount,Payee,Description,Reference`.
* `misa`: Mẫu chứng từ ngân hàng MISA (`MISA_TienGuiNganHang`) gợi ý sẵn TK Nợ/Có (`1121`, `5111`, `6417`, `6425`, `6427`, `6428`).

### Flow 3: Kiến trúc SEO Topic Cluster (SSR + hreflang + Schema)
* **Trang công khai (`index, follow`):** `/`, `/vi`, `/banks`, `/guides`, `/guides/{slug}`, `/security`, `/pricing`, `/convert/{slug}` (52+ ngân hàng).
* **Trang nội bộ (`noindex, nofollow`):** `/login`, `/register`, `/dashboard`, `/admin`.
* **Thẻ SEO tự động:** `hreflang` (`en`, `vi`, `x-default`), `canonical`, `og:image` (`/static/og-card.svg`), `SoftwareApplication`, `FAQPage`, `Article` JSON-LD, `GZipMiddleware`, `Cache-Control: public, max-age=86400`, `/sitemap.xml`, `/robots.txt`.

### Flow 4: Auth, Quota & Developer API v1
* Cookie `HttpOnly` `ex_session` (JWT HS256 14 ngày) hoặc Header `Authorization: Bearer ex_live_...` cho `POST /api/v1/convert` (gói Pro).
* Guest Quota: 3 trang/ngày (`guest_usage`); Free: 10 trang/tháng; Starter: 400 trang/tháng + Bulk Merge 12 file; Pro: 2.000 trang/tháng + REST API.

### Flow 5: Thanh toán Tự động Kép
* **Việt Nam (VietQR VNĐ):** `POST /api/billing/vietqr` tạo mã đơn `EXXXXXXXXX` + ảnh QR động → SePay/PayOS gọi `POST /api/webhooks/vietqr` → tự nâng gói & cộng trang.
* **Quốc tế (Lemon Squeezy USD):** `POST /api/billing/lemonsqueezy` tạo đơn `EXXXXXXXXX` → Lemon Squeezy gọi `POST /api/webhooks/lemonsqueezy` (xác thực HMAC-SHA256 `X-Signature`) → tự nâng gói & cộng trang.

### Flow 6: Zero-Retention Privacy (`app/services/cleanup.py`)
* Worker nền chạy mỗi 120 giây tự động xóa `transactions_json` của bản ghi quá 15 phút và xóa file tạm; người dùng có thể bấm **"Xóa ngay"** (`DELETE /api/conversions/{id}`) bất kỳ lúc nào.

---

## 4. Database SQLite (`data/exactstmt.db`)

| Bảng | Vai trò |
| :--- | :--- |
| `users` | Tài khoản (`bcrypt`), gói cước (`free`/`starter`/`pro`), `credits_remaining`, `is_admin`, `api_key` (`ex_live_...`) |
| `guest_usage` | Theo dõi số trang khách vãng lai đã dùng theo ngày `(guest_key, usage_date)` |
| `conversions` | Lưu kết quả chuyển đổi, đối soát, `purged`, `expires_at` (+15 phút) |
| `payment_orders` | Đơn hàng `EXXXXXXXXX`, trạng thái `pending`/`paid`, tự cộng trang khi hoàn tất |

---

## 5. Sổ tay Bảo trì & Mở rộng cho AI

| Nhu cầu sửa đổi | File đích |
| :--- | :--- |
| Thêm ngân hàng pSEO mới | `app/data/seo_banks.json` hoặc `/admin` → Tự cập nhật `/convert/*` & `/sitemap.xml` |
| Viết thêm bài blog SEO | `app/data/guides.py` (`SEO_GUIDES`) → Tự cập nhật `/guides/*` & `/sitemap.xml` |
| Tinh chỉnh parser cho 1 ngân hàng thật | `app/services/pdf_engine.py` (`BANK_FINGERPRINTS`, `_parse_rows_from_tables`, `_parse_rows_from_text_lines`) |
| Thêm danh mục Thu/Chi & định khoản MISA | `app/services/categorizer.py` & `app/services/exporter.py` (`MISA_ACCOUNT_MAP`) |
| Đổi giá gói cước / hạn mức trang | `app/config.py` (`PLAN_CATALOG`) & `.env` |
| Sửa giao diện / text song ngữ | `app/static/css/styles.css`, `app/data/i18n.py`, `app/templates/*.html` |

---

## 6. Quy trình Test & Triển khai Docker chuẩn

* Tài khoản Admin mặc định lần đầu: `admin@exactstmt.com` / `Admin@ExactStmt2026` *(đổi trong `.env` trước khi public)*.

```bash
# 1. Kiểm tra cú pháp & chạy toàn bộ 7 bộ test tự động
node --check /Users/sonnt9/Documents/Code/exactstmt/app/static/js/workbench.js
python3 -m py_compile /Users/sonnt9/Documents/Code/exactstmt/app/*.py /Users/sonnt9/Documents/Code/exactstmt/app/services/*.py /Users/sonnt9/Documents/Code/exactstmt/app/data/*.py
PYTHONPATH=/Users/sonnt9/Documents/Code/exactstmt python3 /Users/sonnt9/Documents/Code/exactstmt/tests/test_exactstmt.py

# 2. Đồng bộ sang thư mục Docker production
rsync -av --exclude .env --exclude data --exclude tmp_uploads --exclude __pycache__ \
  /Users/sonnt9/Documents/Code/exactstmt/ /Users/sonnt9/Docker/exactstmt/

# 3. Rebuild & khởi động container Docker
docker compose -f /Users/sonnt9/Docker/exactstmt/docker-compose.yml up -d --build

# 4. Kiểm tra sống
curl -s http://127.0.0.1:8000/api/health
```
