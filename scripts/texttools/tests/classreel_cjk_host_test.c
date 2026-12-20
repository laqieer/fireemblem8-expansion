#include "global.h"

#include <stdio.h>
#include <string.h>

#include "bmunit.h"
#include "classdisplayfont.h"
#include "fontgrp.h"
#include "hardware.h"
#include "opinfo.h"
#include "proc.h"
#include "text_utf8.h"

void ClassIntro_Init(struct OpInfoEnterProc *proc);
void ClassIntro_LoopIn(struct OpInfoEnterProc *proc);
void ClassIntro_LoopOut(struct OpInfoEnterProc *proc);
void ClassStatsDisplay_Init(struct OpInfoGaugeDrawProc *proc);
void ClassStatsDisplay_Loop(struct OpInfoGaugeDrawProc *proc);
void SetClassStatsDisplayNameX(ProcPtr proc, int unk);

extern struct ProcCmd CONST_DATA gProcScr_opinfoview[];
extern struct ProcCmd CONST_DATA gProcScr_opinfoicon[];
extern struct ProcCmd CONST_DATA gProcScr_ClassIntro_FlareFX[];

static int sFailures;
static const char *sClassName;
static struct ClassData sClassData;
static struct Font sFontState;
static int sResetTextCalls;
static int sInitTextFontCalls;
static int sLastFontPalId;
static int sLastFontChr;
static int sClearTextCalls;
static int sTextDrawStringCalls;
static int sLastTextCursorX;
static int sLastBgSyncMask;
static int sLetterProcSpawns;
static int sIconProcSpawns;
static int sFlareProcSpawns;
static int sProcBreakCalls;
static int sProcBreakNullCalls;
static int sProcBreakLetterCalls;
static int sProcBreakEnterCalls;
static int sProcGotoIconCalls;
static int sLastProcGotoLabel;
static int sLensFlareApplyOrder;
static int sResetTextOrder;
static int sInitTextFontOrder;
static int sOrderCounter;
static char sLastDrawnText[128];

static struct OpInfoViewProc sFakeLetterProcs[20];
static struct OpInfoIconProc sFakeIconProc;
static struct OpInfoFlareProc sFakeFlareProc;

struct LCDControlBuffer gLCDControlBuffer;
u16 gBG0TilemapBuffer[32 * 32];
u16 gBG1TilemapBuffer[32 * 32];
u16 gBG2TilemapBuffer[32 * 32];
u16 gBG3TilemapBuffer[32 * 32];
u16 gPaletteBuffer[0x200];
u8 gGenericBuffer[0x2000];
ProcPtr *gUnk_58;
static ProcPtr sLetterProcSlots[20];

u16 gPal_ClassIntroLetterFont[16];
u16 gPal_ClassIntroNameSprites[16];
u8 gImg_ClassIntroNameSprites[1];
u8 gImg_ClassIntroBg0[1];
u8 gTsa_ClassIntroBg0[1];
u8 gImg_ClassIntroBg1[1];
u8 gTsa_ClassIntroBg1[1];
u16 gPal_ClassIntroBg1[16];
u8 Img_ChapterIntro_LensFlare[1];
u8 Tsa_ChapterIntroLensFlare[1];
u16 Pal_ChapterIntro_LensFlare[48];
u8 Img_ClassReelFont[1];
u8 Pal_ClassReelFont[64];
u16 Pal_Text[16];

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

const struct ClassData *GetClassData(int classId)
{
    (void)classId;
    return &sClassData;
}

char *GetStringFromIndex(int index)
{
    (void)index;
    return (char *)sClassName;
}

char *GetStringFromIndexInBufferWithLimit(
    int index,
    char *buffer,
    u32 capacity)
{
    size_t len;

    (void)index;
    len = strlen(sClassName);
    if (len >= capacity)
        len = capacity - 1;
    memcpy(buffer, sClassName, len);
    buffer[len] = '\0';
    return buffer;
}

int GetStringTextLen(const char *str)
{
#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    struct TextUtf8Token token;
    const char *cursor;
    const char *next;
    int width;

    cursor = str;
    width = 0;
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
    (void)chr;
    return NULL;
}

void SetupBackgrounds(u16 *bgConfig)
{
    (void)bgConfig;
}

void SetBlendConfig(u16 effect, u8 coeffA, u8 coeffB, u8 coeffY)
{
    (void)effect;
    (void)coeffA;
    (void)coeffB;
    (void)coeffY;
}

void SetBlendTargetA(int bg0, int bg1, int bg2, int bg3, int obj)
{
    (void)bg0;
    (void)bg1;
    (void)bg2;
    (void)bg3;
    (void)obj;
}

void SetBlendTargetB(int bg0, int bg1, int bg2, int bg3, int obj)
{
    (void)bg0;
    (void)bg1;
    (void)bg2;
    (void)bg3;
    (void)obj;
}

void BG_Fill(void *dest, int b)
{
    (void)dest;
    (void)b;
}

void CopyToPaletteBuffer(const void *src, int offset, int size)
{
    int i;
    const u16 *src16;

    if (src == Pal_ChapterIntro_LensFlare)
        sLensFlareApplyOrder = ++sOrderCounter;
    src16 = (const u16 *)src;
    for (i = 0; i < size / 2; i++)
        gPaletteBuffer[(offset / 2) + i] = src16[i];
}

void Decompress(const void *src, void *dst)
{
    (void)src;
    (void)dst;
}

void Copy2dChr(const void *src, void *dst, int tileWidth, int tileHeight)
{
    (void)src;
    (void)dst;
    (void)tileWidth;
    (void)tileHeight;
}

void CallARM_FillTileRect(u16 *tilemap, const void *tsa, int tileref)
{
    (void)tilemap;
    (void)tsa;
    (void)tileref;
}

void BlitU8TileMapData(void *dst, const void *src, u8 base, u8 linebits)
{
    (void)dst;
    (void)src;
    (void)base;
    (void)linebits;
}

void InitSystemTextFont(void)
{
    CopyToPaletteBuffer(Pal_Text, 0x20 * sFontState.palid, 0x20);
}

void InitTextFont(struct Font *font, void *vramDest, int chr, int palid)
{
    (void)font;
    (void)vramDest;
    sInitTextFontCalls++;
    sInitTextFontOrder = ++sOrderCounter;
    sFontState.palid = (u8)palid;
    sLastFontChr = chr;
    sLastFontPalId = palid;
    InitSystemTextFont();
}

void ResetText(void)
{
    sResetTextCalls++;
    sResetTextOrder = ++sOrderCounter;
    InitTextFont(&sFontState, (void *)(VRAM + 0x1000), 0x80, 0);
}

void InitText(struct Text *text, int tileWidth)
{
    memset(text, 0, sizeof(*text));
    text->tile_width = (u8)tileWidth;
}

void ClearText(struct Text *text)
{
    sClearTextCalls++;
    text->x = 0;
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
    strncpy(sLastDrawnText, str, sizeof(sLastDrawnText) - 1);
    sLastDrawnText[sizeof(sLastDrawnText) - 1] = '\0';
    text->x = (u8)(text->x + GetStringTextLen(str));
}

void PutText(struct Text *text, u16 *tilemap)
{
    (void)text;
    (void)tilemap;
}

void TileMap_FillRect(u16 *tilemap, int width, int height, int fillValue)
{
    (void)tilemap;
    (void)width;
    (void)height;
    (void)fillValue;
}

void BG_EnableSyncByMask(int mask)
{
    sLastBgSyncMask = mask;
}

void PutSpriteExt(int layer, int x, int y, const u16 *object, int oam2)
{
    (void)layer;
    (void)x;
    (void)y;
    (void)object;
    (void)oam2;
}

ProcPtr Proc_Start(const struct ProcCmd *script, ProcPtr parent)
{
    if (script == gProcScr_opinfoview)
    {
        struct OpInfoViewProc *p = &sFakeLetterProcs[sLetterProcSpawns % 20];
        memset(p, 0, sizeof(*p));
        p->proc_parent = parent;
        sLetterProcSpawns++;
        return p;
    }
    if (script == gProcScr_opinfoicon)
    {
        memset(&sFakeIconProc, 0, sizeof(sFakeIconProc));
        sFakeIconProc.proc_parent = parent;
        sIconProcSpawns++;
        return &sFakeIconProc;
    }
    if (script == gProcScr_ClassIntro_FlareFX)
    {
        memset(&sFakeFlareProc, 0, sizeof(sFakeFlareProc));
        sFakeFlareProc.proc_parent = parent;
        sFlareProcSpawns++;
        return &sFakeFlareProc;
    }
    return NULL;
}

void Proc_Break(ProcPtr proc)
{
    int i;

    sProcBreakCalls++;
    if (proc == NULL)
    {
        sProcBreakNullCalls++;
        return;
    }
    for (i = 0; i < 20; i++)
    {
        if (proc == &sFakeLetterProcs[i])
        {
            sProcBreakLetterCalls++;
            return;
        }
    }
    sProcBreakEnterCalls++;
}

void Proc_Goto(ProcPtr proc, int label)
{
    if (proc == &sFakeIconProc)
    {
        sProcGotoIconCalls++;
        sLastProcGotoLabel = label;
    }
}

static void ResetHarness(const char *className)
{
    int i;

    sClassName = className;
    memset(&sClassData, 0, sizeof(sClassData));
    sClassData.nameTextId = 1;
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
    memset(gPaletteBuffer, 0x5A, sizeof(gPaletteBuffer));
    memset(sLetterProcSlots, 0, sizeof(sLetterProcSlots));
    gUnk_58 = (ProcPtr *)sLetterProcSlots;

    for (i = 0; i < 48; i++)
        Pal_ChapterIntro_LensFlare[i] = (u16)(0x1000 + i);
    for (i = 0; i < 16; i++)
        Pal_Text[i] = (u16)(0x7000 + i);

    sResetTextCalls = 0;
    sInitTextFontCalls = 0;
    sLastFontPalId = -1;
    sLastFontChr = -1;
    sClearTextCalls = 0;
    sTextDrawStringCalls = 0;
    sLastTextCursorX = -1;
    sLastBgSyncMask = 0;
    sLetterProcSpawns = 0;
    sIconProcSpawns = 0;
    sFlareProcSpawns = 0;
    sProcBreakCalls = 0;
    sProcBreakNullCalls = 0;
    sProcBreakLetterCalls = 0;
    sProcBreakEnterCalls = 0;
    sProcGotoIconCalls = 0;
    sLastProcGotoLabel = -1;
    sLensFlareApplyOrder = 0;
    sResetTextOrder = 0;
    sInitTextFontOrder = 0;
    sOrderCounter = 0;
    sLastDrawnText[0] = '\0';
}

static void TestClassReelBehavior(void)
{
    struct OpInfoEnterProc enterProc;
    struct ClassReelEnt entry;
    int frame;
    int i;

    memset(&enterProc, 0, sizeof(enterProc));
    memset(&entry, 0, sizeof(entry));
    entry.classId = 1;
    enterProc.classReelEnt = &entry;

#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    ResetHarness("\xE6\x96\xB0\xE5\x85\xB5"); /* "新兵" */
    ClassIntro_Init(&enterProc);

    CHECK(enterProc.classNameLength == 0);
    CHECK(sLetterProcSpawns == 0);
    CHECK(gLCDControlBuffer.dispcnt.bg0_on == 1);
    CHECK(sLastFontPalId == 6);
    CHECK(sLastFontChr == 0x80);
    CHECK(sResetTextOrder > 0 && sResetTextOrder < sLensFlareApplyOrder);
    CHECK(sLensFlareApplyOrder < sInitTextFontOrder);
    CHECK(sLastBgSyncMask == (BG0_SYNC_BIT | BG1_SYNC_BIT | BG2_SYNC_BIT));
    CHECK(strcmp(sLastDrawnText, "\xE6\x96\xB0\xE5\x85\xB5") == 0);
    CHECK(sLastTextCursorX == (240 - 24) / 2);

    /* BG palettes 0..2 must preserve Pal_ChapterIntro_LensFlare intact. */
    for (i = 0; i < 48; i++)
        CHECK(gPaletteBuffer[i] == (u16)(0x1000 + i));

    /* BG palette 4 (weapon ribbon) must be zeroed at Init to avoid stale-color flash. */
    for (i = 0; i < 16; i++)
        CHECK(gPaletteBuffer[0x40 + i] == 0);

    /* BG palette 6 holds Pal_Text cleanly. */
    for (i = 0; i < 16; i++)
        CHECK(gPaletteBuffer[0x60 + i] == (u16)(0x7000 + i));

    /* Adversarial: even with non-zero classNameLength, LoopIn must spawn 0 letter procs. */
    enterProc.classNameLength = 8;
    for (frame = 0; frame <= 96; frame++)
        ClassIntro_LoopIn(&enterProc);

    CHECK(sLetterProcSpawns == 0);
    CHECK(sIconProcSpawns == 1);
    CHECK(sFlareProcSpawns == 1);
    CHECK(sProcBreakEnterCalls == 1);
    for (i = 0; i < 20; i++)
        CHECK(enterProc.letterProcsPtr[i] == NULL);

    /* Adversarial: even with non-zero classNameLength and NULL letterProcsPtr[0], LoopOut
     * must NEVER call Proc_Break(NULL). */
    enterProc.classNameLength = 8;
    enterProc.timer = 0;
    sProcBreakCalls = 0;
    sProcBreakNullCalls = 0;
    sProcBreakEnterCalls = 0;
    for (frame = 0; frame <= 80; frame++)
        ClassIntro_LoopOut(&enterProc);

    CHECK(sProcBreakNullCalls == 0);
    CHECK(sProcBreakLetterCalls == 0);
    CHECK(sProcGotoIconCalls == 1 && sLastProcGotoLabel == 4);
    CHECK(sProcBreakEnterCalls == 1);

    /* Stats display screen: CJK name draws once on frame 0 and does NOT clear/redraw
     * live VRAM every subsequent frame unless SetClassStatsDisplayNameX changes X. */
    {
        struct OpInfoGaugeDrawProc gaugeProc;
        struct OpInfoClassDisplayProc displayProc;

        memset(&gaugeProc, 0, sizeof(gaugeProc));
        memset(&displayProc, 0, sizeof(displayProc));
        displayProc.classReelEnt = &entry;
        gaugeProc.proc_parent = (struct Proc *)&displayProc;
        gaugeProc.unk_30 = &displayProc;

        sClearTextCalls = 0;
        sTextDrawStringCalls = 0;
        ClassStatsDisplay_Init(&gaugeProc);
        for (frame = 0; frame < 5; frame++)
            ClassStatsDisplay_Loop(&gaugeProc);
        CHECK(sClearTextCalls == 1);
        CHECK(sTextDrawStringCalls == 1);

        SetClassStatsDisplayNameX(&gaugeProc, 100);
        ClassStatsDisplay_Loop(&gaugeProc);
        CHECK(sClearTextCalls == 1);
        CHECK(sTextDrawStringCalls == 1);

        SetClassStatsDisplayNameX(&gaugeProc, 108);
        ClassStatsDisplay_Loop(&gaugeProc);
        ClassStatsDisplay_Loop(&gaugeProc);
        CHECK(sClearTextCalls == 2);
        CHECK(sTextDrawStringCalls == 2);
    }
#else
    /* Negative control: non-CJK / English-only build keeps vanilla letter-sprite animation. */
    ResetHarness("Lord");
    ClassIntro_Init(&enterProc);

    CHECK(enterProc.classNameLength == 4);
    CHECK(sLetterProcSpawns == 1);
    CHECK(enterProc.letterProcsPtr[0] != NULL);
    CHECK(gLCDControlBuffer.dispcnt.bg0_on == 0);

    for (frame = 0; frame <= 96; frame++)
        ClassIntro_LoopIn(&enterProc);

    CHECK(sLetterProcSpawns == 4);
    for (i = 0; i < 4; i++)
        CHECK(enterProc.letterProcsPtr[i] != NULL);

    enterProc.timer = 0;
    sProcBreakNullCalls = 0;
    sProcBreakLetterCalls = 0;
    for (frame = 0; frame <= 80; frame++)
        ClassIntro_LoopOut(&enterProc);

    CHECK(sProcBreakNullCalls == 0);
    CHECK(sProcBreakLetterCalls == 4);
#endif
}

int main(void)
{
    TestClassReelBehavior();

    if (sFailures != 0)
    {
        printf("classreel_cjk_host_test: %d failure(s)\n", sFailures);
        return 1;
    }

    printf("classreel_cjk_host_test: ok\n");
    return 0;
}
