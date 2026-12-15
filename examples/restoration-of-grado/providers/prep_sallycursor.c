#include "global.h"

/*
 * Forward-declare our override before including src/prep_sallycursor.c.
 * Using a function-like macro for InitPrepScreenCursorPosition renames only the
 * upstream declaration/definition `(void)` while leaving `PROC_CALL(InitPrepScreenCursorPosition)`
 * inside `ProcScr_SALLYCURSOR` bound to our override below.
 */
void InitPrepScreenCursorPosition(void);

#define GetPlayerLeaderPid GradoNative_GetPlayerLeaderPid
#define InitPrepScreenCursorPosition(arg) GradoNative_InitPrepScreenCursorPosition(arg)
#include "../../../src/prep_sallycursor.c"
#undef GetPlayerLeaderPid
#undef InitPrepScreenCursorPosition

#include "../include/grado_roster.h"

int GetPlayerLeaderPid(void)
{
    int i;
    struct Unit * amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);

    if (amelia != NULL && !(amelia->state & (US_DEAD | US_NOT_DEPLOYED)))
        return GRADO_CHAR_AMELIA;

    if (GetBattleMapKind() == BATTLEMAP_KIND_STORY && amelia != NULL)
        return GRADO_CHAR_AMELIA;

    for (i = FACTION_BLUE + 1; i < FACTION_GREEN; ++i)
    {
        struct Unit * unit = GetUnit(i);
        if (!UNIT_IS_VALID(unit))
            continue;
        if (unit->state & (US_DEAD | US_NOT_DEPLOYED))
            continue;
        return unit->pCharacterData->number;
    }

    return GRADO_CHAR_AMELIA;
}

void InitPrepScreenCursorPosition(void)
{
    const struct UnitDefinition * uDef;
    s8 x;
    s8 y;

    struct Unit * unit = GetUnitFromCharId(GetPlayerLeaderPid());

    if (unit != NULL && PrepGetDeployedUnitAmt() != 0)
    {
        SetCursorMapPosition(unit->xPos, unit->yPos);
    }
    else
    {
        uDef = GetChapterAllyUnitDataPointer();
        uDef = uDef + CalcForceDeployedUnitCounts();
        GenUnitDefinitionFinalPosition(uDef, &x, &y, false);
        SetCursorMapPosition(x, y);
    }

    gBmSt.camera.x = GetCameraCenteredX(gBmSt.playerCursor.x * 16);
    gBmSt.camera.y = GetCameraCenteredY(gBmSt.playerCursor.y * 16);
}
