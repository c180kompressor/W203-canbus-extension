#ifndef MUSIC_H
#define MUSIC_H

#include <Arduino.h>
#include "Audio_Display.h"
#include "defines.h"

class MUSIC {
    public:
        MUSIC(AUDIO_DISPLAY *display);
        void setTrackName(const uint8_t *text, uint8_t length);
        void setArtistName(const uint8_t *text, uint8_t length);
        void setDurationSec(uint16_t seconds);
        void setElapsedSec(uint16_t seconds);
        void setPlaying(bool isPlaying);
        void updateUI();

    private:
        static const uint8_t TEXT_BUFFER_LENGTH = 81;

        AUDIO_DISPLAY *displayPage;
        char track[TEXT_BUFFER_LENGTH] = {0};
        #ifdef DISPLAY_MUSIC_ARTIST
        char artist[TEXT_BUFFER_LENGTH] = {0};
        #endif
        uint16_t durationSeconds = 0;
        uint16_t elapsedSeconds = 0;
        bool playing = false;
        bool bodyDirty = true;
        bool headerDirty = true;
        unsigned long bodyDirtySince = 0;

        static void copyDisplayText(char *destination, const uint8_t *source,
                                    uint8_t sourceLength);
};

#endif
