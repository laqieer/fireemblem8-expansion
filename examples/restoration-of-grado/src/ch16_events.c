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
#include "../include/grado_visuals.h"

static const struct UnitDefinition sGradoCh16DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,   .classIndex = CLASS_RECRUIT,       .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 18, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_CORMAG,   .classIndex = CLASS_WYVERN_RIDER,  .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 14, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_NATASHA,  .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 18, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_KNOLL,    .classIndex = CLASS_SHAMAN,        .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 14, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_DUESSEL,  .classIndex = CLASS_GREAT_KNIGHT,  .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 19, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_TANA,     .classIndex = CLASS_FALCON_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 19, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_LARACHEL, .classIndex = CLASS_VALKYRIE,      .allegiance = FACTION_ID_BLUE, .level = 4,  .xPosition = 18, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_DOZLA,    .classIndex = CLASS_BERSERKER,     .allegiance = FACTION_ID_BLUE, .level = 6,  .xPosition = 14, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_SALEH,    .classIndex = CLASS_SAGE,          .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 13, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_GERIK,    .classIndex = CLASS_MERCENARY,     .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 13, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_ELNA,     .classIndex = CLASS_CLERIC,        .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 13, .yPosition = 9 },
    { 0 },
};

static const struct UnitDefinition sGradoCh16FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 18, .yPosition = 8, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
    { 0 },
};

static const struct UnitDefinition sGradoCh16Evacuees[] = {
    { .charIndex = GRADO_CHAR_CH16_EVACUEE, .classIndex = CLASS_CIVILIAN_M1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 8, .yPosition = 6, .ai = { AI_A_06, GRADO_AI_B_ESCORT_DEST, GRADO_AI_C_NO_RECOVERY, 0 } },
    { .charIndex = GRADO_CHAR_CH16_EVACUEE, .classIndex = CLASS_CIVILIAN_F1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 8, .yPosition = 8, .ai = { AI_A_06, GRADO_AI_B_ESCORT_DEST, GRADO_AI_C_NO_RECOVERY, 0 } },
    { .charIndex = GRADO_CHAR_CH16_EVACUEE, .classIndex = CLASS_CIVILIAN_M1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 8, .yPosition = 10, .ai = { AI_A_06, GRADO_AI_B_ESCORT_DEST, GRADO_AI_C_NO_RECOVERY, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh16Enemies[] = {
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 6,  .autolevel = TRUE, .xPosition = 20, .yPosition = 6,  .items = { ITEM_LANCE_SILVER }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_CYCLOPS,        .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 20, .yPosition = 14, .itemDrop = TRUE, .items = { ITEM_AXE_BATTLEAXE, ITEM_HEROCREST }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_WEISS,            .classIndex = CLASS_DRUID,          .allegiance = FACTION_ID_RED, .level = 13, .xPosition = 23, .yPosition = 8,  .itemDrop = TRUE, .items = { ITEM_DARK_FENRIR, ITEM_DARK_NOSFERATU }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_BONEWALKER,     .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 19, .yPosition = 2,  .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_BONEWALKER_BOW, .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 21, .yPosition = 2,  .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 22, .yPosition = 4,  .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_REVENANT,       .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 18, .yPosition = 15, .items = { ITEM_MONSTER_FETIDCLW }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_TARVOS,         .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 17, .yPosition = 16, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_BAEL,           .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 20, .yPosition = 15, .items = { ITEM_MONSTER_VENINCLW }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 23, .yPosition = 6,  .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_WIGHT_BOW,      .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 24, .yPosition = 7,  .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_GARGOYLE,       .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 24, .yPosition = 10, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_ARCH_MOGALL,    .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 22, .yPosition = 12, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh16HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 5,  .autolevel = TRUE, .xPosition = 24, .yPosition = 9,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_MAELDUIN,       .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 23, .yPosition = 13, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh16RetainedDataExtra[] = {
    { .charIndex = GRADO_CHAR_CH16_FISSURE_FOE, .classIndex = CLASS_GORGON, .allegiance = FACTION_ID_RED, .level = 5, .autolevel = TRUE, .xPosition = 22, .yPosition = 10, .items = { ITEM_MONSTER_SHADOWSHT }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const u16 sGradoCh16ArmoryItems[] = {
    ITEM_SWORD_SILVER, ITEM_LANCE_SILVER, ITEM_AXE_SILVER, ITEM_BOW_SILVER,
    ITEM_SWORD_KILLER, ITEM_LANCE_KILLER, ITEM_AXE_KILLER, ITEM_BOW_KILLER, 0
};

static const u16 sGradoCh16VendorItems[] = {
    ITEM_ANIMA_ELFIRE, ITEM_LIGHT_DIVINE, ITEM_DARK_NOSFERATU,
    ITEM_STAFF_PHYSIC, ITEM_STAFF_RESTORE,
    ITEM_ELIXIR, ITEM_CHESTKEY, ITEM_MASTERSEAL, 0
};

/* Prior state consequences:
 *   - STATE-RAUSTEN-MED == FULL or MEDNET == STRONG boosts evacuee HP (26 vs 20 vs 16);
 *   - STATE-WYVERN == SHIELD grants airlift morale bonus (+500G once);
 *   - STATE-RAUSTEN-DATA == RETAIN spawns an extra residue Gorgon (risk of retaining research!). */
int GradoCh16_ComputeEvacueeHp(void)
{
    u16 med = 0, mednet = 0;
    GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH16, &med);
    GradoState_ReadSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH16, &mednet);
    if (med == GRADO_RAUSTEN_MED_FULL || mednet == GRADO_MEDNET_STRONG)
        return 26;
    if (med == GRADO_RAUSTEN_MED_REFUSE && mednet == GRADO_MEDNET_WEAK)
        return 16;
    return 20;
}

static int GradoCh16_ClaimOpeningBonusCore(void)
{
    u16 wyv = 0;
    int gold = 0;

    /* When reloading a Prep-screen save, FE8 clears chapter flags and replays
     * the opening event with PLAY_FLAG_PREPSCREEN already set in gPlaySt; do
     * not pay the airlift morale bonus again while still setting EVFLAG_TMP(18)
     * so the post-Prep initializer cannot pay it either. */
    if (!CheckFlag(EVFLAG_TMP(18)))
    {
        if ((gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN) == 0
            && GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH16, &wyv) == GRADO_STATE_VALUE_VALID
            && wyv == GRADO_WYVERN_SHIELD)
            gold = 500;
        SetFlag(EVFLAG_TMP(18));
    }
    return gold;
}

static void GradoCh16_ClaimOpeningBonus(void)
{
    int gold = GradoCh16_ClaimOpeningBonusCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

static void GradoCh16_InitOpeningUnits(void)
{
    int i, hp;
    u16 data = 0;

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh16FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH16_EVACUEE) == NULL)
    {
        Grado_LoadUnitsSafe(sGradoCh16Evacuees);
        hp = GradoCh16_ComputeEvacueeHp();
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE)
            {
                u->maxHP = (s8)hp;
                u->curHP = (s8)hp;
            }
        }
    }
    if (GetUnitFromCharId(GRADO_CHAR_WEISS) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh16Enemies, GRADO_CHAPTER_CH16);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh16HardExtra, GRADO_CHAPTER_CH16);
        if (GradoState_ReadSymbol(GRADO_STATE_RAUSTEN_DATA, GRADO_CHAPTER_CH16, &data) == GRADO_STATE_VALUE_VALID
            && data == GRADO_RAUSTEN_DATA_RETAIN)
            GradoM4_LoadEnemyUnits(sGradoCh16RetainedDataExtra, GRADO_CHAPTER_CH16);
    }

    gPlaySt.xCursor = 18;
    gPlaySt.yCursor = 8;
    SetCursorMapPosition(18, 8);
    Grado_RefreshMapUnits();
}

void GradoCh16_InitOpeningState(void)
{
    GradoCh16_InitOpeningUnits();
    gPlaySt.partyGoldAmount += (u32)GradoCh16_ClaimOpeningBonusCore();
}

void GradoCh16_ForecastQuake(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH16_QUAKE_WARN, GRADO_CHAPTER_CH16, 1);
}

/* Trigger forecasted strong aftershock rockfall (non-lethal min 1 HP) & reveal Phantom City silhouette. */
void GradoCh16_TriggerAftershock(void)
{
    int i;
    if (CheckFlag(EVFLAG_TMP(19)))
        return;
    SetFlag(EVFLAG_TMP(19));
    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->xPos >= 11 && u->xPos <= 14 && u->yPos >= 6 && u->yPos <= 13)
        {
            int nhp = u->curHP - 5;
            u->curHP = (s8)(nhp > 1 ? nhp : 1);
        }
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH16_CITY_REVEALED, GRADO_CHAPTER_CH16, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH16_OMEN, GRADO_CHAPTER_CH16, 1);
}

void GradoCh16_ClaimArmory(void)
{
    u16 done = 0;
    gEventSlots[EVT_SLOT_C] = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH16_ARMORY, GRADO_CHAPTER_CH16, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return;
    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE)
    {
        ClearFlag(EVFLAG_TMP(22));
        return;
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH16_ARMORY, GRADO_CHAPTER_CH16, 1);
    gEventSlots[EVT_SLOT_C] = 1;
}

void GradoCh16_ResetArmoryFlagIfUnclaimed(void)
{
    u16 done = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH16_ARMORY, GRADO_CHAPTER_CH16, &done) != GRADO_STATE_VALUE_VALID || done == 0)
        ClearFlag(EVFLAG_TMP(22));
}

static int GradoCh16_ClaimChestVaultGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH16_CHEST, GRADO_CHAPTER_CH16, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH16_CHEST, GRADO_CHAPTER_CH16, 1);
    return 1500;
}

static void GradoCh16_ClaimChestVaultGold(void)
{
    int gold = GradoCh16_ClaimChestVaultGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh16_OpenChestVault(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh16_ClaimChestVaultGoldCore();
}

/* Count ONLY squads actually evacuated through western exits (1,4..8).
 * Surviving un-evacuated squads still on the map are NEVER counted. */
int GradoCh16_CountEvacuated(void)
{
    u16 recorded = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, &recorded)
        != GRADO_STATE_VALUE_VALID)
        return 0;
    if (recorded > 3)
        return 3;
    return (int)recorded;
}

void GradoCh16_EvacuateOneSquad(struct Unit * evac)
{
    u16 cur = 0;

    if (evac == NULL || !UNIT_IS_VALID(evac) || (evac->state & US_DEAD) != 0
        || evac->pCharacterData->number != GRADO_CHAR_CH16_EVACUEE)
        return;
    if ((evac->state & US_RESCUED) != 0 && evac->rescue != 0)
    {
        struct Unit * carrier = GetUnit(evac->rescue);
        if (UNIT_IS_VALID(carrier) && carrier->rescue == evac->index)
        {
            carrier->state &= ~US_RESCUING;
            carrier->rescue = 0;
        }
    }
    ClearUnit(evac);
    Grado_RefreshMapUnits();
    GradoState_ReadSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, &cur);
    if (cur < 3)
        cur++;
    GradoState_WriteSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, cur);
}

/*
 * Record an autonomous AI_ACTION_ESCAPE evacuee exit from
 * providers/cp_perform.c::AiEscapeAction before GradoNative_AiEscapeAction
 * clears pCharacterData, queuing EVFLAG_TMP(24) so post-action AREA handling
 * displays SCN-CH16-EVAC-DONE once.
 */
int GradoCh16_RecordAutonomousEvacueeEscape(void)
{
    u16 cur = 0;

    GradoState_ReadSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, &cur);
    if (cur < 3)
        cur++;
    GradoState_WriteSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, cur);
    SetFlag(EVFLAG_TMP(24));
    return 1;
}

/* Process a unit reaching western escape exits (1, 4..8):
 *   - Autonomous AI_ACTION_ESCAPE evacuee squad (EVFLAG_TMP(24)) -> notice (EVT_SLOT_C = 1).
 *   - Evacuee squad walking directly onto (1, 4..8) -> evacuated (EVT_SLOT_C = 1).
 *   - BLUE carrier rescuing/carrying an evacuee squad -> unlinks BOTH rescue links,
 *     clears the rescued squad, increments GRADO_FLAG_CH16_EVAC (EVT_SLOT_C = 1).
 *   - Amelia reaching (1, 4..8) -> unloads any carried evacuee first, then escapes
 *     to trigger chapter completion (EVT_SLOT_C = 2).
 *   - Non-carrying ordinary blue/enemy units -> no-op (EVT_SLOT_C = 0). */
void GradoCh16_CheckWestEscape(void)
{
    gEventSlots[EVT_SLOT_C] = 0;
    if (CheckFlag(EVFLAG_TMP(24)))
    {
        ClearFlag(EVFLAG_TMP(24));
        gEventSlots[EVT_SLOT_C] = 1;
        return;
    }
    if (!UNIT_IS_VALID(gActiveUnit) || (gActiveUnit->state & US_DEAD) != 0)
        return;
    if (gActiveUnit->xPos != 1 || gActiveUnit->yPos < 6 || gActiveUnit->yPos > 10)
        return;

    if (gActiveUnit->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE)
    {
        GradoCh16_EvacuateOneSquad(gActiveUnit);
        gEventSlots[EVT_SLOT_C] = 1;
        return;
    }

    if (UNIT_FACTION(gActiveUnit) == FACTION_BLUE)
    {
        int evacuated = 0;

        if ((gActiveUnit->state & US_RESCUING) != 0 && gActiveUnit->rescue != 0)
        {
            struct Unit * rescued = GetUnit(gActiveUnit->rescue);
            if (UNIT_IS_VALID(rescued) && (rescued->state & US_DEAD) == 0
                && rescued->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE)
            {
                rescued->state &= ~US_RESCUED;
                rescued->rescue = 0;
                gActiveUnit->state &= ~US_RESCUING;
                gActiveUnit->rescue = 0;
                GradoCh16_EvacuateOneSquad(rescued);
                evacuated = 1;
            }
        }

        if (gActiveUnit->pCharacterData->number == GRADO_CHAR_AMELIA)
        {
            gEventSlots[EVT_SLOT_C] = 2; /* Lord escape triggers chapter clear */
            return;
        }

        if (evacuated)
            gEventSlots[EVT_SLOT_C] = 1;
    }
}

void GradoCh16_ResetEscapeFlag(void)
{
    /* West escape AREA uses repeatable flag 0; keep symbol as a safe no-op. */
    ClearFlag(EVFLAG_TMP(23));
}

static int GradoCh16_RecordClearCore(int payGoldNow)
{
    u16 cleared = 0;
    int gold = 0;
    struct Unit * weiss = GetUnitFromCharId(GRADO_CHAR_WEISS);

    if (weiss == NULL || (weiss->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_CH16_WEISS_DOWN, GRADO_CHAPTER_CH16, 1);
    /* Preserve exact recorded western exit crossings; never add un-evacuated survivors. */
    GradoState_WriteSymbol(GRADO_FLAG_CH16_EVAC, GRADO_CHAPTER_CH16, (u16)GradoCh16_CountEvacuated());
    if (!CheckFlag(EVFLAG_TMP(19)))
        GradoCh16_TriggerAftershock();
    if (GradoState_ReadSymbol(GRADO_FLAG_CH16_CLEAR, GRADO_CHAPTER_CH16, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 1500;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH16_CLEAR, GRADO_CHAPTER_CH16, 1);
    }
    return gold;
}

static void GradoCh16_RecordClearForEvent(void)
{
    int gold = GradoCh16_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh16_RecordClear(void)
{
    (void)GradoCh16_RecordClearCore(TRUE);
}

static CONST_DATA EventScr EventScr_GradoCh16_Opening[] = {
    MUSC(SONG_TENSION)
    ASMC(GradoCh16_InitOpeningUnits)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_2_NIGHT)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH16_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh16_ClaimOpeningBonus)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_WYVERN_BONUS) TEXTEND REMA
    SVAL(EVT_SLOT_3, 500)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x1)
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh16_InitOpeningUnits)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh16_Turn3Warn[] = {
    ASMC(GradoCh16_ForecastQuake)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_QUAKE_WARN) TEXTEND REMA
    EVBIT_T(7) ENDA
};

/* Real FE8 strong-aftershock presentation:
 *   - Camera centers on central fault (12,8)
 *   - EARTHQUAKE_START(0, 1) plays native quake SE (SONG_26A) + camera shake
 *   - TILECHANGE(0x0) & TILECHANGE(0x1) tear open fissure cliff tiles at (11..12,7) & (11..12,9)
 *   - Non-lethal rockfall damage + GRADO_FLAG_CH16_CITY_REVEALED / GRADO_FLAG_CH16_OMEN
 *   - White flash -> GRADO_CG_PHANTOM_CITY Phantom Imperial Capital CG reveal -> CLEAN map restore */
CONST_DATA EventScr EventScr_GradoCh16_Turn4Quake[] = {
    CAMERA2(12, 8)
    EARTHQUAKE_START(0, 1)
    STAL(30)
    TILECHANGE(0x0)
    TILECHANGE(0x1)
    ASMC(GradoCh16_TriggerAftershock)
    STAL(30)
    EARTHQUAKE_END
    FAWI(16)
    EvtTextStartType2
    BACG(GRADO_CG_PHANTOM_CITY)
    FAWU(16)
    STAL(20)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_CITY_REVEALED) TEXTEND REMA
    FADI(16)
    CLEAN
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh16_Armory[] = {
    ASMC(GradoCh16_ClaimArmory)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_ARMORY) TEXTEND REMA
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh16_ResetFlags[] = {
    ASMC(GradoCh16_ResetArmoryFlagIfUnclaimed)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh16_ChestVault[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_CHEST) TEXTEND REMA
    ASMC(GradoCh16_ClaimChestVaultGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    SVAL(EVT_SLOT_3, ITEM_LANCE_BRIGHTLANCE)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh16_Ending[] = {
    CHECK_EVENTID(EVFLAG_TMP(19))
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh16_Turn4Quake)
LABEL(0x1)
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_PHANTOM_RIFT)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh16_RecordClearForEvent)
    BEQ(0x2, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x2)
    MNC2(CHAPTER_E_18)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh16_WestEscape[] = {
    ASMC(GradoCh16_CheckWestEscape)
    SVAL(EVT_SLOT_1, 1)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH16_EVAC_DONE) TEXTEND REMA
    GOTO(0x2)
LABEL(0x1)
    SVAL(EVT_SLOT_1, 2)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    CALL(EventScr_GradoCh16_Ending)
LABEL(0x2)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventListScr sGradoCh16TurnEvents[] = {
    TURN(0, EventScr_GradoCh16_ResetFlags, 1, 255, FACTION_BLUE)
    TURN(0, EventScr_GradoCh16_Turn3Warn, 3, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh16_Turn4Quake, 4, 0, FACTION_BLUE)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh16Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh16LocationEvents[] = {
    Armory(sGradoCh16ArmoryItems, 22, 3)
    Vendor(sGradoCh16VendorItems, 23, 3)
    LOCA(EVFLAG_TMP(21), EventScr_GradoCh16_ChestVault, 22, 14, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh16MiscEvents[] = {
    AREA(EVFLAG_TMP(22), EventScr_GradoCh16_Armory, 22, 3, 22, 3)
    AREA(0, EventScr_GradoCh16_WestEscape, 1, 6, 1, 10)
    DefeatAll(EventScr_GradoCh16_Ending)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh16Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh16Events = {
    .turnBasedEvents = sGradoCh16TurnEvents,
    .characterBasedEvents = sGradoCh16Empty,
    .locationBasedEvents = sGradoCh16LocationEvents,
    .miscBasedEvents = sGradoCh16MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh16Empty,
    .specialEventsWhenDestSelected = sGradoCh16Empty,
    .specialEventsAfterUnitMoved = sGradoCh16Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh16Traps,
    .extraTrapsInHard = sGradoCh16Traps,
    .playerUnitsInNormal = sGradoCh16DeploySlots,
    .playerUnitsInHard = sGradoCh16DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh16_Opening,
    .endingSceneEvents = EventScr_GradoCh16_Ending,
};
