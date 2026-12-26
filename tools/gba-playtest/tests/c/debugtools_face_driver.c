#include <stdio.h>
#include <string.h>

#include "global.h"

#include "hardware.h"
#include "fontgrp.h"
#include "face.h"
#include "uiutils.h"
#include "m4a.h"
#include "soundwrapper.h"
#include "constants/songs.h"
#include "bmudisp.h"
#include "proc.h"
#include "uimenu.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"

#define CHECK(cond, msg)                                                 \
    do {                                                                 \
        if (!(cond)) {                                                   \
            fprintf(stderr, "FAIL (%s:%d): %s\n", __FILE__, __LINE__,    \
                    (msg));                                              \
            return 1;                                                    \
        }                                                                \
    } while (0)

/* ---- Host fakes for GBA hardware, Proc, Face, UI, and DebugTools ---- */

static u8 sDummyImgA[16];
static u8 sDummyImgB[16];
static u8 sDummyImgC[16];
static u8 sDummyMouth[16];
static u16 sDummyPal[16];

/* Synthetic portrait_data[] covering:
 *   1: empty slot (all NULL)
 *   2: valid full portrait #1
 *   3: class card (img == NULL, imgCard != NULL) -- must be skipped!
 *   4: valid full portrait #2
 *   5: incomplete portrait (img != NULL, imgMouth == NULL) -- must be skipped!
 *   6..16: valid full portraits #3..#13 (total = 13 valid full portraits)
 *   17: incomplete portrait (pal == NULL) -- must be skipped!
 */
const struct FaceData portrait_data[17] =
{
    { NULL, NULL, NULL, NULL, NULL, 0, 0, 0, 0, 0 },
    { sDummyImgA, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { NULL, NULL, sDummyPal, NULL, sDummyImgB, 0, 0, 0, 0, 0 },
    { sDummyImgB, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 6 },
    { sDummyImgC, NULL, sDummyPal, NULL, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgA, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgB, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgC, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgA, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgB, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgC, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgA, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgB, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgC, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgA, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgB, NULL, sDummyPal, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
    { sDummyImgC, NULL, NULL, sDummyMouth, NULL, 3, 2, 3, 5, 1 },
};

const u16 gPortraitDataCount = 17;
static int sSimulateEmptyTable = 0;

const struct FaceData* GetPortraitData(int fid)
{
    if (sSimulateEmptyTable)
        return NULL;
    return portrait_data + fid - 1;
}

struct PlaySt gPlaySt = {0};
struct LCDControlBuffer gLCDControlBuffer = {0};
u16 gPaletteBuffer[0x200] = {0};
u16 gBG0TilemapBuffer[32 * 32] = {0};
u16 gBG1TilemapBuffer[32 * 32] = {0};
static struct KeyStatusBuffer sKeyStatus = {0};
struct KeyStatusBuffer * CONST_DATA gKeyStatusPtr = &sKeyStatus;
static struct Font sFont = {0};
struct Font* gActiveFont = &sFont;

static struct Proc sViewerProcStorage;
static int sViewerProcActive = 0;
static void (*sViewerEndCb)(ProcPtr) = NULL;
static void (*sViewerLoopCb)(ProcPtr) = NULL;
static const struct ProcCmd* sViewerScript = NULL;

static struct FaceProc sFakeFaceProc;
static struct FaceBlinkProc sFakeBlinkProc;
static int sStartFaceCalls = 0;
static int sEndFaceCalls = 0;
static int sSetFaceDispCalls = 0;
static int sLastFaceId = 0;
static int sLastFaceDisp = 0;
static int sLastBlinkControl = -1;
static int sLastBlinkGotoLabel = -1;
static int sBlinkGotoCalls = 0;
static int sSetupFaceNullCalls = 0;
static int sSetupFaceCustomCalls = 0;
static int sEnablePaletteSyncCalls = 0;
static int sRefreshUnitSpritesCalls = 0;
static int sPrepRestoreObjGfxCalls = 0;
static int sReturnToHubCalls = 0;
static u32 sFakeLcgRn = 0x13572468u;

unsigned GetLCGRNValue(void)
{
    return sFakeLcgRn;
}

void SetLCGRNValue(s32 seed)
{
    sFakeLcgRn = (u32)seed;
}
static int sQueuedBuilderCalls = 0;
static void (*sQueuedBuilder)(void) = NULL;
static struct DebugToolsAction sRegisteredBuiltin = {0};
static int sRegisterBuiltinCalls = 0;
static enum DebugToolsDiagnosticsContext sDiagContext = DEBUGTOOLS_DIAG_CONTEXT_TITLE;
static int sFreeFaceSlot = 0;

struct FaceProc* gFaces[FACE_SLOT_COUNT] = {0};

void SetupFaceGfxData(struct FaceVramEntry* config)
{
    if (config == NULL)
        sSetupFaceNullCalls++;
    else
        sSetupFaceCustomCalls++;
}

int FindFreeFaceSlot(void)
{
    return sFreeFaceSlot;
}

struct FaceProc* StartFace(int slot, int fid, int x, int y, int disp)
{
    (void)x;
    (void)y;
    sStartFaceCalls++;
    sLastFaceId = fid;
    sLastFaceDisp = disp;
    memset(&sFakeFaceProc, 0, sizeof(sFakeFaceProc));
    memset(&sFakeBlinkProc, 0, sizeof(sFakeBlinkProc));
    sFakeFaceProc.faceSlot = (u8)slot;
    sFakeFaceProc.faceId = (u16)fid;
    sFakeFaceProc.displayBits = (u32)disp;
    sFakeFaceProc.pFaceInfo = GetPortraitData(fid);
    sFakeFaceProc.pBlinkProc = &sFakeBlinkProc;
    sFakeBlinkProc.unk_38 = 200;
    if (slot >= 0 && slot < FACE_SLOT_COUNT)
        gFaces[slot] = &sFakeFaceProc;
    return &sFakeFaceProc;
}

void EndFace(struct FaceProc* proc)
{
    if (proc != NULL)
    {
        if (proc->faceSlot < FACE_SLOT_COUNT)
            gFaces[proc->faceSlot] = NULL;
        sEndFaceCalls++;
    }
}

int SetFaceDisplayBits(struct FaceProc* proc, int disp)
{
    sSetFaceDispCalls++;
    sLastFaceDisp = disp;
    if (proc != NULL)
        proc->displayBits = (u32)disp;
    return disp;
}

void SetFaceBlinkControl(struct FaceProc* proc, int blinkControl)
{
    (void)proc;
    sLastBlinkControl = blinkControl;
    sFakeBlinkProc.blinkControl = (u16)blinkControl;
}

void Proc_Goto(ProcPtr proc, int label)
{
    if (proc == (ProcPtr)&sFakeBlinkProc)
    {
        sLastBlinkGotoLabel = label;
        sBlinkGotoCalls++;
    }
}

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    if (sViewerProcActive && sViewerScript == script)
        return (ProcPtr)&sViewerProcStorage;
    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd* script, ProcPtr parent)
{
    const struct ProcCmd* cmd = script;
    (void)parent;
    memset(&sViewerProcStorage, 0, sizeof(sViewerProcStorage));
    sViewerScript = script;
    sViewerEndCb = NULL;
    sViewerLoopCb = NULL;
    while (cmd != NULL && cmd->opcode != 0)
    {
        if (cmd->opcode == 0x04) /* PROC_SET_END_CB */
            sViewerEndCb = (void (*)(ProcPtr))cmd->dataPtr;
        else if (cmd->opcode == 0x03) /* PROC_REPEAT */
            sViewerLoopCb = (void (*)(ProcPtr))cmd->dataPtr;
        cmd++;
    }
    sViewerProcActive = 1;
    return (ProcPtr)&sViewerProcStorage;
}

void Proc_Break(ProcPtr proc)
{
    if (proc == (ProcPtr)&sViewerProcStorage && sViewerProcActive)
    {
        sViewerProcActive = 0;
        if (sViewerEndCb != NULL)
            sViewerEndCb(proc);
    }
}

void Proc_EndEach(const struct ProcCmd* script)
{
    if (sViewerProcActive && sViewerScript == script)
    {
        sViewerProcActive = 0;
        if (sViewerEndCb != NULL)
            sViewerEndCb((ProcPtr)&sViewerProcStorage);
    }
}

void ClearBg0Bg1(void) {}
void DrawUiFrame2(int x, int y, int w, int h, int style)
{
    (void)x; (void)y; (void)w; (void)h; (void)style;
}
void BG_EnableSyncByMask(int mask) { (void)mask; }
void EnablePaletteSync(void) { sEnablePaletteSyncCalls++; }
void RefreshUnitSprites(void) { sRefreshUnitSpritesCalls++; }
void DebugToolsPrep_RestoreFaceViewerObjGfx(void) { sPrepRestoreObjGfxCalls++; }
void m4aSongNumStart(u16 n) { (void)n; }
void InitText(struct Text* text, int tileWidth)
{
    text->chr_position = gActiveFont->chr_counter;
    text->tile_width = (u8)tileWidth;
    gActiveFont->chr_counter += (u16)tileWidth;
}
void Text_SetColor(struct Text* text, int colorId) { (void)text; (void)colorId; }
void Text_DrawString(struct Text* text, const char* str) { (void)text; (void)str; }
void PutText(struct Text* text, u16* dest) { (void)text; (void)dest; }

enum DebugToolsDiagnosticsContext DebugToolsDiagnostics_GetSessionContext(void)
{
    return sDiagContext;
}

void DebugTools_ReturnToHubAfterMenuEnd(struct MenuProc* menu)
{
    (void)menu;
    sReturnToHubCalls++;
}

void DebugTools_QueueSubmenuTransitionWithBuilder(
    struct MenuProc* menu,
    const struct MenuDef* menuDef,
    void (*builder)(void))
{
    (void)menu;
    (void)menuDef;
    sQueuedBuilderCalls++;
    sQueuedBuilder = builder;
}

int DebugTools_RegisterBuiltinAction(const struct DebugToolsAction* action)
{
    sRegisterBuiltinCalls++;
    if (action != NULL)
        sRegisteredBuiltin = *action;
    return DEBUGTOOLS_OK;
}

static void TickViewer(u16 newKeys, u16 repKeys)
{
    sKeyStatus.newKeys = newKeys;
    sKeyStatus.repeatedKeys = repKeys;
    if (sViewerProcActive && sViewerLoopCb != NULL)
        sViewerLoopCb((ProcPtr)&sViewerProcStorage);
}

int main(void)
{
    u16 initialPal[16];
    int i;
    u8 rc;

    /* 1. Validate portrait filtering, counting, ordinals, and stepping. */
    CHECK(!DebugToolsFace_IsValidPortraitId(0), "fid 0 must be invalid");
    CHECK(!DebugToolsFace_IsValidPortraitId(-1), "negative fid must be invalid");
    CHECK(!DebugToolsFace_IsValidPortraitId(18), "fid > gPortraitDataCount must be invalid");
    CHECK(!DebugToolsFace_IsValidPortraitId(1), "empty fid 1 must be invalid");
    CHECK(DebugToolsFace_IsValidPortraitId(2), "full portrait fid 2 must be valid");
    CHECK(!DebugToolsFace_IsValidPortraitId(3), "class card fid 3 must be rejected");
    CHECK(DebugToolsFace_IsValidPortraitId(4), "full portrait fid 4 must be valid");
    CHECK(!DebugToolsFace_IsValidPortraitId(5), "portrait without imgMouth must be rejected");
    CHECK(!DebugToolsFace_IsValidPortraitId(17), "portrait without pal must be rejected");

    CHECK(DebugToolsFace_CountValidPortraits() == 13,
          "expected exactly 13 valid full portraits");
    CHECK(DebugToolsFace_FindFirstPortrait() == 2,
          "first valid portrait must be fid 2");
    CHECK(DebugToolsFace_OrdinalOfPortrait(2) == 1, "fid 2 ordinal must be 1");
    CHECK(DebugToolsFace_OrdinalOfPortrait(4) == 2, "fid 4 ordinal must be 2");
    CHECK(DebugToolsFace_OrdinalOfPortrait(16) == 13, "fid 16 ordinal must be 13");
    CHECK(DebugToolsFace_OrdinalOfPortrait(3) == 0, "class card ordinal must be 0");

    /* Stepping +1/-1/+10/-10 with wraparound. */
    CHECK(DebugToolsFace_StepPortrait(2, 1) == 4, "+1 from fid 2 must skip class card 3 -> fid 4");
    CHECK(DebugToolsFace_StepPortrait(4, 1) == 6, "+1 from fid 4 must skip incomplete 5 -> fid 6");
    CHECK(DebugToolsFace_StepPortrait(2, -1) == 16, "-1 from first must wrap to last (fid 16)");
    CHECK(DebugToolsFace_StepPortrait(16, 1) == 2, "+1 from last must wrap to first (fid 2)");
    CHECK(DebugToolsFace_StepPortrait(2, 10) == 14, "+10 from ord 1 must land on ord 11 (fid 14)");
    CHECK(DebugToolsFace_StepPortrait(14, -10) == 2, "-10 from ord 11 must land back on ord 1 (fid 2)");
    CHECK(DebugToolsFace_StepPortrait(2, -100) == DebugToolsFace_StepPortrait(2, 4),
          "large negative wrap must match modulo arithmetic");

    /* 2. Validate display bit builder across all mouth modes & flip states. */
    CHECK(DebugToolsFace_BuildDisplayBits(DEBUGTOOLS_FACE_MOUTH_TALK, DEBUGTOOLS_FACE_EYE_AUTO, 0)
          == (FACE_DISP_KIND(FACE_96x80) | FACE_DISP_HLAYER(FACE_HLAYER_0) | FACE_DISP_TALK_1),
          "Talk mode display bits mismatch");
    CHECK(DebugToolsFace_BuildDisplayBits(DEBUGTOOLS_FACE_MOUTH_SMILE_TALK, DEBUGTOOLS_FACE_EYE_AUTO, 1)
          == (FACE_DISP_KIND(FACE_96x80) | FACE_DISP_HLAYER(FACE_HLAYER_0)
              | FACE_DISP_TALK_1 | FACE_DISP_SMILE | FACE_DISP_FLIPPED),
          "Smile+Talk flipped display bits mismatch");
    CHECK(DebugToolsFace_BuildDisplayBits(DEBUGTOOLS_FACE_MOUTH_CLOSED, DEBUGTOOLS_FACE_EYE_OPEN, 0)
          == (FACE_DISP_KIND(FACE_96x80) | FACE_DISP_HLAYER(FACE_HLAYER_0)),
          "Closed mouth display bits mismatch");
    CHECK(DebugToolsFace_BuildDisplayBits(DEBUGTOOLS_FACE_MOUTH_SMILE, DEBUGTOOLS_FACE_EYE_CLOSED, 0)
          == (FACE_DISP_KIND(FACE_96x80) | FACE_DISP_HLAYER(FACE_HLAYER_0) | FACE_DISP_SMILE),
          "Smile display bits mismatch");

    /* 3. Register action #12 and run full modal lifecycle on Title Screen. */
    DebugTools_RegisterFaceViewerAction();
    CHECK(sRegisterBuiltinCalls == 1 && sRegisteredBuiltin.id == 12
          && strcmp(sRegisteredBuiltin.label, "Face Viewer") == 0,
          "Face Viewer must register as built-in ID 12");

    for (i = 0; i < 16; ++i)
    {
        initialPal[i] = (u16)(0x1234 + i * 7);
        PAL_OBJ(8)[i] = initialPal[i];
    }
    gLCDControlBuffer.dispcnt.obj_on = 0;
    gLCDControlBuffer.dispcnt.obj1dMap = 1;
    sFont.chr_counter = 10;
    sFakeLcgRn = 0xCAFEBABEu;

    rc = sRegisteredBuiltin.onSelected(NULL, NULL);
    CHECK((rc & MENU_ACT_END) != 0 && sQueuedBuilderCalls == 1 && sQueuedBuilder != NULL,
          "selecting Face Viewer must queue deferred transition builder");

    /* Invoke the deferred builder to start the live viewer session. */
    sQueuedBuilder();
    /* Simulate FaceMouth_Loop / FaceBlink advancing LCG RN while active. */
    sFakeLcgRn = 0xDEADBEEFu;
    CHECK(sViewerProcActive == 1, "viewer proc must be active after start");
    CHECK(gDebugToolsFaceViewerProbe.openCount == 1
          && gDebugToolsFaceViewerProbe.active == 1
          && gDebugToolsFaceViewerProbe.portraitCount == 13
          && gDebugToolsFaceViewerProbe.currentFaceId == 2
          && gDebugToolsFaceViewerProbe.currentOrdinal == 1
          && gDebugToolsFaceViewerProbe.mouthMode == DEBUGTOOLS_FACE_MOUTH_TALK
          && gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_AUTO
          && gDebugToolsFaceViewerProbe.flipped == 0,
          "initial probe state mismatch after opening viewer");
    CHECK(gLCDControlBuffer.dispcnt.obj_on == 1 && gLCDControlBuffer.dispcnt.obj1dMap == 0,
          "viewer must enable 2D OBJ mode while active");
    CHECK(sStartFaceCalls == 1 && sLastFaceId == 2,
          "StartFace must be called for first valid portrait");

    /* Frame 0 entry latch: held B/A on launch frame must not close or toggle. */
    TickViewer(B_BUTTON | A_BUTTON, 0);
    CHECK(sViewerProcActive == 1
          && gDebugToolsFaceViewerProbe.mouthMode == DEBUGTOOLS_FACE_MOUTH_TALK,
          "entry latch must ignore initial frame button input");
    CHECK(sLastBlinkControl == 2,
          "post-spawn eyeSyncPending must apply brisk Auto blink control");

    /* Corrupt PAL_OBJ(8) to simulate StartFace overwriting the OBJ palette. */
    memset(PAL_OBJ(8), 0x5A, sizeof(initialPal));

    /* Step +1 (RIGHT), +10 (R), -1 (LEFT), -10 (L). */
    TickViewer(0, DPAD_RIGHT);
    CHECK(gDebugToolsFaceViewerProbe.currentFaceId == 4
          && gDebugToolsFaceViewerProbe.currentOrdinal == 2
          && gDebugToolsFaceViewerProbe.stepCount == 1
          && sEndFaceCalls == 1 && sStartFaceCalls == 2,
          "RIGHT must step +1 to fid 4 cleanly");

    TickViewer(0, R_BUTTON);
    CHECK(gDebugToolsFaceViewerProbe.currentFaceId == 15
          && gDebugToolsFaceViewerProbe.currentOrdinal == 12
          && gDebugToolsFaceViewerProbe.stepCount == 2,
          "R must step +10 to ord 12 (fid 15)");

    TickViewer(0, L_BUTTON);
    CHECK(gDebugToolsFaceViewerProbe.currentFaceId == 4
          && gDebugToolsFaceViewerProbe.currentOrdinal == 2,
          "L must step -10 back to ord 2 (fid 4)");

    /* Cycle mouth modes with A: Talk -> Smile+T -> Closed -> Smile -> Talk. */
    TickViewer(A_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.mouthMode == DEBUGTOOLS_FACE_MOUTH_SMILE_TALK
          && (sLastFaceDisp & (FACE_DISP_TALK_1 | FACE_DISP_SMILE))
             == (FACE_DISP_TALK_1 | FACE_DISP_SMILE),
          "A #1 must switch to Smile+Talk");
    TickViewer(A_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.mouthMode == DEBUGTOOLS_FACE_MOUTH_CLOSED
          && (sLastFaceDisp & (FACE_DISP_TALK_1 | FACE_DISP_SMILE)) == 0,
          "A #2 must switch to Closed");
    TickViewer(A_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.mouthMode == DEBUGTOOLS_FACE_MOUTH_SMILE
          && (sLastFaceDisp & FACE_DISP_SMILE) != 0
          && (sLastFaceDisp & FACE_DISP_TALK_1) == 0,
          "A #3 must switch to Smile");
    TickViewer(A_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.mouthMode == DEBUGTOOLS_FACE_MOUTH_TALK,
          "A #4 must wrap back to Talk");

    /* Cycle eye modes with DOWN: Auto -> Open -> Half -> Closed -> Wink -> Auto. */
    /* Current fid is 4 (blinkKind == 6, FACE_BLINK_CLOSED): verify Open holds
     * unk_34 == 9 across ticks and never reaches tick 10 (FaceBlink_Init). */
    TickViewer(0, DPAD_DOWN);
    CHECK(gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_OPEN
          && sLastBlinkControl == 5
          && sFakeBlinkProc.unk_34 == 9,
          "DOWN #1 must select Open eye mode pinned at tick 9");
    for (i = 0; i < 15; ++i)
    {
        sFakeBlinkProc.unk_34 = 10; /* simulate FaceBlink_AnimLoop incrementing 9->10 */
        TickViewer(0, 0);
        CHECK(sFakeBlinkProc.unk_34 == 9 && sFakeBlinkProc.unk_32 == 0,
              "Open mode must re-pin tick 9 on FACE_BLINK_CLOSED portraits every frame");
    }
    TickViewer(0, DPAD_DOWN);
    CHECK(gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_HALF
          && sLastBlinkGotoLabel == 3 && sFakeBlinkProc.unk_32 == 3,
          "DOWN #2 must select Half eye mode (LABEL 3)");
    /* START in Half mode plays blink pulse (LABEL 1) then reapplies Half (LABEL 3). */
    TickViewer(START_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.blinkTriggerCount == 1
          && sLastBlinkGotoLabel == 1,
          "START in Half mode must trigger blink pulse (LABEL 1)");
    sFakeBlinkProc.unk_32 = 0; /* simulate FaceBlink_Init reset at tick 10 */
    for (i = 0; i < 11; ++i)
        TickViewer(0, 0);
    CHECK(gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_HALF
          && sLastBlinkGotoLabel == 3 && sFakeBlinkProc.unk_32 == 3,
          "Half mode must be reapplied after START blink pulse completes");

    TickViewer(0, DPAD_DOWN);
    CHECK(gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_CLOSED
          && sLastBlinkGotoLabel == 2 && sFakeBlinkProc.unk_32 == 2,
          "DOWN #3 must select Closed eye mode (LABEL 2)");
    /* START in Closed mode plays blink pulse (LABEL 1) then reapplies Closed (LABEL 2). */
    TickViewer(START_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.blinkTriggerCount == 2
          && sLastBlinkGotoLabel == 1,
          "START in Closed mode must trigger blink pulse (LABEL 1)");
    sFakeBlinkProc.unk_32 = 0; /* simulate FaceBlink_Init reset at tick 10 */
    for (i = 0; i < 11; ++i)
        TickViewer(0, 0);
    CHECK(gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_CLOSED
          && sLastBlinkGotoLabel == 2 && sFakeBlinkProc.unk_32 == 2,
          "Closed mode must be reapplied after START blink pulse completes");

    TickViewer(0, DPAD_DOWN);
    CHECK(gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_WINK
          && sLastBlinkGotoLabel == 4 && sFakeBlinkProc.unk_32 == 4,
          "DOWN #4 must select Wink eye mode (LABEL 4)");
    /* fid 4 has blinkKind == 6: after the 10-frame wink pulse finishes, it must
     * park open at LABEL 1 tick 9 rather than falling through to LABEL 97. */
    for (i = 0; i < 10; ++i)
        TickViewer(0, 0);
    CHECK(sLastBlinkGotoLabel == 1 && sFakeBlinkProc.unk_32 == 0 && sFakeBlinkProc.unk_34 == 9,
          "FACE_BLINK_CLOSED portrait in Wink mode must park open at LABEL 1 tick 9 after pulse");
    sFakeBlinkProc.unk_34 = 10;
    TickViewer(0, 0);
    CHECK(sFakeBlinkProc.unk_34 == 9 && sFakeBlinkProc.unk_32 == 0,
          "FACE_BLINK_CLOSED portrait must stay pinned open between wink pulses");
    TickViewer(START_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.blinkTriggerCount == 3
          && sLastBlinkGotoLabel == 4,
          "START in Wink mode must trigger wink (LABEL 4)");
    for (i = 0; i < 10; ++i)
        TickViewer(0, 0);
    CHECK(sLastBlinkGotoLabel == 1 && sFakeBlinkProc.unk_34 == 9,
          "START wink pulse on FACE_BLINK_CLOSED portrait must also park open afterward");
    TickViewer(0, DPAD_DOWN);
    CHECK(gDebugToolsFaceViewerProbe.eyeMode == DEBUGTOOLS_FACE_EYE_AUTO,
          "DOWN #5 must wrap back to Auto");
    TickViewer(START_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.blinkTriggerCount == 4
          && sLastBlinkGotoLabel == 1,
          "START in Auto mode must trigger instant blink (LABEL 1)");

    /* Toggle flip with SELECT. */
    TickViewer(SELECT_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.flipped == 1
          && (sLastFaceDisp & FACE_DISP_FLIPPED) != 0,
          "SELECT #1 must enable horizontal flip");
    TickViewer(SELECT_BUTTON, 0);
    CHECK(gDebugToolsFaceViewerProbe.flipped == 0
          && (sLastFaceDisp & FACE_DISP_FLIPPED) == 0,
          "SELECT #2 must clear horizontal flip");

    /* Verify redraws never leaked font tiles past initial textBase + 96. */
    CHECK(sFont.chr_counter == 10 + 8 * 12,
          "panel redraws must reset chr_counter to textBase without leaking tiles");

    /* Close with B: verify complete restoration and hub return. */
    TickViewer(B_BUTTON, 0);
    CHECK(sViewerProcActive == 0
          && gDebugToolsFaceViewerProbe.active == 0
          && gDebugToolsFaceViewerProbe.closeCount == 1
          && sReturnToHubCalls == 1
          && sSetupFaceNullCalls == 1,
          "B must close viewer, restore SetupFaceGfxData(NULL), and return to hub");
    CHECK(memcmp(PAL_OBJ(8), initialPal, sizeof(initialPal)) == 0,
          "closing viewer must restore PAL_OBJ(8) byte-for-byte");
    CHECK(gLCDControlBuffer.dispcnt.obj_on == 0
          && gLCDControlBuffer.dispcnt.obj1dMap == 1,
          "closing viewer must restore prior dispcnt obj_on and obj1dMap");
    CHECK(sFakeLcgRn == 0xCAFEBABEu,
          "closing viewer must restore shared gLCGRNValue so Summon Phantom RNG is untouched");
    CHECK(sFont.chr_counter == 10,
          "closing viewer must restore gActiveFont->chr_counter before returning to hub");

    /* 4. Map context forced teardown must refresh unit sprites and be idempotent. */
    sDiagContext = DEBUGTOOLS_DIAG_CONTEXT_MAP;
    sQueuedBuilder();
    CHECK(sViewerProcActive == 1 && gDebugToolsFaceViewerProbe.openCount == 2,
          "reopening viewer in Map context must succeed");
    CHECK(sFont.chr_counter == 10 + 8 * 12,
          "reopening viewer after clean close must reuse the same textBase without drift");
    DebugTools_CleanupFaceViewer();
    DebugTools_CleanupFaceViewer();
    CHECK(sViewerProcActive == 0
          && gDebugToolsFaceViewerProbe.active == 0
          && gDebugToolsFaceViewerProbe.closeCount == 2
          && sFont.chr_counter == 10
          && sRefreshUnitSpritesCalls == 1
          && sPrepRestoreObjGfxCalls == 0,
          "forced cleanup must restore chr_counter, be idempotent, and refresh unit sprites on Map");

    /* 4b. Prep context teardown must reload overwritten Prep OBJ VRAM. */
    sDiagContext = DEBUGTOOLS_DIAG_CONTEXT_PREP;
    sQueuedBuilder();
    CHECK(sViewerProcActive == 1 && gDebugToolsFaceViewerProbe.openCount == 3,
          "opening viewer in Prep context must succeed");
    DebugTools_CleanupFaceViewer();
    CHECK(sViewerProcActive == 0
          && gDebugToolsFaceViewerProbe.closeCount == 3
          && sPrepRestoreObjGfxCalls == 1,
          "Prep teardown must restore overwritten Prep AtMenu OBJ VRAM");

    /* 5. Concurrent FaceProc guard: reject opening without touching SetupFaceGfxData. */
    {
        int setupBefore = sSetupFaceCustomCalls;
        int returnBefore = sReturnToHubCalls;

        gFaces[1] = &sFakeFaceProc;
        rc = sRegisteredBuiltin.onSelected(NULL, NULL);
        CHECK(rc == MENU_ACT_SND6B,
              "selecting Face Viewer while another FaceProc is active must reject cleanly");
        sQueuedBuilder();
        CHECK(sViewerProcActive == 0
              && sSetupFaceCustomCalls == setupBefore
              && sReturnToHubCalls == returnBefore + 1
              && gFaces[1] == &sFakeFaceProc,
              "StartSession must fail closed and return to hub without altering shared face config");
        gFaces[1] = NULL;
    }

    /* 6. Empty portrait table must fail closed cleanly. */
    sSimulateEmptyTable = 1;
    CHECK(DebugToolsFace_CountValidPortraits() == 0, "empty table count must be 0");
    CHECK(DebugToolsFace_StepPortrait(2, 1) == 0, "empty table step must return 0");
    rc = sRegisteredBuiltin.onSelected(NULL, NULL);
    CHECK(rc == MENU_ACT_SND6B, "selecting Face Viewer on empty table must reject cleanly");
    sSimulateEmptyTable = 0;

    printf("DEBUGTOOLS_FACE_HOST_TEST: PASS\n");
    return 0;
}
