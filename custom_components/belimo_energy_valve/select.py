"""Selects for the Belimo Energy Valve."""

from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, override

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory

from .energy_valve import (
    BusFailAction,
    ControlMode,
    DeltaTLimitation,
    OverrideControl,
    SetpointSource,
)
from .entity import (
    EnergyValveEntity,
    EnergyValveEntityDescription,
    enum_options,
    served,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .data import EnergyValveConfigEntry

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EnergyValveSelectDescription(
    SelectEntityDescription, EnergyValveEntityDescription
):
    """Describe a select backed by an enum register."""

    options_enum: type[IntEnum]


def _setting(
    key: str, component: str, options_enum: type[IntEnum]
) -> EnergyValveSelectDescription:
    """Describe a setting the valve stores permanently."""
    return EnergyValveSelectDescription(
        key=key,
        component=component,
        translation_key=key,
        entity_category=EntityCategory.CONFIG,
        options=enum_options(options_enum),
        options_enum=options_enum,
    )


SELECT_DESCRIPTIONS: tuple[EnergyValveSelectDescription, ...] = (
    EnergyValveSelectDescription(
        key="override_control",
        component="control",
        translation_key="override_control",
        options=enum_options(OverrideControl),
        options_enum=OverrideControl,
    ),
    _setting("control_mode", "mode", ControlMode),
    _setting("setpoint_source", "mode", SetpointSource),
    _setting("bus_fail_action", "bus_fail", BusFailAction),
    _setting("delta_t_limitation", "delta_t_manager", DeltaTLimitation),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyValveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    data = entry.runtime_data
    async_add_entities(
        EnergyValveSelect(data, description)
        for description in served(data, SELECT_DESCRIPTIONS)
    )


class EnergyValveSelect(EnergyValveEntity, SelectEntity):
    """Defines a choice the valve can be given."""

    entity_description: EnergyValveSelectDescription

    @property
    @override
    def current_option(self) -> str | None:
        value = self.field_value
        return value.name.lower() if isinstance(value, IntEnum) else None

    @override
    async def async_select_option(self, option: str) -> None:
        await self.async_write(self.entity_description.options_enum[option.upper()])
