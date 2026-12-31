"""Data update coordinator for the Belimo Energy Valve."""

import logging
from typing import TYPE_CHECKING, override

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from modbus_connection import ModbusError
from modbus_connection.model import UpdateReport

from .const import DOMAIN
from .energy_valve import ValveStartingError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from datetime import timedelta

    from homeassistant.core import HomeAssistant

    from .data import EnergyValveConfigEntry
    from .energy_valve import EnergyValve

_LOGGER = logging.getLogger(__name__)


class EnergyValveCoordinator(DataUpdateCoordinator[UpdateReport]):
    """Run one of the valve's update methods on its own interval."""

    config_entry: EnergyValveConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EnergyValveConfigEntry,
        valve: EnergyValve,
        poll: Callable[[], Awaitable[UpdateReport]],
        interval: timedelta,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=interval,
        )
        self.valve = valve
        self._poll = poll
        self._failed: frozenset[str] = frozenset()

    @override
    async def _async_update_data(self) -> UpdateReport:
        try:
            report = await self._poll()
            # An update interrupts the connection and can bring new registers.
            features_changed = (
                not self.last_update_success
                and await self.valve.async_features_changed()
            )
        except ValveStartingError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="valve_starting"
            ) from err
        except ModbusError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="modbus_error"
            ) from err
        if not report.updated:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="nothing_answered"
            ) from ExceptionGroup("every read failed", list(report.failed.values()))

        for name in sorted(report.failed.keys() - self._failed):
            _LOGGER.warning(
                "%s: %s could not be read: %s", self.name, name, report.failed[name]
            )
        for name in sorted(self._failed - report.failed.keys()):
            _LOGGER.info("%s: %s is available again", self.name, name)
        self._failed = frozenset(report.failed)

        if features_changed:
            _LOGGER.info("%s: the valve was updated, reloading", self.name)
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        return report
