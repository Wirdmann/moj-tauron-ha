from datetime import timedelta, datetime, timezone
from zoneinfo import ZoneInfo
import logging
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import CONF_PAYER, DOMAIN, CONF_NEW_INVOICE
from .reminders import plan_reminders, payment_notification
from .mobile import selected_targets, panel_enabled, mobile_payload, deliver
from homeassistant.exceptions import HomeAssistantError
from homeassistant.components import persistent_notification
from homeassistant.helpers.storage import Store
from .tracking import observe
from .vendor_tauron import AuthenticationError

_LOGGER = logging.getLogger(__name__)

class TauronCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, api):
        super().__init__(hass, _LOGGER, name="Mój TAURON", config_entry=entry,
                         update_interval=timedelta(hours=6))
        self.api = api
        self.number = entry.data[CONF_PAYER]
        self.entry_id = entry.entry_id
        self.options = dict(entry.options)
        self.reminder_store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.reminders")
        self.reminder_seen = None
        self.mobile_store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.mobile_alerts")
        self.mobile_pending = None
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.documents")
        self.seen = None

    async def _async_update_data(self):
        try:
            data = await self.hass.async_add_executor_job(self.api.read, self.number)
            try:
                await self._track_documents(data)
            except Exception as err:
                _LOGGER.warning("TAURON_DIAG document_tracking type=%s", type(err).__name__)
            try:
                await self._payment_reminders(data)
            except Exception as err:
                _LOGGER.warning("TAURON_DIAG reminders type=%s", type(err).__name__)
            return data
        except AuthenticationError:
            raise ConfigEntryAuthFailed("Logowanie TAURON nie powiodło się") from None
        except Exception as err:
            # Never include exception text or request payload.
            raise UpdateFailed(f"Odczyt TAURON nie powiódł się ({type(err).__name__})") from None

    async def _track_documents(self, data):
        if self.seen is None:
            saved = await self.store.async_load()
            if saved is not None and (not isinstance(saved, dict) or any(
                    not isinstance(v, list) or any(not isinstance(k, str) for k in v)
                    for v in saved.values())):
                raise ValueError("invalid document tracking storage")
            self.seen = saved if saved is not None else {}
        updated = dict(self.seen)
        events = []
        for source, summary in (("open", data.open_invoices), ("archive", data.invoices)):
            if summary is None:
                continue
            updated[source], new = observe(self.seen.get(source), summary.documents)
            for _, issued, amount in new:
                events.append((f"{DOMAIN}_new_{source}_invoice",
                               {"config_entry_id": self.entry_id, "issue_date": issued, "amount": amount}))
        if updated != self.seen:
            # Persist first: a restart cannot replay already emitted events.
            # A crash between save and event may miss an event (at-most-once).
            await self.store.async_save(updated)
            self.seen = updated
        for event, payload in events:
            self.hass.bus.async_fire(event, payload)
        # One source only for built-in alerts: archive includes paid invoices too.
        # Events from both sources remain available for custom automations.
        archived = [payload for event, payload in events if event == f"{DOMAIN}_new_archive_invoice"]
        if archived and self.options.get(CONF_NEW_INVOICE):
            title = "Mój TAURON – nowe faktury"
            message = (f"Liczba nowych faktur: {len(archived)}. "
                       "Sprawdź historię faktur w integracji lub w portalu Mój TAURON.")
            await self._broadcast("new", title, message)

    async def _notify(self, kind, title, message):
        await self.hass.services.async_call(
            "persistent_notification", "create",
            {"title": title, "message": message,
             "notification_id": f"{DOMAIN}_{self.entry_id}_{kind}"},
            blocking=True)

    async def _push(self, kind, title, message, targets, *, clear=False):
        result = await deliver(self.hass.services.async_call, targets,
                               self.hass.services.async_services().get("notify", {}),
                               mobile_payload(self.entry_id, kind, title, message, clear=clear))
        if result[1]:
            _LOGGER.warning("TAURON_DIAG mobile_notify failures=%s", len(result[1]))
        return result

    async def _broadcast(self, kind, title, message):
        panel = panel_enabled(self.options)
        targets = selected_targets(self.options)
        panel_ok = False
        if panel:
            try:
                await self._notify(kind, title, message)
                panel_ok = True
            except Exception:
                _LOGGER.warning("TAURON_DIAG panel_notify failed")
        sent, failed = await self._push(kind, title, message, targets)
        return panel_ok, sent, failed, panel

    async def async_test_notification(self):
        if not panel_enabled(self.options) and not selected_targets(self.options):
            raise HomeAssistantError("Włącz kanał powiadomień i wybierz odbiorców.")
        panel_ok, sent, failed, panel = await self._broadcast(
            "test", "Mój TAURON – test powiadomień",
            "To powiadomienie testowe. Nie oznacza nowej faktury ani należności.")
        if failed or (panel and not panel_ok):
            raise HomeAssistantError("Nie wszystkie wybrane kanały przyjęły test. Sprawdź ustawienia Companion App.")

    async def _maintain_mobile_payment(self, data, now, today, groups):
        if self.mobile_pending is None:
            saved = await self.mobile_store.async_load()
            if saved is not None and (not isinstance(saved, list) or
                    any(not isinstance(t, str) for t in saved)):
                raise ValueError("invalid mobile alert storage")
            self.mobile_pending = set(saved or [])
        targets = set(selected_targets(self.options))
        # Never send anything, including clear commands, to deselected targets.
        pending = self.mobile_pending & targets
        action, message = payment_notification(data, now, today, groups, None)
        if action == "dismiss" and pending:
            sent, _ = await self._push("payment", "", "", pending, clear=True)
            pending.difference_update(sent)
        elif action == "create" and groups and targets:
            # Store recipients first so a crash after sending cannot orphan a tag.
            pending.update(targets)
            await self.mobile_store.async_save(sorted(pending))
            self.mobile_pending = set(pending)
            await self._push("payment", "Mój TAURON – przypomnienie o płatności", message, targets)
        if pending != self.mobile_pending:
            await self.mobile_store.async_save(sorted(pending))
            self.mobile_pending = pending

    async def _payment_reminders(self, data):
        if self.reminder_seen is None:
            saved = await self.reminder_store.async_load()
            if saved is not None and (not isinstance(saved, list) or
                    any(not isinstance(key, str) for key in saved)):
                raise ValueError("invalid reminder storage")
            self.reminder_seen = saved if saved is not None else []
        now = datetime.now(timezone.utc)
        today = now.astimezone(ZoneInfo("Europe/Warsaw")).date()
        updated, groups = plan_reminders(data, now, today, self.options, self.reminder_seen)
        if updated != self.reminder_seen:
            await self.reminder_store.async_save(updated)
            self.reminder_seen = updated
        # HA has no public notification lookup API. Use the existing read-only
        # helper when available; on a future API change skip updating old alerts.
        # Dismissal by ID and new alerts still use the public services.
        notification_id = f"{DOMAIN}_{self.entry_id}_payment"
        existing_message = None
        lookup = getattr(persistent_notification, "_async_get_or_create_notifications", None)
        if callable(lookup):
            try:
                existing = lookup(self.hass).get(notification_id)
                if existing is not None:
                    existing_message = existing.get("message")
            except Exception:
                _LOGGER.debug("TAURON_DIAG notification_lookup unavailable")
        action, message = payment_notification(data, now, today, groups, existing_message)
        if action == "dismiss":
            await self.hass.services.async_call(
                "persistent_notification", "dismiss",
                {"notification_id": notification_id}, blocking=True)
        elif action == "create" and panel_enabled(self.options):
            await self._notify("payment", "Mój TAURON – przypomnienie o płatności", message)
        await self._maintain_mobile_payment(data, now, today, groups)
