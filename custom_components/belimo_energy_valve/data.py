"""Custom types for the Belimo Energy Valve integration."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry

if TYPE_CHECKING:
    from .coordinator import EnergyValveCoordinator
    from .energy_valve import EnergyValve

type EnergyValveConfigEntry = ConfigEntry[EnergyValveData]


@dataclass
class EnergyValveData:
    """What the integration keeps for one valve."""

    valve: EnergyValve
    readings: EnergyValveCoordinator
    settings: EnergyValveCoordinator

    def coordinator_for(self, component: str) -> EnergyValveCoordinator:
        """Return the coordinator polling a group of registers."""
        if component in self.valve.readings_components:
            return self.readings
        return self.settings
