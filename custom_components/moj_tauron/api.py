"""Read-only data adapter. No credentials or raw responses in entity data."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from threading import Lock
from time import monotonic

from .secure_client import SecureTauronClient
from .vendor_tauron import ParseError

@dataclass(frozen=True)
class Snapshot:
    balance: Decimal
    overdue: Decimal | None
    current: Decimal | None
    next_amount: Decimal | None
    due: date | None
    payable: Decimal | None
    credit: Decimal | None


def make_snapshot(payer, balance):
    if payer.number != balance.payer_number:
        raise ParseError("payer mismatch")
    # Positive receivables are confirmed by upstream fixtures. Do not infer the
    # meaning of a negative balance until verified against a real credit case.
    combined = balance.combined.total if balance.combined else None
    payable = combined if combined is not None and combined >= 0 and balance.total >= 0 else None
    return Snapshot(balance.total, balance.overdue.total if balance.overdue and balance.overdue.total >= 0 else None,
                    balance.current.total if balance.current else None,
                    payer.next_payment_amount, payer.next_payment_due, payable, None)


class Api:
    def __init__(self, username, password):
        self.client = SecureTauronClient(username, password)
        self.lock = Lock()
        self.last_attempt = None
        self.last_snapshot = None
        self.closed = False

    def list_payers(self):
        with self.lock:
            return [p for p in self.client.probe() if p.medium.casefold() == "prąd"]

    def read(self, number):
        with self.lock:
            if self.closed:
                raise RuntimeError("closed client")
            now = monotonic()
            if self.last_attempt is not None and now - self.last_attempt < 60:
                if self.last_snapshot is not None:
                    return self.last_snapshot
                raise RuntimeError("refresh cooldown")
            self.last_attempt = now
            self.last_snapshot = None
            payer = next((p for p in self.client.get_payers(refresh=True) if p.number == number), None)
            if payer is None or payer.medium.casefold() != "prąd":
                raise ParseError("electricity payer unavailable")
            self.last_snapshot = make_snapshot(payer, self.client.get_balance(number))
            return self.last_snapshot

    def close(self):
        with self.lock:
            self.closed = True
            self.client.close()


def discover(username, password):
    api = Api(username, password)
    try:
        return api.list_payers()
    finally:
        api.close()
