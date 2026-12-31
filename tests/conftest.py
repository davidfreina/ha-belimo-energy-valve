"""Fixtures for the Belimo Energy Valve tests."""

from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest
from modbus_connection.mock import MockModbusConnection, MockModbusUnit
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.syrupy import HomeAssistantSnapshotExtension

from custom_components.belimo_energy_valve.const import DOMAIN

from . import TCP_DATA, UNIQUE_ID, seed

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant
    from syrupy.assertion import SnapshotAssertion


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


@pytest.fixture
def entity_registry_enabled_by_default() -> Generator[None]:
    """Enable every entity, disabled by default or not."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        return_value=True,
        new_callable=PropertyMock,
    ):
        yield


@pytest.fixture
def snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Snapshots in Home Assistant's own format."""
    return snapshot.use_extension(HomeAssistantSnapshotExtension)


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.belimo_energy_valve.async_setup_entry",
        new_callable=AsyncMock,
        return_value=True,
    ) as mock_setup_entry:
        yield mock_setup_entry


@pytest.fixture
def connection() -> MockModbusConnection:
    """A fake Modbus connection with a valve on it."""
    connection = MockModbusConnection()
    seed(connection.for_unit(1))
    return connection


@pytest.fixture
def unit(connection: MockModbusConnection) -> MockModbusUnit:
    """The registers of the fake valve."""
    return connection.for_unit(1)


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A config entry for the valve."""
    return MockConfigEntry(
        domain=DOMAIN,
        data=TCP_DATA,
        title="Valve",
        unique_id=UNIQUE_ID,
        entry_id="01JENERGYVALVE000000000000",
    )


@pytest.fixture
def get_unit(connection: MockModbusConnection) -> Generator[MagicMock]:
    """Hand out units on the fake connection when an entry sets up."""
    with patch(
        "custom_components.belimo_energy_valve.async_get_unit",
        side_effect=lambda hass, entry, params, unit_id: connection.for_unit(unit_id),
    ) as get_unit:
        yield get_unit


@pytest.fixture
async def loaded(
    hass: HomeAssistant, config_entry: MockConfigEntry, get_unit: MagicMock
) -> MockConfigEntry:
    """Set up the valve."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return config_entry
