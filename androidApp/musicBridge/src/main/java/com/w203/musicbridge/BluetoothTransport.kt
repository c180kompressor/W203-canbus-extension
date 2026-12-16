package com.w203.musicbridge

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothSocket
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.util.UUID
import java.util.concurrent.Executors

class BluetoothTransport(
    private val context: Context,
    private val listener: Listener
) {
    interface Listener {
        fun onConnectionChanged(status: String, connected: Boolean)
        fun onFrameReceived(frame: ByteArray)
    }

    private val executor = Executors.newSingleThreadExecutor()
    private val sppUuid: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")

    @Volatile private var socket: BluetoothSocket? = null
    @Volatile private var input: InputStream? = null
    @Volatile private var output: OutputStream? = null
    @Volatile private var readerThread: Thread? = null
    @Volatile private var connectionRequestPending = false

    fun connectToPairedDevice(deviceName: String = "HC-06") {
        queueConnection(deviceName, forceReconnect = true)
    }

    fun ensureConnectedToPairedDevice(deviceName: String = "HC-06") {
        queueConnection(deviceName, forceReconnect = false)
    }

    @Synchronized
    private fun queueConnection(deviceName: String, forceReconnect: Boolean) {
        if (connectionRequestPending) return
        if (!forceReconnect && socket?.isConnected == true && output != null) return
        connectionRequestPending = true

        executor.execute {
            try {
                if (!forceReconnect && socket?.isConnected == true && output != null) {
                    return@execute
                }

                closeInternal()
                listener.onConnectionChanged("Connecting to $deviceName...", false)

                if (!hasConnectPermission()) {
                    listener.onConnectionChanged(
                        "Nearby devices permission is required",
                        false
                    )
                    return@execute
                }

                connectBlocking(deviceName)
            } finally {
                connectionRequestPending = false
            }
        }
    }

    @SuppressLint("MissingPermission")
    private fun connectBlocking(deviceName: String) {
        try {
            val bluetoothManager = context.getSystemService(BluetoothManager::class.java)
            val adapter = bluetoothManager?.adapter
            if (adapter == null) {
                listener.onConnectionChanged("This phone has no Bluetooth adapter", false)
                return
            }

            if (!adapter.isEnabled) {
                listener.onConnectionChanged("Bluetooth is turned off", false)
                return
            }

            val device = adapter.bondedDevices.firstOrNull {
                it.name.equals(deviceName, ignoreCase = true)
            }
            if (device == null) {
                listener.onConnectionChanged("Pair $deviceName in Android settings first", false)
                return
            }

            val candidate = device.createInsecureRfcommSocketToServiceRecord(sppUuid)
            candidate.connect()
            val candidateInput = candidate.inputStream
            socket = candidate
            input = candidateInput
            output = candidate.outputStream
            startReader(candidate, candidateInput)
            listener.onConnectionChanged("Connected to ${device.name}", true)
        } catch (error: Exception) {
            closeInternal()
            listener.onConnectionChanged(
                "Connection failed: ${error.message ?: error.javaClass.simpleName}",
                false
            )
        }
    }

    fun send(frame: ByteArray) {
        val immutableFrame = frame.copyOf()
        executor.execute {
            val stream = output ?: return@execute
            try {
                stream.write(immutableFrame)
                stream.flush()
            } catch (error: IOException) {
                closeInternal()
                listener.onConnectionChanged(
                    "Bluetooth disconnected: ${error.message ?: "write failed"}",
                    false
                )
            }
        }
    }

    fun close() {
        executor.execute {
            closeInternal()
            listener.onConnectionChanged("Disconnected", false)
        }
    }

    fun shutdown() {
        executor.execute { closeInternal() }
        executor.shutdown()
    }

    private fun startReader(connectedSocket: BluetoothSocket, stream: InputStream) {
        val thread = Thread(
            { readFrames(connectedSocket, stream) },
            "W203 Bluetooth reader"
        )
        readerThread = thread
        thread.start()
    }

    private fun readFrames(connectedSocket: BluetoothSocket, stream: InputStream) {
        try {
            while (socket === connectedSocket) {
                val frameLength = stream.read()
                if (frameLength < 0) {
                    throw IOException("end of stream")
                }
                if (frameLength !in 1..96) {
                    throw IOException("invalid frame length $frameLength")
                }

                val frame = ByteArray(frameLength)
                var offset = 0
                while (offset < frame.size) {
                    val count = stream.read(frame, offset, frame.size - offset)
                    if (count < 0) {
                        throw IOException("incomplete frame")
                    }
                    offset += count
                }
                listener.onFrameReceived(frame)
            }
        } catch (error: IOException) {
            if (socket === connectedSocket) {
                closeInternal()
                listener.onConnectionChanged(
                    "Bluetooth disconnected: ${error.message ?: "read failed"}",
                    false
                )
            }
        }
    }

    private fun closeInternal() {
        val oldInput = input
        val oldOutput = output
        val oldSocket = socket
        input = null
        output = null
        socket = null
        readerThread?.interrupt()
        readerThread = null

        try {
            oldInput?.close()
        } catch (_: IOException) {
        }
        try {
            oldOutput?.close()
        } catch (_: IOException) {
        }
        try {
            oldSocket?.close()
        } catch (_: IOException) {
        }
    }

    private fun hasConnectPermission(): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
            context.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) ==
            PackageManager.PERMISSION_GRANTED
}
