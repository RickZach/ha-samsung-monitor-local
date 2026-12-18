"""Auto-launch switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import SamsungMonitorConfigEntry, SamsungMonitorCoordinator
from .entity import SamsungMonitorEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SamsungMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([AutoLaunchSwitch(entry.runtime_data, "auto_launch")])


class AutoLaunchSwitch(SamsungMonitorEntity, SwitchEntity, RestoreEntity):
    """When on, launch the default app whenever the monitor powers on inside the time window."""

    _attr_translation_key = "auto_launch"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SamsungMonitorCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._attr_translation_placeholders = {"app": coordinator.app_name}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self.coordinator.auto_launch_enabled = not (last and last.state == STATE_OFF)

    @property
    def available(self) -> bool:
        return True  # a setting, not a reading: always usable

    @property
    def is_on(self) -> bool:
        return self.coordinator.auto_launch_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.auto_launch_enabled = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.auto_launch_enabled = False
        self.async_write_ha_state()
