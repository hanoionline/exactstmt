from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.services.categorizer import categorize_transaction


def reconcile_transactions(
    transactions: list[dict[str, Any]],
    *,
    currency: str = "USD",
    declared_opening_balance: float | None = None,
    declared_closing_balance: float | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Verify mathematical balance continuity across every transaction row:
      previous_balance + credit - debit == current_balance

    Supports both ascending (oldest -> newest) and descending (newest -> oldest) order.
    """
    tolerance = 1.0 if currency.upper() == "VND" else 0.02
    decimals = 0 if currency.upper() == "VND" else 2

    cleaned: list[dict[str, Any]] = []
    for idx, raw in enumerate(transactions, start=1):
        debit = round(max(0.0, float(raw.get("debit") or 0.0)), decimals)
        credit = round(max(0.0, float(raw.get("credit") or 0.0)), decimals)
        bal_val = raw.get("balance")
        balance = round(float(bal_val), decimals) if bal_val is not None and bal_val != "" else None
        desc = str(raw.get("description") or "").strip()
        category = str(raw.get("category") or "").strip() or categorize_transaction(desc, credit, debit)

        cleaned.append(
            {
                "row_id": idx,
                "date": str(raw.get("date") or "").strip(),
                "description": desc,
                "reference": str(raw.get("reference") or "").strip(),
                "debit": debit,
                "credit": credit,
                "balance": balance,
                "category": category,
                "source_file": str(raw.get("source_file") or ""),
                "page": int(raw.get("page") or 1),
                "reconciliation": "unverified",
                "expected_balance": None,
                "balance_delta": 0.0,
            }
        )

    # Detect ordering (ascending vs descending) if >= 2 rows carry balances
    balanced_indices = [i for i, r in enumerate(cleaned) if r["balance"] is not None]
    is_descending = False
    if len(balanced_indices) >= 2:
        asc_hits = 0
        desc_hits = 0
        for pos in range(1, min(len(balanced_indices), 12)):
            prev_r = cleaned[balanced_indices[pos - 1]]
            curr_r = cleaned[balanced_indices[pos]]
            if abs((prev_r["balance"] + curr_r["credit"] - curr_r["debit"]) - curr_r["balance"]) <= tolerance:
                asc_hits += 1
            if abs((curr_r["balance"] + prev_r["credit"] - prev_r["debit"]) - prev_r["balance"]) <= tolerance:
                desc_hits += 1
        if desc_hits > asc_hits:
            is_descending = True

    working = list(reversed(cleaned)) if is_descending else list(cleaned)

    verified_count = 0
    checked_count = 0
    mismatched_count = 0
    prev_balance: float | None = declared_opening_balance

    for idx, row in enumerate(working):
        bal = row["balance"]
        if bal is None:
            row["reconciliation"] = "unverified"
            continue

        if prev_balance is None:
            # First balance row establishes anchor; infer opening balance before row 0
            inferred_open = round(bal - row["credit"] + row["debit"], decimals)
            if declared_opening_balance is None:
                declared_opening_balance = inferred_open
            row["reconciliation"] = "verified"
            row["expected_balance"] = bal
            row["balance_delta"] = 0.0
            verified_count += 1
            checked_count += 1
            prev_balance = bal
            continue

        expected = round(prev_balance + row["credit"] - row["debit"], decimals)
        delta = round(bal - expected, decimals)
        checked_count += 1

        if abs(delta) <= tolerance:
            row["reconciliation"] = "verified"
            row["expected_balance"] = expected
            row["balance_delta"] = 0.0
            verified_count += 1
        else:
            row["reconciliation"] = "mismatch"
            row["expected_balance"] = expected
            row["balance_delta"] = delta
            mismatched_count += 1

        prev_balance = bal

    # Re-index cleanly in chronological order (oldest -> newest)
    for i, row in enumerate(working, start=1):
        row["row_id"] = i

    total_credit = round(sum(r["credit"] for r in working), decimals)
    total_debit = round(sum(r["debit"] for r in working), decimals)
    net_cashflow = round(total_credit - total_debit, decimals)

    opening_balance = declared_opening_balance
    if opening_balance is None and working and working[0]["balance"] is not None:
        opening_balance = round(working[0]["balance"] - working[0]["credit"] + working[0]["debit"], decimals)

    closing_balance = declared_closing_balance
    if closing_balance is None:
        for r in reversed(working):
            if r["balance"] is not None:
                closing_balance = r["balance"]
                break
    if closing_balance is None and opening_balance is not None:
        closing_balance = round(opening_balance + net_cashflow, decimals)

    reconciliation_score = (
        round((verified_count / checked_count) * 100.0, 1) if checked_count > 0 else 100.0
    )

    # Category & Monthly summaries
    cat_totals: dict[str, dict[str, float]] = defaultdict(lambda: {"credit": 0.0, "debit": 0.0, "count": 0})
    monthly_totals: dict[str, dict[str, float]] = defaultdict(lambda: {"credit": 0.0, "debit": 0.0, "count": 0})
    for r in working:
        cat = r["category"]
        cat_totals[cat]["credit"] = round(cat_totals[cat]["credit"] + r["credit"], decimals)
        cat_totals[cat]["debit"] = round(cat_totals[cat]["debit"] + r["debit"], decimals)
        cat_totals[cat]["count"] += 1

        month_key = r["date"][:7] if len(r["date"]) >= 7 else "Unknown"
        monthly_totals[month_key]["credit"] = round(monthly_totals[month_key]["credit"] + r["credit"], decimals)
        monthly_totals[month_key]["debit"] = round(monthly_totals[month_key]["debit"] + r["debit"], decimals)
        monthly_totals[month_key]["count"] += 1

    category_breakdown = sorted(
        [{"category": k, **v} for k, v in cat_totals.items()],
        key=lambda x: x["debit"] + x["credit"],
        reverse=True,
    )
    monthly_breakdown = sorted(
        [{"month": k, **v} for k, v in monthly_totals.items()],
        key=lambda x: x["month"],
    )

    summary = {
        "currency": currency.upper(),
        "opening_balance": opening_balance,
        "closing_balance": closing_balance,
        "total_credit": total_credit,
        "total_debit": total_debit,
        "net_cashflow": net_cashflow,
        "transactions_count": len(working),
        "checked_rows": checked_count,
        "verified_rows": verified_count,
        "mismatched_rows": mismatched_count,
        "reconciliation_score": reconciliation_score,
        "is_perfectly_balanced": mismatched_count == 0 and checked_count > 0,
        "category_breakdown": category_breakdown,
        "monthly_breakdown": monthly_breakdown,
    }
    return working, summary
