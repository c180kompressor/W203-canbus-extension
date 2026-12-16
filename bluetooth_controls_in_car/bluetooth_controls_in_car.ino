#pragma GCC optimize("-O3")

#include "can_comm.h"
#include "defines.h"
#include "ic_display.h"
#include "Bluetooth.h"
#include "Audio_Display.h"
#include "Music.h"
#include "wheel_controls.h"
#include "Engine.h"
#include "AMG_Menu_tel_page.h"

constexpr uint8_t CAN_B_CS_PIN = 8;
constexpr uint8_t CAN_C_CS_PIN = 10;
constexpr uint8_t BT_RX_PIN = 6;
constexpr uint8_t BT_TX_PIN = 7;

BLUETOOTH *bluetooth;
IC_DISPLAY *ic;
AUDIO_DISPLAY *audioDisplay;
MUSIC *musicData;
CANBUS_COMMUNICATOR *canB;
CANBUS_COMMUNICATOR *canC;
WHEEL_CONTROLS *wheelControls;
ENGINE_DATA *engineData;
AMG_MENU *amgMenu;

int freeRamBytes() {
    extern int __heap_start, *__brkval;
    int stackTop;
    return reinterpret_cast<int>(&stackTop) -
        (__brkval == nullptr ? reinterpret_cast<int>(&__heap_start)
                             : reinterpret_cast<int>(__brkval));
}

void printMusicControl(MUSIC_CONTROL_ACTION action) {
    Serial.print(F("[BT CONTROL] "));
    switch (action) {
        case MUSIC_NEXT:
            Serial.println(F("NEXT"));
            break;
        case MUSIC_PREVIOUS:
            Serial.println(F("PREVIOUS"));
            break;
        case MUSIC_TOGGLE:
            Serial.println(F("PLAY/PAUSE"));
            break;
        default:
            Serial.println(F("UNKNOWN"));
            break;
    }
}

void sendMusicControl(MUSIC_CONTROL_ACTION action) {
    bluetooth->sendMusicControl(action);
    printMusicControl(action);
}

void handleKeyInputs(can_frame *frame) {
    // Byte 0 of every 0x1CA wheel frame reports the cluster page. Observe it
    // even for buttons this sketch does not handle, so page-navigation traffic
    // can update the display mode before a custom action is completed.
    if (frame->can_id == 0x01CA && frame->data[0] != 0x00) {
        if (frame->data[0] == IC_PAGE_AUDIO) {
            IC_DISPLAY::current_page = IC_PAGE_AUDIO;
        } else if (frame->data[0] == IC_PAGE_TELEPHONE) {
            IC_DISPLAY::current_page = IC_PAGE_TELEPHONE;
        } else {
            IC_DISPLAY::current_page = IC_PAGE_OTHER;
        }
    }

    uint8_t pressedPage = IC_PAGE_OTHER;
    const uint8_t pressed = wheelControls->getPressed(frame, &pressedPage);
    if (pressed == BUTTON_NONE) {
        return;
    }

    // A completed 0x1CA button event tells us the page on which that press
    // began. Keep the global state conservative at startup, then update it
    // only when the wheel frame gives us direct page evidence.
    if (pressedPage == IC_PAGE_AUDIO || pressedPage == IC_PAGE_TELEPHONE) {
        IC_DISPLAY::current_page = pressedPage;
    } else {
        IC_DISPLAY::current_page = IC_PAGE_OTHER;
    }

    if (pressedPage == IC_PAGE_AUDIO) {
        switch (pressed) {
            case BUTTON_ARROW_UP:
                sendMusicControl(MUSIC_NEXT);
                break;
            case BUTTON_ARROW_DOWN:
                sendMusicControl(MUSIC_PREVIOUS);
                break;
            case BUTTON_TEL_ANS:
            case BUTTON_TEL_DEC:
                sendMusicControl(MUSIC_TOGGLE);
                break;
            default:
                break;
        }
        return;
    }

    // On the telephone page, use the directional buttons to navigate the AMG
    // screens. Phone buttons are intentionally left unused on this page.
    if (pressedPage == IC_PAGE_TELEPHONE) {
        switch (pressed) {
            case BUTTON_ARROW_UP:
                amgMenu->nextAMGPage();
                Serial.println(F("[AMG MENU] NEXT PAGE"));
                break;
            case BUTTON_ARROW_DOWN:
                amgMenu->prevAMGPage();
                Serial.println(F("[AMG MENU] PREVIOUS PAGE"));
                break;
            default:
                break;
        }
    }
}

void handleFrameRead() {
    can_frame *readB = canB->read_frame();
    if (readB->can_dlc != 0) {
        ic->processIcResponse(readB);
        handleKeyInputs(readB);

        if (readB->can_id == 0x000C || readB->can_id == 0x0016) {
            engineData->readFrame(readB);
        } else if (readB->can_id == 0x0000) {
            CAR_SLEEP = (readB->data[0] & 0x01) == 0;
        }
    }

    can_frame *readC = canC->read_frame();
    if (readC->can_dlc != 0) {
        engineData->readFrame(readC);
    }
}

void setup() {
    pinMode(CAN_B_CS_PIN, OUTPUT);
    pinMode(CAN_C_CS_PIN, OUTPUT);
    Serial.begin(115200);
    SPI.begin();

    canC = new CANBUS_COMMUNICATOR(CAN_C_CS_PIN, CAN_500KBPS, CAN_C_DEF);
    delay(100);
    canB = new CANBUS_COMMUNICATOR(CAN_B_CS_PIN, CAN_83K3BPS, CAN_B_DEF);
    ic = new IC_DISPLAY(canB);
    audioDisplay = new AUDIO_DISPLAY(ic);
    musicData = new MUSIC(audioDisplay);
    bluetooth = new BLUETOOTH(BT_RX_PIN, BT_TX_PIN, musicData);
    wheelControls = new WHEEL_CONTROLS();
    engineData = new ENGINE_DATA();
    amgMenu = new AMG_MENU(ic, engineData);

    Serial.println(F("W203 AMG menu + Bluetooth controls ready"));
    Serial.println(F("HC-06: RX=D6, TX=D7, 9600 baud"));
    Serial.println(F("Audio page: artist/title + elapsed/total time"));
    Serial.println(F("Audio page: up=next, down=previous, phone keys=play/pause"));
    Serial.println(F("Telephone page: up/down=AMG page"));
    Serial.print(F("Free RAM after setup: "));
    Serial.print(freeRamBytes());
    Serial.println(F(" bytes"));
    delay(900);
}

void loop() {
    bluetooth->update();

    if (!CAR_SLEEP) {
        musicData->updateUI();
        audioDisplay->update();
        amgMenu->updateAMG();
    }

    handleFrameRead();

    if (CAR_SLEEP) {
        delay(1000);
    }
}
