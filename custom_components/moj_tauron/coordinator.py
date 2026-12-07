from datetime import timedelta, datetime, timezone
from zoneinfo import ZoneInfo
import logging
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import CONF_PAYER, DOMAIN, CONF_NEW_INVOICE
from .reminders import plan_reminders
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
            await self._notify("new", "Mój TAURON – nowe faktury",
                               f"Liczba nowych faktur: {len(archived)}. "
                               "Sprawdź historię faktur w integracji lub w portalu Mój TAURON.")

    async def _notify(self, kind, title, message):
        await self.hass.services.async_call(
            "persistent_notification", "create",
            {"title": title, "message": message,
             "notification_id": f"{DOMAIN}_{self.entry_id}_{kind}"},
            blocking=True)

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
        if not groups:
            return
        lines = []
        for stage, count in groups.items():
            label = "Po terminie" if stage == "overdue" else f"Termin w ciągu {stage} dni (lub dziś)"
            lines.append(f"{label}: {count} poz.")
        await self._notify("payment", "Mój TAURON – przypomnienie o płatności",
                           "\n".join(lines) + f"\nŁączna kwota do zapłaty wg salda: {data.payable:.2f} zł. "
                           "Sprawdź aktualne rozliczenie w portalu Mój TAURON.")
