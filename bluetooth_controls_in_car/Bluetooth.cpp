#include "Bluetooth.h"

BLUETOOTH::BLUETOOTH(uint8_t rxPin, uint8_t txPin)
    : serial(rxPin, txPin) {
    serial.begin(9600);
    serial.listen();
    announceControlsOnly();
}

void BLUETOOTH::update() {
    // The Android bridge may send a few packets before it receives our
    // controls-only announcement. Discard them so SoftwareSerial never keeps
    // a full receive buffer; this firmware intentionally consumes no metadata.
    bool receivedPhoneData = false;
    while (serial.available() > 0) {
        serial.read();
        receivedPhoneData = true;
    }

    if (receivedPhoneData) {
        modeAnnouncementPending = true;
        lastReceivedByteTime = millis();
    }

    // Wait for a short quiet gap so the Uno is not transmitting with
    // SoftwareSerial while the phone is still sending its startup snapshot.
    if (modeAnnouncementPending &&
        millis() - lastReceivedByteTime >= RECEIVE_QUIET_MS) {
        announceControlsOnly();
        modeAnnouncementPending = false;
    }
}

void BLUETOOTH::sendMusicControl(MUSIC_CONTROL_ACTION action) {
    // Re-announce immediately in case the phone has only just reconnected.
    announceControlsOnly();
    modeAnnouncementPending = false;
    sendPacket(CMD_MUSIC_CONTROL, static_cast<uint8_t>(action));
}

void BLUETOOTH::announceControlsOnly() {
    sendPacket(CMD_BRIDGE_MODE, BRIDGE_MODE_CONTROLS_ONLY);
}

void BLUETOOTH::sendPacket(uint8_t command, uint8_t argument) {
    // Bridge protocol: frame length, command, then one argument byte.
    serial.write(static_cast<uint8_t>(2));
    serial.write(command);
    serial.write(argument);
    serial.flush();
    serial.listen();
}
