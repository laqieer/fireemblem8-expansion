#include "global.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/event-flags.h"
#include "constants/msg.h"
#include "../include/grado_roster.h"

CONST_DATA struct BattleTalkExtEnt gBattleTalkList[] = {
    /* CH-00: BOSS-CH00-RAIDER battle quotes (Amelia, Duessel, other). */
    {
        .pidA = GRADO_CHAR_AMELIA,
        .pidB = GRADO_CHAR_BOSS_CH00_RAIDER,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH00_BATTLE_RAIDER_AMELIA,
    },
    {
        .pidA = GRADO_CHAR_DUESSEL,
        .pidB = GRADO_CHAR_BOSS_CH00_RAIDER,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH00_BATTLE_RAIDER_DUESSEL,
    },
    {
        .pidA = GRADO_CHAR_BOSS_CH00_RAIDER,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH00_BATTLE_RAIDER_OTHER,
    },
    {
        .pidB = GRADO_CHAR_BOSS_CH00_RAIDER,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH00_BATTLE_RAIDER_OTHER,
    },
    /* CH-02: BOSS-CH02-DRUS battle quotes (Duessel when active, otherwise generic in both directions). */
    {
        .pidA = GRADO_CHAR_DUESSEL,
        .pidB = GRADO_CHAR_BOSS_CH02_DRUS,
        .chapter = CHAPTER_L_2,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH02_BATTLE_DRUS_DUESSEL,
    },
    {
        .pidA = GRADO_CHAR_BOSS_CH02_DRUS,
        .chapter = CHAPTER_L_2,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH02_BATTLE_DRUS_OTHER,
    },
    {
        .pidB = GRADO_CHAR_BOSS_CH02_DRUS,
        .chapter = CHAPTER_L_2,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH02_BATTLE_DRUS_OTHER,
    },
    /* CH-01: BOSS-CH01-GARR battle quotes (Amelia, bidirectional generic). */
    {
        .pidA = GRADO_CHAR_AMELIA,
        .pidB = GRADO_CHAR_BOSS_CH01_GARR,
        .chapter = CHAPTER_L_1,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH01_BATTLE_GARR_AMELIA,
    },
    {
        .pidA = GRADO_CHAR_BOSS_CH01_GARR,
        .chapter = CHAPTER_L_1,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH01_BATTLE_GARR_OTHER,
    },
    {
        .pidB = GRADO_CHAR_BOSS_CH01_GARR,
        .chapter = CHAPTER_L_1,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH01_BATTLE_GARR_OTHER,
    },
    /* CH-03: Baldric battle quotes (Cormag, bidirectional generic). */
    {
        .pidA = GRADO_CHAR_CORMAG,
        .pidB = GRADO_CHAR_BALDRIC,
        .chapter = CHAPTER_L_3,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH03_BATTLE_BALDRIC_CORMAG,
    },
    {
        .pidA = GRADO_CHAR_BALDRIC,
        .chapter = CHAPTER_L_3,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH03_BATTLE_BALDRIC_OTHER,
    },
    {
        .pidB = GRADO_CHAR_BALDRIC,
        .chapter = CHAPTER_L_3,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH03_BATTLE_BALDRIC_OTHER,
    },
    /* CH-04: BOSS-CH04-HAGEN battle quotes (Amelia, bidirectional generic). */
    {
        .pidA = GRADO_CHAR_AMELIA,
        .pidB = GRADO_CHAR_BOSS_CH04_HAGEN,
        .chapter = CHAPTER_L_4,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH04_BATTLE_HAGEN_AMELIA,
    },
    {
        .pidA = GRADO_CHAR_BOSS_CH04_HAGEN,
        .chapter = CHAPTER_L_4,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH04_BATTLE_HAGEN_OTHER,
    },
    {
        .pidB = GRADO_CHAR_BOSS_CH04_HAGEN,
        .chapter = CHAPTER_L_4,
        .flag = EVFLAG_BATTLE_QUOTES,
        .msg = GRADO_MSG_SCN_CH04_BATTLE_HAGEN_OTHER,
    },
    {
        .pidA = 0xFFFF,
        .chapter = 0x00,
        .msg = 0x0000,
    },
};

CONST_DATA struct DefeatTalkEnt gDefeatTalkList[] = {
    /* Only Amelia's defeat sets EVFLAG_GAMEOVER (0x65); conditional defeat events
     * append Duessel's response only when Duessel is active while preserving Game Over. */
    {
        .pid = GRADO_CHAR_AMELIA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = EVFLAG_GAMEOVER,
        .msg = 0,
        .event = EventScr_GradoCh00_GameOverAmelia,
    },
    {
        .pid = GRADO_CHAR_AMELIA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_1,
        .flag = EVFLAG_GAMEOVER,
        .msg = GRADO_MSG_SCN_CH01_GAMEOVER_AMELIA,
    },
    {
        .pid = GRADO_CHAR_AMELIA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_2,
        .flag = EVFLAG_GAMEOVER,
        .msg = 0,
        .event = EventScr_GradoCh02_GameOverAmelia,
    },
    {
        .pid = GRADO_CHAR_AMELIA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_3,
        .flag = EVFLAG_GAMEOVER,
        .msg = GRADO_MSG_SCN_CH03_GAMEOVER_AMELIA,
    },
    {
        .pid = GRADO_CHAR_AMELIA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_4,
        .flag = EVFLAG_GAMEOVER,
        .msg = GRADO_MSG_SCN_CH04_GAMEOVER_AMELIA,
    },
    {
        .pid = GRADO_CHAR_AMELIA,
        .route = CHAPTER_MODE_ANY,
        .chapter = 0xFF,
        .flag = EVFLAG_GAMEOVER,
        .msg = 0,
        .event = EventScr_GradoCh00_GameOverAmelia,
    },
    /* Four-axis core retirement: Duessel, Natasha, Knoll, Cormag retire without Game Over. */
    {
        .pid = GRADO_CHAR_DUESSEL,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH00_RETREAT_DUESSEL,
    },
    {
        .pid = GRADO_CHAR_DUESSEL,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_1,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH01_RETREAT_DUESSEL,
    },
    {
        .pid = GRADO_CHAR_DUESSEL,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_2,
        .flag = 0,
        .msg = 0,
        .event = EventScr_GradoCh02_RetreatDuessel,
    },
    {
        .pid = GRADO_CHAR_DUESSEL,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_3,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH03_RETREAT_DUESSEL,
    },
    {
        .pid = GRADO_CHAR_DUESSEL,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_4,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH04_RETREAT_DUESSEL,
    },
    {
        .pid = GRADO_CHAR_NATASHA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH00_RETREAT_NATASHA,
    },
    {
        .pid = GRADO_CHAR_NATASHA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_1,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH01_RETREAT_NATASHA,
    },
    {
        .pid = GRADO_CHAR_NATASHA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_2,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_RETREAT_NATASHA,
    },
    {
        .pid = GRADO_CHAR_NATASHA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_3,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH03_RETREAT_NATASHA,
    },
    {
        .pid = GRADO_CHAR_NATASHA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_4,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH04_RETREAT_NATASHA,
    },
    {
        .pid = GRADO_CHAR_KNOLL,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_3,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH03_RETREAT_KNOLL,
    },
    {
        .pid = GRADO_CHAR_KNOLL,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_4,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH04_RETREAT_KNOLL,
    },
    {
        .pid = GRADO_CHAR_CORMAG,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_3,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH03_RETREAT_CORMAG,
    },
    {
        .pid = GRADO_CHAR_CORMAG,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_4,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH04_RETREAT_CORMAG,
    },
    /* Ordinary allies & civic NPC defeat quotes (permanent death / degradation, no Game Over). */
    {
        .pid = GRADO_CHAR_ODO,
        .route = CHAPTER_MODE_ANY,
        .chapter = 0xFF,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_DEATH_ORDINARY_ODO,
    },
    {
        .pid = GRADO_CHAR_PERRIN,
        .route = CHAPTER_MODE_ANY,
        .chapter = 0xFF,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_DEATH_ORDINARY_PERRIN,
    },
    {
        .pid = GRADO_CHAR_REVA,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_1,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH01_DEATH_REVA,
    },
    {
        .pid = GRADO_CHAR_REVA,
        .route = CHAPTER_MODE_ANY,
        .chapter = 0xFF,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_DEATH_ORDINARY_REVA,
    },
    {
        .pid = GRADO_CHAR_REIN,
        .route = CHAPTER_MODE_ANY,
        .chapter = 0xFF,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH04_DEATH_REIN,
    },
    {
        .pid = GRADO_CHAR_INGRID,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_2,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_DEATH_ORDINARY_INGRID,
    },
    /* Early-campaign bosses (CH-00..CH-04; Baldric withdraws via CH-03 event rather than dying). */
    {
        .pid = GRADO_CHAR_BOSS_CH00_RAIDER,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = EVFLAG_DEFEAT_BOSS,
        .msg = GRADO_MSG_SCN_CH00_END_01_PART1,
    },
    {
        .pid = GRADO_CHAR_BOSS_CH01_GARR,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_1,
        .flag = EVFLAG_DEFEAT_BOSS,
        .msg = GRADO_MSG_SCN_CH01_BATTLE_GARR_DEFEAT,
    },
    {
        .pid = GRADO_CHAR_BOSS_CH02_DRUS,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_2,
        .flag = EVFLAG_DEFEAT_BOSS,
        .msg = GRADO_MSG_SCN_CH02_BATTLE_DRUS_PART3,
    },
    {
        .pid = GRADO_CHAR_BALDRIC,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_3,
        .flag = 0,
        .msg = 0,
        .event = EventScr_GradoCh03_BaldricWithdraw,
    },
    {
        .pid = GRADO_CHAR_BOSS_CH04_HAGEN,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_4,
        .flag = EVFLAG_DEFEAT_BOSS,
        .msg = GRADO_MSG_SCN_CH04_BATTLE_HAGEN_DEFEAT,
    },
    {
        .pid = 0xFFFF,
    },
};
