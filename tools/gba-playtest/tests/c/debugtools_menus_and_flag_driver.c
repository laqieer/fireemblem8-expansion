/*
 * Issue #584 regression host driver for:
 *  - Finding 9: derives EVERY real Debug-Tools MenuDef's rendered height
 *    (live_item_count * 2 + 2) from all 16 compiled production MenuDefs across
 *    all 5 debugtools menu source files (including all 5 Hub views with full
 *    9 contributors and all dynamic Save/Weather/Fog builders), asserts
 *    rect.y + real_height <= 20, prints MENU_FIT lines for exact 16/16
 *    cross-verification, AND proves an explicit 9-row menu (y=2, h=20 -> 22>20)
 *    FAILS the exact same CheckMenuFitsScreen() guard!
 *  - Finding 8: verifies owned BG0/BG1 Flag/Chapter menu displays BOTH redMode
 *    and greenMode (in the owned y=0..1 status banner AND active-mode green row
 *    highlighting) with ZERO BG2 writes when DebugToolsDiagnostics_GetActiveMenu()
 *    is active!
 */
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "global.h"
#include "bm.h"
#include "bmcontainer.h"
#include "bmdebug.h"
#include "bmmap.h"
#include "bmudisp.h"
#include "bmunit.h"
#include "bmsave.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "debug_save_fixture_internal.h"
#include "debugtools_internal.h"
#include "ekrbattle.h"
#include "event.h"
#include "eventinfo.h"
#include "expansion_autoplay.h"
#include "expansion_bgm.h"
#include "expansion_debug_save_fixture.h"
#include "expansion_debugtools.h"
#include "expansion_locale.h"
#include "expansion_msg_ids.h"
#include "fontgrp.h"
#include "gamecontrol.h"
#include "hardware.h"
#include "mapanim.h"
#include "mu.h"
#include "player_interface.h"
#include "playerphase.h"
#include "prepscreen.h"
#include "proc.h"
#include "rng.h"
#include "save_format.h"
#include "soundroom.h"
#include "soundwrapper.h"
#include "uimenu.h"
#include "uiutils.h"
#include "worldmap.h"

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_MENUS_AND_FLAG_HOST_TEST: FAIL: %s\n", msg); \
            exit(1); \
        } \
    } while (0)

extern struct MenuDef CONST_DATA gDebugToolsHubMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsWeatherMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsFogMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsChapterSelectorMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsUnitMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsUnitHpMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsUnitStatsMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsUnitAiMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsConvoyMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsFlagMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsRngMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsSaveStateMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsSaveFixtureSourceMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsSaveFixturePreviewMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsSaveFixtureFinalMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsMusicPreviewMenuDef;

struct PlaySt gPlaySt = {0};
struct BmSt gBmSt = {0};
struct Vec2 gBmMapSize = {8, 8};
struct LCDControlBuffer gLCDControlBuffer = {0};
u16 gPaletteBuffer[0x200] = {0};
u16 gBG0TilemapBuffer[32 * 32] = {0};
u16 gBG1TilemapBuffer[32 * 32] = {0};
u16 gBG2TilemapBuffer[32 * 32] = {0};
u16 gBG3TilemapBuffer[32 * 32] = {0};
struct Unit* gActiveUnit = NULL;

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

/* Selector / Music minimal tables */
const u32 gChapterDataCount = 1;
static struct ROMChapterData sChapterData = { .internalName = "CH0", .mapEventDataId = 1, .chapTitleTextId = 1 };
static struct ChapterEventGroup sEventGroup = { .playerUnitsInNormal = (void*)1, .beginningSceneEvents = (void*)1 };
const struct GMapNodeData gWMNodeData[NODE_MAX] = {{0}};
const u8 gWMMonsterSpawnLocations[WM_MON_LOC_MAX] = {0};
u8 const gWMMonsterSpawnsSize = 0;

struct SoundRoomEnt gSoundRoomTable[1] = {{ .bgmId = 1, .nameTextId = 1 }};
const u32 gSoundRoomTableCount = 1;

struct ProcCmd CONST_DATA gProc_BMapMain[] = {{0}};
struct ProcCmd gProcScr_PlayerPhase[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_Playerphase_0[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_CpPhase[] = {{0}};
struct ProcCmd CONST_DATA gProcScr_BerserkCpPhase[] = {{0}};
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
struct ProcCmd CONST_DATA ProcScr_CamMove[] = {{0}};

static struct Proc sMapProc;
static struct Proc sPlayerPhaseProc;
static struct Proc sOwnerProc;
static struct Proc sScratchProc;
static struct Proc sTransitionProc;
static ProcFunc sOwnerEndCb;
static struct MenuProc sActiveMenu;
static struct MenuItemProc sActiveItems[MENU_ITEM_MAX];
static int sBg2WriteCount;
static int sCanPrepareSaveFixture;
static enum DebugSaveFixturePhase sSaveFixturePhase;
static struct DebugSaveFixturePreview sSaveFixturePreview;
static char sLastStatusText[64];
static int sRowColors[16];
static int sCurrentDrawColor;
static int sCurrentDrawRow;
static char sLocaleBuf[64];

static u8 StubContribSelected(struct MenuProc* m, struct MenuItemProc* it)
{
    (void)m; (void)it; return 0;
}

static const struct DebugToolsAction sLauncherStub = {
    1, "Fast Boot: Chapter 2", StubContribSelected
};

static const struct DebugToolsAction sFaceViewerStub = {
    12, "Face Viewer", StubContribSelected
};

static const struct DebugToolsAction sWinChapterStub = {
    13, "Clear Chapter", StubContribSelected
};

void DebugTools_RegisterBuiltinActions(void)
{
    DebugTools_RegisterBuiltinAction(&sLauncherStub);
}

void DebugTools_RegisterChapter4PrepAction(void)
{
    DebugTools_RegisterChapterSelectorAction();
}

void DebugTools_RegisterFaceViewerAction(void)
{
    DebugTools_RegisterBuiltinAction(&sFaceViewerStub);
}

void DebugTools_CleanupFaceViewer(void)
{
}

void DebugTools_RegisterWinChapterAction(void)
{
    DebugTools_RegisterBuiltinAction(&sWinChapterStub);
}

int DebugTools_CanTriggerChapterVictory(void)
{
    return 1;
}

int DebugTools_TriggerChapterVictoryFromOrigin(enum DebugToolsWinOrigin origin)
{
    (void)origin;
    return 1;
}

const struct ROMChapterData* GetROMChapterStruct(unsigned chIndex)
{
    (void)chIndex;
    return &sChapterData;
}

const struct ChapterEventGroup* GetChapterEventDataPointer(unsigned chIndex)
{
    (void)chIndex;
    return &sEventGroup;
}

struct GameCtrlProc* GetGameControl(void) { return NULL; }
void SetNextGameActionId(int id) { (void)id; }
void EndBMapMain(void) {}
void Proc_Break(ProcPtr proc) { (void)proc; }
void Proc_Goto(ProcPtr proc, int label) { (void)proc; (void)label; }

bool IsSoundRoomCatalogEntryValid(int idx) { return idx == 0; }
bool ExpansionBgm_AcquirePreview(enum ExpansionBgmPreviewOwner owner) { (void)owner; return true; }
bool ExpansionBgm_PreviewSong(enum ExpansionBgmPreviewOwner owner, int song) { (void)owner; (void)song; return true; }
int ExpansionBgm_ReleasePreview(enum ExpansionBgmPreviewOwner owner) { (void)owner; return EXPANSION_BGM_PREVIEW_RESTORED; }
enum ExpansionBgmPreviewOwner ExpansionBgm_GetPreviewOwner(void) { return EXPANSION_BGM_PREVIEW_OWNER_NONE; }
enum ExpansionBgmContext ExpansionBgm_GetCurrentContext(void) { return EXPANSION_BGM_CONTEXT_TITLE; }
s8 IsBgmPlaying(void) { return 0; }
int GetCurrentBgmSong(void) { return 0; }

static struct ExpansionAutoplayTelemetry sAutoplayTelemetry = {
    .state = EXPANSION_AUTOPLAY_STATE_PLAYER_PHASE,
    .failure = EXPANSION_AUTOPLAY_FAILURE_NONE,
};
const struct ExpansionAutoplayTelemetry* ExpansionAutoplay_GetTelemetry(void) { return &sAutoplayTelemetry; }
enum ExpansionBlueControl ExpansionAutoplay_GetBlueControl(void) { return EXPANSION_BLUE_CONTROL_PLAYER; }
u8 GetGameLock(void) { return gBmSt.lock; }
struct MuProc* GetUnitMu(struct Unit* u) { (void)u; return NULL; }
s8 EventEngineExists(void) { return FALSE; }
int BattleEventEngineExists(void) { return FALSE; }
int IsBattleDeamonActive(void) { return FALSE; }
bool8 DoesBMXFADEExist(void) { return FALSE; }
void PlayerPhase_MainIdle(ProcPtr proc) { (void)proc; }

int GetConvoyItemCount(void) { return 5; }
int AddItemToConvoy(int item) { (void)item; return 5; }
static u16 sStubConvoyItems[100] = { 0x036C };
u16* GetConvoyItemArray(void) { return sStubConvoyItems; }
static struct ItemData sStubItemData = { .number = 0x6C, .nameTextId = 1, .maxUses = 3 };
const struct ItemData* GetItemData(int id) { (void)id; return &sStubItemData; }
int MakeNewItem(int item) { return (item & 0xFF) | (3 << 8); }
char* GetItemName(int item) { (void)item; return "Item"; }
int GetItemUses(int item) { return (item >> 8) & 0xFF; }
char* GetUnitStatusName(struct Unit* u) { (void)u; return "--"; }
void SetWeather(unsigned w) { gPlaySt.chapterWeatherId = (u8)w; }
void UpdateMapViewWithFog(int r) { gPlaySt.chapterVisionRange = (u8)r; }
u8 MenuAutoHelpBoxSelect(struct MenuProc* m) { (void)m; return 0; }
void StartHelpBoxString(int x, int y, const char* s) { (void)x; (void)y; (void)s; }
void CloseHelpBox(void) {}
const char* ExpansionLocale_ResolveCurrentPersistent(ExpansionMsgId msgId)
{
    return ExpansionLocale_ResolveCurrent(msgId);
}
int GetChapterFlagBitsSize(void) { return 5; }
static bool sDebugFlagValue = false;
static const char* sModeComputerStr = "CPU";
static const char* sModeBlockedStr = "BLOCK";

bool CheckFlag(int id) { (void)id; return sDebugFlagValue; }
void SetFlag(int id) { (void)id; }
void ClearFlag(int id) { (void)id; }
void SetLCGRNValue(s32 seed) { (void)seed; }
unsigned AdvanceGetLCGRNValue(void) { return 1; }
void InitRN(int seed) { (void)seed; }
void StoreRNState(u16* seeds) { seeds[0] = 1; seeds[1] = 2; seeds[2] = 3; }
enum SaveCompatState ClassifySramSaveCompat(void) { return SAVE_COMPAT_CURRENT; }
int DebugSaveFixture_IsPersistenceBlocked(void) { return 0; }
int DebugSaveFixture_CanPrepare(void) { return sCanPrepareSaveFixture; }
int DebugSaveFixture_IsActive(void) { return sSaveFixturePhase != DEBUG_SAVE_FIXTURE_EMPTY; }
enum DebugSaveFixturePhase DebugSaveFixture_GetPhase(void) { return sSaveFixturePhase; }
const struct DebugSaveFixturePreview* DebugSaveFixture_GetPreview(void) { return &sSaveFixturePreview; }
enum DebugSaveFixtureResult DebugSaveFixture_GetLastResult(void) { return DEBUG_SAVE_FIXTURE_OK; }
enum DebugSaveFixtureResult DebugSaveFixture_PrepareGame(
    enum DebugSaveFixtureGameSlot slot,
    const struct DebugSaveFixtureOverrides* ov,
    struct DebugSaveFixturePreview* out)
{
    (void)slot; (void)ov; (void)out;
    sSaveFixturePhase = DEBUG_SAVE_FIXTURE_PREVIEW;
    return DEBUG_SAVE_FIXTURE_OK;
}
enum DebugSaveFixtureResult DebugSaveFixture_PrepareLatestSuspend(
    const struct DebugSaveFixtureOverrides* ov,
    struct DebugSaveFixturePreview* out)
{
    (void)ov; (void)out;
    sSaveFixturePhase = DEBUG_SAVE_FIXTURE_PREVIEW;
    return DEBUG_SAVE_FIXTURE_OK;
}
enum DebugSaveFixtureResult DebugSaveFixture_Arm(const struct DebugSaveFixtureTarget* t)
{
    (void)t;
    sSaveFixturePhase = DEBUG_SAVE_FIXTURE_ARMED;
    return DEBUG_SAVE_FIXTURE_OK;
}
enum DebugSaveFixtureResult DebugSaveFixture_RequestContinue(const struct DebugSaveFixtureTarget* t)
{
    (void)t;
    return DEBUG_SAVE_FIXTURE_OK;
}
void DebugSaveFixture_Abort(enum DebugSaveFixtureAbortReason r)
{
    (void)r;
    sSaveFixturePhase = DEBUG_SAVE_FIXTURE_EMPTY;
}

struct Unit* GetUnit(int id) { return id == 1 ? &sUnit : NULL; }
const struct CharacterData* GetCharacterData(int id) { (void)id; return &sCharacter; }
const struct ClassData* GetClassData(int id) { (void)id; return &sClass; }
int GetUnitCurrentHp(struct Unit* u) { return u->curHP; }
int GetUnitMaxHp(struct Unit* u) { return u->maxHP; }
void SetUnitHp(struct Unit* u, int hp) { u->curHP = (s8)hp; }
void SetUnitStatus(struct Unit* u, int st) { u->statusIndex = (u8)st; u->statusDuration = 0; }
void UnitCheckStatCaps(struct Unit* u) { (void)u; }
void ChangeUnitAi(struct Unit* u, u8 a, u8 b, u8 c) { (void)u; (void)a; (void)b; (void)c; }
void RefreshEntityBmMaps(void) {}
void RenderBmMap(void) {}
void RefreshUnitSprites(void) {}
u32 GetGameClock(void) { return 42; }
int CountProcs(const struct ProcCmd* s) { (void)s; return 4; }
char* GetStringFromIndex(int id) { (void)id; return "STR"; }
int GetStringTextLen(const char* s) { return s ? (int)strlen(s) * 6 : 0; }

ExpansionLocaleId ExpansionLocale_GetCurrent(void) { return EXPANSION_LOCALE_EN; }

const char* ExpansionLocale_ResolveCurrent(ExpansionMsgId msgId)
{
    const char* s = "LABEL";

    switch (msgId)
    {
    case EXP_MSG_DEBUG_STATUS_TURN: s = "TURN"; break;
    case EXP_MSG_DEBUG_MODE_COMPUTER: s = sModeComputerStr; break;
    case EXP_MSG_DEBUG_MODE_BLOCKED: s = sModeBlockedStr; break;
    case EXP_MSG_DEBUG_CONFIRM_RED_COMPUTER: s = "Apply R CPU"; break;
    case EXP_MSG_DEBUG_CONFIRM_RED_BLOCKED: s = "Apply R Block"; break;
    case EXP_MSG_DEBUG_CONFIRM_GREEN_COMPUTER: s = "Apply G CPU"; break;
    case EXP_MSG_DEBUG_CONFIRM_GREEN_BLOCKED: s = "Apply G Block"; break;
    case EXP_MSG_DEBUG_FIELD_CHAPTER: s = "CH"; break;
    case EXP_MSG_DEBUG_FIELD_WEATHER: s = "W"; break;
    case EXP_MSG_DEBUG_FIELD_UNIT: s = "U"; break;
    case EXP_MSG_DEBUG_FIELD_HP: s = "HP"; break;
    case EXP_MSG_DEBUG_VALUE_UNAVAILABLE: s = "N/A"; break;
    case EXP_MSG_DEBUG_SAVE_FIXTURE_TITLE_ONLY: s = "Title Only"; break;
    case EXP_MSG_FRAMEWORK_BACK: s = "Back"; break;
    default: s = "ITEM"; break;
    }

    strncpy(sLocaleBuf, s, sizeof(sLocaleBuf) - 1);
    sLocaleBuf[sizeof(sLocaleBuf) - 1] = '\0';
    return sLocaleBuf;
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

void BG_Fill(void* dst, int val)
{
    if (dst == (void*)gBG2TilemapBuffer)
        sBg2WriteCount++;
    (void)val;
}

void SetupDebugFontForBG(int bg, int off)
{
    if (bg == 2)
        sBg2WriteCount++;
    (void)off;
}

void PrintDebugStringToBG(u16* bg, const char* str)
{
    if (bg >= gBG2TilemapBuffer && bg < gBG2TilemapBuffer + 32 * 32)
        sBg2WriteCount++;
    (void)str;
}

void PutDrawText(struct Text* t, u16* dst, int c, int x, int w, const char* str)
{
    if (dst >= gBG2TilemapBuffer && dst < gBG2TilemapBuffer + 32 * 32)
        sBg2WriteCount++;
    (void)t; (void)c; (void)x; (void)w; (void)str;
}

void BG_SetPosition(u16 bg, u16 x, u16 y)
{
    gLCDControlBuffer.bgoffset[bg & 3].x = x;
    gLCDControlBuffer.bgoffset[bg & 3].y = y;
}

void BG_EnableSyncByMask(int mask)
{
    if (mask & BG2_SYNC_BIT)
        sBg2WriteCount++;
}

void EnablePaletteSync(void) {}
void LockGame(void) { gBmSt.lock++; }
void UnlockGame(void) { gBmSt.lock--; }
void ClearBg0Bg1(void)
{
    memset(gBG0TilemapBuffer, 0, sizeof(gBG0TilemapBuffer));
    memset(gBG1TilemapBuffer, 0, sizeof(gBG1TilemapBuffer));
}
void StartPlayerPhaseSideWindows(void) {}
void EndPlayerPhaseSideWindows(void) {}
void DebugToolsTitle_SyncLiveTilemaps(void) {}
void DebugToolsTitle_EnterOverlay(void) {}
void DebugToolsTitle_ExitOverlay(void) {}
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

void InitText(struct Text* text, int tileWidth)
{
    memset(text, 0, sizeof(*text));
    text->chr_position = gActiveFont->chr_counter;
    text->tile_width = (u8)tileWidth;
    gActiveFont->chr_counter += (u16)tileWidth;
}

void ClearText(struct Text* text) { text->x = 0; }

void Text_SetColor(struct Text* text, int colorId)
{
    text->colorId = (u8)colorId;
    sCurrentDrawColor = colorId;
}

static int sTextDrawRowX[16];
static char sDrawnRowText[16][64];

void Text_DrawString(struct Text* text, const char* str)
{
    int len = str != NULL ? (int)strlen(str) : 0;

    if (text != NULL)
    {
        int nextX = (int)text->x + len * 6;
        text->x = (u8)(nextX > 255 ? 255 : nextX);
    }
    if (sCurrentDrawRow >= 0 && sCurrentDrawRow < 16)
    {
        sRowColors[sCurrentDrawRow] = sCurrentDrawColor;
        if (text != NULL)
            sTextDrawRowX[sCurrentDrawRow] = text->x;
        if (str != NULL)
        {
            strncpy(sDrawnRowText[sCurrentDrawRow], str, sizeof(sDrawnRowText[0]) - 1);
            sDrawnRowText[sCurrentDrawRow][sizeof(sDrawnRowText[0]) - 1] = '\0';
        }
    }
    else
    {
        strncpy(sLastStatusText, str, sizeof(sLastStatusText) - 1);
        sLastStatusText[sizeof(sLastStatusText) - 1] = '\0';
    }
}

void Text_InsertDrawString(struct Text* t, int x, int c, const char* s) { (void)t; (void)x; (void)c; (void)s; }
void Text_InsertDrawNumberOrBlank(struct Text* t, int x, int c, int n) { (void)t; (void)x; (void)c; (void)n; }

void PutText(struct Text* text, u16* dest)
{
    int i;
    u16 tileref = (u16)(gActiveFont->tileref + text->chr_position * 2);

    for (i = 0; i < text->tile_width; ++i)
    {
        dest[0x00 + i] = tileref++;
        dest[0x20 + i] = tileref++;
    }
}

u8 MenuAlwaysEnabled(const struct MenuItemDef* def, int n) { (void)def; (void)n; return MENU_ENABLED; }
u8 MenuAlwaysDisabled(const struct MenuItemDef* def, int n) { (void)def; (void)n; return MENU_DISABLED; }
void DrawMenuItemHover(struct MenuProc* m, int item, s8 hover) { (void)m; (void)item; (void)hover; }

void RedrawMenu(struct MenuProc* menu)
{
    int i;

    for (i = 0; i < menu->itemCount; ++i)
    {
        sCurrentDrawRow = i;
        sCurrentDrawColor = TEXT_COLOR_SYSTEM_WHITE;
        sRowColors[i] = TEXT_COLOR_SYSTEM_WHITE;
        if (menu->menuItems[i]->def->onDraw != NULL)
            menu->menuItems[i]->def->onDraw(menu, menu->menuItems[i]);
    }
    sCurrentDrawRow = -1;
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

    RedrawMenu(&sActiveMenu);
    if (def->onInit != NULL)
    {
        sCurrentDrawRow = -1;
        def->onInit(&sActiveMenu);
    }
    return &sActiveMenu;
}

struct MenuProc* StartMenu(const struct MenuDef* def, ProcPtr parent) { return BuildMenu(def, parent); }
struct MenuProc* StartOrphanMenu(const struct MenuDef* def) { return BuildMenu(def, NULL); }

struct Proc* EndMenu(struct MenuProc* menu)
{
    if (menu != NULL && menu->def != NULL && menu->def->onEnd != NULL)
        menu->def->onEnd(menu);
    if (sOwnerProc.proc_child == (ProcPtr)menu)
        sOwnerProc.proc_child = NULL;
    return (struct Proc*)menu;
}

static int sHasPlayerPhaseProc = 1;

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    if (sOwnerProc.proc_script == script) return &sOwnerProc;
    if (sScratchProc.proc_script == script) return &sScratchProc;
    if (sTransitionProc.proc_script == script) return &sTransitionProc;
    if (script == gProc_BMapMain) return &sMapProc;
    if (script == gProcScr_PlayerPhase) return sHasPlayerPhaseProc ? &sPlayerPhaseProc : NULL;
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

ProcPtr Proc_StartBlocking(const struct ProcCmd* script, ProcPtr parent) { return Proc_Start(script, parent); }
void Proc_SetEndCb(ProcPtr proc, ProcFunc func) { if (proc == &sOwnerProc) sOwnerEndCb = func; }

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

int DebugMenu_WeatherDraw(struct MenuProc* m, struct MenuItemProc* it) { (void)m; (void)it; return 0; }
u8 DebugMenu_WeatherEffect(struct MenuProc* m, struct MenuItemProc* it) { (void)m; (void)it; return 0; }
u8 DebugMenu_WeatherIdle(struct MenuProc* m, struct MenuItemProc* it) { (void)m; (void)it; return 0; }
int DebugMenu_FogDraw(struct MenuProc* m, struct MenuItemProc* it) { (void)m; (void)it; return 0; }
u8 DebugMenu_FogEffect(struct MenuProc* m, struct MenuItemProc* it) { (void)m; (void)it; return 0; }
u8 DebugMenu_FogIdle(struct MenuProc* m, struct MenuItemProc* it) { (void)m; (void)it; return 0; }

static void RunTransitionTwoPhase(int expectSurfaceClear)
{
    s8 cont;

    CHECK(sTransitionProc.proc_script == gProcScr_DebugToolsMenuTransition,
          "expected pending menu transition");
    cont = DebugTools_ClearMenuTransitionSurface(&sTransitionProc);
    if (expectSurfaceClear)
        CHECK(cont == FALSE, "surface-clearing transition must yield across VBlank");
    else
        CHECK(cont == TRUE, "non-side-window cleanup must not yield");
    sTransitionProc.proc_script = NULL;
    DebugTools_RunMenuTransition(&sTransitionProc);
}

static void RunTransition(void)
{
    RunTransitionTwoPhase(1);
}

/* Shared real height guard mirroring StartMenuCore in src/uimenu.c:
 *   yInner = rect.y + 1 + 2 * live_items
 *   real_h = max(rect.h, 2 * live_items + 2)
 *   bottom = rect.y + real_h <= 20 (GBA 160px screen height = 20 tiles). */
static int CheckMenuFitsScreen(
    const char* name,
    const struct MenuDef* def,
    int printLine)
{
    int n = 0;
    int realH;
    int bottom;

    if (def == NULL || def->menuItems == NULL)
        return 1;

    while (def->menuItems[n].isAvailable != NULL)
        n++;

    realH = n * 2 + 2;
    if (def->rect.h > realH)
        realH = def->rect.h;
    bottom = def->rect.y + realH;

    if (printLine)
        printf("MENU_FIT %s y=%d items=%d h=%d bottom=%d\n",
            name, (int)def->rect.y, n, realH, bottom);

    if (n < 1 || n >= MENU_ITEM_MAX)
        return 1;
    if (def->rect.x != 1 || def->rect.y < 2)
        return 1;
    if (def->rect.w != DEBUGTOOLS_MENU_WIDTH_TILES)
        return 1;
    if (bottom > 20)
        return 1;

    return 0;
}

int main(void)
{
    static const char* const contribNames[DEBUGTOOLS_CONTRIBUTOR_ACTION_MAX] = {
        "Contrib 1", "Contrib 2", "Contrib 3",
        "Contrib 4", "Contrib 5", "Contrib 6",
        "Contrib 7", "Contrib 8", "Contrib 9",
    };
    int i;
    int page;
    const struct DebugToolsAction* flagAction = NULL;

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
    sFont.chr_counter = 10;
    gActiveFont = &sFont;

    gPlaySt.chapterIndex = 2;
    gPlaySt.chapterTurnNumber = 7;
    gPlaySt.faction = FACTION_BLUE;
    gBmSt.playerCursor.x = 3;
    gBmSt.playerCursor.y = 4;
    sMapUnits[4][3] = 1;
    sPlayerPhaseProc.proc_idleCb = PlayerPhase_MainIdle;

    /* Register max 9 contributors so Hub Page 1, Page 2, and Page 3 all reach
     * their true worst-case live item counts. */
    for (i = 0; i < DEBUGTOOLS_CONTRIBUTOR_ACTION_MAX; ++i)
    {
        struct DebugToolsAction a;
        a.id = (u16)(DEBUGTOOLS_CONTRIBUTOR_ID_MIN + i);
        a.label = contribNames[i];
        a.onSelected = StubContribSelected;
        CHECK(DebugTools_RegisterAction(&a) == DEBUGTOOLS_OK,
              "contributor registration must succeed");
    }

    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_MAP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "owned map hub must open");

    /* === Finding 9: verify ALL 16 real MenuDefs with derived live heights === */
    /* 1. gDebugToolsHubMenuDef across all views (Pages 1..4, State, Engine) */
    for (page = 0; page < DEBUGTOOLS_HUB_VIEW_MAX; ++page)
    {
        CHECK(CheckMenuFitsScreen(
                  "gDebugToolsHubMenuDef",
                  &gDebugToolsHubMenuDef,
                  page == 0) == 0,
              "Hub page must fit <= 20 tiles from live item count");
        if (page < DEBUGTOOLS_HUB_VIEW_MAX - 1)
        {
            gDebugToolsHubMenuDef.onRPress(&sActiveMenu);
            RunTransition();
        }
    }
    /* Return to Page 1 */
    gDebugToolsHubMenuDef.onRPress(&sActiveMenu);
    RunTransition();

    /* 2 & 3. Weather and Fog dynamic builders (built-ins 2 and 3 -> rows 1 & 2) */
    sActiveMenu.menuItems[1]->def->onSelected(&sActiveMenu, sActiveMenu.menuItems[1]);
    EndMenu(&sActiveMenu);
    RunTransition();
    CHECK(CheckMenuFitsScreen("gDebugToolsWeatherMenuDef", &gDebugToolsWeatherMenuDef, 1) == 0,
          "Weather submenu must fit");
    EndMenu(&sActiveMenu);
    RunTransition();

    sActiveMenu.menuItems[2]->def->onSelected(&sActiveMenu, sActiveMenu.menuItems[2]);
    EndMenu(&sActiveMenu);
    RunTransition();
    CHECK(CheckMenuFitsScreen("gDebugToolsFogMenuDef", &gDebugToolsFogMenuDef, 1) == 0,
          "Fog submenu must fit");
    EndMenu(&sActiveMenu);
    RunTransition();

    /* 4..11 & 16. Static MenuDef tables (real live item tables) */
    CHECK(CheckMenuFitsScreen("gDebugToolsChapterSelectorMenuDef", &gDebugToolsChapterSelectorMenuDef, 1) == 0,
          "ChapterSelector submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsUnitMenuDef", &gDebugToolsUnitMenuDef, 1) == 0,
          "Unit submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsUnitHpMenuDef", &gDebugToolsUnitHpMenuDef, 1) == 0,
          "UnitHp submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsUnitStatsMenuDef", &gDebugToolsUnitStatsMenuDef, 1) == 0,
          "UnitStats submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsUnitAiMenuDef", &gDebugToolsUnitAiMenuDef, 1) == 0,
          "UnitAi submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsConvoyMenuDef", &gDebugToolsConvoyMenuDef, 1) == 0,
          "Convoy submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsFlagMenuDef", &gDebugToolsFlagMenuDef, 1) == 0,
          "Flag submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsRngMenuDef", &gDebugToolsRngMenuDef, 1) == 0,
          "Rng submenu must fit");
    CHECK(CheckMenuFitsScreen("gDebugToolsMusicPreviewMenuDef", &gDebugToolsMusicPreviewMenuDef, 1) == 0,
          "MusicPreview submenu must fit");

    /* 12..15. Dynamic Save State & Save Fixture menus via real callbacks */
    {
        const struct DebugToolsAction* saveAction = NULL;

        for (i = 0; i < DebugTools_GetRegisteredCount(); ++i)
        {
            const struct DebugToolsAction* a = DebugTools_GetRegisteredAction(i);
            if (a != NULL && a->id == 9)
                saveAction = a;
            if (a != NULL && a->id == 7)
                flagAction = a;
        }
        CHECK(saveAction != NULL && flagAction != NULL, "built-in actions 7 and 9 must exist");

        /* Read-only Save State (1 item) */
        sCanPrepareSaveFixture = 0;
        saveAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
        EndMenu(&sActiveMenu);
        RunTransition();
        CHECK(CheckMenuFitsScreen("gDebugToolsSaveStateMenuDef", &gDebugToolsSaveStateMenuDef, 1) == 0,
              "SaveState submenu must fit");
        EndMenu(&sActiveMenu);
        RunTransition();

        /* Title-eligible Save Fixture Source (5) -> Preview (4) -> Final (2) */
        sCanPrepareSaveFixture = 1;
        saveAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
        EndMenu(&sActiveMenu);
        RunTransition();
        CHECK(CheckMenuFitsScreen("gDebugToolsSaveFixtureSourceMenuDef", &gDebugToolsSaveFixtureSourceMenuDef, 1) == 0,
              "SaveFixtureSource submenu must fit");

        sActiveMenu.menuItems[0]->def->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
        EndMenu(&sActiveMenu);
        RunTransition();
        CHECK(CheckMenuFitsScreen("gDebugToolsSaveFixturePreviewMenuDef", &gDebugToolsSaveFixturePreviewMenuDef, 1) == 0,
              "SaveFixturePreview submenu must fit");

        sActiveMenu.menuItems[2]->def->onSelected(&sActiveMenu, sActiveMenu.menuItems[2]);
        EndMenu(&sActiveMenu);
        RunTransition();
        CHECK(CheckMenuFitsScreen("gDebugToolsSaveFixtureFinalMenuDef", &gDebugToolsSaveFixtureFinalMenuDef, 1) == 0,
              "SaveFixtureFinal submenu must fit");
        EndMenu(&sActiveMenu);
        RunTransition();
    }

    /* Finding 9 explicit negative control: a 9-row menu (9*2+2=20, y=2 -> 22 > 20)
     * MUST FAIL the exact same CheckMenuFitsScreen() guard! */
    {
        static const struct MenuItemDef nineItems[10] = {
            { .name = "1", .isAvailable = MenuAlwaysEnabled },
            { .name = "2", .isAvailable = MenuAlwaysEnabled },
            { .name = "3", .isAvailable = MenuAlwaysEnabled },
            { .name = "4", .isAvailable = MenuAlwaysEnabled },
            { .name = "5", .isAvailable = MenuAlwaysEnabled },
            { .name = "6", .isAvailable = MenuAlwaysEnabled },
            { .name = "7", .isAvailable = MenuAlwaysEnabled },
            { .name = "8", .isAvailable = MenuAlwaysEnabled },
            { .name = "9", .isAvailable = MenuAlwaysEnabled },
            { 0 },
        };
        static CONST_DATA struct MenuDef badNineRowMenu = {
            {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
            0,
            nineItems,
            0, 0, 0, 0, 0, 0
        };

        CHECK(CheckMenuFitsScreen("NegativeNineRowMenu", &badNineRowMenu, 0) != 0,
              "9-row menu (y=2, h=20, bottom=22 > 20) MUST fail CheckMenuFitsScreen");
    }

    /* === Finding 8: owned BG0/BG1 Flag/Chapter renders BOTH redMode and greenMode
     *     (status banner + active row green highlight) with ZERO BG2 writes! === */
    CHECK(DebugToolsDiagnostics_GetActiveMenu() != NULL,
          "owned display session must be active for Flag/Chapter test");
    DebugToolsPhaseControl_Reset();
    CHECK(DebugToolsPhaseControl_RequestFactionMode(
              FACTION_RED, DEBUGTOOLS_PHASE_CONTROL_BLOCKED)
          == DEBUGTOOLS_PHASE_CONTROL_OK,
          "queuing RED BLOCKED must succeed");

    sBg2WriteCount = 0;
    sLastStatusText[0] = '\0';
    flagAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
    EndMenu(&sActiveMenu);
    RunTransition();
    CHECK(sActiveMenu.def == &gDebugToolsFlagMenuDef, "Flag/Chapter menu must open");
    CHECK(sBg2WriteCount == 0, "owned Flag/Chapter must NEVER write to BG2");
    CHECK(strcmp(sLastStatusText, "C2 T7 R:BLOC G:CPU") == 0,
          "owned Flag/Chapter banner must display Ch/Turn + R:BLOC + G:CPU");
    CHECK(sRowColors[3] == TEXT_COLOR_SYSTEM_WHITE
          && sRowColors[4] == TEXT_COLOR_SYSTEM_GREEN
          && sRowColors[5] == TEXT_COLOR_SYSTEM_GREEN
          && sRowColors[6] == TEXT_COLOR_SYSTEM_WHITE,
          "owned Flag/Chapter must highlight active R:BLOCK and G:CPU rows in green");
    EndMenu(&sActiveMenu);
    RunTransition();

    DebugToolsPhaseControl_Reset();
    CHECK(DebugToolsPhaseControl_RequestFactionMode(
              FACTION_GREEN, DEBUGTOOLS_PHASE_CONTROL_BLOCKED)
          == DEBUGTOOLS_PHASE_CONTROL_OK,
          "queuing GREEN BLOCKED must succeed");

    sBg2WriteCount = 0;
    sLastStatusText[0] = '\0';
    flagAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
    EndMenu(&sActiveMenu);
    RunTransition();
    CHECK(sBg2WriteCount == 0, "owned Flag/Chapter (green blocked) must NEVER write to BG2");
    CHECK(strcmp(sLastStatusText, "C2 T7 R:CPU G:BLOC") == 0,
          "owned Flag/Chapter banner must display Ch/Turn + R:CPU + G:BLOC");
    CHECK(sRowColors[3] == TEXT_COLOR_SYSTEM_GREEN
          && sRowColors[4] == TEXT_COLOR_SYSTEM_WHITE
          && sRowColors[5] == TEXT_COLOR_SYSTEM_WHITE
          && sRowColors[6] == TEXT_COLOR_SYSTEM_GREEN,
          "owned Flag/Chapter must highlight active R:CPU and G:BLOCK rows in green");
    EndMenu(&sActiveMenu);
    RunTransition();

    /* Worst-case Turn 999 / Chapter 127 / Flag 1 with BOTH factions blocked
     * across every authored locale (including Italian BLOCCO & French BLOQUE). */
    {
        static const struct
        {
            const char* locale;
            const char* computer;
            const char* blocked;
        } kLocaleCases[] = {
            { "en", "CPU", "BLOCK" },
            { "ja", "CPU", "BLOCK" },
            { "de", "CPU", "BLOCK" },
            { "es", "CPU", "BLOQ" },
            { "it", "CPU", "BLOCCO" },
            { "fr", "CPU", "BLOQUE" },
            { "zh-Hans", "\xE7\x94\xB5\xE8\x84\x91", "\xE7\xA6\x81\xE6\xAD\xA2" },
        };
        size_t li;

        gPlaySt.chapterTurnNumber = 999;
        gPlaySt.chapterIndex = 127;
        sDebugFlagValue = true;
        DebugToolsPhaseControl_Reset();
        CHECK(DebugToolsPhaseControl_RequestFactionMode(
                  FACTION_RED, DEBUGTOOLS_PHASE_CONTROL_BLOCKED)
              == DEBUGTOOLS_PHASE_CONTROL_OK,
              "queuing RED BLOCKED for worst-case banner check must succeed");
        DebugToolsPhaseControl_ApplyAtPhaseStart(FACTION_RED);
        CHECK(DebugToolsPhaseControl_RequestFactionMode(
                  FACTION_GREEN, DEBUGTOOLS_PHASE_CONTROL_BLOCKED)
              == DEBUGTOOLS_PHASE_CONTROL_OK,
              "queuing GREEN BLOCKED for worst-case banner check must succeed");

        for (li = 0; li < sizeof(kLocaleCases) / sizeof(kLocaleCases[0]); ++li)
        {
            sModeComputerStr = kLocaleCases[li].computer;
            sModeBlockedStr = kLocaleCases[li].blocked;
            sLastStatusText[0] = '\0';
            flagAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
            EndMenu(&sActiveMenu);
            RunTransition();
            CHECK(sLastStatusText[0] != '\0',
                  "worst-case locale banner must be populated");
            printf("OWNED_FLAG_BANNER %s %s\n",
                   kLocaleCases[li].locale,
                   sLastStatusText);
            EndMenu(&sActiveMenu);
            RunTransition();
        }
    }

    /* === Issue #610 regressions ========================================== */
    /* 1. Repeated RedrawMenu on Flag/Chapter must call ClearText so row text->x
     *    never accumulates across redraws, and worst-case pending turn T999>998
     *    stays strictly within the 17-tile statusText budget. */
    gPlaySt.chapterIndex = 127;
    gPlaySt.chapterTurnNumber = 999;
    sModeComputerStr = "CPU";
    sModeBlockedStr = "BLOCK";
    DebugToolsPhaseControl_Reset();
    CHECK(DebugToolsPhaseControl_RequestTurn(998) == DEBUGTOOLS_PHASE_CONTROL_OK,
          "queuing worst-case Turn -1 (999->998) must succeed");
    sLastStatusText[0] = '\0';
    flagAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
    EndMenu(&sActiveMenu);
    RunTransition();
    CHECK(strcmp(sLastStatusText, "C127 T999>998") == 0,
          "worst-case pending turn must render compactly as C127 T999>998");
    printf("OWNED_FLAG_PENDING_TURN_BANNER %s\n", sLastStatusText);
    CHECK(sRowColors[1] == TEXT_COLOR_SYSTEM_WHITE
          && sRowColors[2] == TEXT_COLOR_SYSTEM_GREEN,
          "pending Turn -1 must highlight Apply Turn -1 in green");
    EndMenu(&sActiveMenu);
    RunTransition();

    gPlaySt.chapterIndex = 2;
    gPlaySt.chapterTurnNumber = 7;
    DebugToolsPhaseControl_Reset();
    CHECK(DebugToolsPhaseControl_RequestTurn(8) == DEBUGTOOLS_PHASE_CONTROL_OK,
          "queuing Turn +1 (7->8) must succeed");
    sLastStatusText[0] = '\0';
    flagAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
    EndMenu(&sActiveMenu);
    RunTransition();
    CHECK(strcmp(sLastStatusText, "C2 T7>8") == 0,
          "pending Turn +1 must be visible in Flag/Chapter banner as C2 T7>8");
    CHECK(sRowColors[1] == TEXT_COLOR_SYSTEM_GREEN
          && sRowColors[2] == TEXT_COLOR_SYSTEM_WHITE,
          "pending Turn +1 must highlight Apply Turn +1 in green");
    {
        int baseX[8];
        int r;
        int iter;

        for (r = 0; r < 8; ++r)
            baseX[r] = sTextDrawRowX[r];
        for (iter = 0; iter < 8; ++iter)
            RedrawMenu(&sActiveMenu);
        for (r = 0; r < 8; ++r)
        {
            CHECK(sTextDrawRowX[r] == baseX[r],
                  "repeated RedrawMenu on Flag/Chapter must never accumulate text->x");
        }
    }
    EndMenu(&sActiveMenu);
    RunTransition();
    DebugToolsPhaseControl_Reset();

    /* 2. Prep Screen (no gProcScr_PlayerPhase) and non-blue phases disable
     *    Flag/Chapter phase-control rows 1..6 while keeping Toggle Flag (0)
     *    and Back (7) enabled. */
    sHasPlayerPhaseProc = 0;
    CHECK(gDebugToolsFlagMenuDef.menuItems[0].isAvailable(
              &gDebugToolsFlagMenuDef.menuItems[0], 0) == MENU_ENABLED,
          "Flag toggle must stay enabled on Prep Screen");
    for (i = 1; i <= 6; ++i)
    {
        CHECK(gDebugToolsFlagMenuDef.menuItems[i].isAvailable(
                  &gDebugToolsFlagMenuDef.menuItems[i], i) == MENU_DISABLED,
              "phase-control rows 1..6 must be MENU_DISABLED on Prep Screen");
    }
    sHasPlayerPhaseProc = 1;

    /* 3. Diagnostics State & Engine: redraw after RefreshSnapshot() (mirroring
     *    sProc_Menu's PROC_SLEEP(0) yield before RedrawMenu) and verify real
     *    captured clock (42), labeled N/A on empty tile vs populated unit row,
     *    and bounded text->x across 8 consecutive Refresh calls. */
    {
        int pageSteps;

        sMapUnits[4][3] = 0; /* empty cursor tile -> unit/HP unavailable */
        for (pageSteps = 0; pageSteps < 8; ++pageSteps)
        {
            if (gDebugToolsHubMenuDef.onRPress != NULL)
                gDebugToolsHubMenuDef.onRPress(&sActiveMenu);
            if (DebugTools_IsMenuTransitionScheduled())
            {
                EndMenu(&sActiveMenu);
                RunTransition();
            }
            if (sActiveMenu.itemCount == 8
                && strcmp(sActiveMenu.menuItems[6]->def->name, "Refresh") == 0)
                break;
        }
        CHECK(strcmp(sActiveMenu.menuItems[6]->def->name, "Refresh") == 0,
              "cycling hub pages must reach State diagnostics view");
        /* Redraw now that DebugTools_OpenHubInternal() has finished
         * RefreshSnapshot() (real sProc_Menu draws on the next frame). */
        RedrawMenu(&sActiveMenu);
        CHECK(strstr(sDrawnRowText[0], "42") != NULL,
              "State row 0 must render real captured gameClockFrames (42)");
        CHECK(strcmp(sDrawnRowText[3], "U N/A") == 0,
              "State row 3 (empty tile) must render labeled 'U N/A'");
        CHECK(strcmp(sDrawnRowText[4], "HP N/A") == 0,
              "State row 4 (empty tile) must render labeled 'HP N/A'");
        {
            int refreshBaseX = sTextDrawRowX[6];
            int backBaseX = sTextDrawRowX[7];
            int iter;

            CHECK(refreshBaseX > 0 && backBaseX > 0,
                  "Refresh and Back rows must draw non-zero text width");
            for (iter = 0; iter < 8; ++iter)
            {
                sActiveMenu.menuItems[6]->def->onSelected(
                    &sActiveMenu, sActiveMenu.menuItems[6]);
            }
            CHECK(sTextDrawRowX[6] == refreshBaseX,
                  "8x Refresh on State must never accumulate text->x on Refresh row");
            CHECK(sTextDrawRowX[7] == backBaseX,
                  "8x Refresh on State must never accumulate text->x on Back row");
        }
        /* Positive control: place unit at cursor and Refresh -> rows 3 & 4
         * must now render real unit/HP values instead of N/A. */
        sMapUnits[4][3] = 1;
        sActiveMenu.menuItems[6]->def->onSelected(
            &sActiveMenu, sActiveMenu.menuItems[6]);
        CHECK(strstr(sDrawnRowText[3], "N/A") == NULL
                  && strstr(sDrawnRowText[4], "N/A") == NULL,
              "State rows 3 & 4 must render live unit/HP data when cursor is on a unit");
    }

    /* 4. Save State non-Title read-only banner preserves (S:<state>). */
    {
        const struct DebugToolsAction* saveAction = NULL;

        for (i = 0; i < DebugTools_GetRegisteredCount(); ++i)
        {
            if (DebugTools_GetRegisteredAction(i)->id == 9)
                saveAction = DebugTools_GetRegisteredAction(i);
        }
        CHECK(saveAction != NULL, "built-in Save State action must exist");
        sCanPrepareSaveFixture = 0;
        sLastStatusText[0] = '\0';
        saveAction->onSelected(&sActiveMenu, sActiveMenu.menuItems[0]);
        EndMenu(&sActiveMenu);
        RunTransition();
        CHECK(strstr(sLastStatusText, "(S:") != NULL,
              "non-Title Save State banner must retain inspected (S:<state>) code");
        EndMenu(&sActiveMenu);
        RunTransition();
    }

    EndMenu(&sActiveMenu);
    RunTransitionTwoPhase(0);

    printf("DEBUGTOOLS_MENUS_AND_FLAG_HOST_TEST: PASS\n");
    return 0;
}
