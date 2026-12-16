# In-car Bluetooth music controls experiment

This is a separate Arduino Uno sketch copied from `ARDUINO_CODE`. It preserves
the AMG menu on the cluster telephone page and adds two-way music integration
through the HC-06. The phone sends now-playing data to the Audio page, while
steering-wheel controls are sent back to the phone. The production sketch
remains unchanged, so either folder can be opened and uploaded independently.

## Behavior

Music commands are sent only for a button press whose `0x1CA` steering-wheel
frame says it began on the audio page. Byte 0 of that frame identifies Audio as
`0x03` and Telephone as `0x05`. The page is saved at the start of the press and
used when the button is released, so a stale global page cannot misroute it.

The global cluster page starts as `OTHER`; the sketch makes no Audio or
Telephone assumption at power-up. It retains the known Audio enter/exit
handling and also observes the page byte on every `0x1CA` wheel frame, including
buttons that have no custom action. The unreliable `0x1D0` Telephone enter/exit
signatures are deliberately not used.

Because Telephone entry cannot be observed reliably, its AMG data is refreshed
in the background whenever Audio is not active. The cluster stores those
Telephone-page updates without showing them on Odometer or other pages, so the
latest AMG values are already present when Telephone is opened. Confirmed Audio
state suspends AMG traffic and enables only the Audio metadata updates.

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

## Audio-page display

The header shows elapsed and total time, for example `1:20/3:10`. By default,
the body shows only the song title; text wider than the cluster display scrolls
continuously. Uncomment `DISPLAY_MUSIC_ARTIST` in `defines.h` to show
`artist - title` later. Leaving it disabled also saves 161 bytes of Uno SRAM.
The upper symbol is next-track and the lower symbol is previous-track, matching
the Audio-page Arrow Up and Arrow Down actions. Non-ASCII UTF-8 characters are
replaced with `?` because the cluster does not understand UTF-8 encoding.

The phone supplies title, artist, duration, position, and play/pause state using
the same framed protocol verified by `bluetooth_music_test`. Reception is
non-blocking and incomplete or overflowing packets are discarded safely.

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

## Bidirectional bridge mode

This version no longer requests controls-only mode. Metadata flows from the
phone while control commands flow to it. Artist packets are safely ignored when
the title-only feature configuration is selected. Controls are queued until Bluetooth
reception has been quiet for 40 ms, preventing the Uno's `SoftwareSerial` from
transmitting in the middle of an incoming metadata frame.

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
5. Disconnect and reconnect the app/HC-06 once after replacing the previous
   controls-only firmware. This resets any controls-only state retained by the
   current Android Bluetooth session.
6. Open Serial Monitor at 115200 baud. Startup reports
   `W203 AMG menu + Bluetooth controls ready` and the actual free RAM remaining
   after all runtime objects have been allocated.
7. Start a song and enter the Audio page. Confirm title scrolling,
   elapsed/total time, and next/previous symbols.
8. In the Telephone page, verify that Arrow Up and Arrow Down change the AMG
   menu screen and that the phone buttons do not change it.
9. Move into the Audio page and test all four mappings in the table above.
   Serial Monitor reports `[BT CONTROL] NEXT`, `PREVIOUS`, or `PLAY/PAUSE`.
10. Leave the Audio page and confirm the same buttons no longer control music.
   At startup, before the first direct page observation, the safe state is
   `OTHER`; AMG Telephone data is prepared in the background, but button actions
   still require the page byte captured from the actual press.

Before changing wiring, disconnect power from the Arduino/car circuit. To return
to the current production firmware, upload `ARDUINO_CODE/ARDUINO_CODE.ino`.

## Uno scope

The historical implementation used duplicate 255-byte music/display buffers and
blocking Bluetooth reads. The default title-only build uses an 80-byte title
buffer, an 85-byte scrolling line, an 81-byte non-blocking receive frame, and
does not reserve two unused 140-byte CAN debug Strings on the heap. Enabling the
artist feature expands the metadata/display buffers only when it is needed.
Audio and AMG display updates are mutually exclusive, so they never generate
display traffic simultaneously. AMG refresh runs during non-Audio states to
work around the missing Telephone-entry signal.

The verified title-only Uno build uses 20,348 bytes of flash and 615 bytes of statically
allocated SRAM. Because several repository classes allocate their objects during
`setup()`, the compiler's SRAM number is not the complete runtime figure. Check
the `Free RAM after setup` Serial output during the first real-board test; this
is the meaningful safety margin.
