#include "global.h"

#ifndef FE8_ARCHIVAL_BUILD
#include <string.h>
#include <stdio.h>

#include "proc.h"
#include "uimenu.h"
#include "fontgrp.h"
#include "hardware.h"
#include "bmunit.h"
#include "bmmap.h"
#include "bmitem.h"
#include "bmudisp.h"
#include "bmcontainer.h"
#include "event.h"
#include "ekrbattle.h"
#include "mu.h"
#include "playerphase.h"
#include "cp_common.h"
#include "eventinfo.h"
#include "id_space.h"
#include "rng.h"
#include "bmsave.h"
#include "save_format.h"
#include "expansion_debug_save_fixture.h"
#include "debug_save_fixture_internal.h"
#include "bm.h"
#include "expansion_autoplay.h"
#if defined(FE8_PORTRAIT_PACKAGE_RUNTIME_TEST)
#include "face.h"
#endif
#include "expansion_debugtools.h"
#include "debugtools_internal.h"
#if FE8_EXPANSION_STARTER_CONTENT
#include "expansion_starter_content.h"
#endif

#include "constants/characters.h"
#include "constants/items.h"
#include "constants/msg.h"

#ifdef MODERN
#include "statscreen.h"
#include "expansion_locale.h"
#include "expansion_msg_ids.h"
#define DEBUGTOOLS_LOCALIZED_TEXT(message, fallback) \
    ExpansionLocale_ResolveCurrent(message)
#else
#define DEBUGTOOLS_LOCALIZED_TEXT(message, fallback) (fallback)
#endif

/*
 * Issue #11 closure -- the five bounded, validated debug tools:
 *   5. Unit inspection/edit
 *   6. Convoy inspection/edit
 *   7. Flag/chapter/event state action
 *   8. RNG inspection/control
 *   9. Save compatibility/state inspection and volatile fixture continue
 *
 * Each is a single registry action using the shared deferred submenu owner.
 * Every mutation requires a bounded preview and a separate confirmation
 * input. Issue #125 extends action 5 through the same seam with cursor
 * selection and typed HP/stat/AI/status editors. Tool 9 remains read-only
 * except for the title-only volatile fixture preview/confirmation flow.
 *
 * No tool performs a raw/arbitrary address write. Fixed constants remain for
 * convoy/flag/RNG operations; the unit editor resolves a canonical live-map
 * unit through gBmMapUnit/GetUnit and revalidates its complete typed identity
 * immediately before each mutation. This file never edits
 * src/bmdebug.c, src/menu_def.c, or src/uidebug.c, and never touches
 * SRAM/any save-block struct directly. The Save State action delegates its
 * isolated fixture image/state machine to expansion_debug_save_fixture.h.
 */

#if FE8_EXPANSION_DEBUGTOOLS_ENABLED

#if defined(FE8_PORTRAIT_PACKAGE_RUNTIME_TEST)
EWRAM_DATA struct PortraitPackageRuntimeProbe gPortraitPackageRuntimeProbe = {0};
#endif

enum
{
    /* Follow Weather/Fog (0xE0-0xE1) and the unit editor (0xE2-0xF5)
     * without colliding with another debug menu override. */
    DEBUGTOOLS_UNIT_OVERRIDE_ID = 0xE2,
    DEBUGTOOLS_CONVOY_OVERRIDE_ID = 0xE3,
    DEBUGTOOLS_FLAG_OVERRIDE_ID = 0xE4,
    DEBUGTOOLS_RNG_OVERRIDE_ID = 0xE5,
    DEBUGTOOLS_UNIT_CURRENT_HP_OVERRIDE_ID = 0xE6,
    DEBUGTOOLS_UNIT_MAX_HP_OVERRIDE_ID = 0xE7,
    DEBUGTOOLS_UNIT_POWER_OVERRIDE_ID = 0xE8,
    DEBUGTOOLS_UNIT_SKILL_OVERRIDE_ID = 0xE9,
    DEBUGTOOLS_UNIT_SPEED_OVERRIDE_ID = 0xEA,
    DEBUGTOOLS_UNIT_DEFENSE_OVERRIDE_ID = 0xEB,
    DEBUGTOOLS_UNIT_RESISTANCE_OVERRIDE_ID = 0xEC,
    DEBUGTOOLS_UNIT_LUCK_OVERRIDE_ID = 0xED,
    DEBUGTOOLS_UNIT_AI_A_OVERRIDE_ID = 0xEE,
    DEBUGTOOLS_UNIT_AI_B_OVERRIDE_ID = 0xEF,
    DEBUGTOOLS_UNIT_EDIT_HP_OVERRIDE_ID = 0xF0,
    DEBUGTOOLS_UNIT_EDIT_STATS_OVERRIDE_ID = 0xF1,
    DEBUGTOOLS_UNIT_EDIT_AI_OVERRIDE_ID = 0xF2,
    DEBUGTOOLS_UNIT_CLEAR_STATUS_OVERRIDE_ID = 0xF3,
    DEBUGTOOLS_UNIT_IDENTITY_OVERRIDE_ID = 0xF4,
    DEBUGTOOLS_UNIT_STATE_OVERRIDE_ID = 0xF5,
    DEBUGTOOLS_CONVOY_VIEW_OVERRIDE_ID = 0xFD
};

#define DEBUGTOOLS_CONVOY_TEST_ITEM ITEM_VULNERARY
#define DEBUGTOOLS_CONVOY_FAST_STEP 10

/* Highest valid chapter-scoped event-flag bit: GetChapterFlagBitsSize()
 * (src/eventinfo.c) is 5 bytes == 40 bits (indices 0-39), and
 * include/constants/event-flags.h documents indices 7-40 as free/scratch
 * (0-6 are real, meaningful gameplay flags). 39 is deliberately the
 * highest in-range bit, re-validated at every mutation site via
 * DEBUGTOOLS_ASSERT rather than trusted as a compile-time-only fact. */
#define DEBUGTOOLS_DEBUG_EVENT_FLAG_ID 39

SECTION("debugtools_contributor_data") static u16 sConvoySelectedItemId =
    DEBUGTOOLS_CONVOY_TEST_ITEM;
SECTION("debugtools_contributor_data") static u16 sConvoyBrowseSlot = 0;
SECTION("debugtools_contributor_data") static u16 sFlagSelectedId =
    DEBUGTOOLS_DEBUG_EVENT_FLAG_ID;

/* Arbitrary fixed debug reseed value, distinct from
 * DEBUGTOOLS_FASTBOOT_RNG_SEED (src/gamecontrol.c) so the two are never
 * confused in logs/tests. */
#define DEBUGTOOLS_TOOLS_RNG_SEED 0x1EE7C0DEu
#if defined(FE8_PORTRAIT_PACKAGE_RUNTIME_TEST)
#define DEBUGTOOLS_PORTRAIT_PROBE_FACE_ID 2
#define DEBUGTOOLS_PORTRAIT_PROBE_CHR 0x280
#define DEBUGTOOLS_PORTRAIT_PROBE_PAL 2

static u32 DebugToolsTools_ReadU32(const u16* values)
{
    return (u32)values[0] | ((u32)values[1] << 16);
}
#endif

#ifdef MODERN
static int DebugToolsTools_LocalizedMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    ClearText(&item->text);
    Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_WHITE);

    if (item->availability == MENU_DISABLED)
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GRAY);

    Text_DrawString(
        &item->text,
        ExpansionLocale_ResolveCurrent((ExpansionMsgId)item->def->helpMsgId));
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));

    return 0;
}

static void DebugToolsTools_LocalizeMenuItem(
    struct MenuItemDef* item,
    ExpansionMsgId message)
{
    item->helpMsgId = (u16)message;
    item->onDraw = DebugToolsTools_LocalizedMenuItemDraw;
}
#define DEBUGTOOLS_LOCALIZE_ITEM(item, message) \
    DebugToolsTools_LocalizeMenuItem((item), (message))

static int DebugToolsTools_UsesCjkText(void)
{
    ExpansionLocaleId locale = ExpansionLocale_GetCurrent();

    return locale == EXPANSION_LOCALE_JA || locale == EXPANSION_LOCALE_ZH_HANS;
}

static void DebugToolsTools_DrawCjkStatusLine(const char* text)
{
    BG_Fill(BG_GetMapBuffer(2), 0);
    PutDrawText(
        NULL,
        BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 1),
        TEXT_COLOR_SYSTEM_WHITE,
        0,
        DEBUGTOOLS_STATUS_TEXT_WIDTH_TILES,
        text);
    BG_EnableSyncByMask(BG2_SYNC_BIT);
    gLCDControlBuffer.dispcnt.bg2_on = 1;
}

static void DebugToolsTools_MenuOnInit(struct MenuProc* menu)
{
    char* status = DebugToolsDiagnostics_GetStatusBuffer();

    if (status != NULL)
        DebugToolsDiagnostics_DrawStatusText(menu, status);
}

static void DebugToolsTools_DrawCjkFlagStatus(
    const char* values,
    const char* redMode,
    const char* greenMode)
{
    BG_Fill(BG_GetMapBuffer(2), 0);
    PutDrawText(
        NULL,
        BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 1),
        TEXT_COLOR_SYSTEM_WHITE,
        0,
        DEBUGTOOLS_FLAG_STATUS_CJK_WIDTH_TILES,
        values);
    PutDrawText(
        NULL,
        BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 3),
        TEXT_COLOR_SYSTEM_WHITE,
        0,
        DEBUGTOOLS_FLAG_STATUS_CJK_WIDTH_TILES,
        redMode);
    PutDrawText(
        NULL,
        BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 5),
        TEXT_COLOR_SYSTEM_WHITE,
        0,
        DEBUGTOOLS_FLAG_STATUS_CJK_WIDTH_TILES,
        greenMode);
    BG_EnableSyncByMask(BG2_SYNC_BIT);
    gLCDControlBuffer.dispcnt.bg2_on = 1;
}

static void DebugToolsTools_FormatFlagStatus(
    char* values,
    char* redMode,
    char* greenMode);
static void DebugToolsTools_FormatOwnedFlagStatus(
    char* out,
    const char* redMode,
    const char* greenMode);
static void DebugToolsTools_ShowStatusLine(const char* text);
static void DebugToolsTools_DrawFlagStatus(
    const char* values,
    const char* redMode,
    const char* greenMode);
extern struct MenuDef CONST_DATA gDebugToolsUnitMenuDef;
static void DebugToolsTools_UnitMenuOnInit(struct MenuProc* menu)
{
    char buf[64];

    DebugToolsTools_MenuOnInit(menu);

    /* Place initial cursor on Confirm Heal to Full (row 2), skipping the
     * top read-only Character (row 0) and Class (row 1) header rows. */
    if (menu != NULL
        && menu->def == &gDebugToolsUnitMenuDef
        && menu->itemCount > 2
        && menu->itemCurrent < 2)
    {
        DrawMenuItemHover(menu, menu->itemCurrent, FALSE);
        menu->itemPrevious = menu->itemCurrent;
        menu->itemCurrent = 2;
        DrawMenuItemHover(menu, menu->itemCurrent, TRUE);
    }

    if (DebugToolsDiagnostics_GetActiveMenu() != NULL
        || !DebugToolsTools_UsesCjkText())
        return;

    if (gDebugToolsProbe.unitInspectTargetFound)
        sprintf(buf, "%s %d/%d",
            ExpansionLocale_ResolveCurrent(EXP_MSG_DEBUG_STATUS_UNIT_HP),
            (int)gDebugToolsProbe.unitInspectLastCurHp,
            (int)gDebugToolsProbe.unitInspectLastMaxHp);
    else
        sprintf(buf, "%s", ExpansionLocale_ResolveCurrent(
            EXP_MSG_DEBUG_STATUS_UNIT_UNAVAILABLE));

    DebugToolsTools_DrawCjkStatusLine(buf);
}

static void DebugToolsTools_ConvoyMenuOnInit(struct MenuProc* menu)
{
    char buf[64];

    DebugToolsTools_MenuOnInit(menu);
    if (DebugToolsDiagnostics_GetActiveMenu() != NULL
        || !DebugToolsTools_UsesCjkText())
        return;
    sprintf(buf, "%s %d/%d",
        ExpansionLocale_ResolveCurrent(EXP_MSG_DEBUG_STATUS_CONVOY),
        (int)gDebugToolsProbe.convoyLastItemCount,
        (int)CONVOY_ITEM_COUNT);
    DebugToolsTools_DrawCjkStatusLine(buf);
}

static void DebugToolsTools_FlagMenuOnInit(struct MenuProc* menu)
{
    char values[48];
    char redMode[32];
    char greenMode[32];

    DebugToolsTools_FormatFlagStatus(values, redMode, greenMode);
    if (DebugToolsDiagnostics_GetActiveMenu() != NULL)
    {
        char ownedStatus[64];

        DebugToolsTools_FormatOwnedFlagStatus(ownedStatus, redMode, greenMode);
        DebugToolsTools_ShowStatusLine(ownedStatus);
        DebugToolsDiagnostics_DrawStatusText(menu, ownedStatus);
        return;
    }

    DebugToolsTools_MenuOnInit(menu);
    DebugToolsTools_DrawFlagStatus(values, redMode, greenMode);
}

static void DebugToolsTools_RngMenuOnInit(struct MenuProc* menu)
{
    char buf[64];

    DebugToolsTools_MenuOnInit(menu);
    if (DebugToolsDiagnostics_GetActiveMenu() != NULL
        || !DebugToolsTools_UsesCjkText())
        return;
    sprintf(buf, "%s %04X",
        ExpansionLocale_ResolveCurrent(EXP_MSG_DEBUG_STATUS_RNG_SEED),
        (unsigned int)gDebugToolsProbe.rngInspectSeedSample0);
    DebugToolsTools_DrawCjkStatusLine(buf);
}

static void DebugToolsTools_SaveStateMenuOnInit(struct MenuProc* menu)
{
    char buf[64];

    DebugToolsTools_MenuOnInit(menu);
    if (DebugToolsDiagnostics_GetActiveMenu() != NULL
        || !DebugToolsTools_UsesCjkText())
        return;
    if (DebugSaveFixture_IsPersistenceBlocked())
        sprintf(buf, "%s",
            ExpansionLocale_ResolveCurrent(
                EXP_MSG_DEBUG_SAVE_FIXTURE_BLOCKED));
    else if (!DebugSaveFixture_CanPrepare())
        sprintf(buf, "%s",
            ExpansionLocale_ResolveCurrent(
                EXP_MSG_DEBUG_SAVE_FIXTURE_TITLE_ONLY));
    else
        sprintf(buf, "%s %d",
            ExpansionLocale_ResolveCurrent(EXP_MSG_DEBUG_STATUS_SAVE_STATE),
            (int)gDebugToolsProbe.saveCompatLastState);
    DebugToolsTools_DrawCjkStatusLine(buf);
}

#define DEBUGTOOLS_UNIT_MENU_ON_INIT DebugToolsTools_UnitMenuOnInit
#define DEBUGTOOLS_CONVOY_MENU_ON_INIT DebugToolsTools_ConvoyMenuOnInit
#define DEBUGTOOLS_FLAG_MENU_ON_INIT DebugToolsTools_FlagMenuOnInit
#define DEBUGTOOLS_RNG_MENU_ON_INIT DebugToolsTools_RngMenuOnInit
#define DEBUGTOOLS_SAVE_MENU_ON_INIT DebugToolsTools_SaveStateMenuOnInit
#else
#define DEBUGTOOLS_LOCALIZE_ITEM(item, message) ((void)0)
#define DEBUGTOOLS_UNIT_MENU_ON_INIT 0
#define DEBUGTOOLS_CONVOY_MENU_ON_INIT 0
#define DEBUGTOOLS_FLAG_MENU_ON_INIT 0
#define DEBUGTOOLS_RNG_MENU_ON_INIT 0
#define DEBUGTOOLS_SAVE_MENU_ON_INIT 0
static void DebugToolsTools_MenuOnInit(struct MenuProc* menu)
{
    char* status = DebugToolsDiagnostics_GetStatusBuffer();

    if (status != NULL)
        DebugToolsDiagnostics_DrawStatusText(menu, status);
}
#endif

static void DebugToolsTools_FormatFlagStatus(
    char* values,
    char* redMode,
    char* greenMode)
{
    DebugToolsPhaseControl_Sample();
    sprintf(values, "%s %d C:%d F:%d",
        DEBUGTOOLS_LOCALIZED_TEXT(EXP_MSG_DEBUG_STATUS_TURN, "TURN"),
        (int)gDebugToolsProbe.phaseControlTurnSample,
        (int)gDebugToolsProbe.chapterIndexSample,
        (int)gDebugToolsProbe.debugFlagLastValue);
#ifdef MODERN
    sprintf(redMode, "R:%s",
        ExpansionLocale_ResolveCurrent(
            gDebugToolsProbe.phaseControlRedModeSample
                    == DEBUGTOOLS_PHASE_CONTROL_BLOCKED
                ? EXP_MSG_DEBUG_MODE_BLOCKED
                : EXP_MSG_DEBUG_MODE_COMPUTER));
    sprintf(greenMode, "G:%s",
        ExpansionLocale_ResolveCurrent(
            gDebugToolsProbe.phaseControlGreenModeSample
                    == DEBUGTOOLS_PHASE_CONTROL_BLOCKED
                ? EXP_MSG_DEBUG_MODE_BLOCKED
                : EXP_MSG_DEBUG_MODE_COMPUTER));
#else
    sprintf(redMode, "R:%d", (int)gDebugToolsProbe.phaseControlRedModeSample);
    sprintf(greenMode, "G:%d", (int)gDebugToolsProbe.phaseControlGreenModeSample);
#endif
}

static void DebugToolsTools_CopyCompactModeToken(
    char* dst,
    size_t dstSize,
    const char* src)
{
    size_t out = 0;
    size_t i = 0;
    int maxCodepoints;
    int count = 0;

    if (dstSize == 0)
        return;
    if (src == NULL)
    {
        dst[0] = '\0';
        return;
    }

    /* Preserve the two-byte faction prefix ("R:" / "G:"). */
    while (i < 2 && src[i] != '\0' && out + 1 < dstSize)
        dst[out++] = src[i++];

    /* Keep worst-case "T999/127/1 R:XXXX G:XXXX" strictly <= 136px (17 tiles)
     * across every authored locale: cap Latin/ASCII mode words at 4 codepoints
     * (BLOCCO->BLOC, BLOQUE->BLOQ, BLOCK->BLOC) and CJK words at 2 codepoints
     * (never splitting multibyte UTF-8 sequences). */
    maxCodepoints = (((unsigned char)src[i]) >= 0xE0u) ? 2 : 4;
    while (src[i] != '\0' && count < maxCodepoints)
    {
        unsigned char c = (unsigned char)src[i];
        size_t seqLen = 1;

        if ((c & 0xF8u) == 0xF0u)
            seqLen = 4;
        else if ((c & 0xF0u) == 0xE0u)
            seqLen = 3;
        else if ((c & 0xE0u) == 0xC0u)
            seqLen = 2;

        if (out + seqLen >= dstSize)
            break;

        while (seqLen > 0 && src[i] != '\0')
        {
            dst[out++] = src[i++];
            seqLen--;
        }
        count++;
    }

    dst[out] = '\0';
}

static int DebugToolsPhaseControl_GetPendingTurn(int* turnOut);

static void DebugToolsTools_FormatOwnedFlagStatus(
    char* out,
    const char* redMode,
    const char* greenMode)
{
    char redCompact[16];
    char greenCompact[16];
    int pendingTurn = 0;

    DebugToolsTools_CopyCompactModeToken(
        redCompact, sizeof(redCompact), redMode);
    DebugToolsTools_CopyCompactModeToken(
        greenCompact, sizeof(greenCompact), greenMode);

    if (DebugToolsPhaseControl_GetPendingTurn(&pendingTurn))
    {
        /* A pending turn request exclusively occupies the single phase-control
         * slot (both factions remain COMPUTER, highlighted on rows 3 and 5).
         * Omitting redundant faction tokens guarantees worst-case "C127 T999>998"
         * stays well under the 128px interior / 17-tile statusText budget. */
        sprintf(out, "C%d T%d>%d",
            (int)gDebugToolsProbe.chapterIndexSample,
            (int)gDebugToolsProbe.phaseControlTurnSample,
            pendingTurn);
        return;
    }

    sprintf(out, "C%d T%d %s %s",
        (int)gDebugToolsProbe.chapterIndexSample,
        (int)gDebugToolsProbe.phaseControlTurnSample,
        redCompact,
        greenCompact);
}

static void DebugToolsTools_DrawFlagStatus(
    const char* values,
    const char* redMode,
    const char* greenMode)
{
#ifdef MODERN
    if (DebugToolsTools_UsesCjkText())
    {
        DebugToolsTools_DrawCjkFlagStatus(values, redMode, greenMode);
        return;
    }
#endif

    SetupDebugFontForBG(2, 0);
    PrintDebugStringToBG(
        BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 1),
        values);
    PrintDebugStringToBG(
        BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 3),
        redMode);
    PrintDebugStringToBG(
        BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 5),
        greenMode);
    gLCDControlBuffer.dispcnt.bg2_on = 1;
}

static void DebugToolsTools_ShowStatusLine(const char* text)
{
    char* status = DebugToolsDiagnostics_GetStatusBuffer();

    if (status != NULL)
    {
        strncpy(status, text, 63);
        status[63] = '\0';
        return;
    }

#ifdef MODERN
    if (DebugToolsTools_UsesCjkText())
    {
        BG_Fill(BG_GetMapBuffer(2), 0);
        PutDrawText(
            NULL,
            BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 1),
            TEXT_COLOR_SYSTEM_WHITE,
            0,
            DEBUGTOOLS_STATUS_TEXT_WIDTH_TILES,
            text);
        BG_EnableSyncByMask(BG2_SYNC_BIT);
        gLCDControlBuffer.dispcnt.bg2_on = 1;
        return;
    }
#endif

    SetupDebugFontForBG(2, 0);
    PrintDebugStringToBG(BG_GetMapBuffer(2) + TILEMAP_INDEX(1, 1), text);
    gLCDControlBuffer.dispcnt.bg2_on = 1;
}

/* --- Transient turn/faction phase control (issue #124) ---------------- */

enum
{
    DEBUGTOOLS_TURN_MIN = 1,
    DEBUGTOOLS_TURN_MAX = 999,
    DEBUGTOOLS_TURN_OVERRIDE_ID = 0xF6,
    DEBUGTOOLS_TURN_DECREMENT_OVERRIDE_ID = 0xFC,
    DEBUGTOOLS_RED_COMPUTER_OVERRIDE_ID = 0xF7,
    DEBUGTOOLS_RED_BLOCKED_OVERRIDE_ID = 0xF8,
    DEBUGTOOLS_GREEN_COMPUTER_OVERRIDE_ID = 0xF9,
    DEBUGTOOLS_GREEN_BLOCKED_OVERRIDE_ID = 0xFA,
};

struct DebugToolsPhaseControlRequest
{
    int turn;
    int faction;
    enum DebugToolsPhaseControlMode mode;
    enum DebugToolsPhaseControlRequestKind kind;
};

struct DebugToolsPhaseControlSuspendTurn
{
    u16 originalTurn;
    u16 liveTurn;
    bool hasOriginalTurn;
    u8 serializationDepth;
};

struct DebugToolsPhaseControlStorage
{
    struct DebugToolsPhaseControlRequest request;
    struct DebugToolsPhaseControlSuspendTurn suspendTurn;
};

#define sPhaseControlStorage \
    (*(struct DebugToolsPhaseControlStorage*)sSaveStateStableLayout.retained)
#define sPhaseControlRequest sPhaseControlStorage.request
#define sPhaseControlSuspendTurn sPhaseControlStorage.suspendTurn

typedef char DebugToolsPhaseControlStableStorageAssert[
    sizeof(struct DebugToolsPhaseControlStorage)
        <= sizeof(sSaveStateStableLayout.retained)
            ? 1
            : -1];

static int DebugToolsPhaseControl_GetPendingTurn(int* turnOut)
{
    if (sPhaseControlRequest.kind != DEBUGTOOLS_PHASE_CONTROL_REQUEST_TURN)
        return 0;

    if (turnOut != NULL)
        *turnOut = sPhaseControlRequest.turn;
    return 1;
}

static void DebugToolsPhaseControl_RecordResult(enum DebugToolsPhaseControlResult result)
{
    gDebugToolsProbe.phaseControlLastResult = result;
}

static void DebugToolsPhaseControl_RefreshProbe(void)
{
    gDebugToolsProbe.phaseControlTurnSample = gPlaySt.chapterTurnNumber;
    gDebugToolsProbe.phaseControlRedModeSample =
        (sPhaseControlRequest.kind == DEBUGTOOLS_PHASE_CONTROL_REQUEST_FACTION
            && sPhaseControlRequest.faction == FACTION_RED)
        ? sPhaseControlRequest.mode
        : DEBUGTOOLS_PHASE_CONTROL_COMPUTER;
    gDebugToolsProbe.phaseControlGreenModeSample =
        (sPhaseControlRequest.kind == DEBUGTOOLS_PHASE_CONTROL_REQUEST_FACTION
            && sPhaseControlRequest.faction == FACTION_GREEN)
        ? sPhaseControlRequest.mode
        : DEBUGTOOLS_PHASE_CONTROL_COMPUTER;
}

static enum DebugToolsPhaseControlResult DebugToolsPhaseControl_Reject(
    enum DebugToolsPhaseControlResult result)
{
    gDebugToolsProbe.phaseControlRejectedCount++;
    DebugToolsPhaseControl_RecordResult(result);
    DebugToolsPhaseControl_RefreshProbe();
    return result;
}

static bool DebugToolsPhaseControl_IsSafeRequestBoundary(void)
{
    const struct ExpansionAutoplayTelemetry* telemetry =
        ExpansionAutoplay_GetTelemetry();
    struct Proc* playerPhase = Proc_Find(gProcScr_PlayerPhase);
    int gameLock = GetGameLock();

    if (gPlaySt.faction != FACTION_BLUE
        || ExpansionAutoplay_GetBlueControl() != EXPANSION_BLUE_CONTROL_PLAYER
        || telemetry->state != EXPANSION_AUTOPLAY_STATE_PLAYER_PHASE
        || telemetry->failure != EXPANSION_AUTOPLAY_FAILURE_NONE)
        return false;

    if (gameLock != 1
        && !(gameLock == 0 && DebugTools_IsHubActive())
        && !(gameLock == 2 && DebugTools_IsHubActive()))
        return false;

    if (!Proc_Find(gProc_BMapMain) || playerPhase == NULL
        || Proc_Find(gProcScr_Playerphase_0)
        || (gActiveUnit != NULL && GetUnitMu(gActiveUnit) != NULL)
        || playerPhase->proc_idleCb != PlayerPhase_MainIdle
        || Proc_Find(gProcScr_CpPhase)
        || Proc_Find(gProcScr_BerserkCpPhase) || EventEngineExists()
        || BattleEventEngineExists() || IsBattleDeamonActive()
        || DoesBMXFADEExist() || Proc_Find(ProcScr_CamMove))
        return false;

    return true;
}

static enum DebugToolsPhaseControlResult DebugToolsPhaseControl_QueueRequest(
    enum DebugToolsPhaseControlRequestKind kind,
    int turn,
    int faction,
    enum DebugToolsPhaseControlMode mode)
{
    if (sPhaseControlRequest.kind != DEBUGTOOLS_PHASE_CONTROL_REQUEST_NONE)
        return DebugToolsPhaseControl_Reject(DEBUGTOOLS_PHASE_CONTROL_ERR_PENDING);

    if (!DebugToolsPhaseControl_IsSafeRequestBoundary())
        return DebugToolsPhaseControl_Reject(DEBUGTOOLS_PHASE_CONTROL_ERR_UNSAFE_BOUNDARY);

    sPhaseControlRequest.kind = kind;
    sPhaseControlRequest.turn = turn;
    sPhaseControlRequest.faction = faction;
    sPhaseControlRequest.mode = mode;

    gDebugToolsProbe.phaseControlRequestedCount++;
    gDebugToolsProbe.phaseControlLastRequestKind = kind;
    gDebugToolsProbe.phaseControlLastFaction = faction;
    gDebugToolsProbe.phaseControlLastMode = mode;
    DebugToolsPhaseControl_RecordResult(DEBUGTOOLS_PHASE_CONTROL_OK);
    DebugToolsPhaseControl_RefreshProbe();
    return DEBUGTOOLS_PHASE_CONTROL_OK;
}

enum DebugToolsPhaseControlResult DebugToolsPhaseControl_RequestTurn(int turn)
{
    if (turn < DEBUGTOOLS_TURN_MIN || turn > DEBUGTOOLS_TURN_MAX)
        return DebugToolsPhaseControl_Reject(DEBUGTOOLS_PHASE_CONTROL_ERR_INVALID_TURN);

    return DebugToolsPhaseControl_QueueRequest(
        DEBUGTOOLS_PHASE_CONTROL_REQUEST_TURN,
        turn,
        FACTION_BLUE,
        DEBUGTOOLS_PHASE_CONTROL_COMPUTER);
}

enum DebugToolsPhaseControlResult DebugToolsPhaseControl_RequestFactionMode(
    int faction,
    enum DebugToolsPhaseControlMode mode)
{
    if (faction != FACTION_RED && faction != FACTION_GREEN)
        return DebugToolsPhaseControl_Reject(DEBUGTOOLS_PHASE_CONTROL_ERR_INVALID_FACTION);

    if (mode != DEBUGTOOLS_PHASE_CONTROL_COMPUTER
        && mode != DEBUGTOOLS_PHASE_CONTROL_BLOCKED)
        return DebugToolsPhaseControl_Reject(DEBUGTOOLS_PHASE_CONTROL_ERR_UNSUPPORTED_MODE);

    return DebugToolsPhaseControl_QueueRequest(
        DEBUGTOOLS_PHASE_CONTROL_REQUEST_FACTION,
        0,
        faction,
        mode);
}

static void DebugToolsPhaseControl_CompleteRequest(void)
{
    gDebugToolsProbe.phaseControlAppliedCount++;
    gDebugToolsProbe.phaseControlRestoredCount++;
    DebugToolsPhaseControl_RecordResult(DEBUGTOOLS_PHASE_CONTROL_OK);
    sPhaseControlRequest.kind = DEBUGTOOLS_PHASE_CONTROL_REQUEST_NONE;
    DebugToolsPhaseControl_RefreshProbe();
}

void DebugToolsPhaseControl_ApplyTurnBeforePhaseEvents(void)
{
    if (sPhaseControlRequest.kind != DEBUGTOOLS_PHASE_CONTROL_REQUEST_TURN)
        return;

    if (!sPhaseControlSuspendTurn.hasOriginalTurn)
    {
        sPhaseControlSuspendTurn.originalTurn = gPlaySt.chapterTurnNumber;
        sPhaseControlSuspendTurn.hasOriginalTurn = TRUE;
    }
    gPlaySt.chapterTurnNumber = (u16)sPhaseControlRequest.turn;
    DebugToolsPhaseControl_CompleteRequest();
}

void DebugToolsPhaseControl_AdvanceSuspendTurnAtNaturalIncrement(void)
{
    if (sPhaseControlSuspendTurn.hasOriginalTurn
        && sPhaseControlSuspendTurn.originalTurn < DEBUGTOOLS_TURN_MAX)
        sPhaseControlSuspendTurn.originalTurn++;
}

enum DebugToolsPhaseControlStartAction DebugToolsPhaseControl_ApplyAtPhaseStart(int faction)
{
    enum DebugToolsPhaseControlStartAction action = DEBUGTOOLS_PHASE_CONTROL_START_NORMAL;

    if (sPhaseControlRequest.kind != DEBUGTOOLS_PHASE_CONTROL_REQUEST_FACTION)
        return action;

    if (sPhaseControlRequest.faction != faction)
        return action;

    if (sPhaseControlRequest.mode == DEBUGTOOLS_PHASE_CONTROL_BLOCKED)
        action = DEBUGTOOLS_PHASE_CONTROL_START_BLOCKED;

    DebugToolsPhaseControl_CompleteRequest();
    return action;
}

void DebugToolsPhaseControl_Reset(void)
{
    while (sPhaseControlSuspendTurn.serializationDepth != 0)
        DebugToolsPhaseControl_EndSuspendSerialization();

    if (sPhaseControlRequest.kind != DEBUGTOOLS_PHASE_CONTROL_REQUEST_NONE)
    {
        gDebugToolsProbe.phaseControlExpiredCount++;
        gDebugToolsProbe.phaseControlRestoredCount++;
        DebugToolsPhaseControl_RecordResult(DEBUGTOOLS_PHASE_CONTROL_EXPIRED);
    }

    sPhaseControlRequest.kind = DEBUGTOOLS_PHASE_CONTROL_REQUEST_NONE;
    sPhaseControlSuspendTurn.hasOriginalTurn = FALSE;
    DebugToolsPhaseControl_RefreshProbe();
}

void DebugToolsPhaseControl_RestorePersistentTurnForChapterTransition(void)
{
    while (sPhaseControlSuspendTurn.serializationDepth != 0)
        DebugToolsPhaseControl_EndSuspendSerialization();

    if (!sPhaseControlSuspendTurn.hasOriginalTurn)
        return;

    gPlaySt.chapterTurnNumber = sPhaseControlSuspendTurn.originalTurn;
    sPhaseControlSuspendTurn.hasOriginalTurn = FALSE;
    DebugToolsPhaseControl_RefreshProbe();
}

void DebugToolsPhaseControl_Sample(void)
{
    DebugToolsPhaseControl_RefreshProbe();
}

void DebugToolsPhaseControl_BeginSuspendSerialization(void)
{
    if (!sPhaseControlSuspendTurn.hasOriginalTurn)
        return;

    if (sPhaseControlSuspendTurn.serializationDepth == 0)
    {
        sPhaseControlSuspendTurn.liveTurn = gPlaySt.chapterTurnNumber;
        gPlaySt.chapterTurnNumber = sPhaseControlSuspendTurn.originalTurn;
    }
    sPhaseControlSuspendTurn.serializationDepth++;
}

bool DebugToolsPhaseControl_GetSerializedSuspendTurn(u16 *turn)
{
    if (!sPhaseControlSuspendTurn.hasOriginalTurn || turn == NULL)
        return FALSE;

    *turn = sPhaseControlSuspendTurn.originalTurn;
    return TRUE;
}

void DebugToolsPhaseControl_EndSuspendSerialization(void)
{
    if (sPhaseControlSuspendTurn.serializationDepth == 0)
        return;

    sPhaseControlSuspendTurn.serializationDepth--;
    if (sPhaseControlSuspendTurn.serializationDepth == 0)
        gPlaySt.chapterTurnNumber = sPhaseControlSuspendTurn.liveTurn;
}

static u8 DebugToolsPhaseControl_ConfirmTurnIncrement(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;

    if (DebugToolsPhaseControl_RequestTurn((int)gPlaySt.chapterTurnNumber + 1)
        != DEBUGTOOLS_PHASE_CONTROL_OK)
        return MENU_ACT_SND6B;

    DebugTools_EndSessionAfterMenuEnd(menu);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsPhaseControl_ConfirmTurnDecrement(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;

    if (DebugToolsPhaseControl_RequestTurn((int)gPlaySt.chapterTurnNumber - 1)
        != DEBUGTOOLS_PHASE_CONTROL_OK)
        return MENU_ACT_SND6B;

    DebugTools_EndSessionAfterMenuEnd(menu);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsPhaseControl_ConfirmFactionMode(
    struct MenuProc* menu,
    int faction,
    enum DebugToolsPhaseControlMode mode)
{
    if (DebugToolsPhaseControl_RequestFactionMode(faction, mode)
        != DEBUGTOOLS_PHASE_CONTROL_OK)
        return MENU_ACT_SND6B;

    DebugTools_EndSessionAfterMenuEnd(menu);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsPhaseControl_ConfirmRedComputer(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsPhaseControl_ConfirmFactionMode(
        menu,
        FACTION_RED, DEBUGTOOLS_PHASE_CONTROL_COMPUTER);
}

static u8 DebugToolsPhaseControl_ConfirmRedBlocked(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsPhaseControl_ConfirmFactionMode(
        menu,
        FACTION_RED, DEBUGTOOLS_PHASE_CONTROL_BLOCKED);
}

static u8 DebugToolsPhaseControl_ConfirmGreenComputer(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsPhaseControl_ConfirmFactionMode(
        menu,
        FACTION_GREEN, DEBUGTOOLS_PHASE_CONTROL_COMPUTER);
}

static u8 DebugToolsPhaseControl_ConfirmGreenBlocked(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsPhaseControl_ConfirmFactionMode(
        menu,
        FACTION_GREEN, DEBUGTOOLS_PHASE_CONTROL_BLOCKED);
}

/* --- 5. Unit inspection/edit -------------------------------------------- */

typedef char DebugToolsUnitEditorStateLayoutAssert[
    sizeof(struct DebugToolsUnitEditorState) == 0x24 ? 1 : -1];
typedef char DebugToolsUnitEditorProbeLayoutAssert[
    sizeof(struct DebugToolsUnitEditorProbe) == 0x48 ? 1 : -1];

/* Every submenu transition ends the current menu first, so all five tools,
 * Save State, and the language selector can share this bounded buffer. */
/* Retain the pre-#128 72-byte Save State capacity while reusing it for the
 * fixture preview and title-only menu controls. */
EWRAM_DATA union DebugSaveFixtureStableStorage sSaveStateStableLayout
    __attribute__((used)) = {0};
extern struct DebugToolsUnitEditorState sUnitEditor
    __attribute__((alias("sSaveStateStableLayout")));

EWRAM_DATA struct MenuItemDef
    sDebugToolsMenuItemDefs[DEBUGTOOLS_SHARED_MENU_ITEM_MAX] = {{0}};

#define sFlagMenuItemDefs sDebugToolsMenuItemDefs
#define sSaveStateMenuItemDefs sDebugToolsMenuItemDefs
#define sSaveFixtureMenuItemDefs sDebugToolsMenuItemDefs

#define sSaveFixtureOverrides sSaveStateStableLayout.fixture.preview.overrides
#define sSaveFixtureSourceKind sSaveStateStableLayout.fixture.preview.target.sourceKind
#define sSaveFixtureSourceGameSlot sSaveStateStableLayout.fixture.preview.target.sourceGameSlot
#define sSaveFixtureOpeningPreview sSaveStateStableLayout.fixture.openingPreview
#define sSaveFixtureOpeningFinal sSaveStateStableLayout.fixture.openingFinal
#define sSaveFixtureHandoff sSaveStateStableLayout.fixture.handoff

extern CONST_DATA struct MenuDef gDebugToolsUnitMenuDef;
extern CONST_DATA struct MenuDef gDebugToolsUnitHpMenuDef;
extern CONST_DATA struct MenuDef gDebugToolsUnitStatsMenuDef;
extern CONST_DATA struct MenuDef gDebugToolsUnitAiMenuDef;

static u8 DebugToolsUnit_CloseFlags(void)
{
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static int DebugToolsUnit_HasConflict(void)
{
    if (Proc_Find(gProcScr_PlayerPhase) == NULL)
        return 1;

    return DebugSaveFixture_IsActive()
        || EventEngineExists()
        || BattleEventEngineExists()
        || IsBattleDeamonActive();
}

static enum DebugToolsUnitEditOutcome DebugToolsUnit_ResolveCursorTarget(
    struct Unit** unitOut)
{
    struct Unit* unit;
    int x;
    int y;
    int targetSlot;
    int characterNumber;
    int classNumber;
    int maxHp;

    *unitOut = NULL;

    if (DebugToolsUnit_HasConflict())
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_CONFLICT;

    if (gBmMapUnit == NULL || gBmMapSize.x <= 0 || gBmMapSize.y <= 0)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_INVALID;

    x = gBmSt.playerCursor.x;
    y = gBmSt.playerCursor.y;

    if (x < 0 || y < 0 || x >= gBmMapSize.x || y >= gBmMapSize.y)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_INVALID;

    targetSlot = gBmMapUnit[y][x];
    if (targetSlot == 0)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_EMPTY;

    if ((targetSlot & 0xC0) == FACTION_PURPLE)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED;

    unit = GetUnit(targetSlot);
    if (!UNIT_IS_VALID(unit) || unit->pClassData == NULL)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_INVALID;

    if ((u8)unit->index != targetSlot || unit->xPos != x || unit->yPos != y)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_INVALID;

    if (unit->state & (US_HIDDEN | US_UNAVAILABLE | US_RESCUED))
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_DEAD;

    if (unit->curHP <= 0)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_DEAD;

    characterNumber = UNIT_CHAR_ID(unit);
    classNumber = UNIT_CLASS_ID(unit);
    if (characterNumber <= 0 || classNumber <= 0
        || GetCharacterData(characterNumber) != unit->pCharacterData
        || GetClassData(classNumber) != unit->pClassData)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED;

    maxHp = GetUnitMaxHp(unit);
    if (maxHp < 1 || maxHp > 0x7F || unit->curHP > maxHp)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_INVALID;

    *unitOut = unit;
    return DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED;
}

static int DebugToolsUnit_ReadField(
    const struct Unit* unit,
    enum DebugToolsUnitEditField field)
{
    switch (field)
    {
        case DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP:
            return unit->curHP;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_MAX_HP:
            return unit->maxHP;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_POWER:
            return unit->pow;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_SKILL:
            return unit->skl;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_SPEED:
            return unit->spd;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_DEFENSE:
            return unit->def;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_RESISTANCE:
            return unit->res;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_LUCK:
            return unit->lck;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_AI_A:
            return unit->ai1;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_AI_B:
            return unit->ai2;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS:
            return unit->statusIndex;

        default:
            return 0;
    }
}

static int DebugToolsUnit_GetFieldBounds(
    struct Unit* unit,
    enum DebugToolsUnitEditField field,
    int* minOut,
    int* maxOut)
{
    int min = 0;
    int max;

    switch (field)
    {
        case DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP:
            min = 1;
            max = GetUnitMaxHp(unit);
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_MAX_HP:
            min = unit->curHP;
            if (min < 1)
                min = 1;
            max = unit->pClassData->maxHP;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_POWER:
            max = UNIT_POW_MAX(unit);
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_SKILL:
            max = UNIT_SKL_MAX(unit);
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_SPEED:
            max = UNIT_SPD_MAX(unit);
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_DEFENSE:
            max = UNIT_DEF_MAX(unit);
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_RESISTANCE:
            max = UNIT_RES_MAX(unit);
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_LUCK:
            max = UNIT_LCK_MAX(unit);
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_AI_A:
            max = AI_A_INVALID - 1;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_AI_B:
            max = AI_B_INVALID - 1;
            break;

        default:
            return 0;
    }

    if (max < min || max > 0x7F)
        return 0;

    *minOut = min;
    *maxOut = max;
    return 1;
}

static int DebugToolsUnit_IsStatField(enum DebugToolsUnitEditField field)
{
    return field >= DEBUGTOOLS_UNIT_EDIT_FIELD_MAX_HP
        && field <= DEBUGTOOLS_UNIT_EDIT_FIELD_LUCK;
}

static int DebugToolsUnit_IsClearableStatus(int status)
{
    switch (status)
    {
        case UNIT_STATUS_POISON:
        case UNIT_STATUS_SLEEP:
        case UNIT_STATUS_SILENCED:
        case UNIT_STATUS_BERSERK:
        case UNIT_STATUS_ATTACK:
        case UNIT_STATUS_DEFENSE:
        case UNIT_STATUS_CRIT:
        case UNIT_STATUS_AVOID:
        case UNIT_STATUS_SICK:
        case UNIT_STATUS_PETRIFY:
            return 1;

        default:
            return 0;
    }
}

static u32 DebugToolsUnit_PackOld(
    enum DebugToolsUnitEditOperation operation,
    enum DebugToolsUnitEditField field,
    int oldValue)
{
    return ((u32)operation << 24) | ((u32)field << 16) | ((u32)oldValue & 0xFFFF);
}

static u32 DebugToolsUnit_PackNew(
    enum DebugToolsUnitEditOutcome outcome,
    int newValue)
{
    return ((u32)outcome << 24) | ((u32)newValue & 0x00FFFFFF);
}

static void DebugToolsUnit_RecordTelemetry(
    enum DebugToolsLogCode code,
    enum DebugToolsUnitEditOperation operation,
    enum DebugToolsUnitEditField field,
    int oldValue,
    int newValue,
    enum DebugToolsUnitEditOutcome outcome)
{
    gDebugToolsUnitEditorProbe.unitEditLastOperation = operation;
    gDebugToolsUnitEditorProbe.unitEditLastField = field;
    gDebugToolsUnitEditorProbe.unitEditLastOldValue = (u32)oldValue;
    gDebugToolsUnitEditorProbe.unitEditLastNewValue = (u32)newValue;
    gDebugToolsUnitEditorProbe.unitEditLastOutcome = outcome;

    if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_PREVIEWED)
        gDebugToolsUnitEditorProbe.unitEditPreviewCount++;
    else if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_APPLIED)
        gDebugToolsUnitEditorProbe.unitEditTransactionCount++;
    else if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_CANCELLED)
        gDebugToolsUnitEditorProbe.unitEditCancelCount++;
    else if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_FORCED_CLEANUP)
        gDebugToolsUnitEditorProbe.unitEditForcedCleanupCount++;
    else if (outcome >= DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_EMPTY)
        gDebugToolsUnitEditorProbe.unitEditRejectCount++;

    DebugTools_LogEvent(
        code,
        DebugToolsUnit_PackOld(operation, field, oldValue),
        DebugToolsUnit_PackNew(outcome, newValue));
}

static u32 DebugToolsUnit_GetAssertCode(enum DebugToolsUnitEditOutcome outcome)
{
    switch (outcome)
    {
        case DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_DEAD:
            return DEBUGTOOLS_ASSERT_UNIT_TARGET_DEAD;

        case DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_STALE:
            return DEBUGTOOLS_ASSERT_UNIT_TARGET_STALE;

        case DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_CONFLICT:
            return DEBUGTOOLS_ASSERT_UNIT_EDIT_CONFLICT;

        case DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_RANGE:
            return DEBUGTOOLS_ASSERT_UNIT_EDIT_VALUE_OUT_OF_RANGE;

        case DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED:
            return DEBUGTOOLS_ASSERT_UNIT_EDIT_UNSUPPORTED;

        default:
            return DEBUGTOOLS_ASSERT_UNIT_TARGET_INVALID;
    }
}

static void DebugToolsUnit_RecordCommitReject(
    enum DebugToolsUnitEditOperation operation,
    enum DebugToolsUnitEditField field,
    int oldValue,
    int newValue,
    enum DebugToolsUnitEditOutcome outcome)
{
    DebugTools_RecordAssertFailure(DebugToolsUnit_GetAssertCode(outcome));
    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_REJECTED,
        operation,
        field,
        oldValue,
        newValue,
        outcome);
}

static void DebugToolsUnit_ClearProbeTarget(void)
{
    gDebugToolsProbe.unitInspectTargetFound = 0;
    gDebugToolsProbe.unitInspectLastCurHp = 0;
    gDebugToolsProbe.unitInspectLastMaxHp = 0;
    gDebugToolsUnitEditorProbe.unitInspectTargetSlot = 0;
    gDebugToolsUnitEditorProbe.unitInspectLastCharacterNumber = 0;
    gDebugToolsUnitEditorProbe.unitInspectLastClassNumber = 0;
    gDebugToolsUnitEditorProbe.unitInspectLastState = 0;
    gDebugToolsUnitEditorProbe.unitInspectLastStatus = 0;
    gDebugToolsUnitEditorProbe.unitInspectLastAiA = 0;
    gDebugToolsUnitEditorProbe.unitInspectLastAiB = 0;
}

static void DebugToolsUnit_LoadValues(struct Unit* unit)
{
    int field;

    for (field = DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP;
         field < DEBUGTOOLS_UNIT_EDIT_FIELD_COUNT;
         field++)
    {
        sUnitEditor.oldValues[field] = (s8)DebugToolsUnit_ReadField(unit, field);
        sUnitEditor.previewValues[field] = sUnitEditor.oldValues[field];
    }

    sUnitEditor.previewField = DEBUGTOOLS_UNIT_EDIT_FIELD_NONE;
}

static void DebugToolsUnit_SnapshotTarget(struct Unit* unit)
{
    sUnitEditor.active = 1;
    sUnitEditor.closeExpected = 0;
    sUnitEditor.targetSlot = (u8)unit->index;
    sUnitEditor.targetCharacterNumber = UNIT_CHAR_ID(unit);
    sUnitEditor.targetClassNumber = UNIT_CLASS_ID(unit);
    sUnitEditor.targetX = unit->xPos;
    sUnitEditor.targetY = unit->yPos;
    sUnitEditor.targetState = unit->state;
    DebugToolsUnit_LoadValues(unit);

    gDebugToolsProbe.unitInspectTargetFound = 1;
    gDebugToolsProbe.unitInspectLastCurHp = unit->curHP;
    gDebugToolsProbe.unitInspectLastMaxHp = GetUnitMaxHp(unit);
    gDebugToolsUnitEditorProbe.unitInspectTargetSlot = sUnitEditor.targetSlot;
    gDebugToolsUnitEditorProbe.unitInspectLastCharacterNumber =
        sUnitEditor.targetCharacterNumber;
    gDebugToolsUnitEditorProbe.unitInspectLastClassNumber = sUnitEditor.targetClassNumber;
    gDebugToolsUnitEditorProbe.unitInspectLastState = unit->state;
    gDebugToolsUnitEditorProbe.unitInspectLastStatus = unit->statusIndex;
    gDebugToolsUnitEditorProbe.unitInspectLastAiA = unit->ai1;
    gDebugToolsUnitEditorProbe.unitInspectLastAiB = unit->ai2;
    gDebugToolsUnitEditorProbe.unitEditLastOperation = DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE;
    gDebugToolsUnitEditorProbe.unitEditLastField = DEBUGTOOLS_UNIT_EDIT_FIELD_NONE;
    gDebugToolsUnitEditorProbe.unitEditLastOldValue = 0;
    gDebugToolsUnitEditorProbe.unitEditLastNewValue = 0;
    gDebugToolsUnitEditorProbe.unitEditLastOutcome =
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED;
}

static enum DebugToolsUnitEditOutcome DebugToolsUnit_RevalidateTarget(
    struct Unit** unitOut)
{
    struct Unit* unit;
    enum DebugToolsUnitEditOutcome outcome;

    outcome = DebugToolsUnit_ResolveCursorTarget(&unit);
    if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_CONFLICT)
        return outcome;

    if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_DEAD)
        return outcome;

    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_STALE;

    if (!sUnitEditor.active
        || (u8)unit->index != sUnitEditor.targetSlot
        || UNIT_CHAR_ID(unit) != sUnitEditor.targetCharacterNumber
        || UNIT_CLASS_ID(unit) != sUnitEditor.targetClassNumber
        || unit->xPos != sUnitEditor.targetX
        || unit->yPos != sUnitEditor.targetY
        || unit->state != sUnitEditor.targetState)
        return DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_STALE;

    *unitOut = unit;
    return DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED;
}

static void DebugToolsUnit_RefreshMap(void)
{
    RefreshEntityBmMaps();
    RenderBmMap();
    RefreshUnitSprites();
    gDebugToolsUnitEditorProbe.unitEditRefreshCount++;
}

static void DebugToolsUnit_WriteStatField(
    struct Unit* unit,
    enum DebugToolsUnitEditField field,
    int value)
{
    switch (field)
    {
        case DEBUGTOOLS_UNIT_EDIT_FIELD_MAX_HP:
            unit->maxHP = value;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_POWER:
            unit->pow = value;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_SKILL:
            unit->skl = value;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_SPEED:
            unit->spd = value;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_DEFENSE:
            unit->def = value;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_RESISTANCE:
            unit->res = value;
            break;

        case DEBUGTOOLS_UNIT_EDIT_FIELD_LUCK:
            unit->lck = value;
            break;

        default:
            break;
    }
}

static int DebugToolsUnit_ApplyStatField(
    struct Unit* unit,
    enum DebugToolsUnitEditField field,
    int newValue)
{
    struct Unit checked = *unit;
    enum DebugToolsUnitEditField checkField;

    DebugToolsUnit_WriteStatField(&checked, field, newValue);
    UnitCheckStatCaps(&checked);

    for (checkField = DEBUGTOOLS_UNIT_EDIT_FIELD_MAX_HP;
         checkField <= DEBUGTOOLS_UNIT_EDIT_FIELD_LUCK;
         checkField++)
    {
        int expected = checkField == field
            ? newValue
            : DebugToolsUnit_ReadField(unit, checkField);

        if (DebugToolsUnit_ReadField(&checked, checkField) != expected)
            return 0;
    }

    if (checked.conBonus != unit->conBonus || checked.movBonus != unit->movBonus)
        return 0;

    DebugToolsUnit_WriteStatField(unit, field, newValue);
    UnitCheckStatCaps(unit);
    return DebugToolsUnit_ReadField(unit, field) == newValue;
}

static enum DebugToolsUnitEditField DebugToolsUnit_GetFieldForOverride(
    u8 overrideId)
{
    switch (overrideId)
    {
        case DEBUGTOOLS_UNIT_CURRENT_HP_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP;

        case DEBUGTOOLS_UNIT_MAX_HP_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_MAX_HP;

        case DEBUGTOOLS_UNIT_POWER_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_POWER;

        case DEBUGTOOLS_UNIT_SKILL_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_SKILL;

        case DEBUGTOOLS_UNIT_SPEED_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_SPEED;

        case DEBUGTOOLS_UNIT_DEFENSE_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_DEFENSE;

        case DEBUGTOOLS_UNIT_RESISTANCE_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_RESISTANCE;

        case DEBUGTOOLS_UNIT_LUCK_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_LUCK;

        case DEBUGTOOLS_UNIT_AI_A_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_AI_A;

        case DEBUGTOOLS_UNIT_AI_B_OVERRIDE_ID:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_AI_B;

        default:
            return DEBUGTOOLS_UNIT_EDIT_FIELD_NONE;
    }
}

static enum DebugToolsUnitEditField DebugToolsUnit_GetFieldForItem(
    const struct MenuItemProc* item)
{
    return DebugToolsUnit_GetFieldForOverride(item->def->overrideId);
}

#ifdef MODERN
static ExpansionMsgId DebugToolsUnit_AiALabelMsgId(int ai1)
{
    switch (ai1)
    {
        case AI_A_00:
        case AI_A_01:
        case AI_A_02:
        case AI_A_07:
        case AI_A_08:
            return EXP_MSG_DEBUG_AI_IN_RANGE;

        case AI_A_03:
        case AI_A_04:
        case AI_A_05:
            return EXP_MSG_DEBUG_AI_STANDING;

        case AI_A_06:
            return EXP_MSG_DEBUG_AI_DO_NOTHING;

        default:
            return EXP_MSG_DEBUG_AI_CUSTOM;
    }
}

static ExpansionMsgId DebugToolsUnit_AiBLabelMsgId(int ai2)
{
    switch (ai2)
    {
        case AI_B_00:
        case AI_B_01:
        case AI_B_02:
        case AI_B_06:
        case AI_B_07:
        case AI_B_12:
            return EXP_MSG_DEBUG_AI_PURSUE;

        case AI_B_03:
            return EXP_MSG_DEBUG_AI_NEVER_MOVE;

        case AI_B_04:
        case AI_B_05:
        case AI_B_11:
            return EXP_MSG_DEBUG_AI_PILLAGE;

        case AI_B_0C:
            return EXP_MSG_DEBUG_AI_ESCAPE;

        case AI_B_0E:
            return EXP_MSG_DEBUG_AI_WALLS;

        case AI_B_10:
            return EXP_MSG_DEBUG_AI_GUARD;

        default:
            return EXP_MSG_DEBUG_AI_CUSTOM;
    }
}

static void DebugToolsTools_CopyTruncatedToWidth(
    char* dst,
    int dstSize,
    const char* src,
    int maxPx)
{
    int len = 0;

    if (dstSize <= 0)
        return;

    dst[0] = '\0';
    if (src == NULL || maxPx <= 0)
        return;

    while (src[len] != '\0')
    {
        unsigned char lead = (unsigned char)src[len];
        int charLen = 1;
        int k;

        if ((lead & 0xE0) == 0xC0)
            charLen = 2;
        else if ((lead & 0xF0) == 0xE0)
            charLen = 3;
        else if ((lead & 0xF8) == 0xF0)
            charLen = 4;

        for (k = 1; k < charLen; k++)
        {
            if (src[len + k] == '\0')
            {
                charLen = k;
                break;
            }
        }

        if (len + charLen >= dstSize)
            break;

        memcpy(dst + len, src + len, (size_t)charLen);
        dst[len + charLen] = '\0';
        if (GetStringTextLen(dst) > maxPx)
        {
            dst[len] = '\0';
            break;
        }
        len += charLen;
    }
}

static int DebugToolsUnit_ValueMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    enum DebugToolsUnitEditField field = DebugToolsUnit_GetFieldForItem(item);

    ClearText(&item->text);
    if (item->availability == MENU_DISABLED)
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GRAY);

    Text_DrawString(
        &item->text,
        ExpansionLocale_ResolveCurrent((ExpansionMsgId)item->def->helpMsgId));
    if (field == DEBUGTOOLS_UNIT_EDIT_FIELD_AI_A
        || field == DEBUGTOOLS_UNIT_EDIT_FIELD_AI_B)
    {
        char prefix[12];
        char trimmed[32];
        char aiBuf[44];
        int val = sUnitEditor.previewValues[field];
        ExpansionMsgId labelId = field == DEBUGTOOLS_UNIT_EDIT_FIELD_AI_A
            ? DebugToolsUnit_AiALabelMsgId(val)
            : DebugToolsUnit_AiBLabelMsgId(val);
        int maxPx = (DEBUGTOOLS_MENU_WIDTH_TILES - 2) * 8 - 40;

        sprintf(prefix, "%d ", val);
        DebugToolsTools_CopyTruncatedToWidth(
            trimmed,
            (int)sizeof(trimmed),
            ExpansionLocale_ResolveCurrent(labelId),
            maxPx - GetStringTextLen(prefix));
        sprintf(aiBuf, "%s%s", prefix, trimmed);
        Text_InsertDrawString(&item->text, 40, TEXT_COLOR_SYSTEM_BLUE, aiBuf);
    }
    else
    {
        Text_InsertDrawNumberOrBlank(
            &item->text,
            112,
            TEXT_COLOR_SYSTEM_BLUE,
            sUnitEditor.previewValues[field]);
    }
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));

    return 0;
}

static int DebugToolsUnit_ReadOnlyMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit = sUnitEditor.active
        ? GetUnit(sUnitEditor.targetSlot)
        : NULL;
    const char* name = NULL;
    char fallback[16];

    ClearText(&item->text);
    Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GRAY);
    Text_DrawString(
        &item->text,
        ExpansionLocale_ResolveCurrent((ExpansionMsgId)item->def->helpMsgId));

    if (item->def->overrideId == DEBUGTOOLS_UNIT_IDENTITY_OVERRIDE_ID)
    {
        if (unit != NULL && unit->pCharacterData != NULL
            && unit->pCharacterData->nameTextId != 0)
            name = GetStringFromIndex(unit->pCharacterData->nameTextId);
        if (name == NULL || name[0] == '\0')
        {
            sprintf(fallback, "#%d", (int)sUnitEditor.targetCharacterNumber);
            name = fallback;
        }
    }
    else
    {
        if (unit != NULL && unit->pClassData != NULL
            && unit->pClassData->nameTextId != 0)
            name = GetStringFromIndex(unit->pClassData->nameTextId);
        if (name == NULL || name[0] == '\0')
        {
            sprintf(fallback, "#%d", (int)sUnitEditor.targetClassNumber);
            name = fallback;
        }
    }

    {
        char trimmed[32];
        int maxPx = (DEBUGTOOLS_MENU_WIDTH_TILES - 2) * 8 - 48;

        DebugToolsTools_CopyTruncatedToWidth(
            trimmed,
            (int)sizeof(trimmed),
            name,
            maxPx);
        Text_InsertDrawString(&item->text, 48, TEXT_COLOR_SYSTEM_BLUE, trimmed);
    }

    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));

    return 0;
}

static int DebugToolsUnit_ClearStatusMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit = sUnitEditor.active
        ? GetUnit(sUnitEditor.targetSlot)
        : NULL;
    const char* label =
        ExpansionLocale_ResolveCurrent((ExpansionMsgId)item->def->helpMsgId);
    char statusBuf[24];
    int color = item->availability == MENU_DISABLED
        ? TEXT_COLOR_SYSTEM_GRAY
        : TEXT_COLOR_SYSTEM_BLUE;

    ClearText(&item->text);
    if (item->availability == MENU_DISABLED)
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GRAY);

    Text_DrawString(&item->text, label);

    if (unit != NULL)
    {
        const char* statusName = GetUnitStatusName(unit);

        if (statusName != NULL && statusName[0] != '\0')
        {
            int maxPx = (DEBUGTOOLS_MENU_WIDTH_TILES - 2) * 8;
            int labelW = GetStringTextLen(label);
            int statusX = labelW + 4;
            int statusW;

            if (statusX < 76)
                statusX = 76;

            if (unit->statusIndex != UNIT_STATUS_NONE && unit->statusDuration > 0)
                sprintf(statusBuf, "%s %d", statusName, (int)unit->statusDuration);
            else
                sprintf(statusBuf, "%s", statusName);

            statusW = GetStringTextLen(statusBuf);
            if (statusX + statusW > maxPx && unit->statusIndex != UNIT_STATUS_NONE)
            {
                /* Fall back to concise status name without duration on tighter
                 * English rows so all clearable statuses remain visible. */
                sprintf(statusBuf, "%s", statusName);
                statusX = labelW + 3;
                if (statusX < 76)
                    statusX = 76;
                statusW = GetStringTextLen(statusBuf);
            }

            if (statusX + statusW <= maxPx)
                Text_InsertDrawString(&item->text, statusX, color, statusBuf);
        }
    }

    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));

    return 0;
}

#endif

static void DebugToolsUnit_ResetSession(void)
{
    memset(&sUnitEditor, 0, sizeof(sUnitEditor));
}

static void DebugToolsUnit_OnEnd(struct MenuProc* menu)
{
    if (!DebugTools_IsMenuTransitionScheduled())
    {
        int forcedCleanup = sUnitEditor.active && !sUnitEditor.closeExpected;

        if (sUnitEditor.active && !sUnitEditor.closeExpected)
        {
            enum DebugToolsUnitEditField field = sUnitEditor.previewField;

            DebugToolsUnit_RecordTelemetry(
                DEBUGTOOLS_LOG_UNIT_EDIT_FORCED_CLEANUP,
                DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE,
                field,
                sUnitEditor.oldValues[field],
                sUnitEditor.previewValues[field],
                DEBUGTOOLS_UNIT_EDIT_OUTCOME_FORCED_CLEANUP);
        }

        DebugToolsUnit_ResetSession();
        if (forcedCleanup)
        {
            DebugTools_EndSessionAfterMenuEnd(menu);
            return;
        }
    }

    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

static u8 DebugToolsUnit_CloseSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    (void)item;

    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_CANCELLED,
        DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE,
        DEBUGTOOLS_UNIT_EDIT_FIELD_NONE,
        0,
        0,
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_CANCELLED);
    sUnitEditor.closeExpected = 1;
    return DebugToolsUnit_CloseFlags();
}

static void DebugToolsUnit_RecordPreviewCancellation(void)
{
    enum DebugToolsUnitEditField field = sUnitEditor.previewField;

    if (field == DEBUGTOOLS_UNIT_EDIT_FIELD_NONE)
        return;

    if (sUnitEditor.previewValues[field] != sUnitEditor.oldValues[field])
    {
        DebugToolsUnit_RecordTelemetry(
            DEBUGTOOLS_LOG_UNIT_EDIT_CANCELLED,
            DebugToolsUnit_IsStatField(field)
                ? DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_STAT
                : (field == DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP
                    ? DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_HP
                    : DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_AI),
            field,
            sUnitEditor.oldValues[field],
            sUnitEditor.previewValues[field],
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_CANCELLED);
    }

    sUnitEditor.previewValues[field] = sUnitEditor.oldValues[field];
    sUnitEditor.previewField = DEBUGTOOLS_UNIT_EDIT_FIELD_NONE;
}

static u8 DebugToolsUnit_ReturnToRootSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit;
    enum DebugToolsUnitEditOutcome outcome;

    (void)item;

    DebugToolsUnit_RecordPreviewCancellation();
    outcome = DebugToolsUnit_RevalidateTarget(&unit);
    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
    {
        DebugToolsUnit_RecordCommitReject(
            DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE,
            DEBUGTOOLS_UNIT_EDIT_FIELD_NONE,
            0,
            0,
            outcome);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    DebugToolsUnit_LoadValues(unit);
    DebugTools_QueueSubmenuTransition(menu, &gDebugToolsUnitMenuDef);
    if (!DebugTools_IsMenuTransitionScheduled())
        return MENU_ACT_SND6B;

    return DebugToolsUnit_CloseFlags();
}

static u8 DebugToolsUnit_ClearStatusAvailable(
    const struct MenuItemDef* item,
    int number)
{
    (void)item;
    (void)number;

    if (!sUnitEditor.active)
        return MENU_DISABLED;

    return DebugToolsUnit_IsClearableStatus(
        sUnitEditor.oldValues[DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS])
        ? MENU_ENABLED
        : MENU_DISABLED;
}

static u8 DebugToolsUnit_ValueAvailable(
    const struct MenuItemDef* item,
    int number)
{
    struct Unit* unit;
    enum DebugToolsUnitEditField field;
    enum DebugToolsUnitEditOutcome outcome;
    int min;
    int max;

    (void)number;

    field = DebugToolsUnit_GetFieldForOverride(item->overrideId);
    outcome = DebugToolsUnit_RevalidateTarget(&unit);
    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
        return MENU_DISABLED;

    return DebugToolsUnit_GetFieldBounds(unit, field, &min, &max)
        ? MENU_ENABLED
        : MENU_DISABLED;
}

static u8 DebugToolsUnit_AdjustValue(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit;
    enum DebugToolsUnitEditField field;
    enum DebugToolsUnitEditOperation operation;
    enum DebugToolsUnitEditOutcome outcome;
    int min;
    int max;
    int oldPreview;
    int newPreview;

    if (!(gKeyStatusPtr->repeatedKeys & (DPAD_LEFT | DPAD_RIGHT)))
        return 0;

    field = DebugToolsUnit_GetFieldForItem(item);
    outcome = DebugToolsUnit_RevalidateTarget(&unit);
    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED
        || !DebugToolsUnit_GetFieldBounds(unit, field, &min, &max))
    {
        if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
            outcome = DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED;

        DebugToolsUnit_RecordTelemetry(
            DEBUGTOOLS_LOG_UNIT_EDIT_REJECTED,
            DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE,
            field,
            sUnitEditor.oldValues[field],
            sUnitEditor.previewValues[field],
            outcome);
        return MENU_ACT_SND6B;
    }

    oldPreview = sUnitEditor.previewValues[field];
    newPreview = oldPreview;

    if ((gKeyStatusPtr->repeatedKeys & DPAD_LEFT) && newPreview > min)
        newPreview--;
    if ((gKeyStatusPtr->repeatedKeys & DPAD_RIGHT) && newPreview < max)
        newPreview++;

    if (newPreview == oldPreview)
        return 0;

    sUnitEditor.previewValues[field] = (s8)newPreview;
    sUnitEditor.previewField = field;

    operation = DebugToolsUnit_IsStatField(field)
        ? DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_STAT
        : (field == DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP
            ? DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_HP
            : DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_AI);

    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_PREVIEW,
        operation,
        field,
        sUnitEditor.oldValues[field],
        newPreview,
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_PREVIEWED);

#ifdef MODERN
    DebugToolsUnit_ValueMenuItemDraw(menu, item);
#else
    (void)menu;
#endif

    return 0;
}

static u8 DebugToolsUnit_CommitValueSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit;
    enum DebugToolsUnitEditField field;
    enum DebugToolsUnitEditOperation operation;
    enum DebugToolsUnitEditOutcome outcome;
    int min;
    int max;
    int oldValue;
    int newValue;
    int applied = 0;

    (void)menu;

    field = DebugToolsUnit_GetFieldForItem(item);
    operation = DebugToolsUnit_IsStatField(field)
        ? DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_STAT
        : (field == DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP
            ? DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_HP
            : DEBUGTOOLS_UNIT_EDIT_OPERATION_SET_AI);
    oldValue = sUnitEditor.oldValues[field];
    newValue = sUnitEditor.previewValues[field];

    outcome = DebugToolsUnit_RevalidateTarget(&unit);
    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
    {
        DebugToolsUnit_RecordCommitReject(
            operation, field, oldValue, newValue, outcome);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    if (DebugToolsUnit_ReadField(unit, field) != oldValue)
    {
        DebugToolsUnit_RecordCommitReject(
            operation,
            field,
            oldValue,
            newValue,
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_STALE);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    if (!DebugToolsUnit_GetFieldBounds(unit, field, &min, &max)
        || newValue < min || newValue > max)
    {
        DebugToolsUnit_RecordCommitReject(
            operation,
            field,
            oldValue,
            newValue,
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_RANGE);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_PREVIEW,
        operation,
        field,
        oldValue,
        newValue,
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_PREVIEWED);

    if (oldValue == newValue)
    {
        DebugToolsUnit_RecordTelemetry(
            DEBUGTOOLS_LOG_UNIT_EDIT_APPLIED,
            operation,
            field,
            oldValue,
            newValue,
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_NO_CHANGE);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    if (field == DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP)
    {
        SetUnitHp(unit, newValue);
        applied = unit->curHP == newValue;
    }
    else if (DebugToolsUnit_IsStatField(field))
    {
        applied = DebugToolsUnit_ApplyStatField(unit, field, newValue);
    }
    else if (field == DEBUGTOOLS_UNIT_EDIT_FIELD_AI_A)
    {
        ChangeUnitAi(unit, newValue, AI_B_INVALID, 0);
        applied = unit->ai1 == newValue && unit->ai_a_pc == 0;
    }
    else if (field == DEBUGTOOLS_UNIT_EDIT_FIELD_AI_B)
    {
        ChangeUnitAi(unit, AI_A_INVALID, newValue, 0);
        applied = unit->ai2 == newValue && unit->ai_b_pc == 0;
    }

    if (!applied)
    {
        DebugToolsUnit_RecordCommitReject(
            operation,
            field,
            oldValue,
            newValue,
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    DebugToolsUnit_RefreshMap();
    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_APPLIED,
        operation,
        field,
        oldValue,
        newValue,
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_APPLIED);
    sUnitEditor.closeExpected = 1;
    return DebugToolsUnit_CloseFlags();
}

static u8 DebugToolsUnit_HealSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit;
    enum DebugToolsUnitEditOutcome outcome;
    int oldValue;
    int newValue;

    (void)menu;
    (void)item;

    oldValue = sUnitEditor.oldValues[DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP];
    newValue = sUnitEditor.oldValues[DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP];
    outcome = DebugToolsUnit_RevalidateTarget(&unit);
    if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
        newValue = GetUnitMaxHp(unit);

    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED
        || unit->curHP != oldValue)
    {
        if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
            outcome = DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_STALE;

        DebugTools_LogEvent(DEBUGTOOLS_LOG_UNIT_HEAL_SKIPPED_INVALID, oldValue, newValue);
        DebugToolsUnit_RecordCommitReject(
            DEBUGTOOLS_UNIT_EDIT_OPERATION_HEAL,
            DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP,
            oldValue,
            newValue,
            outcome);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_PREVIEW,
        DEBUGTOOLS_UNIT_EDIT_OPERATION_HEAL,
        DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP,
        oldValue,
        newValue,
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_PREVIEWED);

    if (oldValue != newValue)
    {
        SetUnitHp(unit, newValue);
        if (unit->curHP != newValue)
        {
            DebugToolsUnit_RecordCommitReject(
                DEBUGTOOLS_UNIT_EDIT_OPERATION_HEAL,
                DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP,
                oldValue,
                newValue,
                DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_RANGE);
            sUnitEditor.closeExpected = 1;
            return DebugToolsUnit_CloseFlags();
        }

        DebugToolsUnit_RefreshMap();
        DebugTools_LogEvent(DEBUGTOOLS_LOG_UNIT_HEAL_APPLIED, oldValue, newValue);
        DebugToolsUnit_RecordTelemetry(
            DEBUGTOOLS_LOG_UNIT_EDIT_APPLIED,
            DEBUGTOOLS_UNIT_EDIT_OPERATION_HEAL,
            DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP,
            oldValue,
            newValue,
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_APPLIED);
    }
    else
    {
        DebugTools_LogEvent(DEBUGTOOLS_LOG_UNIT_HEAL_APPLIED, oldValue, newValue);
        DebugToolsUnit_RecordTelemetry(
            DEBUGTOOLS_LOG_UNIT_EDIT_APPLIED,
            DEBUGTOOLS_UNIT_EDIT_OPERATION_HEAL,
            DEBUGTOOLS_UNIT_EDIT_FIELD_CURRENT_HP,
            oldValue,
            newValue,
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_NO_CHANGE);
    }

    gDebugToolsProbe.unitHealTransactionCount++;
    sUnitEditor.closeExpected = 1;
    return DebugToolsUnit_CloseFlags();
}

static u8 DebugToolsUnit_ClearStatusSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit;
    enum DebugToolsUnitEditOutcome outcome;
    int oldValue = sUnitEditor.oldValues[DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS];

    (void)menu;
    (void)item;

    outcome = DebugToolsUnit_RevalidateTarget(&unit);
    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
    {
        DebugToolsUnit_RecordCommitReject(
            DEBUGTOOLS_UNIT_EDIT_OPERATION_CLEAR_STATUS,
            DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS,
            oldValue,
            UNIT_STATUS_NONE,
            outcome);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    if (unit->statusIndex != oldValue
        || !DebugToolsUnit_IsClearableStatus(oldValue))
    {
        DebugToolsUnit_RecordCommitReject(
            DEBUGTOOLS_UNIT_EDIT_OPERATION_CLEAR_STATUS,
            DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS,
            oldValue,
            UNIT_STATUS_NONE,
            unit->statusIndex != oldValue
                ? DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_STALE
                : DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_PREVIEW,
        DEBUGTOOLS_UNIT_EDIT_OPERATION_CLEAR_STATUS,
        DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS,
        oldValue,
        UNIT_STATUS_NONE,
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_PREVIEWED);
    SetUnitStatus(unit, UNIT_STATUS_NONE);

    if (unit->statusIndex != UNIT_STATUS_NONE || unit->statusDuration != 0)
    {
        DebugToolsUnit_RecordCommitReject(
            DEBUGTOOLS_UNIT_EDIT_OPERATION_CLEAR_STATUS,
            DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS,
            oldValue,
            UNIT_STATUS_NONE,
            DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    DebugToolsUnit_RefreshMap();
    DebugToolsUnit_RecordTelemetry(
        DEBUGTOOLS_LOG_UNIT_EDIT_APPLIED,
        DEBUGTOOLS_UNIT_EDIT_OPERATION_CLEAR_STATUS,
        DEBUGTOOLS_UNIT_EDIT_FIELD_STATUS,
        oldValue,
        UNIT_STATUS_NONE,
        DEBUGTOOLS_UNIT_EDIT_OUTCOME_APPLIED);
    sUnitEditor.closeExpected = 1;
    return DebugToolsUnit_CloseFlags();
}

static u8 DebugToolsUnit_OpenEditorSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    struct Unit* unit;
    const struct MenuDef* menuDef = NULL;
    enum DebugToolsUnitEditOutcome outcome;

    outcome = DebugToolsUnit_RevalidateTarget(&unit);
    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
    {
        DebugToolsUnit_RecordCommitReject(
            DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE,
            DEBUGTOOLS_UNIT_EDIT_FIELD_NONE,
            0,
            0,
            outcome);
        sUnitEditor.closeExpected = 1;
        return DebugToolsUnit_CloseFlags();
    }

    DebugToolsUnit_LoadValues(unit);

    switch (item->def->overrideId)
    {
        case DEBUGTOOLS_UNIT_EDIT_HP_OVERRIDE_ID:
            menuDef = &gDebugToolsUnitHpMenuDef;
            break;

        case DEBUGTOOLS_UNIT_EDIT_STATS_OVERRIDE_ID:
            menuDef = &gDebugToolsUnitStatsMenuDef;
            break;

        case DEBUGTOOLS_UNIT_EDIT_AI_OVERRIDE_ID:
            menuDef = &gDebugToolsUnitAiMenuDef;
            break;

        default:
            DebugToolsUnit_RecordCommitReject(
                DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE,
                DEBUGTOOLS_UNIT_EDIT_FIELD_NONE,
                0,
                0,
                DEBUGTOOLS_UNIT_EDIT_OUTCOME_REJECTED_UNSUPPORTED);
            sUnitEditor.closeExpected = 1;
            return DebugToolsUnit_CloseFlags();
    }

    DebugTools_QueueSubmenuTransition(menu, menuDef);
    if (!DebugTools_IsMenuTransitionScheduled())
        return MENU_ACT_SND6B;

    return DebugToolsUnit_CloseFlags();
}

#ifdef MODERN
#define DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(message, draw) \
    .helpMsgId = (u16)(message), .onDraw = (draw),
#else
#define DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(message, draw)
#endif

static const struct MenuItemDef sUnitMenuItemDefs[] = {
    {
        .name = "Unit",
        .overrideId = DEBUGTOOLS_UNIT_IDENTITY_OVERRIDE_ID,
        .isAvailable = MenuAlwaysDisabled,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_CHARACTER,
            DebugToolsUnit_ReadOnlyMenuItemDraw)
    },
    {
        .name = "Class",
        .overrideId = DEBUGTOOLS_UNIT_STATE_OVERRIDE_ID,
        .isAvailable = MenuAlwaysDisabled,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_CLASS,
            DebugToolsUnit_ReadOnlyMenuItemDraw)
    },
    {
        .name = "Confirm Heal to Full",
        .overrideId = DEBUGTOOLS_UNIT_OVERRIDE_ID,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_HealSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_HEAL_FULL,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {
        .name = "Edit HP",
        .overrideId = DEBUGTOOLS_UNIT_EDIT_HP_OVERRIDE_ID,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_OpenEditorSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_EDIT_HP,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {
        .name = "Edit Stats",
        .overrideId = DEBUGTOOLS_UNIT_EDIT_STATS_OVERRIDE_ID,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_OpenEditorSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_EDIT_STATS,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {
        .name = "Edit AI",
        .overrideId = DEBUGTOOLS_UNIT_EDIT_AI_OVERRIDE_ID,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_OpenEditorSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_EDIT_AI,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {
        .name = "Confirm Clear Status",
        .overrideId = DEBUGTOOLS_UNIT_CLEAR_STATUS_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ClearStatusAvailable,
        .onSelected = DebugToolsUnit_ClearStatusSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_CLEAR_STATUS,
            DebugToolsUnit_ClearStatusMenuItemDraw)
    },
    {
        .name = "Back",
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_CloseSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_FRAMEWORK_BACK,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {0}
};

static const struct MenuItemDef sUnitHpMenuItemDefs[] = {
    {
        .name = "Current HP",
        .overrideId = DEBUGTOOLS_UNIT_CURRENT_HP_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_CURRENT_HP,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Back",
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_ReturnToRootSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_FRAMEWORK_BACK,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {0}
};

static const struct MenuItemDef sUnitStatsMenuItemDefs[] = {
    {
        .name = "Max HP",
        .overrideId = DEBUGTOOLS_UNIT_MAX_HP_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_MAX_HP,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Power",
        .overrideId = DEBUGTOOLS_UNIT_POWER_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_POWER,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Skill",
        .overrideId = DEBUGTOOLS_UNIT_SKILL_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_SKILL,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Speed",
        .overrideId = DEBUGTOOLS_UNIT_SPEED_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_SPEED,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Defense",
        .overrideId = DEBUGTOOLS_UNIT_DEFENSE_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_DEFENSE,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Resistance",
        .overrideId = DEBUGTOOLS_UNIT_RESISTANCE_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_RESISTANCE,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Luck",
        .overrideId = DEBUGTOOLS_UNIT_LUCK_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_LUCK,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Back",
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_ReturnToRootSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_FRAMEWORK_BACK,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {0}
};

static const struct MenuItemDef sUnitAiMenuItemDefs[] = {
    {
        .name = "AI A",
        .overrideId = DEBUGTOOLS_UNIT_AI_A_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_AI_A,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "AI B",
        .overrideId = DEBUGTOOLS_UNIT_AI_B_OVERRIDE_ID,
        .isAvailable = DebugToolsUnit_ValueAvailable,
        .onSelected = DebugToolsUnit_CommitValueSelected,
        .onIdle = DebugToolsUnit_AdjustValue,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_UNIT_AI_B,
            DebugToolsUnit_ValueMenuItemDraw)
    },
    {
        .name = "Back",
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsUnit_ReturnToRootSelected,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_FRAMEWORK_BACK,
            DebugToolsTools_LocalizedMenuItemDraw)
    },
    {0}
};

#ifdef MODERN
static u8 DebugToolsUnit_RootHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    ExpansionMsgId msgId = item->def->onSelected == DebugToolsUnit_CloseSelected
        ? EXP_MSG_DEBUG_HELP_BACK
        : EXP_MSG_DEBUG_HELP_UNIT_ROOT;

    (void)menu;
    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(msgId));
    return 0;
}

static u8 DebugToolsUnit_EditHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    ExpansionMsgId msgId =
        item->def->onSelected == DebugToolsUnit_ReturnToRootSelected
            ? EXP_MSG_DEBUG_HELP_BACK
            : EXP_MSG_DEBUG_HELP_UNIT_EDIT;

    (void)menu;
    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(msgId));
    return 0;
}
#endif

CONST_DATA struct MenuDef gDebugToolsUnitMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sUnitMenuItemDefs,
    DEBUGTOOLS_UNIT_MENU_ON_INIT,
    DebugToolsUnit_OnEnd,
    0,
    DebugToolsUnit_CloseSelected,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsUnit_RootHelpBox
#else
    0,
    0
#endif
};

CONST_DATA struct MenuDef gDebugToolsUnitHpMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sUnitHpMenuItemDefs,
    DEBUGTOOLS_UNIT_MENU_ON_INIT,
    DebugToolsUnit_OnEnd,
    0,
    DebugToolsUnit_ReturnToRootSelected,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsUnit_EditHelpBox
#else
    0,
    0
#endif
};

CONST_DATA struct MenuDef gDebugToolsUnitStatsMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sUnitStatsMenuItemDefs,
    DEBUGTOOLS_UNIT_MENU_ON_INIT,
    DebugToolsUnit_OnEnd,
    0,
    DebugToolsUnit_ReturnToRootSelected,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsUnit_EditHelpBox
#else
    0,
    0
#endif
};

CONST_DATA struct MenuDef gDebugToolsUnitAiMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sUnitAiMenuItemDefs,
    DEBUGTOOLS_UNIT_MENU_ON_INIT,
    DebugToolsUnit_OnEnd,
    0,
    DebugToolsUnit_ReturnToRootSelected,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsUnit_EditHelpBox
#else
    0,
    0
#endif
};

static u8 DebugToolsActions_UnitInspectSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    enum DebugToolsDiagnosticsContext context;
    struct Unit* unit;
    enum DebugToolsUnitEditOutcome outcome;
#if defined(FE8_PORTRAIT_PACKAGE_RUNTIME_TEST)
    struct FaceProc* face;
    struct FaceBlinkProc* mouth;
    u16* mouthTiles;
#endif
    char buf[64];

    (void)item;

    context = DebugToolsDiagnostics_GetSessionContext();
    if (context == DEBUGTOOLS_DIAG_CONTEXT_TITLE
        || (context == DEBUGTOOLS_DIAG_CONTEXT_PREP
            && DebugToolsDiagnostics_IsPrepAtMenuOverlayActive()))
        return MENU_ACT_SND6B;

    DebugToolsUnit_ResetSession();
    outcome = DebugToolsUnit_ResolveCursorTarget(&unit);

    if (outcome == DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
    {
        DebugToolsUnit_SnapshotTarget(unit);
#if defined(FE8_PORTRAIT_PACKAGE_RUNTIME_TEST)
        PutFaceChibi(
            DEBUGTOOLS_PORTRAIT_PROBE_FACE_ID,
            TILEMAP_LOCATED(BG_GetMapBuffer(2), 1, 4),
            DEBUGTOOLS_PORTRAIT_PROBE_CHR,
            DEBUGTOOLS_PORTRAIT_PROBE_PAL,
            FALSE);
        BG_EnableSyncByMask(BG2_SYNC_BIT);
#endif

#if defined(FE8_PORTRAIT_PACKAGE_RUNTIME_TEST)
        gPortraitPackageRuntimeProbe.faceId = DEBUGTOOLS_PORTRAIT_PROBE_FACE_ID;
        gPortraitPackageRuntimeProbe.minimugRenderCount++;
        gPortraitPackageRuntimeProbe.minimugVramWord = DebugToolsTools_ReadU32(
            (const u16*)(VRAM + (DEBUGTOOLS_PORTRAIT_PROBE_CHR * CHR_SIZE) + 0x20));
        gPortraitPackageRuntimeProbe.minimugPaletteWord =
            DebugToolsTools_ReadU32(gPaletteBuffer + (DEBUGTOOLS_PORTRAIT_PROBE_PAL * 0x10));
        face = StartFace2(
            0,
            DEBUGTOOLS_PORTRAIT_PROBE_FACE_ID,
            48,
            24,
            FACE_DISP_KIND(FACE_96x80) | FACE_DISP_TALK_1);
        if (face != NULL)
        {
            SetFaceEyeControl(face, 2);
            gPortraitPackageRuntimeProbe.fullFaceRenderCount++;
            gPortraitPackageRuntimeProbe.mouthDisplayBits =
                GetFaceDisplayBits(face) & (FACE_DISP_TALK_1 | FACE_DISP_TALK_2);
            gPortraitPackageRuntimeProbe.eyeControl = 2;
            gPortraitPackageRuntimeProbe.faceOam2 = face->oam2;

            mouth = (struct FaceBlinkProc*)face->unk_44;
            FaceMouth_Init(mouth);
            mouth->unk_32 = -1;
            mouth->blinkControl = 0;
            FaceMouth_Loop(mouth);
            mouthTiles = (u16*)(
                VRAM + (((face->oam2 + 28) & 0x3FF) * CHR_SIZE));
            gPortraitPackageRuntimeProbe.mouthFrame0 =
                mouthTiles[2] ^ mouthTiles[18] ^ mouthTiles[34] ^ mouthTiles[50];

            mouth->unk_32 = -1;
            mouth->blinkControl = 1;
            FaceMouth_Loop(mouth);
            gPortraitPackageRuntimeProbe.mouthFrame2 =
                mouthTiles[2] ^ mouthTiles[18] ^ mouthTiles[34] ^ mouthTiles[50];
        }
#endif
        {
#ifdef MODERN
            const char* charName =
                (unit->pCharacterData != NULL
                    && unit->pCharacterData->nameTextId != 0)
                    ? GetStringFromIndex(unit->pCharacterData->nameTextId)
                    : NULL;
            if (charName != NULL && charName[0] != '\0')
                sprintf(buf, "%s %d/%d", charName, unit->curHP, GetUnitMaxHp(unit));
            else
                sprintf(buf, "%s %d/%d",
                    DEBUGTOOLS_LOCALIZED_TEXT(EXP_MSG_DEBUG_STATUS_UNIT_HP, "UNIT HP"),
                    unit->curHP, GetUnitMaxHp(unit));
#else
            sprintf(buf, "%s %d/%d",
                DEBUGTOOLS_LOCALIZED_TEXT(EXP_MSG_DEBUG_STATUS_UNIT_HP, "UNIT HP"),
                unit->curHP, GetUnitMaxHp(unit));
#endif
        }
    }
    else
    {
        DebugToolsUnit_ClearProbeTarget();
        DebugToolsUnit_RecordTelemetry(
            DEBUGTOOLS_LOG_UNIT_EDIT_REJECTED,
            DEBUGTOOLS_UNIT_EDIT_OPERATION_NONE,
            DEBUGTOOLS_UNIT_EDIT_FIELD_NONE,
            0,
            0,
            outcome);
        sprintf(buf, "%s", DEBUGTOOLS_LOCALIZED_TEXT(
            EXP_MSG_DEBUG_STATUS_UNIT_UNAVAILABLE, "UNIT N/A"));
    }

    DebugTools_LogEvent(DEBUGTOOLS_LOG_UNIT_INSPECT,
        gDebugToolsProbe.unitInspectLastCurHp, gDebugToolsProbe.unitInspectLastMaxHp);
    DebugToolsTools_ShowStatusLine(buf);

    if (outcome != DEBUGTOOLS_UNIT_EDIT_OUTCOME_INSPECTED)
        return MENU_ACT_SND6B;

    DebugTools_QueueSubmenuTransition(menu, &gDebugToolsUnitMenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

CONST_DATA static struct DebugToolsAction sUnitInspectAction = {
    5, "Unit Inspect", DebugToolsActions_UnitInspectSelected
};

/* --- 6. Convoy inspection/edit ------------------------------------------ */

#ifdef MODERN
#define DEBUGTOOLS_ROM_MENU_ITEM(name, message, id, selected) \
    { "", 0, message, 0, id, MenuAlwaysEnabled, \
        DebugToolsTools_LocalizedMenuItemDraw, selected, 0, 0, 0 }
#else
#define DEBUGTOOLS_ROM_MENU_ITEM(name, message, id, selected) \
    { name, 0, 0, 0, id, MenuAlwaysEnabled, 0, selected, 0, 0, 0 }
#endif

static u8 DebugToolsConvoy_ConfirmSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item);
static u8 DebugToolsConvoy_AddIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item);
static u8 DebugToolsConvoy_ViewSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item);
static u8 DebugToolsConvoy_ViewIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item);
static u8 DebugToolsFlag_ConfirmSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item);
static u8 DebugToolsFlag_ToggleIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item);
static u8 DebugToolsRng_ConfirmSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item);

static int DebugToolsConvoy_IsValidItemId(int itemId)
{
    const struct ItemData* data;

    if (itemId < 1 || itemId > ITEM_ID_CONFIGURED_CAP)
        return 0;

    data = GetItemData(itemId);
    if (data == NULL || data->number != itemId)
        return 0;

    if (data->nameTextId != 0)
        return 1;

#if FE8_EXPANSION_STARTER_CONTENT
    if (ExpansionStarterContentItemName((ItemId)itemId) != NULL)
        return 1;
#endif

    return 0;
}

static u16 DebugToolsConvoy_StepItemId(u16 current, int direction)
{
    int candidate = (int)current;
    int step;

    for (step = 0; step < ITEM_ID_CONFIGURED_CAP; ++step)
    {
        candidate += direction;
        if (candidate < 1)
            candidate = ITEM_ID_CONFIGURED_CAP;
        else if (candidate > ITEM_ID_CONFIGURED_CAP)
            candidate = 1;

        if (DebugToolsConvoy_IsValidItemId(candidate))
            return (u16)candidate;
    }

    return current != 0 ? current : (u16)DEBUGTOOLS_CONVOY_TEST_ITEM;
}

static u16 DebugToolsConvoy_GetOccupiedItemAt(int targetIndex)
{
    const u16* convoy = GetConvoyItemArray();
    int i;
    int seen = 0;

    if (convoy == NULL || targetIndex < 0)
        return 0;

    for (i = 0; i < CONVOY_ITEM_COUNT; ++i)
    {
        if (convoy[i] == 0)
            continue;
        if (seen == targetIndex)
            return convoy[i];
        seen++;
    }

    return 0;
}

#ifdef MODERN
static int DebugToolsConvoy_AddMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    u16 itemId = sConvoySelectedItemId != 0
        ? sConvoySelectedItemId
        : (u16)DEBUGTOOLS_CONVOY_TEST_ITEM;
    const char* name = GetItemName(MakeNewItem(itemId));
    char prefix[12];
    char trimmed[32];
    char buf[44];
    int maxRowPx = (DEBUGTOOLS_MENU_WIDTH_TILES - 2) * 8;

    ClearText(&item->text);
    Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_WHITE);
    sprintf(prefix, "+%02X ", (unsigned int)itemId);
    DebugToolsTools_CopyTruncatedToWidth(
        trimmed,
        (int)sizeof(trimmed),
        (name != NULL && name[0] != '\0') ? name : "?",
        maxRowPx - GetStringTextLen(prefix));
    sprintf(buf, "%s%s", prefix, trimmed);
    Text_DrawString(&item->text, buf);
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    BG_EnableSyncByMask(BG_SYNC_BIT(menu->frontBg));
    return 0;
}

static int DebugToolsConvoy_ViewMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int count = GetConvoyItemCount();
    int maxRowPx = (DEBUGTOOLS_MENU_WIDTH_TILES - 2) * 8;
    char buf[48];

    ClearText(&item->text);
    if (count <= 0)
    {
        char viewLabel[24];
        const char* resolvedView =
            ExpansionLocale_ResolveCurrent(EXP_MSG_DEBUG_CONVOY_VIEW_ITEM);

        strncpy(viewLabel, resolvedView != NULL ? resolvedView : "View", sizeof(viewLabel) - 1);
        viewLabel[sizeof(viewLabel) - 1] = '\0';
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GRAY);
        sprintf(buf, "%s: %s",
            viewLabel,
            ExpansionLocale_ResolveCurrent(EXP_MSG_DEBUG_CONVOY_EMPTY));
        Text_DrawString(&item->text, buf);
    }
    else
    {
        u16 packed;
        const char* name;
        char prefix[16];
        char suffix[12];
        char trimmed[32];

        if ((int)sConvoyBrowseSlot >= count)
            sConvoyBrowseSlot = (u16)(count - 1);
        packed = DebugToolsConvoy_GetOccupiedItemAt((int)sConvoyBrowseSlot);
        name = packed != 0 ? GetItemName(packed) : "?";
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_BLUE);
        sprintf(prefix, "%d/%d ", (int)sConvoyBrowseSlot + 1, count);
        sprintf(suffix, "(%d)", (int)GetItemUses(packed));
        DebugToolsTools_CopyTruncatedToWidth(
            trimmed,
            (int)sizeof(trimmed),
            (name != NULL && name[0] != '\0') ? name : "?",
            maxRowPx - GetStringTextLen(prefix) - GetStringTextLen(suffix));
        sprintf(buf, "%s%s%s", prefix, trimmed, suffix);
        Text_DrawString(&item->text, buf);
    }

    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    BG_EnableSyncByMask(BG_SYNC_BIT(menu->frontBg));
    return 0;
}

static u8 DebugToolsConvoy_OnHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    ExpansionMsgId msgId = EXP_MSG_DEBUG_HELP_BACK;

    (void)menu;
    if (item->def->overrideId == DEBUGTOOLS_CONVOY_OVERRIDE_ID)
        msgId = EXP_MSG_DEBUG_HELP_CONVOY_ADD;
    else if (item->def->overrideId == DEBUGTOOLS_CONVOY_VIEW_OVERRIDE_ID)
        msgId = EXP_MSG_DEBUG_HELP_CONVOY_VIEW;

    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(msgId));
    return 0;
}
#endif

CONST_DATA static struct MenuItemDef sDebugToolsConvoyMenuItems[] = {
    {
        .name = "Confirm Add Item",
        .overrideId = DEBUGTOOLS_CONVOY_OVERRIDE_ID,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsConvoy_ConfirmSelected,
        .onIdle = DebugToolsConvoy_AddIdle,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_ADD_ITEM,
            DebugToolsConvoy_AddMenuItemDraw)
    },
    {
        .name = "View",
        .overrideId = DEBUGTOOLS_CONVOY_VIEW_OVERRIDE_ID,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsConvoy_ViewSelected,
        .onIdle = DebugToolsConvoy_ViewIdle,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONVOY_VIEW_ITEM,
            DebugToolsConvoy_ViewMenuItemDraw)
    },
    DEBUGTOOLS_ROM_MENU_ITEM(
        "Back",
        EXP_MSG_FRAMEWORK_BACK,
        0,
        DebugTools_CancelMenu),
    { 0 },
};

#ifdef MODERN
static int DebugToolsFlag_ToggleMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int flagOn = CheckFlag((int)sFlagSelectedId) != 0;
    char buf[36];

    ClearText(&item->text);
    Text_SetColor(
        &item->text,
        flagOn ? TEXT_COLOR_SYSTEM_GREEN : TEXT_COLOR_SYSTEM_WHITE);
    sprintf(buf, "%s %d:%s",
        ExpansionLocale_ResolveCurrent(EXP_MSG_DEBUG_STATUS_FLAG),
        (int)sFlagSelectedId,
        GetStringFromIndex(flagOn ? MSG_849 : MSG_84A));
    Text_DrawString(&item->text, buf);
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    BG_EnableSyncByMask(BG_SYNC_BIT(menu->frontBg));
    return 0;
}
#endif

static u8 DebugToolsFlag_PhaseControlAvailable(
    const struct MenuItemDef* def,
    int number)
{
    (void)def;
    (void)number;
    return DebugToolsPhaseControl_IsSafeRequestBoundary()
        ? MENU_ENABLED
        : MENU_DISABLED;
}

#ifdef MODERN
static int DebugToolsFlag_TurnMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int pendingTurn = 0;
    int isActive = 0;

    ClearText(&item->text);
    Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_WHITE);

    if (DebugToolsPhaseControl_GetPendingTurn(&pendingTurn))
    {
        if (item->def->overrideId == DEBUGTOOLS_TURN_OVERRIDE_ID)
            isActive = pendingTurn > (int)gPlaySt.chapterTurnNumber;
        else if (item->def->overrideId == DEBUGTOOLS_TURN_DECREMENT_OVERRIDE_ID)
            isActive = pendingTurn < (int)gPlaySt.chapterTurnNumber;
    }

    if (item->availability == MENU_DISABLED)
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GRAY);
    else if (isActive)
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GREEN);

    Text_DrawString(
        &item->text,
        ExpansionLocale_ResolveCurrent((ExpansionMsgId)item->def->helpMsgId));
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    return 0;
}

static int DebugToolsFlag_ModeMenuItemDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int isActive = 0;

    ClearText(&item->text);
    Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_WHITE);

    DebugToolsPhaseControl_Sample();
    if (item->def->overrideId == DEBUGTOOLS_RED_COMPUTER_OVERRIDE_ID)
        isActive = gDebugToolsProbe.phaseControlRedModeSample
            == DEBUGTOOLS_PHASE_CONTROL_COMPUTER;
    else if (item->def->overrideId == DEBUGTOOLS_RED_BLOCKED_OVERRIDE_ID)
        isActive = gDebugToolsProbe.phaseControlRedModeSample
            == DEBUGTOOLS_PHASE_CONTROL_BLOCKED;
    else if (item->def->overrideId == DEBUGTOOLS_GREEN_COMPUTER_OVERRIDE_ID)
        isActive = gDebugToolsProbe.phaseControlGreenModeSample
            == DEBUGTOOLS_PHASE_CONTROL_COMPUTER;
    else if (item->def->overrideId == DEBUGTOOLS_GREEN_BLOCKED_OVERRIDE_ID)
        isActive = gDebugToolsProbe.phaseControlGreenModeSample
            == DEBUGTOOLS_PHASE_CONTROL_BLOCKED;

    if (item->availability == MENU_DISABLED)
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GRAY);
    else if (isActive)
        Text_SetColor(&item->text, TEXT_COLOR_SYSTEM_GREEN);

    Text_DrawString(
        &item->text,
        ExpansionLocale_ResolveCurrent((ExpansionMsgId)item->def->helpMsgId));
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    return 0;
}

static u8 DebugToolsFlag_OnHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    ExpansionMsgId msgId = EXP_MSG_DEBUG_HELP_BACK;

    (void)menu;
    switch (item->def->overrideId)
    {
        case DEBUGTOOLS_FLAG_OVERRIDE_ID:
            msgId = EXP_MSG_DEBUG_HELP_FLAG_TOGGLE;
            break;

        case DEBUGTOOLS_TURN_OVERRIDE_ID:
        case DEBUGTOOLS_TURN_DECREMENT_OVERRIDE_ID:
            msgId = EXP_MSG_DEBUG_HELP_FLAG_TURN;
            break;

        case DEBUGTOOLS_RED_COMPUTER_OVERRIDE_ID:
        case DEBUGTOOLS_RED_BLOCKED_OVERRIDE_ID:
        case DEBUGTOOLS_GREEN_COMPUTER_OVERRIDE_ID:
        case DEBUGTOOLS_GREEN_BLOCKED_OVERRIDE_ID:
            msgId = EXP_MSG_DEBUG_HELP_FLAG_FACTION;
            break;

        default:
            msgId = EXP_MSG_DEBUG_HELP_BACK;
            break;
    }

    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(msgId));
    return 0;
}
#endif

CONST_DATA static struct MenuItemDef sDebugToolsFlagMenuItems[] = {
    {
        .name = "Confirm Toggle Flag",
        .overrideId = DEBUGTOOLS_FLAG_OVERRIDE_ID,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = DebugToolsFlag_ConfirmSelected,
        .onIdle = DebugToolsFlag_ToggleIdle,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_TOGGLE_FLAG,
            DebugToolsFlag_ToggleMenuItemDraw)
    },
    {
        .name = "Apply Turn +1",
        .overrideId = DEBUGTOOLS_TURN_OVERRIDE_ID,
        .isAvailable = DebugToolsFlag_PhaseControlAvailable,
        .onSelected = DebugToolsPhaseControl_ConfirmTurnIncrement,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_TURN_INCREMENT,
            DebugToolsFlag_TurnMenuItemDraw)
    },
    {
        .name = "Apply Turn -1",
        .overrideId = DEBUGTOOLS_TURN_DECREMENT_OVERRIDE_ID,
        .isAvailable = DebugToolsFlag_PhaseControlAvailable,
        .onSelected = DebugToolsPhaseControl_ConfirmTurnDecrement,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_TURN_DECREMENT,
            DebugToolsFlag_TurnMenuItemDraw)
    },
    {
        .name = "Apply R CPU",
        .overrideId = DEBUGTOOLS_RED_COMPUTER_OVERRIDE_ID,
        .isAvailable = DebugToolsFlag_PhaseControlAvailable,
        .onSelected = DebugToolsPhaseControl_ConfirmRedComputer,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_RED_COMPUTER,
            DebugToolsFlag_ModeMenuItemDraw)
    },
    {
        .name = "Apply R Block",
        .overrideId = DEBUGTOOLS_RED_BLOCKED_OVERRIDE_ID,
        .isAvailable = DebugToolsFlag_PhaseControlAvailable,
        .onSelected = DebugToolsPhaseControl_ConfirmRedBlocked,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_RED_BLOCKED,
            DebugToolsFlag_ModeMenuItemDraw)
    },
    {
        .name = "Apply G CPU",
        .overrideId = DEBUGTOOLS_GREEN_COMPUTER_OVERRIDE_ID,
        .isAvailable = DebugToolsFlag_PhaseControlAvailable,
        .onSelected = DebugToolsPhaseControl_ConfirmGreenComputer,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_GREEN_COMPUTER,
            DebugToolsFlag_ModeMenuItemDraw)
    },
    {
        .name = "Apply G Block",
        .overrideId = DEBUGTOOLS_GREEN_BLOCKED_OVERRIDE_ID,
        .isAvailable = DebugToolsFlag_PhaseControlAvailable,
        .onSelected = DebugToolsPhaseControl_ConfirmGreenBlocked,
        DEBUGTOOLS_UNIT_LOCALIZED_FIELDS(
            EXP_MSG_DEBUG_CONFIRM_GREEN_BLOCKED,
            DebugToolsFlag_ModeMenuItemDraw)
    },
    DEBUGTOOLS_ROM_MENU_ITEM(
        "Back",
        EXP_MSG_FRAMEWORK_BACK,
        0,
        DebugTools_CancelMenu),
    { 0 },
};

CONST_DATA static struct MenuItemDef sDebugToolsRngMenuItems[] = {
    DEBUGTOOLS_ROM_MENU_ITEM(
        "Confirm Reseed",
        EXP_MSG_DEBUG_CONFIRM_RESEED,
        DEBUGTOOLS_RNG_OVERRIDE_ID,
        DebugToolsRng_ConfirmSelected),
    DEBUGTOOLS_ROM_MENU_ITEM(
        "Back",
        EXP_MSG_FRAMEWORK_BACK,
        0,
        DebugTools_CancelMenu),
    { 0 },
};

static void DebugToolsConvoy_OnEnd(struct MenuProc* menu)
{
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

CONST_DATA struct MenuDef gDebugToolsConvoyMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sDebugToolsConvoyMenuItems,
    DebugToolsTools_MenuOnInit,
    DebugToolsConvoy_OnEnd,
    0,
    DebugTools_CancelMenu,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsConvoy_OnHelpBox
#else
    0,
    0
#endif
};

static u8 DebugToolsConvoy_AddIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    u16 next = sConvoySelectedItemId;

    if (gKeyStatusPtr->repeatedKeys & DPAD_RIGHT)
    {
        next = DebugToolsConvoy_StepItemId(sConvoySelectedItemId, 1);
    }
    else if (gKeyStatusPtr->repeatedKeys & DPAD_LEFT)
    {
        next = DebugToolsConvoy_StepItemId(sConvoySelectedItemId, -1);
    }
    else if (gKeyStatusPtr->newKeys & L_BUTTON)
    {
        int i;

        for (i = 0; i < DEBUGTOOLS_CONVOY_FAST_STEP; ++i)
            next = DebugToolsConvoy_StepItemId(next, 1);
    }

    if (next != sConvoySelectedItemId)
    {
        sConvoySelectedItemId = next;
#ifdef MODERN
        if (menu != NULL && item != NULL)
            DebugToolsConvoy_AddMenuItemDraw(menu, item);
#else
        (void)menu;
        (void)item;
#endif
    }

    return 0;
}

static u8 DebugToolsConvoy_ViewSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    (void)item;
    return 0;
}

static u8 DebugToolsConvoy_ViewIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int count = GetConvoyItemCount();
    u16 next = sConvoyBrowseSlot;

    if (count <= 1)
        return 0;

    if (gKeyStatusPtr->repeatedKeys & DPAD_RIGHT)
        next = (u16)((sConvoyBrowseSlot + 1) % (u16)count);
    else if (gKeyStatusPtr->repeatedKeys & DPAD_LEFT)
        next = (u16)((sConvoyBrowseSlot + (u16)count - 1) % (u16)count);

    if (next != sConvoyBrowseSlot)
    {
        sConvoyBrowseSlot = next;
#ifdef MODERN
        if (menu != NULL && item != NULL)
            DebugToolsConvoy_ViewMenuItemDraw(menu, item);
#else
        (void)menu;
        (void)item;
#endif
    }

    return 0;
}

static u8 DebugToolsConvoy_ConfirmSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    u16 itemId = sConvoySelectedItemId != 0
        ? sConvoySelectedItemId
        : (u16)DEBUGTOOLS_CONVOY_TEST_ITEM;
    int packed = MakeNewItem(itemId);
    int slot;

    (void)menu;
    (void)item;

    if (packed == 0)
        packed = itemId;

    /* AddItemToConvoy (src/bmcontainer.c) already bounds-checks capacity
     * internally and returns -1 without mutating anything when full --
     * no separate DEBUGTOOLS_ASSERT is needed to keep this bounded, but
     * the result is still explicitly branched on so a full convoy is a
     * logged, visible no-op rather than a silently ignored request. */
    slot = AddItemToConvoy(packed);

    if (slot != -1)
    {
        gDebugToolsProbe.convoyAddTransactionCount++;
        gDebugToolsProbe.convoyLastItemCount = (u32)GetConvoyItemCount();
        DebugTools_LogEvent(DEBUGTOOLS_LOG_CONVOY_ADD_APPLIED,
            (u32)itemId, (u32)slot);
    }
    else
    {
        DebugTools_LogEvent(DEBUGTOOLS_LOG_CONVOY_ADD_SKIPPED_FULL,
            (u32)itemId, 0);
    }

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsActions_ConvoyInspectSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    int count;
    char buf[64];

    (void)item;

    if (DebugToolsDiagnostics_GetSessionContext()
        == DEBUGTOOLS_DIAG_CONTEXT_TITLE)
        return MENU_ACT_SND6B;

    sConvoySelectedItemId = DEBUGTOOLS_CONVOY_TEST_ITEM;
    sConvoyBrowseSlot = 0;

    count = GetConvoyItemCount();
    gDebugToolsProbe.convoyLastItemCount = (u32)count;
    sprintf(buf, "%s %d/%d",
        DEBUGTOOLS_LOCALIZED_TEXT(EXP_MSG_DEBUG_STATUS_CONVOY, "CONVOY"),
        count, (int)CONVOY_ITEM_COUNT);

    DebugTools_LogEvent(DEBUGTOOLS_LOG_CONVOY_INSPECT, (u32)count, 0);
    DebugToolsTools_ShowStatusLine(buf);

    DebugTools_QueueSubmenuTransition(menu, &gDebugToolsConvoyMenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

CONST_DATA static struct DebugToolsAction sConvoyInspectAction = {
    6, "Convoy Inspect", DebugToolsActions_ConvoyInspectSelected
};

/* --- 7. Flag/chapter/turn/faction state action --------------------------- */

static void DebugToolsFlag_OnEnd(struct MenuProc* menu)
{
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

CONST_DATA struct MenuDef gDebugToolsFlagMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sDebugToolsFlagMenuItems,
    DEBUGTOOLS_FLAG_MENU_ON_INIT,
    DebugToolsFlag_OnEnd,
    0,
    DebugTools_CancelMenu,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsFlag_OnHelpBox
#else
    0,
    0
#endif
};

static u8 DebugToolsFlag_ToggleIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int maxFlags = GetChapterFlagBitsSize() * 8;
    u16 next = sFlagSelectedId;

    if (maxFlags <= 1)
        return 0;

    if (gKeyStatusPtr->repeatedKeys & DPAD_RIGHT)
        next = (u16)(sFlagSelectedId + 1 < (u16)maxFlags ? sFlagSelectedId + 1 : 1);
    else if (gKeyStatusPtr->repeatedKeys & DPAD_LEFT)
        next = (u16)(sFlagSelectedId > 1 ? sFlagSelectedId - 1 : (u16)(maxFlags - 1));

    if (next != sFlagSelectedId)
    {
        sFlagSelectedId = next;
        gDebugToolsProbe.debugFlagLastValue = (u32)CheckFlag((int)sFlagSelectedId);
#ifdef MODERN
        if (menu != NULL && item != NULL)
            DebugToolsFlag_ToggleMenuItemDraw(menu, item);
#else
        (void)menu;
        (void)item;
#endif
    }

    return 0;
}

static u8 DebugToolsFlag_ConfirmSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    int flagId = (int)sFlagSelectedId;
    int inRange;

    (void)menu;
    (void)item;

    /* Defense in depth: SetFlag/ClearFlag (src/eventinfo.c) do not
     * themselves bounds-check a chapter-scoped index against
     * GetChapterFlagBitsSize()*8 -- validate the selected flag ID before
     * every mutation via DEBUGTOOLS_ASSERT. */
    inRange = (flagId >= 0) && (flagId < GetChapterFlagBitsSize() * 8);

    DEBUGTOOLS_ASSERT(inRange, DEBUGTOOLS_ASSERT_FLAG_ID_OUT_OF_RANGE);

    if (inRange)
    {
        if (CheckFlag(flagId))
            ClearFlag(flagId);
        else
            SetFlag(flagId);

        gDebugToolsProbe.debugFlagToggleCount++;
        gDebugToolsProbe.debugFlagLastValue = (u32)CheckFlag(flagId);

        DebugTools_LogEvent(DEBUGTOOLS_LOG_FLAG_TOGGLE_APPLIED,
            gDebugToolsProbe.debugFlagLastValue, (u32)flagId);
    }

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsActions_FlagInspectSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    char values[48];
    char redMode[32];
    char greenMode[32];

    (void)item;

    if (DebugToolsDiagnostics_GetSessionContext()
        == DEBUGTOOLS_DIAG_CONTEXT_TITLE)
        return MENU_ACT_SND6B;

    sFlagSelectedId = DEBUGTOOLS_DEBUG_EVENT_FLAG_ID;
    gDebugToolsProbe.chapterIndexSample = (u32)(u8)gPlaySt.chapterIndex;
    gDebugToolsProbe.debugFlagLastValue = (u32)CheckFlag((int)sFlagSelectedId);
    DebugToolsTools_FormatFlagStatus(values, redMode, greenMode);

    DebugTools_LogEvent(DEBUGTOOLS_LOG_FLAG_INSPECT,
        gDebugToolsProbe.chapterIndexSample, gDebugToolsProbe.debugFlagLastValue);
    if (DebugToolsDiagnostics_GetActiveMenu() != NULL)
    {
        char ownedStatus[64];

        DebugToolsTools_FormatOwnedFlagStatus(ownedStatus, redMode, greenMode);
        DebugToolsTools_ShowStatusLine(ownedStatus);
    }
    else
    {
        DebugToolsTools_DrawFlagStatus(values, redMode, greenMode);
    }

    DebugTools_QueueSubmenuTransition(menu, &gDebugToolsFlagMenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

CONST_DATA static struct DebugToolsAction sFlagInspectAction = {
    7, "Flag/Chapter", DebugToolsActions_FlagInspectSelected
};

/* --- 8. RNG inspection/control ------------------------------------------ */

static void DebugToolsRng_OnEnd(struct MenuProc* menu)
{
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

#ifdef MODERN
static u8 DebugToolsRng_OnHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    ExpansionMsgId msgId = item->def->overrideId == DEBUGTOOLS_RNG_OVERRIDE_ID
        ? EXP_MSG_DEBUG_HELP_RNG
        : EXP_MSG_DEBUG_HELP_BACK;

    (void)menu;
    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(msgId));
    return 0;
}
#endif

CONST_DATA struct MenuDef gDebugToolsRngMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sDebugToolsRngMenuItems,
    DebugToolsTools_MenuOnInit,
    DebugToolsRng_OnEnd,
    0,
    DebugTools_CancelMenu,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsRng_OnHelpBox
#else
    0,
    0
#endif
};

static u8 DebugToolsRng_ConfirmSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)menu;
    (void)item;

    /* Same reseed idiom src/gamecontrol.c's Chapter 2/4 launchers already
     * use (SetLCGRNValue then InitRN(AdvanceGetLCGRNValue())) -- a
     * bounded, fully-deterministic RNG control action, never a raw seed
     * write outside of rng.c's own public API. */
    SetLCGRNValue((s32)DEBUGTOOLS_TOOLS_RNG_SEED);
    InitRN((s32)AdvanceGetLCGRNValue());

    gDebugToolsProbe.rngReseedTransactionCount++;
    DebugTools_LogEvent(DEBUGTOOLS_LOG_RNG_RESEED_APPLIED, DEBUGTOOLS_TOOLS_RNG_SEED, 0);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsActions_RngInspectSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    u16 seeds[3];
    char buf[64];

    (void)item;

    StoreRNState(seeds);
    gDebugToolsProbe.rngInspectSeedSample0 = (u32)seeds[0];
    sprintf(buf, "%s %04X",
        DEBUGTOOLS_LOCALIZED_TEXT(EXP_MSG_DEBUG_STATUS_RNG_SEED, "RNG SEED"),
        (unsigned int)seeds[0]);

    DebugTools_LogEvent(DEBUGTOOLS_LOG_RNG_INSPECT, (u32)seeds[0], 0);
    DebugToolsTools_ShowStatusLine(buf);

    DebugTools_QueueSubmenuTransition(menu, &gDebugToolsRngMenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

CONST_DATA static struct DebugToolsAction sRngInspectAction = {
    8, "RNG Inspect", DebugToolsActions_RngInspectSelected
};

/* --- 9. Save compatibility/state + volatile fixture --------------------- */

enum
{
    DEBUGTOOLS_SAVE_GAME0_OVERRIDE_ID = 0xD8,
    DEBUGTOOLS_SAVE_GAME1_OVERRIDE_ID = 0xD9,
    DEBUGTOOLS_SAVE_GAME2_OVERRIDE_ID = 0xDA,
    DEBUGTOOLS_SAVE_SUSPEND_OVERRIDE_ID = 0xDB,
    DEBUGTOOLS_SAVE_COMPLETION_OVERRIDE_ID = 0xDC,
    DEBUGTOOLS_SAVE_TACTICIAN_OVERRIDE_ID = 0xDD,
    DEBUGTOOLS_SAVE_ARM_OVERRIDE_ID = 0xDE,
    DEBUGTOOLS_SAVE_CONTINUE_OVERRIDE_ID = 0xDF
};

static void DebugToolsSaveFixtureSource_BuildMenuItems(void);
static void DebugToolsSaveFixturePreview_BuildMenuItems(void);
static void DebugToolsSaveFixtureFinal_BuildMenuItems(void);
static void DebugToolsSaveState_BuildReadOnlyMenuItems(void);

static void DebugToolsSaveFixture_ShowStatusForMenu(struct MenuProc* menu)
{
    const struct DebugSaveFixturePreview* preview =
        DebugSaveFixture_GetPreview();
    char buf[64];

    if (preview == NULL)
    {
        enum DebugSaveFixtureResult result =
            DebugSaveFixture_GetLastResult();
        const char* label = result
            == DEBUG_SAVE_FIXTURE_ERR_PERSISTENCE_BLOCKED
                ? DEBUGTOOLS_LOCALIZED_TEXT(
                    EXP_MSG_DEBUG_SAVE_FIXTURE_BLOCKED,
                    "Save Blocked")
                : DEBUGTOOLS_LOCALIZED_TEXT(
                    EXP_MSG_DEBUG_SAVE_FIXTURE_INVALID,
                    "Invalid");

        sprintf(buf, "%s %d", label, (int)result);
    }
    else
    {
        if (DebugSaveFixture_GetPhase() == DEBUG_SAVE_FIXTURE_ARMED)
        {
            sprintf(buf, "%s H%04X V%d/E%d",
                DEBUGTOOLS_LOCALIZED_TEXT(
                    EXP_MSG_DEBUG_SAVE_FIXTURE_PREVIEW,
                    "RAM Fixture"),
                (unsigned int)(preview->target.sourceHashLo & 0xFFFF),
                (int)preview->provenance.formatVersion,
                (int)preview->provenance.compatEpoch);
        }
        else
        {
            sprintf(buf, "%s %c%d/G%d #%02X",
                DEBUGTOOLS_LOCALIZED_TEXT(
                    EXP_MSG_DEBUG_SAVE_FIXTURE_PREVIEW,
                    "RAM Fixture"),
                preview->target.sourceKind == DEBUG_SAVE_FIXTURE_SOURCE_GAME
                    ? 'G'
                    : 'S',
                preview->target.sourceKind == DEBUG_SAVE_FIXTURE_SOURCE_GAME
                    ? (int)preview->target.sourceGameSlot
                    : (int)preview->target.resolvedSuspendSlot,
                (int)preview->target.backingGameSlot,
                (unsigned int)(preview->target.generation & 0xFF));
        }
    }

    if (menu == NULL)
        menu = DebugToolsDiagnostics_GetActiveMenu();

    if (menu != NULL)
    {
        DebugToolsTools_ShowStatusLine(buf);
        DebugToolsDiagnostics_DrawStatusText(menu, buf);
        return;
    }

#ifdef MODERN
    if (DebugToolsTools_UsesCjkText())
    {
        DebugToolsTools_DrawCjkStatusLine(buf);
        return;
    }
#endif

    DebugToolsTools_ShowStatusLine(buf);
}

static void DebugToolsSaveFixture_ShowStatus(void)
{
    DebugToolsSaveFixture_ShowStatusForMenu(NULL);
}

static void DebugToolsSaveFixture_MenuOnInit(struct MenuProc* menu)
{
    DebugToolsSaveFixture_ShowStatusForMenu(menu);
}

static enum DebugSaveFixtureResult DebugToolsSaveFixture_PrepareSelected(void)
{
    struct DebugSaveFixturePreview preview;

    if (sSaveFixtureSourceKind == DEBUG_SAVE_FIXTURE_SOURCE_GAME)
        return DebugSaveFixture_PrepareGame(
            (enum DebugSaveFixtureGameSlot)sSaveFixtureSourceGameSlot,
            &sSaveFixtureOverrides,
            &preview);

    return DebugSaveFixture_PrepareLatestSuspend(
        &sSaveFixtureOverrides,
        &preview);
}

#define sSaveStateFrameTile \
    sSaveStateStableLayout.returnTelemetry.frameTile
#define sSaveStateFrameX \
    sSaveStateStableLayout.returnTelemetry.frameX
#define sSaveStateFrameY \
    sSaveStateStableLayout.returnTelemetry.frameY
#define sSaveStateFrameW \
    sSaveStateStableLayout.returnTelemetry.frameW
#define sSaveStateFrameH \
    sSaveStateStableLayout.returnTelemetry.frameH
#define sSaveStateFrameBg \
    sSaveStateStableLayout.returnTelemetry.frameBg
#define sSaveStateBackPending \
    sSaveStateStableLayout.returnTelemetry.framePending

static void DebugToolsSaveState_CaptureFrame(struct MenuProc* menu)
{
    sSaveStateFrameBg = menu->backBg;
    sSaveStateFrameX = menu->rect.x;
    sSaveStateFrameY = menu->rect.y;
    sSaveStateFrameW = menu->rect.w;
    sSaveStateFrameH = menu->rect.h;
    sSaveStateFrameTile = BG_GetMapBuffer(sSaveStateFrameBg)[
        TILEMAP_INDEX(sSaveStateFrameX + 1, sSaveStateFrameY)];
}

static void DebugToolsSaveState_OnEnd(struct MenuProc* menu)
{
    if (sSaveFixtureOpeningPreview)
    {
        sSaveFixtureOpeningPreview = 0;
    }
    else if (DebugSaveFixture_IsActive())
    {
        DebugSaveFixture_Abort(DEBUG_SAVE_FIXTURE_ABORT_CANCEL);
    }
    else
    {
        DebugToolsSaveState_CaptureFrame(menu);
        sSaveStateBackPending = 1;
    }

    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

static void DebugToolsSaveFixturePreview_OnEnd(struct MenuProc* menu)
{
    if (sSaveFixtureOpeningFinal)
    {
        sSaveFixtureOpeningFinal = 0;
    }
    else
    {
        DebugSaveFixture_Abort(DEBUG_SAVE_FIXTURE_ABORT_CANCEL);
    }

    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

static void DebugToolsSaveFixtureFinal_OnEnd(struct MenuProc* menu)
{
    if (sSaveFixtureHandoff)
    {
        sSaveFixtureHandoff = 0;
        DebugTools_EndSessionAfterMenuEnd(menu);
        return;
    }

    DebugSaveFixture_Abort(DEBUG_SAVE_FIXTURE_ABORT_CANCEL);
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

void DebugToolsSaveState_OnHubReturn(void)
{
    u16 currentTile;

    if (!sSaveStateBackPending)
        return;

    currentTile = BG_GetMapBuffer(sSaveStateFrameBg)[
        TILEMAP_INDEX(sSaveStateFrameX + 1, sSaveStateFrameY)];
    /* The owner-backed menu surface can legitimately contain an empty tile. */
    gDebugToolsProbe.saveCompatBackMenuPreserved =
        sSaveStateFrameTile == currentTile;
    gDebugToolsProbe.saveCompatBackReturnCount++;
    sSaveStateBackPending = 0;
}

#ifdef MODERN
static u8 DebugToolsSaveState_OnHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(EXP_MSG_DEBUG_HELP_SAVE_STATE));
    return 0;
}
#endif

CONST_DATA struct MenuDef gDebugToolsSaveStateMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sSaveFixtureMenuItemDefs,
    DEBUGTOOLS_SAVE_MENU_ON_INIT,
    DebugToolsSaveState_OnEnd,
    0,
    DebugTools_CancelMenu,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsSaveState_OnHelpBox
#else
    0,
    0
#endif
};

CONST_DATA struct MenuDef gDebugToolsSaveFixtureSourceMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sSaveFixtureMenuItemDefs,
    DEBUGTOOLS_SAVE_MENU_ON_INIT,
    DebugToolsSaveState_OnEnd,
    0,
    DebugTools_CancelMenu,
    0,
    0
};

CONST_DATA struct MenuDef gDebugToolsSaveFixturePreviewMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sSaveFixtureMenuItemDefs,
    DebugToolsSaveFixture_MenuOnInit,
    DebugToolsSaveFixturePreview_OnEnd,
    0,
    DebugTools_CancelMenu,
    0,
    0
};

CONST_DATA struct MenuDef gDebugToolsSaveFixtureFinalMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sSaveFixtureMenuItemDefs,
    DebugToolsSaveFixture_MenuOnInit,
    DebugToolsSaveFixtureFinal_OnEnd,
    0,
    DebugTools_CancelMenu,
    0,
    0
};

static u8 DebugToolsSaveFixture_PrepareSource(
    struct MenuProc* menu,
    enum DebugSaveFixtureSourceKind kind,
    int gameSlot)
{
    enum DebugSaveFixtureResult result;

    sSaveFixtureSourceKind = kind;
    sSaveFixtureSourceGameSlot = gameSlot;
    result = DebugToolsSaveFixture_PrepareSelected();
    DebugToolsSaveFixture_ShowStatus();

    if (result != DEBUG_SAVE_FIXTURE_OK)
        return MENU_ACT_SND6B;

    sSaveFixtureOpeningPreview = 1;
    DebugToolsSaveFixturePreview_BuildMenuItems();
    DebugTools_QueueSubmenuTransition(
        menu,
        &gDebugToolsSaveFixturePreviewMenuDef);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsSaveFixture_Game0Selected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsSaveFixture_PrepareSource(
        menu,
        DEBUG_SAVE_FIXTURE_SOURCE_GAME,
        DEBUG_SAVE_FIXTURE_GAME0);
}

static u8 DebugToolsSaveFixture_Game1Selected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsSaveFixture_PrepareSource(
        menu,
        DEBUG_SAVE_FIXTURE_SOURCE_GAME,
        DEBUG_SAVE_FIXTURE_GAME1);
}

static u8 DebugToolsSaveFixture_Game2Selected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsSaveFixture_PrepareSource(
        menu,
        DEBUG_SAVE_FIXTURE_SOURCE_GAME,
        DEBUG_SAVE_FIXTURE_GAME2);
}

static u8 DebugToolsSaveFixture_SuspendSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;
    return DebugToolsSaveFixture_PrepareSource(
        menu,
        DEBUG_SAVE_FIXTURE_SOURCE_SUSPEND,
        DEBUG_SAVE_FIXTURE_GAME_NONE);
}

static int DebugToolsSaveFixture_CompletionDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    char buf[64];

    ClearText(&item->text);
    sprintf(buf, "%s %d",
        DEBUGTOOLS_LOCALIZED_TEXT(
            EXP_MSG_DEBUG_SAVE_FIXTURE_COMPLETION,
            "Clears:"),
        (int)sSaveFixtureOverrides.completionCount);
    Text_DrawString(&item->text, buf);
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    return 0;
}

static int DebugToolsSaveFixture_TacticianDraw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    char buf[64];
    const char* value;

    ClearText(&item->text);
    value = sSaveFixtureOverrides.tacticianMode
        == DEBUG_SAVE_FIXTURE_TACTICIAN_KEEP
        ? DEBUGTOOLS_LOCALIZED_TEXT(
            EXP_MSG_DEBUG_SAVE_FIXTURE_KEEP,
            "Keep")
        : DEBUGTOOLS_LOCALIZED_TEXT(
            EXP_MSG_DEBUG_SAVE_FIXTURE_MARKER,
            "Fixture");

    sprintf(buf, "%s %s",
        DEBUGTOOLS_LOCALIZED_TEXT(
            EXP_MSG_DEBUG_SAVE_FIXTURE_TACTICIAN,
            "Name:"),
        value);
    Text_DrawString(&item->text, buf);
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    return 0;
}

static u8 DebugToolsSaveFixture_CompletionSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    (void)item;

    sSaveFixtureOverrides.completionCount++;
    if (sSaveFixtureOverrides.completionCount > MAX_SAVED_GAME_CLEARS)
        sSaveFixtureOverrides.completionCount = 0;

    DebugToolsSaveFixture_PrepareSelected();
    DebugToolsSaveFixture_ShowStatus();
    DebugToolsSaveFixture_CompletionDraw(menu, item);
    return MENU_ACT_SND6A;
}

static u8 DebugToolsSaveFixture_TacticianSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    (void)item;

    sSaveFixtureOverrides.tacticianMode =
        sSaveFixtureOverrides.tacticianMode
        == DEBUG_SAVE_FIXTURE_TACTICIAN_KEEP
            ? DEBUG_SAVE_FIXTURE_TACTICIAN_FIXED_MARKER
            : DEBUG_SAVE_FIXTURE_TACTICIAN_KEEP;

    DebugToolsSaveFixture_PrepareSelected();
    DebugToolsSaveFixture_ShowStatus();
    DebugToolsSaveFixture_TacticianDraw(menu, item);
    return MENU_ACT_SND6A;
}

static u8 DebugToolsSaveFixture_ArmSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    const struct DebugSaveFixturePreview* preview =
        DebugSaveFixture_GetPreview();
    enum DebugSaveFixtureResult result;

    (void)item;

    if (preview == NULL)
        return MENU_ACT_SND6B;

    result = DebugSaveFixture_Arm(&preview->target);
    DebugToolsSaveFixture_ShowStatus();

    if (result != DEBUG_SAVE_FIXTURE_OK)
        return MENU_ACT_SND6B;

    sSaveFixtureOpeningFinal = 1;
    DebugToolsSaveFixtureFinal_BuildMenuItems();
    DebugTools_QueueSubmenuTransition(
        menu,
        &gDebugToolsSaveFixtureFinalMenuDef);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static u8 DebugToolsSaveFixture_ContinueSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    const struct DebugSaveFixturePreview* preview =
        DebugSaveFixture_GetPreview();
    u16 requiredModifiers = L_BUTTON | R_BUTTON;

    (void)menu;
    (void)item;

    if ((gKeyStatusPtr->heldKeys & requiredModifiers) != requiredModifiers
        || !(gKeyStatusPtr->newKeys & A_BUTTON)
        || preview == NULL)
        return MENU_ACT_SND6B;

    if (DebugSaveFixture_RequestContinue(&preview->target)
        != DEBUG_SAVE_FIXTURE_OK)
    {
        DebugToolsSaveFixture_ShowStatus();
        return MENU_ACT_SND6B;
    }

    sSaveFixtureHandoff = 1;
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

static void DebugToolsSaveFixturePreview_BuildMenuItems(void)
{
    memset(
        sSaveFixtureMenuItemDefs,
        0,
        sizeof(sSaveFixtureMenuItemDefs));

    sSaveFixtureMenuItemDefs[0].name = "Clears:";
    sSaveFixtureMenuItemDefs[0].overrideId =
        DEBUGTOOLS_SAVE_COMPLETION_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[0].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[0].onDraw =
        DebugToolsSaveFixture_CompletionDraw;
    sSaveFixtureMenuItemDefs[0].onSelected =
        DebugToolsSaveFixture_CompletionSelected;

    sSaveFixtureMenuItemDefs[1].name = "Name:";
    sSaveFixtureMenuItemDefs[1].overrideId =
        DEBUGTOOLS_SAVE_TACTICIAN_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[1].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[1].onDraw =
        DebugToolsSaveFixture_TacticianDraw;
    sSaveFixtureMenuItemDefs[1].onSelected =
        DebugToolsSaveFixture_TacticianSelected;

    sSaveFixtureMenuItemDefs[2].name = "Arm RAM";
    sSaveFixtureMenuItemDefs[2].overrideId =
        DEBUGTOOLS_SAVE_ARM_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[2].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[2].onSelected =
        DebugToolsSaveFixture_ArmSelected;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[2],
        EXP_MSG_DEBUG_SAVE_FIXTURE_ARM);

    sSaveFixtureMenuItemDefs[3].name = "Back";
    sSaveFixtureMenuItemDefs[3].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[3].onSelected = DebugTools_CancelMenu;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[3],
        EXP_MSG_FRAMEWORK_BACK);

}

static void DebugToolsSaveFixtureFinal_BuildMenuItems(void)
{
    memset(
        sSaveFixtureMenuItemDefs,
        0,
        sizeof(sSaveFixtureMenuItemDefs));

    sSaveFixtureMenuItemDefs[0].name = "Back";
    sSaveFixtureMenuItemDefs[0].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[0].onSelected = DebugTools_CancelMenu;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[0],
        EXP_MSG_FRAMEWORK_BACK);

    sSaveFixtureMenuItemDefs[1].name = "Run RAM";
    sSaveFixtureMenuItemDefs[1].overrideId =
        DEBUGTOOLS_SAVE_CONTINUE_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[1].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[1].onSelected =
        DebugToolsSaveFixture_ContinueSelected;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[1],
        EXP_MSG_DEBUG_SAVE_FIXTURE_CONTINUE);
}

static void DebugToolsSaveState_BuildReadOnlyMenuItems(void)
{
    memset(
        sSaveFixtureMenuItemDefs,
        0,
        sizeof(sSaveFixtureMenuItemDefs));
    sSaveFixtureMenuItemDefs[0].name = "Back";
    sSaveFixtureMenuItemDefs[0].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[0].onSelected = DebugTools_CancelMenu;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[0],
        EXP_MSG_FRAMEWORK_BACK);
}

static void DebugToolsSaveFixtureSource_BuildMenuItems(void)
{
    int item = 0;

    memset(sSaveFixtureMenuItemDefs, 0, sizeof(sSaveFixtureMenuItemDefs));

    sSaveFixtureMenuItemDefs[item].name = "Game 0";
    sSaveFixtureMenuItemDefs[item].overrideId =
        DEBUGTOOLS_SAVE_GAME0_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[item].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[item].onSelected =
        DebugToolsSaveFixture_Game0Selected;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[item],
        EXP_MSG_DEBUG_SAVE_FIXTURE_GAME0);
    item++;

    sSaveFixtureMenuItemDefs[item].name = "Game 1";
    sSaveFixtureMenuItemDefs[item].overrideId =
        DEBUGTOOLS_SAVE_GAME1_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[item].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[item].onSelected =
        DebugToolsSaveFixture_Game1Selected;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[item],
        EXP_MSG_DEBUG_SAVE_FIXTURE_GAME1);
    item++;

    sSaveFixtureMenuItemDefs[item].name = "Game 2";
    sSaveFixtureMenuItemDefs[item].overrideId =
        DEBUGTOOLS_SAVE_GAME2_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[item].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[item].onSelected =
        DebugToolsSaveFixture_Game2Selected;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[item],
        EXP_MSG_DEBUG_SAVE_FIXTURE_GAME2);
    item++;

    sSaveFixtureMenuItemDefs[item].name = "Suspend";
    sSaveFixtureMenuItemDefs[item].overrideId =
        DEBUGTOOLS_SAVE_SUSPEND_OVERRIDE_ID;
    sSaveFixtureMenuItemDefs[item].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[item].onSelected =
        DebugToolsSaveFixture_SuspendSelected;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[item],
        EXP_MSG_DEBUG_SAVE_FIXTURE_LATEST_SUSPEND);
    item++;

    sSaveFixtureMenuItemDefs[item].name = "Back";
    sSaveFixtureMenuItemDefs[item].isAvailable = MenuAlwaysEnabled;
    sSaveFixtureMenuItemDefs[item].onSelected = DebugTools_CancelMenu;
    DEBUGTOOLS_LOCALIZE_ITEM(
        &sSaveFixtureMenuItemDefs[item],
        EXP_MSG_FRAMEWORK_BACK);
}

static u8 DebugToolsActions_SaveStateInspectSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    enum SaveCompatState state;
    char buf[64];

    (void)item;

    /* Read-only: ClassifySramSaveCompat (src/bmsave-lib.c) only inspects
     * the global save header/expansion metadata record and never mutates
     * SRAM or any save-block struct -- see include/save_format.h. This
     * tool never calls BuildCurrentExpansionSaveMeta with a live SRAM
     * target, InitGlobalSaveInfodata, or any writer. */
    state = ClassifySramSaveCompat();
    gDebugToolsProbe.saveCompatLastState = (u32)state;
    gDebugToolsProbe.saveCompatInspectCount++;
    sprintf(buf, "%s %d",
        DEBUGTOOLS_LOCALIZED_TEXT(EXP_MSG_DEBUG_STATUS_SAVE_STATE, "SAVE STATE"),
        (int)state);

    DebugTools_LogEvent(DEBUGTOOLS_LOG_SAVESTATE_INSPECT, (u32)state, 0);
    if (DebugSaveFixture_IsPersistenceBlocked())
    {
        sprintf(buf, "%s",
            DEBUGTOOLS_LOCALIZED_TEXT(
                EXP_MSG_DEBUG_SAVE_FIXTURE_BLOCKED,
                "Save Blocked"));
    }
    else if (DebugSaveFixture_CanPrepare())
    {
        sSaveFixtureOverrides.completionCount = 3;
        sSaveFixtureOverrides.tacticianMode =
            DEBUG_SAVE_FIXTURE_TACTICIAN_FIXED_MARKER;
    }
    else
    {
        sprintf(buf, "%s (S:%d)",
            DEBUGTOOLS_LOCALIZED_TEXT(
                EXP_MSG_DEBUG_SAVE_FIXTURE_TITLE_ONLY,
                "Title Only"),
            (int)state);
    }

    DebugToolsTools_ShowStatusLine(buf);

    if (DebugSaveFixture_CanPrepare())
    {
        DebugToolsSaveFixtureSource_BuildMenuItems();
        DebugTools_QueueSubmenuTransition(
            menu,
            &gDebugToolsSaveFixtureSourceMenuDef);
    }
    else
    {
        DebugToolsSaveState_BuildReadOnlyMenuItems();
        DebugTools_QueueSubmenuTransition(
            menu,
            &gDebugToolsSaveStateMenuDef);
    }

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

CONST_DATA static struct DebugToolsAction sSaveStateInspectAction = {
    9, "Save State", DebugToolsActions_SaveStateInspectSelected
};

static u8 DebugToolsActions_UnitStatEditorSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    (void)item;

#if !FE8_EXPANSION_UNIT_STAT_DEBUG_MENU
    return MENU_ACT_SND6B;
#else
    if (DebugToolsDiagnostics_GetSessionContext() != DEBUGTOOLS_DIAG_CONTEXT_MAP)
        return MENU_ACT_SND6B;

    DebugTools_QueueUnitStatEditorOpen();
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
#endif
}

CONST_DATA static struct DebugToolsAction sUnitStatEditorAction = {
    11, "Unit Stat Editor", DebugToolsActions_UnitStatEditorSelected
};

/* --- Registration -------------------------------------------------------- */

void DebugTools_RegisterExtendedToolActions(void)
{
    /* Internal built-in registration keeps ids 5-9 and 11 unavailable to the
     * contributor API and marks these rows as localized built-ins.
     * Exact repeats are successful no-ops. */
    DebugTools_RegisterBuiltinAction(&sUnitInspectAction);
    DebugTools_RegisterBuiltinAction(&sConvoyInspectAction);
    DebugTools_RegisterBuiltinAction(&sFlagInspectAction);
    DebugTools_RegisterBuiltinAction(&sRngInspectAction);
    DebugTools_RegisterBuiltinAction(&sSaveStateInspectAction);
    DebugTools_RegisterBuiltinAction(&sUnitStatEditorAction);
}

#else /* !FE8_EXPANSION_DEBUGTOOLS_ENABLED */

void DebugTools_RegisterExtendedToolActions(void)
{
    /* No-op: nothing to register in a release build. */
}

#endif /* FE8_EXPANSION_DEBUGTOOLS_ENABLED */

#endif /* FE8_ARCHIVAL_BUILD */
