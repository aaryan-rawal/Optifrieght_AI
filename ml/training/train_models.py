"""Train LightGBM models from validated chronological train/validation/test splits.

Model A predicts an owner-approved ``label_score``. Model B fits quantile
regressors for ``delay_minutes`` and ``incremental_cost_inr``. The held-out test
split is opened only after fitting and validation-based early stopping finish.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ml.features import FEATURES, RISK_FEATURES, FEATURE_SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[2]
QUANTILES = (0.1, 0.5, 0.9)
SPLIT_NAMES = ("train", "validation", "test")
EXPECTED_SPLIT_METHOD = (
    "chronological trip-group split with strictly non-overlapping timestamp ranges"
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_split_bundle(split_dir: str | Path, model: str) -> tuple[dict, dict[str, Path]]:
    """Verify the split manifest and file hashes before reading model inputs."""
    directory = Path(split_dir).expanduser().resolve()
    manifest_path = directory / "split_manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Split manifest is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("Split manifest root must be a JSON object.")
    if manifest.get("schema_version") != 2:
        raise ValueError("Unsupported split manifest schema; regenerate the splits.")
    if manifest.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
        raise ValueError("Split feature schema does not match the current training contract.")
    if not manifest.get("label_definition_file_name") or not manifest.get(
        "label_definition_sha256"
    ):
        raise ValueError("Split manifest does not identify a hashed label definition.")
    definition_path = directory / manifest["label_definition_file_name"]
    if not definition_path.is_file() or _sha256(definition_path) != manifest[
        "label_definition_sha256"
    ]:
        raise ValueError("Label definition file hash does not match split_manifest.json.")
    expected_target_units = {
        "a": {"label_score": "score points on the approved 0-100 scale"},
        "b": {"delay_minutes": "minutes", "incremental_cost_inr": "INR"},
    }[model]
    target_definitions = manifest.get("target_definitions")
    if (
        not isinstance(target_definitions, dict)
        or set(target_definitions) != set(expected_target_units)
        or any(not isinstance(target_definitions.get(target), dict) for target in expected_target_units)
        or any(
            target_definitions[target].get("unit") != unit
            or target_definitions[target].get("definition_file")
            != manifest["label_definition_file_name"]
            for target, unit in expected_target_units.items()
        )
    ):
        raise ValueError("Split manifest target definitions do not match the model contract.")
    if manifest.get("model") != model:
        raise ValueError("Split manifest model does not match --model.")
    if manifest.get("split_method") != EXPECTED_SPLIT_METHOD:
        raise ValueError("Training requires chronological, trip-disjoint splits.")
    if manifest.get("test_set_opened_for_training_or_tuning") is not False:
        raise ValueError("The test split must remain unopened during training and tuning.")
    for key in (
        "group_column",
        "timestamp_column",
        "timezone_source_column",
        "timestamp_normalization",
    ):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise ValueError(f"Split manifest is missing required {key} metadata.")
    if not isinstance(manifest.get("timestamp_source_counts"), dict):
        raise ValueError("Split manifest timezone-source counts must be an object.")
    allowed_overlaps = set(manifest.get("allowed_entity_overlap_columns", []))
    if not allowed_overlaps <= {
        "vehicle_id",
        "driver_id",
        "cargo_id",
        "route_corridor_id",
    }:
        raise ValueError("Split manifest contains an unsupported entity-overlap exception.")
    leakage_audit = manifest.get("leakage_audit", {})
    if not isinstance(leakage_audit, dict):
        raise ValueError("Split manifest leakage audit must be an object.")
    for column, counts in leakage_audit.items():
        if not isinstance(counts, dict):
            raise ValueError("Split manifest leakage audit entries must be objects.")
        if column in allowed_overlaps:
            continue
        if any(
            count
            for name, count in counts.items()
            if name.endswith("_overlap_count")
        ):
            raise ValueError(f"Split manifest reports unapproved cross-split overlap in {column}.")

    source_types = manifest.get("source_type_counts")
    if not isinstance(source_types, dict) or len(source_types) != 1 or next(iter(source_types), None) not in {
        "real",
        "simulated",
        "synthetic",
    }:
        raise ValueError("Train real and simulated/synthetic datasets separately.")

    paths = {name: directory / f"{name}.csv" for name in SPLIT_NAMES}
    split_details = manifest.get("splits")
    if not isinstance(split_details, dict):
        raise ValueError("Split manifest split metadata must be an object.")
    for name, path in paths.items():
        if not path.is_file():
            raise ValueError(f"{name} split is missing: {path}")
        split_detail = split_details.get(name)
        if not isinstance(split_detail, dict):
            raise ValueError(f"{name} split metadata is missing from split_manifest.json.")
        expected_hash = split_detail.get("sha256")
        if not expected_hash or _sha256(path) != expected_hash:
            raise ValueError(f"{name} split hash does not match split_manifest.json.")
    return manifest, paths


def _read_split(path: Path, required_columns: tuple[str, ...]) -> pd.DataFrame:
    frame = pd.read_csv(path)
    missing = sorted(set(required_columns) - set(frame.columns))
    if missing:
        raise ValueError(f"{path.name} is missing required columns: {', '.join(missing)}")
    if frame.empty:
        raise ValueError(f"{path.name} contains no rows.")
    if "source_type" in frame and frame["source_type"].nunique() != 1:
        raise ValueError(f"{path.name} mixes source types; train real and simulated data separately.")
    for column in required_columns:
        if column == "source_type":
            continue
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        if not np.isfinite(frame[column].to_numpy(dtype=float)).all():
            raise ValueError(f"{path.name} contains non-finite values in {column}.")
    return frame


def pinball_loss(actual, predicted, quantile: float) -> float:
    error = np.asarray(actual) - np.asarray(predicted)
    return float(np.mean(np.maximum(quantile * error, (quantile - 1) * error)))


def regression_metrics(actual, predicted) -> dict[str, float | None]:
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    error = predicted - actual
    total_variance = float(np.sum((actual - np.mean(actual)) ** 2))
    r2 = (
        float(1 - np.sum(error**2) / total_variance)
        if total_variance > 0
        else None
    )
    return {
        "mae": float(np.mean(np.abs(error))),
        "rmse": float(np.sqrt(np.mean(error**2))),
        "r2": r2,
    }


def quantile_metrics(actual, predictions: dict[float, np.ndarray]) -> dict:
    actual = np.asarray(actual, dtype=float)
    ordered = {q: np.asarray(predictions[q], dtype=float) for q in QUANTILES}
    quantile_results = {}
    for quantile, prediction in ordered.items():
        suffix = f"p{int(quantile * 100):02d}"
        quantile_results[suffix] = {
            "pinball_loss": pinball_loss(actual, prediction, quantile),
            "coverage": float(np.mean(actual <= prediction)),
        }

    crossing_pairs = {}
    any_crossing = np.zeros(len(actual), dtype=bool)
    for lower, upper in zip(QUANTILES, QUANTILES[1:]):
        crossed = ordered[lower] > ordered[upper]
        any_crossing |= crossed
        name = f"p{int(lower * 100):02d}_greater_than_p{int(upper * 100):02d}"
        crossing_pairs[name] = {
            "count": int(np.count_nonzero(crossed)),
            "rate": float(np.mean(crossed)),
        }
    crossing_pairs["any"] = {
        "count": int(np.count_nonzero(any_crossing)),
        "rate": float(np.mean(any_crossing)),
    }
    return {
        "p50_regression": regression_metrics(actual, ordered[0.5]),
        "pinball_loss": {
            suffix: metrics["pinball_loss"]
            for suffix, metrics in quantile_results.items()
        },
        "quantile_coverage": {
            suffix: metrics["coverage"]
            for suffix, metrics in quantile_results.items()
        },
        "quantile_crossing": crossing_pairs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=["a", "b"], required=True)
    parser.add_argument(
        "--split-dir",
        required=True,
        help="Directory containing train.csv, validation.csv, test.csv and split_manifest.json.",
    )
    parser.add_argument("--output-dir", default=str(ROOT / "ml" / "models"))
    parser.add_argument("--report-dir", default=str(ROOT / "ml" / "reports"))
    parser.add_argument("--dataset-version")
    parser.add_argument("--model-version", default="1.0.0")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    try:
        manifest, split_paths = verify_split_bundle(args.split_dir, args.model)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))

    if args.model == "a":
        targets = [("label_score", FEATURES, "regression")]
    else:
        targets = [
            ("delay_minutes", RISK_FEATURES, "quantile"),
            ("incremental_cost_inr", RISK_FEATURES, "quantile"),
        ]
    required_columns = tuple(
        dict.fromkeys(
            ("source_type", *(feature for _, features, _ in targets for feature in features),
             *(target for target, _, _ in targets))
        )
    )
    train_frame = _read_split(split_paths["train"], required_columns)
    validation_frame = _read_split(split_paths["validation"], required_columns)
    expected_source_type = next(iter(manifest["source_type_counts"]))
    if any(
        frame["source_type"].iloc[0] != expected_source_type
        for frame in (train_frame, validation_frame)
    ):
        parser.error("Split source types do not match split_manifest.json.")
    if len(train_frame) < 100:
        parser.error("At least 100 complete training rows are required.")

    import lightgbm as lgb

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = {
        "model": f"model_{args.model}",
        "model_version": f"model_{args.model}-{args.model_version}",
        "algorithm": (
            "LightGBM Regressor"
            if args.model == "a"
            else "LightGBM Quantile Regression"
        ),
        "dataset_version": args.dataset_version,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "trained_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "seed": args.seed,
        "dataset_source_type": expected_source_type,
        "evaluation_scope": (
            "Simulated labels are simulation proxies, not observed outcomes; "
            "metrics do not establish real-world freight accuracy."
            if expected_source_type in {"simulated", "synthetic"}
            else "Evaluation applies only to the recorded dataset source and split."
        ),
        "split_manifest_sha256": _sha256(Path(args.split_dir).expanduser().resolve() / "split_manifest.json"),
        "input_sha256": manifest["input_sha256"],
        "label_definition_sha256": manifest["label_definition_sha256"],
        "target_definitions": manifest["target_definitions"],
        "source_datasets": manifest["source_datasets"],
        "split_sha256": {
            name: manifest["splits"][name]["sha256"] for name in SPLIT_NAMES
        },
        "group_column": manifest["group_column"],
        "split_method": manifest["split_method"],
        "timestamp_column": manifest["timestamp_column"],
        "timezone_source_column": manifest["timezone_source_column"],
        "timestamp_normalization": manifest["timestamp_normalization"],
        "timestamp_source_counts": manifest["timestamp_source_counts"],
        "leakage_audit": manifest["leakage_audit"],
        "allowed_entity_overlap_columns": manifest["allowed_entity_overlap_columns"],
        "validation_metrics_adequacy": {
            "validation_rows": len(validation_frame),
            "minimum_rows_for_reportable_metrics": 100,
            "sufficient_for_reporting": len(validation_frame) >= 100,
        },
        "targets": {},
    }
    fitted_models = {}

    for target, feature_names, mode in targets:
        X_train = train_frame[list(feature_names)].astype(float)
        y_train = train_frame[target].astype(float)
        X_validation = validation_frame[list(feature_names)].astype(float)
        y_validation = validation_frame[target].astype(float)
        train_set = lgb.Dataset(X_train, label=y_train)
        validation_set = lgb.Dataset(X_validation, label=y_validation, reference=train_set)

        if mode == "regression":
            params = {
                "objective": "regression",
                "metric": "rmse",
                "verbosity": -1,
                "seed": args.seed,
                "feature_fraction_seed": args.seed,
                "bagging_seed": args.seed,
                "deterministic": True,
                "force_col_wise": True,
            }
            booster = lgb.train(
                params,
                train_set,
                num_boost_round=500,
                valid_sets=[validation_set],
                callbacks=[lgb.early_stopping(40, verbose=False), lgb.log_evaluation(0)],
            )
            validation_prediction = booster.predict(
                X_validation, num_iteration=booster.best_iteration
            )
            filename = "model_a.txt"
            booster.save_model(str(output_dir / filename))
            metadata["targets"][target] = {
                "artifact": filename,
                "artifact_sha256": _sha256(output_dir / filename),
                "features": list(feature_names),
                "validation_metrics": {
                    **regression_metrics(y_validation, validation_prediction),
                },
                "train_rows": len(train_frame),
                "validation_rows": len(validation_frame),
                "best_iteration": int(booster.best_iteration),
            }
            fitted_models[target] = (booster, feature_names, "regression", None)
            continue

        target_metadata = {
            "features": list(feature_names),
            "train_rows": len(train_frame),
            "validation_rows": len(validation_frame),
            "quantiles": {},
        }
        for quantile in QUANTILES:
            params = {
                "objective": "quantile",
                "alpha": quantile,
                "metric": "quantile",
                "verbosity": -1,
                "seed": args.seed,
                "feature_fraction_seed": args.seed,
                "bagging_seed": args.seed,
                "deterministic": True,
                "force_col_wise": True,
            }
            booster = lgb.train(
                params,
                train_set,
                num_boost_round=500,
                valid_sets=[validation_set],
                callbacks=[lgb.early_stopping(40, verbose=False), lgb.log_evaluation(0)],
            )
            validation_prediction = booster.predict(
                X_validation, num_iteration=booster.best_iteration
            )
            suffix = f"p{int(quantile * 100):02d}"
            filename = f"model_b_{target}_{suffix}.txt"
            booster.save_model(str(output_dir / filename))
            target_metadata["quantiles"][suffix] = {
                "artifact": filename,
                "artifact_sha256": _sha256(output_dir / filename),
                "validation_pinball_loss": pinball_loss(
                    y_validation, validation_prediction, quantile
                ),
                "best_iteration": int(booster.best_iteration),
            }
            fitted_models[target, quantile] = (
                booster,
                feature_names,
                "quantile",
                suffix,
            )
        metadata["targets"][target] = target_metadata

    test_frame = _read_split(split_paths["test"], required_columns)
    if test_frame["source_type"].iloc[0] != expected_source_type:
        parser.error("Test split source type does not match split_manifest.json.")
    metadata["test_evaluation"] = {
        "test_rows": len(test_frame),
        "adequacy": {
            "minimum_rows_for_reportable_test_metrics": 100,
            "sufficient_for_reporting": len(test_frame) >= 100,
        },
        "test_split_sha256": manifest["splits"]["test"]["sha256"],
        "targets": {},
        "test_used_for_training_or_tuning": False,
    }
    evaluation_report = {
        "model": metadata["model"],
        "model_version": metadata["model_version"],
        "algorithm": metadata["algorithm"],
        "dataset_version": metadata["dataset_version"],
        "dataset_source_type": expected_source_type,
        "evaluation_scope": metadata["evaluation_scope"],
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "test_rows": len(test_frame),
        "test_split_sha256": manifest["splits"]["test"]["sha256"],
        "test_used_for_training_or_tuning": False,
        "targets": {},
    }
    for key, (booster, feature_names, mode, suffix) in fitted_models.items():
        target = key[0] if isinstance(key, tuple) else key
        actual = test_frame[target].astype(float)
        prediction = booster.predict(
            test_frame[list(feature_names)].astype(float),
            num_iteration=booster.best_iteration,
        )
        if mode == "regression":
            target_result = {
                "model": regression_metrics(actual, prediction),
                "baselines": {},
            }
            train_target = train_frame[target].astype(float).to_numpy()
            for baseline_name, value in (
                ("training_mean", float(np.mean(train_target))),
                ("training_median", float(np.median(train_target))),
            ):
                target_result["baselines"][baseline_name] = regression_metrics(
                    actual, np.full(len(actual), value)
                )
            metadata["test_evaluation"]["targets"][target] = target_result
            evaluation_report["targets"][target] = target_result
        else:
            metadata["test_evaluation"]["targets"].setdefault(
                target, {"model": {}, "baselines": {}}
            )
            evaluation_report["targets"].setdefault(
                target, {"model": {}, "baselines": {}}
            )
            metadata["test_evaluation"]["targets"][target]["model"][float(suffix[1:]) / 100] = prediction

    for target, result in metadata["test_evaluation"]["targets"].items():
        if "model" not in result or not result["model"]:
            continue
        if args.model == "b":
            model_predictions = result["model"]
            model_metrics = quantile_metrics(
                test_frame[target].astype(float),
                model_predictions,
            )
            train_target = train_frame[target].astype(float).to_numpy()
            baseline_predictions = {
                quantile: np.full(
                    len(test_frame),
                    float(np.quantile(train_target, quantile)),
                )
                for quantile in QUANTILES
            }
            baseline_metrics = quantile_metrics(
                test_frame[target].astype(float),
                baseline_predictions,
            )
            result["model"] = model_metrics
            result["baselines"]["training_empirical_quantiles"] = baseline_metrics
            evaluation_report["targets"][target] = {
                "model": model_metrics,
                "baselines": result["baselines"],
            }

    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"model_{args.model}_evaluation.json"
    report_path.write_text(json.dumps(evaluation_report, indent=2), encoding="utf-8")
    try:
        report_reference = report_path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        report_reference = str(report_path.resolve())
    metadata["test_evaluation"]["report_artifact"] = report_reference
    metadata["test_evaluation"]["report_sha256"] = _sha256(report_path)
    metadata_path = output_dir / f"model_{args.model}.metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
