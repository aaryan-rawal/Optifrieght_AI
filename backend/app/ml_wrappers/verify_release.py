from math import isfinite
from app.ml_features import FEATURES, RISK_FEATURES
from app.ml_wrappers.model_a import ModelA
from app.ml_wrappers.model_b import ModelB
def verify_release():
    ranker = ModelA()
    risk = ModelB()
    score = ranker.predict(dict.fromkeys(FEATURES, 1.0))
    estimates = risk.predict(dict.fromkeys(RISK_FEATURES, 1.0))
    if not ranker.model_version or score is None or not isfinite(score):
        raise RuntimeError("Model A failed the release check")
    if not risk.model_version or not estimates:
        raise RuntimeError("Model B failed the release check")
    for target in ("delay_minutes", "incremental_cost_inr"):
        for quantile in ("p10", "p50", "p90"):
            if not isfinite(estimates[target][quantile]):
                raise RuntimeError(f"Invalid prediction for {target} {quantile}")
    return ranker.model_version, risk.model_version
if __name__ == "__main__":
    print(*verify_release())
