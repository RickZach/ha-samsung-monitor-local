"""Wake, launch and start buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SamsungMonitorConfigEntry, SamsungMonitorCoordinator
from .entity import SamsungMonitorEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SamsungMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    buttons: list[ButtonEntity] = [LaunchAppButton(coordinator, "launch_app")]
    if coordinator.mac:
        buttons += [WakeButton(coordinator, "wake"), StartButton(coordinator, "start")]
    async_add_entities(buttons)


class WakeButton(SamsungMonitorEntity, ButtonEntity):
    """Send Wake-on-LAN."""

    _attr_translation_key = "wake"

    async def async_press(self) -> None:
        await self.coordinator.async_wake()


class _AppButton(SamsungMonitorEntity, ButtonEntity):
    def __init__(self, coordinator: SamsungMonitorCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._attr_translation_placeholders = {"app": coordinator.app_name}


class LaunchAppButton(_AppButton):
    """Launch the default app (or bring it to the front)."""

    _attr_translation_key = "launch_app"

    async def async_press(self) -> None:
        await self.coordinator.async_launch_app()


class StartButton(_AppButton):
    """Wake the monitor and launch the default app once it's on."""

    _attr_translation_key = "start"

    async def async_press(self) -> None:
        await self.coordinator.async_start()
