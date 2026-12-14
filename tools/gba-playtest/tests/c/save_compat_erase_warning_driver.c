/*
 * Host behavioral driver for the real src/save_compat_menu.c compatibility
 * proc flow (issue #453).
 *
 * Links directly against the production src/save_compat_menu.c (both default
 * and -DMODERN=1 builds) with minimal host stubs and executes the real
 * gProcScr_SaveCompatMenu script table, SaveCompatMenu_ShowEraseConfirm(),
 * SaveCompatMenu_RouteEraseChoice(), SaveCompatMenu_DoErase(), and menu
 * callbacks end to end.
 */
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "proc.h"
#include "uimenu.h"
#include "helpbox.h"
#include "statscreen.h"
#include "fontgrp.h"
#include "hardware.h"
#include "uiutils.h"
#include "bm.h"
#include "bmsave.h"
#include "savemenu.h"
#include "sysutil.h"
#include "soundwrapper.h"
#include "gamecontrol.h"
#include "save_format.h"
#include "save_compat_menu.h"

#ifdef MODERN
#include "expansion_locale.h"
#include "expansion_msg_ids.h"
#endif

extern struct MenuDef gSaveCompatMenuDef;
extern struct MenuDef gSaveCompatEraseConfirmMenuDef;

enum
{
    HOST_PROC_FLAG_ENDED    = (1 << 0),
    HOST_PROC_FLAG_BLOCKING = (1 << 1),
    HOST_PROC_FLAG_STARTING = (1 << 3),
    HOST_MAX_PROCS          = 8,
    HOST_MAX_EVENTS         = 256,
    HOST_MAX_SCRIPT_STEPS   = 128,
};

enum HostEventKind
{
    EV_LOAD_HELPBOX_GFX = 1,
    EV_START_HELPBOX,
    EV_CLOSE_HELPBOX,
    EV_START_MENU,
    EV_INIT_GLOBAL_SAVE_INFODATA,
    EV_START_SAVE_MENU,
    EV_SET_NEXT_GAME_ACTION,
};

struct HostEvent
{
    enum HostEventKind kind;
    int value;
};

struct HostProcSlot
{
    struct Proc base;
    u8 extra[64];
    u8 inUse;
};

EWRAM_DATA struct PlaySt gPlaySt;

static struct KeyStatusBuffer sKeyStatus;
struct KeyStatusBuffer * CONST_DATA gKeyStatusPtr = &sKeyStatus;

static struct HostProcSlot sProcPool[HOST_MAX_PROCS];
static struct Proc sParentProc;
static struct MenuProc sMenuProcStorage;
static struct MenuProc *sActiveMenu;
#ifdef MODERN
static u16 sDummyBgMap[32 * 32];
#endif

static struct HostEvent sEvents[HOST_MAX_EVENTS];
static int sEventCount;
static int sRuntimeError;
static char sRuntimeErrorMsg[256];

static int sFadeInFrames;
static int sHelpBoxOpen;
static int sHelpBoxOpenAtErase;
static int sHelpBoxUnderflow;
static int sEraseCalls;
static int sStartSaveMenuCalls;
static ProcPtr sStartSaveMenuParent;
static int sSetNextGameActionCalls;
static int sLastGameActionId;
static enum SaveCompatState sCurrentSramState;

#define CHECK(cond, ...)                                                     \
    do                                                                       \
    {                                                                        \
        if (!(cond))                                                         \
        {                                                                    \
            fprintf(stderr, "SAVE_COMPAT_ERASE_WARNING_HOST_TEST: FAIL: ");  \
            fprintf(stderr, __VA_ARGS__);                                    \
            fprintf(stderr, "\n");                                           \
            return 1;                                                        \
        }                                                                    \
    } while (0)

static void HostFail(const char *msg)
{
    if (!sRuntimeError)
    {
        sRuntimeError = 1;
        snprintf(sRuntimeErrorMsg, sizeof(sRuntimeErrorMsg), "%s", msg);
    }
}

static void RecordEvent(enum HostEventKind kind, int value)
{
    if (sEventCount >= HOST_MAX_EVENTS)
    {
        HostFail("host event log overflow");
        return;
    }

    sEvents[sEventCount].kind = kind;
    sEvents[sEventCount].value = value;
    sEventCount++;
}

static void ResetHostState(enum SaveCompatState initialSramState)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&sKeyStatus, 0, sizeof(sKeyStatus));
    memset(sProcPool, 0, sizeof(sProcPool));
    memset(&sParentProc, 0, sizeof(sParentProc));
    memset(&sMenuProcStorage, 0, sizeof(sMenuProcStorage));
    memset(sEvents, 0, sizeof(sEvents));
    memset(sRuntimeErrorMsg, 0, sizeof(sRuntimeErrorMsg));

    sActiveMenu = NULL;
    sEventCount = 0;
    sRuntimeError = 0;
    sFadeInFrames = 0;
    sHelpBoxOpen = 0;
    sHelpBoxOpenAtErase = -1;
    sHelpBoxUnderflow = 0;
    sEraseCalls = 0;
    sStartSaveMenuCalls = 0;
    sStartSaveMenuParent = NULL;
    sSetNextGameActionCalls = 0;
    sLastGameActionId = -1;
    sCurrentSramState = initialSramState;

    gSaveCompatMenuActive = FALSE;
    gSaveCompatMenuLastState = 0;
}

static void HostUpdateSleep(ProcPtr proc)
{
    struct Proc *p = (struct Proc *)proc;

    p->proc_sleepTime--;
    if (p->proc_sleepTime <= 0)
        Proc_Break(p);
}

static void HostEndProc(struct Proc *proc)
{
    if (proc->proc_flags & HOST_PROC_FLAG_ENDED)
        return;

    proc->proc_script = NULL;
    proc->proc_idleCb = NULL;
    proc->proc_flags |= HOST_PROC_FLAG_ENDED;

    if ((proc->proc_flags & HOST_PROC_FLAG_BLOCKING) && proc->proc_parent != NULL)
        ((struct Proc *)proc->proc_parent)->proc_lockCnt--;
}

/* Named proc opcodes mirroring the PROC_* initializer macros in include/proc.h,
 * verified against those macros at startup by HostVerifyProcOpcodes(). */
enum HostProcOpcode
{
    HOST_PROC_OP_END = 0x00,
    HOST_PROC_OP_NAME = 0x01,
    HOST_PROC_OP_CALL = 0x02,
    HOST_PROC_OP_REPEAT = 0x03,
    HOST_PROC_OP_LABEL = 0x0B,
    HOST_PROC_OP_GOTO = 0x0C,
    HOST_PROC_OP_SLEEP = 0x0E,
    HOST_PROC_OP_WHILE = 0x14,
    HOST_PROC_OP_CALL_ARG = 0x18,
};

static int HostVerifyProcOpcodes(void)
{
    static const struct ProcCmd kMacroEnd = PROC_END;
    static const struct ProcCmd kMacroName = PROC_NAME("probe");
    static const struct ProcCmd kMacroCall = PROC_CALL(NULL);
    static const struct ProcCmd kMacroRepeat = PROC_REPEAT(NULL);
    static const struct ProcCmd kMacroLabel = PROC_LABEL(0);
    static const struct ProcCmd kMacroGoto = PROC_GOTO(0);
    static const struct ProcCmd kMacroSleep = PROC_SLEEP(0);
    static const struct ProcCmd kMacroWhile = PROC_WHILE(NULL);
    static const struct ProcCmd kMacroCallArg = PROC_CALL_ARG(NULL, 0);

    if (kMacroEnd.opcode != HOST_PROC_OP_END
        || kMacroName.opcode != HOST_PROC_OP_NAME
        || kMacroCall.opcode != HOST_PROC_OP_CALL
        || kMacroRepeat.opcode != HOST_PROC_OP_REPEAT
        || kMacroLabel.opcode != HOST_PROC_OP_LABEL
        || kMacroGoto.opcode != HOST_PROC_OP_GOTO
        || kMacroSleep.opcode != HOST_PROC_OP_SLEEP
        || kMacroWhile.opcode != HOST_PROC_OP_WHILE
        || kMacroCallArg.opcode != HOST_PROC_OP_CALL_ARG)
    {
        fprintf(stderr, "HostProcOpcode table out of sync with include/proc.h\n");
        return 0;
    }
    return 1;
}

static int HostExecOneCmd(struct Proc *proc)
{
    const struct ProcCmd *cmd = proc->proc_scrCur;

    switch (cmd->opcode)
    {
    case HOST_PROC_OP_END:
        HostEndProc(proc);
        return 0;

    case HOST_PROC_OP_NAME:
        proc->proc_name = (const char *)cmd->dataPtr;
        proc->proc_scrCur++;
        return 1;

    case HOST_PROC_OP_CALL:
    {
        ProcFunc fn = (ProcFunc)cmd->dataPtr;
        proc->proc_scrCur++;
        fn(proc);
        return 1;
    }

    case HOST_PROC_OP_REPEAT:
        proc->proc_idleCb = (ProcFunc)cmd->dataPtr;
        proc->proc_scrCur++;
        return 0;

    case HOST_PROC_OP_LABEL:
        proc->proc_scrCur++;
        return 1;

    case HOST_PROC_OP_GOTO:
        Proc_Goto(proc, cmd->dataImm);
        return 1;

    case HOST_PROC_OP_SLEEP:
        if (cmd->dataImm != 0)
        {
            proc->proc_sleepTime = cmd->dataImm;
            proc->proc_idleCb = HostUpdateSleep;
        }
        proc->proc_scrCur++;
        return 0;

    case HOST_PROC_OP_WHILE:
    {
        u8 (*fn)(ProcPtr) = (u8 (*)(ProcPtr))cmd->dataPtr;
        proc->proc_scrCur++;
        if (fn(proc) != 0)
        {
            proc->proc_scrCur--;
            return 0;
        }
        return 1;
    }

    case HOST_PROC_OP_CALL_ARG:
    {
        void (*fn)(int, ProcPtr) = (void (*)(int, ProcPtr))cmd->dataPtr;
        short arg = cmd->dataImm;
        proc->proc_scrCur++;
        fn(arg, proc);
        return 1;
    }

    default:
        HostFail("unexpected ProcCmd opcode in gProcScr_SaveCompatMenu");
        return 0;
    }
}

static void HostRunScript(struct Proc *proc)
{
    int steps = 0;

    if (proc->proc_script == NULL || proc->proc_lockCnt > 0 || proc->proc_idleCb != NULL)
        return;

    while (!sRuntimeError && HostExecOneCmd(proc))
    {
        if (proc->proc_script == NULL)
            return;
        if (++steps > HOST_MAX_SCRIPT_STEPS)
        {
            HostFail("proc script exceeded step limit (infinite loop?)");
            return;
        }
    }
}

static void HostStepFrame(struct Proc *proc)
{
    if (proc->proc_script == NULL || (proc->proc_flags & HOST_PROC_FLAG_ENDED))
        return;

    if (proc->proc_lockCnt == 0 && !(proc->proc_flags & HOST_PROC_FLAG_STARTING))
    {
        if (proc->proc_idleCb == NULL)
            HostRunScript(proc);
        if (proc->proc_idleCb != NULL && !(proc->proc_flags & HOST_PROC_FLAG_ENDED))
            proc->proc_idleCb(proc);
    }
}

/* --- Minimal engine stubs required by src/save_compat_menu.c --- */

ProcPtr Proc_StartBlocking(const struct ProcCmd *script, ProcPtr parent)
{
    int i;
    struct Proc *proc = NULL;

    for (i = 0; i < HOST_MAX_PROCS; i++)
    {
        if (!sProcPool[i].inUse)
        {
            memset(&sProcPool[i], 0, sizeof(sProcPool[i]));
            sProcPool[i].inUse = 1;
            proc = &sProcPool[i].base;
            break;
        }
    }

    if (proc == NULL)
    {
        HostFail("proc pool exhausted");
        return NULL;
    }

    proc->proc_script = script;
    proc->proc_scrCur = script;
    proc->proc_parent = parent;
    proc->proc_flags = HOST_PROC_FLAG_STARTING;

    HostRunScript(proc);

    proc->proc_flags &= (u8)(~HOST_PROC_FLAG_STARTING);
    if (proc->proc_script == NULL)
        return NULL;

    proc->proc_flags |= HOST_PROC_FLAG_BLOCKING;
    if (parent != NULL)
        ((struct Proc *)parent)->proc_lockCnt++;

    return proc;
}

void Proc_Break(ProcPtr proc)
{
    ((struct Proc *)proc)->proc_idleCb = NULL;
}

void Proc_Goto(ProcPtr proc, int label)
{
    struct Proc *p = (struct Proc *)proc;
    const struct ProcCmd *cmd;

    for (cmd = p->proc_script; cmd->opcode != 0; cmd++)
    {
        if (cmd->opcode == 0x0B && cmd->dataImm == label)
        {
            p->proc_scrCur = cmd;
            p->proc_idleCb = NULL;
            return;
        }
    }

    HostFail("Proc_Goto target label not found");
}

void SaveMenu_Init(void) {}
void ResetTextFont(void) {}
void LoadUiFrameGraphics(void) {}
void LoadObjUIGfx(void) {}
void m4aSongNumStart(u16 songId) { (void)songId; }

void NewFadeIn(int speed, ProcPtr parent)
{
    (void)speed;
    (void)parent;
    sFadeInFrames = 1;
}

bool FadeInExists(void)
{
    if (sFadeInFrames > 0)
    {
        sFadeInFrames--;
        return true;
    }
    return false;
}

void LoadHelpBoxGfx(void *dest, int pal)
{
    (void)dest;
    RecordEvent(EV_LOAD_HELPBOX_GFX, pal);
}

void StartHelpBoxExt_Unk(int x, int y, int mid)
{
    (void)x;
    (void)y;
    sHelpBoxOpen++;
    RecordEvent(EV_START_HELPBOX, mid);
}

void CloseHelpBox(void)
{
    sHelpBoxOpen--;
    if (sHelpBoxOpen < 0)
        sHelpBoxUnderflow = 1;
    RecordEvent(EV_CLOSE_HELPBOX, sHelpBoxOpen);
}

u8 MenuAlwaysEnabled(const struct MenuItemDef *def, int number)
{
    (void)def;
    (void)number;
    return MENU_ENABLED;
}

u8 MenuCancelSelect(struct MenuProc *menu, struct MenuItemProc *item)
{
    (void)menu;
    (void)item;
    return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_END | MENU_ACT_SND6B;
}

struct MenuProc *StartMenuAt(const struct MenuDef *def, struct MenuRect rect, ProcPtr parent)
{
    if (sActiveMenu != NULL)
    {
        HostFail("StartMenuAt called while a child menu is already active");
        return NULL;
    }

    memset(&sMenuProcStorage, 0, sizeof(sMenuProcStorage));
    sMenuProcStorage.proc_parent = parent;
    sMenuProcStorage.rect = rect;
    sMenuProcStorage.def = def;
    sActiveMenu = &sMenuProcStorage;

    if (parent != NULL)
        ((struct Proc *)parent)->proc_lockCnt++;

    RecordEvent(EV_START_MENU, 0);
    return sActiveMenu;
}

void SetNextGameActionId(int id)
{
    sSetNextGameActionCalls++;
    sLastGameActionId = id;
    RecordEvent(EV_SET_NEXT_GAME_ACTION, id);
}

void InitGlobalSaveInfodata(void)
{
    sEraseCalls++;
    sHelpBoxOpenAtErase = sHelpBoxOpen;
    sCurrentSramState = SAVE_COMPAT_CURRENT;
    RecordEvent(EV_INIT_GLOBAL_SAVE_INFODATA, sHelpBoxOpen);
}

enum SaveCompatState ClassifySramSaveCompat(void)
{
    return sCurrentSramState;
}

void StartSaveMenu(ProcPtr parent)
{
    sStartSaveMenuCalls++;
    sStartSaveMenuParent = parent;
    RecordEvent(EV_START_SAVE_MENU, 0);
}

#ifdef MODERN
void Text_SetColor(struct Text *text, int colorId)
{
    (void)text;
    (void)colorId;
}

void Text_DrawString(struct Text *text, const char *str)
{
    (void)text;
    (void)str;
}

const char *ExpansionLocale_ResolveCurrent(ExpansionMsgId msgId)
{
    (void)msgId;
    return "stub";
}

void PutText(struct Text *th, u16 *dest)
{
    (void)th;
    (void)dest;
}

u16 *BG_GetMapBuffer(int bg)
{
    (void)bg;
    return sDummyBgMap;
}
#endif

/* --- Scenario helpers --- */

static int CountMenuItems(const struct MenuDef *def)
{
    int count = 0;

    while (def->menuItems[count].isAvailable != NULL
        || def->menuItems[count].onSelected != NULL)
        count++;
    return count;
}

static int FindMenuItemByMsgId(const struct MenuDef *def, u16 msgId)
{
    int count = CountMenuItems(def);
    int i;

    for (i = 0; i < count; i++)
    {
        if (def->menuItems[i].nameMsgId == msgId)
            return i;
    }
    return -1;
}

static int SelectActiveMenuItem(int index)
{
    struct MenuProc *menu = sActiveMenu;
    const struct MenuItemDef *itemDef;
    struct MenuItemProc itemProc;
    u8 act;

    CHECK(menu != NULL, "no active menu when selecting item %d", index);
    CHECK(index >= 0 && index < CountMenuItems(menu->def),
          "menu item index %d out of bounds", index);

    itemDef = &menu->def->menuItems[index];
    CHECK(itemDef->isAvailable != NULL, "menu item %d missing isAvailable", index);
    CHECK(itemDef->isAvailable(itemDef, index) == MENU_ENABLED,
          "menu item %d is not enabled", index);
    CHECK(itemDef->onSelected != NULL, "menu item %d missing onSelected", index);

    memset(&itemProc, 0, sizeof(itemProc));
    itemProc.def = itemDef;
    itemProc.itemNumber = (s8)index;
    itemProc.availability = MENU_ENABLED;

    act = itemDef->onSelected(menu, &itemProc);
    CHECK((act & MENU_ACT_END) != 0,
          "menu item %d callback did not return MENU_ACT_END", index);

    sActiveMenu = NULL;
    if (menu->proc_parent != NULL)
        ((struct Proc *)menu->proc_parent)->proc_lockCnt--;
    return 0;
}

static int PressBOnActiveMenu(void)
{
    struct MenuProc *menu = sActiveMenu;
    struct MenuItemProc itemProc;
    u8 act;

    CHECK(menu != NULL, "no active menu when pressing B");
    CHECK(menu->def->onBPress != NULL, "active menu has no onBPress handler");

    memset(&itemProc, 0, sizeof(itemProc));
    act = menu->def->onBPress(menu, &itemProc);
    CHECK((act & MENU_ACT_END) != 0, "onBPress handler did not return MENU_ACT_END");

    sActiveMenu = NULL;
    if (menu->proc_parent != NULL)
        ((struct Proc *)menu->proc_parent)->proc_lockCnt--;
    return 0;
}

static int AdvanceToActiveMenu(struct Proc *proc, const struct MenuDef *expectedDef, int maxFrames)
{
    int frame;

    for (frame = 0; frame < maxFrames; frame++)
    {
        HostStepFrame(proc);
        CHECK(!sRuntimeError, "runtime error: %s", sRuntimeErrorMsg);
        if (sActiveMenu != NULL)
        {
            CHECK(sActiveMenu->def == expectedDef,
                  "opened unexpected menu def (expected %p, got %p)",
                  (const void *)expectedDef, (const void *)sActiveMenu->def);
            return 0;
        }
    }

    CHECK(0, "timed out waiting for expected menu def %p after %d frames",
          (const void *)expectedDef, maxFrames);
}

static int AdvanceToProcEnd(struct Proc *proc, int maxFrames)
{
    int frame;

    for (frame = 0; frame < maxFrames; frame++)
    {
        HostStepFrame(proc);
        CHECK(!sRuntimeError, "runtime error: %s", sRuntimeErrorMsg);
        if (proc->proc_flags & HOST_PROC_FLAG_ENDED)
            return 0;
    }

    CHECK(0, "timed out waiting for compatibility proc to end after %d frames", maxFrames);
}

static int ReachEraseConfirmSubmenu(
    enum SaveCompatState compatState,
    int expectedDiagMsgId,
    u16 dismissKey,
    struct Proc **outProc,
    int *outAfterConfirmShown)
{
    struct Proc *proc;
    int frame;
    int confirmStart;
    int helpBoxCount = 0;
    int eraseWarningCount = 0;
    int firstHelpBoxIdx = -1;
    int firstLoadGfxIdx = -1;
    int i;

    ResetHostState(compatState);
    StartSaveCompatMenu(&sParentProc, compatState);
    CHECK(!sRuntimeError, "runtime error on StartSaveCompatMenu: %s", sRuntimeErrorMsg);
    CHECK(sProcPool[0].inUse, "StartSaveCompatMenu did not start a blocking proc");
    proc = &sProcPool[0].base;

    CHECK(gSaveCompatMenuActive == TRUE, "gSaveCompatMenuActive must be TRUE after start");
    CHECK(gSaveCompatMenuLastState == (u8)compatState,
          "gSaveCompatMenuLastState mismatch after start");
    CHECK(sParentProc.proc_lockCnt == 1, "parent proc must be blocked");

    /* Step until diagnostic HelpBox is displayed and waiting for dismissal. */
    for (frame = 0; frame < 32; frame++)
    {
        HostStepFrame(proc);
        CHECK(!sRuntimeError, "runtime error during diagnostic display: %s", sRuntimeErrorMsg);
        if (sHelpBoxOpen == 1 && proc->proc_idleCb != NULL && proc->proc_idleCb != HostUpdateSleep)
            break;
    }
    CHECK(sHelpBoxOpen == 1, "diagnostic HelpBox must be open before dismissal");
    CHECK(sEventCount >= 2, "expected diagnostic LoadHelpBoxGfx + StartHelpBoxExt_Unk");
    {
        int diagCount = 0;
        for (i = 0; i < sEventCount; i++)
        {
            if (sEvents[i].kind == EV_START_HELPBOX)
            {
                CHECK(sEvents[i].value == expectedDiagMsgId,
                      "diagnostic HelpBox msgId mismatch: expected 0x%04x, got 0x%04x",
                      expectedDiagMsgId, sEvents[i].value);
                diagCount++;
            }
        }
        CHECK(diagCount == 1, "diagnostic HelpBox must open once, got %d", diagCount);
    }

    /* Dismiss diagnostic HelpBox and reach the Back / Erase All main menu. */
    sKeyStatus.newKeys = dismissKey;
    HostStepFrame(proc);
    sKeyStatus.newKeys = 0;
    CHECK(!sRuntimeError, "runtime error on diagnostic dismiss: %s", sRuntimeErrorMsg);
    CHECK(sHelpBoxOpen == 0, "diagnostic HelpBox must close on dismissal");

    if (AdvanceToActiveMenu(proc, &gSaveCompatMenuDef, 32) != 0)
        return 1;
    CHECK(CountMenuItems(&gSaveCompatMenuDef) == 2,
          "main compat menu must have exactly 2 items (Back, Erase All)");
    CHECK(sEraseCalls == 0, "no erase may happen before selecting Erase All");

    /* Select Erase All Save Data (item 1) and advance into confirmation. */
    confirmStart = sEventCount;
    if (SelectActiveMenuItem(1) != 0)
        return 1;
    if (AdvanceToActiveMenu(proc, &gSaveCompatEraseConfirmMenuDef, 32) != 0)
        return 1;

    CHECK(sEraseCalls == 0,
          "InitGlobalSaveInfodata() must not run before destructive confirmation");
    CHECK(sStartSaveMenuCalls == 0,
          "StartSaveMenu() must not run before destructive confirmation");

    for (i = confirmStart; i < sEventCount; i++)
    {
        if (sEvents[i].kind == EV_LOAD_HELPBOX_GFX && firstLoadGfxIdx < 0)
            firstLoadGfxIdx = i;
        if (sEvents[i].kind == EV_START_HELPBOX)
        {
            if (firstHelpBoxIdx < 0)
                firstHelpBoxIdx = i;
            helpBoxCount++;
            if (sEvents[i].value == MSG_SAVE_COMPAT_ERASE_CONFIRM)
                eraseWarningCount++;
        }
    }

    CHECK(helpBoxCount == 1,
          "expected exactly 1 HelpBox open during erase confirmation, observed %d",
          helpBoxCount);
    CHECK(eraseWarningCount == 1,
          "expected MSG_SAVE_COMPAT_ERASE_CONFIRM (0x%04x) exactly once, observed %d",
          MSG_SAVE_COMPAT_ERASE_CONFIRM, eraseWarningCount);
    CHECK(firstLoadGfxIdx >= confirmStart && firstLoadGfxIdx < firstHelpBoxIdx,
          "LoadHelpBoxGfx() must precede the erase-confirm warning HelpBox");
    CHECK(sHelpBoxOpen == 1,
          "erase-confirm warning HelpBox must remain open while Yes/No menu is active (open=%d)",
          sHelpBoxOpen);
    CHECK(!sHelpBoxUnderflow, "CloseHelpBox() underflowed open HelpBox count");
    CHECK(FindMenuItemByMsgId(&gSaveCompatEraseConfirmMenuDef, MSG_843) >= 0,
          "erase-confirm submenu must include Yes (MSG_843)");
    CHECK(FindMenuItemByMsgId(&gSaveCompatEraseConfirmMenuDef, MSG_844) >= 0,
          "erase-confirm submenu must include No (MSG_844)");
    CHECK(gSaveCompatEraseConfirmMenuDef.onBPress != NULL,
          "erase-confirm submenu must handle B-button cancel");

    *outProc = proc;
    *outAfterConfirmShown = sEventCount;
    return 0;
}

static int CountTotalEraseWarningDisplays(void)
{
    int i;
    int count = 0;

    for (i = 0; i < sEventCount; i++)
    {
        if (sEvents[i].kind == EV_START_HELPBOX
            && sEvents[i].value == MSG_SAVE_COMPAT_ERASE_CONFIRM)
            count++;
    }
    return count;
}

static int RunConfirmYesScenario(void)
{
    struct Proc *proc = NULL;
    int afterConfirmShown = 0;
    int yesIndex;
    int closeIdx = -1;
    int closeCount = 0;
    int eraseIdx = -1;
    int i;

    if (ReachEraseConfirmSubmenu(
            SAVE_COMPAT_VALID_LEGACY_OR_VANILLA,
            MSG_SAVE_COMPAT_LEGACY,
            A_BUTTON,
            &proc,
            &afterConfirmShown) != 0)
        return 1;

    yesIndex = FindMenuItemByMsgId(&gSaveCompatEraseConfirmMenuDef, MSG_843);
    if (SelectActiveMenuItem(yesIndex) != 0)
        return 1;
    if (AdvanceToProcEnd(proc, 32) != 0)
        return 1;

    for (i = afterConfirmShown; i < sEventCount; i++)
    {
        if (sEvents[i].kind == EV_CLOSE_HELPBOX)
        {
            if (closeIdx < 0)
                closeIdx = i;
            closeCount++;
        }
        if (sEvents[i].kind == EV_INIT_GLOBAL_SAVE_INFODATA && eraseIdx < 0)
            eraseIdx = i;
    }

    CHECK(closeCount == 1,
          "choosing Yes must close the erase-confirm warning HelpBox once, got %d",
          closeCount);
    CHECK(eraseIdx >= afterConfirmShown,
          "choosing Yes must invoke InitGlobalSaveInfodata()");
    CHECK(closeIdx >= afterConfirmShown && closeIdx < eraseIdx,
          "CloseHelpBox() must run strictly before InitGlobalSaveInfodata()");
    CHECK(sHelpBoxOpenAtErase == 0,
          "warning HelpBox must already be closed when InitGlobalSaveInfodata() runs (open=%d)",
          sHelpBoxOpenAtErase);
    CHECK(sHelpBoxOpen == 0 && !sHelpBoxUnderflow,
          "warning HelpBox must be cleanly closed after Yes (open=%d, underflow=%d)",
          sHelpBoxOpen, sHelpBoxUnderflow);
    CHECK(sEraseCalls == 1,
          "choosing Yes must call InitGlobalSaveInfodata() once, got %d", sEraseCalls);
    CHECK(sStartSaveMenuCalls == 1 && sStartSaveMenuParent == &sParentProc,
          "choosing Yes must re-enter StartSaveMenu() under the original parent");
    CHECK(sSetNextGameActionCalls == 0,
          "choosing Yes must not take the Back GAME_ACTION_5 branch");
    CHECK(gSaveCompatMenuActive == FALSE,
          "gSaveCompatMenuActive must be FALSE after confirmed erase");
    CHECK(gSaveCompatMenuLastState == SAVE_COMPAT_CURRENT,
          "gSaveCompatMenuLastState must update to SAVE_COMPAT_CURRENT after erase");
    CHECK(sParentProc.proc_lockCnt == 0, "parent proc must be unblocked after proc ends");
    CHECK(CountTotalEraseWarningDisplays() == 1,
          "erase-confirm warning must be displayed exactly once across the Yes flow, got %d",
          CountTotalEraseWarningDisplays());

    printf("SAVE_COMPAT_ERASE_WARNING_HOST_TEST[yes]: PASS\n");
    return 0;
}

static int RunCancelScenario(
    const char *label,
    enum SaveCompatState compatState,
    int expectedDiagMsgId,
    u16 dismissKey,
    int useBButton)
{
    struct Proc *proc = NULL;
    int afterConfirmShown = 0;
    int closeCount = 0;
    int i;

    if (ReachEraseConfirmSubmenu(
            compatState,
            expectedDiagMsgId,
            dismissKey,
            &proc,
            &afterConfirmShown) != 0)
        return 1;

    if (useBButton)
    {
        if (PressBOnActiveMenu() != 0)
            return 1;
    }
    else
    {
        int noIndex = FindMenuItemByMsgId(&gSaveCompatEraseConfirmMenuDef, MSG_844);
        if (SelectActiveMenuItem(noIndex) != 0)
            return 1;
    }

    if (AdvanceToActiveMenu(proc, &gSaveCompatMenuDef, 32) != 0)
        return 1;

    for (i = afterConfirmShown; i < sEventCount; i++)
    {
        if (sEvents[i].kind == EV_CLOSE_HELPBOX)
            closeCount++;
    }

    CHECK(closeCount == 1,
          "%s must close the erase-confirm warning HelpBox once, got %d",
          label, closeCount);
    CHECK(sHelpBoxOpen == 0 && !sHelpBoxUnderflow,
          "%s must leave zero open HelpBoxes (open=%d, underflow=%d)",
          label, sHelpBoxOpen, sHelpBoxUnderflow);
    CHECK(sEraseCalls == 0,
          "%s must never call InitGlobalSaveInfodata(), got %d", label, sEraseCalls);
    CHECK(sStartSaveMenuCalls == 0,
          "%s must not re-enter StartSaveMenu(), got %d", label, sStartSaveMenuCalls);
    CHECK(gSaveCompatMenuActive == TRUE,
          "%s must remain inside the compatibility menu when returning to Back/Erase", label);
    CHECK(CountTotalEraseWarningDisplays() == 1,
          "%s must display the erase-confirm warning exactly once, got %d",
          label, CountTotalEraseWarningDisplays());

    /* Exit cleanly via Back (item 0 or B press) to confirm no delayed erase or leak. */
    if (useBButton)
    {
        if (PressBOnActiveMenu() != 0)
            return 1;
    }
    else
    {
        if (SelectActiveMenuItem(0) != 0)
            return 1;
    }
    if (AdvanceToProcEnd(proc, 32) != 0)
        return 1;

    CHECK(sEraseCalls == 0, "%s -> Back must never call InitGlobalSaveInfodata()", label);
    CHECK(sStartSaveMenuCalls == 0, "%s -> Back must not call StartSaveMenu()", label);
    CHECK(sSetNextGameActionCalls == 1 && sLastGameActionId == GAME_ACTION_5,
          "%s -> Back must set GAME_ACTION_5 once", label);
    CHECK(sHelpBoxOpen == 0 && !sHelpBoxUnderflow,
          "%s -> Back must leave zero open HelpBoxes", label);
    CHECK(gSaveCompatMenuActive == FALSE,
          "%s -> Back must clear gSaveCompatMenuActive", label);
    CHECK(sParentProc.proc_lockCnt == 0,
          "%s -> Back must unblock parent proc", label);
    CHECK(CountTotalEraseWarningDisplays() == 1,
          "%s -> Back must display the erase-confirm warning exactly once, got %d",
          label, CountTotalEraseWarningDisplays());

    printf("SAVE_COMPAT_ERASE_WARNING_HOST_TEST[%s]: PASS\n", label);
    return 0;
}

int main(int argc, char **argv)
{
    const char *mode = (argc > 1) ? argv[1] : "all";

    if (!HostVerifyProcOpcodes())
        return 1;

    if (strcmp(mode, "yes") == 0)
        return RunConfirmYesScenario();
    if (strcmp(mode, "no") == 0)
        return RunCancelScenario("no", SAVE_COMPAT_HEADER_CORRUPT,
                                 MSG_SAVE_COMPAT_HEADER_CORRUPT, A_BUTTON, 0);
    if (strcmp(mode, "cancel_b") == 0)
        return RunCancelScenario("cancel_b", SAVE_COMPAT_METADATA_CORRUPT,
                                 MSG_SAVE_COMPAT_METADATA_CORRUPT, B_BUTTON, 1);
    if (strcmp(mode, "all") == 0)
    {
        if (RunConfirmYesScenario() != 0)
            return 1;
        if (RunCancelScenario("no", SAVE_COMPAT_HEADER_CORRUPT,
                              MSG_SAVE_COMPAT_HEADER_CORRUPT, A_BUTTON, 0) != 0)
            return 1;
        if (RunCancelScenario("cancel_b", SAVE_COMPAT_METADATA_CORRUPT,
                              MSG_SAVE_COMPAT_METADATA_CORRUPT, B_BUTTON, 1) != 0)
            return 1;
        return 0;
    }

    fprintf(stderr, "unknown scenario: %s\n", mode);
    return 2;
}
