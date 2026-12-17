from __future__ import annotations

import csv
import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

MISA_ACCOUNT_MAP = {
    "Revenue / Sales": ("1121", "5111"),
    "Payroll & HR": ("3341", "1121"),
    "Software & Marketing": ("6417", "1121"),
    "Bank Fees & Tax": ("6425", "1121"),
    "Rent & Utilities": ("6427", "1121"),
    "Travel & Dining": ("6428", "1121"),
    "Internal Transfer": ("1111", "1121"),
    "Supplies & Logistics": ("1561", "1121"),
    "Operating Expense": ("6428", "1121"),
}


def export_excel_workbook(conversion: dict[str, Any]) -> bytes:
    """Export a 3-sheet executive-grade Excel (.xlsx) workbook with live Excel formulas."""
    wb = Workbook()
    summary = conversion.get("summary") or {}
    txs = conversion.get("transactions") or []
    currency = (conversion.get("currency") or "USD").upper()
    num_fmt = "#,##0" if currency == "VND" else "#,##0.00"

    # Styles
    navy_fill = PatternFill("solid", fgColor="0F172A")
    slate_fill = PatternFill("solid", fgColor="F1F5F9")
    green_fill = PatternFill("solid", fgColor="DCFCE7")
    amber_fill = PatternFill("solid", fgColor="FEF3C7")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=15, bold=True, color="0F172A")
    bold_font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    # ---------------- SHEET 1: EXECUTIVE SUMMARY ----------------
    ws_sum = wb.active
    ws_sum.title = "Summary & Cashflow"
    ws_sum["A1"] = f"EXACTSTMT — RECONCILED FINANCIAL REPORT ({conversion.get('bank_name', 'Bank')})"
    ws_sum["A1"].font = title_font
    ws_sum["A2"] = f"Conversion ID: {conversion['id']} | Currency: {currency} | Score: {conversion.get('reconciliation_score', 100)}%"
    ws_sum["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")

    last_tx_row = max(2, len(txs) + 1)
    kpi_rows = [
        ("Opening Balance", summary.get("opening_balance") or 0),
        ("Total Inflow (Credits)", f"=SUM(Transactions!D2:D{last_tx_row})"),
        ("Total Outflow (Debits)", f"=SUM(Transactions!E2:E{last_tx_row})"),
        ("Net Cashflow", "=B5-B6"),
        ("Closing Balance", summary.get("closing_balance") or 0),
        ("Total Transactions", len(txs)),
        ("Reconciliation Score (%)", summary.get("reconciliation_score", 100.0)),
    ]

    ws_sum["A4"] = "Metric"
    ws_sum["B4"] = f"Value ({currency})"
    for col in ("A", "B"):
        ws_sum[f"{col}4"].fill = navy_fill
        ws_sum[f"{col}4"].font = header_font

    for idx, (label, val) in enumerate(kpi_rows, start=5):
        ws_sum[f"A{idx}"] = label
        ws_sum[f"A{idx}"].font = bold_font
        ws_sum[f"A{idx}"].border = border
        ws_sum[f"B{idx}"] = val
        ws_sum[f"B{idx}"].border = border
        if idx <= 9:
            ws_sum[f"B{idx}"].number_format = num_fmt

    # Category Summary using live SUMIF formulas
    ws_sum["A14"] = "Category Breakdown"
    ws_sum["A14"].font = Font(name="Calibri", size=12, bold=True, color="0F172A")
    cat_headers = ["Category", f"Total Credit ({currency})", f"Total Debit ({currency})", "Transactions"]
    for c_idx, h in enumerate(cat_headers, start=1):
        cell = ws_sum.cell(row=15, column=c_idx, value=h)
        cell.fill = navy_fill
        cell.font = header_font

    categories = summary.get("category_breakdown") or []
    for offset, cat in enumerate(categories, start=16):
        c_name = cat["category"]
        ws_sum.cell(row=offset, column=1, value=c_name).border = border
        c2 = ws_sum.cell(row=offset, column=2, value=f'=SUMIF(Transactions!$G$2:$G${last_tx_row}, A{offset}, Transactions!$D$2:$D${last_tx_row})')
        c2.number_format = num_fmt
        c2.border = border
        c3 = ws_sum.cell(row=offset, column=3, value=f'=SUMIF(Transactions!$G$2:$G${last_tx_row}, A{offset}, Transactions!$E$2:$E${last_tx_row})')
        c3.number_format = num_fmt
        c3.border = border
        c4 = ws_sum.cell(row=offset, column=4, value=f'=COUNTIF(Transactions!$G$2:$G${last_tx_row}, A{offset})')
        c4.border = border

    for col_i, width in enumerate([32, 22, 22, 16], start=1):
        ws_sum.column_dimensions[get_column_letter(col_i)].width = width

    # ---------------- SHEET 2: TRANSACTIONS ----------------
    ws_tx = wb.create_sheet("Transactions")
    headers = [
        "#",
        "Date",
        "Description",
        f"Credit ({currency})",
        f"Debit ({currency})",
        f"Balance ({currency})",
        "Category",
        "Reconciliation",
        "Source File",
    ]
    ws_tx.append(headers)
    for col_i in range(1, len(headers) + 1):
        cell = ws_tx.cell(row=1, column=col_i)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center" if col_i != 3 else "left", vertical="center")

    for r_idx, tx in enumerate(txs, start=2):
        status_lbl = (
            "Verified"
            if tx.get("reconciliation") == "verified"
            else ("Mismatch" if tx.get("reconciliation") == "mismatch" else "Unverified")
        )
        ws_tx.append(
            [
                tx.get("row_id", r_idx - 1),
                tx.get("date", ""),
                tx.get("description", ""),
                float(tx.get("credit") or 0),
                float(tx.get("debit") or 0),
                float(tx["balance"]) if tx.get("balance") is not None else "",
                tx.get("category", "Operating Expense"),
                status_lbl,
                tx.get("source_file", ""),
            ]
        )
        for col_i in (4, 5, 6):
            cell = ws_tx.cell(row=r_idx, column=col_i)
            if cell.value != "":
                cell.number_format = num_fmt
        st_cell = ws_tx.cell(row=r_idx, column=8)
        if status_lbl == "Verified":
            st_cell.fill = green_fill
        elif status_lbl == "Mismatch":
            st_cell.fill = amber_fill
        for col_i in range(1, len(headers) + 1):
            ws_tx.cell(row=r_idx, column=col_i).border = border

    # Total Row
    tot_row = len(txs) + 2
    ws_tx.cell(row=tot_row, column=3, value="TOTAL").font = bold_font
    for col_i, col_let in [(4, "D"), (5, "E")]:
        c = ws_tx.cell(row=tot_row, column=col_i, value=f"=SUM({col_let}2:{col_let}{tot_row - 1})")
        c.font = bold_font
        c.number_format = num_fmt
        c.fill = slate_fill

    ws_tx.freeze_panes = "A2"
    for col_i, width in enumerate([6, 13, 48, 17, 17, 19, 22, 15, 24], start=1):
        ws_tx.column_dimensions[get_column_letter(col_i)].width = width

    # ---------------- SHEET 3: AUDIT LOG ----------------
    ws_aud = wb.create_sheet("Audit Log")
    ws_aud.append(["Field", "Value"])
    for col_i in (1, 2):
        ws_aud.cell(row=1, column=col_i).fill = navy_fill
        ws_aud.cell(row=1, column=col_i).font = header_font
    audit_rows = [
        ("Conversion ID", conversion["id"]),
        ("Bank Detected", conversion.get("bank_name", "")),
        ("Source Files", ", ".join(conversion.get("filenames") or [])),
        ("Pages Processed", conversion.get("pages_count", 0)),
        ("Parser Engine", conversion.get("parser_engine", "")),
        ("Verified Rows", f"{summary.get('verified_rows', 0)} / {summary.get('checked_rows', 0)}"),
        ("Mismatched Rows", summary.get("mismatched_rows", 0)),
        ("Created At", conversion.get("created_at", "")),
        ("Auto-Purge Policy", "Raw PDF deleted automatically within 15 minutes (Zero-Retention)."),
    ]
    for row in audit_rows:
        ws_aud.append(list(row))
    ws_aud.column_dimensions["A"].width = 24
    ws_aud.column_dimensions["B"].width = 64

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_csv_bytes(conversion: dict[str, Any]) -> bytes:
    """Standard UTF-8 BOM CSV so Excel opens Vietnamese & international characters cleanly."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Description", "Credit", "Debit", "Balance", "Category", "Reconciliation", "Source File"])
    for tx in conversion.get("transactions") or []:
        writer.writerow(
            [
                tx.get("date", ""),
                tx.get("description", ""),
                tx.get("credit", 0),
                tx.get("debit", 0),
                "" if tx.get("balance") is None else tx.get("balance"),
                tx.get("category", ""),
                tx.get("reconciliation", ""),
                tx.get("source_file", ""),
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_quickbooks_csv(conversion: dict[str, Any]) -> bytes:
    """QuickBooks Online import format: Date, Description, Credit, Debit."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Description", "Credit", "Debit"])
    for tx in conversion.get("transactions") or []:
        credit = float(tx.get("credit") or 0)
        debit = float(tx.get("debit") or 0)
        writer.writerow(
            [
                tx.get("date", ""),
                tx.get("description", ""),
                f"{credit:.2f}" if credit > 0 else "",
                f"{debit:.2f}" if debit > 0 else "",
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_xero_csv(conversion: dict[str, Any]) -> bytes:
    """Xero Bank Statement import format: *Date, *Amount, Payee, Description, Reference."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["*Date", "*Amount", "Payee", "Description", "Reference"])
    for tx in conversion.get("transactions") or []:
        amount = float(tx.get("credit") or 0) - float(tx.get("debit") or 0)
        desc = tx.get("description", "")
        payee = desc.split("-")[0].strip()[:40] if desc else "Bank Entry"
        writer.writerow(
            [
                tx.get("date", ""),
                f"{amount:.2f}",
                payee,
                desc,
                tx.get("reference") or f"ROW-{tx.get('row_id', '')}",
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_misa_excel(conversion: dict[str, Any]) -> bytes:
    """Mẫu chứng từ Tiền gửi ngân hàng tương thích nhập liệu Kế toán MISA Việt Nam."""
    wb = Workbook()
    ws = wb.active
    ws.title = "MISA_TienGuiNganHang"
    headers = [
        "Ngày hạch toán (*)",
        "Ngày chứng từ (*)",
        "Số chứng từ (*)",
        "Loại chứng từ",
        "Diễn giải",
        "TK Nợ",
        "TK Có",
        "Số tiền",
        "Danh mục gợi ý",
        "Trạng thái đối soát",
    ]
    ws.append(headers)
    navy_fill = PatternFill("solid", fgColor="0F172A")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    for c_i in range(1, len(headers) + 1):
        ws.cell(row=1, column=c_i).fill = navy_fill
        ws.cell(row=1, column=c_i).font = header_font

    for idx, tx in enumerate(conversion.get("transactions") or [], start=1):
        credit = float(tx.get("credit") or 0)
        debit = float(tx.get("debit") or 0)
        is_in = credit > 0
        amount = credit if is_in else debit
        loai_ct = "Thu tiền gửi" if is_in else "Chi tiền gửi"
        so_ct = f"{'NTTK' if is_in else 'UNC'}{idx:04d}"
        cat = tx.get("category", "Operating Expense")
        tk_no, tk_co = MISA_ACCOUNT_MAP.get(cat, ("1121", "5111") if is_in else ("6428", "1121"))
        if is_in:
            tk_no, tk_co = "1121", "5111" if cat == "Revenue / Sales" else "131"

        ws.append(
            [
                tx.get("date", ""),
                tx.get("date", ""),
                so_ct,
                loai_ct,
                tx.get("description", ""),
                tk_no,
                tk_co,
                amount,
                cat,
                "Khớp 100%" if tx.get("reconciliation") == "verified" else "Cần kiểm tra",
            ]
        )
        ws.cell(row=idx + 1, column=8).number_format = "#,##0"

    ws.freeze_panes = "A2"
    for col_i, width in enumerate([16, 16, 15, 16, 46, 10, 10, 18, 22, 18], start=1):
        ws.column_dimensions[get_column_letter(col_i)].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
