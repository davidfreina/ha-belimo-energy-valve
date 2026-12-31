"""Binary sensors for the Belimo Energy Valve: one per malfunction."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory

from .energy_valve import Malfunction
from .entity import EnergyValveEntity, EnergyValveEntityDescription

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .data import EnergyValveConfigEntry

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MalfunctionDescription(
    BinarySensorEntityDescription, EnergyValveEntityDescription
):
    """Describe one bit of the valve's error state."""

    malfunction: Malfunction


BINARY_SENSOR_DESCRIPTIONS: tuple[MalfunctionDescription, ...] = tuple(
    MalfunctionDescription(
        key=f"malfunction_{malfunction.name.lower()}",
        component="error_state",
        translation_key=f"malfunction_{malfunction.name.lower()}",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        malfunction=malfunction,
    )
    for malfunction in Malfunction
    if malfunction.name is not None
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyValveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    data = entry.runtime_data
    async_add_entities(
        MalfunctionSensor(data, description)
        for description in BINARY_SENSOR_DESCRIPTIONS
        if description.malfunction in data.valve.malfunctions
    )


class MalfunctionSensor(EnergyValveEntity, BinarySensorEntity):
    """Whether the valve reports one malfunction."""

    entity_description: MalfunctionDescription

    @property
    @override
    def is_on(self) -> bool | None:
        if (malfunction := self.valve.error_state.malfunction) is None:
            return None
        return self.entity_description.malfunction in malfunction
