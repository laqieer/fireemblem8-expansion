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
        && gActiveUnit != NULL
        && gActiveUnit->pCharacterData != NULL
        && UNIT_FACTION(gActiveUnit) == FACTION_GREEN)
    {
        if (gPlaySt.chapterIndex == CHAPTER_L_4)
            GradoCh04_RecordAutonomousCivilianEscape(gActiveUnit->pCharacterData->number);
        else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH11
                 && gActiveUnit->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON)
            GradoCh11_RecordAutonomousWagonDelivery();
        else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH16
                 && gActiveUnit->pCharacterData->number == GRADO_CHAR_CH16_EVACUEE)
            GradoCh16_RecordAutonomousEvacueeEscape();
    }

    return GradoNative_AiEscapeAction(proc);
}
