# Changelog

## 0.3.1
* Add baseline support for ET4W wood-burning fireplaces (`CBTYPE: "ET4W"`, `STOVETYPE: 7`): accept either `LSTATUS` or `STATUS` in `update_telemetry()`, fall back from `LSTATUS` to `STATUS` in state properties (`status`, `is_on`, `is_heating`, `has_error`, `has_on_off_switch`), and add ET4W test fixtures and snapshots ([#21](https://github.com/dotvav/py-palazzetti-api/issues/21))
* Add wood off code `501` to `OFF_STATUSES`
* Expose capability properties `has_pellet_quantity`, `has_target_temperature`, and `has_power_regulation` on `PalazzettiClient`, and default missing `SETP` to `0` in `has_target_temperature`
* Fix `update_telemetry()` returning `True` when the telemetry response has neither `LSTATUS` nor `STATUS`, which made `is_on`, `is_heating`, `has_on_off_switch` and `has_error` raise `KeyError` ([#17](https://github.com/dotvav/py-palazzetti-api/issues/17))

## 0.3.0
* BREAKING CHANGE: Remove deprecated `PalazzettiClient` methods and properties: `update_state()` (use `update_telemetry()`), `fan_speed` (use `current_fan_speed()`), `fan_speed_min` (use `min_fan_speed()`), `fan_speed_max` (use `max_fan_speed()`), `room_temperature` (use `current_temperature`), `outlet_temperature` (use `air_outlet_temperature`), and `_has_properties` (use `_has_device_info`)
* BREAKING CHANGE: Remove deprecated `_PalazzettiState` methods and properties: `merge_properties()` (use `merge_device_info()`), `merge_state()` (use `merge_telemetry()`), `_properties` (use `_device_info`), and `_attributes` (use `_telemetry`)
* BREAKING CHANGE: Remove deprecated constants from `pypalazzetti.const`: `COMMAND_UPDATE_PROPERTIES` (use `COMMAND_GET_DEVICE_INFO`), `COMMAND_UPDATE_STATE` (use `COMMAND_GET_TELEMETRY`), `COMMAND_SET_FAN_SPEED` (use `COMMAND_SET_MAIN_FAN_SPEED`), and `FAN_SILENT` (also removed from `FAN_MODES`)
* Migrate packaging metadata to PEP 621 `pyproject.toml`, remove legacy `setup.py`/`setup.cfg`/`requirements*.txt`, and add CI/release version consistency checks

## 0.2.1
* Add PEP 561 `py.typed` marker and package it in both sdist and wheel distributions
* Fix `mypy --strict` errors in `pypalazzetti/state.py` and enable strict mypy checking in `pyproject.toml` and CI

## 0.2.0
* BREAKING CHANGE: Remove legacy output format (`properties`, `attributes`) from `to_dict()` and `to_json()`. Output now strictly uses semantic keys (`device_info`, `telemetry`).
* Clean up `to_dict(redact: bool = False)` and `to_json(redact: bool = False)` signatures by removing legacy compatibility arguments.

## 0.1.24
* Refactor internal state storage: rename `_properties` to `_device_info` and `_attributes` to `_telemetry`
* Introduce `COMMAND_GET_DEVICE_INFO` and `COMMAND_GET_TELEMETRY` constants with backward-compatible aliases
* Add `merge_device_info()` and `merge_telemetry()` methods with deprecated `merge_properties()` and `merge_state()` aliases
* Add `update_telemetry()` client method alias
* Add `legacy_format` keyword-only parameter to `to_dict()` and `to_json()` to support modern `device_info`/`telemetry` keys while preserving legacy `properties`/`attributes` by default
* Fix static typing annotations and mypy issues

## 0.1.23
* Add support for light control (`has_light_control`, `light_status`, `is_light_on`, `set_light`) with `SET LGHT`
* Support both `LGHT` and `LIGHT` attribute keys when parsing CBox status
* Add support for motorized door control (`has_door_control`, `door_status`, `is_door_open`, `set_door`) with `SET DOOR`

## 0.1.22
* Increase default HTTP `request_timeout` from 10.0s to 25.0s to accommodate slow CBOX serial responses
* Improve timeout error message to include the configured timeout duration

## 0.1.21
* Add configurable HTTP request timeout (`request_timeout`, default 10.0s) and catch `TimeoutError`
* Do not re-fetch static properties (`GET STDT`) on transient polling failures
* Serialize CBOX API commands using an `asyncio.Lock`

## 0.1.20
* Fix a bug where a parameter 0 is treated as no parameter. For example, it was not possible to set the fan speed to 0.


## 0.1.19
* Rename fans LEFT and RIGHT instead of SECOND and THIRD
* Create syrupy snapshot tests

## 0.1.18
* Bugfix: missing current_fan_speed function

## 0.1.17
* Second and third fans control
* Code quality improvements

## 0.1.16
* Fix the silent mode
* Make fan speed 0 available
* Fix a bug that throws an exception when listing the temperatiures on hydro stoves (issue #6)

## 0.1.15
* Add more devices for test mocks
* Sanitize the pellets quantity to prevent the value from decreasing
* Bugfix: distinguish fan speed 0 from silent
* Bugfix: redact the wifi address when a redacted json is requested

## 0.1.14
* Make status codes lower case
* Add `to_dict` function, allow to redact sensitive info
* Allows an `aiohttp.ClientSession` to be passed in the `PalazzettiClient` constructor

## 0.1.13
* Refactor temperatures and undeprecate `T1`, `T2`, `T3`, `T4`, `T5`
* Expose `has_pellet_level` and `pellet_level`

## 0.1.12
* Fix `is_heating` state: remove ECOMODE (51) is not considered heating anymore
* Refactor the temperature sensors. `PalazzettiClient.list_temperatures` will return a list of labelled temperature sensors that are present
* `T1`, `T2`, `T3`, `T4`, `T5` properties of `PalazzettiClient` are marked as deprecated

## 0.1.11
* Fix temperature sensors

## 0.1.10
* Fix `setup.py`

## 0.1.9
* Fix `setup.py` (thanks @joostlek, @onkelbeh).
* Add `CHANGELOG.md`

## 0.1.8
* Return the user-provided `host` value instead of an internal property.

## 0.1.7
* Add the `is_on` property, which is different from `is_heating`.

## 0.1.6
* First version usable in Home Assistant with all the important state values.
