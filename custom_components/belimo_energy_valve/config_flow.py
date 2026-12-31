"""Config flow for the Belimo Energy Valve."""

import logging
from typing import TYPE_CHECKING, Any, override

import probatio
from homeassistant.components.modbus import async_get_temporary_unit
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT, CONF_TYPE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    SerialPortSelector,
    TextSelector,
)
from modbus_connection import ModbusError

from .const import (
    BAUDRATES,
    CONF_BAUDRATE,
    CONF_FRAMING,
    CONF_UNIT_ID,
    DEFAULT_BAUDRATE,
    DEFAULT_FRAMING,
    DEFAULT_PORT,
    DEFAULT_UNIT_ID,
    DOMAIN,
    FRAMINGS,
    MANUFACTURER,
    MODEL,
    TYPE_SERIAL,
    TYPE_TCP,
)
from .energy_valve import EnergyValve, NotAnEnergyValveError, ValveStartingError
from .helpers import create_modbus_params

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

UNIT_ID_SELECTOR = probatio.All(
    NumberSelector(NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=1, max=247)),
    probatio.Coerce(int),
)

TCP_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_HOST): TextSelector(),
        probatio.Required(CONF_PORT, default=DEFAULT_PORT): probatio.All(
            NumberSelector(
                NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=1, max=65535)
            ),
            probatio.Coerce(int),
        ),
        probatio.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): UNIT_ID_SELECTOR,
    }
)

SERIAL_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_DEVICE): SerialPortSelector(),
        probatio.Required(CONF_BAUDRATE, default=str(DEFAULT_BAUDRATE)): SelectSelector(
            SelectSelectorConfig(
                options=[str(baudrate) for baudrate in BAUDRATES],
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        probatio.Required(CONF_FRAMING, default=DEFAULT_FRAMING): SelectSelector(
            SelectSelectorConfig(
                options=list(FRAMINGS), mode=SelectSelectorMode.DROPDOWN
            )
        ),
        probatio.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID): UNIT_ID_SELECTOR,
    }
)

SCHEMAS = {TYPE_TCP: TCP_SCHEMA, TYPE_SERIAL: SERIAL_SCHEMA}


async def _async_probe(hass: HomeAssistant, data: Mapping[str, Any]) -> str | None:
    """Identify the valve, or raise; return its unique ID if it has one."""
    params = create_modbus_params(data)
    async with async_get_temporary_unit(hass, params, data[CONF_UNIT_ID]) as unit:
        valve = EnergyValve(unit)
        await valve.async_identify()
        report = await valve.async_update_readings()
    if not report.updated:
        raise next(iter(report.failed.values()))
    if (serial := valve.serial_parts) is None:
        return None
    return "-".join(str(part) for part in serial)


def _link(data: Mapping[str, Any]) -> dict[str, Any]:
    """Return the part of the entry data that names a device on a link."""
    if data[CONF_TYPE] == TYPE_SERIAL:
        keys: tuple[str, ...] = (CONF_TYPE, CONF_DEVICE, CONF_UNIT_ID)
    else:
        keys = (CONF_TYPE, CONF_HOST, CONF_PORT, CONF_UNIT_ID)
    return {key: data[key] for key in keys}


def _entry_data(connection_type: str, user_input: dict[str, Any]) -> dict[str, Any]:
    """Turn a filled-in form into entry data."""
    data = {CONF_TYPE: connection_type, **user_input}
    if connection_type == TYPE_SERIAL:
        data[CONF_BAUDRATE] = int(data[CONF_BAUDRATE])
    return data


def _form_values(data: Mapping[str, Any]) -> dict[str, Any]:
    """Turn entry data into what the form shows."""
    values = dict(data)
    if CONF_BAUDRATE in values:
        values[CONF_BAUDRATE] = str(values[CONF_BAUDRATE])
    return values


class EnergyValveConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for the valve."""

    VERSION = 1

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick how the valve is reached."""
        return self.async_show_menu(
            step_id="user", menu_options=[TYPE_TCP, TYPE_SERIAL]
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user change how the valve is reached."""
        return self.async_show_menu(
            step_id="reconfigure", menu_options=[TYPE_TCP, TYPE_SERIAL]
        )

    async def async_step_tcp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a valve reached over the network."""
        return await self._async_step_link(TYPE_TCP, user_input)

    async def async_step_serial(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a valve reached over a serial port."""
        return await self._async_step_link(TYPE_SERIAL, user_input)

    async def _async_step_link(
        self, connection_type: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Ask for the link settings, probe the valve and store them."""
        entry = (
            self._get_reconfigure_entry() if self.source == SOURCE_RECONFIGURE else None
        )
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            data = _entry_data(connection_type, user_input)
            if entry is None or _link(data) != _link(entry.data):
                self._async_abort_entries_match(_link(data))

            released = entry is not None and await self._async_release(entry.data, data)
            unique_id, errors, placeholders = await self._async_validate(data)
            if released and entry is not None:
                # Held open again whatever happens; a success then reloads it.
                await self.hass.config_entries.async_setup(entry.entry_id)
            if not errors:
                if entry is not None:
                    return await self._async_update(entry, unique_id, data)
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(updates=data)
                return self.async_create_entry(
                    title=f"{MANUFACTURER} {MODEL}", data=data
                )

        if user_input is None and entry is not None:
            user_input = _form_values(entry.data)
        return self.async_show_form(
            step_id=connection_type,
            data_schema=self.add_suggested_values_to_schema(
                SCHEMAS[connection_type], user_input
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_update(
        self, entry: Any, unique_id: str | None, data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Store new link settings, if they lead to the same valve."""
        if unique_id is not None:
            await self.async_set_unique_id(unique_id)
            if entry.unique_id is None:
                self._abort_if_unique_id_configured()
            else:
                self._abort_if_unique_id_mismatch(reason="another_valve")
        return self.async_update_reload_and_abort(
            entry, unique_id=unique_id or entry.unique_id, data=data
        )

    async def _async_release(
        self, current: Mapping[str, Any], new: Mapping[str, Any]
    ) -> bool:
        """
        Let go of the entry's link where the probe could not share it.

        New line settings on the same serial port cannot be tried while the
        entry holds the port open with the old ones.
        """
        entry = self._get_reconfigure_entry()
        if entry.state not in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_RETRY):
            return False
        old_params, new_params = (
            create_modbus_params(current),
            create_modbus_params(new),
        )
        if new_params.endpoint != old_params.endpoint or new_params == old_params:
            return False
        return await self.hass.config_entries.async_unload(entry.entry_id)

    async def _async_validate(
        self, data: dict[str, Any]
    ) -> tuple[str | None, dict[str, str], dict[str, str]]:
        """Probe the valve; return its unique ID, errors and placeholders."""
        try:
            return await _async_probe(self.hass, data), {}, {}
        except ValveStartingError:
            return None, {"base": "valve_starting"}, {}
        except NotAnEnergyValveError:
            return None, {"base": "not_an_energy_valve"}, {}
        except (ModbusError, HomeAssistantError) as err:
            error = str(err) or type(err).__name__
            return None, {"base": "cannot_connect"}, {"error": error}
        except Exception:
            _LOGGER.exception("Unexpected error probing the valve")
            return None, {"base": "unknown"}, {}
