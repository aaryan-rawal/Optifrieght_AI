# OptiFreight AI — Model A and Model B

## Execution status

Both requested models have been retrained on the v1.1 simulation, evaluated on untouched chronological test splits, and integrated with the existing backend matching flow. Seven LightGBM artifacts, metadata, and evaluation reports are in `models/` and `reports/`. Previous v1.0 models and reports are preserved under `models/v1.0/` and `reports/v1.0/`.

The requested `OptiFreight_Synthetic_Dataset_v1.zip` was not present in the workspace, so it was not extracted. The existing v1.0 dataset remains preserved. Because its off-route examples stop at 20 km, a separate explicitly simulated v1.1 dataset was generated with a combined 40 km cap and used for retraining. The v1.1 data, label definitions, checksums, 60/20/20 splits, feature contracts, split ranges, and leakage audits were verified before training. No existing dataset was overwritten.

All training and evaluation data are explicitly `simulated`. The metrics below describe agreement with simulation proxy labels only and do not establish real-world freight accuracy.

## Dataset and feature contract

- Dataset version: `optifreight-synthetic-v1.1`; 100,000 scenarios across 10,000 trip groups. The combined simulated off-route excursion cap is 40 km.
- Each model uses 60,000 train, 20,000 validation, and 20,000 test rows. The trip groups and time ranges are strictly disjoint; audited cross-split overlaps are zero.
- Model A target: `label_score`, the minimum of the approved completion, punctuality, cost-efficiency, and fulfilment-quality simulation components.
- Model B targets: simulated `delay_minutes` and `incremental_cost_inr`.
- Training features come from `backend/app/ml_features.py` through `ml/features.py`. Model B uses `RISK_FEATURES`, excluding `net_contribution_inr`.
- Validation data is used for early stopping. The test split is read only after fitting and is not used for training or tuning.
- A first v1.1 generation in `DATASETS/synthetic_v1_1/` and its initial split bundles (`DATASETS/splits/model_a_v1_1/`, `model_b_v1_1/`) are retained but excluded from training because their row-level source identifier still named v1.0. The corrected, checksum-verified generation and splits used here are `DATASETS/synthetic_v1_1_release/` and `DATASETS/splits/model_a_v1_1_release/`, `model_b_v1_1_release/`.

## Test results and baselines

Baselines are constants derived only from the training split: mean and median for Model A, empirical training quantiles for Model B. Lower MAE, RMSE, and pinball loss are better. Coverage is the share of actuals at or below the predicted quantile.

### Model A — LightGBM Regressor

| Test metric | Model A | Training-mean baseline | Training-median baseline |
|---|---:|---:|---:|
| MAE (score points) | 4.4621 | 4.7522 | 4.7101 |
| RMSE (score points) | 5.5946 | 6.0381 | 6.0701 |
| R² | 0.1414 | -0.0001 | -0.0107 |

### Model B — LightGBM Quantile Regression

**Delay (minutes):** p50 MAE 19.0217 (baseline 19.8998), RMSE 24.1787 (25.1478). Pinball loss p10/p50/p90: 3.5316 / 9.5108 / 4.7544 (baseline 3.7116 / 9.9499 / 4.9030). Coverage: 10.71% / 50.07% / 89.66% (baseline 10.01% / 49.85% / 89.51%). Quantile crossing rate: 0%.

**Incremental cost (INR):** p50 MAE 437.5425 (baseline 510.1178), RMSE 511.6572 (621.3789). Pinball loss p10/p50/p90: 82.2496 / 218.7713 / 82.1136 (baseline 104.8462 / 255.0589 / 107.9594). Coverage: 10.16% / 50.59% / 89.90% (baseline 9.96% / 50.17% / 89.60%). Quantile crossing rate: 0%.

Model A's R² and the Model B results show modest predictive signal on these synthetic labels. They are not claims of operational accuracy.

Detailed test results and checksums:

- [Model A evaluation](reports/model_a_evaluation.json)
- [Model B evaluation](reports/model_b_evaluation.json)
- [Model A metadata](models/model_a.metadata.json)
- [Model B metadata](models/model_b.metadata.json)

## Artifacts

- Model A: `models/model_a.txt`
- Model B delay: `models/model_b_delay_minutes_p10.txt`, `models/model_b_delay_minutes_p50.txt`, `models/model_b_delay_minutes_p90.txt`
- Model B cost: `models/model_b_incremental_cost_inr_p10.txt`, `models/model_b_incremental_cost_inr_p50.txt`, `models/model_b_incremental_cost_inr_p90.txt`
- Release identifiers: `model_a-1.1.0` and `model_b-1.1.0`.
- Metadata records feature schema, dataset/source type, training seed/time, source and split hashes, label definitions, metrics, and artifact SHA-256 values.

## Backend integration and safety

The existing matching endpoint loads the versioned models through `backend/app/ml_wrappers/`. It verifies feature schema and artifact checksums. Missing, incompatible, or tampered artifacts continue to produce no ML prediction; deterministic baseline ranking remains available. The hard eligibility gate runs before learned predictions, and Model B estimates do not determine cargo eligibility.

Cargo remains on the original route unless the driver enables off-route matching. When enabled, pickup and drop road excursions combined cannot exceed 40 km; hard cargo eligibility rules remain in force. ML introduces no GPS tracking.

## Validation results

- Backend: 197 passed, 12 skipped.
- Frontend: 74 passed; TypeScript typecheck and production build passed.
- Trained-model loading tests passed with the refreshed artifacts; the wrappers retain checksum/schema validation and their existing fallback behavior.

## Reproducible training

Run from the project root with the installed Python environment and dependencies:

```powershell
python -m ml.generate_synthetic_dataset --scenarios 100000 --seed 20261125 --output-dir DATASETS/synthetic_v1_1_release --dataset-version optifreight-synthetic-v1.1 --off-route-extra-distance-cap-km 40
python -m ml.training.prepare_splits --model a --input DATASETS/synthetic_v1_1_release/model_a_labeled.csv --output-dir DATASETS/splits/model_a_v1_1_release --group-column trip_id --timestamp-column observed_at --label-definition DATASETS/synthetic_v1_1_release/approved_model_a_labels.md --seed 20261125
python -m ml.training.prepare_splits --model b --input DATASETS/synthetic_v1_1_release/model_b_labeled.csv --output-dir DATASETS/splits/model_b_v1_1_release --group-column trip_id --timestamp-column observed_at --label-definition DATASETS/synthetic_v1_1_release/approved_model_b_labels.md --seed 20261125
python -m ml.training.train_models --model a --split-dir DATASETS/splits/model_a_v1_1_release --dataset-version optifreight-synthetic-v1.1 --model-version 1.1.0 --seed 42
python -m ml.training.train_models --model b --split-dir DATASETS/splits/model_b_v1_1_release --dataset-version optifreight-synthetic-v1.1 --model-version 1.1.0 --seed 42
```

Use a new empty output directory when repeating dataset generation or split preparation; the tools refuse to overwrite non-empty directories. The trainer revalidates split manifests and checksums, writes artifacts to `ml/models/`, and writes reports to `ml/reports/`. No Model C is included.

## Remaining limitations

- The named ZIP archive was absent; the existing manifest-verified CSVs and splits were used instead.
- All labels are synthetic proxies, not observed delivery, punctuality, cost, or fulfilment outcomes. Real-world validation remains outstanding.
- Model A uses regression for ranking scores; this is not a learning-to-rank objective.
- The test metrics are held-out for this training run but should not be treated as evidence beyond this dataset version and simulation process.
