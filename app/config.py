from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"
DATA_DIR = BASE_DIR / "data"
TMP_DIR = BASE_DIR / "tmp_uploads"
ENV_PATH = BASE_DIR / ".env"

load_dotenv(ENV_PATH)

PLAN_CATALOG: dict[str, dict[str, Any]] = {
    "free": {
        "id": "free",
        "name_en": "Free",
        "name_vi": "Miễn phí",
        "price_usd": 0,
        "price_vnd": 0,
        "pages": 10,
        "bulk_merge": False,
        "api_access": False,
        "priority_ocr": False,
    },
    "starter": {
        "id": "starter",
        "name_en": "Starter",
        "name_vi": "Gói Starter",
        "price_usd": 15,
        "price_vnd": 149000,
        "pages": 400,
        "bulk_merge": True,
        "api_access": False,
        "priority_ocr": True,
    },
    "pro": {
        "id": "pro",
        "name_en": "Pro Business",
        "name_vi": "Gói Pro Kế toán",
        "price_usd": 39,
        "price_vnd": 399000,
        "pages": 2000,
        "bulk_merge": True,
        "api_access": True,
        "priority_ocr": True,
    },
}


class Settings:
    def __init__(self) -> None:
        self.reload()

    def reload(self) -> None:
        load_dotenv(ENV_PATH, override=True)
        self.brand_name: str = os.getenv("BRAND_NAME", "ExactStmt").strip() or "ExactStmt"
        self.site_url: str = os.getenv("SITE_URL", "https://exactstmt.com").strip().rstrip("/")
        self.default_lang: str = os.getenv("DEFAULT_LANG", "en").strip().lower()
        self.jwt_secret: str = (
            os.getenv("JWT_SECRET", "exactstmt-dev-secret-change-in-prod").strip()
            or "exactstmt-dev-secret-change-in-prod"
        )
        self.admin_email: str = os.getenv("ADMIN_EMAIL", "admin@exactstmt.com").strip().lower()
        self.admin_password: str = os.getenv("ADMIN_PASSWORD", "Admin@ExactStmt2026").strip()

        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "").strip()
        self.openai_base_url: str = (
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
            or "https://api.openai.com/v1"
        )
        self.openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

        self.guest_daily_pages: int = int(os.getenv("GUEST_DAILY_PAGES", "3"))
        self.free_monthly_pages: int = int(os.getenv("FREE_MONTHLY_PAGES", "10"))
        self.starter_monthly_pages: int = int(os.getenv("STARTER_MONTHLY_PAGES", "400"))
        self.pro_monthly_pages: int = int(os.getenv("PRO_MONTHLY_PAGES", "2000"))
        self.file_retention_minutes: int = int(os.getenv("FILE_RETENTION_MINUTES", "15"))

        self.lemonsqueezy_webhook_secret: str = os.getenv("LEMONSQUEEZY_WEBHOOK_SECRET", "").strip()
        self.lemonsqueezy_starter_url: str = os.getenv("LEMONSQUEEZY_STARTER_URL", "").strip()
        self.lemonsqueezy_pro_url: str = os.getenv("LEMONSQUEEZY_PRO_URL", "").strip()

        self.vietqr_bank_bin: str = os.getenv("VIETQR_BANK_BIN", "970422").strip()
        self.vietqr_bank_name: str = os.getenv("VIETQR_BANK_NAME", "MB Bank").strip()
        self.vietqr_account_no: str = os.getenv("VIETQR_ACCOUNT_NO", "0000000000").strip()
        self.vietqr_account_name: str = os.getenv("VIETQR_ACCOUNT_NAME", "EXACTSTMT VIETNAM").strip()
        self.vietqr_webhook_secret: str = os.getenv("VIETQR_WEBHOOK_SECRET", "").strip()
        self.timezone: str = os.getenv("TIMEZONE", "Asia/Ho_Chi_Minh").strip()

        PLAN_CATALOG["free"]["pages"] = self.free_monthly_pages
        PLAN_CATALOG["starter"]["pages"] = self.starter_monthly_pages
        PLAN_CATALOG["pro"]["pages"] = self.pro_monthly_pages

    @property
    def has_ai_ocr(self) -> bool:
        return bool(self.gemini_api_key or self.openai_api_key)

    def public_config(self) -> dict[str, Any]:
        return {
            "brand_name": self.brand_name,
            "site_url": self.site_url,
            "ai_ocr_ready": self.has_ai_ocr,
            "gemini_connected": bool(self.gemini_api_key),
            "gemini_model": self.gemini_model,
            "openai_connected": bool(self.openai_api_key),
            "openai_model": self.openai_model,
            "guest_daily_pages": self.guest_daily_pages,
            "file_retention_minutes": self.file_retention_minutes,
            "lemonsqueezy_ready": bool(self.lemonsqueezy_starter_url or self.lemonsqueezy_pro_url),
            "vietqr_bank_bin": self.vietqr_bank_bin,
            "vietqr_bank_name": self.vietqr_bank_name,
            "vietqr_account_no": self.vietqr_account_no,
            "vietqr_account_name": self.vietqr_account_name,
        }


def upsert_env_vars(updates: dict[str, str]) -> None:
    lines: list[str] = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines()
    existing: set[str] = set()
    out: list[str] = []
    for line in lines:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            key = s.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                existing.add(key)
                continue
        out.append(line)
    for k, v in updates.items():
        if k not in existing:
            out.append(f"{k}={v}")
    ENV_PATH.write_text("\n".join(out) + "\n", encoding="utf-8")


settings = Settings()
