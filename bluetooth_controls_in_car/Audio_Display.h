#ifndef AUDIO_DISPLAY_H
#define AUDIO_DISPLAY_H

#include "ic_display.h"

/**
 * Owns the Audio-page header, scrolling body line, and the two action symbols.
 * Buffers are deliberately bounded for the Arduino Uno: Android sends at most
 * 80 bytes for title and 80 for artist.
 */
class AUDIO_DISPLAY {
    public:
        AUDIO_DISPLAY(IC_DISPLAY *display);
        void update();
        void setHeader(const char *text, uint8_t format, uint16_t refreshInterval);
        void setBody(const char *text, uint8_t format, uint16_t refreshInterval);
        void setNowPlaying(const char *track, const char *artist);
        void setSymbols(uint8_t topSymbol, uint8_t bottomSymbol);

    private:
        static const uint8_t HEADER_BUFFER_LENGTH = 16;
        #ifdef DISPLAY_MUSIC_ARTIST
        static const uint8_t BODY_BUFFER_LENGTH = 165;
        #else
        static const uint8_t BODY_BUFFER_LENGTH = 85;
        #endif
        static const uint16_t SCROLL_INTERVAL_MS = 200;

        IC_DISPLAY *display;
        char header[HEADER_BUFFER_LENGTH] = {0};
        char body[BODY_BUFFER_LENGTH] = {0};
        uint8_t bodyCrc = 0;
        uint8_t headerCrc = 0;
        bool scrollingRequired = false;
        uint16_t headerRefreshMsec = 1000;
        uint16_t bodyRefreshMsec = 2000;
        uint8_t topSymbol = IC_SYMB_NONE;
        uint8_t bottomSymbol = IC_SYMB_NONE;
        uint8_t bodyFmt = IC_TEXT_FMT_CENTER_JUSTIFICATION;
        uint8_t headFmt = IC_TEXT_FMT_CENTER_JUSTIFICATION;
        unsigned long lastUpdateBody = 0;
        unsigned long lastUpdateHeader = 0;
        bool isInPage = false;

        uint8_t getCRC(const char *text) const;
        void appendBody(const char *text);
        void finishBodyUpdate(uint8_t format, uint16_t refreshInterval);
};

#endif
