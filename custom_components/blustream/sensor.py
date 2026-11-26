"""Sensor platform for Blustream."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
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
    entities: list[SensorEntity] = [
        OutputResolutionSensor(coordinator),
        DisplaySensor(coordinator),
    ]
    entities.extend(
        InputResolutionSensor(coordinator, number) for number in coordinator.data.inputs
    )
    async_add_entities(entities)


class InputResolutionSensor(BlustreamInputEntity, SensorEntity):
    """The signal format arriving at an input."""

    _attr_translation_key = "input_resolution"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BlustreamCoordinator, number: int) -> None:
        super().__init__(coordinator, "resolution", number)

    @property
    def native_value(self) -> str | None:
        return self.data.web.input_resolution.get(self.number)


class OutputResolutionSensor(BlustreamEntity, SensorEntity):
    """The signal format leaving the output."""

    _attr_translation_key = "output_resolution"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BlustreamCoordinator) -> None:
        super().__init__(coordinator, "output_resolution")

    @property
    def native_value(self) -> str | None:
        return self.data.web.output_resolution


class DisplaySensor(BlustreamEntity, SensorEntity):
    """The name the connected display reports in its EDID."""

    _attr_translation_key = "display"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BlustreamCoordinator) -> None:
        super().__init__(coordinator, "display")

    @property
    def native_value(self) -> str | None:
        return self.data.web.display_name
