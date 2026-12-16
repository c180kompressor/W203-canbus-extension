#ifndef KWP_DIAG_H
#define KWP_DIAG_H

#include "can_comm.h"

/**
 * Sends a KWP2000 diagnostic request on the supplied CAN bus and waits for a mapped response.
 *
 * @param bus            Pointer to an initialised CANBUS_COMMUNICATOR (typically connected to CAN C).
 * @param requestId      KWP request CAN identifier (must be present in the known request list).
 * @param payload        Pointer to bytes to transmit; length must be <= 8.
 * @param length         Number of bytes in the payload.
 * @param responseOut    Optional pointer that receives the response frame on success; ignored when nullptr.
 * @param timeoutMs      Maximum time in milliseconds to wait for a response.
 *
 * @return true when a mapped response is received within timeout, false otherwise.
 */
bool sendKwpRequestAndAwaitResponse(
    CANBUS_COMMUNICATOR *bus,
    uint16_t requestId,
    const uint8_t *payload,
    uint8_t length,
    can_frame *responseOut,
    unsigned long timeoutMs = 500
);

const uint16_t *getKwpRequestIds(uint8_t *count);

bool awaitKwpResponse(
    CANBUS_COMMUNICATOR *bus,
    uint16_t requestId,
    can_frame *responseOut,
    unsigned long timeoutMs = 500
);

#endif
