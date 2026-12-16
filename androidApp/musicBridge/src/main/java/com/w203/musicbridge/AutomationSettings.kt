package com.w203.musicbridge

import android.content.Context

object AutomationSettings {
    private const val PREFERENCES = "car_audio_automation"
    private const val KEY_LEGACY_ENABLED = "enabled"
    private const val KEY_DEVICE_ADDRESS = "device_address"
    private const val KEY_DEVICE_NAME = "device_name"
    private const val KEY_CONNECT_HC06 = "connect_hc06"
    private const val KEY_CONNECT_CAR_AUDIO = "connect_car_audio"
    private const val KEY_RESUME_PLAYBACK = "resume_playback"
    private const val KEY_OPEN_WAZE = "open_waze"

    fun deviceAddress(context: Context): String = preferences(context)
        .getString(KEY_DEVICE_ADDRESS, "").orEmpty()

    fun deviceName(context: Context): String = preferences(context)
        .getString(KEY_DEVICE_NAME, "").orEmpty()

    fun shouldConnectHc06(context: Context): Boolean = booleanWithLegacyDefault(
        context,
        KEY_CONNECT_HC06
    )

    fun shouldConnectCarAudio(context: Context): Boolean = booleanWithLegacyDefault(
        context,
        KEY_CONNECT_CAR_AUDIO
    )

    fun shouldResumePlayback(context: Context): Boolean = booleanWithLegacyDefault(
        context,
        KEY_RESUME_PLAYBACK
    )

    fun shouldOpenWaze(context: Context): Boolean = preferences(context)
        .getBoolean(KEY_OPEN_WAZE, false)

    fun save(
        context: Context,
        address: String,
        name: String,
        connectHc06: Boolean,
        connectCarAudio: Boolean,
        resumePlayback: Boolean,
        openWaze: Boolean
    ) {
        preferences(context).edit()
            .putString(KEY_DEVICE_ADDRESS, address)
            .putString(KEY_DEVICE_NAME, name)
            .putBoolean(KEY_CONNECT_HC06, connectHc06)
            .putBoolean(KEY_CONNECT_CAR_AUDIO, connectCarAudio)
            .putBoolean(KEY_RESUME_PLAYBACK, resumePlayback)
            .putBoolean(KEY_OPEN_WAZE, openWaze)
            .apply()
    }

    private fun booleanWithLegacyDefault(context: Context, key: String): Boolean {
        val preferences = preferences(context)
        return preferences.getBoolean(
            key,
            preferences.getBoolean(KEY_LEGACY_ENABLED, false)
        )
    }

    private fun preferences(context: Context) = context.getSharedPreferences(
        PREFERENCES,
        Context.MODE_PRIVATE
    )
}
