#define SupplyUsability GradoNative_SupplyUsability
#define VisitCommandUsability GradoNative_VisitCommandUsability
#define ArmoryCommandUsability GradoNative_ArmoryCommandUsability
#include "../../../src/bmmenu.c"
#undef SupplyUsability
#undef VisitCommandUsability
#undef ArmoryCommandUsability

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

    return GradoNative_VisitCommandUsability(def, number);
}

u8 ArmoryCommandUsability(const struct MenuItemDef * def, int number)
{
    /* CH-02 Capital Armory (1,10) stays closed until unlocked by legitimacy timing (T1/T4/T5). */
    if (gPlaySt.chapterIndex == CHAPTER_L_2 && !GradoCh02_IsShopOpen())
        return MENU_NOTSHOWN;

    return GradoNative_ArmoryCommandUsability(def, number);
}
