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
        .chapter = CHAPTER_L_2,
        .flag = EVFLAG_GAMEOVER,
        .msg = 0,
        .event = EventScr_GradoCh02_GameOverAmelia,
    },
    {
        .pid = GRADO_CHAR_AMELIA,
        .route = CHAPTER_MODE_ANY,
        .chapter = 0xFF,
        .flag = EVFLAG_GAMEOVER,
        .msg = 0,
        .event = EventScr_GradoCh00_GameOverAmelia,
    },
    /* Core retirement: Duessel & Natasha retire without Game Over. */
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
        .chapter = CHAPTER_L_2,
        .flag = 0,
        .msg = 0,
        .event = EventScr_GradoCh02_RetreatDuessel,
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
        .chapter = CHAPTER_L_2,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_RETREAT_NATASHA,
    },
    /* CH-02 ordinary allies & civic NPC defeat quotes (permanent death / degradation, no Game Over). */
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
        .chapter = 0xFF,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_DEATH_ORDINARY_REVA,
    },
    {
        .pid = GRADO_CHAR_INGRID,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_2,
        .flag = 0,
        .msg = GRADO_MSG_SCN_CH02_DEATH_ORDINARY_INGRID,
    },
    /* CH-00 and CH-02 bosses. */
    {
        .pid = GRADO_CHAR_BOSS_CH00_RAIDER,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_PROLOGUE,
        .flag = EVFLAG_DEFEAT_BOSS,
        .msg = GRADO_MSG_SCN_CH00_END_01_PART1,
    },
    {
        .pid = GRADO_CHAR_BOSS_CH02_DRUS,
        .route = CHAPTER_MODE_ANY,
        .chapter = CHAPTER_L_2,
        .flag = EVFLAG_DEFEAT_BOSS,
        .msg = GRADO_MSG_SCN_CH02_BATTLE_DRUS_PART3,
    },
    {
        .pid = 0xFFFF,
    },
};
