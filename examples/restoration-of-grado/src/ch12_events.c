#include "global.h"

#include "bm.h"
#include "bmitem.h"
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

static const struct UnitDefinition sGradoCh12DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 11,  .yPosition = 14 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 12,  .yPosition = 14 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 10,  .yPosition = 15 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 11,  .yPosition = 15 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 12,  .yPosition = 15 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 10,  .xPosition = 13, .yPosition = 15 },
    { .charIndex = GRADO_CHAR_ARTUR,   .classIndex = CLASS_MONK,         .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 9,  .yPosition = 14 },
    { .charIndex = GRADO_CHAR_FALK,    .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 14, .yPosition = 14 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 11,  .yPosition = 13 },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,       .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 10,  .yPosition = 13 },
    { 0 },
};

static const struct UnitDefinition sGradoCh12FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 11, .yPosition = 14, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_KNOLL,  .classIndex = CLASS_SHAMAN,  .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 12, .yPosition = 14, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh12SalehEwanJoin[] = {
    { .charIndex = GRADO_CHAR_SALEH, .classIndex = CLASS_SAGE,    .allegiance = FACTION_ID_BLUE, .level = 2, .xPosition = 10,  .yPosition = 14, .items = { ITEM_ANIMA_ELFIRE, ITEM_LIGHT_DIVINE, ITEM_STAFF_MEND } },
    { .charIndex = GRADO_CHAR_EWAN,  .classIndex = CLASS_PUPIL_T1, .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 13, .yPosition = 14, .items = { ITEM_ANIMA_FIRE, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh12Enemies[] = {
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 9,  .yPosition = 7, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_BONEWALKER,     .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 15, .yPosition = 7, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_NEWLYON,      .classIndex = CLASS_NECROMANCER,    .allegiance = FACTION_ID_RED, .level = 8,  .xPosition = 12, .yPosition = 2, .itemDrop = TRUE, .items = { ITEM_DARK_NOSFERATU, ITEM_DARK_FLUX }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_REVENANT,       .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 4,  .yPosition = 6, .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_BONEWALKER,     .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 19, .yPosition = 6, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_BONEWALKER_BOW, .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 5,  .yPosition = 4, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 19, .yPosition = 4, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_TARVOS,         .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 10, .yPosition = 5, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_BAEL,           .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 14, .yPosition = 5, .items = { ITEM_MONSTER_VENINCLW }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_GARGOYLE,       .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 3,  .yPosition = 9, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_BONEWALKER_BOW, .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 20, .yPosition = 9, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 17, .yPosition = 4, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh12HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_GARGOYLE,       .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 9,  .yPosition = 4, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 15, .yPosition = 4, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh12SummonWave[] = {
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_PHANTOM, .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 11, .yPosition = 3, .items = { ITEM_AXE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_PHANTOM, .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 13, .yPosition = 3, .items = { ITEM_AXE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH12_SUMMON_SHADE, .classIndex = CLASS_PHANTOM, .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 10, .yPosition = 3, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

static void GradoCh12_InitOpeningBase(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh12FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_BOSS_NEWLYON) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh12Enemies, GRADO_CHAPTER_CH12);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh12HardExtra, GRADO_CHAPTER_CH12);
    }
    gPlaySt.xCursor = 11;
    gPlaySt.yCursor = 14;
    SetCursorMapPosition(11, 14);
    Grado_RefreshMapUnits();
}

static void GradoCh12_FinalizeSalehEwanJoin(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_SALEH) == NULL)
        Grado_LoadUnitsSafe(sGradoCh12SalehEwanJoin);
    if (GetUnitFromCharId(GRADO_CHAR_EWAN) != NULL)
        GradoState_WriteSymbol(GRADO_FLAG_CH12_EWAN, GRADO_CHAPTER_CH12, 1);
}

static void GradoCh12_CheckKnollRetired(void)
{
    u16 ret = 0;

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH12, &ret);
    gEventSlots[EVT_SLOT_C] = ret;
}

void GradoCh12_InitOpeningState(void)
{
    GradoCh12_InitOpeningBase();
    GradoCh12_FinalizeSalehEwanJoin();
}

/* BOSS-NEWLYON finite phantom-summon carrier; respects STATE-TRUTH == FULL_PUBLIC (reduces summons). */
static int GradoCh12_GetSummonFlagForTurn(int turnNumber)
{
    u16 truth = 0;

    GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH12, &truth);
    if (turnNumber == 3)
        return EVFLAG_TMP(22);
    if (turnNumber == 6 && truth != GRADO_TRUTH_FULL)
        return EVFLAG_TMP(23);
    return 0;
}

static int GradoCh12_CanSummonPhantomWave(int turnNumber)
{
    struct Unit * boss = GetUnitFromCharId(GRADO_CHAR_BOSS_NEWLYON);
    int flag;

    if (boss == NULL || (boss->state & (US_DEAD | US_NOT_DEPLOYED)) != 0 || boss->curHP <= 0)
        return FALSE;

    flag = GradoCh12_GetSummonFlagForTurn(turnNumber);
    return (flag != 0 && !CheckFlag(flag)) ? TRUE : FALSE;
}

void GradoCh12_SummonPhantomWave(int turnNumber)
{
    int flag;
    int loaded;

    if (!GradoCh12_CanSummonPhantomWave(turnNumber))
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    flag = GradoCh12_GetSummonFlagForTurn(turnNumber);
    loaded = Grado_LoadUnitsSafe(sGradoCh12SummonWave);
    if (loaded <= 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    SetFlag(flag);
    GradoState_WriteSymbol(GRADO_FLAG_CH12_WARN, GRADO_CHAPTER_CH12, 1);
    gEventSlots[EVT_SLOT_C] = 1;
}

void GradoCh12_OpenChestWhip(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH12_CHEST, GRADO_CHAPTER_CH12, 1);
}

void GradoCh12_OpenChestSeal(void)
{
    SetFlag(EVFLAG_TMP(25));
}

static int GradoCh12_ClaimChestGoldCore(void)
{
    if (!CheckFlag(EVFLAG_TMP(26)))
    {
        SetFlag(EVFLAG_TMP(26));
        return 1500;
    }
    return 0;
}

static void GradoCh12_ClaimChestGold(void)
{
    int gold = GradoCh12_ClaimChestGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh12_OpenChestGold(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh12_ClaimChestGoldCore();
}

int GradoCh12_CountActiveCoreAxes(void)
{
    static const enum GradoStateSymbol kRet[4] = {
        GRADO_STATE_RETREAT_DUESSEL, GRADO_STATE_RETREAT_KNOLL,
        GRADO_STATE_RETREAT_CORMAG,  GRADO_STATE_RETREAT_NATASHA,
    };
    int i, active = 0;
    for (i = 0; i < 4; i++)
    {
        u16 r = 0;
        if (GradoState_ReadSymbol(kRet[i], GRADO_CHAPTER_CH12, &r) != GRADO_STATE_VALUE_VALID || r == 0)
            active++;
    }
    return active;
}

static int GradoCh12_RecordClearCore(int payGoldNow)
{
    u16 cleared = 0;
    int cores = GradoCh12_CountActiveCoreAxes();
    int gold = 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH12_CORES, GRADO_CHAPTER_CH12, (u16)cores);
    GradoState_WriteSymbol(GRADO_FLAG_CH12_DENY, GRADO_CHAPTER_CH12, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH12_NEWLYON_DENIED, GRADO_CHAPTER_CH12, 1);
    if (GradoState_ReadSymbol(GRADO_FLAG_CH12_CLEAR, GRADO_CHAPTER_CH12, &cleared)
        != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 1000;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH12_CLEAR, GRADO_CHAPTER_CH12, 1);
    }
    return gold;
}

static void GradoCh12_RecordClearForEvent(void)
{
    int gold = GradoCh12_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh12_RecordClear(void)
{
    (void)GradoCh12_RecordClearCore(TRUE);
}

static void GradoCh12_SummonT3(void) { GradoCh12_SummonPhantomWave(3); }
static void GradoCh12_SummonT6(void) { GradoCh12_SummonPhantomWave(6); }

static CONST_DATA EventScr EventScr_GradoCh12_Opening[] = {
    MUSC(SONG_LYON_ORGAN_ARRANGEMENT)
    ASMC(GradoCh12_InitOpeningBase)
    REMOVEPORTRAITS
    BACG(BG_STONE_CHAMBER)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH12_OPEN_01_NARRATION) TEXTEND REMA
    FADI(16)
    CLEAN
    FADU(16)
    MUSC(SONG_COMRADES)
    LOAD1(0x0, sGradoCh12SalehEwanJoin)
    ENUN
    ASMC(GradoCh12_FinalizeSalehEwanJoin)
    SVAL(EVT_SLOT_2, GRADO_CHAR_SALEH)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_SALEH)
    CUMO_CHAR(GRADO_CHAR_SALEH)
    STAL(45)
    CURE
LABEL(0x30)
    ASMC(GradoCh12_CheckKnollRetired)
    BNE(0x31, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH12_OPEN_01_TALK) TEXTEND REMA
LABEL(0x31)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH12_JOIN_MAGES) TEXTEND REMA
    MUSC(SONG_LYON_ORGAN_ARRANGEMENT)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_UI_NOTICE_CH12_JOIN_MAGES) TEXTEND REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh12_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh12_Turn3[] = {
    ASMC(GradoCh12_SummonT3)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH12_SUMMON_WAVE) TEXTEND REMA
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh12_Turn6[] = {
    ASMC(GradoCh12_SummonT6)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh12_ChestWhip[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH12_CHEST_WHIP) TEXTEND REMA
    ASMC(GradoCh12_OpenChestWhip)
    SVAL(EVT_SLOT_3, ITEM_ELYSIANWHIP)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh12_ChestSeal[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH12_CHEST_SEAL) TEXTEND REMA
    ASMC(GradoCh12_OpenChestSeal)
    SVAL(EVT_SLOT_3, ITEM_MASTERSEAL)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh12_ChestGold[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH12_CHEST_GOLD) TEXTEND REMA
    ASMC(GradoCh12_ClaimChestGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh12_Ending[] = {
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_STONE_CHAMBER)
    FADU(16)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH12_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh12_RecordClearForEvent)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x1)
    MNC2(CHAPTER_E_14)
    ENDA
};

static CONST_DATA EventListScr sGradoCh12TurnEvents[] = {
    TURN(0, EventScr_GradoCh12_Turn3, 3, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh12_Turn6, 6, 0, FACTION_RED)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh12Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh12LocationEvents[] = {
    LOCA(EVFLAG_TMP(24), EventScr_GradoCh12_ChestWhip, 2, 2, TILE_COMMAND_CHEST)
    LOCA(EVFLAG_TMP(27), EventScr_GradoCh12_ChestSeal, 21, 2, TILE_COMMAND_CHEST)
    LOCA(EVFLAG_TMP(28), EventScr_GradoCh12_ChestGold, 21, 14, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh12MiscEvents[] = {
    AFEV(EVFLAG_WIN, EventScr_GradoCh12_Ending, EVFLAG_DEFEAT_BOSS)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh12Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh12Events = {
    .turnBasedEvents = sGradoCh12TurnEvents,
    .characterBasedEvents = sGradoCh12Empty,
    .locationBasedEvents = sGradoCh12LocationEvents,
    .miscBasedEvents = sGradoCh12MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh12Empty,
    .specialEventsWhenDestSelected = sGradoCh12Empty,
    .specialEventsAfterUnitMoved = sGradoCh12Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh12Traps,
    .extraTrapsInHard = sGradoCh12Traps,
    .playerUnitsInNormal = sGradoCh12DeploySlots,
    .playerUnitsInHard = sGradoCh12DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh12_Opening,
    .endingSceneEvents = EventScr_GradoCh12_Ending,
};
