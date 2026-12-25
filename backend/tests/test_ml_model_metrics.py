import numpy as np

from ml.training.train_models import quantile_metrics, regression_metrics


def test_regression_metrics_include_mae_rmse_and_r2():
    actual = np.asarray([1.0, 2.0, 3.0])

    metrics = regression_metrics(actual, actual)

    assert metrics == {"mae": 0.0, "rmse": 0.0, "r2": 1.0}


def test_quantile_metrics_report_pinball_coverage_and_crossing():
    actual = np.asarray([1.0, 2.0, 3.0, 4.0])
    predictions = {
        0.1: np.asarray([0.0, 1.0, 2.0, 3.0]),
        0.5: np.asarray([1.0, 2.0, 3.0, 4.0]),
        0.9: np.asarray([2.0, 3.0, 4.0, 5.0]),
    }

    metrics = quantile_metrics(actual, predictions)

    assert metrics["p50_regression"] == {"mae": 0.0, "rmse": 0.0, "r2": 1.0}
    assert metrics["quantile_coverage"] == {"p10": 0.0, "p50": 1.0, "p90": 1.0}
    assert metrics["quantile_crossing"]["any"] == {"count": 0, "rate": 0.0}

    crossed = quantile_metrics(
        actual,
        {
            0.1: predictions[0.9],
            0.5: predictions[0.5],
            0.9: predictions[0.1],
        },
    )
    assert crossed["quantile_crossing"]["any"] == {"count": 4, "rate": 1.0}
