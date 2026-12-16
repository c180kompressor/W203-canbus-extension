package com.w203.musicbridge

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.bluetooth.BluetoothManager
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.Spinner
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    companion object {
        private const val BLUETOOTH_PERMISSION_REQUEST = 100
        private const val NOTIFICATION_PERMISSION_REQUEST = 101
    }

    private val handler = Handler(Looper.getMainLooper())

    private lateinit var accessStatus: TextView
    private lateinit var bluetoothStatus: TextView
    private lateinit var sourceText: TextView
    private lateinit var titleText: TextView
    private lateinit var artistText: TextView
    private lateinit var progressText: TextView
    private lateinit var playbackText: TextView
    private lateinit var eventText: TextView
    private lateinit var automationDeviceSpinner: Spinner
    private lateinit var connectHc06Switch: Switch
    private lateinit var connectCarAudioSwitch: Switch
    private lateinit var resumePlaybackSwitch: Switch
    private lateinit var openWazeSwitch: Switch
    private lateinit var automationStatus: TextView
    private var deviceChoices: List<DeviceChoice> = emptyList()
    private var saveAfterNotificationPermission = false

    private data class DeviceChoice(val name: String, val address: String) {
        override fun toString(): String = "$name ($address)"
    }

    private val refreshUi = object : Runnable {
        override fun run() {
            renderState()
            handler.postDelayed(this, 500L)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        accessStatus = findViewById(R.id.accessStatus)
        bluetoothStatus = findViewById(R.id.bluetoothStatus)
        sourceText = findViewById(R.id.sourceText)
        titleText = findViewById(R.id.titleText)
        artistText = findViewById(R.id.artistText)
        progressText = findViewById(R.id.progressText)
        playbackText = findViewById(R.id.playbackText)
        eventText = findViewById(R.id.eventText)
        automationDeviceSpinner = findViewById(R.id.automationDeviceSpinner)
        connectHc06Switch = findViewById(R.id.connectHc06Switch)
        connectCarAudioSwitch = findViewById(R.id.connectCarAudioSwitch)
        resumePlaybackSwitch = findViewById(R.id.resumePlaybackSwitch)
        openWazeSwitch = findViewById(R.id.openWazeSwitch)
        automationStatus = findViewById(R.id.automationStatus)

        connectHc06Switch.isChecked = AutomationSettings.shouldConnectHc06(this)
        connectCarAudioSwitch.isChecked =
            AutomationSettings.shouldConnectCarAudio(this)
        resumePlaybackSwitch.isChecked =
            AutomationSettings.shouldResumePlayback(this)
        openWazeSwitch.isChecked = AutomationSettings.shouldOpenWaze(this)

        findViewById<Button>(R.id.notificationAccessButton).setOnClickListener {
            startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        }

        findViewById<Button>(R.id.connectButton).setOnClickListener {
            if (ensureBluetoothPermission()) {
                reconnect()
            }
        }

        findViewById<Button>(R.id.saveAutomationButton).setOnClickListener {
            saveAutomationSettings()
        }

        if (ensureBluetoothPermission()) {
            refreshAutomationDevices()
        }
    }

    override fun onResume() {
        super.onResume()
        handler.removeCallbacks(refreshUi)
        handler.post(refreshUi)
    }

    override fun onPause() {
        handler.removeCallbacks(refreshUi)
        super.onPause()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == BLUETOOTH_PERMISSION_REQUEST &&
            grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED
        ) {
            refreshAutomationDevices()
            reconnect()
        }
        if (requestCode == NOTIFICATION_PERMISSION_REQUEST) {
            val shouldSave = saveAfterNotificationPermission
            saveAfterNotificationPermission = false
            if (shouldSave &&
                grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED
            ) {
                saveAutomationSettings()
            }
        }
    }

    private fun saveAutomationSettings() {
        if (!ensureBluetoothPermission()) return
        if (openWazeSwitch.isChecked && !ensureNotificationPermission()) {
            saveAfterNotificationPermission = true
            Toast.makeText(
                this,
                "Allow notifications for the lock-screen Waze shortcut",
                Toast.LENGTH_LONG
            ).show()
            return
        }

        val choice = deviceChoices.getOrNull(automationDeviceSpinner.selectedItemPosition)
        if (choice == null) {
            Toast.makeText(
                this,
                "Pair the car music Bluetooth receiver in Android settings first",
                Toast.LENGTH_LONG
            ).show()
            return
        }

        AutomationSettings.save(
            this,
            choice.address,
            choice.name,
            connectHc06Switch.isChecked,
            connectCarAudioSwitch.isChecked,
            resumePlaybackSwitch.isChecked,
            openWazeSwitch.isChecked
        )
        MusicBridgeService.requestAutomationRefresh()
        renderAutomationStatus()
        Toast.makeText(this, "Car audio automation saved", Toast.LENGTH_SHORT).show()
    }

    @SuppressLint("MissingPermission")
    private fun refreshAutomationDevices() {
        if (!ensureBluetoothPermission()) return

        val savedAddress = AutomationSettings.deviceAddress(this)
        val bluetoothManager = getSystemService(BluetoothManager::class.java)
        deviceChoices = bluetoothManager?.adapter?.bondedDevices
            ?.map { device ->
                DeviceChoice(
                    device.name?.takeIf { it.isNotBlank() } ?: "Unnamed device",
                    device.address
                )
            }
            ?.sortedBy { it.name.lowercase() }
            .orEmpty()

        automationDeviceSpinner.adapter = ArrayAdapter(
            this,
            android.R.layout.simple_spinner_dropdown_item,
            deviceChoices
        )

        val savedIndex = deviceChoices.indexOfFirst { it.address == savedAddress }
        if (savedIndex >= 0) {
            automationDeviceSpinner.setSelection(savedIndex)
        }
        renderAutomationStatus()
    }

    private fun reconnect() {
        if (!MusicBridgeService.requestReconnect()) {
            Toast.makeText(
                this,
                "Grant playback access first so the bridge service can start",
                Toast.LENGTH_LONG
            ).show()
        }
    }

    private fun ensureBluetoothPermission(): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) return true
        if (checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) ==
            PackageManager.PERMISSION_GRANTED
        ) {
            return true
        }

        requestPermissions(
            arrayOf(Manifest.permission.BLUETOOTH_CONNECT),
            BLUETOOTH_PERMISSION_REQUEST
        )
        return false
    }

    private fun ensureNotificationPermission(): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
            PackageManager.PERMISSION_GRANTED
        ) {
            return true
        }

        requestPermissions(
            arrayOf(Manifest.permission.POST_NOTIFICATIONS),
            NOTIFICATION_PERMISSION_REQUEST
        )
        return false
    }

    private fun hasPlaybackAccess(): Boolean {
        val enabledListeners = Settings.Secure.getString(
            contentResolver,
            "enabled_notification_listeners"
        ).orEmpty()
        return enabledListeners.split(':').any { flattenedComponent ->
            ComponentName.unflattenFromString(flattenedComponent)?.packageName == packageName
        }
    }

    private fun renderState() {
        val accessGranted = hasPlaybackAccess()
        accessStatus.text = when {
            !accessGranted -> "Playback access: NOT GRANTED"
            BridgeState.listenerConnected -> "Playback access: ACTIVE"
            else -> "Playback access: granted; waiting for service"
        }

        bluetoothStatus.text = "Bluetooth: ${BridgeState.bluetoothStatus}"
        sourceText.text = if (BridgeState.sourcePackage.isBlank()) {
            "No active media source"
        } else {
            "Source: ${BridgeState.sourcePackage}"
        }
        titleText.text = BridgeState.title.ifBlank { "No active track" }
        artistText.text = BridgeState.artist.ifBlank { "Unknown artist" }
        progressText.text =
            "${formatTime(BridgeState.positionMs)} / ${formatTime(BridgeState.durationMs)}"
        playbackText.text = if (BridgeState.playing) "PLAYING" else "PAUSED / STOPPED"
        eventText.text = "Last event: ${BridgeState.lastEvent}"
        renderAutomationStatus()
    }

    private fun renderAutomationStatus() {
        val deviceName = AutomationSettings.deviceName(this)
        if (deviceName.isBlank()) {
            automationStatus.text = "Automation: select and save a car audio device"
            return
        }

        val enabledActions = mutableListOf<String>()
        if (AutomationSettings.shouldConnectHc06(this)) enabledActions += "HC-06 retry"
        if (AutomationSettings.shouldConnectCarAudio(this)) enabledActions += "car-audio attempt"
        if (AutomationSettings.shouldResumePlayback(this)) enabledActions += "music resume"
        if (AutomationSettings.shouldOpenWaze(this)) enabledActions += "Waze"

        automationStatus.text = if (enabledActions.isEmpty()) {
            "Automation for $deviceName: all actions disabled"
        } else {
            "Automation for $deviceName: ${enabledActions.joinToString()}"
        }
    }

    private fun formatTime(milliseconds: Long): String {
        val totalSeconds = (milliseconds / 1000L).coerceAtLeast(0L)
        return "%d:%02d".format(totalSeconds / 60L, totalSeconds % 60L)
    }
}
