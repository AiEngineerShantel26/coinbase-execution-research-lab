from __future__ import annotations

from decimal import Decimal
from typing import Any

from .candle_checks import check_candles
from .feature_checks import check_features
from .news_checks import check_news_items
from .quote_checks import check_quote


def evaluate_data_quality(
    *,
    quote: Any | None = None,
    candles: list[Any] | None = None,
    news_items: list[dict[str, Any]] | None = None,
    features: dict[str, Any] | None = None,
) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    if quote is not None:
        issues.extend(check_quote(quote))
    if candles is not None:
        issues.extend(check_candles(candles))
    if news_items is not None:
        issues.extend(check_news_items(news_items))
    if features is not None:
        issues.extend(check_features(features))
    score = max(Decimal("0"), Decimal("1") - sum(Decimal(str(row.get("penalty", "0"))) for row in issues))
    decision = "PASS"
    if any(row.get("action") == "reject" for row in issues) or score < Decimal("0.80"):
        decision = "REJECT"
    elif score < Decimal("0.90") or any(row.get("action") == "downgrade" for row in issues):
        decision = "DOWNGRADE"
    return {
        "score": float(score),
        "decision": decision,
        "issues": issues,
    }


def data_quality_allows_entry(report: dict[str, Any]) -> tuple[bool, str]:
    decision = str(report.get("decision", "PASS"))
    if decision == "REJECT":
        return False, "data_quality_reject"
    return True, ""
