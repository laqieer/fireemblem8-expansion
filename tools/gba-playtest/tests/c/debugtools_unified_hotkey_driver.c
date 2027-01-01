/*
 * Issue #583 -- host-executed behavioral regression driver for the unified
 * SELECT+R Debug-Tools hotkey across Title, Map, and Prep (both main Prep
 * menu PrepMenu_CtrlLoop and Prep View-Map), plus disabled-build negative
 * control.
 *
 * Links directly against the real, unmodified src/debugtools_registry.c
 * and src/prep_menuproc.c (using -ffunction-sections -fdata-sections
 * -Wl,--gc-sections) so real production PrepMenu_CtrlLoop and
 * DebugTools_{Title,Map,Prep}HotkeyCheck execute under positive, reentrant,
 * modal-guard, redraw, and disabled inputs.
 */
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "ap.h"
#include "bm.h"
#include "bmlib.h"
#include "fontgrp.h"
#include "hardware.h"
#include "prepscreen.h"
#include "proc.h"
#include "uimenu.h"
#include "uiutils.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_UNIFIED_HOTKEY_HOST_TEST: FAIL: %s\n", msg); \
            return 1; \
        } \
    } while (0)

struct KeyStatusBuffer gUnifiedKeyStatus = {0};
struct KeyStatusBuffer * CONST_DATA gKeyStatusPtr = &gUnifiedKeyStatus;
struct LCDControlBuffer gLCDControlBuffer = {0};
struct PlaySt gPlaySt = {0};
u16 gBG0TilemapBuffer[32 * 32] = {0};
u16 gBG1TilemapBuffer[32 * 32] = {0};
u8 gGenericBuffer[0x2000] = {0};
u8 CONST_DATA gTsa_PrepAtMenuRightPanel[] = {0};
u8 CONST_DATA gTsa_PrepAtMenuLeftPanel[] = {0};
struct ProcCmd CONST_DATA ProcScr_AtMenu[] = { PROC_END };

static struct Font sFont = {0};
struct Font* gActiveFont = &sFont;

static int sInLinkArena = 0;
static int sAtMenuAlive = 1;
static int sTargetLaunchPending = 0;
static int sMapHandoffCalls = 0;
static int sStartHelpBoxCalls = 0;
static int sCloseHelpBoxCalls = 0;
static int sShowHandCalls = 0;
static int sHideHandCalls = 0;
static int sApSetParamCalls = 0;
static int sLastApX = 0;
static int sLastApY = 0;
static int sPutSpriteExtCalls = 0;
static struct PrepSpriteDrawProc sFakeSpriteDrawProc = {0};
static struct APProc sFakeApProc = {0};
static int sSpriteDrawAlive = 1;
static int sOnPressBCalls = 0;
static int sOnPressStartCalls = 0;
static int sCmdEffectCalls = 0;
static int sClearBgCalls = 0;
static int sDecompressCalls = 0;
static int sFillTileRectCalls = 0;
static int sDrawUiFrame2Calls = 0;
static int sProcGotoCalls = 0;
static int sProcGotoLabels[8] = {0};
static ProcPtr sProcGotoTargets[8] = {0};
static int sLastProcGotoLabel = -1;
static ProcPtr sLastProcGotoTarget = NULL;
static struct ProcPrepMenu* sActivePrepMenu = NULL;
static u8 sFakeAtMenuProc = 0;
static enum DebugToolsDiagnosticsContext sDiagContext =
    DEBUGTOOLS_DIAG_CONTEXT_UNAVAILABLE;
static struct DebugToolsDiagnosticsSnapshot sDiagSnapshot = {0};

s8 CheckInLinkArena(void)
{
    return (s8)sInLinkArena;
}

u16* BG_GetMapBuffer(int bg)
{
    return bg == 1 ? gBG1TilemapBuffer : gBG0TilemapBuffer;
}

void BG_EnableSyncByMask(int mask)
{
    (void)mask;
}

void ClearBg0Bg1(void)
{
    sClearBgCalls++;
}

void Decompress(const void* src, void* dst)
{
    (void)src;
    (void)dst;
    sDecompressCalls++;
}

void CallARM_FillTileRect(u16* tilemap, const void* tsa, int tileref)
{
    (void)tilemap;
    (void)tsa;
    (void)tileref;
    sFillTileRectCalls++;
}

void DrawUiFrame2(int x, int y, int w, int h, int style)
{
    (void)x;
    (void)y;
    (void)w;
    (void)h;
    (void)style;
    sDrawUiFrame2Calls++;
}

void ResetSysHandCursor(ProcPtr proc)
{
    (void)proc;
}

void DisplaySysHandCursorTextShadow(int tile, int pal)
{
    (void)tile;
    (void)pal;
}

void ShowSysHandCursor(int x, int y, int width, u16 oam2)
{
    (void)x;
    (void)y;
    (void)width;
    (void)oam2;
    sShowHandCalls++;
}

void HideSysHandCursor(void)
{
    sHideHandCalls++;
}

void APProc_SetParameters(struct APProc* proc, int x, int y, int tileBase)
{
    (void)proc;
    (void)tileBase;
    sApSetParamCalls++;
    sLastApX = x;
    sLastApY = y;
}

void PutSpriteExt(int layer, int xOam1, int yOam0, const u16* obj, int oam2)
{
    (void)layer;
    (void)xOam1;
    (void)yOam0;
    (void)obj;
    (void)oam2;
    sPutSpriteExtCalls++;
}

u16 CONST_DATA gObject_32x16[] = {0};
u16 CONST_DATA Sprite_PrepStartButton[] = {0};
u16 CONST_DATA Sprite_PrepBButton[] = {0};
u16 CONST_DATA obj_PrepUnitselect_1[] = {0};
u16 CONST_DATA AP_DrawPreparationsBanner[] = {0};
int Prep_HasUnitDeployed(void) { return 0; }
void ForceSyncUnitSpriteSheet(void) {}
ProcPtr APProc_Create(const void* apDef, int x, int y, int tileBase, int anim, int aObjNode)
{
    (void)apDef; (void)x; (void)y; (void)tileBase; (void)anim; (void)aObjNode;
    return NULL;
}
void APProc_Delete(struct APProc* proc) { (void)proc; }
bool8 IsChapterMonsterSpawnActive(u8 chapter) { (void)chapter; return false; }
const struct ROMChapterData* GetROMChapterStruct(unsigned chIndex)
{
    (void)chIndex;
    return NULL;
}

void DisplayFrozenUiHand(int x, int y)
{
    (void)x;
    (void)y;
}

void StartHelpBox(int x, int y, int msgId)
{
    (void)x;
    (void)y;
    (void)msgId;
    sStartHelpBoxCalls++;
}

void CloseHelpBox(void)
{
    sCloseHelpBoxCalls++;
}

void m4aSongNumStart(u16 songId)
{
    (void)songId;
}

void ClearText(struct Text* text)
{
    (void)text;
}

void InitText(struct Text* text, int tileWidth)
{
    (void)text;
    (void)tileWidth;
}

void Text_SetColor(struct Text* text, int colorId)
{
    (void)text;
    (void)colorId;
}

void Text_DrawString(struct Text* text, const char* str)
{
    (void)text;
    (void)str;
}

void PutText(struct Text* text, u16* dest)
{
    (void)text;
    (void)dest;
}

void PutDrawText(
    struct Text* text,
    u16* dest,
    int colorId,
    int x,
    int tileWidth,
    const char* str)
{
    (void)text;
    (void)dest;
    (void)colorId;
    (void)x;
    (void)tileWidth;
    (void)str;
}

char* GetStringFromIndex(int index)
{
    static char sDummy[] = "Prep";
    (void)index;
    return sDummy;
}

void RedrawMenu(struct MenuProc* menu)
{
    (void)menu;
}

void DrawMenuItemHover(struct MenuProc* menu, int item, s8 hover)
{
    (void)menu;
    (void)item;
    (void)hover;
}

u8 MenuAlwaysEnabled(const struct MenuItemDef* def, int number)
{
    (void)def;
    (void)number;
    return MENU_ENABLED;
}

u8 MenuAlwaysDisabled(const struct MenuItemDef* def, int number)
{
    (void)def;
    (void)number;
    return MENU_DISABLED;
}

struct Proc* EndMenu(struct MenuProc* proc)
{
    if (proc != NULL && proc->def != NULL && proc->def->onEnd != NULL)
        proc->def->onEnd(proc);
    return (struct Proc*)proc;
}

struct MenuProc* StartOrphanMenu(const struct MenuDef* def)
{
    (void)def;
    /* Deliberately does NOT zero gKeyStatusPtr->newKeys here so this host
     * test proves DebugTools_TryOpenFromContext itself clears the entry
     * combo bits from newKeys! */
    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd* script, ProcPtr parent)
{
    (void)script;
    (void)parent;
    return (ProcPtr)1;
}

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    if (script == ProcScr_AtMenu)
        return sAtMenuAlive ? (ProcPtr)&sFakeAtMenuProc : NULL;
    if (script == ProcScr_PrepMenu)
        return (ProcPtr)sActivePrepMenu;
    if (script == ProcScr_PrepScreenSpriteDraw)
        return sSpriteDrawAlive ? (ProcPtr)&sFakeSpriteDrawProc : NULL;
    return NULL;
}

void Proc_End(ProcPtr proc)
{
    (void)proc;
}

void Proc_Goto(ProcPtr proc, int label)
{
    if (sProcGotoCalls < 8)
    {
        sProcGotoTargets[sProcGotoCalls] = proc;
        sProcGotoLabels[sProcGotoCalls] = label;
    }
    sProcGotoCalls++;
    sLastProcGotoTarget = proc;
    sLastProcGotoLabel = label;
}

void DebugTools_RegisterBuiltinActions(void) {}
void DebugTools_RegisterChapter4PrepAction(void) {}
void DebugTools_RegisterWeatherFogActions(void) {}
void DebugTools_RegisterExtendedToolActions(void) {}
void DebugTools_RegisterMusicPreviewAction(void) {}
void DebugTools_CleanupMusicPreview(void) {}
void DebugTools_RegisterFaceViewerAction(void) {}
void DebugTools_CleanupFaceViewer(void) {}
void DebugTools_RegisterWinChapterAction(void) {}
int DebugTools_CanTriggerChapterVictory(void) { return 0; }
int DebugTools_TriggerChapterVictoryFromOrigin(enum DebugToolsWinOrigin origin) { (void)origin; return 0; }
void DebugToolsPhaseControl_Reset(void) {}
void DebugToolsSaveState_OnHubReturn(void) {}

#if FE8_EXPANSION_DEBUGTOOLS_ENABLED
u8 DebugTools_CancelMenu(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)menu;
    (void)item;
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6B;
}

enum DebugToolsResult DebugToolsDiagnostics_BeginSession(void)
{
    return DEBUGTOOLS_OK;
}

void DebugToolsDiagnostics_EndSession(int forced)
{
    (void)forced;
}

void DebugToolsDiagnostics_ForceCloseSession(void)
{
}

void DebugToolsDiagnostics_ClearOwnedSurface(void)
{
}

int DebugToolsDiagnostics_NeedsSideWindowVBlankBarrier(void)
{
    return 0;
}

int DebugToolsDiagnostics_IsPrepAtMenuOverlayActive(void)
{
    return 0;
}

void DebugToolsDiagnostics_SetSessionContext(
    enum DebugToolsDiagnosticsContext context)
{
    sDiagContext = context;
}

void DebugToolsDiagnostics_ClearSessionContext(void)
{
    sDiagContext = DEBUGTOOLS_DIAG_CONTEXT_UNAVAILABLE;
}

enum DebugToolsDiagnosticsContext DebugToolsDiagnostics_GetSessionContext(void)
{
    return sDiagContext;
}

void DebugToolsDiagnostics_SetActiveMenu(struct MenuProc* menu)
{
    (void)menu;
}

void DebugToolsDiagnostics_ClearActiveMenu(struct MenuProc* menu)
{
    (void)menu;
}

struct MenuProc* DebugToolsDiagnostics_GetActiveMenu(void)
{
    return NULL;
}

struct MenuProc* DebugToolsDiagnostics_StartOwnedMenu(
    const struct MenuDef* menuDef)
{
    (void)menuDef;
    return NULL;
}

int DebugToolsDiagnostics_IsRestoring(void)
{
    return 0;
}

const struct DebugToolsDiagnosticsSnapshot* DebugToolsDiagnostics_GetSnapshot(void)
{
    return &sDiagSnapshot;
}

void DebugToolsDiagnostics_DrawStatusText(struct MenuProc* menu, const char* text)
{
    (void)menu;
    (void)text;
}

enum DebugToolsResult DebugToolsDiagnostics_RefreshSnapshot(void)
{
    return DEBUGTOOLS_OK;
}

void DebugToolsDiagnostics_RecordViewOpen(int engineView)
{
    (void)engineView;
}

int DebugTools_IsTargetLaunchPending(void)
{
    return sTargetLaunchPending;
}

int DebugTools_QueueMapLaunchHandoff(void)
{
    if (!sTargetLaunchPending)
        return 0;
    sMapHandoffCalls++;
    return 1;
}
#endif /* FE8_EXPANSION_DEBUGTOOLS_ENABLED */

static u8 FakeOnPressB(ProcPtr parent)
{
    (void)parent;
    sOnPressBCalls++;
    return 1;
}

static u8 FakeOnPressStart(ProcPtr parent)
{
    (void)parent;
    sOnPressStartCalls++;
    return 1;
}

static void FakeCmdEffect(ProcPtr parent)
{
    (void)parent;
    sCmdEffectCalls++;
}

static void SetKeys(u16 held, u16 newlyPressed, u16 repeated)
{
    gUnifiedKeyStatus.heldKeys = held;
    gUnifiedKeyStatus.newKeys = newlyPressed;
    gUnifiedKeyStatus.repeatedKeys = repeated;
}

int main(void)
{
    struct ProcPrepMenu prepMenu;
    struct ProcPrepMenuItem item0;
    struct ProcPrepMenuItem item1;

    /* 1. Verify unified default hotkey mask across all three contexts. */
    CHECK(FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK == (SELECT_BUTTON | R_BUTTON),
          "title default hotkey must be SELECT+R");
    CHECK(FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK == (SELECT_BUTTON | R_BUTTON),
          "map default hotkey must be SELECT+R");
    CHECK(FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK == (SELECT_BUTTON | R_BUTTON),
          "prep default hotkey must be SELECT+R");

    memset(&prepMenu, 0, sizeof(prepMenu));
    memset(&item0, 0, sizeof(item0));
    memset(&item1, 0, sizeof(item1));
    PrepMenu_OnInit(&prepMenu);
    item0.index = 0;
    item0.effect = FakeCmdEffect;
    item0.msg = 0x574;
    item0.msg_rtext = 0x5BB;
    item1.index = 1;
    item1.effect = FakeCmdEffect;
    item1.msg = 0x576;
    item1.msg_rtext = 0x5BC;
    prepMenu.cmds[0] = &item0;
    prepMenu.cmds[1] = &item1;
    prepMenu.max_index = 2;
    prepMenu.xPos = 1;
    prepMenu.yPos = 6;
    prepMenu.on_PressB = FakeOnPressB;
    prepMenu.on_PressStart = FakeOnPressStart;
    sActivePrepMenu = &prepMenu;
    gPlaySt.chapterStateBits = PLAY_FLAG_PREPSCREEN;

#if FE8_EXPANSION_DEBUGTOOLS_ENABLED
    /* 2. Legacy hotkeys SELECT+L and SELECT+B must NOT open Debug-Tools. */
    SetKeys(SELECT_BUTTON | L_BUTTON, SELECT_BUTTON | L_BUTTON, 0);
    DebugTools_MapHotkeyCheck();
    CHECK(!DebugTools_IsHubActive(), "SELECT+L must no longer open map hub");

    SetKeys(SELECT_BUTTON | B_BUTTON, SELECT_BUTTON | B_BUTTON, 0);
    DebugTools_PrepHotkeyCheck();
    CHECK(!DebugTools_IsHubActive(), "SELECT+B must no longer open prep hub");

    /* 3. Unified SELECT+R opens Title and Map hubs and consumes newKeys. */
    SetKeys(SELECT_BUTTON | R_BUTTON, SELECT_BUTTON | R_BUTTON, 0);
    DebugTools_TitleHotkeyCheck();
    CHECK(DebugTools_IsHubActive(), "SELECT+R must open title hub");
    CHECK((gKeyStatusPtr->newKeys & (SELECT_BUTTON | R_BUTTON)) == 0,
          "title SELECT+R open must consume SELECT|R from newKeys");
    CHECK(gDebugToolsProbe.hubOpenCount == 1, "title open must set hubOpenCount=1");

    SetKeys(SELECT_BUTTON | R_BUTTON, R_BUTTON, 0);
    DebugTools_TitleHotkeyCheck();
    CHECK(gDebugToolsProbe.hubOpenCount == 1, "reentrant title SELECT+R must be idempotent");
    CHECK((gKeyStatusPtr->newKeys & R_BUTTON) == 0,
          "reentrant title SELECT+R must consume R from newKeys");
    DebugTools_ForceSessionCleanup();
    CHECK(!DebugTools_IsHubActive(), "title cleanup must deactivate hub");

    /* 3b. Reserved Autoplay chord (SELECT+START+R) must NOT be intercepted by
     * DebugTools_MapHotkeyCheck, leaving newKeys intact for Autoplay. */
    SetKeys(SELECT_BUTTON | START_BUTTON | R_BUTTON, R_BUTTON, 0);
    DebugTools_MapHotkeyCheck();
    CHECK(!DebugTools_IsHubActive(),
          "map SELECT+START+R must yield to Autoplay instead of opening hub");
    CHECK((gKeyStatusPtr->newKeys & R_BUTTON) == R_BUTTON,
          "map SELECT+START+R must leave R untouched in newKeys for Autoplay");
    CHECK(gDebugToolsProbe.hubOpenCount == 1,
          "map SELECT+START+R must not increment hubOpenCount");

    SetKeys(SELECT_BUTTON | R_BUTTON, R_BUTTON, 0);
    DebugTools_MapHotkeyCheck();
    CHECK(DebugTools_IsHubActive(), "SELECT+R must open map hub");
    CHECK((gKeyStatusPtr->newKeys & R_BUTTON) == 0,
          "map SELECT+R open must consume R from newKeys so stat screen never fires");
    CHECK(gDebugToolsProbe.hubOpenCount == 2, "map open must set hubOpenCount=2");

    SetKeys(SELECT_BUTTON | R_BUTTON, R_BUTTON, 0);
    DebugTools_MapHotkeyCheck();
    CHECK(gDebugToolsProbe.hubOpenCount == 2, "reentrant map SELECT+R must be idempotent");
    CHECK((gKeyStatusPtr->newKeys & R_BUTTON) == 0,
          "reentrant map SELECT+R must consume R from newKeys");
    DebugTools_ForceSessionCleanup();

    /* 4. Main Prep menu (PrepMenu_CtrlLoop): SELECT+R opens Debug-Tools
     * directly ahead of bare R (help box) and B (cancel/exit)! */
    sStartHelpBoxCalls = 0;
    sOnPressBCalls = 0;
    sShowHandCalls = 0;
    sHideHandCalls = 0;
    sApSetParamCalls = 0;
    sLastApY = 16;
    sFakeSpriteDrawProc.apProc = &sFakeApProc;
    sFakeSpriteDrawProc.kind = 0;
    sFakeSpriteDrawProc.buttonStartSolid = 1;
    sFakeSpriteDrawProc.buttonBSolid = 1;
    SetKeys(SELECT_BUTTON | R_BUTTON, R_BUTTON, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(DebugTools_IsHubActive(),
          "SELECT+R inside PrepMenu_CtrlLoop must open Debug-Tools hub");
    CHECK(sHideHandCalls == 1,
          "opening hub from PrepMenu_CtrlLoop must call HideSysHandCursor()");
    CHECK(sApSetParamCalls >= 1 && sLastApY == 200,
          "opening hub on AtMenu must move Preparations AP banner offscreen (y=200)");
    sPutSpriteExtCalls = 0;
    PrepSpriteDraw_Loop(&sFakeSpriteDrawProc);
    CHECK(sPutSpriteExtCalls == 0 && sLastApY == 200,
          "PrepSpriteDraw_Loop must draw zero Prep sprites while hub is active");
    CHECK(gDebugToolsProbe.hubOpenCount == 3,
          "main Prep menu SELECT+R must increment hubOpenCount to 3");
    CHECK(gDebugToolsProbe.prepScreenObservedCount == 1,
          "main Prep menu SELECT+R must observe PLAY_FLAG_PREPSCREEN");
    CHECK((gKeyStatusPtr->newKeys & R_BUTTON) == 0,
          "main Prep menu SELECT+R must consume R from newKeys");
    CHECK(sStartHelpBoxCalls == 0 && prepMenu.do_help == 0,
          "main Prep menu SELECT+R must not trigger bare R help box");
    CHECK(sOnPressBCalls == 0,
          "main Prep menu SELECT+R must not trigger B exit/cancel");
    CHECK(sShowHandCalls == 0,
          "PrepMenu_CtrlLoop must not draw Prep hand cursor on opening frame");

    /* 5. While hub is active, PrepMenu_CtrlLoop ignores B, R, A, START, DPAD. */
    SetKeys(B_BUTTON | R_BUTTON | A_BUTTON | START_BUTTON | DPAD_DOWN,
            B_BUTTON | R_BUTTON | A_BUTTON | START_BUTTON | DPAD_DOWN,
            DPAD_DOWN);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(sOnPressBCalls == 0 && sStartHelpBoxCalls == 0
          && sCmdEffectCalls == 0 && sOnPressStartCalls == 0
          && prepMenu.cur_index == 0 && sShowHandCalls == 0,
          "PrepMenu_CtrlLoop must ignore all vanilla keys while hub is active");

    /* Direct reentrant DebugTools_PrepHotkeyCheck also consumes newKeys. */
    SetKeys(SELECT_BUTTON | R_BUTTON, R_BUTTON, 0);
    DebugTools_PrepHotkeyCheck();
    CHECK(gDebugToolsProbe.hubOpenCount == 3,
          "reentrant prep SELECT+R must not increment hubOpenCount");
    CHECK((gKeyStatusPtr->newKeys & R_BUTTON) == 0,
          "reentrant prep SELECT+R must consume R from newKeys");

    /* 6. Normal hub session end triggers AtMenu overlay exit + panel/sprite restore! */
    {
        u8 savedPrios = 0;
        u8 savedBg2On = 0;
        gLCDControlBuffer.bg0cnt.priority = 0;
        gLCDControlBuffer.bg1cnt.priority = 2;
        gLCDControlBuffer.bg2cnt.priority = 1;
        gLCDControlBuffer.dispcnt.bg2_on = 1;
        sClearBgCalls = 0;
        sHideHandCalls = 0;
        sLastApY = 16;
        DebugToolsPrep_EnterAtMenuOverlay(&savedPrios, &savedBg2On);
        CHECK(gLCDControlBuffer.bg0cnt.priority == 0
              && gLCDControlBuffer.bg1cnt.priority == 1
              && gLCDControlBuffer.bg2cnt.priority == 2
              && gLCDControlBuffer.dispcnt.bg2_on == 0
              && sClearBgCalls == 1 && sHideHandCalls == 1 && sLastApY == 200,
              "real DebugToolsPrep_EnterAtMenuOverlay must isolate BG priorities, hide BG2/cursor/banner, and clear BG0/BG1");
        DebugToolsPrep_ExitAtMenuOverlay(savedPrios, savedBg2On);
        CHECK(gLCDControlBuffer.bg0cnt.priority == 0
              && gLCDControlBuffer.bg1cnt.priority == 2
              && gLCDControlBuffer.bg2cnt.priority == 1
              && gLCDControlBuffer.dispcnt.bg2_on == 1,
              "real DebugToolsPrep_ExitAtMenuOverlay must restore exact AtMenu BG priorities and BG2 visibility");
    }
    DebugToolsDiagnostics_OnSessionRestored();
    CHECK(!DebugTools_IsHubActive(), "restored session must deactivate hub");
    sClearBgCalls = 0;
    sDecompressCalls = 0;
    sFillTileRectCalls = 0;
    sPutSpriteExtCalls = 0;
    DebugTools_RestorePrepMenuScreen();
    CHECK(sLastApX == 60 && sLastApY == 16,
          "DebugTools_RestorePrepMenuScreen must restore Preparations banner to (60,16)");
    CHECK(sClearBgCalls == 1 && sDecompressCalls == 2 && sFillTileRectCalls == 2,
          "DebugTools_RestorePrepMenuScreen must clear BG0/BG1 and restore both AtMenu panels");
    PrepSpriteDraw_Loop(&sFakeSpriteDrawProc);
    CHECK(sPutSpriteExtCalls > 0 && sLastApY == 16,
          "PrepSpriteDraw_Loop must resume drawing Prep sprites after hub close");
    SetKeys(0, 0, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(sShowHandCalls == 1,
          "PrepMenu_CtrlLoop must resume drawing Prep hand cursor after hub close");

    /* 6b. Rejected-open rollback: redrawPending was NOT marked by PrepMenu_CtrlLoop,
     * yet DebugTools_RestorePrepMenuScreen() must still reconstruct AtMenu and
     * PrepMapMenu panels whenever a live PrepMenu exists. */
    DebugTools_ClearPrepMenuRedrawPending();
    sClearBgCalls = 0;
    sDecompressCalls = 0;
    sFillTileRectCalls = 0;
    sLastApY = 200;
    DebugTools_RestorePrepMenuScreen();
    CHECK(sLastApX == 60 && sLastApY == 16
          && sClearBgCalls == 1 && sDecompressCalls == 2 && sFillTileRectCalls == 2,
          "rejected-open AtMenu rollback must restore panels and banner without redrawPending");

    sAtMenuAlive = 0;
    DebugTools_ClearPrepMenuRedrawPending();
    sClearBgCalls = 0;
    sDrawUiFrame2Calls = 0;
    DebugTools_RestorePrepMenuScreen();
    CHECK(sClearBgCalls == 1 && sDrawUiFrame2Calls == 1,
          "rejected-open PrepMapMenu rollback must redraw frame without redrawPending");
    sAtMenuAlive = 1;

    /* 7. Bare R still works normally for help box, and SELECT+R is blocked while help box open. */
    SetKeys(R_BUTTON, R_BUTTON, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(sStartHelpBoxCalls == 1 && prepMenu.do_help == 1,
          "bare R on main Prep menu must still open help box");

    SetKeys(SELECT_BUTTON | R_BUTTON, SELECT_BUTTON | R_BUTTON, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(!DebugTools_IsHubActive(),
          "SELECT+R must not open hub while Prep help box is modal");
    CHECK(prepMenu.do_help == 0 && sCloseHelpBoxCalls == 1,
          "modal help box handles R/B close without opening Debug-Tools");

    /* 8. Link Arena and non-prep state must NOT open Debug-Tools from PrepMenu_CtrlLoop. */
    sInLinkArena = 1;
    SetKeys(SELECT_BUTTON | R_BUTTON, SELECT_BUTTON | R_BUTTON, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(!DebugTools_IsHubActive(),
          "Link Arena PrepMenu must not open Debug-Tools");
    sInLinkArena = 0;

    gPlaySt.chapterStateBits = 0;
    SetKeys(SELECT_BUTTON | R_BUTTON, SELECT_BUTTON | R_BUTTON, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(!DebugTools_IsHubActive(),
          "PrepMenu without PLAY_FLAG_PREPSCREEN must not open Debug-Tools");
    gPlaySt.chapterStateBits = PLAY_FLAG_PREPSCREEN;

    /* 9. PrepMapMenu (AtMenu absent): SELECT+R opens and close redraws via DrawUiFrame2. */
    sAtMenuAlive = 0;
    SetKeys(SELECT_BUTTON | R_BUTTON, SELECT_BUTTON | R_BUTTON, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(DebugTools_IsHubActive(), "PrepMapMenu SELECT+R must open Debug-Tools");
    DebugToolsDiagnostics_OnSessionRestored();
    sClearBgCalls = 0;
    sDrawUiFrame2Calls = 0;
    SetKeys(0, 0, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(sClearBgCalls == 1 && sDrawUiFrame2Calls == 1,
          "returning to PrepMapMenu after hub close must redraw menu frame");

    /* 10. Pending Chapter/Skirmish launch from AtMenu parks PrepMenu at idle
     * label 2 before redirecting AtMenu to label 6, so AtMenu's multi-yield
     * teardown runs once without PrepMenu_CtrlLoop resetting label 6 every tick. */
    sAtMenuAlive = 1;
    sTargetLaunchPending = 1;
    sProcGotoCalls = 0;
    sMapHandoffCalls = 0;
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(sProcGotoCalls == 2
          && sProcGotoTargets[0] == (ProcPtr)&prepMenu && sProcGotoLabels[0] == 2
          && sProcGotoTargets[1] == (ProcPtr)&sFakeAtMenuProc && sProcGotoLabels[1] == 6
          && sMapHandoffCalls == 0,
          "pending selector launch in AtMenu must park PrepMenu at label 2 before AtMenu label 6");

    /* Once AtMenu is gone, PrepMenu_CtrlLoop queues the map launch handoff. */
    sAtMenuAlive = 0;
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(sMapHandoffCalls == 1,
          "pending selector launch in PrepMapMenu must queue map launch handoff");

    printf("DEBUGTOOLS_UNIFIED_HOTKEY_HOST_TEST: PASS\n");
#else
    /* Disabled / release build negative control: SELECT+R never opens hub
     * and gDebugToolsProbe stays completely zero. */
    SetKeys(SELECT_BUTTON | R_BUTTON, SELECT_BUTTON | R_BUTTON, 0);
    PrepMenu_CtrlLoop(&prepMenu);
    CHECK(!DebugTools_IsHubActive(), "release build must never activate hub");
    CHECK(gDebugToolsProbe.hubOpenCount == 0
          && gDebugToolsProbe.prepScreenObservedCount == 0,
          "release build must keep gDebugToolsProbe all-zero on SELECT+R");
    CHECK(sStartHelpBoxCalls == 1 && prepMenu.do_help == 1,
          "release build must leave vanilla R handling untouched");
    printf("DEBUGTOOLS_UNIFIED_HOTKEY_DISABLED_HOST_TEST: PASS\n");
#endif

    return 0;
}
