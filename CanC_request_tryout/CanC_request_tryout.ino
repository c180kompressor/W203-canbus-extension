#include <SPI.h>
#include "can_comm.h"

#define TARGET_BUS 'B' // Guided capture targets the interior CAN B bus.
#define SERIAL_BAUD 500000UL

#if TARGET_BUS == 'C'
static const uint8_t CAN_CS_PIN = 10;
static const CAN_SPEED CAN_BITRATE = CAN_500KBPS;
static const char CAN_BUS_LABEL = CAN_C_DEF;
#elif TARGET_BUS == 'B'
static const uint8_t CAN_CS_PIN = 8;
static const CAN_SPEED CAN_BITRATE = CAN_83K3BPS;
static const char CAN_BUS_LABEL = CAN_B_DEF;
#else
#error "TARGET_BUS must be 'B' or 'C'"
#endif

CANBUS_COMMUNICATOR *canMonitor;

static void printFrame(const can_frame *frame) {
    // Compact output avoids overrunning the UART on a busy CAN B bus.
    Serial.print(F("F,"));
    Serial.print(micros());
    Serial.print(',');
    Serial.print(frame->can_id, HEX);
    Serial.print(',');
    Serial.print(frame->can_dlc);
    Serial.print(',');
    for (uint8_t i = 0; i < frame->can_dlc; i++) {
        if (frame->data[i] < 0x10) {
            Serial.print('0');
        }
        Serial.print(frame->data[i], HEX);
    }
    Serial.println();
}

void setup() {
    Serial.begin(SERIAL_BAUD);
    while (!Serial) {
        ;
    }
    SPI.begin();
    canMonitor = new CANBUS_COMMUNICATOR(CAN_CS_PIN, CAN_BITRATE, CAN_BUS_LABEL, true);
    Serial.print(F("MONITOR,bus="));
    Serial.print(TARGET_BUS);
    Serial.print(F(",mode=listen-only,serial="));
    Serial.println(SERIAL_BAUD);
}

void loop() {
    can_frame *frame = canMonitor->read_frame();
    if (frame->can_dlc > 0) {
        printFrame(frame);
    }
}
