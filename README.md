# ESP300

Small Python tool to drive a Newport ESP300 controller over RS-232 (pyserial) with a Tkinter GUI, and stream axis positions over UDP to Dewetron OXYGEN (localhost or LAN).

## Installation

For Windows, see the [verification procedure](procedure_verification.md) for
Python 3.12/3.13, virtual environment setup and optional proxy configuration.

```
pip install -r requirements.txt
```

## Run

```
python esp300_gui.py
```

Defaults: **COM14**, **19200 baud**, 8N1, RTS/CTS handshake (editable in the GUI or in `esp300.py`).

The GUI uses **mm** for positions and **mm/s** for velocity. It checks that
each axis declares millimeters (`SN? = 2`) before moving, enabling, homing or
reading positions; it does not change the controller configuration. Stop and
motor-off commands remain available. A failed axis read prevents the whole UDP
packet from being sent for that cycle. `SN?` is only a unit label, not proof of
the physical scale: independently verify the stage calibration before moving.
After a serial response timeout, disconnect and reconnect before retrying.
Serial reads run on the GUI thread and may delay the software stop buttons;
use an independent hardware emergency stop when controlling motion.

## Separate read-only parameter check

See the [verification procedure](procedure_verification.md) (in French).

## Features

- Custom name for each axis (1 to 3), saved in `config.json` with *Save settings*
- Absolute / relative move, Home, velocity, Motor ON/OFF, per-axis Stop and STOP ALL
- Periodic read of positions (`nTP`) and motion state (`nMD?`)

## UDP feedback (Dewetron OXYGEN)

In the *UDP feedback* box set the target IP (`127.0.0.1` for the same PC, or the OXYGEN PC IP on the LAN), the port and the period in ms, then hit *Start*.

Each period one datagram is sent, packed like this for every enabled axis, in axis order:

```python
struct.pack('<ff', actual_pos, target_pos)
```

So with 3 axes enabled: `X_actual, X_target, Y_actual, Y_target, Z_actual, Z_target` (6 x float32, little-endian, 24 bytes).
`actual_pos` comes from `nTP`, `target_pos` from `nDP?`; both are in mm.

Test listener (don't run it at the same time as OXYGEN on the same port):

```
python udp_client.py 5000
```

## ESP300 commands used

| Command | Purpose |
|---|---|
| `VE?` | firmware version |
| `nMO` / `nMF` | motor on / off |
| `nOR` | homing |
| `nPAx` / `nPRx` | absolute / relative move |
| `nVAx` | velocity |
| `nST` / `ST` | stop axis / all |
| `nTP` | read position |
| `nDP?` | read target position |
| `nMD?` | motion done |
| `TB?` | last error |
