from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo

import bcrypt

from app.config import DATA_DIR, PLAN_CATALOG, settings


def now_dt() -> datetime:
    try:
        return datetime.now(ZoneInfo(settings.timezone))
    except Exception:
        return datetime.now()


def now_iso() -> str:
    return now_dt().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path or (DATA_DIR / "exactstmt.db")
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL,
                    plan TEXT NOT NULL DEFAULT 'free',
                    credits_remaining INTEGER NOT NULL DEFAULT 10,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    api_key TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS guest_usage (
                    guest_key TEXT NOT NULL,
                    usage_date TEXT NOT NULL,
                    pages_used INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (guest_key, usage_date)
                );

                CREATE TABLE IF NOT EXISTS conversions (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER,
                    guest_key TEXT DEFAULT '',
                    bank_slug TEXT DEFAULT 'auto',
                    bank_name TEXT DEFAULT 'Auto-Detected Bank',
                    currency TEXT DEFAULT 'USD',
                    filenames_json TEXT NOT NULL,
                    pages_count INTEGER NOT NULL DEFAULT 1,
                    transactions_count INTEGER NOT NULL DEFAULT 0,
                    parser_engine TEXT NOT NULL DEFAULT 'hybrid_deterministic',
                    reconciliation_score REAL NOT NULL DEFAULT 100.0,
                    mismatched_rows INTEGER NOT NULL DEFAULT 0,
                    summary_json TEXT NOT NULL,
                    transactions_json TEXT NOT NULL,
                    purged INTEGER NOT NULL DEFAULT 0,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS payment_orders (
                    order_code TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    provider TEXT NOT NULL,
                    plan_id TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    pages_to_add INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    external_ref TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    paid_at TEXT DEFAULT '',
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE INDEX IF NOT EXISTS idx_conversions_user ON conversions(user_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_conversions_expires ON conversions(purged, expires_at);
                CREATE INDEX IF NOT EXISTS idx_payments_user ON payment_orders(user_id, created_at);
                """
            )
        self.ensure_admin_user()

    def ensure_admin_user(self) -> None:
        with self.connect() as conn:
            row = conn.execute("SELECT id FROM users WHERE is_admin = 1 LIMIT 1").fetchone()
            if row is not None:
                return
            ts = now_iso()
            pw_hash = bcrypt.hashpw(settings.admin_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            api_key = f"ex_live_{secrets.token_hex(16)}"
            conn.execute(
                """
                INSERT OR IGNORE INTO users (
                    email, full_name, password_hash, plan, credits_remaining,
                    is_admin, api_key, created_at, updated_at
                ) VALUES (?, 'Platform Admin', ?, 'pro', 99999, 1, ?, ?, ?)
                """,
                (settings.admin_email, pw_hash, api_key, ts, ts),
            )

    # --- Users ---
    def create_user(self, email: str, password: str, full_name: str = "") -> dict[str, Any]:
        clean_email = email.strip().lower()
        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        ts = now_iso()
        api_key = f"ex_live_{secrets.token_hex(16)}"
        initial_pages = PLAN_CATALOG["free"]["pages"]
        with self.connect() as conn:
            exists = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
            if exists:
                raise ValueError("Email already registered / Email này đã được đăng ký.")
            cur = conn.execute(
                """
                INSERT INTO users (
                    email, full_name, password_hash, plan, credits_remaining,
                    is_admin, api_key, created_at, updated_at
                ) VALUES (?, ?, ?, 'free', ?, 0, ?, ?, ?)
                """,
                (clean_email, full_name.strip() or clean_email.split("@")[0], pw_hash, initial_pages, api_key, ts, ts),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._safe_user(dict(row))

    def authenticate_user(self, email: str, password: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
            if not row:
                return None
            if not bcrypt.checkpw(password.encode("utf-8"), row["password_hash"].encode("utf-8")):
                return None
            return self._safe_user(dict(row))

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._safe_user(dict(row)) if row else None

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
            return self._safe_user(dict(row)) if row else None

    def get_user_by_api_key(self, api_key: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE api_key = ?", (api_key.strip(),)).fetchone()
            return self._safe_user(dict(row)) if row else None

    def regenerate_api_key(self, user_id: int) -> str:
        new_key = f"ex_live_{secrets.token_hex(16)}"
        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET api_key = ?, updated_at = ? WHERE id = ?",
                (new_key, now_iso(), user_id),
            )
        return new_key

    def deduct_user_pages(self, user_id: int, pages: int) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT credits_remaining FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                raise ValueError("User not found")
            remaining = int(row["credits_remaining"])
            if remaining < pages:
                raise PermissionError(
                    f"Không đủ trang ({remaining} trang còn lại, cần {pages} trang). Vui lòng nâng cấp gói."
                )
            new_balance = remaining - pages
            conn.execute(
                "UPDATE users SET credits_remaining = ?, updated_at = ? WHERE id = ?",
                (new_balance, now_iso(), user_id),
            )
            return new_balance

    def upgrade_user_plan(self, user_id: int, plan_id: str, add_pages: int | None = None) -> dict[str, Any]:
        plan = PLAN_CATALOG.get(plan_id, PLAN_CATALOG["starter"])
        pages_delta = add_pages if add_pages is not None else int(plan["pages"])
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET plan = ?, credits_remaining = credits_remaining + ?, updated_at = ?
                WHERE id = ?
                """,
                (plan["id"], pages_delta, now_iso(), user_id),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._safe_user(dict(row))

    def adjust_user_credits(self, user_id: int, delta_pages: int, plan_id: str | None = None) -> dict[str, Any]:
        with self.connect() as conn:
            if plan_id and plan_id in PLAN_CATALOG:
                conn.execute(
                    "UPDATE users SET plan = ?, credits_remaining = MAX(0, credits_remaining + ?), updated_at = ? WHERE id = ?",
                    (plan_id, delta_pages, now_iso(), user_id),
                )
            else:
                conn.execute(
                    "UPDATE users SET credits_remaining = MAX(0, credits_remaining + ?), updated_at = ? WHERE id = ?",
                    (delta_pages, now_iso(), user_id),
                )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._safe_user(dict(row))

    def list_users(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [self._safe_user(dict(r)) for r in rows]

    @staticmethod
    def _safe_user(u: dict[str, Any]) -> dict[str, Any]:
        u.pop("password_hash", None)
        u["is_admin"] = bool(u.get("is_admin"))
        return u

    # --- Guest Quota ---
    def get_guest_pages_used(self, guest_key: str) -> int:
        today = now_dt().strftime("%Y-%m-%d")
        with self.connect() as conn:
            row = conn.execute(
                "SELECT pages_used FROM guest_usage WHERE guest_key = ? AND usage_date = ?",
                (guest_key, today),
            ).fetchone()
            return int(row["pages_used"]) if row else 0

    def consume_guest_pages(self, guest_key: str, pages: int) -> int:
        today = now_dt().strftime("%Y-%m-%d")
        used = self.get_guest_pages_used(guest_key)
        limit = settings.guest_daily_pages
        if used + pages > limit:
            raise PermissionError(
                f"Khách vãng lai được miễn phí {limit} trang/ngày (đã dùng {used}/{limit}). "
                f"Đăng ký miễn phí để nhận thêm {settings.free_monthly_pages} trang ngay!"
            )
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO guest_usage (guest_key, usage_date, pages_used)
                VALUES (?, ?, ?)
                ON CONFLICT(guest_key, usage_date) DO UPDATE SET pages_used = pages_used + excluded.pages_used
                """,
                (guest_key, today, pages),
            )
        return used + pages

    # --- Conversions ---
    def save_conversion(
        self,
        *,
        conversion_id: str,
        user_id: int | None,
        guest_key: str,
        bank_slug: str,
        bank_name: str,
        currency: str,
        filenames: list[str],
        pages_count: int,
        parser_engine: str,
        summary: dict[str, Any],
        transactions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        ts = now_iso()
        exp = (now_dt() + timedelta(minutes=settings.file_retention_minutes)).strftime("%Y-%m-%d %H:%M:%S")
        score = float(summary.get("reconciliation_score", 100.0))
        mismatches = int(summary.get("mismatched_rows", 0))
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO conversions (
                    id, user_id, guest_key, bank_slug, bank_name, currency,
                    filenames_json, pages_count, transactions_count, parser_engine,
                    reconciliation_score, mismatched_rows, summary_json,
                    transactions_json, purged, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    conversion_id,
                    user_id,
                    guest_key,
                    bank_slug,
                    bank_name,
                    currency,
                    json.dumps(filenames, ensure_ascii=False),
                    pages_count,
                    len(transactions),
                    parser_engine,
                    score,
                    mismatches,
                    json.dumps(summary, ensure_ascii=False),
                    json.dumps(transactions, ensure_ascii=False),
                    exp,
                    ts,
                ),
            )
        return self.get_conversion(conversion_id)  # type: ignore[return-value]

    def get_conversion(self, conversion_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM conversions WHERE id = ?", (conversion_id,)).fetchone()
            if not row:
                return None
            return self._hydrate_conversion(dict(row))

    def update_conversion_transactions(
        self,
        conversion_id: str,
        transactions: list[dict[str, Any]],
        summary: dict[str, Any],
    ) -> dict[str, Any] | None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE conversions
                SET transactions_count = ?, reconciliation_score = ?, mismatched_rows = ?,
                    summary_json = ?, transactions_json = ?
                WHERE id = ? AND purged = 0
                """,
                (
                    len(transactions),
                    float(summary.get("reconciliation_score", 100.0)),
                    int(summary.get("mismatched_rows", 0)),
                    json.dumps(summary, ensure_ascii=False),
                    json.dumps(transactions, ensure_ascii=False),
                    conversion_id,
                ),
            )
        return self.get_conversion(conversion_id)

    def purge_conversion(self, conversion_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE conversions
                SET purged = 1, transactions_json = '[]'
                WHERE id = ?
                """,
                (conversion_id,),
            )
            return cur.rowcount > 0

    def purge_expired_conversions(self) -> int:
        ts = now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE conversions
                SET purged = 1, transactions_json = '[]'
                WHERE purged = 0 AND expires_at <= ?
                """,
                (ts,),
            )
            return cur.rowcount

    def list_conversions(self, user_id: int | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM conversions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM conversions ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
            return [self._hydrate_conversion(dict(r), include_rows=False) for r in rows]

    @staticmethod
    def _hydrate_conversion(item: dict[str, Any], include_rows: bool = True) -> dict[str, Any]:
        item["filenames"] = json.loads(item.pop("filenames_json") or "[]")
        item["summary"] = json.loads(item.pop("summary_json") or "{}")
        raw_tx = item.pop("transactions_json") or "[]"
        item["transactions"] = json.loads(raw_tx) if include_rows else []
        item["purged"] = bool(item.get("purged"))
        return item

    # --- Payment Orders ---
    def create_payment_order(
        self,
        *,
        user_id: int,
        provider: str,
        plan_id: str,
        amount: int,
        currency: str,
        pages_to_add: int,
    ) -> dict[str, Any]:
        order_code = f"EX{secrets.token_hex(4).upper()}"
        ts = now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO payment_orders (
                    order_code, user_id, provider, plan_id, amount,
                    currency, pages_to_add, status, external_ref, created_at, paid_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', '', ?, '')
                """,
                (order_code, user_id, provider, plan_id, amount, currency, pages_to_add, ts),
            )
            row = conn.execute("SELECT * FROM payment_orders WHERE order_code = ?", (order_code,)).fetchone()
            return dict(row)

    def complete_payment_order(self, order_code: str, external_ref: str = "") -> dict[str, Any] | None:
        ts = now_iso()
        order: dict[str, Any] | None = None
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM payment_orders WHERE order_code = ?", (order_code.strip().upper(),)
            ).fetchone()
            if not row:
                return None
            order = dict(row)
            if order["status"] == "paid":
                return order
            conn.execute(
                "UPDATE payment_orders SET status = 'paid', external_ref = ?, paid_at = ? WHERE order_code = ?",
                (external_ref, ts, order["order_code"]),
            )
            order["status"] = "paid"
            order["external_ref"] = external_ref
            order["paid_at"] = ts

        # Upgrade user plan outside the payment transaction lock
        self.upgrade_user_plan(order["user_id"], order["plan_id"], add_pages=order["pages_to_add"])
        return order

    def list_payment_orders(self, user_id: int | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM payment_orders WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM payment_orders ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
            return [dict(r) for r in rows]

    # --- Admin Analytics ---
    def get_admin_metrics(self) -> dict[str, Any]:
        with self.connect() as conn:
            total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            paid_users = conn.execute("SELECT COUNT(*) FROM users WHERE plan != 'free' AND is_admin = 0").fetchone()[0]
            total_conversions = conn.execute("SELECT COUNT(*) FROM conversions").fetchone()[0]
            total_pages = conn.execute("SELECT COALESCE(SUM(pages_count), 0) FROM conversions").fetchone()[0]
            ai_conversions = conn.execute(
                "SELECT COUNT(*) FROM conversions WHERE parser_engine LIKE '%gemini%' OR parser_engine LIKE '%openai%'"
            ).fetchone()[0]
            rev_usd = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM payment_orders WHERE status = 'paid' AND currency = 'USD'"
            ).fetchone()[0]
            rev_vnd = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM payment_orders WHERE status = 'paid' AND currency = 'VND'"
            ).fetchone()[0]
            return {
                "total_users": total_users,
                "paid_users": paid_users,
                "total_conversions": total_conversions,
                "total_pages_processed": int(total_pages or 0),
                "ai_ocr_ratio": round((ai_conversions / total_conversions) * 100, 1) if total_conversions else 0.0,
                "revenue_usd": int(rev_usd or 0),
                "revenue_vnd": int(rev_vnd or 0),
            }


db = Database()
