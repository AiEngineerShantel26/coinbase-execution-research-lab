from __future__ import annotations

from decimal import Decimal
from typing import Any


SCENARIOS = {
    "btc_minus_5_30m": {"BTC-USD": Decimal("-0.05"), "ETH-USD": Decimal("-0.035"), "alts": Decimal("-0.07")},
    "eth_minus_7_1h": {"ETH-USD": Decimal("-0.07"), "BTC-USD": Decimal("-0.035"), "alts": Decimal("-0.08")},
    "sol_minus_10_wick": {"SOL-USD": Decimal("-0.10"), "alts": Decimal("-0.04")},
    "all_alts_gap_down": {"alts": Decimal("-0.08"), "BTC-USD": Decimal("-0.025"), "ETH-USD": Decimal("-0.035")},
}


def stress_portfolio(positions: list[Any]) -> dict[str, Any]:
    rows = []
    for scenario, shocks in SCENARIOS.items():
        pnl = Decimal("0")
        for position in positions:
            product_id = value(position, "product_id")
            quote_size = d(value(position, "quote_size") or value(position, "remaining_quote_size"))
            shock = shocks.get(product_id, shocks.get("alts", Decimal("0")))
            if str(value(position, "direction") or "LONG").upper() == "SHORT":
                shock = -shock
            pnl += quote_size * shock
        rows.append({"scenario": scenario, "estimated_pnl": str(pnl)})
    return {"status": "active", "scenarios": rows}


def value(row: Any, key: str) -> Any:
    if isinstance(row, dict):
        return row.get(key)
    return getattr(row, key, None)


def d(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
