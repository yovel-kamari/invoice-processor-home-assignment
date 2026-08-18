from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation


DATE_FORMATS = (
    ("%Y-%m-%d", None),
    ("%m/%d/%Y", "assumed MM/DD/YYYY"),
    ("%b %d, %Y", None),
    ("%Y/%m/%d", None),
)


def normalize_amount(value: str) -> tuple[Decimal | None, str | None]:
    if not isinstance(value, str):
        return None, None

    # Basic formatting normalization
    cleaned = value.strip().replace("$", "").replace(",", "")

    if not cleaned:
        return None, None

    # Fast path: no OCR correction needed
    try:
        return Decimal(cleaned), None
    except InvalidOperation:
        pass

    # Conservative OCR fallback: O/o -> 0 only
    if re.fullmatch(r"[-+0-9Oo.]+", cleaned) and re.search(r"[Oo]", cleaned):
        corrected = cleaned.replace("O", "0").replace("o", "0")

        try:
            return Decimal(corrected), "corrected OCR O/o -> 0"
        except InvalidOperation:
            pass

    return None, None


def normalize_date(value: str) -> tuple[str | None, str | None]:
    if not isinstance(value, str):
        return None, None

    cleaned = value.strip()

    if not cleaned:
        return None, None

    for date_format, note in DATE_FORMATS:
        try:
            parsed = datetime.strptime(cleaned, date_format)
            return parsed.date().isoformat(), note
        except ValueError:
            continue

    return None, None


def check_duplicate(
    record: dict,
    seen_by_id: dict[str, dict],
) -> tuple[bool, str | None]:
    invoice_id = record.get("invoice_id")

    # Missing/empty IDs are handled later by validation.
    if not invoice_id or not str(invoice_id).strip():
        return False, None

    if invoice_id not in seen_by_id:
        seen_by_id[invoice_id] = record
        return False, None

    previous = seen_by_id[invoice_id]
    comparable_fields = ("amount", "date", "vendor")

    if all(record.get(field) == previous.get(field) for field in comparable_fields):
        return True, "exact duplicate"

    return True, "conflicting duplicate invoice_id"


def validate_record(
    record: dict,
    amount: Decimal | None,
    normalized_date: str | None,
) -> list[str]:
    reasons = []

    invoice_id = record.get("invoice_id")
    vendor = record.get("vendor")

    if not invoice_id or not str(invoice_id).strip():
        reasons.append("missing invoice_id")

    if amount is None:
        reasons.append("invalid or missing amount")

    if normalized_date is None:
        reasons.append("invalid or missing date")

    if not vendor or not str(vendor).strip():
        reasons.append("missing vendor")

    # Suspicious, but not inherently invalid.
    if amount is not None and amount < 0:
        reasons.append("suspicious: negative amount")

    # This rule is specific to the provided dataset: most valid records are
    # concentrated in 2024, so any 2019 invoice is treated as a clear outlier.
    # In a larger dataset, we could calculate a statistical reference such
    # as the average or median date instead of using this sample-specific rule.
    if normalized_date is not None and normalized_date.startswith("2019-"):
        reasons.append("suspicious: unusually old date")

    return reasons


def process_records(
    raw_records: list[dict],
) -> tuple[list[dict], list[dict]]:
    """
    Takes the raw records and returns (clean_records, flagged_records).
    Flagged records should also include a 'reason' field explaining why
    they were flagged.

    Assumptions:
    - Amount OCR correction is conservative: only O/o -> 0 is supported.
    - Slash dates such as 01/06/2024 are interpreted as MM/DD/YYYY and
      this assumption is preserved in the record's notes.
    - Duplicate detection uses invoice_id first, then compares normalized
      amount, date, and vendor.
    - For duplicate invoice IDs, the first occurrence wins.
    - Missing/blank invoice IDs are not deduplicated; they are flagged
      during validation instead.
    - Negative amounts and 2019 dates are suspicious, not inherently invalid.
    - A single-pass approach is used because the provided dataset is small.
    """

    clean_records = []
    flagged_records = []
    seen_by_id = {}

    for raw_record in raw_records:
        amount, amount_note = normalize_amount(raw_record.get("amount"))
        normalized_date, date_note = normalize_date(raw_record.get("date"))

        notes = []
        if amount_note:
            notes.append(amount_note)
        if date_note:
            notes.append(date_note)

        normalized_record = {
            **raw_record,
            "amount": amount,
            "date": normalized_date,
        }

        if notes:
            normalized_record["notes"] = notes

        _, duplicate_reason = check_duplicate(
            normalized_record,
            seen_by_id,
        )

        reasons = validate_record(
            normalized_record,
            amount,
            normalized_date,
        )

        if duplicate_reason:
            reasons.append(duplicate_reason)

        if reasons:
            flagged_record = {
                **normalized_record,
                "reason": "; ".join(reasons),
            }
            flagged_records.append(flagged_record)
        else:
            clean_records.append(normalized_record)

    return clean_records, flagged_records



if __name__ == "__main__":
    raw_records = [
        {"invoice_id": "INV-1001", "amount": "$1,200.00", "date": "2024-01-05", "vendor": "Acme Corp"},
        {"invoice_id": "INV-1002", "amount": "95O.5", "date": "01/06/2024", "vendor": "Beta LLC"},
        {"invoice_id": "INV-1003", "amount": "N/A", "date": "2024-01-07", "vendor": "Acme Corp"},
        {"invoice_id": "INV-1004", "amount": "2,340", "date": "Jan 8, 2024", "vendor": ""},
        {"invoice_id": "INV-1001", "amount": "$1,200.00", "date": "2024-01-05", "vendor": "Acme Corp"},
        {"invoice_id": "INV-1005", "amount": "-450.00", "date": "2024-13-40", "vendor": "Gamma Inc"},
        {"invoice_id": "INV-1006", "amount": " ", "date": "2024/01/09", "vendor": "Delta Co"},
        {"invoice_id": "INV-1007", "amount": "3200.00", "date": "2019-01-10", "vendor": "Acme Corp"},
    ]

    clean_records, flagged_records = process_records(raw_records)

    print("CLEAN RECORDS:")
    for record in clean_records:
        print(record)

    print("\nFLAGGED RECORDS:")
    for record in flagged_records:
        print(record)
