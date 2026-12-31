# Belimo Energy Valve for Home Assistant

Reads and controls a **Belimo Energy Valve 4** (EV..R2+BAC, EV..R2+KBAC,
EV..R2+MID, EV..R3+BAC; DN 15 to 50) over Modbus, locally and without a cloud.

This is a community project. It is not made, supported or endorsed by Belimo.
"Belimo" and "Energy Valve" belong to their owner.

## What you get

| | |
| :--- | :--- |
| **Measurements** | Flow, valve position, T1, T2, ΔT, the additional sensor, heating and cooling power, glycol concentration (disabled by default) |
| **Meters** | Heating energy, cooling energy and volume, ready for the energy dashboard and long-term statistics |
| **Control** | The setpoint in % and the override (open, close, minimum, maximum or nominal flow, motor stop) |
| **Settings** | Control mode, setpoint source, ΔT limitation and ΔT setpoint, bus fail action, bus watchdog timeout, bus fail action after startup |
| **Malfunctions** | One problem sensor per malfunction the valve can report, such as a blocked actuator, reverse flow, air in the flow sensor, freeze warning or an expired bus watchdog |

What is there depends on the valve's firmware. The integration asks the valve
which registers it has, also after a firmware update:

- With version 4.1 there are 14 malfunctions, and no bus fail action or
  watchdog settings.
- Newer versions have 19 malfunctions, the bus fail action and the watchdog
  timeout, and the latest ones the bus fail action after startup as well.

The valve does not tell its own firmware version over Modbus, only that of its
communication module, so Home Assistant does not show one.

Versions 1 to 3 of the Energy Valve have a different register map and are not
supported.

## Requirements

- Home Assistant 2026.10 or newer.
- **Modbus** selected as the valve's bus protocol, in the Belimo Assistant app
  or on the valve's web page.
- The valve on your network (Modbus TCP), or its RS485 terminals on a serial
  port or a Modbus gateway.

## Installation

### Marketplace

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=davidfreina&repository=ha-belimo-energy-valve&category=integration)

This integration is not in the Marketplace catalog, so you add it as a custom
repository. That takes an administrator and a GitHub account; if yours is not
connected yet, Home Assistant asks you to do so along the way.

1. Select the button above and let Home Assistant add the repository. Or go to
   **Settings** > **Marketplace**, select **Add from link** and enter
   `https://github.com/davidfreina/ha-belimo-energy-valve`.
2. Open **Belimo Energy Valve** in the Marketplace and select **Install**.
3. Restart Home Assistant if it asks you to.

The Marketplace is part of Home Assistant 2026.11 and newer, where it replaces
HACS. On Home Assistant 2026.10, add the same address in HACS under **Custom
repositories**, with the type **Integration**.

### Manually

Copy `custom_components/belimo_energy_valve` into the `custom_components`
folder of your Home Assistant configuration and restart Home Assistant.

## Setup

Go to **Settings** > **Devices & services** > **Add integration**, pick
**Belimo Energy Valve** and choose how the valve is connected. The fields start
with the valve's factory settings: port 502 and unit ID 1, or 38400 baud, 8N2
and unit ID 1. To change the connection later, use **Reconfigure**.

## Good to know

- **The setpoint does nothing?** The valve only follows it while **Setpoint
  source** is **Bus**. The factory setting can be the analog input. What the
  percentage refers to, position, flow or power, is up to **Control mode**.
- **The bus watchdog wants writes, not reads.** With a **Bus fail action**
  other than **None**, the valve carries that action out when neither the
  setpoint nor the override has been *written* for the **Bus watchdog
  timeout** (120 seconds by default). This integration does not repeat the
  setpoint on its own. If you use the watchdog, write the setpoint regularly
  from an automation, also when it has not changed.
- **Settings are for setting up.** The valve stores the entities under
  "Configuration" permanently, and Belimo asks not to write them on a regular
  basis. Automate the setpoint and the override instead. (The ΔT setpoint is
  the exception; it may be written regularly.)
- **After a power cut** the valve reads 0 everywhere for up to 190 seconds.
  The integration waits until the valve is ready, so the zeros show up neither
  in your history nor in the meters.
- **Flow** is shown in the unit selected on the valve.
- Measurements are read every 10 seconds and settings every 60 seconds.
- Home Assistant shares Modbus connections: other integrations using the same
  gateway take turns with this one.

## Troubleshooting

Turn on debug logging:

```yaml
logger:
  logs:
    custom_components.belimo_energy_valve: debug
    modbus_connection: debug
```

For a wrong or missing value, open an issue and attach the diagnostics
download of the entry. It contains every register the integration reads,
without the serial number and the address of your valve.

## Status

Written from Belimo's Modbus documents for version 4.1 and 4.3.3, and in use on
one valve over Modbus TCP. Cooling, glycol, RS485 and firmware 4.1 have only
been tested against a simulated valve so far. Reports are welcome.

Differential pressure control needs an extra sensor; its measurements are not
covered yet.

## Development

The repository follows
[integration_blueprint](https://github.com/ludeeus/integration_blueprint). Open
it in the dev container, then run `scripts/develop`, `scripts/lint` or
`scripts/test` (needs `requirements_test.txt`). The register map is in
`custom_components/belimo_energy_valve/energy_valve.py`.

## License

[Apache License 2.0](LICENSE)
