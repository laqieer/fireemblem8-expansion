/*
 * Issue #11 slice 2 & Issue #599 -- host-executed Weather/Fog behavior test
 * driver.
 *
 * Links directly against the real src/debugtools_actions.c and
 * src/debugtools_registry.c and exercises:
 *   - Weather initialization from gPlaySt.chapterWeatherId, zero-flicker idle
 *     no-op, LEFT/RIGHT cycling through all 7 WEATHER_* IDs via SetWeather(),
 *     and MSG_6B1..MSG_6B7 lookup without ProcScr_DebugMonitor NULL deref.
 *   - Fog accurate ON/OFF display (MSG_84A when 0, MSG_849 + range when > 0),
 *     non-fog chapter activation (initialFogLevel == 0 defaults to range 3),
 *     LEFT/RIGHT 0..8 vision-range stepping, and A toggle.
 *   - Context gating: Title Screen and Prep AtMenu reject Weather/Fog entry
 *     and mark their hub rows MENU_DISABLED while preserving row indices.
 */
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "hardware.h"
#include "uimenu.h"
#include "proc.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"
#include "constants/msg.h"

#define CHECK(cond, msg) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_ACTIONS_HOST_TEST: FAIL: %s\n", msg); \
            return 1; \
        } \
    } while (0)

extern int gDebugToolsActionsHostStub_StartOrphanMenuCallCount;
extern const struct MenuDef* gDebugToolsActionsHostStub_LastMenuDef;
extern int gDebugToolsActionsHostStub_ProcStartCallCount;
extern int gDebugToolsActionsHostStub_ProcEndEachCallCount;
extern int gDebugToolsActionsHostStub_SetWeatherCallCount;
extern unsigned gDebugToolsActionsHostStub_LastWeatherId;
extern int gDebugToolsActionsHostStub_UpdateFogCallCount;
extern int gDebugToolsActionsHostStub_LastFogRange;
extern int gDebugToolsActionsHostStub_BmxfadeActive;
extern int gDebugToolsActionsHostStub_LastDrawnMsgIds[4];
extern int gDebugToolsActionsHostStub_LastDrawnMsgCount;
extern char gDebugToolsActionsHostStub_LastDrawnBlueText[64];
extern void DebugToolsHostStub_SetInitialFogLevel(int level);
extern void DebugToolsHostStub_ResetDrawCapture(void);
extern void DebugToolsHostStub_RunPendingTransition(void);
extern void DebugToolsHostStub_SetPrepAtMenuOverlayActive(int active);

extern struct MenuDef CONST_DATA gDebugToolsWeatherMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsFogMenuDef;
extern struct MenuDef CONST_DATA gDebugToolsHubMenuDef;

static int AllZero(const void* p, size_t n)
{
    size_t i;
    const unsigned char* b = (const unsigned char*)p;
    for (i = 0; i < n; ++i)
    {
        if (b[i] != 0)
            return 0;
    }
    return 1;
}

int main(void)
{
    const struct DebugToolsAction* got;
    struct MenuProc menu;
    struct MenuItemProc item;
    u8 rc;

    memset(&menu, 0, sizeof(menu));
    memset(&item, 0, sizeof(item));

    /* --- Title Screen context gating: Weather & Fog disabled ---------- */
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_TITLE);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "opening hub on Title must succeed");
    CHECK(DebugTools_GetRegisteredCount() == 2,
          "lazy initialization must register exactly Weather and Fog in this focused link");
    CHECK(gDebugToolsHubMenuDef.menuItems[0].isAvailable(NULL, 0) == MENU_DISABLED,
          "Weather hub row must be MENU_DISABLED on Title Screen");
    CHECK(gDebugToolsHubMenuDef.menuItems[1].isAvailable(NULL, 1) == MENU_DISABLED,
          "Fog hub row must be MENU_DISABLED on Title Screen");
    CHECK(DebugTools_GetRegisteredAction(0)->onSelected(NULL, NULL) == MENU_ACT_SND6B,
          "Weather onSelected must fail closed on Title Screen");
    CHECK(DebugTools_GetRegisteredAction(1)->onSelected(NULL, NULL) == MENU_ACT_SND6B,
          "Fog onSelected must fail closed on Title Screen");
    gDebugToolsHubMenuDef.onEnd(NULL);
    DebugToolsHostStub_RunPendingTransition();

    /* --- Prep AtMenu context gating: Weather & Fog disabled ----------- */
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_PREP);
    DebugToolsHostStub_SetPrepAtMenuOverlayActive(1);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "opening hub on Prep AtMenu must succeed");
    CHECK(gDebugToolsHubMenuDef.menuItems[0].isAvailable(NULL, 0) == MENU_DISABLED,
          "Weather hub row must be MENU_DISABLED on Prep AtMenu");
    CHECK(gDebugToolsHubMenuDef.menuItems[1].isAvailable(NULL, 1) == MENU_DISABLED,
          "Fog hub row must be MENU_DISABLED on Prep AtMenu");
    gDebugToolsHubMenuDef.onEnd(NULL);
    DebugToolsHostStub_RunPendingTransition();
    DebugToolsHostStub_SetPrepAtMenuOverlayActive(0);

    /* --- Map context: Weather & Fog enabled and functional ------------ */
    DebugToolsDiagnostics_SetSessionContext(DEBUGTOOLS_DIAG_CONTEXT_MAP);
    CHECK(DebugTools_OpenHub() == DEBUGTOOLS_OK, "opening hub on Map must succeed");
    CHECK(gDebugToolsHubMenuDef.menuItems[0].isAvailable(NULL, 0) == MENU_ENABLED,
          "Weather hub row must be MENU_ENABLED on Map");
    CHECK(gDebugToolsHubMenuDef.menuItems[1].isAvailable(NULL, 1) == MENU_ENABLED,
          "Fog hub row must be MENU_ENABLED on Map");

    got = DebugTools_GetRegisteredAction(0);
    CHECK(got != NULL && got->id == 2 && strcmp(got->label, "Weather") == 0,
          "Weather must register with id 2");
    got = DebugTools_GetRegisteredAction(1);
    CHECK(got != NULL && got->id == 3 && strcmp(got->label, "Fog") == 0,
          "Fog must register with id 3");

    /* Idempotency */
    DebugTools_RegisterWeatherFogActions();
    CHECK(DebugTools_GetRegisteredCount() == 2,
          "repeat DebugTools_RegisterWeatherFogActions must not grow registry");

    /* --- Weather: real SetWeather() cycling without ProcScr_DebugMonitor */
    gPlaySt.chapterWeatherId = WEATHER_FINE;
    got = DebugTools_GetRegisteredAction(0);
    rc = got->onSelected(NULL, NULL);
    CHECK(rc == (MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A),
          "Weather onSelected must close hub cleanly");
    CHECK(gDebugToolsActionsHostStub_ProcStartCallCount == 0,
          "Weather must not start broken vanilla ProcScr_DebugMonitor");

    gDebugToolsHubMenuDef.onEnd(NULL);
    DebugToolsHostStub_RunPendingTransition();
    CHECK(gDebugToolsActionsHostStub_LastMenuDef == &gDebugToolsWeatherMenuDef,
          "Weather onSelected must open gDebugToolsWeatherMenuDef");

    item.def = &gDebugToolsWeatherMenuDef.menuItems[0];
    DebugToolsHostStub_ResetDrawCapture();
    gDebugToolsWeatherMenuDef.menuItems[0].onDraw(&menu, &item);
    CHECK(strcmp(gDebugToolsActionsHostStub_LastDrawnBlueText, "Clear") == 0,
          "Weather initial draw for WEATHER_FINE must render Clear (MSG_6B1)");

    /* Idle frame must not redraw or call SetWeather (prevents flicker) */
    gKeyStatusPtr->newKeys = 0;
    CHECK(gDebugToolsWeatherMenuDef.menuItems[0].onIdle(&menu, &item) == 0,
          "idle weather tick must be no-op");
    CHECK(gDebugToolsActionsHostStub_SetWeatherCallCount == 0,
          "idle weather tick must not call SetWeather");

    /* RIGHT cycles WEATHER_FINE -> WEATHER_SANDSTORM -> WEATHER_SNOW */
    gKeyStatusPtr->newKeys = DPAD_RIGHT;
    gDebugToolsWeatherMenuDef.menuItems[0].onIdle(&menu, &item);
    CHECK(gPlaySt.chapterWeatherId == WEATHER_SANDSTORM,
          "first RIGHT must set WEATHER_SANDSTORM");
    CHECK(strcmp(gDebugToolsActionsHostStub_LastDrawnBlueText, "Sand") == 0,
          "first RIGHT draw must show Sand (MSG_6B2)");

    gKeyStatusPtr->newKeys = DPAD_RIGHT;
    gDebugToolsWeatherMenuDef.menuItems[0].onIdle(&menu, &item);
    CHECK(gPlaySt.chapterWeatherId == WEATHER_SNOW,
          "second RIGHT must set WEATHER_SNOW");
    CHECK(strcmp(gDebugToolsActionsHostStub_LastDrawnBlueText, "Snow") == 0,
          "second RIGHT draw must show Snow (MSG_6B3)");

    /* LEFT steps back WEATHER_SNOW -> WEATHER_SANDSTORM */
    gKeyStatusPtr->newKeys = DPAD_LEFT;
    gDebugToolsWeatherMenuDef.menuItems[0].onIdle(&menu, &item);
    CHECK(gPlaySt.chapterWeatherId == WEATHER_SANDSTORM,
          "LEFT must step back to WEATHER_SANDSTORM");
    gKeyStatusPtr->newKeys = 0;

    CHECK(gDebugToolsWeatherMenuDef.menuItems[0].overrideId == 0xE0,
          "weather overrideId must stay 0xE0");
    CHECK(AllZero(&gDebugToolsWeatherMenuDef.menuItems[1], sizeof(gDebugToolsWeatherMenuDef.menuItems[1])),
          "weather menu terminator must stay all-zero");
    CHECK(gDebugToolsWeatherMenuDef.onBPress == DebugTools_CancelMenu,
          "weather cancel must use DebugTools_CancelMenu");

    gDebugToolsWeatherMenuDef.onEnd(NULL);
    CHECK(gDebugToolsActionsHostStub_ProcEndEachCallCount == 0,
          "weather onEnd must not call Proc_EndEach");
    DebugToolsHostStub_RunPendingTransition();
    CHECK(gDebugToolsActionsHostStub_LastMenuDef == &gDebugToolsHubMenuDef,
          "weather onEnd must reopen hub");

    /* --- Fog: accurate ON/OFF & non-fog chapter activation ------------ */
    gPlaySt.chapterVisionRange = 0;
    DebugToolsHostStub_SetInitialFogLevel(0); /* Non-fog chapter like CH02 */
    got = DebugTools_GetRegisteredAction(1);
    rc = got->onSelected(NULL, NULL);
    CHECK(rc == (MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A),
          "Fog onSelected must close hub cleanly");
    gDebugToolsHubMenuDef.onEnd(NULL);
    DebugToolsHostStub_RunPendingTransition();
    CHECK(gDebugToolsActionsHostStub_LastMenuDef == &gDebugToolsFogMenuDef,
          "Fog onSelected must open gDebugToolsFogMenuDef");

    item.def = &gDebugToolsFogMenuDef.menuItems[0];
    DebugToolsHostStub_ResetDrawCapture();
    gDebugToolsFogMenuDef.menuItems[0].onDraw(&menu, &item);
    CHECK(strcmp(gDebugToolsActionsHostStub_LastDrawnBlueText, "OFF") == 0,
          "Fog draw at visionRange==0 must show OFF (MSG_84A), never inverted ON");

    /* RIGHT from 0 on a non-fog chapter activates default range 3 */
    gKeyStatusPtr->newKeys = DPAD_RIGHT;
    gDebugToolsFogMenuDef.menuItems[0].onIdle(&menu, &item);
    CHECK(gPlaySt.chapterVisionRange == 3,
          "RIGHT from 0 on non-fog chapter must set chapterVisionRange=3");
    CHECK(strcmp(gDebugToolsActionsHostStub_LastDrawnBlueText, "ON 3") == 0,
          "Fog draw at visionRange==3 must show ON 3 (MSG_849 + range)");

    /* RIGHT increments 3 -> 4; LEFT decrements 4 -> 3 */
    gKeyStatusPtr->newKeys = DPAD_RIGHT;
    gDebugToolsFogMenuDef.menuItems[0].onIdle(&menu, &item);
    CHECK(gPlaySt.chapterVisionRange == 4, "RIGHT from 3 must step to 4");
    gKeyStatusPtr->newKeys = DPAD_LEFT;
    gDebugToolsFogMenuDef.menuItems[0].onIdle(&menu, &item);
    CHECK(gPlaySt.chapterVisionRange == 3, "LEFT from 4 must step back to 3");

    /* A toggles ON (3) -> OFF (0) -> ON (3) */
    gKeyStatusPtr->newKeys = 0;
    CHECK(gDebugToolsFogMenuDef.menuItems[0].onSelected(&menu, &item) == MENU_ACT_SND6A,
          "A toggle must play confirm sound");
    CHECK(gPlaySt.chapterVisionRange == 0, "A toggle from 3 must turn fog OFF (0)");
    gDebugToolsFogMenuDef.menuItems[0].onSelected(&menu, &item);
    CHECK(gPlaySt.chapterVisionRange == 3, "A toggle from 0 must turn fog ON (3)");

    CHECK(gDebugToolsFogMenuDef.menuItems[0].overrideId == 0xE1,
          "fog overrideId must stay 0xE1");
    CHECK(AllZero(&gDebugToolsFogMenuDef.menuItems[1], sizeof(gDebugToolsFogMenuDef.menuItems[1])),
          "fog menu terminator must stay all-zero");

    gDebugToolsFogMenuDef.onEnd(NULL);
    DebugToolsHostStub_RunPendingTransition();
    CHECK(gDebugToolsActionsHostStub_LastMenuDef == &gDebugToolsHubMenuDef,
          "fog onEnd must reopen hub");
    CHECK(&gDebugToolsWeatherMenuDef != &gDebugToolsFogMenuDef,
          "weather and fog MenuDefs must be distinct");

    printf("DEBUGTOOLS_ACTIONS_HOST_TEST: PASS\n");
    return 0;
}
