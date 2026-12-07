from datetime import timedelta
import logging
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import CONF_PAYER
from .vendor_tauron import AuthenticationError

_LOGGER = logging.getLogger(__name__)

class TauronCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, api):
        super().__init__(hass, _LOGGER, name="Mój TAURON", config_entry=entry,
                         update_interval=timedelta(hours=6))
        self.api = api
        self.number = entry.data[CONF_PAYER]

    async def _async_update_data(self):
        try:
            return await self.hass.async_add_executor_job(self.api.read, self.number)
        except AuthenticationError:
            raise ConfigEntryAuthFailed("Logowanie TAURON nie powiodło się") from None
        except Exception as err:
            # Never include exception text or request payload.
            raise UpdateFailed(f"Odczyt TAURON nie powiódł się ({type(err).__name__})") from None
