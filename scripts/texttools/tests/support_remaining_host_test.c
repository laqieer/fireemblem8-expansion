#include "global.h"

#include <stdio.h>
#include <string.h>

#include "bmunit.h"
#include "fontgrp.h"
#include "hardware.h"
#include "uisupport.h"

void DrawSupportSubScreenRemainingText(struct SubScreenProc *proc);

enum
{
    OP_STRING = 1,
    OP_NUMBER = 2
};

struct DrawEvent
{
    int kind;
    int x;
    int color;
    int number;
    const char *text;
};

static int sFailures;
static ExpansionLocaleId sLocale;
static const char *sUnitName;
static const char *sRemainingLabel;
static const char *sCountAffix;
static struct DrawEvent sEvents[16];
static int sEventCount;

struct CharacterData CONST_DATA gCharacterData[4] = {
    { .nameTextId = 1 },
    { .nameTextId = 2 },
    { .nameTextId = 3 },
    { .nameTextId = 4 },
};
char gBufPrep[0x2000];
u16 Pal_Text[16];

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

ExpansionLocaleId ExpansionLocale_GetCurrent(void)
{
    return sLocale;
}

char *GetStringFromIndex(int index)
{
    if (index == 0x5AB)
        return (char *)sRemainingLabel;
    if (index == 0x5AC)
        return (char *)sCountAffix;
    return (char *)sUnitName;
}

void InitSpriteTextFont(struct Font *font, void *vramDest, int palId)
{
    memset(font, 0, sizeof(*font));
    font->vramDest = vramDest;
    font->palid = (u8)palId;
}

void CopyToPaletteBuffer(const void *src, int offset, int size)
{
    (void)src;
    (void)offset;
    (void)size;
}

void InitSpriteText(struct Text *th)
{
    memset(th, 0, sizeof(*th));
    th->tile_width = 32;
}

void SetTextFont(struct Font *font)
{
    (void)font;
}

void SetTextFontGlyphs(int glyphSet)
{
    (void)glyphSet;
}

void SpriteText_DrawBackgroundExt(struct Text *th, u32 line)
{
    (void)th;
    (void)line;
}

int GetStringTextCenteredPos(int areaLength, const char *str)
{
    (void)areaLength;
    (void)str;
    return 4;
}

void Text_SetCursor(struct Text *th, int x)
{
    th->x = (u8)x;
}

void Text_SetColor(struct Text *th, int colorId)
{
    th->colorId = (u8)colorId;
}

void Text_InsertDrawString(struct Text *th, int x, int colorId, const char *str)
{
    th->x = (u8)x;
    th->colorId = (u8)colorId;
    if (sEventCount < 16)
    {
        sEvents[sEventCount].kind = OP_STRING;
        sEvents[sEventCount].x = x;
        sEvents[sEventCount].color = colorId;
        sEvents[sEventCount].number = -1;
        sEvents[sEventCount].text = str;
        sEventCount++;
    }
}

void Text_DrawNumberOrBlank(struct Text *th, int n)
{
    if (sEventCount < 16)
    {
        sEvents[sEventCount].kind = OP_NUMBER;
        sEvents[sEventCount].x = th->x;
        sEvents[sEventCount].color = th->colorId;
        sEvents[sEventCount].number = n;
        sEvents[sEventCount].text = NULL;
        sEventCount++;
    }
}

static void RunDraw(
    ExpansionLocaleId locale,
    const char *unitName,
    const char *label,
    const char *affix,
    int remaining)
{
    struct SubScreenProc proc;

    memset(&proc, 0, sizeof(proc));
    memset(gBufPrep, 0, sizeof(gBufPrep));
    ((struct SupportScreenUnit *)gBufPrep)[0].charId = 1;
    proc.unitIdx = 0;
    proc.remainingSupports = (u8)remaining;

    sLocale = locale;
    sUnitName = unitName;
    sRemainingLabel = label;
    sCountAffix = affix;
    sEventCount = 0;
    memset(sEvents, 0, sizeof(sEvents));

    DrawSupportSubScreenRemainingText(&proc);
}

static void AssertPrefixOrder(
    ExpansionLocaleId locale,
    const char *label,
    const char *affix,
    int remaining,
    int expectedNumberCursorX)
{
    int expectedLabelColor = (remaining == 0) ? TEXT_COLOR_SYSTEM_GRAY : TEXT_COLOR_SYSTEM_WHITE;
    int expectedNumColor = (remaining == 0) ? TEXT_COLOR_SYSTEM_GRAY : TEXT_COLOR_SYSTEM_BLUE;

    RunDraw(locale, "Amelia", label, affix, remaining);

    CHECK(sEventCount == 4);
    /* Event 1: "Remaining" label at x=48 */
    CHECK(sEvents[1].kind == OP_STRING);
    CHECK(sEvents[1].x == 48);
    CHECK(sEvents[1].color == expectedLabelColor);
    CHECK(strcmp(sEvents[1].text, label) == 0);
    /* Event 2: prefix "x" at x=96 BEFORE the number */
    CHECK(sEvents[2].kind == OP_STRING);
    CHECK(sEvents[2].x == 96);
    CHECK(sEvents[2].color == expectedLabelColor);
    CHECK(strcmp(sEvents[2].text, affix) == 0);
    /* Event 3: number AFTER prefix at CountDigits(n) * 8 + 96 */
    CHECK(sEvents[3].kind == OP_NUMBER);
    CHECK(sEvents[3].x == expectedNumberCursorX);
    CHECK(sEvents[3].color == expectedNumColor);
    CHECK(sEvents[3].number == remaining);
    CHECK(sEvents[2].x < sEvents[3].x);
}

#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
static void AssertSuffixOrder(
    ExpansionLocaleId locale,
    const char *label,
    const char *affix,
    int remaining,
    int expectedNumberCursorX,
    int expectedSuffixX)
{
    int expectedLabelColor = (remaining == 0) ? TEXT_COLOR_SYSTEM_GRAY : TEXT_COLOR_SYSTEM_WHITE;
    int expectedNumColor = (remaining == 0) ? TEXT_COLOR_SYSTEM_GRAY : TEXT_COLOR_SYSTEM_BLUE;

    RunDraw(locale, "\xE9\x98\xBF\xE6\xA2\x85\xE8\x8E\x89\xE4\xBA\x9A", label, affix, remaining);

    CHECK(sEventCount == 4);
    /* Event 1: label at x=48 */
    CHECK(sEvents[1].kind == OP_STRING);
    CHECK(sEvents[1].x == 48);
    CHECK(sEvents[1].color == expectedLabelColor);
    CHECK(strcmp(sEvents[1].text, label) == 0);
    /* Event 2: number BEFORE suffix "回" */
    CHECK(sEvents[2].kind == OP_NUMBER);
    CHECK(sEvents[2].x == expectedNumberCursorX);
    CHECK(sEvents[2].color == expectedNumColor);
    CHECK(sEvents[2].number == remaining);
    /* Event 3: suffix "回" AFTER number, within the 80px sprite box [48, 128) */
    CHECK(sEvents[3].kind == OP_STRING);
    CHECK(sEvents[3].x == expectedSuffixX);
    CHECK(sEvents[3].color == expectedLabelColor);
    CHECK(strcmp(sEvents[3].text, affix) == 0);
    CHECK(sEvents[2].x < sEvents[3].x);
    CHECK(sEvents[3].x + 9 <= 128);
}
#endif

int main(void)
{
#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    /* Simplified Chinese: "剩余对话 5回", "剩余对话 0回", "剩余对话 12回" */
    AssertSuffixOrder(EXPANSION_LOCALE_ZH_HANS, "\xE5\x89\xA9\xE4\xBD\x99\xE5\xAF\xB9\xE8\xAF\x9D", "\xE5\x9B\x9E", 5, 96, 104);
    AssertSuffixOrder(EXPANSION_LOCALE_ZH_HANS, "\xE5\x89\xA9\xE4\xBD\x99\xE5\xAF\xB9\xE8\xAF\x9D", "\xE5\x9B\x9E", 0, 96, 104);
    AssertSuffixOrder(EXPANSION_LOCALE_ZH_HANS, "\xE5\x89\xA9\xE4\xBD\x99\xE5\xAF\xB9\xE8\xAF\x9D", "\xE5\x9B\x9E", 12, 104, 112);

    /* Japanese: "残り会話数 5回", "残り会話数 0回", "残り会話数 12回" */
    AssertSuffixOrder(EXPANSION_LOCALE_JA, "\xE6\xAE\x8B\xE3\x82\x8A\xE4\xBC\x9A\xE8\xA9\xB1\xE6\x95\xB0", "\xE5\x9B\x9E", 5, 96, 104);
    AssertSuffixOrder(EXPANSION_LOCALE_JA, "\xE6\xAE\x8B\xE3\x82\x8A\xE4\xBC\x9A\xE8\xA9\xB1\xE6\x95\xB0", "\xE5\x9B\x9E", 0, 96, 104);
    AssertSuffixOrder(EXPANSION_LOCALE_JA, "\xE6\xAE\x8B\xE3\x82\x8A\xE4\xBC\x9A\xE8\xA9\xB1\xE6\x95\xB0", "\xE5\x9B\x9E", 12, 104, 112);

    /* Runtime English & EU locales in the same multi-locale ROM keep prefix "x5". */
    AssertPrefixOrder(EXPANSION_LOCALE_EN, "Remaining", "x", 5, 104);
    AssertPrefixOrder(EXPANSION_LOCALE_EN, "Remaining", "x", 0, 104);
    AssertPrefixOrder(EXPANSION_LOCALE_EN, "Remaining", "x", 12, 112);
    AssertPrefixOrder(EXPANSION_LOCALE_FR, "Reste:", "x", 5, 104);
#else
    /* Negative control: English-only build keeps vanilla "Remaining x5". */
    AssertPrefixOrder(EXPANSION_LOCALE_EN, "Remaining", "x", 5, 104);
    AssertPrefixOrder(EXPANSION_LOCALE_EN, "Remaining", "x", 0, 104);
    AssertPrefixOrder(EXPANSION_LOCALE_EN, "Remaining", "x", 12, 112);
#endif

    if (sFailures != 0)
    {
        printf("support_remaining_host_test: %d failure(s)\n", sFailures);
        return 1;
    }

    printf("support_remaining_host_test: ok\n");
    return 0;
}
