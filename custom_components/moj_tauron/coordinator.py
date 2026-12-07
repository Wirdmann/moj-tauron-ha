from datetime import timedelta
import logging
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import CONF_PAYER, DOMAIN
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
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.documents")
        self.seen = None

    async def _async_update_data(self):
        try:
            data = await self.hass.async_add_executor_job(self.api.read, self.number)
            try:
                await self._track_documents(data)
            except Exception as err:
                _LOGGER.warning("TAURON_DIAG document_tracking type=%s", type(err).__name__)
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
