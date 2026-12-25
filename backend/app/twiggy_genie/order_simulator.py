"""Single-process scheduler for deterministic order lifecycle advancement."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.orm import Session

from .db import make_engine
from .orders import advance_due_orders

logger = logging.getLogger(__name__)
POLL_SECONDS = 5


async def run_order_simulator() -> None:
    while True:
        try:
            await asyncio.to_thread(_advance_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Order status simulator iteration failed")
        await asyncio.sleep(POLL_SECONDS)


def _advance_once() -> int:
    with Session(make_engine()) as db:
        return advance_due_orders(db)
