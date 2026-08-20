/*
 * Receives now-playing data from the W203 Music Bridge Android app.
 * No CAN hardware or CAN library is required.
 *
 * HC-06 TXD -> Arduino D6 (RX)
 * HC-06 RXD <- Arduino D7 (TX)
 * HC-06 UART: 9600 baud
 * USB Serial Monitor: 115200 baud
 */

#include <SoftwareSerial.h>

constexpr uint8_t BT_RX_PIN = 6;
constexpr uint8_t BT_TX_PIN = 7;
constexpr unsigned long BT_BAUD = 9600;
constexpr unsigned long USB_BAUD = 115200;
constexpr unsigned long PACKET_TIMEOUT_MS = 250;
constexpr unsigned long BLUETOOTH_QUIET_BEFORE_TX_MS = 40;
constexpr unsigned long USB_COMMAND_IDLE_MS = 100;
constexpr unsigned long STATUS_INTERVAL_MS = 10000;
constexpr uint8_t MAX_FRAME_LENGTH = 96;  // Command byte plus arguments.
constexpr size_t TEXT_BUFFER_LENGTH = 82;
constexpr size_t USB_COMMAND_BUFFER_LENGTH = 16;
constexpr uint8_t CONTROL_QUEUE_LENGTH = 8;

// Original repository command IDs.
constexpr uint8_t CMD_TRACK_NAME = 0x00;
constexpr uint8_t CMD_MUSIC_CONTROL = 0x01;
constexpr uint8_t CMD_TRACK_LENGTH = 0x02;
constexpr uint8_t CMD_TRACK_POSITION = 0x03;
constexpr uint8_t CMD_PING = 0xFF;

// Extension: 0x04 was reserved for a light-show command in MEGA_CODE.
constexpr uint8_t CMD_ARTIST_NAME = 0x05;
constexpr uint8_t CMD_CONTROL_RESULT = 0x06;

constexpr uint8_t MUSIC_PAUSED = 0x00;
constexpr uint8_t MUSIC_PLAYING = 0x01;
constexpr uint8_t MUSIC_NEXT = 0x02;
constexpr uint8_t MUSIC_PREVIOUS = 0x03;

SoftwareSerial bluetooth(BT_RX_PIN, BT_TX_PIN);

enum ReceiverState : uint8_t {
  WAITING_FOR_LENGTH,
  READING_FRAME
};

ReceiverState receiverState = WAITING_FOR_LENGTH;
uint8_t frame[MAX_FRAME_LENGTH];
uint8_t expectedFrameLength = 0;
uint8_t receivedFrameLength = 0;
unsigned long lastPacketByteTime = 0;

char usbCommandBuffer[USB_COMMAND_BUFFER_LENGTH] = "";
uint8_t usbCommandLength = 0;
unsigned long lastUsbCommandByteTime = 0;

uint8_t controlQueue[CONTROL_QUEUE_LENGTH];
uint8_t controlQueueHead = 0;
uint8_t controlQueueTail = 0;
uint8_t queuedControlCount = 0;

char trackName[TEXT_BUFFER_LENGTH] = "";
char artistName[TEXT_BUFFER_LENGTH] = "";
uint16_t durationSeconds = 0;
uint16_t positionSeconds = 0;
bool isPlaying = false;

unsigned long validPacketCount = 0;
unsigned long invalidPacketCount = 0;
unsigned long pingCount = 0;
unsigned long controlsSentCount = 0;
unsigned long controlResultsCount = 0;
unsigned long lastStatusTime = 0;

void resetReceiver() {
  receiverState = WAITING_FOR_LENGTH;
  expectedFrameLength = 0;
  receivedFrameLength = 0;
}

void copyTextArgument(char *destination, size_t destinationSize,
                      const uint8_t *source, uint8_t sourceLength) {
  const size_t copyLength =
      sourceLength < destinationSize - 1 ? sourceLength : destinationSize - 1;
  memcpy(destination, source, copyLength);
  destination[copyLength] = '\0';
}

void printTime(uint16_t seconds) {
  Serial.print(seconds / 60);
  Serial.print(':');
  const uint8_t remainingSeconds = seconds % 60;
  if (remainingSeconds < 10) {
    Serial.print('0');
  }
  Serial.print(remainingSeconds);
}

void printNowPlaying() {
  Serial.print(F("[NOW] "));
  Serial.print(isPlaying ? F("PLAYING | ") : F("PAUSED  | "));
  printTime(positionSeconds);
  Serial.print(F(" / "));
  printTime(durationSeconds);
  Serial.print(F(" | title=\""));
  Serial.print(trackName);
  Serial.print(F("\" | artist=\""));
  Serial.print(artistName);
  Serial.println('"');
}

void printControlName(uint8_t control) {
  switch (control) {
    case MUSIC_PAUSED:
      Serial.print(F("PAUSE"));
      break;
    case MUSIC_PLAYING:
      Serial.print(F("PLAY"));
      break;
    case MUSIC_NEXT:
      Serial.print(F("NEXT"));
      break;
    case MUSIC_PREVIOUS:
      Serial.print(F("PREVIOUS"));
      break;
    default:
      Serial.print(F("UNKNOWN"));
      break;
  }
}

void printControlHelp() {
  Serial.println(F("Music control commands (send from Serial Monitor):"));
  Serial.println(F("  play      - resume playback"));
  Serial.println(F("  pause     - pause playback"));
  Serial.println(F("  next      - skip to next track"));
  Serial.println(F("  previous  - return to previous track"));
  Serial.println(F("  help      - show this list"));
}

bool queueMusicControl(uint8_t control) {
  if (queuedControlCount >= CONTROL_QUEUE_LENGTH) {
    Serial.println(F("[ERROR] Music-control queue is full."));
    return false;
  }

  controlQueue[controlQueueTail] = control;
  controlQueueTail = (controlQueueTail + 1) % CONTROL_QUEUE_LENGTH;
  queuedControlCount++;

  Serial.print(F("[QUEUED CONTROL] "));
  printControlName(control);
  Serial.println();
  return true;
}

void processUsbCommand() {
  usbCommandBuffer[usbCommandLength] = '\0';

  for (uint8_t i = 0; i < usbCommandLength; i++) {
    if (usbCommandBuffer[i] >= 'A' && usbCommandBuffer[i] <= 'Z') {
      usbCommandBuffer[i] += 'a' - 'A';
    }
  }

  if (strcmp(usbCommandBuffer, "play") == 0) {
    queueMusicControl(MUSIC_PLAYING);
  } else if (strcmp(usbCommandBuffer, "pause") == 0) {
    queueMusicControl(MUSIC_PAUSED);
  } else if (strcmp(usbCommandBuffer, "next") == 0) {
    queueMusicControl(MUSIC_NEXT);
  } else if (strcmp(usbCommandBuffer, "previous") == 0 ||
             strcmp(usbCommandBuffer, "prev") == 0) {
    queueMusicControl(MUSIC_PREVIOUS);
  } else if (strcmp(usbCommandBuffer, "help") == 0) {
    printControlHelp();
  } else if (usbCommandLength > 0) {
    Serial.print(F("[ERROR] Unknown USB command: "));
    Serial.println(usbCommandBuffer);
    printControlHelp();
  }

  usbCommandLength = 0;
}

void receiveUsbCommands() {
  while (Serial.available() > 0) {
    const char value = (char)Serial.read();
    lastUsbCommandByteTime = millis();

    if (value == '\r' || value == '\n') {
      if (usbCommandLength > 0) {
        processUsbCommand();
      }
    } else if (usbCommandLength < USB_COMMAND_BUFFER_LENGTH - 1) {
      usbCommandBuffer[usbCommandLength++] = value;
    } else {
      Serial.println(F("[ERROR] USB command is too long."));
      usbCommandLength = 0;
    }
  }

  if (usbCommandLength > 0 &&
      millis() - lastUsbCommandByteTime >= USB_COMMAND_IDLE_MS) {
    processUsbCommand();
  }
}

void transmitQueuedControl() {
  if (queuedControlCount == 0 || receiverState != WAITING_FOR_LENGTH ||
      millis() - lastPacketByteTime < BLUETOOTH_QUIET_BEFORE_TX_MS) {
    return;
  }

  const uint8_t control = controlQueue[controlQueueHead];
  controlQueueHead = (controlQueueHead + 1) % CONTROL_QUEUE_LENGTH;
  queuedControlCount--;

  // Creator's protocol: length=2, command=music control, argument=action.
  bluetooth.write((uint8_t)2);
  bluetooth.write(CMD_MUSIC_CONTROL);
  bluetooth.write(control);
  bluetooth.listen();
  controlsSentCount++;

  Serial.print(F("[TX CONTROL #"));
  Serial.print(controlsSentCount);
  Serial.print(F("] "));
  printControlName(control);
  Serial.println();
}

bool readLittleEndianSeconds(const uint8_t *arguments, uint8_t argumentLength,
                             uint16_t &result) {
  if (argumentLength != 2) {
    return false;
  }
  result = (uint16_t)arguments[0] | ((uint16_t)arguments[1] << 8);
  return true;
}

void handleFrame(const uint8_t *receivedFrame, uint8_t frameLength) {
  if (frameLength < 1) {
    invalidPacketCount++;
    return;
  }

  const uint8_t command = receivedFrame[0];
  const uint8_t *arguments = receivedFrame + 1;
  const uint8_t argumentLength = frameLength - 1;

  if (command == CMD_PING) {
    pingCount++;
    validPacketCount++;
    return;
  }

  if (command == CMD_CONTROL_RESULT) {
    if (argumentLength != 2) {
      Serial.println(F("[ERROR] Control-result packet must contain 2 bytes."));
      invalidPacketCount++;
      return;
    }
    controlResultsCount++;
    validPacketCount++;
    Serial.print(F("[CONTROL RESULT #"));
    Serial.print(controlResultsCount);
    Serial.print(F("] "));
    printControlName(arguments[0]);
    Serial.println(arguments[1] == 1 ? F(": DISPATCHED") : F(": REJECTED"));
    return;
  }

  Serial.print(F("[RX] command=0x"));
  if (command < 0x10) {
    Serial.print('0');
  }
  Serial.print(command, HEX);
  Serial.print(F(", argument bytes="));
  Serial.println(argumentLength);

  switch (command) {
    case CMD_TRACK_NAME:
      copyTextArgument(trackName, sizeof(trackName), arguments, argumentLength);
      Serial.print(F("[RX TRACK] \""));
      Serial.print(trackName);
      Serial.println('"');
      break;

    case CMD_ARTIST_NAME:
      copyTextArgument(artistName, sizeof(artistName), arguments, argumentLength);
      Serial.print(F("[RX ARTIST] \""));
      Serial.print(artistName);
      Serial.println('"');
      break;

    case CMD_TRACK_LENGTH:
      if (!readLittleEndianSeconds(arguments, argumentLength, durationSeconds)) {
        Serial.println(F("[ERROR] Duration packet must contain exactly 2 bytes."));
        invalidPacketCount++;
        return;
      }
      Serial.print(F("[RX DURATION] "));
      printTime(durationSeconds);
      Serial.println();
      break;

    case CMD_TRACK_POSITION:
      if (!readLittleEndianSeconds(arguments, argumentLength, positionSeconds)) {
        Serial.println(F("[ERROR] Position packet must contain exactly 2 bytes."));
        invalidPacketCount++;
        return;
      }
      Serial.print(F("[RX POSITION] "));
      printTime(positionSeconds);
      Serial.println();
      break;

    case CMD_MUSIC_CONTROL:
      if (argumentLength != 1 ||
          (arguments[0] != MUSIC_PAUSED && arguments[0] != MUSIC_PLAYING)) {
        Serial.println(F("[ERROR] Playback packet has an invalid argument."));
        invalidPacketCount++;
        return;
      }
      isPlaying = arguments[0] == MUSIC_PLAYING;
      Serial.print(F("[RX STATE] "));
      Serial.println(isPlaying ? F("PLAYING") : F("PAUSED"));
      break;

    default:
      Serial.println(F("[ERROR] Unknown command."));
      invalidPacketCount++;
      return;
  }

  validPacketCount++;
  printNowPlaying();
}

void receiveBluetooth() {
  while (bluetooth.available() > 0) {
    const uint8_t value = (uint8_t)bluetooth.read();
    lastPacketByteTime = millis();

    if (receiverState == WAITING_FOR_LENGTH) {
      if (value == 0 || value > MAX_FRAME_LENGTH) {
        Serial.print(F("[ERROR] Invalid frame length: "));
        Serial.println(value);
        invalidPacketCount++;
        continue;
      }
      expectedFrameLength = value;
      receivedFrameLength = 0;
      receiverState = READING_FRAME;
    } else {
      frame[receivedFrameLength++] = value;
      if (receivedFrameLength == expectedFrameLength) {
        handleFrame(frame, expectedFrameLength);
        resetReceiver();
      }
    }
  }

  if (bluetooth.overflow()) {
    Serial.println(F("[ERROR] SoftwareSerial receive buffer overflow."));
    invalidPacketCount++;
    resetReceiver();
  }

  if (receiverState == READING_FRAME &&
      millis() - lastPacketByteTime >= PACKET_TIMEOUT_MS) {
    Serial.print(F("[ERROR] Packet timeout after "));
    Serial.print(receivedFrameLength);
    Serial.print('/');
    Serial.print(expectedFrameLength);
    Serial.println(F(" frame bytes."));
    invalidPacketCount++;
    resetReceiver();
  }
}

void printStatus() {
  Serial.print(F("[STATUS] valid packets="));
  Serial.print(validPacketCount);
  Serial.print(F(", invalid packets="));
  Serial.print(invalidPacketCount);
  Serial.print(F(", pings="));
  Serial.print(pingCount);
  Serial.print(F(", controls sent="));
  Serial.print(controlsSentCount);
  Serial.print(F(", control results="));
  Serial.print(controlResultsCount);
  Serial.print(F(", queued="));
  Serial.println(queuedControlCount);
}

void setup() {
  Serial.begin(USB_BAUD);
  bluetooth.begin(BT_BAUD);

  Serial.println();
  Serial.println(F("W203 Bluetooth music receiver ready"));
  Serial.println(F("HC-06: 9600 baud, Arduino RX=D6, TX=D7"));
  Serial.println(F("Waiting for packets from the W203 Music Bridge app..."));
  printControlHelp();
  printStatus();
}

void loop() {
  receiveBluetooth();
  receiveUsbCommands();
  transmitQueuedControl();

  const unsigned long now = millis();
  if (now - lastStatusTime >= STATUS_INTERVAL_MS) {
    lastStatusTime = now;
    printStatus();
  }
}
