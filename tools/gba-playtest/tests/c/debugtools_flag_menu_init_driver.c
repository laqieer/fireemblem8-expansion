#include "global.h"

#include <stdio.h>
#include <string.h>

#include "uimenu.h"
#include "bmunit.h"
#include "hardware.h"
#include "expansion_debugtools.h"
#include "expansion_locale.h"
#include "debugtools_internal.h"

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_FLAG_MENU_INIT_HOST_TEST: FAIL: %s\n", msg); \
            return 1; \
        } \
    } while (0)

extern struct MenuDef CONST_DATA gDebugToolsHubMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsUnitMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsUnitAiMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsConvoyMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsFlagMenuDef;
extern char gDebugToolsToolsHostStubStatusLines[3][64];
extern int gDebugToolsToolsHostStubStatusLineCount;
extern int gDebugToolsToolsHostStubPutDrawTextCallCount;
extern char gDebugToolsToolsHostStubDrawnStrings[32][96];
extern int gDebugToolsToolsHostStubDrawnCount;
extern struct KeyStatusBuffer gDebugToolsToolsTestKeyStatus;
extern void DebugToolsHostStub_ResetStatusLines(void);
extern void DebugToolsHostStub_ResetDrawnStrings(void);
extern void DebugToolsHostStub_SetLocale(ExpansionLocaleId locale);
extern void DebugToolsHostStub_SetFakeUnit(int present, int curHp, int maxHp);
extern struct Unit* DebugToolsHostStub_GetFakeUnit(void);
extern void DebugToolsHostStub_SetFakeConvoy(int count, int full);
extern void DebugToolsHostStub_RunPendingTransition(void);
extern int AddItemToConvoy(int item);
extern int MakeNewItem(int item);
extern int GetStringTextLen(const char* str);

static int IsValidUtf8(const char* s)
{
    const unsigned char* p = (const unsigned char*)s;
    while (*p != '\0')
    {
        if (*p < 0x80)
            p++;
        else if ((*p & 0xE0) == 0xC0)
        {
            if ((p[1] & 0xC0) != 0x80) return 0;
            p += 2;
        }
        else if ((*p & 0xF0) == 0xE0)
        {
            if ((p[1] & 0xC0) != 0x80 || (p[2] & 0xC0) != 0x80) return 0;
            p += 3;
        }
        else
            return 0;
    }
    return 1;
}

static int HasDrawnSubstring(const char* needle)
{
    int i;
    for (i = 0; i < gDebugToolsToolsHostStubDrawnCount; i++)
    {
        if (strstr(gDebugToolsToolsHostStubDrawnStrings[i], needle) != NULL)
            return 1;
    }
    return 0;
}

static int TestModernDrawCallbacksEnAndZhHans(void)
{
    static const u8 CLOSE_HUB_FLAGS =
        MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
    ExpansionLocaleId locales[2];
    int locIdx;

    DebugTools_RegisterExtendedToolActions();
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK,
          "opening hub before MODERN draw-callback verification must succeed");
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_MAP);
    gKeyStatusPtr = &gDebugToolsToolsTestKeyStatus;

    locales[0] = EXPANSION_LOCALE_EN;
    locales[1] = EXPANSION_LOCALE_ZH_HANS;

    for (locIdx = 0; locIdx < 2; locIdx++)
    {
        int isZh = (locales[locIdx] == EXPANSION_LOCALE_ZH_HANS);
        struct MenuProc fakeMenu;
        struct MenuItemProc fakeItem;
        struct Unit* unit;

        memset(&fakeMenu, 0, sizeof(fakeMenu));
        memset(&fakeItem, 0, sizeof(fakeItem));
        DebugToolsHostStub_SetLocale(locales[locIdx]);

        /* 1. Unit Inspect Character/Class/Status draw callbacks */
        DebugToolsHostStub_SetFakeUnit(1, 12, 20);
        unit = DebugToolsHostStub_GetFakeUnit();
        unit->statusIndex = UNIT_STATUS_SLEEP;
        unit->statusDuration = 5;
        unit->ai1 = 0; /* In Range */
        unit->ai2 = 0; /* Pursue */
        CHECK(DebugTools_GetRegisteredAction(0)->onSelected(NULL, NULL) == CLOSE_HUB_FLAGS,
              "Unit Inspect must open for draw-callback verification");
        gDebugToolsHubMenuDef.onEnd(NULL);
        DebugToolsHostStub_RunPendingTransition();

        DebugToolsHostStub_ResetDrawnStrings();
        fakeItem.def = &gDebugToolsUnitMenuDef.menuItems[0];
        gDebugToolsUnitMenuDef.menuItems[0].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "\xE5\x8D\x95\xE4\xBD\x8D" : "Unit")
                  && HasDrawnSubstring(isZh ? "\xE8\x89\xBE\xE7\x91\x9E\xE7\x8F\x82" : "Eirika"),
              "Unit row 0 onDraw must render localized label and Character name");

        DebugToolsHostStub_ResetDrawnStrings();
        fakeItem.def = &gDebugToolsUnitMenuDef.menuItems[1];
        gDebugToolsUnitMenuDef.menuItems[1].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "\xE8\x81\x8C\xE4\xB8\x9A" : "Class")
                  && HasDrawnSubstring(isZh ? "\xE9\xA2\x86\xE4\xB8\xBB" : "Lord"),
              "Class row 1 onDraw must render localized label and Class name");

        DebugToolsHostStub_ResetDrawnStrings();
        fakeItem.def = &gDebugToolsUnitMenuDef.menuItems[6];
        gDebugToolsUnitMenuDef.menuItems[6].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "\xE7\x9D\xA1\xE7\x9C\xA0 5" : "Sleep 5"),
              "Clear Status row 6 onDraw must render clearable status with duration");

        /* Berserk 5 exceeds 128px after English 'Confirm Clear Status' (88px)
         * and must fall back to concise 'Berserk' rather than dropping it;
         * zh-Hans fits '狂暴 5' with duration intact. */
        unit->statusIndex = UNIT_STATUS_BERSERK;
        unit->statusDuration = 5;
        DebugToolsHostStub_ResetDrawnStrings();
        gDebugToolsUnitMenuDef.menuItems[6].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "\xE7\x8B\x82\xE6\x9A\xB4 5" : "Berserk"),
              "Clear Status row 6 onDraw must render Berserk via tight-row fallback in EN and with duration in zh-Hans");

        /* 2. Edit AI submenu draw callbacks */
        fakeItem.def = &gDebugToolsUnitMenuDef.menuItems[5];
        gDebugToolsUnitMenuDef.menuItems[5].onSelected(&fakeMenu, &fakeItem);
        gDebugToolsUnitMenuDef.onEnd(NULL);
        DebugToolsHostStub_RunPendingTransition();

        DebugToolsHostStub_ResetDrawnStrings();
        fakeItem.def = &gDebugToolsUnitAiMenuDef.menuItems[0];
        gDebugToolsUnitAiMenuDef.menuItems[0].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "\xE8\x8C\x83\xE5\x9B\xB4\xE5\x86\x85\xE6\x94\xBB\xE5\x87\xBB" : "In Range"),
              "Edit AI row 0 onDraw must render localized AI1 description");

        DebugToolsHostStub_ResetDrawnStrings();
        fakeItem.def = &gDebugToolsUnitAiMenuDef.menuItems[1];
        gDebugToolsUnitAiMenuDef.menuItems[1].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "\xE4\xB8\xBB\xE5\x8A\xA8\xE8\xBF\xBD\xE5\x87\xBB" : "Pursue"),
              "Edit AI row 1 onDraw must render localized AI2 description");

        gDebugToolsUnitAiMenuDef.onBPress(&fakeMenu, &fakeItem);
        gDebugToolsUnitAiMenuDef.onEnd(NULL);
        DebugToolsHostStub_RunPendingTransition();
        gDebugToolsUnitMenuDef.menuItems[7].onSelected(NULL, NULL);
        gDebugToolsUnitMenuDef.onEnd(NULL);
        DebugToolsHostStub_RunPendingTransition();

        /* 3. Convoy View empty state + occupied-slot navigation & draw callbacks */
        DebugToolsHostStub_SetFakeConvoy(0, 0);
        CHECK(DebugTools_GetRegisteredAction(1)->onSelected(NULL, NULL) == CLOSE_HUB_FLAGS,
              "Convoy Inspect must open for View-browser draw verification");
        gDebugToolsHubMenuDef.onEnd(NULL);
        DebugToolsHostStub_RunPendingTransition();

        DebugToolsHostStub_ResetDrawnStrings();
        fakeItem.def = &gDebugToolsConvoyMenuDef.menuItems[1];
        gDebugToolsConvoyMenuDef.menuItems[1].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "\xE6\x9F\xA5\xE7\x9C\x8B: \xE7\xA9\xBA" : "View: Empty"),
              "Convoy View row 1 must draw localized 'View: Empty' when convoy is empty");

        AddItemToConvoy(MakeNewItem(0x6C)); /* Slot 0: Vulnerary(3) */
        AddItemToConvoy(MakeNewItem(0x6D)); /* Slot 1: Elixir(3) */

        DebugToolsHostStub_ResetDrawnStrings();
        gDebugToolsConvoyMenuDef.menuItems[1].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "1/2 \xE4\xBC\xA4\xE8\x8D\xAF(3)" : "1/2 Vulnerary(3)"),
              "Convoy View row 1 must initially draw '1/2 Vulnerary(3)'");

        gDebugToolsToolsTestKeyStatus.repeatedKeys = DPAD_RIGHT;
        gDebugToolsConvoyMenuDef.menuItems[1].onIdle(&fakeMenu, &fakeItem);
        gDebugToolsToolsTestKeyStatus.repeatedKeys = 0;
        DebugToolsHostStub_ResetDrawnStrings();
        gDebugToolsConvoyMenuDef.menuItems[1].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "2/2 \xE7\x89\xB9\xE6\x95\x88\xE8\x8D\xAF(3)" : "2/2 Elixir(3)"),
              "Convoy View DPAD_RIGHT must advance to '2/2 Elixir(3)'");

        gDebugToolsToolsTestKeyStatus.repeatedKeys = DPAD_LEFT;
        gDebugToolsConvoyMenuDef.menuItems[1].onIdle(&fakeMenu, &fakeItem);
        gDebugToolsToolsTestKeyStatus.repeatedKeys = 0;
        DebugToolsHostStub_ResetDrawnStrings();
        gDebugToolsConvoyMenuDef.menuItems[1].onDraw(&fakeMenu, &fakeItem);
        CHECK(HasDrawnSubstring(isZh ? "1/2 \xE4\xBC\xA4\xE8\x8D\xAF(3)" : "1/2 Vulnerary(3)"),
              "Convoy View DPAD_LEFT must return to '1/2 Vulnerary(3)'");

        gDebugToolsConvoyMenuDef.menuItems[2].onSelected(NULL, NULL);
        gDebugToolsConvoyMenuDef.onEnd(NULL);
        DebugToolsHostStub_RunPendingTransition();

        /* 4. Review finding r5017121683 regression: maximum-width 20-'W' and
         *    12-CJK item names in a full 100-item convoy must fit within the
         *    row's 128px text budget while preserving '+6E ', '100/100 ', '(45)',
         *    and valid UTF-8 character boundaries. */
        {
            int i;
            const char* addDrawn;
            const char* viewDrawn;

            DebugToolsHostStub_SetFakeConvoy(0, 0);
            for (i = 0; i < 99; i++)
                AddItemToConvoy(MakeNewItem(0x6C));
            AddItemToConvoy(MakeNewItem(0x6E)); /* Slot 99 (100/100): max-width (45) */

            CHECK(DebugTools_GetRegisteredAction(1)->onSelected(NULL, NULL) == CLOSE_HUB_FLAGS,
                  "Convoy Inspect must open for full-convoy max-width verification");
            gDebugToolsHubMenuDef.onEnd(NULL);
            DebugToolsHostStub_RunPendingTransition();

            /* Step picker RIGHT twice: 0x6C -> 0x6D -> 0x6E */
            fakeItem.def = &gDebugToolsConvoyMenuDef.menuItems[0];
            gDebugToolsToolsTestKeyStatus.repeatedKeys = DPAD_RIGHT;
            gDebugToolsConvoyMenuDef.menuItems[0].onIdle(&fakeMenu, &fakeItem);
            gDebugToolsConvoyMenuDef.menuItems[0].onIdle(&fakeMenu, &fakeItem);
            gDebugToolsToolsTestKeyStatus.repeatedKeys = 0;

            DebugToolsHostStub_ResetDrawnStrings();
            gDebugToolsConvoyMenuDef.menuItems[0].onDraw(&fakeMenu, &fakeItem);
            CHECK(gDebugToolsToolsHostStubDrawnCount == 1,
                  "Convoy Add row must draw one bounded string");
            addDrawn = gDebugToolsToolsHostStubDrawnStrings[0];
            CHECK(strncmp(addDrawn, "+6E ", 4) == 0
                      && GetStringTextLen(addDrawn) <= 128
                      && IsValidUtf8(addDrawn),
                  "Convoy Add row must preserve '+6E ' prefix, stay <=128px, and preserve UTF-8");

            /* Step View LEFT once from slot 0 -> wraps to slot 99 ('100/100 ') */
            fakeItem.def = &gDebugToolsConvoyMenuDef.menuItems[1];
            gDebugToolsToolsTestKeyStatus.repeatedKeys = DPAD_LEFT;
            gDebugToolsConvoyMenuDef.menuItems[1].onIdle(&fakeMenu, &fakeItem);
            gDebugToolsToolsTestKeyStatus.repeatedKeys = 0;

            DebugToolsHostStub_ResetDrawnStrings();
            gDebugToolsConvoyMenuDef.menuItems[1].onDraw(&fakeMenu, &fakeItem);
            CHECK(gDebugToolsToolsHostStubDrawnCount == 1,
                  "Convoy View row must draw one bounded string");
            viewDrawn = gDebugToolsToolsHostStubDrawnStrings[0];
            CHECK(strncmp(viewDrawn, "100/100 ", 8) == 0
                      && strlen(viewDrawn) >= 12
                      && strcmp(viewDrawn + strlen(viewDrawn) - 4, "(45)") == 0
                      && GetStringTextLen(viewDrawn) <= 128
                      && IsValidUtf8(viewDrawn),
                  "Convoy View row must preserve '100/100 ' and '(45)', stay <=128px, and preserve UTF-8");

            gDebugToolsConvoyMenuDef.menuItems[2].onSelected(NULL, NULL);
            gDebugToolsConvoyMenuDef.onEnd(NULL);
            DebugToolsHostStub_RunPendingTransition();
        }
    }

    DebugToolsHostStub_SetLocale(EXPANSION_LOCALE_EN);
    return 0;
}

static int CheckRenderedStatus(int expectedCjkDrawCalls)
{
    CHECK(gDebugToolsToolsHostStubStatusLineCount == 3,
          "configured Flag menu initializer must render three status lines");
    CHECK(strcmp(gDebugToolsToolsHostStubStatusLines[0], "TURN 17 C:2 F:1") == 0,
          "configured Flag menu initializer must render turn/chapter/flag status");
    CHECK(strcmp(gDebugToolsToolsHostStubStatusLines[1], "R:CPU") == 0,
          "configured Flag menu initializer must render red mode status");
    CHECK(strcmp(gDebugToolsToolsHostStubStatusLines[2], "G:CPU") == 0,
          "configured Flag menu initializer must render green mode status");
    CHECK(gDebugToolsToolsHostStubPutDrawTextCallCount == expectedCjkDrawCalls,
          "configured Flag menu initializer must use the expected locale renderer");
    return 0;
}

int main(void)
{
    struct MenuProc menu;

    memset(&gDebugToolsProbe, 0, sizeof(gDebugToolsProbe));
    memset(&menu, 0, sizeof(menu));
    menu.def = &gDebugToolsFlagMenuDef;
    gPlaySt.chapterTurnNumber = 17;
    gDebugToolsProbe.chapterIndexSample = 2;
    gDebugToolsProbe.debugFlagLastValue = 1;

    CHECK(gDebugToolsFlagMenuDef.onInit != NULL,
          "Flag/Chapter MenuDef must configure an initializer");

    DebugToolsHostStub_SetLocale(EXPANSION_LOCALE_EN);
    DebugToolsHostStub_ResetStatusLines();
    gDebugToolsFlagMenuDef.onInit(&menu);
    if (CheckRenderedStatus(0) != 0)
        return 1;

    DebugToolsHostStub_SetLocale(EXPANSION_LOCALE_JA);
    DebugToolsHostStub_ResetStatusLines();
    gDebugToolsFlagMenuDef.onInit(&menu);
    if (CheckRenderedStatus(3) != 0)
        return 1;

    if (TestModernDrawCallbacksEnAndZhHans() != 0)
        return 1;

    puts("DEBUGTOOLS_FLAG_MENU_INIT_HOST_TEST: PASS");
    return 0;
}
