#include "global.h"
#include "cp_data.h"
#include "constants/chapters.h"

#define gRedAiEscapePoints GradoNative_gRedAiEscapePoints
#define gGreenAiEscapePoints GradoNative_gGreenAiEscapePoints
#include "../../../src/cp_data.c"
#undef gRedAiEscapePoints
#undef gGreenAiEscapePoints

/* CH-02 northern grand staircase exit (8,0) for AI_B_05/AI_B_0C red chest thief.
 * From (9,7), Turn 1 EP dashes to (13,5), Turn 2 EP loots East Vault chest (14,5),
 * Turn 3 EP reaches (11,4), Turn 4 EP reaches (9,0), Turn 5 EP escapes north at (8,0). */
static const struct AiEscapePt sGradoCh02RedEscapePts[] = {
    { 8, 0, FACING_UP },
    { 0xFF, 0, 0 },
};

const struct AiEscapePt * CONST_DATA gRedAiEscapePoints[] = {
    [0x00 ... 0x01] = AiEscapePts_None,
    [CHAPTER_L_2] = sGradoCh02RedEscapePts,
    [0x03 ... 0x40] = AiEscapePts_None,
};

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
