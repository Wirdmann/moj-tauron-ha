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


def _signed_receivable(section):
    """Positive = debt; negative = credit. Displayed total can omit its sign."""
    if section is None:
        return None
    net = section.receivable + section.interest_note
    if abs(net) != abs(section.total):
        return None
    return net


def make_snapshot(payer, balance):
    if payer.number != balance.payer_number:
        raise ParseError("payer mismatch")
    zero = Decimal(0)
    net = _signed_receivable(balance.combined)
    overdue_net = _signed_receivable(balance.overdue)
    current_net = _signed_receivable(balance.current)
    explicit_credit = balance.headline_credit or balance.headline_has_plus
    # Require consistent amounts. A plus or Nadpłata denotes a credit,
    # whereas the unsigned positive headline in the upstream debt fixture
    # denotes a debt. Never use the headline magnitude as debt by itself.
    valid = (net is not None and abs(net) == abs(balance.total)
             and balance.total >= zero
             and (not explicit_credit or net <= zero)
             and (net >= zero or explicit_credit)
             and (overdue_net is None or current_net is None
                  or overdue_net + current_net == net))
    if not valid:
        payable = credit = overdue = current = None
    else:
        payable = max(net, zero)
        credit = max(-net, zero)
        overdue = max(overdue_net, zero) if overdue_net is not None else None
        current = max(current_net, zero) if current_net is not None else None
    # Keep Saldo in the portal's original numeric convention for compatibility.
    return Snapshot(balance.total, overdue, current, payer.next_payment_amount,
                    payer.next_payment_due, payable, credit)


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
