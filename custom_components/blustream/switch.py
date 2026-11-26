"""Switch platform for Blustream."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import InputStatus
from .coordinator import BlustreamConfigEntry, BlustreamCoordinator, BlustreamData
from .entity import BlustreamEntity, BlustreamInputEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class BlustreamSwitchDescription(SwitchEntityDescription):
    value_fn: Callable[[BlustreamData], bool | None]
    on_command: str
    off_command: str


@dataclass(frozen=True, kw_only=True)
class BlustreamInputSwitchDescription(SwitchEntityDescription):
    value_fn: Callable[[InputStatus], bool]
    # Formatted with the input number.
    on_command: str
    off_command: str


SWITCHES: tuple[BlustreamSwitchDescription, ...] = (
    BlustreamSwitchDescription(
        key="power",
        translation_key="power",
        value_fn=lambda data: data.status.power,
        on_command="PON",
        off_command="POFF",
    ),
    BlustreamSwitchDescription(
        key="output",
        translation_key="output",
        value_fn=lambda data: data.web.output_enabled,
        on_command="OUT 01 ON",
        off_command="OUT 01 OFF",
    ),
    BlustreamSwitchDescription(
        key="auto_switch",
        translation_key="auto_switch",
        value_fn=lambda data: data.status.auto_switch,
        on_command="ENSIGDET",
        off_command="DISSIGDET",
    ),
    BlustreamSwitchDescription(
        key="priority",
        translation_key="priority",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.priority,
        on_command="PRIORITY ON",
        off_command="PRIORITY OFF",
    ),
    BlustreamSwitchDescription(
        key="fallback",
        translation_key="fallback",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.fallback,
        on_command="FALLBACK ON",
        off_command="FALLBACK OFF",
    ),
    BlustreamSwitchDescription(
        key="fast_switch",
        translation_key="fast_switch",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.fast_switch,
        on_command="FASTSWITCH ON",
        off_command="FASTSWITCH OFF",
    ),
    BlustreamSwitchDescription(
        key="auto_standby",
        translation_key="auto_standby",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.auto_standby,
        on_command="AUTO STANDBY ON",
        off_command="AUTO STANDBY OFF",
    ),
    BlustreamSwitchDescription(
        key="audio_breakout",
        translation_key="audio_breakout",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.output.audio_breakout if data.status.output else None,
        on_command="AUDDECON",
        off_command="AUDDECOFF",
    ),
    BlustreamSwitchDescription(
        key="output_cec",
        translation_key="output_cec",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.output.cec if data.status.output else None,
        on_command="OUT 00 CEC ENABLE",
        off_command="OUT 00 CEC DISABLE",
    ),
    BlustreamSwitchDescription(
        key="front_panel_buttons",
        translation_key="front_panel_buttons",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.front_panel_buttons,
        on_command="KEYON",
        off_command="KEYOFF",
    ),
    BlustreamSwitchDescription(
        key="front_panel_ir",
        translation_key="front_panel_ir",
        entity_category=EntityCategory.CONFIG,
        value_fn=lambda data: data.status.front_panel_ir,
        on_command="IRON",
        off_command="IROFF",
    ),
)

INPUT_SWITCHES: tuple[BlustreamInputSwitchDescription, ...] = (
    BlustreamInputSwitchDescription(
        key="enabled",
        translation_key="input_enabled",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        value_fn=lambda status: status.enabled,
        on_command="IN {:02d} ON",
        off_command="IN {:02d} OFF",
    ),
    BlustreamInputSwitchDescription(
        key="cec",
        translation_key="input_cec",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        value_fn=lambda status: status.cec,
        on_command="IN{:02d} CEC ENABLE",
        off_command="IN{:02d} CEC DISABLE",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BlustreamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = [
        BlustreamSwitch(coordinator, description) for description in SWITCHES
    ]
    entities.extend(
        BlustreamInputSwitch(coordinator, description, number)
        for number in coordinator.data.inputs
        for description in INPUT_SWITCHES
    )
    async_add_entities(entities)


class BlustreamSwitch(BlustreamEntity, SwitchEntity):
    entity_description: BlustreamSwitchDescription

    def __init__(
        self, coordinator: BlustreamCoordinator, description: BlustreamSwitchDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.data)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(self.entity_description.on_command)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(self.entity_description.off_command)


class BlustreamInputSwitch(BlustreamInputEntity, SwitchEntity):
    entity_description: BlustreamInputSwitchDescription

    def __init__(
        self,
        coordinator: BlustreamCoordinator,
        description: BlustreamInputSwitchDescription,
        number: int,
    ) -> None:
        super().__init__(coordinator, description.key, number)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        status = self.data.status.inputs.get(self.number)
        return None if status is None else self.entity_description.value_fn(status)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(
            self.entity_description.on_command.format(self.number)
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_command(
            self.entity_description.off_command.format(self.number)
        )
