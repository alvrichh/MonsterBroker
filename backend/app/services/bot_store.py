"""The bot's state in the database, so it outlives the host's disk.

The agent works on a JSON file (Memory). Free hosts wipe that file on every
restart or deploy, and with it the portfolio and every trade. So each change
is mirrored into one row here, and on startup the row is copied back to the
file. A database hiccup never stops a tick: the file still has the state and
the next change tries again.
"""

from __future__ import annotations

import json

from app.agent.agent import TradingAgent
from app.db.database import session_factory
from app.db.models import BotState
from app.utils.helpers import utc_now
from app.utils.logger import get_logger

log = get_logger(__name__)

KEY = "paper"


async def restore(agent: TradingAgent) -> bool:
    """Copy the saved row over the working file. True when there was one."""
    try:
        async with session_factory()() as session:
            row = await session.get(BotState, KEY)
    except Exception as error:  # the bot must start even if the database doesn't answer
        log.warning("bot state not restored: %s", error)
        return False
    if row is None:
        return False
    try:
        restored = agent.memory.restore(json.loads(row.data))
    except ValueError:
        restored = False
    if not restored:
        log.warning("saved bot state is from an older shape; starting fresh")
    return restored


async def backup(agent: TradingAgent) -> None:
    """Mirror the working file into the database if it changed."""
    if not agent.memory.dirty:
        return
    data = json.dumps(agent.memory.load().model_dump(mode="json"))
    try:
        async with session_factory()() as session:
            row = await session.get(BotState, KEY)
            if row is None:
                session.add(BotState(key=KEY, data=data, updated_at=utc_now()))
            else:
                row.data, row.updated_at = data, utc_now()
            await session.commit()
        agent.memory.dirty = False
    except Exception as error:
        log.warning("bot state not saved to the database: %s", error)
