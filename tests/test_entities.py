"""Tests for the entities, against the fake switcher."""

from __future__ import annotations

import asyncio
import json

import pytest

from custom_components.blustream.api import BlustreamClient
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import APPDATA_URL, HOST

SOURCE = "select.blustream_sw41ab_v3_source"
EDID_1 = "select.blustream_sw41ab_v3_input_1_edid"
AUTO_SWITCH = "switch.blustream_sw41ab_v3_auto_switching"
POWER = "switch.blustream_sw41ab_v3_power"
STANDBY_DELAY = "number.blustream_sw41ab_v3_auto_standby_delay"


async def _settle(hass: HomeAssistant) -> None:
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()


async def test_setup_states(hass, setup):
    assert setup.state is ConfigEntryState.LOADED
    state = hass.states.get(SOURCE)
    assert state.state == "INPUT 1"
    assert state.attributes["options"] == ["INPUT 1", "INPUT 2", "INPUT 3", "INPUT 4"]
    assert hass.states.get(POWER).state == STATE_ON
    assert hass.states.get(AUTO_SWITCH).state == STATE_ON
    assert hass.states.get("switch.blustream_sw41ab_v3_fast_switching").state == STATE_ON
    assert hass.states.get("switch.blustream_sw41ab_v3_hdmi_output").state == STATE_ON
    assert hass.states.get("switch.blustream_sw41ab_v3_audio_breakout").state == STATE_ON
    assert hass.states.get(STANDBY_DELAY).state == "180"
    assert hass.states.get(EDID_1).state == "1080p60, 2ch PCM"
    assert hass.states.get(
        "binary_sensor.blustream_sw41ab_v3_input_1_connected"
    ).state == STATE_OFF
    assert hass.states.get("select.blustream_sw41ab_v3_priority_input").state == "none"


async def test_device_info(hass, setup):
    entity = er.async_get(hass).async_get(SOURCE)
    assert entity.unique_id == "34:d0:b8:11:b6:2e_source"
    device = dr.async_get(hass).async_get(entity.device_id)
    assert device.model == "SW41AB-V3"
    assert device.sw_version == "V1.1.1"
    assert device.manufacturer == "Blustream"


async def test_select_source(hass, setup, switcher):
    await hass.services.async_call(
        "select",
        "select_option",
        {ATTR_ENTITY_ID: SOURCE, "option": "INPUT 3"},
        blocking=True,
    )
    assert switcher.state.source == 3
    assert hass.states.get(SOURCE).state == "INPUT 3"


async def test_select_source_from_standby(hass, setup, switcher, monkeypatch):
    monkeypatch.setattr("custom_components.blustream.api.POWER_ON_RETRY_INTERVAL", 0)
    switcher.state.power = False
    await hass.services.async_call(
        "select",
        "select_option",
        {ATTR_ENTITY_ID: SOURCE, "option": "INPUT 2"},
        blocking=True,
    )
    assert switcher.state.power and switcher.state.source == 2


async def test_switch_and_number(hass, setup, switcher):
    await hass.services.async_call(
        "switch", "turn_off", {ATTR_ENTITY_ID: AUTO_SWITCH}, blocking=True
    )
    assert "DISSIGDET" in switcher.received
    assert hass.states.get(AUTO_SWITCH).state == STATE_OFF

    await hass.services.async_call(
        "number", "set_value", {ATTR_ENTITY_ID: STANDBY_DELAY, "value": 600}, blocking=True
    )
    assert switcher.received[-2:] == ["AUTO STANDBY DLY 600", "STATUS"]
    assert hass.states.get(STANDBY_DELAY).state == "600"


async def test_edid_command(hass, setup, switcher):
    await hass.services.async_call(
        "select",
        "select_option",
        {ATTR_ENTITY_ID: EDID_1, "option": "4K60 4:4:4 HDR 10-bit, 7.1ch DTS/Dolby/HD"},
        blocking=True,
    )
    assert "EDID 1 DF 20" in switcher.received

    await hass.services.async_call(
        "select",
        "select_option",
        {ATTR_ENTITY_ID: EDID_1, "option": "Copy from display"},
        blocking=True,
    )
    assert "EDID 1 CP" in switcher.received


@pytest.mark.parametrize("appdata", [{"DIP": "0"}], indirect=True)
async def test_edid_unavailable_unless_dip_software(hass, setup):
    assert hass.states.get(EDID_1).state == STATE_UNAVAILABLE


@pytest.fixture
def appdata(request, appdata):
    """Override fields of the appdata via indirect parametrisation."""
    appdata.update(getattr(request, "param", {}))
    return appdata


async def test_refused_command_raises(hass, setup, switcher):
    switcher.handle = lambda command: (
        ["[ERROR]Command not found."] if command != "STATUS" else type(switcher).handle(switcher, command)
    )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "switch", "turn_on", {ATTR_ENTITY_ID: POWER}, blocking=True
        )


async def test_pushed_change_updates_state(hass, setup, switcher):
    """A change from the Web-GUI or another controller shows up at once."""
    other = BlustreamClient(HOST, switcher.port)
    try:
        await other.command("OUT 01 FR 04")
    finally:
        await other.close()
    await _settle(hass)
    assert hass.states.get(SOURCE).state == "INPUT 4"


async def test_input_labels_from_web_gui(hass, aioclient_mock, config_entry, appdata):
    appdata["In2_NAME"] = "Apple TV"
    aioclient_mock.post(APPDATA_URL, text=json.dumps(appdata))
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert "Apple TV" in hass.states.get(SOURCE).attributes["options"]
    await hass.config_entries.async_unload(config_entry.entry_id)


async def test_web_gui_down_is_tolerated(hass, aioclient_mock, config_entry):
    aioclient_mock.post(APPDATA_URL, exc=TimeoutError())
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SOURCE).state == "Input 1"
    assert hass.states.get(EDID_1).state == STATE_UNAVAILABLE
    await hass.config_entries.async_unload(config_entry.entry_id)


async def test_setup_retries_when_unreachable(hass, config_entry, switcher):
    await switcher.stop()
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
