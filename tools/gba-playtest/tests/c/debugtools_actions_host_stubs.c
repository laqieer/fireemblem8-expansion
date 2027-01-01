/*
 * Issue #11 slice 2 -- host-test-only stub implementations for the small
 * set of GBA-hardware/menu-engine/proc/dormant-bmdebug symbols that
 * src/debugtools_actions.c references but this host test never actually
 * needs to execute for real (menu construction/rendering, hardware key
 * polling, the real ProcScr_DebugMonitor script, and the real dormant
 * DebugMenu_Weather.../DebugMenu_Fog... bodies in src/bmdebug.c). These stubs
 * exist ONLY so the real, unmodified src/debugtools_actions.c (and the
 * real, unmodified src/debugtools_registry.c linked alongside it) can be
 * compiled and linked with a native host compiler (see
 * tools/gba-playtest/tests/test_debugtools_registry.py) to exercise the
 * Weather/Fog adapter's registration/wiring/lifecycle logic with real
 * executed code instead of source-text pattern matching alone.
 *
 * Proc_Find/Proc_Start/Proc_EndEach and StartOrphanMenu are instrumented
 * (call counts + last-argument capture) rather than merely stubbed inert,
 * so the driver can assert exactly which proc/menu APIs the adapter calls
 * and with which arguments -- in particular, that the Weather action only
 * starts ProcScr_DebugMonitor when none is already alive, that its onEnd
 * only ever ends an instance it itself started, and that the Fog action
 * never touches ProcScr_DebugMonitor/Proc_EndEach at all.
 *
 * This file is never compiled into the actual GBA ROM (not referenced by
 * modern.mk/Makefile) and is not itself part of the debug-tools feature.
 */
#include "global.h"

#include "hardware.h"
#include "fontgrp.h"
#include "uimenu.h"
#include "proc.h"
#include "chapterdata.h"
#include "bmdebug.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"

struct KeyStatusBuffer gDebugToolsActionsTestKeyStatus = {0};
struct KeyStatusBuffer * CONST_DATA gKeyStatusPtr = &gDebugToolsActionsTestKeyStatus;

struct LCDControlBuffer gLCDControlBuffer = {0};
static struct Font sDebugToolsActionsTestFont = {0};
struct Font* gActiveFont = &sDebugToolsActionsTestFont;

/* Issue #11 closure: DebugTools_PrepHotkeyCheck (src/debugtools_registry.c)
 * now reads gPlaySt.chapterStateBits to observe a live prep screen --
 * a plain zero-initialized instance is enough for this Weather/Fog-
 * focused driver (PLAY_FLAG_PREPSCREEN simply reads as unset). */
struct PlaySt gPlaySt = {0};

static u16 sActionsStubBgMap[32 * 32];

u16* BG_GetMapBuffer(int bg)
{
    (void)bg;
    return sActionsStubBgMap;
}

void SetupDebugFontForBG(int bg, int tileDataOffset)
{
    (void)bg;
    (void)tileDataOffset;
}

void PrintDebugStringToBG(u16* bg, const char* asciiStr)
{
    (void)bg;
    (void)asciiStr;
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

/* --- StartOrphanMenu: captures the def pointer instead of discarding it,
 * so the driver can prove Weather/Fog's onSelected wired up exactly the
 * gDebugToolsWeatherMenuDef/gDebugToolsFogMenuDef sentinel -- never a
 * hand-rolled copy. --------------------------------------------------- */
int gDebugToolsActionsHostStub_StartOrphanMenuCallCount = 0;
const struct MenuDef* gDebugToolsActionsHostStub_LastMenuDef = NULL;

struct MenuProc* StartOrphanMenu(const struct MenuDef* def)
{
    gDebugToolsActionsHostStub_StartOrphanMenuCallCount++;
    gDebugToolsActionsHostStub_LastMenuDef = def;
    return NULL;
}

/* --- Proc engine: ProcScr_DebugMonitor only needs to exist as a
 * distinguishable pointer value for Proc_Find/Proc_Start/Proc_EndEach to
 * compare against below -- it is never actually scheduled/ticked here. */
struct ProcCmd CONST_DATA ProcScr_DebugMonitor[] = { { 0, 0, NULL } };

int gDebugToolsActionsHostStub_ProcFindCallCount = 0;
int gDebugToolsActionsHostStub_ProcStartCallCount = 0;
int gDebugToolsActionsHostStub_ProcEndEachCallCount = 0;
const struct ProcCmd* gDebugToolsActionsHostStub_LastStartedScript = NULL;
const struct ProcCmd* gDebugToolsActionsHostStub_LastEndEachScript = NULL;

static int sMonitorAlive = 0;
static struct Proc sTransitionProc;
static ProcPtr sPendingTransition;

void DebugToolsHostStub_SetMonitorAlive(int alive)
{
    sMonitorAlive = alive;
}

int DebugToolsHostStub_IsMonitorAlive(void)
{
    return sMonitorAlive;
}

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    gDebugToolsActionsHostStub_ProcFindCallCount++;

    if (script == ProcScr_DebugMonitor && sMonitorAlive)
        return (ProcPtr)1; /* any non-NULL "handle" */

    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd* script, ProcPtr parent)
{
    (void)parent;

    if (script == gProcScr_DebugToolsMenuTransition)
    {
        sPendingTransition = &sTransitionProc;
        return &sTransitionProc;
    }

    gDebugToolsActionsHostStub_ProcStartCallCount++;
    gDebugToolsActionsHostStub_LastStartedScript = script;
    sMonitorAlive = 1;
    return (ProcPtr)1;
}

void DebugToolsHostStub_RunPendingTransition(void)
{
    ProcPtr proc = sPendingTransition;

    sPendingTransition = NULL;
    DebugTools_RunMenuTransition(proc);
}

void Proc_EndEach(const struct ProcCmd* script)
{
    gDebugToolsActionsHostStub_ProcEndEachCallCount++;
    gDebugToolsActionsHostStub_LastEndEachScript = script;
    sMonitorAlive = 0;
}

void Proc_End(ProcPtr proc)
{
    (void)proc;
}

/* --- Instrumented Weather / Fog engine helpers ------------------------ */
int gDebugToolsActionsHostStub_SetWeatherCallCount = 0;
unsigned gDebugToolsActionsHostStub_LastWeatherId = 0xFFu;
int gDebugToolsActionsHostStub_UpdateFogCallCount = 0;
int gDebugToolsActionsHostStub_LastFogRange = -1;
int gDebugToolsActionsHostStub_BmxfadeActive = 0;
int gDebugToolsActionsHostStub_LastDrawnMsgIds[4] = {0, 0, 0, 0};
int gDebugToolsActionsHostStub_LastDrawnMsgCount = 0;
char gDebugToolsActionsHostStub_LastDrawnBlueText[64] = "";

static struct ROMChapterData sStubChapterData = {0};

void DebugToolsHostStub_SetInitialFogLevel(int level)
{
    sStubChapterData.initialFogLevel = (u8)level;
}

void DebugToolsHostStub_ResetDrawCapture(void)
{
    gDebugToolsActionsHostStub_LastDrawnMsgCount = 0;
    gDebugToolsActionsHostStub_LastDrawnBlueText[0] = '\0';
}

const struct ROMChapterData* GetROMChapterStruct(unsigned chIndex)
{
    (void)chIndex;
    return &sStubChapterData;
}

void SetWeather(unsigned weatherId)
{
    gDebugToolsActionsHostStub_SetWeatherCallCount++;
    gDebugToolsActionsHostStub_LastWeatherId = weatherId;
    gPlaySt.chapterWeatherId = (u8)weatherId;
}

void UpdateMapViewWithFog(int visionRange)
{
    gDebugToolsActionsHostStub_UpdateFogCallCount++;
    gDebugToolsActionsHostStub_LastFogRange = visionRange;
    gPlaySt.chapterVisionRange = (u8)visionRange;
}

bool8 DoesBMXFADEExist(void)
{
    return (bool8)gDebugToolsActionsHostStub_BmxfadeActive;
}

char* GetStringFromIndex(int index)
{
    if (gDebugToolsActionsHostStub_LastDrawnMsgCount < 4)
        gDebugToolsActionsHostStub_LastDrawnMsgIds[
            gDebugToolsActionsHostStub_LastDrawnMsgCount++] = index;

    if (index == 0x0849)
        return "ON";
    if (index == 0x084A)
        return "OFF";
    if (index == 0x06B1)
        return "Clear";
    if (index == 0x06B2)
        return "Sand";
    if (index == 0x06B3)
        return "Snow";
    return "MSG";
}

void Text_InsertDrawString(
    struct Text* text, int x, int color, const char* string)
{
    (void)text;
    (void)x;
    if (color == TEXT_COLOR_SYSTEM_BLUE && string != NULL)
    {
        int i;
        for (i = 0; i < 63 && string[i] != '\0'; ++i)
            gDebugToolsActionsHostStub_LastDrawnBlueText[i] = string[i];
        gDebugToolsActionsHostStub_LastDrawnBlueText[i] = '\0';
    }
}

/* This driver links the real src/debugtools_registry.c alongside
 * src/debugtools_actions.c so DebugTools_OpenHub() (called from each
 * submenu's real onEnd) is the real implementation, not a stub -- but the
 * real launcher (src/debugtools_launcher.c) is deliberately not linked
 * here (out of scope for this driver), so its lazy-registration call site
 * still needs a stand-in. */
void DebugTools_RegisterBuiltinActions(void)
{
    /* Intentionally empty: this driver registers its own filler actions
     * directly (via DebugTools_RegisterAction) when it needs to prove the
     * "capacity remains <=9 including Chapter 2 launcher" boundary,
     * rather than depending on the real launcher module. */
}

void DebugTools_RegisterChapter4PrepAction(void)
{
    /* Issue #11 closure: the real implementation (src/debugtools_launcher.c)
     * has its own dedicated host tests and is deliberately not linked
     * here; src/debugtools_registry.c's DebugTools_OpenHub calls this
     * function unconditionally, so a stand-in is needed here too. */
}

void DebugTools_RegisterExtendedToolActions(void)
{
    /* Issue #11 closure: the real implementation (src/debugtools_tools.c)
     * has its own dedicated host tests and is deliberately not linked
     * here (out of scope for this Weather/Fog-focused driver), so its
     * lazy-registration call site (from DebugTools_OpenHub) still needs a
     * stand-in. */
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

void DebugToolsPhaseControl_Reset(void)
{
}
