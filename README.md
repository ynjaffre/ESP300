# ESP300

Small Python tool to drive a Newport ESP300 controller over RS-232 (pyserial) with a Tkinter GUI, and stream axis positions over TCP (localhost or LAN).

## Installation

```
pip install -r requirements.txt
```

## Run

```
python esp300_gui.py
```

Defaults: **COM14**, **19200 baud**, 8N1, RTS/CTS handshake (editable in the GUI or in `esp300.py`).

## Features

- Custom name for each axis (1 to 3), saved in `config.json` with *Save settings*
- Absolute / relative move, Home, velocity, Motor ON/OFF, per-axis Stop and STOP ALL
- Periodic read of positions (`nTP`) and motion state (`nMD?`)

## Feedback TCP

In the *TCP feedback* box pick the host (`127.0.0.1` for local only, `0.0.0.0` for LAN), the port and the period in ms, then hit *Start*.
Every connected client gets one JSON line per period:

```json
{"time": "2026-11-26T09:00:00.123", "axes": [{"axis": 1, "name": "X", "position": 1.2345, "moving": false}]}
```

Test client:

```
python tcp_client.py 127.0.0.1 5000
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
| `nMD?` | motion done |
| `TB?` | last error |
