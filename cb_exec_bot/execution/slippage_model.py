from __future__ import annotations

from decimal import Decimal
from typing import Any


def estimate_slippage_pct(
    *,
    spread_pct: Decimal,
    quote_size: Decimal,
    depth_usd: Decimal = Decimal("10000"),
    volatility_penalty: Decimal = Decimal("0"),
    stale_quote: bool = False,
) -> Decimal:
    depth_penalty = Decimal("0")
    if depth_usd > 0:
        depth_penalty = min(Decimal("0.015"), quote_size / depth_usd * Decimal("0.10"))
    stale_penalty = Decimal("0.0025") if stale_quote else Decimal("0")
    return max(Decimal("0"), spread_pct / Decimal("2") + depth_penalty + volatility_penalty + stale_penalty)


def spread_pct_from_quote(quote: Any) -> Decimal:
    bid = parse_decimal(getattr(quote, "bid", None) or (quote.get("bid") if isinstance(quote, dict) else None))
    ask = parse_decimal(getattr(quote, "ask", None) or (quote.get("ask") if isinstance(quote, dict) else None))
    mid = (bid + ask) / Decimal("2") if bid > 0 and ask > 0 else Decimal("0")
    if mid <= 0:
        return Decimal("1")
    return max(Decimal("0"), (ask - bid) / mid)


def parse_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
