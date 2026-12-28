"""T7: the daily report that operations reads every morning."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal


def build_report(conn, business_date: dt.date, expected: list[str], files: dict) -> dict:
    """T7. The report dict of DATASET.md §5."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT store_id, file_name, rows_read, rows_loaded, rows_rejected, duplicates
            FROM urbancart.load_audit
            WHERE business_date = %s
            """,
            (business_date,),
        )
        audit_rows = cur.fetchall()

        cur.execute(
            """
            SELECT reason, count(*)
            FROM urbancart.rejects
            WHERE business_date = %s
            GROUP BY reason
            """,
            (business_date,),
        )
        reject_rows = cur.fetchall()

        cur.execute(
            """
            SELECT COALESCE(SUM(net_amount), 0)
            FROM urbancart.daily_store_sales
            WHERE business_date = %s
            """,
            (business_date,),
        )
        net_amount_row = cur.fetchone()

    loaded_stores = []
    rows_loaded = 0
    rows_rejected = 0
    duplicates = 0
    for store_id, file_name, read_count, loaded_count, rejected_count, duplicate_count in audit_rows:
        loaded_stores.append(store_id)
        rows_loaded += loaded_count
        rows_rejected += rejected_count
        duplicates += duplicate_count
    loaded_stores.sort()

    missing_stores = []
    for store_id in expected:
        if store_id not in loaded_stores:
            missing_stores.append(store_id)
    missing_stores.sort()

    ignored_files = []
    for store_id, path in files.items():
        if store_id not in expected:
            ignored_files.append(path.name)
    ignored_files.sort()

    rejects_by_reason = {}
    for reason, count in reject_rows:
        rejects_by_reason[reason] = count
    rejects_by_reason = dict(sorted(rejects_by_reason.items()))

    net_amount = Decimal(net_amount_row[0]).quantize(Decimal("0.01"))

    expected_sorted = sorted(expected)

    return {
        "business_date": business_date.isoformat(),
        "expected_stores": expected_sorted,
        "loaded_stores": loaded_stores,
        "missing_stores": missing_stores,
        "ignored_files": ignored_files,
        "rows_loaded": rows_loaded,
        "rows_rejected": rows_rejected,
        "duplicates": duplicates,
        "rejects_by_reason": rejects_by_reason,
        "net_amount": str(net_amount),
    }
