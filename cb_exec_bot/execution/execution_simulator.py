from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .fee_model import estimate_fee_cost
from .order_state import OrderStatus


@dataclass
class SimulatedWorkingOrder:
    client_order_id: str
    product_id: str
    side: str
    order_type: str
    price: Decimal
    quote_size: Decimal
    base_size: Decimal = Decimal("0")
    status: str = OrderStatus.NEW
    filled_base: Decimal = Decimal("0")
    filled_quote: Decimal = Decimal("0")
    age_ticks: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


class EventDrivenExecutionSimulator:
    def __init__(
        self,
        *,
        tick_size: Decimal = Decimal("0.01"),
        base_increment: Decimal = Decimal("0.00000001"),
        max_order_age_ticks: int = 12,
        latency_ticks: int = 1,
    ) -> None:
        self.tick_size = tick_size
        self.base_increment = base_increment
        self.max_order_age_ticks = max_order_age_ticks
        self.latency_ticks = latency_ticks
        self.orders: dict[str, SimulatedWorkingOrder] = {}

    def submit(self, order: SimulatedWorkingOrder) -> dict[str, Any]:
        order.price = quantize_to_tick(order.price, self.tick_size)
        self.orders[order.client_order_id] = order
        return {"status": "accepted", "client_order_id": order.client_order_id, "price": str(order.price)}

    def cancel_replace(self, client_order_id: str, *, new_price: Decimal | None = None, new_quote_size: Decimal | None = None) -> dict[str, Any]:
        order = self.orders.get(client_order_id)
        if order is None or order.status in {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.EXPIRED}:
            return {"status": "rejected", "reason": "order_not_replaceable"}
        if new_price is not None:
            order.price = quantize_to_tick(new_price, self.tick_size)
        if new_quote_size is not None:
            order.quote_size = new_quote_size
        order.age_ticks = 0
        order.metadata["cancel_replace_count"] = int(order.metadata.get("cancel_replace_count", 0)) + 1
        return {"status": "replaced", "client_order_id": client_order_id, "price": str(order.price)}

    def on_book_tick(self, *, bid: Decimal, ask: Decimal, bid_depth_usd: Decimal, ask_depth_usd: Decimal) -> list[dict[str, Any]]:
        fills: list[dict[str, Any]] = []
        for order in list(self.orders.values()):
            if order.status in {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.EXPIRED}:
                continue
            order.age_ticks += 1
            if order.age_ticks <= self.latency_ticks:
                continue
            if order.age_ticks > self.max_order_age_ticks:
                order.status = OrderStatus.EXPIRED
                fills.append({"client_order_id": order.client_order_id, "status": OrderStatus.EXPIRED})
                continue
            crossed = (order.side == "BUY" and order.price >= ask) or (order.side == "SELL" and order.price <= bid)
            if not crossed and order.order_type in {"limit", "post_only"}:
                continue
            depth = ask_depth_usd if order.side == "BUY" else bid_depth_usd
            fill_fraction = min(Decimal("1"), max(Decimal("0.10"), depth / max(order.quote_size, Decimal("1"))))
            fill_quote = order.quote_size * fill_fraction
            fill_price = ask if order.side == "BUY" else bid
            order.filled_quote += fill_quote
            order.filled_base += fill_quote / fill_price if fill_price > 0 else Decimal("0")
            order.status = OrderStatus.FILLED if fill_fraction >= Decimal("1") else OrderStatus.PARTIALLY_FILLED
            fills.append(
                {
                    "client_order_id": order.client_order_id,
                    "status": order.status,
                    "fill_price": str(fill_price),
                    "fill_fraction": str(fill_fraction),
                    "fee_cost": str(estimate_fee_cost(fill_quote, liquidity="maker" if order.order_type == "post_only" else "taker")),
                    "missed_fill": False,
                    "time_to_fill_ticks": order.age_ticks,
                }
            )
        return fills

    def stale_pending_orders(self) -> list[dict[str, Any]]:
        return [
            {
                "client_order_id": order.client_order_id,
                "product_id": order.product_id,
                "age_ticks": order.age_ticks,
                "status": order.status,
            }
            for order in self.orders.values()
            if order.status in {OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED}
            and order.age_ticks > self.max_order_age_ticks
        ]


def quantize_to_tick(price: Decimal, tick_size: Decimal) -> Decimal:
    if tick_size <= 0:
        return price
    return (price / tick_size).to_integral_value() * tick_size
