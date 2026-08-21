from __future__ import annotations

from math import isfinite
from typing import Any


def check_features(features: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for key, value in features.items():
        if value is None:
            issues.append(issue("feature_missing", 0.05, "downgrade", {"feature": key}))
            continue
        if isinstance(value, (int, float)):
            if not isfinite(float(value)):
                issues.append(issue("feature_nan_or_inf", 0.60, "reject", {"feature": key}))
            if abs(float(value)) > 1_000_000:
                issues.append(issue("feature_extreme_value", 0.25, "downgrade", {"feature": key}))
    return issues


def issue(name: str, penalty: float, action: str, details: dict[str, Any]) -> dict[str, Any]:
    return {"issue": name, "penalty": str(penalty), "action": action, "details": details}
