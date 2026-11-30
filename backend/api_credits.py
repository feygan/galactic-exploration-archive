"""Local estimate of credit use since the user's last OpenAI balance check."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import re
import sqlite3
import sys
from time import time

from api_credit_rates import PICO_USD, PRICE_DATE, estimate_charge
from source import ArchiveError


_ACTIVE_LEDGER = ContextVar("api_credit_ledger", default=None)
_AMOUNT = re.compile(r"-?(?:[0-9]{1,6}(?:\.[0-9]{1,2})?|\.[0-9]{1,2})")
_REJECTED_WITHOUT_USAGE = {401, 403, 404, 405, 429}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS checkpoint (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    amount INTEGER NOT NULL,
    observed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    expires_at INTEGER NOT NULL,
    status TEXT CHECK (status IN ('metered', 'unknown', 'rejected')),
    amount INTEGER CHECK (amount >= 0)
);
"""


def _display(pico_usd):
    if pico_usd is None:
        return None
    whole, fraction = divmod(abs(pico_usd), PICO_USD)
    cents_or_more = f"{fraction:012d}".rstrip("0").ljust(2, "0")
    return f"{'-' if pico_usd < 0 else ''}{whole}.{cents_or_more}"


class CreditLedger:
    def __init__(self, data_directory):
        self.path = Path(data_directory) / "api-credits.sqlite3"

    @contextmanager
    def _connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            connection.executescript(_SCHEMA)
            yield connection

    @staticmethod
    def _summary(connection=None):
        starting, spent, unknown, pending = None, 0, 0, 0
        observed_at, last_status, last_amount = None, None, None
        if connection is not None:
            saved = connection.execute("SELECT amount, observed_at FROM checkpoint").fetchone()
            if saved:
                starting, observed_at = saved
                now = int(time())
                spent, unknown, pending = connection.execute(
                    """SELECT COALESCE(SUM(amount), 0),
                              COUNT(CASE WHEN status = 'unknown' OR (status IS NULL AND expires_at <= ?) THEN 1 END),
                              COUNT(CASE WHEN status IS NULL AND expires_at > ? THEN 1 END)
                       FROM attempts""",
                    (now, now),
                ).fetchone()
                last = connection.execute(
                    """SELECT COALESCE(status, CASE WHEN expires_at <= ? THEN 'unknown' ELSE 'pending' END), amount
                       FROM attempts ORDER BY id DESC LIMIT 1""",
                    (now,),
                ).fetchone()
                if last:
                    last_status, last_amount = last
        return {
            "startingUsd": _display(starting),
            "remainingUsd": _display(starting - spent if starting is not None else None),
            "spentUsd": _display(spent),
            "unknownCount": unknown,
            "pendingCount": pending,
            "lastCostUsd": _display(last_amount),
            "lastStatus": last_status,
            "setAt": observed_at,
            "pricingDate": PRICE_DATE,
        }

    def summary(self):
        if not self.path.is_file():
            return self._summary()
        with self._connection() as connection:
            connection.execute("BEGIN")
            return self._summary(connection)

    def save(self, request):
        amount = request.get("amountUsd")
        if not isinstance(amount, str) or not _AMOUNT.fullmatch(amount.strip()):
            raise ArchiveError("api_balance_invalid", "Enter an amount in US dollars with up to two decimal places.")
        amount_pico = int(Decimal(amount.strip()) * PICO_USD)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            now = int(time())
            # The new observed balance supersedes settled requests. A request
            # already in flight may or may not be reflected in that balance.
            connection.execute("DELETE FROM attempts WHERE status IS NOT NULL OR expires_at <= ?", (now,))
            connection.execute("UPDATE attempts SET status = 'unknown'")
            connection.execute(
                """INSERT INTO checkpoint (singleton, amount, observed_at) VALUES (1, ?, ?)
                   ON CONFLICT (singleton) DO UPDATE SET amount = excluded.amount, observed_at = excluded.observed_at""",
                (amount_pico, datetime.now(timezone.utc).isoformat()),
            )
            return self._summary(connection)

    def start(self, timeout):
        if not self.path.is_file():
            return None
        with self._connection() as connection:
            result = connection.execute(
                """INSERT INTO attempts (expires_at)
                   SELECT ? FROM checkpoint WHERE singleton = 1""",
                (int(time() + timeout + 60),),
            )
            return result.lastrowid if result.rowcount else None

    def finish(self, attempt_id, endpoint, model, response, http_status):
        charge = estimate_charge(endpoint, model, response)
        if charge is not None:
            status = "metered"
        elif not (response or {}).get("usage") and http_status in _REJECTED_WITHOUT_USAGE:
            status, charge = "rejected", 0
        else:
            status = "unknown"
        with self._connection() as connection:
            connection.execute(
                "UPDATE attempts SET status = ?, amount = ? WHERE id = ? AND status IS NULL",
                (status, charge, attempt_id),
            )


@contextmanager
def observe(ledger):
    """Observe hosted usage during a single local worker operation."""
    token = _ACTIVE_LEDGER.set(ledger)
    try:
        yield
    finally:
        _ACTIVE_LEDGER.reset(token)


def begin_attempt(timeout):
    ledger = _ACTIVE_LEDGER.get()
    if ledger is None:
        return None
    try:
        return ledger.start(timeout)
    except (OSError, sqlite3.Error):
        print("The archive could not start recording this API request for credit estimation.", file=sys.stderr)
        return None


def finish_attempt(attempt_id, endpoint, model, response, http_status):
    if attempt_id is None:
        return
    try:
        _ACTIVE_LEDGER.get().finish(attempt_id, endpoint, model, response, http_status)
    except (OSError, sqlite3.Error):
        # A pending entry becomes unpriced if a worker fails to settle it.
        print("The archive could not settle this API usage estimate.", file=sys.stderr)
