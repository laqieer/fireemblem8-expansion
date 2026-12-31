#ifndef GUARD_GRADO_ROSTER_H
#define GUARD_GRADO_ROSTER_H

#include "global.h"
#include "event.h"
#include "eventinfo.h"
#include "constants/characters.h"
#include "grado_campaign_state.h"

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

    /* M3 (CH05 / CH05X / CH06 / CH07 / CH08) bosses, NPCs, & recurring Krahl
     * (Vera=CHARACTER_SYRENE, Falk=CHARACTER_KYLE, Halric=CHARACTER_GARCIA declared above) */
    GRADO_CHAR_BOSS_CH05_CORBIN = CHARACTER_NOVALA,
    GRADO_CHAR_BOSS_CH05X_ECHO = CHARACTER_MURRAY,
    GRADO_CHAR_BOSS_CH06_SELAS = CHARACTER_BINKS,
    GRADO_CHAR_NPC_CH07_ORAN = CHARACTER_AIAS,
    GRADO_CHAR_BOSS_CH07_DELVIN = CHARACTER_CARLYLE,
    GRADO_CHAR_KRAHL = CHARACTER_GHEB,
    GRADO_CHAR_VANESSA = CHARACTER_VANESSA,
    GRADO_CHAR_FRANZ = CHARACTER_FRANZ,
    GRADO_CHAR_NEIMI = CHARACTER_NEIMI,
    GRADO_CHAR_COLM = CHARACTER_COLM,
    GRADO_CHAR_GERIK = CHARACTER_GERIK,
    GRADO_CHAR_TETHYS = CHARACTER_TETHYS,
    GRADO_CHAR_MARISA = CHARACTER_MARISA,

    /* Dedicated M3 enemy squad PIDs */
    GRADO_CHAR_CH05_ARSONIST = 0x91,
    GRADO_CHAR_CH05X_PHANTOM = 0x92,
    GRADO_CHAR_CH06_AMBUSHER = 0x93,
    GRADO_CHAR_CH07_WAVERING_GUARD = 0x94,
    GRADO_CHAR_CH07_HARDLINE_WYVERN = 0x95,
    GRADO_CHAR_CH08_SALT_REBEL = 0x96,
    GRADO_CHAR_CH08_CONVOY_WAGON = 0x97,

    /* M4 (CH09..CH12) bosses, antagonists, returning allies, & NPCs (Elna=CHARACTER_MOULDER declared above) */
    GRADO_CHAR_BOSS_CH09_AGITATOR = CHARACTER_VALTER,
    GRADO_CHAR_WEISS = CHARACTER_CAELLACH,
    GRADO_CHAR_BOSS_NEWLYON = CHARACTER_RIEV,
    GRADO_CHAR_ARTUR = CHARACTER_ARTUR,
    GRADO_CHAR_SALEH = CHARACTER_SALEH,
    GRADO_CHAR_EWAN = CHARACTER_EWAN,
    GRADO_CHAR_CH09_DOCTOR = 0x98,
    GRADO_CHAR_CH09_RIOTER = 0x99,
    GRADO_CHAR_CH10_WITNESS = 0x9A,
    GRADO_CHAR_CH10_ASSASSIN = 0x9B,
    GRADO_CHAR_CH11_GRAIN_WAGON = 0x9C,
    GRADO_CHAR_CH11_RAIDER = 0x9D,
    GRADO_CHAR_CH12_SUMMON_SHADE = 0x9E,

    /* M5 (CH13..CH16) returning allies, bosses, Count Lund, & dedicated squad PIDs */
    GRADO_CHAR_TANA = CHARACTER_TANA,
    GRADO_CHAR_LARACHEL = CHARACTER_LARACHEL,
    GRADO_CHAR_DOZLA = CHARACTER_DOZLA,
    GRADO_CHAR_BOSS_CH14_VOSK = CHARACTER_BERAN,
    GRADO_CHAR_LUND = CHARACTER_PABLO,
    GRADO_CHAR_BOSS_CH15_HOLK = CHARACTER_ZONTA,
    GRADO_CHAR_CH13_WYVERN_OLD = 0x9F,
    GRADO_CHAR_CH13_REFUGEE = 0xA0,
    GRADO_CHAR_CH13_MONSTER = 0xA1,
    GRADO_CHAR_CH14_RESTORATIONIST = 0xA2,
    GRADO_CHAR_CH14_ELWIN = 0xA3,
    GRADO_CHAR_CH14_VILLAGE_REP = 0xA4,
    GRADO_CHAR_CH15_ENVOY = 0xA5,
    GRADO_CHAR_CH15_MILITIA = 0xA6,
    GRADO_CHAR_CH16_EVACUEE = 0xA7,
    GRADO_CHAR_CH16_FISSURE_FOE = 0xA8,

    /* M6 (CH17 / CH18 / CH18X / CH-FINAL) five fallen-general phantoms, BOSS-DREAM, & endgame squads */
    GRADO_CHAR_PHANTOM_VALTER   = CHARACTER_ORSON_CH5X,
    GRADO_CHAR_PHANTOM_SELENA   = CHARACTER_SELENA,
    GRADO_CHAR_PHANTOM_CAELLACH = CHARACTER_ORSON,
    GRADO_CHAR_PHANTOM_RIEV     = CHARACTER_MORVA,
    GRADO_CHAR_PHANTOM_GLEN     = CHARACTER_GLEN,
    GRADO_CHAR_BOSS_DREAM       = CHARACTER_LYON_FINAL,
    GRADO_CHAR_CH18_DELEGATE    = 0xA9,
    GRADO_CHAR_CH18_COUP_GUARD  = 0xAA,
    GRADO_CHAR_CH18X_ECHO       = 0xAB,
    GRADO_CHAR_CHFINAL_MED_NPC  = 0xAC,
    GRADO_CHAR_CHFINAL_ECHO_FOE = 0xAD,
};

/* Logical Grado chapter indices aligned 1:1 with grado_campaign_state.def.
 * Stock FE8 numbers CHAPTER_L_5X=5 and CHAPTER_L_5=6; Grado orders CH-05 at 5
 * and optional gaiden CH-05X at 6 so gPlaySt.chapterIndex matches #327 exactly. */
enum GradoChapterId
{
    GRADO_CHAPTER_CH05  = 5,
    GRADO_CHAPTER_CH05X = 6,
    GRADO_CHAPTER_CH06  = 7,
    GRADO_CHAPTER_CH07  = 8,
    GRADO_CHAPTER_CH08  = 9,
    GRADO_CHAPTER_CH09  = 10,
    GRADO_CHAPTER_CH10  = 11,
    GRADO_CHAPTER_CH11  = 12,
    GRADO_CHAPTER_CH12  = 13,
    GRADO_CHAPTER_CH13  = 14,
    GRADO_CHAPTER_CH14  = 15,
    GRADO_CHAPTER_CH15  = 16,
    GRADO_CHAPTER_CH16  = 17,
    GRADO_CHAPTER_CH17  = 18,
    GRADO_CHAPTER_CH18  = 19,
    GRADO_CHAPTER_CH18X = 20,
    GRADO_CHAPTER_CHFINAL = 21,
};

enum GradoDirectionChoice
{
    GRADO_DIR_UNSET     = 0,
    GRADO_DIR_CENTRAL   = 1,
    GRADO_DIR_AUTONOMY  = 2,
    GRADO_DIR_FOREIGN   = 3,
    GRADO_DIR_RECKONING = 4,
};

enum GradoLundOutcome
{
    GRADO_LUND_UNSET     = 0,
    GRADO_LUND_CAPTURED  = 1,
    GRADO_LUND_ESCAPED   = 2,
    GRADO_LUND_ABANDONED = 3,
};

enum GradoWyvernChoice
{
    GRADO_WYVERN_UNSET   = 0,
    GRADO_WYVERN_SHIELD  = 1,
    GRADO_WYVERN_ARMY    = 2,
    GRADO_WYVERN_DISBAND = 3,
};

enum GradoVillageChoice
{
    GRADO_VILLAGE_UNSET    = 0,
    GRADO_VILLAGE_SELF     = 1,
    GRADO_VILLAGE_GARRISON = 2,
    GRADO_VILLAGE_MEDIATE  = 3,
};

enum GradoRaustenMedChoice
{
    GRADO_RAUSTEN_MED_UNSET   = 0,
    GRADO_RAUSTEN_MED_FULL    = 1,
    GRADO_RAUSTEN_MED_LIMITED = 2,
    GRADO_RAUSTEN_MED_REFUSE  = 3,
};

enum GradoRaustenDataChoice
{
    GRADO_RAUSTEN_DATA_UNSET     = 0,
    GRADO_RAUSTEN_DATA_SURRENDER = 1,
    GRADO_RAUSTEN_DATA_JOINT     = 2,
    GRADO_RAUSTEN_DATA_RETAIN    = 3,
};

enum GradoMedNetLevel
{
    GRADO_MEDNET_UNSET  = 0,
    GRADO_MEDNET_STRONG = 1,
    GRADO_MEDNET_BASE   = 2,
    GRADO_MEDNET_WEAK   = 3,
};

enum GradoTruthChoice
{
    GRADO_TRUTH_UNSET   = 0,
    GRADO_TRUTH_FULL    = 1,
    GRADO_TRUTH_LIMITED = 2,
    GRADO_TRUTH_SEALED  = 3,
};

enum GradoRationChoice
{
    GRADO_RATION_UNSET    = 0,
    GRADO_RATION_CAPITAL  = 1,
    GRADO_RATION_FRONTIER = 2,
    GRADO_RATION_EVEN     = 3,
};

enum GradoRenaisChoice
{
    GRADO_RENAIS_UNSET   = 0,
    GRADO_RENAIS_FULL    = 1,
    GRADO_RENAIS_LIMITED = 2,
    GRADO_RENAIS_DECLINE = 3,
};

enum GradoSaltroadChoice
{
    GRADO_SALTROAD_UNSET    = 0,
    GRADO_SALTROAD_SUPPRESS = 1,
    GRADO_SALTROAD_CONCEDE  = 2,
    GRADO_SALTROAD_AUTONOMY = 3,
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
extern CONST_DATA struct ChapterEventGroup gGradoCh05Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh05xEvents;
extern CONST_DATA struct ChapterEventGroup gGradoCh06Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh07Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh08Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh09Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh10Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh11Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh12Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh13Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh14Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh15Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh16Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh17Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh18Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh18xEvents;
extern CONST_DATA struct ChapterEventGroup gGradoChFinalEvents;
extern CONST_DATA EventScr EventScr_GradoCh14_ChestOceanSeal[];
extern CONST_DATA EventScr EventScr_GradoCh15_ChestPhysic[];
extern CONST_DATA EventScr EventScr_GradoCh15_GameOverEnvoy[];
extern CONST_DATA EventScr EventScr_GradoCh15_DualChoice[];
extern CONST_DATA EventScr EventScr_GradoCh15_MidNegotiation[];
extern CONST_DATA EventScr EventScr_GradoCh15_TempleArrival[];
extern CONST_DATA EventScr EventScr_GradoCh15_DefeatAll[];
extern CONST_DATA EventScr EventScr_GradoCh15_PostAction[];
extern CONST_DATA EventScr EventScr_GradoCh16_ChestVault[];
extern CONST_DATA EventScr EventScr_GradoCh16_Turn4Quake[];
extern CONST_DATA EventScr EventScr_GradoCh16_WestEscape[];
extern CONST_DATA EventScr EventScr_GradoCh17_ChestGarm[];
extern CONST_DATA EventScr EventScr_GradoCh17_ChestGleipnir[];
extern CONST_DATA EventScr EventScr_GradoCh17_ChestRelic[];
extern CONST_DATA EventScr EventScr_GradoCh17_RoderichWithdraw[];
extern CONST_DATA EventScr EventScr_GradoCh17_CheckPhantomsDefeated[];
extern CONST_DATA EventScr EventScr_GradoCh18_CaptureRoderich[];
extern CONST_DATA EventScr EventScr_GradoCh18_LundTurnEscape[];
extern CONST_DATA EventScr EventScr_GradoCh18_LundEscapeArea[];
extern CONST_DATA EventScr EventScr_GradoCh18_FourWayPrompt[];
extern CONST_DATA EventScr EventScr_GradoCh18x_Chest[];
extern CONST_DATA EventScr EventScr_GradoCh00_GameOverAmelia[];
extern CONST_DATA EventScr EventScr_GradoCh01_VisitV1[];
extern CONST_DATA EventScr EventScr_GradoCh01_VisitV2[];
extern CONST_DATA EventScr EventScr_GradoCh02_GameOverAmelia[];
extern CONST_DATA EventScr EventScr_GradoCh02_RetreatDuessel[];
extern CONST_DATA EventScr EventScr_GradoCh02_OpenChest[];
extern CONST_DATA EventScr EventScr_GradoCh03_BaldricWithdraw[];
extern CONST_DATA EventScr EventScr_GradoCh04_VisitVillage[];
extern CONST_DATA EventScr EventScr_GradoCh04_OpenChest[];
extern CONST_DATA EventScr EventScr_GradoCh05_OpenLyonBox[];
extern CONST_DATA EventScr EventScr_GradoCh05_OpenChestElfire[];
extern CONST_DATA EventScr EventScr_GradoCh05_OpenChestGold[];
extern CONST_DATA EventScr EventScr_GradoCh05x_LetterA[];
extern CONST_DATA EventScr EventScr_GradoCh05x_OpenChest[];
extern CONST_DATA EventScr EventScr_GradoCh07_BaldricWithdraw[];
extern CONST_DATA EventScr EventScr_GradoCh08_OpenChest[];
extern CONST_DATA EventScr EventScr_GradoCh08_KrahlWithdraw[];
extern CONST_DATA EventScr EventScr_GradoCh10_ChestRing[];
extern CONST_DATA EventScr EventScr_GradoCh10_ChestGold[];
extern CONST_DATA EventScr EventScr_GradoCh10_WeissWithdraw[];
extern CONST_DATA EventScr EventScr_GradoCh12_ChestWhip[];
extern CONST_DATA EventScr EventScr_GradoCh12_ChestSeal[];
extern CONST_DATA EventScr EventScr_GradoCh12_ChestGold[];

/* Typed C hooks shared by event scripts and native M1 tests. */
int Grado_IsEasyMode(void);
int Grado_IsHardMode(void);
void Grado_RefreshMapUnits(void);
int Grado_IsUnitVisibleOnMap(u8 charId);
void Grado_SlotCIsUnitVisibleOnMap(void);
struct Unit * Grado_LoadUnitWithDifficulty(const struct UnitDefinition * def);
int Grado_LoadEnemyUnits(const struct UnitDefinition * defs);
int Grado_LoadUnitsSafe(const struct UnitDefinition * defs);
int GradoM3_LoadEnemyUnits(const struct UnitDefinition * defs, u8 chapterIndex);
int GradoM4_LoadEnemyUnits(const struct UnitDefinition * defs, u8 chapterIndex);
bool Grado_TryDispatchScriptedChest(s8 x, s8 y);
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
int GradoCh02_GetClosedArmoryHelpMsgId(void);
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

/* M3 (CH05 / CH05X / CH06 / CH07 / CH08) typed C hooks. */
void GradoCh05_InitOpeningState(void);
void GradoCh05_RecruitVera(void);
void GradoCh05_VisitSteward(void);
void GradoCh05_SalvageLyonBox(void);
void GradoCh05_OpenChestElfire(void);
void GradoCh05_OpenChestGold(void);
void GradoCh05_RecordOmenFlag(void);
void GradoCh05_CheckProximityOmen(void);
void GradoCh05_SpawnReinforceWave(int turnNumber);
int GradoCh05_IsCh05xUnlocked(void);
void GradoCh05_RecordClear(void);

void GradoCh05x_InitOpeningState(void);
void GradoCh05x_ReadLetterA(void);
void GradoCh05x_ReadLetterB(void);
void GradoCh05x_ReadFinalLetter(void);
void GradoCh05x_OpenChest(void);
void GradoCh05x_RecordPersuadeOmen(void);
void GradoCh05x_RecordClear(void);

void GradoCh06_InitOpeningState(void);
int GradoCh06_IsFranzAlive(void);
int GradoCh06_AreEnvoysSafe(void);
void GradoCh06_VisitNorthVillage(void);
void GradoCh06_VisitSouthVillage(void);
void GradoCh06_RecordOmenFlag(void);
void GradoCh06_SpawnReinforceWave(int turnNumber);
void GradoCh06_SelectPendingRenais(u16 choice);
u16 GradoCh06_GetPendingRenais(void);
int GradoCh06_ConfirmPendingRenais(int confirmed);
void GradoCh06_ApplyRenaisChoice(u16 choice);
void GradoCh06_RecordClear(void);

void GradoCh07_InitOpeningState(void);
int GradoCh07_IsCormagActive(void);
int GradoCh07_TalkOranByCormag(void);
int GradoCh07_TryRecruitFalk(void);
void GradoCh07_RecordOmenFlag(void);
void GradoCh07_MarkBaldricWithdrawing(void);
void GradoCh07_WithdrawBaldric(void);
void GradoCh07_SpawnReinforceWave(int turnNumber);
void GradoCh07_RecordClear(void);

void GradoCh08_InitOpeningState(void);
int GradoCh08_IsHalricAlive(void);
void GradoCh08_RecruitHalric(void);
void GradoCh08_VisitVillage(void);
void GradoCh08_OpenChest(void);
void GradoCh08_SeizeTaxPost(void);
void GradoCh08_RecordOmenFlag(void);
void GradoCh08_MarkKrahlWithdrawing(void);
void GradoCh08_WithdrawKrahl(void);
void GradoCh08_SpawnReinforceWave(int turnNumber);
void GradoCh08_SelectPendingSaltroad(u16 choice);
u16 GradoCh08_GetPendingSaltroad(void);
int GradoCh08_ConfirmPendingSaltroad(int confirmed);
void GradoCh08_ApplySaltroadChoice(u16 choice);
void GradoCh08_RecordClear(void);

/* M4 (CH09..CH12) typed C hooks. */
void GradoCh09_InitOpeningState(void);
void GradoCh09_RecruitElna(void);
void GradoCh09_RecruitArtur(void);
void GradoCh09_VisitVillage(void);
void GradoCh09_VisitReliefStation(void);
int GradoCh09_IsShopOpen(void);
void GradoCh09_RetakeDepot(void);
void GradoCh09_ResetDepotFlagIfUnretaken(void);
void GradoCh09_RecordOmenFlag(void);
u16 GradoCh09_ComputeMedicalNetwork(void);
void GradoCh09_RecordClear(void);

void GradoCh10_InitOpeningState(void);
void GradoCh10_OpenChestRing(void);
void GradoCh10_OpenChestGold(void);
void GradoCh10_NamePhantom(void);
void GradoCh10_MarkWeissWithdraw(void);
void GradoCh10_WithdrawWeiss(void);
void GradoCh10_SelectPendingTruth(u16 choice);
int GradoCh10_ConfirmPendingTruth(int confirmed);
void GradoCh11_SelectPendingRation(u16 choice);
int GradoCh11_ConfirmPendingRation(int confirmed);
int GradoCh10_CountAliveWitnesses(void);
void GradoCh10_ApplyTruthChoice(u16 choice);
void GradoCh10_RecordClear(void);

#define GRADO_AI_B_ESCORT_DEST 0x13
#define GRADO_AI_C_NO_RECOVERY 0x04

void GradoCh11_InitOpeningState(void);
void GradoCh11_PayPostPrepSubsidy(void);
int GradoCh11_GetMedNetWagonHp(void);
int GradoCh11_IsGrainDelivered(void);
void GradoCh11_CheckGrainDelivered(void);
int GradoCh11_RecordAutonomousWagonDelivery(void);
int GradoCh11_IsConvoyLost(void);
void GradoCh11_CheckConvoyLoss(void);
void GradoCh11_ResetDeliveryAreaIfUndelivered(void);
void GradoCh11_RelievePeninsula(void);
void GradoCh11_RelieveSouth(void);
void GradoCh11_RecordKrahlDead(void);
void GradoCh11_ApplyRationChoice(u16 choice);
void GradoCh11_RecordClear(void);

void GradoCh12_InitOpeningState(void);
void GradoCh12_SummonPhantomWave(int turnNumber);
void GradoCh12_OpenChestWhip(void);
void GradoCh12_OpenChestSeal(void);
void GradoCh12_OpenChestGold(void);
int GradoCh12_CountActiveCoreAxes(void);
void GradoCh12_RecordClear(void);

/* M5 (CH13..CH16) typed C hooks. */
void GradoCh13_InitOpeningState(void);
void GradoCh13_PersuadeOldGuard(void);
void GradoCh13_CheckSealRuin(void);
void GradoCh13_ResetRuinFlagIfUnsealed(void);
void GradoCh13_SpawnFiniteSurge(int turnNumber);
void GradoCh13_VisitVillage(void);
void GradoCh13_RecordOmen(void);
int GradoCh13_CountAliveRefugees(void);
void GradoCh13_ApplyWyvernChoice(u16 choice);
void GradoCh13_SelectPendingWyvern(u16 choice);
int GradoCh13_ConfirmPendingWyvern(int confirmed);
void GradoCh13_RecordClear(void);

void GradoCh14_InitOpeningState(void);
void GradoCh14_VisitVillage(void);
void GradoCh14_OpenChestOceanSeal(void);
void GradoCh14_ApplyVillageChoice(u16 choice);
void GradoCh14_SelectPendingVillage(u16 choice);
int GradoCh14_ConfirmPendingVillage(int confirmed);
void GradoCh14_RecordClear(void);

void GradoCh15_InitOpeningState(void);
int GradoCh15_IsShopOpen(void);
int GradoCh15_IsEnvoyAlive(void);
int GradoCh15_IsEnvoyAtTemple(void);
int GradoCh15_HasEnvoyArrivedAtTemple(void);
void GradoCh15_CheckEscortOutcome(void);
void GradoCh15_CheckEndingEscortArrived(void);
void GradoCh15_CheckDefeatAllEscort(void);
void GradoCh15_CheckPostAction(void);
void GradoCh15_CheckTempleArrival(void);
void GradoCh15_OpenChestPhysic(void);
void GradoCh15_RecordOmen(void);
void GradoCh15_ApplyRaustenMedChoice(u16 choice);
void GradoCh15_ApplyRaustenDataChoice(u16 choice);
void GradoCh15_SelectPendingMed(u16 choice);
int GradoCh15_ConfirmPendingMed(int confirmed);
void GradoCh15_SelectPendingData(u16 choice);
int GradoCh15_ConfirmPendingData(int confirmed);
void GradoCh15_RecordClear(void);

int GradoCh16_ComputeEvacueeHp(void);
void GradoCh16_InitOpeningState(void);
void GradoCh16_ForecastQuake(void);
void GradoCh16_TriggerAftershock(void);
void GradoCh16_ClaimArmory(void);
void GradoCh16_ResetArmoryFlagIfUnclaimed(void);
void GradoCh16_OpenChestVault(void);
int GradoCh16_CountEvacuated(void);
void GradoCh16_EvacuateOneSquad(struct Unit * evac);
int GradoCh16_RecordAutonomousEvacueeEscape(void);
void GradoCh16_CheckWestEscape(void);
void GradoCh16_ResetEscapeFlag(void);
void GradoCh16_RecordClear(void);

s8 GradoAi_DecideEscortMove(const void * arg);

/* M6 (CH17 / CH18 / CH18X / CH-FINAL) typed C hooks. */
void GradoCh17_InitOpeningState(void);
void GradoCh17_ReadPrayerStele(void);
void GradoCh17_OpenChestGarm(void);
void GradoCh17_OpenChestGleipnir(void);
void GradoCh17_OpenChestRelic(void);
void GradoCh17_MarkRoderichWithdraw(void);
void GradoCh17_WithdrawRoderich(void);
void GradoCh17_AreAllPhantomsDefeated(void);
void GradoCh17_RecordClear(void);

void GradoCh18_InitOpeningState(void);
void GradoCh18_FreeElwin(void);
int GradoCh18_CountAliveDelegates(void);
void GradoCh18_ResolveRoderich(u16 outcome);
void GradoCh18_ResolveLund(u16 outcome);
int GradoCh18_CaptureRoderich(void);
void GradoCh18_DeclineCaptureRoderich(void);
int GradoCh18_TryLundFailedEscape(void);
int GradoCh18_CheckLundEscapeArea(void);
void GradoCh18_ApplyDirectionChoice(u16 choice);
void GradoCh18_SelectPendingDir(u16 choice);
int GradoCh18_ConfirmPendingDir(int confirmed);
int GradoCh18_IsCh18xUnlocked(void);
void GradoCh18_QueryShrineUnlock(void);
void GradoCh18_RecordClear(void);

void GradoCh18x_InitOpeningState(void);
void GradoCh18x_EnforcePreRetreat(void);
int GradoCh18x_IsCompanionPresent(u8 charId, enum GradoStateSymbol retreatSym);
int GradoCh18x_PrepareResponse(int idx);
void GradoCh18x_CommitResponse(int idx);
void GradoCh18x_RecordResponse(int idx);
void GradoCh18x_OpenChest(void);
void GradoCh18x_RecordCollapseWarn(void);
void GradoCh18x_RecordClear(void);

void GradoChFinal_InitOpeningState(void);
void GradoChFinal_CheckDirectionSet(void);
void GradoChFinal_RecordSealAndEnding(void);
void GradoChFinal_ReadTransition(void);
void GradoChFinal_ReadLegitimacy(void);
void GradoChFinal_ReadRenais(void);
void GradoChFinal_ReadWyvern(void);
void GradoChFinal_ReadSaltroad(void);
void GradoChFinal_ReadTruth(void);
void GradoChFinal_ReadRation(void);
void GradoChFinal_ReadVillage(void);
void GradoChFinal_ReadRaustenMed(void);
void GradoChFinal_ReadRaustenData(void);
void GradoChFinal_ReadRoderich(void);
void GradoChFinal_ReadLund(void);
void GradoChFinal_ReadCh18xOpen(void);
void GradoChFinal_ReadRetreatDuessel(void);
void GradoChFinal_ReadRetreatKnoll(void);
void GradoChFinal_ReadRetreatCormag(void);
void GradoChFinal_ReadRetreatNatasha(void);

#endif /* GUARD_GRADO_ROSTER_H */
