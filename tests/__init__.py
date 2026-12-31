"""Tests for the Belimo Energy Valve integration."""

from typing import TYPE_CHECKING

from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT, CONF_TYPE

from custom_components.belimo_energy_valve.const import (
    CONF_BAUDRATE,
    CONF_FRAMING,
    CONF_UNIT_ID,
    TYPE_SERIAL,
    TYPE_TCP,
)

if TYPE_CHECKING:
    from modbus_connection.mock import MockModbusUnit

TCP_INPUT = {CONF_HOST: "192.168.1.100", CONF_PORT: 502, CONF_UNIT_ID: 1}
TCP_DATA = {CONF_TYPE: TYPE_TCP, **TCP_INPUT}

SERIAL_INPUT = {
    CONF_DEVICE: "/dev/ttyUSB0",
    CONF_BAUDRATE: "38400",
    CONF_FRAMING: "8N2",
    CONF_UNIT_ID: 1,
}
SERIAL_DATA = {CONF_TYPE: TYPE_SERIAL, **SERIAL_INPUT, CONF_BAUDRATE: 38400}

# The example in Belimo's document: 00839-31324-064-008.
SERIAL_NUMBER = (839, 31324, 8)
UNIQUE_ID = "839-31324-8"


def words(value: int) -> list[int]:
    """Split a 32-bit value into two registers, low word first."""
    return [value & 0xFFFF, value >> 16]


def seed(unit: MockModbusUnit) -> None:
    """Seed a valve that is heating and has no malfunction."""
    unit.holding.update(
        {
            0: 6550,  # setpoint -> 65.5 %
            1: 0,  # override -> none
            3: 4,  # device type -> Energy Valve
            4: 6312,  # position -> 63.12 %
            9: words(1234),  # flow -> 1.234 m³/h
            13: 4210,  # sensor 1 -> 42.1 °C
            19: 4550,  # T1 -> 45.5 °C
            21: 3020,  # T2 -> 30.2 °C
            23: 1530,  # delta T -> 15.3 K
            25: 1234,  # glycol -> 12.34 %
            27: words(0),  # cooling power
            33: words(123456),  # heating power -> 123.456 kW
            39: 1000,  # delta T setpoint -> 10 K
            59: words(3141592),  # volume -> 31415.92 m³
            65: words(70000),  # cooling energy -> 70000 kWh
            71: words(98765),  # heating energy -> 98765 kWh
            100: list(SERIAL_NUMBER),
            103: 302,  # communication module -> 3.02
            104: 0,
            107: 0,  # bus fail action after startup -> off
            108: 2,  # bus fail action -> close
            109: 120,  # bus watchdog -> 120 s
            116: 1,  # control mode -> flow
            118: 1,  # setpoint source -> bus
            147: 1,  # flow unit -> m³/h
            157: words(0),  # error state -> none
            179: 1,  # delta T limitation -> delta T manager
            180: 2,  # delta T manager -> active
        }
    )


def power_up(unit: MockModbusUnit) -> None:
    """Make every register read 0, as for 190 seconds after a power cut."""
    for address in list(unit.holding):
        value = unit.holding[address]
        unit.holding[address] = [0] * len(value) if isinstance(value, list) else 0
