"""Switches for the Belimo Energy Valve."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory

from .entity import EnergyValveEntity, EnergyValveEntityDescription, served

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .data import EnergyValveConfigEntry

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EnergyValveSwitchDescription(
    SwitchEntityDescription, EnergyValveEntityDescription
):
    """Describe a switch."""


SWITCH_DESCRIPTIONS: tuple[EnergyValveSwitchDescription, ...] = (
    EnergyValveSwitchDescription(
        key="bus_fail_after_startup",
        component="bus_fail_startup",
        translation_key="bus_fail_after_startup",
        entity_category=EntityCategory.CONFIG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyValveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    data = entry.runtime_data
    async_add_entities(
        EnergyValveSwitch(data, description)
        for description in served(data, SWITCH_DESCRIPTIONS)
    )


class EnergyValveSwitch(EnergyValveEntity, SwitchEntity):
    """Defines a setting of the valve that is on or off."""

    entity_description: EnergyValveSwitchDescription

    @property
    @override
    def is_on(self) -> bool | None:
        return self.field_value

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.async_write(value=True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_write(value=False)
