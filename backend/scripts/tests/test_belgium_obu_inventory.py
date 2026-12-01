import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.inventory_belgium_obu import csv_quality_info, json_structure_info


def test_full_csv_inventory_counts_rows_without_emitting_cell_values(tmp_path):
    source = tmp_path / "headerless.csv"
    source.write_text(
        "segment-A,2021-01-01T00:00:00,10,1.5\n"
        "segment-B,1609459200,12,2.0\n"
        "segment-C,2021-01-01T01:00:00+01:00,,\n"
        "\n"
        "segment-D,1609459200000\n",
        encoding="utf-8",
    )

    report = csv_quality_info(source)
    serialized = json.dumps(report)

    assert report["full_scan"] is True
    assert report["total_nonblank_rows"] == 4
    assert report["blank_rows"] == 1
    assert report["modal_column_count"] == 4
    assert report["rows_with_unexpected_column_count"] == 1
    assert report["columns"][1]["text_timestamp_values"] == 2
    assert report["columns"][1]["naive_text_timestamp_values"] == 1
    assert report["columns"][1]["timezone_aware_text_timestamp_values"] == 1
    assert report["columns"][1]["epoch_seconds_candidate_values"] == 1
    assert "segment-A" not in serialized
    assert "1609459200" not in serialized


def test_json_inventory_reports_schema_keys_but_not_property_values(tmp_path):
    source = tmp_path / "streets.json"
    source.write_text(
        json.dumps({
            "type": "FeatureCollection",
            "crs": {"type": "name", "properties": {"name": "CRS84"}},
            "features": [{
                "type": "Feature",
                "id": "private-segment-id",
                "properties": {"road_class": "local"},
                "geometry": {"type": "Polygon", "coordinates": []},
            }],
        }),
        encoding="utf-8",
    )

    report = json_structure_info(source)
    serialized = json.dumps(report)

    assert report["feature_count"] == 1
    assert report["geometry_types"] == ["Polygon"]
    assert report["feature_keys"] == ["geometry", "id", "properties", "type"]
    assert report["property_keys"] == ["road_class"]
    assert "private-segment-id" not in serialized
    assert "local" not in serialized
