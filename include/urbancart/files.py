"""T1-T2: find the POS files of a business day and decide whether enough stores have arrived."""
from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path

FILE_NAME_PATTERN = re.compile(r"^([A-Za-z0-9]+)(?:_v(\d+))?\.csv$", re.IGNORECASE)


def list_sales_files(landing_dir, business_date: dt.date) -> dict[str, Path]:
    """T1. {store_id: path} of the files that count for this business day (DATASET.md §2)."""
    day_dir = Path(landing_dir) / "sales" / business_date.isoformat()
    if not day_dir.is_dir():
        return {}
    best_version = {}
    best_path = {}
    for path in day_dir.iterdir():
        if not path.is_file():
            continue
        match = FILE_NAME_PATTERN.match(path.name)
        if not match:
            continue
        if path.stat().st_size == 0:
            continue
        store_id = match.group(1).upper()
        if match.group(2):
            version = int(match.group(2))
        else:
            version = 1
        if store_id not in best_version or version > best_version[store_id]:
            best_version[store_id] = version
            best_path[store_id] = path
    return best_path


def expected_stores(landing_dir, business_date: dt.date) -> list[str]:
    """T2. Sorted ids of the stores that are open on this business day (landing/stores.csv)."""
    stores_path = Path(landing_dir) / "stores.csv"
    result = []
    with open(stores_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            opened_on = dt.date.fromisoformat(row["opened_on"].strip())
            closed_text = row["closed_on"].strip()
            if closed_text:
                closed_on = dt.date.fromisoformat(closed_text)
            else:
                closed_on = None
            if opened_on <= business_date and (closed_on is None or business_date < closed_on):
                result.append(row["store_id"].strip().upper())
    result.sort()
    return result


def sales_ready(landing_dir, business_date: dt.date, min_share: float) -> bool:
    """T2. True when files from at least `min_share` of the expected stores have arrived."""
    expected = expected_stores(landing_dir, business_date)
    if not expected:
        return True
    found = list_sales_files(landing_dir, business_date)
    count = 0
    for store_id in expected:
        if store_id in found:
            count += 1
    return (count / len(expected)) >= min_share
