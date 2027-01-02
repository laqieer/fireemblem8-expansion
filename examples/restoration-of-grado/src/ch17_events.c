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
#include "../include/grado_visuals.h"

static const struct UnitDefinition sGradoCh17DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,   .classIndex = CLASS_RECRUIT,       .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 12,  .yPosition = 15 },
    { .charIndex = GRADO_CHAR_DUESSEL,  .classIndex = CLASS_GREAT_KNIGHT,  .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 13, .yPosition = 15 },
    { .charIndex = GRADO_CHAR_CORMAG,   .classIndex = CLASS_WYVERN_RIDER,  .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 8,  .yPosition = 15 },
    { .charIndex = GRADO_CHAR_KNOLL,    .classIndex = CLASS_SHAMAN,        .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 14, .yPosition = 15 },
    { .charIndex = GRADO_CHAR_NATASHA,  .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 12,  .yPosition = 16 },
    { .charIndex = GRADO_CHAR_TANA,     .classIndex = CLASS_FALCON_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 13, .yPosition = 16 },
    { .charIndex = GRADO_CHAR_LARACHEL, .classIndex = CLASS_VALKYRIE,      .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 8,  .yPosition = 16 },
    { .charIndex = GRADO_CHAR_DOZLA,    .classIndex = CLASS_BERSERKER,     .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 14, .yPosition = 16 },
    { .charIndex = GRADO_CHAR_SALEH,    .classIndex = CLASS_SAGE,          .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 12,  .yPosition = 14 },
    { .charIndex = GRADO_CHAR_GERIK,    .classIndex = CLASS_MERCENARY,     .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 7,  .yPosition = 15 },
    { .charIndex = GRADO_CHAR_ELNA,     .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 8,  .yPosition = 14 },
    { 0 },
};

static const struct UnitDefinition sGradoCh17FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 12,  .yPosition = 15, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 13, .yPosition = 15, .items = { ITEM_AXE_SILVER, ITEM_LANCE_SILVER } },
    { 0 },
};

/* Five fallen Imperial Generals' distorted phantoms + Roderich Lv12 (retreats wounded to CH-18) + Shrine Shades. */
static const struct UnitDefinition sGradoCh17Enemies[] = {
    { .charIndex = GRADO_CHAR_PHANTOM_VALTER,   .classIndex = CLASS_WYVERN_KNIGHT,  .allegiance = FACTION_ID_RED, .level = 13, .xPosition = 21, .yPosition = 7, .items = { ITEM_LANCE_KILLER }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_PHANTOM_SELENA,   .classIndex = CLASS_MAGE_KNIGHT_F,  .allegiance = FACTION_ID_RED, .level = 13, .xPosition = 22, .yPosition = 4, .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_PHANTOM_CAELLACH, .classIndex = CLASS_HERO,           .allegiance = FACTION_ID_RED, .level = 13, .xPosition = 4,  .yPosition = 8, .items = { ITEM_AXE_SILVER },   .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_PHANTOM_RIEV,     .classIndex = CLASS_BISHOP,         .allegiance = FACTION_ID_RED, .level = 13, .xPosition = 21, .yPosition = 8, .items = { ITEM_LIGHT_AURA },   .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_PHANTOM_GLEN,     .classIndex = CLASS_WYVERN_LORD,    .allegiance = FACTION_ID_RED, .level = 14, .xPosition = 13, .yPosition = 4, .items = { ITEM_LANCE_SILVER }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_RODERICH,         .classIndex = CLASS_GENERAL,        .allegiance = FACTION_ID_RED, .level = 12, .xPosition = 12, .yPosition = 3, .items = { ITEM_LANCE_SPEAR },  .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_BONEWALKER,     .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 2,  .yPosition = 4, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_BONEWALKER_BOW, .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 3,  .yPosition = 3, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 23, .yPosition = 2, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_PHANTOM,        .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 5,  .yPosition = 4, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_PHANTOM,        .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 19, .yPosition = 3, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 7,  .yPosition = 3, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_WIGHT_BOW,      .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 17, .yPosition = 3, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh17HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_ARCH_MOGALL,    .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 10, .yPosition = 3, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO,       .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 15, .yPosition = 3, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

void GradoCh17_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh17FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_PHANTOM_GLEN) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh17Enemies, GRADO_CHAPTER_CH17);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh17HardExtra, GRADO_CHAPTER_CH17);
    }

    gPlaySt.xCursor = 12;
    gPlaySt.yCursor = 15;
    SetCursorMapPosition(12, 15);
    Grado_RefreshMapUnits();
}

/* Reading the prayer stele visibly unlocks optional gaiden CH-18X (GRADO_FLAG_CH18X_OPEN=1). */
void GradoCh17_ReadPrayerStele(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH17, 1);
}

void GradoCh17_OpenChestGarm(void)     { GradoState_WriteSymbol(GRADO_FLAG_CH17_GARM, GRADO_CHAPTER_CH17, 1); }
void GradoCh17_OpenChestGleipnir(void) { GradoState_WriteSymbol(GRADO_FLAG_CH17_GLEIPNIR, GRADO_CHAPTER_CH17, 1); }
static int GradoCh17_ClaimChestRelicGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH17_CHEST, GRADO_CHAPTER_CH17, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH17_CHEST, GRADO_CHAPTER_CH17, 1);
    return 3000;
}

static void GradoCh17_ClaimChestRelicGold(void)
{
    int gold = GradoCh17_ClaimChestRelicGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh17_OpenChestRelic(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh17_ClaimChestRelicGoldCore();
}

/* Deferred post-combat Roderich withdrawal (keeps pClassData valid through BattleApplyGameStateUpdates). */
void GradoCh17_MarkRoderichWithdraw(void)
{
    SetFlag(EVFLAG_TMP(19));
    GradoState_WriteSymbol(GRADO_FLAG_CH17_RODERICH_RELICS, GRADO_CHAPTER_CH17, 1);
}

void GradoCh17_WithdrawRoderich(void)
{
    struct Unit * r = GetUnitFromCharId(GRADO_CHAR_RODERICH);
    if (r != NULL && !BattleEventEngineExists())
    {
        ClearUnit(r);
        Grado_RefreshMapUnits();
    }
    SetFlag(EVFLAG_TMP(19));
    GradoState_WriteSymbol(GRADO_FLAG_CH17_RODERICH_RELICS, GRADO_CHAPTER_CH17, 1);
}

/* Sets EVT_SLOT_C = 1 when all five fallen-general phantoms are dead/absent and CH-17 has not yet cleared. */
void GradoCh17_AreAllPhantomsDefeated(void)
{
    static const u8 kPhantoms[5] = {
        GRADO_CHAR_PHANTOM_VALTER,
        GRADO_CHAR_PHANTOM_SELENA,
        GRADO_CHAR_PHANTOM_CAELLACH,
        GRADO_CHAR_PHANTOM_RIEV,
        GRADO_CHAR_PHANTOM_GLEN,
    };
    u16 cleared = 0;
    int i;

    if (CheckFlag(EVFLAG_WIN))
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }
    if (GradoState_ReadSymbol(GRADO_FLAG_CH17_CLEAR, GRADO_CHAPTER_CH17, &cleared) == GRADO_STATE_VALUE_VALID
        && cleared != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    for (i = 0; i < 5; i++)
    {
        struct Unit * u = GetUnitFromCharId(kPhantoms[i]);
        if (u != NULL && (u->state & US_DEAD) == 0)
        {
            gEventSlots[EVT_SLOT_C] = 0;
            return;
        }
    }

    gEventSlots[EVT_SLOT_C] = 1;
}

void GradoCh17_RecordClear(void)
{
    u16 cleared = 0, duesRet = 0, cormRet = 0;
    struct Unit * u;

    if (!CheckFlag(EVFLAG_TMP(19)))
        GradoCh17_WithdrawRoderich();

    u = GetUnitFromCharId(GRADO_CHAR_PHANTOM_VALTER);   if (u == NULL || (u->state & US_DEAD)) GradoState_WriteSymbol(GRADO_FLAG_CH17_PHANTOM_VALTER, GRADO_CHAPTER_CH17, 1);
    u = GetUnitFromCharId(GRADO_CHAR_PHANTOM_SELENA);   if (u == NULL || (u->state & US_DEAD)) GradoState_WriteSymbol(GRADO_FLAG_CH17_PHANTOM_SELENA, GRADO_CHAPTER_CH17, 1);
    u = GetUnitFromCharId(GRADO_CHAR_PHANTOM_CAELLACH); if (u == NULL || (u->state & US_DEAD)) GradoState_WriteSymbol(GRADO_FLAG_CH17_PHANTOM_CAELLACH, GRADO_CHAPTER_CH17, 1);
    u = GetUnitFromCharId(GRADO_CHAR_PHANTOM_RIEV);     if (u == NULL || (u->state & US_DEAD)) GradoState_WriteSymbol(GRADO_FLAG_CH17_PHANTOM_RIEV, GRADO_CHAPTER_CH17, 1);
    u = GetUnitFromCharId(GRADO_CHAR_PHANTOM_GLEN);     if (u == NULL || (u->state & US_DEAD)) GradoState_WriteSymbol(GRADO_FLAG_CH17_PHANTOM_GLEN, GRADO_CHAPTER_CH17, 1);

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, GRADO_CHAPTER_CH17, &duesRet);
    if (duesRet == 0)
        GradoState_WriteSymbol(GRADO_FLAG_CH17_DUESSEL_STAND, GRADO_CHAPTER_CH17, 1);
    GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH17, &cormRet);
    if (cormRet == 0)
        GradoState_WriteSymbol(GRADO_FLAG_CH17_CORMAG_GLEN, GRADO_CHAPTER_CH17, 1);

    if (GradoState_ReadSymbol(GRADO_FLAG_CH17_CLEAR, GRADO_CHAPTER_CH17, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
        GradoState_WriteSymbol(GRADO_FLAG_CH17_CLEAR, GRADO_CHAPTER_CH17, 1);
    SetFlag(EVFLAG_WIN);
}

static CONST_DATA EventScr EventScr_GradoCh17_Opening[] = {
    MUSC(SONG_LEGACY)
    ASMC(GradoCh17_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_IMPERIAL_TOMB)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH17_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH17_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh17_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh17_PrayerStele[] = {
    ASMC(GradoCh17_ReadPrayerStele)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH17_PRAYER_STELE) TEXTEND REMA
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh17_ChestGarm[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH17_CHEST_GARM) TEXTEND REMA
    ASMC(GradoCh17_OpenChestGarm)
    SVAL(EVT_SLOT_3, ITEM_AXE_GARM)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh17_ChestGleipnir[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH17_CHEST_GLEIPNIR) TEXTEND REMA
    ASMC(GradoCh17_OpenChestGleipnir)
    SVAL(EVT_SLOT_3, ITEM_DARK_GLEIPNIR)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh17_ChestRelic[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH17_CHEST_RELIC) TEXTEND REMA
    ASMC(GradoCh17_ClaimChestRelicGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    SVAL(EVT_SLOT_3, ITEM_MASTERSEAL)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh17_RoderichWithdraw[] = {
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH17_RODERICH_WITHDRAW) TEXTEND REMA
    ASMC(GradoCh17_MarkRoderichWithdraw)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh17_CleanupRoderich[] = {
    ASMC(GradoCh17_WithdrawRoderich)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh17_Ending[] = {
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_IMPERIAL_TOMB)
    FADU(16)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH17_DUESSEL_STAND) TEXTEND REMA
    ASMC(GradoCh17_RecordClear)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH17_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    MNC2(GRADO_CHAPTER_CH18)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh17_CheckPhantomsDefeated[] = {
    ASMC(GradoCh17_AreAllPhantomsDefeated)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh17_Ending)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventListScr sGradoCh17Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh17LocationEvents[] = {
    Village(EVFLAG_TMP(20), EventScr_GradoCh17_PrayerStele, 13, 2)
    LOCA(EVFLAG_TMP(21), EventScr_GradoCh17_ChestGarm,     3,  2, TILE_COMMAND_CHEST)
    LOCA(EVFLAG_TMP(22), EventScr_GradoCh17_ChestGleipnir, 22, 2, TILE_COMMAND_CHEST)
    LOCA(EVFLAG_TMP(23), EventScr_GradoCh17_ChestRelic,    22, 15, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh17MiscEvents[] = {
    AFEV(EVFLAG_TMP(27), EventScr_GradoCh17_CleanupRoderich, EVFLAG_TMP(19))
    DefeatAll(EventScr_GradoCh17_Ending)
    AFEV(0, EventScr_GradoCh17_CheckPhantomsDefeated, 0)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh17Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh17Events = {
    .turnBasedEvents = sGradoCh17Empty,
    .characterBasedEvents = sGradoCh17Empty,
    .locationBasedEvents = sGradoCh17LocationEvents,
    .miscBasedEvents = sGradoCh17MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh17Empty,
    .specialEventsWhenDestSelected = sGradoCh17Empty,
    .specialEventsAfterUnitMoved = sGradoCh17Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh17Traps,
    .extraTrapsInHard = sGradoCh17Traps,
    .playerUnitsInNormal = sGradoCh17DeploySlots,
    .playerUnitsInHard = sGradoCh17DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh17_Opening,
    .endingSceneEvents = EventScr_GradoCh17_Ending,
};
