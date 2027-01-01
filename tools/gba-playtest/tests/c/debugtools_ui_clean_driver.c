/*
 * Issue #584 -- host-executed behavioral regression driver for Debug-Tools
 * UI cleanliness across Title, Prep, and Map:
 *
 *  1. Status header draws into its dedicated y=0..1 banner bar strictly above
 *     menu->rect.y (top border at y=2) and Item 0 (y=3..4):
 *     header_bottom_tile (1) < item0_top_tile (3), with zero BG0 overlap.
 *  2. Every hub page (Page 1, Page 2, Page 3 with contributors, State
 *     Diagnostics, Engine Diagnostics) satisfies rect.y + rect.h <= 20
 *     (strict 20-tile GBA screen fit) and reaches all 10 built-in IDs 1..10
 *     via bidirectional R/L pagination.
 *  3. Diagnostics State/Engine multi-field formatting resolves each localized
 *     token independently without static-buffer aliasing.
 *  4. Every ordinary DebugTools_OpenHub() begins the display-owner session,
 *     and every menu transition calls DebugToolsDiagnostics_ClearOwnedSurface
 *     before rewinding chr_counter and opening the next menu (leaving zero
 *     stale BG0/BG1 tiles below smaller submenus).
 *  5. Weather submenu onIdle never invokes DebugMenu_WeatherIdle on idle
 *     frames (zero VRAM ClearText flicker) and delegates cleanly on
 *     DPAD_LEFT / DPAD_RIGHT.
 */
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "global.h"
#include "bm.h"
#include "bmdebug.h"
#include "bmmap.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "ekrbattle.h"
#include "event.h"
#include "expansion_debugtools.h"
#include "expansion_locale.h"
#include "expansion_msg_ids.h"
#include "fontgrp.h"
#include "hardware.h"
#include "mapanim.h"
#include "player_interface.h"
#include "playerphase.h"
#include "prepscreen.h"
#include "proc.h"
#include "rng.h"
#include "uimenu.h"
#include "uiutils.h"
#include "debugtools_internal.h"

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_UI_CLEAN_HOST_TEST: FAIL: %s\n", msg); \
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

static struct KeyStatusBuffer sKeyStatus = {0};
struct KeyStatusBuffer* CONST_DATA gKeyStatusPtr = &sKeyStatus;

static u8 sMapUnits[8][8];
static u8* sMapUnitRows[8];
u8** gBmMapUnit = sMapUnitRows;

static struct CharacterData sCharacter = {0};
static struct ClassData sClass = {0};
static struct Unit sUnit = {0};

static struct Font sFont = {0};
struct Font* gActiveFont = &sFont;

struct ProcCmd CONST_DATA gProc_BMapMain[] = {{0}};
struct ProcCmd gProcScr_PlayerPhase[] = {{0}};
struct ProcCmd CONST_DATA gProc_ekrBattle[] = {{0}};
struct ProcCmd CONST_DATA ProcScr_BattleEventEngine[] = {{0}};
struct ProcCmd CONST_DATA ProcScr_StdEventEngine[] = {{0}};
struct ProcCmd CONST_DATA ProcScr_MapAnimBattle[] = {{0}};
struct ProcCmd CONST_DATA ProcScr_MapAnimEventBattle[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_SALLYCURSOR[] = {{0}};
struct ProcCmd gProcScr_TitleScreen[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_UnitDisplay_MinimugBox[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_UnitDisplay_Burst[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_TerrainDisplay[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_GoalDisplay[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_PrepMap_MenuButtonDisplay[] = {{0}};
struct ProcCmd CONST_DATA ProcScr_AtMenu[] = {{0}};
struct ProcCmd CONST_DATA ProcScr_PrepMenu[] = {{0}};
struct ProcCmd CONST_DATA ProcScr_DebugMonitor[] = {{0}};

extern struct MenuDef CONST_DATA gDebugToolsHubMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsWeatherMenuDef;

static struct Proc sTitleProc;
static struct Proc sMapProc;
static struct Proc sPlayerPhaseProc;
static struct Proc sPrepProc;
static struct Proc sAtMenuProc;
static struct Proc sSideWinProc;
static struct Proc sOwnerProc;
static struct Proc sScratchProc;
static struct Proc sTransitionProc;
static ProcFunc sOwnerEndCb;
static struct MenuProc sActiveMenu;
static struct MenuItemProc sActiveItems[MENU_ITEM_MAX];
static int sTitleActive;
static int sMapActive;
static int sPlayerPhaseActive;
static int sPrepActive;
static int sAtMenuActive;
static int sPrepMenuActive;
static struct Proc sPrepMenuProc;
static int sSideWindowsActive;
static int sPrepSideWindowsActive;
static int sEndSideWindowsCalls;
static int sStartSideWindowsCalls;
static int sRestorePrepMenuCalls;
static int sTitleEnterCalls;
static int sTitleExitCalls;
static int sTitleSyncCalls;
static int sWeatherIdleCalls;
static int sPutTextCalls;
static int sInitTextCalls;
static int sLastBgSyncMask;
static char sLastDrawnStrings[16][64];
static int sLastDrawnStringCount;
static char sSharedLocaleBuf[64];

static u8 StubActionSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)menu;
    (void)item;
    return 0;
}

static const struct DebugToolsAction sStubBuiltins[] = {
    {1, "Fast Boot: Chapter 2", StubActionSelected},
    {4, "Chapter/Skirmish", StubActionSelected},
    {5, "Unit Inspect", StubActionSelected},
    {6, "Convoy Inspect", StubActionSelected},
    {7, "Flag/Chapter", StubActionSelected},
    {8, "RNG Inspect", StubActionSelected},
    {9, "Save State", StubActionSelected},
    {10, "Music Preview", StubActionSelected},
};

void DebugTools_RegisterBuiltinActions(void)
{
    DebugTools_RegisterBuiltinAction(&sStubBuiltins[0]);
}

void DebugTools_RegisterChapter4PrepAction(void)
{
    DebugTools_RegisterBuiltinAction(&sStubBuiltins[1]);
}

void DebugTools_RegisterExtendedToolActions(void)
{
    int i;
    for (i = 2; i < 7; ++i)
        DebugTools_RegisterBuiltinAction(&sStubBuiltins[i]);
}

void DebugTools_RegisterMusicPreviewAction(void)
{
    DebugTools_RegisterBuiltinAction(&sStubBuiltins[7]);
}

void DebugTools_CleanupMusicPreview(void) {}
void DebugTools_RegisterFaceViewerAction(void) {}
void DebugTools_CleanupFaceViewer(void) {}
void DebugTools_RegisterWinChapterAction(void) {}
int DebugTools_CanTriggerChapterVictory(void) { return 0; }
int DebugTools_TriggerChapterVictoryFromOrigin(enum DebugToolsWinOrigin origin) { (void)origin; return 0; }
void DebugToolsPhaseControl_Reset(void) {}
void DebugToolsSaveState_OnHubReturn(void) {}
int DebugTools_IsTargetLaunchPending(void) { return 0; }
int DebugTools_GetLogCount(void) { return 3; }
u32 DebugTools_GetAssertFailureCount(void) { return 0; }
u32 DebugTools_GetLastAssertCode(void) { return 0; }
u32 GetGameClock(void) { return 1234; }
int CountProcs(const struct ProcCmd* script) { (void)script; return 12; }
bool8 DoesBMXFADEExist(void) { return FALSE; }
struct Unit* GetUnit(int id) { return id == 1 ? &sUnit : NULL; }
int GetUnitCurrentHp(struct Unit* u) { return u->curHP; }
int GetUnitMaxHp(struct Unit* u) { return u->maxHP; }

void StoreRNState(u16* seeds)
{
    seeds[0] = 0x1111;
    seeds[1] = 0x2222;
    seeds[2] = 0x3333;
}

/* Single shared static buffer matching production ExpansionLocale_ResolveCurrent
 * so any multi-token sprintf aliasing bug immediately reproduces here! */
const char* ExpansionLocale_ResolveCurrent(ExpansionMsgId msgId)
{
    const char* s = "?";

    switch (msgId)
    {
    case EXP_MSG_DEBUG_FIELD_CONTEXT: s = "CTX"; break;
    case EXP_MSG_DEBUG_FIELD_CLOCK: s = "CLK"; break;
    case EXP_MSG_DEBUG_FIELD_CHAPTER: s = "CH"; break;
    case EXP_MSG_DEBUG_FIELD_TURN: s = "T"; break;
    case EXP_MSG_DEBUG_FIELD_PHASE: s = "PH"; break;
    case EXP_MSG_DEBUG_FIELD_CURSOR: s = "XY"; break;
    case EXP_MSG_DEBUG_FIELD_UNIT: s = "U"; break;
    case EXP_MSG_DEBUG_FIELD_CHARACTER: s = "C"; break;
    case EXP_MSG_DEBUG_FIELD_CLASS: s = "J"; break;
    case EXP_MSG_DEBUG_FIELD_HP: s = "HP"; break;
    case EXP_MSG_DEBUG_FIELD_WEATHER: s = "W"; break;
    case EXP_MSG_DEBUG_FIELD_FOG: s = "F"; break;
    case EXP_MSG_DEBUG_FIELD_RNG: s = "RNG"; break;
    case EXP_MSG_DEBUG_FIELD_PROC_COUNT: s = "PROC"; break;
    case EXP_MSG_DEBUG_FIELD_EVENT: s = "EVENT"; break;
    case EXP_MSG_DEBUG_FIELD_ACTIONS: s = "ACT"; break;
    case EXP_MSG_DEBUG_FIELD_LOG_RETAINED: s = "LOG"; break;
    case EXP_MSG_DEBUG_FIELD_LOG_WRITES: s = "WRITES"; break;
    case EXP_MSG_DEBUG_FIELD_LOG_LAST: s = "LAST LOG"; break;
    case EXP_MSG_DEBUG_FIELD_ASSERT_COUNT: s = "ASSERT"; break;
    case EXP_MSG_DEBUG_FIELD_ASSERT_LAST: s = "LAST ASSERT"; break;
    case EXP_MSG_DEBUG_VALUE_CONTEXT_TITLE: s = "TITLE"; break;
    case EXP_MSG_DEBUG_VALUE_CONTEXT_MAP: s = "MAP"; break;
    case EXP_MSG_DEBUG_VALUE_CONTEXT_PREP: s = "PREP"; break;
    case EXP_MSG_DEBUG_VALUE_CONTEXT_BATTLE: s = "BATTLE"; break;
    case EXP_MSG_DEBUG_VALUE_PHASE_PLAYER: s = "PLAYER"; break;
    case EXP_MSG_DEBUG_VALUE_PHASE_ENEMY: s = "ENEMY"; break;
    case EXP_MSG_DEBUG_VALUE_PHASE_NPC: s = "NPC"; break;
    case EXP_MSG_DEBUG_VALUE_PHASE_OTHER: s = "OTHER"; break;
    case EXP_MSG_DEBUG_VALUE_UNAVAILABLE: s = "N/A"; break;
    case EXP_MSG_DEBUG_STATUS_HUB: s = "DBGTOOLS"; break;
    case EXP_MSG_DEBUG_STATUS_HUB_ERROR: s = "DBGTOOLS ERR"; break;
    case EXP_MSG_DEBUG_VIEW_STATE: s = "State"; break;
    case EXP_MSG_DEBUG_VIEW_ENGINE: s = "Engine"; break;
    case EXP_MSG_DEBUG_ACTION_REFRESH: s = "Refresh"; break;
    case EXP_MSG_FRAMEWORK_BACK: s = "Back"; break;
    default: s = "ITEM"; break;
    }

    strncpy(sSharedLocaleBuf, s, sizeof(sSharedLocaleBuf) - 1);
    sSharedLocaleBuf[sizeof(sSharedLocaleBuf) - 1] = '\0';
    return sSharedLocaleBuf;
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

void BG_SetPosition(u16 bg, u16 x, u16 y)
{
    gLCDControlBuffer.bgoffset[bg & 3].x = x;
    gLCDControlBuffer.bgoffset[bg & 3].y = y;
}

void BG_EnableSyncByMask(int mask) { sLastBgSyncMask |= mask; }
void EnablePaletteSync(void) {}
void LockGame(void) { gBmSt.lock++; }
void UnlockGame(void) { gBmSt.lock--; }

void ClearBg0Bg1(void)
{
    memset(gBG0TilemapBuffer, 0, sizeof(gBG0TilemapBuffer));
    memset(gBG1TilemapBuffer, 0, sizeof(gBG1TilemapBuffer));
}

void StartPlayerPhaseSideWindows(void)
{
    sSideWindowsActive = 1;
    if (sPrepActive)
        sPrepSideWindowsActive = 1;
    sStartSideWindowsCalls++;
}

void EndPlayerPhaseSideWindows(void)
{
    sSideWindowsActive = 0;
    sPrepSideWindowsActive = 0;
    sEndSideWindowsCalls++;
    ClearBg0Bg1();
}

void DebugToolsTitle_SyncLiveTilemaps(void) { sTitleSyncCalls++; }
void DebugToolsTitle_EnterOverlay(void) { sTitleEnterCalls++; }
void DebugToolsTitle_ExitOverlay(void) { sTitleExitCalls++; }
void DebugToolsPrep_EnterAtMenuOverlay(u8* savedBgPrios, u8* savedBg2On)
{
    *savedBgPrios =
        (u8)((gLCDControlBuffer.bg0cnt.priority & 3)
            | ((gLCDControlBuffer.bg1cnt.priority & 3) << 2)
            | ((gLCDControlBuffer.bg2cnt.priority & 3) << 4));
    *savedBg2On = (u8)gLCDControlBuffer.dispcnt.bg2_on;
    gLCDControlBuffer.bg0cnt.priority = 0;
    gLCDControlBuffer.bg1cnt.priority = 1;
    gLCDControlBuffer.bg2cnt.priority = 2;
    gLCDControlBuffer.dispcnt.bg2_on = 0;
    ClearBg0Bg1();
    BG_EnableSyncByMask(BG0_SYNC_BIT | BG1_SYNC_BIT);
}

void DebugToolsPrep_ExitAtMenuOverlay(u8 savedBgPrios, u8 savedBg2On)
{
    gLCDControlBuffer.bg0cnt.priority = savedBgPrios & 3;
    gLCDControlBuffer.bg1cnt.priority = (savedBgPrios >> 2) & 3;
    gLCDControlBuffer.bg2cnt.priority = (savedBgPrios >> 4) & 3;
    gLCDControlBuffer.dispcnt.bg2_on = savedBg2On;
}

void DebugTools_RestorePrepMenuScreen(void) { sRestorePrepMenuCalls++; }

void InitText(struct Text* text, int tileWidth)
{
    sInitTextCalls++;
    memset(text, 0, sizeof(*text));
    text->chr_position = gActiveFont->chr_counter;
    text->tile_width = (u8)tileWidth;
    gActiveFont->chr_counter += (u16)tileWidth;
}

void ClearText(struct Text* text) { text->x = 0; }
void Text_SetColor(struct Text* text, int colorId) { text->colorId = (u8)colorId; }

void Text_DrawString(struct Text* text, const char* string)
{
    (void)text;
    if (sLastDrawnStringCount < 16)
    {
        strncpy(
            sLastDrawnStrings[sLastDrawnStringCount],
            string,
            sizeof(sLastDrawnStrings[0]) - 1);
        sLastDrawnStrings[sLastDrawnStringCount][
            sizeof(sLastDrawnStrings[0]) - 1] = '\0';
        sLastDrawnStringCount++;
    }
}

void PutText(struct Text* text, u16* dest)
{
    int i;
    u16 tileref = (u16)(gActiveFont->tileref + text->chr_position * 2);

    sPutTextCalls++;
    for (i = 0; i < text->tile_width; ++i)
    {
        dest[0x00 + i] = tileref++;
        dest[0x20 + i] = tileref++;
    }
}

u8 MenuAlwaysEnabled(const struct MenuItemDef* def, int n) { (void)def; (void)n; return MENU_ENABLED; }
u8 MenuAlwaysDisabled(const struct MenuItemDef* def, int n) { (void)def; (void)n; return MENU_DISABLED; }
void DrawMenuItemHover(struct MenuProc* menu, int item, s8 hover) { (void)menu; (void)item; (void)hover; }

void RedrawMenu(struct MenuProc* menu)
{
    int i;
    sLastDrawnStringCount = 0;
    for (i = 0; i < menu->itemCount; ++i)
    {
        if (menu->menuItems[i]->def->onDraw != NULL)
            menu->menuItems[i]->def->onDraw(menu, menu->menuItems[i]);
    }
}

static struct MenuProc* BuildMenu(const struct MenuDef* def, ProcPtr parent)
{
    int i;
    int yInner = def->rect.y + 1;

    memset(&sActiveMenu, 0, sizeof(sActiveMenu));
    memset(sActiveItems, 0, sizeof(sActiveItems));
    sActiveMenu.def = def;
    sActiveMenu.rect = def->rect;
    sActiveMenu.backBg = 1;
    sActiveMenu.frontBg = 0;
    sActiveMenu.proc_parent = parent;
    if (parent == (ProcPtr)&sOwnerProc)
        sOwnerProc.proc_child = (ProcPtr)&sActiveMenu;

    for (i = 0; def->menuItems[i].isAvailable != NULL; ++i)
    {
        sActiveMenu.menuItems[i] = &sActiveItems[i];
        sActiveItems[i].def = &def->menuItems[i];
        sActiveItems[i].itemNumber = (s8)i;
        sActiveItems[i].availability =
            def->menuItems[i].isAvailable(&def->menuItems[i], i);
        sActiveItems[i].xTile = (short)(def->rect.x + 1);
        sActiveItems[i].yTile = (short)yInner;
        InitText(&sActiveItems[i].text, def->rect.w - 1);
        yInner += 2;
    }

    sActiveMenu.itemCount = (u8)i;
    if (sActiveMenu.rect.y + sActiveMenu.rect.h < yInner)
        sActiveMenu.rect.h = (s8)(yInner + 1 - sActiveMenu.rect.y);

    if (def->onInit != NULL)
        def->onInit(&sActiveMenu);
    return &sActiveMenu;
}

struct MenuProc* StartMenu(const struct MenuDef* def, ProcPtr parent)
{
    return BuildMenu(def, parent);
}

struct MenuProc* StartOrphanMenu(const struct MenuDef* def)
{
    return BuildMenu(def, NULL);
}

struct Proc* EndMenu(struct MenuProc* menu)
{
    if (menu != NULL && menu->def != NULL && menu->def->onEnd != NULL)
        menu->def->onEnd(menu);
    if (sOwnerProc.proc_child == (ProcPtr)menu)
        sOwnerProc.proc_child = NULL;
    return (struct Proc*)menu;
}

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    if (sOwnerProc.proc_script == script) return &sOwnerProc;
    if (sScratchProc.proc_script == script) return &sScratchProc;
    if (sTransitionProc.proc_script == script) return &sTransitionProc;
    if (script == gProcScr_TitleScreen) return sTitleActive ? &sTitleProc : NULL;
    if (script == gProc_BMapMain) return sMapActive ? &sMapProc : NULL;
    if (script == gProcScr_PlayerPhase) return sPlayerPhaseActive ? &sPlayerPhaseProc : NULL;
    if (script == gProcScr_SALLYCURSOR) return sPrepActive ? &sPrepProc : NULL;
    if (script == ProcScr_AtMenu) return sAtMenuActive ? &sAtMenuProc : NULL;
    if (script == ProcScr_PrepMenu) return sPrepMenuActive ? &sPrepMenuProc : NULL;
    if (script == gProcScr_UnitDisplay_MinimugBox) return sSideWindowsActive ? &sSideWinProc : NULL;
    if (script == gProcScr_PrepMap_MenuButtonDisplay) return sPrepSideWindowsActive ? &sSideWinProc : NULL;
    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd* script, ProcPtr parent)
{
    struct Proc* slot;
    if (script == gProcScr_DebugToolsMenuTransition)
        slot = &sTransitionProc;
    else if (parent == &sOwnerProc)
        slot = &sScratchProc;
    else if (script == ProcScr_DebugMonitor)
        return (ProcPtr)1;
    else
        slot = &sOwnerProc;

    memset(slot, 0, sizeof(*slot));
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
    else if (proc == &sTransitionProc)
    {
        sTransitionProc.proc_script = NULL;
    }
}

void Proc_EndEach(const struct ProcCmd* script)
{
    if (script == gProcScr_DebugToolsMenuTransition)
        sTransitionProc.proc_script = NULL;
}

static struct ROMChapterData sUiCleanChapterData = {0};
const struct ROMChapterData* GetROMChapterStruct(unsigned ch) { (void)ch; return &sUiCleanChapterData; }
void SetWeather(unsigned w) { gPlaySt.chapterWeatherId = (u8)w; sWeatherIdleCalls++; }
void UpdateMapViewWithFog(int r) { gPlaySt.chapterVisionRange = (u8)r; }
char* GetStringFromIndex(int id) { (void)id; return "STR"; }
void Text_InsertDrawString(struct Text* t, int x, int c, const char* s) { (void)t; (void)x; (void)c; (void)s; }
u8 MenuAutoHelpBoxSelect(struct MenuProc* m) { (void)m; return 0; }
void StartHelpBoxString(int x, int y, const char* s) { (void)x; (void)y; (void)s; }
void CloseHelpBox(void) {}
const char* ExpansionLocale_ResolveCurrentPersistent(ExpansionMsgId msgId)
{
    return ExpansionLocale_ResolveCurrent(msgId);
}

static void RunPendingTransitionTwoPhase(int expectSurfaceClear)
{
    u16 chrBefore;
    int initTextBefore;
    int startSideWindowsBefore;
    s8 cont;

    CHECK(sTransitionProc.proc_script == gProcScr_DebugToolsMenuTransition,
          "expected pending menu transition");

    chrBefore = gActiveFont->chr_counter;
    initTextBefore = sInitTextCalls;
    startSideWindowsBefore = sStartSideWindowsCalls;
    sLastBgSyncMask = 0;

    /* Phase 1 (PROC_CALL_2): for SUBMENU/HUB transitions and Map/View-Map
     * side-window CLEANUP, clears owned BG0/BG1 tilemaps, queues VBlank sync,
     * and returns FALSE (0) to yield across VBlank WITHOUT rewinding
     * chr_counter, calling InitText(), or restarting side windows. For
     * non-side-window CLEANUP, returns TRUE (1) immediately. */
    cont = DebugTools_ClearMenuTransitionSurface(&sTransitionProc);

    if (expectSurfaceClear)
    {
        CHECK(cont == FALSE, "phase 1 must yield across VBlank");
        CHECK(gActiveFont->chr_counter == chrBefore,
              "phase 1 must not rewind chr_counter before VBlank");
        CHECK(sInitTextCalls == initTextBefore,
              "phase 1 must not call InitText before VBlank");
        CHECK(sStartSideWindowsCalls == startSideWindowsBefore,
              "phase 1 must not restart side windows before VBlank");
        CHECK((sLastBgSyncMask & (BG0_SYNC_BIT | BG1_SYNC_BIT))
              == (BG0_SYNC_BIT | BG1_SYNC_BIT),
              "phase 1 must queue BG0|BG1 VBlank sync");
    }
    else
    {
        CHECK(cont == TRUE, "non-side-window cleanup phase 1 must not yield");
    }

    /* Simulate VBlank between phase 1 and phase 2, then run phase 2. */
    sTransitionProc.proc_script = NULL;
    DebugTools_RunMenuTransition(&sTransitionProc);
}

static void RunPendingTransitionNoYield(void)
{
    RunPendingTransitionTwoPhase(0);
}

static void ResetMapContext(void)
{
    int i;

    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
    memset(gBG0TilemapBuffer, 0, sizeof(gBG0TilemapBuffer));
    memset(gBG1TilemapBuffer, 0, sizeof(gBG1TilemapBuffer));
    memset(gBG2TilemapBuffer, 0, sizeof(gBG2TilemapBuffer));
    memset(sMapUnits, 0, sizeof(sMapUnits));
    memset(&sOwnerProc, 0, sizeof(sOwnerProc));
    memset(&sScratchProc, 0, sizeof(sScratchProc));
    memset(&sTransitionProc, 0, sizeof(sTransitionProc));
    sOwnerEndCb = NULL;

    for (i = 0; i < 8; ++i)
        sMapUnitRows[i] = sMapUnits[i];

    sCharacter.number = 0x12;
    sClass.number = 0x34;
    sUnit.pCharacterData = &sCharacter;
    sUnit.pClassData = &sClass;
    sUnit.index = 1;
    sUnit.curHP = 17;
    sUnit.maxHP = 24;

    sFont.tileref = 0x80;
    sFont.chr_counter = 20;
    gActiveFont = &sFont;

    gPlaySt.chapterIndex = 2;
    gPlaySt.chapterTurnNumber = 7;
    gPlaySt.faction = FACTION_BLUE;
    gBmSt.playerCursor.x = 3;
    gBmSt.playerCursor.y = 4;
    sMapUnits[4][3] = 1;

    sTitleActive = 0;
    sMapActive = 1;
    sPlayerPhaseActive = 1;
    sPrepActive = 0;
    sSideWindowsActive = 1;
    sPrepSideWindowsActive = 0;
    sEndSideWindowsCalls = 0;
    sStartSideWindowsCalls = 0;
    sWeatherIdleCalls = 0;
    sInitTextCalls = 0;
    sPutTextCalls = 0;
    sLastBgSyncMask = 0;
}

int main(void)
{
    int x;
    int y;
    int seenBuiltins[11] = {0};
    int page;
    int i;

    /* === 1. Title Screen overlay enter/exit + NOCURSOR + clean restoration === */
    ResetMapContext();
    sTitleActive = 1;
    sMapActive = 0;
    sPlayerPhaseActive = 0;
    sSideWindowsActive = 0;
    sTitleSyncCalls = 0;
    sTitleEnterCalls = 0;
    sTitleExitCalls = 0;
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_TITLE);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "title hub must open");
    CHECK(sTitleSyncCalls == 1, "title hub must sync live VRAM tilemaps before capture");
    CHECK(sTitleEnterCalls == 1, "title hub must enter isolated Title overlay");
    CHECK((sActiveMenu.state & MENU_STATE_NOCURSOR) != 0,
          "title hub must suppress broken logo-tile hand sprite");
    CHECK(sActiveMenu.rect.y == 2, "hub menu must start at row 2");
    CHECK(sActiveMenu.rect.y + sActiveMenu.rect.h <= 20,
          "title hub page 1 must fit inside 20 tile rows");

    /* Finding 7: verify gProcScr_DebugToolsMenuTransition separates clearing
     * the owned surface from chr_counter rewind + InitText across a PROC_YIELD. */
    CHECK(gProcScr_DebugToolsMenuTransition[0].opcode == 0x0E
          && gProcScr_DebugToolsMenuTransition[0].dataImm == 0
          && gProcScr_DebugToolsMenuTransition[1].opcode == 0x16
          && gProcScr_DebugToolsMenuTransition[1].dataPtr
              == (const void*)DebugTools_ClearMenuTransitionSurface
          && gProcScr_DebugToolsMenuTransition[2].opcode == 0x02
          && gProcScr_DebugToolsMenuTransition[2].dataPtr
              == (const void*)DebugTools_RunMenuTransition
          && gProcScr_DebugToolsMenuTransition[3].opcode == 0x00,
          "gProcScr_DebugToolsMenuTransition must yield across VBlank via PROC_CALL_2 between clear and InitText");

    EndMenu(&sActiveMenu);
    RunPendingTransitionNoYield();
    CHECK(sTitleExitCalls == 1, "title hub close must restore Title overlay");
    CHECK(!DebugTools_IsHubActive(), "title hub must be inactive after close");

    /* === 2. Map Phase: VBlank-deferred initial open while side windows flush,
     *        header/Item-0 non-overlap, side-window ownership, <=20-tile fit
     *        across all pages, bidirectional L/R pagination, and Diagnostics
     *        formatting without buffer aliasing === */
    ResetMapContext();
    gBG0TilemapBuffer[TILEMAP_INDEX(22, 2)] = 0x4321;
    gBG1TilemapBuffer[TILEMAP_INDEX(22, 2)] = 0x8765;
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_MAP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "map hub must open");
    CHECK(sEndSideWindowsCalls == 1, "map hub open must tear down live side windows");
    CHECK(DebugTools_IsHubActive(),
          "map hub must report active immediately on opening frame to block vanilla input");
    CHECK(DebugTools_IsMenuTransitionScheduled(),
          "map hub initial open with live side windows must defer across VBlank");
    CHECK(gActiveFont->chr_counter == 20,
          "initial map entry must NOT rewind chr_counter before VBlank flushes cleared side windows");
    CHECK(sInitTextCalls == 0,
          "initial map entry must NOT call InitText before VBlank flushes cleared side windows");
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_ERR_ALREADY_ACTIVE,
          "reentrant OpenHub during deferred VBlank entry must stay idempotent");
    RunPendingTransitionTwoPhase(1);
    CHECK(sInitTextCalls > 0, "deferred map entry must allocate hub text after VBlank");
    CHECK(sActiveMenu.def == &gDebugToolsHubMenuDef,
          "deferred map entry must open Hub menu after VBlank");
    CHECK(sActiveMenu.menuItems[0]->text.chr_position == 0,
          "deferred map entry must reset chr_counter to 0 after VBlank");
    CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(22, 2)] == 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(22, 2)] == 0,
          "initial map entry must clear side-window tiles across full BG0/BG1");

    /* Bug 1: status header occupies BG0/BG1 rows 0..1 ONLY; row 2 (top border)
     * and row 3..4 (Item 0) must NEVER be touched by DrawStatusText. */
    CHECK(sActiveMenu.rect.y == 2, "map hub rect.y must be 2");
    CHECK(sActiveMenu.menuItems[0]->yTile == 3, "Item 0 top tile must be 3");
    CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(2, 0)] != 0
          && gBG0TilemapBuffer[TILEMAP_INDEX(2, 1)] != 0,
          "status header text must render into BG0 rows 0..1");
    CHECK(gBG1TilemapBuffer[TILEMAP_INDEX(2, 0)] != 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(2, 1)] != 0,
          "status header opaque backing must render into BG1 rows 0..1");
    for (x = 1; x <= DEBUGTOOLS_MENU_WIDTH_TILES; ++x)
    {
        CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(x, 2)] == 0,
              "status header must never overwrite menu top-border row y=2 on BG0");
        CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(x, 3)] == 0,
              "status header must never overwrite Item 0 top row y=3 on BG0");
    }

    /* Bug 2: Step through Page 1 -> Page 2 -> State -> Engine via R, checking
     * <= 20 tile rows on EVERY page and collecting all 10 built-ins. */
    for (page = 0; page < 4; ++page)
    {
        CHECK(sActiveMenu.rect.y + sActiveMenu.rect.h <= 20,
              "every hub/diagnostics page must fit strictly within 20 GBA rows");
        if (page < 2)
        {
            for (i = 0; i < sActiveMenu.itemCount - 1; ++i)
            {
                const struct DebugToolsAction* act =
                    DebugTools_GetRegisteredAction(
                        page * DEBUGTOOLS_HUB_PAGE_ACTION_MAX + i);
                CHECK(act != NULL && act->id >= 1 && act->id <= 10,
                      "action pages must expose valid built-in IDs 1..10");
                seenBuiltins[act->id] = 1;
            }
        }
        else if (page == 2)
        {
            /* State diagnostics page: verify multi-field strings without
             * ExpansionLocale_ResolveCurrent static-buffer aliasing! */
            RedrawMenu(&sActiveMenu);
            CHECK(strcmp(sLastDrawnStrings[0], "CTX MAP CLK 1234") == 0,
                  "State row 0 must resolve CTX, MAP, CLK independently");
            CHECK(strcmp(sLastDrawnStrings[1], "CH 2 T 7 PLAYER") == 0,
                  "State row 1 must resolve CH, T, PLAYER independently");
            CHECK(strcmp(sLastDrawnStrings[2], "W 0 F 0 XY 3,4") == 0,
                  "State row 2 must resolve W, F, XY independently");
            CHECK(sActiveMenu.itemCurrent == 6,
                  "State diagnostics must focus Refresh at row 6");
        }
        else if (page == 3)
        {
            RedrawMenu(&sActiveMenu);
            CHECK(strcmp(sLastDrawnStrings[0], "PROC 12 EVENT 0") == 0,
                  "Engine row 0 must resolve PROC and EVENT independently");
            CHECK(strcmp(sLastDrawnStrings[1], "ACT 10 LOG 3/8") == 0,
                  "Engine row 1 must resolve ACT and LOG independently");
        }

        if (page < 3)
        {
            /* Paint sentinel garbage on BG0/BG1 row 18 to verify transition
             * clears the full owned surface BEFORE VBlank and only rewinds
             * chr_counter + calls InitText AFTER VBlank. */
            gBG0TilemapBuffer[TILEMAP_INDEX(5, 18)] = 0xBEEF;
            gBG1TilemapBuffer[TILEMAP_INDEX(5, 18)] = 0xCAFE;
            gDebugToolsHubMenuDef.onRPress(&sActiveMenu);
            RunPendingTransitionTwoPhase(1);
            CHECK(sInitTextCalls > 0,
                  "two-phase page transition must clear before VBlank and InitText after VBlank");
            CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(5, 18)] == 0
                  && gBG1TilemapBuffer[TILEMAP_INDEX(5, 18)] == 0,
                  "page transition must clear owned BG0/BG1 surface");
        }
    }

    for (i = 1; i <= 10; ++i)
        CHECK(seenBuiltins[i] == 1, "all 10 built-ins must be reachable across pagination");

    /* Finding 6: held SELECT + new L must NEVER paginate (under both default
     * SELECT+R and SELECT+L Map/Prep hotkey override!). */
    sKeyStatus.heldKeys = SELECT_BUTTON | L_BUTTON;
    sKeyStatus.newKeys = L_BUTTON;
    sActiveMenu.menuItems[sActiveMenu.itemCurrent]->def->onIdle(
        &sActiveMenu, sActiveMenu.menuItems[sActiveMenu.itemCurrent]);
    CHECK(!DebugTools_IsMenuTransitionScheduled(),
          "held SELECT + new L must NOT trigger L pagination");
#if (FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK) == (SELECT_BUTTON | L_BUTTON)
    CHECK(sKeyStatus.newKeys == 0,
          "SELECT+L Map override must consume reentrant held SELECT + new L");
#endif
    sKeyStatus.heldKeys = SELECT_BUTTON | R_BUTTON;
    sKeyStatus.newKeys = R_BUTTON;
    sActiveMenu.menuItems[sActiveMenu.itemCurrent]->def->onIdle(
        &sActiveMenu, sActiveMenu.menuItems[sActiveMenu.itemCurrent]);
    CHECK(!DebugTools_IsMenuTransitionScheduled(),
          "held SELECT + new R must NOT trigger R pagination");
    sKeyStatus.heldKeys = 0;
    sKeyStatus.newKeys = 0;

    /* Bidirectional L pagination: Engine (3) -> State (2) -> Page 2 (1) -> Page 1 (0) */
    for (page = 0; page < 3; ++page)
    {
        sKeyStatus.heldKeys = L_BUTTON;
        sKeyStatus.newKeys = L_BUTTON;
        sActiveMenu.menuItems[sActiveMenu.itemCurrent]->def->onIdle(
            &sActiveMenu, sActiveMenu.menuItems[sActiveMenu.itemCurrent]);
        CHECK((sKeyStatus.newKeys & L_BUTTON) == 0, "L pagination must consume L_BUTTON");
        sKeyStatus.heldKeys = 0;
        RunPendingTransitionTwoPhase(1);
        CHECK(sInitTextCalls > 0, "L page transition must preserve two-phase VBlank ordering");
    }
    CHECK(strcmp(sActiveMenu.menuItems[0]->def->name, "Fast Boot: Chapter 2") == 0,
          "three L presses from Engine must return to Page 1");

    /* === 3. Bug 4 & Bug 5: Hub -> Weather submenu clears stale lower rows
     *        and Weather onIdle does NOT redraw on idle frames === */
    for (y = 6; y < 20; ++y)
    {
        gBG0TilemapBuffer[TILEMAP_INDEX(4, y)] = 0x1234;
        gBG1TilemapBuffer[TILEMAP_INDEX(4, y)] = 0x5678;
    }
    sActiveMenu.menuItems[1]->def->onSelected(&sActiveMenu, sActiveMenu.menuItems[1]);
    EndMenu(&sActiveMenu);
    RunPendingTransitionTwoPhase(1);
    CHECK(sInitTextCalls > 0, "submenu transition must preserve two-phase VBlank ordering");
    CHECK(sActiveMenu.def == &gDebugToolsWeatherMenuDef,
          "selecting row 1 must transition to Weather submenu");
    CHECK(sActiveMenu.rect.y == 2 && sActiveMenu.rect.y + sActiveMenu.rect.h <= 20,
          "Weather submenu must sit at y=2 within 20 rows");
    for (y = 6; y < 20; ++y)
    {
        CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(4, y)] == 0
              && gBG1TilemapBuffer[TILEMAP_INDEX(4, y)] == 0,
              "opening smaller Weather submenu must leave zero stale Hub BG0/BG1 tiles");
    }

    sKeyStatus.newKeys = 0;
    for (i = 0; i < 10; ++i)
        sActiveMenu.menuItems[0]->def->onIdle(&sActiveMenu, sActiveMenu.menuItems[0]);
    CHECK(sWeatherIdleCalls == 0,
          "10 idle frames in Weather submenu must trigger 0 DebugMenu_WeatherIdle calls");
    sKeyStatus.newKeys = DPAD_RIGHT;
    sActiveMenu.menuItems[0]->def->onIdle(&sActiveMenu, sActiveMenu.menuItems[0]);
    sKeyStatus.newKeys = DPAD_LEFT;
    sActiveMenu.menuItems[0]->def->onIdle(&sActiveMenu, sActiveMenu.menuItems[0]);
    sKeyStatus.newKeys = 0;
    CHECK(sWeatherIdleCalls == 2,
          "LEFT and RIGHT in Weather submenu must delegate to DebugMenu_WeatherIdle");

    /* Close Weather -> Hub (VBlank surface-clear yield) -> Close Hub (VBlank
     * surface-clear yield BEFORE StartPlayerPhaseSideWindows overwrites 0x100) */
    EndMenu(&sActiveMenu);
    RunPendingTransitionTwoPhase(1);
    CHECK(sActiveMenu.def == &gDebugToolsHubMenuDef,
          "closing Weather must return cleanly to Hub");

    gBG0TilemapBuffer[TILEMAP_INDEX(4, 10)] = 0xABCD;
    gBG1TilemapBuffer[TILEMAP_INDEX(4, 10)] = 0xDCBA;
    EndMenu(&sActiveMenu);
    CHECK(DebugTools_IsHubActive(),
          "closing Map Hub must retain session active across close VBlank barrier");
    CHECK(sStartSideWindowsCalls == 0,
          "closing Map Hub must NOT restart side windows before VBlank flushes cleared Hub");
    RunPendingTransitionTwoPhase(1);
    CHECK(!DebugTools_IsHubActive(), "closing Hub must end session after VBlank");
    CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(4, 10)] == 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(4, 10)] == 0,
          "closing Map Hub must clear outgoing Hub BG0/BG1 tiles before side-window restart");
    CHECK(sStartSideWindowsCalls == 1 && sSideWindowsActive == 1,
          "closing Map Hub must cleanly restart PlayerPhaseSideWindows after VBlank");

    /* === 4. Prep View-Map (live side windows): initial entry AND final close
     *        must BOTH yield across VBlank, while forced cleanup stays sync === */
    ResetMapContext();
    sPlayerPhaseActive = 0;
    sPrepActive = 1;
    sSideWindowsActive = 0;
    sPrepSideWindowsActive = 1;
    gPlaySt.chapterStateBits = PLAY_FLAG_PREPSCREEN;
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_PREP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "prep view-map hub must open");
    CHECK(sEndSideWindowsCalls == 1,
          "prep view-map open must tear down live Prep side windows");
    CHECK(DebugTools_IsHubActive() && DebugTools_IsMenuTransitionScheduled(),
          "prep view-map open must stay active and defer across VBlank");
    CHECK(gActiveFont->chr_counter == 20 && sInitTextCalls == 0,
          "prep view-map open must not reset chr_counter or call InitText before VBlank");
    RunPendingTransitionTwoPhase(1);
    CHECK(sActiveMenu.def == &gDebugToolsHubMenuDef
          && sActiveMenu.menuItems[0]->text.chr_position == 0,
          "prep view-map hub must allocate from chr_counter=0 after VBlank");
    EndMenu(&sActiveMenu);
    CHECK(sStartSideWindowsCalls == 0,
          "prep view-map close must not restart side windows before VBlank");
    RunPendingTransitionTwoPhase(1);
    CHECK(!DebugTools_IsHubActive() && sStartSideWindowsCalls == 1 && sPrepSideWindowsActive == 1,
          "prep view-map close must flush outgoing surface before restarting side windows");

    /* Synchronous forced cleanup during a deferred Map entry must cancel the
     * pending transition immediately and restore cleanly. */
    ResetMapContext();
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_MAP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "deferred map hub open for force-cleanup must succeed");
    CHECK(DebugTools_IsMenuTransitionScheduled(), "transition must be pending before force cleanup");
    DebugTools_ForceSessionCleanup();
    CHECK(!DebugTools_IsHubActive() && !DebugTools_IsMenuTransitionScheduled(),
          "force cleanup must cancel pending deferred open synchronously");
    CHECK(sStartSideWindowsCalls == 1 && sSideWindowsActive == 1,
          "force cleanup must synchronously restart side windows");

    /* === 5. Finding 6 (Prep main menu, no side windows): held SELECT + new L
     *        must NOT paginate, and non-side-window close does not yield === */
    ResetMapContext();
    sPlayerPhaseActive = 0;
    sPrepActive = 1;
    sSideWindowsActive = 0;
    sPrepSideWindowsActive = 0;
    gPlaySt.chapterStateBits = PLAY_FLAG_PREPSCREEN;
    gDebugToolsProbe.prepScreenObservedCount = 0;
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_PREP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "prep hub must open");
    CHECK(!DebugTools_IsMenuTransitionScheduled(),
          "prep main menu without live side windows must open synchronously");
    gDebugToolsHubMenuDef.onRPress(&sActiveMenu);
    RunPendingTransitionTwoPhase(1);
    sKeyStatus.heldKeys = SELECT_BUTTON | L_BUTTON;
    sKeyStatus.newKeys = L_BUTTON;
    sActiveMenu.menuItems[sActiveMenu.itemCurrent]->def->onIdle(
        &sActiveMenu, sActiveMenu.menuItems[sActiveMenu.itemCurrent]);
    CHECK(!DebugTools_IsMenuTransitionScheduled(),
          "Prep: held SELECT + new L must NOT paginate");
#if (FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK) == (SELECT_BUTTON | L_BUTTON)
    CHECK(sKeyStatus.newKeys == 0
          && gDebugToolsProbe.prepScreenObservedCount == 1,
          "Prep SELECT+L override must consume reentrant combo and observe prep");
#endif
    sKeyStatus.heldKeys = 0;
    sKeyStatus.newKeys = 0;
    EndMenu(&sActiveMenu);
    RunPendingTransitionNoYield();
    CHECK(!DebugTools_IsHubActive(), "prep hub must close cleanly");

    /* === 6. Reopened #584: AtMenu (main Prep menu) BG2/priority isolation,
     *        full BG0/BG1 clear across Page 1 -> Page 2, and exact restore === */
    ResetMapContext();
    sPlayerPhaseActive = 0;
    sPrepActive = 1;
    sAtMenuActive = 1;
    sSideWindowsActive = 0;
    sPrepSideWindowsActive = 0;
    sRestorePrepMenuCalls = 0;
    gPlaySt.chapterStateBits = PLAY_FLAG_PREPSCREEN;
    sFont.chr_counter = 147;
    gActiveFont = &sFont;
    gLCDControlBuffer.bg0cnt.priority = 0;
    gLCDControlBuffer.bg1cnt.priority = 2;
    gLCDControlBuffer.bg2cnt.priority = 1;
    gLCDControlBuffer.dispcnt.bg2_on = 1;
    memset(gBG0TilemapBuffer, 0x33, sizeof(gBG0TilemapBuffer));
    memset(gBG1TilemapBuffer, 0x44, sizeof(gBG1TilemapBuffer));
    memset(gBG2TilemapBuffer, 0x55, sizeof(gBG2TilemapBuffer));
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_PREP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "AtMenu hub must open");
    CHECK(gLCDControlBuffer.bg0cnt.priority == 0
          && gLCDControlBuffer.bg1cnt.priority == 1
          && gLCDControlBuffer.bg2cnt.priority == 2,
          "AtMenu hub must raise BG1 above BG2 (prio 0,1,2)");
    CHECK(gLCDControlBuffer.dispcnt.bg2_on == 0,
          "AtMenu hub must hide BG2 description layer while active");
    CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(22, 10)] == 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(22, 10)] == 0,
          "AtMenu hub must clear right-half BG0/BG1 Prep panels on open");
    gDebugToolsHubMenuDef.onRPress(&sActiveMenu);
    RunPendingTransitionTwoPhase(1);
    CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(4, 15)] == 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(4, 15)] == 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(22, 10)] == 0,
          "AtMenu Page 2 must NOT restore chopped BG0/BG1 Prep rows beneath menu");
    EndMenu(&sActiveMenu);
    RunPendingTransitionNoYield();
    CHECK(!DebugTools_IsHubActive(), "AtMenu hub must close cleanly");
    CHECK(gLCDControlBuffer.bg0cnt.priority == 0
          && gLCDControlBuffer.bg1cnt.priority == 2
          && gLCDControlBuffer.bg2cnt.priority == 1
          && gLCDControlBuffer.dispcnt.bg2_on == 1,
          "AtMenu close must restore exact BG priorities (0,2,1) and BG2 visibility");
    CHECK(sFont.chr_counter == 147,
          "AtMenu close must restore exact gActiveFont->chr_counter (147)");
    CHECK(sRestorePrepMenuCalls == 1,
          "AtMenu normal close must invoke DebugTools_RestorePrepMenuScreen()");

    /* Rejected-open path on AtMenu (insufficient text capacity after BeginSession
     * already cleared BG0/BG1 and hid BG2): must still restore priorities, BG2,
     * and invoke DebugTools_RestorePrepMenuScreen() so panels stay intact. */
    sRestorePrepMenuCalls = 0;
    sFont.chr_counter = 1000;
    gActiveFont = &sFont;
    gLCDControlBuffer.bg0cnt.priority = 0;
    gLCDControlBuffer.bg1cnt.priority = 2;
    gLCDControlBuffer.bg2cnt.priority = 1;
    gLCDControlBuffer.dispcnt.bg2_on = 1;
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_PREP);
    CHECK(DebugTools_OpenHub() != DEBUGTOOLS_OK,
          "AtMenu hub open with exhausted font budget must reject cleanly");
    CHECK(!DebugTools_IsHubActive(),
          "rejected AtMenu hub open must leave hub inactive");
    CHECK(gLCDControlBuffer.bg0cnt.priority == 0
          && gLCDControlBuffer.bg1cnt.priority == 2
          && gLCDControlBuffer.bg2cnt.priority == 1
          && gLCDControlBuffer.dispcnt.bg2_on == 1,
          "rejected AtMenu hub open must restore BG priorities and BG2");
    CHECK(sRestorePrepMenuCalls == 1,
          "rejected AtMenu hub open must invoke DebugTools_RestorePrepMenuScreen()");
    sAtMenuActive = 0;

    /* === 7. Reopened #584 sibling: PrepMapMenu (ProcScr_PrepMenu live without
     *        AtMenu) clears BG0/BG1 across transitions while preserving map BG2 === */
    ResetMapContext();
    sPlayerPhaseActive = 0;
    sPrepActive = 1;
    sAtMenuActive = 0;
    sPrepMenuActive = 1;
    sSideWindowsActive = 0;
    sPrepSideWindowsActive = 0;
    sRestorePrepMenuCalls = 0;
    gPlaySt.chapterStateBits = PLAY_FLAG_PREPSCREEN;
    gLCDControlBuffer.bg0cnt.priority = 0;
    gLCDControlBuffer.bg1cnt.priority = 1;
    gLCDControlBuffer.bg2cnt.priority = 2;
    gLCDControlBuffer.dispcnt.bg2_on = 1;
    memset(gBG0TilemapBuffer, 0x33, sizeof(gBG0TilemapBuffer));
    memset(gBG1TilemapBuffer, 0x44, sizeof(gBG1TilemapBuffer));
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_PREP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "PrepMapMenu hub must open");
    CHECK(gLCDControlBuffer.dispcnt.bg2_on == 1,
          "PrepMapMenu hub must keep map BG2 enabled");
    CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(19, 6)] == 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(19, 6)] == 0,
          "PrepMapMenu hub must clear centered PrepMapMenu BG0/BG1 tiles on open");
    gDebugToolsHubMenuDef.onRPress(&sActiveMenu);
    RunPendingTransitionTwoPhase(1);
    CHECK(gBG0TilemapBuffer[TILEMAP_INDEX(14, 10)] == 0
          && gBG1TilemapBuffer[TILEMAP_INDEX(14, 10)] == 0,
          "PrepMapMenu Page 2 must not restore chopped PrepMapMenu tiles");
    EndMenu(&sActiveMenu);
    RunPendingTransitionNoYield();
    CHECK(!DebugTools_IsHubActive() && sRestorePrepMenuCalls == 1,
          "PrepMapMenu normal close must restore menu cleanly");
    sPrepMenuActive = 0;

    printf("DEBUGTOOLS_UI_CLEAN_HOST_TEST: PASS\n");
    return 0;
}
