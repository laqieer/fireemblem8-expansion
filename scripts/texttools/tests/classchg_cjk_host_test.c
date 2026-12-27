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
static struct ClassData sClassDataTable[4];
static const char *sClassNames[4];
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
static char sLastDrawnText[128];

/* Track BG VRAM tile writes in [0x06000000, 0x06006000) (768 tiles = 0x300). */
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

#define BG_VRAM_TALK_START ((uintptr_t)BG_VRAM + 0x2000u)
#define BG_VRAM_TALK_END   ((uintptr_t)BG_VRAM + 0x2F00u)
#define BG_VRAM_UI_START   ((uintptr_t)BG_VRAM + 0x3000u)
#define BG_VRAM_UI_END     ((uintptr_t)BG_VRAM + 0x3380u)
#define BG_VRAM_NAME_START ((uintptr_t)BG_VRAM + 0x3400u)
#define BG_VRAM_NAME_END   ((uintptr_t)BG_VRAM + 0x3800u)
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

static void RecordFontWrite(struct Text *text, int fromTalkInit)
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

    if (RangesOverlap(start, end, BG_VRAM_UI_START, BG_VRAM_UI_END))
        sUiFrameVramTouched = 1;
    if (!fromTalkInit && RangesOverlap(start, end, BG_VRAM_TALK_START, BG_VRAM_TALK_END))
        sTalkVramTouchedByClassName = 1;
    if (start == BG_VRAM_NAME_START && end == BG_VRAM_NAME_END)
        sClassNameVramTouched = 1;
}

const struct ClassData *GetClassData(int classId)
{
    if (classId < 0 || classId >= 4)
        classId = 0;
    return &sClassDataTable[classId];
}

char *GetStringFromIndexInBufferWithLimit(
    int index,
    char *buffer,
    u32 capacity)
{
    const char *src = (index >= 0 && index < 4 && sClassNames[index] != NULL)
        ? sClassNames[index]
        : "";
    size_t len = strlen(src);

    if (len >= capacity)
        len = capacity - 1;
    memcpy(buffer, src, len);
    buffer[len] = '\0';
    return buffer;
}

int GetStringTextLen(const char *str)
{
#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    struct TextUtf8Token token;
    const char *cursor = str;
    const char *next;
    int width = 0;

    for (;;)
    {
        next = TextUtf8_Next(cursor, &token);
        if (token.kind == TEXT_UTF8_TOKEN_END)
            return width;
        if (token.kind != TEXT_UTF8_TOKEN_SCALAR || next == cursor)
            return width;
        width += token.scalar < 0x80 ? 7 : 12;
        cursor = next;
    }
#else
    return (int)strlen(str) * 7;
#endif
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
    RecordFontWrite(text, 0);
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

void Text_DrawString(struct Text *text, const char *str)
{
    sTextDrawStringCalls++;
    sLastDrawFont = gActiveFont;
    RecordFontWrite(text, 0);
    strncpy(sLastDrawnText, str, sizeof(sLastDrawnText) - 1);
    sLastDrawnText[sizeof(sLastDrawnText) - 1] = '\0';
    text->x = (u8)(text->x + GetStringTextLen(str));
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
        RecordFontWrite(&lineText, 1);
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
    sLastDrawnText[0] = '\0';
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

    sClassNames[1] = "\xE9\x87\x8D\xE7\x94\xB2\xE9\xAA\x91\xE5\xA3\xAB"; /* "重甲骑士" (48px) */
    sClassNames[2] = "\xE8\xBD\xBB\xE9\xAA\x91\xE5\xA3\xAB";             /* "轻骑士"   (36px) */
    /* 11 full-width CJK chars = 132px > 128px, verifies cursor clamps cleanly to 0. */
    sClassNames[3] =
        "\xE8\xB6\x85\xE9\x95\xBF\xE8\x81\x8C\xE4\xB8\x9A"
        "\xE5\x90\x8D\xE7\xA7\xB0\xE6\xB5\x8B\xE8\xAF\x95"
        "\xE4\xB8\x80\xE4\xBA\x8C\xE4\xB8\x89";

    proc.jid[0] = 1;
    proc.jid[1] = 2;
    proc.jid[2] = 3;
    proc.main_select = 0;
    proc.msg_desc[0] = 100;
    proc.msg_desc[1] = 101;
    proc.msg_desc[2] = 102;

    sUiFrameVramTouched = 0;
    sTalkVramTouchedByClassName = 0;
    sClassNameVramTouched = 0;

    InitTextFont(&sClassChgMenuFont, (void *)(BG_VRAM + 0x1000), 0x80, 5);
    InitTextFont(&sClassChgChoiceFont, (void *)(BG_VRAM + 0x1400), 160, 5);

#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    /* Step 1: ClassChgSel_InitDescAndBg initializes Talk at 0x2000..0x2EFF and draws
     * the initial class name in dedicated VRAM 0x3400..0x37FF without touching
     * Img_ClassChangeSelectUi (0x3000..0x337F) or mutating sTalkFont. */
    ResetCounters();
    ClassChgSel_InitDescAndBg(&proc);

    CHECK(gActiveFont == &sTalkFont);
    CHECK(sTalkFont.chr_counter == 60);
    CHECK(sUiFrameVramTouched == 0);
    CHECK(sTalkVramTouchedByClassName == 0);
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

    /* Step 3: Opening & canceling the Change/Cancel confirm menu changes gActiveFont
     * to gFontClassChgMenu (0x1000) and then gFontClassChg (0x1400). Idle ticks and
     * subsequent class switches must stay inside 0x3400..0x37FF and preserve gActiveFont. */
    SetTextFont(&sClassChgMenuFont);
    ResetCounters();
    LoadClassNameInClassReelFont(&proc);
    CHECK(sClearTextCalls == 0);
    CHECK(sTextDrawStringCalls == 0);
    CHECK(gActiveFont == &sClassChgMenuFont);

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
    CHECK(sUiFrameVramTouched == 0);
    CHECK(sTalkVramTouchedByClassName == 0);
    CHECK(gActiveFont == &sClassChgChoiceFont);

    /* Subsequent idle frames on the newly selected class again do zero VRAM writes. */
    ResetCounters();
    for (frame = 0; frame < 5; frame++)
        LoadClassNameInClassReelFont(&proc);
    CHECK(sClearTextCalls == 0);
    CHECK(sTextDrawStringCalls == 0);
    CHECK(gActiveFont == &sClassChgChoiceFont);

    /* Step 4: Wide class name clamps cursorX to 0 rather than shifting negative. */
    proc.main_select = 2;
    ResetCounters();
    LoadClassNameInClassReelFont(&proc);
    CHECK(sTextDrawStringCalls == 1);
    CHECK(sLastTextCursorX == 0);
    CHECK(sUiFrameVramTouched == 0);
    CHECK(sTalkVramTouchedByClassName == 0);
    CHECK(gActiveFont == &sClassChgChoiceFont);

    /* Step 5: Re-entering via LoadClassReelFontPalette resets rendered cache and
     * preserves active font. */
    SetTextFont(&sTalkFont);
    ResetCounters();
    LoadClassReelFontPalette(&proc, 1);
    CHECK(proc.u46 == 48);
    CHECK(gActiveFont == &sTalkFont);
    CHECK(sUiFrameVramTouched == 0);
    CHECK(sTalkVramTouchedByClassName == 0);

    ResetCounters();
    proc.main_select = 0;
    LoadClassNameInClassReelFont(&proc);
    CHECK(sTextDrawStringCalls == 1);
    CHECK(strcmp(sLastDrawnText, sClassNames[1]) == 0);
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
