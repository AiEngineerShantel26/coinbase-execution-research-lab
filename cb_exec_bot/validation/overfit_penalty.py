from __future__ import annotations

from typing import Any


def overfit_penalty_report(metrics: dict[str, Any]) -> dict[str, Any]:
    lucky_trade = float(metrics.get("single_trade_return_share", 0) or 0)
    lucky_day = float(metrics.get("single_day_return_share", 0) or 0)
    single_asset = float(metrics.get("single_asset_return_share", 0) or 0)
    fragility = float(metrics.get("parameter_fragility", 0) or 0)
    trial_count = int(metrics.get("trial_count", 1) or 1)
    trial_penalty = min(0.35, max(0, trial_count - 1) * 0.002)
    score = min(1.0, lucky_trade * 0.25 + lucky_day * 0.20 + single_asset * 0.20 + fragility * 0.25 + trial_penalty)
    return {
        "overfit_penalty": round(score, 4),
        "lucky_trade_penalty": round(lucky_trade * 0.25, 4),
        "lucky_day_penalty": round(lucky_day * 0.20, 4),
        "single_asset_concentration_penalty": round(single_asset * 0.20, 4),
        "parameter_fragility_penalty": round(fragility * 0.25, 4),
        "multiple_testing_penalty": round(trial_penalty, 4),
        "blocks_promotion": score >= 0.50,
    }
