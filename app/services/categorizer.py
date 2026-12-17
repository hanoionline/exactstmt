from __future__ import annotations

import unicodedata

CATEGORY_RULES: list[tuple[str, list[str]]] = [
    (
        "Revenue / Sales",
        [
            "stripe",
            "paypal payout",
            "shopify",
            "lemon squeezy",
            "paddle",
            "thanh toan don hang",
            "thu tien hang",
            "doanh thu",
            "pos settlement",
            "client invoice",
            "invoice payment",
            "khach hang thanh toan",
            "shopee",
            "tiktok shop",
            "lazada",
            "momo settlement",
            "vnpay",
        ],
    ),
    (
        "Payroll & HR",
        [
            "payroll",
            "salary",
            "gusto",
            "deel",
            "tra luong",
            "thanh toan luong",
            "luong thang",
            "thuong nhan vien",
            "bhxh",
            "bao hiem xa hoi",
        ],
    ),
    (
        "Software & Marketing",
        [
            "google ads",
            "facebk",
            "facebook ads",
            "meta ads",
            "tiktok ads",
            "aws",
            "amazon web services",
            "google cloud",
            "openai",
            "anthropic",
            "github",
            "cloudflare",
            "vercel",
            "figma",
            "slack",
            "notion",
            "canva",
            "zoom",
            "quang cao",
            "ten mien",
            "hosting",
        ],
    ),
    (
        "Bank Fees & Tax",
        [
            "bank fee",
            "monthly maintenance",
            "wire fee",
            "overdraft",
            "service charge",
            "irs",
            "tax payment",
            "vat",
            "phi chuyen khoan",
            "phi quan ly",
            "phi sms",
            "phi thuong nien",
            "nop thue",
            "kho bac",
            "thue gtgt",
            "thue tndn",
        ],
    ),
    (
        "Rent & Utilities",
        [
            "rent",
            "lease",
            "electric",
            "water bill",
            "internet",
            "verizon",
            "comcast",
            "at&t",
            "tien nha",
            "thue van phong",
            "thue mat bang",
            "tien dien",
            "evn",
            "tien nuoc",
            "fpt telecom",
            "viettel",
            "vnpt",
        ],
    ),
    (
        "Travel & Dining",
        [
            "uber",
            "lyft",
            "grab",
            "be group",
            "xanh sm",
            "airline",
            "vietnam airlines",
            "vietjet",
            "hotel",
            "airbnb",
            "starbucks",
            "highlands",
            "coffee",
            "restaurant",
            "nha hang",
            "xang dau",
            "petrolimex",
        ],
    ),
    (
        "Internal Transfer",
        [
            "internal transfer",
            "transfer to savings",
            "transfer from savings",
            "chuyen khoan noi bo",
            "nop tien mat",
            "rut tien mat",
            "atm withdrawal",
            "nap tai khoan",
        ],
    ),
    (
        "Supplies & Logistics",
        [
            "amazon.com",
            "fedex",
            "ups",
            "dhl",
            "ghn",
            "ghtk",
            "j&t",
            "viettel post",
            "van phong pham",
            "nhap hang",
            "mua vat tu",
        ],
    ),
]


def _norm(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfkd if unicodedata.category(ch) != "Mn").lower()


def categorize_transaction(description: str, credit: float, debit: float) -> str:
    low = _norm(description)
    for category, keywords in CATEGORY_RULES:
        for kw in keywords:
            if kw in low:
                return category
    if credit > 0 and debit == 0:
        return "Revenue / Sales"
    return "Operating Expense"
