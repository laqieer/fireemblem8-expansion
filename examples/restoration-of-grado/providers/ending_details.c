#include "global.h"
#include "bmreliance.h"
#include "bmunit.h"
#include "ending_details.h"
#include "constants/characters.h"
#include "constants/msg.h"
#include "../include/grado_ending_rules.h"

#define gCharacterEndings_Eirika GradoNative_gCharacterEndings_Eirika
#define gCharacterEndings_Ephraim GradoNative_gCharacterEndings_Ephraim
#define gCharacterEndingsByRoute GradoNative_gCharacterEndingsByRoute
#define gCharacterEndingTitleLut GradoNative_gCharacterEndingTitleLut
#define CharacterEnding_Init GradoNative_CharacterEnding_Init
#define DoesUnitHavePairedEnding GradoNative_DoesUnitHavePairedEnding
#define LoadNextCharacterEnding GradoNative_LoadNextCharacterEnding
#define gProcScr_CharacterEndings GradoNative_gProcScr_CharacterEndings
#define StartCharacterEndings GradoNative_StartCharacterEndings
#include "../../../src/ending_details.c"
#undef gCharacterEndings_Eirika
#undef gCharacterEndings_Ephraim
#undef gCharacterEndingsByRoute
#undef gCharacterEndingTitleLut
#undef CharacterEnding_Init
#undef DoesUnitHavePairedEnding
#undef LoadNextCharacterEnding
#undef gProcScr_CharacterEndings
#undef StartCharacterEndings

struct CharacterEndingEnt CONST_DATA gCharacterEndings_Eirika[] =
{
#define GRADO_EMIT_CHARACTER_ENDINGS
#include "grado_support_tables.inc"
#undef GRADO_EMIT_CHARACTER_ENDINGS
    { CHARACTER_ENDING_NONE, CHARACTER_NONE, CHARACTER_NONE, 0 },
};

struct CharacterEndingEnt CONST_DATA gCharacterEndings_Ephraim[] =
{
#define GRADO_EMIT_CHARACTER_ENDINGS
#include "grado_support_tables.inc"
#undef GRADO_EMIT_CHARACTER_ENDINGS
    { CHARACTER_ENDING_NONE, CHARACTER_NONE, CHARACTER_NONE, 0 },
};

struct CharacterEndingEnt * CONST_DATA gCharacterEndingsByRoute[] =
{
    gCharacterEndings_Eirika,
    gCharacterEndings_Ephraim,
};

struct EndingTitleEnt CONST_DATA gCharacterEndingTitleLut[] =
{
    { GRADO_CHAR_AMELIA,  GRADO_MSG_UI_NAME_CHAR_AMELIA },
    { GRADO_CHAR_DUESSEL, GRADO_MSG_UI_NAME_CHAR_DUESSEL },
    { GRADO_CHAR_KNOLL,   GRADO_MSG_UI_NAME_CHAR_KNOLL },
    { GRADO_CHAR_CORMAG,  GRADO_MSG_UI_NAME_CHAR_CORMAG },
    { GRADO_CHAR_NATASHA, GRADO_MSG_UI_NAME_CHAR_NATASHA },
    { GRADO_CHAR_ODO,     GRADO_MSG_UI_NAME_CHAR_ODO },
    { GRADO_CHAR_REVA,    GRADO_MSG_UI_NAME_CHAR_REVA },
    { GRADO_CHAR_REIN,    GRADO_MSG_UI_NAME_CHAR_REIN },
    { GRADO_CHAR_ELNA,    GRADO_MSG_UI_NAME_CHAR_ELNA },
    { GRADO_CHAR_FALK,    GRADO_MSG_UI_NAME_CHAR_FALK },
    { GRADO_CHAR_PERRIN,  GRADO_MSG_UI_NAME_CHAR_PERRIN },
    { GRADO_CHAR_VERA,    GRADO_MSG_UI_NAME_CHAR_VERA },
    { GRADO_CHAR_HALRIC,  GRADO_MSG_UI_NAME_CHAR_HALRIC },
    { CHARACTER_GERIK,    MSG_7FB },
    { CHARACTER_TETHYS,   MSG_7FD },
    { CHARACTER_MARISA,   MSG_7FF },
    { CHARACTER_VANESSA,  MSG_7DF },
    { CHARACTER_FRANZ,    MSG_7DB },
    { CHARACTER_NEIMI,    MSG_7E3 },
    { CHARACTER_COLM,     MSG_7E5 },
    { CHARACTER_SALEH,    MSG_801 },
    { CHARACTER_EWAN,     MSG_803 },
    { CHARACTER_ARTUR,    MSG_7F9 },
    { CHARACTER_LARACHEL, MSG_805 },
    { CHARACTER_DOZLA,    MSG_807 },
    { CHARACTER_TANA,     MSG_815 },
    { CHARACTER_NONE,     0 },
};

void CharacterEnding_Init(struct CharacterEndingProc * proc)
{
    SetupBackgrounds(NULL);
    ResetFaces();
    SetupCharacterEndingGfx();
    SetDefaultColorEffects();

    proc->unk_2e = 0;

    CpuFill16(0, proc->pidShownFlags, sizeof(proc->pidShownFlags));

    switch (gPlaySt.chapterModeIndex)
    {
        case CHAPTER_MODE_COMMON:
        case CHAPTER_MODE_EIRIKA:
            proc->pCharacterEnding = gCharacterEndingsByRoute[0];
            break;

        case CHAPTER_MODE_EPHRAIM:
            proc->pCharacterEnding = gCharacterEndingsByRoute[1];
            break;
    }

    proc->pCharacterEndingBkp = proc->pCharacterEnding;
}

bool DoesUnitHavePairedEnding(struct CharacterEndingEnt * pairingEnt, struct Unit * unit)
{
    return GradoEnding_DoesUnitHavePairedEnding(pairingEnt, unit);
}

void LoadNextCharacterEnding(struct CharacterEndingProc * proc)
{
    const struct CharacterEndingEnt * selected = GradoEnding_SelectNextEntry(
        proc->pCharacterEnding,
        proc->pCharacterEndingBkp,
        proc->pidShownFlags,
        &proc->unitA,
        &proc->unitB);

    proc->pCharacterEnding = (struct CharacterEndingEnt *)selected;
    if (selected->type == CHARACTER_ENDING_NONE)
    {
        Proc_Goto(proc, 100);
    }
}

struct ProcCmd CONST_DATA gProcScr_CharacterEndings[] =
{
    PROC_YIELD,

    PROC_CALL(CharacterEnding_Init),
    PROC_CALL(LoadNextCharacterEnding),

PROC_LABEL(0),
    PROC_CALL(CharacterEnding_0),
    PROC_CALL_ARG(NewFadeIn, 4),
    PROC_WHILE(FadeInExists),

    PROC_CALL(CharacterEnding_StartBattleDisplay),

    PROC_SLEEP(30),
    PROC_CALL(CharacterEnding_StartBattleDisplayText),
    PROC_SLEEP(114),

PROC_LABEL(99),
    PROC_CALL(LoadNextCharacterEnding),

    PROC_CALL_ARG(NewFadeOut, 4),
    PROC_WHILE(FadeOutExists),

    PROC_GOTO(0),

PROC_LABEL(100),
    PROC_CALL_ARG(_FadeBgmOut, 7),

    PROC_CALL_ARG(NewFadeOut, 2),
    PROC_WHILE(FadeOutExists),

    PROC_CALL(CharacterEnding_End),

    PROC_END,
};

void StartCharacterEndings(ProcPtr parent)
{
    Proc_StartBlocking(gProcScr_CharacterEndings, parent);
}
