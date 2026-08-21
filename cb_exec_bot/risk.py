from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from .config import BotConfig
from .models import TradeSignal

OrderIntent = Literal["open", "close", "reduce"]


GRADE_ORDER = {
    "A+": 7,
    "A": 6,
    "A-": 5,
    "B+": 4,
    "B": 3,
    "C": 2,
    "WAIT": 1,
    "AVOID": 0,
    "": 0,
}


def validate_signal(
    signal: TradeSignal,
    config: BotConfig,
    *,
    intent: OrderIntent = "open",
    remaining_base_size: Decimal | None = None,
) -> None:
    if intent not in {"open", "close", "reduce"}:
        raise ValueError(f"unknown order intent: {intent}")

    if signal.product_id not in config.allowed_products:
        raise ValueError(
            f"{signal.product_id} is not in allowed_products: "
            f"{sorted(config.allowed_products)}"
        )

    if signal.side not in {"BUY", "SELL"}:
        raise ValueError("side must be BUY or SELL")

    if signal.order_type not in {"market", "limit"}:
        raise ValueError("order_type must be market or limit")

    if signal.direction not in {"LONG", "SHORT", "WAIT"}:
        raise ValueError("direction must be LONG, SHORT, or WAIT")

    if signal.instrument_type not in {"SPOT", "PERP", "FUTURE"}:
        raise ValueError("instrument_type must be SPOT, PERP, or FUTURE")

    if signal.quote_size is not None:
        _validate_positive(signal.quote_size, "quote_size")
        if (
            intent == "open"
            and config.risk.max_quote_size > 0
            and signal.quote_size > config.risk.max_quote_size
        ):
            raise ValueError(
                f"quote_size {signal.quote_size} exceeds max_quote_size "
                f"{config.risk.max_quote_size}"
            )

    if signal.base_size is not None:
        _validate_positive(signal.base_size, "base_size")
        if (
            intent == "open"
            and config.risk.max_base_size > 0
            and signal.base_size > config.risk.max_base_size
        ):
            raise ValueError(
                f"base_size {signal.base_size} exceeds max_base_size "
                f"{config.risk.max_base_size}"
            )
        if intent in {"close", "reduce"} and remaining_base_size is not None:
            if signal.base_size > remaining_base_size:
                raise ValueError(
                    f"close base_size {signal.base_size} exceeds remaining position "
                    f"size {remaining_base_size}"
                )

    if signal.limit_price is not None:
        _validate_positive(signal.limit_price, "limit_price")

    if signal.entry_price is not None:
        _validate_positive(signal.entry_price, "entry_price")

    if signal.take_profit is not None:
        _validate_positive(signal.take_profit, "take_profit")

    if signal.stop_loss is not None:
        _validate_positive(signal.stop_loss, "stop_loss")

    if signal.risk_dollars is not None:
        _validate_positive(signal.risk_dollars, "risk_dollars")

    if signal.reward_risk is not None:
        _validate_positive(signal.reward_risk, "reward_risk")

    if signal.side == "BUY" and signal.take_profit is not None and signal.stop_loss is not None:
        if signal.take_profit <= signal.stop_loss:
            raise ValueError("BUY signals require take_profit above stop_loss")

    if signal.direction == "SHORT" and signal.instrument_type == "SPOT" and intent == "open":
        raise ValueError("spot short signals are recommendation-only and cannot be executed")

    if intent == "open" and (signal.direction == "SHORT" or signal.instrument_type in {"PERP", "FUTURE"}):
        if signal.side != "SELL":
            raise ValueError("opening short/perp signals require SELL side")
        if not config.dry_run:
            raise ValueError("short/perp execution route is paper-only")
        if config.allow_live_trading or config.risk.allow_futures_live or config.risk.allow_shorts_live:
            raise ValueError("paper short/perp route requires live trading, live futures, and live shorts disabled")
        if config.risk.allow_live_leverage:
            raise ValueError("paper short/perp route requires live leverage disabled")
        if signal.instrument_type in {"PERP", "FUTURE"} and not config.risk.allow_futures_paper:
            raise ValueError("paper futures/perp execution is disabled")
        if signal.direction == "SHORT" and not config.risk.allow_shorts_paper:
            raise ValueError("paper short execution is disabled")
        recommended_leverage = signal.recommended_leverage or Decimal("1")
        if recommended_leverage > config.risk.max_executable_paper_leverage:
            raise ValueError(
                f"recommended_leverage {recommended_leverage} exceeds "
                f"max_executable_paper_leverage {config.risk.max_executable_paper_leverage}"
            )

    if intent in {"close", "reduce"} and signal.base_size is None:
        raise ValueError(f"{intent} orders require base_size")


def validate_signal_geometry(
    signal: TradeSignal,
    actual_entry: Decimal,
) -> tuple[bool, str]:
    if actual_entry <= 0:
        return False, "Invalid entry price"
    if signal.direction == "LONG":
        if signal.stop_loss is None or signal.take_profit is None:
            return False, "Missing long stop/target"
        if signal.stop_loss >= actual_entry:
            return False, "Invalid long geometry: stop_loss must be below entry"
        if signal.take_profit <= actual_entry:
            return False, "Invalid long geometry: take_profit must be above entry"
        return True, ""
    if signal.direction == "SHORT":
        if signal.stop_loss is None or signal.take_profit is None:
            return False, "Missing short stop/target"
        if signal.stop_loss <= actual_entry:
            return False, "Invalid short geometry: stop_loss must be above entry"
        if signal.take_profit >= actual_entry:
            return False, "Invalid short geometry: take_profit must be below entry"
        return True, ""
    return False, f"Unknown direction: {signal.direction}"


def calculate_actual_risk(
    signal: TradeSignal,
    actual_entry: Decimal,
    quote_size: Decimal,
) -> tuple[Decimal, Decimal]:
    if actual_entry <= 0 or quote_size <= 0 or signal.stop_loss is None or signal.take_profit is None:
        return Decimal("0"), Decimal("0")
    stop_distance = abs(actual_entry - signal.stop_loss)
    target_distance = abs(signal.take_profit - actual_entry)
    if stop_distance <= 0:
        return Decimal("0"), Decimal("0")
    risk_dollars = quote_size * (stop_distance / actual_entry)
    reward_risk = target_distance / stop_distance
    return risk_dollars, reward_risk


def max_allowed_trade_risk(config: BotConfig, grade: str) -> Decimal:
    grade_risk = config.risk.trading_bank_usd * grade_risk_pct(grade)
    if grade_risk <= 0:
        return config.risk.max_single_trade_risk_usd
    return min(config.risk.max_single_trade_risk_usd, grade_risk)


def _validate_positive(value: Decimal, field_name: str) -> None:
    if value <= 0:
        raise ValueError(f"{field_name} must be greater than zero")


def grade_rank(grade: str) -> int:
    return GRADE_ORDER.get(grade.upper(), 0)


def grade_meets_minimum(grade: str, minimum: str) -> bool:
    return grade_rank(grade) >= grade_rank(minimum)


def grade_quote_cap(config: BotConfig, grade: str) -> Decimal:
    caps = {
        "A+": config.risk.a_plus_max_quote_size,
        "A": config.risk.a_max_quote_size,
        "A-": config.risk.a_minus_max_quote_size,
        "B+": config.risk.b_plus_max_quote_size,
        "B": config.risk.b_max_quote_size,
    }
    return caps.get(grade.upper(), Decimal("0"))


def grade_risk_pct(grade: str) -> Decimal:
    risk_pcts = {
        "A+": Decimal("0.008"),
        "A": Decimal("0.006"),
        "A-": Decimal("0.005"),
        "B+": Decimal("0.004"),
        "B": Decimal("0.003"),
    }
    return risk_pcts.get(grade.upper(), Decimal("0"))


def calculate_spot_quote_size(
    *,
    config: BotConfig,
    entry_price: Decimal,
    stop_loss: Decimal,
    grade: str,
) -> Decimal:
    if entry_price <= 0:
        return Decimal("0")
    stop_distance_pct = abs(entry_price - stop_loss) / entry_price
    if stop_distance_pct <= 0:
        return Decimal("0")
    risk_dollars = min(
        config.risk.trading_bank_usd * grade_risk_pct(grade),
        config.risk.max_single_trade_risk_usd,
    )
    quote_by_risk = risk_dollars / stop_distance_pct
    quote_size = min(
        quote_by_risk,
        grade_quote_cap(config, grade),
        config.risk.max_quote_size,
    )
    return max(Decimal("0"), quote_size.quantize(Decimal("0.01")))


def signal_quality_allows_execution(signal: TradeSignal, config: BotConfig) -> tuple[bool, str]:
    if signal.execution_status in {"RECOMMEND_ONLY", "WATCH", "WAIT", "REJECTED"}:
        return False, signal.block_reason or signal.execution_status.lower()
    if not grade_meets_minimum(signal.grade, config.risk.min_signal_grade):
        return False, "grade_below_minimum"
    if signal.confidence < config.risk.min_confidence_score:
        return False, "confidence_below_minimum"
    if signal.reward_risk is not None and signal.reward_risk < config.risk.min_reward_risk:
        return False, "reward_risk_below_minimum"
    if signal.expected_r is not None and signal.expected_r < config.risk.min_expected_r:
        return False, "expected_r_below_minimum"
    return True, ""


def portfolio_risk_summary(positions: list[Any]) -> dict[str, Decimal | int]:
    open_positions = [position for position in positions if getattr(position, "status", "") == "open"]
    open_exposure = sum((getattr(position, "quote_size", Decimal("0")) for position in open_positions), Decimal("0"))
    open_risk = Decimal("0")
    longs = 0
    shorts = 0
    by_asset: dict[str, int] = {}
    for position in open_positions:
        direction = str(getattr(position, "direction", "LONG")).upper()
        if direction == "SHORT":
            shorts += 1
        else:
            longs += 1
        product_id = str(getattr(position, "product_id", ""))
        by_asset[product_id] = by_asset.get(product_id, 0) + 1
        entry = getattr(position, "entry_price", Decimal("0"))
        stop = getattr(position, "stop_loss", None)
        base = getattr(position, "base_size", Decimal("0"))
        if stop is None:
            continue
        if direction == "SHORT":
            open_risk += max(Decimal("0"), (stop - entry) * base)
        else:
            open_risk += max(Decimal("0"), (entry - stop) * base)
    return {
        "open_positions": len(open_positions),
        "open_exposure": open_exposure,
        "open_risk": open_risk,
        "longs": longs,
        "shorts": shorts,
        "max_positions_per_asset": max(by_asset.values(), default=0),
    }
