#ifndef GUARD_GRADO_ROSTER_H
#define GUARD_GRADO_ROSTER_H

#include "global.h"
#include "event.h"
#include "eventinfo.h"
#include "constants/characters.h"

/*
 * Canonical collision-free FE8 CHARACTER_* slot allocation for Restoration of Grado.
 *   - 5 core returning allies retain their exact FE8 IDs.
 *   - 13 returning FE8 allies retain their exact FE8 IDs untouched.
 *   - 8 original Grado allies occupy non-returning FE8 player slots.
 *   - CH00/CH02 NPCs, event units, bosses, and dedicated faction-switch squads
 *     occupy distinct non-player slots so faction/AI updates never collide.
 */
enum GradoCharacterId
{
    /* Core 5 */
    GRADO_CHAR_AMELIA = CHARACTER_AMELIA,
    GRADO_CHAR_DUESSEL = CHARACTER_DUESSEL,
    GRADO_CHAR_NATASHA = CHARACTER_NATASHA,
    GRADO_CHAR_KNOLL = CHARACTER_KNOLL,
    GRADO_CHAR_CORMAG = CHARACTER_CORMAG,

    /* Original 8 Grado allies (non-returning FE8 player slots) */
    GRADO_CHAR_ODO = CHARACTER_GILLIAM,
    GRADO_CHAR_PERRIN = CHARACTER_FORDE,
    GRADO_CHAR_REVA = CHARACTER_ROSS,
    GRADO_CHAR_REIN = CHARACTER_INNES,
    GRADO_CHAR_ELNA = CHARACTER_MOULDER,
    GRADO_CHAR_FALK = CHARACTER_KYLE,
    GRADO_CHAR_VERA = CHARACTER_SYRENE,
    GRADO_CHAR_HALRIC = CHARACTER_GARCIA,

    /* CH00/CH02 named bosses, event units, and NPCs */
    GRADO_CHAR_BOSS_CH00_RAIDER = CHARACTER_ONEILL,
    GRADO_CHAR_BOSS_CH02_DRUS = CHARACTER_BREGUET,
    GRADO_CHAR_RODERICH = CHARACTER_VIGARDE,
    GRADO_CHAR_INGRID = CHARACTER_MANSEL,
    GRADO_CHAR_CORTEGE = CHARACTER_CITIZEN,

    /* Dedicated CH00/CH02 enemy squad PIDs (distinct generic FE8 slots in characters.json) */
    GRADO_CHAR_CH00_FLAG_RAIDER = CHARACTER_BANDIT_CH5,
    GRADO_CHAR_CH00_CORTEGE_HUNTER = 0x67,
    GRADO_CHAR_CH02_RODERICH_GUARD = 0x80,
    GRADO_CHAR_CH02_WAVERING_GARRISON = CHARACTER_SOLDIER_83,
    GRADO_CHAR_CH02_OATHSWORN = 0x87,
    GRADO_CHAR_CH02_INGRID_THIEF = 0x85,
    GRADO_CHAR_CH02_RIOT_BRIGAND = 0x86,

    /* M2 (CH01 / CH03 / CH04) named bosses, recurring villain, NPCs, and distinct CH04 civilians */
    GRADO_CHAR_BOSS_CH01_GARR = CHARACTER_BONE,
    GRADO_CHAR_BOSS_CH04_HAGEN = CHARACTER_BAZBA,
    GRADO_CHAR_NPC_CH03_KAHN = CHARACTER_SAAR,
    GRADO_CHAR_BALDRIC = CHARACTER_TIRADO,
    GRADO_CHAR_CH04_CIV_01 = CHARACTER_KLIMT,
    GRADO_CHAR_CH04_CIV_02 = CHARACTER_DARA,
    GRADO_CHAR_CH04_CIV_03 = CHARACTER_ISMAIRE,
    GRADO_CHAR_CH04_CIV_04 = CHARACTER_HAYDEN,

    /* Dedicated M2 enemy squad PIDs */
    GRADO_CHAR_CH01_BRIGAND = 0x88,
    GRADO_CHAR_CH01_DESERTER = 0x89,
    GRADO_CHAR_CH01_RESIDUE_SOLDIER = 0x8A,
    GRADO_CHAR_CH01_MONSTER = 0x8B,
    GRADO_CHAR_CH03_HOLDOUT_WYVERN = 0x8C,
    GRADO_CHAR_CH03_WAVERING_WYVERN = 0x8D,
    GRADO_CHAR_CH03_CAMP_ARCHER = 0x8E,
    GRADO_CHAR_CH04_GUARD_TROOP = 0x8F,
    GRADO_CHAR_CH04_CHASM_MONSTER = 0x90,
};

enum GradoLegitimacyChoice
{
    GRADO_LEGITIMACY_UNSET = 0,
    GRADO_LEGITIMACY_CENTRAL = 1,
    GRADO_LEGITIMACY_COUNCIL = 2,
    GRADO_LEGITIMACY_LOCAL = 3,
};

extern CONST_DATA struct ChapterEventGroup gGradoCh00Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh01Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh02Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh03Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh04Events;
extern CONST_DATA EventScr EventScr_GradoCh00_GameOverAmelia[];
extern CONST_DATA EventScr EventScr_GradoCh01_VisitV1[];
extern CONST_DATA EventScr EventScr_GradoCh01_VisitV2[];
extern CONST_DATA EventScr EventScr_GradoCh02_GameOverAmelia[];
extern CONST_DATA EventScr EventScr_GradoCh02_RetreatDuessel[];
extern CONST_DATA EventScr EventScr_GradoCh03_BaldricWithdraw[];
extern CONST_DATA EventScr EventScr_GradoCh04_VisitVillage[];
extern CONST_DATA EventScr EventScr_GradoCh04_OpenChest[];

/* Typed C hooks shared by event scripts and native M1 tests. */
int Grado_IsEasyMode(void);
int Grado_IsHardMode(void);
struct Unit * Grado_LoadUnitWithDifficulty(const struct UnitDefinition * def);
int Grado_LoadEnemyUnits(const struct UnitDefinition * defs);
void Grado_LoadUnitsSafe(const struct UnitDefinition * defs);
void GradoCh00_InitOpeningState(void);
void GradoCh00_RecordOmenFlag(void);
void GradoCh00_RecordReinforceWarn(void);
void GradoCh00_SwitchBossToAggro(void);
void GradoCh00_CheckBossDamagedAggro(void);
void GradoCh00_CheckCortegeStatus(void);
void GradoCh00_RecordClear(void);
void GradoCh00_SpawnReinforceWave1(void);
void GradoCh00_SpawnReinforceWave2(void);
int GradoCh00_IsDuesselActive(void);

void GradoCh02_InitOpeningState(void);
void GradoCh02_EnforcePreRetreat(void);
void GradoCh02_RecordRoderichSeenAndOmen(void);
void GradoCh02_SelectPendingLegitimacy(u16 choice);
u16 GradoCh02_GetPendingLegitimacy(void);
int GradoCh02_ConfirmPendingLegitimacy(int confirmed);
void GradoCh02_ApplyLegitimacyChoice(u16 choice);
void GradoCh02_WithdrawRoderichAndGuards(void);
void GradoCh02_TryOpenShopForTurn(int turnNumber);
void GradoCh02_GrantCivicFunds(void);
void GradoCh02_RecruitOdo(void);
const u16 * GradoCh02_GetArmoryItems(void);
void GradoCh02_RecruitPerrin(void);
void GradoCh02_RecruitKnollAtEnd(void);
void GradoCh02_RecordClear(void);
void GradoCh02_SpawnReinforceWave1(void);
void GradoCh02_SpawnReinforceWave2(int turnNumber);
void GradoCh02_CheckIngridStatus(void);
int GradoCh02_IsShopOpen(void);
int GradoCh02_IsDuesselActive(void);
int GradoCh02_IsIngridAlive(void);

/* M2 (CH01 / CH03 / CH04) typed C hooks shared by event scripts and native M2 tests. */
void GradoCh01_InitOpeningState(void);
void GradoCh01_EnforcePreRetreat(void);
void GradoCh01_VisitVillage1(void);
void GradoCh01_VisitVillage2(void);
void GradoCh01_RecordOmenFlag(void);
void GradoCh01_RecordReinforceWarn(void);
void GradoCh01_SwitchBossToAggro(void);
void GradoCh01_CheckBossDamagedAggro(void);
void GradoCh01_SpawnReinforceWave1(void);
void GradoCh01_SpawnReinforceWave2(void);
void GradoCh01_RecordClear(void);
int GradoCh01_IsDuesselActive(void);
int GradoCh01_IsNatashaActive(void);

void GradoCh03_InitOpeningState(void);
void GradoCh03_EnforcePreRetreat(void);
void GradoCh03_RecordReinforceWarn(void);
void GradoCh03_RecordOmenFlag(void);
void GradoCh03_CanActiveBlueCaptureBanner(void);
int GradoCh03_ApplyFactionSwitch(void);
void GradoCh03_WithdrawBaldric(void);
void GradoCh03_CheckBaldricWithdraw(void);
void GradoCh03_SpawnReinforceWave(int turnNumber);
void GradoCh03_RecordClear(void);
int GradoCh03_IsCormagActive(void);
int GradoCh03_IsDuesselActive(void);
int GradoCh03_IsKnollActive(void);
int GradoCh03_IsNatashaActive(void);

void GradoCh04_InitOpeningState(void);
void GradoCh04_EnforcePreRetreat(void);
void GradoCh04_RecruitRein(void);
void GradoCh04_VisitVillage(void);
void GradoCh04_VisitHouse(void);
void GradoCh04_OpenChest(void);
void GradoCh04_RecordOmenFlag(void);
void GradoCh04_RecordReinforceWarn(void);
void GradoCh04_SwitchBossToAggro(void);
void GradoCh04_CheckBossProximityAggro(void);
int GradoCh04_EvacuateCivilianByPid(u8 pid);
int GradoCh04_RecordAutonomousCivilianEscape(u8 pid);
int GradoCh04_ProcessEscapeTileUnit(struct Unit * unit);
int GradoCh04_CountRemainingBlueUnits(void);
int GradoCh04_IsEvacuationComplete(void);
void GradoCh04_SpawnReinforceWave1(int turnNumber);
void GradoCh04_SpawnReinforceWave2(void);
void GradoCh04_RecordClear(void);

#endif /* GUARD_GRADO_ROSTER_H */
