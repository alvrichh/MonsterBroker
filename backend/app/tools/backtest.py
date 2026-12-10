"""Backtest: run a strategy over past candles with the bot's own rules and
see what it would have done, next to just holding the coin.

The same rules as the live loop, one candle at a time: the strategy only
sees the candles up to "now" (the last `window`, like the bot), entries fill
at that candle's close, stops and targets are checked on the candles that
follow (a candle through both counts as the stop), an opposite signal closes
the position, and with shorts allowed it flips. Sizes come from the risk per
trade when stops are on, from the cash fraction when they are off.

What it leaves out: funding, liquidation and slippage. Fees are charged on
both sides. It is the past, replayed; the future owes it nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.strategies.base import Action, Strategy

from .exits import atr, exit_hit, plan_exit
from .performance import ClosedTrade, Performance, summarize
from .sizing import units_for_risk

ATR_PERIOD = 14


@dataclass(slots=True)
class Rules:
    stop_atr: float = 2.0  # 0 = no stops: only an opposite signal closes
    target_r: float = 2.0
    risk_per_trade: float = 0.01
    trade_fraction: float = 0.25
    trailing_stop: bool = False
    allow_shorts: bool = False
    leverage: float = 1.0
    fee: float = 0.001  # per side, of the notional (Binance spot taker)
    window: int = 300  # candles the strategy sees, like the bot's tick


@dataclass(slots=True)
class BacktestResult:
    candles: int  # candles traded over (after the warm-up)
    start_equity: float
    final_equity: float
    total_return: float  # fraction
    hold_return: float  # buying at the first traded candle and holding
    performance: Performance
    equity: list[float] = field(default_factory=list)  # one value per traded candle


@dataclass(slots=True)
class _Open:
    long: bool
    units: float
    entry: float
    stop: float | None
    target: float | None
    trail: float | None
    risk_quote: float | None


def backtest(strategy: Strategy, highs: list[float], lows: list[float], closes: list[float], rules: Rules,
             symbol: str = "", start_equity: float = 1000.0) -> BacktestResult:
    n = len(closes)
    warmup = min(n, max(strategy.min_candles, ATR_PERIOD + 1))
    realized = start_equity
    position: _Open | None = None
    trades: list[ClosedTrade] = []
    curve: list[float] = []

    def close(price: float) -> None:
        nonlocal realized, position
        direction = 1.0 if position.long else -1.0
        pnl = (price - position.entry) * position.units * direction - position.units * price * rules.fee
        realized += pnl
        trades.append(ClosedTrade(symbol=symbol, pnl=pnl,
                                  r=pnl / position.risk_quote if position.risk_quote else None))
        position = None

    for i in range(warmup - 1, n):
        price = closes[i]
        if position:  # it opened on an earlier candle's close: this whole candle counts
            kind = exit_hit(position.long, lows[i], highs[i], position.stop, position.target)
            if kind:
                close(position.stop if kind == "stop" else position.target)
            elif position.trail and position.stop is not None:
                position.stop = max(position.stop, price - position.trail) if position.long \
                    else min(position.stop, price + position.trail)

        start = max(0, i + 1 - rules.window)
        action = strategy.evaluate(symbol, closes[start:i + 1]).action
        if position and ((position.long and action == Action.SELL) or (not position.long and action == Action.BUY)):
            close(price)
        opens = action == Action.BUY or (action == Action.SELL and rules.allow_shorts)
        if position is None and opens and realized > 0:
            long = action == Action.BUY
            cap = realized * rules.trade_fraction
            if rules.stop_atr > 0:
                value = atr(highs[start:i + 1], lows[start:i + 1], closes[start:i + 1], ATR_PERIOD)
                plan = plan_exit(long, price, value or 0.0, rules.stop_atr, rules.target_r)
                units = units_for_risk(realized * rules.risk_per_trade, plan.risk, price, cap,
                                       rules.leverage) if plan else 0.0
                if units > 0:
                    position = _Open(long, units, price, plan.stop, plan.target,
                                     plan.risk if rules.trailing_stop else None, units * plan.risk)
            else:
                position = _Open(long, cap * rules.leverage / price, price, None, None, None, None)
            if position:
                realized -= position.units * price * rules.fee

        open_pnl = (price - position.entry) * position.units * (1.0 if position.long else -1.0) if position else 0.0
        curve.append(realized + open_pnl)

    if position:  # still open at the end: count it at the last price, fee included
        close(closes[-1])
        curve[-1] = realized
    first = closes[warmup - 1] if n else 0.0
    return BacktestResult(
        candles=len(curve), start_equity=start_equity, final_equity=realized,
        total_return=realized / start_equity - 1, hold_return=closes[-1] / first - 1 if first else 0.0,
        performance=summarize(trades, [start_equity, *curve]), equity=curve,
    )
