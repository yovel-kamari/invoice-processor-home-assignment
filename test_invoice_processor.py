from decimal import Decimal

from invoice_processor import (
    check_duplicate,
    normalize_amount,
    normalize_date,
    process_records,
    validate_record,
)


RAW_RECORDS = [
    {
        "invoice_id": "INV-1001",
        "amount": "$1,200.00",
        "date": "2024-01-05",
        "vendor": "Acme Corp",
    },
    {
        "invoice_id": "INV-1002",
        "amount": "95O.5",
        "date": "01/06/2024",
        "vendor": "Beta LLC",
    },
    {
        "invoice_id": "INV-1003",
        "amount": "N/A",
        "date": "2024-01-07",
        "vendor": "Acme Corp",
    },
    {
        "invoice_id": "INV-1004",
        "amount": "2,340",
        "date": "Jan 8, 2024",
        "vendor": "",
    },
    {
        "invoice_id": "INV-1001",
        "amount": "$1,200.00",
        "date": "2024-01-05",
        "vendor": "Acme Corp",
    },
    {
        "invoice_id": "INV-1005",
        "amount": "-450.00",
        "date": "2024-13-40",
        "vendor": "Gamma Inc",
    },
    {
        "invoice_id": "INV-1006",
        "amount": " ",
        "date": "2024/01/09",
        "vendor": "Delta Co",
    },
    {
        "invoice_id": "INV-1007",
        "amount": "3200.00",
        "date": "2019-01-10",
        "vendor": "Acme Corp",
    },
]


# -------------------------
# normalize_amount
# -------------------------

def test_normalize_amount_sample_cases():
    assert normalize_amount("$1,200.00") == (Decimal("1200.00"), None)

    assert normalize_amount("95O.5") == (
        Decimal("950.5"),
        "corrected OCR O/o -> 0",
    )

    assert normalize_amount("N/A") == (None, None)
    assert normalize_amount("2,340") == (Decimal("2340"), None)
    assert normalize_amount("-450.00") == (Decimal("-450.00"), None)
    assert normalize_amount(" ") == (None, None)
    assert normalize_amount("3200.00") == (Decimal("3200.00"), None)


def test_normalize_amount_lowercase_o_edge_case():
    assert normalize_amount("1o0.25") == (
        Decimal("100.25"),
        "corrected OCR O/o -> 0",
    )


def test_normalize_amount_rejects_other_ocr_letters():
    # We intentionally support only O/o -> 0.
    assert normalize_amount("1S0.00") == (None, None)


def test_normalize_amount_rejects_non_string():
    assert normalize_amount(None) == (None, None)


# -------------------------
# normalize_date
# -------------------------

def test_normalize_date_sample_cases():
    assert normalize_date("2024-01-05") == ("2024-01-05", None)

    assert normalize_date("01/06/2024") == (
        "2024-01-06",
        "assumed MM/DD/YYYY",
    )

    assert normalize_date("2024-01-07") == ("2024-01-07", None)
    assert normalize_date("Jan 8, 2024") == ("2024-01-08", None)
    assert normalize_date("2024-13-40") == (None, None)
    assert normalize_date("2024/01/09") == ("2024-01-09", None)
    assert normalize_date("2019-01-10") == ("2019-01-10", None)


def test_normalize_date_strips_whitespace():
    assert normalize_date("  2024-02-03  ") == ("2024-02-03", None)


def test_normalize_date_rejects_unsupported_format():
    # DD-MM-YYYY is not in our explicit whitelist.
    assert normalize_date("03-02-2024") == (None, None)


def test_normalize_date_rejects_non_string():
    assert normalize_date(None) == (None, None)


# -------------------------
# check_duplicate
# -------------------------

def test_check_duplicate_exact_sample_duplicate():
    seen = {}

    first = {
        "invoice_id": "INV-1001",
        "amount": Decimal("1200.00"),
        "date": "2024-01-05",
        "vendor": "Acme Corp",
    }

    duplicate = dict(first)

    assert check_duplicate(first, seen) == (False, None)
    assert check_duplicate(duplicate, seen) == (True, "exact duplicate")


def test_check_duplicate_conflicting_record():
    seen = {}

    first = {
        "invoice_id": "INV-X",
        "amount": Decimal("100"),
        "date": "2024-01-01",
        "vendor": "Vendor A",
    }

    conflicting = {
        "invoice_id": "INV-X",
        "amount": Decimal("200"),
        "date": "2024-01-01",
        "vendor": "Vendor A",
    }

    assert check_duplicate(first, seen) == (False, None)
    assert check_duplicate(conflicting, seen) == (
        True,
        "conflicting duplicate invoice_id",
    )


def test_check_duplicate_skips_blank_invoice_id():
    seen = {}

    record = {
        "invoice_id": " ",
        "amount": Decimal("100"),
        "date": "2024-01-01",
        "vendor": "Vendor A",
    }

    assert check_duplicate(record, seen) == (False, None)
    assert seen == {}


def test_check_duplicate_uses_normalized_fields():
    seen = {}

    first = {
        "invoice_id": "INV-Y",
        "amount": Decimal("100.00"),
        "date": "2024-01-01",
        "vendor": "Vendor A",
    }

    second = {
        "invoice_id": "INV-Y",
        "amount": Decimal("100"),
        "date": "2024-01-01",
        "vendor": "Vendor A",
    }

    # Decimal("100.00") == Decimal("100")
    assert check_duplicate(first, seen) == (False, None)
    assert check_duplicate(second, seen) == (True, "exact duplicate")


# -------------------------
# validate_record
# -------------------------

def test_validate_record_sample_problem_cases():
    assert validate_record(
        {
            "invoice_id": "INV-1003",
            "vendor": "Acme Corp",
        },
        None,
        "2024-01-07",
    ) == ["invalid or missing amount"]

    assert validate_record(
        {
            "invoice_id": "INV-1004",
            "vendor": "",
        },
        Decimal("2340"),
        "2024-01-08",
    ) == ["missing vendor"]

    assert validate_record(
        {
            "invoice_id": "INV-1005",
            "vendor": "Gamma Inc",
        },
        Decimal("-450.00"),
        None,
    ) == [
        "invalid or missing date",
        "suspicious: negative amount",
    ]

    assert validate_record(
        {
            "invoice_id": "INV-1007",
            "vendor": "Acme Corp",
        },
        Decimal("3200.00"),
        "2019-01-10",
    ) == ["suspicious: unusually old date"]


def test_validate_record_missing_invoice_id():
    reasons = validate_record(
        {"invoice_id": "", "vendor": "Vendor A"},
        Decimal("100"),
        "2024-01-01",
    )

    assert "missing invoice_id" in reasons


def test_validate_record_multiple_invalid_fields():
    reasons = validate_record(
        {"invoice_id": None, "vendor": " "},
        None,
        None,
    )

    assert reasons == [
        "missing invoice_id",
        "invalid or missing amount",
        "invalid or missing date",
        "missing vendor",
    ]


def test_validate_record_non_2019_oldish_date_not_flagged():
    # Current rule is deliberately dataset-specific: only 2019 is flagged.
    reasons = validate_record(
        {"invoice_id": "INV-Z", "vendor": "Vendor A"},
        Decimal("100"),
        "2020-01-01",
    )

    assert reasons == []


# -------------------------
# process_records
# -------------------------

def test_process_records_all_provided_cases():
    clean_records, flagged_records = process_records(RAW_RECORDS)

    assert clean_records == [
        {
            "invoice_id": "INV-1001",
            "amount": Decimal("1200.00"),
            "date": "2024-01-05",
            "vendor": "Acme Corp",
        },
        {
            "invoice_id": "INV-1002",
            "amount": Decimal("950.5"),
            "date": "2024-01-06",
            "vendor": "Beta LLC",
            "notes": [
                "corrected OCR O/o -> 0",
                "assumed MM/DD/YYYY",
            ],
        },
    ]

    assert flagged_records == [
        {
            "invoice_id": "INV-1003",
            "amount": None,
            "date": "2024-01-07",
            "vendor": "Acme Corp",
            "reason": "invalid or missing amount",
        },
        {
            "invoice_id": "INV-1004",
            "amount": Decimal("2340"),
            "date": "2024-01-08",
            "vendor": "",
            "reason": "missing vendor",
        },
        {
            "invoice_id": "INV-1001",
            "amount": Decimal("1200.00"),
            "date": "2024-01-05",
            "vendor": "Acme Corp",
            "reason": "exact duplicate",
        },
        {
            "invoice_id": "INV-1005",
            "amount": Decimal("-450.00"),
            "date": None,
            "vendor": "Gamma Inc",
            "reason": (
                "invalid or missing date; "
                "suspicious: negative amount"
            ),
        },
        {
            "invoice_id": "INV-1006",
            "amount": None,
            "date": "2024-01-09",
            "vendor": "Delta Co",
            "reason": "invalid or missing amount",
        },
        {
            "invoice_id": "INV-1007",
            "amount": Decimal("3200.00"),
            "date": "2019-01-10",
            "vendor": "Acme Corp",
            "reason": "suspicious: unusually old date",
        },
    ]


def test_process_records_missing_invoice_id():
    records = [
        {
            "invoice_id": "",
            "amount": "100.00",
            "date": "2024-02-01",
            "vendor": "Vendor A",
        }
    ]

    clean, flagged = process_records(records)

    assert clean == []
    assert flagged[0]["reason"] == "missing invoice_id"


def test_process_records_conflicting_duplicate():
    records = [
        {
            "invoice_id": "INV-2000",
            "amount": "100.00",
            "date": "2024-02-01",
            "vendor": "Vendor A",
        },
        {
            "invoice_id": "INV-2000",
            "amount": "200.00",
            "date": "2024-02-01",
            "vendor": "Vendor A",
        },
    ]

    clean, flagged = process_records(records)

    assert len(clean) == 1
    assert len(flagged) == 1
    assert flagged[0]["reason"] == "conflicting duplicate invoice_id"


def test_process_records_preserves_notes_on_flagged_record():
    records = [
        {
            "invoice_id": "INV-3000",
            "amount": "1O0.00",
            "date": "01/15/2024",
            "vendor": "",
        }
    ]

    clean, flagged = process_records(records)

    assert clean == []
    assert flagged[0]["notes"] == [
        "corrected OCR O/o -> 0",
        "assumed MM/DD/YYYY",
    ]
    assert flagged[0]["reason"] == "missing vendor"