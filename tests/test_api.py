"""Tests for the protocol client and parsers."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.blustream.api import (
    BlustreamClient,
    BlustreamCommandError,
    BlustreamConnectionError,
    parse_appdata,
    parse_status,
    parse_tables,
)

from .conftest import APPDATA, HOST, STATUS_LINES
from .fake_switcher import FakeSwitcher, State, render_status


def test_parse_status_capture():
    status = parse_status(STATUS_LINES)
    assert status.model == "SW41AB-V3"
    assert status.firmware == "V1.1.1"
    assert status.mac == "34:D0:B8:11:B6:2E"
    assert status.power and status.auto_switch and status.fast_switch
    assert not (status.priority or status.fallback or status.auto_standby)
    assert status.standby_time == 180
    assert sorted(status.inputs) == [1, 2, 3, 4]
    assert status.inputs[1].trigger_tmds and status.inputs[1].enabled
    assert status.inputs[1].edid == "Default_00"
    assert status.output and status.output.source == 1
    assert status.output.audio_breakout and not status.output.connected


def test_parse_tables_single_space_columns():
    """"Fastswitch Priority" is two columns, "mDNS Name" is one."""
    tables = parse_tables(STATUS_LINES)
    assert tables["Power"][0]["Fastswitch"] == "ON"
    assert tables["Power"][0]["Priority"] == "OFF"
    assert tables["Telnet"][0]["mDNS Name"] == "SW41AB-V3"
    assert tables["InputPort"][0]["Trigger"] == "TMDS Video"
    assert tables["LAN MAC"][0]["LAN MAC"] == "34:D0:B8:11:B6:2E"


def test_fake_renders_the_capture():
    assert render_status(State()) == STATUS_LINES


def test_parse_appdata():
    web = parse_appdata(APPDATA, 4)
    assert web.input_names == {n: f"INPUT {n}" for n in range(1, 5)}
    assert web.edid == {n: 0 for n in range(1, 5)}
    assert web.dip == 15
    assert web.priority_input == 0 and web.fallback_input == 0
    assert web.output_enabled is True
    # "None" means no signal or no display.
    assert web.input_resolution == {}
    assert web.output_resolution is None and web.display_name is None


async def test_status_and_command(switcher: FakeSwitcher):
    client = BlustreamClient(HOST, switcher.port)
    try:
        assert (await client.get_status()).output.source == 1
        assert await client.command("OUT 01 FR 03") == [
            "[SUCCESS]Set output connect from input 03."
        ]
        assert (await client.get_status()).output.source == 3
        with pytest.raises(BlustreamCommandError):
            await client.command("BOGUS")
    finally:
        await client.close()


async def test_other_clients_changes_are_pushed(switcher: FakeSwitcher):
    client = BlustreamClient(HOST, switcher.port)
    messages: list[str] = []
    client.on_message = messages.append
    other = BlustreamClient(HOST, switcher.port)
    try:
        await client.connect()
        await other.command("OUT 01 FR 02")
        await asyncio.sleep(0.05)
        assert messages == ["[SUCCESS]Set output connect from input 02."]
    finally:
        await client.close()
        await other.close()


async def test_status_survives_another_clients_reply(switcher: FakeSwitcher):
    """A prompt ending another client's reply must not cut STATUS short."""
    client = BlustreamClient(HOST, switcher.port)
    try:
        await client.connect()
        original = switcher.handle

        def interleave(command: str) -> list[str]:
            if command == "STATUS":
                switcher.broadcast("[SUCCESS]Set output connect from input 04.")
            return original(command)

        switcher.handle = interleave
        status = await client.get_status()
        assert status.output and status.output.source == 1
    finally:
        await client.close()


async def test_set_source_powers_on(switcher: FakeSwitcher, monkeypatch):
    monkeypatch.setattr("custom_components.blustream.api.POWER_ON_RETRY_INTERVAL", 0)
    switcher.state.power = False
    client = BlustreamClient(HOST, switcher.port)
    try:
        await client.set_source(4)
    finally:
        await client.close()
    assert switcher.state.power and switcher.state.source == 4
    assert switcher.received == ["OUT 01 FR 04", "PON", "OUT 01 FR 04"]


async def test_reconnects_after_drop(switcher: FakeSwitcher):
    client = BlustreamClient(HOST, switcher.port)
    dropped = asyncio.Event()
    client.on_disconnect = dropped.set
    try:
        await client.connect()
        await switcher.drop_clients()
        await asyncio.wait_for(dropped.wait(), 2)
        assert not client.connected
        assert (await client.get_status()).power
    finally:
        await client.close()


async def test_connect_refused(socket_enabled, unused_tcp_port):
    client = BlustreamClient(HOST, unused_tcp_port)
    with pytest.raises(BlustreamConnectionError):
        await client.get_status()
