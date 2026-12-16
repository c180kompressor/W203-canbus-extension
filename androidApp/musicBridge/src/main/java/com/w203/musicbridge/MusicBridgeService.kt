package com.w203.musicbridge

import android.Manifest
import android.annotation.SuppressLint
import android.app.KeyguardManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.bluetooth.BluetoothA2dp
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.media.AudioManager
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.service.notification.NotificationListenerService
import android.view.KeyEvent
import android.net.Uri

class MusicBridgeService : NotificationListenerService(), BluetoothTransport.Listener {
    companion object {
        private const val WAZE_CHANNEL_ID = "car_navigation"
        private const val WAZE_NOTIFICATION_ID = 203
        private const val HC06_RETRY_INTERVAL_MS = 5000L

        @Volatile private var instance: MusicBridgeService? = null

        fun requestReconnect(): Boolean {
            val service = instance ?: return false
            service.transport.connectToPairedDevice()
            return true
        }

        fun requestAutomationRefresh(): Boolean {
            val service = instance ?: return false
            service.refreshAutomationObservation()
            return true
        }
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    private lateinit var transport: BluetoothTransport
    private lateinit var sessionManager: MediaSessionManager
    private lateinit var listenerComponent: ComponentName
    private var sessionsListenerRegistered = false
    private var currentController: MediaController? = null
    private var automationReceiverRegistered = false
    private var a2dpProfile: BluetoothA2dp? = null
    private var connectedCarAudioAddress = ""
    private var pendingCarAudioConnectionRequest = false
    private var controlsOnlyMode = false

    private var lastSentTitle: String? = null
    private var lastSentArtist: String? = null
    private var lastSentDurationSeconds: Long = -1
    private var lastSentPositionSeconds: Long = -1
    private var lastSentPlaying: Boolean? = null
    private var lastPingTime = 0L

    private val controllerCallback = object : MediaController.Callback() {
        override fun onMetadataChanged(metadata: MediaMetadata?) {
            publishSnapshot()
        }

        override fun onPlaybackStateChanged(state: PlaybackState?) {
            publishSnapshot()
        }

        override fun onSessionDestroyed() {
            refreshActiveSessions()
        }
    }

    private val sessionsListener = MediaSessionManager.OnActiveSessionsChangedListener { controllers ->
        selectController(controllers.orEmpty())
    }

    private val positionTicker = object : Runnable {
        override fun run() {
            updatePositionAndPing()
            mainHandler.postDelayed(this, 1000L)
        }
    }

    private val resumePlayback = Runnable { resumePlaybackAfterAudioConnect() }
    private val openWaze = Runnable { handleWazeOnCarConnect() }
    private val reconnectHc06 = object : Runnable {
        override fun run() {
            if (!AutomationSettings.shouldConnectHc06(this@MusicBridgeService) ||
                connectedCarAudioAddress.isBlank() || BridgeState.bluetoothConnected
            ) {
                return
            }

            transport.ensureConnectedToPairedDevice()
            mainHandler.postDelayed(this, HC06_RETRY_INTERVAL_MS)
        }
    }

    private val automationReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action != BluetoothA2dp.ACTION_CONNECTION_STATE_CHANGED) return
            val device = intent.bluetoothDeviceExtra() ?: return
            if (!isConfiguredCarAudio(device)) return

            when (intent.getIntExtra(BluetoothProfile.EXTRA_STATE, -1)) {
                BluetoothProfile.STATE_CONNECTED -> handleCarAudioConnected(device)
                BluetoothProfile.STATE_DISCONNECTED -> handleCarAudioDisconnected(device)
            }
        }
    }

    private val a2dpServiceListener = object : BluetoothProfile.ServiceListener {
        override fun onServiceConnected(profile: Int, proxy: BluetoothProfile?) {
            if (profile != BluetoothProfile.A2DP) return
            a2dpProfile = proxy as? BluetoothA2dp
            checkAlreadyConnectedCarAudio()
            if (pendingCarAudioConnectionRequest ||
                (BridgeState.bluetoothConnected &&
                    AutomationSettings.shouldConnectCarAudio(this@MusicBridgeService))
            ) {
                requestConfiguredCarAudioConnection()
            }
        }

        override fun onServiceDisconnected(profile: Int) {
            if (profile == BluetoothProfile.A2DP) {
                a2dpProfile = null
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        instance = this
        transport = BluetoothTransport(applicationContext, this)
        sessionManager = getSystemService(MediaSessionManager::class.java)
        listenerComponent = ComponentName(this, MusicBridgeService::class.java)
        createNavigationNotificationChannel()
        registerAutomationReceiver()
        refreshAutomationObservation()
    }

    override fun onListenerConnected() {
        super.onListenerConnected()
        BridgeState.listenerConnected = true
        BridgeState.lastEvent = "Playback access connected"
        registerSessionListener()
        refreshActiveSessions()
        mainHandler.removeCallbacks(positionTicker)
        mainHandler.post(positionTicker)
        if (AutomationSettings.shouldConnectHc06(this)) {
            transport.connectToPairedDevice()
        }
    }

    override fun onListenerDisconnected() {
        BridgeState.listenerConnected = false
        BridgeState.lastEvent = "Playback access disconnected"
        unregisterSessionListener()
        selectController(emptyList())
        transport.close()
        mainHandler.removeCallbacks(positionTicker)
        mainHandler.removeCallbacks(reconnectHc06)
        super.onListenerDisconnected()
    }

    override fun onDestroy() {
        mainHandler.removeCallbacks(positionTicker)
        unregisterSessionListener()
        currentController?.unregisterCallback(controllerCallback)
        currentController = null
        transport.shutdown()
        mainHandler.removeCallbacks(resumePlayback)
        mainHandler.removeCallbacks(openWaze)
        mainHandler.removeCallbacks(reconnectHc06)
        unregisterAutomationReceiver()
        closeA2dpProfile()
        BridgeState.listenerConnected = false
        BridgeState.bluetoothConnected = false
        if (instance === this) {
            instance = null
        }
        super.onDestroy()
    }

    @SuppressLint("MissingPermission")
    private fun registerAutomationReceiver() {
        if (automationReceiverRegistered) return
        val filter = IntentFilter(BluetoothA2dp.ACTION_CONNECTION_STATE_CHANGED)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(automationReceiver, filter, Context.RECEIVER_EXPORTED)
        } else {
            registerReceiver(automationReceiver, filter)
        }
        automationReceiverRegistered = true
    }

    private fun unregisterAutomationReceiver() {
        if (!automationReceiverRegistered) return
        unregisterReceiver(automationReceiver)
        automationReceiverRegistered = false
    }

    private fun refreshAutomationObservation() {
        mainHandler.post {
            mainHandler.removeCallbacks(reconnectHc06)
            if (!AutomationSettings.shouldResumePlayback(this)) {
                mainHandler.removeCallbacks(resumePlayback)
            }
            if (!AutomationSettings.shouldOpenWaze(this)) {
                mainHandler.removeCallbacks(openWaze)
            }
            if (!AutomationSettings.shouldConnectCarAudio(this)) {
                pendingCarAudioConnectionRequest = false
            }
            closeA2dpProfile()
            if (!hasBluetoothConnectPermission()) return@post

            val manager = getSystemService(BluetoothManager::class.java)
            manager?.adapter?.getProfileProxy(
                this,
                a2dpServiceListener,
                BluetoothProfile.A2DP
            )
        }
    }

    @SuppressLint("MissingPermission")
    private fun checkAlreadyConnectedCarAudio() {
        if (!hasBluetoothConnectPermission()) return
        val connectedDevice = a2dpProfile?.connectedDevices
            ?.firstOrNull { isConfiguredCarAudio(it) }
        if (connectedDevice != null) {
            handleCarAudioConnected(connectedDevice)
        } else {
            connectedCarAudioAddress = ""
            mainHandler.removeCallbacks(reconnectHc06)
        }
    }

    @SuppressLint("MissingPermission")
    private fun handleCarAudioConnected(device: BluetoothDevice) {
        if (!hasBluetoothConnectPermission() || !isConfiguredCarAudio(device)) return

        val name = device.name?.takeIf { it.isNotBlank() }
            ?: AutomationSettings.deviceName(this)
            .ifBlank { "configured car audio" }
        val isNewConnection = !device.address.equals(
            connectedCarAudioAddress,
            ignoreCase = true
        )
        connectedCarAudioAddress = device.address
        pendingCarAudioConnectionRequest = false
        BridgeState.lastEvent = "$name connected"

        if (AutomationSettings.shouldConnectHc06(this)) {
            ensureHc06ConnectedWithRetry()
        }

        if (isNewConnection) {
            mainHandler.removeCallbacks(resumePlayback)
            if (AutomationSettings.shouldResumePlayback(this)) {
                mainHandler.postDelayed(resumePlayback, 1200L)
            }

            mainHandler.removeCallbacks(openWaze)
            if (AutomationSettings.shouldOpenWaze(this)) {
                mainHandler.postDelayed(openWaze, 1600L)
            }
        }
    }

    @SuppressLint("MissingPermission")
    private fun handleCarAudioDisconnected(device: BluetoothDevice) {
        if (!device.address.equals(connectedCarAudioAddress, ignoreCase = true)) return
        connectedCarAudioAddress = ""
        mainHandler.removeCallbacks(reconnectHc06)
        mainHandler.removeCallbacks(resumePlayback)
        mainHandler.removeCallbacks(openWaze)
        val name = device.name?.takeIf { it.isNotBlank() }
            ?: AutomationSettings.deviceName(this).ifBlank { "Car audio" }
        BridgeState.lastEvent = "$name disconnected"
    }

    private fun ensureHc06ConnectedWithRetry() {
        mainHandler.removeCallbacks(reconnectHc06)
        if (BridgeState.bluetoothConnected) return
        transport.ensureConnectedToPairedDevice()
        mainHandler.postDelayed(reconnectHc06, HC06_RETRY_INTERVAL_MS)
    }

    private fun handleWazeOnCarConnect() {
        if (!AutomationSettings.shouldOpenWaze(this)) {
            return
        }

        val keyguardManager = getSystemService(KeyguardManager::class.java)
        val powerManager = getSystemService(PowerManager::class.java)
        val deviceReady = !keyguardManager.isDeviceLocked && powerManager.isInteractive

        if (!deviceReady) {
            postOpenWazeNotification()
            BridgeState.lastEvent =
                "Car audio connected; unlock and tap the Waze notification"
            return
        }

        try {
            startActivity(wazeIntent())
            BridgeState.lastEvent = "Car audio connected; requested Waze"
        } catch (_: Exception) {
            postOpenWazeNotification()
            BridgeState.lastEvent = "Could not open Waze; tap the notification"
        }
    }

    private fun wazeIntent(): Intent = Intent(Intent.ACTION_VIEW, Uri.parse("waze://"))
        .setPackage("com.waze")
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)

    private fun createNavigationNotificationChannel() {
        val notificationManager = getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            WAZE_CHANNEL_ID,
            "Car navigation",
            NotificationManager.IMPORTANCE_HIGH
        ).apply {
            description = "Offers to open Waze when the configured car connects"
        }
        notificationManager.createNotificationChannel(channel)
    }

    private fun postOpenWazeNotification() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return
        }

        val pendingIntent = PendingIntent.getActivity(
            this,
            WAZE_NOTIFICATION_ID,
            wazeIntent(),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notification = Notification.Builder(this, WAZE_CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentTitle("Car connected")
            .setContentText("Unlock and tap to open Waze")
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .setCategory(Notification.CATEGORY_NAVIGATION)
            .build()

        getSystemService(NotificationManager::class.java)
            .notify(WAZE_NOTIFICATION_ID, notification)
    }

    @SuppressLint("MissingPermission")
    private fun isConfiguredCarAudio(device: BluetoothDevice): Boolean {
        val configuredAddress = AutomationSettings.deviceAddress(this)
        return configuredAddress.isNotBlank() &&
            device.address.equals(configuredAddress, ignoreCase = true)
    }

    @SuppressLint("MissingPermission", "DiscouragedPrivateApi")
    private fun requestConfiguredCarAudioConnection() {
        if (!AutomationSettings.shouldConnectCarAudio(this) ||
            !hasBluetoothConnectPermission()
        ) {
            pendingCarAudioConnectionRequest = false
            return
        }

        val configuredAddress = AutomationSettings.deviceAddress(this)
        val configuredName = AutomationSettings.deviceName(this)
            .ifBlank { "configured car audio" }
        val adapter = getSystemService(BluetoothManager::class.java)?.adapter
        val device = adapter?.bondedDevices?.firstOrNull {
            it.address.equals(configuredAddress, ignoreCase = true)
        }
        if (device == null) {
            pendingCarAudioConnectionRequest = false
            BridgeState.lastEvent = "Cannot find paired car audio $configuredName"
            return
        }

        val profile = a2dpProfile
        if (profile == null) {
            pendingCarAudioConnectionRequest = true
            refreshAutomationObservation()
            return
        }

        if (profile.getConnectionState(device) == BluetoothProfile.STATE_CONNECTED) {
            handleCarAudioConnected(device)
            return
        }

        pendingCarAudioConnectionRequest = false
        val requested = invokeBluetoothConnect(device) ||
            invokeBluetoothConnect(profile, device)
        BridgeState.lastEvent = if (requested) {
            "HC-06 connected; requested $configuredName connection"
        } else {
            "HC-06 connected; Android blocked automatic $configuredName connection"
        }
    }

    private fun invokeBluetoothConnect(target: Any, vararg arguments: Any): Boolean {
        return try {
            val method = target.javaClass.declaredMethods.firstOrNull {
                it.name == "connect" && it.parameterTypes.size == arguments.size
            } ?: target.javaClass.methods.firstOrNull {
                it.name == "connect" && it.parameterTypes.size == arguments.size
            } ?: return false
            method.isAccessible = true
            val result = method.invoke(target, *arguments)
            result !is Boolean || result
        } catch (_: Exception) {
            false
        }
    }

    private fun resumePlaybackAfterAudioConnect() {
        refreshActiveSessions()

        val controller = currentController
        if (controller != null) {
            try {
                controller.transportControls.play()
                BridgeState.lastEvent =
                    "Car audio connected; resumed ${controller.packageName}"
                return
            } catch (_: Exception) {
                // Fall through to Android's global media-play command.
            }
        }

        val audioManager = getSystemService(AudioManager::class.java)
        val eventTime = SystemClock.uptimeMillis()
        audioManager.dispatchMediaKeyEvent(
            KeyEvent(eventTime, eventTime, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_MEDIA_PLAY, 0)
        )
        audioManager.dispatchMediaKeyEvent(
            KeyEvent(eventTime, eventTime, KeyEvent.ACTION_UP, KeyEvent.KEYCODE_MEDIA_PLAY, 0)
        )
        BridgeState.lastEvent = "Car audio connected; sent Android media-play command"
    }

    @SuppressLint("MissingPermission")
    private fun closeA2dpProfile() {
        val profile = a2dpProfile ?: return
        val manager = getSystemService(BluetoothManager::class.java)
        if (hasBluetoothConnectPermission()) {
            manager?.adapter?.closeProfileProxy(BluetoothProfile.A2DP, profile)
        }
        a2dpProfile = null
    }

    private fun hasBluetoothConnectPermission(): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
            checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) ==
            PackageManager.PERMISSION_GRANTED

    @Suppress("DEPRECATION")
    private fun Intent.bluetoothDeviceExtra(): BluetoothDevice? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getParcelableExtra(BluetoothDevice.EXTRA_DEVICE, BluetoothDevice::class.java)
        } else {
            getParcelableExtra(BluetoothDevice.EXTRA_DEVICE)
        }

    override fun onConnectionChanged(status: String, connected: Boolean) {
        BridgeState.bluetoothStatus = status
        BridgeState.bluetoothConnected = connected
        BridgeState.lastEvent = status

        mainHandler.post {
            controlsOnlyMode = false
            if (connected) {
                mainHandler.removeCallbacks(reconnectHc06)
                resetSentSnapshot()
                publishSnapshot(force = true)
                if (AutomationSettings.shouldConnectCarAudio(this)) {
                    requestConfiguredCarAudioConnection()
                }
            } else {
                resetSentSnapshot()
                if (AutomationSettings.shouldConnectHc06(this) &&
                    connectedCarAudioAddress.isNotBlank()
                ) {
                    mainHandler.removeCallbacks(reconnectHc06)
                    mainHandler.postDelayed(reconnectHc06, HC06_RETRY_INTERVAL_MS)
                }
            }
        }
    }

    override fun onFrameReceived(frame: ByteArray) {
        val immutableFrame = frame.copyOf()
        mainHandler.post { handleArduinoFrame(immutableFrame) }
    }

    private fun handleArduinoFrame(frame: ByteArray) {
        if (frame.size == 2 && frame[0] == BridgeProtocol.CMD_BRIDGE_MODE &&
            frame[1] == BridgeProtocol.BRIDGE_MODE_CONTROLS_ONLY
        ) {
            controlsOnlyMode = true
            resetSentSnapshot()
            BridgeState.lastEvent = "Arduino requested controls-only mode"
            return
        }

        if (frame.size != 2 || frame[0] != BridgeProtocol.CMD_MUSIC_CONTROL) {
            BridgeState.lastEvent = "Ignored invalid Arduino control packet"
            return
        }

        val action = frame[1]
        val actionName = when (action) {
            BridgeProtocol.MUSIC_PAUSED -> "pause"
            BridgeProtocol.MUSIC_PLAYING -> "play"
            BridgeProtocol.MUSIC_NEXT -> "next"
            BridgeProtocol.MUSIC_PREVIOUS -> "previous"
            BridgeProtocol.MUSIC_TOGGLE -> "play/pause"
            else -> "unknown"
        }

        var dispatched = false
        val controller = currentController
        if (controller != null) {
            try {
                when (action) {
                    BridgeProtocol.MUSIC_PAUSED -> controller.transportControls.pause()
                    BridgeProtocol.MUSIC_PLAYING -> controller.transportControls.play()
                    BridgeProtocol.MUSIC_NEXT -> controller.transportControls.skipToNext()
                    BridgeProtocol.MUSIC_PREVIOUS -> controller.transportControls.skipToPrevious()
                    BridgeProtocol.MUSIC_TOGGLE -> {
                        if (controller.playbackState?.state == PlaybackState.STATE_PLAYING) {
                            controller.transportControls.pause()
                        } else {
                            controller.transportControls.play()
                        }
                    }
                    else -> throw IllegalArgumentException("unknown music action")
                }
                dispatched = true
            } catch (_: Exception) {
                dispatched = false
            }
        }

        BridgeState.lastEvent = if (dispatched) {
            "Arduino command dispatched: $actionName"
        } else {
            "Arduino command rejected: $actionName (no active player)"
        }

        if (!controlsOnlyMode) {
            transport.send(
                BridgeProtocol.packet(
                    BridgeProtocol.CMD_CONTROL_RESULT,
                    byteArrayOf(action, if (dispatched) 1.toByte() else 0.toByte())
                )
            )
        }
    }

    private fun registerSessionListener() {
        if (sessionsListenerRegistered) return
        try {
            sessionManager.addOnActiveSessionsChangedListener(
                sessionsListener,
                listenerComponent,
                mainHandler
            )
            sessionsListenerRegistered = true
        } catch (error: SecurityException) {
            BridgeState.lastEvent = "Grant playback access, then reopen the app"
        }
    }

    private fun unregisterSessionListener() {
        if (!sessionsListenerRegistered) return
        sessionManager.removeOnActiveSessionsChangedListener(sessionsListener)
        sessionsListenerRegistered = false
    }

    private fun refreshActiveSessions() {
        try {
            selectController(sessionManager.getActiveSessions(listenerComponent))
        } catch (error: SecurityException) {
            BridgeState.lastEvent = "Playback access is not enabled"
            selectController(emptyList())
        }
    }

    private fun selectController(controllers: List<MediaController>) {
        val selected = controllers.firstOrNull {
            it.playbackState?.state == PlaybackState.STATE_PLAYING
        } ?: controllers.firstOrNull()

        if (selected?.sessionToken == currentController?.sessionToken) {
            publishSnapshot()
            return
        }

        currentController?.unregisterCallback(controllerCallback)
        currentController = selected
        selected?.registerCallback(controllerCallback, mainHandler)

        if (selected == null) {
            BridgeState.sourcePackage = ""
            BridgeState.title = ""
            BridgeState.artist = ""
            BridgeState.durationMs = 0
            BridgeState.positionMs = 0
            BridgeState.playing = false
            BridgeState.lastEvent = "No active media session"
        } else {
            BridgeState.lastEvent = "Using media session: ${selected.packageName}"
        }
        publishSnapshot(force = true)
    }

    private fun publishSnapshot(force: Boolean = false) {
        val controller = currentController
        val metadata = controller?.metadata
        val playbackState = controller?.playbackState

        val title = metadata?.getString(MediaMetadata.METADATA_KEY_DISPLAY_TITLE)
            ?.takeIf { it.isNotBlank() }
            ?: metadata?.getString(MediaMetadata.METADATA_KEY_TITLE).orEmpty()
        val artist = metadata?.getString(MediaMetadata.METADATA_KEY_ARTIST)
            ?.takeIf { it.isNotBlank() }
            ?: metadata?.getString(MediaMetadata.METADATA_KEY_DISPLAY_SUBTITLE).orEmpty()
        val duration = metadata?.getLong(MediaMetadata.METADATA_KEY_DURATION)
            ?.coerceAtLeast(0L) ?: 0L
        val position = calculatePosition(playbackState, duration)
        val playing = playbackState?.state == PlaybackState.STATE_PLAYING

        BridgeState.sourcePackage = controller?.packageName.orEmpty()
        BridgeState.title = title
        BridgeState.artist = artist
        BridgeState.durationMs = duration
        BridgeState.positionMs = position
        BridgeState.playing = playing

        if (!BridgeState.bluetoothConnected || controlsOnlyMode) return

        if (force || title != lastSentTitle) {
            transport.send(BridgeProtocol.textPacket(BridgeProtocol.CMD_TRACK_NAME, title))
            lastSentTitle = title
        }
        if (force || artist != lastSentArtist) {
            transport.send(BridgeProtocol.textPacket(BridgeProtocol.CMD_ARTIST_NAME, artist))
            lastSentArtist = artist
        }

        val durationSeconds = duration / 1000L
        if (force || durationSeconds != lastSentDurationSeconds) {
            transport.send(
                BridgeProtocol.secondsPacket(BridgeProtocol.CMD_TRACK_LENGTH, duration)
            )
            lastSentDurationSeconds = durationSeconds
        }

        val positionSeconds = position / 1000L
        if (force || positionSeconds != lastSentPositionSeconds) {
            transport.send(
                BridgeProtocol.secondsPacket(BridgeProtocol.CMD_TRACK_POSITION, position)
            )
            lastSentPositionSeconds = positionSeconds
        }

        if (force || playing != lastSentPlaying) {
            val value = if (playing) {
                BridgeProtocol.MUSIC_PLAYING
            } else {
                BridgeProtocol.MUSIC_PAUSED
            }
            transport.send(
                BridgeProtocol.packet(
                    BridgeProtocol.CMD_MUSIC_CONTROL,
                    byteArrayOf(value)
                )
            )
            lastSentPlaying = playing
        }
    }

    private fun updatePositionAndPing() {
        val controller = currentController
        if (controller != null) {
            val duration = controller.metadata
                ?.getLong(MediaMetadata.METADATA_KEY_DURATION)
                ?.coerceAtLeast(0L) ?: 0L
            val position = calculatePosition(controller.playbackState, duration)
            BridgeState.positionMs = position
            BridgeState.durationMs = duration
            BridgeState.playing =
                controller.playbackState?.state == PlaybackState.STATE_PLAYING

            if (BridgeState.bluetoothConnected && !controlsOnlyMode) {
                val positionSeconds = position / 1000L
                if (positionSeconds != lastSentPositionSeconds) {
                    transport.send(
                        BridgeProtocol.secondsPacket(
                            BridgeProtocol.CMD_TRACK_POSITION,
                            position
                        )
                    )
                    lastSentPositionSeconds = positionSeconds
                }
            }
        }

        val now = SystemClock.elapsedRealtime()
        if (BridgeState.bluetoothConnected && !controlsOnlyMode &&
            now - lastPingTime >= 2000L
        ) {
            lastPingTime = now
            transport.send(
                BridgeProtocol.packet(BridgeProtocol.CMD_PING, byteArrayOf(0))
            )
        }
    }

    private fun calculatePosition(state: PlaybackState?, durationMs: Long): Long {
        if (state == null || state.position == PlaybackState.PLAYBACK_POSITION_UNKNOWN) {
            return 0L
        }

        var position = state.position
        if (state.state == PlaybackState.STATE_PLAYING && state.lastPositionUpdateTime > 0L) {
            val elapsed = SystemClock.elapsedRealtime() - state.lastPositionUpdateTime
            position += (elapsed * state.playbackSpeed).toLong()
        }

        return if (durationMs > 0L) {
            position.coerceIn(0L, durationMs)
        } else {
            position.coerceAtLeast(0L)
        }
    }

    private fun resetSentSnapshot() {
        lastSentTitle = null
        lastSentArtist = null
        lastSentDurationSeconds = -1
        lastSentPositionSeconds = -1
        lastSentPlaying = null
        lastPingTime = 0L
    }
}
