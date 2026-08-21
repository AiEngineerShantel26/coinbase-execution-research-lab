from __future__ import annotations

from decimal import Decimal


DEFAULT_MAKER_FEE_RATE = Decimal("0.0040")
DEFAULT_TAKER_FEE_RATE = Decimal("0.0060")


def estimate_fee_cost(
    notional: Decimal,
    *,
    liquidity: str = "taker",
    maker_fee_rate: Decimal = DEFAULT_MAKER_FEE_RATE,
    taker_fee_rate: Decimal = DEFAULT_TAKER_FEE_RATE,
) -> Decimal:
    rate = maker_fee_rate if liquidity.lower() == "maker" else taker_fee_rate
    return max(Decimal("0"), notional * rate)
