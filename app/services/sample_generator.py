from __future__ import annotations

import io
from pypdf import PdfReader, PdfWriter


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_simple_pdf_from_pages(pages_lines: list[list[str]], password: str | None = None) -> bytes:
    """
    Generate a standards-compliant PDF 1.4 binary in pure Python (no external PDF-gen libs).
    Uses Helvetica/Courier Type1 built-in font so pypdf & pdfplumber extract exact lines cleanly.
    """
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder 1
    pages_id = add_obj(b"")    # placeholder 2
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")

    page_ids: list[int] = []
    for lines in pages_lines:
        stream_cmds = ["BT", "/F1 9 Tf", "36 780 Td", "14 TL"]
        for i, line in enumerate(lines):
            safe = _escape_pdf_text(line)
            if i == 0:
                stream_cmds.append(f"({safe}) Tj")
            else:
                stream_cmds.append(f"T* ({safe}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        content_id = add_obj(content_obj)
        page_obj = (
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 820] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(add_obj(page_obj))

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, obj_body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{idx} 0 obj\n".encode("ascii"))
        out.write(obj_body)
        out.write(b"\nendobj\n")

    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))

    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    raw_pdf = out.getvalue()

    if password:
        reader = PdfReader(io.BytesIO(raw_pdf))
        writer = PdfWriter()
        for p in reader.pages:
            writer.add_page(p)
        writer.encrypt(password)
        enc_buf = io.BytesIO()
        writer.write(enc_buf)
        return enc_buf.getvalue()

    return raw_pdf


def generate_sample_pdf(sample_type: str = "chase") -> tuple[str, bytes]:
    if sample_type == "vietcombank":
        lines = [
            "NGAN HANG TMCP NGOAI THUONG VIET NAM - VIETCOMBANK",
            "SAO KE TAI KHOAN DOANH NGHIEP (CURRENCY: VND)",
            "So tai khoan: 0071001234567   Ky sao ke: 01/11/2026 - 30/11/2026",
            "So du dau ky: 50.000.000",
            "Ngay        Dien giai giao dich                          Ghi no        Ghi co        So du",
            "02/11/2026  KHACH HANG THANH TOAN DON HANG #1024         0             15.500.000    65.500.000",
            "04/11/2026  THANH TOAN QUANG CAO FACEBOOK ADS            4.200.000     0             61.300.000",
            "07/11/2026  PHI QUAN LY TAI KHOAN & SMS BANKING          55.000        0             61.245.000",
            "10/11/2026  SHOPEE SETTLEMENT DOANH THU TUAN 1           0             28.755.000    90.000.000",
            "15/11/2026  THUE VAN PHONG THANG 11 QUAN 3               12.000.000    0             78.000.000",
            "20/11/2026  TRA LUONG NHAN VIEN THANG 11                 18.500.000    0             59.500.000",
            "24/11/2026  THANH TOAN TIEN DIEN EVN HCMC                1.850.000     0             57.650.000",
            "28/11/2026  VNPAY SETTLEMENT DOANH THU TUAN 3            0             19.350.000    77.000.000",
            "So du cuoi ky: 77.000.000",
        ]
        return "Vietcombank_Statement_Nov2026.pdf", build_simple_pdf_from_pages([lines])

    # Default: Chase Business Checking (USD)
    lines = [
        "JPMORGAN CHASE BANK, N.A. - CHASE BUSINESS COMPLETE CHECKING",
        "Statement Period: Nov 01, 2026 through Nov 30, 2026  Currency: USD",
        "Opening Balance: $12,450.00",
        "Date        Description                                  Debit         Credit        Balance",
        "11/02/2026  STRIPE PAYOUT MERCHANT SETTLEMENT            0.00          4,850.00      17,300.00",
        "11/05/2026  AMAZON WEB SERVICES AWS CLOUD                312.40        0.00          16,987.60",
        "11/08/2026  GOOGLE ADS CAMPAIGN BILLING                  850.00        0.00          16,137.60",
        "11/12/2026  CLIENT INVOICE #2049 WIRE DEPOSIT            0.00          6,200.00      22,337.60",
        "11/15/2026  GUSTO PAYROLL TEAM SALARIES                  4,500.00      0.00          17,837.60",
        "11/18/2026  WEWORK OFFICE RENT MONTHLY                   1,250.00      0.00          16,587.60",
        "11/22/2026  BANK FEE MONTHLY MAINTENANCE                 15.00         0.00          16,572.60",
        "11/26/2026  LEMON SQUEEZY SAAS PAYOUT                    0.00          3,140.00      19,712.60",
        "11/29/2026  UBER TRIP CLIENT MEETING                     42.60         0.00          19,670.00",
        "Closing Balance: $19,670.00",
    ]
    return "Chase_Business_Statement_Nov2026.pdf", build_simple_pdf_from_pages([lines])
