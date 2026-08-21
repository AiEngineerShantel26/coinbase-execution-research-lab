from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


class OrderStatus:
    NEW = "NEW"
    REJECTED = "REJECTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class SimulatedOrder:
    product_id: str
    side: str
    order_type: str
    requested_quote_size: Decimal = Decimal("0")
    requested_base_size: Decimal = Decimal("0")
    status: str = OrderStatus.NEW
    fill_price: Decimal = Decimal("0")
    fill_fraction: Decimal = Decimal("0")
    fee_cost: Decimal = Decimal("0")
    spread_cost: Decimal = Decimal("0")
    slippage_cost: Decimal = Decimal("0")
    rejection_reason: str = ""
    quality_penalty: Decimal = Decimal("0")
    latency_ms: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def total_cost(self) -> Decimal:
        return self.fee_cost + self.spread_cost + self.slippage_cost

    def to_dict(self) -> dict[str, Any]:
        return {
            "product_id": self.product_id,
            "side": self.side,
            "order_type": self.order_type,
            "requested_quote_size": str(self.requested_quote_size),
            "requested_base_size": str(self.requested_base_size),
            "status": self.status,
            "fill_price": str(self.fill_price),
            "fill_fraction": str(self.fill_fraction),
            "fee_cost": str(self.fee_cost),
            "spread_cost": str(self.spread_cost),
            "slippage_cost": str(self.slippage_cost),
            "total_cost": str(self.total_cost),
            "rejection_reason": self.rejection_reason,
            "quality_penalty": str(self.quality_penalty),
            "latency_ms": self.latency_ms,
            "metadata": self.metadata,
        }
