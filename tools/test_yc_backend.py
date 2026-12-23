#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка сервера заявок backend/app.py без запуска сетевого сервера (TestClient).
Временная база создаётся в TemporaryDirectory и удаляется после тестов.
"""

from __future__ import annotations

import csv
import os
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import MagicMock, patch
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend import app as appmod  # noqa: E402
from backend.export_consents import export_consents_csv  # noqa: E402
from backend.resend_pending import resend_pending  # noqa: E402

PASSED = 0


def ok(title: str) -> None:
    global PASSED
    PASSED += 1
    print(f"[PASS] {PASSED:>2}. {title}")


def payload(**over) -> dict:
    data = {
        "contact_name": "Иван Сергеевич Петров",
        "contact_channel": "+7 927 111-22-33",
        "company_inn": "ООО «СтройБаза Юг», ИНН 2310000000",
        "delivery_region": "Краснодар",
        "spec_comment": "Нужна доставка до 25 числа",
        "tax_mode": "vat5",
        "route_id": "krasnodar",
        "items": [{
            "sku_id": "db-50-150-6000", "title": "Доска обрезная 50×150×6000", "gost": "ГОСТ 8486-86",
            "species": "Сосна", "moisture": "Естественная влажность", "unit": "м³", "quantity": 13.5,
            "volume_m3": 13.5, "weight_tons": 10.26, "unit_price_rub": 15000, "subtotal_rub": 202500,
        }],
        "total_volume_m3": 13.5,
        "total_weight_tons": 10.26,
        "estimated_total_rub": 202500,
        "consent_pdn": True,
        "consent_marketing": False,
        "consent_version": "consent-v1.3-2026-12-5819000034",
        "page_source": "/doska-brus.html",
        "website_hp": "",
        "form_fill_ms": 4200,
    }
    data.update(over)
    return data


class Mailbox:
    def __init__(self):
        self.messages = []
        self.fail = False

    def smtp_factory(self, *args, **kwargs):
        if self.fail:
            raise OSError("smtp down")
        inst = MagicMock()
        inst.__enter__ = MagicMock(return_value=inst)
        inst.__exit__ = MagicMock(return_value=False)
        inst.send_message.side_effect = lambda msg: self.messages.append(msg)
        return inst


class Chat:
    def __init__(self):
        self.posts = []

    def post(self, url, data):
        self.posts.append((url, data))


def lead_count(db: Path) -> int:
    with closing(sqlite3.connect(db)) as c:
        return c.execute("SELECT COUNT(*) FROM leads").fetchone()[0]


def run() -> int:
    with tempfile.TemporaryDirectory(prefix="klpx_test_") as tmp:
        db = Path(tmp) / "leads.sqlite3"
        env = {
            "KLPX_DB_PATH": str(db), "KLPX_MIN_FILL_MS": "1200", "KLPX_RATE_LIMIT_MAX": "5",
            "KLPX_RATE_LIMIT_WINDOW_SEC": "600", "KLPX_SMTP_HOST": "smtp.yandex.ru", "KLPX_SMTP_PORT": "465",
            "KLPX_SMTP_USER": "info@kuzlesprom.ru", "KLPX_SMTP_PASSWORD": "test", "KLPX_SMTP_FROM": "info@kuzlesprom.ru",
            "KLPX_SALES_TO": "info@kuzlesprom.ru", "KLPX_CHAT_MODE": "telegram", "KLPX_TG_BOT_TOKEN": "1:T",
            "KLPX_TG_CHAT_ID": "-100", "KLPX_MASK_PII_IN_CHAT": "true", "KLPX_LOG_LEVEL": "WARNING",
        }
        mail, chat = Mailbox(), Chat()
        with patch.dict(os.environ, env, clear=False), \
                patch("backend.app.smtplib.SMTP_SSL", side_effect=mail.smtp_factory), \
                patch("backend.app._http_post_json", side_effect=chat.post):
            with TestClient(appmod.create_app()) as client:
                r = client.get("/api/health")
                assert r.status_code == 200 and r.json()["db_mode"] == "wal", r.text
                ok("GET /api/health — база в режиме WAL")

                uids = []
                for i, mode in enumerate(("vat5", "export_vat0"), start=1):
                    r = client.post("/api/lead", json=payload(tax_mode=mode, consent_marketing=(i == 2)),
                                    headers={"X-Real-IP": f"198.51.100.{i}"})
                    assert r.status_code == 200, r.text
                    uid = r.json()["lead_uid"]
                    assert uid.startswith("KLPX-") and len(uid) == 18, uid
                    uids.append(uid)
                ok("POST /api/lead — режимы «Россия, НДС 5 %» и «Экспорт, НДС 0 %»")

                body = mail.messages[0].get_content()
                assert "Иван Сергеевич Петров" in body and "+7 927 111-22-33" in body and "kuzlesprom.ru" in body
                tg = chat.posts[0][1]["text"]
                assert "Петров" not in tg and "111-22-33" not in tg and "СтройБаза" not in tg
                assert "Доска обрезная 50×150×6000" in tg and uids[0] in tg
                ok("Письмо отделу продаж с контактами, в чате персональные данные скрыты")

                with closing(sqlite3.connect(db)) as c:
                    rows = c.execute("SELECT email_status, chat_status FROM leads ORDER BY id").fetchall()
                    audit = c.execute("SELECT consent_text_sha256, consent_pdn, consent_marketing FROM consent_audit_log ORDER BY id").fetchall()
                assert rows == [("sent", "sent"), ("sent", "sent")], rows
                assert all(len(a[0]) == 64 and a[1] == 1 for a in audit) and [a[2] for a in audit] == [0, 1]
                ok("Журнал согласий (SHA-256) и статусы доставки уведомлений записаны")

                r = client.post("/api/lead", json=payload(tax_mode="vat22"), headers={"X-Real-IP": "198.51.100.20"})
                assert r.status_code == 422, r.text
                ok("Режим НДС 22 % отклоняется (422)")

                for bad in (False, "true", 1):
                    r = client.post("/api/lead", json=payload(consent_pdn=bad), headers={"X-Real-IP": "198.51.100.21"})
                    assert r.status_code == 422, (bad, r.text)
                r = client.post("/api/lead", json=payload(consent_marketing="yes"), headers={"X-Real-IP": "198.51.100.21"})
                assert r.status_code == 422
                ok("Согласие только булево true: false, \"true\", 1 отклоняются (422)")

                r = client.post("/api/lead", json=payload(contact_channel="позвоните мне"), headers={"X-Real-IP": "198.51.100.22"})
                assert r.status_code == 422 and "телефон" in r.text.lower()
                r = client.post("/api/lead", json=payload(contact_channel="buyer@company.ru"), headers={"X-Real-IP": "198.51.100.22"})
                assert r.status_code == 200
                ok("Проверка формата телефона или e-mail")

                before, n_mail = lead_count(db), len(mail.messages)
                r = client.post("/api/lead", json=payload(website_hp="spam"), headers={"X-Real-IP": "198.51.100.23"})
                assert r.status_code == 200 and r.json()["lead_uid"] == "KLPX-00000000-0000"
                assert lead_count(db) == before and len(mail.messages) == n_mail
                ok("Спам-бот (скрытое поле) отсеивается без записи и уведомлений")

                r = client.post("/api/lead", json=payload(form_fill_ms=300), headers={"X-Real-IP": "198.51.100.24"})
                assert r.status_code == 400
                ok("Слишком быстрая отправка формы отклоняется (400)")

                r = client.post("/api/lead", json=payload(spec_comment="Х" * 70000), headers={"X-Real-IP": "198.51.100.25"})
                assert r.status_code == 413, r.status_code

                def chunks():
                    for _ in range(80):
                        yield b"x" * 1024

                r = client.post("/api/lead", content=chunks(), headers={"Content-Type": "application/json", "X-Real-IP": "198.51.100.25"})
                assert r.status_code == 413, (r.status_code, r.text)
                ok("Тело больше 64 КБ отклоняется (413), в том числе без Content-Length")

                for n in range(5):
                    r = client.post("/api/lead", json=payload(), headers={"X-Real-IP": "203.0.113.55"})
                    assert r.status_code == 200, (n, r.text)
                r = client.post("/api/lead", json=payload(), headers={"X-Real-IP": "203.0.113.55"})
                assert r.status_code == 429 and "4-23-40" in r.text
                ok("Ограничение частоты: шестая заявка за 10 минут — 429")

                with patch("backend.app.secrets.token_hex", side_effect=["AAAA", "AAAA", "BBBB"]):
                    r1 = client.post("/api/lead", json=payload(), headers={"X-Real-IP": "198.51.100.30"})
                    r2 = client.post("/api/lead", json=payload(), headers={"X-Real-IP": "198.51.100.31"})
                assert r1.json()["lead_uid"].endswith("-AAAA") and r2.json()["lead_uid"].endswith("-BBBB"), (r1.text, r2.text)
                ok("Совпадение номера заявки — автоматический повтор генерации")

                mail.fail = True
                r = client.post("/api/lead", json=payload(), headers={"X-Real-IP": "198.51.100.40"})
                failed_uid = r.json()["lead_uid"]
                with closing(sqlite3.connect(db)) as c:
                    st = c.execute("SELECT email_status, chat_status, notify_error FROM leads WHERE lead_uid=?", (failed_uid,)).fetchone()
                assert st[0] == "failed" and st[1] == "sent" and "email_status" in st[2], st
                mail.fail = False
                res = resend_pending(db, min_age_minutes=0)
                with closing(sqlite3.connect(db)) as c:
                    st2 = c.execute("SELECT email_status FROM leads WHERE lead_uid=?", (failed_uid,)).fetchone()[0]
                assert res["sent"] >= 1 and st2 == "sent", (res, st2)
                ok("Сбой почты фиксируется, resend_pending.py отправляет повторно")

                out = Path(tmp) / "consents.csv"
                total = lead_count(db)
                exported = export_consents_csv(db, out)
                with out.open(encoding="utf-8-sig", newline="") as fh:
                    rows = list(csv.reader(fh, delimiter=";"))
                assert exported == total and len(rows) == total + 1 and rows[0][0] == "lead_uid"
                ok(f"Выгрузка журнала согласий в CSV ({exported} записей)")

                mode = oct(db.stat().st_mode & 0o777)
                ok(f"Файл базы создан (права {mode}; на Linux — 0o600)")

    print(f"\nВСЕ ТЕСТЫ СЕРВЕРА ПРОЙДЕНЫ ({PASSED}), временная база удалена")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
