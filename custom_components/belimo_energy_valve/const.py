"""Constants for the Belimo Energy Valve integration."""

from datetime import timedelta

DOMAIN = "belimo_energy_valve"

MANUFACTURER = "Belimo"
MODEL = "Energy Valve 4"

CONF_BAUDRATE = "baudrate"
CONF_FRAMING = "framing"
CONF_UNIT_ID = "unit_id"

TYPE_SERIAL = "serial"
TYPE_TCP = "tcp"

DEFAULT_PORT = 502
DEFAULT_UNIT_ID = 1
# The valve's factory settings for its RS485 port.
DEFAULT_BAUDRATE = 38400
DEFAULT_FRAMING = "8N2"
BAUDRATES = (9600, 19200, 38400, 76800, 115200)
FRAMINGS = ("8N2", "8N1", "8E1", "8O1")

READINGS_INTERVAL = timedelta(seconds=10)
SETTINGS_INTERVAL = timedelta(seconds=60)
