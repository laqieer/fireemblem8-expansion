#include "global.h"

#ifndef FE8_ARCHIVAL_BUILD
#include <stdio.h>
#include <string.h>

#include "hardware.h"
#include "proc.h"
#include "uimenu.h"
#include "fontgrp.h"
#include "bm.h"
#include "bmio.h"
#include "bmmap.h"
#include "chapterdata.h"
#include "soundwrapper.h"
#ifdef MODERN
#include "statscreen.h"
#include "expansion_locale.h"
#include "expansion_msg_ids.h"
#endif
#include "expansion_debugtools.h"
#include "debugtools_internal.h"

#include "constants/msg.h"
#include "constants/songs.h"

/*
 * Issue #11 slice 2 & Issue #599 -- Weather and Fog built-in actions.
 *
 * Vanilla src/bmdebug.c's ProcScr_DebugMonitor is `{ PROC_END }` (terminates
 * immediately upon Proc_Start), causing dormant DebugMenu_WeatherDraw/Idle to
 * dereference NULL->unk_58 (GBA BIOS 0x00000058), read negative stack garbage
 * (0x0809), and fail to change weather. Likewise, dormant DebugMenu_FogDraw
 * inverted gTextIds_OnOff[] and DebugMenu_FogIdle passed initialFogLevel == 0
 * on non-fog chapters. Each submenu below therefore drives SetWeather() and
 * UpdateMapViewWithFog() cleanly through owned bounded state without editing
 * src/bmdebug.c, src/menu_def.c, or src/uidebug.c.
 */

#if FE8_EXPANSION_DEBUGTOOLS_ENABLED

enum
{
    DEBUGTOOLS_WEATHER_OVERRIDE_ID = 0xE0,
    DEBUGTOOLS_FOG_OVERRIDE_ID = 0xE1,
    DEBUGTOOLS_WEATHER_OPTION_COUNT = 7,
    DEBUGTOOLS_FOG_DEFAULT_VISION_RANGE = 3,
    DEBUGTOOLS_FOG_MAX_VISION_RANGE = 8
};

static const u8 sWeatherIds[DEBUGTOOLS_WEATHER_OPTION_COUNT] = {
    WEATHER_FINE,
    WEATHER_SANDSTORM,
    WEATHER_SNOW,
    WEATHER_SNOWSTORM,
    WEATHER_RAIN,
    WEATHER_NIGHT,
    WEATHER_FLAMES,
};

static const u16 sWeatherTextIds[DEBUGTOOLS_WEATHER_OPTION_COUNT] = {
    MSG_6B1, /* Clear */
    MSG_6B2, /* Sand */
    MSG_6B3, /* Snow */
    MSG_6B4, /* Flurry */
    MSG_6B5, /* Rain */
    MSG_6B6, /* Night */
    MSG_6B7, /* Lava */
};

/* --- Weather submenu ------------------------------------------------- */

EWRAM_DATA static struct MenuItemDef sWeatherMenuItemDefs[2] = {0}; /* item + terminator */
EWRAM_DATA static u8 sWeatherSelectedIndex = 0;

static int DebugToolsActions_IsMapSurfaceAllowed(void)
{
    enum DebugToolsDiagnosticsContext context =
        DebugToolsDiagnostics_GetSessionContext();

    if (context == DEBUGTOOLS_DIAG_CONTEXT_TITLE)
        return 0;

    if (context == DEBUGTOOLS_DIAG_CONTEXT_PREP
        && DebugToolsDiagnostics_IsPrepAtMenuOverlayActive())
        return 0;

    return 1;
}

static u8 DebugToolsWeather_IndexFromWeatherId(unsigned weatherId)
{
    u8 i;

    for (i = 0; i < DEBUGTOOLS_WEATHER_OPTION_COUNT; ++i)
    {
        if (sWeatherIds[i] == weatherId)
            return i;
    }

    return 0;
}

static void DebugToolsWeather_OnEnd(struct MenuProc* menu)
{
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

static int DebugToolsWeather_Draw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    u8 index = (u8)(sWeatherSelectedIndex % DEBUGTOOLS_WEATHER_OPTION_COUNT);

    ClearText(&item->text);
    Text_InsertDrawString(
        &item->text,
        8,
        TEXT_COLOR_SYSTEM_WHITE,
        GetStringFromIndex(item->def->nameMsgId));
    Text_InsertDrawString(
        &item->text,
        64,
        TEXT_COLOR_SYSTEM_BLUE,
        GetStringFromIndex(sWeatherTextIds[index]));
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    BG_EnableSyncByMask(BG_SYNC_BIT(menu->frontBg));
    return 0;
}

static u8 DebugToolsWeather_OnIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    if (!(gKeyStatusPtr->newKeys & (DPAD_LEFT | DPAD_RIGHT)))
        return 0;

    if (gKeyStatusPtr->newKeys & DPAD_RIGHT)
    {
        sWeatherSelectedIndex =
            (u8)((sWeatherSelectedIndex + 1) % DEBUGTOOLS_WEATHER_OPTION_COUNT);
    }
    else
    {
        sWeatherSelectedIndex =
            (u8)((sWeatherSelectedIndex + DEBUGTOOLS_WEATHER_OPTION_COUNT - 1)
                % DEBUGTOOLS_WEATHER_OPTION_COUNT);
    }

    SetWeather(sWeatherIds[sWeatherSelectedIndex]);
    DebugToolsWeather_Draw(menu, item);
    return 0;
}

static u8 DebugToolsWeather_OnSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    u8 index = (u8)(sWeatherSelectedIndex % DEBUGTOOLS_WEATHER_OPTION_COUNT);

    SetWeather(sWeatherIds[index]);
    DebugToolsWeather_Draw(menu, item);
    return MENU_ACT_SND6A;
}

#ifdef MODERN
static u8 DebugToolsWeather_OnHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(EXP_MSG_DEBUG_HELP_WEATHER));
    return 0;
}
#endif

CONST_DATA struct MenuDef gDebugToolsWeatherMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sWeatherMenuItemDefs,
    0,
    DebugToolsWeather_OnEnd,
    0,
    DebugTools_CancelMenu,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsWeather_OnHelpBox
#else
    0,
    0
#endif
};

static void DebugToolsWeather_BuildMenuItems(void)
{
    memset(sWeatherMenuItemDefs, 0, sizeof(sWeatherMenuItemDefs));

    sWeatherMenuItemDefs[0].name = "Weather";
    sWeatherMenuItemDefs[0].nameMsgId = MSG_6AC;
    sWeatherMenuItemDefs[0].overrideId = DEBUGTOOLS_WEATHER_OVERRIDE_ID;
    sWeatherMenuItemDefs[0].isAvailable = MenuAlwaysEnabled;
    sWeatherMenuItemDefs[0].onDraw = DebugToolsWeather_Draw;
    sWeatherMenuItemDefs[0].onSelected = DebugToolsWeather_OnSelected;
    sWeatherMenuItemDefs[0].onIdle = DebugToolsWeather_OnIdle;
}

static u8 DebugToolsActions_WeatherSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)item;

    if (!DebugToolsActions_IsMapSurfaceAllowed())
        return MENU_ACT_SND6B;

    sWeatherSelectedIndex =
        DebugToolsWeather_IndexFromWeatherId(gPlaySt.chapterWeatherId);
    DebugToolsWeather_BuildMenuItems();
    DebugTools_QueueSubmenuTransition(menu, &gDebugToolsWeatherMenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

CONST_DATA static struct DebugToolsAction sWeatherAction = {
    2, "Weather", DebugToolsActions_WeatherSelected
};

/* --- Fog submenu ------------------------------------------------------- */

EWRAM_DATA static struct MenuItemDef sFogMenuItemDefs[2] = {0}; /* item + terminator */

static void DebugToolsFog_OnEnd(struct MenuProc* menu)
{
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

static int DebugToolsFog_DefaultRange(void)
{
    const struct ROMChapterData* chapter =
        GetROMChapterStruct(gPlaySt.chapterIndex);

    if (chapter != NULL && chapter->initialFogLevel > 0)
        return chapter->initialFogLevel;

    return DEBUGTOOLS_FOG_DEFAULT_VISION_RANGE;
}

static int DebugToolsFog_Draw(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int range = gPlaySt.chapterVisionRange;
    char value[24];

    ClearText(&item->text);
    Text_InsertDrawString(
        &item->text,
        8,
        TEXT_COLOR_SYSTEM_WHITE,
        GetStringFromIndex(item->def->nameMsgId));
    if (range == 0)
    {
        Text_InsertDrawString(
            &item->text,
            64,
            TEXT_COLOR_SYSTEM_BLUE,
            GetStringFromIndex(MSG_84A));
    }
    else
    {
        sprintf(value, "%s %d", GetStringFromIndex(MSG_849), range);
        Text_InsertDrawString(
            &item->text,
            64,
            TEXT_COLOR_SYSTEM_BLUE,
            value);
    }
    PutText(
        &item->text,
        TILEMAP_LOCATED(
            BG_GetMapBuffer(menu->frontBg),
            item->xTile,
            item->yTile));
    BG_EnableSyncByMask(BG_SYNC_BIT(menu->frontBg));
    return 0;
}

static u8 DebugToolsFog_ApplyRange(
    struct MenuProc* menu,
    struct MenuItemProc* item,
    int nextRange)
{
    if (DoesBMXFADEExist())
        return 0;

    if (nextRange < 0)
        nextRange = 0;
    else if (nextRange > DEBUGTOOLS_FOG_MAX_VISION_RANGE)
        nextRange = DEBUGTOOLS_FOG_MAX_VISION_RANGE;

    UpdateMapViewWithFog(nextRange);
    DebugToolsFog_Draw(menu, item);
    return 0;
}

static u8 DebugToolsFog_OnIdle(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int current = gPlaySt.chapterVisionRange;
    int next;

    if (DoesBMXFADEExist())
        return 0;

    if (gKeyStatusPtr->newKeys & DPAD_RIGHT)
    {
        if (current == 0)
            next = DebugToolsFog_DefaultRange();
        else if (current >= DEBUGTOOLS_FOG_MAX_VISION_RANGE)
            next = 0;
        else
            next = current + 1;

        return DebugToolsFog_ApplyRange(menu, item, next);
    }

    if (gKeyStatusPtr->newKeys & DPAD_LEFT)
    {
        if (current == 0)
            next = DEBUGTOOLS_FOG_MAX_VISION_RANGE;
        else
            next = current - 1;

        return DebugToolsFog_ApplyRange(menu, item, next);
    }

    return 0;
}

static u8 DebugToolsFog_OnSelected(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    int next;

    if (DoesBMXFADEExist())
        return 0;

    next = gPlaySt.chapterVisionRange == 0
        ? DebugToolsFog_DefaultRange()
        : 0;
    DebugToolsFog_ApplyRange(menu, item, next);
    return MENU_ACT_SND6A;
}

#ifdef MODERN
static u8 DebugToolsFog_OnHelpBox(
    struct MenuProc* menu,
    struct MenuItemProc* item)
{
    (void)menu;
    StartHelpBoxString(
        item->xTile * 8,
        item->yTile * 8,
        ExpansionLocale_ResolveCurrentPersistent(EXP_MSG_DEBUG_HELP_FOG));
    return 0;
}
#endif

CONST_DATA struct MenuDef gDebugToolsFogMenuDef = {
    {1, 2, DEBUGTOOLS_MENU_WIDTH_TILES, 0},
    0,
    sFogMenuItemDefs,
    0,
    DebugToolsFog_OnEnd,
    0,
    DebugTools_CancelMenu,
#ifdef MODERN
    DebugTools_SubmenuHelpBoxRPress,
    DebugToolsFog_OnHelpBox
#else
    0,
    0
#endif
};

static void DebugToolsFog_BuildMenuItems(void)
{
    memset(sFogMenuItemDefs, 0, sizeof(sFogMenuItemDefs));

    sFogMenuItemDefs[0].name = "Fog";
    sFogMenuItemDefs[0].nameMsgId = MSG_6AD;
    sFogMenuItemDefs[0].overrideId = DEBUGTOOLS_FOG_OVERRIDE_ID;
    sFogMenuItemDefs[0].isAvailable = MenuAlwaysEnabled;
    sFogMenuItemDefs[0].onDraw = DebugToolsFog_Draw;
    sFogMenuItemDefs[0].onSelected = DebugToolsFog_OnSelected;
    sFogMenuItemDefs[0].onIdle = DebugToolsFog_OnIdle;
}

static u8 DebugToolsActions_FogSelected(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)item;

    if (!DebugToolsActions_IsMapSurfaceAllowed())
        return MENU_ACT_SND6B;

    DebugToolsFog_BuildMenuItems();
    DebugTools_QueueSubmenuTransition(menu, &gDebugToolsFogMenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A;
}

CONST_DATA static struct DebugToolsAction sFogAction = {
    3, "Fog", DebugToolsActions_FogSelected
};

void DebugTools_RegisterWeatherFogActions(void)
{
    DebugTools_RegisterBuiltinAction(&sWeatherAction);
    DebugTools_RegisterBuiltinAction(&sFogAction);
}

void DebugToolsActions_ForceCleanup(void)
{
    /* Weather and Fog own only bounded menu state; no external Proc cleanup needed. */
}

#else /* !FE8_EXPANSION_DEBUGTOOLS_ENABLED */

void DebugTools_RegisterWeatherFogActions(void)
{
    /* No-op: nothing to register in a release build. */
}

#endif /* FE8_EXPANSION_DEBUGTOOLS_ENABLED */

#endif /* FE8_ARCHIVAL_BUILD */
