from decimal import Decimal
import unittest

from cb_exec_bot.config import AutomationConfig, BotConfig, PreMarketConfig, RiskConfig
from cb_exec_bot.models import TradeSignal
from cb_exec_bot.risk import calculate_actual_risk, validate_signal, validate_signal_geometry


def _config() -> BotConfig:
    return BotConfig(
        dry_run=True,
        allow_live_trading=False,
        api_base_url="https://api.coinbase.com/api/v3/brokerage",
        allowed_products=frozenset({"BTC-USD"}),
        risk=RiskConfig(
            max_quote_size=Decimal("25"),
            max_base_size=Decimal("0.01"),
            max_paper_trading_budget=Decimal("1000"),
        ),
        automation=AutomationConfig(enabled=False, poll_seconds=15, state_path="test.json"),
        premarket=PreMarketConfig(
            enabled=False,
            scan_seconds=900,
            generated_signals_path="premarket.json",
            include_generated_signals=True,
            quote_size=Decimal("10"),
            min_score=60,
        ),
    )


class RiskTests(unittest.TestCase):
    def test_allows_valid_signal(self) -> None:
        validate_signal(
            TradeSignal(
                product_id="BTC-USD",
                side="BUY",
                order_type="market",
                quote_size=Decimal("10"),
            ),
            _config(),
        )


    def test_blocks_disallowed_product(self) -> None:
        with self.assertRaisesRegex(ValueError, "not in allowed_products"):
            validate_signal(
                TradeSignal(
                    product_id="DOGE-USD",
                    side="BUY",
                    order_type="market",
                    quote_size=Decimal("10"),
                ),
                _config(),
            )


    def test_blocks_large_quote_order(self) -> None:
        with self.assertRaisesRegex(ValueError, "exceeds max_quote_size"):
            validate_signal(
                TradeSignal(
                    product_id="BTC-USD",
                    side="BUY",
                    order_type="market",
                    quote_size=Decimal("26"),
                ),
                _config(),
            )

    def test_open_base_size_cap_does_not_block_close_or_reduce(self) -> None:
        close_signal = TradeSignal(
            product_id="BTC-USD",
            side="SELL",
            order_type="market",
            base_size=Decimal("12.5"),
        )

        validate_signal(
            close_signal,
            _config(),
            intent="close",
            remaining_base_size=Decimal("12.5"),
        )
        validate_signal(
            close_signal,
            _config(),
            intent="reduce",
            remaining_base_size=Decimal("20"),
        )

    def test_close_cannot_exceed_remaining_position_size(self) -> None:
        with self.assertRaisesRegex(ValueError, "exceeds remaining position"):
            validate_signal(
                TradeSignal(
                    product_id="BTC-USD",
                    side="SELL",
                    order_type="market",
                    base_size=Decimal("2"),
                ),
                _config(),
                intent="close",
                remaining_base_size=Decimal("1"),
            )

    def test_long_signal_rejected_when_stop_above_entry(self) -> None:
        ok, reason = validate_signal_geometry(
            TradeSignal(
                product_id="BTC-USD",
                side="BUY",
                order_type="market",
                take_profit=Decimal("120"),
                stop_loss=Decimal("105"),
            ),
            Decimal("100"),
        )

        self.assertFalse(ok)
        self.assertIn("stop_loss must be below entry", reason)

    def test_long_signal_rejected_when_target_below_entry(self) -> None:
        ok, reason = validate_signal_geometry(
            TradeSignal(
                product_id="BTC-USD",
                side="BUY",
                order_type="market",
                take_profit=Decimal("95"),
                stop_loss=Decimal("90"),
            ),
            Decimal("100"),
        )

        self.assertFalse(ok)
        self.assertIn("take_profit must be above entry", reason)

    def test_short_signal_rejected_when_stop_below_entry(self) -> None:
        ok, reason = validate_signal_geometry(
            TradeSignal(
                product_id="BTC-USD",
                side="SELL",
                order_type="market",
                direction="SHORT",
                instrument_type="PERP",
                take_profit=Decimal("90"),
                stop_loss=Decimal("95"),
            ),
            Decimal("100"),
        )

        self.assertFalse(ok)
        self.assertIn("stop_loss must be above entry", reason)

    def test_short_signal_rejected_when_target_above_entry(self) -> None:
        ok, reason = validate_signal_geometry(
            TradeSignal(
                product_id="BTC-USD",
                side="SELL",
                order_type="market",
                direction="SHORT",
                instrument_type="PERP",
                take_profit=Decimal("105"),
                stop_loss=Decimal("110"),
            ),
            Decimal("100"),
        )

        self.assertFalse(ok)
        self.assertIn("take_profit must be below entry", reason)

    def test_short_perp_open_requires_paper_route(self) -> None:
        validate_signal(
            TradeSignal(
                product_id="BTC-USD",
                side="SELL",
                order_type="market",
                quote_size=Decimal("10"),
                direction="SHORT",
                instrument_type="PERP",
                recommended_leverage=Decimal("1"),
            ),
            _config(),
        )
        live_futures_config = BotConfig(
            dry_run=True,
            allow_live_trading=False,
            api_base_url="https://api.coinbase.com/api/v3/brokerage",
            allowed_products=frozenset({"BTC-USD"}),
            risk=RiskConfig(
                max_quote_size=Decimal("25"),
                max_base_size=Decimal("0.01"),
                max_paper_trading_budget=Decimal("1000"),
                allow_futures_live=True,
            ),
            automation=AutomationConfig(enabled=False, poll_seconds=15, state_path="test.json"),
            premarket=PreMarketConfig(
                enabled=False,
                scan_seconds=900,
                generated_signals_path="premarket.json",
                include_generated_signals=True,
                quote_size=Decimal("10"),
                min_score=60,
            ),
        )

        with self.assertRaisesRegex(ValueError, "requires live trading, live futures, and live shorts disabled"):
            validate_signal(
                TradeSignal(
                    product_id="BTC-USD",
                    side="SELL",
                    order_type="market",
                    quote_size=Decimal("10"),
                    direction="SHORT",
                    instrument_type="PERP",
                    recommended_leverage=Decimal("1"),
                ),
                live_futures_config,
            )

    def test_actual_entry_recalculates_risk_before_open(self) -> None:
        risk_dollars, reward_risk = calculate_actual_risk(
            TradeSignal(
                product_id="BTC-USD",
                side="BUY",
                order_type="market",
                take_profit=Decimal("115"),
                stop_loss=Decimal("95"),
            ),
            Decimal("100"),
            Decimal("50"),
        )

        self.assertEqual(risk_dollars, Decimal("2.50"))
        self.assertEqual(reward_risk, Decimal("3"))


if __name__ == "__main__":
    unittest.main()
