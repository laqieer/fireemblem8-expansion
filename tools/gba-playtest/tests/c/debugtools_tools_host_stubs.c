/*
 * Issue #11 closure -- host-test-only stub implementations for the small
 * set of GBA-hardware/menu-engine/unit/convoy/event-flag/RNG/save-format
 * symbols that src/debugtools_tools.c (and src/debugtools_registry.c,
 * linked alongside it) reference but this host test never needs the real
 * engine subsystem for (real unit/convoy/flag/RNG/save-format state is
 * owned by src/bmunit.c, src/bmcontainer.c, src/eventinfo.c, src/rng.c,
 * src/bmsave-lib.c -- each with their own deep proc/hardware/SRAM
 * dependency graphs well outside what a debug-tool-behavior host test
 * needs). Each fake below is small, test-controllable (via the
 * DebugToolsHostStub_Set* setters), and -- where the real semantics are
 * simple/pure -- mirrors the real implementation's own logic exactly
 * (SetUnitHp/SetUnitStatus's clamping, see src/bmunit.c) so the host test
 * still proves real behavioral semantics, not just call-count wiring.
 *
 * This file is never compiled into the actual GBA ROM (not referenced by
 * modern.mk/Makefile) and is not itself part of the debug-tools feature.
 */
#define _GNU_SOURCE

#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

#include "global.h"
#include "hardware.h"
#include "face.h"
#include "fontgrp.h"
#include "uimenu.h"
#include "proc.h"
#include "bmunit.h"
#include "bmmap.h"
#include "bmudisp.h"
#include "bmcontainer.h"
#include "bm.h"
#include "event.h"
#include "ekrbattle.h"
#include "playerphase.h"
#include "cp_common.h"
#include "eventinfo.h"
#include "rng.h"
#include "bmsave.h"
#include "save_format.h"
#include "expansion_autoplay.h"
#include "expansion_debugtools.h"
#include "expansion_debug_save_fixture.h"
#include "expansion_locale.h"
#ifdef MODERN
#include "expansion_msg_ids.h"
#endif
#include "debugtools_internal.h"

/* --- Hardware/menu stand-ins (mirrors debugtools_actions_host_stubs.c) - */

struct KeyStatusBuffer gDebugToolsToolsTestKeyStatus = {0};
struct KeyStatusBuffer * CONST_DATA gKeyStatusPtr = &gDebugToolsToolsTestKeyStatus;

struct LCDControlBuffer gLCDControlBuffer = {0};
static struct Font sDebugToolsToolsTestFont = {0};
struct Font* gActiveFont = &sDebugToolsToolsTestFont;

static u16 sToolsStubBgMaps[4][32 * 32];
u16 gPaletteBuffer[0x200] = {0};

void DebugToolsHostStub_FillBgMap(u16 value)
{
    int bg;
    int index;

    for (bg = 0; bg < 4; ++bg)
    {
        for (index = 0; index < 32 * 32; ++index)
            sToolsStubBgMaps[bg][index] = value;
    }
}

int DebugToolsHostStub_IsBgMapFilled(u16 value)
{
    int bg;
    int index;

    for (bg = 0; bg < 4; ++bg)
    {
        for (index = 0; index < 32 * 32; ++index)
        {
            if (sToolsStubBgMaps[bg][index] != value)
                return 0;
        }
    }

    return 1;
}

void DebugToolsHostStub_SetBgMapTile(int bg, int x, int y, u16 value)
{
    sToolsStubBgMaps[bg & 3][TILEMAP_INDEX(x, y)] = value;
}

u16 DebugToolsHostStub_GetBgMapTile(int bg, int x, int y)
{
    return sToolsStubBgMaps[bg & 3][TILEMAP_INDEX(x, y)];
}

int gDebugToolsToolsHostStubPutFaceChibiCallCount = 0;
int gDebugToolsToolsHostStubLastFaceChibiId = -1;
int gDebugToolsToolsHostStubLastFaceChibiChr = -1;
int gDebugToolsToolsHostStubLastFaceChibiPal = -1;
int gDebugToolsToolsHostStubLastFaceChibiFlipped = -1;
int gDebugToolsToolsHostStubBgSyncCallCount = 0;
int gDebugToolsToolsHostStubLastBgSyncMask = 0;
int gDebugToolsToolsHostStubStartFace2CallCount = 0;
int gDebugToolsToolsHostStubLastStartFaceId = -1;
int gDebugToolsToolsHostStubLastEyeControl = -1;
int gDebugToolsToolsHostStubFaceMouthInitCount = 0;
int gDebugToolsToolsHostStubFaceMouthLoopCount = 0;
char gDebugToolsToolsHostStubLastStatusLine[64] = {0};
char gDebugToolsToolsHostStubStatusLines[3][64] = {{0}};
int gDebugToolsToolsHostStubStatusLineTileWidths[3] = {0};
int gDebugToolsToolsHostStubStatusLineCount = 0;
int gDebugToolsToolsHostStubPutDrawTextCallCount = 0;
#ifdef MODERN
static ExpansionLocaleId sDebugToolsToolsLocale = EXPANSION_LOCALE_EN;
#endif

static struct FaceProc sDebugToolsToolsFakeFace;
static struct FaceBlinkProc sDebugToolsToolsFakeMouth;

static void DebugToolsHostStub_MapVram(void) __attribute__((constructor));

static void DebugToolsHostStub_MapVram(void)
{
    void* mapped;

    mapped = mmap(
        (void*)VRAM,
        VRAM_SIZE,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED,
        -1,
        0);
    if (mapped != (void*)VRAM)
        abort();
}

u16* BG_GetMapBuffer(int bg)
{
    return sToolsStubBgMaps[bg & 3];
}

void BG_Fill(void* tm, int fill)
{
    (void)tm;
    (void)fill;
}

void BG_EnableSyncByMask(int bgMask)
{
    gDebugToolsToolsHostStubBgSyncCallCount++;
    gDebugToolsToolsHostStubLastBgSyncMask = bgMask;
}

void PutFaceChibi(int faceId, u16* tilemap, int chr, int pal, s8 isFlipped)
{
    (void)tilemap;

    gDebugToolsToolsHostStubPutFaceChibiCallCount++;
    gDebugToolsToolsHostStubLastFaceChibiId = faceId;
    gDebugToolsToolsHostStubLastFaceChibiChr = chr;
    gDebugToolsToolsHostStubLastFaceChibiPal = pal;
    gDebugToolsToolsHostStubLastFaceChibiFlipped = isFlipped;
    *(u32*)(VRAM + chr * CHR_SIZE + 0x20) = 0xE1A2B3C4;
    gPaletteBuffer[pal * 0x10] = 0x1234;
    gPaletteBuffer[pal * 0x10 + 1] = 0x5678;
}

struct FaceProc* StartFace2(int slot, int faceId, int x, int y, int displayBits)
{
    (void)slot;
    (void)x;
    (void)y;

    memset(&sDebugToolsToolsFakeFace, 0, sizeof(sDebugToolsToolsFakeFace));
    memset(&sDebugToolsToolsFakeMouth, 0, sizeof(sDebugToolsToolsFakeMouth));
    sDebugToolsToolsFakeFace.faceId = faceId;
    sDebugToolsToolsFakeFace.displayBits = displayBits;
    sDebugToolsToolsFakeFace.oam2 = 0x120;
    sDebugToolsToolsFakeFace.unk_44 = &sDebugToolsToolsFakeMouth;
    sDebugToolsToolsFakeMouth.pFaceProc = &sDebugToolsToolsFakeFace;
    gDebugToolsToolsHostStubStartFace2CallCount++;
    gDebugToolsToolsHostStubLastStartFaceId = faceId;
    return &sDebugToolsToolsFakeFace;
}

void SetFaceEyeControl(struct FaceProc* face, int control)
{
    gDebugToolsToolsHostStubLastEyeControl = control;
    face->pBlinkProc = &sDebugToolsToolsFakeMouth;
}

int GetFaceDisplayBits(struct FaceProc* face)
{
    return face->displayBits;
}

void FaceMouth_Init(struct FaceBlinkProc* mouth)
{
    (void)mouth;
    gDebugToolsToolsHostStubFaceMouthInitCount++;
}

void FaceMouth_Loop(struct FaceBlinkProc* mouth)
{
    u32* tiles = (u32*)(
        VRAM + (((mouth->pFaceProc->oam2 + 28) & 0x3FF) * CHR_SIZE));
    u32 frame = mouth->blinkControl ? 0xC3020100 : 0xA1000102;

    tiles[1] = frame;
    tiles[9] = 0;
    tiles[17] = 0;
    tiles[25] = 0;
    gDebugToolsToolsHostStubFaceMouthLoopCount++;
}

void SetupDebugFontForBG(int bg, int tileDataOffset)
{
    (void)bg;
    (void)tileDataOffset;
}

void PrintDebugStringToBG(u16* bg, const char* asciiStr)
{
    (void)bg;
    strncpy(
        gDebugToolsToolsHostStubLastStatusLine,
        asciiStr,
        sizeof(gDebugToolsToolsHostStubLastStatusLine) - 1);
    gDebugToolsToolsHostStubLastStatusLine[
        sizeof(gDebugToolsToolsHostStubLastStatusLine) - 1] = '\0';
    if (gDebugToolsToolsHostStubStatusLineCount < 3)
    {
        strncpy(
            gDebugToolsToolsHostStubStatusLines[
                gDebugToolsToolsHostStubStatusLineCount],
            asciiStr,
            sizeof(gDebugToolsToolsHostStubStatusLines[0]) - 1);
        gDebugToolsToolsHostStubStatusLines[
            gDebugToolsToolsHostStubStatusLineCount][
                sizeof(gDebugToolsToolsHostStubStatusLines[0]) - 1] = '\0';
        gDebugToolsToolsHostStubStatusLineCount++;
    }
}

void PutDrawText(
    struct Text* text,
    u16* dest,
    int colorId,
    int x,
    int tileWidth,
    const char* string)
{
    (void)text;
    (void)dest;
    (void)colorId;
    (void)x;
    if (gDebugToolsToolsHostStubStatusLineCount < 3)
        gDebugToolsToolsHostStubStatusLineTileWidths[
            gDebugToolsToolsHostStubStatusLineCount] = tileWidth;
    gDebugToolsToolsHostStubPutDrawTextCallCount++;
    PrintDebugStringToBG(NULL, string);
}

char gDebugToolsToolsHostStubDrawnStrings[32][96];
int gDebugToolsToolsHostStubDrawnCount = 0;

void DebugToolsHostStub_ResetDrawnStrings(void)
{
    memset(gDebugToolsToolsHostStubDrawnStrings, 0,
        sizeof(gDebugToolsToolsHostStubDrawnStrings));
    gDebugToolsToolsHostStubDrawnCount = 0;
}

static void DebugToolsHostStub_RecordDrawnString(const char* string)
{
    if (string != NULL && gDebugToolsToolsHostStubDrawnCount < 32)
    {
        strncpy(
            gDebugToolsToolsHostStubDrawnStrings[gDebugToolsToolsHostStubDrawnCount],
            string,
            sizeof(gDebugToolsToolsHostStubDrawnStrings[0]) - 1);
        gDebugToolsToolsHostStubDrawnStrings[gDebugToolsToolsHostStubDrawnCount][
            sizeof(gDebugToolsToolsHostStubDrawnStrings[0]) - 1] = '\0';
        gDebugToolsToolsHostStubDrawnCount++;
    }
}

void Text_InsertDrawString(
    struct Text* text,
    int x,
    int colorId,
    const char* string)
{
    (void)text;
    (void)x;
    (void)colorId;
    DebugToolsHostStub_RecordDrawnString(string);
}

void Text_InsertDrawNumberOrBlank(
    struct Text* text,
    int x,
    int colorId,
    int number)
{
    (void)text;
    (void)x;
    (void)colorId;
    (void)number;
}

#ifdef MODERN
ExpansionLocaleId ExpansionLocale_GetCurrent(void)
{
    return sDebugToolsToolsLocale;
}

const char* ExpansionLocale_ResolveCurrent(ExpansionMsgId message)
{
    int isZh = (sDebugToolsToolsLocale == EXPANSION_LOCALE_ZH_HANS);

    switch (message)
    {
        case EXP_MSG_DEBUG_STATUS_TURN:
            return "TURN";

        case EXP_MSG_DEBUG_MODE_BLOCKED:
            return "BLOCK";

        case EXP_MSG_DEBUG_UNIT_CHARACTER:
            return isZh ? "\xE5\x8D\x95\xE4\xBD\x8D" : "Unit";

        case EXP_MSG_DEBUG_UNIT_CLASS:
            return isZh ? "\xE8\x81\x8C\xE4\xB8\x9A" : "Class";

        case EXP_MSG_DEBUG_UNIT_CLEAR_STATUS:
            return isZh ? "\xE7\xA1\xAE\xE8\xAE\xA4\xE6\xB8\x85\xE9\x99\xA4\xE7\x8A\xB6\xE6\x80\x81" : "Confirm Clear Status";

        case EXP_MSG_DEBUG_UNIT_AI_A:
            return "AI1";

        case EXP_MSG_DEBUG_UNIT_AI_B:
            return "AI2";

        case EXP_MSG_DEBUG_AI_IN_RANGE:
            return isZh ? "\xE8\x8C\x83\xE5\x9B\xB4\xE5\x86\x85\xE6\x94\xBB\xE5\x87\xBB" : "In Range";

        case EXP_MSG_DEBUG_AI_DO_NOTHING:
            return isZh ? "\xE4\xB8\x8D\xE8\xA1\x8C\xE5\x8A\xA8" : "Do Nothing";

        case EXP_MSG_DEBUG_AI_PURSUE:
            return isZh ? "\xE4\xB8\xBB\xE5\x8A\xA8\xE8\xBF\xBD\xE5\x87\xBB" : "Pursue";

        case EXP_MSG_DEBUG_AI_NEVER_MOVE:
            return isZh ? "\xE4\xB8\x8D\xE7\xA7\xBB\xE5\x8A\xA8" : "Never Move";

        case EXP_MSG_DEBUG_CONVOY_VIEW_ITEM:
            return isZh ? "\xE6\x9F\xA5\xE7\x9C\x8B" : "View";

        case EXP_MSG_DEBUG_CONVOY_EMPTY:
            return isZh ? "\xE7\xA9\xBA" : "Empty";

        default:
            return "CPU";
    }
}

char* GetStringFromIndex(int index)
{
    int isZh = (sDebugToolsToolsLocale == EXPANSION_LOCALE_ZH_HANS);

    if (index == 0x212)
        return isZh ? "\xE8\x89\xBE\xE7\x91\x9E\xE7\x8F\x82" : "Eirika";
    if (index == 0x2BE)
        return isZh ? "\xE9\xA2\x86\xE4\xB8\xBB" : "Lord";
    return "";
}

int GetStringTextLen(const char* str)
{
    int px = 0;

    if (str == NULL)
        return 0;
    if (strcmp(str, "Confirm Clear Status") == 0)
        return 88;
    while (*str != '\0')
    {
        unsigned char c = (unsigned char)*str;
        if ((c & 0xE0) == 0xE0 && str[1] != '\0' && str[2] != '\0')
        {
            px += 11;
            str += 3;
        }
        else
        {
            px += (c == ' ' ? 3 : ((c == 'W' || c == 'M') ? 8 : 5));
            str++;
        }
    }
    return px;
}

void DebugToolsHostStub_SetLocale(ExpansionLocaleId locale)
{
    sDebugToolsToolsLocale = locale;
}
#endif

u8 GetGameLock(void)
{
    return 1;
}

void DebugToolsHostStub_ResetStatusLines(void)
{
    memset(gDebugToolsToolsHostStubLastStatusLine, 0,
        sizeof(gDebugToolsToolsHostStubLastStatusLine));
    memset(gDebugToolsToolsHostStubStatusLines, 0,
        sizeof(gDebugToolsToolsHostStubStatusLines));
    memset(gDebugToolsToolsHostStubStatusLineTileWidths, 0,
        sizeof(gDebugToolsToolsHostStubStatusLineTileWidths));
    gDebugToolsToolsHostStubStatusLineCount = 0;
    gDebugToolsToolsHostStubPutDrawTextCallCount = 0;
}

void Text_DrawString(struct Text* text, const char* str)
{
    (void)text;
    DebugToolsHostStub_RecordDrawnString(str);
}

void PutText(struct Text* text, u16* dest)
{
    (void)text;
    (void)dest;
}

u8 MenuAlwaysEnabled(const struct MenuItemDef* def, int number)
{
    (void)def;
    (void)number;
    return 1;
}

u8 MenuCancelSelect(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)menu;
    (void)item;
    return 0;
}

struct Proc* EndMenu(struct MenuProc* proc)
{
    if (proc != NULL && proc->def != NULL && proc->def->onEnd != NULL)
        proc->def->onEnd(proc);

    return (struct Proc*)proc;
}

int gDebugToolsToolsHostStub_StartOrphanMenuCallCount = 0;
const struct MenuDef* gDebugToolsToolsHostStub_LastMenuDef = NULL;
static struct Proc sDebugToolsToolsTransitionProc;
static ProcPtr sDebugToolsToolsPendingTransition;

struct MenuProc* StartOrphanMenu(const struct MenuDef* def)
{
    gDebugToolsToolsHostStub_StartOrphanMenuCallCount++;
    gDebugToolsToolsHostStub_LastMenuDef = def;
    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd* script, ProcPtr parent)
{
    (void)parent;

    if (script == gProcScr_DebugToolsMenuTransition)
    {
        sDebugToolsToolsPendingTransition = &sDebugToolsToolsTransitionProc;
        return &sDebugToolsToolsTransitionProc;
    }

    return (ProcPtr)1;
}

void Proc_End(ProcPtr proc)
{
    (void)proc;
}

void DebugToolsHostStub_RunPendingTransition(void)
{
    ProcPtr proc = sDebugToolsToolsPendingTransition;

    sDebugToolsToolsPendingTransition = NULL;
    DebugTools_RunMenuTransition(proc);
}

/* --- Live-map ownership and conflict stand-ins ------------------------- */

struct ProcCmd gProcScr_PlayerPhase[] = {
    PROC_END
};

static int sDebugToolsToolsPlayerPhaseActive = 1;
static int sDebugToolsToolsEventActive = 0;
static int sDebugToolsToolsBattleEventActive = 0;
static int sDebugToolsToolsBattleActive = 0;
static struct Proc sDebugToolsToolsMapMainProc;
static struct Proc sDebugToolsToolsPlayerPhaseProc;

void PlayerPhase_MainIdle(ProcPtr proc)
{
    (void)proc;
}

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    if (script == gProcScr_DebugToolsMenuTransition)
        return sDebugToolsToolsPendingTransition;

    if (script == gProc_BMapMain)
        return &sDebugToolsToolsMapMainProc;

    if (script == gProcScr_PlayerPhase && sDebugToolsToolsPlayerPhaseActive)
        return &sDebugToolsToolsPlayerPhaseProc;

    return NULL;
}

s8 EventEngineExists(void)
{
    return sDebugToolsToolsEventActive;
}

int BattleEventEngineExists(void)
{
    return sDebugToolsToolsBattleEventActive;
}

int IsBattleDeamonActive(void)
{
    return sDebugToolsToolsBattleActive;
}

void DebugToolsHostStub_SetUnitEditContext(
    int playerPhaseActive,
    int eventActive,
    int battleEventActive,
    int battleActive)
{
    sDebugToolsToolsPlayerPhaseActive = playerPhaseActive;
    sDebugToolsToolsEventActive = eventActive;
    sDebugToolsToolsBattleEventActive = battleEventActive;
    sDebugToolsToolsBattleActive = battleActive;
}

void DebugToolsHostStub_SetPhaseBoundaryIdle(void)
{
    sDebugToolsToolsPlayerPhaseActive = 1;
    sDebugToolsToolsEventActive = 0;
    sDebugToolsToolsBattleEventActive = 0;
    sDebugToolsToolsBattleActive = 0;
    sDebugToolsToolsPlayerPhaseProc.proc_idleCb = PlayerPhase_MainIdle;
}

/* This driver links the real src/debugtools_registry.c alongside
 * src/debugtools_tools.c so the shared deferred return-to-hub path is the
 * real implementation -- but neither the
 * real launcher (src/debugtools_launcher.c) nor the real Weather/Fog
 * adapter (src/debugtools_actions.c) is linked here (out of scope for
 * this tools-focused driver), so their lazy-registration call sites still
 * need a stand-in. */
void DebugTools_RegisterBuiltinActions(void)
{
}

void DebugTools_RegisterChapter4PrepAction(void)
{
    /* Issue #11 closure: the real implementation (src/debugtools_launcher.c)
     * has its own dedicated host tests and is deliberately not linked
     * here; src/debugtools_registry.c's DebugTools_OpenHub calls this
     * function unconditionally, so a stand-in is needed here too. */
}

void DebugTools_RegisterWeatherFogActions(void)
{
}

static int sFakeSaveFixtureCanPrepare;
static int sFakeSaveFixtureContinueRequestCount;
static enum DebugSaveFixturePhase sFakeSaveFixturePhase =
    DEBUG_SAVE_FIXTURE_EMPTY;
static enum DebugSaveFixtureResult sFakeSaveFixtureResult =
    DEBUG_SAVE_FIXTURE_ERR_NOT_TITLE;
static struct DebugSaveFixturePreview sFakeSaveFixturePreview;

void DebugToolsHostStub_SetFakeSaveFixtureEnabled(int enabled)
{
    sFakeSaveFixtureCanPrepare = enabled;
    sFakeSaveFixtureContinueRequestCount = 0;
    sFakeSaveFixturePhase = DEBUG_SAVE_FIXTURE_EMPTY;
    sFakeSaveFixtureResult = DEBUG_SAVE_FIXTURE_ERR_NOT_TITLE;
    memset(&sFakeSaveFixturePreview, 0, sizeof(sFakeSaveFixturePreview));
}

int DebugToolsHostStub_GetFakeSaveFixtureContinueRequestCount(void)
{
    return sFakeSaveFixtureContinueRequestCount;
}

enum DebugSaveFixtureResult DebugSaveFixture_PrepareGame(
    enum DebugSaveFixtureGameSlot slot,
    const struct DebugSaveFixtureOverrides* overrides,
    struct DebugSaveFixturePreview* preview)
{
    (void)slot;
    (void)overrides;
    (void)preview;
    return DEBUG_SAVE_FIXTURE_ERR_NOT_TITLE;
}

enum DebugSaveFixtureResult DebugSaveFixture_PrepareLatestSuspend(
    const struct DebugSaveFixtureOverrides* overrides,
    struct DebugSaveFixturePreview* preview)
{
    if (!sFakeSaveFixtureCanPrepare)
        return DEBUG_SAVE_FIXTURE_ERR_NOT_TITLE;

    memset(&sFakeSaveFixturePreview, 0, sizeof(sFakeSaveFixturePreview));
    sFakeSaveFixturePreview.target.generation = 1;
    sFakeSaveFixturePreview.target.sourceKind =
        DEBUG_SAVE_FIXTURE_SOURCE_SUSPEND;
    sFakeSaveFixturePreview.target.sourceGameSlot =
        DEBUG_SAVE_FIXTURE_GAME_NONE;
    sFakeSaveFixturePreview.target.resolvedSuspendSlot =
        DEBUG_SAVE_FIXTURE_SUSPEND_ALTERNATE;
    sFakeSaveFixturePreview.overrides = *overrides;
    *preview = sFakeSaveFixturePreview;
    sFakeSaveFixturePhase = DEBUG_SAVE_FIXTURE_PREVIEW;
    sFakeSaveFixtureResult = DEBUG_SAVE_FIXTURE_OK;
    return DEBUG_SAVE_FIXTURE_OK;
}

enum DebugSaveFixtureResult DebugSaveFixture_Arm(
    const struct DebugSaveFixtureTarget* target)
{
    if (sFakeSaveFixturePhase != DEBUG_SAVE_FIXTURE_PREVIEW
        || target == NULL
        || target->generation
            != sFakeSaveFixturePreview.target.generation)
        return DEBUG_SAVE_FIXTURE_ERR_CONFIRMATION_ORDER;

    sFakeSaveFixturePhase = DEBUG_SAVE_FIXTURE_ARMED;
    sFakeSaveFixtureResult = DEBUG_SAVE_FIXTURE_OK;
    return DEBUG_SAVE_FIXTURE_OK;
}

enum DebugSaveFixtureResult DebugSaveFixture_RequestContinue(
    const struct DebugSaveFixtureTarget* target)
{
    if (sFakeSaveFixturePhase != DEBUG_SAVE_FIXTURE_ARMED
        || target == NULL
        || target->generation
            != sFakeSaveFixturePreview.target.generation)
        return DEBUG_SAVE_FIXTURE_ERR_CONFIRMATION_ORDER;

    sFakeSaveFixtureContinueRequestCount++;
    sFakeSaveFixturePhase = DEBUG_SAVE_FIXTURE_PENDING_CONTINUE;
    sFakeSaveFixtureResult = DEBUG_SAVE_FIXTURE_OK;
    return DEBUG_SAVE_FIXTURE_OK;
}

void DebugSaveFixture_Abort(enum DebugSaveFixtureAbortReason reason)
{
    (void)reason;
    sFakeSaveFixturePhase = DEBUG_SAVE_FIXTURE_EMPTY;
    sFakeSaveFixtureResult = DEBUG_SAVE_FIXTURE_OK;
}

int DebugSaveFixture_CanPrepare(void)
{
    return sFakeSaveFixtureCanPrepare;
}

int DebugSaveFixture_IsActive(void)
{
    return sFakeSaveFixturePhase == DEBUG_SAVE_FIXTURE_ACTIVE;
}

int DebugSaveFixture_IsPersistenceBlocked(void)
{
    return FALSE;
}

enum DebugSaveFixturePhase DebugSaveFixture_GetPhase(void)
{
    return sFakeSaveFixturePhase;
}

enum DebugSaveFixtureResult DebugSaveFixture_GetLastResult(void)
{
    return sFakeSaveFixtureResult;
}

const struct DebugSaveFixturePreview* DebugSaveFixture_GetPreview(void)
{
    if (sFakeSaveFixturePhase == DEBUG_SAVE_FIXTURE_EMPTY)
        return NULL;

    return &sFakeSaveFixturePreview;
}

void DebugTools_RegisterMusicPreviewAction(void)
{
}

void DebugTools_CleanupMusicPreview(void)
{
}

void DebugTools_RegisterFaceViewerAction(void)
{
}

void DebugTools_CleanupFaceViewer(void)
{
}

void DebugTools_RegisterWinChapterAction(void)
{
}

int DebugTools_CanTriggerChapterVictory(void)
{
    return 0;
}

int DebugTools_TriggerChapterVictoryFromOrigin(enum DebugToolsWinOrigin origin)
{
    (void)origin;
    return 0;
}

/* --- gPlaySt: DebugTools_PrepHotkeyCheck (src/debugtools_registry.c) and
 * this driver's own Flag-tool inspect assertions read
 * gPlaySt.chapterStateBits/chapterIndex. --------------------------------- */
struct PlaySt gPlaySt = {0};
struct BmSt gBmSt = {0};

enum
{
    DEBUGTOOLS_TOOLS_MAP_WIDTH = 8,
    DEBUGTOOLS_TOOLS_MAP_HEIGHT = 8
};

static u8 sDebugToolsToolsMapUnits[DEBUGTOOLS_TOOLS_MAP_HEIGHT][DEBUGTOOLS_TOOLS_MAP_WIDTH];
static u8* sDebugToolsToolsMapUnitRows[DEBUGTOOLS_TOOLS_MAP_HEIGHT] = {
    sDebugToolsToolsMapUnits[0],
    sDebugToolsToolsMapUnits[1],
    sDebugToolsToolsMapUnits[2],
    sDebugToolsToolsMapUnits[3],
    sDebugToolsToolsMapUnits[4],
    sDebugToolsToolsMapUnits[5],
    sDebugToolsToolsMapUnits[6],
    sDebugToolsToolsMapUnits[7],
};

struct Vec2 gBmMapSize = {
    DEBUGTOOLS_TOOLS_MAP_WIDTH,
    DEBUGTOOLS_TOOLS_MAP_HEIGHT
};
u8** gBmMapUnit = sDebugToolsToolsMapUnitRows;

/* The issue #124 request functions are linked into this existing
 * extended-tools fixture but not selected by its legacy tool cases. These
 * inert stable-player-phase seams keep the real source linkable without
 * turning this fixture into a second controller test. */
struct ProcCmd CONST_DATA gProc_BMapMain[] = { { 0 } };
struct ProcCmd gProcScr_Playerphase_0[] = { { 0 } };
struct ProcCmd CONST_DATA gProcScr_CpPhase[] = { { 0 } };
struct ProcCmd CONST_DATA gProcScr_BerserkCpPhase[] = { { 0 } };
struct ProcCmd CONST_DATA ProcScr_CamMove[] = { { 0 } };
struct Unit* gActiveUnit = NULL;
static struct ExpansionAutoplayTelemetry sDebugToolsToolsAutoplayTelemetry = {
    EXPANSION_BLUE_CONTROL_PLAYER,
    EXPANSION_AUTOPLAY_STATE_PLAYER_PHASE,
    EXPANSION_AUTOPLAY_FAILURE_NONE,
};

bool8 DoesBMXFADEExist(void)
{
    return 0;
}

enum ExpansionBlueControl ExpansionAutoplay_GetBlueControl(void)
{
    return EXPANSION_BLUE_CONTROL_PLAYER;
}

const struct ExpansionAutoplayTelemetry* ExpansionAutoplay_GetTelemetry(void)
{
    return &sDebugToolsToolsAutoplayTelemetry;
}

struct MuProc* GetUnitMu(struct Unit* unit)
{
    (void)unit;
    return NULL;
}

/* --- Unit inspector fakes -----------------------------------------------
 * GetUnitMaxHp/GetUnitCurrentHp/SetUnitHp/SetUnitStatus mirror
 * src/bmunit.c's own real clamping logic exactly (simple, pure struct
 * field access -- see that file's inline definitions) so this host test
 * proves real HP-clamp/status-clear semantics, not just call wiring.
 * GetUnitFromCharId is the one genuinely fake lookup: test-controllable
 * via DebugToolsHostStub_SetFakeUnit, so both the "target found" and
 * "target not found" paths are directly, deterministically testable. */

static struct Unit sDebugToolsToolsFakeUnit;
static struct CharacterData sDebugToolsToolsFakeCharacter;
static struct ClassData sDebugToolsToolsFakeClass;
static int sDebugToolsToolsFakeUnitPresent = 0;
int gDebugToolsToolsHostStubRefreshEntityMapCount = 0;
int gDebugToolsToolsHostStubRenderMapCount = 0;
int gDebugToolsToolsHostStubRefreshUnitSpritesCount = 0;
int gDebugToolsToolsHostStubUnitCheckStatCapsCount = 0;
int gDebugToolsToolsHostStubChangeUnitAiCount = 0;
int gDebugToolsToolsHostStubLastAiA = -1;
int gDebugToolsToolsHostStubLastAiB = -1;

void DebugToolsHostStub_SetFakeUnit(int present, int curHp, int maxHp)
{
    memset(sDebugToolsToolsMapUnits, 0, sizeof(sDebugToolsToolsMapUnits));
    sDebugToolsToolsFakeUnitPresent = present;
    gBmSt.playerCursor.x = 2;
    gBmSt.playerCursor.y = 3;
    DebugToolsHostStub_SetUnitEditContext(1, 0, 0, 0);

    if (present)
    {
        memset(&sDebugToolsToolsFakeUnit, 0, sizeof(sDebugToolsToolsFakeUnit));
        memset(&sDebugToolsToolsFakeCharacter, 0, sizeof(sDebugToolsToolsFakeCharacter));
        memset(&sDebugToolsToolsFakeClass, 0, sizeof(sDebugToolsToolsFakeClass));
        sDebugToolsToolsFakeCharacter.number = 1;
        sDebugToolsToolsFakeCharacter.nameTextId = 0x212;
        sDebugToolsToolsFakeClass.number = 1;
        sDebugToolsToolsFakeClass.nameTextId = 0x2BE;
        sDebugToolsToolsFakeClass.maxHP = 60;
        sDebugToolsToolsFakeClass.maxPow = 30;
        sDebugToolsToolsFakeClass.maxSkl = 30;
        sDebugToolsToolsFakeClass.maxSpd = 30;
        sDebugToolsToolsFakeClass.maxDef = 30;
        sDebugToolsToolsFakeClass.maxRes = 30;
        sDebugToolsToolsFakeClass.maxCon = 25;
        sDebugToolsToolsFakeClass.baseCon = 5;
        sDebugToolsToolsFakeClass.baseMov = 5;
        sDebugToolsToolsFakeUnit.pCharacterData = &sDebugToolsToolsFakeCharacter;
        sDebugToolsToolsFakeUnit.pClassData = &sDebugToolsToolsFakeClass;
        sDebugToolsToolsFakeUnit.index = 1;
        sDebugToolsToolsFakeUnit.xPos = 2;
        sDebugToolsToolsFakeUnit.yPos = 3;
        sDebugToolsToolsFakeUnit.curHP = (s8)curHp;
        sDebugToolsToolsFakeUnit.maxHP = (s8)maxHp;
        sDebugToolsToolsFakeUnit.pow = 5;
        sDebugToolsToolsFakeUnit.skl = 6;
        sDebugToolsToolsFakeUnit.spd = 7;
        sDebugToolsToolsFakeUnit.def = 8;
        sDebugToolsToolsFakeUnit.res = 9;
        sDebugToolsToolsFakeUnit.lck = 10;
        sDebugToolsToolsMapUnits[3][2] = 1;
    }
}

struct Unit* DebugToolsHostStub_GetFakeUnit(void)
{
    return &sDebugToolsToolsFakeUnit;
}

struct ClassData* DebugToolsHostStub_GetFakeClass(void)
{
    return &sDebugToolsToolsFakeClass;
}

void DebugToolsHostStub_SetCursor(int x, int y)
{
    gBmSt.playerCursor.x = x;
    gBmSt.playerCursor.y = y;
}

void DebugToolsHostStub_MoveFakeUnit(int x, int y)
{
    if (sDebugToolsToolsFakeUnit.xPos >= 0
        && sDebugToolsToolsFakeUnit.xPos < DEBUGTOOLS_TOOLS_MAP_WIDTH
        && sDebugToolsToolsFakeUnit.yPos >= 0
        && sDebugToolsToolsFakeUnit.yPos < DEBUGTOOLS_TOOLS_MAP_HEIGHT)
        sDebugToolsToolsMapUnits[sDebugToolsToolsFakeUnit.yPos][sDebugToolsToolsFakeUnit.xPos] = 0;

    sDebugToolsToolsFakeUnit.xPos = x;
    sDebugToolsToolsFakeUnit.yPos = y;
    if (x >= 0 && x < DEBUGTOOLS_TOOLS_MAP_WIDTH
        && y >= 0 && y < DEBUGTOOLS_TOOLS_MAP_HEIGHT)
        sDebugToolsToolsMapUnits[y][x] = (u8)sDebugToolsToolsFakeUnit.index;
}

struct Unit* GetUnitFromCharId(int characterNumber)
{
    (void)characterNumber;

    if (!sDebugToolsToolsFakeUnitPresent)
        return NULL;

    return &sDebugToolsToolsFakeUnit;
}

struct Unit* GetUnit(int slot)
{
    if (!sDebugToolsToolsFakeUnitPresent
        || slot != (u8)sDebugToolsToolsFakeUnit.index)
        return NULL;

    return &sDebugToolsToolsFakeUnit;
}

const struct CharacterData* GetCharacterData(int characterNumber)
{
    if (characterNumber != sDebugToolsToolsFakeCharacter.number)
        return NULL;

    return &sDebugToolsToolsFakeCharacter;
}

const struct ClassData* GetClassData(int classNumber)
{
    if (classNumber != sDebugToolsToolsFakeClass.number)
        return NULL;

    return &sDebugToolsToolsFakeClass;
}

int GetUnitMaxHp(struct Unit* unit)
{
    return unit->maxHP;
}

int GetUnitCurrentHp(struct Unit* unit)
{
    return unit->curHP;
}

void SetUnitHp(struct Unit* unit, int value)
{
    unit->curHP = (s8)value;

    if (unit->curHP > GetUnitMaxHp(unit))
        unit->curHP = (s8)GetUnitMaxHp(unit);
}

void SetUnitStatus(struct Unit* unit, int status)
{
    if (status == 0)
    {
        unit->statusIndex = 0;
        unit->statusDuration = 0;
    }
    else
    {
        unit->statusIndex = (u8)status;
        unit->statusDuration = 5;
    }
}

void UnitCheckStatCaps(struct Unit* unit)
{
    gDebugToolsToolsHostStubUnitCheckStatCapsCount++;

    if (unit->maxHP > 60)
        unit->maxHP = 60;
    if (unit->pow > unit->pClassData->maxPow)
        unit->pow = unit->pClassData->maxPow;
    if (unit->skl > unit->pClassData->maxSkl)
        unit->skl = unit->pClassData->maxSkl;
    if (unit->spd > unit->pClassData->maxSpd)
        unit->spd = unit->pClassData->maxSpd;
    if (unit->def > unit->pClassData->maxDef)
        unit->def = unit->pClassData->maxDef;
    if (unit->res > unit->pClassData->maxRes)
        unit->res = unit->pClassData->maxRes;
    if (unit->lck > 30)
        unit->lck = 30;
}

void ChangeUnitAi(struct Unit* unit, u8 aiA, u8 aiB, u8 unused)
{
    (void)unused;
    gDebugToolsToolsHostStubChangeUnitAiCount++;
    gDebugToolsToolsHostStubLastAiA = aiA;
    gDebugToolsToolsHostStubLastAiB = aiB;

    if (unit->state & (US_HIDDEN | US_DEAD))
        return;

    if (aiA != AI_A_INVALID)
    {
        unit->ai1 = aiA;
        unit->ai_a_pc = 0;
    }

    if (aiB != AI_B_INVALID)
    {
        unit->ai2 = aiB;
        unit->ai_b_pc = 0;
        if (aiB == AI_B_0C)
            unit->aiFlags |= AI_UNIT_FLAG_3;
    }
}

void RefreshEntityBmMaps(void)
{
    gDebugToolsToolsHostStubRefreshEntityMapCount++;
}

void RenderBmMap(void)
{
    gDebugToolsToolsHostStubRenderMapCount++;
}

void RefreshUnitSprites(void)
{
    gDebugToolsToolsHostStubRefreshUnitSpritesCount++;
}

/* --- Convoy inspector fakes ---------------------------------------------
 * A small test-controllable item count/capacity, mirroring
 * src/bmcontainer.c's own AddItemToConvoy contract (returns -1 without
 * mutating anything when full). */

static int sDebugToolsToolsFakeConvoyCount = 0;
static int sDebugToolsToolsFakeConvoyFull = 0;
static u16 sDebugToolsToolsFakeConvoyItems[100] = {0};
int gDebugToolsToolsHostStubLastConvoyAddedItem = 0;

static struct ItemData sDebugToolsToolsFakeItemTable[0xCE];
static int sDebugToolsToolsFakeItemTableInit = 0;

static void DebugToolsHostStub_EnsureItemTable(void)
{
    if (sDebugToolsToolsFakeItemTableInit)
        return;
    sDebugToolsToolsFakeItemTableInit = 1;
    memset(sDebugToolsToolsFakeItemTable, 0, sizeof(sDebugToolsToolsFakeItemTable));
    sDebugToolsToolsFakeItemTable[0x01].number = 0x01;
    sDebugToolsToolsFakeItemTable[0x01].nameTextId = 0x0354;
    sDebugToolsToolsFakeItemTable[0x01].maxUses = 46;
    sDebugToolsToolsFakeItemTable[0x6C].number = 0x6C;
    sDebugToolsToolsFakeItemTable[0x6C].nameTextId = 0x03C0;
    sDebugToolsToolsFakeItemTable[0x6C].maxUses = 3;
    sDebugToolsToolsFakeItemTable[0x6D].number = 0x6D;
    sDebugToolsToolsFakeItemTable[0x6D].nameTextId = 0x03C1;
    sDebugToolsToolsFakeItemTable[0x6D].maxUses = 3;
    sDebugToolsToolsFakeItemTable[0x6E].number = 0x6E;
    sDebugToolsToolsFakeItemTable[0x6E].nameTextId = 0x03C2;
    sDebugToolsToolsFakeItemTable[0x6E].maxUses = 45;
}

const struct ItemData* GetItemData(int itemIndex)
{
    DebugToolsHostStub_EnsureItemTable();
    if (itemIndex < 0 || itemIndex >= (int)(sizeof(sDebugToolsToolsFakeItemTable) / sizeof(sDebugToolsToolsFakeItemTable[0])))
        return NULL;
    return &sDebugToolsToolsFakeItemTable[itemIndex];
}

int MakeNewItem(int item)
{
    const struct ItemData* data = GetItemData(item & 0xFF);
    if (data == NULL || data->number == 0)
        return item & 0xFF;
    return (item & 0xFF) | ((int)data->maxUses << 8);
}

int GetItemUses(int item)
{
    return (item >> 8) & 0xFF;
}

char* GetItemName(int item)
{
    int id = item & 0xFF;
#ifdef MODERN
    int isZh = (sDebugToolsToolsLocale == EXPANSION_LOCALE_ZH_HANS);
#else
    int isZh = 0;
#endif
    if (id == 0x01)
        return isZh ? "\xE9\x93\x81\xE5\x89\x91" : "Iron Sword";
    if (id == 0x6C)
        return isZh ? "\xE4\xBC\xA4\xE8\x8D\xAF" : "Vulnerary";
    if (id == 0x6D)
        return isZh ? "\xE7\x89\xB9\xE6\x95\x88\xE8\x8D\xAF" : "Elixir";
    if (id == 0x6E)
        return isZh
            ? "\xE4\xBC\xA0\xE8\xAF\xB4\xE4\xB8\xAD\xE7\x9A\x84\xE8\xB6\x85\xE7\xBA\xA7\xE6\x97\xA0\xE6\x95\x8C\xE7\xA5\x9E\xE5\x9C\xA3\xE9\x95\xBF\xE5\x89\x91"
            : "WWWWWWWWWWWWWWWWWWWW";
    return "Item";
}

char* GetUnitStatusName(struct Unit* unit)
{
#ifdef MODERN
    int isZh = (sDebugToolsToolsLocale == EXPANSION_LOCALE_ZH_HANS);
#else
    int isZh = 0;
#endif
    if (unit == NULL || unit->statusIndex == 0)
        return "--";
    if (unit->statusIndex == UNIT_STATUS_SLEEP)
        return isZh ? "\xE7\x9D\xA1\xE7\x9C\xA0" : "Sleep";
    if (unit->statusIndex == UNIT_STATUS_BERSERK)
        return isZh ? "\xE7\x8B\x82\xE6\x9A\xB4" : "Berserk";
    return isZh ? "\xE4\xB8\xAD\xE6\xAF\x92" : "Poison";
}

u16* GetConvoyItemArray(void)
{
    return sDebugToolsToolsFakeConvoyItems;
}

void DebugToolsHostStub_SetFakeConvoy(int count, int full)
{
    int i;
    sDebugToolsToolsFakeConvoyCount = count;
    sDebugToolsToolsFakeConvoyFull = full;
    memset(sDebugToolsToolsFakeConvoyItems, 0, sizeof(sDebugToolsToolsFakeConvoyItems));
    for (i = 0; i < count && i < 100; ++i)
        sDebugToolsToolsFakeConvoyItems[i] = (u16)MakeNewItem(0x6C);
}

int GetConvoyItemCount(void)
{
    return sDebugToolsToolsFakeConvoyCount;
}

int AddItemToConvoy(int item)
{
    gDebugToolsToolsHostStubLastConvoyAddedItem = item;

    if (sDebugToolsToolsFakeConvoyFull)
        return -1;

    if (sDebugToolsToolsFakeConvoyCount < 100)
        sDebugToolsToolsFakeConvoyItems[sDebugToolsToolsFakeConvoyCount] = (u16)item;
    sDebugToolsToolsFakeConvoyCount++;
    return sDebugToolsToolsFakeConvoyCount - 1;
}

/* --- Flag/chapter/event state fakes --------------------------------------
 * A small fixed-size chapter-scoped flag bit array, matching the real
 * GetChapterFlagBitsSize() == 5 (40 bits) exactly. */

static u8 sDebugToolsToolsFakeChapterFlagBits[5];

void DebugToolsHostStub_ClearFakeFlags(void)
{
    memset(sDebugToolsToolsFakeChapterFlagBits, 0, sizeof(sDebugToolsToolsFakeChapterFlagBits));
}

void SetFlag(int flag)
{
    sDebugToolsToolsFakeChapterFlagBits[flag / 8] |= (u8)(1 << (flag % 8));
}

void ClearFlag(int flag)
{
    sDebugToolsToolsFakeChapterFlagBits[flag / 8] &= (u8)~(1 << (flag % 8));
}

bool CheckFlag(int flag)
{
    return (sDebugToolsToolsFakeChapterFlagBits[flag / 8] >> (flag % 8)) & 1;
}

int GetChapterFlagBitsSize(void)
{
    return 5;
}

/* --- RNG inspect/control fakes -------------------------------------------
 * Test-controllable seed state; InitRN/SetLCGRNValue/AdvanceGetLCGRNValue
 * are wired so a reseed is directly observable (the new seed value is
 * mirrored into seeds[0]), without reimplementing the real LCG/Fibonacci
 * generator math src/rng.c owns. */

static u16 sDebugToolsToolsFakeRngSeeds[3] = {0x1111, 0x2222, 0x3333};
static s32 sDebugToolsToolsFakeLcgValue = 0;

void StoreRNState(u16* seeds)
{
    seeds[0] = sDebugToolsToolsFakeRngSeeds[0];
    seeds[1] = sDebugToolsToolsFakeRngSeeds[1];
    seeds[2] = sDebugToolsToolsFakeRngSeeds[2];
}

void LoadRNState(const u16* seeds)
{
    sDebugToolsToolsFakeRngSeeds[0] = seeds[0];
    sDebugToolsToolsFakeRngSeeds[1] = seeds[1];
    sDebugToolsToolsFakeRngSeeds[2] = seeds[2];
}

void SetLCGRNValue(s32 seed)
{
    sDebugToolsToolsFakeLcgValue = seed;
}

unsigned AdvanceGetLCGRNValue(void)
{
    return (unsigned)sDebugToolsToolsFakeLcgValue;
}

void InitRN(s32 seed)
{
    sDebugToolsToolsFakeRngSeeds[0] = (u16)seed;
    sDebugToolsToolsFakeRngSeeds[1] = (u16)(seed + 1);
    sDebugToolsToolsFakeRngSeeds[2] = (u16)(seed + 2);
}

int NextRN(void) { return 0; }
void InitRN_Unused(void) {}
int NextRN_100(void) { return 0; }
int NextRN_N(int max) { (void)max; return 0; }
s8 Roll1RN(int threshold) { (void)threshold; return 0; }
s8 Roll2RN(int threshold) { (void)threshold; return 0; }

/* --- Save compatibility/state inspection fakes --------------------------- */

static enum SaveCompatState sDebugToolsToolsFakeSaveCompatState = SAVE_COMPAT_CURRENT;

void DebugToolsHostStub_SetFakeSaveCompatState(enum SaveCompatState state)
{
    sDebugToolsToolsFakeSaveCompatState = state;
}

enum SaveCompatState ClassifySramSaveCompat(void)
{
    return sDebugToolsToolsFakeSaveCompatState;
}
