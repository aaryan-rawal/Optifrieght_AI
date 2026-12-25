"""Strict, provenance-preserving import for client-supplied freight CSVs."""
from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.schemas import ManualCargoIn

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_RECORDS = 1000
REQUIRED_HEADERS = {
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
}
OPTIONAL_HEADERS = {
    "rate_inr",
    "pickup_window_start",
    "pickup_window_end",
    "loading_minutes",
    "unloading_minutes",
    "waiting_minutes",
    "hazardous",
    "hazardous_description",
    "food_storage_type",
    "package_count",
    "volume_m3",
    "required_vehicle_type",
    "special_handling",
}


@dataclass(frozen=True)
class CSVImportRecord:
    row_number: int
    source_record_id: str
    payload: ManualCargoIn


@dataclass(frozen=True)
class CSVImportResult:
    accepted: list[CSVImportRecord]
    rejected: list[dict[str, Any]]
    source_file_sha256: str


class CSVImportAdapter:
    """Validate a strict, flat CSV template without modifying its source."""

    def __init__(self, filepath: str | Path | None = None):
        self.filepath = Path(filepath) if filepath is not None else None

    def load(self) -> CSVImportResult:
        if self.filepath is None:
            raise ValueError("A CSV file path is required for load().")
        if self.filepath.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"CSV file exceeds the {MAX_FILE_BYTES}-byte limit.")
        return self.load_bytes(self.filepath.read_bytes())

    def load_bytes(self, content: bytes) -> CSVImportResult:
        if not content:
            raise ValueError("CSV file is empty.")
        if len(content) > MAX_FILE_BYTES:
            raise ValueError(f"CSV file exceeds the {MAX_FILE_BYTES}-byte limit.")
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV must be UTF-8 encoded.") from exc

        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if not reader.fieldnames:
            raise ValueError("CSV must include a header row.")
        headers = [header.strip().lower() for header in reader.fieldnames if header is not None]
        if len(headers) != len(reader.fieldnames) or any(not header for header in headers):
            raise ValueError("CSV headers must be non-empty text.")
        if len(headers) != len(set(headers)):
            raise ValueError("CSV contains duplicate headers.")
        missing = REQUIRED_HEADERS - set(headers)
        unknown = set(headers) - REQUIRED_HEADERS - OPTIONAL_HEADERS
        if missing:
            raise ValueError(f"CSV is missing required headers: {', '.join(sorted(missing))}.")
        if unknown:
            raise ValueError(f"CSV contains unsupported headers: {', '.join(sorted(unknown))}.")
        reader.fieldnames = headers

        accepted: list[CSVImportRecord] = []
        rejected: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        row_count = 0
        data_row_count = 0
        try:
            for row_count, row in enumerate(reader, start=1):
                row_number = row_count + 1
                if None in row:
                    data_row_count += 1
                    if data_row_count > MAX_RECORDS:
                        raise ValueError(f"CSV exceeds the {MAX_RECORDS}-record limit.")
                    rejected.append({"row_number": row_number, "reason": "extra_columns"})
                    continue
                if all(value is None or not value.strip() for value in row.values()):
                    continue
                data_row_count += 1
                if data_row_count > MAX_RECORDS:
                    raise ValueError(f"CSV exceeds the {MAX_RECORDS}-record limit.")

                source_record_id = (row.get("source_record_id") or "").strip()
                if not source_record_id or len(source_record_id) > 128:
                    rejected.append({
                        "row_number": row_number,
                        "reason": "invalid_source_record_id",
                    })
                    continue
                if source_record_id in seen_ids:
                    rejected.append({
                        "row_number": row_number,
                        "source_record_id": source_record_id,
                        "reason": "duplicate_source_record_id",
                    })
                    continue
                seen_ids.add(source_record_id)

                try:
                    payload = self._validated_payload(row)
                except ValidationError as exc:
                    fields = sorted({
                        ".".join(str(part) for part in error["loc"])
                        for error in exc.errors()
                    })
                    rejected.append({
                        "row_number": row_number,
                        "source_record_id": source_record_id,
                        "reason": "invalid_fields",
                        "fields": fields,
                    })
                    continue
                except ValueError as exc:
                    rejected.append({
                        "row_number": row_number,
                        "source_record_id": source_record_id,
                        "reason": str(exc),
                    })
                    continue
                accepted.append(CSVImportRecord(row_number, source_record_id, payload))
        except csv.Error as exc:
            raise ValueError("CSV contains malformed quoting or row structure.") from exc

        if data_row_count == 0:
            raise ValueError("CSV contains no data rows.")
        return CSVImportResult(
            accepted=accepted,
            rejected=rejected,
            source_file_sha256=hashlib.sha256(content).hexdigest(),
        )

    @classmethod
    def _validated_payload(cls, row: dict[str, str | None]) -> ManualCargoIn:
        pickup_start = cls._optional_text(row, "pickup_window_start")
        pickup_end = cls._optional_text(row, "pickup_window_end")
        if bool(pickup_start) != bool(pickup_end):
            raise ValueError("pickup_window_pair_required")
        if pickup_start and pickup_end:
            start = cls._parse_datetime(pickup_start)
            end = cls._parse_datetime(pickup_end)
            if start >= end:
                raise ValueError("invalid_pickup_window")

        hazardous_value = cls._optional_text(row, "hazardous")
        hazardous = False if hazardous_value is None else cls._parse_boolean(hazardous_value)
        values = {
            "title": (row.get("title") or "").strip(),
            "category": (row.get("category") or "").strip(),
            "weight_kg": cls._required_float(row, "weight_kg"),
            "rate_inr": cls._optional_float(row, "rate_inr"),
            "pickup": {
                "name": (row.get("pickup_name") or "").strip(),
                "lat": cls._required_float(row, "pickup_lat"),
                "lng": cls._required_float(row, "pickup_lng"),
            },
            "drop": {
                "name": (row.get("drop_name") or "").strip(),
                "lat": cls._required_float(row, "drop_lat"),
                "lng": cls._required_float(row, "drop_lng"),
            },
            "pickup_window_start": pickup_start,
            "pickup_window_end": pickup_end,
            "loading_minutes": cls._optional_float(row, "loading_minutes"),
            "unloading_minutes": cls._optional_float(row, "unloading_minutes"),
            "waiting_minutes": cls._optional_float(row, "waiting_minutes"),
            "hazardous": hazardous,
            "hazardous_description": cls._optional_text(row, "hazardous_description"),
            "food_storage_type": cls._optional_text(row, "food_storage_type") or "not_food",
            "package_count": cls._optional_int(row, "package_count"),
            "volume_m3": cls._optional_float(row, "volume_m3"),
            "required_vehicle_type": cls._optional_text(row, "required_vehicle_type"),
            "special_handling": cls._optional_text(row, "special_handling"),
        }
        return ManualCargoIn.model_validate(values)

    @staticmethod
    def _optional_text(row: dict[str, str | None], field: str) -> str | None:
        value = row.get(field)
        return value.strip() if value and value.strip() else None

    @classmethod
    def _required_float(cls, row: dict[str, str | None], field: str) -> float:
        value = cls._optional_text(row, field)
        if value is None:
            raise ValueError(f"missing_{field}")
        return cls._parse_float(value, field)

    @classmethod
    def _optional_float(cls, row: dict[str, str | None], field: str) -> float | None:
        value = cls._optional_text(row, field)
        return cls._parse_float(value, field) if value is not None else None

    @staticmethod
    def _parse_float(value: str, field: str) -> float:
        try:
            return float(value)
        except ValueError as exc:
            raise ValueError(f"invalid_{field}") from exc

    @classmethod
    def _optional_int(cls, row: dict[str, str | None], field: str) -> int | None:
        value = cls._optional_text(row, field)
        if value is None:
            return None
        try:
            return int(value)
        except ValueError as exc:
            raise ValueError(f"invalid_{field}") from exc

    @staticmethod
    def _parse_boolean(value: str) -> bool:
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes"}:
            return True
        if normalized in {"false", "0", "no"}:
            return False
        raise ValueError("invalid_hazardous")

    @staticmethod
    def _parse_datetime(value: str) -> datetime:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid_pickup_window") from exc
        if parsed.tzinfo is None:
            raise ValueError("pickup_window_timezone_required")
        return parsed
