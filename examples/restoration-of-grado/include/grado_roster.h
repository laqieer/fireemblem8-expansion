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
};

enum GradoLegitimacyChoice
{
    GRADO_LEGITIMACY_UNSET = 0,
    GRADO_LEGITIMACY_CENTRAL = 1,
    GRADO_LEGITIMACY_COUNCIL = 2,
    GRADO_LEGITIMACY_LOCAL = 3,
};

extern CONST_DATA struct ChapterEventGroup gGradoCh00Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh02Events;
extern CONST_DATA EventScr EventScr_GradoCh00_GameOverAmelia[];
extern CONST_DATA EventScr EventScr_GradoCh02_GameOverAmelia[];
extern CONST_DATA EventScr EventScr_GradoCh02_RetreatDuessel[];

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

#endif /* GUARD_GRADO_ROSTER_H */
