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
