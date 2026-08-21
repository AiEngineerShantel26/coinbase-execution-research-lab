from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any


def check_quote(
    quote: Any,
    *,
    max_age_seconds: int = 120,
    abnormal_spread_pct: Decimal = Decimal("0.0075"),
) -> list[dict[str, Any]]:
    bid = parse_decimal(getattr(quote, "bid", None) or get(quote, "bid"))
    ask = parse_decimal(getattr(quote, "ask", None) or get(quote, "ask"))
    issues: list[dict[str, Any]] = []
    if bid <= 0 or ask <= 0:
        issues.append(issue("invalid_bid_ask", 0.50, "reject"))
        return issues
    if bid > ask:
        issues.append(issue("inverted_bid_ask", 0.65, "reject"))
    mid = (bid + ask) / Decimal("2")
    spread_pct = (ask - bid) / mid if mid > 0 else Decimal("0")
    if spread_pct > abnormal_spread_pct:
        issues.append(
            issue(
                "spread_spike",
                min(Decimal("0.45"), spread_pct * Decimal("15")),
                "downgrade" if spread_pct < abnormal_spread_pct * 2 else "reject",
                {"spread_pct": str(spread_pct)},
            )
        )
    timestamp = str(getattr(quote, "time", "") or get(quote, "time") or "")
    age = quote_age_seconds(timestamp)
    if age is None:
        issues.append(issue("missing_quote_timestamp", 0.02, "warn"))
    elif age > max_age_seconds:
        issues.append(issue("stale_bid_ask", 0.60, "reject", {"age_seconds": age}))
    return issues


def quote_quality_score(quote: Any) -> dict[str, Any]:
    issues = check_quote(quote)
    score = max(Decimal("0"), Decimal("1") - sum(Decimal(str(row["penalty"])) for row in issues))
    decision = "PASS"
    if any(row["action"] == "reject" for row in issues) or score < Decimal("0.80"):
        decision = "REJECT"
    elif score < Decimal("0.90") or any(row["action"] == "downgrade" for row in issues):
        decision = "DOWNGRADE"
    return {
        "score": float(score),
        "decision": decision,
        "issues": issues,
    }


def quote_age_seconds(value: str) -> int | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int((datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds())
    except ValueError:
        return None


def issue(name: str, penalty: Decimal | float, action: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "issue": name,
        "penalty": str(penalty),
        "action": action,
        "details": details or {},
    }


def get(mapping: Any, key: str) -> Any:
    if isinstance(mapping, dict):
        return mapping.get(key)
    return None


def parse_decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
