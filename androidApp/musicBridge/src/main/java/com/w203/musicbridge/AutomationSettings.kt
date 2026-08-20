package com.w203.musicbridge

import android.content.Context

object AutomationSettings {
    private const val PREFERENCES = "car_audio_automation"
    private const val KEY_ENABLED = "enabled"
    private const val KEY_DEVICE_ADDRESS = "device_address"
    private const val KEY_DEVICE_NAME = "device_name"
    private const val KEY_OPEN_WAZE = "open_waze"

    fun isEnabled(context: Context): Boolean = preferences(context)
        .getBoolean(KEY_ENABLED, false)

    fun deviceAddress(context: Context): String = preferences(context)
        .getString(KEY_DEVICE_ADDRESS, "").orEmpty()

    fun deviceName(context: Context): String = preferences(context)
        .getString(KEY_DEVICE_NAME, "").orEmpty()

    fun shouldOpenWaze(context: Context): Boolean = preferences(context)
        .getBoolean(KEY_OPEN_WAZE, false)

    fun save(
        context: Context,
        enabled: Boolean,
        address: String,
        name: String,
        openWaze: Boolean
    ) {
        preferences(context).edit()
            .putBoolean(KEY_ENABLED, enabled)
            .putString(KEY_DEVICE_ADDRESS, address)
            .putString(KEY_DEVICE_NAME, name)
            .putBoolean(KEY_OPEN_WAZE, openWaze)
            .apply()
    }

    private fun preferences(context: Context) = context.getSharedPreferences(
        PREFERENCES,
        Context.MODE_PRIVATE
    )
}
