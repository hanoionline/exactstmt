from __future__ import annotations

import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.auth import (
    GUEST_COOKIE,
    clear_session_cookie,
    get_current_user_optional,
    get_guest_key,
    require_admin,
    require_user,
    set_session_cookie,
)
from app.config import APP_DIR, PLAN_CATALOG, settings, upsert_env_vars
from app.data.guides import get_guide, list_guides
from app.data.i18n import add_seo_bank, get_i18n, get_seo_bank, load_seo_banks
from app.database import db
from app.services.billing import (
    create_lemonsqueezy_order,
    create_vietqr_order,
    handle_lemonsqueezy_webhook,
    handle_vietqr_webhook,
    verify_lemonsqueezy_signature,
)
from app.services.cleanup import zero_retention_loop
from app.services.exporter import (
    export_csv_bytes,
    export_excel_workbook,
    export_misa_excel,
    export_quickbooks_csv,
    export_xero_csv,
)
from app.services.pdf_engine import (
    PdfInvalidPasswordError,
    PdfPasswordRequiredError,
    extract_and_reconcile_pdfs,
)
from app.services.reconciler import reconcile_transactions
from app.services.sample_generator import generate_sample_pdf

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)

TEMPLATES = Jinja2Templates(directory=str(APP_DIR / "templates"))
STATIC_DIR = APP_DIR / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    worker = asyncio.create_task(zero_retention_loop(db=db, interval_seconds=120))
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="ExactStmt — 100% Balance-Verified Bank Statement PDF to Excel SaaS",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_cache_and_security_headers(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/static/"):
        resp.headers.setdefault("Cache-Control", "public, max-age=86400")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return resp


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Helpers & Pydantic Schemas
# ---------------------------------------------------------------------------
def _detect_lang(request: Request, explicit_lang: str | None = None) -> str:
    if explicit_lang in {"en", "vi"}:
        return explicit_lang
    q = request.query_params.get("lang", "").lower()
    if q in {"en", "vi"}:
        return q
    c = request.cookies.get("sf_lang", "").lower()
    if c in {"en", "vi"}:
        return c
    return settings.default_lang if settings.default_lang in {"en", "vi"} else "en"


def _base_ctx(request: Request, lang: str | None = None, **extra: Any) -> dict[str, Any]:
    active_lang = _detect_lang(request, lang)
    user = get_current_user_optional(request)
    guest_key = get_guest_key(request)
    guest_used = db.get_guest_pages_used(guest_key)
    quota = {
        "is_authenticated": bool(user),
        "plan": user["plan"] if user else "guest",
        "remaining": user["credits_remaining"] if user else max(0, settings.guest_daily_pages - guest_used),
        "limit": PLAN_CATALOG.get(user["plan"], PLAN_CATALOG["free"])["pages"] if user else settings.guest_daily_pages,
    }
    ctx: dict[str, Any] = {
        "request": request,
        "t": get_i18n(active_lang),
        "lang": active_lang,
        "brand": settings.brand_name,
        "site_url": settings.site_url,
        "user": user,
        "quota": quota,
        "plans": PLAN_CATALOG,
        "sys": settings.public_config(),
    }
    ctx.update(extra)
    return ctx


def _resolve_bank_slug(raw_slug: str) -> dict[str, Any] | None:
    clean = raw_slug.strip().lower()
    exact = get_seo_bank(clean)
    if exact:
        return exact
    # Handle SEO-friendly URLs like /convert/chase-pdf-to-excel or /convert/vietcombank-pdf-sang-excel
    stripped = clean
    for suffix in (
        "-bank-statement-pdf-to-excel",
        "-statement-pdf-to-excel",
        "-pdf-to-excel",
        "-pdf-sang-excel",
        "-to-excel",
        "-to-csv",
        "-statement-to-excel",
    ):
        if stripped.endswith(suffix):
            stripped = stripped[: -len(suffix)]
            break
    return get_seo_bank(stripped)


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


class SampleConvertRequest(BaseModel):
    sample_type: str = "chase"
    bank_slug: str = "auto"


class UpdateTransactionsRequest(BaseModel):
    transactions: list[dict[str, Any]]
    opening_balance: float | None = None
    closing_balance: float | None = None


class CreateCheckoutRequest(BaseModel):
    plan_id: str


class AdminSettingsRequest(BaseModel):
    brand_name: str | None = None
    site_url: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str | None = None
    lemonsqueezy_webhook_secret: str | None = None
    lemonsqueezy_starter_url: str | None = None
    lemonsqueezy_pro_url: str | None = None
    vietqr_bank_bin: str | None = None
    vietqr_bank_name: str | None = None
    vietqr_account_no: str | None = None
    vietqr_account_name: str | None = None
    vietqr_webhook_secret: str | None = None


class AdminCreditAdjustRequest(BaseModel):
    delta_pages: int = 0
    plan_id: str | None = None


class AdminAddBankRequest(BaseModel):
    slug: str
    name: str
    country: str = "Global"
    currency: str = "USD"
    date_format: str = "DD/MM/YYYY"
    sample_type: str = "chase"
    quirk_en: str = ""
    quirk_vi: str = ""


# ---------------------------------------------------------------------------
# SSR Marketing & Programmatic SEO Pages
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def page_home(request: Request) -> HTMLResponse:
    banks = load_seo_banks()
    featured_banks = banks[:12]
    resp = TEMPLATES.TemplateResponse(
        request,
        "home.html",
        _base_ctx(
            request,
            featured_banks=featured_banks,
            featured_guides=list_guides()[:3],
            total_banks_count=len(banks),
            active_bank=None,
            page_title=f"{settings.brand_name} — Bank Statement PDF to Excel Converter (100% Balance-Verified)",
            meta_desc="Convert PDF bank statements to mathematically reconciled Excel, CSV, QuickBooks, Xero & MISA in seconds. Supports digital, password-protected & scanned PDFs.",
            canonical_path="/",
            hreflang_en="/",
            hreflang_vi="/vi",
        ),
    )
    if request.query_params.get("lang") in {"en", "vi"}:
        resp.set_cookie("sf_lang", request.query_params["lang"], max_age=365 * 86400, path="/")
    return resp


@app.get("/vi", response_class=HTMLResponse)
async def page_home_vi(request: Request) -> HTMLResponse:
    banks = load_seo_banks()
    resp = TEMPLATES.TemplateResponse(
        request,
        "home.html",
        _base_ctx(
            request,
            lang="vi",
            featured_banks=banks[:12],
            featured_guides=list_guides()[:3],
            total_banks_count=len(banks),
            active_bank=None,
            page_title=f"{settings.brand_name} — Chuyển Sao Kê Ngân Hàng PDF sang Excel Khớp Số Dư 100%",
            meta_desc="Chuyển đổi sao kê PDF Vietcombank, Techcombank, MB Bank, ACB, Chase, HSBC sang Excel, MISA, QuickBooks, Xero chuẩn xác tuyệt đối.",
            canonical_path="/vi",
            hreflang_en="/",
            hreflang_vi="/vi",
        ),
    )
    resp.set_cookie("sf_lang", "vi", max_age=365 * 86400, path="/")
    return resp


@app.get("/security", response_class=HTMLResponse)
async def page_security(request: Request) -> HTMLResponse:
    lang = _detect_lang(request)
    return TEMPLATES.TemplateResponse(
        request,
        "security.html",
        _base_ctx(
            request,
            lang=lang,
            page_title=f"{'Bảo mật & Quyền riêng tư' if lang == 'vi' else 'Security & Zero-Retention Privacy'} — {settings.brand_name}",
            meta_desc="Learn how ExactStmt protects sensitive bank statements with TLS encryption, RAM-only password unlock, and 15-minute automatic purge.",
            canonical_path="/security",
            hreflang_en="/security?lang=en",
            hreflang_vi="/security?lang=vi",
        ),
    )


@app.get("/guides", response_class=HTMLResponse)
async def page_guides(request: Request) -> HTMLResponse:
    lang = _detect_lang(request)
    return TEMPLATES.TemplateResponse(
        request,
        "guides.html",
        _base_ctx(
            request,
            lang=lang,
            guides=list_guides(),
            page_title=f"{'Hướng dẫn Chuyển đổi Sao kê PDF sang Excel' if lang == 'vi' else 'Bank Statement Conversion & Bookkeeping Guides'} — {settings.brand_name}",
            meta_desc="Step-by-step bookkeeping guides on converting PDF bank statements to Excel, QuickBooks, Xero, and MISA without formatting errors.",
            canonical_path="/guides",
            hreflang_en="/guides?lang=en",
            hreflang_vi="/guides?lang=vi",
        ),
    )


@app.get("/guides/{slug}", response_class=HTMLResponse)
async def page_guide_detail(request: Request, slug: str) -> HTMLResponse:
    guide = get_guide(slug)
    if not guide:
        raise HTTPException(status_code=404, detail="Guide not found")
    lang = _detect_lang(request)
    title = guide["title_vi"] if lang == "vi" else guide["title_en"]
    desc = guide["summary_vi"] if lang == "vi" else guide["summary_en"]
    return TEMPLATES.TemplateResponse(
        request,
        "guide_detail.html",
        _base_ctx(
            request,
            lang=lang,
            guide=guide,
            related_bank_obj=get_seo_bank(guide["related_bank"]),
            page_title=f"{title} — {settings.brand_name}",
            meta_desc=desc,
            og_type="article",
            canonical_path=f"/guides/{guide['slug']}",
            hreflang_en=f"/guides/{guide['slug']}?lang=en",
            hreflang_vi=f"/guides/{guide['slug']}?lang=vi",
        ),
    )


@app.get("/banks", response_class=HTMLResponse)
async def page_banks_directory(request: Request) -> HTMLResponse:
    banks = load_seo_banks()
    by_country: dict[str, list[dict[str, Any]]] = {}
    for b in banks:
        by_country.setdefault(b["country"], []).append(b)
    return TEMPLATES.TemplateResponse(
        request,
        "banks_directory.html",
        _base_ctx(
            request,
            banks_by_country=by_country,
            total_banks_count=len(banks),
            page_title=f"Supported Banks Directory ({len(banks)}+ Banks) — {settings.brand_name}",
            meta_desc="Convert PDF bank statements from Vietcombank, Techcombank, MB Bank, Chase, Bank of America, HSBC, Barclays, DBS, Revolut and 1,000+ institutions.",
            canonical_path="/banks",
        ),
    )


@app.get("/convert/{slug}", response_class=HTMLResponse)
async def page_bank_pseo(request: Request, slug: str) -> HTMLResponse:
    bank = _resolve_bank_slug(slug)
    if not bank:
        raise HTTPException(status_code=404, detail="Bank converter page not found")
    lang = _detect_lang(request, "vi" if slug.endswith("-pdf-sang-excel") else None)
    all_banks = load_seo_banks()
    related = [b for b in all_banks if b["slug"] != bank["slug"] and b["country"] == bank["country"]][:6]
    if len(related) < 6:
        related.extend([b for b in all_banks if b["slug"] != bank["slug"] and b not in related][: 6 - len(related)])

    if lang == "vi":
        title = f"Chuyển Sao Kê {bank['name']} PDF sang Excel & MISA Khớp 100% — {settings.brand_name}"
        desc = f"Chuyển đổi sao kê ngân hàng {bank['name']} ({bank['currency']}) từ PDF sang Excel, CSV, MISA trong 3 giây. {bank['quirk_vi']}"
    else:
        title = f"Convert {bank['name']} PDF Bank Statement to Excel & CSV — {settings.brand_name}"
        desc = f"Instantly convert {bank['name']} ({bank['currency']}) PDF bank statements into reconciled Excel, CSV, QuickBooks, and Xero spreadsheets. {bank['quirk_en']}"

    return TEMPLATES.TemplateResponse(
        request,
        "bank_landing.html",
        _base_ctx(
            request,
            lang=lang,
            bank=bank,
            active_bank=bank,
            related_banks=related,
            page_title=title,
            meta_desc=desc,
            canonical_path=f"/convert/{bank['slug']}-{'pdf-sang-excel' if lang == 'vi' and bank['country'] == 'Vietnam' else 'pdf-to-excel'}",
            hreflang_en=f"/convert/{bank['slug']}-pdf-to-excel",
            hreflang_vi=f"/convert/{bank['slug']}-{'pdf-sang-excel' if bank['country'] == 'Vietnam' else 'pdf-to-excel?lang=vi'}",
        ),
    )


@app.get("/pricing", response_class=HTMLResponse)
async def page_pricing(request: Request) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(
        request,
        "pricing.html",
        _base_ctx(
            request,
            page_title=f"Pricing — {settings.brand_name}",
            meta_desc="Transparent page-based pricing for accountants and businesses. Pay via Card/PayPal (USD) or instant VietQR (VND).",
            canonical_path="/pricing",
        ),
    )


@app.get("/login", response_class=HTMLResponse)
async def page_login(request: Request) -> HTMLResponse:
    if get_current_user_optional(request):
        return RedirectResponse(url="/dashboard", status_code=302)  # type: ignore[return-value]
    return TEMPLATES.TemplateResponse(
        request,
        "login.html",
        _base_ctx(request, mode="login", page_title=f"Sign In — {settings.brand_name}", canonical_path="/login", robots_meta="noindex, nofollow"),
    )


@app.get("/register", response_class=HTMLResponse)
async def page_register(request: Request) -> HTMLResponse:
    if get_current_user_optional(request):
        return RedirectResponse(url="/dashboard", status_code=302)  # type: ignore[return-value]
    return TEMPLATES.TemplateResponse(
        request,
        "login.html",
        _base_ctx(request, mode="register", page_title=f"Create Free Account — {settings.brand_name}", canonical_path="/register", robots_meta="noindex, nofollow"),
    )


@app.get("/dashboard", response_class=HTMLResponse)
async def page_dashboard(request: Request) -> HTMLResponse:
    user = get_current_user_optional(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)  # type: ignore[return-value]
    conversions = db.list_conversions(user_id=user["id"], limit=30)
    orders = db.list_payment_orders(user_id=user["id"], limit=20)
    return TEMPLATES.TemplateResponse(
        request,
        "dashboard.html",
        _base_ctx(
            request,
            conversions=conversions,
            orders=orders,
            page_title=f"Account Dashboard — {settings.brand_name}",
            canonical_path="/dashboard",
            robots_meta="noindex, nofollow",
        ),
    )


@app.get("/admin", response_class=HTMLResponse)
async def page_admin(request: Request) -> HTMLResponse:
    user = get_current_user_optional(request)
    if not user or not user.get("is_admin"):
        return RedirectResponse(url="/login", status_code=302)  # type: ignore[return-value]
    return TEMPLATES.TemplateResponse(
        request,
        "admin.html",
        _base_ctx(
            request,
            metrics=db.get_admin_metrics(),
            users=db.list_users(limit=100),
            orders=db.list_payment_orders(limit=50),
            conversions=db.list_conversions(limit=30),
            banks=load_seo_banks(),
            page_title=f"Admin Console — {settings.brand_name}",
            canonical_path="/admin",
            robots_meta="noindex, nofollow",
        ),
    )


@app.get("/sitemap.xml")
async def sitemap_xml() -> Response:
    base = settings.site_url
    urls = [
        f"{base}/",
        f"{base}/vi",
        f"{base}/banks",
        f"{base}/guides",
        f"{base}/security",
        f"{base}/pricing",
    ]
    for g in list_guides():
        urls.append(f"{base}/guides/{g['slug']}")
    for b in load_seo_banks():
        urls.append(f"{base}/convert/{b['slug']}-pdf-to-excel")
        if b["country"] == "Vietnam":
            urls.append(f"{base}/convert/{b['slug']}-pdf-sang-excel")
    xml_entries = "\n".join(
        f"  <url><loc>{u}</loc><changefreq>weekly</changefreq><priority>0.8</priority></url>"
        for u in urls
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{xml_entries}\n</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml")


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt() -> str:
    return f"User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /dashboard\nDisallow: /api/\nSitemap: {settings.site_url}/sitemap.xml\n"


# ---------------------------------------------------------------------------
# Health & Authentication APIs
# ---------------------------------------------------------------------------
@app.get("/api/health")
async def api_health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "2.0.0",
        "brand": settings.brand_name,
        "banks_supported_seo": len(load_seo_banks()),
        "guides_count": len(list_guides()),
        "system": settings.public_config(),
    }


@app.post("/api/auth/register")
async def api_register(payload: RegisterRequest, response: Response) -> dict[str, Any]:
    if len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu phải có ít nhất 6 ký tự.")
    if "@" not in payload.email:
        raise HTTPException(status_code=400, detail="Email không hợp lệ.")
    try:
        user = db.create_user(payload.email, payload.password, payload.full_name)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    set_session_cookie(response, user)
    return {"ok": True, "user": user}


@app.post("/api/auth/login")
async def api_login(payload: LoginRequest, response: Response) -> dict[str, Any]:
    user = db.authenticate_user(payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không chính xác.")
    set_session_cookie(response, user)
    return {"ok": True, "user": user}


@app.post("/api/auth/logout")
async def api_logout(response: Response) -> dict[str, Any]:
    clear_session_cookie(response)
    return {"ok": True}


@app.get("/api/auth/me")
async def api_me(request: Request) -> dict[str, Any]:
    user = get_current_user_optional(request)
    guest_used = db.get_guest_pages_used(get_guest_key(request))
    return {
        "authenticated": bool(user),
        "user": user,
        "guest_remaining": max(0, settings.guest_daily_pages - guest_used),
    }


@app.post("/api/auth/regenerate-key")
async def api_regen_key(request: Request) -> dict[str, Any]:
    user = require_user(request)
    new_key = db.regenerate_api_key(user["id"])
    return {"ok": True, "api_key": new_key}


# ---------------------------------------------------------------------------
# Core Conversion, Inline Workbench Editing & Multi-Format Export APIs
# ---------------------------------------------------------------------------
@app.post("/api/convert")
async def api_convert_pdfs(
    request: Request,
    response: Response,
    files: list[UploadFile] = File(...),
    password: str | None = Form(default=None),
    bank_slug: str = Form(default="auto"),
    force_ai_ocr: bool = Form(default=False),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Vui lòng chọn ít nhất 1 file PDF.")
    if len(files) > 12:
        raise HTTPException(status_code=400, detail="Tối đa gộp 12 file PDF mỗi lượt.")

    user = get_current_user_optional(request)
    if len(files) > 1 and (not user or user["plan"] == "free"):
        # Allow multi-file merge on paid plans (or admin); guide free/guest users cleanly
        if not (user and user.get("is_admin")):
            raise HTTPException(
                status_code=402,
                detail="Tính năng Gộp nhiều file (Bulk Merge 12 tháng) dành cho gói Starter/Pro. Vui lòng tải 1 file hoặc nâng cấp gói.",
            )

    file_tuples: list[tuple[str, bytes]] = []
    for f in files:
        data = await f.read()
        if not data:
            continue
        if len(data) > 25 * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"File {f.filename} vượt quá giới hạn 25MB.")
        if not data.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail=f"File '{f.filename}' không đúng định dạng PDF hợp lệ.")
        file_tuples.append((f.filename or "statement.pdf", data))

    if not file_tuples:
        raise HTTPException(status_code=400, detail="Không đọc được nội dung file tải lên.")

    # Ensure persistent guest cookie so guest daily quota tracks consistently
    guest_cookie_val = request.cookies.get(GUEST_COOKIE)
    if not guest_cookie_val:
        guest_cookie_val = secrets.token_hex(12)
        response.set_cookie(GUEST_COOKIE, guest_cookie_val, httponly=True, max_age=30 * 86400, path="/")
    guest_key = get_guest_key(request)

    try:
        extracted = await extract_and_reconcile_pdfs(
            file_tuples,
            password=password or None,
            bank_slug_hint=bank_slug,
            force_ai_ocr=force_ai_ocr,
        )
    except PdfPasswordRequiredError as exc:
        raise HTTPException(status_code=422, detail={"code": "PASSWORD_REQUIRED", "message": str(exc)})
    except PdfInvalidPasswordError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_PASSWORD", "message": str(exc)})
    except Exception as exc:
        logger.exception("PDF conversion failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Lỗi xử lý PDF: {exc}")

    pages = max(1, int(extracted["pages_count"]))
    try:
        if user:
            remaining = db.deduct_user_pages(user["id"], pages)
        else:
            used = db.consume_guest_pages(guest_key, pages)
            remaining = max(0, settings.guest_daily_pages - used)
    except PermissionError as exc:
        raise HTTPException(status_code=402, detail=str(exc))

    conversion_id = f"conv_{secrets.token_hex(6)}"
    saved = db.save_conversion(
        conversion_id=conversion_id,
        user_id=user["id"] if user else None,
        guest_key=guest_key,
        bank_slug=extracted["bank_slug"],
        bank_name=extracted["bank_name"],
        currency=extracted["currency"],
        filenames=[fn for fn, _ in file_tuples],
        pages_count=pages,
        parser_engine=extracted["parser_engine"],
        summary=extracted["summary"],
        transactions=extracted["transactions"],
    )
    return {"ok": True, "conversion": saved, "remaining_pages": remaining}


@app.post("/api/convert/sample")
async def api_convert_sample(request: Request, payload: SampleConvertRequest) -> dict[str, Any]:
    """Runs a real generated PDF bank statement through the exact production pipeline."""
    filename, pdf_bytes = generate_sample_pdf(payload.sample_type)
    extracted = await extract_and_reconcile_pdfs(
        [(filename, pdf_bytes)],
        bank_slug_hint=payload.bank_slug,
    )
    user = get_current_user_optional(request)
    conversion_id = f"smp_{secrets.token_hex(6)}"
    saved = db.save_conversion(
        conversion_id=conversion_id,
        user_id=user["id"] if user else None,
        guest_key=get_guest_key(request),
        bank_slug=extracted["bank_slug"],
        bank_name=extracted["bank_name"],
        currency=extracted["currency"],
        filenames=[filename],
        pages_count=extracted["pages_count"],
        parser_engine=extracted["parser_engine"],
        summary=extracted["summary"],
        transactions=extracted["transactions"],
    )
    return {"ok": True, "is_sample": True, "conversion": saved}


@app.post("/api/v1/convert")
async def api_v1_pro_convert(
    request: Request,
    file: UploadFile = File(...),
    password: str | None = Form(default=None),
) -> dict[str, Any]:
    """Developer REST API authenticated via Bearer sf_live_... key (Pro Plan)."""
    user = require_user(request)
    if user["plan"] != "pro" and not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="REST API access requires the Pro Business plan.")
    pdf_bytes = await file.read()
    extracted = await extract_and_reconcile_pdfs([(file.filename or "api.pdf", pdf_bytes)], password=password)
    pages = max(1, int(extracted["pages_count"]))
    try:
        remaining = db.deduct_user_pages(user["id"], pages)
    except PermissionError as exc:
        raise HTTPException(status_code=402, detail=str(exc))
    conv_id = f"api_{secrets.token_hex(6)}"
    saved = db.save_conversion(
        conversion_id=conv_id,
        user_id=user["id"],
        guest_key="",
        bank_slug=extracted["bank_slug"],
        bank_name=extracted["bank_name"],
        currency=extracted["currency"],
        filenames=[file.filename or "api.pdf"],
        pages_count=pages,
        parser_engine=extracted["parser_engine"],
        summary=extracted["summary"],
        transactions=extracted["transactions"],
    )
    return {"ok": True, "conversion": saved, "remaining_pages": remaining}


@app.get("/api/conversions/{conversion_id}")
async def api_get_conversion(conversion_id: str) -> dict[str, Any]:
    conv = db.get_conversion(conversion_id)
    if not conv or conv.get("purged"):
        raise HTTPException(status_code=404, detail="Dữ liệu đã hết hạn hoặc đã được xóa vĩnh viễn.")
    return {"ok": True, "conversion": conv}


@app.put("/api/conversions/{conversion_id}/transactions")
async def api_update_transactions(conversion_id: str, payload: UpdateTransactionsRequest) -> dict[str, Any]:
    conv = db.get_conversion(conversion_id)
    if not conv or conv.get("purged"):
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên chuyển đổi.")

    reconciled_rows, summary = reconcile_transactions(
        payload.transactions,
        currency=conv["currency"],
        declared_opening_balance=payload.opening_balance
        if payload.opening_balance is not None
        else conv["summary"].get("opening_balance"),
        declared_closing_balance=payload.closing_balance,
    )
    updated = db.update_conversion_transactions(conversion_id, reconciled_rows, summary)
    return {"ok": True, "conversion": updated}


@app.delete("/api/conversions/{conversion_id}")
async def api_purge_conversion(conversion_id: str) -> dict[str, Any]:
    if not db.purge_conversion(conversion_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy dữ liệu.")
    return {"ok": True, "purged": True}


@app.get("/api/conversions/{conversion_id}/export")
async def api_export_conversion(
    conversion_id: str,
    format: str = Query(default="xlsx"),
) -> StreamingResponse:
    conv = db.get_conversion(conversion_id)
    if not conv or conv.get("purged"):
        raise HTTPException(status_code=404, detail="Dữ liệu đã hết hạn hoặc đã bị xóa.")

    fmt = format.lower().strip()
    slug = conv.get("bank_slug") or "statement"

    if fmt == "xlsx":
        content = export_excel_workbook(conv)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        fname = f"{slug}_reconciled_{conversion_id}.xlsx"
    elif fmt == "misa":
        content = export_misa_excel(conv)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        fname = f"{slug}_MISA_{conversion_id}.xlsx"
    elif fmt == "quickbooks":
        content = export_quickbooks_csv(conv)
        media = "text/csv; charset=utf-8"
        fname = f"{slug}_QuickBooks_{conversion_id}.csv"
    elif fmt == "xero":
        content = export_xero_csv(conv)
        media = "text/csv; charset=utf-8"
        fname = f"{slug}_Xero_{conversion_id}.csv"
    elif fmt == "csv":
        content = export_csv_bytes(conv)
        media = "text/csv; charset=utf-8"
        fname = f"{slug}_{conversion_id}.csv"
    else:
        raise HTTPException(status_code=400, detail="Định dạng xuất không hỗ trợ (xlsx, csv, quickbooks, xero, misa).")

    return StreamingResponse(
        iter([content]),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ---------------------------------------------------------------------------
# Dual Automated Billing (Lemon Squeezy USD + VietQR VND)
# ---------------------------------------------------------------------------
@app.post("/api/billing/vietqr")
async def api_create_vietqr(request: Request, payload: CreateCheckoutRequest) -> dict[str, Any]:
    user = require_user(request)
    try:
        res = create_vietqr_order(db, user, payload.plan_id)
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/billing/lemonsqueezy")
async def api_create_ls(request: Request, payload: CreateCheckoutRequest) -> dict[str, Any]:
    user = require_user(request)
    try:
        res = create_lemonsqueezy_order(db, user, payload.plan_id)
        return {"ok": True, **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/billing/orders/{order_code}")
async def api_order_status(request: Request, order_code: str) -> dict[str, Any]:
    user = require_user(request)
    orders = db.list_payment_orders(user_id=user["id"], limit=50)
    match = next((o for o in orders if o["order_code"] == order_code.upper()), None)
    if not match:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    return {"ok": True, "order": match, "user": db.get_user_by_id(user["id"])}


@app.post("/api/webhooks/lemonsqueezy")
async def webhook_lemonsqueezy(request: Request) -> dict[str, Any]:
    raw_body = await request.body()
    sig = request.headers.get("X-Signature")
    if not verify_lemonsqueezy_signature(raw_body, sig):
        raise HTTPException(status_code=403, detail="Invalid Lemon Squeezy HMAC signature.")
    payload = await request.json()
    return handle_lemonsqueezy_webhook(db, payload)


@app.post("/api/webhooks/vietqr")
async def webhook_vietqr(request: Request) -> dict[str, Any]:
    if settings.vietqr_webhook_secret:
        auth_val = (
            request.headers.get("Authorization", "").replace("Apikey ", "").replace("Bearer ", "").strip()
            or request.headers.get("X-Webhook-Secret", "").strip()
        )
        if auth_val != settings.vietqr_webhook_secret:
            raise HTTPException(status_code=403, detail="Invalid VietQR webhook secret.")
    payload = await request.json()
    return handle_vietqr_webhook(db, payload)


# ---------------------------------------------------------------------------
# Admin Owner APIs
# ---------------------------------------------------------------------------
@app.get("/api/admin/overview")
async def api_admin_overview(request: Request) -> dict[str, Any]:
    require_admin(request)
    return {
        "ok": True,
        "metrics": db.get_admin_metrics(),
        "users": db.list_users(limit=100),
        "orders": db.list_payment_orders(limit=50),
        "system": settings.public_config(),
    }


@app.post("/api/admin/settings")
async def api_admin_save_settings(request: Request, payload: AdminSettingsRequest) -> dict[str, Any]:
    require_admin(request)
    mapping = {
        "BRAND_NAME": payload.brand_name,
        "SITE_URL": payload.site_url,
        "GEMINI_API_KEY": payload.gemini_api_key,
        "GEMINI_MODEL": payload.gemini_model,
        "OPENAI_API_KEY": payload.openai_api_key,
        "OPENAI_BASE_URL": payload.openai_base_url,
        "OPENAI_MODEL": payload.openai_model,
        "LEMONSQUEEZY_WEBHOOK_SECRET": payload.lemonsqueezy_webhook_secret,
        "LEMONSQUEEZY_STARTER_URL": payload.lemonsqueezy_starter_url,
        "LEMONSQUEEZY_PRO_URL": payload.lemonsqueezy_pro_url,
        "VIETQR_BANK_BIN": payload.vietqr_bank_bin,
        "VIETQR_BANK_NAME": payload.vietqr_bank_name,
        "VIETQR_ACCOUNT_NO": payload.vietqr_account_no,
        "VIETQR_ACCOUNT_NAME": payload.vietqr_account_name,
        "VIETQR_WEBHOOK_SECRET": payload.vietqr_webhook_secret,
    }
    updates: dict[str, str] = {}
    for env_key, val in mapping.items():
        if val is not None:
            clean = val.strip()
            updates[env_key] = clean
            attr = env_key.lower()
            if hasattr(settings, attr):
                setattr(settings, attr, clean)
    if updates:
        upsert_env_vars(updates)
    return {"ok": True, "system": settings.public_config()}


@app.post("/api/admin/users/{user_id}/credits")
async def api_admin_adjust_credits(
    request: Request, user_id: int, payload: AdminCreditAdjustRequest
) -> dict[str, Any]:
    require_admin(request)
    updated = db.adjust_user_credits(user_id, payload.delta_pages, payload.plan_id)
    return {"ok": True, "user": updated}


@app.post("/api/admin/orders/{order_code}/mark-paid")
async def api_admin_mark_paid(request: Request, order_code: str) -> dict[str, Any]:
    require_admin(request)
    order = db.complete_payment_order(order_code, external_ref="admin_manual_confirm")
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"ok": True, "order": order}


@app.post("/api/admin/banks")
async def api_admin_add_bank(request: Request, payload: AdminAddBankRequest) -> dict[str, Any]:
    require_admin(request)
    banks = add_seo_bank(payload.model_dump())
    return {"ok": True, "total_banks": len(banks)}
