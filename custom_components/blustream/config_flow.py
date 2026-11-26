"""Config flow for Blustream."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import DEFAULT_PORT, BlustreamClient, BlustreamError, Status
from .const import DOMAIN, MANUFACTURER

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
    }
)


class NotSupported(Exception):
    """The device answered but is not a switcher this integration reads."""


async def _probe(host: str, port: int) -> Status:
    """Read STATUS once."""
    client = BlustreamClient(host, port)
    try:
        status = await client.get_status()
    finally:
        await client.close()
    if not status.mac or not status.inputs or status.output is None:
        raise NotSupported
    return status


class BlustreamConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Blustream."""

    VERSION = 1

    def __init__(self) -> None:
        self._host: str | None = None
        self._status: Status | None = None

    async def _validate(self, host: str, port: int) -> tuple[Status | None, str | None]:
        """Return (status, error)."""
        try:
            return await _probe(host, port), None
        except NotSupported:
            return None, "not_supported"
        except BlustreamError:
            return None, "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error reading %s:%s", host, port)
            return None, "unknown"

    def _title(self, status: Status) -> str:
        return f"{MANUFACTURER} {status.model or 'switcher'}"

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            status, error = await self._validate(host, user_input[CONF_PORT])
            if error:
                errors["base"] = error
            else:
                assert status and status.mac
                await self.async_set_unique_id(format_mac(status.mac))
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: host, CONF_PORT: user_input[CONF_PORT]}
                )
                return self.async_create_entry(
                    title=self._title(status),
                    data={CONF_HOST: host, CONF_PORT: user_input[CONF_PORT]},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        return await self._async_discovered(discovery_info.host)

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        # The MAC block is Blustream's, but covers other products too.
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        return await self._async_discovered(discovery_info.ip)

    async def _async_discovered(self, host: str) -> ConfigFlowResult:
        self._async_abort_entries_match({CONF_HOST: host})
        status, error = await self._validate(host, DEFAULT_PORT)
        if error:
            return self.async_abort(
                reason="not_supported" if error == "not_supported" else "cannot_connect"
            )
        assert status and status.mac
        await self.async_set_unique_id(format_mac(status.mac))
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        self._host = host
        self._status = status
        self.context["title_placeholders"] = {"name": self._title(status)}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._host and self._status
        if user_input is not None:
            return self.async_create_entry(
                title=self._title(self._status),
                data={CONF_HOST: self._host, CONF_PORT: DEFAULT_PORT},
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={
                "name": self._title(self._status),
                "host": self._host,
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            status, error = await self._validate(host, user_input[CONF_PORT])
            if error:
                errors["base"] = error
            else:
                assert status and status.mac
                await self.async_set_unique_id(format_mac(status.mac))
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host, CONF_PORT: user_input[CONF_PORT]}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA, user_input or dict(entry.data)
            ),
            errors=errors,
        )
