"""
The Belimo Energy Valve 4, read and written over Modbus.

Follows Belimo's "Modbus Interface Description, Energy Valve DN 15...50" for
firmware 4.3.3 (edition 2026-12) and, where older firmware differs, the one
for version 4.1. Belimo numbers registers from 1; every address here is that
number less one. 32-bit values put the low word first.
"""

from enum import IntEnum, IntFlag
from typing import TYPE_CHECKING, Any

from modbus_connection import (
    IllegalDataAddressError,
    IllegalDataValueError,
    IllegalFunctionError,
)
from modbus_connection.model import (
    Component,
    Device,
    Raw,
    UpdateReport,
    boolean,
    enum,
    flags,
    gauge,
    integer,
    uint32,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from modbus_connection import ModbusUnit

CONNECT_DELAY = 0.05
"""Seconds the valve is given to settle after the link opens."""

NOT_SUPPORTED = 0xFFFF
"""What a register reads when the valve or its settings do not support it."""
NOT_SUPPORTED_32 = 0xFFFFFFFF
REFUSALS = (IllegalDataAddressError, IllegalDataValueError, IllegalFunctionError)
"""How a device answers a read of a register it does not have."""


class ValveStartingError(Exception):
    """The valve is still starting, and reads 0 everywhere until it is done."""


class NotAnEnergyValveError(Exception):
    """The device says it is another Belimo product."""


class DeviceType(IntEnum):
    """Which product the Modbus module sits in, register 4."""

    NOT_CONNECTED = 0
    AIR_WATER = 1
    VAV_EPIV = 2
    FIRE = 3
    ENERGY_VALVE = 4
    SIX_WAY_EPIV = 5


class OverrideControl(IntEnum):
    """What overrides the setpoint, register 2."""

    NONE = 0
    OPEN = 1
    CLOSE = 2
    MINIMUM_FLOW = 3
    MAXIMUM_FLOW = 5
    NOMINAL_FLOW = 6
    MOTOR_STOP = 10


class BusFailAction(IntEnum):
    """Where the valve goes once the bus watchdog expires, register 109."""

    NONE = 0
    OPEN = 1
    CLOSE = 2
    MAXIMUM = 3
    MINIMUM = 4


class ControlMode(IntEnum):
    """What the setpoint means, register 117."""

    POSITION = 0
    FLOW = 1
    POWER = 2
    DIFFERENTIAL_PRESSURE = 3


class SetpointSource(IntEnum):
    """Where the valve takes its setpoint from, register 119."""

    ANALOG = 0
    BUS = 1


class FlowUnit(IntEnum):
    """The unit of the flow in the selected unit, register 148."""

    CUBIC_METERS_PER_SECOND = 0
    CUBIC_METERS_PER_HOUR = 1
    LITERS_PER_SECOND = 2
    LITERS_PER_MINUTE = 3
    LITERS_PER_HOUR = 4
    GALLONS_PER_MINUTE = 5
    CUBIC_FEET_PER_MINUTE = 6


class DeltaTLimitation(IntEnum):
    """Whether the delta T manager may throttle the valve, register 180."""

    DISABLED = 0
    DT_MANAGER = 1
    DT_MANAGER_SCALING = 2


class DeltaTManagerStatus(IntEnum):
    """What the delta T manager is doing, register 181."""

    NOT_SELECTED = 0
    STANDBY = 1
    ACTIVE = 2
    SCALING_STANDBY = 3
    SCALING_ACTIVE = 4


class Malfunction(IntFlag):
    """The error state, registers 158/159; bits 0-13 also at register 105."""

    NO_ACTUATOR_COMMUNICATION = 1 << 0
    GEAR_DISENGAGED = 1 << 1
    ACTUATOR_CANNOT_MOVE = 1 << 2
    REVERSE_FLOW = 1 << 3
    FLOW_SETPOINT_NOT_REACHED = 1 << 4
    FLOW_WITH_CLOSED_VALVE = 1 << 5
    FLOW_EXCEEDS_NOMINAL = 1 << 6
    FLOW_MEASUREMENT_ERROR = 1 << 7
    REMOTE_TEMPERATURE_ERROR = 1 << 8
    BODY_TEMPERATURE_ERROR = 1 << 9
    SENSOR_COMMUNICATION_INTERRUPTED = 1 << 10
    FREEZE_WARNING = 1 << 11
    GLYCOL_DETECTED = 1 << 12
    POWER_SETPOINT_NOT_REACHED = 1 << 13
    END_OF_LIFE = 1 << 14
    BUS_WATCHDOG_TRIGGERED = 1 << 15
    NO_DIFFERENTIAL_PRESSURE = 1 << 16
    DIFFERENTIAL_PRESSURE_NOT_REACHED = 1 << 17
    MINIMUM_POSITION_APPLIED = 1 << 18
    BUS_FAIL_ACTION_AFTER_STARTUP = 1 << 21


LEGACY_MALFUNCTIONS = Malfunction((1 << 14) - 1)
"""The bits firmware 4.1 documents."""


def in_range(low: float, high: float) -> Callable[[Any], Any]:
    """Make a write validator refusing a value outside ``low``-``high``."""

    def validate(value: Any) -> Any:
        if not low <= float(value) <= high:
            msg = f"{value} is outside {low}-{high}"
            raise ValueError(msg)
        return value

    return validate


class ValveComponent(Component):
    """
    A group of the valve's registers, read and failing together.

    ``max_gap`` is 0: a read covers adjacent registers only and never bridges
    the undocumented ones between two mapped registers.
    """

    max_gap = 0


class CommunicationModule(ValveComponent):
    """
    The communication module; also how a valve that is starting is told apart.

    Its version is not that of the valve: one on 4.3.3 has a module on 3.02.
    """

    version = integer(103, signed=False, nan=NOT_SUPPORTED)
    """400 stands for version 4.00."""


class Identity(ValveComponent):
    """What the device is. The serial number's third part is not on Modbus."""

    device_type = enum(3, DeviceType, nan=NOT_SUPPORTED)
    serial_part_1 = integer(100, signed=False)
    serial_part_2 = integer(101, signed=False)
    serial_part_4 = integer(102, signed=False)


class Control(ValveComponent):
    """The setpoint and the override. Writing either feeds the bus watchdog."""

    setpoint = gauge(0, 0.01, signed=False, writable=in_range(0, 100))
    override_control = enum(1, OverrideControl, writable=True)


class Mode(ValveComponent):
    """How the valve interprets its setpoint, and where that comes from."""

    control_mode = enum(116, ControlMode, nan=NOT_SUPPORTED, writable=True)
    setpoint_source = enum(118, SetpointSource, nan=NOT_SUPPORTED, writable=True)


class BusFail(ValveComponent):
    """What happens when neither setpoint nor override is written for a while."""

    bus_fail_action = enum(108, BusFailAction, nan=NOT_SUPPORTED, writable=True)
    bus_watchdog_timeout = integer(
        109, signed=False, nan=NOT_SUPPORTED, writable=in_range(5, 3600)
    )


class BusFailStartup(ValveComponent):
    """Whether the bus fail action applies right after startup."""

    bus_fail_after_startup = boolean(107, nan=NOT_SUPPORTED, writable=True)


class DeltaTManager(ValveComponent):
    """The delta T manager's target and mode."""

    delta_t_setpoint = gauge(39, 0.01, signed=False, writable=in_range(0, 55))
    delta_t_limitation = enum(179, DeltaTLimitation, nan=NOT_SUPPORTED, writable=True)


class Units(ValveComponent):
    """The unit the valve reports its flow in."""

    flow_unit = enum(147, FlowUnit, nan=NOT_SUPPORTED)


class Position(ValveComponent):
    """Where the valve is, and the flow through it."""

    relative_position = gauge(4, 0.01, signed=False, nan=NOT_SUPPORTED)
    flow = uint32(9, scale=0.001, word_order="little", nan=NOT_SUPPORTED_32)
    """In ``Units.flow_unit``."""


class Temperatures(ValveComponent):
    """The temperature sensors, and the difference between them."""

    sensor_1_temperature = gauge(13, 0.01, nan=NOT_SUPPORTED)
    """The additional sensor; only with a temperature sensor wired to it."""
    remote_temperature = gauge(19, 0.01, nan=NOT_SUPPORTED)
    body_temperature = gauge(21, 0.01, nan=NOT_SUPPORTED)
    delta_t = gauge(23, 0.01, nan=NOT_SUPPORTED)


class Glycol(ValveComponent):
    """The glycol content the flow sensor measures."""

    glycol_concentration = gauge(25, 0.01, signed=False, nan=NOT_SUPPORTED)


class Power(ValveComponent):
    """Thermal power through the valve, in kW."""

    cooling_power = uint32(27, scale=0.001, word_order="little", nan=NOT_SUPPORTED_32)
    heating_power = uint32(33, scale=0.001, word_order="little", nan=NOT_SUPPORTED_32)


class Meters(ValveComponent):
    """
    The accumulated volume in m³ and energies in kWh.

    Register 205 selects between the certified and the lifetime meter.
    """

    volume = uint32(59, scale=0.01, word_order="little", nan=NOT_SUPPORTED_32)
    cooling_energy = uint32(65, word_order="little", nan=NOT_SUPPORTED_32)
    heating_energy = uint32(71, word_order="little", nan=NOT_SUPPORTED_32)


class DeltaTStatus(ValveComponent):
    """What the delta T manager is doing."""

    delta_t_manager_status = enum(180, DeltaTManagerStatus, nan=NOT_SUPPORTED)


class ErrorState(ValveComponent):
    """The error state of newer firmware; version 4.1 does not have it."""

    malfunction = flags(
        157, Malfunction, count=2, word_order="little", nan=NOT_SUPPORTED_32
    )


class LegacyErrorState(ValveComponent):
    """The malfunction and service information of older firmware."""

    malfunction = flags(104, Malfunction, nan=NOT_SUPPORTED)


class EnergyValve(Device):
    """
    An Energy Valve 4 reached through a ``ModbusUnit``.

    Call ``async_identify()`` first: it settles which registers the valve has.
    """

    READINGS = (
        "position",
        "temperatures",
        "glycol",
        "power",
        "meters",
        "delta_t_status",
        "error_state",
    )
    SETTINGS = (
        "control",
        "mode",
        "bus_fail",
        "bus_fail_startup",
        "delta_t_manager",
        "units",
    )

    def __init__(self, unit: ModbusUnit) -> None:
        """Set up every group of registers."""
        super().__init__(unit)
        unit.require_connect_delay(CONNECT_DELAY)
        self.module = CommunicationModule(unit)
        self.identity = Identity(unit)
        self.control = Control(unit)
        self.mode = Mode(unit)
        self.bus_fail: BusFail | None = BusFail(unit)
        self.bus_fail_startup: BusFailStartup | None = None
        self.delta_t_manager = DeltaTManager(unit)
        self.units = Units(unit)
        self.position = Position(unit)
        self.temperatures = Temperatures(unit)
        self.glycol = Glycol(unit)
        self.power = Power(unit)
        self.meters = Meters(unit)
        self.delta_t_status = DeltaTStatus(unit)
        self.error_state: ErrorState | LegacyErrorState = ErrorState(unit)
        self.probe_error_state = ErrorState(unit)
        self.probe_startup = BusFailStartup(unit)
        self._features = (True, False)

    async def async_identify(self) -> None:
        """
        Find out what this is and settle which registers it has.

        Raises ``ValveStartingError`` while the valve is starting,
        ``NotAnEnergyValveError`` for another Belimo product and
        ``ModbusError`` when nothing answers.
        """
        await self._async_poll(("identity",))
        if self.identity.device_type not in (
            None,
            DeviceType.NOT_CONNECTED,
            DeviceType.ENERGY_VALVE,
        ):
            raise NotAnEnergyValveError(self.identity.device_type.name)

        unit = self.modbus_unit
        self._features = await self._async_detect_features()
        has_error_state, has_startup_action = self._features
        self.error_state = (
            ErrorState(unit) if has_error_state else LegacyErrorState(unit)
        )
        # Older firmware has a bus fail setpoint in % where the action is now.
        self.bus_fail = BusFail(unit) if has_error_state else None
        self.bus_fail_startup = BusFailStartup(unit) if has_startup_action else None

    async def async_features_changed(self) -> bool:
        """Whether other registers are there than when it was identified."""
        return await self._async_detect_features() != self._features

    async def _async_detect_features(self) -> tuple[bool, bool]:
        """
        Try the registers only newer firmware has.

        The valve does not tell its firmware version: the version it has a
        register for is that of its communication module.
        """
        report = await self._async_poll(("probe_error_state", "probe_startup"))
        for err in report.failed.values():
            if not isinstance(err, REFUSALS):
                raise err
        return (
            "probe_error_state" in report.updated
            and self.probe_error_state.malfunction is not None,
            "probe_startup" in report.updated
            and self.probe_startup.bus_fail_after_startup is not None,
        )

    @property
    def module_version(self) -> str | None:
        """The version of the communication module, such as 4.00."""
        if (version := self.module.version) is None:
            return None
        return f"{version // 100}.{version % 100:02d}"

    @property
    def serial_parts(self) -> tuple[int, int, int] | None:
        """The serial number's parts 1, 2 and 4, if the valve tells them."""
        parts = (
            self.identity.serial_part_1,
            self.identity.serial_part_2,
            self.identity.serial_part_4,
        )
        # Part 1 is a date code and part 2 a running number: a real serial
        # number has both. 65535 marks a register the valve does not support.
        if None in parts or 0 in parts[:2] or parts[:2] == (NOT_SUPPORTED,) * 2:
            return None
        return parts

    @property
    def malfunctions(self) -> Malfunction:
        """The malfunctions this firmware can report."""
        if isinstance(self.error_state, LegacyErrorState):
            return LEGACY_MALFUNCTIONS
        known = ~Malfunction(0)
        if self.bus_fail_startup is None:
            known &= ~Malfunction.BUS_FAIL_ACTION_AFTER_STARTUP
        return known

    def _served(self, names: Iterable[str]) -> list[str]:
        """The names among ``names`` this firmware has registers for."""
        return [name for name in names if getattr(self, name) is not None]

    @property
    def readings_components(self) -> list[str]:
        """What ``async_update_readings()`` polls, by attribute name."""
        return self._served(self.READINGS)

    @property
    def settings_components(self) -> list[str]:
        """What ``async_update_settings()`` polls, by attribute name."""
        return self._served(self.SETTINGS)

    @property
    def components(self) -> list[str]:
        """Every group of registers entities are made from."""
        return [*self.readings_components, *self.settings_components]

    def component(self, name: str) -> ValveComponent:
        """Return the group of registers an attribute name stands for."""
        if name not in self.components:
            raise KeyError(name)
        component: ValveComponent = getattr(self, name)
        return component

    async def _async_poll(self, names: Iterable[str]) -> UpdateReport:
        """
        Read ``names``, unless the valve is still starting.

        For up to 190 seconds after power-up every register reads 0, the
        meters included. The module's version is never 0 otherwise.
        """
        report = await self.async_poll(("module",))
        if "module" in report.updated and self.module.version == 0:
            raise ValveStartingError
        return await self.async_poll(names, report)

    async def async_update_readings(self) -> UpdateReport:
        """Refresh what the valve measures."""
        return await self._async_poll(self.readings_components)

    async def async_update_settings(self) -> UpdateReport:
        """Refresh what the valve has been told to do."""
        return await self._async_poll(self.settings_components)

    async def async_read_raw(self, names: Iterable[str] | None = None) -> Raw:
        """Every register the integration reads, undecoded, for diagnostics."""
        if names is None:
            names = ("module", "identity", *self.components)
        return await super().async_read_raw(names)
