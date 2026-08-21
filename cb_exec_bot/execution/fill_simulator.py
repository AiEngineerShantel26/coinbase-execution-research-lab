from __future__ import annotations

from decimal import Decimal
from typing import Any

from cb_exec_bot.data_quality.quote_checks import quote_quality_score
from cb_exec_bot.models import TradeSignal

from .fee_model import estimate_fee_cost
from .order_state import OrderStatus, SimulatedOrder
from .slippage_model import estimate_slippage_pct, spread_pct_from_quote


MIN_QUOTE_SIZE_USD = Decimal("1")


def simulate_order_fill(
    signal: TradeSignal,
    quote: Any,
    *,
    source_mesh_status: str = "healthy",
    latency_ms: int = 250,
    depth_usd: Decimal = Decimal("10000"),
) -> SimulatedOrder:
    quality = quote_quality_score(quote)
    requested_quote_size = signal.quote_size or Decimal("0")
    requested_base_size = signal.base_size or Decimal("0")
    if requested_quote_size <= 0 and requested_base_size > 0:
        price = execution_price(signal, quote, Decimal("0"))
        requested_quote_size = requested_base_size * price
    if requested_quote_size < MIN_QUOTE_SIZE_USD:
        return rejected(signal, "minimum_order_size_not_met", requested_quote_size, requested_base_size, quality)
    if quality["decision"] == "REJECT":
        return rejected(signal, "quote_data_quality_reject", requested_quote_size, requested_base_size, quality)
    if source_mesh_status == "degraded":
        return rejected(signal, "source_mesh_degraded", requested_quote_size, requested_base_size, quality)

    spread_pct = spread_pct_from_quote(quote)
    stale = any(row["issue"] == "stale_bid_ask" for row in quality["issues"])
    slip_pct = estimate_slippage_pct(
        spread_pct=spread_pct,
        quote_size=requested_quote_size,
        depth_usd=depth_usd,
        stale_quote=stale,
    )
    quality_penalty = Decimal(str(max(0.0, 1.0 - float(quality["score"])))) + slip_pct
    if quality_penalty >= Decimal("0.025"):
        return rejected(signal, "fill_quality_penalty_too_high", requested_quote_size, requested_base_size, quality)

    status = OrderStatus.FILLED
    fill_fraction = Decimal("1")
    if signal.order_type == "limit" and signal.post_only:
        status = OrderStatus.PARTIALLY_FILLED
        fill_fraction = Decimal("0.50")
    fill_price = execution_price(signal, quote, slip_pct)
    notional = requested_quote_size * fill_fraction
    liquidity = "maker" if signal.post_only else "taker"
    spread_cost = requested_quote_size * spread_pct / Decimal("2") * fill_fraction
    slippage_cost = requested_quote_size * slip_pct * fill_fraction
    return SimulatedOrder(
        product_id=signal.product_id,
        side=signal.side,
        order_type=signal.order_type,
        requested_quote_size=requested_quote_size,
        requested_base_size=requested_base_size,
        status=status,
        fill_price=fill_price,
        fill_fraction=fill_fraction,
        fee_cost=estimate_fee_cost(notional, liquidity=liquidity),
        spread_cost=spread_cost,
        slippage_cost=slippage_cost,
        quality_penalty=quality_penalty,
        latency_ms=latency_ms,
        metadata={"quote_quality": quality, "spread_pct": str(spread_pct), "slippage_pct": str(slip_pct)},
    )


def execution_price(signal: TradeSignal, quote: Any, slippage_pct: Decimal) -> Decimal:
    bid = Decimal(str(getattr(quote, "bid", None) or (quote.get("bid") if isinstance(quote, dict) else "0")))
    ask = Decimal(str(getattr(quote, "ask", None) or (quote.get("ask") if isinstance(quote, dict) else "0")))
    if signal.side == "BUY":
        return ask * (Decimal("1") + slippage_pct)
    return bid * (Decimal("1") - slippage_pct)


def rejected(
    signal: TradeSignal,
    reason: str,
    requested_quote_size: Decimal,
    requested_base_size: Decimal,
    quality: dict[str, Any],
) -> SimulatedOrder:
    return SimulatedOrder(
        product_id=signal.product_id,
        side=signal.side,
        order_type=signal.order_type,
        requested_quote_size=requested_quote_size,
        requested_base_size=requested_base_size,
        status=OrderStatus.REJECTED,
        rejection_reason=reason,
        metadata={"quote_quality": quality},
    )
