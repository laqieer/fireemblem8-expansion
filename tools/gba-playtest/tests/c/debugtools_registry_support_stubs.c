#include "global.h"

#include "hardware.h"
#include "fontgrp.h"
#include "uimenu.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"

static struct DebugToolsDiagnosticsSnapshot sSnapshot;
static char sStatusBuffer[64];
static enum DebugToolsDiagnosticsContext sContext;

u8 DebugTools_CancelMenu(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)menu;
    (void)item;
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6B;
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

void __attribute__((weak)) Text_DrawString(struct Text* text, const char* string)
{
    (void)text;
    (void)string;
}

void __attribute__((weak)) PutText(struct Text* text, u16* dest)
{
    (void)text;
    (void)dest;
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

u8 MenuAlwaysDisabled(const struct MenuItemDef* def, int number)
{
    (void)def;
    (void)number;
    return MENU_DISABLED;
}

void __attribute__((weak)) BG_EnableSyncByMask(int mask)
{
    (void)mask;
}

enum DebugToolsResult DebugToolsDiagnostics_BeginSession(void)
{
    return DEBUGTOOLS_OK;
}

void __attribute__((weak)) DebugToolsDiagnostics_EndSession(int forced)
{
    (void)forced;
}

void DebugToolsDiagnostics_ForceCloseSession(void)
{
    DebugToolsDiagnostics_EndSession(1);
}

void __attribute__((weak)) DebugToolsSaveState_OnHubReturn(void)
{
}

void DebugToolsDiagnostics_SetSessionContext(
    enum DebugToolsDiagnosticsContext context)
{
    sContext = context;
}

void DebugToolsDiagnostics_ClearSessionContext(void)
{
    sContext = DEBUGTOOLS_DIAG_CONTEXT_UNAVAILABLE;
}

enum DebugToolsDiagnosticsContext DebugToolsDiagnostics_GetSessionContext(void)
{
    return sContext;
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
    return &sSnapshot;
}

char* DebugToolsDiagnostics_GetStatusBuffer(void)
{
    return sStatusBuffer;
}

void DebugToolsDiagnostics_DrawStatusText(
    struct MenuProc* menu,
    const char* text)
{
    (void)menu;
    (void)text;
}

void DebugToolsDiagnostics_ClearOwnedSurface(void)
{
}

static int sPrepAtMenuOverlayActive;

void __attribute__((weak)) DebugToolsHostStub_SetPrepAtMenuOverlayActive(int active)
{
    sPrepAtMenuOverlayActive = active;
}

int DebugToolsDiagnostics_NeedsSideWindowVBlankBarrier(void)
{
    return 0;
}

int DebugToolsDiagnostics_IsPrepAtMenuOverlayActive(void)
{
    return sPrepAtMenuOverlayActive;
}

u8 __attribute__((weak)) MenuAutoHelpBoxSelect(struct MenuProc* menu)
{
    (void)menu;
    return 0;
}

void __attribute__((weak)) StartHelpBoxString(int x, int y, const char* string)
{
    (void)x;
    (void)y;
    (void)string;
}

void __attribute__((weak)) CloseHelpBox(void)
{
}

__attribute__((weak)) const char* ExpansionLocale_ResolveCurrentPersistent(u16 message)
{
    (void)message;
    return "";
}

__attribute__((weak)) char* GetStringFromIndex(int index)
{
    (void)index;
    return "";
}

__attribute__((weak)) int GetStringTextLen(const char* str)
{
    int n = 0;
    if (str == NULL)
        return 0;
    while (str[n] != '\0')
        n++;
    return n * 6;
}

void __attribute__((weak)) Text_InsertDrawString(
    struct Text* text, int x, int color, const char* string)
{
    (void)text;
    (void)x;
    (void)color;
    (void)string;
}

enum DebugToolsResult DebugToolsDiagnostics_RefreshSnapshot(void)
{
    return DEBUGTOOLS_OK;
}

void DebugToolsDiagnostics_RecordViewOpen(int engineView)
{
    (void)engineView;
}
