"""Bounded read-only history; no account identifiers in exposed summaries."""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from .vendor_tauron import ParseError
from .vendor_tauron.models import PaymentKind, OpenInvoiceType
from dataclasses import replace
from .tracking import document_key

@dataclass(frozen=True)
class History:
    synced: datetime
    start: date
    end: date
    count: int
    latest_amount: Decimal | None
    latest_date: date | None
    latest_status: str | None
    year_total: Decimal
    previous_year_total: Decimal
    rows: tuple
    monthly: tuple = ()
    month_total: Decimal = Decimal(0)
    previous_month_total: Decimal = Decimal(0)
    monthly_average: Decimal | None = None
    documents: tuple = ()

def collect_pages(fetch, key):
    """Reject incomplete/repeated pages rather than silently undercounting."""
    out = []
    seen = set()
    expected = None
    for _ in range(20):
        page = fetch(offset=len(out), limit=50)
        if expected is None:
            expected = page.total
        if page.total != expected or not 0 <= expected <= 1000:
            raise ParseError("history page count changed or exceeded limit")
        for item in page.items:
            k = key(item)
            if not k or k in seen:
                raise ParseError("missing or duplicate history identifier")
            seen.add(k)
            out.append(item)
        if len(out) == expected:
            return out
        if not page.items or len(out) > expected:
            raise ParseError("incomplete history")
    raise ParseError("history page limit")

def summarize(rows, *, start, end, synced, date_of, amount_of, status_of):
    if any(date_of(r) is None or not start <= date_of(r) <= end for r in rows):
        raise ParseError("history date missing or outside requested period")
    rows = sorted(rows, key=date_of, reverse=True)
    latest = rows[0] if rows else None
    year = end.year
    def total(y):
        return sum((amount_of(r) for r in rows if date_of(r).year == y), Decimal(0))
    # Include months with no documents as zero, but never months outside the fetched range.
    totals = {}
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        totals[(y,m)] = Decimal(0)
        y, m = (y+1, 1) if m == 12 else (y, m+1)
    for row in rows:
        day = date_of(row)
        totals[(day.year,day.month)] += amount_of(row)
    previous = (end.year-1,12) if end.month == 1 else (end.year,end.month-1)
    # Average of completed calendar months in this year, not average invoice.
    completed = [value for (y,m),value in totals.items() if y == year and m < end.month]
    average = (sum(completed,Decimal(0))/len(completed)).quantize(Decimal("0.01")) if completed else None
    monthly = tuple((f"{y:04d}-{m:02d}",str(v)) for (y,m),v in totals.items())
    preview = tuple((date_of(r).isoformat(), str(amount_of(r)), status_of(r)) for r in rows[:12])
    return History(synced, start, end, len(rows), amount_of(latest) if latest is not None else None,
                   date_of(latest) if latest is not None else None,
                   status_of(latest) if latest is not None else None, total(year), total(year-1), preview,
                   monthly, totals[(end.year,end.month)], totals.get(previous,Decimal(0)), average)

def invoices(client, number, start, end, synced):
    docs = collect_pages(lambda **kw: client.get_documents(number, date_from=start, date_to=end, **kw),
                         lambda d: d.id or d.number)
    # Only ordinary invoices. Corrections deliberately excluded and not called
    # energy costs; their sign and relation to originals need validation.
    rows = [d for d in docs if d.kind == 0 and not d.is_correction]
    summary = summarize(rows, start=start, end=end, synced=synced,
                     date_of=lambda d: d.issue_date, amount_of=lambda d: d.amount_gross,
                     status_of=lambda d: d.status or None)
    # Track document IDs without exposing signatures in entities or event data.
    return replace(summary, documents=tuple((document_key(d.id or d.number),
                   d.issue_date.isoformat(), str(d.amount_gross)) for d in rows))

def payments(client, number, start, end, synced):
    rows = collect_pages(lambda **kw: client.get_payments(number, date_from=start, date_to=end,
                                                         kind=PaymentKind.PAYMENT, **kw),
                         lambda d: d.number)
    if any(r.type.strip().casefold() != "wpłata" or r.amount < 0 for r in rows):
        raise ParseError("unexpected payment type or sign")
    return summarize(rows, start=start, end=end, synced=synced,
                     date_of=lambda d: d.date, amount_of=lambda d: d.amount,
                     status_of=lambda d: "Wpłata")

@dataclass(frozen=True)
class Energy:
    synced: datetime
    rows: tuple
    month_total: Decimal | None
    previous_month_total: Decimal | None
    year_reported: Decimal | None
    previous_year_reported: Decimal | None
    months_reported: int
    previous_months_reported: int

def energy(client, number, start, end, synced):
    records = client.get_monthly_consumption(number, years=list(range(start.year,end.year+1)))
    months = {}
    for row in records:
        key = (row.year,row.month)
        if not 1 <= row.month <= 12 or not (start.year,start.month) <= key <= (end.year,end.month):
            raise ParseError("energy month outside range")
        if key in months or not row.consumption.is_finite() or row.consumption < 0:
            raise ParseError("duplicate or invalid energy month")
        months[key] = row.consumption
    previous = (end.year-1,12) if end.month == 1 else (end.year,end.month-1)
    def values(year):
        return [v for (y,m),v in months.items() if y == year]
    current, last = values(end.year), values(end.year-1)
    return Energy(synced,tuple((f"{y:04d}-{m:02d}",str(v)) for (y,m),v in sorted(months.items())),
                  months.get((end.year,end.month)),months.get(previous),
                  sum(current,Decimal(0)) if current else None,sum(last,Decimal(0)) if last else None,
                  len(current),len(last))

@dataclass(frozen=True)
class OpenInvoices:
    synced: datetime
    count: int
    amount: Decimal
    next_due: date | None
    overdue_count: int
    rows: tuple
    documents: tuple
    reminder_positions: tuple = ()

def open_invoices(client, number, start, end, synced):
    records = client.get_open_invoices(number, type=OpenInvoiceType.INVOICE)
    if any(r.type.strip().casefold() not in ("faktura", "faktury")
           or not r.amount_to_pay.is_finite() or r.amount_to_pay < 0 for r in records):
        raise ParseError("unexpected open invoice type or amount")
    rows = [r for r in records if r.amount_to_pay > 0]
    if any(r.due_date is None or r.issue_date is None or not r.number.strip() for r in rows):
        raise ParseError("open invoice missing date or identifier")
    rows.sort(key=lambda r:r.due_date)
    # Count payment positions; one invoice may have multiple instalments.
    docs = {}
    for r in rows:
        key = document_key(r.number)
        docs.setdefault(key, (key, r.issue_date.isoformat(), None))
    return OpenInvoices(synced, len(rows), sum((r.amount_to_pay for r in rows),Decimal(0)),
                        rows[0].due_date if rows else None,
                        sum(r.due_date < end for r in rows),
                        tuple((r.due_date.isoformat(),str(r.amount_to_pay)) for r in rows[:20]),
                        tuple(docs.values()),
                        tuple((document_key(getattr(r, 'charge_id', None) or r.number), r.due_date) for r in rows))
