#ifndef BLUETOOTH_H
#define BLUETOOTH_H

#include <Arduino.h>
#include <SoftwareSerial.h>

class MUSIC;

enum MUSIC_CONTROL_ACTION : uint8_t {
    MUSIC_PAUSE = 0x00,
    MUSIC_PLAY = 0x01,
    MUSIC_NEXT = 0x02,
    MUSIC_PREVIOUS = 0x03,
    MUSIC_TOGGLE = 0x04
};

class BLUETOOTH {
    public:
        BLUETOOTH(uint8_t rxPin, uint8_t txPin, MUSIC *musicData);
        void update();
        void sendMusicControl(MUSIC_CONTROL_ACTION action);

    private:
        enum RECEIVER_STATE : uint8_t {
            WAITING_FOR_LENGTH,
            READING_FRAME
        };

        static const uint8_t CMD_TRACK_NAME = 0x00;
        static const uint8_t CMD_MUSIC_CONTROL = 0x01;
        static const uint8_t CMD_TRACK_LENGTH = 0x02;
        static const uint8_t CMD_TRACK_POSITION = 0x03;
        static const uint8_t CMD_ARTIST_NAME = 0x05;
        static const uint8_t CMD_CONTROL_RESULT = 0x06;
        static const uint8_t CMD_PING = 0xFF;

        // Longest current phone frame: command byte plus 80 metadata bytes.
        static const uint8_t MAX_FRAME_LENGTH = 81;
        static const uint8_t CONTROL_QUEUE_LENGTH = 4;
        static const unsigned long PACKET_TIMEOUT_MS = 250UL;
        static const unsigned long RECEIVE_QUIET_MS = 40UL;

        SoftwareSerial serial;
        MUSIC *music;
        RECEIVER_STATE receiverState = WAITING_FOR_LENGTH;
        uint8_t frame[MAX_FRAME_LENGTH];
        uint8_t expectedFrameLength = 0;
        uint8_t receivedFrameLength = 0;
        unsigned long lastReceivedByteTime = 0;

        uint8_t controlQueue[CONTROL_QUEUE_LENGTH];
        uint8_t controlQueueHead = 0;
        uint8_t controlQueueTail = 0;
        uint8_t queuedControlCount = 0;

        void resetReceiver();
        void handleFrame();
        void transmitQueuedControl();
        void sendPacket(uint8_t command, uint8_t argument);
};

#endif
