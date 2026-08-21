from __future__ import annotations

from dataclasses import dataclass

from .brier_score import brier_score
import math


@dataclass(frozen=True)
class CalibrationBucket:
    lower: float
    upper: float
    count: int
    predicted_avg: float
    actual_win_rate: float

    def to_dict(self) -> dict:
        return self.__dict__


def calibration_curve(y_true: list[int], probabilities: list[float], *, buckets: int = 10) -> list[CalibrationBucket]:
    rows: list[CalibrationBucket] = []
    for idx in range(buckets):
        lower = idx / buckets
        upper = (idx + 1) / buckets
        bucket = [(y, p) for y, p in zip(y_true, probabilities) if lower <= p < upper or (idx == buckets - 1 and p == 1.0)]
        if not bucket:
            rows.append(CalibrationBucket(lower, upper, 0, 0.0, 0.0))
            continue
        actual = sum(y for y, _ in bucket) / len(bucket)
        predicted = sum(p for _, p in bucket) / len(bucket)
        rows.append(CalibrationBucket(lower, upper, len(bucket), round(predicted, 4), round(actual, 4)))
    return rows


def expected_calibration_error(y_true: list[int], probabilities: list[float], *, buckets: int = 10) -> float:
    curve = calibration_curve(y_true, probabilities, buckets=buckets)
    n = max(1, len(y_true))
    return round(sum(row.count / n * abs(row.predicted_avg - row.actual_win_rate) for row in curve), 4)


def calibration_status(y_true: list[int], probabilities: list[float], *, max_error: float = 0.08) -> dict:
    if len(y_true) < 30:
        return {
            "status": "insufficient_data",
            "sample_count": len(y_true),
            "minimum_sample_count": 30,
            "brier_score": 0,
            "log_loss": 0,
            "expected_calibration_error": 1,
            "calibrated": False,
            "decision": "SHADOW_ONLY",
            "overconfidence_warning": False,
            "underconfidence_warning": False,
            "promotion_allowed": False,
            "promotion_blocker": "insufficient_data",
            "buckets": [row.to_dict() for row in calibration_curve(y_true, probabilities)] if y_true else [],
        }
    ece = expected_calibration_error(y_true, probabilities)
    logloss = log_loss(y_true, probabilities)
    overconfident = any(
        row.count >= 5 and row.predicted_avg - row.actual_win_rate > max_error
        for row in calibration_curve(y_true, probabilities)
    )
    underconfident = any(
        row.count >= 5 and row.actual_win_rate - row.predicted_avg > max_error
        for row in calibration_curve(y_true, probabilities)
    )
    calibrated = ece <= max_error and not overconfident if y_true else False
    return {
        "status": "active",
        "sample_count": len(y_true),
        "brier_score": round(brier_score(y_true, probabilities), 4),
        "log_loss": round(logloss, 4),
        "expected_calibration_error": ece,
        "calibrated": calibrated,
        "decision": "APPROVED_FOR_SIZE_INFLUENCE" if calibrated else "RANK_ONLY",
        "overconfidence_warning": overconfident,
        "underconfidence_warning": underconfident,
        "promotion_allowed": calibrated,
        "promotion_blocker": "" if calibrated else "calibration_error_above_threshold_or_overconfidence",
        "buckets": [row.to_dict() for row in calibration_curve(y_true, probabilities)],
    }


def log_loss(y_true: list[int], probabilities: list[float]) -> float:
    if not y_true:
        return 0.0
    eps = 1e-9
    total = 0.0
    for y, p in zip(y_true, probabilities):
        p = max(eps, min(1 - eps, p))
        total += y * math.log(p) + (1 - y) * math.log(1 - p)
    return -total / len(y_true)
