#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "bmreliance.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "ending_details.h"
#include "eventinfo.h"
#include "constants/characters.h"
#include "constants/msg.h"
#include "../include/grado_ending_rules.h"

/*
 * Native host test suite for Restoration of Grado M7 (#335 / TC-GRADO-M7-001):
 * compiles and executes REAL generated data_supports.c, REAL generated
 * data_characters.c, REAL grado_support_tables.inc (gSupportTalkList &
 * gCharacterEndings), REAL grado_ending_rules.h (production eligibility and
 * LoadNextCharacterEnding selection), and REAL Grado campaign_state.c!
 */

#include "grado_m7_generated_tables.inc"

struct PlaySt gPlaySt;
struct Unit gUnitArrayBlue[62];
static u8 sHostChapterFlags[8];
static u8 sHostPermanentFlags[32];

static void ResetHostFlags(void)
{
    memset(sHostChapterFlags, 0, sizeof(sHostChapterFlags));
    memset(sHostPermanentFlags, 0, sizeof(sHostPermanentFlags));
}

u8 * GetChapterFlagBits(void) { return sHostChapterFlags; }
int GetChapterFlagBitsSize(void) { return (int)sizeof(sHostChapterFlags); }
u8 * GetPermanentFlagBits(void) { return sHostPermanentFlags; }
int GetPermanentFlagBitsSize(void) { return (int)sizeof(sHostPermanentFlags); }

bool CheckPermanentFlagFrom(int flag, void * buf)
{
    int idx = flag - 0x65;
    const u8 * bits = (const u8 *)buf;
    if (idx < 0 || (idx >> 3) >= (int)sizeof(sHostPermanentFlags))
        return false;
    return ((bits[idx >> 3] >> (idx & 7)) & 1u) != 0;
}

bool CheckFlag(int flag)
{
    if (flag >= 0x65)
        return CheckPermanentFlagFrom(flag, sHostPermanentFlags);
    if (flag >= 1 && ((flag - 1) >> 3) < (int)sizeof(sHostChapterFlags))
        return ((sHostChapterFlags[(flag - 1) >> 3] >> ((flag - 1) & 7)) & 1u) != 0;
    return false;
}

void SetFlag(int flag)
{
    if (flag >= 0x65)
    {
        int idx = flag - 0x65;
        if ((idx >> 3) < (int)sizeof(sHostPermanentFlags))
            sHostPermanentFlags[idx >> 3] |= (u8)(1u << (idx & 7));
    }
    else if (flag >= 1 && ((flag - 1) >> 3) < (int)sizeof(sHostChapterFlags))
    {
        sHostChapterFlags[(flag - 1) >> 3] |= (u8)(1u << ((flag - 1) & 7));
    }
}

void ClearFlag(int flag)
{
    if (flag >= 0x65)
    {
        int idx = flag - 0x65;
        if ((idx >> 3) < (int)sizeof(sHostPermanentFlags))
            sHostPermanentFlags[idx >> 3] &= (u8)~(1u << (idx & 7));
    }
    else if (flag >= 1 && ((flag - 1) >> 3) < (int)sizeof(sHostChapterFlags))
    {
        sHostChapterFlags[(flag - 1) >> 3] &= (u8)~(1u << ((flag - 1) & 7));
    }
}

struct Unit * GetUnit(int id)
{
    if (id >= 1 && id <= 62)
        return &gUnitArrayBlue[id - 1];
    return NULL;
}

struct Unit * GetUnitFromCharId(int charId)
{
    int i;
    for (i = 0; i < 62; i++)
    {
        if (gUnitArrayBlue[i].pCharacterData != NULL
            && gUnitArrayBlue[i].pCharacterData->number == charId)
        {
            return &gUnitArrayBlue[i];
        }
    }
    return NULL;
}

struct Unit * GetUnitForCharacterEnding(int pid)
{
    struct Unit * u = GetUnitFromCharId(pid);
    if (u == NULL || (u->state & US_BIT16) != 0)
        return NULL;
    return u;
}

const struct CharacterData * GetCharacterData(int charId)
{
    if (charId >= 1 && charId <= 255)
        return &gCharacterData[charId - 1];
    return NULL;
}

int GetUnitSupporterCount(struct Unit * unit)
{
    if (unit == NULL || unit->pCharacterData == NULL || unit->pCharacterData->pSupportData == NULL)
        return 0;
    return unit->pCharacterData->pSupportData->supportCount;
}

u8 GetUnitSupporterCharacter(struct Unit * unit, int num)
{
    if (unit == NULL || unit->pCharacterData == NULL || unit->pCharacterData->pSupportData == NULL)
        return 0;
    if (num < 0 || num >= unit->pCharacterData->pSupportData->supportCount)
        return 0;
    return unit->pCharacterData->pSupportData->characters[num];
}

int GetUnitSupportLevel(struct Unit * unit, int num)
{
    u8 exp;
    if (unit == NULL || num < 0 || num >= UNIT_SUPPORT_MAX_COUNT)
        return SUPPORT_LEVEL_NONE;
    exp = unit->supports[num];
    if (exp >= SUPPORT_EXP_A) return SUPPORT_LEVEL_A;
    if (exp >= SUPPORT_EXP_B) return SUPPORT_LEVEL_B;
    if (exp >= SUPPORT_EXP_C) return SUPPORT_LEVEL_C;
    return SUPPORT_LEVEL_NONE;
}

int GetUnitSupporterNum(struct Unit * unit, u8 charId)
{
    int i, count = GetUnitSupporterCount(unit);
    for (i = 0; i < count; i++)
    {
        if (GetUnitSupporterCharacter(unit, i) == charId)
            return i;
    }
    return -1;
}

static void SetupBlueUnit(int slot, int charId)
{
    struct Unit * u = &gUnitArrayBlue[slot];
    memset(u, 0, sizeof(*u));
    u->pCharacterData = &gCharacterData[charId - 1];
    u->index = (s8)(slot + 1);
    if (u->pCharacterData->pSupportData != NULL)
    {
        int i;
        for (i = 0; i < u->pCharacterData->pSupportData->supportCount; i++)
            u->supports[i] = u->pCharacterData->pSupportData->supportExpBase[i];
    }
}

static void SetPairSupportLevel(struct Unit * a, struct Unit * b, u8 exp)
{
    int ia = GetUnitSupporterNum(a, b->pCharacterData->number);
    int ib = GetUnitSupporterNum(b, a->pCharacterData->number);
    assert(ia >= 0 && ib >= 0);
    a->supports[ia] = exp;
    b->supports[ib] = exp;
}

static struct SupportTalkEnt CONST_DATA sSupportTalkList[] = {
#define GRADO_EMIT_SUPPORT_TALK_LIST
#include "../providers/grado_support_tables.inc"
#undef GRADO_EMIT_SUPPORT_TALK_LIST
    { 0xFFFF, 0xFFFF, { 0, 0, 0 }, 0, 0, 0 },
};

static struct CharacterEndingEnt CONST_DATA sCharacterEndings[] = {
#define GRADO_EMIT_CHARACTER_ENDINGS
#include "../providers/grado_support_tables.inc"
#undef GRADO_EMIT_CHARACTER_ENDINGS
    { CHARACTER_ENDING_NONE, CHARACTER_NONE, CHARACTER_NONE, 0 },
};

static const struct SupportTalkEnt * FindSupportTalk(u16 a, u16 b)
{
    const struct SupportTalkEnt * it;
    for (it = sSupportTalkList; it->unitA != 0xFFFF; it++)
    {
        if ((it->unitA == a && it->unitB == b) || (it->unitA == b && it->unitB == a))
            return it;
    }
    return NULL;
}

static const struct CharacterEndingEnt * ResolveEndingForPid(int targetPid)
{
    u32 shown[8] = {0};
    const struct CharacterEndingEnt * cursor = sCharacterEndings;
    while (cursor->type != CHARACTER_ENDING_NONE)
    {
        struct Unit * ua = NULL;
        struct Unit * ub = NULL;
        const struct CharacterEndingEnt * sel =
            GradoEnding_SelectNextEntry(cursor, sCharacterEndings, shown, &ua, &ub);
        if (sel->type == CHARACTER_ENDING_NONE)
            break;
        if (sel->pidA == targetPid || sel->pidB == targetPid)
            return sel;
        cursor = sel + 1;
    }
    return NULL;
}

static const u8 sPlayable26[26] = {
    CHARACTER_AMELIA, CHARACTER_DUESSEL, CHARACTER_KNOLL, CHARACTER_CORMAG, CHARACTER_NATASHA,
    CHARACTER_GILLIAM, CHARACTER_ROSS, CHARACTER_INNES, CHARACTER_MOULDER, CHARACTER_KYLE,
    CHARACTER_FORDE, CHARACTER_SYRENE, CHARACTER_GARCIA, CHARACTER_GERIK, CHARACTER_TETHYS,
    CHARACTER_MARISA, CHARACTER_VANESSA, CHARACTER_FRANZ, CHARACTER_NEIMI, CHARACTER_COLM,
    CHARACTER_SALEH, CHARACTER_EWAN, CHARACTER_ARTUR, CHARACTER_LARACHEL, CHARACTER_DOZLA,
    CHARACTER_TANA,
};

static bool IsPlayable26(int cid)
{
    int i;
    for (i = 0; i < 26; i++)
        if (sPlayable26[i] == cid) return true;
    return false;
}

static void Test_SupportGraphAndTalkList(void)
{
    int i, j, edgeCount = 0, talkCount = 0, pairedEndCount = 0, soloEndCount = 0;

    for (i = 1; i <= 255; i++)
    {
        const struct CharacterData * cd = &gCharacterData[i - 1];
        if (IsPlayable26(i))
        {
            int expectedDeg = (i == CHARACTER_AMELIA || i == CHARACTER_DUESSEL
                || i == CHARACTER_KNOLL || i == CHARACTER_CORMAG || i == CHARACTER_NATASHA) ? 5 : 3;
            assert(cd->pSupportData != NULL);
            assert(cd->pSupportData->supportCount == expectedDeg);
            edgeCount += cd->pSupportData->supportCount;

            for (j = 0; j < cd->pSupportData->supportCount; j++)
            {
                u8 partner = cd->pSupportData->characters[j];
                const struct CharacterData * pcd = &gCharacterData[partner - 1];
                const struct SupportTalkEnt * talk;
                int k;
                bool foundBack = false;
                assert(IsPlayable26(partner));
                assert(partner != i);
                assert(pcd->pSupportData != NULL);
                for (k = 0; k < pcd->pSupportData->supportCount; k++)
                {
                    if (pcd->pSupportData->characters[k] == i)
                    {
                        foundBack = true;
                        break;
                    }
                }
                assert(foundBack);

                talk = FindSupportTalk((u16)i, (u16)partner);
                assert(talk != NULL);
                assert(talk->msgSupports[0] != 0);
                assert(talk->msgSupports[1] != 0);
                assert(talk->msgSupports[2] != 0);
                assert(talk->msgSupports[0] != talk->msgSupports[1]);
                assert(talk->msgSupports[1] != talk->msgSupports[2]);
            }
        }
        else
        {
            assert(cd->pSupportData == NULL);
        }
    }
    assert(edgeCount == 88);

    for (i = 0; sSupportTalkList[i].unitA != 0xFFFF; i++)
        talkCount++;
    assert(talkCount == 44);

    for (i = 0; sCharacterEndings[i].type != CHARACTER_ENDING_NONE; i++)
    {
        assert(sCharacterEndings[i].textId != 0);
        if (sCharacterEndings[i].type == CHARACTER_ENDING_PAIRED)
            pairedEndCount++;
        else if (sCharacterEndings[i].type == CHARACTER_ENDING_SOLO)
            soloEndCount++;
    }
    assert(pairedEndCount == 44);
    assert(soloEndCount == 26);
    printf("PASS: Test_SupportGraphAndTalkList (26 owners, 44 reciprocal pairs, 132 C/B/A convs, 44 paired + 26 solo endings, 0 stale links)\n");
}

static void Test_ReservedAndCanonPolicyExclusions(void)
{
    static const u16 forbidden[][2] = {
        { CHARACTER_AMELIA,  CHARACTER_KNOLL },    /* SUP-004 reserved */
        { CHARACTER_DUESSEL, CHARACTER_KNOLL },    /* SUP-005 reserved */
        { CHARACTER_CORMAG,  CHARACTER_KNOLL },    /* SUP-018 reserved */
        { CHARACTER_NATASHA, CHARACTER_ARTUR },    /* SUP-021 reserved */
        { CHARACTER_GERIK,   CHARACTER_TETHYS },   /* SUP-022 reserved */
        { CHARACTER_FRANZ,   CHARACTER_AMELIA },   /* canon-safe forbidden */
        { CHARACTER_SETH,    CHARACTER_NATASHA },  /* non-playable forbidden */
        { CHARACTER_JOSHUA,  CHARACTER_NATASHA },  /* non-playable forbidden */
        { CHARACTER_EWAN,    CHARACTER_AMELIA },   /* vanilla pair forbidden */
        { CHARACTER_EIRIKA,  CHARACTER_EPHRAIM },  /* non-Grado lords forbidden */
    };
    size_t i;
    for (i = 0; i < sizeof(forbidden) / sizeof(forbidden[0]); i++)
    {
        u16 a = forbidden[i][0], b = forbidden[i][1];
        const struct CharacterData * ca = &gCharacterData[a - 1];
        assert(FindSupportTalk(a, b) == NULL);
        if (ca->pSupportData != NULL)
        {
            int j;
            for (j = 0; j < ca->pSupportData->supportCount; j++)
                assert(ca->pSupportData->characters[j] != b);
        }
    }
    printf("PASS: Test_ReservedAndCanonPolicyExclusions (10 reserved/forbidden pairs absent)\n");
}

static void Test_PairedEndingOverlayAndExclusionControls(void)
{
    const struct CharacterEndingEnt * ent;
    u16 dir;
    int e;

    /* 1. Positive + National-Ending Overlay across ALL 4 parallel national endings */
    for (dir = 1; dir <= 4; dir++)
    {
        u16 endingVal = 0;
        ResetHostFlags();
        memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
        SetupBlueUnit(0, GRADO_CHAR_AMELIA);
        SetupBlueUnit(1, GRADO_CHAR_DUESSEL);
        SetupBlueUnit(2, GRADO_CHAR_REIN);
        SetupBlueUnit(3, GRADO_CHAR_REVA);

        assert(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, dir) == GRADO_STATE_VALUE_VALID);
        assert(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endingVal) == GRADO_STATE_VALUE_VALID && endingVal == dir);

        /* B-rank only -> solo fallback */
        SetPairSupportLevel(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_B);
        assert(!GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[0]));
        ent = ResolveEndingForPid(GRADO_CHAR_AMELIA);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO && ent->textId == GRADO_MSG_END_SOLO_AMELIA);

        /* A-rank -> paired ending overlay applies cleanly on every national ending */
        SetPairSupportLevel(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_A);
        SetPairSupportLevel(&gUnitArrayBlue[2], &gUnitArrayBlue[3], SUPPORT_EXP_A);
        assert(GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[0]));
        ent = ResolveEndingForPid(GRADO_CHAR_AMELIA);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_PAIRED && ent->textId == GRADO_MSG_END_PAIR_SUP_001);
        ent = ResolveEndingForPid(GRADO_CHAR_REIN);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_PAIRED && ent->textId == GRADO_MSG_END_PAIR_SUP_033);
    }

    /* 2. Negative control: partner death (US_DEAD) disqualifies paired ending -> solo fallback */
    ResetHostFlags();
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    SetupBlueUnit(0, GRADO_CHAR_AMELIA);
    SetupBlueUnit(1, GRADO_CHAR_DUESSEL);
    SetPairSupportLevel(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_A);
    gUnitArrayBlue[1].state |= US_DEAD;
    assert(!GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[0]));
    ent = ResolveEndingForPid(GRADO_CHAR_AMELIA);
    assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO && ent->textId == GRADO_MSG_END_SOLO_AMELIA);

    /* 3. Negative control: 4-axis core retirement (GRADO_STATE_RETREAT_* without US_DEAD) */
    static const struct { u8 corePid; u8 partnerPid; enum GradoStateSymbol retreatSym; u16 soloPartnerMsg; } coreCases[4] = {
        { GRADO_CHAR_DUESSEL, GRADO_CHAR_AMELIA,  GRADO_STATE_RETREAT_DUESSEL, GRADO_MSG_END_SOLO_AMELIA },
        { GRADO_CHAR_NATASHA, GRADO_CHAR_ELNA,    GRADO_STATE_RETREAT_NATASHA, GRADO_MSG_END_SOLO_ELNA },
        { GRADO_CHAR_KNOLL,   GRADO_CHAR_VERA,    GRADO_STATE_RETREAT_KNOLL,   GRADO_MSG_END_SOLO_VERA },
        { GRADO_CHAR_CORMAG,  GRADO_CHAR_FALK,    GRADO_STATE_RETREAT_CORMAG,  GRADO_MSG_END_SOLO_FALK },
    };
    for (e = 0; e < 4; e++)
    {
        ResetHostFlags();
        memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
        SetupBlueUnit(0, coreCases[e].corePid);
        SetupBlueUnit(1, coreCases[e].partnerPid);
        SetPairSupportLevel(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_A);
        assert(GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[1]));
        assert(GradoState_WriteSymbol(coreCases[e].retreatSym, 10u, 1u) == GRADO_STATE_VALUE_VALID);
        assert(!GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[1]));
        ent = ResolveEndingForPid(coreCases[e].partnerPid);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO && ent->textId == coreCases[e].soloPartnerMsg);
    }

    printf("PASS: Test_PairedEndingOverlayAndExclusionControls (all 4 national endings + death + 4-axis core retirement)\n");
}

int main(void)
{
    Test_SupportGraphAndTalkList();
    Test_ReservedAndCanonPolicyExclusions();
    Test_PairedEndingOverlayAndExclusionControls();
    printf("ALL M7 NATIVE SUPPORT & PAIRED-ENDING TESTS PASSED!\n");
    return 0;
}
