"""Number platform for Blustream."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BlustreamConfigEntry, BlustreamCoordinator
from .entity import BlustreamEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BlustreamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([StandbyDelayNumber(entry.runtime_data)])


class StandbyDelayNumber(BlustreamEntity, NumberEntity):
    """How long without a signal before auto standby."""

    _attr_translation_key = "standby_delay"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_native_min_value = 30
    _attr_native_max_value = 1800
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: BlustreamCoordinator) -> None:
        super().__init__(coordinator, "standby_delay")

    @property
    def native_value(self) -> int | None:
        return self.data.status.standby_time

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_command(f"AUTO STANDBY DLY {int(value)}")
