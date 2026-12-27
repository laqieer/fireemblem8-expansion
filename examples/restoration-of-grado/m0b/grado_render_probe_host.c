#include "global.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fontgrp.h"
#include "localized_font.h"
#include "scene.h"
#include "text_utf8.h"

void GetBoxDialogueSize(const char *str, int *wOut, int *hOut);
void DialogBoxGetGlyphLen(const char *str, u8 *xOut);
void GetCgTextBoxDimensions(const char *str, int *wOut, int *hOut);
extern struct TalkState *sTalkState;

enum GradoProbeSurface
{
    GRADO_SURFACE_TALK = 0,
    GRADO_SURFACE_BOX = 1,
    GRADO_SURFACE_SYSTEM = 2
};

enum GradoProbeLocale
{
    GRADO_LOCALE_EN = 0,
    GRADO_LOCALE_JA = 1,
    GRADO_LOCALE_ZH_HANS = 2
};

static u8 sAsciiSystemWidths[128];
static u8 sAsciiTalkWidths[128];
static u16 sValidPortraits[512];
static u32 sValidPortraitCount;

static u8 sActiveLocale = GRADO_LOCALE_EN;
static u8 sActiveStyle = LOCALIZED_FONT_STYLE_SYSTEM;
static int sLookupError = 0;
static u32 sCjkGlyphsRendered = 0;

static u32 ReadU16LE(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8);
}

static u32 ReadU32LE(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static int BitmapHasInk(const u8 *bitmap)
{
    u32 i;

    for (i = 0; i < LOCALIZED_FONT_BITMAP_STRIDE; i++)
    {
        if (bitmap[i] != 0)
            return 1;
    }
    return 0;
}

static int IsValidPortraitId(u16 portraitId)
{
    u32 i;

    if (portraitId == 0xFFFFu)
        return 1;
    for (i = 0; i < sValidPortraitCount; i++)
    {
        if (sValidPortraits[i] == portraitId)
            return 1;
    }
    return 0;
}

static u8 EngineLocaleId(u8 probeLocale)
{
    if (probeLocale == GRADO_LOCALE_JA)
        return EXPANSION_LOCALE_JA;
    if (probeLocale == GRADO_LOCALE_ZH_HANS)
        return EXPANSION_LOCALE_ZH_HANS;
    return EXPANSION_LOCALE_EN;
}

static u32 MeasureScalar(u32 scalar, u8 probeLocale, u8 style)
{
    struct LocalizedFontGlyph glyph;

    if (scalar == TEXT_UTF8_LEGACY_SPACE_SCALAR)
        return 6;
    if (scalar == 0x3000u)
    {
        if (probeLocale != GRADO_LOCALE_EN)
        {
            if (LocalizedFont_Lookup(EngineLocaleId(probeLocale), style, scalar, &glyph))
                return glyph.width;
        }
        return 12;
    }
    if (scalar < 0x80u)
    {
        u8 w = (style == LOCALIZED_FONT_STYLE_TALK)
            ? sAsciiTalkWidths[scalar]
            : sAsciiSystemWidths[scalar];
        if (w == 0)
        {
            sLookupError = 1;
            return 0;
        }
        return w;
    }
    if (probeLocale == GRADO_LOCALE_EN)
    {
        sLookupError = 1;
        return 0;
    }
    if (!LocalizedFont_Lookup(EngineLocaleId(probeLocale), style, scalar, &glyph))
    {
        sLookupError = 1;
        return 0;
    }
    if (glyph.width == 0 || glyph.width > 16)
    {
        sLookupError = 1;
        return 0;
    }
    if (!BitmapHasInk(glyph.bitmap))
    {
        sLookupError = 1;
        return 0;
    }
    sCjkGlyphsRendered++;
    return glyph.width;
}

const char *GetCharTextLen(const char *str, u32 *width)
{
    struct TextUtf8Token token;
    const char *next;

    next = TextUtf8_Next(str, &token);
    *width = 0;
    if (token.kind == TEXT_UTF8_TOKEN_INVALID)
    {
        sLookupError = 1;
        return next;
    }
    if (token.kind == TEXT_UTF8_TOKEN_SCALAR)
        *width = MeasureScalar(token.scalar, sActiveLocale, sActiveStyle);
    return next;
}

int GetStringTextLen(const char *str)
{
    struct TextUtf8Token token;
    const char *next;
    int width;

    width = 0;
    for (;;)
    {
        next = TextUtf8_Next(str, &token);
        if (token.kind == TEXT_UTF8_TOKEN_END)
            return width;
        if (token.kind == TEXT_UTF8_TOKEN_INVALID)
        {
            sLookupError = 1;
            return -1;
        }
        if (token.kind == TEXT_UTF8_TOKEN_CONTROL && token.control == CHFE_L_NL)
            return width;
        if (token.kind == TEXT_UTF8_TOKEN_SCALAR)
            width += (int)MeasureScalar(token.scalar, sActiveLocale, sActiveStyle);
        str = next;
    }
}

void NumberToStringAscii(int number, char *buffer)
{
    sprintf(buffer, "%d", number);
}

char *GetTacticianName(void)
{
    return "Amelia";
}

char *GetStringFromIndexInBufferWithLimit(int index, char *buffer, u32 bufferCapacity)
{
    const char *text = "";

    if (buffer == NULL || bufferCapacity == 0)
        return buffer;

    if (sActiveLocale == GRADO_LOCALE_ZH_HANS)
    {
        switch (index)
        {
        case 0x0843: text = "\xE6\x98\xAF\xE7\x9A\x84"; break;
        case 0x0844: text = "\xE4\xB8\x8D\xE8\xA6\x81"; break;
        case 0x0845: text = "\xE8\xB4\xAD\xE4\xB9\xB0"; break;
        case 0x0846: text = "\xE5\x8D\x96\xE5\x87\xBA"; break;
        case 0x0847: text = "\xE5\x90\xAC"; break;
        case 0x0848: text = "\xE9\x80\x80\xE5\x87\xBA"; break;
        default: break;
        }
    }
    else if (sActiveLocale == GRADO_LOCALE_JA)
    {
        switch (index)
        {
        case 0x0843: text = "\xE3\x81\xAF\xE3\x81\x84"; break;
        case 0x0844: text = "\xE3\x81\x84\xE3\x81\x84\xE3\x81\x88"; break;
        case 0x0845: text = "\xE8\xB2\xB7\xE3\x81\x86"; break;
        case 0x0846: text = "\xE5\xA3\xB2\xE3\x82\x8B"; break;
        case 0x0847: text = "\xE8\x81\x9E\xE3\x81\x8F"; break;
        case 0x0848: text = "\xE3\x82\x84\xE3\x82\x81\xE3\x82\x8B"; break;
        default: break;
        }
    }
    else
    {
        switch (index)
        {
        case 0x0843: text = "Yes"; break;
        case 0x0844: text = "No"; break;
        case 0x0845: text = "Buy"; break;
        case 0x0846: text = "Sell"; break;
        case 0x0847: text = "Ask"; break;
        case 0x0848: text = "Exit"; break;
        default: break;
        }
    }

    snprintf(buffer, bufferCapacity, "%s", text);
    return buffer;
}

void SetTextFontGlyphs(int glyphSet)
{
    sActiveStyle = (glyphSet == TEXT_GLYPHS_TALK)
        ? LOCALIZED_FONT_STYLE_TALK
        : LOCALIZED_FONT_STYLE_SYSTEM;
}

void Text_InsertDrawString(struct Text *text, int x, int colorId, const char *str)
{
    (void)text;
    (void)x;
    (void)colorId;
    (void)str;
}

void Text_InsertDrawNumberOrBlank(struct Text *text, int x, int colorId, int number)
{
    (void)text;
    (void)x;
    (void)colorId;
    (void)number;
}

int main(int argc, char **argv)
{
    FILE *fp;
    long fsize;
    u8 *buf;
    const u8 *cur;
    const u8 *end;
    u32 recordCount;
    u32 recIdx;
    u32 talkCount = 0;
    u32 boxCount = 0;
    u32 systemCount = 0;
    u32 facesDecoded = 0;
    u32 controlsVerified = 0;
    u32 maxMeasuredPx = 0;
    u32 origFaceMask = 0;
    int failures = 0;

    if (argc != 2)
    {
        fprintf(stderr, "usage: %s <fixture.bin>\n", argv[0]);
        return 2;
    }

    fp = fopen(argv[1], "rb");
    if (fp == NULL)
    {
        fprintf(stderr, "FAIL: cannot open fixture %s\n", argv[1]);
        return 2;
    }
    fseek(fp, 0, SEEK_END);
    fsize = ftell(fp);
    fseek(fp, 0, SEEK_SET);
    if (fsize < 264)
    {
        fclose(fp);
        fprintf(stderr, "FAIL: fixture truncated (%ld B)\n", fsize);
        return 2;
    }
    buf = (u8 *)malloc((size_t)fsize);
    if (buf == NULL || fread(buf, 1, (size_t)fsize, fp) != (size_t)fsize)
    {
        free(buf);
        fclose(fp);
        fprintf(stderr, "FAIL: fixture read error\n");
        return 2;
    }
    fclose(fp);

    cur = buf;
    end = buf + fsize;
    if (memcmp(cur, "GRMP", 4) != 0)
    {
        free(buf);
        fprintf(stderr, "FAIL: bad fixture magic\n");
        return 2;
    }
    cur += 4;
    memcpy(sAsciiSystemWidths, cur, 128);
    cur += 128;
    memcpy(sAsciiTalkWidths, cur, 128);
    cur += 128;

    sValidPortraitCount = ReadU32LE(cur);
    cur += 4;
    if (sValidPortraitCount > 512 || cur + sValidPortraitCount * 2 + 4 > end)
    {
        free(buf);
        fprintf(stderr, "FAIL: invalid portrait table header\n");
        return 2;
    }
    for (recIdx = 0; recIdx < sValidPortraitCount; recIdx++)
    {
        sValidPortraits[recIdx] = (u16)ReadU16LE(cur);
        cur += 2;
    }

    recordCount = ReadU32LE(cur);
    cur += 4;

    for (recIdx = 0; recIdx < recordCount; recIdx++)
    {
        u8 locale;
        u8 surface;
        u16 maxPx;
        u16 idLen;
        u32 payloadLen;
        char segId[128];
        const char *payload;
        const char *p;
        struct TextUtf8Token token;
        int measuredPx = 0;
        u32 segFaces = 0;

        if (cur + 10 > end)
        {
            fprintf(stderr, "FAIL: truncated record %u header\n", (unsigned)recIdx);
            failures++;
            break;
        }
        locale = cur[0];
        surface = cur[1];
        maxPx = (u16)ReadU16LE(cur + 2);
        idLen = (u16)ReadU16LE(cur + 4);
        payloadLen = ReadU32LE(cur + 6);
        cur += 10;

        if (cur + idLen + payloadLen > end || idLen >= sizeof(segId) || payloadLen == 0)
        {
            fprintf(stderr, "FAIL: invalid record %u lengths\n", (unsigned)recIdx);
            failures++;
            break;
        }
        memcpy(segId, cur, idLen);
        segId[idLen] = '\0';
        cur += idLen;
        payload = (const char *)cur;
        cur += payloadLen;

        if (payload[payloadLen - 1] != '\0')
        {
            fprintf(stderr, "FAIL: %s not NUL-terminated\n", segId);
            failures++;
            continue;
        }

        sActiveLocale = locale;
        sLookupError = 0;

        if (!TextUtf8_HasVisibleContent(payload))
        {
            fprintf(stderr, "FAIL: %s has no visible content\n", segId);
            failures++;
            continue;
        }

        /* 1. Strict token, portrait, control, and glyph-bitmap scan across entire payload. */
        p = payload;
        for (;;)
        {
            const char *next = TextUtf8_Next(p, &token);
            if (token.kind == TEXT_UTF8_TOKEN_END)
                break;
            if (token.kind == TEXT_UTF8_TOKEN_INVALID)
            {
                fprintf(stderr, "FAIL: %s contains invalid UTF-8 byte 0x%02X\n", segId, (unsigned)(u8)*p);
                failures++;
                sLookupError = 1;
                break;
            }
            if (token.kind == TEXT_UTF8_TOKEN_CONTROL)
            {
                controlsVerified++;
                if (token.control == CHFE_L_LoadFace)
                {
                    u16 pid;
                    if ((token.flags & TEXT_UTF8_TOKEN_FLAG_FACE_PAYLOAD) == 0)
                    {
                        fprintf(stderr, "FAIL: %s truncated LoadFace payload\n", segId);
                        failures++;
                        break;
                    }
                    pid = (token.argument == 0xFFFFu)
                        ? 0xFFFFu
                        : (token.argument >= 0x0100u ? (u16)(token.argument - 0x0100u) : 0xFFFEu);
                    if (!IsValidPortraitId(pid))
                    {
                        fprintf(stderr, "FAIL: %s invalid LoadFace portrait id 0x%04X (arg 0x%04X)\n",
                            segId, (unsigned)pid, (unsigned)token.argument);
                        failures++;
                        break;
                    }
                    facesDecoded++;
                    segFaces++;
                    if (pid == 108u) origFaceMask |= 1u;
                    else if (pid == 110u) origFaceMask |= 2u;
                    else if (pid == 112u) origFaceMask |= 4u;
                    else if (pid == 113u) origFaceMask |= 8u;
                }
            }
            else if (token.kind == TEXT_UTF8_TOKEN_EXTENDED_CONTROL)
            {
                controlsVerified++;
            }
            else if (token.kind == TEXT_UTF8_TOKEN_SCALAR)
            {
                if (surface == GRADO_SURFACE_BOX)
                {
                    (void)MeasureScalar(token.scalar, locale, LOCALIZED_FONT_STYLE_SYSTEM);
                    (void)MeasureScalar(token.scalar, locale, LOCALIZED_FONT_STYLE_TALK);
                }
                else if (surface == GRADO_SURFACE_TALK)
                {
                    (void)MeasureScalar(token.scalar, locale, LOCALIZED_FONT_STYLE_TALK);
                }
                else
                {
                    (void)MeasureScalar(token.scalar, locale, LOCALIZED_FONT_STYLE_SYSTEM);
                }
            }
            p = next;
        }

        if (sLookupError)
        {
            fprintf(stderr, "FAIL: %s failed native font/UTF-8 glyph resolution\n", segId);
            failures++;
            continue;
        }

        /* 2. Real engine layout measurement in src/scene.c & src/cgtext.c. */
        if (surface == GRADO_SURFACE_TALK)
        {
            const char *turnPtr = payload;
            int turnCount = 0;

            talkCount++;
            sActiveStyle = LOCALIZED_FONT_STYLE_TALK;
            for (;;)
            {
                int w;
                const char *scan;
                sTalkState->speakingFaceSlot = 0xFF;
                sTalkState->activeFaceSlot = 0xFF;
                w = GetStrTalkLen(turnPtr, FALSE);
                if (sLookupError || w <= 0 || w > (int)maxPx)
                {
                    fprintf(stderr, "FAIL: %s Talk bubble width %d exceeds bound %u (err=%d)\n",
                        segId, w, (unsigned)maxPx, sLookupError);
                    failures++;
                    break;
                }
                if (w > measuredPx)
                    measuredPx = w;
                turnCount++;

                /* Advance to the next speaker turn ([Open*] after visible text, or [BreakTalk]). */
                scan = turnPtr;
                turnPtr = NULL;
                {
                    int sawText = 0;
                    for (;;)
                    {
                        const char *nxt = TextUtf8_Next(scan, &token);
                        if (token.kind == TEXT_UTF8_TOKEN_END)
                            break;
                        if (token.kind == TEXT_UTF8_TOKEN_SCALAR)
                            sawText = 1;
                        else if (token.kind == TEXT_UTF8_TOKEN_CONTROL
                            && token.control >= CHFE_L_OpenFarLeft
                            && token.control <= CHFE_L_OpenFarFarRight
                            && sawText)
                        {
                            turnPtr = scan;
                            break;
                        }
                        else if (token.kind == TEXT_UTF8_TOKEN_EXTENDED_CONTROL
                            && token.payload == 0x04
                            && sawText)
                        {
                            turnPtr = nxt;
                            break;
                        }
                        scan = nxt;
                    }
                }
                if (turnPtr == NULL || *turnPtr == '\0')
                    break;
            }
            if (turnCount == 0)
            {
                fprintf(stderr, "FAIL: %s measured zero Talk turns\n", segId);
                failures++;
            }
        }
        else if (surface == GRADO_SURFACE_BOX)
        {
            int styleIdx;
            int maxBoxW = 0;

            boxCount++;
            for (styleIdx = 0; styleIdx < 2; styleIdx++)
            {
                int glyphSet = (styleIdx == 0) ? TEXT_GLYPHS_SYSTEM : TEXT_GLYPHS_TALK;
                const char *styleName = (styleIdx == 0) ? "System" : "Talk";
                int boxW = 0;
                int boxH = 0;
                u8 glyphLen = 0;
                int cgBoxW = 0;
                int cgBoxH = 0;

                SetTextFontGlyphs(glyphSet);
                GetBoxDialogueSize(payload, &boxW, &boxH);
                SetTextFontGlyphs(glyphSet);
                DialogBoxGetGlyphLen(payload, &glyphLen);
                SetTextFontGlyphs(glyphSet);
                GetCgTextBoxDimensions(payload, &cgBoxW, &cgBoxH);
                if (sLookupError || boxW <= 0 || boxW > (int)maxPx || boxH <= 0
                    || glyphLen == 0 || cgBoxW <= 0 || cgBoxH <= 0)
                {
                    fprintf(stderr, "FAIL: %s Box dialogue (%s) measurement failed (w=%d/%u h=%d glen=%u cg=%dx%d err=%d)\n",
                        segId, styleName, boxW, (unsigned)maxPx, boxH, (unsigned)glyphLen, cgBoxW, cgBoxH, sLookupError);
                    failures++;
                }
                if (boxW > maxBoxW)
                    maxBoxW = boxW;
            }
            measuredPx = maxBoxW;
        }
        else
        {
            int strW;

            systemCount++;
            sActiveStyle = LOCALIZED_FONT_STYLE_SYSTEM;
            strW = GetStringTextLen(payload);
            if (sLookupError || strW <= 0 || strW > (int)maxPx)
            {
                fprintf(stderr, "FAIL: %s System width %d exceeds bound %u (err=%d)\n",
                    segId, strW, (unsigned)maxPx, sLookupError);
                failures++;
            }
            measuredPx = strW;
        }

        if ((u32)measuredPx > maxMeasuredPx)
            maxMeasuredPx = (u32)measuredPx;
        (void)segFaces;
    }

    free(buf);

    if (failures != 0)
    {
        fprintf(stderr, "grado_render_probe_host: %d failure(s)\n", failures);
        return 1;
    }

    printf(
        "{\"probed_records\":%u,\"talk_records\":%u,\"box_records\":%u,"
        "\"system_records\":%u,\"faces_decoded\":%u,\"authored_original_face_mask\":%u,"
        "\"controls_verified\":%u,\"cjk_glyphs_rendered\":%u,\"max_measured_px\":%u}\n",
        (unsigned)recordCount,
        (unsigned)talkCount,
        (unsigned)boxCount,
        (unsigned)systemCount,
        (unsigned)facesDecoded,
        (unsigned)origFaceMask,
        (unsigned)controlsVerified,
        (unsigned)sCjkGlyphsRendered,
        (unsigned)maxMeasuredPx);
    return 0;
}
