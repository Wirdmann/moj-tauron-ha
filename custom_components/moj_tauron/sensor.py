from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.device_registry import DeviceInfo, DeviceEntryType
from homeassistant.util import dt as dt_util
from .const import DOMAIN

FIELDS = {
    "balance": ("Saldo", "PLN"), "payable": ("Do zapłaty", "PLN"),
    "credit": ("Nadpłata", "PLN"), "overdue": ("Zaległości", "PLN"),
    "current": ("Należności bieżące", "PLN"), "next_amount": ("Najbliższa płatność", "PLN"),
    "due": ("Termin płatności", None), "days": ("Dni do płatności", "d"),
}

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([TauronSensor(entry, key) for key in FIELDS])

class TauronSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    def __init__(self, entry, key):
        super().__init__(entry.runtime_data)
        self.key = key
        name, unit = FIELDS[key]
        self._attr_name = name
        if key == "credit":
            self._attr_entity_registry_enabled_default = False
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_native_unit_of_measurement = unit
        if unit == "PLN":
            self._attr_device_class = SensorDeviceClass.MONETARY
        elif key == "due":
            self._attr_device_class = SensorDeviceClass.DATE
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="TAURON", entry_type=DeviceEntryType.SERVICE)

    @property
    def native_value(self):
        data = self.coordinator.data
        if data is None:
            return None
        if self.key == "days":
            return (data.due - dt_util.now().date()).days if data.due else None
        return getattr(data, self.key)

    @property
    def available(self):
        return super().available and self.native_value is not None
