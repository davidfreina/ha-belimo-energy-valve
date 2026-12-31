"""Base entity for the Belimo Energy Valve."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, override

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from modbus_connection import ModbusError

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import EnergyValveCoordinator

if TYPE_CHECKING:
    from enum import IntEnum

    from .data import EnergyValveData
    from .energy_valve import EnergyValve


@dataclass(frozen=True, kw_only=True)
class EnergyValveEntityDescription(EntityDescription):
    """Describe an entity backed by the register field its key names."""

    component: str  # the group of registers, an attribute of EnergyValve


class EnergyValveEntity(CoordinatorEntity[EnergyValveCoordinator]):
    """Defines a base entity of the valve."""

    _attr_has_entity_name = True
    entity_description: EnergyValveEntityDescription

    def __init__(
        self, data: EnergyValveData, description: EnergyValveEntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(data.coordinator_for(description.component))
        self.entity_description = description
        entry = self.coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=entry.title,
            serial_number=_serial_number(self.valve),
            # Not on Modbus: the version there is the communication module's.
            sw_version=None,
        )

    @property
    def valve(self) -> EnergyValve:
        """The valve this entity belongs to."""
        return self.coordinator.valve

    @property
    def field_value(self) -> Any:
        """What the entity's register field last read."""
        component = self.valve.component(self.entity_description.component)
        return getattr(component, self.entity_description.key)

    @property
    @override
    def available(self) -> bool:
        """Whether this entity's registers answered the most recent poll."""
        return (
            super().available
            and self.entity_description.component not in self.coordinator.data.failed
        )

    async def async_write(self, value: Any) -> None:
        """Write the entity's register, then read the settings back."""
        component = self.valve.component(self.entity_description.component)
        try:
            await component.write(self.entity_description.key, value)
        except (ValueError, OverflowError) as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_value",
                translation_placeholders={"value": str(value)},
            ) from err
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="write_failed"
            ) from err
        await self.coordinator.async_request_refresh()


def _serial_number(valve: EnergyValve) -> str | None:
    """Return the serial number as printed, its missing third part as xxx."""
    if (parts := valve.serial_parts) is None:
        return None
    return f"{parts[0]:05d}-{parts[1]:05d}-xxx-{parts[2]:03d}"


def served[D: EnergyValveEntityDescription](
    data: EnergyValveData, descriptions: tuple[D, ...]
) -> list[D]:
    """Pick the descriptions this valve's firmware has registers for."""
    components = data.valve.components
    return [d for d in descriptions if d.component in components]


def enum_options(enum_type: type[IntEnum]) -> list[str]:
    """Return the option slugs a device enum maps to."""
    return [member.name.lower() for member in enum_type]
