"""
Lightweight document export service (JSON, CSV, TXT).
No heavy spreadsheet/Excel bloat as requested.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any

EXPORT_COLUMNS = [
    "id", "document_type", "status", "name", "father_name", "mother_name",
    "husband_name", "dob", "age", "gender", "mobile_number", "address",
    "city", "district", "state", "pincode", "document_number",
    "aadhaar_number", "pan_number", "dl_number", "voter_number",
    "passport_number", "ocr_engine", "ocr_confidence", "source_method",
    "created_at",
]


def export_records(records: list[dict[str, Any]], fmt: str = "json") -> tuple[bytes, str, str]:
    """Return (bytes, media_type, filename_ext)."""
    fmt = fmt.lower().strip()
    if fmt == "json":
        payload = json.dumps(records, indent=2, ensure_ascii=False).encode("utf-8")
        return payload, "application/json; charset=utf-8", "json"

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=EXPORT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for r in records:
            writer.writerow({k: r.get(k, "") for k in EXPORT_COLUMNS})
        return buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "csv"

    if fmt == "txt":
        lines: list[str] = []
        for idx, r in enumerate(records, start=1):
            lines.append(f"=== Record #{r.get('id', idx)} ({r.get('document_type', '')}) ===")
            for k in EXPORT_COLUMNS:
                val = r.get(k)
                if val not in ("", None):
                    lines.append(f"{k}: {val}")
            lines.append("")
        return "\n".join(lines).encode("utf-8"), "text/plain; charset=utf-8", "txt"

    raise ValueError(f"Unsupported export format: {fmt}. Use json, csv, or txt.")
