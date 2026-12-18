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

static const struct UnitDefinition sGradoChFinalDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,   .classIndex = CLASS_RECRUIT,       .allegiance = FACTION_ID_BLUE, .level = 20, .xPosition = 9,  .yPosition = 12 },
    { .charIndex = GRADO_CHAR_DUESSEL,  .classIndex = CLASS_GREAT_KNIGHT,  .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 10, .yPosition = 12 },
    { .charIndex = GRADO_CHAR_KNOLL,    .classIndex = CLASS_SHAMAN,        .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 8,  .yPosition = 12 },
    { .charIndex = GRADO_CHAR_CORMAG,   .classIndex = CLASS_WYVERN_RIDER,  .allegiance = FACTION_ID_BLUE, .level = 20, .xPosition = 11, .yPosition = 12 },
    { .charIndex = GRADO_CHAR_NATASHA,  .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 9,  .yPosition = 13 },
    { .charIndex = GRADO_CHAR_TANA,     .classIndex = CLASS_FALCON_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 10, .yPosition = 13 },
    { .charIndex = GRADO_CHAR_LARACHEL, .classIndex = CLASS_VALKYRIE,      .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 8,  .yPosition = 13 },
    { .charIndex = GRADO_CHAR_DOZLA,    .classIndex = CLASS_BERSERKER,     .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 11, .yPosition = 13 },
    { 0 },
};

static const struct UnitDefinition sGradoChFinalFallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 20, .xPosition = 9, .yPosition = 12, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
    { 0 },
};

/* Allied Rausten medical NPC squad (cancelled when STATE-RAUSTEN-MED == REFUSE). */
static const struct UnitDefinition sGradoChFinalMedNpc[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_MED_NPC, .classIndex = CLASS_BISHOP, .allegiance = FACTION_ID_GREEN, .level = 10, .xPosition = 7, .yPosition = 11, .items = { ITEM_STAFF_PHYSIC, ITEM_STAFF_RESTORE }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoChFinalEnemies[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_DRACO_ZOMBIE, .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 6,  .yPosition = 5, .items = { ITEM_MONSTER_WRETCHAIR }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_CYCLOPS,      .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 13, .yPosition = 5, .items = { ITEM_AXE_SILVER },        .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_DREAM,       .classIndex = CLASS_NECROMANCER,  .allegiance = FACTION_ID_RED, .level = 20, .xPosition = 10, .yPosition = 2, .itemDrop = TRUE, .items = { ITEM_DARK_NAGLFAR, ITEM_DARK_NOSFERATU }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

/* Individual named-flag consequence waves (FEAT-DREAM-READ, NOT an aggregate score!): */
static const struct UnitDefinition sGradoChFinalWitnessWave[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_GORGON,  .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 5,  .yPosition = 5, .items = { ITEM_MONSTER_SHADOWSHT }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};
static const struct UnitDefinition sGradoChFinalAbandonWave[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_WIGHT,   .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 14, .yPosition = 5, .items = { ITEM_LANCE_SILVER },      .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};
static const struct UnitDefinition sGradoChFinalDataNode[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_MOGALL,  .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 10, .yPosition = 4, .items = { ITEM_MONSTER_CRIMSNEYE },.ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};
static const struct UnitDefinition sGradoChFinalMartyrWave[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_PALADIN, .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 14, .yPosition = 9, .items = { ITEM_LANCE_SPEAR },       .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

/* Authorized DOC-CH-FINAL baseline for BOSS-DREAM: HP 72, Pow 24, Skl 20, Spd 18, Lck 0, Def 22, Res 22. */
void GradoChFinal_InitOpeningState(void)
{
    u16 med = 0, truth = 0, ration = 0, data = 0, rod = 0;
    struct Unit * dream;

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoChFinalFallbackPlayer);

    /* STATE-RAUSTEN-MED == REFUSE cancels allied medical NPC support! */
    GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CHFINAL, &med);
    if (med != GRADO_RAUSTEN_MED_REFUSE && GetUnitFromCharId(GRADO_CHAR_CHFINAL_MED_NPC) == NULL)
        Grado_LoadUnitsSafe(sGradoChFinalMedNpc);

    if (GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoChFinalEnemies, GRADO_CHAPTER_CHFINAL);
        dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
        if (dream != NULL)
        {
            dream->maxHP = 72; dream->curHP = 72;
            dream->pow = 24;   dream->skl = 20;
            dream->spd = 18;   dream->lck = 0;
            dream->def = 22;   dream->res = 22;
        }
        /* FEAT-DREAM-READ: each named individual flag spawns its exact concrete counterpart! */
        if (GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CHFINAL, &truth) == GRADO_STATE_VALUE_VALID
            && truth == GRADO_TRUTH_SEALED)
        {
            GradoM4_LoadEnemyUnits(sGradoChFinalWitnessWave, GRADO_CHAPTER_CHFINAL);
            GradoState_WriteSymbol(GRADO_FLAG_FINAL_WITNESS, GRADO_CHAPTER_CHFINAL, 1);
        }
        if (GradoState_ReadSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CHFINAL, &ration) == GRADO_STATE_VALUE_VALID
            && ration == GRADO_RATION_CAPITAL)
        {
            GradoM4_LoadEnemyUnits(sGradoChFinalAbandonWave, GRADO_CHAPTER_CHFINAL);
            GradoState_WriteSymbol(GRADO_FLAG_FINAL_ABANDON, GRADO_CHAPTER_CHFINAL, 1);
        }
        if (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CHFINAL, &data) == GRADO_STATE_VALUE_VALID
            && data == GRADO_RAUSTEN_DATA_RETAIN)
        {
            GradoM4_LoadEnemyUnits(sGradoChFinalDataNode, GRADO_CHAPTER_CHFINAL);
            GradoState_WriteSymbol(GRADO_FLAG_FINAL_DATA, GRADO_CHAPTER_CHFINAL, 1);
        }
        if (GradoState_ReadSymbol(GRADO_STATE_RODERICH, GRADO_CHAPTER_CHFINAL, &rod) == GRADO_STATE_VALUE_VALID
            && rod == GRADO_RODERICH_KILLED)
        {
            GradoM4_LoadEnemyUnits(sGradoChFinalMartyrWave, GRADO_CHAPTER_CHFINAL);
            GradoState_WriteSymbol(GRADO_FLAG_FINAL_MARTYR, GRADO_CHAPTER_CHFINAL, 1);
        }
    }

    gPlaySt.xCursor = 9;
    gPlaySt.yCursor = 12;
    SetCursorMapPosition(9, 12);
}

/* REQ-STATE-SAFE: detect unset STATE-DIRECTION before ending so missing direction triggers explicit prompt! */
void GradoChFinal_CheckDirectionSet(void)
{
    u16 dir = GRADO_DIR_UNSET;
    if (GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &dir) == GRADO_STATE_VALUE_VALID
        && dir >= GRADO_DIR_CENTRAL && dir <= GRADO_DIR_RECKONING)
        gEventSlots[EVT_SLOT_C] = dir;
    else
        gEventSlots[EVT_SLOT_C] = 0;
}

/* Seal (NOT purify/absolve!) the Dream of Empire and project GRADO_FLAG_FINAL_ENDING == STATE-DIRECTION. */
void GradoChFinal_RecordSealAndEnding(void)
{
    u16 dir = GRADO_DIR_UNSET, ending = 0, cleared = 0;
    struct Unit * dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);

    if (dream == NULL || (dream->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_FINAL_ELITE, GRADO_CHAPTER_CHFINAL, 1);

    if (GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &dir) != GRADO_STATE_VALUE_VALID
        || dir < GRADO_DIR_CENTRAL || dir > GRADO_DIR_RECKONING)
    {
        GradoCh18_ApplyDirectionChoice(GRADO_DIR_AUTONOMY);
        dir = GRADO_DIR_AUTONOMY;
    }

    GradoState_WriteSymbol(GRADO_FLAG_FINAL_SEALED, GRADO_CHAPTER_CHFINAL, 1);
    GradoState_WriteSymbol(GRADO_FLAG_FINAL_NAME, GRADO_CHAPTER_CHFINAL, 1);
    if (GradoState_ReadSymbol(GRADO_FLAG_FINAL_CLEAR, GRADO_CHAPTER_CHFINAL, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
        GradoState_WriteSymbol(GRADO_FLAG_FINAL_CLEAR, GRADO_CHAPTER_CHFINAL, 1);

    GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &ending);
    gEventSlots[EVT_SLOT_C] = (ending != 0) ? ending : dir;
}

static CONST_DATA EventScr EventScr_GradoChFinal_Opening[] = {
    MUSC(SONG_RETURN_OF_THE_DEMON_KING)
    ASMC(GradoChFinal_InitOpeningState)
    FADU(16)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_OPEN_01_TALK) TEXTEND REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoChFinal_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoChFinal_Ending[] = {
    MUSC(SONG_VICTORY)
    ASMC(GradoChFinal_CheckDirectionSet)
    BNE(0x10, EVT_SLOT_C, EVT_SLOT_0)
    /* REQ-STATE-SAFE fallback: if STATE-DIRECTION was unset, prompt all 4 directions explicitly! */
    CALL(EventScr_GradoCh18_FourWayPrompt)
LABEL(0x10)
    ASMC(GradoChFinal_RecordSealAndEnding)
    SVAL(EVT_SLOT_1, GRADO_DIR_CENTRAL)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_END_CENTRAL) TEXTEND REMA
    GOTO(0x4)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_DIR_AUTONOMY)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_END_AUTONOMY) TEXTEND REMA
    GOTO(0x4)
LABEL(0x2)
    SVAL(EVT_SLOT_1, GRADO_DIR_FOREIGN)
    BNE(0x3, EVT_SLOT_C, EVT_SLOT_1)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_END_FOREIGN) TEXTEND REMA
    GOTO(0x4)
LABEL(0x3)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_END_RECKONING) TEXTEND REMA
LABEL(0x4)
    MNC4
    ENDA
};

static CONST_DATA EventListScr sGradoChFinalEmpty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoChFinalMiscEvents[] = {
    AFEV(EVFLAG_WIN, EventScr_GradoChFinal_Ending, EVFLAG_DEFEAT_BOSS)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoChFinalTraps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoChFinalEvents = {
    .turnBasedEvents = sGradoChFinalEmpty,
    .characterBasedEvents = sGradoChFinalEmpty,
    .locationBasedEvents = sGradoChFinalEmpty,
    .miscBasedEvents = sGradoChFinalMiscEvents,
    .specialEventsWhenUnitSelected = sGradoChFinalEmpty,
    .specialEventsWhenDestSelected = sGradoChFinalEmpty,
    .specialEventsAfterUnitMoved = sGradoChFinalEmpty,
    .tutorialEvents = NULL,
    .traps = sGradoChFinalTraps,
    .extraTrapsInHard = sGradoChFinalTraps,
    .playerUnitsInNormal = sGradoChFinalDeploySlots,
    .playerUnitsInHard = sGradoChFinalDeploySlots,
    .beginningSceneEvents = EventScr_GradoChFinal_Opening,
    .endingSceneEvents = EventScr_GradoChFinal_Ending,
};
