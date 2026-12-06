"""Daily limits for the public DM bot (MET-30): per seller, and a spending cap over everyone."""
from __future__ import annotations

import logging
from collections import Counter
from datetime import date
from threading import Lock

SENDER_TURNS = 30      # conversation turns a seller gets a day
SENDER_CHECKS = 30     # /check calls (one per Instagram post review) a seller gets a day
DAILY_USD = 0.50       # reported model spend after which the bot stops calling, for the day


class Budget:
    """Counts live in memory and start again with the process. Spend is what the model reports, so
    calls already running can overshoot the cap a little."""

    def __init__(self, turns: int = SENDER_TURNS, checks: int = SENDER_CHECKS, usd: float = DAILY_USD,
                 today=date.today):
        self.limits = {"turn": turns, "check": checks}
        self.usd, self.today, self.lock = usd, today, Lock()
        self.day, self.spent, self.used = None, 0.0, Counter()

    def _roll(self) -> None:
        if self.day != self.today():
            self.day, self.spent, self.used = self.today(), 0.0, Counter()

    def take(self, kind: str, sender: str) -> bool:
        """Count one "turn" or "check" for `sender`; False when a limit is reached."""
        with self.lock:
            self._roll()
            if self.spent >= self.usd or self.used[kind, sender] >= self.limits[kind]:
                return False
            self.used[kind, sender] += 1
            return True

    def spend(self, usd) -> None:
        with self.lock:
            self._roll()
            before, self.spent = self.spent, self.spent + float(usd or 0)
            if before < self.usd <= self.spent:
                logging.getLogger(__name__).warning("daily spending cap reached: the bot stops until tomorrow")
