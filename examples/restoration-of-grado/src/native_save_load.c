#include "global.h"

#include "expansion_config.h"
#include "bmsave.h"
#include "../include/grado_campaign_state.h"

/*
 * Compiled save-compatibility epoch anchor (TEST-SAVE-COMPAT / M0B).
 * Placed in ROM .rodata so artifact verification can read the exact compiled
 * epoch directly from the linked .gba binary alongside gExpansionMetadata.
 */
const u16 gGradoCompiledSaveCompatEpoch = FE8_EXPANSION_SAVE_COMPAT_EPOCH;

enum GradoStateLoadResult GradoState_LoadNativeSave(
    enum GradoStateLoadRoute route,
    int slot,
    struct GradoStateLoadDiagnostic * diagnostic)
{
    enum GradoStateLoadResult result;

    result = GradoState_PreflightNativeSave(route, slot, diagnostic);
    if (result != GRADO_STATE_LOAD_VALID
        && result != GRADO_STATE_LOAD_RECOVERY
        && result != GRADO_STATE_LOAD_REOPEN)
        return result;

    if (route == GRADO_LOAD_SUSPEND)
    {
        gSuspendSaveIdOffset = diagnostic->sourceSlot - SAVE_ID_SUSPEND;
        ReadSuspendSave(SAVE_ID_SUSPEND);
    }
    else
    {
        ReadGameSave(slot);
    }

    if (result == GRADO_STATE_LOAD_RECOVERY)
        return GradoState_ApplyLoadRecovery(diagnostic);

    return result;
}
