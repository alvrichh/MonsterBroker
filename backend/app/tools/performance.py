"""How the bot is doing, from its closed trades and its equity curve.
Plain numbers in, plain numbers out."""

from __future__ import annotations

from dataclasses import dataclass, field


def max_drawdown(equity: list[float]) -> float:
    """The deepest fall from a previous high, as a fraction (0.12 = -12%)."""
    peak, worst = 0.0, 0.0
    for value in equity:
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, (peak - value) / peak)
    return worst


@dataclass(slots=True, frozen=True)
class ClosedTrade:
    symbol: str
    pnl: float
    r: float | None = None


@dataclass(slots=True)
class SymbolStats:
    trades: int = 0
    wins: int = 0
    pnl: float = 0.0


@dataclass(slots=True)
class Performance:
    closed: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float | None = None
    total_pnl: float = 0.0
    avg_win: float | None = None
    avg_loss: float | None = None  # negative
    profit_factor: float | None = None  # gross wins over gross losses; None with no losses
    avg_r: float | None = None  # over the trades that had a stop
    best: float | None = None
    worst: float | None = None
    streak: int = 0  # current run: +3 = three wins in a row, -2 = two losses
    max_drawdown: float = 0.0
    by_symbol: dict[str, SymbolStats] = field(default_factory=dict)


def summarize(trades: list[ClosedTrade], equity: list[float]) -> Performance:
    """`trades` oldest first. A trade at exactly zero counts as neither a win nor a loss."""
    out = Performance(max_drawdown=max_drawdown(equity))
    if not trades:
        return out
    wins = [t.pnl for t in trades if t.pnl > 0]
    losses = [t.pnl for t in trades if t.pnl < 0]
    rs = [t.r for t in trades if t.r is not None]
    out.closed, out.wins, out.losses = len(trades), len(wins), len(losses)
    out.win_rate = len(wins) / len(trades)
    out.total_pnl = sum(t.pnl for t in trades)
    out.avg_win = sum(wins) / len(wins) if wins else None
    out.avg_loss = sum(losses) / len(losses) if losses else None
    out.profit_factor = sum(wins) / -sum(losses) if losses else None
    out.avg_r = sum(rs) / len(rs) if rs else None
    out.best, out.worst = max(t.pnl for t in trades), min(t.pnl for t in trades)
    for trade in reversed(trades):
        sign = (trade.pnl > 0) - (trade.pnl < 0)
        if sign == 0 or (out.streak and (out.streak > 0) != (sign > 0)):
            break
        out.streak += sign
    for trade in trades:
        stats = out.by_symbol.setdefault(trade.symbol, SymbolStats())
        stats.trades += 1
        stats.wins += trade.pnl > 0
        stats.pnl += trade.pnl
    return out
