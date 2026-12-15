#define SupplyUsability GradoNative_SupplyUsability
#include "../../../src/bmmenu.c"
#undef SupplyUsability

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
