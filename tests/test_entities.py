"""Tests for what the valve's entities show and write."""

from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.const import (
    ATTR_ENTITY_ID,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from modbus_connection import IllegalDataAddressError, ModbusTimeoutError
from pytest_homeassistant_custom_component.common import (
    mock_restore_cache_with_extra_data,
    snapshot_platform,
)

from custom_components.belimo_energy_valve import PLATFORMS
from custom_components.belimo_energy_valve.energy_valve import (
    LEGACY_MALFUNCTIONS,
    Malfunction,
)

from . import words

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.const import Platform
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from modbus_connection.mock import MockModbusUnit, WriteEvent
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from syrupy.assertion import SnapshotAssertion

WATCHDOG = "binary_sensor.valve_bus_watchdog_triggered"
REVERSE_FLOW = "binary_sensor.valve_reverse_flow"
STARTUP_ACTIVE = "binary_sensor.valve_bus_fail_action_after_startup_active"
STARTUP_SWITCH = "switch.valve_bus_fail_action_after_startup"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("entity_registry_enabled_by_default", "get_unit")
@pytest.mark.parametrize("platform", PLATFORMS)
async def test_all_entities(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    platform: Platform,
) -> None:
    """Test every entity's state and registry entry."""
    with patch("custom_components.belimo_energy_valve.PLATFORMS", [platform]):
        await _setup(hass, config_entry)
        await snapshot_platform(hass, entity_registry, snapshot, config_entry.entry_id)


@pytest.mark.parametrize("malfunction", list(Malfunction))
async def test_each_malfunction_turns_its_own_sensor_on(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    unit: MockModbusUnit,
    entity_registry: er.EntityRegistry,
    malfunction: Malfunction,
) -> None:
    """Test the bits are read low word first, one sensor per bit."""
    unit.holding[157] = words(malfunction)
    await loaded.runtime_data.readings.async_refresh()
    await hass.async_block_till_done()
    on = [
        entity_registry.async_get(state.entity_id).unique_id
        for state in hass.states.async_all("binary_sensor")
        if state.state == STATE_ON
    ]
    assert on == [f"{loaded.entry_id}_malfunction_{malfunction.name.lower()}"]


async def test_the_module_version_hides_nothing(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """Test a valve with a module on 3.02 has every malfunction and setting."""
    assert loaded.runtime_data.valve.module_version == "3.02"
    assert len(hass.states.async_all("binary_sensor")) == len(Malfunction)
    assert hass.states.get("select.valve_bus_fail_action").state == "close"
    assert hass.states.get(STARTUP_SWITCH).state == STATE_OFF


@pytest.mark.usefixtures("get_unit")
@pytest.mark.parametrize("refuses", [True, False])
async def test_firmware_4_1(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    unit: MockModbusUnit,
    refuses: bool,
) -> None:
    """Test old firmware's faults come from register 105, 14 bits of them."""
    unit.holding[104] = Malfunction.REVERSE_FLOW
    if refuses:
        unit.fail_read(157, IllegalDataAddressError())
        unit.fail_read(107, IllegalDataAddressError())
    else:
        unit.holding[157] = [0xFFFF, 0xFFFF]
        unit.holding[107] = 0xFFFF
    await _setup(hass, config_entry)

    assert hass.states.get(REVERSE_FLOW).state == STATE_ON
    assert len(hass.states.async_all("binary_sensor")) == len(LEGACY_MALFUNCTIONS)
    assert hass.states.get(WATCHDOG) is None
    # Register 109 is a bus fail setpoint in % there, not an action.
    assert hass.states.get("select.valve_bus_fail_action") is None
    assert hass.states.get("number.valve_bus_watchdog_timeout") is None
    assert hass.states.get(STARTUP_SWITCH) is None


@pytest.mark.usefixtures("get_unit")
async def test_firmware_without_the_startup_action(
    hass: HomeAssistant, config_entry: MockConfigEntry, unit: MockModbusUnit
) -> None:
    """Test the watchdog is there without the action after startup."""
    unit.holding[107] = 0xFFFF
    unit.holding[157] = words(Malfunction.BUS_WATCHDOG_TRIGGERED)
    await _setup(hass, config_entry)
    assert hass.states.get(WATCHDOG).state == STATE_ON
    assert hass.states.get("select.valve_bus_fail_action").state == "close"
    assert hass.states.get(STARTUP_ACTIVE) is None
    assert hass.states.get(STARTUP_SWITCH) is None


@pytest.mark.usefixtures("get_unit")
async def test_unsupported_registers_are_unknown(
    hass: HomeAssistant, config_entry: MockConfigEntry, unit: MockModbusUnit
) -> None:
    """Test 65535 means the valve does not support a register."""
    unit.holding[13] = 0xFFFF
    unit.holding[27] = [0xFFFF, 0xFFFF]
    unit.holding[109] = 0xFFFF
    await _setup(hass, config_entry)
    for entity_id in (
        "sensor.valve_sensor_1_temperature",
        "sensor.valve_cooling_power",
        "number.valve_bus_watchdog_timeout",
    ):
        assert hass.states.get(entity_id).state == STATE_UNKNOWN


@pytest.mark.usefixtures("get_unit")
async def test_flow_needs_its_unit(
    hass: HomeAssistant, config_entry: MockConfigEntry, unit: MockModbusUnit
) -> None:
    """Test flow is unavailable while the valve has not told its unit."""
    unit.fail_read(147, IllegalDataAddressError())
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.valve_flow").state == STATE_UNAVAILABLE


@pytest.mark.usefixtures("get_unit")
@pytest.mark.parametrize(
    ("restored", "expected"),
    [
        pytest.param(99000, "99000", id="a small dip is held"),
        pytest.param(98000, "98765", id="an increase is taken"),
        pytest.param(200000, "98765", id="a replaced meter is taken"),
    ],
)
async def test_meter_restores_its_last_reading(
    hass: HomeAssistant, config_entry: MockConfigEntry, restored: int, expected: str
) -> None:
    """Test a meter goes on from what it showed before a restart."""
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State("sensor.valve_heating_energy", str(restored)),
                {"native_value": restored, "native_unit_of_measurement": "kWh"},
            )
        ],
    )
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.valve_heating_energy").state == expected


@pytest.mark.usefixtures("loaded")
@pytest.mark.parametrize(
    ("entity_id", "action", "data", "address", "value"),
    [
        ("number.valve_setpoint", "set_value", {"value": 42.5}, 0, 4250),
        ("number.valve_delta_t_setpoint", "set_value", {"value": 12.5}, 39, 1250),
        ("number.valve_bus_watchdog_timeout", "set_value", {"value": 300}, 109, 300),
        (
            "select.valve_override_control",
            "select_option",
            {"option": "motor_stop"},
            1,
            10,
        ),
        ("select.valve_control_mode", "select_option", {"option": "position"}, 116, 0),
        ("select.valve_setpoint_source", "select_option", {"option": "analog"}, 118, 0),
        (
            "select.valve_bus_fail_action",
            "select_option",
            {"option": "minimum"},
            108,
            4,
        ),
        (
            "select.valve_delta_t_limitation",
            "select_option",
            {"option": "disabled"},
            179,
            0,
        ),
        (STARTUP_SWITCH, "turn_on", {}, 107, 1),
        (STARTUP_SWITCH, "turn_off", {}, 107, 0),
    ],
)
async def test_writing(
    hass: HomeAssistant,
    unit: MockModbusUnit,
    entity_id: str,
    action: str,
    data: dict[str, Any],
    address: int,
    value: int,
) -> None:
    """Test an entity writes its register, and only that."""
    writes: list[WriteEvent] = []
    unit.on_write(writes.append)
    await hass.services.async_call(
        entity_id.split(".", maxsplit=1)[0],
        action,
        {ATTR_ENTITY_ID: entity_id, **data},
        blocking=True,
    )
    assert [(w.address, w.values) for w in writes] == [(address, [value])]


@pytest.mark.usefixtures("loaded")
async def test_a_refused_write_is_an_error(
    hass: HomeAssistant, unit: MockModbusUnit
) -> None:
    """Test a failed write is reported to the user."""
    unit.fail_write(0, ModbusTimeoutError())
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "number",
            "set_value",
            {ATTR_ENTITY_ID: "number.valve_setpoint", "value": 10},
            blocking=True,
        )
    assert err.value.translation_key == "write_failed"


@pytest.mark.usefixtures("loaded")
async def test_an_impossible_value_is_not_written(hass: HomeAssistant) -> None:
    """Test the register map refuses what Belimo does not allow."""
    entity = hass.data["entity_components"]["number"].get_entity(
        "number.valve_delta_t_setpoint"
    )
    with pytest.raises(ServiceValidationError) as err:
        await entity.async_set_native_value(56)
    assert err.value.translation_key == "invalid_value"


async def test_an_undocumented_code_is_unknown(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    unit: MockModbusUnit,
    get_unit: MagicMock,
) -> None:
    """Test a code outside Belimo's list shows as unknown."""
    unit.holding[1] = 4
    await loaded.runtime_data.settings.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("select.valve_override_control").state == STATE_UNKNOWN
    assert hass.states.get(REVERSE_FLOW).state == STATE_OFF
