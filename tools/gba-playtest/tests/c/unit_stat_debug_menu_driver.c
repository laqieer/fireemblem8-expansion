/*
 * Issue #578 -- host-executed behavioral driver for the feature-gated map
 * unit stat debug menu (src/expansion_unit_stat_debug_menu.c) linked directly
 * with the real production src/bmunit.c helpers (GetUnit, GetUnitMaxHp,
 * SetUnitHp, UnitCheckStatCaps, GetCharacterData, GetClassData, and the real
 * gUnitLookup / gUnitArrayBlue / gUnitArrayGreen / gUnitArrayRed /
 * gUnitArrayPurple pools).
 */
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "bm.h"
#include "bmmap.h"
#include "bmunit.h"
#include "hardware.h"
#include "proc.h"
#include "expansion_unit_stat_debug_menu.h"

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "UNIT_STAT_DEBUG_MENU_HOST_TEST: FAIL: %s\n", msg); \
            return 1; \
        } \
    } while (0)

/* Minimal engine globals and UI/proc stand-ins. */
struct BmSt gBmSt;
struct PlaySt gPlaySt;
struct Vec2 gBmMapSize;
u8** gBmMapUnit;
struct LCDControlBuffer gLCDControlBuffer;
u16 gPaletteBuffer[0x200];
static struct KeyStatusBuffer sKeyStatus;
struct KeyStatusBuffer* gKeyStatusPtr = &sKeyStatus;

struct ProcCmd CONST_DATA gProcScr_PlayerPhase[] = { PROC_END };
struct ProcCmd CONST_DATA gProc_BMapMain[] = { PROC_END };
struct ProcCmd CONST_DATA ProcScr_CamMove[] = { PROC_END };

CONST_DATA struct CharacterData gCharacterData[8] = {
    [0] = { .number = 1, .baseCon = 1 },
    [1] = { .number = 2, .baseCon = 2 },
    [2] = { .number = 3, .baseCon = 0 },
    [3] = { .number = 4, .baseCon = 1 },
};

CONST_DATA struct ClassData gClassData[8] = {
    [0] = {
        .number = 1, .baseCon = 5, .baseMov = 5,
        .maxHP = 60, .maxPow = 20, .maxSkl = 20, .maxSpd = 20,
        .maxDef = 20, .maxRes = 20, .maxCon = 20,
    },
    [1] = {
        .number = 2, .baseCon = 8, .baseMov = 6,
        .maxHP = 60, .maxPow = 25, .maxSkl = 24, .maxSpd = 23,
        .maxDef = 22, .maxRes = 21, .maxCon = 25,
    },
    [2] = {
        .number = 3, .baseCon = 6, .baseMov = 5,
        .maxHP = 60, .maxPow = 22, .maxSkl = 22, .maxSpd = 22,
        .maxDef = 20, .maxRes = 20, .maxCon = 20,
    },
    [3] = {
        .number = 4, .baseCon = 7, .baseMov = 7,
        .maxHP = 60, .maxPow = 24, .maxSkl = 24, .maxSpd = 24,
        .maxDef = 24, .maxRes = 24, .maxCon = 22,
    },
};

static u8 sMapUnitBacking[24][32];
static u8* sMapUnitRows[24];
static u16 sBg0Map[32 * 32];
static u16 sBg1Map[32 * 32];

static int sPlayerPhaseExists = 1;
static int sBMapMainExists = 1;
static int sCamMoveExists = 0;
static int sDebugHubActive = 0;
static int sEventActive = 0;
static int sBattleEventActive = 0;
static int sBattleDaemonActive = 0;
static int sBmXFadeActive = 0;
static int sFailNextProcStart = 0;

static struct Proc sActiveMenuProc;
static int sActiveMenuProcLive = 0;
static const struct ProcCmd* sActiveMenuScript = NULL;
static void (*sActiveMenuLoop)(ProcPtr) = NULL;
static void (*sActiveMenuEnd)(ProcPtr) = NULL;

static int sEndSideWindowsCount = 0;
static int sEndAllMusCount = 0;
static int sStartSideWindowsCount = 0;
static int sResetUnitSpriteHoverCount = 0;
static int sResetIconGraphicsCount = 0;
static int sClearBg0Bg1Count = 0;
static int sDrawUiFrameCount = 0;
static int sSetupDebugFontCount = 0;
static int sRefreshEntityCount = 0;
static int sRenderBmMapCount = 0;
static int sRefreshSpritesCount = 0;
static int sPaletteSyncCount = 0;
static int sLastBg0X = -1, sLastBg0Y = -1;
static int sLastBg1X = -1, sLastBg1Y = -1;
static char sRenderedRows[20][32];

u16 GetUnitEquippedWeapon(struct Unit* unit) { (void)unit; return 0; }
int GetItemHpBonus(int item) { (void)item; return 0; }

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    if (script == gProcScr_PlayerPhase)
        return sPlayerPhaseExists ? (ProcPtr)&sPlayerPhaseExists : NULL;
    if (script == gProc_BMapMain)
        return sBMapMainExists ? (ProcPtr)&sBMapMainExists : NULL;
    if (script == ProcScr_CamMove)
        return sCamMoveExists ? (ProcPtr)&sCamMoveExists : NULL;
    if (sActiveMenuProcLive && script == sActiveMenuScript)
        return &sActiveMenuProc;
    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd* script, ProcPtr parent)
{
    int i;
    (void)parent;

    if (sFailNextProcStart)
    {
        sFailNextProcStart = 0;
        return NULL;
    }

    memset(&sActiveMenuProc, 0, sizeof(sActiveMenuProc));
    sActiveMenuScript = script;
    sActiveMenuLoop = NULL;
    sActiveMenuEnd = NULL;

    for (i = 0; script[i].opcode != 0; ++i)
    {
        if (script[i].opcode == 0x04) /* PROC_SET_END_CB */
            sActiveMenuEnd = (void (*)(ProcPtr))script[i].dataPtr;
        else if (script[i].opcode == 0x03) /* PROC_REPEAT */
            sActiveMenuLoop = (void (*)(ProcPtr))script[i].dataPtr;
    }

    sActiveMenuProcLive = 1;
    return &sActiveMenuProc;
}

void Proc_Break(ProcPtr proc)
{
    if (proc == &sActiveMenuProc && sActiveMenuProcLive)
    {
        sActiveMenuProcLive = 0;
        if (sActiveMenuEnd != NULL)
            sActiveMenuEnd(proc);
    }
}

void Proc_EndEach(const struct ProcCmd* script)
{
    if (sActiveMenuProcLive && script == sActiveMenuScript)
    {
        sActiveMenuProcLive = 0;
        if (sActiveMenuEnd != NULL)
            sActiveMenuEnd(&sActiveMenuProc);
    }
}

int DebugTools_IsHubActive(void) { return sDebugHubActive; }
s8 EventEngineExists(void) { return (s8)sEventActive; }
bool BattleEventEngineExists(void) { return sBattleEventActive != 0; }
bool IsBattleDeamonActive(void) { return sBattleDaemonActive != 0; }
bool8 DoesBMXFADEExist(void) { return (bool8)sBmXFadeActive; }

u16* BG_GetMapBuffer(int bg) { return bg == 0 ? sBg0Map : sBg1Map; }
void BG_SetPosition(u16 bg, u16 x, u16 y)
{
    gLCDControlBuffer.bgoffset[bg].x = x;
    gLCDControlBuffer.bgoffset[bg].y = y;
    if (bg == 0) { sLastBg0X = x; sLastBg0Y = y; }
    if (bg == 1) { sLastBg1X = x; sLastBg1Y = y; }
}
void EnablePaletteSync(void) { sPaletteSyncCount++; }
void ClearBg0Bg1(void) { sClearBg0Bg1Count++; }
void DrawUiFrame2(int x, int y, int w, int h, int style)
{
    (void)x; (void)y; (void)w; (void)h; (void)style;
    sDrawUiFrameCount++;
}
void SetupDebugFontForBG(int bg, int offset)
{
    (void)bg; (void)offset;
    sSetupDebugFontCount++;
}
void PrintDebugStringToBG(u16* dest, const char* str)
{
    int offset = (int)(dest - sBg0Map);
    int row = offset / 32;
    if (row >= 0 && row < 20)
    {
        strncpy(sRenderedRows[row], str, 31);
        sRenderedRows[row][31] = '\0';
    }
}
void EndAllMus(void) { sEndAllMusCount++; }
void EndPlayerPhaseSideWindows(void) { sEndSideWindowsCount++; }
void StartPlayerPhaseSideWindows(void) { sStartSideWindowsCount++; }
void ResetUnitSpriteHover(void) { sResetUnitSpriteHoverCount++; }
void ResetIconGraphics(void) { sResetIconGraphicsCount++; }
void RefreshEntityBmMaps(void) { sRefreshEntityCount++; }
void RenderBmMap(void) { sRenderBmMapCount++; }
void RefreshUnitSprites(void) { sRefreshSpritesCount++; }
void m4aSongNumStart(u16 songId) { (void)songId; }
void SetCursorMapPosition(int x, int y)
{
    gBmSt.playerCursor.x = (s16)x;
    gBmSt.playerCursor.y = (s16)y;
}
u16 GetCameraCenteredX(int x)
{
    int result = x - DISPLAY_WIDTH / 2;
    if (result < 0)
        result = 0;
    if (result > gBmSt.cameraMax.x)
        result = gBmSt.cameraMax.x;
    return (u16)(result & ~0xF);
}
u16 GetCameraCenteredY(int y)
{
    int result = y - DISPLAY_HEIGHT / 2;
    if (result < 0)
        result = 0;
    if (result > gBmSt.cameraMax.y)
        result = gBmSt.cameraMax.y;
    return (u16)(result & ~0xF);
}

static void StepLoop(u16 held, u16 newKeys, u16 repeated)
{
    sKeyStatus.heldKeys = held;
    sKeyStatus.newKeys = newKeys;
    sKeyStatus.repeatedKeys = repeated;
    if (sActiveMenuProcLive && sActiveMenuLoop != NULL)
        sActiveMenuLoop(&sActiveMenuProc);
}

static void InitMapAndUnits(void)
{
    int y;
    int i;

    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
    memset(gPaletteBuffer, 0, sizeof(gPaletteBuffer));
    memset(&sKeyStatus, 0, sizeof(sKeyStatus));
    memset(sMapUnitBacking, 0, sizeof(sMapUnitBacking));
    memset(&gExpansionUnitStatDebugMenuProbe, 0, sizeof(gExpansionUnitStatDebugMenuProbe));

    for (y = 0; y < 24; ++y)
        sMapUnitRows[y] = sMapUnitBacking[y];
    gBmMapUnit = sMapUnitRows;
    gBmMapSize.x = 15;
    gBmMapSize.y = 10;

    for (i = 1; i < 0x100; ++i)
    {
        struct Unit* u = GetUnit(i);
        if (u != NULL)
        {
            memset(u, 0, sizeof(*u));
            u->index = (s8)i;
        }
    }

    gPaletteBuffer[PAL_BACKDROP_OFFSET] = 0x1234;
    gPaletteBuffer[2] = 0x5678;
    gLCDControlBuffer.dispcnt.bg0_on = 1;
    gLCDControlBuffer.dispcnt.bg1_on = 1;
    gLCDControlBuffer.bgoffset[0].x = 4;
    gLCDControlBuffer.bgoffset[0].y = 8;
    gLCDControlBuffer.bgoffset[1].x = 2;
    gLCDControlBuffer.bgoffset[1].y = 6;
}

static struct Unit* SeedUnit(int slot, int charIdx, int classIdx, int x, int y, int curHp, int maxHp)
{
    struct Unit* u = GetUnit(slot);
    memset(u, 0, sizeof(*u));
    u->index = (s8)slot;
    u->pCharacterData = &gCharacterData[charIdx];
    u->pClassData = &gClassData[classIdx];
    u->level = 5;
    u->exp = (slot & 0xC0) == FACTION_BLUE ? 20 : UNIT_EXP_DISABLED;
    u->maxHP = (s8)maxHp;
    u->curHP = (s8)curHp;
    u->pow = 8;
    u->skl = 9;
    u->spd = 10;
    u->lck = 6;
    u->def = 7;
    u->res = 4;
    u->conBonus = 0;
    u->movBonus = 0;
    u->xPos = (s8)x;
    u->yPos = (s8)y;
    sMapUnitBacking[y][x] = (u8)slot;
    return u;
}

int main(void)
{
    struct Unit* blue;
    struct Unit* red;
    struct Unit* green;
    struct Unit* purple;
    u8 slots[16];
    int count;
    int minVal = 0, maxVal = 0;

    /* 1. Empty map fails closed cleanly. */
    InitMapAndUnits();
    CHECK(ExpansionUnitStatDebugMenu_CollectLiveUnitSlots(slots, 16) == 0,
          "empty map must report 0 live units");
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_EMPTY,
          "opening on empty map must reject with REJECTED_EMPTY");
    CHECK(!ExpansionUnitStatDebugMenu_IsActive(),
          "rejected open must not leave menu active");

    /* 2. Seed all four factions: Blue (0x01), Red (0x81), Green (0x41), 4P/Purple (0xC1). */
    blue   = SeedUnit(FACTION_BLUE + 1,   0, 0, 2, 2, 18, 22);
    red    = SeedUnit(FACTION_RED + 1,    1, 1, 5, 3, 28, 30);
    green  = SeedUnit(FACTION_GREEN + 1,  2, 2, 7, 4, 15, 20);
    purple = SeedUnit(FACTION_PURPLE + 1, 3, 3, 9, 5, 24, 26);

    /* Add ineligible units (dead, hidden, rescued, out-of-bounds) to verify filtering. */
    {
        struct Unit* deadU = SeedUnit(FACTION_BLUE + 2, 0, 0, 1, 1, 10, 20);
        deadU->state = US_DEAD;
        struct Unit* hiddenU = SeedUnit(FACTION_RED + 2, 1, 1, 3, 1, 10, 20);
        hiddenU->state = US_HIDDEN;
        struct Unit* rescuedU = SeedUnit(FACTION_GREEN + 2, 2, 2, 4, 1, 10, 20);
        rescuedU->state = US_RESCUED;
        struct Unit* oobU = SeedUnit(FACTION_PURPLE + 2, 3, 3, 1, 2, 10, 20);
        oobU->xPos = 35;
    }

    count = ExpansionUnitStatDebugMenu_CollectLiveUnitSlots(slots, 16);
    CHECK(count == 4, "must collect exactly the 4 live units across Blue/Red/Green/4P");
    CHECK(slots[0] == (u8)(FACTION_BLUE + 1)
          && slots[1] == (u8)(FACTION_RED + 1)
          && slots[2] == (u8)(FACTION_GREEN + 1)
          && slots[3] == (u8)(FACTION_PURPLE + 1),
          "live unit scan order must be Blue -> Red -> Green -> 4P/Purple");

    /* 3. Verify bounds: Red maxHP cap=120, Blue/Green/4P maxHP cap=60, CON/MOV save bounds. */
    CHECK(ExpansionUnitStatDebugMenu_GetFieldBounds(red, EXPANSION_UNIT_STAT_FIELD_MAX_HP, &minVal, &maxVal)
          && minVal == 1 && maxVal == 120,
          "Red unit Max HP bound must be 1..120 per UNIT_MHP_MAX");
    CHECK(ExpansionUnitStatDebugMenu_GetFieldBounds(purple, EXPANSION_UNIT_STAT_FIELD_MAX_HP, &minVal, &maxVal)
          && minVal == 1 && maxVal == 60,
          "4P/Purple unit Max HP bound must be 1..60 per UNIT_MHP_MAX");
    CHECK(ExpansionUnitStatDebugMenu_GetFieldBounds(blue, EXPANSION_UNIT_STAT_FIELD_CON_BONUS, &minVal, &maxVal)
          && minVal == 0 && maxVal == 14,
          "Blue CON bonus max must equal maxCon - baseCon (20 - 6 = 14)");
    CHECK(ExpansionUnitStatDebugMenu_GetFieldBounds(purple, EXPANSION_UNIT_STAT_FIELD_MOV_BONUS, &minVal, &maxVal)
          && minVal == 0 && maxVal == 8,
          "4P MOV bonus max must equal 15 - baseMov (15 - 7 = 8)");

    /* 4. Soft-reset chord must NOT open the menu via MapHotkeyCheck. */
    gBmSt.playerCursor.x = 9;
    gBmSt.playerCursor.y = 5;
    sKeyStatus.heldKeys = A_BUTTON | B_BUTTON | SELECT_BUTTON | START_BUTTON;
    sKeyStatus.newKeys = A_BUTTON;
    ExpansionUnitStatDebugMenu_MapHotkeyCheck();
    CHECK(!ExpansionUnitStatDebugMenu_IsActive(),
          "A+B+SELECT+START soft-reset chord must never open unit stat debug menu");

    /* 5. Cursor-first open directly on the 4P/Purple unit at (9,5) via SELECT+A! */
    sKeyStatus.heldKeys = SELECT_BUTTON | A_BUTTON;
    sKeyStatus.newKeys = A_BUTTON;
    ExpansionUnitStatDebugMenu_MapHotkeyCheck();
    CHECK(ExpansionUnitStatDebugMenu_IsActive(),
          "SELECT+A over 4P/Purple unit must open menu");
    CHECK(gExpansionUnitStatDebugMenuProbe.activeSlot == (u8)(FACTION_PURPLE + 1)
          && gExpansionUnitStatDebugMenuProbe.activeFaction == FACTION_PURPLE,
          "cursor-first open over 4P/Purple must bind slot 0xC1");
    CHECK(strstr(sRenderedRows[3], "[4P  ]") != NULL,
          "header row must display [4P  ] faction tag");

    /* Reentrancy: repeated Open while active must reject cleanly without incrementing openCount. */
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_ALREADY_ACTIVE,
          "reentrant Open must return REJECTED_ALREADY_ACTIVE");
    CHECK(gExpansionUnitStatDebugMenuProbe.openCount == 1,
          "openCount must remain 1 after reentrant Open");

    /* Entry-combo latch: holding SELECT+A on first OnLoop frame must NOT mutate level (+5). */
    StepLoop(SELECT_BUTTON | A_BUTTON, A_BUTTON, A_BUTTON);
    CHECK(purple->level == 5, "entry combo latch must prevent accidental A (+5) on entry");

    /* Release entry combo so normal controls become active. */
    StepLoop(0, 0, 0);

    /* Reentrant SELECT+A chord while already open must NOT fire A (+5) or Reset. */
    {
        u32 rejectsBefore = gExpansionUnitStatDebugMenuProbe.rejectCount;

        StepLoop(SELECT_BUTTON | A_BUTTON, A_BUTTON, A_BUTTON);
        CHECK(purple->level == 5,
              "reentrant SELECT+A while open must not mutate stats via A (+5)");
        CHECK(gExpansionUnitStatDebugMenuProbe.openCount == 1
              && gExpansionUnitStatDebugMenuProbe.rejectCount == rejectsBefore + 1
              && gExpansionUnitStatDebugMenuProbe.lastOutcome
                  == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_ALREADY_ACTIVE,
              "reentrant SELECT+A while open must record REJECTED_ALREADY_ACTIVE");
        StepLoop(0, 0, 0);
    }

    /* Tweak all 12 stats on 4P/Purple! */
    /* Row 0: LV (+1 -> 6, then A +5 -> 11) */
    StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->level == 6, "4P LV RIGHT must increment 5 -> 6");
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(purple->level == 11, "4P LV A (+5) must increment 6 -> 11");

    /* Row 1: EXP (-- -> 0 on RIGHT, then back to -- on LEFT, then A -> 5) */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN);
    StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->exp == 0, "4P EXP RIGHT from UNIT_EXP_DISABLED must enter 0");
    StepLoop(DPAD_LEFT, DPAD_LEFT, DPAD_LEFT);
    CHECK(purple->exp == UNIT_EXP_DISABLED, "4P EXP LEFT from 0 must toggle to UNIT_EXP_DISABLED");
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(purple->exp == 5, "4P EXP A (+5) from UNIT_EXP_DISABLED must set 5");

    /* Row 2: HP (24 -> 23 -> 26 clamped at maxHP=26) */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN);
    StepLoop(DPAD_LEFT, DPAD_LEFT, DPAD_LEFT);
    CHECK(purple->curHP == 23, "4P HP LEFT must decrement 24 -> 23");
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(purple->curHP == 26, "4P HP A (+5) must clamp at GetUnitMaxHp (26)");

    /* Row 3: MHP (lower MHP below curHP -> curHP must clamp safely!) */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN);
    StepLoop(DPAD_LEFT, DPAD_LEFT, DPAD_LEFT);
    CHECK(purple->maxHP == 25 && purple->curHP == 25,
          "lowering 4P MHP below curHP must clamp curHP to new MHP");

    /* Rows 4..11: STR, SKL, SPD, LCK, DEF, RES, CON, MOV */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->pow == 9, "4P STR RIGHT must increment 8 -> 9");
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->skl == 10, "4P SKL RIGHT must increment 9 -> 10");
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->spd == 11, "4P SPD RIGHT must increment 10 -> 11");
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->lck == 7, "4P LCK RIGHT must increment 6 -> 7");
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->def == 8, "4P DEF RIGHT must increment 7 -> 8");
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
    CHECK(purple->res == 5, "4P RES RIGHT must increment 4 -> 5");
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(purple->conBonus == 5, "4P CON A (+5) must set conBonus = 5");
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(purple->movBonus == 5, "4P MOV A (+5) must set movBonus = 5");

    /* SELECT resets 4P snapshot, then re-apply one edit so 4P stays modified! */
    StepLoop(SELECT_BUTTON, SELECT_BUTTON, 0);
    CHECK(purple->level == 5 && purple->exp == UNIT_EXP_DISABLED
          && purple->curHP == 24 && purple->maxHP == 26
          && purple->pow == 8 && purple->conBonus == 0 && purple->movBonus == 0,
          "SELECT must restore all 12 stats to session snapshot");
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(purple->movBonus == 5, "re-editing 4P MOV after SELECT must succeed");

    /* 6. R cycles wrap-around: 4P -> Blue -> Red -> Green! Edit each faction! */
    /* R: 4P -> Blue */
    StepLoop(R_BUTTON, R_BUTTON, 0);
    CHECK(gExpansionUnitStatDebugMenuProbe.activeSlot == (u8)(FACTION_BLUE + 1)
          && gBmSt.playerCursor.x == 2 && gBmSt.playerCursor.y == 2,
          "R from 4P must wrap to Blue and move cursor to (2,2)");
    CHECK(strstr(sRenderedRows[3], "[BLUE]") != NULL, "header must show [BLUE]");
    /* START full-heals Blue (18 -> 22) and A tweaks MOV (+5) */
    StepLoop(START_BUTTON, START_BUTTON, 0);
    CHECK(blue->curHP == 22, "START must full-heal Blue unit 18 -> 22");
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(blue->movBonus == 5, "Blue MOV +5 must apply");

    /* R: Blue -> Red */
    StepLoop(R_BUTTON, R_BUTTON, 0);
    CHECK(gExpansionUnitStatDebugMenuProbe.activeSlot == (u8)(FACTION_RED + 1),
          "R from Blue must switch to Red");
    CHECK(strstr(sRenderedRows[3], "[RED ]") != NULL, "header must show [RED ]");
    /* Move UP to MHP (row 3 from row 11 -> wrap DOWN 4 times: 11->0->1->2->3) */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); /* 0: LV */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); /* 1: EXP */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); /* 2: HP */
    StepLoop(DPAD_DOWN, DPAD_DOWN, DPAD_DOWN); /* 3: MHP */
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(red->maxHP == 35, "Red MHP A (+5) must increment 30 -> 35");
    /* Push Red MHP past 60 up to 120 to confirm Red 120 cap via real UnitCheckStatCaps! */
    red->maxHP = 118;
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(red->maxHP == 120, "Red MHP must reach and clamp at 120");

    /* R: Red -> Green */
    StepLoop(R_BUTTON, R_BUTTON, 0);
    CHECK(gExpansionUnitStatDebugMenuProbe.activeSlot == (u8)(FACTION_GREEN + 1),
          "R from Red must switch to Green");
    CHECK(strstr(sRenderedRows[3], "[GRN ]") != NULL, "header must show [GRN ]");
    StepLoop(A_BUTTON, A_BUTTON, 0);
    CHECK(green->maxHP == 25, "Green MHP A (+5) must increment 20 -> 25");

    /* L switches backward: Green -> Red */
    StepLoop(L_BUTTON, L_BUTTON, 0);
    CHECK(gExpansionUnitStatDebugMenuProbe.activeSlot == (u8)(FACTION_RED + 1),
          "L from Green must switch back to Red");

    CHECK(gExpansionUnitStatDebugMenuProbe.editedFactionMask == 0x0Fu,
          "all 4 factions (Blue/Green/Red/4P) must be recorded in editedFactionMask");

    /* 7. Exit with B -> restores palette, BG offsets, side windows, refreshes map! */
    StepLoop(B_BUTTON, B_BUTTON, 0);
    CHECK(!ExpansionUnitStatDebugMenu_IsActive(), "B must close the menu");
    CHECK(gExpansionUnitStatDebugMenuProbe.closeCount == 1
          && gExpansionUnitStatDebugMenuProbe.refreshCount == 1
          && gExpansionUnitStatDebugMenuProbe.lastOutcome == EXPANSION_UNIT_STAT_OUTCOME_CLOSED,
          "B close must refresh map and record CLOSED");
    CHECK(gPaletteBuffer[PAL_BACKDROP_OFFSET] == 0x1234 && gPaletteBuffer[2] == 0x5678,
          "B close must restore saved palette entries");
    CHECK(sLastBg0X == 4 && sLastBg0Y == 8 && sLastBg1X == 2 && sLastBg1Y == 6,
          "B close must restore saved BG0/BG1 offsets");
    CHECK(sStartSideWindowsCount == 1 && sRefreshEntityCount == 1
          && sRenderBmMapCount == 5 && sRefreshSpritesCount == 5
          && sEndAllMusCount == 1 && sResetUnitSpriteHoverCount == 1
          && sResetIconGraphicsCount == 1,
          "open/switch/close must end hover MUs, rerender on 4 unit switches + close, reset icon cache and unit sprite hover, and restart side windows");

    /* 7b. Large-map off-screen unit switch snaps gBmSt.camera and rerenders map/sprites. */
    gBmMapSize.x = 30;
    gBmMapSize.y = 20;
    gBmSt.cameraMax.x = 30 * 16 - DISPLAY_WIDTH;
    gBmSt.cameraMax.y = 20 * 16 - DISPLAY_HEIGHT;
    gBmSt.camera.x = 0;
    gBmSt.camera.y = 0;
    gBmSt.cameraPrevious = gBmSt.camera;
    purple->xPos = 24;
    purple->yPos = 16;
    gBmSt.playerCursor.x = 2;
    gBmSt.playerCursor.y = 2;
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_OPENED,
          "open on large map must succeed");
    StepLoop(0, 0, 0);
    /* L wraps from Blue (idx 0) to 4P/Purple at (24,16) off-screen! */
    {
        int renderBefore = sRenderBmMapCount;
        int spritesBefore = sRefreshSpritesCount;

        StepLoop(L_BUTTON, L_BUTTON, 0);
        CHECK(gExpansionUnitStatDebugMenuProbe.activeSlot == (u8)(FACTION_PURPLE + 1)
              && gBmSt.playerCursor.x == 24 && gBmSt.playerCursor.y == 16
              && gBmSt.camera.x == GetCameraCenteredX(24 * 16)
              && gBmSt.camera.y == GetCameraCenteredY(16 * 16)
              && gBmSt.cameraPrevious.x == gBmSt.camera.x
              && gBmSt.cameraPrevious.y == gBmSt.camera.y
              && sRenderBmMapCount == renderBefore + 1
              && sRefreshSpritesCount == spritesBefore + 1,
              "switching to off-screen unit must snap gBmSt.camera and rerender map/sprites");
    }

    /* 7c. Editing a non-MHP stat on an over-cap Blue unit (61/61 HP) must clamp curHP to 60. */
    {
        s8 savedMax = blue->maxHP;
        s8 savedCur = blue->curHP;
        s8 savedPow = blue->pow;

        blue->maxHP = 61;
        blue->curHP = 61;
        CHECK(ExpansionUnitStatDebugMenu_ApplyFieldDelta(
                  blue, EXPANSION_UNIT_STAT_FIELD_POW, 1)
              == EXPANSION_UNIT_STAT_OUTCOME_APPLIED,
              "editing POW on over-cap Blue unit must succeed");
        CHECK(blue->maxHP == 60 && blue->curHP == 60
              && ExpansionUnitStatDebugMenu_IsUnitEligible(blue, FACTION_BLUE + 1),
              "UnitCheckStatCaps lowering maxHP must also clamp curHP so unit stays eligible");
        blue->maxHP = savedMax;
        blue->curHP = savedCur;
        blue->pow = savedPow;
    }
    /* Mid-session conflict with active DebugTools hub must NOT wipe BG0/BG1 or spawn side windows,
     * but must still invalidate the overwritten icon tile cache. */
    {
        int clearBefore = sClearBg0Bg1Count;
        int sideBefore = sStartSideWindowsCount;
        int iconResetBefore = sResetIconGraphicsCount;

        sDebugHubActive = 1;
        StepLoop(0, 0, 0);
        CHECK(!ExpansionUnitStatDebugMenu_IsActive()
              && gExpansionUnitStatDebugMenuProbe.lastOutcome
                  == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT,
              "mid-session active DebugTools hub must close with REJECTED_CONFLICT");
        CHECK(sClearBg0Bg1Count == clearBefore && sStartSideWindowsCount == sideBefore,
              "conflict close with competing display owner must not clear BG0/BG1 or spawn side windows");
        CHECK(sResetIconGraphicsCount == iconResetBefore + 1,
              "conflict close must still invalidate overwritten icon cache via ResetIconGraphics");
        sDebugHubActive = 0;
    }

    /* 7d. Single-unit map: L/R must be a no-op and preserve the entry snapshot for SELECT reset. */
    {
        u32 switchesBefore = gExpansionUnitStatDebugMenuProbe.unitSwitchCount;
        s8 origLevel = purple->level;

        blue->state |= US_HIDDEN;
        red->state |= US_HIDDEN;
        green->state |= US_HIDDEN;
        gBmSt.playerCursor.x = purple->xPos;
        gBmSt.playerCursor.y = purple->yPos;
        CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_OPENED,
              "single-unit open on 4P must succeed");
        StepLoop(0, 0, 0);
        StepLoop(DPAD_RIGHT, DPAD_RIGHT, DPAD_RIGHT);
        CHECK(purple->level == origLevel + 1, "single-unit LV RIGHT must increment");
        StepLoop(R_BUTTON, R_BUTTON, 0);
        StepLoop(L_BUTTON, L_BUTTON, 0);
        CHECK(gExpansionUnitStatDebugMenuProbe.unitSwitchCount == switchesBefore,
              "L/R on single-unit map must not count as a unit switch");
        StepLoop(SELECT_BUTTON, SELECT_BUTTON, 0);
        CHECK(purple->level == origLevel,
              "SELECT after L/R on single-unit map must restore original pre-edit snapshot");
        StepLoop(B_BUTTON, B_BUTTON, 0);
        blue->state &= ~US_HIDDEN;
        red->state &= ~US_HIDDEN;
        green->state &= ~US_HIDDEN;
    }
    purple->xPos = 9;
    purple->yPos = 5;
    gBmMapSize.x = 15;
    gBmMapSize.y = 10;
    gBmSt.cameraMax.x = 0;
    gBmSt.cameraMax.y = 0;

    /* 8. Empty-tile cursor fallback opens first live unit (Blue 0x01). */
    gBmSt.playerCursor.x = 0;
    gBmSt.playerCursor.y = 0;
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_OPENED,
          "empty cursor tile must fall back to first live unit on map");
    CHECK(gExpansionUnitStatDebugMenuProbe.activeSlot == (u8)(FACTION_BLUE + 1),
          "empty-tile fallback must pick Blue slot 0x01 first");

    /* 9. Stale target mid-session (unit dies while menu open) closes cleanly. */
    blue->state |= US_DEAD;
    StepLoop(0, 0, 0);
    CHECK(!ExpansionUnitStatDebugMenu_IsActive()
          && gExpansionUnitStatDebugMenuProbe.lastOutcome == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_STALE,
          "unit becoming dead mid-session must fail closed with REJECTED_STALE");
    blue->state &= ~US_DEAD;

    /* 10. Context conflicts (debugtools hub, event, battle, fade, cam move, non-PlayerPhase). */
    sDebugHubActive = 1;
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT,
          "active debugtools hub must reject open");
    sDebugHubActive = 0;

    sEventActive = 1;
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT,
          "active event engine must reject open");
    sEventActive = 0;

    sBattleDaemonActive = 1;
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT,
          "active battle daemon must reject open");
    sBattleDaemonActive = 0;

    sPlayerPhaseExists = 0;
    CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT,
          "missing PlayerPhase must reject open");
    sPlayerPhaseExists = 1;

    /* 11. Proc_Start failure must not increment openCount or closeCount. */
    {
        u32 opensBefore = gExpansionUnitStatDebugMenuProbe.openCount;
        u32 closesBefore = gExpansionUnitStatDebugMenuProbe.closeCount;

        sFailNextProcStart = 1;
        CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT,
              "Proc_Start failure must return REJECTED_CONFLICT");
        CHECK(gExpansionUnitStatDebugMenuProbe.openCount == opensBefore
              && gExpansionUnitStatDebugMenuProbe.closeCount == closesBefore,
              "Proc_Start failure must not advance openCount or closeCount");
    }

    /* 12. Forced teardown via ForceClose cleans up cleanly and idempotently. */
    {
        u32 closesBefore = gExpansionUnitStatDebugMenuProbe.closeCount;

        CHECK(ExpansionUnitStatDebugMenu_Open() == EXPANSION_UNIT_STAT_OUTCOME_OPENED,
              "re-opening before ForceClose must succeed");
        CHECK(gExpansionUnitStatDebugMenuProbe.active == 1,
              "re-opened menu must set probe active=1");
        ExpansionUnitStatDebugMenu_ForceClose();
        CHECK(!ExpansionUnitStatDebugMenu_IsActive()
              && gExpansionUnitStatDebugMenuProbe.active == 0
              && gExpansionUnitStatDebugMenuProbe.closeCount == closesBefore + 1,
              "ForceClose must invoke OnEnd cleanup, clear probe active, and increment closeCount once");
        ExpansionUnitStatDebugMenu_ForceClose();
        CHECK(!ExpansionUnitStatDebugMenu_IsActive()
              && gExpansionUnitStatDebugMenuProbe.closeCount == closesBefore + 1,
              "repeated ForceClose must be an idempotent no-op");
    }

    puts("UNIT_STAT_DEBUG_MENU_HOST_TEST: PASS");
    return 0;
}
