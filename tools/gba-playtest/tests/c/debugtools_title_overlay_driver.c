/*
 * Issue #584 regression host driver for:
 *  - Finding 1: NOLOAD EWRAM_OVERLAY(debugtools) sDebugToolsTitleOverlay
 *    clobbered with 0xAA (modeling ewram_overlay_banim gEkrLvupPostStatus
 *    across Title Screen returns) must never block DebugToolsTitle_EnterOverlay
 *    or corrupt gLCDControlBuffer/PAL_BG on exit; entry/exit are gated strictly
 *    by the freshly allocated DebugToolsDisplayOwnerProc::titleOverlayActive.
 *  - Finding 2: Natural-intro Title Screen (mode == 1, StartTitleScreen_FlagTrue)
 *    holds live Dragon Foreground in VRAM+0x6800 while gBG0TilemapBuffer retains
 *    stale intro TSA (0x2080). Opening and closing Debug-Tools must preserve
 *    VRAM+0x6800 byte-for-byte, sync authoritative VRAM into display backup,
 *    and report restorationMismatchMask == 0.
 *  - Finding 3: Real Menu_OnIdle (src/uimenu.c) must suppress
 *    DisplayFrozenUiHand when MENU_STATE_FROZEN | MENU_STATE_NOCURSOR are both
 *    set (Title Screen R/L page transitions) while still drawing when
 *    MENU_STATE_NOCURSOR is clear.
 *
 * Compiles real src/titlescreen.c (via #include so the static
 * sDebugToolsTitleOverlay can be explicitly poisoned with 0xAA without
 * altering production visibility), real src/debugtools_diagnostics.c, and
 * real src/uimenu.c (with -ffunction-sections -fdata-sections -Wl,--gc-sections).
 */
#define _GNU_SOURCE

#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

#include "global.h"
#undef CONST_DATA
#define CONST_DATA

#define gProcScr_TitleScreen sUnusedRealTitleScreenScript
#include "titlescreen.c"
#undef gProcScr_TitleScreen

struct ProcCmd gProcScr_TitleScreen[] = {{0}};

#include "bmmap.h"
#include "bmunit.h"
#include "ekrbattle.h"
#include "event.h"
#include "mapanim.h"
#include "player_interface.h"
#include "playerphase.h"
#include "prepscreen.h"
#include "rng.h"

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_TITLE_OVERLAY_HOST_TEST: FAIL: %s\n", msg); \
            exit(1); \
        } \
    } while (0)

struct PlaySt gPlaySt = {0};
struct BmSt gBmSt = {0};
struct Vec2 gBmMapSize = {8, 8};
struct LCDControlBuffer gLCDControlBuffer = {0};
u16 gPaletteBuffer[0x200] = {0};
u16 gBG0TilemapBuffer[32 * 32] = {0};
u16 gBG1TilemapBuffer[32 * 32] = {0};
u16 gBG2TilemapBuffer[32 * 32] = {0};
u16 gBG3TilemapBuffer[32 * 32] = {0};
struct DebugToolsProbe gDebugToolsProbe = {0};
u8 gGenericBuffer[0x2000] = {0};

static struct KeyStatusBuffer sKeyStatus = {0};
struct KeyStatusBuffer* gKeyStatusPtr = &sKeyStatus;

static u8 sMapUnits[8][8];
static u8* sMapUnitRows[8];
u8** gBmMapUnit = sMapUnitRows;

static struct Font sInitialFont = {0};
struct Font* gActiveFont = &sInitialFont;

struct ProcCmd gProc_BMapMain[] = {{0}};
struct ProcCmd gProcScr_PlayerPhase[] = {{0}};
struct ProcCmd gProc_ekrBattle[] = {{0}};
struct ProcCmd ProcScr_BattleEventEngine[] = {{0}};
struct ProcCmd ProcScr_StdEventEngine[] = {{0}};
struct ProcCmd ProcScr_MapAnimBattle[] = {{0}};
struct ProcCmd ProcScr_MapAnimEventBattle[] = {{0}};
struct ProcCmd gProcScr_SALLYCURSOR[] = {{0}};
struct ProcCmd gProcScr_UnitDisplay_MinimugBox[] = {{0}};
struct ProcCmd gProcScr_UnitDisplay_Burst[] = {{0}};
struct ProcCmd gProcScr_TerrainDisplay[] = {{0}};
struct ProcCmd gProcScr_GoalDisplay[] = {{0}};
struct ProcCmd gProcScr_PrepMap_MenuButtonDisplay[] = {{0}};
struct ProcCmd ProcScr_AtMenu[] = {{0}};
struct ProcCmd ProcScr_PrepMenu[] = {{0}};
struct ProcCmd gProcScr_DebugToolsMenuTransition[] = {{0}};
void DebugToolsPrep_EnterAtMenuOverlay(u8* savedBgPrios, u8* savedBg2On)
{
    (void)savedBgPrios;
    (void)savedBg2On;
}
void DebugToolsPrep_ExitAtMenuOverlay(u8 savedBgPrios, u8 savedBg2On)
{
    (void)savedBgPrios;
    (void)savedBg2On;
}
void DebugTools_RestorePrepMenuScreen(void) {}
struct ProcCmd ProcScr_CamMove[] = {{0}};

static struct Proc sTitleProc;
static struct Proc sMapProc;
static struct Proc sPlayerPhaseProc;
static struct Proc sOwnerProc;
static struct Proc sScratchProc;
static ProcFunc sOwnerEndCb;
static int sTitleActive;
static int sMapActive;
static int sPlayerPhaseActive;
static int sLoadUiFrameCalls;
static unsigned sLastUiFrameOffset;
static int sLastUiFramePal;
static int sInitTextFontCalls;
static void* sLastInitFontVram;
static int sDisplayFrozenUiHandCalls;
static int sDisplayUiHandCalls;
static int sSyncMasks;
static int sPaletteSyncCalls;

static void MapGbaVram(void) __attribute__((constructor));

static void MapGbaVram(void)
{
    void* mapped = mmap(
        (void*)VRAM,
        VRAM_SIZE,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED,
        -1,
        0);

    if (mapped != (void*)VRAM)
        abort();
}

void CpuFastSet(const void* src, void* dest, u32 config)
{
    u32 count = config & 0x1FFFFFu;
    u32* d = (u32*)dest;
    u32 i;

    if (config & 0x01000000u)
    {
        u32 value = *(const u32*)src;

        for (i = 0; i < count; ++i)
            d[i] = value;
    }
    else
    {
        memcpy(dest, src, count * sizeof(u32));
    }
}

static struct BgCnt* BgCntFor(int bg)
{
    switch (bg & 3)
    {
    case 0: return &gLCDControlBuffer.bg0cnt;
    case 1: return &gLCDControlBuffer.bg1cnt;
    case 2: return &gLCDControlBuffer.bg2cnt;
    default: return &gLCDControlBuffer.bg3cnt;
    }
}

void SetBackgroundTileDataOffset(int bg, int offset)
{
    BgCntFor(bg)->charBaseBlock = (unsigned)(offset >> 14) & 3u;
}

void SetBackgroundMapDataOffset(int bg, int offset)
{
    BgCntFor(bg)->screenBaseBlock = (unsigned)(offset >> 11) & 31u;
}

void SetBackgroundScreenSize(int bg, int size)
{
    BgCntFor(bg)->screenSize = (unsigned)size & 3u;
}

void BG_SetColorBpp(int bg, int bpp)
{
    BgCntFor(bg)->colorMode = bpp == 8 ? 1u : 0u;
}

void BG_SetPosition(u16 bg, u16 x, u16 y)
{
    gLCDControlBuffer.bgoffset[bg & 3].x = x;
    gLCDControlBuffer.bgoffset[bg & 3].y = y;
}

u16* BG_GetMapBuffer(int bg)
{
    switch (bg & 3)
    {
    case 0: return gBG0TilemapBuffer;
    case 1: return gBG1TilemapBuffer;
    case 2: return gBG2TilemapBuffer;
    default: return gBG3TilemapBuffer;
    }
}

void ClearBg0Bg1(void)
{
    memset(gBG0TilemapBuffer, 0, sizeof(gBG0TilemapBuffer));
    memset(gBG1TilemapBuffer, 0, sizeof(gBG1TilemapBuffer));
}

void LoadUiFrameGraphicsTo(unsigned vramOffset, int palId)
{
    sLoadUiFrameCalls++;
    sLastUiFrameOffset = vramOffset;
    sLastUiFramePal = palId;
}

void InitTextFont(struct Font* font, void* vramDest, int chr, int palId)
{
    sInitTextFontCalls++;
    sLastInitFontVram = vramDest;
    memset(font, 0, sizeof(*font));
    font->vramDest = vramDest;
    font->tileref = TILEREF(chr, palId);
    font->chr_counter = 0;
    gActiveFont = font;
}

void SetBlendTargetB(int bg0, int bg1, int bg2, int bg3, int obj)
{
    gLCDControlBuffer.bldcnt.target2_bg0_on = bg0 != 0;
    gLCDControlBuffer.bldcnt.target2_bg1_on = bg1 != 0;
    gLCDControlBuffer.bldcnt.target2_bg2_on = bg2 != 0;
    gLCDControlBuffer.bldcnt.target2_bg3_on = bg3 != 0;
    gLCDControlBuffer.bldcnt.target2_obj_on = obj != 0;
}

void EnablePaletteSync(void) { sPaletteSyncCalls++; }
void BG_EnableSyncByMask(int mask) { sSyncMasks |= mask; }
void LockGame(void) { gBmSt.lock++; }
void UnlockGame(void) { gBmSt.lock--; }
void StartPlayerPhaseSideWindows(void) {}
void EndPlayerPhaseSideWindows(void) {}
void DebugToolsActions_ForceCleanup(void) {}
void DebugTools_CleanupFaceViewer(void) {}
void DebugToolsDiagnostics_OnSessionRestored(void) {}
int DebugTools_IsHubActive(void) { return 1; }
int DebugTools_IsTargetLaunchPending(void) { return 0; }
int DebugTools_IsChapterVictoryPending(void) { return 0; }
int DebugTools_GetRegisteredCount(void) { return 10; }
int DebugTools_GetLogCount(void) { return 0; }
u32 DebugTools_GetAssertFailureCount(void) { return 0; }
u32 DebugTools_GetLastAssertCode(void) { return 0; }
enum DebugToolsResult DebugTools_OpenHub(void) { return DEBUGTOOLS_ERR_ALREADY_ACTIVE; }
u32 GetGameClock(void) { return 100; }
int CountProcs(const struct ProcCmd* script) { (void)script; return 5; }
bool8 DoesBMXFADEExist(void) { return FALSE; }
struct Unit* GetUnit(int id) { (void)id; return NULL; }
int GetUnitCurrentHp(struct Unit* u) { (void)u; return 0; }
int GetUnitMaxHp(struct Unit* u) { (void)u; return 0; }
void StoreRNState(u16* seeds) { seeds[0] = 1; seeds[1] = 2; seeds[2] = 3; }

void InitText(struct Text* t, int w) { (void)t; (void)w; }
void ClearText(struct Text* t) { (void)t; }
void Text_SetColor(struct Text* t, int c) { (void)t; (void)c; }
void Text_DrawString(struct Text* t, const char* s) { (void)t; (void)s; }
void PutText(struct Text* t, u16* dst) { (void)t; (void)dst; }

void DisplayFrozenUiHand(int x, int y)
{
    (void)x;
    (void)y;
    sDisplayFrozenUiHandCalls++;
}

void DisplayUiHand(int x, int y)
{
    (void)x;
    (void)y;
    sDisplayUiHandCalls++;
}

void m4aSongNumStart(u16 songId) { (void)songId; }
void EndFaceById(int slot) { (void)slot; }
void StartHelpBox(int x, int y, int msgId) { (void)x; (void)y; (void)msgId; }
void CloseHelpBox(void) {}
void LoadHelpBoxGfx(void* dest, int pal) { (void)dest; (void)pal; }
int GetUiHandPrevDisplayX(void) { return 0; }
int GetUiHandPrevDisplayY(void) { return 0; }
void DrawUiFrame(u16* tm, int x, int y, int w, int h, int tileref, int style)
{
    (void)tm; (void)x; (void)y; (void)w; (void)h; (void)tileref; (void)style;
}
void ClearUiFrame(u16* tm, int x, int y, int w, int h)
{
    (void)tm; (void)x; (void)y; (void)w; (void)h;
}
void DrawUiItemHoverExt(int bg, int tileref, int x, int y, int w)
{
    (void)bg; (void)tileref; (void)x; (void)y; (void)w;
}
void ClearUiItemHoverExt(int bg, int tileref, int x, int y, int w)
{
    (void)bg; (void)tileref; (void)x; (void)y; (void)w;
}
void StartGreenText(ProcPtr proc) { (void)proc; }
void EndGreenText(void) {}
char* GetStringFromIndex(int index) { (void)index; return ""; }
void BG_Fill(void* dest, int value) { (void)dest; (void)value; }
void Proc_GotoScript(ProcPtr proc, const struct ProcCmd* script) { (void)proc; (void)script; }
void Proc_ForEach(const struct ProcCmd* script, ProcFunc func) { (void)script; (void)func; }
void SetTextFont(struct Font* font) { gActiveFont = font; }
void ResetTextFont(void) {}
void InitSystemTextFont(void) {}

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    if (sOwnerProc.proc_script == script) return &sOwnerProc;
    if (sScratchProc.proc_script == script) return &sScratchProc;
    if (script == gProcScr_TitleScreen) return sTitleActive ? &sTitleProc : NULL;
    if (script == gProc_BMapMain) return sMapActive ? &sMapProc : NULL;
    if (script == gProcScr_PlayerPhase) return sPlayerPhaseActive ? &sPlayerPhaseProc : NULL;
    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd* script, ProcPtr parent)
{
    struct Proc* slot = parent == &sOwnerProc ? &sScratchProc : &sOwnerProc;

    /* Deliberately poison payload bytes with 0xA5 (modeling reused Proc slots)
     * before zeroing only PROC_HEADER so BeginSession must initialize every
     * field explicitly (including titleOverlayActive). */
    memset(slot, 0xA5, sizeof(*slot));
    memset(slot, 0, offsetof(struct Proc, x));
    slot->proc_script = script;
    slot->proc_parent = parent;
    return slot;
}

ProcPtr Proc_StartBlocking(const struct ProcCmd* script, ProcPtr parent)
{
    return Proc_Start(script, parent);
}

void Proc_SetEndCb(ProcPtr proc, ProcFunc func)
{
    if (proc == &sOwnerProc)
        sOwnerEndCb = func;
}

void Proc_End(ProcPtr proc)
{
    if (proc == &sOwnerProc)
    {
        sScratchProc.proc_script = NULL;
        if (sOwnerEndCb != NULL)
        {
            ProcFunc cb = sOwnerEndCb;
            sOwnerEndCb = NULL;
            cb(proc);
        }
        sOwnerProc.proc_script = NULL;
    }
}

void Proc_EndEach(const struct ProcCmd* script) { (void)script; }

int main(void)
{
    struct LCDControlBuffer expectedLcd;
    u16 expectedPal0[16];
    u16 expectedPal1[16];
    u16* vramBg0 = (u16*)(VRAM + 0x6800);
    u16* vramBg1 = (u16*)(VRAM + 0x7000);
    int i;

    for (i = 0; i < 8; ++i)
        sMapUnitRows[i] = sMapUnits[i];

    /* === Finding 1 + Finding 2: poisoned NOLOAD sDebugToolsTitleOverlay (0xAA)
     *     AND mode == 1 unskipped Title Screen Dragon Foreground divergence === */
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
    memset(gPaletteBuffer, 0, sizeof(gPaletteBuffer));
    memset(&gDebugToolsDiagnosticsProbe, 0, sizeof(gDebugToolsDiagnosticsProbe));
    memset(&sInitialFont, 0, sizeof(sInitialFont));
    sInitialFont.tileref = 0x80;
    sInitialFont.chr_counter = 11;
    gActiveFont = &sInitialFont;

    /* Set realistic Title_IDLE LCD/palette state. */
    SetBackgroundTileDataOffset(0, 0x0000);
    SetBackgroundMapDataOffset(0, 0x6800);
    SetBackgroundTileDataOffset(1, 0x0000);
    SetBackgroundMapDataOffset(1, 0x7000);
    SetBackgroundTileDataOffset(2, 0x8000);
    SetBackgroundMapDataOffset(2, 0xB000);
    SetBackgroundTileDataOffset(3, 0xC000);
    SetBackgroundMapDataOffset(3, 0x7800);
    gLCDControlBuffer.bg0cnt.priority = 0;
    gLCDControlBuffer.bg1cnt.priority = 1;
    gLCDControlBuffer.bg2cnt.priority = 2;
    gLCDControlBuffer.bg3cnt.priority = 3;
    gLCDControlBuffer.dispcnt.bg0_on = 1;
    gLCDControlBuffer.dispcnt.bg1_on = 1;
    gLCDControlBuffer.dispcnt.bg2_on = 0;
    gLCDControlBuffer.dispcnt.bg3_on = 0;
    gLCDControlBuffer.dispcnt.obj_on = 1;
    SetBlendTargetB(1, 1, 0, 0, 0);
    for (i = 0; i < 16; ++i)
    {
        PAL_BG(BGPAL_TEXT_DEFAULT)[i] = (u16)(0x1200 + i);
        PAL_BG(BGPAL_WINDOW_FRAME)[i] = (u16)(0x5600 + i);
    }
    expectedLcd = gLCDControlBuffer;
    memcpy(expectedPal0, PAL_BG(BGPAL_TEXT_DEFAULT), sizeof(expectedPal0));
    memcpy(expectedPal1, PAL_BG(BGPAL_WINDOW_FRAME), sizeof(expectedPal1));

    /* Live VRAM+0x6800 holds Dragon Foreground (0xF280+i) and VRAM+0x7000
     * holds Main Background (0xE000+i), while gBG0TilemapBuffer holds STALE
     * mode==1 intro-effect TSA (0x2080+i). */
    for (i = 0; i < 32 * 32; ++i)
    {
        vramBg0[i] = (u16)(0xF280 + (i & 0xFF));
        vramBg1[i] = (u16)(0xE000 + (i & 0xFF));
        gBG0TilemapBuffer[i] = (u16)(0x2080 + (i & 0xFF));
        gBG1TilemapBuffer[i] = (u16)(0xE000 + (i & 0xFF));
    }

    /* Finding 1: explicitly clobber the entire NOLOAD overlay struct with 0xAA
     * (simulating ewram_overlay_banim gEkrLvupPostStatus after battle level-up). */
    memset(&sDebugToolsTitleOverlay, 0xAA, sizeof(sDebugToolsTitleOverlay));

    sTitleActive = 1;
    sMapActive = 0;
    sPlayerPhaseActive = 0;
    sLoadUiFrameCalls = 0;
    sInitTextFontCalls = 0;
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_TITLE);
    CHECK(DebugToolsDiagnostics_BeginSession() == DEBUGTOOLS_OK,
          "Title session must begin cleanly even when sDebugToolsTitleOverlay was 0xAA");
    CHECK(sLoadUiFrameCalls == 1 && sLastUiFrameOffset == 0x8000
          && sLastUiFramePal == BGPAL_WINDOW_FRAME,
          "DebugToolsTitle_EnterOverlay must load UI frame despite prior 0xAA overlay bytes");
    CHECK(sInitTextFontCalls == 1 && sLastInitFontVram == (void*)(VRAM + 0x9000),
          "DebugToolsTitle_EnterOverlay must init isolated text font despite 0xAA bytes");
    CHECK(gLCDControlBuffer.bg0cnt.charBaseBlock == 2
          && gLCDControlBuffer.bg0cnt.screenBaseBlock == (0xE800 >> 11)
          && gLCDControlBuffer.bg1cnt.screenBaseBlock == (0xF000 >> 11)
          && gLCDControlBuffer.bg2cnt.screenBaseBlock == (0x6800 >> 11)
          && gLCDControlBuffer.bg3cnt.screenBaseBlock == (0x7000 >> 11)
          && gLCDControlBuffer.dispcnt.bg2_on == 1
          && gLCDControlBuffer.dispcnt.bg3_on == 1,
          "Title overlay must host menu on BG0/BG1 upper VRAM and Title layers on BG2/BG3");

    /* Finding 2: live VRAM+0x6800 (Dragon Foreground) must remain 100% untouched! */
    for (i = 0; i < 32 * 32; ++i)
    {
        CHECK(vramBg0[i] == (u16)(0xF280 + (i & 0xFF)),
              "EnterOverlay must NEVER overwrite live VRAM+0x6800 Dragon Foreground with stale EWRAM");
        CHECK(vramBg1[i] == (u16)(0xE000 + (i & 0xFF)),
              "EnterOverlay must NEVER overwrite live VRAM+0x7000 Main Background");
    }

    /* Simulate menu drawing into BG0/BG1 and clobbering palettes. */
    memset(gBG0TilemapBuffer, 0x33, sizeof(gBG0TilemapBuffer));
    memset(gBG1TilemapBuffer, 0x44, sizeof(gBG1TilemapBuffer));
    memset(PAL_BG(BGPAL_TEXT_DEFAULT), 0x77, sizeof(expectedPal0));
    memset(PAL_BG(BGPAL_WINDOW_FRAME), 0x88, sizeof(expectedPal1));

    DebugToolsDiagnostics_EndSession(0);

    CHECK(memcmp(&gLCDControlBuffer, &expectedLcd, sizeof(expectedLcd)) == 0,
          "Title exit must restore gLCDControlBuffer byte-for-byte");
    CHECK(memcmp(PAL_BG(BGPAL_TEXT_DEFAULT), expectedPal0, sizeof(expectedPal0)) == 0
          && memcmp(PAL_BG(BGPAL_WINDOW_FRAME), expectedPal1, sizeof(expectedPal1)) == 0,
          "Title exit must restore PAL_BG(0..1) byte-for-byte");
    CHECK(gDebugToolsDiagnosticsProbe.restorationMismatchMask == 0,
          "Title restoration must report zero mismatch mask");
    for (i = 0; i < 32 * 32; ++i)
    {
        CHECK(vramBg0[i] == (u16)(0xF280 + (i & 0xFF)),
              "Title exit must preserve live VRAM+0x6800 Dragon Foreground");
        CHECK(gBG0TilemapBuffer[i] == (u16)(0xF280 + (i & 0xFF)),
              "Title exit must restore authoritative Dragon Foreground into gBG0TilemapBuffer");
        CHECK(gBG1TilemapBuffer[i] == (u16)(0xE000 + (i & 0xFF)),
              "Title exit must restore authoritative Main Background into gBG1TilemapBuffer");
    }

    /* === Finding 1 negative control: poisoned sDebugToolsTitleOverlay (0xAA)
     *     during a non-Title (Map) session must NEVER invoke ExitOverlay === */
    memset(&sDebugToolsTitleOverlay, 0xAA, sizeof(sDebugToolsTitleOverlay));
    sTitleActive = 0;
    sMapActive = 1;
    sPlayerPhaseActive = 1;
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_MAP);
    CHECK(DebugToolsDiagnostics_BeginSession() == DEBUGTOOLS_OK,
          "Map session must begin cleanly");
    DebugToolsDiagnostics_EndSession(0);
    CHECK(memcmp(&gLCDControlBuffer, &expectedLcd, sizeof(expectedLcd)) == 0,
          "Map exit with 0xAA overlay must never copy banim garbage into gLCDControlBuffer");
    CHECK(memcmp(PAL_BG(BGPAL_TEXT_DEFAULT), expectedPal0, sizeof(expectedPal0)) == 0
          && memcmp(PAL_BG(BGPAL_WINDOW_FRAME), expectedPal1, sizeof(expectedPal1)) == 0,
          "Map exit with 0xAA overlay must never copy banim garbage into PAL_BG(0..1)");

    /* === Finding 3: real src/uimenu.c Menu_OnIdle honors MENU_STATE_NOCURSOR
     *     inside its MENU_STATE_FROZEN branch === */
    {
        struct MenuDef dummyDef;
        struct MenuProc menu;
        struct MenuItemProc item0;

        memset(&dummyDef, 0, sizeof(dummyDef));
        memset(&menu, 0, sizeof(menu));
        memset(&item0, 0, sizeof(item0));
        menu.def = &dummyDef;
        menu.menuItems[0] = &item0;
        menu.itemCount = 1;
        menu.itemCurrent = 0;
        item0.xTile = 2;
        item0.yTile = 3;

        sDisplayFrozenUiHandCalls = 0;
        menu.state = MENU_STATE_FROZEN | MENU_STATE_NOCURSOR;
        Menu_OnIdle(&menu);
        CHECK(sDisplayFrozenUiHandCalls == 0,
              "real Menu_OnIdle must NOT call DisplayFrozenUiHand when MENU_STATE_NOCURSOR is set");

        menu.state = MENU_STATE_FROZEN;
        Menu_OnIdle(&menu);
        CHECK(sDisplayFrozenUiHandCalls == 1,
              "real Menu_OnIdle must still call DisplayFrozenUiHand when MENU_STATE_NOCURSOR is clear");
    }

    printf("DEBUGTOOLS_TITLE_OVERLAY_HOST_TEST: PASS\n");
    return 0;
}
