"""Integrate the Belimo Energy Valve into Home Assistant."""

from typing import TYPE_CHECKING

from homeassistant.components.modbus import async_get_unit
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from modbus_connection import ModbusError

from .const import CONF_UNIT_ID, DOMAIN, READINGS_INTERVAL, SETTINGS_INTERVAL
from .coordinator import EnergyValveCoordinator
from .data import EnergyValveConfigEntry, EnergyValveData
from .energy_valve import EnergyValve, NotAnEnergyValveError, ValveStartingError
from .helpers import create_modbus_params

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: EnergyValveConfigEntry) -> bool:
    """Set up a valve from a config entry."""
    unit = async_get_unit(
        hass, entry, create_modbus_params(entry.data), entry.data[CONF_UNIT_ID]
    )
    valve = EnergyValve(unit)
    try:
        await valve.async_identify()
    except ValveStartingError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="valve_starting"
        ) from err
    except NotAnEnergyValveError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="not_an_energy_valve"
        ) from err
    except ModbusError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="modbus_error"
        ) from err

    readings = EnergyValveCoordinator(
        hass, entry, valve, valve.async_update_readings, READINGS_INTERVAL
    )
    settings = EnergyValveCoordinator(
        hass, entry, valve, valve.async_update_settings, SETTINGS_INTERVAL
    )
    await readings.async_config_entry_first_refresh()
    await settings.async_config_entry_first_refresh()
    entry.runtime_data = EnergyValveData(valve, readings, settings)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: EnergyValveConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
