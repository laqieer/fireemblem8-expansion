#ifndef GUARD_RNG_H
#define GUARD_RNG_H

// rng.c
int NextRN(void);
void InitRN(s32 unk1);
void StoreRNState(u16* seeds);
void LoadRNState(const u16* seeds);
int NextRN_100(void);
int NextRN_N(int max);
s8 Roll1RN(int threshold);
s8 Roll2RN(int threshold);
void SetLCGRNValue(s32 Seed);
unsigned AdvanceGetLCGRNValue(void);
#if !defined(FE8_ARCHIVAL_BUILD) && ( \
    (defined(FE8_EXPANSION_AUTOPLAY_PLANNER) && FE8_EXPANSION_AUTOPLAY_PLANNER && defined(FE8_EXPANSION_DEBUG) && FE8_EXPANSION_DEBUG) \
    || (defined(FE8_EXPANSION_DEBUGTOOLS_ENABLED) && FE8_EXPANSION_DEBUGTOOLS_ENABLED) \
    || (!defined(FE8_EXPANSION_DEBUGTOOLS_ENABLED) && defined(FE8_EXPANSION_DEBUG) && FE8_EXPANSION_DEBUG))
unsigned GetLCGRNValue(void);
#endif
#if FE8_EXPANSION_AUTOPLAY_PLANNER && FE8_EXPANSION_DEBUG
u32 GetRNConsumptionCount(void);
#endif

#endif
