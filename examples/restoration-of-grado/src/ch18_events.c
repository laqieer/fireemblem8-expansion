#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmmenu.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "uimenu.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_state_internal.h"
#include "../include/grado_visuals.h"

#define GRADO_FLAG_CH18_RODERICH_CAPTURED  EVFLAG_TMP(21)
#define GRADO_FLAG_CH18_LUND_FAILED_ESCAPE EVFLAG_TMP(22)

static EWRAM_DATA u16 sGradoCh18PendingDir = GRADO_DIR_UNSET;

static const struct UnitDefinition sGradoCh18DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,   .classIndex = CLASS_RECRUIT,       .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 12,  .yPosition = 4 },
    { .charIndex = GRADO_CHAR_DUESSEL,  .classIndex = CLASS_GREAT_KNIGHT,  .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 13, .yPosition = 4 },
    { .charIndex = GRADO_CHAR_CORMAG,   .classIndex = CLASS_WYVERN_RIDER,  .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 11,  .yPosition = 4 },
    { .charIndex = GRADO_CHAR_KNOLL,    .classIndex = CLASS_SHAMAN,        .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 14, .yPosition = 4 },
    { .charIndex = GRADO_CHAR_NATASHA,  .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 12,  .yPosition = 7 },
    { .charIndex = GRADO_CHAR_TANA,     .classIndex = CLASS_FALCON_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 13, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_LARACHEL, .classIndex = CLASS_VALKYRIE,      .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 11,  .yPosition = 7 },
    { .charIndex = GRADO_CHAR_DOZLA,    .classIndex = CLASS_BERSERKER,     .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 14, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_SALEH,    .classIndex = CLASS_SAGE,          .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 12,  .yPosition = 3 },
    { .charIndex = GRADO_CHAR_GERIK,    .classIndex = CLASS_MERCENARY,     .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 10,  .yPosition = 4 },
    { .charIndex = GRADO_CHAR_ELNA,     .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 11,  .yPosition = 3 },
    { .charIndex = GRADO_CHAR_ARTUR,    .classIndex = CLASS_MONK,          .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 13, .yPosition = 3 },
    { 0 },
};

static const struct UnitDefinition sGradoCh18FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 12, .yPosition = 4, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
    { 0 },
};

static const struct UnitDefinition sGradoCh18Delegates[] = {
    { .charIndex = GRADO_CHAR_CH18_DELEGATE, .classIndex = CLASS_CIVILIAN_M1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 5,  .yPosition = 7, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_DELEGATE, .classIndex = CLASS_CIVILIAN_F1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 6,  .yPosition = 7, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_DELEGATE, .classIndex = CLASS_CIVILIAN_M2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 19, .yPosition = 7, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_DELEGATE, .classIndex = CLASS_CIVILIAN_F2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 20, .yPosition = 7, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh18Enemies[] = {
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_PALADIN,     .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 2,  .yPosition = 16, .items = { ITEM_LANCE_SILVER }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_HERO,        .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 22, .yPosition = 16, .items = { ITEM_SWORD_SILVER }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_LUND,            .classIndex = CLASS_SAGE,        .allegiance = FACTION_ID_RED, .level = 10, .xPosition = 21, .yPosition = 15, .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_RODERICH,        .classIndex = CLASS_GENERAL,     .allegiance = FACTION_ID_RED, .level = 15, .xPosition = 13, .yPosition = 14, .itemDrop = TRUE, .items = { ITEM_LANCE_SILVER, ITEM_AXE_TOMAHAWK }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_SOLDIER,     .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 6,  .yPosition = 15, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_FIGHTER,     .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 19, .yPosition = 15, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_MERCENARY,   .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 9,  .yPosition = 14, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_ARCHER,      .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 16, .yPosition = 14, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_MAGE,        .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 11, .yPosition = 15, .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_SHAMAN,      .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 15, .yPosition = 15, .items = { ITEM_DARK_FLUX }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_SWORDMASTER, .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 8,  .yPosition = 16, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_SNIPER,      .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 17, .yPosition = 16, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_HERO,        .allegiance = FACTION_ID_RED, .level = 6,  .autolevel = TRUE, .xPosition = 11, .yPosition = 16, .items = { ITEM_SWORD_SILVER }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_SAGE,        .allegiance = FACTION_ID_RED, .level = 6,  .autolevel = TRUE, .xPosition = 15, .yPosition = 16, .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh18HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_PALADIN,     .allegiance = FACTION_ID_RED, .level = 7,  .autolevel = TRUE, .xPosition = 4,  .yPosition = 16, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18_COUP_GUARD, .classIndex = CLASS_WARRIOR,     .allegiance = FACTION_ID_RED, .level = 7,  .autolevel = TRUE, .xPosition = 18, .yPosition = 16, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static int GradoCh18_IsElwinAliveFromCh14(void)
{
    u16 saved = 0;
    return (GradoState_ReadSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH18, &saved)
        == GRADO_STATE_VALUE_VALID && saved != 0);
}

void GradoCh18_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh18FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH18_DELEGATE) == NULL)
        Grado_LoadUnitsSafe(sGradoCh18Delegates);
    if (GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh18Enemies, GRADO_CHAPTER_CH18);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh18HardExtra, GRADO_CHAPTER_CH18);
    }
    /* If Elwin died in CH-14, close the holding-cell rescue trigger so he cannot be resurrected. */
    if (!GradoCh18_IsElwinAliveFromCh14())
        SetFlag(EVFLAG_TMP(20));

    gPlaySt.xCursor = 12;
    gPlaySt.yCursor = 4;
    SetCursorMapPosition(12, 4);
    Grado_RefreshMapUnits();
}

void GradoCh18_FreeElwin(void)
{
    if (GradoCh18_IsElwinAliveFromCh14())
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, 1);
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, 0);
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

int GradoCh18_CountAliveDelegates(void)
{
    int i, count = 0;
    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH18_DELEGATE)
            count++;
    }
    return count > 4 ? 4 : count;
}

/* Complete human antagonist resolution for Roderich (KILLED=1, CAPTURED=2, EXILED=3). */
void GradoCh18_ResolveRoderich(u16 outcome)
{
    u16 cur = GRADO_RODERICH_UNSET;
    if (GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, &cur) == GRADO_STATE_VALUE_VALID
        && cur != GRADO_RODERICH_UNSET)
        return;
    if (outcome < GRADO_RODERICH_KILLED || outcome > GRADO_RODERICH_EXILED)
        outcome = GRADO_RODERICH_EXILED;
    GradoState_WriteSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18, outcome);
    GradoState_RecordResolution(GRADO_STATE_RODERICH, GRADO_CHAPTER_CH18);
}

/* Complete human antagonist resolution for Lund (CAPTURED=1, ESCAPED=2, ABANDONED=3). */
void GradoCh18_ResolveLund(u16 outcome)
{
    u16 cur = GRADO_LUND_UNSET;
    if (GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &cur) == GRADO_STATE_VALUE_VALID
        && cur != GRADO_LUND_UNSET)
        return;
    if (outcome < GRADO_LUND_CAPTURED || outcome > GRADO_LUND_ABANDONED)
        outcome = GRADO_LUND_ESCAPED;
    GradoState_WriteSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, outcome);
    GradoState_RecordResolution(GRADO_STATE_LUND, GRADO_CHAPTER_CH18);
}

/* Non-lethal Roderich capture decision (CHAR talk by Amelia or Duessel adjacent to Roderich). */
int GradoCh18_CaptureRoderich(void)
{
    struct Unit * rod = GetUnitFromCharId(GRADO_CHAR_RODERICH);
    if (rod == NULL || (rod->state & US_DEAD))
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return 0;
    }
    GradoCh18_ResolveRoderich(GRADO_RODERICH_CAPTURED);
    SetFlag(GRADO_FLAG_CH18_RODERICH_CAPTURED);
    ClearUnit(rod);
    Grado_RefreshMapUnits();
    gEventSlots[EVT_SLOT_C] = 1;
    return 1;
}

/* Decline capture: clear one-shot CHAR flag so player may continue attacking or parley later. */
void GradoCh18_DeclineCaptureRoderich(void)
{
    ClearFlag(GRADO_FLAG_CH18_RODERICH_CAPTURED);
    gEventSlots[EVT_SLOT_C] = 0;
}

/* Turn 5+ Red Phase interception: once Elwin's testimony seals the Assembly exits, Lund's
 * escape attempt fails and his backers abandon him (GRADO_LUND_ABANDONED). */
int GradoCh18_TryLundFailedEscape(void)
{
    u16 cur = GRADO_LUND_UNSET, elwin = 0;
    struct Unit * lund;

    gEventSlots[EVT_SLOT_C] = 0;
    if (CheckFlag(GRADO_FLAG_CH18_LUND_FAILED_ESCAPE))
        return 0;
    if (GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &cur) == GRADO_STATE_VALUE_VALID
        && cur != GRADO_LUND_UNSET)
        return 0;
    lund = GetUnitFromCharId(GRADO_CHAR_LUND);
    if (lund == NULL || (lund->state & US_DEAD))
        return 0;
    if (!GradoCh18_IsElwinAliveFromCh14()
        || GradoState_ReadSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, &elwin) != GRADO_STATE_VALUE_VALID
        || elwin == 0)
        return 0;

    SetFlag(GRADO_FLAG_CH18_LUND_FAILED_ESCAPE);
    GradoCh18_ResolveLund(GRADO_LUND_ABANDONED);
    ClearUnit(lund);
    Grado_RefreshMapUnits();
    gEventSlots[EVT_SLOT_C] = 1;
    return 1;
}

/* Eastern escape-corridor AREA check (23..24, 14..16): triggers ONLY for living Lund.
 * Returns 1 when exits are sealed (Elwin freed -> GRADO_LUND_ABANDONED),
 * 2 when unsealed (GRADO_LUND_ESCAPED), or 0 for non-Lund / already resolved. */
int GradoCh18_CheckLundEscapeArea(void)
{
    u16 cur = GRADO_LUND_UNSET, elwin = 0;

    gEventSlots[EVT_SLOT_C] = 0;
    if (gActiveUnit == NULL || gActiveUnit->pCharacterData == NULL
        || gActiveUnit->pCharacterData->number != GRADO_CHAR_LUND
        || (gActiveUnit->state & US_DEAD))
        return 0;
    if (GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &cur) == GRADO_STATE_VALUE_VALID
        && cur != GRADO_LUND_UNSET)
        return 0;

    GradoState_ReadSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, &elwin);
    if (GradoCh18_IsElwinAliveFromCh14() && elwin != 0)
    {
        SetFlag(GRADO_FLAG_CH18_LUND_FAILED_ESCAPE);
        GradoCh18_ResolveLund(GRADO_LUND_ABANDONED);
        ClearUnit(gActiveUnit);
        Grado_RefreshMapUnits();
        gEventSlots[EVT_SLOT_C] = 1;
        return 1;
    }

    GradoCh18_ResolveLund(GRADO_LUND_ESCAPED);
    ClearUnit(gActiveUnit);
    Grado_RefreshMapUnits();
    gEventSlots[EVT_SLOT_C] = 2;
    return 2;
}

/* TEST-CHOICE-FOURWAY: Four legally available parallel national directions (NO "true ending"). */
void GradoCh18_ApplyDirectionChoice(u16 choice)
{
    u16 existing = GRADO_DIR_UNSET;
    if (GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, &existing) == GRADO_STATE_VALUE_VALID
        && existing != GRADO_DIR_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }
    if (choice < GRADO_DIR_CENTRAL || choice > GRADO_DIR_RECKONING)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }
    GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, choice);
    gEventSlots[EVT_SLOT_C] = choice;
}

void GradoCh18_SelectPendingDir(u16 choice)
{
    sGradoCh18PendingDir = (choice >= GRADO_DIR_CENTRAL && choice <= GRADO_DIR_RECKONING) ? choice : GRADO_DIR_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh18PendingDir;
}

int GradoCh18_ConfirmPendingDir(int confirmed)
{
    if (confirmed && sGradoCh18PendingDir >= GRADO_DIR_CENTRAL && sGradoCh18PendingDir <= GRADO_DIR_RECKONING)
    {
        u16 c = sGradoCh18PendingDir;
        sGradoCh18PendingDir = GRADO_DIR_UNSET;
        GradoCh18_ApplyDirectionChoice(c);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }
    sGradoCh18PendingDir = GRADO_DIR_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

int GradoCh18_IsCh18xUnlocked(void)
{
    u16 open = 0;
    return (GradoState_ReadSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH18, &open) == GRADO_STATE_VALUE_VALID && open != 0) ? 1 : 0;
}

void GradoCh18_QueryShrineUnlock(void)
{
    gEventSlots[EVT_SLOT_C] = (u32)GradoCh18_IsCh18xUnlocked();
}

static int GradoCh18_RecordClearCore(int payGoldNow)
{
    u16 existing = GRADO_DIR_UNSET, cleared = 0, duesRet = 0;
    int del = GradoCh18_CountAliveDelegates();
    int gold = 0;
    enum GradoStateSymbol tone;
    struct Unit * rod = GetUnitFromCharId(GRADO_CHAR_RODERICH);
    struct Unit * lund = GetUnitFromCharId(GRADO_CHAR_LUND);

    /* Finalize human antagonist outcomes before CH-FINAL (pre-resolved CAPTURED/ABANDONED/ESCAPED preserved). */
    if (CheckFlag(GRADO_FLAG_CH18_RODERICH_CAPTURED))
        GradoCh18_ResolveRoderich(GRADO_RODERICH_CAPTURED);
    else if (rod == NULL || (rod->state & US_DEAD))
        GradoCh18_ResolveRoderich(GRADO_RODERICH_KILLED);
    else
        GradoCh18_ResolveRoderich(GRADO_RODERICH_EXILED);

    if (CheckFlag(GRADO_FLAG_CH18_LUND_FAILED_ESCAPE))
        GradoCh18_ResolveLund(GRADO_LUND_ABANDONED);
    else if (lund == NULL || (lund->state & US_DEAD))
        GradoCh18_ResolveLund(GRADO_LUND_CAPTURED);
    else
        GradoCh18_ResolveLund(GRADO_LUND_ESCAPED);

    /* Duessel voluntary abdication vs forced transition if retired */
    GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, GRADO_CHAPTER_CH18, &duesRet);
    if (duesRet == 0)
        GradoState_WriteSymbol(GRADO_FLAG_CH18_ABDICATE, GRADO_CHAPTER_CH18, 1);
    else
        GradoState_WriteSymbol(GRADO_FLAG_CH18_FORCED_TRANSITION, GRADO_CHAPTER_CH18, 1);

    GradoState_WriteSymbol(GRADO_FLAG_CH18_DEFEND_HELD, GRADO_CHAPTER_CH18, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH18_DELEGATES, GRADO_CHAPTER_CH18, (u16)del);
    if (del == 0)
        GradoState_WriteSymbol(GRADO_FLAG_CH18_DELEGATE_COLLAPSE, GRADO_CHAPTER_CH18, 1);

    /* Record transition tone (SMOOTH=1 / MIXED=2 / CONFLICT=3) via typed setter */
    tone = (duesRet == 0 && del >= 3)
        ? GRADO_FLAG_CH18_TRANSITION_SMOOTH
        : (del == 0 ? GRADO_FLAG_CH18_TRANSITION_CONFLICT : GRADO_FLAG_CH18_TRANSITION_MIXED);
    if (GradoState_RecordTransition(tone, GRADO_CHAPTER_CH18) != GRADO_STATE_VALUE_VALID)
        return 0;

    if (GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, &existing) != GRADO_STATE_VALUE_VALID
        || existing == GRADO_DIR_UNSET)
        GradoCh18_ApplyDirectionChoice(GRADO_DIR_AUTONOMY);

    if (GradoState_ReadSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 2000;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH18_CLEAR, GRADO_CHAPTER_CH18, 1);
    }

    return gold;
}

static void GradoCh18_RecordClearForEvent(void)
{
    int gold = GradoCh18_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh18_RecordClear(void)
{
    (void)GradoCh18_RecordClearCore(TRUE);
    gEventSlots[EVT_SLOT_C] = (u32)GradoCh18_IsCh18xUnlocked();
}

static u8 GradoCh18_SelCent(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh18_SelectPendingDir(GRADO_DIR_CENTRAL);   return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh18_SelAuto(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh18_SelectPendingDir(GRADO_DIR_AUTONOMY);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh18_SelForg(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh18_SelectPendingDir(GRADO_DIR_FOREIGN);   return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh18_SelReck(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh18_SelectPendingDir(GRADO_DIR_RECKONING); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh18_BlockB(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; return MENU_ACT_SND6B; }
static u8 GradoCh18_ConfYes(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh18_ConfirmPendingDir(TRUE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh18_ConfNo(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh18_ConfirmPendingDir(FALSE); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }
static u8 GradoCh18_CapYes(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh18_CaptureRoderich();        return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh18_CapNo(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; GradoCh18_DeclineCaptureRoderich(); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }

static CONST_DATA struct MenuItemDef sGradoCh18DirItems[] = {
    { "", GRADO_MSG_CHOICE_CH18_DIR_CENTRAL_LABEL,   0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_SelCent, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH18_DIR_AUTONOMY_LABEL,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_SelAuto, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH18_DIR_FOREIGN_LABEL,   0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_SelForg, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH18_DIR_RECKONING_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_SelReck, NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh18DirMenuDef = { .rect = { 6, 3, 18, 0 }, .style = 1, .menuItems = sGradoCh18DirItems, .onBPress = GradoCh18_BlockB };

static CONST_DATA struct MenuItemDef sGradoCh18ConfirmItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_ConfYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_ConfNo,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh18ConfirmMenuDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh18ConfirmItems, .onBPress = GradoCh18_ConfNo };

static CONST_DATA struct MenuItemDef sGradoCh18CaptureItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_CapYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh18_CapNo,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh18CaptureMenuDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh18CaptureItems, .onBPress = GradoCh18_CapNo };

static void GradoCh18_EnsureVisible(void) { SetDispEnable(1, 1, 1, 1, 1); SetBlendConfig(0, 0, 0, 0); }
static void GradoCh18_StartDirMenu(ProcPtr p) { sGradoCh18PendingDir = GRADO_DIR_UNSET; StartMenu(&sGradoCh18DirMenuDef, p); }
static void GradoCh18_StartConfirmMenu(ProcPtr p) { StartMenu(&sGradoCh18ConfirmMenuDef, p); }
static void GradoCh18_StartCaptureMenu(ProcPtr p) { StartMenu(&sGradoCh18CaptureMenuDef, p); }
static void GradoCh18_ReadPending(void) { gEventSlots[EVT_SLOT_C] = sGradoCh18PendingDir; }
static void GradoCh18_ReadCommitted(void) { u16 v = GRADO_DIR_AUTONOMY; GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CH18, &v); gEventSlots[EVT_SLOT_C] = v; }
static void GradoCh18_LundTurnHook(void) { GradoCh18_TryLundFailedEscape(); }
static void GradoCh18_LundAreaHook(void) { GradoCh18_CheckLundEscapeArea(); }

static CONST_DATA EventScr EventScr_GradoCh18_Opening[] = {
    MUSC(SONG_RAID)
    ASMC(GradoCh18_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_COUNCIL_HALL)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH18_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh18_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh18_FreeElwin[] = {
    ASMC(GradoCh18_FreeElwin)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_ELWIN_FREED) TEXTEND REMA
LABEL(0x1)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh18_CaptureRoderich[] = {
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    ASMC(GradoCh18_EnsureVisible)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_RODERICH_CAPTURE_PROMPT) TEXTEND REMA
    ASMC(GradoCh18_StartCaptureMenu)
    EVBIT_MODIFY(0x0)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_RODERICH_CAPTURED) TEXTEND REMA
    GOTO(0x2)
LABEL(0x1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_RODERICH_CONTINUE) TEXTEND REMA
LABEL(0x2)
    EVBIT_T(7) ENDA
};

static void GradoCh18_ShouldLundFailEscape(void)
{
    u16 cur = GRADO_LUND_UNSET, elwin = 0;
    struct Unit * lund;

    gEventSlots[EVT_SLOT_C] = 0;
    if (CheckFlag(GRADO_FLAG_CH18_LUND_FAILED_ESCAPE))
        return;
    if (GradoState_ReadSymbol(GRADO_STATE_LUND, GRADO_CHAPTER_CH18, &cur) == GRADO_STATE_VALUE_VALID
        && cur != GRADO_LUND_UNSET)
        return;
    lund = GetUnitFromCharId(GRADO_CHAR_LUND);
    if (lund == NULL || (lund->state & US_DEAD))
        return;
    if (!GradoCh18_IsElwinAliveFromCh14()
        || GradoState_ReadSymbol(GRADO_FLAG_CH18_ELWIN_FREED, GRADO_CHAPTER_CH18, &elwin) != GRADO_STATE_VALUE_VALID
        || elwin == 0)
        return;

    gEventSlots[EVT_SLOT_C] = 1;
}

static void GradoCh18_CommitLundFailedEscape(void)
{
    SetFlag(GRADO_FLAG_CH18_LUND_FAILED_ESCAPE);
    GradoCh18_ResolveLund(GRADO_LUND_ABANDONED);
}

CONST_DATA EventScr EventScr_GradoCh18_LundTurnEscape[] = {
    ASMC(GradoCh18_ShouldLundFailEscape)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_2, GRADO_CHAR_LUND)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x2, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_LUND)
    CUMO_CHAR(GRADO_CHAR_LUND)
    STAL(30)
    CURE
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_LUND_ABANDONED) TEXTEND REMA
    ASMC(GradoCh18_CommitLundFailedEscape)
    DISA(GRADO_CHAR_LUND)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh18_LundEscapeArea[] = {
    ASMC(GradoCh18_LundAreaHook)
    BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, 1)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_LUND_ABANDONED) TEXTEND REMA
    GOTO(0x9)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_LUND_ESCAPED) TEXTEND REMA
LABEL(0x9)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh18_FourWayPrompt[] = {
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH18_CHOICE_DIR_PROMPT) TEXTEND REMA
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    ASMC(GradoCh18_EnsureVisible)
    FADU(16)
LABEL(0x10)
    ASMC(GradoCh18_StartDirMenu)
    ASMC(GradoCh18_ReadPending)
    SVAL(EVT_SLOT_1, GRADO_DIR_CENTRAL)
    BNE(0x11, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_CENTRAL_CONFIRM) TEXTEND REMA
    GOTO(0x14)
LABEL(0x11)
    SVAL(EVT_SLOT_1, GRADO_DIR_AUTONOMY)
    BNE(0x12, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_AUTONOMY_CONFIRM) TEXTEND REMA
    GOTO(0x14)
LABEL(0x12)
    SVAL(EVT_SLOT_1, GRADO_DIR_FOREIGN)
    BNE(0x13, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_FOREIGN_CONFIRM) TEXTEND REMA
    GOTO(0x14)
LABEL(0x13)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_RECKONING_CONFIRM) TEXTEND REMA
LABEL(0x14)
    ASMC(GradoCh18_StartConfirmMenu)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    EVBIT_MODIFY(0x0)
    ASMC(GradoCh18_ReadCommitted)
    SVAL(EVT_SLOT_1, GRADO_DIR_CENTRAL)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_CENTRAL) TEXTEND REMA
    GOTO(0x4)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_DIR_AUTONOMY)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_AUTONOMY) TEXTEND REMA
    GOTO(0x4)
LABEL(0x2)
    SVAL(EVT_SLOT_1, GRADO_DIR_FOREIGN)
    BNE(0x3, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_FOREIGN) TEXTEND REMA
    GOTO(0x4)
LABEL(0x3)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_DIR_RECKONING) TEXTEND REMA
LABEL(0x4)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh18_Ending[] = {
    MUSC(SONG_VICTORY_AND_THE_FUTURE)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_COUNCIL_HALL)
    FADU(16)
    CALL(EventScr_GradoCh18_FourWayPrompt)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh18_RecordClearForEvent)
    BEQ(0x32, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x32)
    /* TEXTEND/GIVEITEMTOMAIN may overwrite EVT_SLOT_C; re-query immediately before BEQ. */
    ASMC(GradoCh18_QueryShrineUnlock)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    MNC2(GRADO_CHAPTER_CH18X)
    GOTO(0x31)
LABEL(0x30)
    MNC2(GRADO_CHAPTER_CHFINAL)
LABEL(0x31)
    ENDA
};

static CONST_DATA EventListScr sGradoCh18TurnEvents[] = {
    TURN(0, EventScr_GradoCh18_LundTurnEscape, 5, 10, FACTION_RED)
    TURN(0, EventScr_GradoCh18_Ending, 10, 0, FACTION_BLUE)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh18CharEvents[] = {
    CHAR(GRADO_FLAG_CH18_RODERICH_CAPTURED, EventScr_GradoCh18_CaptureRoderich, GRADO_CHAR_AMELIA,  GRADO_CHAR_RODERICH)
    CHAR(GRADO_FLAG_CH18_RODERICH_CAPTURED, EventScr_GradoCh18_CaptureRoderich, GRADO_CHAR_DUESSEL, GRADO_CHAR_RODERICH)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh18Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh18LocationEvents[] = {
    Village(EVFLAG_TMP(20), EventScr_GradoCh18_FreeElwin, 22, 14)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh18MiscEvents[] = {
    AREA(0, EventScr_GradoCh18_LundEscapeArea, 23, 14, 24, 16)
    DefeatAll(EventScr_GradoCh18_Ending)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh18Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh18Events = {
    .turnBasedEvents = sGradoCh18TurnEvents,
    .characterBasedEvents = sGradoCh18CharEvents,
    .locationBasedEvents = sGradoCh18LocationEvents,
    .miscBasedEvents = sGradoCh18MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh18Empty,
    .specialEventsWhenDestSelected = sGradoCh18Empty,
    .specialEventsAfterUnitMoved = sGradoCh18Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh18Traps,
    .extraTrapsInHard = sGradoCh18Traps,
    .playerUnitsInNormal = sGradoCh18DeploySlots,
    .playerUnitsInHard = sGradoCh18DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh18_Opening,
    .endingSceneEvents = EventScr_GradoCh18_Ending,
};
