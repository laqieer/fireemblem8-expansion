#ifndef GUARD_EXPANSION_UNIT_STAT_DEBUG_MENU_H
#define GUARD_EXPANSION_UNIT_STAT_DEBUG_MENU_H

#include "global.h"
#include "bmunit.h"
#include "expansion_config.h"

#ifndef FE8_ARCHIVAL_BUILD
#include "expansion_debugtools.h"

/*
 * Issue #578 -- feature-gated map-phase unit stat debug menu for tweaking
 * live unit stats in RAM across all four factions (Blue, Red, Green, and
 * 4P/Purple) during game balance testing.
 *
 * Gated exclusively by FE8_EXPANSION_UNIT_STAT_DEBUG_MENU (default 0).
 * Works in both modern debug and modern release builds when enabled, and
 * compiles out completely (zero ROM/EWRAM/IWRAM footprint and zero symbols)
 * when disabled. Never writes SRAM or modifies save layout.
 */

#ifndef FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK
#define FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK (SELECT_BUTTON | A_BUTTON)
#endif

/* Unconditional compile-time hotkey collision guardrails so an invalid
 * override is caught even when the feature gate itself is off. */
#if (FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) == 0
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK must not be 0"
#endif
#if ((FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) & (L_BUTTON | R_BUTTON | A_BUTTON | B_BUTTON)) \
    == (L_BUTTON | R_BUTTON | A_BUTTON | B_BUTTON)
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK collides with the L+R+A+B soft-reset combo"
#endif
#if ((FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) & (A_BUTTON | B_BUTTON | SELECT_BUTTON | START_BUTTON)) \
    == (A_BUTTON | B_BUTTON | SELECT_BUTTON | START_BUTTON)
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK collides with the A+B+SELECT+START soft-reset combo"
#endif
#if (FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) == (A_BUTTON)
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK collides with bare A at the map phase"
#endif
#if (FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) == (B_BUTTON)
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK collides with bare B at the map phase"
#endif
#if (FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) == (L_BUTTON)
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK collides with bare L at the map phase"
#endif
#if (FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) == (R_BUTTON)
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK collides with bare R at the map phase"
#endif
#if (FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) == (START_BUTTON)
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK collides with bare START at the map phase"
#endif
#if (((FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) & (FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK)) \
        == (FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK)) \
    || (((FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK) & (FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK)) \
        == (FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK))
#error "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK overlaps FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK"
#endif

enum ExpansionUnitStatDebugField
{
    EXPANSION_UNIT_STAT_FIELD_LEVEL = 0,
    EXPANSION_UNIT_STAT_FIELD_EXP,
    EXPANSION_UNIT_STAT_FIELD_CUR_HP,
    EXPANSION_UNIT_STAT_FIELD_MAX_HP,
    EXPANSION_UNIT_STAT_FIELD_POW,
    EXPANSION_UNIT_STAT_FIELD_SKL,
    EXPANSION_UNIT_STAT_FIELD_SPD,
    EXPANSION_UNIT_STAT_FIELD_LCK,
    EXPANSION_UNIT_STAT_FIELD_DEF,
    EXPANSION_UNIT_STAT_FIELD_RES,
    EXPANSION_UNIT_STAT_FIELD_CON_BONUS,
    EXPANSION_UNIT_STAT_FIELD_MOV_BONUS,

    EXPANSION_UNIT_STAT_FIELD_COUNT
};

enum ExpansionUnitStatDebugOutcome
{
    EXPANSION_UNIT_STAT_OUTCOME_NONE = 0,
    EXPANSION_UNIT_STAT_OUTCOME_OPENED,
    EXPANSION_UNIT_STAT_OUTCOME_UNIT_SWITCHED,
    EXPANSION_UNIT_STAT_OUTCOME_APPLIED,
    EXPANSION_UNIT_STAT_OUTCOME_FULL_HEALED,
    EXPANSION_UNIT_STAT_OUTCOME_RESET_SNAPSHOT,
    EXPANSION_UNIT_STAT_OUTCOME_CLOSED,
    EXPANSION_UNIT_STAT_OUTCOME_REJECTED_EMPTY,
    EXPANSION_UNIT_STAT_OUTCOME_REJECTED_CONFLICT,
    EXPANSION_UNIT_STAT_OUTCOME_REJECTED_INVALID,
    EXPANSION_UNIT_STAT_OUTCOME_REJECTED_STALE,
    EXPANSION_UNIT_STAT_OUTCOME_REJECTED_ALREADY_ACTIVE
};

enum
{
    EXPANSION_UNIT_STAT_FACTION_MASK_BLUE   = (1u << 0),
    EXPANSION_UNIT_STAT_FACTION_MASK_GREEN  = (1u << 1),
    EXPANSION_UNIT_STAT_FACTION_MASK_RED    = (1u << 2),
    EXPANSION_UNIT_STAT_FACTION_MASK_PURPLE = (1u << 3),
    EXPANSION_UNIT_STAT_FAST_STEP           = 5,
    EXPANSION_UNIT_STAT_MAX_MAP_UNITS       = 137
};

#if FE8_EXPANSION_UNIT_STAT_DEBUG_MENU

struct ExpansionUnitStatDebugMenuProbe
{
    u32 openCount;
    u32 closeCount;
    u32 editCount;
    u32 unitSwitchCount;
    u32 fullHealCount;
    u32 resetCount;
    u32 rejectCount;
    u32 refreshCount;
    u32 active;
    u32 activeSlot;
    u32 activeFaction;
    u32 activeCharId;
    u32 activeClassId;
    u32 selectedField;
    u32 lastField;
    u32 lastOldValue;
    u32 lastNewValue;
    u32 lastOutcome;
    u32 editedFactionMask;
};

extern struct ExpansionUnitStatDebugMenuProbe gExpansionUnitStatDebugMenuProbe;

void ExpansionUnitStatDebugMenu_MapHotkeyCheck(void);
int ExpansionUnitStatDebugMenu_IsActive(void);
enum ExpansionUnitStatDebugOutcome ExpansionUnitStatDebugMenu_Open(void);
void ExpansionUnitStatDebugMenu_ForceClose(void);
int ExpansionUnitStatDebugMenu_IsUnitEligible(const struct Unit* unit, int slot);
int ExpansionUnitStatDebugMenu_CollectLiveUnitSlots(u8* outSlots, int capacity);
int ExpansionUnitStatDebugMenu_GetFieldBounds(
    struct Unit* unit,
    enum ExpansionUnitStatDebugField field,
    int* minOut,
    int* maxOut);
int ExpansionUnitStatDebugMenu_ReadField(
    const struct Unit* unit,
    enum ExpansionUnitStatDebugField field);
enum ExpansionUnitStatDebugOutcome ExpansionUnitStatDebugMenu_ApplyFieldDelta(
    struct Unit* unit,
    enum ExpansionUnitStatDebugField field,
    int delta);

#endif /* FE8_EXPANSION_UNIT_STAT_DEBUG_MENU */

#endif /* !FE8_ARCHIVAL_BUILD */

#endif /* GUARD_EXPANSION_UNIT_STAT_DEBUG_MENU_H */
