/*
 * Buffered HC-06 <-> Arduino <-> phone communication test.
 *
 * Wiring inherited from the original IC_CUSTOM_TEXT implementation:
 *   HC-06 TXD -> Arduino D6 (SoftwareSerial RX)
 *   HC-06 RXD <- Arduino D7 (SoftwareSerial TX)
 *   HC-06 GND -> Arduino GND
 *
 * SoftwareSerial on an Uno is effectively half-duplex: transmitting a byte
 * while the next byte is arriving can lose data. This sketch therefore stores
 * each incoming burst and waits for a short idle period before replying.
 */

#include <SoftwareSerial.h>

constexpr uint8_t BT_RX_PIN = 6;
constexpr uint8_t BT_TX_PIN = 7;
constexpr unsigned long USB_BAUD = 115200;
constexpr unsigned long BLUETOOTH_BAUD = 9600;
constexpr unsigned long MESSAGE_IDLE_MS = 40;
constexpr unsigned long STATUS_INTERVAL_MS = 10000;
constexpr unsigned long LED_PULSE_MS = 40;
constexpr size_t MESSAGE_BUFFER_SIZE = 96;

SoftwareSerial bluetooth(BT_RX_PIN, BT_TX_PIN);

uint8_t phoneBuffer[MESSAGE_BUFFER_SIZE];
uint8_t usbBuffer[MESSAGE_BUFFER_SIZE];
size_t phoneLength = 0;
size_t usbLength = 0;
bool phoneMessageTooLong = false;
bool usbMessageTooLong = false;
bool softwareSerialOverflow = false;

unsigned long lastPhoneByteTime = 0;
unsigned long lastUsbByteTime = 0;
unsigned long lastStatusTime = 0;
unsigned long ledOffTime = 0;
unsigned long bluetoothBytesReceived = 0;
unsigned long usbBytesReceived = 0;
uint16_t phoneMessageNumber = 0;
uint16_t pcMessageNumber = 0;
bool activityLedOn = false;

void pulseActivityLed() {
  digitalWrite(LED_BUILTIN, HIGH);
  activityLedOn = true;
  ledOffTime = millis() + LED_PULSE_MS;
}

void updateActivityLed() {
  if (activityLedOn && (long)(millis() - ledOffTime) >= 0) {
    digitalWrite(LED_BUILTIN, LOW);
    activityLedOn = false;
  }
}

void trimLineEnding(uint8_t *buffer, size_t &length) {
  while (length > 0 &&
         (buffer[length - 1] == '\r' || buffer[length - 1] == '\n')) {
    length--;
  }
}

void printHexByte(uint8_t value) {
  if (value < 0x10) {
    Serial.print('0');
  }
  Serial.print(value, HEX);
}

void printReadable(const uint8_t *buffer, size_t length) {
  Serial.print('"');
  for (size_t i = 0; i < length; i++) {
    const uint8_t value = buffer[i];
    if (value == '\r') {
      Serial.print(F("\\r"));
    } else if (value == '\n') {
      Serial.print(F("\\n"));
    } else if (value == '\t') {
      Serial.print(F("\\t"));
    } else if (value >= 0x20 && value <= 0x7E) {
      Serial.write(value);
    } else {
      Serial.print(F("\\x"));
      printHexByte(value);
    }
  }
  Serial.println('"');
}

void printHex(const uint8_t *buffer, size_t length) {
  for (size_t i = 0; i < length; i++) {
    if (i > 0) {
      Serial.print(' ');
    }
    printHexByte(buffer[i]);
  }
  Serial.println();
}

void receivePhoneBytes() {
  while (bluetooth.available() > 0) {
    const uint8_t value = (uint8_t)bluetooth.read();
    if (phoneLength < MESSAGE_BUFFER_SIZE) {
      phoneBuffer[phoneLength++] = value;
    } else {
      phoneMessageTooLong = true;
    }
    bluetoothBytesReceived++;
    lastPhoneByteTime = millis();
    pulseActivityLed();
  }

  if (bluetooth.overflow()) {
    softwareSerialOverflow = true;
  }
}

void receiveUsbBytes() {
  while (Serial.available() > 0) {
    const uint8_t value = (uint8_t)Serial.read();
    if (usbLength < MESSAGE_BUFFER_SIZE) {
      usbBuffer[usbLength++] = value;
    } else {
      usbMessageTooLong = true;
    }
    usbBytesReceived++;
    lastUsbByteTime = millis();
    pulseActivityLed();
  }
}

void finishPhoneMessage() {
  trimLineEnding(phoneBuffer, phoneLength);
  phoneMessageNumber++;

  Serial.print(F("[PHONE #"));
  Serial.print(phoneMessageNumber);
  Serial.print(F("] "));
  Serial.print(phoneLength);
  Serial.print(F(" bytes: "));
  printReadable(phoneBuffer, phoneLength);

  Serial.print(F("[PHONE #"));
  Serial.print(phoneMessageNumber);
  Serial.print(F(" HEX] "));
  printHex(phoneBuffer, phoneLength);

  if (softwareSerialOverflow || phoneMessageTooLong) {
    Serial.println(F("[ERROR] Phone message was too long or the receive buffer overflowed."));
    bluetooth.print(F("ERR,"));
    bluetooth.print(phoneMessageNumber);
    bluetooth.print(F(",OVERFLOW\r\n"));
  } else {
    // Reply only after the complete phone message has arrived. This avoids
    // SoftwareSerial transmitting while it should still be receiving.
    bluetooth.print(F("ACK,"));
    bluetooth.print(phoneMessageNumber);
    bluetooth.print(',');
    bluetooth.print(phoneLength);
    bluetooth.print(F("\r\n"));
  }

  phoneLength = 0;
  phoneMessageTooLong = false;
  softwareSerialOverflow = false;
  pulseActivityLed();
}

void finishUsbMessage() {
  trimLineEnding(usbBuffer, usbLength);
  pcMessageNumber++;

  Serial.print(F("[PC #"));
  Serial.print(pcMessageNumber);
  Serial.print(F(" -> PHONE] "));
  Serial.print(usbLength);
  Serial.print(F(" bytes: "));
  printReadable(usbBuffer, usbLength);

  if (usbMessageTooLong) {
    Serial.println(F("[ERROR] PC message was longer than the test buffer; not sent."));
  } else {
    // Human-readable, length-labelled test frame received by the phone as one
    // line: PC,<message number>,<payload length>,<payload>
    bluetooth.print(F("PC,"));
    bluetooth.print(pcMessageNumber);
    bluetooth.print(',');
    bluetooth.print(usbLength);
    bluetooth.print(',');
    bluetooth.write(usbBuffer, usbLength);
    bluetooth.print(F("\r\n"));
  }

  usbLength = 0;
  usbMessageTooLong = false;
  pulseActivityLed();
}

void printStatus() {
  Serial.print(F("[status] phone RX bytes="));
  Serial.print(bluetoothBytesReceived);
  Serial.print(F(", USB RX bytes="));
  Serial.print(usbBytesReceived);
  Serial.print(F(", phone messages="));
  Serial.print(phoneMessageNumber);
  Serial.print(F(", PC messages="));
  Serial.println(pcMessageNumber);
}

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  Serial.begin(USB_BAUD);
  bluetooth.begin(BLUETOOTH_BAUD);

  Serial.println();
  Serial.println(F("Buffered HC-06 Bluetooth test ready"));
  Serial.println(F("Bluetooth: 9600 baud, Arduino RX=D6, TX=D7"));
  Serial.println(F("Messages are completed after 40 ms without a new byte."));
  Serial.println(F("Phone messages receive ACK,<number>,<length>."));
  Serial.println(F("PC messages arrive on the phone as PC,<number>,<length>,<text>."));
  printStatus();
}

void loop() {
  receivePhoneBytes();
  receiveUsbBytes();

  const unsigned long now = millis();

  // The overflow flags also count as a pending message, even if the local
  // buffer itself is already full.
  if ((phoneLength > 0 || phoneMessageTooLong || softwareSerialOverflow) &&
      now - lastPhoneByteTime >= MESSAGE_IDLE_MS) {
    finishPhoneMessage();
  }

  if ((usbLength > 0 || usbMessageTooLong) &&
      now - lastUsbByteTime >= MESSAGE_IDLE_MS) {
    finishUsbMessage();
  }

  updateActivityLed();

  if (now - lastStatusTime >= STATUS_INTERVAL_MS) {
    lastStatusTime = now;
    printStatus();
  }
}
