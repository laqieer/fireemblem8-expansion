#include "global.h"
#include "cp_data.h"
#include "constants/chapters.h"

#define gGreenAiEscapePoints GradoNative_gGreenAiEscapePoints
#include "../../../src/cp_data.c"
#undef gGreenAiEscapePoints

/* CH-04 western evacuation exits (0,3)(0,4)(0,5) for AI_B_0C green civilians. */
static const struct AiEscapePt sGradoCh04GreenEscapePts[] = {
    { 0, 3, FACING_LEFT },
    { 0, 4, FACING_LEFT },
    { 0, 5, FACING_LEFT },
    { 0xFF, 0, 0 },
};

const struct AiEscapePt * CONST_DATA gGreenAiEscapePoints[] = {
    [0x00 ... 0x03] = AiEscapePts_None,
    [CHAPTER_L_4] = sGradoCh04GreenEscapePts,
    [0x05 ... 0x40] = AiEscapePts_None,
};
