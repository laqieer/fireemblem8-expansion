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

static const struct UnitDefinition sGradoCh09DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 10, .yPosition = 12 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 11, .yPosition = 12 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 9, .yPosition = 13 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 10, .yPosition = 13 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 11, .yPosition = 13 },
    { .charIndex = GRADO_CHAR_ODO,     .classIndex = CLASS_ARMOR_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 12, .yPosition = 13 },
    { .charIndex = GRADO_CHAR_PERRIN,  .classIndex = CLASS_CAVALIER,     .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 9, .yPosition = 14 },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,       .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 12, .yPosition = 14 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 10, .yPosition = 14 },
    { 0 },
};

static const struct UnitDefinition sGradoCh09FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 10, .yPosition = 12, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,  .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 11, .yPosition = 12, .items = { ITEM_STAFF_MEND, ITEM_STAFF_HEAL } },
    { 0 },
};

static const struct UnitDefinition sGradoCh09NpcUnits[] = {
    { .charIndex = GRADO_CHAR_ELNA,        .classIndex = CLASS_CLERIC,      .allegiance = FACTION_ID_GREEN, .level = 8, .xPosition = 8,  .yPosition = 12, .items = { ITEM_STAFF_MEND, ITEM_VULNERARY }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_ARTUR,       .classIndex = CLASS_MONK,        .allegiance = FACTION_ID_GREEN, .level = 9, .xPosition = 13, .yPosition = 12, .items = { ITEM_LIGHT_SHINE, ITEM_LIGHT_LIGHTNING }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_DOCTOR, .classIndex = CLASS_CIVILIAN_M1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 9,  .yPosition = 9, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_DOCTOR, .classIndex = CLASS_CIVILIAN_F1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 12,  .yPosition = 9, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh09Enemies[] = {
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_BRIGAND,   .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 4,  .yPosition = 2, .items = { ITEM_AXE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 11,  .yPosition = 2, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH01_MONSTER,      .classIndex = CLASS_REVENANT,  .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 18, .yPosition = 4, .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_CH09_AGITATOR,.classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 12, .xPosition = 17, .yPosition = 3, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_SOLDIER,   .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 7,  .yPosition = 1, .items = { ITEM_LANCE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 14, .yPosition = 1, .items = { ITEM_SWORD_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_ARCHER,    .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 8,  .yPosition = 1, .items = { ITEM_BOW_IRON }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_MAGE,      .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 13, .yPosition = 1, .items = { ITEM_ANIMA_FIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH01_MONSTER,      .classIndex = CLASS_BONEWALKER,.allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 2,  .yPosition = 4, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH01_MONSTER,      .classIndex = CLASS_MOGALL,    .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 19, .yPosition = 1, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 5,  .yPosition = 4, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_SHAMAN,    .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 16, .yPosition = 1, .items = { ITEM_DARK_FLUX }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh09HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 3,  .yPosition = 1, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH09_RIOTER,       .classIndex = CLASS_ARCHER,    .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 17, .yPosition = 1, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const u16 sGradoCh09VendorItems[] = { ITEM_STAFF_HEAL, ITEM_STAFF_MEND, ITEM_STAFF_RESTORE, ITEM_VULNERARY, ITEM_ELIXIR, ITEM_DOORKEY, ITEM_CHESTKEY, 0 };

/* Shared difficulty-aware enemy loader for M4+ initial squads and reinforcements:
 * delegates to Grado_LoadUnitsSafe (which applies Grado_LoadUnitWithDifficulty once
 * per newly spawned red enemy using gPlaySt.chapterIndex) with no double-scaling. */
int GradoM4_LoadEnemyUnits(const struct UnitDefinition * defs, u8 chapterIndex)
{
    u8 savedChapter;
    int loaded;

    if (defs == NULL)
        return 0;

    savedChapter = gPlaySt.chapterIndex;
    gPlaySt.chapterIndex = chapterIndex;
    loaded = Grado_LoadUnitsSafe(defs);
    gPlaySt.chapterIndex = savedChapter;
    return loaded;
}

void GradoCh09_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh09FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_ELNA) == NULL)
        Grado_LoadUnitsSafe(sGradoCh09NpcUnits);
    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH09_AGITATOR) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh09Enemies, GRADO_CHAPTER_CH09);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh09HardExtra, GRADO_CHAPTER_CH09);
    }
    gPlaySt.xCursor = 10;
    gPlaySt.yCursor = 12;
    SetCursorMapPosition(10, 12);
    Grado_RefreshMapUnits();
}

void GradoCh09_RecruitElna(void)
{
    struct Unit * u = GetUnitFromCharId(GRADO_CHAR_ELNA);
    if (u != NULL && UNIT_FACTION(u) != FACTION_BLUE)
    {
        UnitChangeFaction(u, FACTION_BLUE);
        Grado_RefreshMapUnits();
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH09_ELNA, GRADO_CHAPTER_CH09, 1);
}

void GradoCh09_RecruitArtur(void)
{
    struct Unit * u = GetUnitFromCharId(GRADO_CHAR_ARTUR);
    if (u != NULL && UNIT_FACTION(u) != FACTION_BLUE)
    {
        UnitChangeFaction(u, FACTION_BLUE);
        Grado_RefreshMapUnits();
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH09_ARTUR, GRADO_CHAPTER_CH09, 1);
}

static int GradoCh09_ClaimVillageGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH09_VILLAGE, GRADO_CHAPTER_CH09, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH09_VILLAGE, GRADO_CHAPTER_CH09, 1);
    return 1000;
}

static void GradoCh09_ClaimVillageGold(void)
{
    int gold = GradoCh09_ClaimVillageGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh09_VisitVillage(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh09_ClaimVillageGoldCore();
}

int GradoCh09_IsShopOpen(void)
{
    u16 open = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH09_SHOP_OPEN, GRADO_CHAPTER_CH09, &open)
        == GRADO_STATE_VALUE_VALID && open != 0)
        return TRUE;
    return FALSE;
}

static int GradoCh09_ClaimReliefGoldCore(void)
{
    u16 done = 0;

    SetFlag(EVFLAG_TMP(24));
    if (GradoState_ReadSymbol(GRADO_FLAG_CH09_SHOP_OPEN, GRADO_CHAPTER_CH09, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH09_SHOP_OPEN, GRADO_CHAPTER_CH09, 1);
    return 500;
}

static void GradoCh09_ClaimReliefGold(void)
{
    int gold = GradoCh09_ClaimReliefGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void __attribute__((used)) GradoCh09_VisitReliefStation(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh09_ClaimReliefGoldCore();
}

void GradoCh09_RetakeDepot(void)
{
    u16 done = 0;
    SetFlag(EVFLAG_TMP(22));
    if (GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return;
    GradoState_WriteSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH09_PACIFY, GRADO_CHAPTER_CH09, 1);
}

/* Re-arm AREA trigger EVFLAG_TMP(22) at each Blue turn start while the depot has not
 * yet been retaken, so a Red/Green unit ending on (11,2) breaks the wait-event loop
 * immediately without permanently consuming the player's recapture trigger. */
void GradoCh09_ResetDepotFlagIfUnretaken(void)
{
    u16 done = 0;
    if (!(GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &done)
          == GRADO_STATE_VALUE_VALID && done != 0))
    {
        ClearFlag(EVFLAG_TMP(22));
    }
}

void GradoCh09_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH09_OMEN, GRADO_CHAPTER_CH09, 1);
}

/* Exact 4-condition DOC-CH09 STRONG / BASE / WEAK Medical-Network evaluator:
 *   - WEAK if Natasha retired OR all doctors dead OR depot not retaken;
 *   - STRONG if Natasha active AND all doctors alive (2) AND depot retaken AND agitator defeated;
 *   - BASE otherwise. */
u16 GradoCh09_ComputeMedicalNetwork(void)
{
    u16 natRet = 0, depot = 0, agitDown = 0;
    int doctorsAlive = 0, i;
    struct Unit * agit;

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH09, &natRet);
    GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &depot);
    GradoState_ReadSymbol(GRADO_FLAG_CH09_AGITATOR_DOWN, GRADO_CHAPTER_CH09, &agitDown);
    agit = GetUnitFromCharId(GRADO_CHAR_BOSS_CH09_AGITATOR);
    if (agit == NULL || (agit->state & US_DEAD))
        agitDown = 1;

    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH09_DOCTOR)
            doctorsAlive++;
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH09_DOCTORS_SAFE, GRADO_CHAPTER_CH09, doctorsAlive >= 2 ? 1 : 0);

    if (natRet != 0 || doctorsAlive == 0 || depot == 0)
        return GRADO_MEDNET_WEAK;
    if (doctorsAlive >= 2 && agitDown != 0)
        return GRADO_MEDNET_STRONG;
    return GRADO_MEDNET_BASE;
}

void GradoCh09_RecordClear(void)
{
    u16 mednet = GradoCh09_ComputeMedicalNetwork();
    GradoState_WriteSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH09, mednet);
    GradoState_WriteSymbol(GRADO_FLAG_CH09_CLEAR, GRADO_CHAPTER_CH09, 1);
    gEventSlots[EVT_SLOT_C] = mednet;
}

/* Note: StartEventFromInfo sets AREA trigger flag EVFLAG_TMP(22) BEFORE calling this
 * script, so eligibility checks persistent chapter flag GRADO_FLAG_CH09_DEPOT instead.
 * Reject non-blue, slain-blue, null-pCharacterData, and Phantom actions so the Restore
 * staff cannot be lost; re-arm EVFLAG_TMP(22) immediately on Blue-phase rejection while
 * preserving turn-start reset for non-blue actions. */
static void GradoCh09_CanActiveBlueRetakeDepot(void)
{
    u16 done = 0;
    bool alreadyDone = (GradoState_ReadSymbol(GRADO_FLAG_CH09_DEPOT, GRADO_CHAPTER_CH09, &done)
                        == GRADO_STATE_VALUE_VALID && done != 0);

    if (gPlaySt.faction == FACTION_BLUE
        && gActiveUnit != NULL
        && gActiveUnit->pCharacterData != NULL
        && UNIT_FACTION(gActiveUnit) == FACTION_BLUE
        && (gActiveUnit->state & US_DEAD) == 0
        && !(gActiveUnit->pClassData != NULL && gActiveUnit->pClassData->number == CLASS_PHANTOM)
        && !alreadyDone)
    {
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        if (gPlaySt.faction == FACTION_BLUE && !alreadyDone)
            ClearFlag(EVFLAG_TMP(22));
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

static CONST_DATA EventScr EventScr_GradoCh09_Opening[] = {
    MUSC(SONG_TENSION)
    ASMC(GradoCh09_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_WHITE_TENTS)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH09_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    FADU(16)
    SVAL(EVT_SLOT_2, GRADO_CHAR_ARTUR)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_ARTUR)
    CUMO_CHAR(GRADO_CHAR_ARTUR)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_OPEN_ARTUR) TEXTEND REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh09_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_TalkElna[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA
    ASMC(GradoCh09_RecruitElna)
    MURE(0x2)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_TalkArtur[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ARTUR) TEXTEND REMA
    ASMC(GradoCh09_RecruitArtur)
    MURE(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_UI_NOTICE_SCN_CH09_TALK_ARTUR) TEXTEND REMA
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_VisitVillage[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH09_VILLAGE) TEXTEND REMA
    ASMC(GradoCh09_ClaimVillageGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_ReliefStation[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH09_RELIEF) TEXTEND REMA
    ASMC(GradoCh09_ClaimReliefGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_ResetDepotFlagIfUnretaken[] = {
    ASMC(GradoCh09_ResetDepotFlagIfUnretaken)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_RetakeDepot[] = {
    ASMC(GradoCh09_CanActiveBlueRetakeDepot)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH09_DEPOT) TEXTEND REMA
    ASMC(GradoCh09_RetakeDepot)
    SVAL(EVT_SLOT_3, ITEM_STAFF_RESTORE)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_Turn3Omen[] = {
    ASMC(GradoCh09_RecordOmenFlag)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH09_OMEN) TEXTEND REMA
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh09_Ending[] = {
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    ASMC(GradoCh09_RecordClear)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_WHITE_TENTS)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH09_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    MNC2(GRADO_CHAPTER_CH10)
    ENDA
};

static CONST_DATA EventListScr sGradoCh09TurnEvents[] = {
    TURN(0, EventScr_GradoCh09_ResetDepotFlagIfUnretaken, 1, 255, FACTION_BLUE)
    TURN(0, EventScr_GradoCh09_Turn3Omen, 3, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh09_Ending, 8, 0, FACTION_BLUE)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh09CharEvents[] = {
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh09_TalkElna, 0, GRADO_CHAR_ELNA)
    CHAR(EVFLAG_TMP(21), EventScr_GradoCh09_TalkArtur, 0, GRADO_CHAR_ARTUR)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh09LocationEvents[] = {
    Village(EVFLAG_TMP(23), EventScr_GradoCh09_VisitVillage, 2, 3)
    House(EVFLAG_TMP(24), EventScr_GradoCh09_ReliefStation, 19, 3)
    Vendor(sGradoCh09VendorItems, 19, 3)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh09MiscEvents[] = {
    AREA(EVFLAG_TMP(22), EventScr_GradoCh09_RetakeDepot, 10, 1, 17, 2)
    DefeatAll(EventScr_GradoCh09_Ending)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh09Empty[] = { END_MAIN };
static CONST_DATA u8 sGradoCh09Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh09Events = {
    .turnBasedEvents = sGradoCh09TurnEvents,
    .characterBasedEvents = sGradoCh09CharEvents,
    .locationBasedEvents = sGradoCh09LocationEvents,
    .miscBasedEvents = sGradoCh09MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh09Empty,
    .specialEventsWhenDestSelected = sGradoCh09Empty,
    .specialEventsAfterUnitMoved = sGradoCh09Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh09Traps,
    .extraTrapsInHard = sGradoCh09Traps,
    .playerUnitsInNormal = sGradoCh09DeploySlots,
    .playerUnitsInHard = sGradoCh09DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh09_Opening,
    .endingSceneEvents = EventScr_GradoCh09_Ending,
};
