"""Shared fixtures for the Blustream tests."""

from __future__ import annotations

from collections.abc import AsyncGenerator
import json
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.blustream.const import DOMAIN
from homeassistant.const import CONF_HOST, CONF_PORT

from .fake_switcher import FakeSwitcher

FIXTURES = Path(__file__).parent / "fixtures"
STATUS_LINES = (FIXTURES / "status.txt").read_text().splitlines()
APPDATA = json.loads((FIXTURES / "appdata.json").read_text())
HOST = "127.0.0.1"
APPDATA_URL = f"http://{HOST}/appdata.cgi"
UNIQUE_ID = "34:d0:b8:11:b6:2e"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load the integration under test."""


@pytest.fixture
async def switcher(socket_enabled) -> AsyncGenerator[FakeSwitcher]:
    """A fake switcher on localhost; the harness blocks sockets otherwise."""
    fake = FakeSwitcher()
    await fake.start()
    yield fake
    await fake.stop()


@pytest.fixture
def appdata() -> dict:
    """A mutable copy of the Web-GUI appdata."""
    return dict(APPDATA)


@pytest.fixture
def config_entry(hass, switcher) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=UNIQUE_ID,
        title="Blustream SW41AB-V3",
        data={CONF_HOST: HOST, CONF_PORT: switcher.port},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def setup(hass, config_entry, aioclient_mock, appdata):
    """Set the integration up against the fake switcher and return the entry."""
    aioclient_mock.post(APPDATA_URL, text=json.dumps(appdata))
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    yield config_entry
    await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
