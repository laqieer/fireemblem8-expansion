#include "global.h"

#ifndef FE8_ARCHIVAL_BUILD

#include "expansion_debugtools.h"

#if FE8_EXPANSION_DEBUGTOOLS_ENABLED

#include <stdio.h>
#include <string.h>

#include "hardware.h"
#include "fontgrp.h"
#include "face.h"
#include "uiutils.h"
#include "m4a.h"
#include "soundwrapper.h"
#include "constants/songs.h"
#include "bmudisp.h"
#include "rng.h"
#include "proc.h"
#include "uimenu.h"
#include "debugtools_internal.h"

enum
{
    DEBUGTOOLS_FACE_ACTION_ID = 12,
    DEBUGTOOLS_FACE_VRAM_OFFSET = 0x20 * 0x300, /* OBJ VRAM 0x06016000 (free on Title/Prep/Map) */
    DEBUGTOOLS_FACE_PAL_ID = 8,               /* PAL_OBJ(8), saved/restored across session */
    DEBUGTOOLS_FACE_POS_X = 176,
    DEBUGTOOLS_FACE_POS_Y = 32,
    DEBUGTOOLS_FACE_STEP_FAST = 10,
    DEBUGTOOLS_FACE_AUTO_BLINK_CAP = 45,
    DEBUGTOOLS_FACE_WINK_INTERVAL = 45,
    DEBUGTOOLS_FACE_OPEN_WAIT = 30000
};

struct DebugToolsFaceViewerProc
{
    PROC_HEADER;
    /* 2C */ struct FaceProc* faceProc;
    /* 30 */ u16 savedObjPal[16];
    /* 50 */ u16 faceId;
    /* 52 */ u16 ordinal;
    /* 54 */ u16 totalCount;
    /* 56 */ u16 textBase;
    /* 58 */ u8 faceSlot;
    /* 59 */ u8 mouthMode;
    /* 5A */ u8 eyeMode;
    /* 5B */ u8 flipped;
    /* 5C */ u8 savedObjOn;
    /* 5D */ u8 savedObj1dMap;
    /* 5E */ u8 active;
    /* 5F */ u8 eyeSyncPending;
    /* 60 */ u8 entryLatch;
    /* 61 */ u8 winkTimer;
    /* 62 */ u8 frameDrawn;
    /* 63 */ u8 blinkPulseRemaining;
    /* 64 */ u32 savedLcgRn;
};

typedef char DebugToolsFaceViewerProcSizeCheck[
    (sizeof(struct DebugToolsFaceViewerProc) <= sizeof(struct Proc)) ? 1 : -1
];

SECTION("debugtools_contributor_data") struct DebugToolsFaceViewerProbe
    gDebugToolsFaceViewerProbe = {0};

static const struct FaceVramEntry sFaceViewerVramConfig[FACE_SLOT_COUNT] =
{
    { DEBUGTOOLS_FACE_VRAM_OFFSET, DEBUGTOOLS_FACE_PAL_ID },
    { DEBUGTOOLS_FACE_VRAM_OFFSET, DEBUGTOOLS_FACE_PAL_ID },
    { DEBUGTOOLS_FACE_VRAM_OFFSET, DEBUGTOOLS_FACE_PAL_ID },
    { DEBUGTOOLS_FACE_VRAM_OFFSET, DEBUGTOOLS_FACE_PAL_ID },
};

static const char* const sMouthModeLabels[DEBUGTOOLS_FACE_MOUTH_COUNT] =
{
    "Talk",
    "Smile+T",
    "Closed",
    "Smile",
};

static const char* const sEyeModeLabels[DEBUGTOOLS_FACE_EYE_COUNT] =
{
    "Auto",
    "Open",
    "Half",
    "Closed",
    "Wink",
};

extern struct Font* gActiveFont;

int DebugToolsFace_IsValidPortraitId(int fid)
{
    const struct FaceData* info;

    if (fid < 1 || fid > (int)gPortraitDataCount)
        return 0;

    info = GetPortraitData(fid);
    if (info == NULL)
        return 0;

    return info->img != NULL && info->pal != NULL && info->imgMouth != NULL;
}

int DebugToolsFace_CountValidPortraits(void)
{
    int count = 0;
    int fid;

    for (fid = 1; fid <= (int)gPortraitDataCount; ++fid)
    {
        if (DebugToolsFace_IsValidPortraitId(fid))
            count++;
    }

    return count;
}

int DebugToolsFace_FindFirstPortrait(void)
{
    int fid;

    for (fid = 1; fid <= (int)gPortraitDataCount; ++fid)
    {
        if (DebugToolsFace_IsValidPortraitId(fid))
            return fid;
    }

    return 0;
}

static int DebugToolsFace_FindInitialPortrait(void)
{
    /* Prefer FID 2 (first real character portrait) over FID 1 (blank
     * Mystery silhouette) when both exist, while keeping FID 1 browsable. */
    if (DebugToolsFace_IsValidPortraitId(2))
        return 2;

    return DebugToolsFace_FindFirstPortrait();
}

int DebugToolsFace_OrdinalOfPortrait(int fid)
{
    int ordinal = 0;
    int i;

    if (!DebugToolsFace_IsValidPortraitId(fid))
        return 0;

    for (i = 1; i <= fid; ++i)
    {
        if (DebugToolsFace_IsValidPortraitId(i))
            ordinal++;
    }

    return ordinal;
}

int DebugToolsFace_StepPortrait(int currentFid, int delta)
{
    int total = DebugToolsFace_CountValidPortraits();
    int currentOrd;
    int targetOrd;
    int seen = 0;
    int fid;

    if (total <= 0)
        return 0;

    currentOrd = DebugToolsFace_OrdinalOfPortrait(currentFid);
    if (currentOrd <= 0)
        return DebugToolsFace_FindFirstPortrait();

    targetOrd = ((currentOrd - 1 + delta) % total + total) % total + 1;

    for (fid = 1; fid <= (int)gPortraitDataCount; ++fid)
    {
        if (!DebugToolsFace_IsValidPortraitId(fid))
            continue;

        seen++;
        if (seen == targetOrd)
            return fid;
    }

    return DebugToolsFace_FindFirstPortrait();
}

int DebugToolsFace_BuildDisplayBits(
    enum DebugToolsFaceMouthMode mouthMode,
    enum DebugToolsFaceEyeMode eyeMode,
    int flipped)
{
    int disp = FACE_DISP_KIND(FACE_96x80) | FACE_DISP_HLAYER(FACE_HLAYER_0);

    (void)eyeMode;

    switch (mouthMode)
    {
    case DEBUGTOOLS_FACE_MOUTH_TALK:
        disp |= FACE_DISP_TALK_1;
        break;
    case DEBUGTOOLS_FACE_MOUTH_SMILE_TALK:
        disp |= FACE_DISP_TALK_1 | FACE_DISP_SMILE;
        break;
    case DEBUGTOOLS_FACE_MOUTH_SMILE:
        disp |= FACE_DISP_SMILE;
        break;
    case DEBUGTOOLS_FACE_MOUTH_CLOSED:
    default:
        break;
    }

    if (flipped)
        disp |= FACE_DISP_FLIPPED;

    return disp;
}

static void DebugToolsFace_SyncProbe(struct DebugToolsFaceViewerProc* proc)
{
    gDebugToolsFaceViewerProbe.active = proc->active ? 1u : 0u;
    gDebugToolsFaceViewerProbe.portraitCount = (u32)proc->totalCount;
    gDebugToolsFaceViewerProbe.currentFaceId = (u32)proc->faceId;
    gDebugToolsFaceViewerProbe.currentOrdinal = (u32)proc->ordinal;
    gDebugToolsFaceViewerProbe.mouthMode = (u32)proc->mouthMode;
    gDebugToolsFaceViewerProbe.eyeMode = (u32)proc->eyeMode;
    gDebugToolsFaceViewerProbe.flipped = (u32)(proc->flipped ? 1u : 0u);
    gDebugToolsFaceViewerProbe.displayBits = (u32)DebugToolsFace_BuildDisplayBits(
        (enum DebugToolsFaceMouthMode)proc->mouthMode,
        (enum DebugToolsFaceEyeMode)proc->eyeMode,
        proc->flipped);
}

static void DebugToolsFace_DrawRow(
    int x,
    int y,
    int widthTiles,
    int color,
    const char* str)
{
    struct Text text;

    InitText(&text, widthTiles);
    Text_SetColor(&text, color);
    Text_DrawString(&text, str);
    PutText(&text, TILEMAP_LOCATED(gBG0TilemapBuffer, x, y));
}

static void DebugToolsFace_RedrawPanel(struct DebugToolsFaceViewerProc* proc)
{
    char line[32];

    if (!proc->frameDrawn)
    {
        ClearBg0Bg1();
        DrawUiFrame2(1, 2, 14, 16, 0);
        DrawUiFrame2(15, 2, 14, 16, 0);
        proc->frameDrawn = 1;
    }

    if (gActiveFont != NULL)
        gActiveFont->chr_counter = proc->textBase;

    DebugToolsFace_DrawRow(2, 3, 12, TEXT_COLOR_SYSTEM_GOLD, "FACE VIEWER");

    sprintf(
        line,
        "ID:%03u %u/%u",
        (unsigned int)proc->faceId,
        (unsigned int)proc->ordinal,
        (unsigned int)proc->totalCount);
    DebugToolsFace_DrawRow(2, 5, 12, TEXT_COLOR_SYSTEM_WHITE, line);

    sprintf(
        line,
        "Mouth:%s",
        sMouthModeLabels[proc->mouthMode % DEBUGTOOLS_FACE_MOUTH_COUNT]);
    DebugToolsFace_DrawRow(2, 7, 12, TEXT_COLOR_SYSTEM_WHITE, line);

    sprintf(
        line,
        "Eyes: %s",
        sEyeModeLabels[proc->eyeMode % DEBUGTOOLS_FACE_EYE_COUNT]);
    DebugToolsFace_DrawRow(2, 9, 12, TEXT_COLOR_SYSTEM_WHITE, line);

    sprintf(line, "Flip: %s", proc->flipped ? "Flipped" : "Normal");
    DebugToolsFace_DrawRow(2, 11, 12, TEXT_COLOR_SYSTEM_WHITE, line);

    DebugToolsFace_DrawRow(2, 13, 12, TEXT_COLOR_SYSTEM_BLUE, "LR:ID  A:Mth");
    DebugToolsFace_DrawRow(2, 15, 12, TEXT_COLOR_SYSTEM_BLUE, "UD:Eye ST:Blk");
    DebugToolsFace_DrawRow(16, 15, 12, TEXT_COLOR_SYSTEM_BLUE, "L/R:10 SEL B");

    BG_EnableSyncByMask(BG0_SYNC_BIT | BG1_SYNC_BIT);
}

static void DebugToolsFace_ApplyEyeMode(struct DebugToolsFaceViewerProc* proc)
{
    struct FaceBlinkProc* blink;

    if (proc->faceProc == NULL || proc->faceProc->pBlinkProc == NULL)
        return;

    blink = proc->faceProc->pBlinkProc;
    proc->blinkPulseRemaining = 0;

    switch ((enum DebugToolsFaceEyeMode)proc->eyeMode)
    {
    case DEBUGTOOLS_FACE_EYE_AUTO:
        blink->unk_32 = 0;
        if (proc->faceProc->pFaceInfo->blinkKind == 6)
        {
            /* Native FACE_BLINK_CLOSED portraits jump to LABEL 97 inside
             * FaceBlink_Init(); hold open at LABEL 1 tick 9 and schedule
             * periodic blink pulses through winkTimer instead. */
            proc->winkTimer = 18;
            blink->unk_34 = 9;
            Proc_Goto(blink, 1);
        }
        else
        {
            SetFaceBlinkControl(proc->faceProc, 2);
            blink->unk_38 = 18;
            blink->unk_34 = 9;
            Proc_Goto(blink, 1);
        }
        break;

    case DEBUGTOOLS_FACE_EYE_OPEN:
        blink->unk_32 = 0;
        SetFaceBlinkControl(proc->faceProc, 5);
        blink->unk_38 = DEBUGTOOLS_FACE_OPEN_WAIT;
        blink->unk_34 = 9;
        Proc_Goto(blink, 1);
        break;

    case DEBUGTOOLS_FACE_EYE_HALF:
        blink->unk_32 = 3;
        Proc_Goto(blink, 3);
        break;

    case DEBUGTOOLS_FACE_EYE_CLOSED:
        blink->unk_32 = 2;
        Proc_Goto(blink, 2);
        break;

    case DEBUGTOOLS_FACE_EYE_WINK:
        blink->unk_32 = 4;
        if (proc->faceProc->pFaceInfo->blinkKind == 6)
        {
            proc->winkTimer = DEBUGTOOLS_FACE_WINK_INTERVAL - 10;
            proc->blinkPulseRemaining = 10;
        }
        else
        {
            proc->winkTimer = DEBUGTOOLS_FACE_WINK_INTERVAL;
            proc->blinkPulseRemaining = 0;
        }
        Proc_Goto(blink, 4);
        break;

    default:
        break;
    }
}

static void DebugToolsFace_TriggerBlinkNow(struct DebugToolsFaceViewerProc* proc)
{
    struct FaceBlinkProc* blink;

    if (proc->faceProc == NULL || proc->faceProc->pBlinkProc == NULL)
        return;

    blink = proc->faceProc->pBlinkProc;
    gDebugToolsFaceViewerProbe.blinkTriggerCount++;

    if (proc->eyeMode == DEBUGTOOLS_FACE_EYE_WINK)
    {
        if (proc->faceProc->pFaceInfo->blinkKind == 6)
        {
            proc->winkTimer = DEBUGTOOLS_FACE_WINK_INTERVAL - 10;
            proc->blinkPulseRemaining = 10;
        }
        else
        {
            proc->winkTimer = DEBUGTOOLS_FACE_WINK_INTERVAL;
            proc->blinkPulseRemaining = 0;
        }
        blink->unk_32 = 4;
        blink->unk_34 = 0;
        Proc_Goto(blink, 4);
        return;
    }

    if (proc->eyeMode == DEBUGTOOLS_FACE_EYE_HALF
        || proc->eyeMode == DEBUGTOOLS_FACE_EYE_CLOSED)
    {
        /* FaceBlink_AnimLoop jumps to LABEL 0 (FaceBlink_Init) at tick 10,
         * which resets unk_32 to 0; schedule reapplication after the pulse. */
        proc->blinkPulseRemaining = 11;
    }
    else if (proc->eyeMode == DEBUGTOOLS_FACE_EYE_OPEN
        || (proc->eyeMode == DEBUGTOOLS_FACE_EYE_AUTO
            && proc->faceProc->pFaceInfo->blinkKind == 6))
    {
        /* Hold open at tick 9 once the 10-frame blink finishes so natively
         * FACE_BLINK_CLOSED portraits never re-enter FaceBlink_Init (LABEL 97). */
        proc->blinkPulseRemaining = 10;
    }
    else
    {
        proc->blinkPulseRemaining = 0;
    }

    blink->unk_34 = 0;
    Proc_Goto(blink, 1);
}

static void DebugToolsFace_MaintainEyeMode(struct DebugToolsFaceViewerProc* proc)
{
    struct FaceBlinkProc* blink;

    if (proc->faceProc == NULL || proc->faceProc->pBlinkProc == NULL)
        return;

    blink = proc->faceProc->pBlinkProc;

    if (proc->eyeSyncPending)
    {
        proc->eyeSyncPending = 0;
        proc->blinkPulseRemaining = 0;
        DebugToolsFace_ApplyEyeMode(proc);
        return;
    }

    if (proc->blinkPulseRemaining > 0)
    {
        proc->blinkPulseRemaining--;
        if (proc->blinkPulseRemaining == 0)
        {
            if (proc->eyeMode == DEBUGTOOLS_FACE_EYE_WINK
                && proc->faceProc->pFaceInfo->blinkKind == 6)
            {
                /* Park FACE_BLINK_CLOSED portraits open at LABEL 1 tick 9
                 * between wink pulses so FaceBlink_WinkLoop's LABEL 0 return
                 * never sends them back to LABEL 97 (both eyes closed). */
                blink->unk_32 = 0;
                blink->unk_34 = 9;
                blink->unk_38 = DEBUGTOOLS_FACE_OPEN_WAIT;
                Proc_Goto(blink, 1);
            }
            else
            {
                DebugToolsFace_ApplyEyeMode(proc);
            }
        }
        return;
    }

    if (proc->eyeMode == DEBUGTOOLS_FACE_EYE_AUTO)
    {
        blink->unk_32 = 0;
        if (proc->faceProc->pFaceInfo->blinkKind == 6)
        {
            blink->unk_34 = 9;
            if (proc->winkTimer > 0)
            {
                proc->winkTimer--;
            }
            else
            {
                proc->winkTimer = DEBUGTOOLS_FACE_AUTO_BLINK_CAP;
                proc->blinkPulseRemaining = 10;
                blink->unk_34 = 0;
                Proc_Goto(blink, 1);
            }
        }
        else if (blink->unk_38 > DEBUGTOOLS_FACE_AUTO_BLINK_CAP)
        {
            blink->unk_38 = DEBUGTOOLS_FACE_AUTO_BLINK_CAP;
        }
    }
    else if (proc->eyeMode == DEBUGTOOLS_FACE_EYE_OPEN)
    {
        /* Keep FaceBlink_AnimLoop pinned at open tick 9 before PROC_TREE_5
         * runs so it never reaches tick 10 (FaceBlink_Init), preventing
         * FACE_BLINK_CLOSED portraits from looping back to LABEL 97. */
        blink->unk_32 = 0;
        blink->unk_34 = 9;
        blink->unk_38 = DEBUGTOOLS_FACE_OPEN_WAIT;
    }
    else if (proc->eyeMode == DEBUGTOOLS_FACE_EYE_WINK)
    {
        if (proc->faceProc->pFaceInfo->blinkKind == 6)
        {
            blink->unk_32 = 0;
            blink->unk_34 = 9;
            blink->unk_38 = DEBUGTOOLS_FACE_OPEN_WAIT;
        }
        if (proc->winkTimer > 0)
        {
            proc->winkTimer--;
        }
        else
        {
            if (proc->faceProc->pFaceInfo->blinkKind == 6)
            {
                proc->winkTimer = DEBUGTOOLS_FACE_WINK_INTERVAL - 10;
                proc->blinkPulseRemaining = 10;
            }
            else
            {
                proc->winkTimer = DEBUGTOOLS_FACE_WINK_INTERVAL;
            }
            blink->unk_32 = 4;
            blink->unk_34 = 0;
            Proc_Goto(blink, 4);
        }
    }
}

static void DebugToolsFace_SpawnCurrentPortrait(
    struct DebugToolsFaceViewerProc* proc)
{
    int disp;

    if (proc->faceProc != NULL)
    {
        EndFace(proc->faceProc);
        proc->faceProc = NULL;
    }

    SetupFaceGfxData((struct FaceVramEntry*)sFaceViewerVramConfig);
    disp = DebugToolsFace_BuildDisplayBits(
        (enum DebugToolsFaceMouthMode)proc->mouthMode,
        (enum DebugToolsFaceEyeMode)proc->eyeMode,
        proc->flipped);
    proc->faceProc = StartFace(
        proc->faceSlot,
        proc->faceId,
        DEBUGTOOLS_FACE_POS_X,
        DEBUGTOOLS_FACE_POS_Y,
        disp);
    proc->eyeSyncPending = 1;
    DebugToolsFace_SyncProbe(proc);
}

static void DebugToolsFace_CleanupProc(struct DebugToolsFaceViewerProc* proc)
{
    if (!proc->active)
        return;

    if (proc->faceProc != NULL)
    {
        EndFace(proc->faceProc);
        proc->faceProc = NULL;
    }

    SetupFaceGfxData(NULL);
    memcpy(
        PAL_OBJ(DEBUGTOOLS_FACE_PAL_ID),
        proc->savedObjPal,
        sizeof(proc->savedObjPal));
    EnablePaletteSync();

    gLCDControlBuffer.dispcnt.obj_on = proc->savedObjOn;
    gLCDControlBuffer.dispcnt.obj1dMap = proc->savedObj1dMap;
    SetLCGRNValue((s32)proc->savedLcgRn);
    if (gActiveFont != NULL)
        gActiveFont->chr_counter = proc->textBase;

    ClearBg0Bg1();
    BG_EnableSyncByMask(BG0_SYNC_BIT | BG1_SYNC_BIT);

    if (DebugToolsDiagnostics_GetSessionContext() == DEBUGTOOLS_DIAG_CONTEXT_MAP)
        RefreshUnitSprites();
    else if (DebugToolsDiagnostics_GetSessionContext() == DEBUGTOOLS_DIAG_CONTEXT_PREP)
        DebugToolsPrep_RestoreFaceViewerObjGfx();

    proc->active = 0;
    gDebugToolsFaceViewerProbe.active = 0;
    gDebugToolsFaceViewerProbe.closeCount++;
}

static void DebugToolsFace_OnEnd(ProcPtr procPtr)
{
    DebugToolsFace_CleanupProc((struct DebugToolsFaceViewerProc*)procPtr);
}

static void DebugToolsFace_OnLoop(ProcPtr procPtr)
{
    struct DebugToolsFaceViewerProc* proc =
        (struct DebugToolsFaceViewerProc*)procPtr;
    u16 newKeys = gKeyStatusPtr->newKeys;
    u16 repKeys = gKeyStatusPtr->repeatedKeys;
    int step = 0;
    int dirtyUi = 0;

    DebugToolsFace_MaintainEyeMode(proc);

    if (proc->entryLatch)
    {
        proc->entryLatch = 0;
        return;
    }

    if (newKeys & B_BUTTON)
    {
        PlaySoundEffect(SONG_SE_SYS_WINDOW_CANSEL1);
        DebugToolsFace_CleanupProc(proc);
        DebugTools_ReturnToHubAfterMenuEnd(NULL);
        Proc_Break(proc);
        return;
    }

    if (repKeys & DPAD_RIGHT)
        step = 1;
    else if (repKeys & DPAD_LEFT)
        step = -1;
    else if (repKeys & R_BUTTON)
        step = DEBUGTOOLS_FACE_STEP_FAST;
    else if (repKeys & L_BUTTON)
        step = -DEBUGTOOLS_FACE_STEP_FAST;

    if (step != 0)
    {
        int nextFid = DebugToolsFace_StepPortrait(proc->faceId, step);

        if (nextFid != 0 && nextFid != (int)proc->faceId)
        {
            proc->faceId = (u16)nextFid;
            proc->ordinal = (u16)DebugToolsFace_OrdinalOfPortrait(nextFid);
            gDebugToolsFaceViewerProbe.stepCount++;
            DebugToolsFace_SpawnCurrentPortrait(proc);
            PlaySoundEffect(SONG_SE_SYS_CURSOR_LR1);
            dirtyUi = 1;
        }
    }

    if (newKeys & A_BUTTON)
    {
        proc->mouthMode =
            (u8)((proc->mouthMode + 1) % DEBUGTOOLS_FACE_MOUTH_COUNT);
        if (proc->faceProc != NULL)
        {
            SetFaceDisplayBits(
                proc->faceProc,
                DebugToolsFace_BuildDisplayBits(
                    (enum DebugToolsFaceMouthMode)proc->mouthMode,
                    (enum DebugToolsFaceEyeMode)proc->eyeMode,
                    proc->flipped));
        }
        PlaySoundEffect(SONG_SE_SYS_CURSOR_UD1);
        dirtyUi = 1;
    }

    if (repKeys & DPAD_DOWN)
    {
        proc->eyeMode = (u8)((proc->eyeMode + 1) % DEBUGTOOLS_FACE_EYE_COUNT);
        DebugToolsFace_ApplyEyeMode(proc);
        PlaySoundEffect(SONG_SE_SYS_CURSOR_UD1);
        dirtyUi = 1;
    }
    else if (repKeys & DPAD_UP)
    {
        proc->eyeMode =
            (u8)((proc->eyeMode + DEBUGTOOLS_FACE_EYE_COUNT - 1)
                % DEBUGTOOLS_FACE_EYE_COUNT);
        DebugToolsFace_ApplyEyeMode(proc);
        PlaySoundEffect(SONG_SE_SYS_CURSOR_UD1);
        dirtyUi = 1;
    }

    if (newKeys & SELECT_BUTTON)
    {
        proc->flipped = (u8)(proc->flipped ? 0 : 1);
        if (proc->faceProc != NULL)
        {
            SetFaceDisplayBits(
                proc->faceProc,
                DebugToolsFace_BuildDisplayBits(
                    (enum DebugToolsFaceMouthMode)proc->mouthMode,
                    (enum DebugToolsFaceEyeMode)proc->eyeMode,
                    proc->flipped));
        }
        PlaySoundEffect(SONG_SE_SYS_CURSOR_LR1);
        dirtyUi = 1;
    }

    if (newKeys & START_BUTTON)
    {
        DebugToolsFace_TriggerBlinkNow(proc);
        PlaySoundEffect(SONG_SE_SYS_CURSOR_UD1);
    }

    if (dirtyUi)
    {
        DebugToolsFace_SyncProbe(proc);
        DebugToolsFace_RedrawPanel(proc);
    }
}

static struct ProcCmd CONST_DATA sProcScr_DebugToolsFaceViewer[] =
{
    PROC_NAME("E_DBG_FACEVIEW"),
    PROC_SET_END_CB(DebugToolsFace_OnEnd),
    PROC_REPEAT(DebugToolsFace_OnLoop),
    PROC_END,
};

static int DebugToolsFace_HasActiveFace(void)
{
    int i;

    for (i = 0; i < FACE_SLOT_COUNT; ++i)
    {
        if (gFaces[i] != NULL)
            return 1;
    }

    return 0;
}

static void DebugToolsFace_StartSession(void)
{
    struct DebugToolsFaceViewerProc* proc;
    int firstFid;
    int totalCount;

    if (Proc_Find(sProcScr_DebugToolsFaceViewer) != NULL)
        return;

    /* SetupFaceGfxData() updates shared sFaceConfig[0..3]; refuse to open
     * concurrently with any pre-existing FaceProc so another face's VRAM or
     * palette mapping can never be altered. */
    totalCount = DebugToolsFace_CountValidPortraits();
    firstFid = DebugToolsFace_FindInitialPortrait();
    if (totalCount <= 0 || firstFid <= 0 || DebugToolsFace_HasActiveFace())
    {
        DebugTools_ReturnToHubAfterMenuEnd(NULL);
        return;
    }

    proc = Proc_Start(sProcScr_DebugToolsFaceViewer, PROC_TREE_3);
    if (proc == NULL)
    {
        DebugTools_ReturnToHubAfterMenuEnd(NULL);
        return;
    }

    proc->faceProc = NULL;
    memcpy(
        proc->savedObjPal,
        PAL_OBJ(DEBUGTOOLS_FACE_PAL_ID),
        sizeof(proc->savedObjPal));
    proc->faceId = (u16)firstFid;
    proc->ordinal = (u16)DebugToolsFace_OrdinalOfPortrait(firstFid);
    proc->totalCount = (u16)totalCount;
    proc->textBase = gActiveFont == NULL ? 0 : gActiveFont->chr_counter;
    proc->faceSlot = 0;
    proc->mouthMode = DEBUGTOOLS_FACE_MOUTH_TALK;
    proc->eyeMode = DEBUGTOOLS_FACE_EYE_AUTO;
    proc->flipped = 0;
    proc->savedObjOn = gLCDControlBuffer.dispcnt.obj_on;
    proc->savedObj1dMap = gLCDControlBuffer.dispcnt.obj1dMap;
    proc->active = 1;
    proc->eyeSyncPending = 1;
    proc->entryLatch = 1;
    proc->winkTimer = DEBUGTOOLS_FACE_WINK_INTERVAL;
    proc->frameDrawn = 0;
    proc->blinkPulseRemaining = 0;
    proc->savedLcgRn = GetLCGRNValue();

    gLCDControlBuffer.dispcnt.obj_on = 1;
    gLCDControlBuffer.dispcnt.obj1dMap = 0;

    gDebugToolsFaceViewerProbe.openCount++;
    DebugToolsFace_RedrawPanel(proc);
    DebugToolsFace_SpawnCurrentPortrait(proc);
}

void DebugTools_CleanupFaceViewer(void)
{
    Proc_EndEach(sProcScr_DebugToolsFaceViewer);
}

static u8 DebugToolsFace_ActionSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)item;

    if (DebugToolsFace_CountValidPortraits() <= 0
        || DebugToolsFace_HasActiveFace())
        return MENU_ACT_SND6B;

    DebugTools_QueueSubmenuTransitionWithBuilder(
        menu,
        NULL,
        DebugToolsFace_StartSession);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

void DebugTools_RegisterFaceViewerAction(void)
{
    static const struct DebugToolsAction sFaceViewerAction =
    {
        12,
        "Face Viewer",
        DebugToolsFace_ActionSelected,
    };

    DebugTools_RegisterBuiltinAction(&sFaceViewerAction);
}

#endif /* FE8_EXPANSION_DEBUGTOOLS_ENABLED */

#endif /* !FE8_ARCHIVAL_BUILD */
