from __future__ import annotations

from typing import Any


def evaluate_kill_switches(*, risk_audit: dict[str, Any], data_quality: dict[str, Any], drift: dict[str, Any] | None = None) -> dict[str, Any]:
    reasons = []
    if int(risk_audit.get("risk_breach_count", 0) or 0) > 0:
        reasons.append("risk_breach_unresolved")
    if float(data_quality.get("score", 100) or 100) < 80:
        reasons.append("data_quality_hard_reject")
    if drift and drift.get("severity") == "severe":
        reasons.append("severe_model_or_feature_drift")
    return {
        "new_entries_allowed": not reasons,
        "reasons": reasons,
        "action": "disable_new_entries" if reasons else "allow_risk_gate_review",
    }
