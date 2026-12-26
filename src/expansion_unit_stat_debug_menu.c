#include "global.h"

#ifndef FE8_ARCHIVAL_BUILD
#include "expansion_unit_stat_debug_menu.h"

#if FE8_EXPANSION_UNIT_STAT_DEBUG_MENU

#include <string.h>

#include "bm.h"
#include "bmmap.h"
#include "bmudisp.h"
#include "bmunit.h"
#include "ekrbattle.h"
#include "event.h"
#include "fontgrp.h"
#include "hardware.h"
#include "icon.h"
#include "mu.h"
#include "player_interface.h"
#include "playerphase.h"
#include "proc.h"
#include "soundwrapper.h"
#include "uiutils.h"

#include "constants/songs.h"

enum
{
    UNIT_STAT_MENU_FRAME_X = 1,
    UNIT_STAT_MENU_FRAME_Y = 1,
    UNIT_STAT_MENU_FRAME_W = 28,
    UNIT_STAT_MENU_FRAME_H = 18,
    UNIT_STAT_MENU_TEXT_X = 2,
    UNIT_STAT_MENU_TITLE_Y = 2,
    UNIT_STAT_MENU_UNIT_Y = 3,
    UNIT_STAT_MENU_POS_Y = 4,
    UNIT_STAT_MENU_FIRST_STAT_Y = 5,
    UNIT_STAT_MENU_HELP_Y = 17,

    /* Packed save/suspend bitfield limits (include/bmsave.h). */
    UNIT_STAT_PACKED_STAT_MAX = 31,
    UNIT_STAT_PACKED_CON_BONUS_MAX = 31,
    UNIT_STAT_PACKED_MOV_BONUS_MAX = 15,
    UNIT_STAT_EXP_MAX = 99,

    /* Faction pool slot bounds matching gUnitLookup (src/bmunit.c). */
    UNIT_SLOT_BLUE_FIRST = FACTION_BLUE + 1,
    UNIT_SLOT_BLUE_LAST = FACTION_BLUE + 62,
    UNIT_SLOT_GREEN_FIRST = FACTION_GREEN + 1,
    UNIT_SLOT_GREEN_LAST = FACTION_GREEN + 20,
    UNIT_SLOT_RED_FIRST = FACTION_RED + 1,
    UNIT_SLOT_RED_LAST = FACTION_RED + 50,
    UNIT_SLOT_PURPLE_FIRST = FACTION_PURPLE + 1,
    UNIT_SLOT_PURPLE_LAST = FACTION_PURPLE + 5
};

struct ExpansionUnitStatSnapshot
{
    s8 level;
    u8 exp;
    s8 curHP;
    s8 maxHP;
    s8 pow;
    s8 skl;
    s8 spd;
    s8 lck;
    s8 def;
    s8 res;
    s8 conBonus;
    s8 movBonus;
};

struct ExpansionUnitStatDebugMenuState
{
    u8 active;
    u8 entryComboHeld;
    u8 activeSlot;
    u8 selectedField;
    u8 activeCharId;
    u8 activeClassId;
    u8 savedBg0On;
    u8 savedBg1On;
    u16 savedBackdropColor;
    u16 savedFontColor;
    struct BgCnt savedBg0Cnt;
    struct BgCoords savedBg0Offset;
    struct BgCoords savedBg1Offset;
    struct ExpansionUnitStatSnapshot snapshot;
};

struct ExpansionUnitStatDebugMenuProc
{
    PROC_HEADER;
    struct ExpansionUnitStatDebugMenuState state;
};

typedef char ExpansionUnitStatDebugMenuProcFitsProcSlot[
    sizeof(struct ExpansionUnitStatDebugMenuProc) <= sizeof(struct Proc) ? 1 : -1];

struct ExpansionUnitStatFactionRange
{
    u8 firstSlot;
    u8 lastSlot;
};

static const struct ExpansionUnitStatFactionRange sFactionRanges[4] = {
    { UNIT_SLOT_BLUE_FIRST, UNIT_SLOT_BLUE_LAST },
    { UNIT_SLOT_RED_FIRST, UNIT_SLOT_RED_LAST },
    { UNIT_SLOT_GREEN_FIRST, UNIT_SLOT_GREEN_LAST },
    { UNIT_SLOT_PURPLE_FIRST, UNIT_SLOT_PURPLE_LAST }
};

SECTION("debugtools_contributor_data") struct ExpansionUnitStatDebugMenuProbe
    gExpansionUnitStatDebugMenuProbe = { 0 };

static void ExpansionUnitStatDebugMenu_OnLoop(ProcPtr proc);
static void ExpansionUnitStatDebugMenu_OnEnd(ProcPtr proc);

static struct ProcCmd CONST_DATA sProcScr_ExpansionUnitStatDebugMenu[] = {
    PROC_NAME("E_UNIT_STAT_DBG"),
    PROC_SET_END_CB(ExpansionUnitStatDebugMenu_OnEnd),
    PROC_YIELD,
    PROC_REPEAT(ExpansionUnitStatDebugMenu_OnLoop),
    PROC_END
};

static struct ExpansionUnitStatDebugMenuProc*
ExpansionUnitStatDebugMenu_FindProc(void)
{
    return (struct ExpansionUnitStatDebugMenuProc*)Proc_Find(
        sProcScr_ExpansionUnitStatDebugMenu);
}

static int ExpansionUnitStatDebugMenu_IsValidSlotNumber(int slot)
{
    if (slot >= UNIT_SLOT_BLUE_FIRST && slot <= UNIT_SLOT_BLUE_LAST)
        return 1;
    if (slot >= UNIT_SLOT_GREEN_FIRST && slot <= UNIT_SLOT_GREEN_LAST)
        return 1;
    if (slot >= UNIT_SLOT_RED_FIRST && slot <= UNIT_SLOT_RED_LAST)
        return 1;
    if (slot >= UNIT_SLOT_PURPLE_FIRST && slot <= UNIT_SLOT_PURPLE_LAST)
        return 1;
    return 0;
}

static u32 ExpansionUnitStatDebugMenu_FactionBit(int faction)
{
    switch (faction)
    {
        case FACTION_BLUE:
            return EXPANSION_UNIT_STAT_FACTION_MASK_BLUE;

        case FACTION_GREEN:
            return EXPANSION_UNIT_STAT_FACTION_MASK_GREEN;

        case FACTION_RED:
            return EXPANSION_UNIT_STAT_FACTION_MASK_RED;

        case FACTION_PURPLE:
            return EXPANSION_UNIT_STAT_FACTION_MASK_PURPLE;

        default:
            return 0;
    }
}

static const char* ExpansionUnitStatDebugMenu_FactionTag(int faction)
{
    switch (faction)
    {
        case FACTION_BLUE:
            return "BLUE";

        case FACTION_GREEN:
            return "GRN ";

        case FACTION_RED:
            return "RED ";

        case FACTION_PURPLE:
            return "4P  ";

        default:
            return "????";
    }
}

static int ExpansionUnitStatDebugMenu_MaxHpCapForUnit(const struct Unit* unit)
{
    /* Matches UNIT_MHP_MAX(unit) in UnitCheckStatCaps (src/bmunit.c). */
    return UNIT_FACTION(unit) == FACTION_RED ? 120 : 60;
}

static int ExpansionUnitStatDebugMenu_HasMapContextConflict(void)
{
    if (Proc_Find(gProcScr_PlayerPhase) == NULL || Proc_Find(gProc_BMapMain) == NULL)
        return 1;

    if (DebugTools_IsHubActive())
        return 1;

    return EventEngineExists()
        || BattleEventEngineExists()
        || IsBattleDeamonActive()
        || DoesBMXFADEExist()
        || Proc_Find(ProcScr_CamMove) != NULL;
}

int ExpansionUnitStatDebugMenu_IsUnitEligible(const struct Unit* unit, int slot)
{
    int charId;
    int classId;
    int maxHp;

    if (!ExpansionUnitStatDebugMenu_IsValidSlotNumber(slot))
        return 0;

    if (unit == NULL || !UNIT_IS_VALID(unit) || unit->pClassData == NULL)
        return 0;

    if ((u8)unit->index != (u8)slot)
        return 0;

    if (unit->state & (US_HIDDEN | US_UNAVAILABLE | US_RESCUED))
        return 0;

    if (unit->curHP <= 0)
        return 0;

    if (gBmMapSize.x <= 0 || gBmMapSize.y <= 0)
        return 0;

    if (unit->xPos < 0 || unit->yPos < 0
        || unit->xPos >= gBmMapSize.x || unit->yPos >= gBmMapSize.y)
        return 0;

    charId = UNIT_CHAR_ID(unit);
    classId = UNIT_CLASS_ID(unit);
    if (charId <= 0 || classId <= 0
        || GetCharacterData(charId) != unit->pCharacterData
        || GetClassData(classId) != unit->pClassData)
        return 0;

    maxHp = GetUnitMaxHp((struct Unit*)unit);
    if (maxHp < 1 || maxHp > 0x7F || unit->curHP > maxHp)
        return 0;

    return 1;
}

int ExpansionUnitStatDebugMenu_CollectLiveUnitSlots(u8* outSlots, int capacity)
{
    int count = 0;
    int factionIdx;

    for (factionIdx = 0; factionIdx < 4; ++factionIdx)
    {
        int slot;

        for (slot = sFactionRanges[factionIdx].firstSlot;
             slot <= sFactionRanges[factionIdx].lastSlot;
             ++slot)
        {
            const struct Unit* unit = GetUnit(slot);

            if (!ExpansionUnitStatDebugMenu_IsUnitEligible(unit, slot))
                continue;

            if (outSlots != NULL && count < capacity)
                outSlots[count] = (u8)slot;
            count++;
        }
    }

    return count;
}

static struct Unit* ExpansionUnitStatDebugMenu_ResolveInitialTarget(void)
{
    int x = gBmSt.playerCursor.x;
    int y = gBmSt.playerCursor.y;
    int factionIdx;

    if (gBmMapUnit != NULL && gBmMapSize.x > 0 && gBmMapSize.y > 0
        && x >= 0 && y >= 0 && x < gBmMapSize.x && y < gBmMapSize.y)
    {
        int cursorSlot = gBmMapUnit[y][x];

        if (cursorSlot != 0)
        {
            struct Unit* cursorUnit = GetUnit(cursorSlot);

            if (ExpansionUnitStatDebugMenu_IsUnitEligible(cursorUnit, cursorSlot)
                && cursorUnit->xPos == x && cursorUnit->yPos == y)
                return cursorUnit;
        }
    }

    for (factionIdx = 0; factionIdx < 4; ++factionIdx)
    {
        int slot;

        for (slot = sFactionRanges[factionIdx].firstSlot;
             slot <= sFactionRanges[factionIdx].lastSlot;
             ++slot)
        {
            struct Unit* unit = GetUnit(slot);

            if (ExpansionUnitStatDebugMenu_IsUnitEligible(unit, slot))
                return unit;
        }
    }

    return NULL;
}

static struct Unit* ExpansionUnitStatDebugMenu_RevalidateActiveUnit(
    const struct ExpansionUnitStatDebugMenuState* state)
{
    struct Unit* unit;

    if (state == NULL || !state->active)
        return NULL;

    unit = GetUnit(state->activeSlot);
    if (!ExpansionUnitStatDebugMenu_IsUnitEligible(unit, state->activeSlot))
        return NULL;

    if (UNIT_CHAR_ID(unit) != state->activeCharId
        || UNIT_CLASS_ID(unit) != state->activeClassId)
        return NULL;

    return unit;
}

static void ExpansionUnitStatDebugMenu_CaptureSnapshot(
    struct ExpansionUnitStatDebugMenuState* state,
    const struct Unit* unit)
{
    state->snapshot.level = unit->level;
    state->snapshot.exp = unit->exp;
    state->snapshot.curHP = unit->curHP;
    state->snapshot.maxHP = unit->maxHP;
    state->snapshot.pow = unit->pow;
    state->snapshot.skl = unit->skl;
    state->snapshot.spd = unit->spd;
    state->snapshot.lck = unit->lck;
    state->snapshot.def = unit->def;
    state->snapshot.res = unit->res;
    state->snapshot.conBonus = unit->conBonus;
    state->snapshot.movBonus = unit->movBonus;
}

static void ExpansionUnitStatDebugMenu_SyncProbeTarget(
    const struct ExpansionUnitStatDebugMenuState* state,
    const struct Unit* unit)
{
    if (unit == NULL)
    {
        gExpansionUnitStatDebugMenuProbe.activeSlot = 0;
        gExpansionUnitStatDebugMenuProbe.activeFaction = 0;
        gExpansionUnitStatDebugMenuProbe.activeCharId = 0;
        gExpansionUnitStatDebugMenuProbe.activeClassId = 0;
        return;
    }

    gExpansionUnitStatDebugMenuProbe.activeSlot = (u8)unit->index;
    gExpansionUnitStatDebugMenuProbe.activeFaction = (u32)UNIT_FACTION(unit);
    gExpansionUnitStatDebugMenuProbe.activeCharId = UNIT_CHAR_ID(unit);
    gExpansionUnitStatDebugMenuProbe.activeClassId = UNIT_CLASS_ID(unit);
    gExpansionUnitStatDebugMenuProbe.selectedField = state->selectedField;
}

static void ExpansionUnitStatDebugMenu_BindUnit(
    struct ExpansionUnitStatDebugMenuState* state,
    struct Unit* unit)
{
    state->activeSlot = (u8)unit->index;
    state->activeCharId = UNIT_CHAR_ID(unit);
    state->activeClassId = UNIT_CLASS_ID(unit);
    ExpansionUnitStatDebugMenu_CaptureSnapshot(state, unit);
    ExpansionUnitStatDebugMenu_SyncProbeTarget(state, unit);
}

int ExpansionUnitStatDebugMenu_GetFieldBounds(
    struct Unit* unit,
    enum ExpansionUnitStatDebugField field,
    int* minOut,
    int* maxOut)
{
    int minVal = 0;
    int maxVal = 0;

    if (unit == NULL || unit->pCharacterData == NULL || unit->pClassData == NULL)
        return 0;

    switch (field)
    {
        case EXPANSION_UNIT_STAT_FIELD_LEVEL:
            minVal = 1;
            maxVal = UNIT_LEVEL_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_EXP:
            minVal = 0;
            maxVal = UNIT_STAT_EXP_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_CUR_HP:
            minVal = 1;
            maxVal = GetUnitMaxHp(unit);
            if (maxVal > 0x7F)
                maxVal = 0x7F;
            break;

        case EXPANSION_UNIT_STAT_FIELD_MAX_HP:
            minVal = 1;
            maxVal = ExpansionUnitStatDebugMenu_MaxHpCapForUnit(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_POW:
            maxVal = UNIT_POW_MAX(unit);
            if (maxVal > UNIT_STAT_PACKED_STAT_MAX)
                maxVal = UNIT_STAT_PACKED_STAT_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_SKL:
            maxVal = UNIT_SKL_MAX(unit);
            if (maxVal > UNIT_STAT_PACKED_STAT_MAX)
                maxVal = UNIT_STAT_PACKED_STAT_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_SPD:
            maxVal = UNIT_SPD_MAX(unit);
            if (maxVal > UNIT_STAT_PACKED_STAT_MAX)
                maxVal = UNIT_STAT_PACKED_STAT_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_LCK:
            maxVal = UNIT_LCK_MAX(unit);
            if (maxVal > UNIT_STAT_PACKED_STAT_MAX)
                maxVal = UNIT_STAT_PACKED_STAT_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_DEF:
            maxVal = UNIT_DEF_MAX(unit);
            if (maxVal > UNIT_STAT_PACKED_STAT_MAX)
                maxVal = UNIT_STAT_PACKED_STAT_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_RES:
            maxVal = UNIT_RES_MAX(unit);
            if (maxVal > UNIT_STAT_PACKED_STAT_MAX)
                maxVal = UNIT_STAT_PACKED_STAT_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_CON_BONUS:
            maxVal = UNIT_CON_MAX(unit) - UNIT_CON_BASE(unit);
            if (maxVal < 0)
                maxVal = 0;
            if (maxVal > UNIT_STAT_PACKED_CON_BONUS_MAX)
                maxVal = UNIT_STAT_PACKED_CON_BONUS_MAX;
            break;

        case EXPANSION_UNIT_STAT_FIELD_MOV_BONUS:
            maxVal = UNIT_MOV_MAX(unit) - UNIT_MOV_BASE(unit);
            if (maxVal < 0)
                maxVal = 0;
            if (maxVal > UNIT_STAT_PACKED_MOV_BONUS_MAX)
                maxVal = UNIT_STAT_PACKED_MOV_BONUS_MAX;
            break;

        default:
            return 0;
    }

    if (maxVal < minVal)
        return 0;

    if (minOut != NULL)
        *minOut = minVal;
    if (maxOut != NULL)
        *maxOut = maxVal;
    return 1;
}

int ExpansionUnitStatDebugMenu_ReadField(
    const struct Unit* unit,
    enum ExpansionUnitStatDebugField field)
{
    if (unit == NULL)
        return 0;

    switch (field)
    {
        case EXPANSION_UNIT_STAT_FIELD_LEVEL:
            return unit->level;

        case EXPANSION_UNIT_STAT_FIELD_EXP:
            return unit->exp;

        case EXPANSION_UNIT_STAT_FIELD_CUR_HP:
            return unit->curHP;

        case EXPANSION_UNIT_STAT_FIELD_MAX_HP:
            return unit->maxHP;

        case EXPANSION_UNIT_STAT_FIELD_POW:
            return unit->pow;

        case EXPANSION_UNIT_STAT_FIELD_SKL:
            return unit->skl;

        case EXPANSION_UNIT_STAT_FIELD_SPD:
            return unit->spd;

        case EXPANSION_UNIT_STAT_FIELD_LCK:
            return unit->lck;

        case EXPANSION_UNIT_STAT_FIELD_DEF:
            return unit->def;

        case EXPANSION_UNIT_STAT_FIELD_RES:
            return unit->res;

        case EXPANSION_UNIT_STAT_FIELD_CON_BONUS:
            return unit->conBonus;

        case EXPANSION_UNIT_STAT_FIELD_MOV_BONUS:
            return unit->movBonus;

        default:
            return 0;
    }
}

enum ExpansionUnitStatDebugOutcome ExpansionUnitStatDebugMenu_ApplyFieldDelta(
    struct Unit* unit,
    enum ExpansionUnitStatDebugField field,
    int delta)
{
    int minVal;
    int maxVal;
    int oldVal;
    int newVal;

    if (unit == NULL
        || !ExpansionUnitStatDebugMenu_IsUnitEligible(unit, (u8)unit->index))
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        gExpansionUnitStatDebugMenuProbe.lastOutcome =
            EXPANSION_UNIT_STAT_OUTCOME_REJECTED_INVALID;
        return EXPANSION_UNIT_STAT_OUTCOME_REJECTED_INVALID;
    }

    if (!ExpansionUnitStatDebugMenu_GetFieldBounds(unit, field, &minVal, &maxVal))
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        gExpansionUnitStatDebugMenuProbe.lastOutcome =
            EXPANSION_UNIT_STAT_OUTCOME_REJECTED_INVALID;
        return EXPANSION_UNIT_STAT_OUTCOME_REJECTED_INVALID;
    }

    oldVal = ExpansionUnitStatDebugMenu_ReadField(unit, field);

    if (field == EXPANSION_UNIT_STAT_FIELD_EXP)
    {
        if (oldVal == UNIT_EXP_DISABLED)
        {
            if (delta <= 0)
                return EXPANSION_UNIT_STAT_OUTCOME_NONE;
            newVal = (delta == 1) ? 0 : delta;
            if (newVal > maxVal)
                newVal = maxVal;
        }
        else if (delta < 0 && oldVal == 0)
        {
            newVal = UNIT_EXP_DISABLED;
        }
        else
        {
            newVal = oldVal + delta;
            if (newVal < minVal)
                newVal = minVal;
            if (newVal > maxVal)
                newVal = maxVal;
        }
    }
    else
    {
        newVal = oldVal + delta;
        if (newVal < minVal)
            newVal = minVal;
        if (newVal > maxVal)
            newVal = maxVal;
    }

    if (newVal == oldVal)
        return EXPANSION_UNIT_STAT_OUTCOME_NONE;

    switch (field)
    {
        case EXPANSION_UNIT_STAT_FIELD_LEVEL:
            unit->level = (s8)newVal;
            break;

        case EXPANSION_UNIT_STAT_FIELD_EXP:
            unit->exp = (u8)newVal;
            break;

        case EXPANSION_UNIT_STAT_FIELD_CUR_HP:
            SetUnitHp(unit, newVal);
            break;

        case EXPANSION_UNIT_STAT_FIELD_MAX_HP:
            unit->maxHP = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_POW:
            unit->pow = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_SKL:
            unit->skl = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_SPD:
            unit->spd = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_LCK:
            unit->lck = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_DEF:
            unit->def = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_RES:
            unit->res = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_CON_BONUS:
            unit->conBonus = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        case EXPANSION_UNIT_STAT_FIELD_MOV_BONUS:
            unit->movBonus = (s8)newVal;
            UnitCheckStatCaps(unit);
            break;

        default:
            return EXPANSION_UNIT_STAT_OUTCOME_REJECTED_INVALID;
    }

    if (unit->curHP > GetUnitMaxHp(unit))
        SetUnitHp(unit, GetUnitMaxHp(unit));

    gExpansionUnitStatDebugMenuProbe.editCount++;
    gExpansionUnitStatDebugMenuProbe.lastField = (u32)field;
    gExpansionUnitStatDebugMenuProbe.lastOldValue = (u32)oldVal;
    gExpansionUnitStatDebugMenuProbe.lastNewValue =
        (u32)ExpansionUnitStatDebugMenu_ReadField(unit, field);
    gExpansionUnitStatDebugMenuProbe.lastOutcome = EXPANSION_UNIT_STAT_OUTCOME_APPLIED;
    gExpansionUnitStatDebugMenuProbe.editedFactionMask |=
        ExpansionUnitStatDebugMenu_FactionBit(UNIT_FACTION(unit));
    return EXPANSION_UNIT_STAT_OUTCOME_APPLIED;
}

static char* ExpansionUnitStatDebugMenu_AppendStr(char* dst, const char* src)
{
    while (*src != '\0')
        *dst++ = *src++;
    return dst;
}

static char* ExpansionUnitStatDebugMenu_AppendHex2(char* dst, unsigned int val)
{
    static const char sHexDigits[16] = "0123456789ABCDEF";

    *dst++ = sHexDigits[(val >> 4) & 0xFu];
    *dst++ = sHexDigits[val & 0xFu];
    return dst;
}

static char* ExpansionUnitStatDebugMenu_AppendDec(
    char* dst,
    int val,
    int width,
    char padChar)
{
    char digits[12];
    int count = 0;
    int neg = 0;
    unsigned int mag;
    int totalLen;
    int i;

    if (val < 0)
    {
        neg = 1;
        mag = (unsigned int)(-(val + 1)) + 1u;
    }
    else
    {
        mag = (unsigned int)val;
    }

    do
    {
        digits[count++] = (char)('0' + (mag % 10u));
        mag /= 10u;
    } while (mag != 0u);

    totalLen = count + neg;
    if (neg && padChar == '0')
        *dst++ = '-';
    for (i = totalLen; i < width; ++i)
        *dst++ = padChar;
    if (neg && padChar != '0')
        *dst++ = '-';
    while (count > 0)
        *dst++ = digits[--count];
    return dst;
}

static void ExpansionUnitStatDebugMenu_PrintRow(int row, const char* text)
{
    char padded[27];
    int i = 0;

    while (i < 26 && text[i] != '\0')
    {
        padded[i] = text[i];
        i++;
    }
    while (i < 26)
        padded[i++] = ' ';
    padded[26] = '\0';

    PrintDebugStringToBG(
        BG_GetMapBuffer(0) + TILEMAP_INDEX(UNIT_STAT_MENU_TEXT_X, row),
        padded);
}

static void ExpansionUnitStatDebugMenu_FindRosterIndex(
    int targetSlot,
    int* indexOut,
    int* totalOut)
{
    int index = 0;
    int total = 0;
    int factionIdx;

    for (factionIdx = 0; factionIdx < 4; ++factionIdx)
    {
        int slot;

        for (slot = sFactionRanges[factionIdx].firstSlot;
             slot <= sFactionRanges[factionIdx].lastSlot;
             ++slot)
        {
            const struct Unit* unit = GetUnit(slot);

            if (!ExpansionUnitStatDebugMenu_IsUnitEligible(unit, slot))
                continue;

            total++;
            if (slot == targetSlot)
                index = total;
        }
    }

    *indexOut = index;
    *totalOut = total;
}

static void ExpansionUnitStatDebugMenu_Redraw(
    const struct ExpansionUnitStatDebugMenuState* state,
    struct Unit* unit)
{
    static const char* const sFieldLabels[EXPANSION_UNIT_STAT_FIELD_COUNT] = {
        "LV ",
        "EXP",
        "HP ",
        "MHP",
        "STR",
        "SKL",
        "SPD",
        "LCK",
        "DEF",
        "RES",
        "CON",
        "MOV"
    };
    char line[40];
    char* p;
    int unitPos;
    int unitTotal;
    int field;

    ExpansionUnitStatDebugMenu_FindRosterIndex(
        state->activeSlot, &unitPos, &unitTotal);

    ExpansionUnitStatDebugMenu_PrintRow(
        UNIT_STAT_MENU_TITLE_Y, "UNIT STAT DEBUG (RAM)");

    p = line;
    *p++ = '[';
    p = ExpansionUnitStatDebugMenu_AppendStr(
        p, ExpansionUnitStatDebugMenu_FactionTag(UNIT_FACTION(unit)));
    p = ExpansionUnitStatDebugMenu_AppendStr(p, "] S:");
    p = ExpansionUnitStatDebugMenu_AppendHex2(p, (unsigned int)(u8)unit->index);
    p = ExpansionUnitStatDebugMenu_AppendStr(p, " C:");
    p = ExpansionUnitStatDebugMenu_AppendHex2(p, (unsigned int)UNIT_CHAR_ID(unit));
    p = ExpansionUnitStatDebugMenu_AppendStr(p, " J:");
    p = ExpansionUnitStatDebugMenu_AppendHex2(p, (unsigned int)UNIT_CLASS_ID(unit));
    *p = '\0';
    ExpansionUnitStatDebugMenu_PrintRow(UNIT_STAT_MENU_UNIT_Y, line);

    p = line;
    p = ExpansionUnitStatDebugMenu_AppendStr(p, "POS:(");
    p = ExpansionUnitStatDebugMenu_AppendDec(p, (int)unit->xPos, 2, '0');
    *p++ = ',';
    p = ExpansionUnitStatDebugMenu_AppendDec(p, (int)unit->yPos, 2, '0');
    p = ExpansionUnitStatDebugMenu_AppendStr(p, ") ");
    p = ExpansionUnitStatDebugMenu_AppendDec(p, unitPos, 2, ' ');
    *p++ = '/';
    p = ExpansionUnitStatDebugMenu_AppendDec(p, unitTotal, 0, ' ');
    p = ExpansionUnitStatDebugMenu_AppendStr(p, " L/R");
    *p = '\0';
    ExpansionUnitStatDebugMenu_PrintRow(UNIT_STAT_MENU_POS_Y, line);

    for (field = 0; field < EXPANSION_UNIT_STAT_FIELD_COUNT; ++field)
    {
        char marker = (field == state->selectedField) ? '>' : ' ';
        int minVal = 0;
        int maxVal = 0;
        int curVal = ExpansionUnitStatDebugMenu_ReadField(
            unit, (enum ExpansionUnitStatDebugField)field);

        ExpansionUnitStatDebugMenu_GetFieldBounds(
            unit, (enum ExpansionUnitStatDebugField)field, &minVal, &maxVal);

        p = line;
        *p++ = marker;
        p = ExpansionUnitStatDebugMenu_AppendStr(p, sFieldLabels[field]);
        p = ExpansionUnitStatDebugMenu_AppendStr(p, " : ");

        if (field == EXPANSION_UNIT_STAT_FIELD_EXP && curVal == UNIT_EXP_DISABLED)
        {
            p = ExpansionUnitStatDebugMenu_AppendStr(p, " --  (0..99)");
        }
        else if (field == EXPANSION_UNIT_STAT_FIELD_CON_BONUS)
        {
            p = ExpansionUnitStatDebugMenu_AppendDec(p, (int)UNIT_CON(unit), 3, ' ');
            p = ExpansionUnitStatDebugMenu_AppendStr(p, "  (+");
            p = ExpansionUnitStatDebugMenu_AppendDec(p, curVal, 2, ' ');
            *p++ = '/';
            p = ExpansionUnitStatDebugMenu_AppendDec(p, (int)UNIT_CON_MAX(unit), 2, ' ');
            *p++ = ')';
        }
        else if (field == EXPANSION_UNIT_STAT_FIELD_MOV_BONUS)
        {
            p = ExpansionUnitStatDebugMenu_AppendDec(p, (int)UNIT_MOV(unit), 3, ' ');
            p = ExpansionUnitStatDebugMenu_AppendStr(p, "  (+");
            p = ExpansionUnitStatDebugMenu_AppendDec(p, curVal, 2, ' ');
            *p++ = '/';
            p = ExpansionUnitStatDebugMenu_AppendDec(p, (int)UNIT_MOV_MAX(unit), 2, ' ');
            *p++ = ')';
        }
        else
        {
            p = ExpansionUnitStatDebugMenu_AppendDec(p, curVal, 3, ' ');
            p = ExpansionUnitStatDebugMenu_AppendStr(p, "  (");
            p = ExpansionUnitStatDebugMenu_AppendDec(p, minVal, 0, ' ');
            p = ExpansionUnitStatDebugMenu_AppendStr(p, "..");
            p = ExpansionUnitStatDebugMenu_AppendDec(p, maxVal, 0, ' ');
            *p++ = ')';
        }

        *p = '\0';
        ExpansionUnitStatDebugMenu_PrintRow(
            UNIT_STAT_MENU_FIRST_STAT_Y + field, line);
    }

    ExpansionUnitStatDebugMenu_PrintRow(
        UNIT_STAT_MENU_HELP_Y, "<>:1 A:+5 ST:HL SL:RS B:X");
}

static struct Unit* ExpansionUnitStatDebugMenu_SwitchUnit(
    struct ExpansionUnitStatDebugMenuState* state,
    int direction)
{
    u8 slots[EXPANSION_UNIT_STAT_MAX_MAP_UNITS];
    int count = ExpansionUnitStatDebugMenu_CollectLiveUnitSlots(
        slots, EXPANSION_UNIT_STAT_MAX_MAP_UNITS);
    int curIdx = -1;
    int nextIdx;
    int i;
    struct Unit* nextUnit;

    if (count <= 1)
        return NULL;

    for (i = 0; i < count; ++i)
    {
        if (slots[i] == state->activeSlot)
        {
            curIdx = i;
            break;
        }
    }

    if (curIdx < 0)
        nextIdx = 0;
    else
        nextIdx = (curIdx + direction + count) % count;

    if (slots[nextIdx] == state->activeSlot)
        return NULL;

    nextUnit = GetUnit(slots[nextIdx]);
    if (!ExpansionUnitStatDebugMenu_IsUnitEligible(nextUnit, slots[nextIdx]))
        return NULL;

    ExpansionUnitStatDebugMenu_BindUnit(state, nextUnit);
    SetCursorMapPosition(nextUnit->xPos, nextUnit->yPos);
    gBmSt.camera.x = GetCameraCenteredX(nextUnit->xPos * 16);
    gBmSt.camera.y = GetCameraCenteredY(nextUnit->yPos * 16);
    gBmSt.cameraPrevious = gBmSt.camera;
    RenderBmMap();
    RefreshUnitSprites();
    gExpansionUnitStatDebugMenuProbe.unitSwitchCount++;
    gExpansionUnitStatDebugMenuProbe.lastOutcome =
        EXPANSION_UNIT_STAT_OUTCOME_UNIT_SWITCHED;
    return nextUnit;
}

static void ExpansionUnitStatDebugMenu_RestoreSnapshot(
    const struct ExpansionUnitStatDebugMenuState* state,
    struct Unit* unit)
{
    unit->level = state->snapshot.level;
    unit->exp = state->snapshot.exp;
    unit->maxHP = state->snapshot.maxHP;
    unit->pow = state->snapshot.pow;
    unit->skl = state->snapshot.skl;
    unit->spd = state->snapshot.spd;
    unit->lck = state->snapshot.lck;
    unit->def = state->snapshot.def;
    unit->res = state->snapshot.res;
    unit->conBonus = state->snapshot.conBonus;
    unit->movBonus = state->snapshot.movBonus;
    UnitCheckStatCaps(unit);
    SetUnitHp(unit, state->snapshot.curHP);

    gExpansionUnitStatDebugMenuProbe.resetCount++;
    gExpansionUnitStatDebugMenuProbe.lastOutcome =
        EXPANSION_UNIT_STAT_OUTCOME_RESET_SNAPSHOT;
}

static void ExpansionUnitStatDebugMenu_CleanupDisplay(
    struct ExpansionUnitStatDebugMenuState* state,
    enum ExpansionUnitStatDebugOutcome closeOutcome,
    int countClose)
{
    int displayOwnedByOther;

    if (state == NULL || !state->active)
        return;

    state->active = 0;
    state->entryComboHeld = 0;
    gExpansionUnitStatDebugMenuProbe.active = 0;

    /* SetupDebugFontForBG(0, 0) uploads into VRAM 0x5800-0x5FFF, overlapping
     * cached item icon tiles (src/icon.c:GetIconGfxTileIndex). Always
     * invalidate the icon cache on exit so subsequent UI reloads icon GFX. */
    ResetIconGraphics();

    displayOwnedByOther =
        (closeOutcome == EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT)
        && (DebugTools_IsHubActive()
            || EventEngineExists()
            || BattleEventEngineExists()
            || IsBattleDeamonActive());

    if (!displayOwnedByOther)
    {
        gPaletteBuffer[PAL_BACKDROP_OFFSET] = state->savedBackdropColor;
        gPaletteBuffer[2] = state->savedFontColor;
        EnablePaletteSync();

        gLCDControlBuffer.bg0cnt = state->savedBg0Cnt;
        gLCDControlBuffer.dispcnt.bg0_on = state->savedBg0On;
        gLCDControlBuffer.dispcnt.bg1_on = state->savedBg1On;
        BG_SetPosition(
            0, state->savedBg0Offset.x, state->savedBg0Offset.y);
        BG_SetPosition(
            1, state->savedBg1Offset.x, state->savedBg1Offset.y);

        ClearBg0Bg1();

        if (Proc_Find(gProcScr_PlayerPhase) != NULL && Proc_Find(gProc_BMapMain) != NULL)
        {
            RefreshEntityBmMaps();
            RenderBmMap();
            RefreshUnitSprites();
            ResetUnitSpriteHover();
            gExpansionUnitStatDebugMenuProbe.refreshCount++;
            StartPlayerPhaseSideWindows();
        }
    }

    gKeyStatusPtr->newKeys = 0;
    gKeyStatusPtr->repeatedKeys = 0;
    if (countClose)
        gExpansionUnitStatDebugMenuProbe.closeCount++;
    gExpansionUnitStatDebugMenuProbe.lastOutcome = (u32)closeOutcome;
}

static void ExpansionUnitStatDebugMenu_OnEnd(ProcPtr proc)
{
    struct ExpansionUnitStatDebugMenuProc* menuProc = proc;

    if (menuProc != NULL && menuProc->state.active)
        ExpansionUnitStatDebugMenu_CleanupDisplay(
            &menuProc->state, EXPANSION_UNIT_STAT_OUTCOME_CLOSED, 1);
}

static void ExpansionUnitStatDebugMenu_OnLoop(ProcPtr proc)
{
    struct ExpansionUnitStatDebugMenuProc* menuProc = proc;
    struct ExpansionUnitStatDebugMenuState* state = &menuProc->state;
    struct Unit* unit;
    u16 newKeys = gKeyStatusPtr->newKeys;
    u16 repeatedKeys = gKeyStatusPtr->repeatedKeys;
    u16 heldKeys = gKeyStatusPtr->heldKeys;
    u16 entryMask = FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK;

    if (ExpansionUnitStatDebugMenu_HasMapContextConflict())
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        ExpansionUnitStatDebugMenu_CleanupDisplay(
            state, EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT, 1);
        Proc_Break(proc);
        return;
    }

    unit = ExpansionUnitStatDebugMenu_RevalidateActiveUnit(state);
    if (unit == NULL)
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        ExpansionUnitStatDebugMenu_CleanupDisplay(
            state, EXPANSION_UNIT_STAT_OUTCOME_REJECTED_STALE, 1);
        Proc_Break(proc);
        return;
    }

    /* Latch out the entry chord until released so SELECT+A on open cannot
     * trigger A (+5) or SELECT (reset) on the immediately following frame. */
    if (state->entryComboHeld)
    {
        if ((heldKeys & entryMask) == 0)
            state->entryComboHeld = 0;
        return;
    }

    /* Repeated entry chord while already open is a reentrant no-op, never A (+5). */
    if ((heldKeys & entryMask) == entryMask && (newKeys & entryMask) != 0)
    {
        state->entryComboHeld = 1;
        ExpansionUnitStatDebugMenu_Open();
        return;
    }

    /* Ignore the DebugTools map-hub chord while active so mutual exclusion
     * neither opens the hub nor misfires R-switch / SELECT-reset here. */
    if ((heldKeys & FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK)
            == FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK
        && (newKeys & FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK) != 0)
        return;

    if (newKeys & B_BUTTON)
    {
        PlaySoundEffect(SONG_SE_SYS_WINDOW_CANSEL1);
        ExpansionUnitStatDebugMenu_CleanupDisplay(
            state, EXPANSION_UNIT_STAT_OUTCOME_CLOSED, 1);
        Proc_Break(proc);
        return;
    }

    if (newKeys & L_BUTTON)
    {
        unit = ExpansionUnitStatDebugMenu_SwitchUnit(state, -1);
        if (unit != NULL)
        {
            PlaySoundEffect(SONG_SE_SYS_CURSOR_LR1);
            ExpansionUnitStatDebugMenu_Redraw(state, unit);
        }
        return;
    }

    if (newKeys & R_BUTTON)
    {
        unit = ExpansionUnitStatDebugMenu_SwitchUnit(state, 1);
        if (unit != NULL)
        {
            PlaySoundEffect(SONG_SE_SYS_CURSOR_LR1);
            ExpansionUnitStatDebugMenu_Redraw(state, unit);
        }
        return;
    }

    if (repeatedKeys & DPAD_UP)
    {
        state->selectedField =
            (u8)((state->selectedField + EXPANSION_UNIT_STAT_FIELD_COUNT - 1)
                 % EXPANSION_UNIT_STAT_FIELD_COUNT);
        gExpansionUnitStatDebugMenuProbe.selectedField = state->selectedField;
        PlaySoundEffect(SONG_SE_SYS_CURSOR_UD1);
        ExpansionUnitStatDebugMenu_Redraw(state, unit);
        return;
    }

    if (repeatedKeys & DPAD_DOWN)
    {
        state->selectedField =
            (u8)((state->selectedField + 1)
                 % EXPANSION_UNIT_STAT_FIELD_COUNT);
        gExpansionUnitStatDebugMenuProbe.selectedField = state->selectedField;
        PlaySoundEffect(SONG_SE_SYS_CURSOR_UD1);
        ExpansionUnitStatDebugMenu_Redraw(state, unit);
        return;
    }

    if (repeatedKeys & DPAD_LEFT)
    {
        if (ExpansionUnitStatDebugMenu_ApplyFieldDelta(
                unit,
                (enum ExpansionUnitStatDebugField)state->selectedField,
                -1) == EXPANSION_UNIT_STAT_OUTCOME_APPLIED)
        {
            PlaySoundEffect(SONG_SE_SYS_CURSOR_LR1);
            ExpansionUnitStatDebugMenu_Redraw(state, unit);
        }
        return;
    }

    if (repeatedKeys & DPAD_RIGHT)
    {
        if (ExpansionUnitStatDebugMenu_ApplyFieldDelta(
                unit,
                (enum ExpansionUnitStatDebugField)state->selectedField,
                1) == EXPANSION_UNIT_STAT_OUTCOME_APPLIED)
        {
            PlaySoundEffect(SONG_SE_SYS_CURSOR_LR1);
            ExpansionUnitStatDebugMenu_Redraw(state, unit);
        }
        return;
    }

    if (newKeys & A_BUTTON)
    {
        if (ExpansionUnitStatDebugMenu_ApplyFieldDelta(
                unit,
                (enum ExpansionUnitStatDebugField)state->selectedField,
                EXPANSION_UNIT_STAT_FAST_STEP) == EXPANSION_UNIT_STAT_OUTCOME_APPLIED)
        {
            PlaySoundEffect(SONG_SE_SYS_WINDOW_SELECT1);
            ExpansionUnitStatDebugMenu_Redraw(state, unit);
        }
        return;
    }

    if (newKeys & START_BUTTON)
    {
        int oldHp = unit->curHP;
        int maxHp = GetUnitMaxHp(unit);

        SetUnitHp(unit, maxHp);
        gExpansionUnitStatDebugMenuProbe.fullHealCount++;
        gExpansionUnitStatDebugMenuProbe.lastField =
            EXPANSION_UNIT_STAT_FIELD_CUR_HP;
        gExpansionUnitStatDebugMenuProbe.lastOldValue = (u32)oldHp;
        gExpansionUnitStatDebugMenuProbe.lastNewValue = (u32)unit->curHP;
        gExpansionUnitStatDebugMenuProbe.lastOutcome =
            EXPANSION_UNIT_STAT_OUTCOME_FULL_HEALED;
        gExpansionUnitStatDebugMenuProbe.editedFactionMask |=
            ExpansionUnitStatDebugMenu_FactionBit(UNIT_FACTION(unit));
        PlaySoundEffect(SONG_SE_SYS_WINDOW_SELECT1);
        ExpansionUnitStatDebugMenu_Redraw(state, unit);
        return;
    }

    if (newKeys & SELECT_BUTTON)
    {
        ExpansionUnitStatDebugMenu_RestoreSnapshot(state, unit);
        PlaySoundEffect(SONG_SE_SYS_WINDOW_CANSEL1);
        ExpansionUnitStatDebugMenu_Redraw(state, unit);
        return;
    }
}

enum ExpansionUnitStatDebugOutcome ExpansionUnitStatDebugMenu_Open(void)
{
    struct ExpansionUnitStatDebugMenuProc* menuProc;
    struct ExpansionUnitStatDebugMenuState* state;
    struct Unit* unit;

    if (ExpansionUnitStatDebugMenu_FindProc() != NULL)
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        gExpansionUnitStatDebugMenuProbe.lastOutcome =
            EXPANSION_UNIT_STAT_OUTCOME_REJECTED_ALREADY_ACTIVE;
        return EXPANSION_UNIT_STAT_OUTCOME_REJECTED_ALREADY_ACTIVE;
    }

    if (ExpansionUnitStatDebugMenu_HasMapContextConflict())
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        gExpansionUnitStatDebugMenuProbe.lastOutcome =
            EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT;
        return EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT;
    }

    unit = ExpansionUnitStatDebugMenu_ResolveInitialTarget();
    if (unit == NULL)
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        gExpansionUnitStatDebugMenuProbe.lastOutcome =
            EXPANSION_UNIT_STAT_OUTCOME_REJECTED_EMPTY;
        PlaySoundEffect(SONG_SE_SYS_WINDOW_CANSEL1);
        return EXPANSION_UNIT_STAT_OUTCOME_REJECTED_EMPTY;
    }

    menuProc = Proc_Start(sProcScr_ExpansionUnitStatDebugMenu, PROC_TREE_3);
    if (menuProc == NULL)
    {
        gExpansionUnitStatDebugMenuProbe.rejectCount++;
        gExpansionUnitStatDebugMenuProbe.lastOutcome =
            EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT;
        return EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT;
    }

    state = &menuProc->state;
    memset(state, 0, sizeof(*state));
    state->active = 1;
    state->entryComboHeld = 1;
    state->selectedField = EXPANSION_UNIT_STAT_FIELD_LEVEL;
    state->savedBackdropColor = gPaletteBuffer[PAL_BACKDROP_OFFSET];
    state->savedFontColor = gPaletteBuffer[2];
    state->savedBg0On = gLCDControlBuffer.dispcnt.bg0_on;
    state->savedBg1On = gLCDControlBuffer.dispcnt.bg1_on;
    state->savedBg0Cnt = gLCDControlBuffer.bg0cnt;
    state->savedBg0Offset = gLCDControlBuffer.bgoffset[0];
    state->savedBg1Offset = gLCDControlBuffer.bgoffset[1];

    ExpansionUnitStatDebugMenu_BindUnit(state, unit);

    EndAllMus();
    EndPlayerPhaseSideWindows();
    ClearBg0Bg1();
    BG_SetPosition(0, 0, 0);
    BG_SetPosition(1, 0, 0);
    DrawUiFrame2(
        UNIT_STAT_MENU_FRAME_X,
        UNIT_STAT_MENU_FRAME_Y,
        UNIT_STAT_MENU_FRAME_W,
        UNIT_STAT_MENU_FRAME_H,
        0);
    SetupDebugFontForBG(0, 0);
    gLCDControlBuffer.dispcnt.bg0_on = 1;
    gLCDControlBuffer.dispcnt.bg1_on = 1;

    ExpansionUnitStatDebugMenu_Redraw(state, unit);

    gKeyStatusPtr->newKeys = 0;
    gKeyStatusPtr->repeatedKeys = 0;
    gExpansionUnitStatDebugMenuProbe.openCount++;
    gExpansionUnitStatDebugMenuProbe.active = 1;
    gExpansionUnitStatDebugMenuProbe.lastOutcome =
        EXPANSION_UNIT_STAT_OUTCOME_OPENED;
    PlaySoundEffect(SONG_SE_SYS_WINDOW_SELECT1);
    return EXPANSION_UNIT_STAT_OUTCOME_OPENED;
}

void ExpansionUnitStatDebugMenu_ForceClose(void)
{
    Proc_EndEach(sProcScr_ExpansionUnitStatDebugMenu);
}

int ExpansionUnitStatDebugMenu_IsActive(void)
{
    return ExpansionUnitStatDebugMenu_FindProc() != NULL;
}

void ExpansionUnitStatDebugMenu_MapHotkeyCheck(void)
{
    u16 mask = FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK;
    u16 held = gKeyStatusPtr->heldKeys;

    if (ExpansionUnitStatDebugMenu_IsActive())
        return;

    if (held == (L_BUTTON | R_BUTTON | A_BUTTON | B_BUTTON)
        || held == (A_BUTTON | B_BUTTON | SELECT_BUTTON | START_BUTTON))
        return;

    if ((held & mask) != mask)
        return;

    if ((gKeyStatusPtr->newKeys & mask) == 0)
        return;

    ExpansionUnitStatDebugMenu_Open();
}

#endif /* FE8_EXPANSION_UNIT_STAT_DEBUG_MENU */
#endif /* !FE8_ARCHIVAL_BUILD */
