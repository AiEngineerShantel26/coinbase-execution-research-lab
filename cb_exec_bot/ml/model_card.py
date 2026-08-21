from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ModelCard:
    model_id: str
    model_type: str
    training_start: str
    training_end: str
    feature_set_version: str
    label_version: str
    strategy_family: str
    assets_trained_on: tuple[str, ...]
    artifact_path: str = ""
    training_window: dict[str, Any] = field(default_factory=dict)
    validation_metrics: dict[str, Any] = field(default_factory=dict)
    calibration_metrics: dict[str, Any] = field(default_factory=dict)
    model_metrics: dict[str, Any] = field(default_factory=dict)
    drift_status: str = "unknown"
    promotion_status: str = "SHADOW_ONLY"
    promotion_reason: str = ""
    rollback_target: str = ""
    retired_reason: str = ""
    approved_for_shadow: bool = True
    approved_for_paper: bool = False
    approved_for_live_limited: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {**self.__dict__, "assets_trained_on": list(self.assets_trained_on)}
