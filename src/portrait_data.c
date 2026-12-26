/*
 * The only portrait registration surface is generated from the versioned
 * asset manifest. The checked-in registry is typed source data; this file
 * intentionally owns no hand-maintained FaceData initializers.
 */
#include "global.h"
#ifndef FE8_ARCHIVAL_BUILD
#include "expansion_debugtools.h"
#endif
#include "portrait_data.inc"

#if !defined(FE8_ARCHIVAL_BUILD) && FE8_EXPANSION_DEBUGTOOLS_ENABLED
const u16 gPortraitDataCount = ARRAY_COUNT(portrait_data);
#endif
