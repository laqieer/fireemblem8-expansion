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

static const struct UnitDefinition sGradoChFinalDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,   .classIndex = CLASS_RECRUIT,       .allegiance = FACTION_ID_BLUE, .level = 20, .xPosition = 13,  .yPosition = 17 },
    { .charIndex = GRADO_CHAR_DUESSEL,  .classIndex = CLASS_GREAT_KNIGHT,  .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 14, .yPosition = 17 },
    { .charIndex = GRADO_CHAR_KNOLL,    .classIndex = CLASS_SHAMAN,        .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 12,  .yPosition = 17 },
    { .charIndex = GRADO_CHAR_CORMAG,   .classIndex = CLASS_WYVERN_RIDER,  .allegiance = FACTION_ID_BLUE, .level = 20, .xPosition = 15, .yPosition = 17 },
    { .charIndex = GRADO_CHAR_NATASHA,  .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 13,  .yPosition = 18 },
    { .charIndex = GRADO_CHAR_TANA,     .classIndex = CLASS_FALCON_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 14, .yPosition = 18 },
    { .charIndex = GRADO_CHAR_LARACHEL, .classIndex = CLASS_VALKYRIE,      .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 12,  .yPosition = 18 },
    { .charIndex = GRADO_CHAR_DOZLA,    .classIndex = CLASS_BERSERKER,     .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 15, .yPosition = 18 },
    { .charIndex = GRADO_CHAR_SALEH,    .classIndex = CLASS_SAGE,          .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 13,  .yPosition = 16 },
    { .charIndex = GRADO_CHAR_GERIK,    .classIndex = CLASS_MERCENARY,     .allegiance = FACTION_ID_BLUE, .level = 20, .xPosition = 11,  .yPosition = 17 },
    { .charIndex = GRADO_CHAR_ELNA,     .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 12,  .yPosition = 16 },
    { .charIndex = GRADO_CHAR_ARTUR,    .classIndex = CLASS_MONK,          .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 14, .yPosition = 16 },
    { 0 },
};

static const struct UnitDefinition sGradoChFinalFallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 20, .xPosition = 13, .yPosition = 17, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
    { 0 },
};

/* Allied Rausten medical NPC squad (cancelled when STATE-RAUSTEN-MED == REFUSE). */
static const struct UnitDefinition sGradoChFinalMedNpc[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_MED_NPC, .classIndex = CLASS_BISHOP, .allegiance = FACTION_ID_GREEN, .level = 10, .xPosition = 11, .yPosition = 16, .items = { ITEM_STAFF_PHYSIC, ITEM_STAFF_RESTORE }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoChFinalEnemies[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_DRACO_ZOMBIE,   .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 4,  .yPosition = 4,  .items = { ITEM_MONSTER_WRETCHAIR }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_CYCLOPS,        .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 17, .yPosition = 5,  .items = { ITEM_AXE_SILVER },        .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_DREAM,       .classIndex = CLASS_NECROMANCER,    .allegiance = FACTION_ID_RED, .level = 20, .xPosition = 14, .yPosition = 2, .itemDrop = TRUE, .items = { ITEM_DARK_NAGLFAR, ITEM_DARK_NOSFERATU }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_BONEWALKER,     .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 8,  .yPosition = 10, .items = { ITEM_SWORD_STEEL },       .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_BONEWALKER_BOW, .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 18, .yPosition = 10, .items = { ITEM_BOW_STEEL },         .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 6,  .yPosition = 8,  .items = { ITEM_MONSTER_EVILEYE },   .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_TARVOS,         .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 20, .yPosition = 8,  .items = { ITEM_AXE_STEEL },         .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 7,  .autolevel = TRUE, .xPosition = 8,  .yPosition = 6,  .items = { ITEM_LANCE_STEEL },       .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_WIGHT_BOW,      .allegiance = FACTION_ID_RED, .level = 7,  .autolevel = TRUE, .xPosition = 18, .yPosition = 6,  .items = { ITEM_BOW_STEEL },         .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_ELDER_BAEL,     .allegiance = FACTION_ID_RED, .level = 7,  .autolevel = TRUE, .xPosition = 3,  .yPosition = 7,  .items = { ITEM_MONSTER_LTHLTALON }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_MAELDUIN,       .allegiance = FACTION_ID_RED, .level = 7,  .autolevel = TRUE, .xPosition = 22, .yPosition = 7,  .items = { ITEM_AXE_SILVER },        .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_ARCH_MOGALL,    .allegiance = FACTION_ID_RED, .level = 8,  .autolevel = TRUE, .xPosition = 3,  .yPosition = 4,  .items = { ITEM_MONSTER_EVILEYE },   .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_DEATHGOYLE,     .allegiance = FACTION_ID_RED, .level = 8,  .autolevel = TRUE, .xPosition = 23, .yPosition = 5,  .items = { ITEM_LANCE_STEEL },       .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoChFinalHardExtra[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 9,  .autolevel = TRUE, .xPosition = 12, .yPosition = 3,  .items = { ITEM_SWORD_SILVER },      .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_GORGON,         .allegiance = FACTION_ID_RED, .level = 8,  .autolevel = TRUE, .xPosition = 16, .yPosition = 3,  .items = { ITEM_MONSTER_DEMONSURG }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

/* Individual named-flag consequence waves (FEAT-DREAM-READ, NOT an aggregate score!): */
static const struct UnitDefinition sGradoChFinalWitnessWave[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_GORGON,  .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 4,  .yPosition = 2, .items = { ITEM_MONSTER_SHADOWSHT }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};
static const struct UnitDefinition sGradoChFinalAbandonWave[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_WIGHT,   .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 20, .yPosition = 5, .items = { ITEM_LANCE_SILVER },      .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};
static const struct UnitDefinition sGradoChFinalDataNode[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_MOGALL,  .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 14, .yPosition = 4, .items = { ITEM_MONSTER_CRIMSNEYE },.ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};
static const struct UnitDefinition sGradoChFinalMartyrWave[] = {
    { .charIndex = GRADO_CHAR_CHFINAL_ECHO_FOE, .classIndex = CLASS_DEATHGOYLE, .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 21, .yPosition = 5, .items = { ITEM_LANCE_SPEAR },       .ai = { AI_A_00, AI_B_00, 0, 0 } },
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
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoChFinalHardExtra, GRADO_CHAPTER_CHFINAL);
        dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);
        if (dream != NULL)
        {
            int easy = Grado_IsEasyMode();
            int hard = Grado_IsHardMode();
            dream->maxHP = (s8)(easy ? 66 : (hard ? 78 : 72));
            dream->curHP = dream->maxHP;
            dream->pow   = (s8)(easy ? 22 : (hard ? 26 : 24));
            dream->skl   = (s8)(easy ? 18 : (hard ? 22 : 20));
            dream->spd   = (s8)(easy ? 16 : (hard ? 20 : 18));
            dream->lck   = 0;
            dream->def   = (s8)(easy ? 20 : (hard ? 24 : 22));
            dream->res   = (s8)(easy ? 20 : (hard ? 24 : 22));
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

    gPlaySt.xCursor = 13;
    gPlaySt.yCursor = 17;
    SetCursorMapPosition(13, 17);
    Grado_RefreshMapUnits();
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

/* Seal (NOT purify/absolve!) the Dream of Empire and project GRADO_FLAG_FINAL_ENDING == STATE-DIRECTION.
 * REQ-STATE-SAFE / DEC-023: NEVER silently default an unset/invalid STATE-DIRECTION to AUTONOMY! */
void GradoChFinal_RecordSealAndEnding(void)
{
    u16 dir = GRADO_DIR_UNSET, ending = 0, cleared = 0;
    struct Unit * dream = GetUnitFromCharId(GRADO_CHAR_BOSS_DREAM);

    if (dream == NULL || (dream->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_FINAL_ELITE, GRADO_CHAPTER_CHFINAL, 1);

    if (GradoState_ReadSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, &dir) != GRADO_STATE_VALUE_VALID
        || dir < GRADO_DIR_CENTRAL || dir > GRADO_DIR_RECKONING)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    GradoState_WriteSymbol(GRADO_FLAG_FINAL_SEALED, GRADO_CHAPTER_CHFINAL, 1);
    GradoState_WriteSymbol(GRADO_FLAG_FINAL_NAME, GRADO_CHAPTER_CHFINAL, 1);
    if (GradoState_ReadSymbol(GRADO_FLAG_FINAL_CLEAR, GRADO_CHAPTER_CHFINAL, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
        GradoState_WriteSymbol(GRADO_FLAG_FINAL_CLEAR, GRADO_CHAPTER_CHFINAL, 1);

    if (GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &ending) != GRADO_STATE_VALUE_VALID
        || ending != dir)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }
    gEventSlots[EVT_SLOT_C] = ending;
}

static void GradoChFinal_ReadSymbolSlotC(enum GradoStateSymbol sym)
{
    u16 val = 0;
    if (GradoState_ReadSymbol(sym, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID)
        gEventSlots[EVT_SLOT_C] = val;
    else
        gEventSlots[EVT_SLOT_C] = 0;
}

void GradoChFinal_ReadTransition(void)
{
    u16 val = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH18_TRANSITION_SMOOTH, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val != 0)
        gEventSlots[EVT_SLOT_C] = 1;
    else if (GradoState_ReadSymbol(GRADO_FLAG_CH18_TRANSITION_MIXED, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val != 0)
        gEventSlots[EVT_SLOT_C] = 2;
    else if (GradoState_ReadSymbol(GRADO_FLAG_CH18_TRANSITION_CONFLICT, GRADO_CHAPTER_CHFINAL, &val) == GRADO_STATE_VALUE_VALID && val != 0)
        gEventSlots[EVT_SLOT_C] = 3;
    else
        gEventSlots[EVT_SLOT_C] = 0;
}

void GradoChFinal_ReadLegitimacy(void)     { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_LEGITIMACY); }
void GradoChFinal_ReadRenais(void)         { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RENAIS); }
void GradoChFinal_ReadWyvern(void)         { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_WYVERN); }
void GradoChFinal_ReadSaltroad(void)       { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_SALTROAD); }
void GradoChFinal_ReadTruth(void)          { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_TRUTH); }
void GradoChFinal_ReadRation(void)         { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RATION); }
void GradoChFinal_ReadVillage(void)        { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_VILLAGE); }
void GradoChFinal_ReadRaustenMed(void)     { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RAUSTEN_MED); }
void GradoChFinal_ReadRaustenData(void)    { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RAUSTEN_DATA); }
void GradoChFinal_ReadRoderich(void)       { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RODERICH); }
void GradoChFinal_ReadLund(void)           { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_LUND); }
void GradoChFinal_ReadCh18xOpen(void)      { GradoChFinal_ReadSymbolSlotC(GRADO_FLAG_CH18X_OPEN); }
void GradoChFinal_ReadRetreatDuessel(void) { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RETREAT_DUESSEL); }
void GradoChFinal_ReadRetreatKnoll(void)   { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RETREAT_KNOLL); }
void GradoChFinal_ReadRetreatCormag(void)  { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RETREAT_CORMAG); }
void GradoChFinal_ReadRetreatNatasha(void) { GradoChFinal_ReadSymbolSlotC(GRADO_STATE_RETREAT_NATASHA); }

/* Static-admission-safe EventScr macros: every TEXTSHOW uses a literal GRADO_MSG_* constant! */
#define GRADO_END_BOX(msgId) \
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(msgId) TEXTEND REMA

#define GRADO_END_3WAY(readerFn, msg1, msg2, msg3, lbl2, lbl3, lblDone) \
    ASMC(readerFn) \
    BEQ(lblDone, EVT_SLOT_C, EVT_SLOT_0) \
    SVAL(EVT_SLOT_1, 1) \
    BNE(lbl2, EVT_SLOT_C, EVT_SLOT_1) \
    GRADO_END_BOX(msg1) \
    GOTO(lblDone) \
LABEL(lbl2) \
    SVAL(EVT_SLOT_1, 2) \
    BNE(lbl3, EVT_SLOT_C, EVT_SLOT_1) \
    GRADO_END_BOX(msg2) \
    GOTO(lblDone) \
LABEL(lbl3) \
    SVAL(EVT_SLOT_1, 3) \
    BNE(lblDone, EVT_SLOT_C, EVT_SLOT_1) \
    GRADO_END_BOX(msg3) \
LABEL(lblDone)

#define GRADO_END_IF_SET(readerFn, msgId, lblSkip) \
    ASMC(readerFn) \
    BEQ(lblSkip, EVT_SLOT_C, EVT_SLOT_0) \
    GRADO_END_BOX(msgId) \
LABEL(lblSkip)

/* Shared post-Roderich overlays (verbatim identical across all 4 directions in en/ja/zh-Hans). */
static CONST_DATA EventScr EventScr_GradoChFinal_SharedPostRoderich[] = {
    GRADO_END_BOX(GRADO_MSG_SCN_ENDING_RODERICH_SHARED)
    GRADO_END_3WAY(
        GradoChFinal_ReadLund,
        GRADO_MSG_SCN_ENDING_LUND_EXPOSED,
        GRADO_MSG_SCN_ENDING_LUND_RESCUED,
        GRADO_MSG_SCN_ENDING_LUND_ABANDONED,
        0x01, 0x02, 0x03)
    ASMC(GradoChFinal_ReadCh18xOpen)
    BEQ(0x04, EVT_SLOT_C, EVT_SLOT_0)
    GRADO_END_BOX(GRADO_MSG_SCN_ENDING_CH18X_OPEN)
    GOTO(0x05)
LABEL(0x04)
    GRADO_END_BOX(GRADO_MSG_SCN_ENDING_CH18X_ABSENT)
LABEL(0x05)
    ENDA
};

/* Shared Knoll / Cormag retirement echoes (verbatim identical across all 4 directions). */
static CONST_DATA EventScr EventScr_GradoChFinal_SharedMidRetreats[] = {
    GRADO_END_IF_SET(GradoChFinal_ReadRetreatKnoll,  GRADO_MSG_SCN_ENDING_RETREAT_KNOLL,  0x01)
    GRADO_END_IF_SET(GradoChFinal_ReadRetreatCormag, GRADO_MSG_SCN_ENDING_RETREAT_CORMAG, 0x02)
    ENDA
};

#define GRADO_DEFINE_NATIONAL_ENDING_SCRIPT(fnName, DIR) \
static CONST_DATA EventScr fnName[] = { \
    FADI(16) \
    EvtTextStartType2 \
    BACG(GRADO_CG_DREAM_SEALED) \
    FADU(16) \
    GRADO_END_BOX(GRADO_MSG_SCN_ENDING_##DIR##_OPEN) \
    FADI(16) \
    EvtTextStartType2 \
    BACG(GRADO_CG_TITLE) \
    FADU(16) \
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_ENDING_##DIR##_TALK) TEXTEND REMA \
    GRADO_END_BOX(GRADO_MSG_SCN_ENDING_##DIR##_INTRO) \
    GRADO_END_3WAY(GradoChFinal_ReadTransition, \
        GRADO_MSG_SCN_ENDING_##DIR##_TRANSITION_SMOOTH, \
        GRADO_MSG_SCN_ENDING_##DIR##_TRANSITION_MIXED, \
        GRADO_MSG_SCN_ENDING_##DIR##_TRANSITION_CONFLICT, \
        0x01, 0x02, 0x03) \
    GRADO_END_3WAY(GradoChFinal_ReadLegitimacy, \
        GRADO_MSG_SCN_ENDING_##DIR##_LEGITIMACY_CENTRAL, \
        GRADO_MSG_SCN_ENDING_##DIR##_LEGITIMACY_COUNCIL, \
        GRADO_MSG_SCN_ENDING_##DIR##_LEGITIMACY_LOCAL, \
        0x04, 0x05, 0x06) \
    GRADO_END_3WAY(GradoChFinal_ReadRenais, \
        GRADO_MSG_SCN_ENDING_##DIR##_RENAIS_FULL, \
        GRADO_MSG_SCN_ENDING_##DIR##_RENAIS_LIMITED, \
        GRADO_MSG_SCN_ENDING_##DIR##_RENAIS_DECLINE, \
        0x07, 0x08, 0x09) \
    GRADO_END_3WAY(GradoChFinal_ReadWyvern, \
        GRADO_MSG_SCN_ENDING_##DIR##_WYVERN_SHIELD, \
        GRADO_MSG_SCN_ENDING_##DIR##_WYVERN_STATE_ARMY, \
        GRADO_MSG_SCN_ENDING_##DIR##_WYVERN_DISBAND_MIN, \
        0x0A, 0x0B, 0x0C) \
    GRADO_END_3WAY(GradoChFinal_ReadSaltroad, \
        GRADO_MSG_SCN_ENDING_##DIR##_SALTROAD_SUPPRESS, \
        GRADO_MSG_SCN_ENDING_##DIR##_SALTROAD_CONCEDE, \
        GRADO_MSG_SCN_ENDING_##DIR##_SALTROAD_AUTONOMY, \
        0x0D, 0x0E, 0x0F) \
    GRADO_END_3WAY(GradoChFinal_ReadTruth, \
        GRADO_MSG_SCN_ENDING_##DIR##_TRUTH_FULL, \
        GRADO_MSG_SCN_ENDING_##DIR##_TRUTH_LIMITED, \
        GRADO_MSG_SCN_ENDING_##DIR##_TRUTH_SEALED, \
        0x10, 0x11, 0x12) \
    GRADO_END_3WAY(GradoChFinal_ReadRation, \
        GRADO_MSG_SCN_ENDING_##DIR##_RATION_CAPITAL, \
        GRADO_MSG_SCN_ENDING_##DIR##_RATION_FRONTIER, \
        GRADO_MSG_SCN_ENDING_##DIR##_RATION_EVEN, \
        0x13, 0x14, 0x15) \
    GRADO_END_3WAY(GradoChFinal_ReadVillage, \
        GRADO_MSG_SCN_ENDING_##DIR##_VILLAGE_SELF_RULE, \
        GRADO_MSG_SCN_ENDING_##DIR##_VILLAGE_GARRISON, \
        GRADO_MSG_SCN_ENDING_##DIR##_VILLAGE_MEDIATE, \
        0x16, 0x17, 0x18) \
    GRADO_END_3WAY(GradoChFinal_ReadRaustenMed, \
        GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_MED_FULL, \
        GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_MED_LIMITED, \
        GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_MED_REFUSE, \
        0x19, 0x1A, 0x1B) \
    GRADO_END_3WAY(GradoChFinal_ReadRaustenData, \
        GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_DATA_SURRENDER, \
        GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_DATA_JOINT, \
        GRADO_MSG_SCN_ENDING_##DIR##_RAUSTEN_DATA_RETAIN, \
        0x1C, 0x1D, 0x1E) \
    GRADO_END_3WAY(GradoChFinal_ReadRoderich, \
        GRADO_MSG_SCN_ENDING_RODERICH_KILLED, \
        GRADO_MSG_SCN_ENDING_##DIR##_RODERICH_CAPTURED, \
        GRADO_MSG_SCN_ENDING_##DIR##_RODERICH_EXILED, \
        0x1F, 0x20, 0x21) \
    CALL(EventScr_GradoChFinal_SharedPostRoderich) \
    GRADO_END_IF_SET(GradoChFinal_ReadRetreatDuessel, GRADO_MSG_SCN_ENDING_##DIR##_RETREAT_DUESSEL, 0x22) \
    CALL(EventScr_GradoChFinal_SharedMidRetreats) \
    GRADO_END_IF_SET(GradoChFinal_ReadRetreatNatasha, GRADO_MSG_SCN_ENDING_##DIR##_RETREAT_NATASHA, 0x23) \
    GRADO_END_BOX(GRADO_MSG_SCN_ENDING_##DIR##_CLOSE) \
    FADI(16) \
    CLEAN \
    ENDA \
}

GRADO_DEFINE_NATIONAL_ENDING_SCRIPT(EventScr_GradoChFinal_EndCentral,   CENTRAL);
GRADO_DEFINE_NATIONAL_ENDING_SCRIPT(EventScr_GradoChFinal_EndAutonomy,  AUTONOMY);
GRADO_DEFINE_NATIONAL_ENDING_SCRIPT(EventScr_GradoChFinal_EndForeign,   FOREIGN);
GRADO_DEFINE_NATIONAL_ENDING_SCRIPT(EventScr_GradoChFinal_EndReckoning, RECKONING);

static CONST_DATA EventScr EventScr_GradoChFinal_Opening[] = {
    MUSC(SONG_THE_PRINCES_DESPAIR)
    ASMC(GradoChFinal_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_PHANTOM_RIFT)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CHFINAL_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoChFinal_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoChFinal_Ending[] = {
    MUSC(SONG_VICTORY_AND_THE_FUTURE)
LABEL(0x10)
    ASMC(GradoChFinal_CheckDirectionSet)
    BNE(0x11, EVT_SLOT_C, EVT_SLOT_0)
    /* REQ-STATE-SAFE / DEC-023: missing STATE-DIRECTION loops back to explicit 4-way prompt, never guessing! */
    CALL(EventScr_GradoCh18_FourWayPrompt)
    GOTO(0x10)
LABEL(0x11)
    ASMC(GradoChFinal_RecordSealAndEnding)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, GRADO_DIR_CENTRAL)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    CALL(EventScr_GradoChFinal_EndCentral)
    GOTO(0x4)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_DIR_AUTONOMY)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    CALL(EventScr_GradoChFinal_EndAutonomy)
    GOTO(0x4)
LABEL(0x2)
    SVAL(EVT_SLOT_1, GRADO_DIR_FOREIGN)
    BNE(0x3, EVT_SLOT_C, EVT_SLOT_1)
    CALL(EventScr_GradoChFinal_EndForeign)
    GOTO(0x4)
LABEL(0x3)
    CALL(EventScr_GradoChFinal_EndReckoning)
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
