#include "kwp_diag.h"

#include <Arduino.h>
#include <string.h>

struct KwpRoute {
    uint16_t requestId;
    uint16_t responseIds[2];
    uint8_t responseCount;
};

static const KwpRoute KWP_ROUTES[] = {
    {0x0784, {0x0785}, 1},
    {0x0788, {0x0789}, 1},
    {0x078C, {0x078D}, 1},
    {0x078E, {0x078F}, 1},
    {0x0778, {0x0779}, 1},
    {0x077A, {0x077B}, 1},
    {0x0702, {0x049D}, 1},
    {0x079A, {0x079B}, 1},
    {0x07B0, {0x07B1}, 1},
    {0x07B2, {0x07B3}, 1},
    {0x07B4, {0x07B5}, 1},
    {0x07A2, {0x07A3}, 1},
    {0x07E0, {0x07E8}, 1},
    {0x07E1, {0x07E9}, 1},
    {0x07DF, {0x07E8, 0x07E9}, 2},
    {0x0794, {0x0795}, 1},
    {0x0796, {0x0797}, 1},
    {0x06EA, {0x04A0}, 1}
};

static const uint16_t REQUEST_ID_LIST[] = {
    0x0784, 0x0788, 0x078C, 0x078E,
    0x0778, 0x077A, 0x0702, 0x079A,
    0x07B0, 0x07B2, 0x07B4, 0x07A2,
    0x07E0, 0x07E1, 0x07DF, 0x0794,
    0x0796, 0x06EA
};

static const KwpRoute *findRoute(uint16_t requestId) {
    for (uint8_t i = 0; i < sizeof(KWP_ROUTES) / sizeof(KWP_ROUTES[0]); i++) {
        if (KWP_ROUTES[i].requestId == requestId) {
            return &KWP_ROUTES[i];
        }
    }
    return nullptr;
}

const uint16_t *getKwpRequestIds(uint8_t *count) {
    if (count != nullptr) {
        *count = sizeof(REQUEST_ID_LIST) / sizeof(REQUEST_ID_LIST[0]);
    }
    return REQUEST_ID_LIST;
}

bool awaitKwpResponse(
    CANBUS_COMMUNICATOR *bus,
    uint16_t requestId,
    can_frame *responseOut,
    unsigned long timeoutMs
) {
    if (bus == nullptr) {
        return false;
    }

    const KwpRoute *route = findRoute(requestId);
    if (route == nullptr) {
        return false;
    }

    unsigned long start = millis();
    while ((millis() - start) < timeoutMs) {
        can_frame *incoming = bus->read_frame();
        if (incoming->can_dlc == 0) {
            delay(1);
            continue;
        }
        for (uint8_t i = 0; i < route->responseCount; i++) {
            if (incoming->can_id == route->responseIds[i]) {
                if (responseOut != nullptr) {
                    *responseOut = *incoming;
                }
                return true;
            }
        }
    }

    return false;
}

bool sendKwpRequestAndAwaitResponse(
    CANBUS_COMMUNICATOR *bus,
    uint16_t requestId,
    const uint8_t *payload,
    uint8_t length,
    can_frame *responseOut,
    unsigned long timeoutMs
) {
    if (bus == nullptr) {
        return false;
    }
    if (length > CAN_MAX_DLEN) {
        return false;
    }
    if (length > 0 && payload == nullptr) {
        return false;
    }

    can_frame requestFrame;
    memset(&requestFrame, 0x00, sizeof(requestFrame));
    requestFrame.can_id = requestId;
    requestFrame.can_dlc = length;
    if (length > 0) {
        memcpy(requestFrame.data, payload, length);
    }

    bus->sendToBus(&requestFrame);
    return awaitKwpResponse(bus, requestId, responseOut, timeoutMs);
}
