"""Mój TAURON HA."""
# Lazy HA imports permit offline testing of the standalone data adapter.
async def async_setup_entry(hass, entry):
    from homeassistant.const import CONF_USERNAME, CONF_PASSWORD, Platform
    from .const import CONF_PAYER
    from .api import Api
    from .coordinator import TauronCoordinator
    api = await hass.async_add_executor_job(Api, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    coordinator = TauronCoordinator(hass, entry, api)
    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR, Platform.BUTTON])
    except BaseException:
        await hass.async_add_executor_job(api.close)
        raise
    return True


async def async_unload_entry(hass, entry):
    from homeassistant.const import Platform
    result = await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR, Platform.BUTTON])
    if result:
        await hass.async_add_executor_job(entry.runtime_data.api.close)
    return result
