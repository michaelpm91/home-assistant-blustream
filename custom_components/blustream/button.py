"""Button platform for Blustream."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BlustreamConfigEntry, BlustreamCoordinator
from .entity import BlustreamEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class BlustreamButtonDescription(ButtonEntityDescription):
    command: str


BUTTONS: tuple[BlustreamButtonDescription, ...] = (
    BlustreamButtonDescription(
        key="display_on",
        translation_key="display_on",
        command="OUT01 CEC PON",
    ),
    BlustreamButtonDescription(
        key="display_off",
        translation_key="display_off",
        command="OUT01 CEC POFF",
    ),
    BlustreamButtonDescription(
        key="reboot",
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        command="REBOOT",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BlustreamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        BlustreamButton(entry.runtime_data, description) for description in BUTTONS
    )


class BlustreamButton(BlustreamEntity, ButtonEntity):
    entity_description: BlustreamButtonDescription

    def __init__(
        self, coordinator: BlustreamCoordinator, description: BlustreamButtonDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        await self.coordinator.async_command(self.entity_description.command)
