"""Binary sensor platform for Blustream."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BlustreamConfigEntry, BlustreamCoordinator
from .entity import BlustreamEntity, BlustreamInputEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BlustreamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [OutputConnectedSensor(coordinator)]
    entities.extend(
        InputConnectedSensor(coordinator, number) for number in coordinator.data.inputs
    )
    async_add_entities(entities)


class InputConnectedSensor(BlustreamInputEntity, BinarySensorEntity):
    """A source is connected to the input."""

    _attr_translation_key = "input_connected"
    _attr_device_class = BinarySensorDeviceClass.PLUG

    def __init__(self, coordinator: BlustreamCoordinator, number: int) -> None:
        super().__init__(coordinator, "connected", number)

    @property
    def is_on(self) -> bool | None:
        status = self.data.status.inputs.get(self.number)
        return None if status is None else status.connected


class OutputConnectedSensor(BlustreamEntity, BinarySensorEntity):
    """A display is connected to the output."""

    _attr_translation_key = "output_connected"
    _attr_device_class = BinarySensorDeviceClass.PLUG

    def __init__(self, coordinator: BlustreamCoordinator) -> None:
        super().__init__(coordinator, "output_connected")

    @property
    def is_on(self) -> bool | None:
        output = self.data.status.output
        return None if output is None else output.connected
