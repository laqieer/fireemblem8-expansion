#define SupplyUsability GradoNative_SupplyUsability
#define UnitActionMenu_CanSeize GradoNative_UnitActionMenu_CanSeize
#define VisitCommandUsability GradoNative_VisitCommandUsability
#define ArmoryCommandUsability GradoNative_ArmoryCommandUsability
#define ArmoryCommandEffect GradoNative_ArmoryCommandEffect
#define VendorCommandUsability GradoNative_VendorCommandUsability
#define VendorCommandEffect GradoNative_VendorCommandEffect
#include "../../../src/bmmenu.c"
#undef SupplyUsability
#undef UnitActionMenu_CanSeize
#undef VisitCommandUsability
#undef ArmoryCommandUsability
#undef ArmoryCommandEffect
#undef VendorCommandUsability
#undef VendorCommandEffect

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
    /* CH-09 Relief Station (19,3) sits on a Vendor tile in CH09.mar; allow native
     * Visit once to secure the station (+500G + GRADO_FLAG_CH09_SHOP_OPEN=1), after
     * which VendorCommandUsability unlocks supplies on the same tile. */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH09
        && gActiveUnit != NULL
        && gActiveUnit->pClassData->number != CLASS_PHANTOM
        && (gActiveUnit->state & US_HAS_MOVED) == 0
        && gActiveUnit->xPos == 19
        && gActiveUnit->yPos == 3
        && GetAvailableTileEventCommand(19, 3) == TILE_COMMAND_VISIT)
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
    u8 base = GradoNative_ArmoryCommandUsability(def, number);

    /* CH-02 Capital Armory (1,10) is visible on the map from Turn 1, but stays
     * greyed-out (MENU_DISABLED with closed help info) until unlocked by
     * CHOICE-LEGITIMACY timing (T2 CENTRAL / T4 COUNCIL / T5 LOCAL). */
    if (gPlaySt.chapterIndex == CHAPTER_L_2 && base == MENU_ENABLED && !GradoCh02_IsShopOpen())
        return MENU_DISABLED;

    return base;
}

u8 ArmoryCommandEffect(struct MenuProc * menu, struct MenuItemProc * menuItem)
{
    if (menuItem != NULL && menuItem->availability == MENU_DISABLED)
    {
        if (gPlaySt.chapterIndex == CHAPTER_L_2 && !GradoCh02_IsShopOpen())
            MenuFrozenHelpBox(menu, GradoCh02_GetClosedArmoryHelpMsgId());
        return MENU_ACT_SND6B;
    }

    return GradoNative_ArmoryCommandEffect(menu, menuItem);
}

u8 UnitActionMenu_CanSeize(const struct MenuItemDef * def, int number)
{
    /* CH-15 Rausten Temple Seize (21,7) requires the envoy to have arrived at the temple hall. */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH15 && !GradoCh15_HasEnvoyArrivedAtTemple())
        return MENU_NOTSHOWN;

    return GradoNative_UnitActionMenu_CanSeize(def, number);
}

u8 VendorCommandUsability(const struct MenuItemDef * def, int number)
{
    u8 base = GradoNative_VendorCommandUsability(def, number);

    /* CH-09 Relief Station Vendor (19,3) shares its tile with the one-shot Visit House event:
     * before Visit, GetAvailableTileEventCommand(19,3) returns TILE_COMMAND_VISIT, so expose
     * Vendor explicitly as greyed-out MENU_DISABLED with a help box directing the player to Visit. */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH09
        && !GradoCh09_IsShopOpen()
        && gActiveUnit != NULL
        && gActiveUnit->pClassData->number != CLASS_PHANTOM
        && (gActiveUnit->state & US_HAS_MOVED) == 0
        && gActiveUnit->xPos == 19
        && gActiveUnit->yPos == 3)
        return MENU_DISABLED;

    /* CH-15 Rausten Temple Vendor (4,2) turns greyed-out (MENU_DISABLED with help) when MED == REFUSE closes it. */
    if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH15 && base == MENU_ENABLED && !GradoCh15_IsShopOpen())
        return MENU_DISABLED;

    return base;
}

u8 VendorCommandEffect(struct MenuProc * menu, struct MenuItemProc * menuItem)
{
    if (menuItem != NULL && menuItem->availability == MENU_DISABLED)
    {
        if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH09 && !GradoCh09_IsShopOpen())
            MenuFrozenHelpBox(menu, GRADO_MSG_UI_DESC_CH09_VENDOR_CLOSED);
        else if (gPlaySt.chapterIndex == GRADO_CHAPTER_CH15 && !GradoCh15_IsShopOpen())
            MenuFrozenHelpBox(menu, GRADO_MSG_UI_DESC_CH15_VENDOR_CLOSED);
        return MENU_ACT_SND6B;
    }

    return GradoNative_VendorCommandEffect(menu, menuItem);
}
