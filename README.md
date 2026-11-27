# ESP300

Small Python tool to drive a Newport ESP300 controller over RS-232 (pyserial) with a Tkinter GUI, and stream axis positions over UDP to Dewetron OXYGEN (localhost or LAN).

## Installation

```
pip install -r requirements.txt
```

## Run

```
python esp300_gui.py
```

Defaults: **COM14**, **19200 baud**, 8N1, RTS/CTS handshake (editable in the GUI or in `esp300.py`).

## Separate read-only parameter check

Disconnect the motion GUI first, then run:

```
python esp300_check.py
```

Select an axis (names are read from `config.json`), enter the required test
resolution in **mm**, then click *Verifier*. Optionally enter the stage
manufacturer's minimum incremental motion (MIM), also in mm. Defaults remain
COM14 / 19200 baud. Only the selected axis is queried; no motion, motor enable,
parameter write, reset or error-buffer clearing command is sent.

The report reads the unit label (`SN?`), feedback configuration (`ZB?`),
configured encoder increment (`SU?`) when encoder feedback is enabled, or
full-step increment (`FR?`) and, where applicable, microstep factor (`QS?`).
It also reads velocity (`VA?`), acceleration/deceleration (`AC?`/`AG?`) and
software limits (`SL?`/`SR?`). It flags a configured increment or supplied MIM
coarser than the requirement, invalid increments/negative motion parameters and inconsistent
software limits. A failed/missing response aborts the read with an explicit
error, not a passing report.

Linear unit labels (mm, micrometers, inches and their subunits) are converted
to mm for comparison. Counts, motor steps, angular or unknown labels cannot
be compared to mm without additional calibration. **SN is only a label**:
even a valid linear label does not prove that the configured scale matches
the physical stage. Disabled encoder feedback is explicitly inconclusive.
The stepper increment follows the interpretation used by the EPICS ESP300
driver, and is not treated as proof of mechanical resolution.

For a requirement of **1 mm**, the report recommends **one decimal in mm**
(display increment 0.1 mm). This is a readability convention, not a tolerance
or an automatic change to the main GUI. Neither its four-decimal display nor
the UDP float32 format is changed. Display rounding does **not** change
the encoder/resolver, position scale, controller resolution or servo tuning.
Do not change SU, FR, QS or PID gains just to remove displayed digits.

This is a numerical consistency check, **not metrological acceptance**:
encoder calibration, accuracy, repeatability, backlash and following error
under load still require the stage/sensor specifications and independent
measurements. It does not identify a resolver model or tune its electronics.

Command references:
[PyMeasure ESP300](https://pymeasure.readthedocs.io/en/latest/api/instruments/newport/esp300.html)
for basic queries and unit codes (documentation only: PyMeasure is not installed
or used by this project), and the
[EPICS ESP300 driver](https://github.com/epics-motor/motorNewport/blob/master/newportApp/src/drvESP300.cc)
for feedback bits and the SU/FR/QS interpretation.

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
`actual_pos` comes from `nTP`, `target_pos` from `nDP?`.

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
