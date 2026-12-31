"""Tests for the diagnostics download."""

from typing import TYPE_CHECKING

from modbus_connection import ModbusConnectionError
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from . import SERIAL_NUMBER

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from modbus_connection.mock import MockModbusUnit
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from pytest_homeassistant_custom_component.typing import ClientSessionGenerator


async def test_diagnostics(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, loaded: MockConfigEntry
) -> None:
    """Test the registers are in there undecoded, the serial number is not."""
    diag = await get_diagnostics_for_config_entry(hass, hass_client, loaded)
    assert diag["communication_module"] == "3.02"
    assert diag["read_error"] is None
    assert diag["raw"]["holding"]["4"] == 6312
    assert diag["raw"]["holding"]["100"] == "**REDACTED**"
    assert str(SERIAL_NUMBER[1]) not in str(diag)


async def test_diagnostics_when_the_valve_is_gone(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    loaded: MockConfigEntry,
    unit: MockModbusUnit,
) -> None:
    """Test a failed read still produces a download, naming the error."""
    unit.fail_requests(ModbusConnectionError())
    diag = await get_diagnostics_for_config_entry(hass, hass_client, loaded)
    assert diag["read_error"] == "ModbusConnectionError"
    assert diag["raw"] is None
