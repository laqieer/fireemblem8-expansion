#include "global.h"
#include "constants/msg.h"

#include "../include/grado_static_guide_events.h"

#ifdef GRADO_MSG_SCN_WM_PROLOGUE_OP
#define EventScrWM_Prologue_Beginning GradoNative_EventScrWM_Prologue_Beginning
#endif
#include "../../../src/events_wm.c"
#ifdef GRADO_MSG_SCN_WM_PROLOGUE_OP
#undef EventScrWM_Prologue_Beginning

/* Restoration of Grado sequel World Map Intro OP (5 beats, 4 BreakTalk/TEXTCONT
 * pauses, Amelia lord sprite anchored on WM_NODE_BorderMulan so New Game enters
 * CH-00 / CHAPTER_L_PROLOGUE, synced Magvel highlights & staggered portraits). */
CONST_DATA EventScr EventScrWM_Prologue_Beginning[] = {
    EVBIT_MODIFY(0x1)
    WmEvtNoFade
    WM_SPAWNLORD(WM_MU_0, CHARACTER_AMELIA, WM_NODE_BorderMulan)
    WM_CENTERCAMONLORD(WM_MU_0)
    MUSCFAST(SONG_SILENT)
    STAL(32)
    MUSC(SONG_THE_BEGINNING)
    WM_SHOWDRAWNMAP(0, 0, 0x10)
    STAL(2)
    WM_FADEOUT(0)
    WM_TEXTDECORATE
    EVBIT_MODIFY(0x0)
    STAL(45)
    WM_SHOWTEXTWINDOW(40, 0x0001)
    WM_WAITFORTEXT
    WM_TEXTSTART
    WM_TEXT(GRADO_MSG_SCN_WM_PROLOGUE_OP, 0)

    /* Beat 1 -> Beat 2: Pan to Renais, show Eirika & Ephraim */
    TEXTEND
    WM_MOVECAM2(0, 0, 0, 24, 48, 0)
    STAL(48)
    WM_SHOWPORTRAIT(0, 0x0002, 0x02BC, 0)
    STAL(32)
    WM_SHOWPORTRAIT(1, 0x0014, 0x0534, 0)
    STAL(32)
    WM_HIGHLIGHT(WM_NATION_Renais)
    TEXTCONT

    /* Beat 2 -> Beat 3: Clear Renais, pan to shattered Grado */
    TEXTEND
    STAL(20)
    WM_HIGHLIGHTCLEAR1(WM_NATION_Renais)
    WM_HIGHLIGHTCLEAR2(WM_NATION_Renais)
    WM_CLEARPORTRAIT(0, 0x0100, 0)
    STAL(32)
    WM_CLEARPORTRAIT(1, 0x0200, 0)
    STAL(32)
    WM_MOVECAM2(0, 24, 0, 48, 48, 0)
    STAL(48)
    WM_HIGHLIGHT(WM_NATION_Grado)
    WM_PLACEDOT(0, 0, WM_NODE_GradoKeep, 1)
    STAL(20)
    TEXTCONT

    /* Beat 3 -> Beat 4: Show fallen Emperor Vigarde & Prince Lyon */
    TEXTEND
    STAL(20)
    WM_SHOWPORTRAIT(0, 0x0040, 0x02BC, 0)
    STAL(32)
    WM_SHOWPORTRAIT(1, 0x0046, 0x0534, 0)
    STAL(32)
    TEXTCONT

    /* Beat 4 -> Beat 5: Replace with Duessel & Amelia for Grado's restoration */
    TEXTEND
    STAL(20)
    WM_CLEARPORTRAIT(0, 0x0100, 0)
    STAL(32)
    WM_CLEARPORTRAIT(1, 0x0200, 0)
    STAL(32)
    WM_SHOWPORTRAIT(0, 0x0025, 0x02BC, 0)
    STAL(32)
    WM_SHOWPORTRAIT(1, 0x0019, 0x0534, 0)
    STAL(32)
    TEXTCONT

    /* Final beat completes on [X]; clean up and transition into CH-00 */
    TEXTEND
    STAL(20)
    WM_HIGHLIGHTCLEAR1(WM_NATION_Grado)
    WM_HIGHLIGHTCLEAR2(WM_NATION_Grado)
    WM_CLEARPORTRAIT(0, 0x0100, 0)
    STAL(32)
    WM_CLEARPORTRAIT(1, 0x0200, 0)
    STAL(32)
    WM_REMOVETEXT
    STAL(2)
    FADI(16)
    SKIPWN
    WM_FXCLEAR1(-0x1)
    WM_FXCLEAR2(-0x1)
    ENDA
};
#endif
