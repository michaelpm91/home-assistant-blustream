"""A fake SW41AB-V3 on localhost, framed like the real one.

No echo, CRLF lines, the prompt on its own line, and every reply sent to
every connection. STATUS is rendered in the unit's column layout; with the
default state it matches tests/fixtures/status.txt.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import re

PROMPT = ">SW41AB-V3"
FRAME = "=" * 64


def _row(values: list[str], widths: list[int]) -> str:
    return "".join(v.ljust(w) for v, w in zip(values, widths, strict=True))


@dataclass
class State:
    power: bool = True
    ir: bool = True
    key: bool = True
    auto: bool = True
    fast_switch: bool = True
    priority: bool = False
    fallback: bool = False
    auto_standby: bool = False
    standby_time: int = 180
    source: int = 1
    connected: dict[int, bool] = field(default_factory=lambda: dict.fromkeys(range(1, 5), False))
    enabled: dict[int, bool] = field(default_factory=lambda: dict.fromkeys(range(1, 5), True))
    output_connected: bool = False
    audio_decode: bool = True


def onoff(value: bool) -> str:
    return "ON" if value else "OFF"


def render_status(state: State) -> list[str]:
    w11 = 11
    lines = [
        FRAME,
        "              SW41AB-V3",
        "              FW Version: V1.1.1",
        "",
        _row(
            ["Power", "IR", "Key", "Switch", "Baud", "DiagPrint", "VideoLog",
             "Fastswitch", "Priority", "Fallback", "AutoStandby", "StandbyTime"],
            [w11] * 10 + [16, 15],
        ),
        _row(
            [onoff(state.power), onoff(state.ir), onoff(state.key),
             "Auto" if state.auto else "Manual", "57600", "OFF", "OFF",
             onoff(state.fast_switch), onoff(state.priority), onoff(state.fallback),
             onoff(state.auto_standby), f"{state.standby_time}s"],
            [w11] * 10 + [16, 0],
        ),
        "",
        _row(["InputPort", "EdidIndex", "Connected", "InputEn", "CEC", "Trigger"], [w11] * 5 + [10]),
    ]
    for n in range(1, 5):
        lines.append(
            _row(
                [f"{n:02d}", "Default_00", "Yes" if state.connected[n] else "No",
                 onoff(state.enabled[n]), "OFF", "TMDS Video"],
                [w11] * 5 + [10],
            )
        )
    lines += [
        "",
        _row(["Output", "FromIn", "Connected", "OSP", "CEC", "AudioDecode"], [w11] * 6),
        _row(
            ["1", str(state.source), "Yes" if state.output_connected else "No",
             "SNK", "OFF", onoff(state.audio_decode)],
            [w11] * 5 + [10],
        ),
        "",
        _row(["DHCP", "IP", "Gateway", "SubnetMask"], [16, 16, 16, 15]),
        _row(["ON", "010.000.001.059", "010.000.001.001", "255.255.255.000"], [16, 16, 16, 15]),
        "",
        _row(["Telnet", "Port8000", "mDNS", "mDNS Name"], [16, 16, 16, 15]),
        _row(["23", "ON", "ON", "SW41AB-V3"], [16, 16, 16, 0]),
        "",
        _row(["LAN MAC"], [15]),
        "34:D0:B8:11:B6:2E",
        FRAME,
    ]
    return lines


class FakeSwitcher:
    def __init__(self) -> None:
        self.state = State()
        self.received: list[str] = []
        self._writers: list[asyncio.StreamWriter] = []
        self._server: asyncio.Server | None = None
        self.port = 0

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        for writer in self._writers:
            writer.close()
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    def broadcast(self, *lines: str) -> None:
        data = "".join(f"{line}\r\n" for line in (*lines, PROMPT)).encode()
        for writer in self._writers:
            writer.write(data)

    async def drop_clients(self) -> None:
        for writer in self._writers:
            writer.close()
        self._writers.clear()

    async def _client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self._writers.append(writer)
        writer.write(
            f"{FRAME}\r\n              SW41AB-V3 Video 4x1 Switcher\r\n"
            f"              FW Version: V1.1.1\r\n{FRAME}\r\n{PROMPT}\r\n".encode()
        )
        try:
            while line := await reader.readline():
                command = line.decode().strip()
                if not command:
                    continue
                self.received.append(command)
                reply = self.handle(command)
                if command.upper() == "STATUS":
                    # Only the asker gets STATUS.
                    writer.write(
                        "".join(f"{l}\r\n" for l in (*reply, PROMPT)).encode()
                    )
                else:
                    self.broadcast(*reply)
        except ConnectionError:
            pass
        finally:
            if writer in self._writers:
                self._writers.remove(writer)

    def handle(self, command: str) -> list[str]:
        state = self.state
        upper = command.upper()
        if upper == "STATUS":
            return render_status(state)
        if upper in ("PON", "POFF"):
            state.power = upper == "PON"
            return [f"[SUCCESS]Set system power {'on' if state.power else 'off'}."]
        if match := re.fullmatch(r"OUT\s*0?1?\s*FR\s*(\d+)", upper):
            if not state.power:
                return ["[ERROR]System is power off, please turn it on first."]
            state.source = int(match.group(1))
            return [f"[SUCCESS]Set output connect from input {state.source:02d}."]
        if upper in ("ENSIGDET", "DISSIGDET"):
            state.auto = upper == "ENSIGDET"
            return ["[SUCCESS]Set auto switch."]
        if match := re.fullmatch(r"AUTO STANDBY DLY (\d+)", upper):
            state.standby_time = int(match.group(1))
            return ["[SUCCESS]Set auto standby delay."]
        if match := re.fullmatch(r"IN (\d+) (ON|OFF)", upper):
            state.enabled[int(match.group(1))] = match.group(2) == "ON"
            return ["[SUCCESS]Set input."]
        if re.fullmatch(r"EDID \d+ (DF \d+|CP)", upper) or upper.startswith("GUI"):
            return ["[SUCCESS]Set."]
        return ["[ERROR]Command not found."]
