from __future__ import annotations

from decimal import Decimal
from typing import Any


def check_candles(candles: list[Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    previous_ts = None
    for idx, candle in enumerate(candles):
        open_price = value(candle, "open")
        high = value(candle, "high")
        low = value(candle, "low")
        close = value(candle, "close")
        volume = value(candle, "volume")
        timestamp = getattr(candle, "timestamp", None) or field(candle, "timestamp")
        if any(price <= 0 for price in [open_price, high, low, close]):
            issues.append(issue("invalid_ohlc", 0.50, "reject", {"index": idx}))
        if high < max(open_price, close) or low > min(open_price, close):
            issues.append(issue("impossible_ohlc", 0.50, "reject", {"index": idx}))
        if volume == 0:
            issues.append(issue("zero_volume_candle", 0.05, "downgrade", {"index": idx}))
        if previous_ts is not None and timestamp is not None and timestamp <= previous_ts:
            issues.append(issue("non_monotonic_candles", 0.40, "reject", {"index": idx}))
        previous_ts = timestamp
    return issues


def issue(name: str, penalty: float, action: str, details: dict[str, Any]) -> dict[str, Any]:
    return {"issue": name, "penalty": str(penalty), "action": action, "details": details}


def value(candle: Any, name: str) -> Decimal:
    return parse_decimal(getattr(candle, name, None) or field(candle, name))


def field(mapping: Any, name: str) -> Any:
    if isinstance(mapping, dict):
        return mapping.get(name)
    return None


def parse_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
