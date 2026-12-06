# Python Palazzetti API

[![PyPI](https://img.shields.io/pypi/v/pypalazzetti.svg)](https://pypi.org/project/pypalazzetti/)
[![GitHub Release](https://img.shields.io/github/v/release/dotvav/py-palazzetti-api.svg)](https://github.com/dotvav/py-palazzetti-api/releases)
[![Python >=3.10](https://img.shields.io/badge/python-%3E%3D3.10-blue.svg)](https://pypi.org/project/pypalazzetti/)
[![codecov](https://codecov.io/gh/dotvav/py-palazzetti-api/graph/badge.svg)](https://codecov.io/gh/dotvav/py-palazzetti-api)
[![Typed: PEP 561](https://img.shields.io/badge/typed-PEP%20561-blue.svg)](https://peps.python.org/pep-0561/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/github/license/dotvav/py-palazzetti-api.svg)](https://github.com/dotvav/py-palazzetti-api/blob/main/LICENSE)

An async, strictly typed (PEP 561) Python library to monitor and control Palazzetti pellet/wood stoves over the local network through a Palazzetti Connection Box (CBox) or [WPalaControl](https://github.com/Domochip/WPalaControl).

Designed primarily for the [Home Assistant Palazzetti integration](https://www.home-assistant.io/integrations/palazzetti) ([integration source in `home-assistant/core`](https://github.com/home-assistant/core/tree/dev/homeassistant/components/palazzetti)).

## Installation

Requires Python 3.10+.

```bash
pip install pypalazzetti
```

## Architecture

`PalazzettiClient` communicates with the bridge's local HTTP endpoint (`http://<host>/cgi-bin/sendmsg.lua?cmd=...`) using `aiohttp`:

- **Two-tier state model**:
  - **Device info (`connect()` → `GET STDT`)**: static hardware capabilities, firmware versions, MAC address, label, and probe mappings. Fetched once and cached so transient network glitches never trigger back-to-back `GET STDT` + `GET ALLS` calls.
  - **Telemetry (`update_telemetry()` → `GET ALLS`)**: dynamic sensor readings, temperatures, fan speeds, power mode, pellet quantity, and operating status.
- **Serialized command execution**: all HTTP requests are serialized through an internal `asyncio.Lock` to avoid overloading the single-threaded Lua/9600-baud UART bridge on the Connection Box.
- **Timeouts & errors**: requests default to a `25.0s` timeout to tolerate slow UART responses during ignition/heating cycles. Network, timeout, and malformed JSON failures raise `CommunicationError` (and set `connected = False`); unsupported controls or out-of-range values raise `ValidationError`.
- **Diagnostics**: `to_dict(redact=True)` and `to_json(redact=True)` return a snapshot (`device_info` + `telemetry`) with sensitive network/device identifiers redacted.

## Configuration

Optional settings can be passed via `PalazzettiClientConfig`:

| Option | Type | Default | Description |
| --- | --- | --- | --- |
| `request_timeout` | `float` | `25.0` | Total HTTP request timeout in seconds. |
| `pellet_quantity_sanitize` | `bool` | `False` | Keeps `pellet_quantity` monotonically non-decreasing across updates (useful for cumulative consumption sensors in Home Assistant). |

## Usage

### Standalone script

```python
import asyncio
import aiohttp

from pypalazzetti.client import PalazzettiClient


async def main() -> None:
    async with aiohttp.ClientSession() as session:
        client = PalazzettiClient("192.168.1.73", session=session)
        print(f"Connection: {await client.connect()}")
        print(f"Check if online: {await client.is_online()}")
        print(f"Update: {await client.update_telemetry()}")
        print(f"MAC address: {client.mac}")
        print(f"Name: {client.name}")
        print(f"Current temperature: {client.current_temperature}")
        print(f"Target temperature: {client.target_temperature}")
        print(f"Status: {client.status}")
        print(f"Set target temperature: {await client.set_target_temperature(22)}")
        print(f"Min fan speed: {client.min_fan_speed()}")
        print(f"Max fan speed: {client.max_fan_speed()}")
        print(f"Set fan auto: {await client.set_fan_auto()}")
        print(f"Fan speed: {client.current_fan_speed()}")
        for temp in client.list_temperatures():
            print(f"{temp.description_key}={getattr(client, temp.state_property)}")
        print(client.to_json(redact=True))


asyncio.run(main())
```

### Polling & control pattern (Home Assistant style)

```python
import aiohttp

from pypalazzetti.client import PalazzettiClient
from pypalazzetti.config import PalazzettiClientConfig
from pypalazzetti.exceptions import CommunicationError
from pypalazzetti.fan import FanType


async def poll_and_control(host: str, session: aiohttp.ClientSession) -> dict:
    config = PalazzettiClientConfig(
        pellet_quantity_sanitize=True,
        request_timeout=25.0,
    )
    client = PalazzettiClient(host, session=session, config=config)

    # First call fetches static device info (GET STDT) then telemetry (GET ALLS);
    # subsequent polls only execute GET ALLS.
    try:
        await client.update_telemetry()
    except CommunicationError:
        raise

    # Capability-gated controls
    if client.has_fan(FanType.MAIN):
        await client.set_fan_speed(3, FanType.MAIN)
    if client.has_light_control:
        await client.set_light(True)
    if client.has_door_control:
        await client.set_door(False)

    return client.to_dict(redact=True)
```

## Migrating to 0.3.0

Version `0.3.0` removes previously deprecated APIs:

| Removed (`< 0.3.0`) | Replacement (`0.3.0`) |
| --- | --- |
| `client.update_state()` | `client.update_telemetry()` |
| `client.room_temperature` | `client.current_temperature` |
| `client.outlet_temperature` | `client.air_outlet_temperature` |
| `client.fan_speed` | `client.current_fan_speed()` |
| `client.fan_speed_min` / `fan_speed_max` | `client.min_fan_speed()` / `client.max_fan_speed()` |
| `COMMAND_UPDATE_PROPERTIES` / `COMMAND_UPDATE_STATE` | `COMMAND_GET_DEVICE_INFO` / `COMMAND_GET_TELEMETRY` |
| `COMMAND_SET_FAN_SPEED` | `COMMAND_SET_MAIN_FAN_SPEED` |
| `FAN_SILENT` (and `"SILENT"` in `FAN_MODES`) | Use `client.has_fan_silent` / `client.set_fan_silent()` |

## Development

Install development dependencies (with `uv` or `pip`):

```bash
uv sync --extra dev
# or: pip install -e ".[dev]"
```

Run checks and tests:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict pypalazzetti
uv run mypy .
uv run pytest ./tests/ --cov --cov-branch
```
