"""The bot ticking by itself: once per candle of its timeframe, while the
API is up and config.auto is on. Still paper; this only presses the same
button a signed-in user can.

A free host sleeps when nobody visits, so there is no loop then. On waking,
the first pass sees that candles closed since the last tick and ticks at
once; the agent then checks every candle it slept through for stops and
targets. The hourly heartbeat Action (.github/workflows/bot-heartbeat.yml)
is what wakes it when nobody else does.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime

from app.agent.agent import TradingAgent
from app.agent.state import AgentState
from app.services import bot_store
from app.services.exchange import INTERVAL_MS
from app.utils.logger import get_logger

log = get_logger(__name__)

POLL_SECONDS = 30
SETTLE_MS = 20_000  # let the exchange publish the candle that just closed


def is_due(state: AgentState, now_ms: int) -> bool:
    """A candle of the bot's timeframe has closed since the last tick."""
    interval = INTERVAL_MS.get(state.config.timeframe)
    if not state.config.auto or not interval:
        return False
    if now_ms % interval < SETTLE_MS:
        return False
    if not state.last_tick:
        return True
    try:
        last_ms = int(datetime.fromisoformat(state.last_tick).timestamp() * 1000)
    except ValueError:
        return True
    return now_ms // interval > last_ms // interval


async def run_forever(agent: TradingAgent, poll: float = POLL_SECONDS) -> None:
    log.info("bot runner started: one tick per candle while config.auto is on")
    while True:
        try:
            if is_due(agent.state(), int(time.time() * 1000)):
                result = await agent.tick()
                await bot_store.backup(agent)
                log.info("auto tick: %d decisions, %d trades, equity %.2f%s", len(result.decisions),
                         len(result.trades), result.equity, f", errors: {result.errors}" if result.errors else "")
        except asyncio.CancelledError:
            raise
        except NotImplementedError as error:  # live mode: refuse for good
            log.warning("bot runner stopped: %s", error)
            return
        except Exception:
            log.exception("auto tick failed; trying again on the next pass")
        await asyncio.sleep(poll)
