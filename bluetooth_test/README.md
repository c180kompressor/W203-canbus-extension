# HC-06 Bluetooth smoke test

This sketch isolates the Bluetooth path from all CAN-bus and car functionality. It tests whether the phone and Arduino can exchange complete, verifiable messages through the HC-06.

The test is based on the original implementation in `IC_CUSTOM_TEXT/phoneBluetooth.cpp` and the original construction in `IC_CUSTOM_TEXT/Car.cpp`. Those files use an HC-06 at 9600 baud with Arduino pins 6 and 7.

## Wiring used by the sketch

| HC-06 pin | Arduino Uno pin | Direction |
| --- | --- | --- |
| TXD | D6 | HC-06 to Arduino (Arduino RX) |
| RXD | D7 | Arduino to HC-06 (Arduino TX) |
| GND | GND | Common ground |
| VCC | As shown in the existing hardware setup | Module power |

`SoftwareSerial` takes its pins in `(RX, TX)` order, so the sketch deliberately declares `SoftwareSerial bluetooth(6, 7)`.

There is a likely pin-order bug in `ARDUINO_CODE/Bluetooth.cpp`: its constructor accepts `(rx, tx)` but creates `SoftwareSerial(tx, rx)`. This test follows the earlier original implementation and the setup diagram instead of copying that reversal.

Do not change wiring while the circuit or car is powered. Also verify that the particular HC-06 breakout board you own accepts the supply voltage and RXD signal level used by your existing setup; a bare HC-06 radio module and a breakout board are not electrically identical.

## Upload and test

1. Open `bluetooth_test.ino` in the Arduino IDE. The folder and sketch names already match, as required by the IDE.
2. Select the same Arduino Uno board and COM port you normally use, then upload the sketch. No CAN library is needed; `SoftwareSerial` is included with the AVR Arduino core.
3. Open Arduino Serial Monitor at **115200 baud**. You should see `HC-06 Bluetooth test ready` and a status line every five seconds.
4. In the Android Bluetooth settings, pair with **HC-06**. Use the module's configured PIN; common factory defaults are `1234` and `0000`.
5. On the phone, use a Bluetooth serial-terminal app that supports **Classic Bluetooth SPP/RFCOMM**. A BLE-only terminal cannot connect to an HC-06. Connect it to the paired HC-06.
6. Disable the terminal app's local echo if it has that option. Send `hello` (any line-ending setting is fine).

Expected result:

- The phone receives `ACK,1,5`.
- The Uno's built-in LED briefly lights when bytes pass through it.
- The USB Serial Monitor displays both a readable and hexadecimal version:

```text
[PHONE #1] 5 bytes: "hello"
[PHONE #1 HEX] 68 65 6C 6C 6F
```

For the opposite direction, enter `world` in the Arduino Serial Monitor and press **Send**. The phone should receive:

```text
PC,1,5,world
```

The explicit message number and payload length make missing or duplicated bytes visible immediately.

## Why the original byte echo could lose characters

The first version returned each Bluetooth byte as soon as it was received. On an Arduino Uno, `SoftwareSerial` cannot reliably receive while it is transmitting. If the phone sent several bytes back-to-back, echoing the first byte could prevent reception of a following byte.

The revised sketch treats the link as half-duplex:

1. It receives an entire burst into a buffer.
2. It waits until no byte has arrived for 40 ms.
3. It prints readable and hexadecimal diagnostics.
4. Only then does it transmit an acknowledgement.

Messages are limited to 96 bytes in this diagnostic sketch. Longer messages produce an `ERR` response instead of silently truncating data.

## What each failure means

| Observation | Most likely area to check |
| --- | --- |
| HC-06 is not discoverable | Module power, its status LED, and whether it is already connected to another phone. Arduino code is not needed for Bluetooth discovery. |
| Phone connects, but the receive counter stays at zero | HC-06 TXD to Arduino D6, common ground, or the module's UART baud rate. |
| PC shows the correct phone message but the phone gets no `ACK` | Arduino D7 to HC-06 RXD, signal level, or the terminal app's receive view. |
| Readable text is wrong and the HEX values are not the sent byte values | The HC-06 UART may be configured to a baud rate other than the repository default of 9600, or bytes are being corrupted electrically. |
| Text appears twice on the phone | Disable local echo in the phone terminal. |
| An `OVERFLOW` error appears | The sender exceeded the 96-byte diagnostic limit or sent faster than the Uno's software UART could accept. |

## Relationship to the repository Android app

The included Android app looks specifically for an already-paired device named `HC-06` and uses the standard SPP UUID. Its application messages use a binary packet format:

```text
[payload length: 1 byte] [command: 1 byte] [arguments: 0..254 bytes]
```

This diagnostic sketch uses human-readable `ACK` and `PC` lines, so it should be tested with a generic serial terminal rather than the repository Android app. It does not yet implement the app's binary packet protocol.

For production functionality, the existing packet format should be strengthened with a synchronization marker, bounded length, message sequence number, checksum, receive timeout, and acknowledgement/retry rules. The current buffered test establishes whether the underlying HC-06 UART link is reliable before those protocol changes are added.

This is a bench/test sketch only. Re-upload `ARDUINO_CODE/ARDUINO_CODE.ino` before returning the module to normal operation in the car.
