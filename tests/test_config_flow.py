"""Tests for the config flow."""

from __future__ import annotations

from ipaddress import ip_address
from unittest.mock import patch

from custom_components.blustream.const import DOMAIN
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .conftest import HOST, UNIQUE_ID

ZEROCONF = ZeroconfServiceInfo(
    ip_address=ip_address(HOST),
    ip_addresses=[ip_address(HOST)],
    hostname="SW41AB-V3.local.",
    name="SW41AB-V3._http._tcp.local.",
    port=80,
    type="_http._tcp.local.",
    properties={},
)
DHCP = DhcpServiceInfo(ip=HOST, hostname="sw41ab-v3", macaddress="34d0b811b62e")


async def test_user_flow(hass, switcher):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.blustream.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST, CONF_PORT: switcher.port}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Blustream SW41AB-V3"
    assert result["data"] == {CONF_HOST: HOST, CONF_PORT: switcher.port}
    assert result["result"].unique_id == UNIQUE_ID


async def test_user_flow_cannot_connect_then_ok(hass, switcher, unused_tcp_port):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: unused_tcp_port}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    with patch("custom_components.blustream.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST, CONF_PORT: switcher.port}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(hass, switcher, config_entry):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PORT: switcher.port}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_zeroconf_flow(hass, switcher):
    with patch("custom_components.blustream.config_flow.DEFAULT_PORT", switcher.port):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    with patch("custom_components.blustream.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == UNIQUE_ID


async def test_zeroconf_not_reachable(hass, socket_enabled, unused_tcp_port):
    with patch("custom_components.blustream.config_flow.DEFAULT_PORT", unused_tcp_port):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZEROCONF
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_dhcp_updates_host_of_configured_unit(hass, switcher, config_entry):
    moved = DhcpServiceInfo(ip="192.168.1.99", hostname="sw41ab-v3", macaddress="34d0b811b62e")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=moved
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert config_entry.data[CONF_HOST] == "192.168.1.99"


async def test_dhcp_flow(hass, switcher):
    with patch("custom_components.blustream.config_flow.DEFAULT_PORT", switcher.port):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP
        )
    assert result["step_id"] == "discovery_confirm"


async def test_reconfigure(hass, switcher, config_entry):
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_HOST: "192.168.1.99"}
    )
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.blustream.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST, CONF_PORT: switcher.port}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == HOST
