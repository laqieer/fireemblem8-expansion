#include "global.h"

/*
 * Forward-declare our override before including src/cp_perform.c.
 * A function-like macro renames only the upstream declaration/definition
 * `AiEscapeAction(...)` while leaving `proc->func = AiEscapeAction;` inside
 * `CpPerform_PerformAction` bound to our override below.
 */
struct CpPerformProc;
s8 AiEscapeAction(struct CpPerformProc * proc);

#define AiEscapeAction(arg) GradoNative_AiEscapeAction(arg)
#include "../../../src/cp_perform.c"
#undef AiEscapeAction

#include "constants/chapters.h"
#include "../include/grado_roster.h"

s8 AiEscapeAction(struct CpPerformProc * proc)
{
    if (!MuExistsActive()
        && gPlaySt.chapterIndex == CHAPTER_L_4
        && gActiveUnit != NULL
        && gActiveUnit->pCharacterData != NULL
        && UNIT_FACTION(gActiveUnit) == FACTION_GREEN)
    {
        GradoCh04_RecordAutonomousCivilianEscape(gActiveUnit->pCharacterData->number);
    }

    return GradoNative_AiEscapeAction(proc);
}
