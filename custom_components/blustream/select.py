"""Select platform for Blustream."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import DIP_SOFTWARE
from .const import EDID_COPY, EDID_OPTIONS
from .coordinator import BlustreamConfigEntry, BlustreamCoordinator
from .entity import BlustreamEntity, BlustreamInputEntity

PARALLEL_UPDATES = 1

TRIGGER_5V = "5v"
TRIGGER_TMDS = "tmds"
NONE = "none"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BlustreamConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = [
        SourceSelect(coordinator),
        AutoInputSelect(coordinator, "priority_input", "GUIPRIORITY"),
        AutoInputSelect(coordinator, "fallback_input", "GUIFALLBACK"),
    ]
    for number in coordinator.data.inputs:
        entities.append(EdidSelect(coordinator, number))
        entities.append(TriggerSelect(coordinator, number))
    async_add_entities(entities)


def _labels(entity: BlustreamEntity) -> dict[int, str]:
    """Input labels from the Web-GUI, made unique."""
    labels: dict[int, str] = {}
    for number in entity.data.inputs:
        label = entity.data.input_name(number)
        if label in labels.values():
            label = f"{label} ({number})"
        labels[number] = label
    return labels


class SourceSelect(BlustreamEntity, SelectEntity):
    """The input on the output, by its Web-GUI label."""

    _attr_translation_key = "source"

    def __init__(self, coordinator: BlustreamCoordinator) -> None:
        super().__init__(coordinator, "source")

    @property
    def options(self) -> list[str]:
        return list(_labels(self).values())

    @property
    def current_option(self) -> str | None:
        output = self.data.status.output
        if output is None or output.source is None:
            return None
        return _labels(self).get(output.source)

    async def async_select_option(self, option: str) -> None:
        number = next(n for n, label in _labels(self).items() if label == option)
        await self.coordinator.async_set_source(number)


class AutoInputSelect(BlustreamEntity, SelectEntity):
    """The input auto switching prefers (priority) or falls back to."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: BlustreamCoordinator, key: str, command: str
    ) -> None:
        super().__init__(coordinator, key)
        self._attr_translation_key = key
        self._command = command

    def _value(self) -> int | None:
        web = self.data.web
        return web.priority_input if self._command == "GUIPRIORITY" else web.fallback_input

    @property
    def options(self) -> list[str]:
        return [NONE, *_labels(self).values()]

    @property
    def current_option(self) -> str | None:
        value = self._value()
        if value is None:
            return None
        return NONE if value == 0 else _labels(self).get(value)

    async def async_select_option(self, option: str) -> None:
        number = next(
            (n for n, label in _labels(self).items() if label == option), 0
        )
        await self.coordinator.async_command(f"{self._command} {number}")


class EdidSelect(BlustreamInputEntity, SelectEntity):
    """The EDID an input presents to its source.

    Only settable while the rear EDID DIP switch is at 1111 (software
    control); otherwise the DIP switch sets one EDID for all inputs.
    """

    _attr_translation_key = "edid"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(EDID_OPTIONS.values())

    def __init__(self, coordinator: BlustreamCoordinator, number: int) -> None:
        super().__init__(coordinator, "edid", number)

    @property
    def available(self) -> bool:
        return super().available and self.data.web.dip == DIP_SOFTWARE

    @property
    def current_option(self) -> str | None:
        return EDID_OPTIONS.get(self.data.web.edid.get(self.number, -1))

    async def async_select_option(self, option: str) -> None:
        slot = next(slot for slot, label in EDID_OPTIONS.items() if label == option)
        if slot == EDID_COPY:
            await self.coordinator.async_command(f"EDID {self.number} CP")
        else:
            await self.coordinator.async_command(f"EDID {self.number} DF {slot}")


class TriggerSelect(BlustreamInputEntity, SelectEntity):
    """What counts as an active source for auto switching."""

    _attr_translation_key = "trigger"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_options = [TRIGGER_TMDS, TRIGGER_5V]

    def __init__(self, coordinator: BlustreamCoordinator, number: int) -> None:
        super().__init__(coordinator, "trigger", number)

    @property
    def current_option(self) -> str | None:
        status = self.data.status.inputs.get(self.number)
        if status is None:
            return None
        return TRIGGER_TMDS if status.trigger_tmds else TRIGGER_5V

    async def async_select_option(self, option: str) -> None:
        mode = 2 if option == TRIGGER_TMDS else 1
        await self.coordinator.async_command(f"IN{self.number}SIGTRG{mode}")
