#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmtrick.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "worldmap.h"
#include "constants/backgrounds.h"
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

/* Full 10-slot walkable deployment table for CH-07 prep screen (South Plateau). */
static const struct UnitDefinition sGradoCh07PlayerDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,        .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 10,  .yPosition = 15, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER,   .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 11,  .yPosition = 15, .items = { ITEM_LANCE_STEEL, ITEM_LANCE_JAVELIN, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT,   .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 9,  .yPosition = 15, .items = { ITEM_LANCE_STEEL, ITEM_AXE_STEEL } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,         .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 8,  .yPosition = 15, .items = { ITEM_STAFF_HEAL } },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,         .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 12, .yPosition = 15, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,         .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 10,  .yPosition = 14, .items = { ITEM_ANIMA_FIRE, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_FRANZ,   .classIndex = CLASS_CAVALIER,       .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 9,  .yPosition = 14, .items = { ITEM_LANCE_IRON, ITEM_SWORD_IRON } },
    { .charIndex = GRADO_CHAR_VANESSA, .classIndex = CLASS_PEGASUS_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 11,  .yPosition = 14, .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN } },
    { .charIndex = GRADO_CHAR_NEIMI,   .classIndex = CLASS_ARCHER_F,       .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 10,  .yPosition = 16, .items = { ITEM_BOW_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_COLM,    .classIndex = CLASS_THIEF,          .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 11,  .yPosition = 16, .items = { ITEM_SWORD_IRON, ITEM_LOCKPICK } },
    { 0 },
};

static const struct UnitDefinition sGradoCh07FallbackPlayer[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 10,
        .yPosition = 15,
        .items = { ITEM_LANCE_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_CORMAG,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_BLUE,
        .level = 10,
        .xPosition = 11,
        .yPosition = 15,
        .items = { ITEM_LANCE_STEEL, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh07FalkNpc[] = {
    {
        .charIndex = GRADO_CHAR_FALK,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_GREEN,
        .level = 7,
        .xPosition = 12,
        .yPosition = 10,
        .items = { ITEM_LANCE_STEEL, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Delvin is placed first so inherited GetEnemyBossUnit() selects the chapter's
 * advertised defeat target ahead of Oran (CHARACTER_AIAS) and Baldric (CA_BOSS). */
static const struct UnitDefinition sGradoCh07Enemies[] = {
    {
        .charIndex = GRADO_CHAR_BOSS_CH07_DELVIN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 11,
        .xPosition = 10,
        .yPosition = 3,
        .itemDrop = TRUE,
        .items = { ITEM_LANCE_STEEL, ITEM_LANCE_JAVELIN },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_NPC_CH07_ORAN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .xPosition = 8,
        .yPosition = 10,
        .items = { ITEM_LANCE_IRON, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_WAVERING_GUARD,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 7,
        .yPosition = 9,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_WAVERING_GUARD,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 9,
        .items = { ITEM_LANCE_JAVELIN },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 7,
        .yPosition = 2,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 2,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BALDRIC,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .xPosition = 10,
        .yPosition = 1,
        .items = { ITEM_LANCE_STEEL, ITEM_LANCE_JAVELIN },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_SOLDIER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 4,
        .yPosition = 6,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 17,
        .yPosition = 6,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 4,
        .yPosition = 3,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 16,
        .yPosition = 3,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_MAGE,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 6,
        .yPosition = 5,
        .items = { ITEM_ANIMA_FIRE },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 5,
        .items = { ITEM_SWORD_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh07HardExtra[] = {
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .autolevel = TRUE,
        .xPosition = 6,
        .yPosition = 4,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 4,
        .items = { ITEM_BOW_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh07Reinforce[] = {
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 3,
        .yPosition = 1,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 4,
        .yPosition = 1,
        .items = { ITEM_LANCE_JAVELIN },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN,
        .classIndex = CLASS_WYVERN_RIDER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 18,
        .yPosition = 1,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

void GradoCh07_InitOpeningState(void)
{
    u16 retired = 0;

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh07FallbackPlayer);

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH07, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
    {
        struct Unit * cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
        if (cormag != NULL)
            cormag->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    }

    if (GetUnitFromCharId(GRADO_CHAR_FALK) == NULL)
        Grado_LoadUnitsSafe(sGradoCh07FalkNpc);

    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH07_DELVIN) == NULL)
    {
        GradoM3_LoadEnemyUnits(sGradoCh07Enemies, GRADO_CHAPTER_CH07);
        if (Grado_IsHardMode())
            GradoM3_LoadEnemyUnits(sGradoCh07HardExtra, GRADO_CHAPTER_CH07);
    }

    gPlaySt.xCursor = 10;
    gPlaySt.yCursor = 15;
    SetCursorMapPosition(10, 15);
    Grado_RefreshMapUnits();
}

int GradoCh07_TalkOranByCormag(void)
{
    int i;
    int switched = 0;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD))
            continue;
        if (u->pCharacterData->number == GRADO_CHAR_NPC_CH07_ORAN
            || u->pCharacterData->number == GRADO_CHAR_CH07_WAVERING_GUARD)
        {
            ClearUnit(u);
            switched++;
        }
    }

    if (switched > 0)
        Grado_RefreshMapUnits();
    GradoState_WriteSymbol(GRADO_FLAG_CH07_RALLY, GRADO_CHAPTER_CH07, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH07_GUARD_KEPT, GRADO_CHAPTER_CH07, (switched >= 2) ? 1 : 2);
    gEventSlots[EVT_SLOT_C] = (u32)switched;
    return switched;
}

/* Per DOC-CH07 §D: Falk joins ONLY when spoken to by active Cormag. */
int GradoCh07_TryRecruitFalk(void)
{
    int isCormag = (gActiveUnit != NULL && gActiveUnit->pCharacterData != NULL
        && gActiveUnit->pCharacterData->number == GRADO_CHAR_CORMAG);

    if (isCormag)
    {
        struct Unit * falk = GetUnitFromCharId(GRADO_CHAR_FALK);
        if (falk != NULL && UNIT_FACTION(falk) != FACTION_BLUE)
        {
            UnitChangeFaction(falk, FACTION_BLUE);
            Grado_RefreshMapUnits();
        }
        GradoState_WriteSymbol(GRADO_FLAG_CH07_FALK, GRADO_CHAPTER_CH07, 1);
        SetFlag(EVFLAG_TMP(21));
        gEventSlots[EVT_SLOT_C] = 1;
        return 1;
    }

    /* StartEventFromInfo pre-sets shared EVFLAG_TMP(21); clear it on non-Cormag failure
     * so Cormag can still talk to and recruit Falk afterward. */
    ClearFlag(EVFLAG_TMP(21));
    gEventSlots[EVT_SLOT_C] = 0;
    return 0;
}

void GradoCh07_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH07_OMEN, GRADO_CHAPTER_CH07, 1);
}

/* Safe mid-combat defeat-event hook: records withdrawal & arms post-combat AFEV cleanup
 * WITHOUT calling ClearUnit so BattleApplyGameStateUpdates -> UnitCheckStatCaps keeps valid pClassData. */
void GradoCh07_MarkBaldricWithdrawing(void)
{
    SetFlag(EVFLAG_TMP(19));
    SetFlag(EVFLAG_TMP(23));
    GradoState_WriteSymbol(GRADO_FLAG_CH07_BALDRIC_GONE, GRADO_CHAPTER_CH07, 1);
}

void GradoCh07_WithdrawBaldric(void)
{
    struct Unit * baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);

    if (baldric != NULL && !BattleEventEngineExists())
    {
        ClearUnit(baldric);
        Grado_RefreshMapUnits();
    }
    SetFlag(EVFLAG_TMP(19));
    ClearFlag(EVFLAG_TMP(23));
    GradoState_WriteSymbol(GRADO_FLAG_CH07_BALDRIC_GONE, GRADO_CHAPTER_CH07, 1);
}

static int GradoCh07_IsBaldricActive(void)
{
    struct Unit * baldric;

    if (CheckFlag(EVFLAG_TMP(19)))
        return FALSE;

    baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
    if (baldric == NULL || (baldric->state & (US_DEAD | US_NOT_DEPLOYED)) != 0 || baldric->curHP <= 0)
        return FALSE;

    return TRUE;
}

static int GradoCh07_CanSpawnReinforceWave(int turnNumber)
{
    if (turnNumber != 4 || CheckFlag(EVFLAG_TMP(22)) || !GradoCh07_IsBaldricActive())
        return FALSE;
    if (Grado_IsEasyMode())
        return FALSE;
    return TRUE;
}

static void GradoCh07_RecordReinforceWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH07_WARN, GRADO_CHAPTER_CH07, 1);
}

static void GradoCh07_SlotCCanWarnTurn4(void)
{
    u16 warned = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH07_WARN, GRADO_CHAPTER_CH07, &warned)
            == GRADO_STATE_VALUE_VALID && warned != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = GradoCh07_CanSpawnReinforceWave(4) ? 1 : 0;
}

void GradoCh07_SpawnReinforceWave(int turnNumber)
{
    if (!GradoCh07_CanSpawnReinforceWave(turnNumber))
        return;

    if (GradoM3_LoadEnemyUnits(sGradoCh07Reinforce, GRADO_CHAPTER_CH07) <= 0)
        return;
    SetFlag(EVFLAG_TMP(22));
    GradoState_WriteSymbol(GRADO_FLAG_CH07_WARN, GRADO_CHAPTER_CH07, 1);
}

static int GradoCh07_PrepareGuardKept(void)
{
    u16 kept = 0;

    if (!CheckFlag(EVFLAG_TMP(19)))
        GradoCh07_WithdrawBaldric();

    if (GradoState_ReadSymbol(GRADO_FLAG_CH07_GUARD_KEPT, GRADO_CHAPTER_CH07, &kept)
        != GRADO_STATE_VALUE_VALID || kept == 0)
    {
        kept = 3;
        GradoState_WriteSymbol(GRADO_FLAG_CH07_GUARD_KEPT, GRADO_CHAPTER_CH07, kept);
    }
    return (kept == 1) ? 1 : 0;
}

static void GradoCh07_PrepareEnding(void)
{
    gEventSlots[EVT_SLOT_C] = (u32)GradoCh07_PrepareGuardKept();
}

static int GradoCh07_ClaimClearCore(int payGoldNow)
{
    u16 cleared = 0;
    int gold = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH07_CLEAR, GRADO_CHAPTER_CH07, &cleared)
        != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 2000;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH07_CLEAR, GRADO_CHAPTER_CH07, 1);
    }
    /* Advance active world-map story node from NODE_RENVALL_07 to NODE_RENVALL_08 (GRADO_CHAPTER_CH08). */
    gGMData.nodes[NODE_RENVALL_07].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_RENVALL_08].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_RENVALL_08;
    return gold;
}

static void GradoCh07_RecordClearForEvent(void)
{
    int gold = GradoCh07_ClaimClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh07_RecordClear(void)
{
    int keptFlag = GradoCh07_PrepareGuardKept();

    (void)GradoCh07_ClaimClearCore(TRUE);
    gEventSlots[EVT_SLOT_C] = (u32)keptFlag;
}

int GradoCh07_IsCormagActive(void)
{
    u16 retired = 0;
    struct Unit * cormag;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH07, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
        return FALSE;

    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    if (cormag == NULL || (cormag->state & US_DEAD) != 0)
        return FALSE;

    return TRUE;
}

static void GradoCh07_SlotCCormagActive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh07_IsCormagActive() ? 1 : 0;
}

static void GradoCh07_SlotCCormagRetired(void)
{
    u16 retired = 0;

    gEventSlots[EVT_SLOT_C] = (
        GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH07, &retired)
            == GRADO_STATE_VALUE_VALID
        && retired != 0) ? 1 : 0;
}

static void GradoCh07_SpawnT4(void) { GradoCh07_SpawnReinforceWave(4); }

static CONST_DATA EventScr EventScr_GradoCh07_Opening[] = {
    MUSC(SONG_LEGACY)
    ASMC(GradoCh07_InitOpeningState)
    REMOVEPORTRAITS
    BACG(BG_FORT)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_OPEN_01_NARRATION)
    TEXTEND
    REMA
    ASMC(GradoCh07_SlotCCormagActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_OPEN_01_TALK)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_OPEN_01_TALK_CORMAG_RETIRED)
    TEXTEND
    REMA
LABEL(0x2)
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh07_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh07_TalkOran[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_TALK_ORAN_CORMAG)
    TEXTEND
    REMA
    ASMC(GradoCh07_TalkOranByCormag)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh07_TalkFalk[] = {
    ASMC(GradoCh07_TryRecruitFalk)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_TALK_FALK_CORMAG)
    TEXTEND
    REMA
    MURE(0x2)
    GOTO(0x3)
LABEL(0x1)
    ASMC(GradoCh07_SlotCCormagRetired)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_TALK_FALK_FAIL)
    TEXTEND
    REMA
    GOTO(0x3)
LABEL(0x2)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_TALK_FALK_FAIL_CORMAG_RETIRED)
    TEXTEND
    REMA
LABEL(0x3)
    EVBIT_T(7)
    ENDA
};

/* Non-lethal Baldric defeat event bound in gDefeatTalkList so even a 1-shot crit preserves him!
 * Unit removal is deferred to post-combat AFEV so BattleApplyGameStateUpdates stays crash-free. */
CONST_DATA EventScr EventScr_GradoCh07_BaldricWithdraw[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_BALDRIC_WITHDRAW)
    TEXTEND
    REMA
    ASMC(GradoCh07_MarkBaldricWithdrawing)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh07_CleanupBaldric[] = {
    ASMC(GradoCh07_WithdrawBaldric)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh07_Turn3[] = {
    ASMC(GradoCh07_RecordOmenFlag)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_OMEN_GLORY)
    TEXTEND
    REMA
    ASMC(GradoCh07_SlotCCanWarnTurn4)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh07_RecordReinforceWarn)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_REINFORCE_WARN)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh07_Turn4[] = { ASMC(GradoCh07_SpawnT4) EVBIT_T(7) ENDA };

static CONST_DATA EventScr EventScr_GradoCh07_Ending[] = {
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_FORT_SUNSET)
    FADU(16)
    ASMC(GradoCh07_PrepareEnding)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_END_01_KEPT)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_END_01_LOW)
    TEXTEND
    REMA
LABEL(0x2)
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh07_RecordClearForEvent)
    BEQ(0x3, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x3)
    MNC2(GRADO_CHAPTER_CH08)
    ENDA
};

static CONST_DATA EventListScr sGradoCh07TurnEvents[] = {
    TURN(0, EventScr_GradoCh07_Turn3, 3, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh07_Turn4, 4, 0, FACTION_RED)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh07CharEvents[] = {
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh07_TalkOran, GRADO_CHAR_CORMAG, GRADO_CHAR_NPC_CH07_ORAN)
    CHAR(EVFLAG_TMP(21), EventScr_GradoCh07_TalkFalk, GRADO_CHAR_CORMAG, GRADO_CHAR_FALK)
    CHAR(EVFLAG_TMP(21), EventScr_GradoCh07_TalkFalk, GRADO_CHAR_AMELIA, GRADO_CHAR_FALK)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh07Empty[] = { END_MAIN };

static CONST_DATA EventListScr sGradoCh07MiscEvents[] = {
    AFEV(EVFLAG_TMP(24), EventScr_GradoCh07_CleanupBaldric, EVFLAG_TMP(23))
    AFEV(EVFLAG_WIN, EventScr_GradoCh07_Ending, EVFLAG_DEFEAT_BOSS)
    CauseGameOverIfLordDies
    END_MAIN
};

/* Two ballista emplacements matching the CH-07 opening warning and the two
 * CLASS_ARCHER emplacements at (7,2) and (13,2). LoadChapterTraps() always
 * loads .traps and additionally loads .extraTrapsInHard in Hard mode, so
 * .extraTrapsInHard stays TRAP_NONE to avoid duplicating ballistae on Hard. */
static CONST_DATA u8 sGradoCh07Traps[] = {
    /* type */ TRAP_BALLISTA,
    /* xPos */ 7,
    /* yPos */ 2,
    /* subt */ ITEM_BALLISTA_REGULAR,
    /* cnt  */ 0,
    /* turn */ 0,

    /* type */ TRAP_BALLISTA,
    /* xPos */ 13,
    /* yPos */ 2,
    /* subt */ ITEM_BALLISTA_REGULAR,
    /* cnt  */ 0,
    /* turn */ 0,

    /* type */ TRAP_NONE
};

static CONST_DATA u8 sGradoCh07HardExtraTraps[] = {
    /* type */ TRAP_NONE
};

CONST_DATA struct ChapterEventGroup gGradoCh07Events = {
    .turnBasedEvents = sGradoCh07TurnEvents,
    .characterBasedEvents = sGradoCh07CharEvents,
    .locationBasedEvents = sGradoCh07Empty,
    .miscBasedEvents = sGradoCh07MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh07Empty,
    .specialEventsWhenDestSelected = sGradoCh07Empty,
    .specialEventsAfterUnitMoved = sGradoCh07Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh07Traps,
    .extraTrapsInHard = sGradoCh07HardExtraTraps,
    .playerUnitsInNormal = sGradoCh07PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh07PlayerDeploySlots,
    .beginningSceneEvents = EventScr_GradoCh07_Opening,
    .endingSceneEvents = EventScr_GradoCh07_Ending,
};
