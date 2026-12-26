#include <stdio.h>
#include <string.h>

#include "global.h"

#include "hardware.h"
#include "fontgrp.h"
#include "proc.h"
#include "uimenu.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"
#if FE8_EXPANSION_UNIT_STAT_DEBUG_MENU
#include "expansion_unit_stat_debug_menu.h"
#endif

extern void DebugToolsHostStub_RunPendingTransition(void);
extern const struct MenuDef* gDebugToolsToolsHostStub_LastMenuDef;
extern struct MenuDef gDebugToolsHubMenuDef;

static struct MenuProc sFakeHubMenu = {0};

static int sEventSeq = 0;
static int sEndSessionCalls = 0;
static int sEndSessionSeq = 0;
static int sEditorOpenCalls = 0;
static int sEditorOpenSeq = 0;
static int sHubActiveAtEditorOpen = -1;
static int sEditorActive = 0;

void DebugToolsDiagnostics_EndSession(int forced)
{
    (void)forced;
    sEndSessionCalls++;
    sEndSessionSeq = ++sEventSeq;
    DebugToolsDiagnostics_OnSessionRestored();
}

#if FE8_EXPANSION_UNIT_STAT_DEBUG_MENU
int ExpansionUnitStatDebugMenu_IsActive(void)
{
    return sEditorActive;
}

enum ExpansionUnitStatDebugOutcome ExpansionUnitStatDebugMenu_Open(void)
{
    sEditorOpenCalls++;
    sEditorOpenSeq = ++sEventSeq;
    sHubActiveAtEditorOpen = DebugTools_IsHubActive();
    sEditorActive = 1;
    return EXPANSION_UNIT_STAT_OUTCOME_OPENED;
}
#endif

#define CHECK(cond, msg)                                                 \
    do {                                                                 \
        if (!(cond)) {                                                   \
            fprintf(stderr, "FAIL (%s:%d): %s\n", __FILE__, __LINE__,    \
                    (msg));                                              \
            return 1;                                                    \
        }                                                                \
    } while (0)

static const struct MenuItemDef* FindUnitStatHubItem(void)
{
    int i;

    for (i = 0; i < DEBUGTOOLS_HUB_MENU_SLOTS; ++i)
    {
        if (gDebugToolsMenuItemDefs[i].name == NULL)
            break;
        if (strcmp(gDebugToolsMenuItemDefs[i].name, "Unit Stat Editor") == 0)
            return &gDebugToolsMenuItemDefs[i];
    }

    return NULL;
}

static void CloseHubCleanly(void)
{
    if (!DebugTools_IsHubActive())
        return;

    gDebugToolsHubMenuDef.onEnd(&sFakeHubMenu);
    DebugToolsHostStub_RunPendingTransition();
}

int main(void)
{
    const struct MenuItemDef* item;
    u8 rc;

    /* Check Title Screen context: Unit Stat Editor must be disabled. */
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_TITLE);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "hub must open in Title context");
    item = FindUnitStatHubItem();
    CHECK(item != NULL, "Unit Stat Editor row must exist in Title context");
    CHECK(item->isAvailable(item, 0) == MENU_DISABLED,
          "Unit Stat Editor must be disabled in Title context");
    CloseHubCleanly();
    CHECK(!DebugTools_IsHubActive(), "Title hub close must clear active guard");

    /* Check Prep Screen context: Unit Stat Editor must be disabled. */
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_PREP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "hub must open in Prep context");
    item = FindUnitStatHubItem();
    CHECK(item != NULL, "Unit Stat Editor row must exist in Prep context");
    CHECK(item->isAvailable(item, 0) == MENU_DISABLED,
          "Unit Stat Editor must be disabled in Prep context");
    CloseHubCleanly();
    CHECK(!DebugTools_IsHubActive(), "Prep hub close must clear active guard");

    /* Check Map Player Phase context. */
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_MAP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "hub must open in Map context");
    item = FindUnitStatHubItem();
    CHECK(item != NULL, "Unit Stat Editor row must exist in Map context");

#if FE8_EXPANSION_UNIT_STAT_DEBUG_MENU
    CHECK(item->isAvailable(item, 0) == MENU_ENABLED,
          "Unit Stat Editor must be enabled on Map Player Phase when feature=1");

    sEventSeq = 0;
    sEndSessionCalls = 0;
    sEndSessionSeq = 0;
    sEditorOpenCalls = 0;
    sEditorOpenSeq = 0;
    sHubActiveAtEditorOpen = -1;
    sEditorActive = 0;

    rc = item->onSelected(&sFakeHubMenu, NULL);
    CHECK((rc & MENU_ACT_END) != 0,
          "selecting Unit Stat Editor on Map must end the hub menu");
    CHECK(sEditorOpenCalls == 0,
          "editor must not open synchronously before hub teardown finishes");

    gDebugToolsHubMenuDef.onEnd(&sFakeHubMenu);
    DebugToolsHostStub_RunPendingTransition();

    CHECK(sEndSessionCalls == 1,
          "hub teardown must invoke DebugToolsDiagnostics_EndSession once");
    CHECK(sEditorOpenCalls == 1,
          "deferred cleanup must invoke ExpansionUnitStatDebugMenu_Open once");
    CHECK(sEndSessionSeq > 0 && sEndSessionSeq < sEditorOpenSeq,
          "hub teardown must complete strictly before editor opens");
    CHECK(sHubActiveAtEditorOpen == 0,
          "hub active guard must already be 0 when editor opens");
    CHECK(!DebugTools_IsHubActive(),
          "hub must remain closed after handing off to editor");

    /* Exiting the editor restores normal Map hotkey availability. */
    sEditorActive = 0;
    printf("UNIT_STAT_HUB_HANDOFF_HOST_TEST (ENABLED): PASS\n");
#else
    CHECK(item->isAvailable(item, 0) == MENU_DISABLED,
          "Unit Stat Editor must be disabled on Map when feature=0");
    rc = item->onSelected(&sFakeHubMenu, NULL);
    CHECK(rc == MENU_ACT_SND6B,
          "selecting Unit Stat Editor when feature=0 must reject with SND6B");
    CHECK(!DebugTools_IsMenuTransitionScheduled(),
          "rejected Unit Stat Editor selection must not schedule a transition");
    CloseHubCleanly();
    CHECK(!DebugTools_IsHubActive(), "hub must close cleanly after feature=0 check");
    printf("UNIT_STAT_HUB_HANDOFF_HOST_TEST (DISABLED): PASS\n");
#endif

    return 0;
}
