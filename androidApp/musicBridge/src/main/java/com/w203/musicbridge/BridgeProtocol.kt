package com.w203.musicbridge

import java.io.ByteArrayOutputStream

object BridgeProtocol {
    const val CMD_TRACK_NAME: Byte = 0x00
    const val CMD_MUSIC_CONTROL: Byte = 0x01
    const val CMD_TRACK_LENGTH: Byte = 0x02
    const val CMD_TRACK_POSITION: Byte = 0x03
    const val CMD_ARTIST_NAME: Byte = 0x05
    const val CMD_CONTROL_RESULT: Byte = 0x06
    const val CMD_BRIDGE_MODE: Byte = 0x07
    const val CMD_PING: Byte = 0xFF.toByte()

    const val MUSIC_PAUSED: Byte = 0x00
    const val MUSIC_PLAYING: Byte = 0x01
    const val MUSIC_NEXT: Byte = 0x02
    const val MUSIC_PREVIOUS: Byte = 0x03
    const val MUSIC_TOGGLE: Byte = 0x04

    const val BRIDGE_MODE_CONTROLS_ONLY: Byte = 0x01

    private const val MAX_TEXT_BYTES = 80

    fun packet(command: Byte, arguments: ByteArray = byteArrayOf()): ByteArray {
        require(arguments.size <= 254) { "Packet arguments are too long" }
        return byteArrayOf((arguments.size + 1).toByte(), command) + arguments
    }

    fun textPacket(command: Byte, text: String): ByteArray =
        packet(command, utf8Prefix(text, MAX_TEXT_BYTES))

    fun secondsPacket(command: Byte, milliseconds: Long): ByteArray {
        val seconds = (milliseconds / 1000L).coerceIn(0L, 0xFFFFL).toInt()
        return packet(
            command,
            byteArrayOf(
                (seconds and 0xFF).toByte(),
                ((seconds ushr 8) and 0xFF).toByte()
            )
        )
    }

    private fun utf8Prefix(text: String, maximumBytes: Int): ByteArray {
        val output = ByteArrayOutputStream(maximumBytes)
        var index = 0
        while (index < text.length) {
            val codePoint = text.codePointAt(index)
            val encoded = String(Character.toChars(codePoint)).toByteArray(Charsets.UTF_8)
            if (output.size() + encoded.size > maximumBytes) {
                break
            }
            output.write(encoded)
            index += Character.charCount(codePoint)
        }
        return output.toByteArray()
    }
}
