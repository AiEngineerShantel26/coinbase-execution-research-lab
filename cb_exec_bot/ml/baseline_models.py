from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from .dataset_builder import MLDataset


MODEL_TYPES = (
    "win_probability",
    "expected_R",
    "stop_risk",
    "fill_quality",
    "regime_classification",
    "strategy_selection",
    "sizing_multiplier",
)


def train_baseline_models(dataset: MLDataset) -> dict[str, Any]:
    if not dataset.enough_rows_for_training:
        return {
            "status": "not_trained",
            "reason": "insufficient_labeled_rows",
            "model_types": list(MODEL_TYPES),
            "paper_influence": "disabled",
        }
    buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in dataset.train_rows:
        buckets[(str(row.get("strategy")), str(row.get("product_id")), str(row.get("regime")))].append(row)
    models = {}
    global_rows = dataset.train_rows
    global_stats = empirical_stats(global_rows)
    for key, rows in buckets.items():
        strategy, product_id, regime = key
        models["|".join(key)] = {
            "strategy": strategy,
            "product_id": product_id,
            "regime": regime,
            **empirical_stats(rows),
        }
    return {
        "status": "trained",
        "model_family": "time_ordered_empirical_baseline",
        "model_types": list(MODEL_TYPES),
        "train_rows": len(dataset.train_rows),
        "validation_rows": len(dataset.validation_rows),
        "lockbox_rows": len(dataset.lockbox_rows),
        "global_stats": global_stats,
        "conditional_models": models,
        "paper_influence": "shadow_only_until_calibrated_and_approved",
    }


def score_candidate(candidate: dict[str, Any], model_bundle: dict[str, Any]) -> dict[str, Any]:
    if model_bundle.get("status") != "trained":
        return {"status": "disabled", "reason": model_bundle.get("reason", "model_not_trained")}
    key = "|".join(
        [
            str(candidate.get("strategy", "")),
            str(candidate.get("product_id", "")),
            str(candidate.get("regime", "")),
        ]
    )
    stats = model_bundle.get("conditional_models", {}).get(key) or model_bundle.get("global_stats", {})
    expected_r = d(stats.get("expected_R"))
    stop_risk = d(stats.get("stop_risk"))
    fill_quality = d(stats.get("fill_quality_score"))
    sizing_multiplier = Decimal("1")
    if expected_r <= 0 or stop_risk >= Decimal("0.50"):
        sizing_multiplier = Decimal("0.50")
    if fill_quality < Decimal("0.50"):
        sizing_multiplier = min(sizing_multiplier, Decimal("0.50"))
    return {
        "status": "scored",
        "win_probability": str(stats.get("win_probability", "0")),
        "expected_R": str(expected_r),
        "stop_risk": str(stop_risk),
        "fill_quality": str(fill_quality),
        "regime_classification": candidate.get("regime", ""),
        "strategy_selection": "eligible" if expected_r > 0 else "downgrade",
        "sizing_multiplier": str(sizing_multiplier),
        "paper_influence": "shadow_only_until_calibrated_and_approved",
    }


def empirical_stats(rows: list[dict[str, Any]]) -> dict[str, str]:
    if not rows:
        return {
            "win_probability": "0",
            "expected_R": "0",
            "stop_risk": "1",
            "fill_quality_score": "0",
            "sample_count": "0",
        }
    wins = sum(1 for row in rows if bool((row.get("labels") or {}).get("win")))
    expected_r_values = [d((row.get("labels") or {}).get("expected_r_label")) for row in rows]
    stop_risk = sum(1 for row in rows if bool((row.get("labels") or {}).get("stop_risk_label")))
    fill_quality = sum(fill_quality_score((row.get("labels") or {}).get("fill_quality_label")) for row in rows)
    return {
        "win_probability": str(Decimal(wins) / Decimal(len(rows))),
        "expected_R": str(sum(expected_r_values, Decimal("0")) / Decimal(len(rows))),
        "stop_risk": str(Decimal(stop_risk) / Decimal(len(rows))),
        "fill_quality_score": str(fill_quality / Decimal(len(rows))),
        "sample_count": str(len(rows)),
    }


def fill_quality_score(value: Any) -> Decimal:
    text = str(value or "").upper()
    if text in {"A", "POST_ONLY", "LIMIT", "PULLBACK_LIMIT"}:
        return Decimal("0.80")
    if text in {"B", "MARKET_NOW"}:
        return Decimal("0.65")
    if text == "C":
        return Decimal("0.45")
    return Decimal("0.35")


def d(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
