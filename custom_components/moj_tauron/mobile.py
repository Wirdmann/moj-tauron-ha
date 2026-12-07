"""Mobile notification routing; only explicitly selected Companion actions."""
import asyncio
import re
from .const import CONF_NOTIFY_PANEL, CONF_NOTIFY_MOBILE, CONF_MOBILE_TARGETS

def is_mobile_target(value):
    return isinstance(value, str) and re.fullmatch(r"mobile_app_[a-z0-9_]+", value) is not None

def available_targets(services):
    return sorted(name for name in services if is_mobile_target(name))

def selected_targets(options):
    raw = options.get(CONF_MOBILE_TARGETS, [])
    if not options.get(CONF_NOTIFY_MOBILE, False) or not isinstance(raw, list):
        return []
    return sorted(set(x for x in raw if is_mobile_target(x)))[:20]

def panel_enabled(options):
    return options.get(CONF_NOTIFY_PANEL, True) is True

def mobile_payload(entry_id, kind, title, message, *, clear=False):
    tag = f"moj_tauron_{entry_id}_{kind}"
    if clear:
        if kind != "payment":
            raise ValueError("only payment alerts may be cleared")
        return {"message": "clear_notification", "data": {"tag": tag}}
    return {"title": title, "message": message, "data": {"tag": tag}}

async def deliver(call, targets, available, payload):
    """Return accepted service calls and failures; no device delivery guarantee."""
    available = set(available_targets(available))
    async def one(target):
        if target not in available:
            return target, False
        try:
            await asyncio.wait_for(call("notify", target, payload, blocking=True), timeout=10)
        except Exception:
            return target, False
        return target, True
    results = await asyncio.gather(*(one(t) for t in sorted(set(targets)) if is_mobile_target(t)))
    return ([t for t, ok in results if ok], [t for t, ok in results if not ok])
