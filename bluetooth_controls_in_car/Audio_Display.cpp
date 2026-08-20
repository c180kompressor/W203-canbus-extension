#include "Audio_Display.h"

AUDIO_DISPLAY::AUDIO_DISPLAY(IC_DISPLAY *display) : display(display) {
}

void AUDIO_DISPLAY::update() {
    if (IC_DISPLAY::current_page != IC_PAGE_AUDIO || CAR_SLEEP) {
        isInPage = false;
        return;
    }

    const unsigned long now = millis();
    if (!isInPage) {
        display->initPage(
            IC_PAGE_AUDIO, header[0] == '\0' ? " " : header,
            headFmt, topSymbol, bottomSymbol, 1);
        if (body[0] != '\0') {
            display->setBody(IC_PAGE_AUDIO, body, bodyFmt);
        }
        lastUpdateHeader = millis();
        lastUpdateBody = lastUpdateHeader;
        isInPage = true;
        return;
    }

    if (now - lastUpdateHeader >= headerRefreshMsec) {
        display->setHeader(IC_PAGE_AUDIO, header, headFmt);
        lastUpdateHeader = now;
    }

    if (scrollingRequired && now - lastUpdateBody >= SCROLL_INTERVAL_MS) {
        display->setBody(IC_PAGE_AUDIO, body, bodyFmt);
        const uint8_t length = strlen(body);
        if (length > 1) {
            const char first = body[0];
            memmove(body, body + 1, length - 1);
            body[length - 1] = first;
        }
        lastUpdateBody = now;
    } else if (!scrollingRequired && now - lastUpdateBody >= bodyRefreshMsec) {
        display->setBody(IC_PAGE_AUDIO, body, bodyFmt);
        lastUpdateBody = now;
    }
}

void AUDIO_DISPLAY::setHeader(const char *text, uint8_t format,
                              uint16_t refreshInterval) {
    headerRefreshMsec = refreshInterval;
    headFmt = format;
    const uint8_t crc = getCRC(text);
    if (text[0] == '\0' || crc == headerCrc) {
        return;
    }

    headerCrc = crc;
    strncpy(header, text, HEADER_BUFFER_LENGTH - 1);
    header[HEADER_BUFFER_LENGTH - 1] = '\0';

    if (IC_DISPLAY::current_page == IC_PAGE_AUDIO) {
        display->setHeader(IC_PAGE_AUDIO, header, headFmt);
        lastUpdateHeader = millis();
    }
}

void AUDIO_DISPLAY::setBody(const char *text, uint8_t format,
                            uint16_t refreshInterval) {
    const uint8_t crc = getCRC(text);
    if (text[0] == '\0' || crc == bodyCrc) {
        return;
    }

    body[0] = '\0';
    appendBody(text);
    bodyCrc = crc;
    finishBodyUpdate(format, refreshInterval);
}

void AUDIO_DISPLAY::setNowPlaying(const char *track, const char *artist) {
    body[0] = '\0';
    if (artist[0] != '\0') {
        appendBody(artist);
        if (track[0] != '\0') {
            appendBody(" - ");
        }
    }
    appendBody(track);
    bodyCrc = getCRC(body);
    finishBodyUpdate(IC_TEXT_FMT_CENTER_JUSTIFICATION, 2000);
}

void AUDIO_DISPLAY::appendBody(const char *text) {
    uint8_t destinationLength = strlen(body);
    while (*text != '\0' && destinationLength < BODY_BUFFER_LENGTH - 1) {
        body[destinationLength++] = *text++;
    }
    body[destinationLength] = '\0';
}

void AUDIO_DISPLAY::finishBodyUpdate(uint8_t format,
                                     uint16_t refreshInterval) {
    bodyRefreshMsec = refreshInterval;
    bodyFmt = format;
    scrollingRequired = !display->can_fit_body_text(body);
    if (scrollingRequired) {
        appendBody("    ");
        bodyFmt = IC_TEXT_FMT_LEFT_JUSTIFICATION;
    }

    if (IC_DISPLAY::current_page == IC_PAGE_AUDIO) {
        display->setBody(IC_PAGE_AUDIO, body, bodyFmt);
        lastUpdateBody = millis();
    }
}

void AUDIO_DISPLAY::setSymbols(uint8_t newTopSymbol,
                               uint8_t newBottomSymbol) {
    if (newTopSymbol == topSymbol && newBottomSymbol == bottomSymbol) {
        return;
    }

    topSymbol = newTopSymbol;
    bottomSymbol = newBottomSymbol;
    if (IC_DISPLAY::current_page == IC_PAGE_AUDIO) {
        display->initPage(
            IC_PAGE_AUDIO, header[0] == '\0' ? " " : header,
            headFmt, topSymbol, bottomSymbol, 1);
        isInPage = true;
        lastUpdateHeader = millis();
        lastUpdateBody = lastUpdateHeader;
    }
}

uint8_t AUDIO_DISPLAY::getCRC(const char *text) const {
    uint8_t crc = 0xFF;
    for (uint8_t index = 0; text[index] != '\0'; index++) {
        crc = static_cast<uint8_t>((crc * 33U) ^
                                   static_cast<uint8_t>(text[index]));
    }
    return crc;
}
