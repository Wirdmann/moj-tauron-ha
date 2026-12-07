import hashlib
import logging
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.helpers import selector
from .const import (DOMAIN, CONF_PAYER, NOTIFICATION_OPTIONS, CONF_NOTIFY_PANEL,
                    CONF_NOTIFY_MOBILE, CONF_MOBILE_TARGETS)
from .mobile import available_targets, is_mobile_target
from .api import discover
from .vendor_tauron import AuthenticationError

_LOGGER = logging.getLogger(__name__)

SCHEMA = vol.Schema({vol.Required(CONF_USERNAME): str,
    vol.Required(CONF_PASSWORD): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))})

class TauronConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    _credentials = None
    _payers = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return TauronOptionsFlow()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            try:
                payers = await self.hass.async_add_executor_job(discover, username, password)
            except AuthenticationError:
                _LOGGER.warning("TAURON_DIAG config_result=authentication_failed")
                errors["base"] = "invalid_auth"
            except Exception as err:
                _LOGGER.warning("TAURON_DIAG config_result=failed type=%s", type(err).__name__)
                errors["base"] = "cannot_connect"
            else:
                if not payers:
                    errors["base"] = "no_payers"
                else:
                    self._credentials = {CONF_USERNAME: username, CONF_PASSWORD: password}
                    self._payers = {p.number: p for p in payers}
                    if len(self._payers) == 1:
                        return await self._finish(next(iter(self._payers)))
                    return await self.async_step_payer()
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_payer(self, user_input=None):
        if not self._payers or not self._credentials:
            return self.async_abort(reason="flow_expired")
        if user_input is not None and user_input.get(CONF_PAYER) in self._payers:
            return await self._finish(user_input[CONF_PAYER])
        choices = {n: f"{n} – {p.custom_name or p.address}" for n,p in self._payers.items()}
        return self.async_show_form(step_id="payer", data_schema=vol.Schema({vol.Required(CONF_PAYER): vol.In(choices)}))

    async def _finish(self, number):
        uid = hashlib.sha256(number.encode()).hexdigest()
        await self.async_set_unique_id(uid)
        self._abort_if_unique_id_configured()
        data = {**self._credentials, CONF_PAYER: number}
        self._credentials = self._payers = None
        return self.async_create_entry(title="Mój TAURON", data=data)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            try:
                payers = await self.hass.async_add_executor_job(discover, entry.data[CONF_USERNAME], password)
                if not any(p.number == entry.data[CONF_PAYER] for p in payers):
                    errors["base"] = "no_payers"
                else:
                    return self.async_update_reload_and_abort(entry, data_updates={CONF_PASSWORD: password})
            except AuthenticationError:
                _LOGGER.warning("TAURON_DIAG config_result=authentication_failed")
                errors["base"] = "invalid_auth"
            except Exception as err:
                _LOGGER.warning("TAURON_DIAG config_result=failed type=%s", type(err).__name__)
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="reauth_confirm", data_schema=vol.Schema({vol.Required(CONF_PASSWORD): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))}), errors=errors)


class TauronOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        options = self.config_entry.options
        services = available_targets(self.hass.services.async_services().get("notify", {}))
        previous = options.get(CONF_MOBILE_TARGETS, [])
        previous = [t for t in previous if is_mobile_target(t)] if isinstance(previous, list) else []
        choices = sorted(set(services) | set(previous))
        errors = {}
        if user_input is not None:
            chosen = user_input.get(CONF_MOBILE_TARGETS, [])
            if (not isinstance(chosen, list) or len(chosen) > 20
                    or any(t not in choices for t in chosen)):
                errors["base"] = "invalid_mobile_targets"
            elif user_input.get(CONF_NOTIFY_MOBILE) and not set(chosen).intersection(services):
                errors["base"] = "no_mobile_targets"
            else:
                return self.async_create_entry(data={**options, **user_input,
                    CONF_MOBILE_TARGETS: sorted(set(chosen))})
        defaults = user_input if user_input is not None else options
        fields = {
            vol.Required(CONF_NOTIFY_PANEL, default=defaults.get(CONF_NOTIFY_PANEL, True)): bool,
            vol.Required(CONF_NOTIFY_MOBILE, default=defaults.get(CONF_NOTIFY_MOBILE, False)): bool,
            vol.Optional(CONF_MOBILE_TARGETS, default=defaults.get(CONF_MOBILE_TARGETS, previous)):
                selector.SelectSelector(selector.SelectSelectorConfig(
                    options=[{"value": t, "label": t.removeprefix("mobile_app_").replace("_", " ")
                              + (" (offline)" if t not in services else "")} for t in choices],
                    multiple=True, mode=selector.SelectSelectorMode.DROPDOWN)),
        }
        fields.update({
            vol.Required(key, default=defaults.get(key, False)): bool
            for key in NOTIFICATION_OPTIONS
        })
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields), errors=errors)
