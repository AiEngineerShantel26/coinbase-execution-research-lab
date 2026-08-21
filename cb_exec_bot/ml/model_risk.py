from __future__ import annotations

from typing import Any


def model_risk_decision(calibration: dict[str, Any], drift: dict[str, Any] | None = None) -> dict[str, Any]:
    drift = drift or {}
    if calibration.get("status") == "insufficient_data":
        return {
            "status": "active",
            "decision": "SHADOW_ONLY",
            "reason": "insufficient_calibration_sample",
            "can_rank": True,
            "can_size": False,
            "can_execute": False,
            "promotion_allowed": False,
            "policy_warning": "model_shadow_only_until_sufficient_calibration",
            "policy_effect": "model_influence_downgraded",
        }
    if calibration.get("overconfidence_warning"):
        return {
            "status": "active",
            "decision": "RANK_ONLY",
            "reason": "model_overconfident",
            "can_rank": True,
            "can_size": False,
            "can_execute": False,
            "promotion_allowed": False,
            "policy_warning": "model_overconfidence_blocks_promotion",
            "policy_effect": "model_sizing_blocked",
        }
    if not calibration.get("calibrated"):
        return {
            "status": "active",
            "decision": "RANK_ONLY",
            "reason": "calibration_error_above_threshold",
            "can_rank": True,
            "can_size": False,
            "can_execute": False,
            "promotion_allowed": False,
            "policy_warning": "model_calibration_failure_blocks_promotion",
            "policy_effect": "model_sizing_blocked",
        }
    if drift.get("severity") in {"moderate", "severe"}:
        return {
            "status": "active",
            "decision": "SHADOW_ONLY",
            "reason": f"model_drift_{drift.get('severity')}",
            "can_rank": True,
            "can_size": False,
            "can_execute": False,
            "promotion_allowed": False,
            "policy_warning": "model_drift_blocks_promotion",
            "policy_effect": "model_influence_downgraded",
        }
    return {
        "status": "active",
        "decision": "APPROVED_FOR_SIZE_INFLUENCE",
        "reason": "calibrated_and_no_material_drift",
        "can_rank": True,
        "can_size": True,
        "can_execute": False,
        "promotion_allowed": True,
        "policy_warning": "",
        "policy_effect": "",
    }
