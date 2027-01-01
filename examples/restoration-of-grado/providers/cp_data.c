#include "global.h"
#include "cp_data.h"
#include "constants/chapters.h"

#include "../include/grado_roster.h"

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

/* CH-11 eastern ration depot fort (24,8) for green grain wagons (facing 5 = enter fort). */
static const struct AiEscapePt sGradoCh11GreenEscapePts[] = {
    { 24, 8, 5 },
    { 0xFF, 0, 0 },
};

/* CH-16 western evacuation exits (1,6..10) for green evacuee squads. */
static const struct AiEscapePt sGradoCh16GreenEscapePts[] = {
    { 1, 6, FACING_LEFT },
    { 1, 7, FACING_LEFT },
    { 1, 8, FACING_LEFT },
    { 1, 9, FACING_LEFT },
    { 1, 10, FACING_LEFT },
    { 0xFF, 0, 0 },
};

const struct AiEscapePt * CONST_DATA gGreenAiEscapePoints[] = {
    [0x00 ... 0x03] = AiEscapePts_None,
    [CHAPTER_L_4] = sGradoCh04GreenEscapePts,
    [0x05 ... 0x0B] = AiEscapePts_None,
    [GRADO_CHAPTER_CH11] = sGradoCh11GreenEscapePts,
    [0x0D ... 0x10] = AiEscapePts_None,
    [GRADO_CHAPTER_CH16] = sGradoCh16GreenEscapePts,
    [0x12 ... 0x40] = AiEscapePts_None,
};
