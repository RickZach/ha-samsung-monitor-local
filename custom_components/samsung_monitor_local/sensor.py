"""Power state and app state sensors."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import APP_STATES, POWER_STATES
from .coordinator import SamsungMonitorConfigEntry, SamsungMonitorCoordinator
from .entity import SamsungMonitorEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SamsungMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            PowerStateSensor(coordinator, "power_state"),
            AppStateSensor(coordinator, "app_state"),
        ]
    )


class PowerStateSensor(SamsungMonitorEntity, SensorEntity):
    """on / standby / offline."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = POWER_STATES
    _attr_translation_key = "power_state"

    @property
    def native_value(self) -> str:
        return self.coordinator.data.power_state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        device = self.coordinator.data.device
        keys = ("modelName", "model", "networkType", "ssid", "resolution", "wifiMac", "ip")
        return {key: device[key] for key in keys if key in device}


class AppStateSensor(SamsungMonitorEntity, SensorEntity):
    """State of the configured default app: foreground / background / not_running / unknown."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = APP_STATES
    _attr_translation_key = "app_state"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SamsungMonitorCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._attr_translation_placeholders = {"app": coordinator.app_name}

    @property
    def native_value(self) -> str:
        return self.coordinator.data.app_state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"app_id": self.coordinator.app_id}
