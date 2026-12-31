"""Tests for setting up a valve and keeping it polled."""

from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr
from modbus_connection import (
    IllegalDataAddressError,
    ModbusConnectionError,
    ModbusTcpParams,
    ServerDeviceBusyError,
)
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.belimo_energy_valve.const import DOMAIN, READINGS_INTERVAL

from . import power_up, seed

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry

POSITION = "sensor.valve_valve_position"
T1 = "sensor.valve_remote_temperature_t1"
STARTUP_SWITCH = "switch.valve_bus_fail_action_after_startup"
HEATING_ENERGY = "sensor.valve_heating_energy"


async def _next_poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Let the readings poll run once."""
    freezer.tick(READINGS_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_setup_and_unload(
    hass: HomeAssistant, loaded: MockConfigEntry, get_unit: MagicMock
) -> None:
    """Test the entry sets up on a shared unit and unloads."""
    assert loaded.state is ConfigEntryState.LOADED
    _, entry, params, unit_id = get_unit.call_args.args
    assert entry is loaded
    assert params == ModbusTcpParams(host="192.168.1.100", port=502)
    assert unit_id == 1

    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED


@pytest.mark.usefixtures("get_unit")
@pytest.mark.parametrize("error", [ModbusConnectionError(), IllegalDataAddressError()])
async def test_setup_retries_an_unreachable_valve(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    unit: MockModbusUnit,
    error: Exception,
) -> None:
    """Test a valve that answers nothing is set up later."""
    unit.fail_requests(error)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.usefixtures("get_unit")
async def test_setup_waits_for_a_starting_valve(
    hass: HomeAssistant, config_entry: MockConfigEntry, unit: MockModbusUnit
) -> None:
    """Test no entity is made from the zeros a starting valve reads."""
    power_up(unit)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert hass.states.get(HEATING_ENERGY) is None


@pytest.mark.usefixtures("get_unit")
async def test_setup_refuses_another_product(
    hass: HomeAssistant, config_entry: MockConfigEntry, unit: MockModbusUnit
) -> None:
    """Test another Belimo device is not set up as a valve."""
    unit.holding[3] = 5  # 6-way EPIV
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR


async def test_device(
    loaded: MockConfigEntry, device_registry: dr.DeviceRegistry
) -> None:
    """Test the valve is a device with its serial number."""
    (device,) = dr.async_entries_for_config_entry(device_registry, loaded.entry_id)
    assert device.identifiers == {(DOMAIN, loaded.entry_id)}
    assert device.manufacturer == "Belimo"
    assert device.model == "Energy Valve 4"
    assert device.sw_version is None
    assert device.serial_number == "00839-31324-xxx-008"


@pytest.mark.usefixtures("loaded")
async def test_a_refused_read_takes_only_its_entities_down(
    hass: HomeAssistant,
    unit: MockModbusUnit,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test the rest goes on when the valve refuses one group."""
    unit.fail_read(19, IllegalDataAddressError())
    await _next_poll(hass, freezer)
    assert hass.states.get(T1).state == STATE_UNAVAILABLE
    assert hass.states.get(POSITION).state == "63.12"
    assert "temperatures could not be read" in caplog.text

    unit.fail_read(19, None)
    await _next_poll(hass, freezer)
    assert hass.states.get(T1).state == "45.5"
    assert "temperatures is available again" in caplog.text


@pytest.mark.usefixtures("loaded")
async def test_a_dead_link_leaves_only_the_meters(
    hass: HomeAssistant, unit: MockModbusUnit, freezer: FrozenDateTimeFactory
) -> None:
    """Test measurements go unavailable, but meters hold."""
    unit.fail_requests(ModbusConnectionError())
    await _next_poll(hass, freezer)
    assert hass.states.get(POSITION).state == STATE_UNAVAILABLE
    assert hass.states.get(HEATING_ENERGY).state == "98765"


@pytest.mark.usefixtures("loaded")
async def test_a_power_cut_does_not_reset_the_meters(
    hass: HomeAssistant, unit: MockModbusUnit, freezer: FrozenDateTimeFactory
) -> None:
    """Test the zeros after power-up reach neither measurements nor meters."""
    power_up(unit)
    await _next_poll(hass, freezer)
    assert hass.states.get(POSITION).state == STATE_UNAVAILABLE
    assert hass.states.get(HEATING_ENERGY).state == "98765"

    # The module is back before the meters are.
    unit.holding[103] = 302
    await _next_poll(hass, freezer)
    assert hass.states.get(HEATING_ENERGY).state == "98765"

    seed(unit)
    unit.holding[71] = [33230, 1]  # 98766
    await _next_poll(hass, freezer)
    assert hass.states.get(HEATING_ENERGY).state == "98766"
    assert hass.states.get(POSITION).state == "63.12"


async def test_a_firmware_update_is_noticed(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    get_unit: MagicMock,
    unit: MockModbusUnit,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test registers new firmware brings are there without a restart."""
    unit.holding[107] = 0xFFFF
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(STARTUP_SWITCH) is None

    power_up(unit)
    await _next_poll(hass, freezer)
    seed(unit)
    await _next_poll(hass, freezer)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(STARTUP_SWITCH).state == STATE_OFF
    assert get_unit.call_count == 2


async def test_a_power_cut_alone_does_not_reload(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    get_unit: MagicMock,
    unit: MockModbusUnit,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test the entry stays set up when the same valve comes back."""
    power_up(unit)
    await _next_poll(hass, freezer)
    seed(unit)
    await _next_poll(hass, freezer)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert loaded.state is ConfigEntryState.LOADED
    assert get_unit.call_count == 1


@pytest.mark.usefixtures("get_unit")
async def test_setup_retries_an_unclear_answer(
    hass: HomeAssistant, config_entry: MockConfigEntry, unit: MockModbusUnit
) -> None:
    """Test a busy valve is not mistaken for one without the registers."""
    unit.fail_read(157, ServerDeviceBusyError())
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
