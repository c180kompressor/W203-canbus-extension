package com.w203.musicbridge

object BridgeState {
    @Volatile var bluetoothStatus: String = "Not connected"
    @Volatile var bluetoothConnected: Boolean = false
    @Volatile var listenerConnected: Boolean = false
    @Volatile var sourcePackage: String = ""
    @Volatile var title: String = ""
    @Volatile var artist: String = ""
    @Volatile var durationMs: Long = 0
    @Volatile var positionMs: Long = 0
    @Volatile var playing: Boolean = false
    @Volatile var lastEvent: String = "Waiting for playback access"
}
