# W203 Music Bridge Android app

This is a focused replacement for the repository's 2019 phone app. It keeps the creator's HC-06 SPP connection and music packet format, but obtains now-playing information from Android's active media sessions instead of old Spotify-specific broadcast intents.

The original source is preserved in `androidApp/app/` for reference and is not part of the current Gradle build.

## What is reused

- Paired Bluetooth device name: `HC-06`
- Classic Bluetooth SPP UUID: `00001101-0000-1000-8000-00805F9B34FB`
- Packet framing: one length byte, one command byte, then arguments
- Commands for title, duration, position, play/pause, next/previous, and ping
- Little-endian 16-bit seconds for duration and position

The new app adds artist as command `0x05`. The repository never finished artist sending, and `0x04` was already reserved by `MEGA_CODE` for a light-show command.

The app also listens for the creator's original Arduino music-control values on command `0x01`:

- `0x00`: pause
- `0x01`: play
- `0x02`: next track
- `0x03`: previous track
- `0x04`: toggle play/pause

These are routed through the selected Android media session's transport controls. Command `0x06` is returned to the Arduino to report whether the request was dispatched.

The in-car control experiment also sends command `0x07` with value `0x01` to
request controls-only mode. For that Bluetooth session, the app continues to
receive and dispatch Arduino controls but stops transmitting metadata, position,
pings, and control-result packets. A reconnect resets the mode, and the
experimental sketch announces it again automatically.

## Build

Open the repository's `androidApp` directory as a project in a current Android Studio installation. The active module is `musicBridge`.

The project is pinned to:

- Android Gradle Plugin 8.7.3
- Gradle 8.9
- Kotlin 2.0.21
- compile/target SDK 35
- minimum Android 8.0 (API 26)
- JDK 17

Build and install the `musicBridge` debug variant. The expected APK location is:

```text
androidApp/musicBridge/build/outputs/apk/debug/musicBridge-debug.apk
```

## Phone setup and test

1. Pair the HC-06 in Android Bluetooth settings before opening the app. Its paired name must be `HC-06`.
2. Upload `bluetooth_music_test/bluetooth_music_test.ino` to the Uno and open Serial Monitor at 115200 baud.
3. Install and open **W203 Music Bridge**.
4. Accept the Android **Nearby devices** permission when requested. Android 11 and older use the legacy Bluetooth permission automatically.
5. Tap **Grant playback access**. Android opens its Notification access page; enable **W203 music playback access**, acknowledge the warning, and return to the app.
6. Tap **Connect to paired HC-06** if it has not connected automatically.
7. Start a song in Spotify, YouTube Music, a local music player, or another app that publishes a standard Android media session.

The app screen should show the selected media package, title, artist, elapsed position, duration, and playback state. The Arduino Serial Monitor should show matching `[RX ...]` lines.

Test at least these transitions:

- Start a track.
- Pause and resume.
- Seek to a different position.
- Skip to a different track.
- Let playback continue for at least 15 seconds and verify that position packets remain sequential.
- Enter `pause`, `play`, `next`, and `previous` in Arduino Serial Monitor and verify that the phone player responds.

## Automatic car startup

The app can use the connection of a separate Bluetooth A2DP music receiver as the
car-start trigger. This does not require the HC-06 to be connected first.

1. Pair both the car's music-streaming Bluetooth receiver and the HC-06 in Android
   settings.
2. Open **W203 Music Bridge** and find **Car audio automation**.
3. Select the music-streaming receiver (not the HC-06), enable the switch, and tap
   **Save automation settings**.
   Optionally enable **Open Waze when the phone is unlocked**. On Android 13 and
   newer, allow notifications so the app can offer a safe lock-screen fallback.
4. Start and then pause a track in AIMP once, so AIMP has an Android media session.
5. Turn off or disconnect the car receiver. Reconnect it by switching the car on.

When the selected receiver connects, the app immediately asks the HC-06 transport
to connect and sends play to the current media session after a 1.2-second audio-route
settling delay. If there is no current media controller, it sends Android's global
media-play key so the last resumable player can handle it.

If Waze automation is enabled and the phone is awake and unlocked, the app also
requests the official `waze://` deep link. Android 10 and newer can restrict apps
from placing another activity on screen from the background, so the exact automatic
launch behavior depends on the phone's Android build. When the screen is off or the
device requires unlocking, the app does not try to bypass the keyguard; it posts a
**Car connected — Open Waze** notification instead. Unlock the phone and tap that
notification to enter Waze. This deliberately avoids full-screen alarm/call
permissions and Accessibility access.

The trigger device is matched by its Bluetooth hardware address, so renaming a device
does not affect the automation. Playback access and Nearby devices permission must
remain enabled. Some Android vendors may stop background services under aggressive
battery-saving modes; exempt **W203 Music Bridge** and AIMP from battery optimization
if the automation stops after the phone has been idle for a long time. A force-stopped
AIMP instance may not accept Android's media-play command until AIMP is opened once.

## Current scope

This test app sends and receives data while its Android notification-listener service is active. It reconnects the HC-06 when the configured car audio device connects, but does not yet retry indefinitely after radio interference or use a checksum/retry protocol. Those are appropriate follow-up steps after bidirectional control is verified on the physical phone and HC-06.

The app truncates title and artist fields at a valid UTF-8 boundary to at most 80 bytes. Duration and position saturate at 65,535 seconds, matching the original two-byte representation.
