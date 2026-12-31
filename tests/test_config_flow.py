"""Tests for the config flow."""

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType
from modbus_connection import ModbusSerialParams, ModbusTimeoutError
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    get_schema_suggested_value,
)

from custom_components.belimo_energy_valve.const import (
    CONF_BAUDRATE,
    CONF_FRAMING,
    DOMAIN,
    TYPE_SERIAL,
    TYPE_TCP,
)

from . import (
    SERIAL_DATA,
    SERIAL_INPUT,
    TCP_DATA,
    TCP_INPUT,
    UNIQUE_ID,
    power_up,
    seed,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Generator
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusConnection, MockModbusUnit

NEW_HOST = {**TCP_INPUT, CONF_HOST: "192.168.1.200"}


@pytest.fixture(autouse=True)
def temporary_unit(connection: MockModbusConnection) -> Generator[MagicMock]:
    """Let the flow probe the fake valve."""

    @asynccontextmanager
    async def _unit(
        hass: HomeAssistant, params: Any, unit_id: int
    ) -> AsyncIterator[MockModbusUnit]:
        yield connection.for_unit(unit_id)

    with patch(
        "custom_components.belimo_energy_valve.config_flow.async_get_temporary_unit",
        side_effect=_unit,
    ) as mock:
        yield mock


async def _pick(hass: HomeAssistant, result: Any, connection_type: str) -> str:
    """Pick how the valve is connected; return the flow ID."""
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": connection_type}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == connection_type
    return result["flow_id"]


async def _start(hass: HomeAssistant, connection_type: str = TYPE_TCP) -> str:
    """Start adding a valve."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return await _pick(hass, result, connection_type)


@pytest.mark.usefixtures("mock_setup_entry")
@pytest.mark.parametrize(
    ("connection_type", "user_input", "data"),
    [
        pytest.param(TYPE_TCP, TCP_INPUT, TCP_DATA, id="tcp"),
        pytest.param(TYPE_SERIAL, SERIAL_INPUT, SERIAL_DATA, id="serial"),
    ],
)
async def test_add(
    hass: HomeAssistant,
    connection_type: str,
    user_input: dict[str, Any],
    data: dict[str, Any],
) -> None:
    """Test a valve is probed and added under its serial number."""
    flow_id = await _start(hass, connection_type)
    result = await hass.config_entries.flow.async_configure(flow_id, user_input)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Belimo Energy Valve 4"
    assert result["data"] == data
    assert result["result"].unique_id == UNIQUE_ID


@pytest.mark.usefixtures("mock_setup_entry")
async def test_line_settings_reach_the_link(
    hass: HomeAssistant, temporary_unit: MagicMock
) -> None:
    """Test baud rate and framing are used to talk to the valve."""
    flow_id = await _start(hass, TYPE_SERIAL)
    await hass.config_entries.flow.async_configure(
        flow_id, {**SERIAL_INPUT, CONF_BAUDRATE: "9600", CONF_FRAMING: "8E1"}
    )
    assert temporary_unit.call_args.args[1] == ModbusSerialParams(
        device="/dev/ttyUSB0", baudrate=9600, bytesize=8, parity="E", stopbits=1
    )


@pytest.mark.usefixtures("mock_setup_entry")
async def test_add_a_valve_without_a_serial_number(
    hass: HomeAssistant, unit: MockModbusUnit
) -> None:
    """Test a valve that does not tell its serial number can be added."""
    unit.holding[100] = [0xFFFF] * 3
    result = await hass.config_entries.flow.async_configure(
        await _start(hass), TCP_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id is None


@pytest.mark.usefixtures("mock_setup_entry")
async def test_errors_can_be_recovered_from(
    hass: HomeAssistant, unit: MockModbusUnit
) -> None:
    """Test each error is shown, and the form can be sent again."""
    flow_id = await _start(hass)

    async def _submit() -> Any:
        return await hass.config_entries.flow.async_configure(flow_id, TCP_INPUT)

    unit.fail_requests(ModbusTimeoutError())
    result = await _submit()
    assert result["errors"] == {"base": "cannot_connect"}
    assert "error" in result["description_placeholders"]
    assert (
        get_schema_suggested_value(result["data_schema"].schema, CONF_HOST)
        == TCP_INPUT[CONF_HOST]
    )
    unit.fail_requests(None)

    power_up(unit)
    assert (await _submit())["errors"] == {"base": "valve_starting"}
    seed(unit)

    unit.holding[3] = 2  # VAV / EPIV
    assert (await _submit())["errors"] == {"base": "not_an_energy_valve"}
    seed(unit)

    with patch(
        "custom_components.belimo_energy_valve.config_flow._async_probe",
        side_effect=RuntimeError,
    ):
        assert (await _submit())["errors"] == {"base": "unknown"}

    assert (await _submit())["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_setup_entry")
async def test_add_the_same_valve_again(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Test a valve found at a new address updates its entry."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure(
        await _start(hass), TCP_INPUT
    )
    assert result["reason"] == "already_configured"

    result = await hass.config_entries.flow.async_configure(
        await _start(hass), NEW_HOST
    )
    assert result["reason"] == "already_configured"
    assert config_entry.data[CONF_HOST] == NEW_HOST[CONF_HOST]


@pytest.mark.usefixtures("mock_setup_entry")
async def test_reconfigure(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    """Test the connection can be changed, to the other kind as well."""
    config_entry.add_to_hass(hass)
    flow_id = await _pick(
        hass, await config_entry.start_reconfigure_flow(hass), TYPE_TCP
    )
    result = await hass.config_entries.flow.async_configure(flow_id, NEW_HOST)
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == NEW_HOST[CONF_HOST]

    flow_id = await _pick(
        hass, await config_entry.start_reconfigure_flow(hass), TYPE_SERIAL
    )
    result = await hass.config_entries.flow.async_configure(flow_id, SERIAL_INPUT)
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data == SERIAL_DATA


@pytest.mark.usefixtures("mock_setup_entry")
async def test_reconfigure_refuses_another_valve(
    hass: HomeAssistant, config_entry: MockConfigEntry, unit: MockModbusUnit
) -> None:
    """Test an entry's history is not continued with a different valve."""
    config_entry.add_to_hass(hass)
    unit.holding[100] = [900, 1, 8]
    flow_id = await _pick(
        hass, await config_entry.start_reconfigure_flow(hass), TYPE_TCP
    )
    result = await hass.config_entries.flow.async_configure(flow_id, NEW_HOST)
    assert result["reason"] == "another_valve"
    assert config_entry.data == TCP_DATA


@pytest.mark.usefixtures("get_unit")
@pytest.mark.parametrize("succeeds", [True, False])
async def test_reconfigure_line_settings_of_a_loaded_entry(
    hass: HomeAssistant, unit: MockModbusUnit, succeeds: bool
) -> None:
    """Test a loaded entry lets go of its port for the probe, then goes on."""
    entry = MockConfigEntry(domain=DOMAIN, data=SERIAL_DATA, unique_id=UNIQUE_ID)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    flow_id = await _pick(hass, await entry.start_reconfigure_flow(hass), TYPE_SERIAL)

    states: list[ConfigEntryState] = []

    async def _probe(*_: Any) -> str:
        states.append(entry.state)
        if not succeeds:
            raise ModbusTimeoutError
        return UNIQUE_ID

    with patch(
        "custom_components.belimo_energy_valve.config_flow._async_probe", _probe
    ):
        result = await hass.config_entries.flow.async_configure(
            flow_id, {**SERIAL_INPUT, CONF_BAUDRATE: "9600"}
        )
    await hass.async_block_till_done()
    assert states == [ConfigEntryState.NOT_LOADED]
    assert entry.state is ConfigEntryState.LOADED
    if succeeds:
        assert result["reason"] == "reconfigure_successful"
        assert entry.data[CONF_BAUDRATE] == 9600
    else:
        assert result["errors"] == {"base": "cannot_connect"}
        assert entry.data[CONF_BAUDRATE] == 38400
