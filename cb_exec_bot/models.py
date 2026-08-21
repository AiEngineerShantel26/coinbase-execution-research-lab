from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4


Side = Literal["BUY", "SELL"]
OrderType = Literal["market", "limit"]
Direction = Literal["LONG", "SHORT", "WAIT"]
InstrumentType = Literal["SPOT", "PERP", "FUTURE"]


@dataclass(frozen=True)
class TradeSignal:
    product_id: str
    side: Side
    order_type: OrderType
    quote_size: Decimal | None = None
    base_size: Decimal | None = None
    limit_price: Decimal | None = None
    entry_price: Decimal | None = None
    take_profit: Decimal | None = None
    stop_loss: Decimal | None = None
    max_hold_hours: Decimal | None = None
    source: str = "manual"
    session: str = "crypto_24_7"
    catalyst_type: str = "manual"
    score: int = 0
    confidence: int = 0
    broker_tags: tuple[str, ...] = ()
    expected_liquidity: str = "unknown"
    suggested_limit_price: Decimal | None = None
    do_not_trade_reason: str = ""
    reason: str = ""
    direction: Direction = "LONG"
    instrument_type: InstrumentType = "SPOT"
    strategy: str = "manual"
    grade: str = ""
    expected_r: Decimal | None = None
    reward_risk: Decimal | None = None
    win_probability: Decimal | None = None
    risk_dollars: Decimal | None = None
    target_1: Decimal | None = None
    target_2: Decimal | None = None
    entry_style: str = "MARKET_NOW"
    ideal_entry: Decimal | None = None
    recommended_leverage: Decimal | None = None
    execution_status: str = ""
    block_reason: str = ""
    reasoning: tuple[str, ...] = ()
    post_only: bool = False
    client_order_id: str | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "TradeSignal":
        return cls(
            product_id=str(raw["product_id"]).upper(),
            side=str(raw["side"]).upper(),  # type: ignore[arg-type]
            order_type=str(raw["order_type"]).lower(),  # type: ignore[arg-type]
            quote_size=_optional_decimal(raw.get("quote_size")),
            base_size=_optional_decimal(raw.get("base_size")),
            limit_price=_optional_decimal(raw.get("limit_price")),
            entry_price=_optional_decimal(raw.get("entry_price")),
            take_profit=_optional_decimal(raw.get("take_profit")),
            stop_loss=_optional_decimal(raw.get("stop_loss")),
            max_hold_hours=_optional_decimal(raw.get("max_hold_hours")),
            source=str(raw.get("source", "manual")),
            session=str(raw.get("session", "crypto_24_7")),
            catalyst_type=str(raw.get("catalyst_type", "manual")),
            score=int(float(raw.get("score", 0) or 0)),
            confidence=int(float(raw.get("confidence", raw.get("score", 0)) or 0)),
            broker_tags=tuple(str(item) for item in raw.get("broker_tags", [])),
            expected_liquidity=str(raw.get("expected_liquidity", "unknown")),
            suggested_limit_price=_optional_decimal(raw.get("suggested_limit_price")),
            do_not_trade_reason=str(raw.get("do_not_trade_reason", "")),
            reason=str(raw.get("reason", "")),
            direction=str(raw.get("direction", "LONG")).upper(),  # type: ignore[arg-type]
            instrument_type=str(raw.get("instrument_type", "SPOT")).upper(),  # type: ignore[arg-type]
            strategy=str(raw.get("strategy", raw.get("source", "manual"))),
            grade=str(raw.get("grade", "")),
            expected_r=_optional_decimal(raw.get("expected_r")),
            reward_risk=_optional_decimal(raw.get("reward_risk")),
            win_probability=_optional_decimal(raw.get("win_probability")),
            risk_dollars=_optional_decimal(raw.get("risk_dollars")),
            target_1=_optional_decimal(raw.get("target_1")),
            target_2=_optional_decimal(raw.get("target_2")),
            entry_style=str(raw.get("entry_style", "MARKET_NOW")),
            ideal_entry=_optional_decimal(raw.get("ideal_entry")),
            recommended_leverage=_optional_decimal(raw.get("recommended_leverage")),
            execution_status=str(raw.get("execution_status", "")),
            block_reason=str(raw.get("block_reason", "")),
            reasoning=_text_tuple(raw.get("reasoning", [])),
            post_only=bool(raw.get("post_only", False)),
            client_order_id=raw.get("client_order_id"),
        )

    def signal_key(self) -> str:
        parts = [
            self.product_id,
            self.side,
            self.order_type,
            str(self.quote_size or ""),
            str(self.base_size or ""),
            str(self.entry_price or ""),
            str(self.take_profit or ""),
            str(self.stop_loss or ""),
            self.source,
            self.session,
            self.catalyst_type,
            self.direction,
            self.instrument_type,
            self.strategy,
            self.grade,
        ]
        return "|".join(parts)

    def to_order_payload(self) -> dict[str, Any]:
        client_order_id = self.client_order_id or f"cb-exec-bot-{uuid4()}"
        sizing = _size_payload(self.quote_size, self.base_size)

        if self.order_type == "market":
            order_configuration = {"market_market_ioc": sizing}
        elif self.order_type == "limit":
            if self.limit_price is None:
                raise ValueError("limit_price is required for limit orders")
            order_configuration = {
                "limit_limit_gtc": {
                    **sizing,
                    "limit_price": _decimal_str(self.limit_price),
                    "post_only": self.post_only,
                }
            }
        else:
            raise ValueError(f"unsupported order_type: {self.order_type}")

        return {
            "client_order_id": client_order_id,
            "product_id": self.product_id,
            "side": self.side,
            "order_configuration": order_configuration,
        }


def _optional_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def _text_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value)
    if value:
        return (str(value),)
    return ()


def _decimal_str(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _size_payload(
    quote_size: Decimal | None, base_size: Decimal | None
) -> dict[str, str]:
    if quote_size is None and base_size is None:
        raise ValueError("quote_size or base_size is required")
    if quote_size is not None and base_size is not None:
        raise ValueError("provide quote_size or base_size, not both")
    if quote_size is not None:
        return {"quote_size": _decimal_str(quote_size)}
    if base_size is not None:
        return {"base_size": _decimal_str(base_size)}
    raise AssertionError("unreachable")
