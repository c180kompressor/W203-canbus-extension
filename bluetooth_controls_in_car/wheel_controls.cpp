#include "wheel_controls.h"


WHEEL_CONTROLS::WHEEL_CONTROLS() {
    this->last_registered = BUTTON_NONE;
    this->last_registered_page = 0x00;
}

uint8_t WHEEL_CONTROLS::getPressed(can_frame *f, uint8_t *pressed_page) {
    if (pressed_page != NULL) {
        *pressed_page = 0x00;
    }

    // Frame is not from the steering wheel KOMBI_A5 module
    if (f->can_id != 0x01CA) {
        return BUTTON_NONE;
    }

    uint8_t tmp = get_key(f);
    // Let go of button / Not pressed
    if (tmp == BUTTON_NONE) {
        // User was holding down a key
        if (last_registered != BUTTON_NONE) {
            uint8_t completed_press = last_registered;

            // User has held down the key for some time now
            if (millis() - lastPressTimeMS >= WHEEL_BUTTON_LONG_PRESS_MS) {
                switch(last_registered) {
                    case BUTTON_ARROW_DOWN:
                        completed_press = BUTTON_ARROW_DOWN_LONG;
                        break;
                    case BUTTON_ARROW_UP:
                        completed_press = BUTTON_ARROW_UP_LONG;
                        break;
                    case BUTTON_TEL_ANS:
                        completed_press = BUTTON_TEL_ANS_LONG;
                        break;
                    case BUTTON_TEL_DEC:
                        completed_press = BUTTON_TEL_DEC_LONG;
                        break;
                    default:
                        // Key was held down that doesn't have a long press companion enum
                        break;
                }
            }

            if (pressed_page != NULL) {
                *pressed_page = last_registered_page;
            }

            last_registered = BUTTON_NONE;
            last_registered_page = 0x00;
            return completed_press;
        }
        // User wasn't holding anything down so return none
        return BUTTON_NONE;
    }

    // New key tap! Start the clock
    if (tmp != last_registered) {
        lastPressTimeMS = millis();
        last_registered = tmp;
        // Byte 0 of 0x1CA is the cluster page: 0x03 Audio, 0x05 Telephone.
        // Store it now instead of relying on the page reported by a later
        // release frame or on the unreliable 0x1D0 telephone transitions.
        last_registered_page = f->data[0];
    } 

    return BUTTON_NONE;
}

uint8_t WHEEL_CONTROLS::get_key(can_frame *f) {
    switch(f->data[1]) {
        case 0x01:
            return BUTTON_ARROW_UP;
        case 0x02:
            return BUTTON_ARROW_DOWN;
        case 0x40:
            return BUTTON_TEL_ANS;
        case 0x80:
            return BUTTON_TEL_DEC;
        default:
            return BUTTON_NONE;
    }
}
