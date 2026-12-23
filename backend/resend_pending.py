#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Повторная отправка уведомлений по заявкам, у которых письмо или сообщение в чат
не дошло (статус failed или pending старше 5 минут).
Запускается таймером systemd klpx-resend.timer или вручную:
  python -B backend/resend_pending.py --db /var/lib/klpx/klpx_leads.sqlite3
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app import connect_db, init_db, notify_lead  # noqa: E402


def resend_pending(db_path: Path, min_age_minutes: int = 5, limit: int = 50) -> dict:
    init_db(db_path)
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=min_age_minutes)).isoformat()
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            """SELECT lead_uid FROM leads
               WHERE (email_status = 'failed' OR chat_status = 'failed'
                      OR ((email_status = 'pending' OR chat_status = 'pending') AND created_at_utc < ?))
               ORDER BY id ASC LIMIT ?;""",
            (cutoff, limit),
        ).fetchall()
    finally:
        conn.close()
    result = {"checked": len(rows), "sent": 0, "failed": 0}
    for row in rows:
        statuses = notify_lead(row["lead_uid"], str(db_path), only_failed=True)
        if "failed" in statuses.values():
            result["failed"] += 1
        else:
            result["sent"] += 1
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Повторная отправка неотправленных уведомлений о заявках")
    parser.add_argument("--db", default=os.environ.get("KLPX_DB_PATH", "/var/lib/klpx/klpx_leads.sqlite3"))
    parser.add_argument("--min-age", type=int, default=5, help="Минимальный возраст заявки со статусом pending, минут")
    args = parser.parse_args()
    res = resend_pending(Path(args.db), args.min_age)
    print(f"[OK] Проверено: {res['checked']}, отправлено: {res['sent']}, с ошибкой: {res['failed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
