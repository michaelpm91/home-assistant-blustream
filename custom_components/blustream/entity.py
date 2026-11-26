"""Base entity for Blustream."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import BlustreamCoordinator, BlustreamData


class BlustreamEntity(CoordinatorEntity[BlustreamCoordinator]):
    """An entity of one switcher."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BlustreamCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        assert entry.unique_id
        status = coordinator.data.status
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            connections={(CONNECTION_NETWORK_MAC, entry.unique_id)},
            manufacturer=MANUFACTURER,
            model=status.model,
            name=f"{MANUFACTURER} {status.model or 'switcher'}",
            sw_version=status.firmware,
            configuration_url=f"http://{coordinator.client.host}/",
        )

    @property
    def data(self) -> BlustreamData:
        return self.coordinator.data


class BlustreamInputEntity(BlustreamEntity):
    """An entity of one input, named by number."""

    def __init__(
        self, coordinator: BlustreamCoordinator, key: str, number: int
    ) -> None:
        super().__init__(coordinator, f"input_{number}_{key}")
        self.number = number
        self._attr_translation_placeholders = {"input": str(number)}

    @property
    def available(self) -> bool:
        return super().available and self.number in self.data.status.inputs
