from pydantic import BaseModel, Field

from app.agent.state import AgentConfig, Benchmark, Decision, EquityPoint, Market, Portfolio, Side, Trade


class PerpPositionOut(BaseModel):
    """A perp position valued at the last mark price. Not a subclass of
    PerpPosition: the computed fields would shadow its methods."""

    symbol: str
    side: Side
    size: float
    entry_price: float
    leverage: float
    margin: float
    liquidation_price: float
    opened_at: str
    funding_paid: float
    stop: float | None = None
    target: float | None = None
    trail: float | None = None
    mark_price: float
    unrealized_pnl: float
    roe: float  # return on the margin, percent
    equity: float


class StatusOut(BaseModel):
    mode: str
    market: Market
    config: AgentConfig
    portfolio: Portfolio
    equity: float
    last_prices: dict[str, float]
    last_tick: str | None
    ticks: int
    llm_review_available: bool
    recent_decisions: list[Decision]
    perp_positions: dict[str, PerpPositionOut] = Field(default_factory=dict)
    benchmark: Benchmark | None = None


class ConfigIn(BaseModel):
    symbols: list[str] | None = None
    strategy: str | None = None
    timeframe: str | None = None
    trade_fraction: float | None = Field(None, gt=0.0, le=1.0)
    min_confidence: float | None = Field(None, ge=0.0, le=1.0)
    use_llm_review: bool | None = None
    market: Market | None = None
    leverage: float | None = Field(None, ge=1.0, le=20.0)
    allow_shorts: bool | None = None
    stop_atr: float | None = Field(None, ge=0.0, le=10.0)
    target_r: float | None = Field(None, ge=0.5, le=10.0)
    risk_per_trade: float | None = Field(None, ge=0.001, le=0.1)
    daily_loss_limit: float | None = Field(None, ge=0.0, le=0.5)
    max_entries_per_day: int | None = Field(None, ge=0, le=100)
    trailing_stop: bool | None = None
    auto: bool | None = None


class StrategyOut(BaseModel):
    name: str
    description: str
    min_candles: int


class TradesOut(BaseModel):
    trades: list[Trade]
    total: int


class SymbolStatsOut(BaseModel):
    trades: int
    wins: int
    pnl: float


class PerformanceOut(BaseModel):
    """The bot's record so far: closed trades and the equity curve."""

    closed: int
    wins: int
    losses: int
    win_rate: float | None
    total_pnl: float
    avg_win: float | None
    avg_loss: float | None
    profit_factor: float | None
    avg_r: float | None
    best: float | None
    worst: float | None
    streak: int
    max_drawdown: float
    by_symbol: dict[str, SymbolStatsOut]
    starting_equity: float
    equity: list[EquityPoint]


class BacktestRow(BaseModel):
    strategy: str
    description: str
    total_return: float
    trades: int
    win_rate: float | None
    avg_r: float | None
    profit_factor: float | None
    max_drawdown: float
    equity: list[float]  # thinned out, for a small chart


class BacktestOut(BaseModel):
    symbol: str
    timeframe: str
    candles: int
    start: int  # open time (ms) of the first and last candle traded
    end: int
    hold_return: float
    market: Market
    stop_atr: float
    target_r: float
    trailing_stop: bool
    fee: float
    rows: list[BacktestRow]  # best return first
