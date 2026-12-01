import csv
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

from ml.features import FEATURES, RISK_FEATURES
from ml.training.prepare_splits import prepare_splits as _prepare_splits
from ml.training.train_models import verify_split_bundle


def prepare_splits(*args, **kwargs):
    output_dir = Path(kwargs.get("output_dir", args[1]))
    definition = output_dir.parent / "label-definition.md"
    definition.write_text("Test-only approved label definition fixture.\n", encoding="utf-8")
    kwargs["label_definition_path"] = definition
    kwargs.setdefault(
        "allowed_entity_overlap_columns", ("vehicle_id", "route_corridor_id")
    )
    return _prepare_splits(*args, **kwargs)


def _write_dataset(path: Path, model: str = "a", group_count: int = 10) -> list[str]:
    targets = ("label_score",) if model == "a" else ("delay_minutes", "incremental_cost_inr")
    features = FEATURES if model == "a" else RISK_FEATURES
    group_column = "trip_id"
    columns = [
        *features,
        *targets,
        "source_type",
        "source_dataset",
        "source_record_id",
        group_column,
        "observed_at",
        "timestamp_source_timezone",
        "vehicle_id",
        "driver_id",
        "cargo_id",
        "route_corridor_id",
    ]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for group_index in range(group_count):
            for row_index in range(2):
                timestamp = datetime(2021, 1, 1, tzinfo=timezone.utc) + timedelta(days=group_index, minutes=row_index)
                row = {feature: str(1 + group_index + row_index) for feature in features}
                row.update({target: "5" for target in targets})
                row.update({
                    "source_type": "simulated",
                    "source_dataset": "approved-test-fixture",
                    "source_record_id": f"record-{group_index}-{row_index}",
                    group_column: f"group-{group_index}",
                    "observed_at": timestamp.isoformat(),
                    "timestamp_source_timezone": "UTC",
                    "vehicle_id": "shared-vehicle" if group_index < 9 else f"vehicle-{group_index}",
                    "driver_id": f"driver-{group_index}",
                    "cargo_id": f"cargo-{group_index}",
                    "route_corridor_id": "shared-corridor",
                })
                writer.writerow(row)
    return columns


@pytest.mark.parametrize("model", ["a", "b"])
def test_prepare_splits_are_reproducible_and_keep_groups_disjoint(
    tmp_path, model
):
    source = tmp_path / "curated.csv"
    _write_dataset(source, model=model)
    group_column = "trip_id"
    first = prepare_splits(
        source, tmp_path / "first", model=model, group_column=group_column,
        timestamp_column="observed_at", seed=13
    )
    second = prepare_splits(
        source, tmp_path / "second", model=model, group_column=group_column,
        timestamp_column="observed_at", seed=13
    )

    split_groups = {}
    split_timestamps = {}
    for split_name in ("train", "validation", "test"):
        with (tmp_path / "first" / f"{split_name}.csv").open(
            newline="", encoding="utf-8"
        ) as file:
            rows = list(csv.DictReader(file))
            split_groups[split_name] = {row[group_column] for row in rows}
            split_timestamps[split_name] = [datetime.fromisoformat(row["observed_at"]) for row in rows]
    assert not (split_groups["train"] & split_groups["validation"])
    assert not (split_groups["train"] & split_groups["test"])
    assert not (split_groups["validation"] & split_groups["test"])
    assert max(split_timestamps["train"]) < min(split_timestamps["validation"])
    assert max(split_timestamps["validation"]) < min(split_timestamps["test"])
    assert first["rows"] == second["rows"] == 20
    assert [first["splits"][name]["row_fraction"] for name in ("train", "validation", "test")] == [0.6, 0.2, 0.2]
    assert first["leakage_audit"]["vehicle_id"]["train_test_overlap_count"] > 0
    assert first["leakage_audit"]["route_corridor_id"]["train_test_overlap_count"] > 0
    assert first["allowed_entity_overlap_columns"] == ["route_corridor_id", "vehicle_id"]
    assert first["training_performed"] is False
    assert {
        split: first["splits"][split]["sha256"]
        for split in ("train", "validation", "test")
    } == {
        split: second["splits"][split]["sha256"]
        for split in ("train", "validation", "test")
    }


def test_training_requires_intact_prepared_split_bundle(tmp_path):
    source = tmp_path / "curated.csv"
    _write_dataset(source, group_count=10)
    split_dir = tmp_path / "splits"
    prepare_splits(
        source,
        split_dir,
        model="a",
        group_column="trip_id",
        timestamp_column="observed_at",
    )

    manifest, paths = verify_split_bundle(split_dir, "a")
    assert manifest["test_set_opened_for_training_or_tuning"] is False
    assert set(paths) == {"train", "validation", "test"}
    assert (split_dir / manifest["label_definition_file_name"]).is_file()
    assert manifest["target_definitions"]["label_score"]["unit"].startswith("score points")
    assert manifest["timestamp_source_counts"] == {"UTC": 20}

    with paths["test"].open("a", encoding="utf-8") as file:
        file.write("\n")
    with pytest.raises(ValueError, match="hash does not match"):
        verify_split_bundle(split_dir, "a")


def test_training_rejects_modified_label_definition(tmp_path):
    source = tmp_path / "curated.csv"
    _write_dataset(source)
    split_dir = tmp_path / "splits"
    manifest = prepare_splits(
        source,
        split_dir,
        model="a",
        group_column="trip_id",
        timestamp_column="observed_at",
    )
    (split_dir / manifest["label_definition_file_name"]).write_text(
        "Changed after split preparation.\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="Label definition file hash"):
        verify_split_bundle(split_dir, "a")


def test_prepare_splits_requires_explicit_entity_overlap_exceptions(tmp_path):
    source = tmp_path / "curated.csv"
    _write_dataset(source)
    definition = tmp_path / "label-definition.md"
    definition.write_text("Test-only approved label definition fixture.\n", encoding="utf-8")

    with pytest.raises(ValueError, match="overlap across splits"):
        _prepare_splits(
            source,
            tmp_path / "splits",
            model="a",
            group_column="trip_id",
            timestamp_column="observed_at",
            label_definition_path=definition,
        )


def test_prepare_splits_enforces_model_a_score_range(tmp_path):
    source = tmp_path / "curated.csv"
    columns = _write_dataset(source)
    with source.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    rows[0]["label_score"] = "100.1"
    with source.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="outside the approved 0-100 range"):
        prepare_splits(
            source,
            tmp_path / "splits",
            model="a",
            group_column="trip_id",
            timestamp_column="observed_at",
        )


def test_prepare_splits_rejects_missing_labels_without_creating_output(tmp_path):
    source = tmp_path / "curated.csv"
    columns = _write_dataset(source)
    columns.remove("label_score")
    with source.open("w", newline="", encoding="utf-8") as file:
        csv.DictWriter(file, fieldnames=columns).writeheader()

    output = tmp_path / "splits"
    with pytest.raises(ValueError, match="missing required columns"):
        prepare_splits(source, output, model="a", group_column="trip_id", timestamp_column="observed_at")
    assert not output.exists()


def test_prepare_splits_rejects_non_finite_features(tmp_path):
    source = tmp_path / "curated.csv"
    columns = _write_dataset(source)
    rows = []
    with source.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    rows[0][FEATURES[0]] = "nan"
    with source.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="non-finite"):
        prepare_splits(
            source, tmp_path / "splits", model="a", group_column="trip_id",
            timestamp_column="observed_at"
        )


def test_prepare_splits_rejects_raw_data_directory(tmp_path):
    raw_root = Path(__file__).resolve().parents[2] / "DATASETS" / "raw"
    raw_root.mkdir(parents=True, exist_ok=True)
    source = raw_root / "must-not-be-created.csv"
    with pytest.raises(ValueError, match="Raw source datasets"):
        prepare_splits(source, tmp_path / "splits", model="a", group_column="trip_id", timestamp_column="observed_at")


def test_prepare_splits_rejects_timezone_naive_timestamps(tmp_path):
    source = tmp_path / "curated.csv"
    columns = _write_dataset(source)
    with source.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    rows[0]["observed_at"] = "2021-01-01T00:00:00"
    with source.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="timezone-naive or ambiguous"):
        prepare_splits(source, tmp_path / "splits", model="a", group_column="trip_id", timestamp_column="observed_at")


def test_prepare_splits_rejects_temporally_overlapping_trip_windows(tmp_path):
    source = tmp_path / "curated.csv"
    columns = _write_dataset(source, group_count=4)
    with source.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        row["observed_at"] = "2021-01-01T00:00:00+00:00"
    with source.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="overlap too much"):
        prepare_splits(source, tmp_path / "splits", model="a", group_column="trip_id", timestamp_column="observed_at")


def test_prepare_splits_rejects_duplicate_source_record_across_trips(tmp_path):
    source = tmp_path / "curated.csv"
    columns = _write_dataset(source)
    with source.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    rows[2]["source_record_id"] = rows[0]["source_record_id"]
    with source.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match="multiple trip groups"):
        prepare_splits(source, tmp_path / "splits", model="a", group_column="trip_id", timestamp_column="observed_at")
