import hashlib
import logging
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.helpers import selector
from .const import DOMAIN, CONF_PAYER, NOTIFICATION_OPTIONS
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
        if user_input is not None:
            return self.async_create_entry(data={**self.config_entry.options, **user_input})
        schema = vol.Schema({
            vol.Required(key, default=self.config_entry.options.get(key, False)): bool
            for key in NOTIFICATION_OPTIONS
        })
        return self.async_show_form(step_id="init", data_schema=schema)
