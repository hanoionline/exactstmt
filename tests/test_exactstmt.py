from __future__ import annotations

import hashlib
import hmac
import io
import json
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.config import settings
from app.database import Database
import app.auth as auth_module
import app.main as main_module
from app.services.sample_generator import build_simple_pdf_from_pages, generate_sample_pdf


def make_client(tmp_dir: Path) -> TestClient:
    test_db = Database(db_path=tmp_dir / "test_exactstmt.db")
    main_module.db = test_db
    auth_module.db = test_db
    settings.brand_name = "ExactStmt"
    settings.site_url = "https://exactstmt.com"
    settings.gemini_api_key = ""
    settings.lemonsqueezy_webhook_secret = "ls_test_secret_2026"
    settings.vietqr_webhook_secret = "vqr_test_secret_2026"
    settings.guest_daily_pages = 3
    return TestClient(main_module.app)


def run_all_tests() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        client = make_client(Path(tmp))

        # 1. Health, Brand, 52+ Banks, 6 Guides, Favicon/OG, Security & Technical SEO
        r = client.get("/api/health")
        assert r.status_code == 200
        h = r.json()
        assert h["brand"] == "ExactStmt" and h["version"] == "2.0.0"
        assert h["banks_supported_seo"] >= 50 and h["guides_count"] == 6, h

        for path in (
            "/",
            "/vi",
            "/banks",
            "/guides",
            "/guides/why-smallpdf-breaks-bank-statements",
            "/guides/convert-vietcombank-techcombank-pdf-to-misa?lang=vi",
            "/security",
            "/pricing",
            "/login",
            "/register",
            "/static/favicon.svg",
            "/static/og-card.svg",
        ):
            res = client.get(path)
            assert res.status_code == 200, f"Failed {path}: {res.status_code}"

        # Verify hreflang, canonical & OpenGraph on Homepage
        home_html = client.get("/").text
        assert 'hreflang="en"' in home_html and 'hreflang="vi"' in home_html
        assert "ExactStmt" in home_html and "/static/og-card.svg" in home_html

        # Verify noindex on login page
        assert 'content="noindex, nofollow"' in client.get("/login").text

        # Verify Programmatic SEO bank pages & enriched sitemap
        r_vcb = client.get("/convert/vietcombank-pdf-sang-excel")
        assert r_vcb.status_code == 200 and "Vietcombank" in r_vcb.text and "FAQPage" in r_vcb.text
        assert client.get("/convert/nab-pdf-to-excel").status_code == 200
        assert client.get("/convert/msb-pdf-sang-excel").status_code == 200

        r_sm = client.get("/sitemap.xml")
        assert r_sm.status_code == 200
        assert "/guides/convert-vietcombank-techcombank-pdf-to-misa" in r_sm.text
        assert "/security" in r_sm.text and "/convert/nab-pdf-to-excel" in r_sm.text

        # 2. Sample real PDF conversion (Vietcombank VND & Chase USD) -> 100% Balance Verified
        r_smp_vcb = client.post("/api/convert/sample", json={"sample_type": "vietcombank"})
        assert r_smp_vcb.status_code == 200
        vcb_conv = r_smp_vcb.json()["conversion"]
        assert vcb_conv["currency"] == "VND"
        assert vcb_conv["summary"]["opening_balance"] == 50000000
        assert vcb_conv["summary"]["closing_balance"] == 77000000
        assert vcb_conv["reconciliation_score"] == 100.0
        assert not vcb_conv["transactions"][0]["description"].endswith(" 0")

        r_smp_chase = client.post("/api/convert/sample", json={"sample_type": "chase"})
        assert r_smp_chase.status_code == 200
        chase_conv = r_smp_chase.json()["conversion"]
        assert chase_conv["reconciliation_score"] == 100.0

        # 3. Export all 5 accounting formats & verify ExactStmt branding in Excel
        cid = vcb_conv["id"]
        r_xlsx = client.get(f"/api/conversions/{cid}/export?format=xlsx")
        assert r_xlsx.status_code == 200 and r_xlsx.content[:2] == b"PK"
        wb = load_workbook(io.BytesIO(r_xlsx.content))
        assert "EXACTSTMT" in str(wb["Summary & Cashflow"]["A1"].value)
        assert set(wb.sheetnames) == {"Summary & Cashflow", "Transactions", "Audit Log"}

        assert client.get(f"/api/conversions/{cid}/export?format=misa").status_code == 200
        assert client.get(f"/api/conversions/{cid}/export?format=csv").content.startswith(b"\xef\xbb\xbf")
        assert "Date,Description,Credit,Debit" in client.get(f"/api/conversions/{cid}/export?format=quickbooks").text
        assert "*Date,*Amount,Payee,Description,Reference" in client.get(f"/api/conversions/{cid}/export?format=xero").text

        # 4. Balance mismatch detection + Inline Edit fix + Privacy Purge
        broken_pdf = build_simple_pdf_from_pages(
            [[
                "CHASE BUSINESS CHECKING Currency: USD",
                "Opening Balance: $1,000.00",
                "11/01/2026  STRIPE PAYOUT              0.00      500.00    1,500.00",
                "11/02/2026  AWS BILLING (OCR TYPO)     100.00    0.00      1,350.00",
                "Closing Balance: $1,350.00",
            ]]
        )
        r_up = client.post("/api/convert", files={"files": ("broken.pdf", broken_pdf, "application/pdf")})
        assert r_up.status_code == 200
        broken_conv = r_up.json()["conversion"]
        assert broken_conv["mismatched_rows"] == 1

        fixed_txs = broken_conv["transactions"]
        fixed_txs[1]["balance"] = 1400.0
        r_fix = client.put(
            f"/api/conversions/{broken_conv['id']}/transactions",
            json={"transactions": fixed_txs},
        )
        assert r_fix.status_code == 200 and r_fix.json()["conversion"]["reconciliation_score"] == 100.0
        assert client.delete(f"/api/conversions/{broken_conv['id']}").status_code == 200
        assert client.get(f"/api/conversions/{broken_conv['id']}").status_code == 404

        # 5. Encrypted PDF handling
        _, plain_chase = generate_sample_pdf("chase")
        enc_pdf = build_simple_pdf_from_pages(
            [[
                "VIETCOMBANK Currency: VND",
                "So du dau ky: 10.000.000",
                "05/11/2026  DOANH THU BAN HANG   0           5.000.000   15.000.000",
            ]],
            password="secret123",
        )
        assert client.post("/api/convert", files={"files": ("locked.pdf", enc_pdf, "application/pdf")}).status_code == 422
        r_ok_pwd = client.post(
            "/api/convert",
            files={"files": ("locked.pdf", enc_pdf, "application/pdf")},
            data={"password": "secret123"},
        )
        assert r_ok_pwd.status_code == 200 and r_ok_pwd.json()["conversion"]["reconciliation_score"] == 100.0

        # 6. Auth, VietQR Webhook (EX order code), Lemon Squeezy HMAC Webhook & Pro REST API (ex_live_)
        r_reg = client.post(
            "/api/auth/register",
            json={"email": "cfo@exactstmt.com", "password": "Password123", "full_name": "Lan CFO"},
        )
        assert r_reg.status_code == 200 and r_reg.json()["user"]["api_key"].startswith("ex_live_")

        r_qr = client.post("/api/billing/vietqr", json={"plan_id": "starter"})
        assert r_qr.status_code == 200
        order_code = r_qr.json()["order"]["order_code"]
        assert order_code.startswith("EX")

        r_vqr_wh = client.post(
            "/api/webhooks/vietqr",
            headers={"Authorization": "Apikey vqr_test_secret_2026"},
            json={"content": f"CK {order_code}", "transferAmount": r_qr.json()["order"]["amount"]},
        )
        assert r_vqr_wh.status_code == 200 and r_vqr_wh.json()["order"]["status"] == "paid"

        r_ls = client.post("/api/billing/lemonsqueezy", json={"plan_id": "pro"})
        ls_order = r_ls.json()["order"]["order_code"]
        ls_payload = json.dumps(
            {
                "meta": {"event_name": "order_created", "custom_data": {"order_code": ls_order, "plan_id": "pro"}},
                "data": {"id": "ls_9911", "attributes": {"user_email": "cfo@exactstmt.com"}},
            }
        ).encode("utf-8")
        ls_sig = hmac.new(b"ls_test_secret_2026", ls_payload, hashlib.sha256).hexdigest()
        r_ls_wh = client.post(
            "/api/webhooks/lemonsqueezy",
            content=ls_payload,
            headers={"X-Signature": ls_sig, "Content-Type": "application/json"},
        )
        assert r_ls_wh.status_code == 200 and r_ls_wh.json()["order"]["status"] == "paid"

        me = client.get("/api/auth/me").json()["user"]
        api_client = TestClient(main_module.app)
        r_v1 = api_client.post(
            "/api/v1/convert",
            headers={"Authorization": f"Bearer {me['api_key']}"},
            files={"file": ("chase.pdf", plain_chase, "application/pdf")},
        )
        assert r_v1.status_code == 200 and r_v1.json()["conversion"]["reconciliation_score"] == 100.0

        # 7. Admin Console
        admin_client = TestClient(main_module.app)
        r_adm = admin_client.post(
            "/api/auth/login",
            json={"email": settings.admin_email, "password": settings.admin_password},
        )
        assert r_adm.status_code == 200 and r_adm.json()["user"]["is_admin"] is True
        assert admin_client.get("/admin").status_code == 200

        print("✅ ALL 7 EXACTSTMT.COM V2.0 COMMERCIAL & SEO TEST SUITES PASSED!")


if __name__ == "__main__":
    run_all_tests()
