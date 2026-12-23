#define SupplyUsability GradoNative_SupplyUsability
#define UnitActionMenu_CanSeize GradoNative_UnitActionMenu_CanSeize
#define VisitCommandUsability GradoNative_VisitCommandUsability
#define ArmoryCommandUsability GradoNative_ArmoryCommandUsability
#define VendorCommandUsability GradoNative_VendorCommandUsability
#include "../../../src/bmmenu.c"
#undef SupplyUsability
#undef UnitActionMenu_CanSeize
#undef VisitCommandUsability
#undef ArmoryCommandUsability
#undef VendorCommandUsability

#include "constants/chapters.h"
#include "../include/grado_roster.h"

u8 SupplyUsability(const struct MenuItemDef * def, int number)
{
    (void)def;
    (void)number;

    if (!HasConvoyAccess())
        return MENU_NOTSHOWN;

    if (gActiveUnit->pClassData->number == CLASS_PHANTOM)
        return MENU_NOTSHOWN;

    if (gActiveUnit->pCharacterData->number == GRADO_CHAR_AMELIA)
        return MENU_ENABLED;

    if (IsAdjacentForSupply(GRADO_CHAR_AMELIA))
        return MENU_ENABLED;

    return MENU_NOTSHOWN;
}

u8 VisitCommandUsability(const struct MenuItemDef * def, int number)
{
    /* CH-02 Civic Hall (13,5) sits on an interior floor tile in CH02.tmx; allow native
     * Visit whenever its House tile event is available instead of restricting to outdoor terrain. */
    if (gPlaySt.chapterIndex == CHAPTER_L_2
        && gActiveUnit != NULL
        && gActiveUnit->pClassData->number != CLASS_PHANTOM
        && (gActiveUnit->state & US_HAS_MOVED) == 0
        && gActiveUnit->xPos == 13
        && gActiveUnit->yPos == 5
        && GetAvailableTileEventCommand(13, 5) == TILE_COMMAND_VISIT)
    {
        if (IsUnitMagicSealed(gActiveUnit))
            return MENU_DISABLED;
        return MENU_ENABLED;
    }

    /* CH-09 Relief Station (13,3) sits on a Vendor tile in CH09.mar; allow native
     * Visit once to secure the station (+500G + GRADO_FLAG_CH09_SHOP_OPEN=1), after
     * which VendorCommandUsability unlocks supplies on the same tile. */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH09
        && gActiveUnit != NULL
        && gActiveUnit->pClassData->number != CLASS_PHANTOM
        && (gActiveUnit->state & US_HAS_MOVED) == 0
        && gActiveUnit->xPos == 13
        && gActiveUnit->yPos == 3
        && GetAvailableTileEventCommand(13, 3) == TILE_COMMAND_VISIT)
    {
        if (IsUnitMagicSealed(gActiveUnit))
            return MENU_DISABLED;
        return MENU_ENABLED;
    }

    /* Indoor castle/crypt chapters (TC3): allow native Visit on indoor stairwells
     * (CH-05 Steward's Office, CH-05X Study Archive, CH-18 Holding Cell -> TERRAIN_STAIRS)
     * and carved steles (CH-17 Prayer Stele -> TERRAIN_PILLAR) whenever a TILE_COMMAND_VISIT
     * location event is active at the unit's position. */
    if (gActiveUnit != NULL
        && gActiveUnit->pClassData->number != CLASS_PHANTOM
        && (gActiveUnit->state & US_HAS_MOVED) == 0
        && (gBmMapTerrain[gActiveUnit->yPos][gActiveUnit->xPos] == TERRAIN_STAIRS
            || gBmMapTerrain[gActiveUnit->yPos][gActiveUnit->xPos] == TERRAIN_PILLAR)
        && GetAvailableTileEventCommand(gActiveUnit->xPos, gActiveUnit->yPos) == TILE_COMMAND_VISIT)
    {
        if (IsUnitMagicSealed(gActiveUnit))
            return MENU_DISABLED;
        return MENU_ENABLED;
    }

    return GradoNative_VisitCommandUsability(def, number);
}

u8 ArmoryCommandUsability(const struct MenuItemDef * def, int number)
{
    /* CH-02 Capital Armory (1,10) stays closed until unlocked by legitimacy timing (T1/T4/T5). */
    if (gPlaySt.chapterIndex == CHAPTER_L_2 && !GradoCh02_IsShopOpen())
        return MENU_NOTSHOWN;

    return GradoNative_ArmoryCommandUsability(def, number);
}

u8 UnitActionMenu_CanSeize(const struct MenuItemDef * def, int number)
{
    /* CH-15 Rausten Temple Seize (15,5) requires the envoy to have arrived at the temple hall. */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH15 && !GradoCh15_HasEnvoyArrivedAtTemple())
        return MENU_NOTSHOWN;

    return GradoNative_UnitActionMenu_CanSeize(def, number);
}

u8 VendorCommandUsability(const struct MenuItemDef * def, int number)
{
    /* CH-09 Relief Station Vendor (13,3) stays closed until secured via Visit (+500G). */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH09 && !GradoCh09_IsShopOpen())
        return MENU_NOTSHOWN;

    /* CH-15 Rausten Temple Vendor (4,2) closes when CHOICE-RAUSTEN MED == REFUSE clears GRADO_FLAG_CH15_SHOP_OPEN. */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH15 && !GradoCh15_IsShopOpen())
        return MENU_NOTSHOWN;

    return GradoNative_VendorCommandUsability(def, number);
}
