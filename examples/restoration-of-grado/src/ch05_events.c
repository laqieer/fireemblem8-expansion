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

static int GradoCh05_IsEasyMode(void)
{
    return (!(gPlaySt.chapterStateBits & PLAY_FLAG_HARD) && gPlaySt.config.controller == 0) ? 1 : 0;
}

static int GradoCh05_IsHardMode(void)
{
    return (gPlaySt.chapterStateBits & PLAY_FLAG_HARD) ? 1 : 0;
}

/* Shared difficulty-aware enemy loader for M3 initial squads and reinforcements:
 * snapshots occupied red slots first so existing enemies are never double-scaled. */
void GradoM3_LoadEnemyUnits(const struct UnitDefinition * defs, u8 chapterIndex)
{
    u8 occupied[FACTION_PURPLE - (FACTION_RED + 1)];
    const struct ROMChapterData * ch;
    int delta = 0;
    int i;

    if (defs == NULL)
        return;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        occupied[i - (FACTION_RED + 1)] = (u != NULL && UNIT_IS_VALID(u)) ? 1 : 0;
    }

    Grado_LoadUnitsSafe(defs);

    ch = GetROMChapterStruct(chapterIndex);
    if (ch == NULL)
        return;

    if (!(gPlaySt.chapterStateBits & PLAY_FLAG_HARD) && gPlaySt.config.controller == 0)
        delta = -(int)ch->easyModeLevelMalus;
    else if (gPlaySt.chapterStateBits & PLAY_FLAG_HARD)
        delta = (int)ch->difficultModeLevelBonus;
    else
        delta = -(int)ch->normalModeLevelMalus;

    if (delta == 0)
        return;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u;

        if (occupied[i - (FACTION_RED + 1)])
            continue;
        u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD))
            UnitApplyBonusLevels(u, delta);
    }
}

/* Full 9-slot walkable deployment table for CH-05 prep screen (West Archive Wing). */
static const struct UnitDefinition sGradoCh05PlayerDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 2, .yPosition = 5, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 2, .yPosition = 6, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 1, .yPosition = 5, .items = { ITEM_LANCE_STEEL, ITEM_AXE_STEEL } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 1, .yPosition = 6, .items = { ITEM_STAFF_HEAL } },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 3, .yPosition = 5, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_REVA,    .classIndex = CLASS_ARCHER_F,     .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 3, .yPosition = 6, .items = { ITEM_BOW_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_ODO,     .classIndex = CLASS_ARMOR_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 6, .xPosition = 2, .yPosition = 7, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_PERRIN,  .classIndex = CLASS_CAVALIER,     .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 3, .yPosition = 7, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_REIN,    .classIndex = CLASS_THIEF,        .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 1, .yPosition = 7, .items = { ITEM_SWORD_IRON, ITEM_LOCKPICK } },
    { 0 },
};

static const struct UnitDefinition sGradoCh05FallbackPlayer[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 5,
        .xPosition = 2,
        .yPosition = 5,
        .items = { ITEM_LANCE_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_KNOLL,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 2,
        .yPosition = 6,
        .items = { ITEM_DARK_FLUX, ITEM_VULNERARY },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh05VeraNpc[] = {
    {
        .charIndex = GRADO_CHAR_VERA,
        .classIndex = CLASS_MAGE_F,
        .allegiance = FACTION_ID_GREEN,
        .level = 3,
        .xPosition = 5,
        .yPosition = 2,
        .items = { ITEM_ANIMA_FIRE, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh05EnemiesNormal[] = {
    {
        .charIndex = GRADO_CHAR_CH05_ARSONIST,
        .classIndex = CLASS_SOLDIER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 4,
        .yPosition = 4,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05_ARSONIST,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 8,
        .yPosition = 5,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05_ARSONIST,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 10,
        .yPosition = 6,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05_ARSONIST,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 4,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05_ARSONIST,
        .classIndex = CLASS_MAGE,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 8,
        .items = { ITEM_ANIMA_FIRE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BOSS_CH05_CORBIN,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .xPosition = 14,
        .yPosition = 5,
        .items = { ITEM_SWORD_STEEL, ITEM_SWORD_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh05ReinforceWave[] = {
    {
        .charIndex = GRADO_CHAR_CH05_ARSONIST,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 9,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05_ARSONIST,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 8,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

void GradoCh05_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh05FallbackPlayer);

    if (GetUnitFromCharId(GRADO_CHAR_VERA) == NULL)
        Grado_LoadUnitsSafe(sGradoCh05VeraNpc);

    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH05_CORBIN) == NULL)
        GradoM3_LoadEnemyUnits(sGradoCh05EnemiesNormal, GRADO_CHAPTER_CH05);

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 5;
    SetCursorMapPosition(2, 5);
}

void GradoCh05_RecruitVera(void)
{
    struct Unit * vera = GetUnitFromCharId(GRADO_CHAR_VERA);

    if (vera != NULL && UNIT_FACTION(vera) != FACTION_BLUE)
        UnitChangeFaction(vera, FACTION_BLUE);
    GradoState_WriteSymbol(GRADO_FLAG_CH05_VERA, GRADO_CHAPTER_CH05, 1);
}

void GradoCh05_VisitSteward(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH05_STEWARD, GRADO_CHAPTER_CH05, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return;

    gPlaySt.partyGoldAmount += 1000;
    GradoState_WriteSymbol(GRADO_FLAG_CH05_STEWARD, GRADO_CHAPTER_CH05, 1);
    GradoState_RecordRescue(GRADO_RESCUE_TREASURY_LOGISTICS);
}

void GradoCh05_SalvageLyonBox(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH05_LYONBOX, GRADO_CHAPTER_CH05, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return;

    GradoState_WriteSymbol(GRADO_FLAG_CH05_LYONBOX, GRADO_CHAPTER_CH05, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_OPEN, GRADO_CHAPTER_CH05, 1);
    GradoState_RecordRescue(GRADO_RESCUE_LYON_RESEARCH);
}

void GradoCh05_OpenChestElfire(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH05_ELFIRE, GRADO_CHAPTER_CH05, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return;

    GradoState_WriteSymbol(GRADO_FLAG_CH05_ELFIRE, GRADO_CHAPTER_CH05, 1);
    GradoState_RecordRescue(GRADO_RESCUE_MILITARY_ORDERS);
}

void GradoCh05_OpenChestGold(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH05_CHEST, GRADO_CHAPTER_CH05, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return;

    gPlaySt.partyGoldAmount += 1500;
    GradoState_WriteSymbol(GRADO_FLAG_CH05_CHEST, GRADO_CHAPTER_CH05, 1);
    GradoState_RecordRescue(GRADO_RESCUE_CIVILIAN_RELIEF);
}

void GradoCh05_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH05_OMEN, GRADO_CHAPTER_CH05, 1);
}

void GradoCh05_SpawnReinforceWave(int turnNumber)
{
    int flag = 0;

    if (GradoCh05_IsEasyMode())
    {
        if (turnNumber != 5)
            return;
        flag = EVFLAG_TMP(22);
    }
    else if (turnNumber == 4)
        flag = EVFLAG_TMP(22);
    else if (turnNumber == 6 && GradoCh05_IsHardMode())
        flag = EVFLAG_TMP(23);
    else
        return;

    if (CheckFlag(flag))
        return;

    GradoM3_LoadEnemyUnits(sGradoCh05ReinforceWave, GRADO_CHAPTER_CH05);
    SetFlag(flag);
    GradoState_WriteSymbol(GRADO_FLAG_CH05_RWARN, GRADO_CHAPTER_CH05, 1);
}

int GradoCh05_IsCh05xUnlocked(void)
{
    u16 open = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH05X_OPEN, GRADO_CHAPTER_CH05, &open)
        == GRADO_STATE_VALUE_VALID && open != 0)
        return 1;
    return 0;
}

void GradoCh05_RecordClear(void)
{
    struct Unit * vera = GetUnitFromCharId(GRADO_CHAR_VERA);

    /* Per DOC-CH05 §D: surviving uncontacted Vera joins automatically at chapter end. */
    if (vera != NULL && !(vera->state & US_DEAD) && UNIT_FACTION(vera) == FACTION_GREEN)
        GradoCh05_RecruitVera();

    GradoState_WriteSymbol(GRADO_FLAG_CH05_CLEAR, GRADO_CHAPTER_CH05, 1);
    if (GradoCh05_IsCh05xUnlocked())
    {
        /* Keep NODE_SERAFEW (CHAPTER_L_5 == GRADO_CHAPTER_CH05X) as the active story node. */
        gGMData.nodes[NODE_ZAHA_WOODS].state = GM_NODE_STATE_VALID;
        gGMData.nodes[NODE_SERAFEW].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
        gGMData.units[0].location = NODE_SERAFEW;
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        /* Gaiden skipped: advance directly to NODE_ADLAS_PLAINS (CHAPTER_L_6 == GRADO_CHAPTER_CH06). */
        gGMData.nodes[NODE_ZAHA_WOODS].state = GM_NODE_STATE_VALID;
        gGMData.nodes[NODE_SERAFEW].state = GM_NODE_STATE_VALID;
        gGMData.nodes[NODE_ADLAS_PLAINS].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
        gGMData.units[0].location = NODE_ADLAS_PLAINS;
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

void GradoCh05_CheckProximityOmen(void)
{
    int dx, dy;

    gEventSlots[EVT_SLOT_C] = 0;
    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE)
        return;
    if (CheckFlag(EVFLAG_TMP(16)))
        return;
    dx = gActiveUnit->xPos - 13;
    dy = gActiveUnit->yPos - 9;
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    if (dx + dy <= 1)
    {
        GradoCh05_RecordOmenFlag();
        SetFlag(EVFLAG_TMP(16));
        gEventSlots[EVT_SLOT_C] = 1;
    }
}

/* Gameplay-profile scripted-chest dispatcher overriding the weak default in native_flags.c. */
bool Grado_TryDispatchScriptedChest(s8 x, s8 y)
{
    const EventScr * scripted = NULL;
    u16 flag = 0;

    if (GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH)
        return FALSE;

    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH05)
    {
        if (x == 8 && y == 2)       { scripted = EventScr_GradoCh05_OpenLyonBox;     flag = EVFLAG_TMP(24); }
        else if (x == 13 && y == 1) { scripted = EventScr_GradoCh05_OpenChestElfire; flag = EVFLAG_TMP(25); }
        else if (x == 13 && y == 10){ scripted = EventScr_GradoCh05_OpenChestGold;   flag = EVFLAG_TMP(26); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH05X)
    {
        if (x == 3 && y == 2)       { scripted = EventScr_GradoCh05x_LetterA;        flag = EVFLAG_TMP(20); }
        else if (x == 10 && y == 9) { scripted = EventScr_GradoCh05x_OpenChest;      flag = EVFLAG_TMP(23); }
    }
    else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH08)
    {
        if (x == 16 && y == 3)      { scripted = EventScr_GradoCh08_OpenChest;       flag = EVFLAG_TMP(23); }
    }

    if (scripted == NULL)
        return FALSE;

    if (!CheckFlag(flag))
    {
        int changeId = GetMapChangeIdAt(x, y);

        SetFlag(flag);
        if (changeId >= 0)
            CallTileChangeEvent((u16)changeId);
        CallEvent((const u16 *)scripted, EV_EXEC_CUTSCENE);
    }
    return TRUE;
}

static void GradoCh05_SpawnT4(void) { GradoCh05_SpawnReinforceWave(4); }
static void GradoCh05_SpawnT5(void) { GradoCh05_SpawnReinforceWave(5); }
static void GradoCh05_SpawnT6(void) { GradoCh05_SpawnReinforceWave(6); }

static CONST_DATA EventScr EventScr_GradoCh05_Opening[] = {
    MUSC(SONG_SHADOW_OF_THE_ENEMY)
    ASMC(GradoCh05_InitOpeningState)
    FADU(16)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_OPEN_01_NARRATION)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_OPEN_01_TALK)
    TEXTEND
    REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh05_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh05_TalkVera[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_TALK_VERA)
    TEXTEND
    REMA
    ASMC(GradoCh05_RecruitVera)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh05_VisitSteward[] = {
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_VISIT_STEWARD)
    TEXTEND
    REMA
    ASMC(GradoCh05_VisitSteward)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh05_OpenLyonBox[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_LYONBOX_OPEN)
    TEXTEND
    REMA
    ASMC(GradoCh05_SalvageLyonBox)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH05X_UNLOCKED)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh05_OpenChestElfire[] = {
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_CHEST_ELFIRE)
    TEXTEND
    REMA
    ASMC(GradoCh05_OpenChestElfire)
    SVAL(EVT_SLOT_3, ITEM_ANIMA_ELFIRE)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh05_OpenChestGold[] = {
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_CHEST_GOLD)
    TEXTEND
    REMA
    ASMC(GradoCh05_OpenChestGold)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh05_Turn3Warn[] = {
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_REINFORCE_WARN)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh05_Turn4[] = { ASMC(GradoCh05_SpawnT4) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh05_Turn5[] = { ASMC(GradoCh05_SpawnT5) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh05_Turn6[] = { ASMC(GradoCh05_SpawnT6) EVBIT_T(7) ENDA };

static CONST_DATA EventScr EventScr_GradoCh05_PostAction[] = {
    ASMC(GradoCh05_CheckProximityOmen)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_OMEN_RECORD)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh05_Ending[] = {
    MUSC(SONG_VICTORY)
    ASMC(GradoCh05_RecordClear)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_END_01_UNLOCKED)
    TEXTEND
    REMA
    MNC2(GRADO_CHAPTER_CH05X)
    GOTO(0x2)
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05_END_01_LOCKED)
    TEXTEND
    REMA
    MNC2(GRADO_CHAPTER_CH06)
LABEL(0x2)
    ENDA
};

static CONST_DATA EventListScr sGradoCh05TurnEvents[] = {
    TURN(0, EventScr_GradoCh05_Turn3Warn, 3, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh05_Turn4, 4, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh05_Turn5, 5, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh05_Turn6, 6, 0, FACTION_RED)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh05CharEvents[] = {
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh05_TalkVera, 0, GRADO_CHAR_VERA)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh05Empty[] = { END_MAIN };

static CONST_DATA EventListScr sGradoCh05LocationEvents[] = {
    Seize(15, 5)
    Village(EVFLAG_TMP(21), EventScr_GradoCh05_VisitSteward, 3, 2)
    LOCA(EVFLAG_TMP(24), EventScr_GradoCh05_OpenLyonBox, 8, 2, TILE_COMMAND_CHEST)
    LOCA(EVFLAG_TMP(25), EventScr_GradoCh05_OpenChestElfire, 13, 1, TILE_COMMAND_CHEST)
    LOCA(EVFLAG_TMP(26), EventScr_GradoCh05_OpenChestGold, 13, 10, TILE_COMMAND_CHEST)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh05MiscEvents[] = {
    AFEV(0, EventScr_GradoCh05_PostAction, 0)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA u8 sGradoCh05Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh05Events = {
    .turnBasedEvents = sGradoCh05TurnEvents,
    .characterBasedEvents = sGradoCh05CharEvents,
    .locationBasedEvents = sGradoCh05LocationEvents,
    .miscBasedEvents = sGradoCh05MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh05Empty,
    .specialEventsWhenDestSelected = sGradoCh05Empty,
    .specialEventsAfterUnitMoved = sGradoCh05Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh05Traps,
    .extraTrapsInHard = sGradoCh05Traps,
    .playerUnitsInNormal = sGradoCh05PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh05PlayerDeploySlots,
    .beginningSceneEvents = EventScr_GradoCh05_Opening,
    .endingSceneEvents = EventScr_GradoCh05_Ending,
};
