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
    "tariff": ("Taryfa", None), "contract": ("Rodzaj umowy", None),
    "invoice_delivery": ("Rodzaj faktury", None), "synced": ("Ostatnia synchronizacja", None),
    "settlement_status": ("Status rozliczenia", None),
}

HISTORY_FIELDS = {
    "invoice_latest_amount": ("Ostatnia faktura", "PLN", "invoices", "latest_amount"),
    "invoice_latest_date": ("Data ostatniej faktury", None, "invoices", "latest_date"),
    "invoice_latest_status": ("Status ostatniej faktury", None, "invoices", "latest_status"),
    "invoice_count": ("Liczba faktur w historii", None, "invoices", "count"),
    "invoice_year_total": ("Suma faktur w bieżącym roku bez korekt", "PLN", "invoices", "year_total"),
    "invoice_previous_year_total": ("Suma faktur w poprzednim roku bez korekt", "PLN", "invoices", "previous_year_total"),
    "invoice_synced": ("Synchronizacja faktur", None, "invoices", "synced"),
    "payment_latest_amount": ("Ostatnia wpłata", "PLN", "payments", "latest_amount"),
    "payment_latest_date": ("Data ostatniej wpłaty", None, "payments", "latest_date"),
    "payment_count": ("Liczba wpłat w historii", None, "payments", "count"),
    "payment_year_total": ("Wpłaty w bieżącym roku", "PLN", "payments", "year_total"),
    "payment_previous_year_total": ("Wpłaty w poprzednim roku", "PLN", "payments", "previous_year_total"),
    "payment_synced": ("Synchronizacja wpłat", None, "payments", "synced"),
    "invoice_month_total": ("Suma faktur w bieżącym miesiącu bez korekt", "PLN", "invoices", "month_total"),
    "invoice_previous_month_total": ("Suma faktur w poprzednim miesiącu bez korekt", "PLN", "invoices", "previous_month_total"),
    "invoice_monthly_average": ("Średnia miesięczna suma faktur bez korekt", "PLN", "invoices", "monthly_average"),
    "payment_month_total": ("Wpłaty w bieżącym miesiącu", "PLN", "payments", "month_total"),
    "payment_previous_month_total": ("Wpłaty w poprzednim miesiącu", "PLN", "payments", "previous_month_total"),
    "payment_monthly_average": ("Średnia miesięczna suma wpłat", "PLN", "payments", "monthly_average"),
    "energy_month": ("Zużycie wykazane w bieżącym miesiącu", "kWh", "energy", "month_total"),
    "energy_previous_month": ("Zużycie wykazane w poprzednim miesiącu", "kWh", "energy", "previous_month_total"),
    "energy_year": ("Zużycie wykazane w bieżącym roku", "kWh", "energy", "year_reported"),
    "energy_previous_year": ("Zużycie wykazane w poprzednim roku", "kWh", "energy", "previous_year_reported"),
    "energy_months": ("Liczba miesięcy z odczytem w bieżącym roku", None, "energy", "months_reported"),
    "energy_previous_months": ("Liczba miesięcy z odczytem w poprzednim roku", None, "energy", "previous_months_reported"),
    "energy_synced": ("Synchronizacja zużycia", None, "energy", "synced"),
    "open_invoice_count": ("Liczba pozycji faktur do zapłaty", None, "open_invoices", "count"),
    "open_invoice_amount": ("Suma pozycji faktur do zapłaty", "PLN", "open_invoices", "amount"),
    "open_invoice_due": ("Najwcześniejszy termin faktur do zapłaty", None, "open_invoices", "next_due"),
    "open_invoice_overdue_count": ("Liczba przeterminowanych pozycji faktur", None, "open_invoices", "overdue_count"),
    "open_invoice_synced": ("Synchronizacja faktur do zapłaty", None, "open_invoices", "synced"),
}
FIELDS.update({key: value[:2] for key, value in HISTORY_FIELDS.items()})

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([TauronSensor(entry, key) for key in FIELDS])

class TauronSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    def __init__(self, entry, key):
        super().__init__(entry.runtime_data)
        self.key = key
        name, unit = FIELDS[key]
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_native_unit_of_measurement = unit
        if unit == "PLN":
            self._attr_device_class = SensorDeviceClass.MONETARY
        elif unit == "kWh":
            self._attr_device_class = SensorDeviceClass.ENERGY
        elif key in ("due", "invoice_latest_date", "payment_latest_date", "open_invoice_due"):
            self._attr_device_class = SensorDeviceClass.DATE
        elif key in ("synced", "invoice_synced", "payment_synced", "energy_synced", "open_invoice_synced"):
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer="TAURON", entry_type=DeviceEntryType.SERVICE)

    @property
    def native_value(self):
        data = self.coordinator.data
        if data is None:
            return None
        if self.key == "days":
            return (data.due - dt_util.now().date()).days if data.due else None
        if self.key in HISTORY_FIELDS:
            _, _, group, field = HISTORY_FIELDS[self.key]
            history = getattr(data, group)
            return getattr(history, field) if history is not None else None
        return getattr(data, self.key)

    @property
    def extra_state_attributes(self):
        if self.key not in ("invoice_count", "payment_count", "energy_months", "open_invoice_count") or self.coordinator.data is None:
            return None
        group = HISTORY_FIELDS[self.key][2]
        summary = getattr(self.coordinator.data, group)
        if summary is None:
            return None
        if group == "open_invoices":
            return {"pozycje": [{"termin": d, "kwota": a} for d,a in summary.rows]}
        if group == "energy":
            return {"miesiace": [{"miesiac": m, "kwh": v} for m,v in summary.rows]}
        return {"od": summary.start.isoformat(), "do": summary.end.isoformat(),
                "ostatnie_12": [{"data": d, "kwota": a, "status": st} for d, a, st in summary.rows],
                "miesiace": [{"miesiac": m, "kwota": v} for m,v in summary.monthly]}

    @property
    def available(self):
        return super().available and self.native_value is not None
