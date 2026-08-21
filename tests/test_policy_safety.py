from __future__ import annotations

from dataclasses import replace
import unittest

from cb_exec_bot.config import load_config
from cb_exec_bot.edge_lab.portfolio_selector import build_portfolio_selection


class PolicySafetyTests(unittest.TestCase):
    def test_portfolio_allocator_blocks_when_hard_stop_active(self) -> None:
        config = load_config("config.example.json")
        result = build_portfolio_selection(
            config,
            [
                {
                    "fingerprint": "a",
                    "product_id": "BTC-USD",
                    "strategy": "trend_pullback",
                    "direction": "LONG",
                    "instrument_type": "SPOT",
                    "execution_status": "APPROVED_FOR_PAPER_TRADE",
                    "expected_r": "0.5",
                    "confidence": "90",
                    "reward_risk": "2",
                    "quote_size": "10",
                    "risk_dollars": "1",
                }
            ],
            [],
            {"features": []},
            hard_pause_active=True,
        )
        self.assertEqual(result["status"], "paused")
        self.assertEqual(result["blocked"][0]["selection_reason"], "global_hard_pause_active")

    def test_allocator_logs_better_opportunity(self) -> None:
        config = load_config("config.example.json")
        config = replace(config, risk=replace(config.risk, max_new_trades_per_cycle=1))
        candidates = []
        for idx, expected_r in enumerate(["0.8", "0.2"]):
            candidates.append(
                {
                    "fingerprint": f"c{idx}",
                    "product_id": f"BTC-USD" if idx == 0 else "ETH-USD",
                    "strategy": "trend_pullback",
                    "direction": "LONG",
                    "instrument_type": "SPOT",
                    "execution_status": "APPROVED_FOR_PAPER_TRADE",
                    "expected_r": expected_r,
                    "confidence": "90",
                    "reward_risk": "2",
                    "quote_size": "10",
                    "risk_dollars": "1",
                }
            )
        result = build_portfolio_selection(config, candidates, [], {"features": []}, hard_pause_active=False)
        self.assertEqual(len(result["selected"]), 1)
        self.assertEqual(result["watch"][0]["selection_reason"], "better_opportunity_selected_first")


if __name__ == "__main__":
    unittest.main()
