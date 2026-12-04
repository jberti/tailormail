import csv
import io

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.models.recipients import RECIPIENT_TYPES, TYPE_PROSPECT, Recipient

MAX_ROWS = 10_000
MAX_BYTES = 5 * 1024 * 1024
RESERVED = {"email", "name", "type"}


class ImportError_(Exception):
    """The whole file is unusable (as opposed to a single bad row)."""


def normalize_email(raw: str) -> str:
    return validate_email(raw.strip(), check_deliverability=False).normalized.lower()


def import_recipients(db: DbSession, data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise ImportError_("File is larger than 5 MB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = [h.strip() for h in (reader.fieldnames or []) if h is not None]
    lowered = {h.lower(): h for h in headers}
    if "email" not in lowered:
        raise ImportError_("The CSV must have an 'email' column")

    created = updated = 0
    rejected: list[dict] = []
    seen: set[str] = set()
    rows = list(reader)
    if len(rows) > MAX_ROWS:
        raise ImportError_(f"The CSV has more than {MAX_ROWS} rows")

    for index, raw_row in enumerate(rows, start=2):  # row 1 is the header
        row = {(k or "").strip(): (v or "").strip() for k, v in raw_row.items() if k is not None}
        try:
            email = normalize_email(row.get(lowered["email"], ""))
        except EmailNotValidError:
            rejected.append({"row": index, "reason": "Invalid email address"})
            continue
        if email in seen:
            rejected.append({"row": index, "reason": "Duplicate email in file"})
            continue
        type_raw = row.get(lowered["type"], "").lower() if "type" in lowered else ""
        if type_raw and type_raw not in RECIPIENT_TYPES:
            rejected.append({"row": index, "reason": f"Invalid type '{type_raw}' (use client or prospect)"})
            continue
        seen.add(email)
        name = row.get(lowered["name"], "") if "name" in lowered else ""
        extras = {h: row.get(h, "") for h in headers if h.lower() not in RESERVED and row.get(h, "") != ""}
        existing = db.scalar(select(Recipient).where(Recipient.email == email))
        if existing is None:
            db.add(Recipient(email=email, name=name[:200], type=type_raw or TYPE_PROSPECT, fields=extras))
            created += 1
        else:
            # status is never touched here: unsubscribed and bounced recipients stay excluded.
            if name:
                existing.name = name[:200]
            if type_raw:
                existing.type = type_raw
            if extras:
                existing.fields = {**existing.fields, **extras}
            updated += 1
    db.flush()
    return {"created": created, "updated": updated, "rejected": rejected}
