"""Numbers for the Belimo Energy Valve."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)

from .entity import EnergyValveEntity, EnergyValveEntityDescription, served

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .data import EnergyValveConfigEntry

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EnergyValveNumberDescription(
    NumberEntityDescription, EnergyValveEntityDescription
):
    """Describe a number."""


NUMBER_DESCRIPTIONS: tuple[EnergyValveNumberDescription, ...] = (
    EnergyValveNumberDescription(
        key="setpoint",
        component="control",
        translation_key="setpoint",
        native_unit_of_measurement=PERCENTAGE,
        native_min_value=0,
        native_max_value=100,
        native_step=0.01,
        mode=NumberMode.SLIDER,
    ),
    EnergyValveNumberDescription(
        key="delta_t_setpoint",
        component="delta_t_manager",
        translation_key="delta_t_setpoint",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE_DELTA,
        native_unit_of_measurement=UnitOfTemperature.KELVIN,
        native_min_value=0,
        native_max_value=55,
        native_step=0.01,
        mode=NumberMode.BOX,
    ),
    EnergyValveNumberDescription(
        key="bus_watchdog_timeout",
        component="bus_fail",
        translation_key="bus_watchdog_timeout",
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        native_min_value=5,
        native_max_value=3600,
        native_step=1,
        mode=NumberMode.BOX,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyValveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    data = entry.runtime_data
    async_add_entities(
        EnergyValveNumber(data, description)
        for description in served(data, NUMBER_DESCRIPTIONS)
    )


class EnergyValveNumber(EnergyValveEntity, NumberEntity):
    """Defines a number the valve can be given."""

    entity_description: EnergyValveNumberDescription

    @property
    @override
    def native_value(self) -> float | None:
        return self.field_value

    @override
    async def async_set_native_value(self, value: float) -> None:
        await self.async_write(value)
