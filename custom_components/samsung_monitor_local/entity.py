"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SamsungMonitorCoordinator


class SamsungMonitorEntity(CoordinatorEntity[SamsungMonitorCoordinator]):
    """Shared device info and naming."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SamsungMonitorCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        device = coordinator.data.device if coordinator.data else {}
        connections = (
            {(CONNECTION_NETWORK_MAC, coordinator.mac)} if coordinator.mac else set()
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            connections=connections,
            manufacturer="Samsung",
            model=device.get("modelName"),
            model_id=device.get("model"),
            name=entry.title,
        )
