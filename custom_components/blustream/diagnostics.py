"""Diagnostics for Blustream."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .coordinator import BlustreamConfigEntry

TO_REDACT = {"mac"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BlustreamConfigEntry
) -> dict[str, Any]:
    data = entry.runtime_data.data
    return {
        "entry": dict(entry.data),
        "status": async_redact_data(asdict(data.status), TO_REDACT),
        "web": asdict(data.web),
    }
