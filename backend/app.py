#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сервер приёма заявок с сайта kuzlesprom.ru — ООО «Леспромхоз „Кузнецкий“».
FastAPI + SQLite (WAL) на ВМ Yandex Compute Cloud в регионе ru-central1 (РФ).

Порядок обработки заявки (152-ФЗ, 38-ФЗ):
  1. Антиспам: скрытое поле, время заполнения формы, ограничение частоты по IP.
  2. Синхронная запись заявки и журнала согласия (SHA-256 текста) в локальную БД в РФ.
  3. Только после записи — фоновые уведомления: письмо в отдел продаж (SMTP SSL, порт 465)
     и сообщение в рабочий чат без персональных данных. Статус доставки сохраняется,
     неотправленные уведомления повторяет backend/resend_pending.py.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import smtplib
import sqlite3
import ssl
from typing import Literal, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

MAX_BODY_BYTES = 64 * 1024
MSK_TZ = timezone(timedelta(hours=3))
LOG = logging.getLogger("klpx.api")

COMPANY_NAME = "ООО «Леспромхоз „Кузнецкий“»"
COMPANY_PHONE = "+7 (84157) 4-23-40"
SITE_URL = "https://kuzlesprom.ru"

CANONICAL_CONSENT_TEXT = (
    "Согласие на обработку персональных данных. Оператор: ООО «Леспромхоз „Кузнецкий“» "
    "(ИНН 5819000034, КПП 580301001, ОГРН 1025800547410), 442510, Пензенская обл., Кузнецкий р-н, "
    "с. Дворики, ул. Индустриальная, стр. 11. Цель: расчёт стоимости пиломатериалов, пеллет или круглого леса "
    "и подготовка коммерческого предложения. Данные хранятся на сервере в Российской Федерации."
)
CONSENT_SHA256 = hashlib.sha256(CANONICAL_CONSENT_TEXT.encode("utf-8")).hexdigest()

TAX_LABELS = {"vat5": "Россия, НДС 5 %", "export_vat0": "Экспорт, НДС 0 %"}

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_uid TEXT NOT NULL UNIQUE,
    created_at_utc TEXT NOT NULL,
    created_at_msk TEXT NOT NULL,
    contact_name TEXT NOT NULL,
    contact_channel TEXT NOT NULL,
    company_inn TEXT NOT NULL,
    delivery_region TEXT NOT NULL,
    spec_comment TEXT NOT NULL,
    tax_mode TEXT NOT NULL,
    route_id TEXT NOT NULL,
    items_json TEXT NOT NULL,
    total_volume_m3 REAL NOT NULL,
    total_weight_tons REAL NOT NULL,
    estimated_total_rub INTEGER NOT NULL,
    consent_pdn INTEGER NOT NULL CHECK (consent_pdn = 1),
    consent_marketing INTEGER NOT NULL CHECK (consent_marketing IN (0, 1)),
    consent_version TEXT NOT NULL,
    page_source TEXT NOT NULL,
    client_ip TEXT NOT NULL,
    email_status TEXT NOT NULL DEFAULT 'pending',
    chat_status TEXT NOT NULL DEFAULT 'pending',
    notify_error TEXT NOT NULL DEFAULT '',
    notified_at_utc TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS consent_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_uid TEXT NOT NULL,
    consent_version TEXT NOT NULL,
    consent_text_sha256 TEXT NOT NULL,
    consent_pdn INTEGER NOT NULL,
    consent_marketing INTEGER NOT NULL,
    client_ip TEXT NOT NULL,
    user_agent TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    created_at_msk TEXT NOT NULL,
    FOREIGN KEY (lead_uid) REFERENCES leads(lead_uid) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS rate_limit_hits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_ip TEXT NOT NULL,
    hit_ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rate_limit_ip_ts ON rate_limit_hits(client_ip, hit_ts);
"""

NOTIFY_COLUMNS = {
    "email_status": "TEXT NOT NULL DEFAULT 'pending'",
    "chat_status": "TEXT NOT NULL DEFAULT 'pending'",
    "notify_error": "TEXT NOT NULL DEFAULT ''",
    "notified_at_utc": "TEXT NOT NULL DEFAULT ''",
}


# ------------------------------------------------------------------------------
# Настройки и БД
# ------------------------------------------------------------------------------
def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def get_db_path() -> Path:
    return Path(env("KLPX_DB_PATH", "/var/lib/klpx/klpx_leads.sqlite3"))


def _protect_db_files(db_path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        if p.exists():
            try:
                os.chmod(p, 0o600)
            except OSError:
                pass


def connect_db(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=15000;")
    return conn


def init_db(db_path: Path | None = None) -> None:
    path = db_path or get_db_path()
    old_umask = os.umask(0o077)
    try:
        conn = connect_db(path)
        try:
            conn.executescript(SCHEMA_SQL)
            existing = {row["name"] for row in conn.execute("PRAGMA table_info(leads);")}
            for col, ddl in NOTIFY_COLUMNS.items():
                if col not in existing:
                    conn.execute(f"ALTER TABLE leads ADD COLUMN {col} {ddl};")
        finally:
            conn.close()
    finally:
        os.umask(old_umask)
    _protect_db_files(path)


# ------------------------------------------------------------------------------
# Схемы данных
# ------------------------------------------------------------------------------
class LeadItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku_id: Optional[str] = Field(default=None, max_length=64)
    title: str = Field(..., min_length=1, max_length=200)
    gost: str = Field(default="", max_length=80)
    species: str = Field(default="", max_length=80)
    moisture: str = Field(default="", max_length=80)
    unit: Literal["м³", "т"] = "м³"
    quantity: float = Field(..., gt=0, le=1000)
    volume_m3: float = Field(..., ge=0, le=1000)
    weight_tons: float = Field(..., ge=0, le=500)
    unit_price_rub: Optional[int] = Field(default=None, ge=0, le=100_000)
    subtotal_rub: Optional[int] = Field(default=None, ge=0, le=100_000_000)


class LeadCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contact_name: str = Field(..., min_length=2, max_length=120)
    contact_channel: str = Field(..., min_length=5, max_length=160)
    company_inn: str = Field(default="", max_length=160)
    delivery_region: str = Field(default="", max_length=160)
    spec_comment: str = Field(default="", max_length=2000)
    tax_mode: Literal["vat5", "export_vat0"] = "vat5"
    route_id: str = Field(default="", max_length=64)
    items: list[LeadItem] = Field(default_factory=list, max_length=100)
    total_volume_m3: float = Field(default=0.0, ge=0.0, le=1000.0)
    total_weight_tons: float = Field(default=0.0, ge=0.0, le=500.0)
    estimated_total_rub: int = Field(default=0, ge=0, le=1_000_000_000)
    consent_pdn: StrictBool
    consent_marketing: StrictBool = False
    consent_version: str = Field(..., min_length=3, max_length=80)
    page_source: str = Field(default="/", max_length=160)
    website_hp: str = Field(default="", max_length=256)
    form_fill_ms: int = Field(default=0, ge=0, le=86_400_000)

    @field_validator("contact_name", "consent_version")
    @classmethod
    def strip_required(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 2:
            raise ValueError("Заполните обязательное поле.")
        return s

    @field_validator("contact_channel")
    @classmethod
    def check_contact(cls, v: str) -> str:
        s = v.strip()
        digits = re.sub(r"\D", "", s)
        if EMAIL_RE.match(s) or 10 <= len(digits) <= 15:
            return s
        raise ValueError("Укажите телефон (не менее 10 цифр) или рабочий e-mail.")

    @field_validator("consent_pdn")
    @classmethod
    def require_pdn(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("Нужно согласие на обработку персональных данных (ч. 1 ст. 9 152-ФЗ).")
        return v


# ------------------------------------------------------------------------------
# Уведомления
# ------------------------------------------------------------------------------
def format_lead_card(lead_uid: str, accepted_msk: str, data: dict, mask_pii: bool) -> str:
    lines = [
        f"Заявка {lead_uid} от {accepted_msk} (МСК)",
        f"Налоговый режим: {TAX_LABELS.get(data.get('tax_mode', ''), data.get('tax_mode', ''))}",
        f"Город доставки: {data.get('delivery_region') or 'не указан'}",
    ]
    if mask_pii:
        lines.append(f"Контакты покупателя — в базе заявок (номер {lead_uid}) и в письме отделу продаж.")
    else:
        lines += [
            f"Контактное лицо: {data.get('contact_name', '')}",
            f"Телефон или e-mail: {data.get('contact_channel', '')}",
            f"Компания или ИНН: {data.get('company_inn') or 'не указано'}",
            f"Согласие на обработку ПДн: да ({data.get('consent_version', '')}); "
            f"на сообщения о ценах: {'да' if data.get('consent_marketing') else 'нет'}",
        ]
    items = data.get("items") or []
    if items:
        lines.append(f"Позиции ({len(items)}):")
        for i, it in enumerate(items, start=1):
            price = it.get("unit_price_rub")
            price_txt = f", {price:,} ₽/{it.get('unit', 'м³')}".replace(",", " ") if price else ", цена по запросу"
            lines.append(
                f"  {i}. {it.get('title', '')} — {float(it.get('quantity', 0)):.2f} {it.get('unit', 'м³')} "
                f"({float(it.get('volume_m3', 0)):.2f} м³, {float(it.get('weight_tons', 0)):.2f} т){price_txt}"
            )
    lines.append(
        f"Итого: {float(data.get('total_volume_m3', 0)):.2f} м³, {float(data.get('total_weight_tons', 0)):.2f} т, "
        f"ориентировочно {int(data.get('estimated_total_rub', 0)):,} ₽".replace(",", " ")
    )
    if data.get("spec_comment"):
        lines.append(f"Комментарий: {data['spec_comment']}")
    return "\n".join(lines)


def send_sales_email(lead_uid: str, accepted_msk: str, data: dict) -> str:
    host = env("KLPX_SMTP_HOST", "smtp.yandex.ru")
    port = int(env("KLPX_SMTP_PORT", "465") or 465)
    user = env("KLPX_SMTP_USER")
    password = env("KLPX_SMTP_PASSWORD")
    sender = env("KLPX_SMTP_FROM") or user
    to = env("KLPX_SALES_TO")
    if not (host and user and password and to):
        return "skipped"
    msg = EmailMessage()
    msg["Subject"] = f"{lead_uid} — заявка с сайта kuzlesprom.ru"
    msg["From"] = sender
    msg["To"] = to
    body = format_lead_card(lead_uid, accepted_msk, data, mask_pii=False)
    body += f"\n\n—\n{COMPANY_NAME}, {COMPANY_PHONE}, {SITE_URL}"
    msg.set_content(body, charset="utf-8")
    with smtplib.SMTP_SSL(host, port, timeout=15, context=ssl.create_default_context()) as server:
        server.login(user, password)
        server.send_message(msg)
    return "sent"


def _http_post_json(url: str, payload: dict) -> None:
    with httpx.Client(timeout=8.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()


def send_chat_notification(lead_uid: str, accepted_msk: str, data: dict) -> str:
    mode = env("KLPX_CHAT_MODE", "none").lower()
    if mode not in ("telegram", "russian_webhook"):
        return "skipped"
    mask = env_bool("KLPX_MASK_PII_IN_CHAT", True)
    text = format_lead_card(lead_uid, accepted_msk, data, mask_pii=mask)
    if mode == "telegram":
        token, chat_id = env("KLPX_TG_BOT_TOKEN"), env("KLPX_TG_CHAT_ID")
        if not (token and chat_id):
            return "skipped"
        _http_post_json(f"https://api.telegram.org/bot{token}/sendMessage", {"chat_id": chat_id, "text": text})
    else:
        url = env("KLPX_WEBHOOK_URL")
        if not url:
            return "skipped"
        _http_post_json(url, {"lead_uid": lead_uid, "accepted_at_msk": accepted_msk, "tax_mode": data.get("tax_mode"), "text": text})
    return "sent"


def notify_lead(lead_uid: str, db_path: str | None = None, only_failed: bool = False) -> dict:
    """Отправляет уведомления по заявке и сохраняет статус. Возвращает статусы."""
    path = Path(db_path) if db_path else get_db_path()
    conn = connect_db(path)
    try:
        row = conn.execute("SELECT * FROM leads WHERE lead_uid = ?;", (lead_uid,)).fetchone()
        if row is None:
            return {}
        data = dict(row)
        data["items"] = json.loads(data.get("items_json") or "[]")
        statuses = {"email_status": row["email_status"], "chat_status": row["chat_status"]}
        errors = []
        for key, sender in (("email_status", send_sales_email), ("chat_status", send_chat_notification)):
            if only_failed and statuses[key] in ("sent", "skipped"):
                continue
            try:
                statuses[key] = sender(lead_uid, row["created_at_msk"], data)
            except Exception as exc:  # noqa: BLE001 — фиксируем любую ошибку доставки
                statuses[key] = "failed"
                errors.append(f"{key}: {type(exc).__name__}")
                LOG.warning("Уведомление %s по заявке %s не отправлено: %s", key, lead_uid, type(exc).__name__)
        conn.execute(
            "UPDATE leads SET email_status = ?, chat_status = ?, notify_error = ?, notified_at_utc = ? WHERE lead_uid = ?;",
            (statuses["email_status"], statuses["chat_status"], "; ".join(errors),
             datetime.now(timezone.utc).isoformat(), lead_uid),
        )
        return statuses
    finally:
        conn.close()


# ------------------------------------------------------------------------------
# Ограничение размера тела (чистый ASGI, без чтения всего тела в память)
# ------------------------------------------------------------------------------
class BodySizeLimitMiddleware:
    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        cl = headers.get("content-length")
        if cl is not None:
            try:
                if int(cl) > self.max_bytes:
                    await self._reject(send)
                    return
            except ValueError:
                await self._reject(send, 400, "Некорректный заголовок Content-Length.")
                return

        received = 0
        too_large = False

        async def limited_receive():
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    too_large = True
                    raise _BodyTooLarge()
            return message

        started = False

        async def tracking_send(message):
            # Если тело оказалось больше лимита, любой ответ приложения заменяем на 413.
            nonlocal started
            if too_large:
                if message["type"] == "http.response.start" and not started:
                    started = True
                    await self._reject(send)
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if not started:
                await self._reject(send)
        except Exception:
            if too_large and not started:
                await self._reject(send)
            elif not too_large:
                raise

    @staticmethod
    async def _reject(send, status: int = 413, detail: str = "Слишком большой запрос (не более 64 КБ)."):
        body = json.dumps({"detail": detail}, ensure_ascii=False).encode("utf-8")
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json; charset=utf-8"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


class _BodyTooLarge(Exception):
    pass


# ------------------------------------------------------------------------------
# Приложение
# ------------------------------------------------------------------------------
def client_ip(request: Request) -> str:
    for header in ("x-real-ip", "x-forwarded-for"):
        val = request.headers.get(header)
        if val and val.strip():
            return val.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "127.0.0.1")[:64]


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db()
        yield

    app = FastAPI(title="Леспромхоз «Кузнецкий» — приём заявок", version="1.3.0",
                  docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    origins = [o.strip() for o in env(
        "KLPX_ALLOWED_ORIGINS", "https://kuzlesprom.ru,https://www.kuzlesprom.ru"
    ).split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type"])
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=MAX_BODY_BYTES)

    @app.get("/api/health")
    def health():
        conn = connect_db()
        try:
            mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            conn.execute("SELECT COUNT(*) FROM leads;").fetchone()
            return {"status": "ok", "db_mode": str(mode).lower(), "service": "klpx-lead-api"}
        finally:
            conn.close()

    @app.post("/api/lead")
    def create_lead(payload: LeadCreateRequest, request: Request, background_tasks: BackgroundTasks):
        now_utc = datetime.now(timezone.utc)
        now_msk = now_utc.astimezone(MSK_TZ)
        accepted_msk = now_msk.strftime("%d.%m.%Y %H:%M")

        if payload.website_hp.strip():
            return {"status": "accepted", "lead_uid": "KLPX-00000000-0000", "accepted_at_msk": accepted_msk,
                    "message": "Заявка принята."}

        if payload.form_fill_ms < int(env("KLPX_MIN_FILL_MS", "1200") or 1200):
            raise HTTPException(400, "Форма отправлена слишком быстро. Проверьте поля и отправьте ещё раз.")

        ip = client_ip(request)
        ua = (request.headers.get("user-agent") or "")[:250]
        epoch = int(now_utc.timestamp())
        rate_max = int(env("KLPX_RATE_LIMIT_MAX", "5") or 5)
        rate_win = int(env("KLPX_RATE_LIMIT_WINDOW_SEC", "600") or 600)

        conn = connect_db()
        lead_uid = ""
        try:
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute("DELETE FROM rate_limit_hits WHERE hit_ts < ?;", (epoch - rate_win,))
            hits = conn.execute("SELECT COUNT(*) FROM rate_limit_hits WHERE client_ip = ? AND hit_ts >= ?;",
                                (ip, epoch - rate_win)).fetchone()[0]
            if hits >= rate_max:
                conn.execute("ROLLBACK;")
                raise HTTPException(429, f"Слишком много заявок подряд. Попробуйте через несколько минут или позвоните: {COMPANY_PHONE}.")

            items_json = json.dumps([it.model_dump() for it in payload.items], ensure_ascii=False)
            for _attempt in range(6):
                lead_uid = f"KLPX-{now_msk:%Y%m%d}-{secrets.token_hex(2).upper()}"
                try:
                    conn.execute(
                        """INSERT INTO leads (lead_uid, created_at_utc, created_at_msk, contact_name, contact_channel,
                           company_inn, delivery_region, spec_comment, tax_mode, route_id, items_json, total_volume_m3,
                           total_weight_tons, estimated_total_rub, consent_pdn, consent_marketing, consent_version,
                           page_source, client_ip) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?);""",
                        (lead_uid, now_utc.isoformat(), accepted_msk, payload.contact_name, payload.contact_channel,
                         payload.company_inn.strip(), payload.delivery_region.strip(), payload.spec_comment.strip(),
                         payload.tax_mode, payload.route_id.strip(), items_json, float(payload.total_volume_m3),
                         float(payload.total_weight_tons), int(payload.estimated_total_rub), 1,
                         1 if payload.consent_marketing else 0, payload.consent_version, payload.page_source.strip(), ip),
                    )
                    break
                except sqlite3.IntegrityError:
                    lead_uid = ""
                    continue
            if not lead_uid:
                conn.execute("ROLLBACK;")
                raise HTTPException(503, "Не удалось зарегистрировать заявку. Повторите попытку.")
            conn.execute(
                """INSERT INTO consent_audit_log (lead_uid, consent_version, consent_text_sha256, consent_pdn,
                   consent_marketing, client_ip, user_agent, created_at_utc, created_at_msk)
                   VALUES (?,?,?,?,?,?,?,?,?);""",
                (lead_uid, payload.consent_version, CONSENT_SHA256, 1, 1 if payload.consent_marketing else 0,
                 ip, ua, now_utc.isoformat(), accepted_msk),
            )
            conn.execute("INSERT INTO rate_limit_hits (client_ip, hit_ts) VALUES (?, ?);", (ip, epoch))
            conn.execute("COMMIT;")
        except HTTPException:
            raise
        except Exception:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            LOG.exception("Ошибка записи заявки")
            raise
        finally:
            conn.close()
        _protect_db_files(get_db_path())

        LOG.info("Заявка %s зарегистрирована (режим %s, позиций %d)", lead_uid, payload.tax_mode, len(payload.items))
        background_tasks.add_task(notify_lead, lead_uid, str(get_db_path()))
        return {
            "status": "accepted",
            "lead_uid": lead_uid,
            "accepted_at_msk": accepted_msk,
            "message": f"Заявка {lead_uid} принята {accepted_msk} (МСК). Отдел продаж свяжется с вами.",
        }

    return app


logging.basicConfig(level=os.environ.get("KLPX_LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()
