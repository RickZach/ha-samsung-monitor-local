"""Samsung Smart Monitor Local: power sensing, app launching and Wake-on-LAN over the local API."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import SamsungMonitorApi
from .const import (
    ATTR_APP_ID,
    ATTR_CONFIG_ENTRY_ID,
    DOMAIN,
    SERVICE_CLOSE_APP,
    SERVICE_LAUNCH_APP,
    SERVICE_START,
)
from .coordinator import SamsungMonitorConfigEntry, SamsungMonitorCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Optional(ATTR_APP_ID): cv.string,
    }
)


def _coordinator_for(hass: HomeAssistant, call: ServiceCall) -> SamsungMonitorCoordinator:
    entry_id = call.data[ATTR_CONFIG_ENTRY_ID]
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(f"{entry_id} is not a Samsung Smart Monitor Local entry")
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(f"{entry.title} isn't loaded")
    return entry.runtime_data


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register actions once for the whole integration."""

    async def launch_app(call: ServiceCall) -> None:
        await _coordinator_for(hass, call).async_launch_app(call.data.get(ATTR_APP_ID))

    async def close_app(call: ServiceCall) -> None:
        await _coordinator_for(hass, call).async_close_app(call.data.get(ATTR_APP_ID))

    async def start(call: ServiceCall) -> None:
        await _coordinator_for(hass, call).async_start(call.data.get(ATTR_APP_ID))

    hass.services.async_register(DOMAIN, SERVICE_LAUNCH_APP, launch_app, SERVICE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_CLOSE_APP, close_app, SERVICE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_START, start, SERVICE_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SamsungMonitorConfigEntry) -> bool:
    """Set up one monitor."""
    api = SamsungMonitorApi(async_get_clientsession(hass), entry.data[CONF_HOST])
    coordinator = SamsungMonitorCoordinator(hass, entry, api)
    # The monitor is usually off when HA starts, so don't fail setup if it's unreachable;
    # the coordinator reports it as offline instead.
    await coordinator.async_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: SamsungMonitorConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SamsungMonitorConfigEntry) -> bool:
    """Unload a monitor."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
