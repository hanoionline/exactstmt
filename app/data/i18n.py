from __future__ import annotations

import json
from pathlib import Path
from typing import Any

BANKS_JSON_PATH = Path(__file__).resolve().parent / "seo_banks.json"


def load_seo_banks() -> list[dict[str, Any]]:
    return json.loads(BANKS_JSON_PATH.read_text(encoding="utf-8"))


def get_seo_bank(slug: str) -> dict[str, Any] | None:
    clean = slug.strip().lower()
    for b in load_seo_banks():
        if b["slug"] == clean:
            return b
    return None


def add_seo_bank(bank: dict[str, Any]) -> list[dict[str, Any]]:
    banks = load_seo_banks()
    slug = bank["slug"].strip().lower()
    banks = [b for b in banks if b["slug"] != slug]
    bank["slug"] = slug
    banks.append(bank)
    BANKS_JSON_PATH.write_text(json.dumps(banks, ensure_ascii=False, indent=2), encoding="utf-8")
    return banks


TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "lang": "en",
        "nav_converter": "Converter",
        "nav_banks": "Banks",
        "nav_guides": "Guides",
        "nav_security": "Security",
        "nav_pricing": "Pricing",
        "nav_dashboard": "Dashboard",
        "nav_admin": "Admin",
        "nav_login": "Sign In",
        "nav_register": "Start Free",
        "nav_logout": "Sign Out",
        "hero_badge": "100% Mathematically Balance-Verified • Zero Data Retention",
        "hero_title": "Convert PDF Bank Statements to Reconciled Excel in Seconds",
        "hero_sub": "Built for accountants, bookkeepers, and business owners. Extract transactions from digital or scanned bank PDFs, verify every running balance automatically, merge 12 months in one click, and export to Excel, QuickBooks, Xero, or MISA.",
        "drop_title": "Drop PDF Bank Statements here (Single or Bulk up to 12 files)",
        "drop_sub": "Password-protected & scanned PDFs supported • Auto-deleted in 15 minutes",
        "drop_btn": "Select PDF Files",
        "try_sample_chase": "Try Sample: Chase Business (USD)",
        "try_sample_vcb": "Try Sample: Vietcombank (VND)",
        "quota_guest": "Free guest limit: 3 pages/day — no signup required",
        "trust_1": "Auto Balance Check",
        "trust_2": "15-Min Auto-Purge",
        "trust_3": "1,000+ Bank Formats",
        "trust_4": "Excel / QBO / Xero / MISA",
        "feat_title": "Why Accounting Teams Switch to ExactStmt",
        "pricing_title": "Simple, Transparent Page-Based Pricing",
        "pricing_sub": "Start free with zero credit card required. Upgrade automatically via Card/PayPal (USD) or instant VietQR (VND).",
        "footer_privacy": "Security Guarantee: Uploaded PDFs are processed in memory and automatically purged after 15 minutes.",
    },
    "vi": {
        "lang": "vi",
        "nav_converter": "Chuyển đổi",
        "nav_banks": "Ngân hàng",
        "nav_guides": "Hướng dẫn",
        "nav_security": "Bảo mật",
        "nav_pricing": "Bảng giá",
        "nav_dashboard": "Tài khoản",
        "nav_admin": "Quản trị",
        "nav_login": "Đăng nhập",
        "nav_register": "Dùng miễn phí",
        "nav_logout": "Đăng xuất",
        "hero_badge": "Đối soát khớp số dư 100% toán học • Tự xóa file sau 15 phút",
        "hero_title": "Chuyển Sao Kê Ngân Hàng PDF sang Excel Chuẩn Kế Toán Trong 3 Giây",
        "hero_sub": "Dành cho kế toán, chủ doanh nghiệp và hộ kinh doanh. Tự động bóc tách sao kê ngân hàng Việt Nam & Quốc tế, kiểm tra khớp số dư từng dòng, gộp 12 tháng thành 1 file và xuất Excel, MISA, QuickBooks, Xero.",
        "drop_title": "Kéo thả file Sao kê PDF vào đây (1 file hoặc gộp nhiều tháng cùng lúc)",
        "drop_sub": "Hỗ trợ PDF khóa mật khẩu & PDF scan • Tự động xóa dữ liệu sau 15 phút",
        "drop_btn": "Chọn file PDF từ máy",
        "try_sample_vcb": "Thử Sao kê mẫu: Vietcombank (VNĐ)",
        "try_sample_chase": "Thử Sao kê mẫu: Chase Business (USD)",
        "quota_guest": "Dùng thử miễn phí 3 trang/ngày — không cần đăng ký tài khoản",
        "trust_1": "Khớp số dư 100%",
        "trust_2": "Tự xóa sau 15 phút",
        "trust_3": "Chuẩn ngân hàng VN & Quốc tế",
        "trust_4": "Xuất Excel / MISA / QuickBooks",
        "feat_title": "Vì sao Kế toán & Doanh nghiệp chọn ExactStmt",
        "pricing_title": "Bảng giá minh bạch tính theo số trang sao kê",
        "pricing_sub": "Dùng thử miễn phí ngay không cần thẻ. Nâng cấp tự động qua VietQR (VNĐ) hoặc Thẻ quốc tế/PayPal (USD).",
        "footer_privacy": "Cam kết bảo mật tài chính: File sao kê được xử lý an toàn và tự động xóa vĩnh viễn sau 15 phút.",
    },
}


def get_i18n(lang: str) -> dict[str, str]:
    return TRANSLATIONS["vi"] if lang == "vi" else TRANSLATIONS["en"]
