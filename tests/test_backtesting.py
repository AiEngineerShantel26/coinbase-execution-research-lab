from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cb_exec_bot.backtesting import (
    baseline_signals_from_candles,
    CostModel,
    load_candles_csv,
    run_backtest,
    run_parameter_sweep,
)
from cb_exec_bot.config import AutomationConfig, BotConfig, PreMarketConfig, RiskConfig
from cb_exec_bot.models import TradeSignal


def _config() -> BotConfig:
    return BotConfig(
        dry_run=True,
        allow_live_trading=False,
        api_base_url="https://api.coinbase.com/api/v3/brokerage",
        allowed_products=frozenset({"BTC-USD"}),
        risk=RiskConfig(
            max_quote_size=Decimal("25"),
            max_base_size=Decimal("1"),
            max_paper_trading_budget=Decimal("1000"),
        ),
        automation=AutomationConfig(enabled=True, poll_seconds=15, state_path="state.json"),
        premarket=PreMarketConfig(
            enabled=True,
            scan_seconds=900,
            generated_signals_path="premarket.json",
            include_generated_signals=True,
            quote_size=Decimal("10"),
            min_score=60,
        ),
    )


class BacktestingTests(unittest.TestCase):
    def test_backtest_enters_and_exits_at_take_profit(self) -> None:
        signal = TradeSignal(
            product_id="BTC-USD",
            side="BUY",
            order_type="market",
            quote_size=Decimal("100"),
            entry_price=Decimal("100"),
            take_profit=Decimal("110"),
            stop_loss=Decimal("95"),
            max_hold_hours=Decimal("24"),
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candles.csv"
            path.write_text(
                "\n".join(
                    [
                        "timestamp,product_id,open,high,low,close,volume",
                        "2026-05-01T00:00:00+00:00,BTC-USD,101,104,99,102,1",
                        "2026-05-01T01:00:00+00:00,BTC-USD,102,111,101,110,1",
                    ]
                ),
                encoding="utf-8",
            )
            report = run_backtest(
                config=_config(),
                signals=[signal],
                candles=load_candles_csv(path),
            )

        self.assertEqual(report["summary"]["trade_count"], 1)
        self.assertEqual(report["summary"]["total_pnl"], "10")
        self.assertEqual(report["trades"][0]["exit_reason"], "take_profit")

    def test_backtest_uses_conservative_stop_when_target_and_stop_hit_same_candle(self) -> None:
        signal = TradeSignal(
            product_id="BTC-USD",
            side="BUY",
            order_type="market",
            quote_size=Decimal("100"),
            take_profit=Decimal("110"),
            stop_loss=Decimal("95"),
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candles.csv"
            path.write_text(
                "\n".join(
                    [
                        "timestamp,product_id,open,high,low,close",
                        "2026-05-01T00:00:00+00:00,BTC-USD,100,111,94,105",
                    ]
                ),
                encoding="utf-8",
            )
            report = run_backtest(
                config=_config(),
                signals=[signal],
                candles=load_candles_csv(path),
            )

        self.assertEqual(report["trades"][0]["exit_price"], "95")
        self.assertEqual(
            report["trades"][0]["exit_reason"], "stop_loss_intrabar_conservative"
        )

    def test_parameter_sweep_ranks_profitable_combination(self) -> None:
        signal = TradeSignal(
            product_id="BTC-USD",
            side="BUY",
            order_type="market",
            quote_size=Decimal("100"),
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candles.csv"
            path.write_text(
                "\n".join(
                    [
                        "timestamp,product_id,open,high,low,close",
                        "2026-05-01T00:00:00+00:00,BTC-USD,100,102,99,101",
                        "2026-05-01T01:00:00+00:00,BTC-USD,101,106,100,105",
                    ]
                ),
                encoding="utf-8",
            )
            report = run_parameter_sweep(
                config=_config(),
                signals=[signal],
                candles=load_candles_csv(path),
                entry_pcts=[Decimal("0"), Decimal("5")],
                take_profit_pcts=[Decimal("5")],
                stop_loss_pcts=[Decimal("5")],
                max_hold_hours=[Decimal("24")],
                top=2,
            )

        self.assertEqual(report["sweep"]["combination_count"], 2)
        self.assertEqual(report["top_results"][0]["summary"]["total_pnl"], "5")
        self.assertEqual(report["top_results"][0]["params"]["entry_pullback_pct"], "0")

    def test_baseline_signals_from_all_loaded_candles(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candles.csv"
            path.write_text(
                "\n".join(
                    [
                        "timestamp,product_id,open,high,low,close",
                        "2026-05-01T00:00:00+00:00,BTC-USD,100,101,99,100",
                        "2026-05-01T00:00:00+00:00,SOL-USD,10,11,9,10",
                    ]
                ),
                encoding="utf-8",
            )
            signals = baseline_signals_from_candles(
                candles=load_candles_csv(path),
                quote_size=Decimal("25"),
            )

        self.assertEqual([signal.product_id for signal in signals], ["BTC-USD", "SOL-USD"])
        self.assertEqual(signals[0].quote_size, Decimal("25"))
        self.assertEqual(signals[1].catalyst_type, "universe_sweep")

    def test_cost_model_reduces_net_pnl(self) -> None:
        signal = TradeSignal(
            product_id="BTC-USD",
            side="BUY",
            order_type="market",
            quote_size=Decimal("100"),
            take_profit=Decimal("110"),
            stop_loss=Decimal("90"),
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candles.csv"
            path.write_text(
                "\n".join(
                    [
                        "timestamp,product_id,open,high,low,close",
                        "2026-05-01T00:00:00+00:00,BTC-USD,100,111,99,110",
                    ]
                ),
                encoding="utf-8",
            )
            report = run_backtest(
                config=_config(),
                signals=[signal],
                candles=load_candles_csv(path),
                cost_model=CostModel(
                    taker_fee_bps=Decimal("60"),
                    spread_bps=Decimal("10"),
                    slippage_bps=Decimal("10"),
                    fee_mode="taker",
                ),
            )

        self.assertEqual(report["summary"]["gross_pnl"], "10")
        self.assertLess(Decimal(report["summary"]["net_pnl"]), Decimal("10"))
        self.assertGreater(Decimal(report["summary"]["total_cost"]), Decimal("0"))

    def test_backtest_supports_directional_short_math(self) -> None:
        signal = TradeSignal(
            product_id="BTC-USD",
            side="SELL",
            order_type="market",
            quote_size=Decimal("100"),
            entry_price=Decimal("100"),
            take_profit=Decimal("90"),
            stop_loss=Decimal("105"),
            direction="SHORT",
            instrument_type="PERP",
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candles.csv"
            path.write_text(
                "\n".join(
                    [
                        "timestamp,product_id,open,high,low,close",
                        "2026-05-01T00:00:00+00:00,BTC-USD,100,101,95,96",
                        "2026-05-01T01:00:00+00:00,BTC-USD,96,97,89,90",
                    ]
                ),
                encoding="utf-8",
            )
            report = run_backtest(
                config=_config(),
                signals=[signal],
                candles=load_candles_csv(path),
            )

        self.assertEqual(report["summary"]["trade_count"], 1)
        self.assertEqual(report["summary"]["total_pnl"], "10")
        self.assertEqual(report["trades"][0]["side"], "SHORT")
        self.assertEqual(report["trades"][0]["exit_reason"], "take_profit")


if __name__ == "__main__":
    unittest.main()
