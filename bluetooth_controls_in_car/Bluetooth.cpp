#include "Bluetooth.h"
#include "Music.h"

BLUETOOTH::BLUETOOTH(uint8_t rxPin, uint8_t txPin, MUSIC *musicData)
    : serial(rxPin, txPin), music(musicData) {
    serial.begin(9600);
    serial.listen();
}

void BLUETOOTH::resetReceiver() {
    receiverState = WAITING_FOR_LENGTH;
    expectedFrameLength = 0;
    receivedFrameLength = 0;
}

void BLUETOOTH::update() {
    while (serial.available() > 0) {
        const uint8_t value = static_cast<uint8_t>(serial.read());
        lastReceivedByteTime = millis();

        if (receiverState == WAITING_FOR_LENGTH) {
            if (value == 0 || value > MAX_FRAME_LENGTH) {
                Serial.println(F("[BT RX] Invalid frame length"));
                continue;
            }
            expectedFrameLength = value;
            receivedFrameLength = 0;
            receiverState = READING_FRAME;
        } else {
            frame[receivedFrameLength++] = value;
            if (receivedFrameLength == expectedFrameLength) {
                handleFrame();
                resetReceiver();
            }
        }
    }

    if (serial.overflow()) {
        Serial.println(F("[BT RX] SoftwareSerial overflow"));
        resetReceiver();
    }

    if (receiverState == READING_FRAME &&
        millis() - lastReceivedByteTime >= PACKET_TIMEOUT_MS) {
        Serial.println(F("[BT RX] Incomplete frame timeout"));
        resetReceiver();
    }

    transmitQueuedControl();
}

void BLUETOOTH::handleFrame() {
    if (expectedFrameLength < 1) {
        return;
    }

    const uint8_t command = frame[0];
    const uint8_t *arguments = frame + 1;
    const uint8_t argumentLength = expectedFrameLength - 1;

    switch (command) {
        case CMD_TRACK_NAME:
            music->setTrackName(arguments, argumentLength);
            break;
        case CMD_ARTIST_NAME:
            music->setArtistName(arguments, argumentLength);
            break;
        case CMD_TRACK_LENGTH:
            if (argumentLength == 2) {
                music->setDurationSec(
                    static_cast<uint16_t>(arguments[0]) |
                    (static_cast<uint16_t>(arguments[1]) << 8));
            }
            break;
        case CMD_TRACK_POSITION:
            if (argumentLength == 2) {
                music->setElapsedSec(
                    static_cast<uint16_t>(arguments[0]) |
                    (static_cast<uint16_t>(arguments[1]) << 8));
            }
            break;
        case CMD_MUSIC_CONTROL:
            if (argumentLength == 1 &&
                (arguments[0] == MUSIC_PAUSE || arguments[0] == MUSIC_PLAY)) {
                music->setPlaying(arguments[0] == MUSIC_PLAY);
            }
            break;
        case CMD_CONTROL_RESULT:
        case CMD_PING:
        default:
            // Result, keep-alive, and unknown packets require no display work.
            break;
    }
}

void BLUETOOTH::sendMusicControl(MUSIC_CONTROL_ACTION action) {
    if (queuedControlCount >= CONTROL_QUEUE_LENGTH) {
        Serial.println(F("[BT CONTROL] Queue full"));
        return;
    }

    controlQueue[controlQueueTail] = static_cast<uint8_t>(action);
    controlQueueTail = (controlQueueTail + 1) % CONTROL_QUEUE_LENGTH;
    queuedControlCount++;
}

void BLUETOOTH::transmitQueuedControl() {
    if (queuedControlCount == 0 || receiverState != WAITING_FOR_LENGTH ||
        millis() - lastReceivedByteTime < RECEIVE_QUIET_MS) {
        return;
    }

    const uint8_t action = controlQueue[controlQueueHead];
    controlQueueHead = (controlQueueHead + 1) % CONTROL_QUEUE_LENGTH;
    queuedControlCount--;
    sendPacket(CMD_MUSIC_CONTROL, action);
}

void BLUETOOTH::sendPacket(uint8_t command, uint8_t argument) {
    serial.write(static_cast<uint8_t>(2));
    serial.write(command);
    serial.write(argument);
    serial.flush();
    serial.listen();
}
