"""Pure logic for opt-in payment reminders. No network or HA dependencies."""
from datetime import timedelta
from .const import CONF_REMIND_7, CONF_REMIND_3, CONF_REMIND_1, CONF_OVERDUE

WINDOWS = ((1, CONF_REMIND_1), (3, CONF_REMIND_3), (7, CONF_REMIND_7))

def plan_reminders(snapshot, now, today, options, previous):
    """Return updated keys and due groups from a fresh, complete snapshot.

    Keys are hashed position IDs + due date + threshold, not personal data.
    When several thresholds are missed, send only the most urgent enabled one.
    """
    seen = set(previous)
    opened = snapshot.open_invoices
    if (opened is None or snapshot.synced is None or opened.synced is None
            or snapshot.payable is None or not snapshot.payable.is_finite()
            or snapshot.payable <= 0):
        return sorted(seen), {}
    if any(not timedelta(0) <= now - stamp <= timedelta(hours=7)
           for stamp in (snapshot.synced, opened.synced)):
        return sorted(seen), {}
    if opened.count != len(opened.reminder_positions):
        return sorted(seen), {}
    groups = {}
    for key, due in opened.reminder_positions:
        days = (due - today).days
        prefix = f"{key}:{due.isoformat()}:"
        if days < 0:
            if not options.get(CONF_OVERDUE) or snapshot.overdue is None or snapshot.overdue <= 0:
                continue
            stage = "overdue"
            consumed = ("overdue", "1", "3", "7")
        else:
            stage = next((str(n) for n, opt in WINDOWS if days <= n and options.get(opt)), None)
            if stage is None:
                continue
            consumed = tuple(str(n) for n, _ in WINDOWS if n >= int(stage))
        if prefix + stage in seen:
            continue
        seen.update(prefix + s for s in consumed)
        groups[stage] = groups.get(stage, 0) + 1
    # Fail closed rather than forgetting keys and repeating old notifications.
    if len(seen) > 40000:
        raise ValueError("reminder tracking limit")
    return sorted(seen), groups


def payment_notification(snapshot, now, today, groups, existing_message):
    """Decide how to maintain the single local payment notification.

    None means leave it unchanged. Only a fresh, complete, consistent
    settlement with no outstanding invoice positions can clear it.
    """
    opened = snapshot.open_invoices
    if opened is None or snapshot.synced is None or opened.synced is None:
        return None, None
    if any(not timedelta(0) <= now - stamp <= timedelta(hours=7)
           for stamp in (snapshot.synced, opened.synced)):
        return None, None
    amounts = (snapshot.payable, snapshot.overdue, snapshot.current, snapshot.credit, opened.amount)
    if any(value is None or not value.is_finite() or value < 0 for value in amounts):
        return None, None
    positions = opened.reminder_positions
    if (opened.count != len(positions) or len(set(positions)) != len(positions)
            or (opened.count == 0) != (opened.amount == 0)
            or opened.next_due != min((due for _, due in positions), default=None)):
        return None, None
    if snapshot.payable == 0:
        if snapshot.overdue == 0 and snapshot.current == 0 and opened.count == 0:
            return "dismiss", None
        return None, None
    if not positions or snapshot.credit > 0:
        return None, None
    if not groups and existing_message is None:
        return None, None
    # Describe the current account, not the old threshold or already paid rows.
    # Do not recreate a manually dismissed alert unless a new threshold is reached.
    due = opened.next_due
    days = (due - today).days
    label = ("Najwcześniejszy termin: po terminie" if days < 0 else
             "Najwcześniejszy termin: dziś" if days == 0 else
             f"Najwcześniejszy termin: za {days} dni")
    message = (f"{label} ({due:%d.%m.%Y}).\n"
               f"Liczba pozycji faktur do zapłaty: {opened.count}.\n"
               f"Łączna kwota do zapłaty wg salda: {snapshot.payable:.2f} zł. "
               "Sprawdź aktualne rozliczenie w portalu Mój TAURON.")
    if message == existing_message:
        return None, None
    return "create", message
