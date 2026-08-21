from __future__ import annotations

from decimal import Decimal
from typing import Any

from .correlation_clusters import cluster_for_product


def portfolio_cluster_risk(positions: list[Any]) -> dict[str, dict[str, str]]:
    clusters: dict[str, dict[str, Decimal]] = {}
    for position in positions:
        if str(getattr(position, "status", position.get("status", "")) if isinstance(position, dict) else getattr(position, "status", "")) != "open":
            continue
        product_id = value(position, "product_id")
        cluster = cluster_for_product(product_id)
        row = clusters.setdefault(cluster, {"exposure": Decimal("0"), "open_risk": Decimal("0"), "positions": Decimal("0")})
        row["exposure"] += d(value(position, "quote_size") or value(position, "remaining_quote_size"))
        row["open_risk"] += d(value(position, "risk_dollars") or value(position, "planned_risk_dollars"))
        row["positions"] += Decimal("1")
    return {
        cluster: {key: str(value) for key, value in row.items()}
        for cluster, row in clusters.items()
    }


def cluster_gate(
    positions: list[Any],
    product_id: str,
    planned_risk: Decimal,
    *,
    max_cluster_open_risk: Decimal = Decimal("12"),
    max_correlated_positions: int = 2,
) -> tuple[bool, str]:
    cluster = cluster_for_product(product_id)
    risk = portfolio_cluster_risk(positions).get(cluster, {})
    open_risk = d(risk.get("open_risk"))
    open_positions = int(d(risk.get("positions")))
    if open_risk + planned_risk > max_cluster_open_risk:
        return False, "cluster_open_risk_exceeded"
    if open_positions >= max_correlated_positions:
        return False, "cluster_correlated_position_limit_exceeded"
    return True, ""


def value(position: Any, key: str) -> Any:
    if isinstance(position, dict):
        return position.get(key)
    return getattr(position, key, None)


def d(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
