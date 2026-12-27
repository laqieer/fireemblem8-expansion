#include "global.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "bmunit.h"
#include "classchg.h"
#include "classdisplayfont.h"
#include "fontgrp.h"
#include "hardware.h"
#include "scene.h"
#include "text_utf8.h"

void ClassChgSel_InitDescAndBg(struct ProcPromoSel *proc);

static int sFailures;
static struct ClassData sClassDataTable[6];
static const char *sClassNames[6];
static struct ClassDisplayFont sDummyGlyph;
static u16 sDummySprite[4] = { 1, 0, 0, 0 };

static struct Font sDefaultFont;
static struct Font sTalkFont;
static struct Font sClassChgMenuFont;
static struct Font sClassChgChoiceFont;

static int sClearTextCalls;
static int sTextDrawStringCalls;
static int sPutTextCalls;
static int sBgSyncCalls;
static int sPutSpriteExtCalls;
static int sDecompressCalls;
static int sApplyPalettesCalls;
static uintptr_t sLastDecompressTarget;
static int sLastPalOffset;
static int sLastPalSize;
static int sLastTextCursorX;
static u16 *sLastPutTextDest;
static struct Font *sLastDrawFont;
static uintptr_t sLastClearVramStart;
static uintptr_t sLastClearVramEnd;
static uintptr_t sMinGlyphWriteAddr;
static uintptr_t sMaxGlyphWriteEnd;
static int sOutOfBoundsVramWrites;
static char sLastDrawnText[128];

/* Guarded BG VRAM [0x06000000, 0x06006000) emulating real ClearText and 3-column
 * DrawGlyph writes (asm/arm.s:382-436 writes [drawDest, drawDest + 0xC0) per glyph). */
#define MOCK_BG_VRAM_SIZE 0x6000u
#define CANARY_UNUSED 0xA5u
#define CANARY_TALK   0x3Cu
#define CANARY_UI     0x5Au
#define CANARY_GUARD  0xC3u
#define GLYPH_MARK    0x77u

static u8 sMockBgVram[MOCK_BG_VRAM_SIZE];
static u8 sUiFrameVramTouched;
static u8 sTalkVramTouchedByClassName;
static u8 sClassNameVramTouched;

struct Font *gActiveFont;
struct LCDControlBuffer gLCDControlBuffer;
u16 gBG0TilemapBuffer[32 * 32];
u16 gBG1TilemapBuffer[32 * 32];
u16 gBG2TilemapBuffer[32 * 32];
u16 gBG3TilemapBuffer[32 * 32];
u8 Img_ClassReelFont[1];
u8 Pal_ClassReelFont[64];
u8 Img_ClassChangeSelectUi[1];
u16 Tsa_ClassChangeSelectUi[4];

#define BG_VRAM_TALK_OFF   0x2000u
#define BG_VRAM_TALK_LEN   0x0F00u
#define BG_VRAM_UI_OFF     0x3000u
#define BG_VRAM_UI_LEN     0x0380u
#define BG_VRAM_NAME_OFF   0x3400u
#define BG_VRAM_NAME_LEN   0x0400u
#define BG_VRAM_GUARD_OFF  0x3800u
#define BG_VRAM_GUARD_LEN  0x0800u

#define BG_VRAM_TALK_START ((uintptr_t)BG_VRAM + BG_VRAM_TALK_OFF)
#define BG_VRAM_TALK_END   (BG_VRAM_TALK_START + BG_VRAM_TALK_LEN)
#define BG_VRAM_UI_START   ((uintptr_t)BG_VRAM + BG_VRAM_UI_OFF)
#define BG_VRAM_UI_END     (BG_VRAM_UI_START + BG_VRAM_UI_LEN)
#define BG_VRAM_NAME_START ((uintptr_t)BG_VRAM + BG_VRAM_NAME_OFF)
#define BG_VRAM_NAME_END   (BG_VRAM_NAME_START + BG_VRAM_NAME_LEN)
#define BG_VRAM_SPELL_START ((uintptr_t)BG_VRAM + 0x4000u)

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

static int RangesOverlap(uintptr_t a0, uintptr_t a1, uintptr_t b0, uintptr_t b1)
{
    return a0 < b1 && b0 < a1;
}

static void InitGuardedBgVram(void)
{
    memset(sMockBgVram, CANARY_UNUSED, sizeof(sMockBgVram));
    memset(sMockBgVram + BG_VRAM_TALK_OFF, CANARY_TALK, BG_VRAM_TALK_LEN);
    memset(sMockBgVram + BG_VRAM_UI_OFF, CANARY_UI, BG_VRAM_UI_LEN);
    memset(sMockBgVram + BG_VRAM_GUARD_OFF, CANARY_GUARD, BG_VRAM_GUARD_LEN);
}

static int VerifyRegionUnchanged(u32 off, u32 len, u8 expected)
{
    u32 i;

    for (i = 0; i < len; i++)
    {
        if (sMockBgVram[off + i] != expected)
            return 0;
    }
    return 1;
}

static void WriteMockVram(uintptr_t start, uintptr_t end, u8 value, int fromTalkInit)
{
    uintptr_t vramBase = (uintptr_t)BG_VRAM;
    uintptr_t cur;

    if (RangesOverlap(start, end, BG_VRAM_UI_START, BG_VRAM_UI_END))
        sUiFrameVramTouched = 1;
    if (!fromTalkInit && RangesOverlap(start, end, BG_VRAM_TALK_START, BG_VRAM_TALK_END))
        sTalkVramTouchedByClassName = 1;

    for (cur = start; cur < end; cur++)
    {
        if (cur < vramBase || cur >= vramBase + MOCK_BG_VRAM_SIZE)
        {
            sOutOfBoundsVramWrites++;
            continue;
        }
        sMockBgVram[cur - vramBase] = value;
    }
}

static void RecordClearWrite(struct Text *text, int fromTalkInit)
{
    uintptr_t base;
    uintptr_t start;
    uintptr_t end;

    if (gActiveFont == NULL)
        return;

    base = (uintptr_t)gActiveFont->vramDest;
    start = base + (uintptr_t)(text->db_id * text->tile_width + text->chr_position) * 2u * CHR_SIZE;
    end = start + (uintptr_t)text->tile_width * 2u * CHR_SIZE;
    sLastClearVramStart = start;
    sLastClearVramEnd = end;

    if (start == BG_VRAM_NAME_START && end == BG_VRAM_NAME_END)
        sClassNameVramTouched = 1;

    WriteMockVram(start, end, fromTalkInit ? CANARY_TALK : 0u, fromTalkInit);
}

const struct ClassData *GetClassData(int classId)
{
    if (classId < 0 || classId >= 6)
        classId = 0;
    return &sClassDataTable[classId];
}

char *GetStringFromIndexInBufferWithLimit(
    int index,
    char *buffer,
    u32 capacity)
{
    const char *src = (index >= 0 && index < 6 && sClassNames[index] != NULL)
        ? sClassNames[index]
        : "";
    size_t len = strlen(src);

    if (len >= capacity)
        len = capacity - 1;
    memcpy(buffer, src, len);
    buffer[len] = '\0';
    return buffer;
}

const char *GetCharTextLen(const char *str, u32 *pWidth)
{
#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    struct TextUtf8Token token;
    const char *next;

    next = TextUtf8_Next(str, &token);
    *pWidth = 0;
    if (token.kind == TEXT_UTF8_TOKEN_SCALAR)
        *pWidth = token.scalar < 0x80 ? 7u : 12u;
    else if (token.kind == TEXT_UTF8_TOKEN_INVALID)
        *pWidth = 7u;
    return next;
#else
    if (*str == '\0')
    {
        *pWidth = 0;
        return str;
    }
    *pWidth = 7u;
    return str + 1;
#endif
}

int GetStringTextLen(const char *str)
{
    const char *cursor = str;
    int width = 0;

    while (*cursor != '\0' && *cursor != 0x01)
    {
        u32 charWidth = 0;
        const char *next = GetCharTextLen(cursor, &charWidth);

        if (next <= cursor)
            break;
        width += (int)charWidth;
        cursor = next;
    }
    return width;
}

struct ClassDisplayFont *GetClassDisplayFontInfo(char chr)
{
    if (chr == ' ')
        return NULL;
    sDummyGlyph.a = sDummySprite;
    sDummyGlyph.xBase = 1;
    sDummyGlyph.width = 9;
    sDummyGlyph.yBase = 0;
    return &sDummyGlyph;
}

void ResetTextFont(void)
{
    if (gActiveFont != NULL)
        gActiveFont->chr_counter = 0;
}

void InitTextFont(struct Font *font, void *vramDest, int chr, int palid)
{
    if (font == NULL)
        font = &sDefaultFont;
    font->vramDest = vramDest;
    font->tileref = TILEREF(chr, palid);
    font->chr_counter = 0;
    font->palid = (u16)palid;
    gActiveFont = font;
}

void SetTextFont(struct Font *font)
{
    gActiveFont = (font == NULL) ? &sDefaultFont : font;
}

void ResetText(void)
{
    InitTextFont(&sDefaultFont, (void *)(BG_VRAM + 0x1000), 0x80, 0);
}

void InitText(struct Text *text, int tileWidth)
{
    memset(text, 0, sizeof(*text));
    text->chr_position = gActiveFont->chr_counter;
    text->tile_width = (u8)tileWidth;
    gActiveFont->chr_counter += (u16)tileWidth;
    ClearText(text);
}

void ClearText(struct Text *text)
{
    sClearTextCalls++;
    text->x = 0;
    RecordClearWrite(text, 0);
}

void Text_SetColor(struct Text *text, int color)
{
    text->colorId = (u8)color;
}

void Text_SetCursor(struct Text *text, int x)
{
    text->x = (u8)x;
    sLastTextCursorX = x;
}

/* Faithfully model GetTextDrawDest + DrawGlyph (src/fontgrp.c:992-1029,
 * asm/arm.s:382-436): each glyph ignores text->tile_width and writes three
 * full tile columns [col, col + 2] = 0xC0 bytes starting at text->x / 8. */
void Text_DrawString(struct Text *text, const char *str)
{
    const char *cursor = str;
    uintptr_t base = (gActiveFont != NULL) ? (uintptr_t)gActiveFont->vramDest : 0u;

    sTextDrawStringCalls++;
    sLastDrawFont = gActiveFont;
    strncpy(sLastDrawnText, str, sizeof(sLastDrawnText) - 1);
    sLastDrawnText[sizeof(sLastDrawnText) - 1] = '\0';

    while (*cursor != '\0' && *cursor != 0x01)
    {
        u32 charWidth = 0;
        const char *next = GetCharTextLen(cursor, &charWidth);
        uintptr_t chrNum;
        uintptr_t glyphStart;
        uintptr_t glyphEnd;

        if (next <= cursor)
            break;

        if (gActiveFont != NULL)
        {
            chrNum = (uintptr_t)(text->db_id * text->tile_width + text->chr_position + (text->x / 8));
            glyphStart = base + chrNum * 2u * CHR_SIZE;
            glyphEnd = glyphStart + 3u * 2u * CHR_SIZE;
            if (sMinGlyphWriteAddr == 0u || glyphStart < sMinGlyphWriteAddr)
                sMinGlyphWriteAddr = glyphStart;
            if (glyphEnd > sMaxGlyphWriteEnd)
                sMaxGlyphWriteEnd = glyphEnd;
            WriteMockVram(glyphStart, glyphEnd, GLYPH_MARK, 0);
        }

        text->x = (u8)(text->x + charWidth);
        cursor = next;
    }
}

void PutText(struct Text *text, u16 *tilemap)
{
    int i;
    int tileref;

    sPutTextCalls++;
    sLastPutTextDest = tilemap;
    tileref = gActiveFont->tileref + (text->db_id * text->tile_width + text->chr_position) * 2;
    for (i = 0; i < text->tile_width; i++)
    {
        tilemap[i] = (u16)(tileref + i * 2);
        tilemap[i + 32] = (u16)(tileref + i * 2 + 1);
    }
}

void TileMap_FillRect(u16 *tilemap, int width, int height, int fillValue)
{
    int y;
    int x;

    for (y = 0; y < height; y++)
        for (x = 0; x < width; x++)
            tilemap[y * 32 + x] = (u16)fillValue;
}

void BG_EnableSyncByMask(int mask)
{
    (void)mask;
    sBgSyncCalls++;
}

void PutSpriteExt(int layer, int x, int y, const u16 *object, int oam2)
{
    (void)layer;
    (void)x;
    (void)y;
    (void)object;
    (void)oam2;
    sPutSpriteExtCalls++;
}

void Decompress(const void *src, void *dst)
{
    (void)src;
    sDecompressCalls++;
    sLastDecompressTarget = (uintptr_t)dst;
}

void CopyToPaletteBuffer(const void *src, int offset, int size)
{
    (void)src;
    sApplyPalettesCalls++;
    sLastPalOffset = offset;
    sLastPalSize = size;
}

/* Simulate InitTalk(0x100, 2, 0) from src/scene.c faithfully:
 * sTalkFont at VRAM+0x2000 (chr=0x100, pal=2) with two 30-tile lines
 * occupying chr_position 0..59 (VRAM 0x2000..0x2EFF, tiles 0x100..0x177). */
void InitTalk(int chr, int lines, s8 unpackBubble)
{
    int i;
    struct Text lineText;

    (void)unpackBubble;
    InitTextFont(&sTalkFont, (void *)(BG_VRAM + (chr & 0x3FF) * CHR_SIZE), chr, 2);
    for (i = 0; i < lines; i++)
    {
        memset(&lineText, 0, sizeof(lineText));
        lineText.chr_position = sTalkFont.chr_counter;
        lineText.tile_width = 30;
        sTalkFont.chr_counter += 30;
        RecordClearWrite(&lineText, 1);
    }
}

void SetInitTalkTextFont(void)
{
    SetTextFont(&sTalkFont);
}

void ClearTalkText(void)
{
}

ProcPtr StartTalkMsg(int x, int y, int msgId)
{
    (void)x;
    (void)y;
    (void)msgId;
    return NULL;
}

void SetTalkPrintColor(int color)
{
    (void)color;
}

void SetTalkFlag(int flag)
{
    (void)flag;
}

void SetTalkPrintDelay(int delay)
{
    (void)delay;
}

static void ResetCounters(void)
{
    sClearTextCalls = 0;
    sTextDrawStringCalls = 0;
    sPutTextCalls = 0;
    sBgSyncCalls = 0;
    sPutSpriteExtCalls = 0;
    sDecompressCalls = 0;
    sApplyPalettesCalls = 0;
    sLastDecompressTarget = 0;
    sLastPalOffset = -1;
    sLastPalSize = -1;
    sLastTextCursorX = -1;
    sLastPutTextDest = NULL;
    sLastDrawFont = NULL;
    sLastClearVramStart = 0;
    sLastClearVramEnd = 0;
    sMinGlyphWriteAddr = 0;
    sMaxGlyphWriteEnd = 0;
    sLastDrawnText[0] = '\0';
}

static void CheckGuardedVramIntact(void)
{
    CHECK(sOutOfBoundsVramWrites == 0);
    CHECK(sUiFrameVramTouched == 0);
    CHECK(sTalkVramTouchedByClassName == 0);
    CHECK(VerifyRegionUnchanged(BG_VRAM_TALK_OFF, BG_VRAM_TALK_LEN, CANARY_TALK));
    CHECK(VerifyRegionUnchanged(BG_VRAM_UI_OFF, BG_VRAM_UI_LEN, CANARY_UI));
    CHECK(VerifyRegionUnchanged(BG_VRAM_GUARD_OFF, BG_VRAM_GUARD_LEN, CANARY_GUARD));
}

static void TestClassChangeDisplay(void)
{
    struct ProcPromoSel proc;
    int frame;

    memset(&proc, 0, sizeof(proc));
    memset(sClassDataTable, 0, sizeof(sClassDataTable));
    memset(gBG0TilemapBuffer, 0, sizeof(gBG0TilemapBuffer));
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));

    sClassDataTable[1].nameTextId = 1;
    sClassDataTable[2].nameTextId = 2;
    sClassDataTable[3].nameTextId = 3;
    sClassDataTable[4].nameTextId = 4;
    sClassDataTable[5].nameTextId = 5;

    sClassNames[1] = "\xE9\x87\x8D\xE7\x94\xB2\xE9\xAA\x91\xE5\xA3\xAB"; /* "重甲骑士" (48px) */
    sClassNames[2] = "\xE8\xBD\xBB\xE9\xAA\x91\xE5\xA3\xAB";             /* "轻骑士"   (36px) */
    /* 11 full-width CJK chars = 132px > 128px; must truncate cleanly to 10 chars (30 bytes)
     * so DrawGlyph's 3-column write never crosses 0x060037FF into 0x06003800..0x06003FFF. */
    sClassNames[3] =
        "\xE8\xB6\x85\xE9\x95\xBF\xE8\x81\x8C\xE4\xB8\x9A"
        "\xE5\x90\x8D\xE7\xA7\xB0\xE6\xB5\x8B\xE8\xAF\x95"
        "\xE4\xB8\x80\xE4\xBA\x8C\xE4\xB8\x89";
    /* Exact 10-char CJK boundary = 120px; shifts cursorX from 4 to 3 so final glyph starts
     * at x=111 (col 13 -> writes cols 13..15 = 0x060037FF) with zero truncation. */
    sClassNames[4] =
        "\xE8\xB6\x85\xE9\x95\xBF\xE8\x81\x8C\xE4\xB8\x9A"
        "\xE5\x90\x8D\xE7\xA7\xB0\xE6\xB5\x8B\xE8\xAF\x95"
        "\xE4\xB8\x80\xE4\xBA\x8C";
    /* 19 narrow ASCII chars = 133px (7px each); char 16 starts at x=112 (col 14 -> col 16),
     * so truncation must stop at 16 chars (x=0..105 -> max col 15) even though 119 <= 128. */
    sClassNames[5] = "ABCDEFGHIJKLMNOPQRS";

    proc.jid[0] = 1;
    proc.jid[1] = 2;
    proc.jid[2] = 3;
    proc.main_select = 0;
    proc.msg_desc[0] = 100;
    proc.msg_desc[1] = 101;
    proc.msg_desc[2] = 102;

    InitGuardedBgVram();
    sOutOfBoundsVramWrites = 0;
    sUiFrameVramTouched = 0;
    sTalkVramTouchedByClassName = 0;
    sClassNameVramTouched = 0;

    InitTextFont(&sClassChgMenuFont, (void *)(BG_VRAM + 0x1000), 0x80, 5);
    InitTextFont(&sClassChgChoiceFont, (void *)(BG_VRAM + 0x1400), 160, 5);

#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    /* Step 1: ClassChgSel_InitDescAndBg initializes Talk at 0x2000..0x2EFF and draws
     * the initial class name in dedicated VRAM 0x3400..0x37FF without touching
     * Img_ClassChangeSelectUi (0x3000..0x337F), sTalkFont, or post-allocation guard bytes. */
    ResetCounters();
    ClassChgSel_InitDescAndBg(&proc);

    CHECK(gActiveFont == &sTalkFont);
    CHECK(sTalkFont.chr_counter == 60);
    CheckGuardedVramIntact();
    CHECK(sClassNameVramTouched == 1);
    CHECK(sLastDrawFont != NULL && sLastDrawFont != &sTalkFont);
    if (sLastDrawFont != NULL)
    {
        CHECK((uintptr_t)sLastDrawFont->vramDest == BG_VRAM_NAME_START);
        CHECK(sLastDrawFont->palid == 5);
    }
    CHECK(sLastClearVramStart == BG_VRAM_NAME_START);
    CHECK(sLastClearVramEnd == BG_VRAM_NAME_END);
    CHECK(sLastClearVramEnd <= BG_VRAM_SPELL_START);
    CHECK(sMinGlyphWriteAddr >= BG_VRAM_NAME_START);
    CHECK(sMaxGlyphWriteEnd <= BG_VRAM_NAME_END);
    CHECK(strcmp(sLastDrawnText, sClassNames[1]) == 0);
    CHECK(sLastTextCursorX == 4);
    CHECK(sLastPutTextDest == TILEMAP_LOCATED(gBG0TilemapBuffer, 14, 1));
    CHECK(gBG0TilemapBuffer[1 * 32 + 14] == TILEREF(0x1A0, 5));

    /* Step 2: Idle frames in LoadBattleSpritesForBranchScreen must NOT clear/redraw
     * live VRAM (prevents top class-name flicker on GBA scanout). */
    ResetCounters();
    for (frame = 0; frame < 10; frame++)
        LoadClassNameInClassReelFont(&proc);

    CHECK(sClearTextCalls == 0);
    CHECK(sTextDrawStringCalls == 0);
    CHECK(sPutTextCalls == 0);
    CHECK(sBgSyncCalls == 0);
    CHECK(gActiveFont == &sTalkFont);
    CheckGuardedVramIntact();

    /* Step 3: Opening & canceling the Change/Cancel confirm menu changes gActiveFont
     * to gFontClassChgMenu (0x1000) and then gFontClassChg (0x1400). Idle ticks and
     * subsequent class switches must stay inside 0x3400..0x37FF and preserve gActiveFont. */
    SetTextFont(&sClassChgMenuFont);
    ResetCounters();
    LoadClassNameInClassReelFont(&proc);
    CHECK(sClearTextCalls == 0);
    CHECK(sTextDrawStringCalls == 0);
    CHECK(gActiveFont == &sClassChgMenuFont);
    CheckGuardedVramIntact();

    SetTextFont(&sClassChgChoiceFont);
    proc.main_select = 1;
    ResetCounters();
    LoadClassNameInClassReelFont(&proc);

    CHECK(sClearTextCalls == 1);
    CHECK(sTextDrawStringCalls == 1);
    CHECK(sPutTextCalls == 1);
    CHECK(sBgSyncCalls == 1);
    CHECK(strcmp(sLastDrawnText, sClassNames[2]) == 0);
    CHECK(sLastClearVramStart == BG_VRAM_NAME_START);
    CHECK(sLastClearVramEnd == BG_VRAM_NAME_END);
    CHECK(sMinGlyphWriteAddr >= BG_VRAM_NAME_START);
    CHECK(sMaxGlyphWriteEnd <= BG_VRAM_NAME_END);
    CheckGuardedVramIntact();
    CHECK(gActiveFont == &sClassChgChoiceFont);

    /* Subsequent idle frames on the newly selected class again do zero VRAM writes. */
    ResetCounters();
    for (frame = 0; frame < 5; frame++)
        LoadClassNameInClassReelFont(&proc);
    CHECK(sClearTextCalls == 0);
    CHECK(sTextDrawStringCalls == 0);
    CHECK(gActiveFont == &sClassChgChoiceFont);
    CheckGuardedVramIntact();

    /* Step 4a: Oversized 11x12px CJK name clamps cursorX=0 and truncates cleanly at 10 chars
     * so DrawGlyph's 3-column per-glyph write stays strictly within [0x3400, 0x3800). */
    proc.main_select = 2;
    ResetCounters();
    LoadClassNameInClassReelFont(&proc);
    CHECK(sTextDrawStringCalls == 1);
    CHECK(sLastTextCursorX == 0);
    CHECK(strcmp(sLastDrawnText, sClassNames[4]) == 0);
    CHECK(sMinGlyphWriteAddr == BG_VRAM_NAME_START);
    CHECK(sMaxGlyphWriteEnd == BG_VRAM_NAME_END);
    CheckGuardedVramIntact();
    CHECK(gActiveFont == &sClassChgChoiceFont);

    /* Step 4b: Exact 10x12px CJK boundary shifts cursorX=3 (final glyph at x=111, col 13..15)
     * with zero truncation and zero writes past 0x060037FF. */
    proc.jid[2] = 4;
    ResetCounters();
    LoadClassNameInClassReelFont(&proc);
    CHECK(sTextDrawStringCalls == 1);
    CHECK(sLastTextCursorX == 3);
    CHECK(strcmp(sLastDrawnText, sClassNames[4]) == 0);
    CHECK(sMinGlyphWriteAddr == BG_VRAM_NAME_START);
    CHECK(sMaxGlyphWriteEnd == BG_VRAM_NAME_END);
    CheckGuardedVramIntact();

    /* Step 4c: Oversized 19x7px narrow ASCII name stops at 16 chars (x=105 -> col 13..15),
     * catching the case where x+width <= 128 but x/8 + 2 >= 16 would still overflow VRAM. */
    proc.jid[2] = 5;
    ResetCounters();
    LoadClassNameInClassReelFont(&proc);
    CHECK(sTextDrawStringCalls == 1);
    CHECK(sLastTextCursorX == 0);
    CHECK(strcmp(sLastDrawnText, "ABCDEFGHIJKLMNOP") == 0);
    CHECK(sMinGlyphWriteAddr == BG_VRAM_NAME_START);
    CHECK(sMaxGlyphWriteEnd == BG_VRAM_NAME_END);
    CheckGuardedVramIntact();

    /* Step 5: Re-entering via LoadClassReelFontPalette resets rendered cache and
     * preserves active font. */
    SetTextFont(&sTalkFont);
    ResetCounters();
    LoadClassReelFontPalette(&proc, 1);
    CHECK(proc.u46 == 48);
    CHECK(gActiveFont == &sTalkFont);
    CheckGuardedVramIntact();

    ResetCounters();
    proc.main_select = 0;
    LoadClassNameInClassReelFont(&proc);
    CHECK(sTextDrawStringCalls == 1);
    CHECK(strcmp(sLastDrawnText, sClassNames[1]) == 0);
    CHECK(sMinGlyphWriteAddr >= BG_VRAM_NAME_START);
    CHECK(sMaxGlyphWriteEnd <= BG_VRAM_NAME_END);
    CheckGuardedVramIntact();
    CHECK(gActiveFont == &sTalkFont);
#else
    /* Negative control: non-CJK / English-only build keeps vanilla OBJ class-reel
     * decompression and per-frame sprite submission. */
    sClassNames[1] = "Knight";
    ResetCounters();
    LoadClassReelFontPalette(&proc, 1);
    CHECK(sDecompressCalls == 1);
    CHECK(sLastDecompressTarget == (uintptr_t)(OBJ_VRAM0 + 0x1000));
    CHECK(sApplyPalettesCalls == 1);
    CHECK(sLastPalOffset == 0x14 * 0x20);
    CHECK(sLastPalSize == 2 * 0x20);
    CHECK(sClearTextCalls == 0);

    ResetCounters();
    LoadClassNameInClassReelFont(&proc);
    CHECK(sPutSpriteExtCalls == 6);
    CHECK(sTextDrawStringCalls == 0);
    CHECK(sUiFrameVramTouched == 0);
#endif
}

int main(void)
{
    TestClassChangeDisplay();

    if (sFailures != 0)
    {
        printf("classchg_cjk_host_test: %d failure(s)\n", sFailures);
        return 1;
    }

    printf("classchg_cjk_host_test: ok\n");
    return 0;
}
