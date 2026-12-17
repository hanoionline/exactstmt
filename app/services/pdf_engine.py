from __future__ import annotations

import base64
import io
import json
import logging
import re
from datetime import datetime
from typing import Any

import httpx
from pypdf import PdfReader

from app.config import settings
from app.services.reconciler import reconcile_transactions

try:
    import pdfplumber  # type: ignore
except ImportError:  # Graceful fallback when running locally without pdfplumber
    pdfplumber = None

logger = logging.getLogger(__name__)


class PdfPasswordRequiredError(Exception):
    pass


class PdfInvalidPasswordError(Exception):
    pass


BANK_FINGERPRINTS: list[tuple[str, str, str, list[str]]] = [
    ("vietcombank", "Vietcombank (VCB)", "VND", ["vietcombank", "ngoai thuong viet nam", "vcb digibank", "bftvvvnx"]),
    ("techcombank", "Techcombank (TCB)", "VND", ["techcombank", "ky thuong viet nam", "vtcbvnvx"]),
    ("mbbank", "MB Bank", "VND", ["mb bank", "mbbank", "quan doi", "mscbvnvx"]),
    ("acb", "ACB (Asia Commercial Bank)", "VND", ["ngan hang a chau", "asia commercial", "asccvnvx", "acb one"]),
    ("bidv", "BIDV", "VND", ["bidv", "dau tu va phat trien viet nam", "bidvvnvx"]),
    ("vietinbank", "VietinBank", "VND", ["vietinbank", "cong thuong viet nam", "icbvvnvx"]),
    ("vpbank", "VPBank", "VND", ["vpbank", "viet nam thinh vuong", "vpbkvvnx"]),
    ("sacombank", "Sacombank", "VND", ["sacombank", "sai gon thuong tin", "sgttvnvx"]),
    ("tpbank", "TPBank", "VND", ["tpbank", "tien phong", "tpbvvnvx"]),
    ("chase", "Chase Bank", "USD", ["jpmorgan chase", "chase.com", "chase business", "chase total checking"]),
    ("bank-of-america", "Bank of America", "USD", ["bank of america", "bankofamerica.com"]),
    ("wells-fargo", "Wells Fargo", "USD", ["wells fargo", "wellsfargo.com"]),
    ("citibank", "Citibank", "USD", ["citibank", "citi.com"]),
    ("capital-one", "Capital One", "USD", ["capital one", "capitalone.com"]),
    ("hsbc", "HSBC", "GBP", ["hsbc uk", "hsbc bank", "hsbc.com"]),
    ("barclays", "Barclays", "GBP", ["barclays", "barclays.co.uk"]),
    ("dbs", "DBS Bank", "SGD", ["dbs bank", "dbs.com.sg", "posb"]),
    ("revolut", "Revolut", "EUR", ["revolut", "revolut.com"]),
    ("wise", "Wise (TransferWise)", "USD", ["wise.com", "transferwise", "wise payments"]),
]

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

DATE_PATTERNS = [
    re.compile(r"^(\d{4}[-/]\d{1,2}[-/]\d{1,2})\b"),
    re.compile(r"^(\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4})\b"),
    re.compile(r"^(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{2,4})\b", re.IGNORECASE),
    re.compile(r"^((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{2,4})\b", re.IGNORECASE),
    re.compile(r"^(\d{1,2}/\d{1,2})\b"),
]

# Matches numbers like -1,234.56 | +25,000,000 | 1.500.000 | (450.00) | 120.50CR | 350.00 DR
AMOUNT_TOKEN_RE = re.compile(
    r"(?<!\w)(?:[+-]?\s*(?:\$|€|£|VND|USD)?\s*\(?[0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,][0-9]{1,2})?\)?|[+-]?\s*\(?[0-9]+(?:[.,][0-9]{2})\)?)(?:\s*(?:CR|DR))?(?!\w)",
    re.IGNORECASE,
)

SKIP_LINE_KEYWORDS = [
    "page ", "trang ", "opening balance", "beginning balance", "ending balance",
    "closing balance", "so du dau ky", "so du cuoi ky", "total deposits", "total withdrawals",
    "tong phat sinh", "date description", "ngay giao dich", "statement period",
    "account number", "so tai khoan", "branch:", "chi nhanh", "statement of account",
    "sao ke tai khoan", "continued on next page", "this statement is computer generated",
]

CREDIT_HINTS = [
    "deposit", "credit", "payout", "refund", "interest", "incoming", "received",
    "nhan tien", "ghi co", "thu tien", "thanh toan don", "stripe", "chuyen den", "lai nhap",
]
DEBIT_HINTS = [
    "withdrawal", "debit", "purchase", "payment to", "fee", "charge", "pos ",
    "chuyen di", "ghi no", "phi ", "rut tien", "thanh toan hoa don", "aws", "ads",
]


def detect_bank_and_currency(full_text: str, hint_bank_slug: str | None = None) -> tuple[str, str, str]:
    low = full_text.lower()
    for slug, name, cur, needles in BANK_FINGERPRINTS:
        if any(n in low for n in needles):
            if "vnd" in low or "đồng" in low or "ngân hàng" in low:
                cur = "VND"
            elif "usd" in low or "$" in full_text:
                cur = "USD" if cur not in {"AUD", "CAD", "SGD"} else cur
            elif "£" in full_text or "gbp" in low:
                cur = "GBP"
            elif "€" in full_text or "eur" in low:
                cur = "EUR"
            return slug, name, cur

    currency = "USD"
    if "vnd" in low or "đồng" in low or "sao kê" in low or "số dư" in low:
        currency = "VND"
    elif "£" in full_text or "gbp" in low:
        currency = "GBP"
    elif "€" in full_text or "eur" in low:
        currency = "EUR"
    elif "sgd" in low or "s$" in low:
        currency = "SGD"

    if hint_bank_slug and hint_bank_slug != "auto":
        return hint_bank_slug, hint_bank_slug.replace("-", " ").title(), currency
    return "auto", "Bank Statement (Auto-Detected)", currency


def normalize_date(raw_date: str, prefer_dmy: bool = True, default_year: int | None = None) -> str:
    s = raw_date.strip().replace(",", "")
    year_fallback = default_year or datetime.now().year

    # YYYY-MM-DD or YYYY/MM/DD
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"

    # DD/MM/YYYY or MM/DD/YYYY or DD.MM.YYYY
    m = re.match(r"^(\d{1,2})[-/\.](\d{1,2})[-/\.](\d{2,4})$", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        if a > 12:
            day, month = a, b
        elif b > 12:
            month, day = a, b
        elif prefer_dmy:
            day, month = a, b
        else:
            month, day = a, b
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f"{y:04d}-{month:02d}-{day:02d}"

    # DD Mon YYYY
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]{3,})\s+(\d{2,4})$", s)
    if m:
        mon = MONTH_MAP.get(m.group(2)[:3].lower())
        if mon:
            y = int(m.group(3))
            if y < 100:
                y += 2000
            return f"{y:04d}-{mon:02d}-{int(m.group(1)):02d}"

    # Mon DD YYYY
    m = re.match(r"^([A-Za-z]{3,})\s+(\d{1,2})\s+(\d{2,4})$", s)
    if m:
        mon = MONTH_MAP.get(m.group(1)[:3].lower())
        if mon:
            y = int(m.group(3))
            if y < 100:
                y += 2000
            return f"{y:04d}-{mon:02d}-{int(m.group(2)):02d}"

    # MM/DD or DD/MM short form
    m = re.match(r"^(\d{1,2})/(\d{1,2})$", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        day, month = (a, b) if (a > 12 or (prefer_dmy and b <= 12)) else (b, a)
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f"{year_fallback:04d}-{month:02d}-{day:02d}"

    return raw_date.strip()


def parse_money_token(token: str, currency: str = "USD") -> tuple[float | None, str]:
    """Parse formatted financial number and return (signed_value, explicit_sign_hint)."""
    raw = token.strip()
    sign_hint = ""
    negative = False

    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        sign_hint = "debit"
        raw = raw[1:-1].strip()
    if raw.upper().endswith("DR"):
        negative = True
        sign_hint = "debit"
        raw = raw[:-2].strip()
    elif raw.upper().endswith("CR"):
        sign_hint = "credit"
        raw = raw[:-2].strip()

    if raw.startswith("-"):
        negative = True
        sign_hint = "debit"
        raw = raw[1:].strip()
    elif raw.startswith("+"):
        sign_hint = "credit"
        raw = raw[1:].strip()

    raw = re.sub(r"[\$€£\s]|VND|USD|EUR|GBP", "", raw, flags=re.IGNORECASE)
    if not raw or not re.search(r"\d", raw):
        return None, ""

    # Determine decimal vs thousands separator
    if "." in raw and "," in raw:
        if raw.rfind(",") > raw.rfind("."):
            # EU/VN style: 1.234.567,89
            cleaned = raw.replace(".", "").replace(",", ".")
        else:
            # US/UK style: 1,234,567.89
            cleaned = raw.replace(",", "")
    elif "." in raw:
        parts = raw.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            # Dot as thousands separator: 1.500.000 or 250.000
            cleaned = raw.replace(".", "")
        else:
            cleaned = raw
    elif "," in raw:
        parts = raw.split(",")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            # Comma as thousands separator: 1,500,000 or 2,500
            cleaned = raw.replace(",", "")
        elif len(parts) == 2 and len(parts[1]) in {1, 2}:
            # Comma as decimal: 1250,50
            cleaned = raw.replace(",", ".")
        else:
            cleaned = raw.replace(",", "")
    else:
        cleaned = raw

    try:
        val = float(cleaned)
    except ValueError:
        return None, ""

    if currency.upper() == "VND":
        val = round(val, 0)
    else:
        val = round(val, 2)

    if negative:
        val = -abs(val)
    return val, sign_hint


def _extract_declared_balances(full_text: str, currency: str) -> tuple[float | None, float | None]:
    opening: float | None = None
    closing: float | None = None
    for line in full_text.splitlines():
        low = line.lower()
        if opening is None and any(k in low for k in ["opening balance", "beginning balance", "so du dau ky", "số dư đầu kỳ"]):
            tokens = AMOUNT_TOKEN_RE.findall(line)
            if tokens:
                val, _ = parse_money_token(tokens[-1], currency)
                if val is not None:
                    opening = abs(val) if val >= 0 else val
        if closing is None and any(k in low for k in ["closing balance", "ending balance", "so du cuoi ky", "số dư cuối kỳ"]):
            tokens = AMOUNT_TOKEN_RE.findall(line)
            if tokens:
                val, _ = parse_money_token(tokens[-1], currency)
                if val is not None:
                    closing = abs(val) if val >= 0 else val
    return opening, closing


def _extract_pages_text(pdf_bytes: bytes, password: str | None = None) -> tuple[list[str], int, list[list[list[str]]]]:
    """Unlock PDF, count pages, extract layout text + optional pdfplumber tables."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    if reader.is_encrypted:
        if not password:
            raise PdfPasswordRequiredError("File PDF có đặt mật khẩu bảo vệ. Vui lòng nhập mật khẩu để mở khóa.")
        ok = reader.decrypt(password)
        if not ok:
            raise PdfInvalidPasswordError("Mật khẩu PDF không chính xác. Vui lòng kiểm tra lại.")

    page_count = len(reader.pages)
    page_texts: list[str] = []
    tables_per_page: list[list[list[str]]] = []

    if pdfplumber is not None:
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes), password=password or "") as pdf:
                for p in pdf.pages:
                    txt = p.extract_text(layout=True) or p.extract_text() or ""
                    page_texts.append(txt)
                    raw_tables = p.extract_tables() or []
                    clean_tables: list[list[str]] = []
                    for tbl in raw_tables:
                        for row in tbl:
                            if row and any(cell and str(cell).strip() for cell in row):
                                clean_tables.append([str(c or "").replace("\n", " ").strip() for c in row])
                    tables_per_page.append(clean_tables)
            return page_texts, page_count, tables_per_page
        except Exception as exc:
            logger.warning("pdfplumber extraction fallback to pypdf: %s", exc)

    for page in reader.pages:
        try:
            txt = page.extract_text(extraction_mode="layout") or ""
        except Exception:
            txt = page.extract_text() or ""
        page_texts.append(txt)
        tables_per_page.append([])
    return page_texts, page_count, tables_per_page


def _parse_rows_from_text_lines(
    page_texts: list[str],
    *,
    filename: str,
    currency: str,
    prefer_dmy: bool,
    opening_balance: float | None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    year_match = re.search(r"\b(20\d{2})\b", "\n".join(page_texts[:2]))
    default_year = int(year_match.group(1)) if year_match else datetime.now().year
    tol = 1.0 if currency == "VND" else 0.02

    prev_balance = opening_balance

    for page_idx, page_txt in enumerate(page_texts, start=1):
        for raw_line in page_txt.splitlines():
            line = re.sub(r"\s{2,}", "  ", raw_line).strip()
            if not line or len(line) < 4:
                continue
            low = line.lower()
            if any(skip in low for skip in SKIP_LINE_KEYWORDS):
                continue

            date_match = None
            for pat in DATE_PATTERNS:
                m = pat.match(line)
                if m:
                    date_match = m
                    break

            if not date_match:
                # Stitch multi-line wrapped transaction description onto previous row
                if rows and not AMOUNT_TOKEN_RE.search(line) and len(line) <= 140:
                    if not re.match(r"^[-=_*]+$", line):
                        rows[-1]["description"] = f"{rows[-1]['description']} {line}".strip()
                continue

            raw_date = date_match.group(1)
            rest = line[date_match.end():].strip()
            matches = list(AMOUNT_TOKEN_RE.finditer(rest))

            parsed_nums: list[tuple[float, str, int, int]] = []
            for m in matches:
                val, hint = parse_money_token(m.group(0), currency)
                if val is not None:
                    # Skip standalone small integers like reference codes or years unless decimal/formatted
                    tok_str = m.group(0).strip()
                    if (
                        abs(val) in {2020, 2021, 2022, 2023, 2024, 2025, 2026, 2027}
                        and "." not in tok_str
                        and "," not in tok_str
                    ):
                        continue
                    parsed_nums.append((val, hint, m.start(), m.end()))

            if not parsed_nums:
                continue

            first_num_pos = parsed_nums[0][2]
            description = rest[:first_num_pos].strip(" |-–—")
            if not description:
                description = re.sub(AMOUNT_TOKEN_RE, "", rest).strip(" |-–—")
            # Strip trailing standalone zero column markers (e.g. "0" in empty Debit column of VND statements)
            description = re.sub(r"(?:\s{2,}|\s+)0(?:[.,]00)?$", "", description).strip(" |-–—")

            debit = 0.0
            credit = 0.0
            balance: float | None = None

            if len(parsed_nums) >= 3:
                # Typically: [Debit, Credit, Balance]
                n_deb, _, _, _ = parsed_nums[-3]
                n_cred, _, _, _ = parsed_nums[-2]
                n_bal, _, _, _ = parsed_nums[-1]
                debit = abs(n_deb)
                credit = abs(n_cred)
                balance = n_bal
                # Sanity check if columns are flipped [Credit, Debit, Balance] using balance math
                if prev_balance is not None and (debit > 0 or credit > 0):
                    if (
                        abs((prev_balance + credit - debit) - balance) > tol
                        and abs((prev_balance + debit - credit) - balance) <= tol
                    ):
                        debit, credit = credit, debit
            elif len(parsed_nums) == 2:
                # Typically: [Amount, Balance] — resolve Debit vs Credit via exact balance math!
                amt, hint, _, _ = parsed_nums[0]
                bal, _, _, _ = parsed_nums[1]
                balance = bal
                abs_amt = abs(amt)
                if prev_balance is not None:
                    if abs((prev_balance + abs_amt) - bal) <= tol:
                        credit = abs_amt
                    elif abs((prev_balance - abs_amt) - bal) <= tol:
                        debit = abs_amt
                    elif hint == "debit" or amt < 0:
                        debit = abs_amt
                    elif hint == "credit":
                        credit = abs_amt
                    elif bal >= prev_balance:
                        credit = abs_amt
                    else:
                        debit = abs_amt
                else:
                    if hint == "debit" or amt < 0:
                        debit = abs_amt
                    elif hint == "credit":
                        credit = abs_amt
                    elif any(h in description.lower() for h in CREDIT_HINTS):
                        credit = abs_amt
                    else:
                        debit = abs_amt
            else:
                # Single amount column (no running balance)
                amt, hint, _, _ = parsed_nums[0]
                abs_amt = abs(amt)
                if hint == "debit" or amt < 0:
                    debit = abs_amt
                elif hint == "credit":
                    credit = abs_amt
                elif any(h in description.lower() for h in CREDIT_HINTS):
                    credit = abs_amt
                elif any(h in description.lower() for h in DEBIT_HINTS):
                    debit = abs_amt
                else:
                    debit = abs_amt

            if balance is not None:
                prev_balance = balance

            rows.append(
                {
                    "date": normalize_date(raw_date, prefer_dmy=prefer_dmy, default_year=default_year),
                    "description": description or "Bank Transaction",
                    "reference": "",
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                    "source_file": filename,
                    "page": page_idx,
                }
            )
    return rows


def _parse_rows_from_tables(
    tables_per_page: list[list[list[str]]],
    *,
    filename: str,
    currency: str,
    prefer_dmy: bool,
    opening_balance: float | None,
) -> list[dict[str, Any]]:
    """v2 Geometric Table Parser: parses structured pdfplumber ruled tables cleanly."""
    rows: list[dict[str, Any]] = []
    default_year = datetime.now().year
    tol = 1.0 if currency == "VND" else 0.02
    prev_balance = opening_balance

    for page_idx, page_rows in enumerate(tables_per_page, start=1):
        for cells in page_rows:
            non_empty = [c.strip() for c in cells if c and c.strip()]
            if len(non_empty) < 3:
                continue
            joined_low = " ".join(non_empty).lower()
            if any(skip in joined_low for skip in SKIP_LINE_KEYWORDS):
                continue

            date_idx = -1
            raw_date = ""
            for i, cell in enumerate(non_empty[:2]):
                for pat in DATE_PATTERNS:
                    m = pat.match(cell)
                    if m:
                        date_idx = i
                        raw_date = m.group(1)
                        break
                if date_idx >= 0:
                    break
            if date_idx < 0:
                continue

            text_parts: list[str] = []
            num_cells: list[tuple[float, str]] = []
            for i, cell in enumerate(non_empty):
                if i == date_idx:
                    continue
                val, hint = parse_money_token(cell, currency)
                is_pure_num = val is not None and not re.search(r"[a-zA-ZÀ-ỹ]{3,}", cell)
                if is_pure_num:
                    num_cells.append((val, hint))  # type: ignore[arg-type]
                else:
                    text_parts.append(cell)

            if not num_cells:
                continue
            description = " ".join(text_parts).strip(" |-–—") or "Bank Transaction"
            debit = 0.0
            credit = 0.0
            balance: float | None = None

            if len(num_cells) >= 3:
                debit = abs(num_cells[-3][0])
                credit = abs(num_cells[-2][0])
                balance = num_cells[-1][0]
                if prev_balance is not None and (debit > 0 or credit > 0):
                    if (
                        abs((prev_balance + credit - debit) - balance) > tol
                        and abs((prev_balance + debit - credit) - balance) <= tol
                    ):
                        debit, credit = credit, debit
            elif len(num_cells) == 2:
                amt, hint = num_cells[0]
                bal = num_cells[1][0]
                balance = bal
                abs_amt = abs(amt)
                if prev_balance is not None and abs((prev_balance + abs_amt) - bal) <= tol:
                    credit = abs_amt
                elif prev_balance is not None and abs((prev_balance - abs_amt) - bal) <= tol:
                    debit = abs_amt
                elif hint == "debit" or amt < 0:
                    debit = abs_amt
                elif hint == "credit":
                    credit = abs_amt
                elif prev_balance is not None and bal >= prev_balance:
                    credit = abs_amt
                else:
                    debit = abs_amt
            else:
                amt, hint = num_cells[0]
                if hint == "credit" or (amt > 0 and any(h in description.lower() for h in CREDIT_HINTS)):
                    credit = abs(amt)
                else:
                    debit = abs(amt)

            if balance is not None:
                prev_balance = balance

            rows.append(
                {
                    "date": normalize_date(raw_date, prefer_dmy=prefer_dmy, default_year=default_year),
                    "description": description,
                    "reference": "",
                    "debit": debit,
                    "credit": credit,
                    "balance": balance,
                    "source_file": filename,
                    "page": page_idx,
                }
            )
    return rows


async def _parse_with_gemini_multimodal(
    pdf_bytes: bytes,
    *,
    filename: str,
    bank_hint: str,
) -> tuple[str, str, float | None, float | None, list[dict[str, Any]]]:
    """Layer 3: Native Gemini Multimodal PDF extraction for scanned/complex statements."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    headers = {"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"}
    pdf_b64 = base64.b64encode(pdf_bytes).decode("ascii")

    prompt = f"""You are an expert financial accounting parser. Extract ALL bank transactions from this PDF bank statement (bank hint: {bank_hint}).
Return STRICT JSON ONLY with this exact schema:
{{
  "bank_name": "string",
  "currency": "USD or VND or EUR or GBP or SGD",
  "opening_balance": number or null,
  "closing_balance": number or null,
  "transactions": [
    {{
      "date": "YYYY-MM-DD",
      "description": "full transaction description",
      "reference": "string or empty",
      "debit": number (positive number for money out, else 0),
      "credit": number (positive number for money in, else 0),
      "balance": number or null,
      "page": 1
    }}
  ]
}}
Rules:
- Never hallucinate transactions. Extract exact numbers.
- Ensure previous_balance + credit - debit = balance for every row where balance exists.
- Keep Vietnamese accents intact if the statement is in Vietnamese.
"""
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": prompt},
                    {"inlineData": {"mimeType": "application/pdf", "data": pdf_b64}},
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    text = data["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(text)
    rows = parsed.get("transactions") or []
    for r in rows:
        r["source_file"] = filename
    return (
        str(parsed.get("bank_name") or "Bank Statement"),
        str(parsed.get("currency") or "USD").upper(),
        parsed.get("opening_balance"),
        parsed.get("closing_balance"),
        rows,
    )


async def extract_and_reconcile_pdfs(
    files: list[tuple[str, bytes]],
    *,
    password: str | None = None,
    bank_slug_hint: str = "auto",
    force_ai_ocr: bool = False,
) -> dict[str, Any]:
    """
    Main 3-Layer Hybrid Extraction entry point.
    Supports single PDF or bulk multi-month PDF merge.
    """
    all_rows: list[dict[str, Any]] = []
    total_pages = 0
    detected_slug = bank_slug_hint or "auto"
    detected_bank_name = "Bank Statement"
    detected_currency = "USD"
    opening_balance: float | None = None
    closing_balance: float | None = None
    used_engines: set[str] = set()

    for idx, (filename, pdf_bytes) in enumerate(files):
        page_texts, page_count, _tables = _extract_pages_text(pdf_bytes, password=password)
        total_pages += page_count
        joined_text = "\n".join(page_texts)

        slug, bname, currency = detect_bank_and_currency(joined_text, hint_bank_slug=bank_slug_hint)
        if idx == 0:
            detected_slug = slug
            detected_bank_name = bname
            detected_currency = currency

        prefer_dmy = currency in {"VND", "GBP", "EUR", "AUD", "SGD"} or slug in {
            "vietcombank", "techcombank", "mbbank", "acb", "bidv", "vietinbank", "vpbank", "sacombank", "tpbank"
        }

        file_open, file_close = _extract_declared_balances(joined_text, detected_currency)
        if idx == 0 and file_open is not None:
            opening_balance = file_open
        if file_close is not None:
            closing_balance = file_close

        is_scanned = len(joined_text.strip()) < 60
        file_rows: list[dict[str, Any]] = []

        if not force_ai_ocr and not is_scanned:
            table_rows = _parse_rows_from_tables(
                _tables,
                filename=filename,
                currency=detected_currency,
                prefer_dmy=prefer_dmy,
                opening_balance=file_open,
            )
            text_rows = _parse_rows_from_text_lines(
                page_texts,
                filename=filename,
                currency=detected_currency,
                prefer_dmy=prefer_dmy,
                opening_balance=file_open,
            )
            if table_rows and text_rows:
                _, t_sum = reconcile_transactions(table_rows, currency=detected_currency, declared_opening_balance=file_open)
                _, l_sum = reconcile_transactions(text_rows, currency=detected_currency, declared_opening_balance=file_open)
                if (t_sum["verified_rows"], len(table_rows)) > (l_sum["verified_rows"], len(text_rows)):
                    file_rows = table_rows
                    used_engines.add("pdfplumber_table_v2")
                else:
                    file_rows = text_rows
                    used_engines.add("hybrid_deterministic")
            elif table_rows:
                file_rows = table_rows
                used_engines.add("pdfplumber_table_v2")
            elif text_rows:
                file_rows = text_rows
                used_engines.add("hybrid_deterministic")

        # Layer 3: Gemini Multimodal PDF Fallback for scanned/unrecognized statements
        if (force_ai_ocr or is_scanned or not file_rows) and settings.gemini_api_key:
            try:
                ai_bname, ai_cur, ai_open, ai_close, ai_rows = await _parse_with_gemini_multimodal(
                    pdf_bytes, filename=filename, bank_hint=detected_bank_name
                )
                if ai_rows:
                    file_rows = ai_rows
                    if idx == 0:
                        detected_bank_name = ai_bname
                        detected_currency = ai_cur
                        if ai_open is not None:
                            opening_balance = ai_open
                    if ai_close is not None:
                        closing_balance = ai_close
                    used_engines.add(f"gemini_vision ({settings.gemini_model})")
            except Exception as exc:
                logger.warning("Gemini multimodal OCR failed for %s: %s", filename, exc)

        all_rows.extend(file_rows)

    # Sort chronologically if multiple files were merged
    if len(files) > 1 and all_rows:
        all_rows.sort(key=lambda r: (r.get("date") or "9999-99-99", r.get("page") or 1))

    reconciled_rows, summary = reconcile_transactions(
        all_rows,
        currency=detected_currency,
        declared_opening_balance=opening_balance,
        declared_closing_balance=closing_balance,
    )

    engine_str = " + ".join(sorted(used_engines)) if used_engines else "hybrid_deterministic"
    if not reconciled_rows:
        summary["warning"] = (
            "Không tìm thấy dòng giao dịch dạng văn bản (có thể là file PDF scan ảnh). "
            "Hãy gắn GEMINI_API_KEY trong trang Admin để bật nhận diện AI OCR cho file scan."
        )

    return {
        "bank_slug": detected_slug,
        "bank_name": detected_bank_name,
        "currency": detected_currency,
        "pages_count": total_pages,
        "parser_engine": engine_str,
        "summary": summary,
        "transactions": reconciled_rows,
    }
