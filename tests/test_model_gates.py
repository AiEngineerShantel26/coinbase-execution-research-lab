from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from cb_exec_bot.ml.champion_challenger import model_sizing_permission
from cb_exec_bot.ml.dataset_builder import build_ml_dataset
from cb_exec_bot.ml.dataset_quality import build_dataset_quality_report
from cb_exec_bot.ml.model_card import ModelCard
from cb_exec_bot.ml.model_registry import ModelRegistryBackend
from cb_exec_bot.ml.prediction_audit import build_prediction_audit_report, build_shadow_prediction_rows
from cb_exec_bot.ml.training_gate import training_permission


class ModelGateTests(unittest.TestCase):
    def test_dataset_quality_counts_rejected_and_training_gate_blocks_small_sample(self) -> None:
        candidates = [
            {"candidate_id": "a", "product_id": "BTC-USD", "strategy": "trend", "execution_status": "REJECTED"},
            {"candidate_id": "b", "product_id": "ETH-USD", "strategy": "trend", "execution_status": "WATCH"},
        ]
        dataset = build_ml_dataset(candidates, [], min_training_rows=100)
        report = build_dataset_quality_report(dataset.to_dict(), candidates, [], {"rows": []}, {"rows": []})
        self.assertEqual(report["rejected_candidates"], 1)
        self.assertFalse(training_permission(dataset.to_dict())["allowed"])

    def test_prediction_audit_is_shadow_only_and_joins_outcome(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rows = build_shadow_prediction_rows(
                [{"candidate_id": "a", "product_id": "BTC-USD", "strategy": "trend"}],
                [{"status": "scored", "win_probability": "0.6", "expected_R": "0.2"}],
            )
            report = build_prediction_audit_report(tmp, rows, [{"candidate_id": "a", "label": "MISSED_WINNER", "realized_R": "1.2"}])
            self.assertFalse(report["rows"][0]["can_execute"])
            self.assertEqual(report["joined_outcome_count"], 1)

    def test_retired_model_cannot_score_or_size(self) -> None:
        card = {
            "promotion_status": "RETIRED",
            "calibration_metrics": {"calibrated": True},
            "approved_for_paper": True,
        }
        permission = model_sizing_permission(card)
        self.assertFalse(permission["can_rank"])
        self.assertFalse(permission["can_increase_size"])

    def test_registry_falls_back_to_local_and_blocks_uncalibrated_champion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            registry = ModelRegistryBackend(Path(tmp) / "models.json")
            self.assertEqual(registry.status()["backend"], "local_json" if not registry.status()["mlflow_available"] else "mlflow")
            registry.local.register(
                ModelCard(
                    model_id="m1",
                    model_type="expected_R",
                    training_start="2026-05-01",
                    training_end="2026-05-02",
                    feature_set_version="f1",
                    label_version="l1",
                    strategy_family="trend",
                    assets_trained_on=("BTC-USD",),
                )
            )
            result = registry.promote(
                "m1",
                reason="test",
                manual_approval=True,
                validation_passed=True,
                calibration_passed=False,
                enough_labeled_rows=True,
            )
            self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
