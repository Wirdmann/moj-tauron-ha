from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.device_registry import DeviceInfo, DeviceEntryType
from .const import DOMAIN

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RefreshButton(entry)])

class RefreshButton(CoordinatorEntity, ButtonEntity):
    _attr_name = "Odśwież dane"
    _attr_has_entity_name = True
    _attr_icon = "mdi:refresh"
    def __init__(self, entry):
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_refresh"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="TAURON", entry_type=DeviceEntryType.SERVICE)
    @property
    def available(self):
        return True
    async def async_press(self):
        await self.coordinator.async_request_refresh()
