"""Config and options flows."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    MonitorApiError,
    SamsungMonitorApi,
    default_broadcast,
    normalize_mac,
    parse_keys,
)
from .const import (
    CONF_APP_ID,
    CONF_APP_NAME,
    CONF_AUTO_LAUNCH_DELAY,
    CONF_BROADCAST_ADDRESS,
    CONF_LAUNCH_KEYS,
    CONF_LAUNCH_KEYS_DELAY,
    CONF_MAC,
    CONF_WINDOW_END,
    CONF_WINDOW_START,
    DEFAULT_APP_ID,
    DEFAULT_APP_NAME,
    DEFAULT_AUTO_LAUNCH_DELAY,
    DEFAULT_LAUNCH_KEYS_DELAY,
    DEFAULT_WINDOW_END,
    DEFAULT_WINDOW_START,
    DOMAIN,
)


class SamsungMonitorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the IP, read the device info, then confirm MAC/broadcast."""

    VERSION = 1

    def __init__(self) -> None:
        self._host: str = ""
        self._device: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> SamsungMonitorOptionsFlow:
        return SamsungMonitorOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            api = SamsungMonitorApi(async_get_clientsession(self.hass), host)
            try:
                info = await api.get_device_info()
            except MonitorApiError:
                errors["base"] = "cannot_connect"
            else:
                self._host = host
                self._device = info.get("device", {})
                return await self.async_step_details()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
        )

    async def async_step_details(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        default_name = str(self._device.get("name", "Samsung monitor")).replace("[Monitor] ", "")
        default_mac = self._device.get("wifiMac") or self._device.get("macAddress") or ""

        if user_input is not None:
            mac = user_input.get(CONF_MAC, "").strip()
            try:
                mac = normalize_mac(mac) if mac else ""
            except ValueError:
                errors[CONF_MAC] = "invalid_mac"
            if not errors:
                unique = mac or str(self._device.get("duid") or self._device.get("id") or self._host)
                await self.async_set_unique_id(unique.removeprefix("uuid:"))
                self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
                return self.async_create_entry(
                    title=user_input["name"],
                    data={
                        CONF_HOST: self._host,
                        CONF_MAC: mac or None,
                        CONF_BROADCAST_ADDRESS: user_input[CONF_BROADCAST_ADDRESS].strip(),
                    },
                )

        return self.async_show_form(
            step_id="details",
            data_schema=vol.Schema(
                {
                    vol.Required("name", default=default_name): str,
                    vol.Optional(CONF_MAC, default=default_mac): str,
                    vol.Required(
                        CONF_BROADCAST_ADDRESS, default=default_broadcast(self._host)
                    ): str,
                }
            ),
            description_placeholders={
                "model": str(self._device.get("modelName", "unknown model")),
                "host": self._host,
            },
            errors=errors,
        )


class SamsungMonitorOptionsFlow(OptionsFlowWithReload):
    """Default app, auto-launch delay and time window, and keys to press after launch."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            # Empty time fields mean "no window"; store them as empty strings.
            user_input.setdefault(CONF_WINDOW_START, "")
            user_input.setdefault(CONF_WINDOW_END, "")
            user_input.setdefault(CONF_LAUNCH_KEYS, "")
            try:
                user_input[CONF_LAUNCH_KEYS] = ", ".join(parse_keys(user_input[CONF_LAUNCH_KEYS]))
            except ValueError:
                errors[CONF_LAUNCH_KEYS] = "invalid_keys"
            else:
                return self.async_create_entry(data=user_input)

        opts = user_input or self.config_entry.options
        start = opts.get(CONF_WINDOW_START, DEFAULT_WINDOW_START)
        end = opts.get(CONF_WINDOW_END, DEFAULT_WINDOW_END)

        def _optional_key(key: str, value: str) -> vol.Optional:
            if value:
                return vol.Optional(key, description={"suggested_value": value})
            return vol.Optional(key)

        schema = vol.Schema(
            {
                vol.Required(CONF_APP_ID, default=opts.get(CONF_APP_ID, DEFAULT_APP_ID)): str,
                vol.Required(CONF_APP_NAME, default=opts.get(CONF_APP_NAME, DEFAULT_APP_NAME)): str,
                vol.Required(
                    CONF_AUTO_LAUNCH_DELAY,
                    default=opts.get(CONF_AUTO_LAUNCH_DELAY, DEFAULT_AUTO_LAUNCH_DELAY),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=60, step=1, unit_of_measurement="s",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                _optional_key(CONF_WINDOW_START, start): selector.TimeSelector(),
                _optional_key(CONF_WINDOW_END, end): selector.TimeSelector(),
                _optional_key(CONF_LAUNCH_KEYS, opts.get(CONF_LAUNCH_KEYS, "")): str,
                vol.Required(
                    CONF_LAUNCH_KEYS_DELAY,
                    default=opts.get(CONF_LAUNCH_KEYS_DELAY, DEFAULT_LAUNCH_KEYS_DELAY),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=60, step=1, unit_of_measurement="s",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
