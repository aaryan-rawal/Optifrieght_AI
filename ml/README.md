# OptiFreight AI — ML Development Package

## Status

The ML serving/training scaffolding is implemented. No model has been trained or tested in this build, and no model artifact is shipped. Training remains blocked until approved operational labels and adequate chronological splits exist.

## Models

- **Model A — candidate ranking:** LightGBM regression scaffold, trained only from an owner-approved `label_score` derived from observed outcomes or explicitly labelled simulation outcomes. Scores can be used to rank candidates; the current objective is regression, not a LightGBM ranking objective. Ranking labels and grouped query semantics still need to be finalized. Baseline remains available.
- **Model B — delay and incremental-cost uncertainty:** LightGBM quantile-regression scaffold for p10/p50/p90 estimates of `delay_minutes` and `incremental_cost_inr`. It does not emit a single falsely precise point estimate.
- **Model C — optional neural model:** not implemented/trained; requires explicit approval, sufficient labelled data, and baseline evidence.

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
- **Belgium OBU:** the archive is present at `DATASETS/Belgium_OBU/archive (2).zip`, passed ZIP integrity validation, and was extracted to `DATASETS/extracted/belgium_obu_archive_2`. Its 29 headerless CSVs contain 301,483,881 records; the full structural/quality inventory is complete. Position 0 is timezone-naive timestamp-like with 4.36% missing values; other field meanings and units remain unknown. Privacy and licensing still need review; owner-reported license approval is not independently verified. This data does not provide cargo-match, shipment-delay, or INR cost labels.
- **SimMD / AnonNet / disruption monitoring:** research references or route/network/disruption context; not automatically supervised matching labels.

## Commands (do not run until training data is approved)

From project root, after the target definitions and dataset are approved:

```powershell
python -m ml.training.prepare_splits --model a --input data/processed/model_a_labeled.csv --output-dir data/splits/model_a --group-column trip_id --timestamp-column observed_at --label-definition docs/approved_model_a_labels.md
python -m ml.training.train_models --model a --split-dir data/splits/model_a
python -m ml.training.prepare_splits --model b --input data/processed/model_b_labeled.csv --output-dir data/splits/model_b --group-column trip_id --timestamp-column observed_at --label-definition docs/approved_model_b_labels.md
python -m ml.training.train_models --model b --split-dir data/splits/model_b
```

Artifacts and metadata are written to `ml/models/`. Keep large artifacts out of Git unless the owner explicitly chooses Git LFS or a model registry. Every model must record feature schema version, dataset version, seed, split, target definition, metrics, training timestamp and artifact hash.

`ml/training/prepare_splits.py` prepares deterministic chronological, trip-disjoint CSV splits from an already curated and labelled dataset. It does not infer targets or train. `train_models.py` requires the generated split manifest and validates all file hashes before training. See [the dataset audit](../docs/ML_DATASET_AUDIT.md) for current blockers and approvals still required.
