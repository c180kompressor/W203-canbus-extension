# In-car Bluetooth music controls experiment

This is a separate Arduino Uno sketch copied from `ARDUINO_CODE`. It preserves
the AMG menu on the cluster telephone page and adds one-way steering-wheel music
controls through the HC-06. The production sketch remains unchanged, so either
folder can be opened and uploaded independently in Arduino IDE.

## Behavior

Music commands are sent only for a button press whose `0x1CA` steering-wheel
frame says it began on the audio page. Byte 0 of that frame identifies Audio as
`0x03` and Telephone as `0x05`. The page is saved at the start of the press and
used when the button is released, so a stale global page cannot misroute it.

The global cluster page starts as `OTHER`; the sketch makes no Audio or
Telephone assumption at power-up. It retains the known Audio enter/exit
handling and also updates the global page from a completed `0x1CA` press. The
unreliable `0x1D0` Telephone enter/exit signatures are deliberately not used.

| Cluster page | Steering-wheel button | Result |
| --- | --- | --- |
| Audio | Arrow up | Next track |
| Audio | Arrow down | Previous track |
| Audio | Phone answer | Toggle play/pause |
| Audio | Phone hang up | Toggle play/pause |
| Telephone | Arrow up | Next AMG menu page |
| Telephone | Arrow down | Previous AMG menu page |
| Telephone | Either phone button | No custom action |
| Any other page | Any of the buttons above | No custom action |

Commands are emitted once when a short press is released, matching the existing
`WHEEL_CONTROLS` behavior. Long presses are deliberately ignored by the routing
table for now and their stored state is cleared on release.

## Hardware

CAN wiring and chip-select pins are identical to `ARDUINO_CODE`:

- CAN B MCP2515 CS: D8
- CAN C MCP2515 CS: D10

HC-06 wiring is identical to the earlier Bluetooth tests:

| HC-06 | Arduino Uno |
| --- | --- |
| TXD | D6 (Arduino software RX) |
| RXD | D7 (Arduino software TX) |
| GND | GND |
| VCC | Existing verified module supply |

The HC-06 UART runs at 9600 baud. USB Serial Monitor runs at 115200 baud.

## Controls-only bridge mode

When the sketch detects the phone's initial packets, and immediately before each
steering-wheel command, it sends this three-byte packet:

```text
02 07 01
```

It means `length=2`, `command=bridge mode`, `mode=controls only`. The updated
W203 Music Bridge Android app then stops sending track metadata, position, pings,
and control-result packets for that Bluetooth session. This keeps the link
Arduino-to-phone except for a few bytes that arrive during negotiation. Those
startup bytes are discarded without parsing. There is no periodic Bluetooth
transmission while the phone is absent, avoiding unnecessary SoftwareSerial work
in the CAN-processing loop.

Music controls use the same framed protocol as `bluetooth_music_test`:

```text
02 01 02  -> next
02 01 03  -> previous
02 01 04  -> toggle play/pause
```

The toggle value `0x04` is a new argument under music-control command `0x01`;
it does not conflict with the repository's old command ID `0x04`.

## Upload and test

1. Build and install the latest Android APK from
   `androidApp/musicBridge/build/outputs/apk/debug/musicBridge-debug.apk`.
2. Confirm playback access remains enabled and the app connects to the paired
   HC-06.
3. Open `bluetooth_controls_in_car.ino` in Arduino IDE. The sketch name matches
   its directory, as required by Arduino IDE.
4. Select **Arduino Uno** and the correct COM port, then upload.
5. Open Serial Monitor at 115200 baud. Startup should report
   `W203 AMG menu + Bluetooth controls ready`.
6. In the telephone page, verify that Arrow Up and Arrow Down change the AMG
   menu screen and that the phone buttons do not change it.
7. Move into the audio page and test all four mappings in the table above.
   Serial Monitor reports `[BT CONTROL] NEXT`, `PREVIOUS`, or `PLAY/PAUSE`.
8. Leave the audio page and confirm the same buttons no longer control music.
   At startup, before the first direct page observation, the safe state is
   `OTHER` and no page-dependent action is assumed.

Before changing wiring, disconnect power from the Arduino/car circuit. To return
to the current production firmware, upload `ARDUINO_CODE/ARDUINO_CODE.ino`.

## Uno scope

This build intentionally does not allocate `AUDIO_DISPLAY`, `MUSIC`, diagnostic
menu, or metadata buffers. The copied source files remain in the experiment for
easy future merging, but unused code is removed by the linker. The verified Uno
build uses 16,254 bytes of flash and 620 bytes of statically allocated SRAM.
