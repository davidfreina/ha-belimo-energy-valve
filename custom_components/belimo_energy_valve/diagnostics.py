"""Diagnostics support for the Belimo Energy Valve."""

from typing import TYPE_CHECKING, Any

from modbus_connection import ModbusError

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import EnergyValveConfigEntry

# The serial number identifies the owner's valve; diagnostics end up in issues.
SERIAL_NUMBER_REGISTERS = (100, 101, 102)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EnergyValveConfigEntry
) -> dict[str, Any]:
    """Return every register the integration reads, undecoded."""
    data = entry.runtime_data
    raw = read_error = None
    try:
        raw = await data.valve.async_read_raw()
    except ModbusError as err:
        read_error = type(err).__name__
    else:
        raw = {
            space: {
                address: "**REDACTED**" if address in SERIAL_NUMBER_REGISTERS else value
                for address, value in registers.items()
            }
            for space, registers in raw.items()
        }

    return {
        "communication_module": data.valve.module_version,
        "components": data.valve.components,
        "failed": {
            name: type(err).__name__
            for coordinator in (data.readings, data.settings)
            if coordinator.data is not None
            for name, err in coordinator.data.failed.items()
        },
        "read_error": read_error,
        "raw": raw,
    }
