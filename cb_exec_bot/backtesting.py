from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import csv
from collections import defaultdict
from itertools import product
import json
from pathlib import Path
from typing import Any
import urllib.request
from urllib.parse import quote, urlencode

from .coinbase_client import CoinbaseMarketDataClient
from .config import BotConfig
from .models import TradeSignal


@dataclass(frozen=True)
class Candle:
    product_id: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal = Decimal("0")


@dataclass(frozen=True)
class BacktestTrade:
    product_id: str
    side: str
    source: str
    session: str
    catalyst_type: str
    entry_time: str
    entry_price: Decimal
    exit_time: str
    exit_price: Decimal
    quote_size: Decimal
    base_size: Decimal
    pnl: Decimal
    gross_pnl: Decimal
    entry_cost: Decimal
    exit_cost: Decimal
    total_cost: Decimal
    net_pnl: Decimal
    return_pct: Decimal
    net_return_pct: Decimal
    exit_reason: str
    signal_key: str


@dataclass(frozen=True)
class CostModel:
    maker_fee_bps: Decimal = Decimal("0")
    taker_fee_bps: Decimal = Decimal("0")
    spread_bps: Decimal = Decimal("0")
    slippage_bps: Decimal = Decimal("0")
    fee_mode: str = "taker"
    name: str = "zero_cost"

    def fee_bps(self) -> Decimal:
        if self.fee_mode == "maker":
            return self.maker_fee_bps
        return self.taker_fee_bps

    def side_cost_bps(self) -> Decimal:
        return self.fee_bps() + (self.spread_bps / Decimal("2")) + self.slippage_bps


@dataclass(frozen=True)
class PortfolioRules:
    max_concurrent_positions: int | None = None
    max_quote_exposure: Decimal | None = None
    max_one_open_trade_per_product: bool = True
    cooldown_hours: Decimal = Decimal("0")


@dataclass(frozen=True)
class GraduationRules:
    minimum_trades: int = 30
    minimum_positive_products: int = 4
    max_drawdown_pct: Decimal = Decimal("8")
    net_profit_factor: Decimal = Decimal("1.35")
    oos_net_pnl_positive: bool = True
    oos_profit_factor: Decimal = Decimal("1.2")
    max_single_asset_contribution_pct: Decimal = Decimal("40")


ZERO_COST_MODEL = CostModel()


def load_signals(path: str | Path) -> list[TradeSignal]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("signal file must contain a JSON array")
    return [TradeSignal.from_dict(item) for item in raw]


def load_candles_csv(path: str | Path, *, product_id: str | None = None) -> dict[str, list[Candle]]:
    rows: dict[str, list[Candle]] = {}
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"open", "high", "low", "close"}
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"candle CSV missing required columns: {', '.join(sorted(missing))}")
        for raw in reader:
            product = (
                product_id
                or raw.get("product_id")
                or raw.get("product")
                or raw.get("symbol")
                or ""
            ).upper()
            if not product:
                raise ValueError("candle CSV needs product_id/product/symbol column or --product")
            timestamp_value = raw.get("timestamp") or raw.get("time") or raw.get("date")
            if not timestamp_value:
                raise ValueError("candle CSV needs timestamp/time/date column")
            candle = Candle(
                product_id=product,
                timestamp=parse_time(timestamp_value),
                open=Decimal(str(raw["open"])),
                high=Decimal(str(raw["high"])),
                low=Decimal(str(raw["low"])),
                close=Decimal(str(raw["close"])),
                volume=Decimal(str(raw.get("volume") or "0")),
            )
            rows.setdefault(product, []).append(candle)
    for product_rows in rows.values():
        product_rows.sort(key=lambda candle: candle.timestamp)
    return rows


def fetch_coinbase_candles(
    *,
    product_id: str,
    start: str,
    end: str,
    granularity: int,
    output_path: str | Path,
) -> list[Candle]:
    product = product_id.upper()
    query = urlencode(
        {
            "start": parse_time(start).isoformat(),
            "end": parse_time(end).isoformat(),
            "granularity": str(granularity),
        }
    )
    url = f"https://api.exchange.coinbase.com/products/{quote(product, safe='')}/candles?{query}"
    request = urllib.request.Request(url, headers={"User-Agent": "cb-exec-bot/0.1"})
    with urllib.request.urlopen(request, timeout=20) as response:
        raw_rows = json.loads(response.read().decode("utf-8"))
    candles = [
        Candle(
            product_id=product,
            timestamp=datetime.fromtimestamp(int(row[0]), timezone.utc),
            low=Decimal(str(row[1])),
            high=Decimal(str(row[2])),
            open=Decimal(str(row[3])),
            close=Decimal(str(row[4])),
            volume=Decimal(str(row[5])),
        )
        for row in raw_rows
    ]
    candles.sort(key=lambda candle: candle.timestamp)
    write_candles_csv(candles, output_path)
    return candles


def baseline_signals_from_candles(
    *,
    candles: dict[str, list[Candle]],
    quote_size: Decimal,
    source: str = "candle_universe",
) -> list[TradeSignal]:
    return [
        TradeSignal(
            product_id=product_id,
            side="BUY",
            order_type="market",
            quote_size=quote_size,
            source=source,
            session="crypto_24_7",
            catalyst_type="universe_sweep",
            reason="Synthetic signal generated from loaded candle universe for backtesting only.",
        )
        for product_id in sorted(candles)
        if candles[product_id]
    ]


def write_candles_csv(candles: list[Candle], output_path: str | Path) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["timestamp", "product_id", "open", "high", "low", "close", "volume"],
        )
        writer.writeheader()
        for candle in candles:
            writer.writerow(
                {
                    "timestamp": candle.timestamp.isoformat(),
                    "product_id": candle.product_id,
                    "open": str(candle.open),
                    "high": str(candle.high),
                    "low": str(candle.low),
                    "close": str(candle.close),
                    "volume": str(candle.volume),
                }
            )


def run_backtest(
    *,
    config: BotConfig,
    signals: list[TradeSignal],
    candles: dict[str, list[Candle]],
    cost_model: CostModel | None = None,
    portfolio_rules: PortfolioRules | None = None,
) -> dict[str, Any]:
    active_cost_model = cost_model or ZERO_COST_MODEL
    trades: list[BacktestTrade] = []
    skipped: list[dict[str, str]] = []

    for signal in signals:
        if signal.side != "BUY" and signal.direction != "SHORT":
            skipped.append(
                {
                    "product_id": signal.product_id,
                    "reason": "only_long_buy_or_directional_short_signals_are_supported",
                }
            )
            continue
        product_candles = candles.get(signal.product_id, [])
        if not product_candles:
            skipped.append({"product_id": signal.product_id, "reason": "no_candles"})
            continue
        trade = simulate_signal(
            config=config,
            signal=signal,
            candles=product_candles,
            cost_model=active_cost_model,
        )
        if trade is None:
            skipped.append(
                {
                    "product_id": signal.product_id,
                    "reason": "entry_price_not_reached",
                    "entry_price": str(signal.entry_price or ""),
                }
            )
            continue
        trades.append(trade)

    portfolio_rejections: list[dict[str, Any]] = []
    if portfolio_rules is not None:
        trades, portfolio_rejections = apply_portfolio_rules(trades, portfolio_rules)
    summary = summarize_trades(trades, skipped)
    return {
        "summary": summary,
        "cost_model": cost_model_to_dict(active_cost_model),
        "portfolio_rules": portfolio_rules_to_dict(portfolio_rules),
        "classification": classify_summary(summary, asset_leaderboard(trades)),
        "asset_leaderboard": asset_leaderboard(trades),
        "trades": [trade_to_dict(trade) for trade in trades],
        "skipped": skipped,
        "portfolio_rejections": portfolio_rejections,
    }


def run_parameter_sweep(
    *,
    config: BotConfig,
    signals: list[TradeSignal],
    candles: dict[str, list[Candle]],
    entry_pcts: list[Decimal],
    take_profit_pcts: list[Decimal],
    stop_loss_pcts: list[Decimal],
    max_hold_hours: list[Decimal],
    anchor: str = "first_open",
    top: int = 20,
    cost_model: CostModel | None = None,
    portfolio_rules: PortfolioRules | None = None,
) -> dict[str, Any]:
    active_cost_model = cost_model or ZERO_COST_MODEL
    if anchor not in {"first_open", "signal_entry"}:
        raise ValueError("anchor must be first_open or signal_entry")
    combinations = list(product(entry_pcts, take_profit_pcts, stop_loss_pcts, max_hold_hours))
    results = []
    for entry_pct, take_profit_pct, stop_loss_pct, max_hold in combinations:
        swept_signals = [
            build_sweep_signal(
                signal=signal,
                candles=candles.get(signal.product_id, []),
                entry_pct=entry_pct,
                take_profit_pct=take_profit_pct,
                stop_loss_pct=stop_loss_pct,
                max_hold=max_hold,
                anchor=anchor,
            )
            for signal in signals
        ]
        report = run_backtest(
            config=config,
            signals=swept_signals,
            candles=candles,
            cost_model=active_cost_model,
            portfolio_rules=portfolio_rules,
        )
        row = {
            "params": {
                "entry_pullback_pct": decimal_str(entry_pct),
                "take_profit_pct": decimal_str(take_profit_pct),
                "stop_loss_pct": decimal_str(stop_loss_pct),
                "max_hold_hours": decimal_str(max_hold),
                "anchor": anchor,
            },
            "summary": report["summary"],
            "classification": report["classification"],
            "asset_leaderboard": report["asset_leaderboard"],
            "trades": report["trades"],
            "skipped": report["skipped"],
            "portfolio_rejections": report["portfolio_rejections"],
        }
        results.append(row)

    ranked = sorted(results, key=sweep_sort_key, reverse=True)
    all_results = [
        {
            "rank": index + 1,
            "params": row["params"],
            "summary": row["summary"],
        }
        for index, row in enumerate(ranked)
    ]
    top_results = [
        {
            "rank": index + 1,
            **row,
        }
        for index, row in enumerate(ranked[:top])
    ]
    return {
        "sweep": {
            "anchor": anchor,
            "combination_count": len(combinations),
            "top": top,
            "cost_model": cost_model_to_dict(active_cost_model),
            "portfolio_rules": portfolio_rules_to_dict(portfolio_rules),
            "entry_pcts": [decimal_str(value) for value in entry_pcts],
            "take_profit_pcts": [decimal_str(value) for value in take_profit_pcts],
            "stop_loss_pcts": [decimal_str(value) for value in stop_loss_pcts],
            "max_hold_hours": [decimal_str(value) for value in max_hold_hours],
            "sort": "net_pnl, trade_count, win_rate",
        },
        "top_results": top_results,
        "all_results": all_results,
    }


def run_train_oos_validation(
    *,
    config: BotConfig,
    signals: list[TradeSignal],
    candles: dict[str, list[Candle]],
    entry_pcts: list[Decimal],
    take_profit_pcts: list[Decimal],
    stop_loss_pcts: list[Decimal],
    max_hold_hours: list[Decimal],
    train_ratio: Decimal = Decimal("0.6"),
    anchor: str = "first_open",
    top: int = 20,
    cost_model: CostModel | None = None,
    portfolio_rules: PortfolioRules | None = None,
) -> dict[str, Any]:
    train_candles = slice_candles(candles, Decimal("0"), train_ratio)
    oos_candles = slice_candles(candles, train_ratio, Decimal("1"))
    train_report = run_parameter_sweep(
        config=config,
        signals=signals,
        candles=train_candles,
        entry_pcts=entry_pcts,
        take_profit_pcts=take_profit_pcts,
        stop_loss_pcts=stop_loss_pcts,
        max_hold_hours=max_hold_hours,
        anchor=anchor,
        top=top,
        cost_model=cost_model,
        portfolio_rules=portfolio_rules,
    )
    selected = train_report["top_results"][0] if train_report["top_results"] else None
    if selected is None:
        raise ValueError("train sweep produced no result")
    oos_report = evaluate_params(
        config=config,
        signals=signals,
        candles=oos_candles,
        params=selected["params"],
        anchor=anchor,
        cost_model=cost_model,
        portfolio_rules=portfolio_rules,
    )
    return {
        "split": {
            "train_ratio": decimal_str(train_ratio),
            "oos_ratio": decimal_str(Decimal("1") - train_ratio),
            "leakage_prevention": "best params selected on train only, then evaluated on final OOS candles",
        },
        "selected_train_result": selected,
        "oos_result": oos_report,
        "classification": classify_summary(
            selected["summary"],
            selected.get("asset_leaderboard", []),
            oos_summary=oos_report["summary"],
        ),
    }


def run_walk_forward(
    *,
    config: BotConfig,
    signals: list[TradeSignal],
    candles: dict[str, list[Candle]],
    entry_pcts: list[Decimal],
    take_profit_pcts: list[Decimal],
    stop_loss_pcts: list[Decimal],
    max_hold_hours: list[Decimal],
    windows: int = 3,
    train_ratio: Decimal = Decimal("0.5"),
    anchor: str = "first_open",
    cost_model: CostModel | None = None,
    portfolio_rules: PortfolioRules | None = None,
) -> dict[str, Any]:
    if windows < 3:
        raise ValueError("walk-forward validation requires at least 3 windows")
    test_span = (Decimal("1") - train_ratio) / Decimal(windows)
    rows = []
    for index in range(windows):
        train_start = test_span * Decimal(index)
        train_end = train_start + train_ratio
        test_start = train_end
        test_end = min(Decimal("1"), test_start + test_span)
        train_candles = slice_candles(candles, train_start, train_end)
        test_candles = slice_candles(candles, test_start, test_end)
        train_report = run_parameter_sweep(
            config=config,
            signals=signals,
            candles=train_candles,
            entry_pcts=entry_pcts,
            take_profit_pcts=take_profit_pcts,
            stop_loss_pcts=stop_loss_pcts,
            max_hold_hours=max_hold_hours,
            anchor=anchor,
            top=1,
            cost_model=cost_model,
            portfolio_rules=portfolio_rules,
        )
        selected = train_report["top_results"][0]
        test_report = evaluate_params(
            config=config,
            signals=signals,
            candles=test_candles,
            params=selected["params"],
            anchor=anchor,
            cost_model=cost_model,
            portfolio_rules=portfolio_rules,
        )
        test_summary = test_report["summary"]
        test_pf = optional_decimal(test_summary.get("net_profit_factor"))
        passed = Decimal(str(test_summary["net_pnl"])) > 0 and test_pf is not None and test_pf >= Decimal("1.2")
        rows.append(
            {
                "window": index + 1,
                "train_range": [decimal_str(train_start), decimal_str(train_end)],
                "test_range": [decimal_str(test_start), decimal_str(test_end)],
                "selected_params": selected["params"],
                "train_summary": selected["summary"],
                "test_summary": test_summary,
                "passed": passed,
            }
        )
    pass_count = sum(1 for row in rows if row["passed"])
    pass_rate = Decimal(pass_count) / Decimal(windows)
    net_pnls = [Decimal(str(row["test_summary"]["net_pnl"])) for row in rows]
    return {
        "window_count": windows,
        "pass_count": pass_count,
        "pass_rate": decimal_str(pass_rate),
        "test_net_pnl_total": decimal_str(sum(net_pnls, Decimal("0"))),
        "windows": rows,
    }


def evaluate_params(
    *,
    config: BotConfig,
    signals: list[TradeSignal],
    candles: dict[str, list[Candle]],
    params: dict[str, Any],
    anchor: str,
    cost_model: CostModel | None,
    portfolio_rules: PortfolioRules | None,
) -> dict[str, Any]:
    swept_signals = [
        build_sweep_signal(
            signal=signal,
            candles=candles.get(signal.product_id, []),
            entry_pct=Decimal(str(params["entry_pullback_pct"])),
            take_profit_pct=Decimal(str(params["take_profit_pct"])),
            stop_loss_pct=Decimal(str(params["stop_loss_pct"])),
            max_hold=Decimal(str(params["max_hold_hours"])),
            anchor=anchor,
        )
        for signal in signals
    ]
    return run_backtest(
        config=config,
        signals=swept_signals,
        candles=candles,
        cost_model=cost_model,
        portfolio_rules=portfolio_rules,
    )


def slice_candles(
    candles: dict[str, list[Candle]],
    start_ratio: Decimal,
    end_ratio: Decimal,
) -> dict[str, list[Candle]]:
    sliced: dict[str, list[Candle]] = {}
    for product_id, rows in candles.items():
        if not rows:
            sliced[product_id] = []
            continue
        start = int(Decimal(len(rows)) * start_ratio)
        end = int(Decimal(len(rows)) * end_ratio)
        if end <= start:
            end = min(len(rows), start + 1)
        sliced[product_id] = rows[start:end]
    return sliced


def build_sweep_signal(
    *,
    signal: TradeSignal,
    candles: list[Candle],
    entry_pct: Decimal,
    take_profit_pct: Decimal,
    stop_loss_pct: Decimal,
    max_hold: Decimal,
    anchor: str,
) -> TradeSignal:
    anchor_price = sweep_anchor_price(signal=signal, candles=candles, anchor=anchor)
    if anchor_price is None:
        return signal
    entry = pct_price(anchor_price, -entry_pct)
    if signal.direction == "SHORT":
        take_profit = pct_price(entry, -take_profit_pct)
        stop_loss = pct_price(entry, stop_loss_pct)
    else:
        take_profit = pct_price(entry, take_profit_pct)
        stop_loss = pct_price(entry, -stop_loss_pct)
    return replace(
        signal,
        entry_price=entry,
        take_profit=take_profit,
        stop_loss=stop_loss,
        max_hold_hours=max_hold,
        source=f"{signal.source}_sweep",
        reason=(
            f"sweep entry_pullback={decimal_str(entry_pct)}%, "
            f"tp={decimal_str(take_profit_pct)}%, "
            f"sl={decimal_str(stop_loss_pct)}%, "
            f"hold={decimal_str(max_hold)}h"
        ),
    )


def sweep_anchor_price(
    *,
    signal: TradeSignal,
    candles: list[Candle],
    anchor: str,
) -> Decimal | None:
    if anchor == "signal_entry" and signal.entry_price is not None:
        return signal.entry_price
    if candles:
        return candles[0].open
    return signal.entry_price


def pct_price(value: Decimal, pct: Decimal) -> Decimal:
    return (value * (Decimal("1") + (pct / Decimal("100")))).quantize(Decimal("0.00000001"))


def sweep_sort_key(row: dict[str, Any]) -> tuple[Decimal, int, Decimal]:
    summary = row["summary"]
    return (
        Decimal(str(summary.get("net_pnl", summary["total_pnl"]))),
        int(summary["trade_count"]),
        Decimal(str(summary["win_rate"])),
    )


def simulate_signal(
    *,
    config: BotConfig,
    signal: TradeSignal,
    candles: list[Candle],
    cost_model: CostModel | None = None,
) -> BacktestTrade | None:
    active_cost_model = cost_model or ZERO_COST_MODEL
    entry_index = None
    entry_price = None
    trigger = signal.entry_price

    for index, candle in enumerate(candles):
        if trigger is None:
            entry_index = index
            entry_price = candle.open
            break
        if signal.direction == "SHORT":
            if candle.high >= trigger:
                entry_index = index
                entry_price = candle.open if candle.open >= trigger else trigger
                break
        else:
            if candle.low <= trigger:
                entry_index = index
                entry_price = candle.open if candle.open <= trigger else trigger
                break

    if entry_index is None or entry_price is None:
        return None

    quote_size = signal.quote_size
    if quote_size is None:
        if signal.base_size is None:
            raise ValueError(f"{signal.product_id} needs quote_size or base_size")
        quote_size = signal.base_size * entry_price
    quote_size = min(quote_size, config.risk.max_paper_trading_budget)
    base_size = signal.base_size or (quote_size / entry_price)
    entry_time = candles[entry_index].timestamp

    exit_price = candles[-1].close
    exit_time = candles[-1].timestamp
    exit_reason = "end_of_data"

    for candle in candles[entry_index:]:
        if signal.direction == "SHORT":
            stop_hit = signal.stop_loss is not None and candle.high >= signal.stop_loss
            target_hit = signal.take_profit is not None and candle.low <= signal.take_profit
        else:
            stop_hit = signal.stop_loss is not None and candle.low <= signal.stop_loss
            target_hit = signal.take_profit is not None and candle.high >= signal.take_profit

        if stop_hit and target_hit:
            exit_price = signal.stop_loss or candle.close
            exit_time = candle.timestamp
            exit_reason = "stop_loss_intrabar_conservative"
            break
        if stop_hit:
            exit_price = signal.stop_loss or candle.close
            exit_time = candle.timestamp
            exit_reason = "stop_loss"
            break
        if target_hit:
            exit_price = signal.take_profit or candle.close
            exit_time = candle.timestamp
            exit_reason = "take_profit"
            break
        if signal.max_hold_hours is not None:
            held_hours = Decimal(str((candle.timestamp - entry_time).total_seconds())) / Decimal("3600")
            if held_hours >= signal.max_hold_hours:
                exit_price = candle.close
                exit_time = candle.timestamp
                exit_reason = "max_hold"
                break

    if signal.direction == "SHORT":
        gross_pnl = (entry_price - exit_price) * base_size
    else:
        gross_pnl = (exit_price - entry_price) * base_size
    entry_cost, exit_cost = execution_costs(
        entry_price=entry_price,
        exit_price=exit_price,
        base_size=base_size,
        quote_size=quote_size,
        cost_model=active_cost_model,
    )
    total_cost = entry_cost + exit_cost
    net_pnl = gross_pnl - total_cost
    if signal.direction == "SHORT":
        return_pct = ((entry_price - exit_price) / entry_price) * Decimal("100")
    else:
        return_pct = ((exit_price - entry_price) / entry_price) * Decimal("100")
    net_return_pct = (net_pnl / quote_size) * Decimal("100") if quote_size else Decimal("0")
    return BacktestTrade(
        product_id=signal.product_id,
        side=signal.direction,
        source=signal.source,
        session=signal.session,
        catalyst_type=signal.catalyst_type,
        entry_time=entry_time.isoformat(),
        entry_price=entry_price,
        exit_time=exit_time.isoformat(),
        exit_price=exit_price,
        quote_size=quote_size,
        base_size=base_size,
        pnl=gross_pnl,
        gross_pnl=gross_pnl,
        entry_cost=entry_cost,
        exit_cost=exit_cost,
        total_cost=total_cost,
        net_pnl=net_pnl,
        return_pct=return_pct,
        net_return_pct=net_return_pct,
        exit_reason=exit_reason,
        signal_key=signal.signal_key(),
    )


def summarize_trades(trades: list[BacktestTrade], skipped: list[dict[str, str]]) -> dict[str, Any]:
    gross_pnl = sum((trade.gross_pnl for trade in trades), Decimal("0"))
    net_pnl = sum((trade.net_pnl for trade in trades), Decimal("0"))
    total_cost = sum((trade.total_cost for trade in trades), Decimal("0"))
    gross_wins = [trade for trade in trades if trade.gross_pnl > 0]
    gross_losses = [trade for trade in trades if trade.gross_pnl < 0]
    net_wins = [trade for trade in trades if trade.net_pnl > 0]
    net_losses = [trade for trade in trades if trade.net_pnl < 0]
    gross_profit = sum((trade.gross_pnl for trade in gross_wins), Decimal("0"))
    gross_loss = abs(sum((trade.gross_pnl for trade in gross_losses), Decimal("0")))
    net_profit = sum((trade.net_pnl for trade in net_wins), Decimal("0"))
    net_loss = abs(sum((trade.net_pnl for trade in net_losses), Decimal("0")))
    profit_factor = None if gross_loss == 0 else gross_profit / gross_loss
    net_profit_factor = None if net_loss == 0 else net_profit / net_loss
    expectancy = None if not trades else gross_pnl / Decimal(len(trades))
    net_expectancy = None if not trades else net_pnl / Decimal(len(trades))
    drawdown = max_drawdown(trades, field="net_pnl")
    quote_deployed = sum((trade.quote_size for trade in trades), Decimal("0"))
    drawdown_pct = (drawdown / quote_deployed * Decimal("100")) if quote_deployed else Decimal("0")
    positive_products = len({trade.product_id for trade in trades if trade.net_pnl > 0})
    contribution = max_single_asset_contribution_pct(trades)
    return {
        "trade_count": len(trades),
        "skipped_count": len(skipped),
        "total_pnl": decimal_str(gross_pnl),
        "gross_pnl": decimal_str(gross_pnl),
        "net_pnl": decimal_str(net_pnl),
        "total_cost": decimal_str(total_cost),
        "win_rate": decimal_str(Decimal(len(gross_wins)) / Decimal(len(trades))) if trades else "0",
        "net_win_rate": decimal_str(Decimal(len(net_wins)) / Decimal(len(trades))) if trades else "0",
        "gross_profit": decimal_str(gross_profit),
        "gross_loss": decimal_str(gross_loss),
        "net_profit": decimal_str(net_profit),
        "net_loss": decimal_str(net_loss),
        "profit_factor": decimal_str(profit_factor) if profit_factor is not None else None,
        "net_profit_factor": decimal_str(net_profit_factor) if net_profit_factor is not None else None,
        "expectancy_per_trade": decimal_str(expectancy) if expectancy is not None else None,
        "net_expectancy_per_trade": decimal_str(net_expectancy) if net_expectancy is not None else None,
        "max_drawdown": decimal_str(drawdown),
        "max_drawdown_pct": decimal_str(drawdown_pct),
        "positive_product_count": positive_products,
        "max_single_asset_contribution_pct": decimal_str(contribution),
    }


def execution_costs(
    *,
    entry_price: Decimal,
    exit_price: Decimal,
    base_size: Decimal,
    quote_size: Decimal,
    cost_model: CostModel,
) -> tuple[Decimal, Decimal]:
    side_cost_bps = cost_model.side_cost_bps()
    entry_notional = quote_size
    exit_notional = exit_price * base_size
    entry_cost = entry_notional * side_cost_bps / Decimal("10000")
    exit_cost = exit_notional * side_cost_bps / Decimal("10000")
    return entry_cost, exit_cost


def max_drawdown(trades: list[BacktestTrade], *, field: str = "net_pnl") -> Decimal:
    equity = Decimal("0")
    peak = Decimal("0")
    worst = Decimal("0")
    for trade in sorted(trades, key=lambda item: item.exit_time):
        equity += getattr(trade, field)
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return worst


def max_single_asset_contribution_pct(trades: list[BacktestTrade]) -> Decimal:
    by_product: dict[str, Decimal] = defaultdict(Decimal)
    for trade in trades:
        by_product[trade.product_id] += trade.net_pnl
    positive_total = sum((value for value in by_product.values() if value > 0), Decimal("0"))
    if positive_total <= 0:
        return Decimal("0")
    largest = max((value for value in by_product.values() if value > 0), default=Decimal("0"))
    return (largest / positive_total) * Decimal("100")


def asset_leaderboard(trades: list[BacktestTrade]) -> list[dict[str, Any]]:
    rows = []
    grouped: dict[str, list[BacktestTrade]] = defaultdict(list)
    for trade in trades:
        grouped[trade.product_id].append(trade)
    for product_id, product_trades in sorted(grouped.items()):
        summary = summarize_trades(product_trades, [])
        rows.append(
            {
                "product_id": product_id,
                "trades": summary["trade_count"],
                "wins": sum(1 for trade in product_trades if trade.net_pnl > 0),
                "losses": sum(1 for trade in product_trades if trade.net_pnl < 0),
                "win_rate": summary["net_win_rate"],
                "gross_pnl": summary["gross_pnl"],
                "net_pnl": summary["net_pnl"],
                "profit_factor": summary["net_profit_factor"],
                "expectancy": summary["net_expectancy_per_trade"],
                "max_drawdown": summary["max_drawdown"],
                "max_drawdown_pct": summary["max_drawdown_pct"],
                "status": classify_asset(summary),
            }
        )
    return sorted(rows, key=lambda row: Decimal(str(row["net_pnl"])), reverse=True)


def classify_asset(summary: dict[str, Any]) -> str:
    trades = int(summary["trade_count"])
    net_pnl = Decimal(str(summary["net_pnl"]))
    profit_factor = optional_decimal(summary.get("net_profit_factor"))
    if trades == 0 or net_pnl <= 0:
        return "reject"
    if trades < 5:
        return "watch_only"
    if profit_factor is not None and profit_factor >= Decimal("1.35"):
        return "paper_trade_candidate"
    return "watch_only"


def classify_summary(
    summary: dict[str, Any],
    assets: list[dict[str, Any]],
    *,
    rules: GraduationRules = GraduationRules(),
    oos_summary: dict[str, Any] | None = None,
    walk_forward_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    reasons = []
    if int(summary["trade_count"]) < rules.minimum_trades:
        reasons.append("minimum_trades_not_met")
    if int(summary.get("positive_product_count", 0)) < rules.minimum_positive_products:
        reasons.append("minimum_positive_products_not_met")
    if Decimal(str(summary.get("max_drawdown_pct", "0"))) > rules.max_drawdown_pct:
        reasons.append("max_drawdown_too_high")
    net_pf = optional_decimal(summary.get("net_profit_factor"))
    if net_pf is None or net_pf < rules.net_profit_factor:
        reasons.append("net_profit_factor_below_threshold")
    if Decimal(str(summary.get("max_single_asset_contribution_pct", "0"))) > rules.max_single_asset_contribution_pct:
        reasons.append("single_asset_concentration_too_high")
    if oos_summary is not None:
        if Decimal(str(oos_summary.get("net_pnl", "0"))) <= 0:
            reasons.append("oos_net_pnl_not_positive")
        oos_pf = optional_decimal(oos_summary.get("net_profit_factor"))
        if oos_pf is None or oos_pf < rules.oos_profit_factor:
            reasons.append("oos_profit_factor_below_threshold")
    if walk_forward_summary is not None and int(walk_forward_summary.get("window_count", 0)) >= 3:
        if Decimal(str(walk_forward_summary.get("pass_rate", "0"))) < Decimal("0.67"):
            reasons.append("walk_forward_pass_rate_too_low")
    if not reasons:
        classification = "graduated_candidate"
    elif Decimal(str(summary.get("net_pnl", "0"))) > 0 and net_pf is not None and net_pf >= Decimal("1.2"):
        classification = "watch_only"
    else:
        classification = "reject"
    return {
        "classification": classification,
        "reasons": reasons,
        "rules": graduation_rules_to_dict(rules),
        "asset_status_counts": status_counts(assets),
    }


def apply_portfolio_rules(
    trades: list[BacktestTrade],
    rules: PortfolioRules,
) -> tuple[list[BacktestTrade], list[dict[str, Any]]]:
    accepted: list[BacktestTrade] = []
    rejected: list[dict[str, Any]] = []
    open_trades: list[BacktestTrade] = []
    last_exit_by_product: dict[str, datetime] = {}
    for trade in sorted(trades, key=lambda item: item.entry_time):
        entry_time = parse_time(trade.entry_time)
        open_trades = [item for item in open_trades if parse_time(item.exit_time) > entry_time]
        exposure = sum((item.quote_size for item in open_trades), Decimal("0"))
        reason = ""
        if rules.max_concurrent_positions is not None and len(open_trades) >= rules.max_concurrent_positions:
            reason = "max_concurrent_positions"
        elif rules.max_quote_exposure is not None and exposure + trade.quote_size > rules.max_quote_exposure:
            reason = "max_quote_exposure"
        elif rules.max_one_open_trade_per_product and any(item.product_id == trade.product_id for item in open_trades):
            reason = "max_one_open_trade_per_product"
        elif rules.cooldown_hours > 0 and trade.product_id in last_exit_by_product:
            elapsed_hours = Decimal(str((entry_time - last_exit_by_product[trade.product_id]).total_seconds())) / Decimal("3600")
            if elapsed_hours < rules.cooldown_hours:
                reason = "cooldown"
        if reason:
            rejected.append(
                {
                    "product_id": trade.product_id,
                    "entry_time": trade.entry_time,
                    "reason": reason,
                }
            )
            continue
        accepted.append(trade)
        open_trades.append(trade)
        last_exit_by_product[trade.product_id] = parse_time(trade.exit_time)
    return accepted, rejected


def record_forward_snapshot(
    *,
    api_url: str,
    output_path: str | Path,
    config: BotConfig,
    signals: list[TradeSignal],
    include_prices: bool = True,
) -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "recorded_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "api_url": api_url,
        "manual_signals": [forward_signal(signal) for signal in signals],
        "prices": {},
        "price_errors": {},
    }
    with urllib.request.urlopen(api_url, timeout=8) as response:
        snapshot["dashboard"] = json.loads(response.read().decode("utf-8"))

    if include_prices:
        market_data = CoinbaseMarketDataClient()
        product_ids = sorted({signal.product_id for signal in signals}.union(config.allowed_products))
        for product_id in product_ids:
            try:
                ticker = market_data.get_ticker(product_id)
                snapshot["prices"][product_id] = {
                    "price": str(ticker.price),
                    "bid": str(ticker.bid),
                    "ask": str(ticker.ask),
                    "time": ticker.time,
                }
            except Exception as exc:
                snapshot["price_errors"][product_id] = str(exc)

    append_jsonl(output_path, snapshot)
    return snapshot


def forward_signal(signal: TradeSignal) -> dict[str, Any]:
    return {
        "product_id": signal.product_id,
        "side": signal.side,
        "entry_price": str(signal.entry_price or ""),
        "take_profit": str(signal.take_profit or ""),
        "stop_loss": str(signal.stop_loss or ""),
        "max_hold_hours": str(signal.max_hold_hours or ""),
        "source": signal.source,
        "session": signal.session,
        "catalyst_type": signal.catalyst_type,
        "score": signal.score,
        "confidence": signal.confidence,
        "do_not_trade_reason": signal.do_not_trade_reason,
        "reason": signal.reason,
    }


def append_jsonl(path: str | Path, payload: dict[str, Any]) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, default=str, sort_keys=True))
        handle.write("\n")


def parse_time(value: str) -> datetime:
    text = str(value).strip()
    if text.isdigit():
        return datetime.fromtimestamp(int(text), timezone.utc)
    normalized = text.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def trade_to_dict(trade: BacktestTrade) -> dict[str, Any]:
    return {
        "product_id": trade.product_id,
        "side": trade.side,
        "source": trade.source,
        "session": trade.session,
        "catalyst_type": trade.catalyst_type,
        "entry_time": trade.entry_time,
        "entry_price": decimal_str(trade.entry_price),
        "exit_time": trade.exit_time,
        "exit_price": decimal_str(trade.exit_price),
        "quote_size": decimal_str(trade.quote_size),
        "base_size": decimal_str(trade.base_size),
        "pnl": decimal_str(trade.pnl),
        "gross_pnl": decimal_str(trade.gross_pnl),
        "entry_cost": decimal_str(trade.entry_cost),
        "exit_cost": decimal_str(trade.exit_cost),
        "total_cost": decimal_str(trade.total_cost),
        "net_pnl": decimal_str(trade.net_pnl),
        "return_pct": decimal_str(trade.return_pct),
        "net_return_pct": decimal_str(trade.net_return_pct),
        "exit_reason": trade.exit_reason,
        "signal_key": trade.signal_key,
    }


def cost_model_to_dict(cost_model: CostModel) -> dict[str, Any]:
    return {
        "name": cost_model.name,
        "maker_fee_bps": decimal_str(cost_model.maker_fee_bps),
        "taker_fee_bps": decimal_str(cost_model.taker_fee_bps),
        "spread_bps": decimal_str(cost_model.spread_bps),
        "slippage_bps": decimal_str(cost_model.slippage_bps),
        "fee_mode": cost_model.fee_mode,
        "side_cost_bps": decimal_str(cost_model.side_cost_bps()),
    }


def portfolio_rules_to_dict(rules: PortfolioRules | None) -> dict[str, Any]:
    if rules is None:
        return {
            "enabled": False,
        }
    return {
        "enabled": True,
        "max_concurrent_positions": rules.max_concurrent_positions,
        "max_quote_exposure": decimal_str(rules.max_quote_exposure) if rules.max_quote_exposure is not None else None,
        "max_one_open_trade_per_product": rules.max_one_open_trade_per_product,
        "cooldown_hours": decimal_str(rules.cooldown_hours),
    }


def graduation_rules_to_dict(rules: GraduationRules) -> dict[str, Any]:
    return {
        "minimum_trades": rules.minimum_trades,
        "minimum_positive_products": rules.minimum_positive_products,
        "max_drawdown_pct": decimal_str(rules.max_drawdown_pct),
        "net_profit_factor": decimal_str(rules.net_profit_factor),
        "oos_net_pnl_positive": rules.oos_net_pnl_positive,
        "oos_profit_factor": decimal_str(rules.oos_profit_factor),
        "max_single_asset_contribution_pct": decimal_str(rules.max_single_asset_contribution_pct),
    }


def status_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        status = str(row.get("status", "unknown"))
        counts[status] = counts.get(status, 0) + 1
    return counts


def optional_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


def decimal_str(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.00000001")).normalize(), "f")
