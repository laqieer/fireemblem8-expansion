#include "global.h"
#include "eventinfo.h"
#include "constants/chapters.h"
#include "../include/grado_roster.h"

#define gForceDeploymentList GradoNative_gForceDeploymentList
#define gPidList_SethLArachelMyrrhInnes GradoNative_gPidList_SethLArachelMyrrhInnes
#include "../../../src/data_event_trigger.c"
#undef gForceDeploymentList
#undef gPidList_SethLArachelMyrrhInnes

/* Forced deployment is evaluated dynamically in native_flags.c:IsCharacterForceDeployed_
 * so Duessel's CH-02 forced deployment respects GRADO_STATE_RETREAT_DUESSEL. */
CONST_DATA struct ForceDeploymentEnt gForceDeploymentList[] = {
    { GRADO_CHAR_AMELIA, 0xFF, 0xFF },
    { (u16)-1, 0, 0 },
};

/* Four-axis core retreat list: Duessel, Natasha, Knoll, Cormag retreat on defeat
 * rather than causing Game Over; only Amelia's defeat triggers Game Over. */
CONST_DATA u8 gPidList_SethLArachelMyrrhInnes[] = {
    GRADO_CHAR_DUESSEL,
    GRADO_CHAR_NATASHA,
    GRADO_CHAR_KNOLL,
    GRADO_CHAR_CORMAG,
    CHARACTER_NONE,
};
