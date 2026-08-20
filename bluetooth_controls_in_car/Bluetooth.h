#ifndef BLUETOOTH_H
#define BLUETOOTH_H

#include <Arduino.h>
#include <SoftwareSerial.h>

enum MUSIC_CONTROL_ACTION : uint8_t {
    MUSIC_PAUSE = 0x00,
    MUSIC_PLAY = 0x01,
    MUSIC_NEXT = 0x02,
    MUSIC_PREVIOUS = 0x03,
    MUSIC_TOGGLE = 0x04
};

class BLUETOOTH {
    public:
        BLUETOOTH(uint8_t rxPin, uint8_t txPin);
        void update();
        void sendMusicControl(MUSIC_CONTROL_ACTION action);

    private:
        static const uint8_t CMD_MUSIC_CONTROL = 0x01;
        static const uint8_t CMD_BRIDGE_MODE = 0x07;
        static const uint8_t BRIDGE_MODE_CONTROLS_ONLY = 0x01;
        static const unsigned long RECEIVE_QUIET_MS = 40UL;

        SoftwareSerial serial;
        bool modeAnnouncementPending = false;
        unsigned long lastReceivedByteTime = 0;

        void sendPacket(uint8_t command, uint8_t argument);
        void announceControlsOnly();
};

#endif
