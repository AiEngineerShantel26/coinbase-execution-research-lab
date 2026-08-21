from __future__ import annotations


def safety_kill_switch(*, risk_breach: bool = False, model_drift: bool = False, unknown_product: bool = False, source_mesh_failure: bool = False) -> dict:
    reasons = []
    if risk_breach:
        reasons.append("risk_breach")
    if model_drift:
        reasons.append("model_drift")
    if unknown_product:
        reasons.append("unknown_product")
    if source_mesh_failure:
        reasons.append("source_mesh_failure")
    return {"enabled": bool(reasons), "reasons": reasons, "action": "disable_new_entries" if reasons else "none"}
