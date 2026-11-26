"""Data update coordinator for Blustream."""

from __future__ import annotations

from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import BlustreamClient, BlustreamCommandError, BlustreamError, Status, WebInfo
from .const import DOMAIN, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

type BlustreamConfigEntry = ConfigEntry[BlustreamCoordinator]


@dataclass(frozen=True)
class BlustreamData:
    status: Status
    web: WebInfo

    @property
    def inputs(self) -> list[int]:
        return sorted(self.status.inputs)

    def input_name(self, number: int) -> str:
        return self.web.input_names.get(number) or f"Input {number}"


class BlustreamCoordinator(DataUpdateCoordinator[BlustreamData]):
    """Polls STATUS and the Web-GUI, and refreshes on pushed changes."""

    config_entry: BlustreamConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: BlustreamConfigEntry, client: BlustreamClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
            # Changes are pushed as one line each; the first refreshes at once
            # and the rest of a burst becomes one more refresh.
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=1.0, immediate=True
            ),
        )
        self.client = client
        client.on_message = self._on_message
        client.on_disconnect = self._on_disconnect

    async def _async_update_data(self) -> BlustreamData:
        try:
            status = await self.client.get_status()
        except BlustreamError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="communication_error",
                translation_placeholders={"error": str(err)},
            ) from err
        # The Web-GUI only adds labels and signal details; keep the last
        # answer when it does not respond.
        web = self.data.web if self.data else WebInfo()
        try:
            web = await self.client.get_web_info(len(status.inputs) or 4)
        except BlustreamError as err:
            _LOGGER.debug("Web-GUI of %s not read: %s", self.client.host, err)
        return BlustreamData(status=status, web=web)

    @callback
    def _on_message(self, line: str) -> None:
        _LOGGER.debug("%s: %s", self.client.host, line)
        self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _on_disconnect(self) -> None:
        # The next refresh reconnects, or marks the entities unavailable.
        self.hass.async_create_task(self.async_request_refresh())

    async def async_command(self, command: str) -> None:
        """Send a command and refresh."""
        try:
            await self.client.command(command)
        except BlustreamCommandError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"command": command, "error": str(err)},
            ) from err
        except BlustreamError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="communication_error",
                translation_placeholders={"error": str(err)},
            ) from err
        finally:
            # Not debounced: the result of a command shows at once.
            await self.async_refresh()

    async def async_set_source(self, source: int) -> None:
        try:
            await self.client.set_source(source)
        except BlustreamError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={
                    "command": f"OUT 01 FR {source:02d}",
                    "error": str(err),
                },
            ) from err
        finally:
            # Not debounced: the result of a command shows at once.
            await self.async_refresh()
