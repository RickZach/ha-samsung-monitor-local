"""Power binary sensor."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import POWER_ON
from .coordinator import SamsungMonitorConfigEntry
from .entity import SamsungMonitorEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SamsungMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([PowerBinarySensor(entry.runtime_data, "power")])


class PowerBinarySensor(SamsungMonitorEntity, BinarySensorEntity):
    """On when the monitor reports PowerState on (including the HDMI 'no signal' screen)."""

    _attr_device_class = BinarySensorDeviceClass.POWER
    _attr_translation_key = "power"

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.power_state == POWER_ON
