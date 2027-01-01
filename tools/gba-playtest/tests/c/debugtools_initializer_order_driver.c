#include <stdio.h>
#include <string.h>

#include "global.h"
#include "fontgrp.h"
#include "uimenu.h"
#include "expansion_debugtools.h"

#ifndef DEBUGTOOLS_INITIALIZER_FIRST
#error "DEBUGTOOLS_INITIALIZER_FIRST must select one public initializer (1-5)"
#endif

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_INITIALIZER_ORDER_HOST_TEST: FAIL: %s\n", msg); \
            return 1; \
        } \
    } while (0)

extern int gDebugToolsLifecycleLastMenuItemCount;
extern const struct MenuDef* gDebugToolsLifecycleLastMenuDef;
extern void DebugToolsLifecycle_SetTextCounter(u16 value);
extern struct MenuDef CONST_DATA gDebugToolsHubMenuDef;
extern u8 DebugToolsLifecycle_Builtin1Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin2Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin3Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin4Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin5Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin6Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin7Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin8Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin9Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin10Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin11Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin12Selected(struct MenuProc*, struct MenuItemProc*);
extern u8 DebugToolsLifecycle_Builtin13Selected(struct MenuProc*, struct MenuItemProc*);

static u8 ContributorSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)menu;
    (void)item;
    return 0;
}

static void CallInitializer(int group)
{
    switch (group)
    {
    case 1:
        DebugTools_RegisterBuiltinActions();
        break;

    case 2:
        DebugTools_RegisterWeatherFogActions();
        break;

    case 3:
        DebugTools_RegisterChapter4PrepAction();
        break;

    case 4:
        DebugTools_RegisterExtendedToolActions();
        break;

    case 5:
        DebugTools_RegisterMusicPreviewAction();
        break;

    case 6:
        DebugTools_RegisterFaceViewerAction();
        break;

    case 7:
        DebugTools_RegisterWinChapterAction();
        break;
    }
}

int main(void)
{
    static const u16 expectedIds[13] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13};
    static const char* const expectedLabels[13] =
    {
        "Fast Boot: Chapter 2",
        "Weather",
        "Fog",
        "Chapter/Skirmish",
        "Unit Inspect",
        "Convoy Inspect",
        "Flag/Chapter",
        "RNG Inspect",
        "Save State",
        "Music Preview",
        "Unit Stat Editor",
        "Face Viewer",
        "Clear Chapter"
    };
    static u8 (*const expectedCallbacks[13])(struct MenuProc*, struct MenuItemProc*) =
    {
        DebugToolsLifecycle_Builtin1Selected,
        DebugToolsLifecycle_Builtin2Selected,
        DebugToolsLifecycle_Builtin3Selected,
        DebugToolsLifecycle_Builtin4Selected,
        DebugToolsLifecycle_Builtin5Selected,
        DebugToolsLifecycle_Builtin6Selected,
        DebugToolsLifecycle_Builtin7Selected,
        DebugToolsLifecycle_Builtin8Selected,
        DebugToolsLifecycle_Builtin9Selected,
        DebugToolsLifecycle_Builtin10Selected,
        DebugToolsLifecycle_Builtin11Selected,
        DebugToolsLifecycle_Builtin12Selected,
        DebugToolsLifecycle_Builtin13Selected
    };
    static const u16 firstGroupIds[7][6] =
    {
        {1, 0, 0, 0, 0, 0},
        {2, 3, 0, 0, 0, 0},
        {4, 0, 0, 0, 0, 0},
        {5, 6, 7, 8, 9, 11},
        {10, 0, 0, 0, 0, 0},
        {12, 0, 0, 0, 0, 0},
        {13, 0, 0, 0, 0, 0}
    };
    static const int firstGroupCounts[7] = {1, 2, 1, 6, 1, 1, 1};
    struct DebugToolsAction contributor;
    const struct DebugToolsAction* action;
    int first = DEBUGTOOLS_INITIALIZER_FIRST;
    int group;
    int i;

    CHECK(first >= 1 && first <= 7,
          "the test must select a valid public initializer");
    CHECK(DebugTools_GetRegisteredCount() == 0,
          "the registry must start empty");

    CallInitializer(first);
    CHECK(DebugTools_GetRegisteredCount() == firstGroupCounts[first - 1],
          "the first public initializer must register exactly its own group");

    for (i = 0; i < firstGroupCounts[first - 1]; ++i)
    {
        action = DebugTools_GetRegisteredAction(i);
        CHECK(action != NULL,
              "sparse built-in introspection must return every initialized action");
        CHECK(action->id == firstGroupIds[first - 1][i],
              "sparse built-in introspection must be ascending by stable ID");
        CHECK(action->onSelected == expectedCallbacks[action->id - 1],
              "sparse built-in introspection must retain callback identity");
    }

    for (group = 7; group >= 1; --group)
    {
        if (group != first)
            CallInitializer(group);
    }

    CHECK(DebugTools_GetRegisteredCount() == DEBUGTOOLS_BUILTIN_ACTION_MAX,
          "all public initializer orders must produce ten built-ins");

    for (i = 0; i < DEBUGTOOLS_BUILTIN_ACTION_MAX; ++i)
    {
        action = DebugTools_GetRegisteredAction(i);
        CHECK(action != NULL,
              "every fully initialized built-in row must exist");
        CHECK(action->id == expectedIds[i],
              "full built-in introspection must remain in stable ID order 1-10");
        CHECK(strcmp(action->label, expectedLabels[i]) == 0,
              "each stable built-in ID must retain its matching label");
        CHECK(action->onSelected == expectedCallbacks[i],
              "each stable built-in ID must retain its matching callback");
    }

    CallInitializer(first);
    CHECK(DebugTools_GetRegisteredCount() == DEBUGTOOLS_BUILTIN_ACTION_MAX,
          "repeating the first public initializer must remain idempotent");
    CHECK(DebugTools_GetLastRegistrationResult() == DEBUGTOOLS_OK,
          "repeating a public initializer must be a successful no-op");

    contributor.id = DEBUGTOOLS_CONTRIBUTOR_ID_MIN;
    contributor.label = "Contributor";
    contributor.onSelected = ContributorSelected;
    CHECK(DebugTools_RegisterAction(&contributor) == DEBUGTOOLS_OK,
          "a contributor must remain usable after arbitrary built-in initialization");
    action = DebugTools_GetRegisteredAction(DEBUGTOOLS_BUILTIN_ACTION_MAX);
    CHECK(action != NULL && action->id == contributor.id,
          "contributors must remain separately appended after all built-ins");

    DebugToolsLifecycle_SetTextCounter(17);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK,
          "the hub must open after arbitrary public initializer order");
    CHECK(gDebugToolsLifecycleLastMenuDef == &gDebugToolsHubMenuDef,
          "the real hub menu must be rendered");
    CHECK(gDebugToolsLifecycleLastMenuItemCount
          == DEBUGTOOLS_HUB_PAGE_ACTION_MAX + 1,
          "the first page must contain seven built-ins plus Back");
    CHECK(strcmp(gDebugToolsHubMenuDef.menuItems[1].name, "Weather") == 0,
          "Weather must remain at hub row index 1");
    CHECK(strcmp(gDebugToolsHubMenuDef.menuItems[2].name, "Fog") == 0,
          "Fog must remain at hub row index 2");
    CHECK(gDebugToolsHubMenuDef.menuItems[1].onSelected == expectedCallbacks[1],
          "Weather must retain its callback at hub row index 1");
    CHECK(gDebugToolsHubMenuDef.menuItems[2].onSelected == expectedCallbacks[2],
          "Fog must retain its callback at hub row index 2");

    printf(
        "DEBUGTOOLS_INITIALIZER_ORDER_HOST_TEST: PASS first=%d\n",
        first);
    return 0;
}
