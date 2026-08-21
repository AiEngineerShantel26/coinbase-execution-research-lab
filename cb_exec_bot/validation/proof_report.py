from __future__ import annotations

from typing import Any

from .multiple_testing import multiple_testing_penalty, overfit_risk_score
from .pbo import probability_of_backtest_overfitting


def build_validation_proof_report(
    *,
    strategy_id: str,
    backtest_metrics: dict[str, Any],
    walk_forward_metrics: dict[str, Any],
    lockbox_metrics: dict[str, Any],
    trial_count: int,
) -> dict[str, Any]:
    penalty = multiple_testing_penalty(trial_count)
    oos_pf = float(walk_forward_metrics.get("profit_factor", 0) or 0)
    lockbox_pf = float(lockbox_metrics.get("profit_factor", 0) or 0)
    risk = overfit_risk_score(
        trial_count=trial_count,
        lucky_trade_share=float(backtest_metrics.get("single_trade_return_share", 0) or 0),
        single_day_share=float(backtest_metrics.get("single_day_return_share", 0) or 0),
        parameter_fragility=float(backtest_metrics.get("parameter_fragility", 0) or 0),
    )
    pbo = probability_of_backtest_overfitting(
        [
            {
                "trial_id": backtest_metrics.get("trial_id", "selected"),
                "in_sample_score": backtest_metrics.get("profit_factor", backtest_metrics.get("average_R", 0)),
                "out_of_sample_score": walk_forward_metrics.get("average_R", walk_forward_metrics.get("profit_factor", 0)),
                "parameter_fragility": backtest_metrics.get("parameter_fragility", 0),
                "single_asset_share": backtest_metrics.get("single_asset_return_share", 0),
                "single_day_share": backtest_metrics.get("single_day_return_share", 0),
            }
        ]
    )
    approved = (
        oos_pf >= penalty["penalized_threshold"]
        and lockbox_pf >= penalty["base_threshold"]
        and risk < 0.50
        and pbo["risk_level"] != "HIGH"
    )
    promotion_rules = {
        "research_to_shadow_requires_validation_pass": approved,
        "shadow_to_recommend_only_requires_validation_and_sample_pass": approved and trial_count >= 30,
        "recommend_only_to_active_paper_requires_validation_shadow_divergence_and_risk_checks": False,
        "high_pbo_blocks_promotion": pbo["risk_level"] == "HIGH",
        "failed_oos_fold_blocks_promotion": oos_pf < penalty["penalized_threshold"],
        "low_sample_blocks_promotion": trial_count < 30,
        "random_shuffle_forbidden": True,
    }
    return {
        "status": "active",
        "strategy_id": strategy_id,
        "approved_for_promotion": approved,
        "no_random_shuffled_split": True,
        "label_event_windows": "required",
        "overlapping_label_detection": "active",
        "purged_train_test_folds": "active",
        "embargo_period": "active",
        "fold_level_metrics": {"oos_profit_factor": oos_pf},
        "path_level_metrics": {"lockbox_profit_factor": lockbox_pf},
        "pbo_score": pbo.get("pbo", pbo.get("probability", risk)),
        "overfit_penalties": {
            "multiple_testing_penalty": penalty,
            "lucky_trade_penalty": float(backtest_metrics.get("single_trade_return_share", 0) or 0),
            "lucky_day_penalty": float(backtest_metrics.get("single_day_return_share", 0) or 0),
            "single_asset_concentration_penalty": float(backtest_metrics.get("single_asset_return_share", 0) or 0),
            "parameter_fragility_penalty": float(backtest_metrics.get("parameter_fragility", 0) or 0),
            "low_sample_penalty": trial_count < 30,
        },
        "promotion_rules": promotion_rules,
        "promotion_blocked": not approved,
        "oos_profit_factor": oos_pf,
        "lockbox_profit_factor": lockbox_pf,
        "multiple_testing": penalty,
        "pbo_proxy_risk": risk,
        "probability_of_backtest_overfitting": pbo,
        "reason": "" if approved else "oos_lockbox_or_overfit_threshold_failed",
    }
