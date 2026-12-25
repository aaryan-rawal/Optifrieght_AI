import asyncio
import csv
import io
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import UploadFile

from app.api.cargo import import_manual_csv
from app.source_adapters.csv_import import CSVImportAdapter, MAX_FILE_BYTES

HEADERS = [
    "source_record_id",
    "title",
    "category",
    "weight_kg",
    "pickup_name",
    "pickup_lat",
    "pickup_lng",
    "drop_name",
    "drop_lat",
    "drop_lng",
    "rate_inr",
    "hazardous",
    "pickup_window_start",
    "pickup_window_end",
]


def _row(source_record_id="row-1", **overrides):
    row = {
        "source_record_id": source_record_id,
        "title": "Steel load",
        "category": "steel_coils_sections",
        "weight_kg": "500",
        "pickup_name": "Pickup",
        "pickup_lat": "28.61",
        "pickup_lng": "77.21",
        "drop_name": "Drop",
        "drop_lat": "19.08",
        "drop_lng": "72.88",
        "rate_inr": "1000",
        "hazardous": "false",
    }
    row.update(overrides)
    return row


def _csv_bytes(rows, headers=HEADERS):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def test_csv_import_validates_and_preserves_provenance_without_raw_values():
    content = _csv_bytes([_row()])
    result = CSVImportAdapter().load_bytes(content)

    assert len(result.accepted) == 1
    assert result.accepted[0].source_record_id == "row-1"
    assert result.accepted[0].payload.pickup.lat == 28.61
    assert result.accepted[0].payload.hazardous is False
    assert result.source_file_sha256
    assert result.rejected == []


def test_csv_import_rejects_duplicate_ids_and_invalid_rows():
    result = CSVImportAdapter().load_bytes(_csv_bytes([
        _row("duplicate"),
        _row("duplicate", weight_kg="0"),
        _row("invalid-weight", weight_kg="not-a-number"),
    ]))

    assert len(result.accepted) == 1
    assert result.rejected[0]["reason"] == "duplicate_source_record_id"
    assert result.rejected[1]["reason"] == "invalid_weight_kg"
    assert "not-a-number" not in str(result.rejected)


def test_csv_import_rejects_bad_headers_and_oversized_files():
    with pytest.raises(ValueError, match="unsupported headers"):
        CSVImportAdapter().load_bytes(_csv_bytes([_row()], headers=[*HEADERS, "customer_email"]))
    with pytest.raises(ValueError, match="byte limit"):
        CSVImportAdapter().load_bytes(b"x" * (MAX_FILE_BYTES + 1))


def test_csv_import_requires_timezone_aware_ordered_pickup_window():
    invalid = _row(
        pickup_window_start="2026-11-22T09:00:00",
        pickup_window_end="2026-11-22T10:00:00",
    )
    result = CSVImportAdapter().load_bytes(_csv_bytes([invalid]))
    assert result.accepted == []
    assert result.rejected[0]["reason"] == "pickup_window_timezone_required"


class ScalarRows:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakeDB:
    def __init__(self, existing_ids=()):
        self.existing_ids = list(existing_ids)
        self.rows = []
        self.statements = []
        self.commit = AsyncMock()
        self.rollback = AsyncMock()

    async def scalars(self, statement):
        self.statements.append(statement)
        return ScalarRows(self.existing_ids)

    def add_all(self, rows):
        self.rows.extend(rows)


def _upload(content):
    return UploadFile(filename="cargo.csv", file=io.BytesIO(content))


def test_csv_endpoint_persists_unverified_source_and_file_hash():
    content = _csv_bytes([_row()])
    db = FakeDB()
    user = SimpleNamespace(id="client-id", role="client")
    result = asyncio.run(import_manual_csv(_upload(content), user=user, db=db))

    assert result["source_type"] == "csv_import"
    assert result["accepted_count"] == 1
    assert db.rows[0].source_type == "csv_import"
    assert db.rows[0].source_record_id == "row-1"
    assert db.rows[0].source_file_sha256 == result["source_file_sha256"]
    db.commit.assert_awaited_once()


def test_csv_endpoint_skips_previously_imported_source_record():
    db = FakeDB(existing_ids=["row-1"])
    user = SimpleNamespace(id="client-id", role="client")
    result = asyncio.run(import_manual_csv(_upload(_csv_bytes([_row()])), user=user, db=db))

    assert result["accepted_count"] == 0
    assert result["rejected"][0]["reason"] == "source_record_id_already_imported"
    assert db.rows == []
    db.commit.assert_not_awaited()
