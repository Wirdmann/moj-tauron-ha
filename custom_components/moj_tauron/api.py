"""Read-only data adapter. No credentials or raw responses in entity data."""
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import logging
from decimal import Decimal
from threading import Lock
from time import monotonic

from .secure_client import SecureTauronClient
from .vendor_tauron import ParseError
from . import history

_LOGGER = logging.getLogger(__name__)

@dataclass(frozen=True)
class Snapshot:
    balance: Decimal
    overdue: Decimal | None
    current: Decimal | None
    next_amount: Decimal | None
    due: date | None
    payable: Decimal | None
    credit: Decimal | None
    tariff: str | None = None
    contract: str | None = None
    invoice_delivery: str | None = None
    synced: datetime | None = None
    invoices: history.History | None = None
    payments: history.History | None = None
    energy: history.Energy | None = None
    open_invoices: history.OpenInvoices | None = None

    @property
    def settlement_status(self):
        if self.payable is None or self.credit is None or self.overdue is None:
            return None
        if self.overdue > 0:
            return "Zaległość"
        if self.payable > 0:
            return "Do zapłaty"
        if self.credit > 0:
            return "Nadpłata"
        return "Rozliczone"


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
        self.history_cache = {}
        self.history_attempts = {}
        self.history_periods = {}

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
            snapshot = make_snapshot(payer, self.client.get_balance(number))
            synced = datetime.now(timezone.utc)
            today = synced.astimezone(ZoneInfo("Europe/Warsaw")).date()
            start = date(today.year - 1, 1, 1)
            summaries = {}
            for name, fetch in (("invoices", history.invoices), ("payments", history.payments), ("energy", history.energy)):
                cache = self.history_cache.get(name)
                attempt = self.history_attempts.get(name)
                same_period = cache is not None and self.history_periods.get(name) == start
                if attempt is None or now - attempt >= (86400 if same_period else 900) or (cache is not None and not same_period):
                    self.history_attempts[name] = now
                    try:
                        cache = fetch(self.client, number, start, today, datetime.now(timezone.utc))
                    except Exception as err:
                        # Optional history must not break validated basic balances.
                        _LOGGER.warning("TAURON_DIAG history=%s type=%s", name, type(err).__name__)
                        cache = None
                    self.history_cache[name] = cache
                    self.history_periods[name] = start
                summaries[name] = cache if cache is not None and self.history_periods.get(name) == start else None
            try:
                opened = history.open_invoices(self.client, number, start, today, datetime.now(timezone.utc))
            except Exception as err:
                _LOGGER.warning("TAURON_DIAG history=open_invoices type=%s", type(err).__name__)
                opened = None
            self.last_snapshot = replace(snapshot, open_invoices=opened, tariff=payer.tariff, contract=payer.contract,
                                         invoice_delivery=payer.invoice_delivery, synced=synced, **summaries)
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
