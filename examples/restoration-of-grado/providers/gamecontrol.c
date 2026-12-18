#include "global.h"
#include "gamecontrol.h"
#include "EAstdlib.h"
#include "ending_credits.h"
#include "ending_details.h"

/* Function-like macro leaves PROC_CALL(CallGameEndingEvent) in gProcScr_GameControl
 * pointing to our project override below while renaming the stock definition. */
#define CallGameEndingEvent(proc) GradoNative_CallGameEndingEvent(proc)
#include "../../../src/gamecontrol.c"
#undef CallGameEndingEvent

static CONST_DATA EventScr EventScr_Grado_GameEnd[] = {
    EVBIT_F(2)
    ASMC(BMapDispSuspend)
    MUSC(SONG_FLY_WITH_THE_BREEZE)
    ASMC(StartEndingCredits)
    STAL(90)
    ASMC(StartEndingTurnRecordScreen)
    STAL(1)
    ASMC(StartCharacterEndings)
    STAL(60)
    MNTS(0x0)
    ENDA
};

/* Restoration of Grado runs in CHAPTER_MODE_COMMON (1), where stock CallGameEndingEvent
 * dispatches no ending script at all. Route MNC4 cleanly into real staff credits, turn
 * records, Fin screen, and completion flag without vanilla Eirika/Ephraim cutscenes. */
void CallGameEndingEvent(ProcPtr proc)
{
    StartBattleMap(proc);
    ForceScreenToBlack();
    CallEvent((const u16 *)EventScr_Grado_GameEnd, EV_EXEC_CUTSCENE);
    SetFlag(EVFLAG_HIDE_BLINKING_ICON);
}
