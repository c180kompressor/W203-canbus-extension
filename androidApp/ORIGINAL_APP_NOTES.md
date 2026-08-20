# Original Android app assessment

The source under `app/` is retained unchanged as a reference implementation. It is excluded from `settings.gradle`; `musicBridge/` is the active build module.

The original app already implemented most of the desired path:

- It connected to an already-paired device named `HC-06` using Bluetooth Classic SPP.
- It sent title (`0x00`), playback state (`0x01`), duration (`0x02`), position (`0x03`), and ping (`0xFF`) packets.
- The matching Arduino code in `MEGA_CODE` parsed those packets and advanced the playback position locally.

It was not directly suitable for the new test because:

- Artist handling was left as `TODO` in `Music.kt`.
- Playback discovery depended on old `com.spotify.music.*` and `com.android.music.metachanged` broadcasts rather than standard active media sessions.
- It targeted Android 10 and did not request the runtime `BLUETOOTH_CONNECT` permission required when targeting Android 12 or newer.
- Its Gradle 4.10.1, Android Gradle Plugin 3.1.0, pre-release Kotlin 1.3, Bintray, and JCenter configuration is obsolete.
- Bluetooth reads assumed one stream read would return a complete packet, which is not guaranteed for a stream transport.

The new module therefore reuses the protocol and SPP behavior, while replacing media discovery, permissions, and build tooling.
