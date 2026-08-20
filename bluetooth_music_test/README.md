# Bluetooth music metadata test

This test reuses the binary Bluetooth protocol from the repository's `androidApp` and `MEGA_CODE`, but removes every CAN dependency. It lets the Arduino Serial Monitor show exactly what the phone forwards while a song plays.

## Arduino setup

The wiring and baud rates are unchanged from `bluetooth_test`:

| HC-06 | Arduino Uno |
| --- | --- |
| TXD | D6 (Arduino software RX) |
| RXD | D7 (Arduino software TX) |
| GND | GND |
| VCC | Existing module supply |

Upload `bluetooth_music_test.ino`, then open Serial Monitor at **115200 baud**.

## Packet compatibility

Each packet retains the creator's format:

```text
[frame length: 1 byte] [command: 1 byte] [arguments]
```

The length counts the command plus argument bytes, but not the length byte itself.

| Command | Meaning | Arguments |
| --- | --- | --- |
| `0x00` | Track title | UTF-8 text |
| `0x01` | Playback state/control | `0x00` pause, `0x01` play, `0x02` next, `0x03` previous |
| `0x02` | Duration | Unsigned 16-bit seconds, little-endian |
| `0x03` | Position | Unsigned 16-bit seconds, little-endian |
| `0x05` | Artist | UTF-8 text; new extension |
| `0x06` | Control result | Requested control plus `0x01` dispatched or `0x00` rejected |
| `0xFF` | Connection ping | One ignored byte, matching the original app |

`0x04` is deliberately not used for artist because `MEGA_CODE/Bluetooth.h` reserved it for a light-show command.

The receiver validates frame lengths, command argument lengths, the SoftwareSerial overflow flag, and incomplete-packet timeouts. Invalid input is reported rather than silently interpreted.

## Expected Serial Monitor output

After the phone app connects and playback begins, output should resemble:

```text
[RX TRACK] "Example Song"
[RX ARTIST] "Example Artist"
[RX DURATION] 3:10
[RX POSITION] 1:20
[RX STATE] PLAYING
[NOW] PLAYING | 1:20 / 3:10 | title="Example Song" | artist="Example Artist"
```

The Android app sends an updated position about once per second. Pause, resume, seek, and track changes should therefore be immediately visible.

## Test Arduino-to-phone music controls

Keep the song playing and set Serial Monitor to any line-ending option. Enter one command at a time:

```text
pause
play
next
previous
```

The Arduino queues the request and waits until Bluetooth reception has been quiet for 40 ms before transmitting. This avoids making the Uno's `SoftwareSerial` transmit while a metadata packet is still arriving.

For example, entering `next` should produce:

```text
[QUEUED CONTROL] NEXT
[TX CONTROL #1] NEXT
[CONTROL RESULT #1] NEXT: DISPATCHED
```

The player should change track, followed by new title, artist, duration, and position packets. `REJECTED` normally means Android had no active media session to control.

The function `queueMusicControl()` is the integration point for future steering-wheel code. Instead of parsing a USB command, a CAN button handler can queue `MUSIC_PLAYING`, `MUSIC_PAUSED`, `MUSIC_NEXT`, or `MUSIC_PREVIOUS`.

See `androidApp/musicBridge/README.md` for phone installation and permission steps.
