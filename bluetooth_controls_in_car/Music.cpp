#include "Music.h"

MUSIC::MUSIC(AUDIO_DISPLAY *display) : displayPage(display) {
    displayPage->setSymbols(IC_SYMB_SKIP_TRACK, IC_SYMB_PREV_TRACK);
}

void MUSIC::copyDisplayText(char *destination, const uint8_t *source,
                            uint8_t sourceLength) {
    uint8_t outputLength = 0;
    uint8_t index = 0;

    while (index < sourceLength && outputLength < TEXT_BUFFER_LENGTH - 1) {
        const uint8_t value = source[index++];
        if (value >= 0x20 && value <= 0x7E) {
            destination[outputLength++] = static_cast<char>(value);
        } else if (value >= 0xC0) {
            // The cluster does not understand UTF-8. Replace one complete
            // non-ASCII code point with a single visible placeholder.
            destination[outputLength++] = '?';
            while (index < sourceLength && (source[index] & 0xC0) == 0x80) {
                index++;
            }
        }
    }

    destination[outputLength] = '\0';
}

void MUSIC::setTrackName(const uint8_t *text, uint8_t length) {
    copyDisplayText(track, text, length);
    bodyDirty = true;
    bodyDirtySince = millis();
}

void MUSIC::setArtistName(const uint8_t *text, uint8_t length) {
    #ifdef DISPLAY_MUSIC_ARTIST
    copyDisplayText(artist, text, length);
    bodyDirty = true;
    bodyDirtySince = millis();
    #else
    (void)text;
    (void)length;
    #endif
}

void MUSIC::setDurationSec(uint16_t seconds) {
    durationSeconds = seconds;
    if (elapsedSeconds > durationSeconds && durationSeconds != 0) {
        elapsedSeconds = durationSeconds;
    }
    headerDirty = true;
}

void MUSIC::setElapsedSec(uint16_t seconds) {
    elapsedSeconds = seconds;
    headerDirty = true;
}

void MUSIC::setPlaying(bool isPlaying) {
    playing = isPlaying;
    headerDirty = true;
}

void MUSIC::updateUI() {
    #ifdef DISPLAY_MUSIC_ARTIST
    const bool hasMetadata = track[0] != '\0' || artist[0] != '\0';
    #else
    const bool hasMetadata = track[0] != '\0';
    #endif

    // Give a new metadata frame a short time to complete before updating CAN.
    if (bodyDirty && millis() - bodyDirtySince >= 100UL) {
        if (!hasMetadata) {
            displayPage->setBody(
                "No media", IC_TEXT_FMT_HIGHLIGHTED |
                IC_TEXT_FMT_CENTER_JUSTIFICATION, 2000);
        } else {
            #ifdef DISPLAY_MUSIC_ARTIST
            displayPage->setNowPlaying(track, artist);
            #else
            displayPage->setNowPlaying(track, "");
            #endif
        }
        bodyDirty = false;
    }

    if (headerDirty) {
        char header[16];
        if (durationSeconds > 0) {
            const uint16_t elapsedMinutes = elapsedSeconds / 60;
            const uint8_t elapsedRemainder = elapsedSeconds % 60;
            const uint16_t totalMinutes = durationSeconds / 60;
            const uint8_t totalRemainder = durationSeconds % 60;
            snprintf(header, sizeof(header), "%u:%02u/%u:%02u",
                     elapsedMinutes, elapsedRemainder,
                     totalMinutes, totalRemainder);
            displayPage->setHeader(
                header, IC_TEXT_FMT_LEFT_JUSTIFICATION, 1000);
        } else if (!hasMetadata) {
            displayPage->setHeader(
                "AUX/BT", IC_TEXT_FMT_CENTER_JUSTIFICATION, 2000);
        } else {
            displayPage->setHeader(
                playing ? "Playing" : "Paused",
                IC_TEXT_FMT_CENTER_JUSTIFICATION, 1000);
        }
        headerDirty = false;
    }
}
