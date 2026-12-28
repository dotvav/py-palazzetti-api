"""Test the PalazzettiClient class."""

import asyncio
import re
import sys
from pathlib import Path
from unittest.mock import patch

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

import aiohttp
import pytest

import pypalazzetti
from pypalazzetti.client import PalazzettiClient
from pypalazzetti.config import PalazzettiClientConfig
from pypalazzetti.exceptions import CommunicationError, ValidationError
from pypalazzetti.fan import FanType
from pypalazzetti.state import _PalazzettiAPIData
from pypalazzetti.temperature import TemperatureDescriptionKey


def stdt_response(device: str = "palazzetti_ginger"):
    with open(f"./tests/mock_json/{device}/GET_STDT.json") as f:
        return f.read()


def alls_response(device: str = "palazzetti_ginger", variant: str | None = None):
    variant_modifier = ("_" + variant) if variant else ""
    with open(f"./tests/mock_json/{device}/GET_ALLS{variant_modifier}.json") as f:
        return f.read()


class MockResponse:
    def __init__(self, status, text):
        self.status = status
        self._text = text

    async def text(self):
        return self._text

    async def __aexit__(self, exc_type, exc, tb):
        pass

    async def __aenter__(self):
        return self


@pytest.fixture
def mock_stdt_response_ok(device: str = "palazzetti_ginger"):
    return MockResponse(status=200, text=stdt_response(device=device))


@pytest.fixture
def mock_alls_response_ok(device: str = "palazzetti_ginger"):
    return MockResponse(status=200, text=alls_response(device=device))


@pytest.fixture
def mock_alls_smaller_pqt(
    device: str = "palazzetti_ginger", variant: str | None = None
):
    return MockResponse(
        status=200, text=alls_response(device=device, variant="smaller_PQT")
    )


@pytest.fixture
def mock_alls_larger_pqt(device: str = "palazzetti_ginger", variant: str | None = None):
    return MockResponse(
        status=200, text=alls_response(device=device, variant="larger_PQT")
    )


async def mock_ready_client(
    device: str = "palazzetti_ginger", variant: str | None = None
):
    client = PalazzettiClient("127.0.0.1")

    # Connect and set device info
    with (
        patch(
            "aiohttp.ClientSession.get",
            return_value=MockResponse(status=200, text=stdt_response(device=device)),
        ),
    ):
        assert await client.connect()

    # Set telemetry
    with (
        patch(
            "aiohttp.ClientSession.get",
            return_value=MockResponse(
                status=200, text=alls_response(device=device, variant=variant)
            ),
        ),
    ):
        assert await client.update_telemetry()

    return client


async def test_connect():
    """Test the connect function."""
    client = PalazzettiClient("127.0.0.1")
    with patch(
        "pypalazzetti.client.PalazzettiClient._execute_command",
        return_value=_PalazzettiAPIData(stdt_response()),
    ) as exec:
        success = await client.connect()

    assert len(exec.mock_calls) == 1
    assert success


async def test_execute_command(mock_stdt_response_ok):
    """Test the _execute_command function"""
    client = PalazzettiClient("127.0.0.1")

    with (
        patch("aiohttp.ClientSession.get", return_value=mock_stdt_response_ok) as get,
    ):
        success = await client._execute_command(command="GET STDT")

    assert len(get.mock_calls) == 1
    assert success


async def test_state_ginger(mock_stdt_response_ok, mock_alls_response_ok):
    """Test the functions that return the state."""
    client = PalazzettiClient("127.0.0.1")

    # Connect and set device info
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_stdt_response_ok),
    ):
        assert await client.connect()

    # Set telemetry
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_response_ok),
    ):
        assert await client.update_telemetry()

    assert client.is_on
    assert not client.is_heating
    assert client.target_temperature == 21
    assert client.host == "127.0.0.1"
    assert client.mac == "40:F3:85:71:23:45"
    assert client.pellet_quantity == 1807
    assert client.power_mode == 3
    assert client.current_fan_speed() == 6
    assert client.status == 51
    assert client.name == "Name"
    temperatures = {
        sensor.description_key: getattr(client, sensor.state_property)
        for sensor in client.list_temperatures()
    }
    assert len(temperatures) == 2
    assert temperatures[TemperatureDescriptionKey.ROOM_TEMP] == 21.5
    assert temperatures[TemperatureDescriptionKey.WOOD_COMBUSTION_TEMP] == 45


async def test_set_fan_speed(mock_stdt_response_ok, mock_alls_response_ok):
    """Test the functions that return the state."""
    client = PalazzettiClient("127.0.0.1")

    # Connect and set device info
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_stdt_response_ok),
    ):
        assert await client.connect()

    # Set telemetry
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_response_ok) as get,
    ):
        assert await client.update_telemetry()
        assert await client.set_fan_speed(0)

    assert get.mock_calls[-1].args[0].split("=")[-1] == "SET RFAN 0"


async def test_pellet_quantity_not_sanitize(
    mock_alls_response_ok,
    mock_alls_smaller_pqt,
    mock_alls_larger_pqt,
):
    client = PalazzettiClient(
        "127.0.0.1", config=PalazzettiClientConfig(pellet_quantity_sanitize=False)
    )

    # Set telemetry
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_response_ok),
    ):
        assert await client.update_telemetry()

    assert client.pellet_quantity == 1807

    # Set a smaller PQT
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_smaller_pqt),
    ):
        assert await client.update_telemetry()
    assert client.pellet_quantity == 1500

    # Set a larger PQT
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_larger_pqt),
    ):
        assert await client.update_telemetry()
    assert client.pellet_quantity == 2000


async def test_pellet_quantity_sanitize(
    mock_alls_response_ok,
    mock_alls_smaller_pqt,
    mock_alls_larger_pqt,
):
    client = PalazzettiClient(
        "127.0.0.1", config=PalazzettiClientConfig(pellet_quantity_sanitize=True)
    )

    # Set telemetry
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_response_ok),
    ):
        assert await client.update_telemetry()

    assert client.pellet_quantity == 1807

    # Set a smaller PQT
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_smaller_pqt),
    ):
        assert await client.update_telemetry()
    assert client.pellet_quantity == 1807

    # Set a larger PQT
    with (
        patch("aiohttp.ClientSession.get", return_value=mock_alls_larger_pqt),
    ):
        assert await client.update_telemetry()
    assert client.pellet_quantity == 2000


@pytest.mark.parametrize(
    "device",
    [
        "jotul_pf911s",
        "palazzetti_aurora",
        "palazzetti_beatrice",
        "palazzetti_emily",
        "palazzetti_et4w",
        "palazzetti_ginger",
        "palazzetti_juliepro2",
    ],
)
async def test_snapshot(device, snapshot):
    """Perform snapshot tests"""
    client = await mock_ready_client(device=device)

    assert client == snapshot
    assert client._state == snapshot


async def test_timeout_raises_communication_error():
    """Test that a request timeout raises CommunicationError and resets connected."""
    client = PalazzettiClient("127.0.0.1")

    with (
        patch("aiohttp.ClientSession.get", side_effect=TimeoutError("Request timeout")),
        pytest.raises(CommunicationError, match=r"API request timed out after 25\.0s"),
    ):
        await client.connect()

    assert not client.connected

    with (
        patch("aiohttp.ClientSession.get", side_effect=TimeoutError("Async timeout")),
        pytest.raises(CommunicationError, match=r"API request timed out after 25\.0s"),
    ):
        await client.update_telemetry()

    assert not client.connected


async def test_update_telemetry_does_not_refetch_device_info_on_reconnect(
    mock_stdt_response_ok,
    mock_alls_response_ok,
):
    """Test that transient poll failure does not trigger GET STDT on next poll."""
    client = PalazzettiClient("127.0.0.1")

    # Initial connect
    with patch(
        "aiohttp.ClientSession.get", return_value=mock_stdt_response_ok
    ) as mock_get:
        assert await client.connect()
        assert len(mock_get.mock_calls) == 1
        assert "GET STDT" in mock_get.mock_calls[0].args[0]

    # First update_telemetry
    with patch(
        "aiohttp.ClientSession.get", return_value=mock_alls_response_ok
    ) as mock_get:
        assert await client.update_telemetry()
        assert len(mock_get.mock_calls) == 1
        assert "GET ALLS" in mock_get.mock_calls[0].args[0]
        assert client.connected

    # Transient network error on poll
    with patch(
        "aiohttp.ClientSession.get",
        side_effect=aiohttp.ClientConnectionError("Connection lost"),
    ):
        with pytest.raises(CommunicationError):
            await client.update_telemetry()
        assert not client.connected

    # Reconnect poll: must ONLY send GET ALLS, never GET STDT
    with patch(
        "aiohttp.ClientSession.get", return_value=mock_alls_response_ok
    ) as mock_get:
        assert await client.update_telemetry()
        assert len(mock_get.mock_calls) == 1
        assert "GET ALLS" in mock_get.mock_calls[0].args[0]
        assert "GET STDT" not in mock_get.mock_calls[0].args[0]
        assert client.connected


async def test_command_serialization_lock():
    """Test that API commands are serialized through the internal lock."""
    client = PalazzettiClient("127.0.0.1")
    execution_order: list[str] = []

    def mock_get(url, *args, **kwargs):
        name = "cmd1" if "GET STDT" in url else "cmd2"
        delay = 0.05 if name == "cmd1" else 0.01

        class DelayedResponse(MockResponse):
            async def text(self):
                await asyncio.sleep(delay)
                execution_order.append(name)
                return stdt_response()

        return DelayedResponse(status=200, text=stdt_response())

    with patch("aiohttp.ClientSession.get", side_effect=mock_get):
        t1 = asyncio.create_task(
            client._execute_command("GET STDT", merge_telemetry=False)
        )
        await asyncio.sleep(0.005)
        t2 = asyncio.create_task(
            client._execute_command("GET ALLS", merge_telemetry=False)
        )
        await asyncio.gather(t1, t2)

    assert execution_order == ["cmd1", "cmd2"]


def test_default_request_timeout():
    """Test default request timeout value in config."""
    config = PalazzettiClientConfig()
    assert config.request_timeout == 25.0


async def test_custom_request_timeout(mock_stdt_response_ok):
    """Test that custom request timeout from config is applied to session.get."""
    config = PalazzettiClientConfig(request_timeout=4.5)
    client = PalazzettiClient("127.0.0.1", config=config)

    with patch(
        "aiohttp.ClientSession.get", return_value=mock_stdt_response_ok
    ) as mock_get:
        await client._execute_command("GET STDT")
        assert len(mock_get.mock_calls) == 1
        timeout_arg = mock_get.mock_calls[0].kwargs.get("timeout")
        assert timeout_arg is not None
        assert timeout_arg.total == 4.5


async def test_light_control():
    """Test light control commands and state properties."""
    client = PalazzettiClient("127.0.0.1")
    stdt_with_light = stdt_response().replace(
        '"HWTYPE": 6,', '"HWTYPE": 6,\n    "LIGHTCONT": 1,'
    )
    alls_with_light = alls_response().replace(
        '"LSTATUS": 51,', '"LSTATUS": 51,\n    "LGHT": 1,'
    )

    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(status=200, text=stdt_with_light),
    ):
        assert await client.connect()

    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(status=200, text=alls_with_light),
    ):
        assert await client.update_telemetry()

    assert client.has_light_control is True
    assert client.light_status == 1
    assert client.is_light_on is True

    # Turn light off
    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(
            status=200, text='{"SUCCESS": true, "DATA": {"LGHT": 0}}'
        ),
    ) as get:
        assert await client.set_light(False)
        assert get.mock_calls[-1].args[0].split("=")[-1] == "SET LGHT 0"
        assert client.is_light_on is False
        assert client.light_status == 0

    # Turn light on
    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(
            status=200, text='{"SUCCESS": true, "DATA": {"LGHT": 1}}'
        ),
    ) as get:
        assert await client.set_light(True)
        assert get.mock_calls[-1].args[0].split("=")[-1] == "SET LGHT 1"
        assert client.is_light_on is True
        assert client.light_status == 1


async def test_light_control_not_available():
    """Test that set_light raises ValidationError when not supported."""
    client = await mock_ready_client()
    assert client.has_light_control is False

    with pytest.raises(ValidationError, match="Light control not available."):
        await client.set_light(True)


async def test_door_control():
    """Test motorized door control commands and state properties."""
    client = PalazzettiClient("127.0.0.1")
    stdt_with_door = stdt_response().replace(
        '"HWTYPE": 6,', '"HWTYPE": 6,\n    "DOORMOTOR": 1,'
    )
    alls_with_door = alls_response().replace(
        '"LSTATUS": 51,', '"LSTATUS": 51,\n    "DOOR": 0,'
    )

    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(status=200, text=stdt_with_door),
    ):
        assert await client.connect()

    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(status=200, text=alls_with_door),
    ):
        assert await client.update_telemetry()

    assert client.has_door_control is True
    assert client.door_status == 0
    assert client.is_door_open is False

    # Open door -> SET DOOR 1
    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(
            status=200, text='{"SUCCESS": true, "DATA": {"DOOR": 1}}'
        ),
    ) as get:
        assert await client.set_door(True)
        assert get.mock_calls[-1].args[0].split("=")[-1] == "SET DOOR 1"
        assert client.is_door_open is True
        assert client.door_status == 1

    # Close door -> SET DOOR 2
    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(
            status=200, text='{"SUCCESS": true, "DATA": {"DOOR": 0}}'
        ),
    ) as get:
        assert await client.set_door(False)
        assert get.mock_calls[-1].args[0].split("=")[-1] == "SET DOOR 2"
        assert client.is_door_open is False
        assert client.door_status == 0

    # Non-zero door status (e.g. moving/open code 2) indicates open
    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"DOOR": 2}}')
    )
    assert client.door_status == 2
    assert client.is_door_open is True


async def test_door_control_not_available():
    """Test that set_door raises ValidationError when not supported."""
    client = await mock_ready_client()
    assert client.has_door_control is False

    with pytest.raises(ValidationError, match="Door control not available."):
        await client.set_door(True)


async def test_light_status_parsing():
    """Test parsing light status with both LGHT and LIGHT keys."""
    client = PalazzettiClient("127.0.0.1")

    # With LGHT key
    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"LGHT": 1}}')
    )
    assert client.light_status == 1
    assert client.is_light_on is True

    # With LIGHT fallback key (normalized to LGHT)
    client._state._telemetry.clear()
    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"LIGHT": 1}}')
    )
    assert client.light_status == 1
    assert client.is_light_on is True

    # Updating LIGHT to 0 properly reflects in light_status without stale shadowing
    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"LIGHT": 0}}')
    )
    assert client.light_status == 0
    assert client.is_light_on is False

    # With neither
    client._state._telemetry.clear()
    assert client.light_status == 0
    assert client.is_light_on is False


async def test_to_dict_and_to_json_formats():
    """Test to_dict and to_json output structures and redaction."""
    client = await mock_ready_client()

    # to_dict produces modern semantic keys without legacy keys
    data = client.to_dict()
    assert "device_info" in data["state"]
    assert "telemetry" in data["state"]
    assert "properties" not in data["state"]
    assert "attributes" not in data["state"]

    # to_json serializes modern semantic keys
    json_str = client.to_json()
    assert '"device_info":' in json_str
    assert '"telemetry":' in json_str
    assert '"properties":' not in json_str
    assert '"attributes":' not in json_str

    # Direct state to_dict
    state_dict = client._state.to_dict()
    assert "device_info" in state_dict
    assert "telemetry" in state_dict
    assert "properties" not in state_dict
    assert "attributes" not in state_dict

    # Redaction
    redacted = client.to_dict(redact=True)
    assert redacted["host"] == "XXXXXXXX"
    assert redacted["state"]["device_info"]["MAC"] == "XXXXXXXX"
    assert redacted["state"]["telemetry"]["MAC"] == "XXXXXXXX"

    json_redacted = client.to_json(redact=True)
    assert '"host": "XXXXXXXX"' in json_redacted
    assert '"MAC": "XXXXXXXX"' in json_redacted

    # Calling with removed legacy keyword arguments raises TypeError
    with pytest.raises(TypeError):
        client.to_dict(legacy=True)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        client.to_dict(legacy_format=True)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        client.to_json(legacy=True)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        client._state.to_dict(legacy=True)  # type: ignore[call-arg]


async def test_removed_deprecated_apis():
    """Test that deprecated methods, properties, and constants have been removed."""
    from pypalazzetti import const

    client = PalazzettiClient("127.0.0.1")

    for attr in (
        "_has_properties",
        "update_state",
        "room_temperature",
        "outlet_temperature",
        "fan_speed",
        "fan_speed_min",
        "fan_speed_max",
    ):
        assert not hasattr(client, attr), f"PalazzettiClient.{attr} should be removed"

    for attr in (
        "_properties",
        "_attributes",
        "merge_properties",
        "merge_state",
    ):
        assert not hasattr(client._state, attr), (
            f"_PalazzettiState.{attr} should be removed"
        )

    for name in (
        "COMMAND_UPDATE_PROPERTIES",
        "COMMAND_UPDATE_STATE",
        "COMMAND_SET_FAN_SPEED",
        "FAN_SILENT",
    ):
        assert not hasattr(const, name), f"const.{name} should be removed"

    assert "SILENT" not in const.FAN_MODES


async def test_update_telemetry(mock_stdt_response_ok, mock_alls_response_ok):
    """Test update_telemetry."""
    client = PalazzettiClient("127.0.0.1")
    with patch("aiohttp.ClientSession.get", return_value=mock_stdt_response_ok):
        assert await client.connect()
    with patch("aiohttp.ClientSession.get", return_value=mock_alls_response_ok):
        assert await client.update_telemetry()
    assert client.connected


async def test_connect_and_update_telemetry_failure():
    """Test connect and update_telemetry when API reports SUCCESS=false."""
    client = PalazzettiClient("127.0.0.1")
    failure = MockResponse(status=200, text='{"SUCCESS": false, "DATA": {}}')

    with patch("aiohttp.ClientSession.get", return_value=failure) as mock_get:
        assert await client.connect() is False
        assert not client.connected
        assert not client._has_device_info
        assert len(mock_get.mock_calls) == 1

    with patch("aiohttp.ClientSession.get", return_value=failure) as mock_get:
        assert await client.update_telemetry() is False
        assert not client.connected
        # Only GET STDT attempted; GET ALLS skipped because connect() failed
        assert len(mock_get.mock_calls) == 1
        assert "GET STDT" in mock_get.mock_calls[0].args[0]


async def test_update_telemetry_without_status(
    mock_stdt_response_ok, mock_alls_response_ok
):
    """Test update_telemetry fails when the response has neither LSTATUS nor STATUS."""
    client = PalazzettiClient("127.0.0.1")
    partial = MockResponse(status=200, text='{"SUCCESS": true, "DATA": {"T1": 20}}')
    null_status = MockResponse(
        status=200, text='{"SUCCESS": true, "DATA": {"LSTATUS": null, "STATUS": null}}'
    )

    with patch("aiohttp.ClientSession.get", return_value=mock_stdt_response_ok):
        assert await client.connect()
    with patch("aiohttp.ClientSession.get", return_value=partial):
        assert await client.update_telemetry() is False
    # The device answered, so the connection itself is fine
    assert client.connected

    with patch("aiohttp.ClientSession.get", return_value=null_status):
        assert await client.update_telemetry() is False
    assert client.connected

    # A full response afterwards recovers
    with patch("aiohttp.ClientSession.get", return_value=mock_alls_response_ok):
        assert await client.update_telemetry()
    assert isinstance(client.is_on, bool)


async def test_state_et4w_cold_and_burning():
    """Test ET4W wood fireplace telemetry without LSTATUS (cold and burning)."""
    client = await mock_ready_client(device="palazzetti_et4w")

    assert client.connected is True
    assert client.name == "Camino Soggiorno"
    assert client.hw_version == "2.2.1"
    assert client.sw_version == "X"
    assert client.status == 0
    assert client.is_on is False
    assert client.is_heating is False
    assert client.has_on_off_switch is False
    assert client.has_target_temperature is False
    assert client.has_power_regulation is True
    assert client.has_pellet_quantity is False
    assert client.has_pellet_level is False
    assert client.has_door_control is True
    assert client.has_light_control is False
    assert client.has_fan(FanType.MAIN) is True
    assert client.has_fan(FanType.LEFT) is False
    assert client.has_fan(FanType.RIGHT) is False
    assert client.has_fan_auto is True
    assert client.has_fan_high is True
    assert client.has_fan_silent is False
    assert client.current_fan_speed() == 7
    assert client.power_mode == 5
    assert client.pellet_quantity == 0
    assert client.door_status == 0
    assert client.is_door_open is False

    temperatures = {
        sensor.description_key: getattr(client, sensor.state_property)
        for sensor in client.list_temperatures()
    }
    assert temperatures == {
        TemperatureDescriptionKey.ROOM_TEMP: 17.7,
        TemperatureDescriptionKey.AIR_OUTLET_TEMP: 17.9,
        TemperatureDescriptionKey.WOOD_COMBUSTION_TEMP: 17.0,
    }

    # Update with lit-fire capture (STATUS remains 0, temperatures and DOOR change)
    with patch(
        "aiohttp.ClientSession.get",
        return_value=MockResponse(
            status=200,
            text=alls_response(device="palazzetti_et4w", variant="burning"),
        ),
    ):
        assert await client.update_telemetry() is True

    assert client.status == 0
    assert client.is_on is False
    assert client.is_heating is False
    assert client.current_temperature == 19.7
    assert client.wood_combustion_temperature == 167.4
    assert client.air_outlet_temperature == 60.3
    assert client.door_status == 3


async def test_status_fallback_and_precedence():
    """Test LSTATUS precedence over STATUS, STATUS fallback, and wood status 501."""
    client = PalazzettiClient("127.0.0.1")
    client._state.merge_device_info(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"STOVETYPE": 1}}')
    )

    # STATUS fallback when LSTATUS is absent (e.g., burning / error / off=501)
    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"STATUS": 504}}')
    )
    assert client.status == 504
    assert client.is_on is True
    assert client.is_heating is True
    assert client.has_on_off_switch is True
    assert client._state.has_error is False

    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"STATUS": 501}}')
    )
    assert client.status == 501
    assert client.is_on is False
    assert client.is_heating is False
    assert client.has_on_off_switch is True
    assert client._state.is_product_on is False

    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"STATUS": 1239}}')
    )
    assert client.status == 1239
    assert client.has_on_off_switch is False
    assert client._state.has_error is True

    # Explicit null LSTATUS falls back to STATUS; null STATUS/SETP/PQT default safely
    client._state.merge_telemetry(
        _PalazzettiAPIData(
            '{"SUCCESS": true, "DATA": {"LSTATUS": null, "STATUS": 504}}'
        )
    )
    assert client.status == 504
    assert client.is_heating is True

    client._state.merge_telemetry(
        _PalazzettiAPIData(
            '{"SUCCESS": true, "DATA": {"LSTATUS": null, "STATUS": null, "SETP": null, "PQT": null}}'
        )
    )
    assert client.status == 0
    assert client._state.is_product_on is False
    assert client.has_target_temperature is False
    assert client.has_pellet_quantity is False

    # LSTATUS takes precedence over STATUS, even when LSTATUS is 0
    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"STATUS": 9, "LSTATUS": 51}}')
    )
    assert client.status == 51
    assert client.is_on is True

    client._state.merge_telemetry(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"STATUS": 9, "LSTATUS": 0}}')
    )
    assert client.status == 0
    assert client.is_on is False
    assert client.is_heating is False


async def test_is_online(mock_stdt_response_ok):
    """Test is_online triggers initial connect and queries GET STAT."""
    client = PalazzettiClient("127.0.0.1")
    stat_ok = MockResponse(status=200, text='{"SUCCESS": true, "DATA": {}}')
    stat_fail = MockResponse(status=200, text='{"SUCCESS": false, "DATA": {}}')

    with patch(
        "aiohttp.ClientSession.get",
        side_effect=[mock_stdt_response_ok, stat_ok],
    ) as mock_get:
        assert await client.is_online() is True
        assert len(mock_get.mock_calls) == 2
        assert "GET STDT" in mock_get.mock_calls[0].args[0]
        assert "GET STAT" in mock_get.mock_calls[1].args[0]

    # Subsequent call skips GET STDT
    with patch("aiohttp.ClientSession.get", return_value=stat_fail) as mock_get:
        assert await client.is_online() is False
        assert len(mock_get.mock_calls) == 1
        assert "GET STAT" in mock_get.mock_calls[0].args[0]


async def test_invalid_json_raises_communication_error():
    """Test that invalid JSON responses raise CommunicationError."""
    client = PalazzettiClient("127.0.0.1")
    client.connected = True

    with (
        patch(
            "aiohttp.ClientSession.get",
            return_value=MockResponse(status=200, text="not-valid-json"),
        ),
        pytest.raises(CommunicationError, match="Invalid API response"),
    ):
        await client.connect()

    assert not client.connected


async def test_multi_fan_capabilities_and_controls():
    """Test fan queries and controls for MAIN, LEFT, RIGHT, and unsupported fans."""
    client = PalazzettiClient("127.0.0.1")
    client._state.merge_device_info(
        _PalazzettiAPIData('{"SUCCESS": true, "DATA": {"FAN2TYPE": 4, "FAN2MODE": 3}}')
    )
    client._state.merge_telemetry(
        _PalazzettiAPIData(
            '{"SUCCESS": true, "DATA": {'
            '"F2L": 2, "F3L": 3, "F4L": 1, '
            '"FANLMINMAX": [0, 5, 1, 4, 2, 3]}}'
        )
    )

    assert client.has_fan(FanType.MAIN) is True
    assert client.has_fan(FanType.LEFT) is True
    assert client.has_fan(FanType.RIGHT) is True
    assert client.has_fan(FanType.FUMES) is False

    assert client.current_fan_speed(FanType.MAIN) == 2
    assert client.current_fan_speed(FanType.LEFT) == 3
    assert client.current_fan_speed(FanType.RIGHT) == 1
    assert client.current_fan_speed(FanType.FUMES) == 0

    assert client.min_fan_speed(FanType.MAIN) == 0
    assert client.min_fan_speed(FanType.LEFT) == 1
    assert client.min_fan_speed(FanType.RIGHT) == 2
    assert client.min_fan_speed(FanType.FUMES) == 0

    assert client.max_fan_speed(FanType.MAIN) == 5
    assert client.max_fan_speed(FanType.LEFT) == 4
    assert client.max_fan_speed(FanType.RIGHT) == 3
    assert client.max_fan_speed(FanType.FUMES) == 1

    ok = MockResponse(status=200, text='{"SUCCESS": true, "DATA": {}}')
    with patch("aiohttp.ClientSession.get", return_value=ok) as mock_get:
        assert await client.set_fan_speed(3, FanType.LEFT) is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "SET FN3L 3"

        assert await client.set_fan_speed(2, FanType.RIGHT) is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "SET FN4L 2"

        assert await client.set_fan_silent() is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "SET SLNT 1"

        assert await client.set_fan_high() is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "SET RFAN 6"

        assert await client.set_fan_auto() is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "SET RFAN 7"

    with pytest.raises(ValidationError, match="not available"):
        await client.set_fan_speed(1, FanType.FUMES)

    with pytest.raises(ValidationError, match="out of range"):
        await client.set_fan_speed(99, FanType.MAIN)


async def test_set_target_temperature():
    """Test set_target_temperature in-range and out-of-range handling."""
    client = await mock_ready_client()
    ok = MockResponse(status=200, text='{"SUCCESS": true, "DATA": {"SETP": 22}}')

    with patch("aiohttp.ClientSession.get", return_value=ok) as mock_get:
        assert await client.set_target_temperature(22) is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "SET SETP 22"
        assert client.target_temperature == 22

    with patch("aiohttp.ClientSession.get", return_value=ok) as mock_get:
        assert await client.set_target_temperature(1) is False
        assert await client.set_target_temperature(99) is False
        assert len(mock_get.mock_calls) == 0


async def test_set_power_mode():
    """Test set_power_mode valid and out-of-range values."""
    client = await mock_ready_client()
    ok = MockResponse(status=200, text='{"SUCCESS": true, "DATA": {"PWR": 4}}')

    with patch("aiohttp.ClientSession.get", return_value=ok) as mock_get:
        assert await client.set_power_mode(4) is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "SET POWR 4"
        assert client.power_mode == 4

    with pytest.raises(ValidationError, match="Power mode"):
        await client.set_power_mode(0)

    with pytest.raises(ValidationError, match="Power mode"):
        await client.set_power_mode(6)


async def test_set_on_off():
    """Test set_on for turning stove on, off, and when switch is unavailable."""
    client = await mock_ready_client()
    ok = MockResponse(status=200, text='{"SUCCESS": true, "DATA": {}}')

    with patch("aiohttp.ClientSession.get", return_value=ok) as mock_get:
        assert await client.set_on(True) is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "CMD ON"

        assert await client.set_on(False) is True
        assert mock_get.mock_calls[-1].args[0].split("=")[-1] == "CMD OFF"

    # STOVETYPE 8 has no on/off switch
    client._state._device_info["STOVETYPE"] = 8
    with pytest.raises(ValidationError, match="Main operation switch not available."):
        await client.set_on(True)


async def test_state_merge_failures_and_version_comparison():
    """Test state merge failure return values and version comparison tie-breaker."""
    client = PalazzettiClient("127.0.0.1")
    fail = _PalazzettiAPIData('{"SUCCESS": false, "DATA": {"X": 1}}')

    assert client._state.merge_device_info(fail) is False
    assert client._state.merge_telemetry(fail) is False
    assert client._state._compare_versions("2.1", "2.1.1") < 0
    assert client._state._compare_versions("2.1.1", "2.1.1") == 0


async def test_temperatures_hydro_and_air_outlet():
    """Test temperature listing for hydro stoves and air outlet probes."""
    client = PalazzettiClient("127.0.0.1")
    client._state.merge_device_info(
        _PalazzettiAPIData(
            '{"SUCCESS": true, "DATA": {'
            '"STOVETYPE": 2, "UICONFIG": 1, "MAINTPROBE": 0, "FAN2TYPE": 2}}'
        )
    )
    client._state.merge_telemetry(
        _PalazzettiAPIData(
            '{"SUCCESS": true, "DATA": {'
            '"T1": 55.0, "T2": 48.0, "T3": 0.0, "T4": 32.0, "T5": 21.0}}'
        )
    )

    temps = client.list_temperatures()
    assert [(t.state_property, t.description_key) for t in temps] == [
        ("T2", TemperatureDescriptionKey.RETURN_WATER_TEMP),
        ("T4", TemperatureDescriptionKey.AIR_OUTLET_TEMP),
        ("T1", TemperatureDescriptionKey.T1_HYDRO_TEMP),
        ("T2", TemperatureDescriptionKey.T2_HYDRO_TEMP),
    ]
    assert client.current_temperature == 48.0

    # Hydro UICONFIG 3 -> tank water temp
    client._state._device_info["UICONFIG"] = 3
    assert (
        client.list_temperatures()[0].description_key
        == TemperatureDescriptionKey.TANK_WATER_TEMP
    )

    # Hydro UICONFIG 10 -> T5 probe, room temp description
    client._state._device_info["UICONFIG"] = 10
    first = client.list_temperatures()[0]
    assert first.state_property == "T5"
    assert first.description_key == TemperatureDescriptionKey.ROOM_TEMP
    assert client.current_temperature == 21.0


def test_version_consistency():
    """Test that package version matches pyproject.toml and CHANGELOG.md."""
    root = Path(__file__).resolve().parent.parent
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == pypalazzetti.__version__

    changelog_text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(
        rf"^##\s+{re.escape(pypalazzetti.__version__)}(?:\s|$)",
        changelog_text,
        re.MULTILINE,
    )
