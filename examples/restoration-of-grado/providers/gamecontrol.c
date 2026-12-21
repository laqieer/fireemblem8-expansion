#include "global.h"
#include "gamecontrol.h"
#include "EAstdlib.h"
#include "ending_credits.h"
#include "ending_details.h"

/* Function-like macros leave PROC_CALL(...) entries in gProcScr_GameControl
 * pointing to our project overrides below while renaming the stock definitions. */
#define CallGameEndingEvent(proc) GradoNative_CallGameEndingEvent(proc)
#define GameCtrlStartIntroMonologue(proc) GradoNative_GameCtrlStartIntroMonologue(proc)
#include "../../../src/gamecontrol.c"
#undef GameCtrlStartIntroMonologue
#undef CallGameEndingEvent

/* Restoration of Grado continues as a post-war sequel after vanilla FE8's
 * Sacred Stones legend. Bypass stock StartIntroMonologue (gProcScr_OpSubtitle)
 * so New Game flows directly into EventScrWM_Prologue_Beginning -> CH-00.
 * SaveMenu already fades out via NewFadeOut(4) and WorldMap_Init resets all
 * BG/palette/display state and fades menu BGM. */
void GameCtrlStartIntroMonologue(struct GameCtrlProc * proc)
{
    (void)proc;
}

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
