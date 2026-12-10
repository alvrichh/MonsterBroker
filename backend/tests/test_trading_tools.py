"""Exits, sizing, risk limits and the Time Machine: the pure tools first, then
the agent using them, then the route. Ported from day-trader-skill's tools
to crypto; the numbers here are made up so each one can be checked by hand."""

import pytest

from app.agent.agent import TradingAgent
from app.agent.executor import PaperExecutor
from app.agent.memory import Memory
from app.agent.state import AgentConfig, AgentState, Market, Portfolio
from app.services.exchange import Candle
from app.services.timemachine import TimeMachineError, run_time_machine
from app.strategies import get_strategy
from app.tools.exits import atr, exit_hit, plan_exit
from app.tools.risk import EntryCheck, check_entry
from app.tools.sizing import units_for_risk
from app.tools.timemachine import PastEntry, build_pool, history_replay, simulate, slots_of, verdict

# ------------------------------------------------------------------ exits


def test_atr_is_the_average_true_range():
    highs, lows, closes = [11, 12, 13, 14], [9, 10, 11, 12], [10, 11, 12, 13]
    assert atr(highs, lows, closes, period=3) == pytest.approx(2.0)
    assert atr(highs, lows, closes, period=4) is None  # needs period + 1 bars


def test_atr_counts_gaps():
    # the second bar gaps up: its true range runs from the previous close
    assert atr([10, 20], [9, 19], [10, 20], period=1) == pytest.approx(10.0)


def test_plan_exit_long_and_short():
    long = plan_exit(True, entry=100.0, atr_value=2.0, stop_atr=1.5, target_r=2.0)
    assert (long.stop, long.target, long.risk, long.r_target) == (97.0, 106.0, 3.0, 2.0)
    short = plan_exit(False, entry=100.0, atr_value=2.0, stop_atr=1.5, target_r=2.0)
    assert (short.stop, short.target) == (103.0, 94.0)
    assert plan_exit(True, 100.0, 0.0, 1.5, 2.0) is None
    assert plan_exit(False, 10.0, 2.0, 1.0, 5.0) is None  # target below zero


def test_a_bar_through_both_counts_as_the_stop():
    assert exit_hit(True, low=95, high=110, stop=97, target=106) == "stop"
    assert exit_hit(True, low=98, high=110, stop=97, target=106) == "target"
    assert exit_hit(False, low=90, high=104, stop=103, target=94) == "stop"
    assert exit_hit(False, low=93, high=101, stop=103, target=94) == "target"
    assert exit_hit(True, low=98, high=105, stop=97, target=106) is None


# ----------------------------------------------------------------- sizing


def test_units_for_risk_and_the_cash_cap():
    # lose at most 10 with 2 of risk a unit: 5 units, if the cash allows
    assert units_for_risk(10, 2, price=100, budget_cap=1000) == 5
    assert units_for_risk(10, 2, price=100, budget_cap=300) == 3  # the cash cap wins
    assert units_for_risk(10, 2, price=100, budget_cap=100, leverage=5) == 5  # margin 100 at 5x = 500 notional
    assert units_for_risk(0, 2, price=100, budget_cap=100) == 0


# ------------------------------------------------------------------- risk


def test_check_entry_passes_and_blocks():
    ok = EntryCheck(equity=1000, loss_at_stop=10, max_loss=10)
    assert check_entry(ok) == []
    assert check_entry(EntryCheck(equity=1000, loss_at_stop=15, max_loss=10))[0].startswith("pérdida en el stop")
    assert "pérdida diaria" in check_entry(EntryCheck(equity=940, loss_at_stop=None, max_loss=None,
                                                      day_start_equity=1000, daily_loss_limit=0.05))[0]
    assert check_entry(EntryCheck(equity=960, loss_at_stop=None, max_loss=None,
                                  day_start_equity=1000, daily_loss_limit=0.05)) == []
    assert "entradas por día" in check_entry(EntryCheck(equity=1000, loss_at_stop=None, max_loss=None,
                                                         entries_today=3, max_entries_per_day=3))[0]
    beyond = EntryCheck(equity=1000, loss_at_stop=None, max_loss=None, stop=60, liquidation=67, long=True)
    assert "liquidación" in check_entry(beyond)[0]


# ----------------------------------------------------------- time machine


def pool_of(bar):
    return [[bar] * 10 for _ in range(24)]


def test_simulate_every_replay_rises_to_the_target():
    sim = simulate(pool_of((1.0, 1.02, 1.0, 1.01)), 0, entry=100, stop=98, target=104, horizon=10, replays=500)
    assert (sim.p_target, sim.p_stop, sim.p_neither, sim.p_green) == (1.0, 0.0, 0.0, 1.0)
    assert sim.avg_r == pytest.approx(2.0) and sim.r_at_target == 2.0
    assert len(sim.bands) == 11 and sim.bands[0] == [100] * 5


def test_simulate_every_replay_falls_to_the_stop_and_shorts_mirror_it():
    falling = pool_of((1.0, 1.0, 0.98, 0.99))
    assert simulate(falling, 0, 100, 98, 104, horizon=10, replays=500).p_stop == 1.0
    assert simulate(falling, 0, 100, 102, 96, horizon=10, long=False, replays=500).p_target == 1.0


def test_simulate_is_repeatable_with_the_seed():
    mixed = [[(1.0, 1.01, 0.99, 1.005), (1.0, 1.01, 0.99, 0.995), (1.0, 1.0, 0.97, 0.98)] for _ in range(24)]
    a = simulate(mixed, 5, 100, 97, 103, horizon=24, replays=2000, seed=7)
    b = simulate(mixed, 5, 100, 97, 103, horizon=24, replays=2000, seed=7)
    assert (a.p_target, a.p_stop, a.median_close) == (b.p_target, b.p_stop, b.median_close)
    assert a.p_target + a.p_stop + a.p_neither == pytest.approx(1.0)


def test_simulate_refuses_a_backwards_plan():
    with pytest.raises(ValueError):
        simulate(pool_of((1, 1, 1, 1)), 0, entry=100, stop=101, target=104, horizon=5)


def test_slots_follow_the_utc_day():
    hour = 3_600_000
    slots, per_day = slots_of([0, hour, 23 * hour, 24 * hour], hour)
    assert per_day == 24 and slots == [0, 1, 23, 0]
    assert slots_of([0, 86_400_000], 86_400_000) == ([0, 0], 1)
    pool = build_pool([1, 1], [1, 2], [1, 1], [1, 2], [0, 1], 2)
    assert pool == [[], [(1.0, 2.0, 1.0, 2.0)]]


def test_history_replay_one_trade_at_a_time():
    closes = [100, 101, 102, 103, 104, 105, 104, 103, 102, 101]
    highs = [c + 0.5 for c in closes]
    lows = [c - 0.5 for c in closes]
    entries = [PastEntry(0, True, 99, 102.5),  # target on bar 2
               PastEntry(1, True, 99, 110),  # skipped: the first is still open on bar 1
               PastEntry(4, True, 102.6, 110)]  # stop on bar 8 (low 101.5)
    h = history_replay(highs, lows, closes, entries, horizon=4)
    assert (h.fired, h.target, h.stop, h.neither) == (2, 1, 1, 0)


def test_verdict_weighs_the_targets_r():
    from app.tools.timemachine import Simulation

    def sim(pt, ps, r=1.0, avg=0.0):
        return Simulation(replays=1, seed=19, horizon=1, p_target=pt, p_stop=ps, p_neither=1 - pt - ps, p_green=0,
                          median_close=0, p5_close=0, p95_close=0, avg_r=avg, r_at_target=r)

    assert verdict(sim(0.30, 0.28)).code == "coin_flip"
    assert verdict(sim(0.25, 0.50, r=2.0)).code == "break_even"  # needs 33%, got 33%
    assert verdict(sim(0.40, 0.30)).code == "leans_target"
    assert verdict(sim(0.10, 0.60)).code == "strong_stop"
    assert verdict(sim(0.0, 0.0)).code == "no_decision"
    assert verdict(sim(0.20, 0.15)).many_neither
    assert verdict(sim(0.40, 0.30, avg=-0.1)).avg_r_disagrees


def wavy_candles(n=300, hour=3_600_000):
    out = []
    for i in range(n):
        c = 100 + 5 * ((i % 24) / 24) + (i % 7) * 0.3
        out.append(Candle(time=i * hour, open=c - 0.2, high=c + 1, low=c - 1, close=c, volume=1.0))
    return out


def test_run_time_machine_end_to_end():
    out = run_time_machine(wavy_candles(), get_strategy("sma_cross"), "BTC/USDT", True, "1h", stop_atr=2.0,
                           target_r=2.0, horizon=24, replays=2000, seed=19)
    assert out.plan.stop < out.plan.entry < out.plan.target
    assert out.plan.r_at_target == pytest.approx(2.0)
    assert out.p_target + out.p_stop + out.p_neither == pytest.approx(1.0)
    assert out.pool_candles == 299 and len(out.bands) == 25
    assert out.verdict.code in {"coin_flip", "break_even", "leans_target", "leans_stop", "strong_target",
                                "strong_stop", "no_decision"}
    with pytest.raises(TimeMachineError):
        run_time_machine(wavy_candles(50), get_strategy("sma_cross"), "BTC/USDT", True, "1h", 2.0, 2.0, 24, 1000, 19)


# ------------------------------------------------------------- the agent


class RangedMarket:
    """Candles one unit either side of the close, one hour apart."""

    def __init__(self, closes):
        self.closes = closes

    async def ohlcv(self, symbol, timeframe="1h", limit=100):
        return [Candle(time=i, open=c, high=c + 1, low=c - 1, close=c, volume=1.0) for i, c in enumerate(self.closes)]


GOLDEN = [100.0] * 29 + [101.0]


def agent_with(tmp_path, market, **config):
    settings = {"symbols": ["BTC/USDT"], "strategy": "sma_cross", "use_llm_review": False, **config}
    initial = AgentState(config=AgentConfig(**settings), portfolio=Portfolio(cash=1000.0))
    return TradingAgent(market, Memory(tmp_path / "state.json", initial), PaperExecutor())


@pytest.mark.asyncio
async def test_spot_entry_gets_a_stop_a_target_and_a_risk_size(tmp_path):
    market = RangedMarket(GOLDEN)
    agent = agent_with(tmp_path, market, stop_atr=1.0, target_r=2.0, risk_per_trade=0.002)
    result = await agent.tick()

    position = agent.state().portfolio.positions["BTC/USDT"]
    risk = 101.0 - position.stop
    assert position.target == pytest.approx(101.0 + 2 * risk)
    # 0.2% of 1000 = 2 lost at the stop
    assert position.amount * risk == pytest.approx(2.0)
    assert result.trades[0].value == pytest.approx(position.amount * 101.0)


@pytest.mark.asyncio
async def test_spot_stop_sells_on_the_next_candle_that_reaches_it(tmp_path):
    market = RangedMarket(GOLDEN)
    agent = agent_with(tmp_path, market, stop_atr=1.0, target_r=2.0, risk_per_trade=0.002)
    await agent.tick()
    stop = agent.state().portfolio.positions["BTC/USDT"].stop

    market.closes = GOLDEN + [stop - 0.5]  # its low (close - 1) goes through the stop
    result = await agent.tick()
    sale = result.trades[0]
    assert sale.side == "sell" and sale.price == pytest.approx(stop) and "stop" in sale.reason
    assert "BTC/USDT" not in agent.state().portfolio.positions


@pytest.mark.asyncio
async def test_same_candle_ticks_do_not_trigger_on_its_earlier_range(tmp_path):
    market = RangedMarket(GOLDEN)
    agent = agent_with(tmp_path, market, stop_atr=0.5, target_r=2.0, risk_per_trade=0.002)
    await agent.tick()
    # the entry candle's low (100) is below a 0.5-ATR stop, but it came before the fill
    result = await agent.tick()
    assert not [t for t in result.trades if t.side == "sell"]
    assert "BTC/USDT" in agent.state().portfolio.positions


@pytest.mark.asyncio
async def test_max_entries_per_day_blocks_the_next_buy(tmp_path):
    market = RangedMarket(GOLDEN)
    agent = agent_with(tmp_path, market, max_entries_per_day=1)
    await agent.tick()
    state = agent.state()
    del state.portfolio.positions["BTC/USDT"]  # as if it had been sold
    agent.memory.save(state)

    result = await agent.tick()
    assert result.trades == []
    assert "máximo de 1 entradas por día" in result.decisions[0].reason


@pytest.mark.asyncio
async def test_perp_stop_closes_the_position(tmp_path):
    from tests.test_perp import FakeFutures

    class RangedFutures(FakeFutures):
        async def klines(self, symbol, interval="1h", limit=100):
            base = symbol.replace("USDT", "") + "/USDT"
            return [Candle(time=i, open=v, high=v + 1, low=v - 1, close=v, volume=1.0)
                    for i, v in enumerate(self.series[base])]

    futures = RangedFutures({"BTC/USDT": GOLDEN})
    initial = AgentState(config=AgentConfig(symbols=["BTC/USDT"], strategy="sma_cross", use_llm_review=False,
                                            market=Market.PERP, leverage=3.0, stop_atr=1.0, target_r=2.0,
                                            risk_per_trade=0.002), portfolio=Portfolio(cash=1000.0))
    agent = TradingAgent(RangedMarket(GOLDEN), Memory(tmp_path / "state.json", initial), PaperExecutor(),
                         futures=futures)
    await agent.tick()
    position = agent.state().portfolio.perp_positions["BTC/USDT"]
    assert position.stop < 101.0 < position.target

    futures.series["BTC/USDT"] = GOLDEN + [position.stop - 0.5]
    result = await agent.tick()
    closed = [t for t in result.trades if t.action == "close"]
    assert closed and closed[0].price == pytest.approx(position.stop)


# --------------------------------------------------------------- the route


def test_time_machine_route(client):
    from app.api.deps import get_market

    app = client.app

    class Market:
        async def ohlcv(self, symbol, timeframe="1h", limit=100):
            return wavy_candles()

    app.dependency_overrides[get_market] = lambda: Market()
    try:
        response = client.get("/api/bot/timemachine", params={"symbol": "BTC/USDT", "replays": 1000})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["replays"] == 1000 and body["seed"] == 19 and body["plan"]["side"] == "long"
        assert client.get("/api/bot/timemachine", params={"symbol": "nope"}).status_code == 422
    finally:
        app.dependency_overrides.pop(get_market, None)


# ------------------------------------------------------------ persistence


def test_bot_state_survives_a_wiped_disk(client, tmp_path):
    """Reset through the API, delete the working file as a redeploy would,
    and the state comes back from the database."""
    import asyncio

    from app.api import deps
    from app.services import bot_store

    agent = deps._agent
    state = agent.state()
    state.ticks, state.portfolio.cash = 7, 1234.5
    agent.memory.save(state)
    asyncio.run(bot_store.backup(agent))
    assert agent.memory.dirty is False

    agent.memory._path.unlink()
    assert agent.state().ticks == 0  # the file is gone: back to the initial state
    assert asyncio.run(bot_store.restore(agent)) is True
    assert (agent.state().ticks, agent.state().portfolio.cash) == (7, 1234.5)


# ------------------------------------------------- runner, trailing, catch-up


def test_runner_is_due_once_per_candle():
    from app.services.bot_runner import is_due

    hour = 3_600_000
    config = AgentConfig(symbols=["BTC/USDT"], timeframe="1h")
    state = AgentState(config=config, portfolio=Portfolio(cash=1000.0))
    now = 500_000 * hour + 60_000  # a minute into a candle
    assert is_due(state, now)  # never ticked

    state.last_tick = "2027-01-15T08:00:30+00:00"  # 30 s into candle 500_000
    assert not is_due(state, now)  # same candle
    assert is_due(state, now + hour)  # the next one closed
    assert not is_due(state, now + hour - 55_000)  # 5 s after the close: too early
    state.config.auto = False
    assert not is_due(state, now + hour)


def test_runner_times_are_consistent():
    from datetime import datetime

    assert int(datetime.fromisoformat("2027-01-15T08:00:30+00:00").timestamp() * 1000) // 3_600_000 == 500_000


class TimedMarket:
    """Hourly candles ending at the current hour, one unit either side of the close."""

    def __init__(self, closes):
        self.closes = closes

    def candles(self):
        import time

        hour = 3_600_000
        last = int(time.time() * 1000) // hour * hour
        first = last - (len(self.closes) - 1) * hour
        return [Candle(time=first + i * hour, open=c, high=c + 1, low=c - 1, close=c, volume=1.0)
                for i, c in enumerate(self.closes)]

    async def ohlcv(self, symbol, timeframe="1h", limit=100):
        return self.candles()


@pytest.mark.asyncio
async def test_a_stop_hit_while_asleep_is_taken_at_the_stop(tmp_path):
    market = TimedMarket(GOLDEN)
    agent = agent_with(tmp_path, market, stop_atr=1.0, target_r=2.0, risk_per_trade=0.002)
    await agent.tick()
    state = agent.state()
    position = state.portfolio.positions["BTC/USDT"]
    stop = position.stop
    # As if the bot had entered five hours ago and slept since.
    hour = 3_600_000
    position.entry_bar -= 5 * hour
    state.last_tick = "2020-01-01T00:00:00+00:00"
    agent.memory.save(state)

    # Three candles ago the price dipped through the stop, then recovered.
    market.closes = GOLDEN[:-3] + [stop - 0.5, 101.0, 101.0]
    result = await agent.tick()
    sale = result.trades[0]
    assert sale.side == "sell" and sale.price == pytest.approx(stop)
    assert sale.pnl < 0 and sale.r == pytest.approx(-1.0)


@pytest.mark.asyncio
async def test_trailing_stop_follows_the_price_up_and_never_back(tmp_path):
    market = RangedMarket(GOLDEN)
    agent = agent_with(tmp_path, market, stop_atr=2.0, target_r=10.0, risk_per_trade=0.002, trailing_stop=True)
    await agent.tick()
    first = agent.state().portfolio.positions["BTC/USDT"]
    distance = 101.0 - first.stop
    assert first.trail == pytest.approx(distance)

    market.closes = GOLDEN + [104.0]
    await agent.tick()
    raised = agent.state().portfolio.positions["BTC/USDT"].stop
    assert raised == pytest.approx(104.0 - distance)

    market.closes = GOLDEN + [104.0, 103.5]  # a small step back, low still above the stop
    await agent.tick()
    assert agent.state().portfolio.positions["BTC/USDT"].stop == pytest.approx(raised)


@pytest.mark.asyncio
async def test_equity_curve_gets_a_point_per_tick(tmp_path):
    agent = agent_with(tmp_path, RangedMarket(GOLDEN))
    await agent.tick()
    history = agent.state().equity_history
    assert len(history) == 1 and history[0].equity == pytest.approx(1000.0)
    assert history[0].benchmark == pytest.approx(1000.0)  # BTC is the benchmark and just started


# ------------------------------------------------- performance and backtest


def test_performance_summary():
    from app.tools.performance import ClosedTrade, max_drawdown, summarize

    assert max_drawdown([100, 120, 90, 130]) == pytest.approx(0.25)
    trades = [ClosedTrade("BTC/USDT", 30.0, 2.0), ClosedTrade("ETH/USDT", -10.0, -1.0),
              ClosedTrade("BTC/USDT", -10.0, -1.0), ClosedTrade("BTC/USDT", 20.0, None)]
    p = summarize(trades, [1000, 1030, 1020, 1010, 1030])
    assert (p.closed, p.wins, p.losses, p.win_rate) == (4, 2, 2, 0.5)
    assert p.total_pnl == 30.0 and p.profit_factor == pytest.approx(2.5)
    assert p.avg_r == pytest.approx(0.0) and (p.best, p.worst) == (30.0, -10.0)
    assert p.streak == 1 and p.by_symbol["BTC/USDT"].pnl == 40.0 and p.by_symbol["BTC/USDT"].wins == 2
    assert summarize([], []).closed == 0
    assert summarize([ClosedTrade("X", -1.0), ClosedTrade("X", -2.0)], []).streak == -2


class Scripted:
    """A strategy that buys and sells on the candles it is told to."""

    name, min_candles = "scripted", 16

    def __init__(self, buys=(), sells=()):
        self.buys, self.sells = set(buys), set(sells)

    def evaluate(self, symbol, closes):
        from app.strategies.base import Action, Signal

        i = len(closes) - 1
        action = Action.BUY if i in self.buys else Action.SELL if i in self.sells else Action.HOLD
        return Signal(strategy=self.name, symbol=symbol, action=action)


def flat_then(path):
    closes = [100.0] * 20 + path
    return [c + 1 for c in closes], [c - 1 for c in closes], closes


def test_backtest_takes_the_target_and_reports_r():
    from app.tools.backtest import Rules, backtest

    # ATR is 2 on these candles: stop at 98, target at 104.
    highs, lows, closes = flat_then([101.0, 102.0, 103.5, 103.0])
    rules = Rules(stop_atr=1.0, target_r=2.0, risk_per_trade=0.01, trade_fraction=1.0, fee=0.0)
    result = backtest(Scripted(buys=[19]), highs, lows, closes, rules, "BTC/USDT")
    p = result.performance
    assert (p.closed, p.wins) == (1, 1) and p.avg_r == pytest.approx(2.0)
    assert result.total_return == pytest.approx(0.02)  # 1% risked, 2R won
    assert result.hold_return == pytest.approx(103.0 / 100.0 - 1)


def test_backtest_stop_loses_one_r_and_fees_cost():
    from app.tools.backtest import Rules, backtest

    highs, lows, closes = flat_then([99.5, 98.5, 99.0])
    rules = Rules(stop_atr=1.0, target_r=2.0, risk_per_trade=0.01, trade_fraction=1.0, fee=0.0)
    free = backtest(Scripted(buys=[19]), highs, lows, closes, rules)
    assert free.total_return == pytest.approx(-0.01) and free.performance.avg_r == pytest.approx(-1.0)
    rules.fee = 0.001
    assert backtest(Scripted(buys=[19]), highs, lows, closes, rules).total_return < free.total_return


def test_backtest_opposite_signal_closes_and_shorts_flip():
    from app.tools.backtest import Rules, backtest

    highs, lows, closes = flat_then([101.0, 102.0, 101.0, 100.0, 99.0])
    rules = Rules(stop_atr=0.0, trade_fraction=0.5, fee=0.0)
    long_only = backtest(Scripted(buys=[19], sells=[21]), highs, lows, closes, rules)
    assert long_only.performance.closed == 1
    assert long_only.final_equity == pytest.approx(1000 + 5 * 2.0)  # 500 / 100 = 5 units, +2 each

    rules.allow_shorts = True
    flipped = backtest(Scripted(buys=[19], sells=[21]), highs, lows, closes, rules)
    assert flipped.performance.closed == 2  # the long, then the short closed at the end
    assert flipped.final_equity > long_only.final_equity  # the short rode 102 down to 99


def test_backtest_runs_every_real_strategy():
    from app.strategies import STRATEGIES
    from app.tools.backtest import Rules, backtest

    candles = wavy_candles(600)
    highs, lows, closes = [c.high for c in candles], [c.low for c in candles], [c.close for c in candles]
    for strategy in STRATEGIES.values():
        result = backtest(strategy, highs, lows, closes, Rules(), "BTC/USDT")
        assert len(result.equity) == result.candles > 0
        assert result.final_equity > 0


def test_performance_and_backtest_routes(client):
    from app.api.deps import get_market

    class Market:
        async def ohlcv(self, symbol, timeframe="1h", limit=100):
            return wavy_candles(700)

    empty = client.get("/api/bot/performance").json()
    assert empty["closed"] == 0 and empty["equity"] == [] and empty["starting_equity"] == 10_000

    client.app.dependency_overrides[get_market] = lambda: Market()
    try:
        response = client.get("/api/bot/backtest", params={"symbol": "BTC/USDT"})
        assert response.status_code == 200, response.text
        body = response.json()
        assert {row["strategy"] for row in body["rows"]} == {"sma_cross", "rsi_reversion", "macd_cross",
                                                             "donchian_breakout", "trend_pullback"}
        returns = [row["total_return"] for row in body["rows"]]
        assert returns == sorted(returns, reverse=True)
        assert all(len(row["equity"]) <= 120 for row in body["rows"])
        assert body["candles"] > 600 and body["stop_atr"] == 2.0
    finally:
        client.app.dependency_overrides.pop(get_market, None)
