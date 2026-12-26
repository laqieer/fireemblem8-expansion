/*
 * The only portrait registration surface is generated from the versioned
 * asset manifest. The checked-in registry is typed source data; this file
 * intentionally owns no hand-maintained FaceData initializers.
 */
#include "global.h"
#include "portrait_data.inc"

#ifndef FE8_ARCHIVAL_BUILD
const u16 gPortraitDataCount = ARRAY_COUNT(portrait_data);
#endif
