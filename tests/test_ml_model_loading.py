import hashlib
import json

import lightgbm as lgb
import numpy as np

from app.ml_features import FEATURES, FEATURE_SCHEMA_VERSION, RISK_FEATURES
from app.ml_wrappers.model_a import ModelA
from app.ml_wrappers.model_b import ModelB


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as artifact:
        for chunk in iter(lambda: artifact.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _create_versioned_models(model_dir):
    rng = np.random.default_rng(42)
    values = rng.normal(size=(64, len(FEATURES)))
    target = values[:, 0] * 2 + values[:, 1]
    booster = lgb.train(
        {"objective": "regression", "verbosity": -1, "num_threads": 1},
        lgb.Dataset(values, label=target),
        num_boost_round=3,
    )

    model_a_path = model_dir / "model_a.txt"
    booster.save_model(str(model_a_path))
    model_a_metadata = {
        "model": "model_a",
        "model_version": "model_a-test",
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "targets": {
            "label_score": {
                "artifact": model_a_path.name,
                "artifact_sha256": _sha256(model_a_path),
                "features": list(FEATURES),
            }
        },
    }
    (model_dir / "model_a.metadata.json").write_text(
        json.dumps(model_a_metadata), encoding="utf-8"
    )

    risk_values = values[:, [FEATURES.index(name) for name in RISK_FEATURES]]
    risk_target = risk_values[:, 0] * 2 + risk_values[:, 1]
    model_b_targets = {}
    for target_name in ("delay_minutes", "incremental_cost_inr"):
        quantiles = {}
        for suffix, alpha in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9)):
            artifact_name = f"model_b_{target_name}_{suffix}.txt"
            artifact_path = model_dir / artifact_name
            quantile_booster = lgb.train(
                {
                    "objective": "quantile",
                    "alpha": alpha,
                    "verbosity": -1,
                    "num_threads": 1,
                },
                lgb.Dataset(risk_values, label=risk_target),
                num_boost_round=3,
            )
            quantile_booster.save_model(str(artifact_path))
            quantiles[suffix] = {
                "artifact": artifact_name,
                "artifact_sha256": _sha256(artifact_path),
            }
        model_b_targets[target_name] = {
            "features": list(RISK_FEATURES),
            "quantiles": quantiles,
        }
    model_b_metadata = {
        "model": "model_b",
        "model_version": "model_b-test",
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "targets": model_b_targets,
    }
    (model_dir / "model_b.metadata.json").write_text(
        json.dumps(model_b_metadata), encoding="utf-8"
    )


def test_model_wrappers_load_checksumming_artifacts_and_predict(tmp_path):
    _create_versioned_models(tmp_path)
    features = {name: float(index + 1) for index, name in enumerate(FEATURES)}

    model_a = ModelA(tmp_path)
    model_b = ModelB(tmp_path)

    assert model_a.model_version == "model_a-test"
    assert isinstance(model_a.predict(features), float)
    assert model_b.model_version == "model_b-test"
    risk_predictions = model_b.predict(features)
    assert set(risk_predictions) == {"delay_minutes", "incremental_cost_inr"}
    assert all(set(values) == {"p10", "p50", "p90"} for values in risk_predictions.values())


def test_model_wrapper_rejects_artifact_hash_mismatch(tmp_path):
    _create_versioned_models(tmp_path)
    with (tmp_path / "model_a.txt").open("a", encoding="utf-8") as artifact:
        artifact.write(" ")

    model = ModelA(tmp_path)

    assert model.model_version is None
    assert model.predict({name: 1.0 for name in FEATURES}) is None
