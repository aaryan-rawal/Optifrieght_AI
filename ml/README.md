# OptiFreight AI — Model A and Model B

## Execution status

The v1.1 release includes seven trained LightGBM files, two metadata files and [evaluation reports](reports/). Run `python -m app.ml_wrappers.verify_release` from `backend/` to check feature compatibility, checksums and predictions. Earlier v1.0 weights are archived locally.

The v1.1 simulation uses a combined 40 km cap for off-route excursions. The earlier simulation capped excursions at 20 km.

All training and evaluation data are explicitly `simulated`. The metrics below describe agreement with simulation proxy labels only and do not establish real-world freight accuracy.

## Dataset and feature contract

- Dataset version: `optifreight-synthetic-v1.1`; 100,000 scenarios across 10,000 trip groups. The combined simulated off-route excursion cap is 40 km.
- Each model uses 60,000 train, 20,000 validation, and 20,000 test rows. The trip groups and time ranges are strictly disjoint; audited cross-split overlaps are zero.
- Model A target: `label_score`, the minimum of the approved completion, punctuality, cost-efficiency, and fulfilment-quality simulation components.
- Model B targets: simulated `delay_minutes` and `incremental_cost_inr`.
- Training features come from `backend/app/ml_features.py` through `ml/features.py`. Model B uses `RISK_FEATURES`, excluding `net_contribution_inr`.
- Validation data is used for early stopping. The test split is read only after fitting and is not used for training or tuning.
- The evaluation uses only the corrected v1.1 release splits for Model A and Model B.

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

## Reproduction environment

Use a disposable checkout for retraining. Generated CSVs are local. Keep the published manifests for comparison and use new empty output directories. The following commands use a separate `DATASETS/reproduction/` tree. Back up models and reports before running the trainer.

## Reproducible training

Run from the project root with the installed Python environment and dependencies:

```powershell
python -m ml.generate_synthetic_dataset --scenarios 100000 --seed 20261125 --output-dir DATASETS/reproduction/synthetic_v1_1_release --dataset-version optifreight-synthetic-v1.1 --off-route-extra-distance-cap-km 40
python -m ml.training.prepare_splits --model a --input DATASETS/reproduction/synthetic_v1_1_release/model_a_labeled.csv --output-dir DATASETS/reproduction/splits/model_a_v1_1_release --group-column trip_id --timestamp-column observed_at --label-definition DATASETS/reproduction/synthetic_v1_1_release/approved_model_a_labels.md --seed 20261125
python -m ml.training.prepare_splits --model b --input DATASETS/reproduction/synthetic_v1_1_release/model_b_labeled.csv --output-dir DATASETS/reproduction/splits/model_b_v1_1_release --group-column trip_id --timestamp-column observed_at --label-definition DATASETS/reproduction/synthetic_v1_1_release/approved_model_b_labels.md --seed 20261125
python -m ml.training.train_models --model a --split-dir DATASETS/reproduction/splits/model_a_v1_1_release --dataset-version optifreight-synthetic-v1.1 --model-version 1.1.0 --seed 42
python -m ml.training.train_models --model b --split-dir DATASETS/reproduction/splits/model_b_v1_1_release --dataset-version optifreight-synthetic-v1.1 --model-version 1.1.0 --seed 42
```

Use a new empty output directory when repeating dataset generation or split preparation; the tools refuse to overwrite non-empty directories. The trainer revalidates split manifests and checksums, writes artifacts to `ml/models/`, and writes reports to `ml/reports/`. No Model C is included.

## Remaining limitations

- All labels are synthetic proxies, not observed delivery, punctuality, cost, or fulfilment outcomes. Real-world validation remains outstanding.
- Model A uses regression for ranking scores; this is not a learning-to-rank objective.
- The test metrics are held-out for this training run but should not be treated as evidence beyond this dataset version and simulation process.

## Feature contract

The serving contract lives in `backend/app/ml_features.py`; `ml/features.py` re-exports it for training. Version: `1.0`.

Missing values are not zero-filled. A model returns no prediction when required features are unavailable. Model A requires all ranking features; Model B excludes the net-contribution feature to reduce target leakage risk.

## Training data requirements

- Curated point-in-time feature rows, with provenance and label definitions.
- Model A: `label_score` must represent an approved observed or explicitly simulated ranking outcome.
- Model B: `delay_minutes` and `incremental_cost_inr` must be measured/derived labels with documented definitions.
- Prepare chronological, whole-trip-disjoint train/validation/test splits with `ml.training.prepare_splits`. The trainer verifies the split manifest and hashes, uses only validation data for early stopping, and opens test data after fitting for final metrics. Train real and simulated/synthetic sources separately.
- Synthetic datasets and synthetic labels must be labelled as synthetic. They are not proof of Indian road-freight performance.

## Dataset suitability notes

- **SynDelay:** supplied dataset has 155,488 rows and a three-class `label` with values 0, 1 and 2. Its README identifies it as a synthetic delivery-delay prediction dataset. The project must inspect the source paper/label semantics before mapping those classes to Model B; do not coerce it into binary delay risk.
- **DataCo:** useful for exploratory supply-chain/shipping-delay and operational features, but domain and target alignment must be checked.
- **Olist:** e-commerce order/shipping context; not direct backhaul cargo or Indian road-freight ground truth.
- **Belgium OBU** is an external research source. It was not used to train the bundled models.
- **SimMD / AnonNet / disruption monitoring:** research references or route/network/disruption context; not automatically supervised matching labels.
