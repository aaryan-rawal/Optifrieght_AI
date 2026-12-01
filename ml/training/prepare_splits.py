"""Create reproducible chronological, trip-disjoint splits from curated labels.

This utility prepares data only. It never trains a model, infers labels, or edits its
input. Supply privacy-safe provenance, an event timestamp, and a trip-level group key.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import json
import math
import random
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ml.features import FEATURE_SCHEMA_VERSION, FEATURES, RISK_FEATURES

ROOT = Path(__file__).resolve().parents[2]
PROVENANCE_COLUMNS = ("source_type", "source_dataset", "source_record_id")
MODEL_COLUMNS = {
    "a": (*FEATURES, "label_score"),
    "b": (*RISK_FEATURES, "delay_minutes", "incremental_cost_inr"),
}
LEAKAGE_AUDIT_COLUMNS = (
    "trip_id",
    "vehicle_id",
    "driver_id",
    "cargo_id",
    "route_corridor_id",
    "source_record_id",
)
ALLOWED_SOURCE_TYPES = {"real", "simulated", "synthetic"}
SPLIT_NAMES = ("train", "validation", "test")
TARGET_UNITS = {
    "a": {"label_score": "score points on the approved 0-100 scale"},
    "b": {
        "delay_minutes": "minutes",
        "incremental_cost_inr": "INR",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_utc_timestamp(value: str, line_number: int, column: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Input row {line_number} has an invalid {column}.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"Input row {line_number} has a timezone-naive or ambiguous {column}.")
    return parsed.astimezone(timezone.utc)


def _chronological_group_splits(
    groups: dict[str, list[dict[str, str]]],
    group_ranges: dict[str, tuple[datetime, datetime]],
    seed: int,
    train_fraction: float,
    validation_fraction: float,
) -> tuple[dict[str, set[str]], list[str]]:
    group_keys = sorted(
        groups,
        key=lambda key: (group_ranges[key][0], group_ranges[key][1], key),
    )
    if len(group_keys) < 3:
        raise ValueError("At least three trip groups are required for chronological train/validation/test splits.")

    prefix_rows = [0]
    prefix_latest: list[datetime] = []
    latest = None
    for key in group_keys:
        prefix_rows.append(prefix_rows[-1] + len(groups[key]))
        group_latest = group_ranges[key][1]
        latest = group_latest if latest is None else max(latest, group_latest)
        prefix_latest.append(latest)

    valid_cuts = []
    for cut in range(1, len(group_keys)):
        earliest_right = group_ranges[group_keys[cut]][0]
        if prefix_latest[cut - 1] < earliest_right:
            valid_cuts.append(cut)
    if len(valid_cuts) < 2:
        raise ValueError(
            "Trip time ranges overlap too much to create three strictly chronological, "
            "trip-disjoint splits without leakage."
        )

    total_rows = prefix_rows[-1]
    first_target = total_rows * train_fraction
    second_target = total_rows * (train_fraction + validation_fraction)
    candidate_pairs: list[tuple[float, int, int]] = []
    cut_rows = [prefix_rows[cut] for cut in valid_cuts]
    for position, first_cut in enumerate(valid_cuts[:-1]):
        later_rows = cut_rows[position + 1 :]
        next_position = bisect.bisect_left(later_rows, second_target)
        for offset in {max(0, next_position - 1), min(len(later_rows) - 1, next_position)}:
            second_cut = valid_cuts[position + 1 + offset]
            error = abs(prefix_rows[first_cut] - first_target) + abs(prefix_rows[second_cut] - second_target)
            candidate_pairs.append((error, first_cut, second_cut))
    best_error = min(pair[0] for pair in candidate_pairs)
    best_pairs = [(first, second) for error, first, second in candidate_pairs if error == best_error]
    first_cut, second_cut = random.Random(seed).choice(best_pairs)

    splits = {
        "train": set(group_keys[:first_cut]),
        "validation": set(group_keys[first_cut:second_cut]),
        "test": set(group_keys[second_cut:]),
    }
    return splits, group_keys


def _leakage_audit(
    rows_by_split: dict[str, list[dict[str, str]]],
    columns: list[str],
) -> dict:
    audit = {}
    pair_names = (
        ("train", "validation", "train_validation"),
        ("train", "test", "train_test"),
        ("validation", "test", "validation_test"),
    )
    for column in LEAKAGE_AUDIT_COLUMNS:
        if column not in columns:
            continue
        values = {
            split: {row[column].strip() for row in rows if row.get(column, "").strip()}
            for split, rows in rows_by_split.items()
        }
        audit[column] = {
            f"{left_name}_overlap_count": len(values[left] & values[right])
            for left, right, left_name in pair_names
        }
        audit[column]["unseen_test_group_count"] = len(
            values["test"] - values["train"] - values["validation"]
        )
    return audit


def prepare_splits(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    model: str,
    group_column: str,
    timestamp_column: str,
    label_definition_path: str | Path,
    timezone_source_column: str = "timestamp_source_timezone",
    allowed_entity_overlap_columns: tuple[str, ...] = (),
    seed: int = 42,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict:
    """Validate labels, then write strictly chronological, trip-disjoint splits."""
    if model not in MODEL_COLUMNS:
        raise ValueError("model must be 'a' or 'b'.")
    if not group_column.strip() or not timestamp_column.strip() or not timezone_source_column.strip():
        raise ValueError("Group, timestamp, and timestamp-source columns must be named.")
    if not 0 < train_fraction < 1 or not 0 < validation_fraction < 1:
        raise ValueError("train_fraction and validation_fraction must be between 0 and 1.")
    if train_fraction + validation_fraction >= 1:
        raise ValueError("train_fraction + validation_fraction must be less than 1.")
    unsupported_overlap_columns = set(allowed_entity_overlap_columns) - {
        "vehicle_id",
        "driver_id",
        "cargo_id",
        "route_corridor_id",
    }
    if unsupported_overlap_columns:
        raise ValueError(
            "Only vehicle_id, driver_id, cargo_id, and route_corridor_id may be "
            "explicitly allowed to overlap."
        )

    source_path = Path(input_path).expanduser().resolve()
    definition_path = Path(label_definition_path).expanduser().resolve()
    output_path = Path(output_dir).expanduser().resolve()
    raw_root = (ROOT / "DATASETS" / "raw").resolve()
    if source_path == raw_root or raw_root in source_path.parents:
        raise ValueError("Raw source datasets are not accepted; provide a curated labelled CSV.")
    if not source_path.is_file():
        raise FileNotFoundError(f"Input CSV does not exist: {source_path}")
    if not definition_path.is_file():
        raise FileNotFoundError(f"Label definition file does not exist: {definition_path}")
    if definition_path.stat().st_size == 0:
        raise ValueError("Label definition file must not be empty.")
    if output_path.exists():
        raise FileExistsError(f"Output directory already exists: {output_path}")

    columns = list(dict.fromkeys((
        *MODEL_COLUMNS[model],
        *PROVENANCE_COLUMNS,
        group_column,
        timestamp_column,
        timezone_source_column,
    )))
    numeric_columns = MODEL_COLUMNS[model]
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    group_ranges: dict[str, tuple[datetime, datetime]] = {}
    source_record_groups: dict[str, str] = {}
    source_type_counts: Counter[str] = Counter()
    source_datasets: set[str] = set()
    timezone_source_counts: Counter[str] = Counter()

    with source_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames:
            raise ValueError("Input CSV must have a header row.")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Input CSV contains duplicate column names.")
        missing_columns = sorted(set(columns) - set(reader.fieldnames))
        if missing_columns:
            raise ValueError(f"Input CSV is missing required columns: {', '.join(missing_columns)}")
        columns.extend(
            column
            for column in LEAKAGE_AUDIT_COLUMNS
            if column in reader.fieldnames and column not in columns
        )

        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Input row {line_number} has more fields than the header.")
            if any(not (row.get(column) or "").strip() for column in columns):
                raise ValueError(f"Input row {line_number} has a missing required value.")
            source_type = row["source_type"].strip().lower()
            if source_type not in ALLOWED_SOURCE_TYPES:
                raise ValueError(f"Input row {line_number} has an unsupported source_type.")
            for column in numeric_columns:
                try:
                    value = float(row[column])
                except ValueError as exc:
                    raise ValueError(f"Input row {line_number} has a non-numeric {column}.") from exc
                if not math.isfinite(value):
                    raise ValueError(f"Input row {line_number} has a non-finite {column}.")
                if model == "a" and column == "label_score" and not 0 <= value <= 100:
                    raise ValueError(
                        f"Input row {line_number} has a label_score outside the approved 0-100 range."
                    )

            group_key = row[group_column].strip()
            record_id = row["source_record_id"].strip()
            other_group = source_record_groups.get(record_id)
            if other_group is not None and other_group != group_key:
                raise ValueError(
                    f"Source record {record_id!r} is assigned to multiple trip groups; "
                    "resolve the duplicate before splitting."
                )
            source_record_groups[record_id] = group_key
            timestamp = _parse_utc_timestamp(row[timestamp_column], line_number, timestamp_column)
            row[timestamp_column] = timestamp.isoformat()
            current_range = group_ranges.get(group_key)
            group_ranges[group_key] = (
                min(current_range[0], timestamp) if current_range else timestamp,
                max(current_range[1], timestamp) if current_range else timestamp,
            )
            groups[group_key].append({column: row[column] for column in columns})
            source_type_counts[source_type] += 1
            source_datasets.add(row["source_dataset"].strip())
            timezone_source_counts[row[timezone_source_column].strip()] += 1

    if not groups:
        raise ValueError("Input CSV contains no data rows.")
    group_splits, ordered_groups = _chronological_group_splits(
        groups,
        group_ranges,
        seed,
        train_fraction,
        validation_fraction,
    )
    rows_by_split = {
        split_name: sorted(
            (row for group in group_set for row in groups[group]),
            key=lambda row: (row[timestamp_column], row[group_column]),
        )
        for split_name, group_set in group_splits.items()
    }
    leakage_audit = _leakage_audit(rows_by_split, columns)
    for column, counts in leakage_audit.items():
        if column in allowed_entity_overlap_columns:
            continue
        if any(
            count
            for name, count in counts.items()
            if name.endswith("_overlap_count")
        ):
            raise ValueError(
                f"Entity values in {column} overlap across splits; choose a group column "
                "that prevents this or explicitly allow this overlap."
            )

    split_metadata = {}
    output_path.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(definition_path, output_path / "label_definition")
    for split_name in SPLIT_NAMES:
        rows = rows_by_split[split_name]
        split_path = output_path / f"{split_name}.csv"
        with split_path.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=columns, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)
        group_times = [group_ranges[group] for group in group_splits[split_name]]
        split_metadata[split_name] = {
            "rows": len(rows),
            "groups": len(group_splits[split_name]),
            "row_fraction": len(rows) / sum(len(rows_for_split) for rows_for_split in rows_by_split.values()),
            "min_timestamp_utc": min(start for start, _ in group_times).isoformat(),
            "max_timestamp_utc": max(end for _, end in group_times).isoformat(),
            "source_types": dict(Counter(row["source_type"].strip().lower() for row in rows)),
            "sha256": _sha256(split_path),
        }

    manifest = {
        "schema_version": 2,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "model": model,
        "input_file_name": source_path.name,
        "input_sha256": _sha256(source_path),
        "label_definition_file_name": "label_definition",
        "label_definition_original_file_name": definition_path.name,
        "label_definition_sha256": _sha256(definition_path),
        "target_definitions": {
            target: {"unit": unit, "definition_file": "label_definition"}
            for target, unit in TARGET_UNITS[model].items()
        },
        "source_datasets": sorted(source_datasets),
        "group_column": group_column,
        "timestamp_column": timestamp_column,
        "timezone_source_column": timezone_source_column,
        "timestamp_normalization": "ISO-8601 timestamps normalized to UTC; source timezone metadata retained.",
        "timestamp_source_counts": dict(timezone_source_counts),
        "split_method": "chronological trip-group split with strictly non-overlapping timestamp ranges",
        "seed": seed,
        "target_row_fractions": {
            "train": train_fraction,
            "validation": validation_fraction,
            "test": 1 - train_fraction - validation_fraction,
        },
        "rows": sum(len(rows) for rows in rows_by_split.values()),
        "groups": len(groups),
        "group_order_chronological": ordered_groups == sorted(
            ordered_groups,
            key=lambda group: (group_ranges[group][0], group_ranges[group][1], group),
        ),
        "source_type_counts": dict(source_type_counts),
        "leakage_audit": leakage_audit,
        "allowed_entity_overlap_columns": sorted(allowed_entity_overlap_columns),
        "entity_overlap_policy": (
            "Cross-split overlaps are rejected unless the entity column is explicitly "
            "listed in allowed_entity_overlap_columns."
        ),
        "splits": split_metadata,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "training_performed": False,
        "test_set_opened_for_training_or_tuning": False,
        "label_semantics": "Provided by the dataset owner; not inferred by this tool.",
    }
    (output_path / "split_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("a", "b"), required=True)
    parser.add_argument("--input", required=True, help="Curated, labelled CSV; raw datasets are rejected.")
    parser.add_argument("--output-dir", required=True, help="New directory for train/validation/test CSVs.")
    parser.add_argument("--group-column", required=True, help="Trip/shipment identifier used to keep rows together.")
    parser.add_argument("--timestamp-column", required=True, help="Timezone-aware observation/event timestamp.")
    parser.add_argument(
        "--label-definition",
        required=True,
        help="Reviewed file defining the target label(s) and approved derivation rules.",
    )
    parser.add_argument("--timezone-source-column", default="timestamp_source_timezone")
    parser.add_argument(
        "--allow-entity-overlap",
        choices=("vehicle_id", "driver_id", "cargo_id", "route_corridor_id"),
        action="append",
        default=[],
        help="Explicitly permit a reported cross-split overlap for this entity type.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-fraction", type=float, default=0.6)
    parser.add_argument("--validation-fraction", type=float, default=0.2)
    args = parser.parse_args()
    try:
        manifest = prepare_splits(
            args.input,
            args.output_dir,
            model=args.model,
            group_column=args.group_column,
            timestamp_column=args.timestamp_column,
            label_definition_path=args.label_definition,
            timezone_source_column=args.timezone_source_column,
            allowed_entity_overlap_columns=tuple(args.allow_entity_overlap),
            seed=args.seed,
            train_fraction=args.train_fraction,
            validation_fraction=args.validation_fraction,
        )
    except (FileNotFoundError, FileExistsError, OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
