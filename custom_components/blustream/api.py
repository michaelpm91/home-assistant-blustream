"""Client for Blustream SW-series HDMI switchers. No Home Assistant imports.

Control is over the raw TCP port (8000 by default; telnet on 23 takes the same
commands). There is no login. On connect the switcher prints a banner ending
in its prompt, ``>SW41AB-V3``. Commands are not echoed: the reply is one or
more CRLF-terminated lines followed by the prompt on its own line. Every
connection receives the replies to every client's commands, so changes made
from the Web-GUI or another controller arrive as unsolicited lines.

The Web-GUI's ``/appdata.cgi`` adds what STATUS lacks (input labels, EDID
slots, signal details, the EDID DIP switch). It needs no login.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
import json
import logging
import re

import aiohttp

_LOGGER = logging.getLogger(__name__)

DEFAULT_PORT = 8000
CONNECT_TIMEOUT = 10.0
COMMAND_TIMEOUT = 10.0
HTTP_TIMEOUT = 10.0
# Source changes are retried for this long after powering on from standby.
POWER_ON_TIMEOUT = 15.0
POWER_ON_RETRY_INTERVAL = 0.5

# The EDID DIP switch value that hands EDID control to commands.
DIP_SOFTWARE = 15

_PROMPT = re.compile(r"^>(\S+)$")
_FIRMWARE = re.compile(r"FW Version:\s*(\S+)")
_FAILURE = re.compile(r"^\[(ERROR|FAIL)\]")
# Column names and values contain single spaces (``mDNS Name``, ``TMDS
# Video``); columns are separated by two or more.
_COLUMN = re.compile(r"\S+(?: \S+)*")
_TRAILING_NUMBER = re.compile(r"(\d+)\s*$")


class BlustreamError(Exception):
    """Base class for client errors."""


class BlustreamConnectionError(BlustreamError):
    """Connect, send or response timeout failure."""


class BlustreamProtocolError(BlustreamError):
    """Unparseable response."""


class BlustreamCommandError(BlustreamError):
    """The switcher replied ``[ERROR]...`` or ``[FAIL]...``."""


@dataclass(frozen=True)
class InputStatus:
    connected: bool
    enabled: bool
    cec: bool
    # True: TMDS video; False: 5V hot plug.
    trigger_tmds: bool
    edid: str


@dataclass(frozen=True)
class OutputStatus:
    source: int | None
    connected: bool
    cec: bool
    audio_breakout: bool


@dataclass(frozen=True)
class Status:
    """Parsed STATUS reply."""

    model: str | None
    firmware: str | None
    mac: str | None
    power: bool
    front_panel_ir: bool
    front_panel_buttons: bool
    auto_switch: bool
    fast_switch: bool
    priority: bool
    fallback: bool
    auto_standby: bool
    standby_time: int | None
    inputs: dict[int, InputStatus] = field(default_factory=dict)
    output: OutputStatus | None = None


@dataclass(frozen=True)
class WebInfo:
    """What the Web-GUI reports beyond STATUS."""

    input_names: dict[int, str] = field(default_factory=dict)
    edid: dict[int, int] = field(default_factory=dict)
    input_resolution: dict[int, str] = field(default_factory=dict)
    output_resolution: str | None = None
    display_name: str | None = None
    output_enabled: bool | None = None
    dip: int | None = None
    # Input number, 0 for none.
    priority_input: int | None = None
    fallback_input: int | None = None


def _on(value: str | None) -> bool:
    return (value or "").strip().upper() in ("ON", "YES", "AUTO")


def parse_tables(lines: list[str]) -> dict[str, list[dict[str, str]]]:
    """Return STATUS tables keyed by their first column name.

    Rows are sliced at the header's column offsets. A value that runs into the
    next column moves that boundary to the end of the value.
    """
    tables: dict[str, list[dict[str, str]]] = {}
    block: list[str] = []
    for line in [*lines, ""]:
        if line.strip() and not line.startswith("="):
            block.append(line.rstrip())
            continue
        if len(block) >= 2 and "FW Version" not in "".join(block):
            header, *rows = block
            columns = _columns(header, rows)
            tables[columns[0][1]] = [_slice(row, columns) for row in rows]
        block = []
    return tables


def _columns(header: str, rows: list[str]) -> list[tuple[int, str]]:
    """Return (offset, name) per column.

    Columns are usually two or more spaces apart, but a name that fills its
    column is followed by one (``Fastswitch Priority``), as are the words of
    one name (``mDNS Name``). A word after a single space starts a column
    only if every row has a value starting there too.
    """
    columns: list[tuple[int, str]] = []
    for match in _COLUMN.finditer(header):
        start = match.start()
        for word in re.finditer(r"\S+", match.group()):
            offset = start + word.start()
            if word.start() and all(
                offset < len(row) and row[offset - 1] == " " and row[offset] != " "
                for row in rows
            ):
                columns.append((offset, word.group()))
            elif columns and word.start():
                position, name = columns[-1]
                columns[-1] = (position, f"{name} {word.group()}")
            else:
                columns.append((offset, word.group()))
    return columns


def _slice(row: str, columns: list[tuple[int, str]]) -> dict[str, str]:
    values: dict[str, str] = {}
    start = 0
    for index, (_, name) in enumerate(columns):
        if index + 1 < len(columns):
            end = columns[index + 1][0]
            while 0 < end < len(row) and row[end - 1] != " ":
                end += 1
        else:
            end = len(row)
        values[name] = row[start:end].strip()
        start = end
    return values


def parse_status(lines: list[str]) -> Status:
    """Parse the reply to STATUS."""
    firmware = model = None
    for line in lines:
        if match := _FIRMWARE.search(line):
            firmware = match.group(1)
            break
        if line.strip() and not line.startswith("=") and model is None:
            model = line.strip().split()[0]

    tables = parse_tables(lines)
    try:
        system = tables["Power"][0]
    except (KeyError, IndexError) as err:
        raise BlustreamProtocolError("STATUS has no system table") from err

    inputs = {
        int(row["InputPort"]): InputStatus(
            connected=_on(row.get("Connected")),
            enabled=_on(row.get("InputEn", "ON")),
            cec=_on(row.get("CEC")),
            trigger_tmds="TMDS" in row.get("Trigger", "").upper(),
            edid=row.get("EdidIndex", ""),
        )
        for row in tables.get("InputPort", [])
        if row.get("InputPort", "").isdigit()
    }
    output = None
    if rows := tables.get("Output"):
        row = rows[0]
        source = row.get("FromIn", "")
        output = OutputStatus(
            source=int(source) if source.isdigit() else None,
            connected=_on(row.get("Connected")),
            cec=_on(row.get("CEC")),
            audio_breakout=_on(row.get("AudioDecode")),
        )
    standby = _TRAILING_NUMBER.search(system.get("StandbyTime", "").rstrip("s"))
    mac_rows = tables.get("LAN MAC") or [{}]

    return Status(
        model=model,
        firmware=firmware,
        mac=mac_rows[0].get("LAN MAC") or None,
        power=_on(system.get("Power")),
        front_panel_ir=_on(system.get("IR")),
        front_panel_buttons=_on(system.get("Key")),
        auto_switch=_on(system.get("Switch")),
        fast_switch=_on(system.get("Fastswitch")),
        priority=_on(system.get("Priority")),
        fallback=_on(system.get("Fallback")),
        auto_standby=_on(system.get("AutoStandby")),
        standby_time=int(standby.group(1)) if standby else None,
        inputs=inputs,
        output=output,
    )


def _int(value: object) -> int | None:
    try:
        return int(str(value))
    except ValueError:
        return None


def _text(value: object) -> str | None:
    text = str(value or "").strip()
    return None if text in ("", "None") else text


def parse_appdata(data: dict[str, object], inputs: int) -> WebInfo:
    """Parse the Web-GUI's appdata JSON."""
    numbers = range(1, inputs + 1)
    return WebInfo(
        input_names={
            n: name for n in numbers if (name := _text(data.get(f"In{n}_NAME")))
        },
        edid={
            n: edid for n in numbers if (edid := _int(data.get(f"EdidIn{n}"))) is not None
        },
        input_resolution={
            n: res for n in numbers if (res := _text(data.get(f"In{n}_Res")))
        },
        output_resolution=_text(data.get("Out_Res")),
        display_name=_text(data.get("nameout")),
        output_enabled=None if (on := _int(data.get("Out_on"))) is None else on == 1,
        dip=_int(data.get("DIP")),
        priority_input=_int(data.get("Priority")),
        fallback_input=_int(data.get("FB")),
    )


class BlustreamClient:
    """One persistent connection to the control port.

    A single reader task handles all input. Lines that arrive while no
    command is waiting, such as changes made by other clients, go to
    ``on_message``. Commands are serialised.
    """

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_PORT,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self._session = session
        self.on_message: Callable[[str], None] | None = None
        self.on_disconnect: Callable[[], None] | None = None
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()
        self._ready = asyncio.Event()
        self._pending: asyncio.Future[list[str]] | None = None
        self._lines: list[str] = []
        self._complete: Callable[[list[str]], bool] = lambda lines: True

    @property
    def connected(self) -> bool:
        return self._task is not None and not self._task.done()

    async def connect(self) -> None:
        if self.connected:
            return
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), CONNECT_TIMEOUT
            )
        except (OSError, TimeoutError) as err:
            raise BlustreamConnectionError(
                f"Cannot connect to {self.host}:{self.port}: {err}"
            ) from err
        self._ready.clear()
        self._task = asyncio.get_running_loop().create_task(self._read_loop())
        # The banner ends with the prompt. Commands sent before it are lost.
        try:
            await asyncio.wait_for(self._ready.wait(), CONNECT_TIMEOUT)
        except TimeoutError:
            _LOGGER.debug("No prompt from %s, continuing", self.host)

    async def close(self) -> None:
        task, self._task = self._task, None
        if task:
            task.cancel()
        if self._writer:
            self._writer.close()
            self._writer = None

    async def _read_loop(self) -> None:
        assert self._reader
        try:
            while line := await self._reader.readline():
                self._handle_line(line.decode("ascii", "replace").rstrip("\r\n"))
        except (OSError, asyncio.IncompleteReadError) as err:
            _LOGGER.debug("Connection to %s lost: %s", self.host, err)
        finally:
            if self._pending and not self._pending.done():
                self._pending.set_exception(
                    BlustreamConnectionError("Connection closed")
                )
            if self._task is asyncio.current_task():
                self._task = None
                if self.on_disconnect:
                    self.on_disconnect()

    def _handle_line(self, line: str) -> None:
        if _PROMPT.match(line.strip()):
            self._ready.set()
            if (
                self._pending
                and not self._pending.done()
                and self._complete(self._lines)
            ):
                self._pending.set_result(self._lines)
            return
        if not self._ready.is_set():
            # The connect banner.
            return
        if self._pending and not self._pending.done():
            self._lines.append(line)
        elif line.strip() and self.on_message:
            self.on_message(line)

    async def _request(
        self, command: str, complete: Callable[[list[str]], bool]
    ) -> list[str]:
        """Send a command and return the lines up to the prompt ending it.

        ``complete`` decides whether the lines so far are the whole reply; a
        prompt that ends another client's reply is skipped.
        """
        async with self._lock:
            await self.connect()
            assert self._writer
            self._lines = []
            self._complete = complete
            self._pending = asyncio.get_running_loop().create_future()
            try:
                self._writer.write(f"{command}\r\n".encode("ascii"))
                await self._writer.drain()
                return await asyncio.wait_for(self._pending, COMMAND_TIMEOUT)
            except TimeoutError as err:
                raise BlustreamConnectionError(f"No reply to {command}") from err
            except OSError as err:
                await self.close()
                raise BlustreamConnectionError(str(err)) from err
            finally:
                self._pending = None

    async def command(self, command: str) -> list[str]:
        """Send a command and return its reply lines."""
        lines = await self._request(command, bool)
        for line in lines:
            if _FAILURE.match(line):
                raise BlustreamCommandError(line)
        return lines

    async def get_status(self) -> Status:
        lines = await self._request(
            "STATUS",
            # Complete only after the closing frame, so the prompt ending
            # another client's reply cannot cut it short.
            lambda lines: sum(line.startswith("=") for line in lines) >= 2,
        )
        # Drop anything another client's command produced before it.
        start = next(i for i, line in enumerate(lines) if line.startswith("="))
        return parse_status(lines[start:])

    async def get_web_info(self, inputs: int) -> WebInfo:
        if self._session is None:
            raise BlustreamConnectionError("No HTTP session")
        try:
            async with self._session.post(
                f"http://{self.host}/appdata.cgi",
                data="appdata",
                headers={"Content-Type": "text/html"},
                timeout=aiohttp.ClientTimeout(total=HTTP_TIMEOUT),
            ) as response:
                response.raise_for_status()
                text = await response.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise BlustreamConnectionError(f"Web-GUI: {err}") from err
        try:
            data = json.loads(text.replace("\r", "").replace("\n", ""))
        except ValueError as err:
            raise BlustreamProtocolError("Web-GUI sent invalid JSON") from err
        return parse_appdata(data, inputs)

    async def set_source(self, source: int, power_on: bool = True) -> None:
        """Select a source, powering on from standby if needed."""
        command = f"OUT 01 FR {source:02d}"
        try:
            await self.command(command)
            return
        except BlustreamCommandError as err:
            if not power_on or "power" not in str(err).lower():
                raise
        await self.command("PON")
        deadline = asyncio.get_running_loop().time() + POWER_ON_TIMEOUT
        while True:
            await asyncio.sleep(POWER_ON_RETRY_INTERVAL)
            try:
                await self.command(command)
                return
            except BlustreamCommandError:
                if asyncio.get_running_loop().time() > deadline:
                    raise
