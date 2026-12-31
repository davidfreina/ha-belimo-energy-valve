"""Sensors for the Belimo Energy Valve."""

from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, override

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)

from .energy_valve import DeltaTManagerStatus, FlowUnit
from .entity import (
    EnergyValveEntity,
    EnergyValveEntityDescription,
    enum_options,
    served,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
    from homeassistant.helpers.typing import StateType

    from .data import EnergyValveConfigEntry

PARALLEL_UPDATES = 0

FLOW_UNITS: dict[FlowUnit | None, UnitOfVolumeFlowRate] = {
    FlowUnit.CUBIC_METERS_PER_SECOND: UnitOfVolumeFlowRate.CUBIC_METERS_PER_SECOND,
    FlowUnit.CUBIC_METERS_PER_HOUR: UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
    FlowUnit.LITERS_PER_SECOND: UnitOfVolumeFlowRate.LITERS_PER_SECOND,
    FlowUnit.LITERS_PER_MINUTE: UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
    FlowUnit.LITERS_PER_HOUR: UnitOfVolumeFlowRate.LITERS_PER_HOUR,
    FlowUnit.GALLONS_PER_MINUTE: UnitOfVolumeFlowRate.GALLONS_PER_MINUTE,
    FlowUnit.CUBIC_FEET_PER_MINUTE: UnitOfVolumeFlowRate.CUBIC_FEET_PER_MINUTE,
}


@dataclass(frozen=True, kw_only=True)
class EnergyValveSensorDescription(
    SensorEntityDescription, EnergyValveEntityDescription
):
    """Describe a sensor."""


def _temperature(key: str) -> EnergyValveSensorDescription:
    """Describe a temperature."""
    return EnergyValveSensorDescription(
        key=key,
        component="temperatures",
        translation_key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
    )


def _power(key: str) -> EnergyValveSensorDescription:
    """Describe a thermal power."""
    return EnergyValveSensorDescription(
        key=key,
        component="power",
        translation_key=key,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
    )


def _energy(key: str) -> EnergyValveSensorDescription:
    """Describe an energy meter."""
    return EnergyValveSensorDescription(
        key=key,
        component="meters",
        translation_key=key,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
    )


FLOW_DESCRIPTION = EnergyValveSensorDescription(
    key="flow",
    component="position",
    translation_key="flow",
    device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
    state_class=SensorStateClass.MEASUREMENT,
    suggested_display_precision=3,
)

SENSOR_DESCRIPTIONS: tuple[EnergyValveSensorDescription, ...] = (
    EnergyValveSensorDescription(
        key="relative_position",
        component="position",
        translation_key="relative_position",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    _temperature("remote_temperature"),
    _temperature("body_temperature"),
    _temperature("sensor_1_temperature"),
    EnergyValveSensorDescription(
        key="delta_t",
        component="temperatures",
        translation_key="delta_t",
        device_class=SensorDeviceClass.TEMPERATURE_DELTA,
        native_unit_of_measurement=UnitOfTemperature.KELVIN,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    EnergyValveSensorDescription(
        key="glycol_concentration",
        component="glycol",
        translation_key="glycol_concentration",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
    ),
    _power("heating_power"),
    _power("cooling_power"),
    EnergyValveSensorDescription(
        key="delta_t_manager_status",
        component="delta_t_status",
        translation_key="delta_t_manager_status",
        device_class=SensorDeviceClass.ENUM,
        options=enum_options(DeltaTManagerStatus),
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

METER_DESCRIPTIONS: tuple[EnergyValveSensorDescription, ...] = (
    _energy("heating_energy"),
    _energy("cooling_energy"),
    EnergyValveSensorDescription(
        key="volume",
        component="meters",
        translation_key="volume",
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyValveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    data = entry.runtime_data
    async_add_entities(
        [
            FlowSensor(data, FLOW_DESCRIPTION),
            *(EnergyValveSensor(data, d) for d in served(data, SENSOR_DESCRIPTIONS)),
            *(MeterSensor(data, d) for d in served(data, METER_DESCRIPTIONS)),
        ]
    )


class EnergyValveSensor(EnergyValveEntity, SensorEntity):
    """Defines something the valve measures."""

    entity_description: EnergyValveSensorDescription

    @property
    @override
    def native_value(self) -> StateType:
        value = self.field_value
        # An IntEnum stringifies as its number; the state is the option slug.
        return value.name.lower() if isinstance(value, IntEnum) else value


class FlowSensor(EnergyValveSensor):
    """The flow, in the unit selected on the valve."""

    @property
    @override
    def native_unit_of_measurement(self) -> str | None:
        return FLOW_UNITS.get(self.valve.units.flow_unit)

    @property
    @override
    def available(self) -> bool:
        """Unavailable, too, while the valve has not told its unit."""
        return super().available and self.native_unit_of_measurement is not None


class MeterSensor(EnergyValveEntity, RestoreSensor):
    """
    A meter that holds its last reading while the valve is unreachable.

    A power cut makes the valve read 0 for a while. Passed on, Home Assistant
    would take that for a reset and count the whole meter a second time.
    """

    entity_description: EnergyValveSensorDescription

    @property
    @override
    def available(self) -> bool:
        """Stay available, so an outage leaves no gap in the statistics."""
        return True

    @override
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_sensor_data()
        if last is not None and isinstance(last.native_value, (int, float)):
            self._attr_native_value = last.native_value
        self._take_reading()

    @override
    def _handle_coordinator_update(self) -> None:
        self._take_reading()
        super()._handle_coordinator_update()

    def _take_reading(self) -> None:
        """Take over what the valve reads, unless it cannot be right."""
        value: float | None = self.field_value
        if value is None:
            return
        last = self._attr_native_value
        if isinstance(last, (int, float)):
            if value == 0:
                return
            # Read while it is being updated, a meter can dip a little.
            if last * 0.99 <= value < last:
                return
        self._attr_native_value = value
