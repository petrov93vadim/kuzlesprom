#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CLI-утилита экспорта журнала согласий субъектов ПДн (152-ФЗ / 38-ФЗ) из SQLite в CSV.
Пример:
  python -B backend/export_consents.py --db /var/lib/klpx/klpx_leads.sqlite3 --out consents_export.csv
"""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
import sqlite3


def export_consents_csv(db_path: Path, out_path: Path, since_iso: str | None = None) -> int:
    if not db_path.is_file():
        raise FileNotFoundError(f"База данных не найдена: {db_path}")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        query = """
            SELECT
                c.lead_uid,
                c.created_at_msk,
                c.created_at_utc,
                c.consent_version,
                c.consent_text_sha256,
                c.consent_pdn,
                c.consent_marketing,
                c.client_ip,
                l.tax_mode,
                l.delivery_region,
                l.page_source
            FROM consent_audit_log AS c
            JOIN leads AS l ON l.lead_uid = c.lead_uid
        """
        params: tuple = ()
        if since_iso:
            query += " WHERE c.created_at_utc >= ?"
            params = (since_iso,)
        query += " ORDER BY c.id ASC;"

        rows = conn.execute(query, params).fetchall()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, delimiter=";")
            writer.writerow(
                [
                    "lead_uid",
                    "created_at_msk",
                    "created_at_utc",
                    "consent_version",
                    "consent_text_sha256",
                    "consent_pdn",
                    "consent_marketing",
                    "client_ip",
                    "tax_mode",
                    "delivery_region",
                    "page_source",
                ]
            )
            for r in rows:
                writer.writerow([r[k] for k in r.keys()])
        return len(rows)
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Экспорт журнала согласий 152-ФЗ в CSV")
    parser.add_argument(
        "--db",
        default=os.environ.get("KLPX_DB_PATH", "/var/lib/klpx/klpx_leads.sqlite3"),
        help="Путь к файлу SQLite БД",
    )
    parser.add_argument("--out", required=True, help="Путь к выходному CSV-файлу")
    parser.add_argument("--since", default=None, help="Фильтр UTC ISO (>=)")
    args = parser.parse_args()

    count = export_consents_csv(Path(args.db), Path(args.out), args.since)
    print(f"[OK] Exported {count} consent records to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
