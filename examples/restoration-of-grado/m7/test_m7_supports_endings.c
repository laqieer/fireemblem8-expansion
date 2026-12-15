#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "bm.h"
#include "bmreliance.h"
#include "bmtarget.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "ending_details.h"
#include "event.h"
#include "eventinfo.h"
#include "uiselecttarget.h"
#include "constants/characters.h"
#include "constants/msg.h"
#include "../include/grado_ending_rules.h"

/*
 * Native host test suite for Restoration of Grado M7 (#335 / TC-GRADO-M7-001):
 * compiles and executes REAL generated data_supports.c, REAL generated
 * data_characters.c, REAL src/bmreliance.c + src/bmreliance-data.c, REAL
 * src/bmtarget.c (MakeTargetListForSupport), REAL providers/data_event_trigger.c
 * (gSupportTalkList), REAL src/native_flags.c (src/eventinfo.c:
 * GetSupportTalkEntry, StartSupportTalk, flag storage), REAL grado_ending_rules.h
 * (production eligibility, title lookup, and LoadNextCharacterEnding selection),
 * and REAL Grado campaign_state.c!
 */

#include "grado_m7_generated_tables.inc"

struct PlaySt gPlaySt;
struct BmSt gBmSt;
struct Unit gUnitArrayBlue[62];
struct Unit * gActiveUnit = NULL;
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];

int GetUnitItemSlot(struct Unit * unit, int itemIndex)
{
    (void)unit;
    (void)itemIndex;
    return -1;
}

/* Host spy for StartSupportTalk -> CallMapSupportEvent / UpdateBestGlobalSupportValue */
static u16 sLastSupportSong = 0;
static u16 sLastSupportMsg = 0;
static int sSupportTalkDispatchCount = 0;
static int sLastBestPidA = 0;
static int sLastBestPidB = 0;
static int sLastBestRank = 0;

void CallMapSupportEvent(u16 musicIndex, u16 textIndex)
{
    sLastSupportSong = musicIndex;
    sLastSupportMsg = textIndex;
    sSupportTalkDispatchCount++;
}

bool UpdateBestGlobalSupportValue(int unitA, int unitB, int supportRank)
{
    sLastBestPidA = unitA;
    sLastBestPidB = unitB;
    sLastBestRank = supportRank;
    return true;
}

/* Host collector for real src/bmtarget.c:MakeTargetListForSupport */
struct HostTargetEnt {
    int x;
    int y;
    int uid;
    int tid;
};

static struct HostTargetEnt sTargets[16];
static int sTargetCount = 0;

void InitTargets(int xRoot, int yRoot)
{
    (void)xRoot;
    (void)yRoot;
    sTargetCount = 0;
}

void AddTarget(int x, int y, int uId, int tId)
{
    if (sTargetCount < 16)
    {
        sTargets[sTargetCount].x = x;
        sTargets[sTargetCount].y = y;
        sTargets[sTargetCount].uid = uId;
        sTargets[sTargetCount].tid = tId;
        sTargetCount++;
    }
}

static bool TargetListContainsUnit(int unitIndex)
{
    int i;
    for (i = 0; i < sTargetCount; i++)
    {
        if (sTargets[i].uid == unitIndex)
            return true;
    }
    return false;
}

char * GetStringFromIndex(int index)
{
    static char sBuf[64];
    switch (index)
    {
        case MSG_7D1: return "Died at";
        case MSG_022: return ".";
        case MSG_7D3: return "Wounded at";
        case MSG_7D4: return ",\x01""but remained until the end.";
        case GRADO_MSG_END_SOLO_DUESSEL_RETIRED: return "Wounds forced him from the front. Duessel retired.";
        case GRADO_MSG_END_SOLO_KNOLL_RETIRED:   return "Wounds forced him from the front. Knoll retired.";
        case GRADO_MSG_END_SOLO_CORMAG_RETIRED:  return "Wounds forced him from the front. Cormag retired.";
        case GRADO_MSG_END_SOLO_NATASHA_RETIRED: return "Wounds forced her from the front. Natasha retired.";
        case GRADO_MSG_END_SOLO_REIN_DEAD:       return "The smuggler who hoped to change never lived to see that day.";
        case GRADO_MSG_END_SOLO_LARACHEL_DEAD:   return "Rausten's holy princess left prayers yet unfulfilled.";
        default:
            snprintf(sBuf, sizeof(sBuf), "MSG#0x%04X", index);
            return sBuf;
    }
}

static struct EndingDefeatEnt CONST_DATA sGradoEndingDefeatLut[] = {
    GRADO_ENDING_DEFEAT_LUT_ENTRIES,
};

static char sHostDefeatedEndingBuf[256];

static int Host_GetPidDefeatType(int pid)
{
    return GradoEnding_GetPidDefeatType(sGradoEndingDefeatLut, pid);
}

/* Host mirror of providers/ending_details.c:GetPidDefeatedEndingString using real grado_ending_rules.h */
char * GetPidDefeatedEndingString(int pid)
{
    int type = Host_GetPidDefeatType(pid);

    sHostDefeatedEndingBuf[0] = '\0';
    if (type == DEFEAT_WOUNDED_REMAINED)
    {
        snprintf(
            sHostDefeatedEndingBuf,
            sizeof(sHostDefeatedEndingBuf),
            "%s\x01""Grado Border%s",
            GetStringFromIndex(MSG_7D3),
            GetStringFromIndex(MSG_7D4));
        return sHostDefeatedEndingBuf;
    }
    if (type == DEFEAT_DIED)
    {
        int epitaphId = GradoEnding_GetPermadeathEpitaphTextId(pid);
        if (epitaphId != 0)
        {
            snprintf(
                sHostDefeatedEndingBuf,
                sizeof(sHostDefeatedEndingBuf),
                "%s\x01""Grado Border%s\x01""%s",
                GetStringFromIndex(MSG_7D1),
                GetStringFromIndex(MSG_022),
                GetStringFromIndex(epitaphId));
        }
        else
        {
            snprintf(
                sHostDefeatedEndingBuf,
                sizeof(sHostDefeatedEndingBuf),
                "%s\x01""Grado Border%s",
                GetStringFromIndex(MSG_7D1),
                GetStringFromIndex(MSG_022));
        }
        return sHostDefeatedEndingBuf;
    }
    return NULL;
}

static void ResetHostWorld(void)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    ResetPermanentFlags();
    gPlaySt.chapterTurnNumber = 2;
    sLastSupportSong = 0;
    sLastSupportMsg = 0;
    sSupportTalkDispatchCount = 0;
    sLastBestPidA = 0;
    sLastBestPidB = 0;
    sLastBestRank = 0;
    sTargetCount = 0;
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

static struct Unit * SetupBlueUnitAt(int slot, int charId, s8 x, s8 y)
{
    struct Unit * u = &gUnitArrayBlue[slot];
    int i, count;

    memset(u, 0, sizeof(*u));
    u->pCharacterData = &gCharacterData[charId - 1];
    u->index = (s8)(slot + 1);
    u->xPos = x;
    u->yPos = y;
    count = GetUnitSupporterCount(u);
    for (i = 0; i < count; i++)
    {
        int initExp = GetUnitSupporterInitialExp(u, i);
        assert(initExp >= 0);
        u->supports[i] = (u8)initExp;
    }
    return u;
}

static void SetPairSupportExp(struct Unit * a, struct Unit * b, u8 exp)
{
    int ia = GetUnitSupporterNum(a, b->pCharacterData->number);
    int ib = GetUnitSupporterNum(b, a->pCharacterData->number);
    assert(ia >= 0 && ib >= 0);
    a->supports[ia] = exp;
    b->supports[ib] = exp;
}

static struct CharacterEndingEnt CONST_DATA sCharacterEndings[] = {
#define GRADO_EMIT_CHARACTER_ENDINGS
#include "../providers/grado_support_tables.inc"
#undef GRADO_EMIT_CHARACTER_ENDINGS
    { CHARACTER_ENDING_NONE, CHARACTER_NONE, CHARACTER_NONE, 0 },
};

static struct EndingTitleEnt CONST_DATA sGradoEndingTitleLut[] = {
    GRADO_ENDING_TITLE_LUT_ENTRIES,
};

static int Host_GetPidTitleTextId(int pid)
{
    return GradoEnding_GetPidTitleTextId(sGradoEndingTitleLut, pid);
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
    const struct SupportTalkEnt * talkList = GetSupportTalkList();

    assert(talkList == gSupportTalkList);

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
                struct SupportTalkEnt * talkAB;
                struct SupportTalkEnt * talkBA;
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

                /* Real src/eventinfo.c:GetSupportTalkEntry against real providers/data_event_trigger.c */
                talkAB = GetSupportTalkEntry((u16)i, (u16)partner);
                talkBA = GetSupportTalkEntry((u16)partner, (u16)i);
                assert(talkAB != NULL && talkAB == talkBA);
                assert(talkAB->msgSupports[0] != 0);
                assert(talkAB->msgSupports[1] != 0);
                assert(talkAB->msgSupports[2] != 0);
                assert(talkAB->msgSupports[0] != talkAB->msgSupports[1]);
                assert(talkAB->msgSupports[1] != talkAB->msgSupports[2]);
            }
        }
        else
        {
            assert(cd->pSupportData == NULL);
        }
    }
    assert(edgeCount == 88);

    for (i = 0; gSupportTalkList[i].unitA != 0xFFFF; i++)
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
    printf("PASS: Test_SupportGraphAndTalkList (26 owners, 44 reciprocal pairs, 132 C/B/A convs via real GetSupportTalkEntry, 44 paired + 26 solo endings, 0 stale links)\n");
}

static void Test_All44ChainsProductionProgression(void)
{
    static const int expectedThresholds[3] = { SUPPORT_EXP_C - 1, SUPPORT_EXP_B - 1, SUPPORT_EXP_A - 1 };
    static const int expectedLevels[3] = { SUPPORT_LEVEL_C, SUPPORT_LEVEL_B, SUPPORT_LEVEL_A };
    int idx;
    int chainsVerified = 0;
    int convsDispatched = 0;

    for (idx = 0; gSupportTalkList[idx].unitA != 0xFFFF; idx++)
    {
        const struct SupportTalkEnt * expectedEnt = &gSupportTalkList[idx];
        u8 pidA = (u8)expectedEnt->unitA;
        u8 pidB = (u8)expectedEnt->unitB;
        struct Unit * unitA;
        struct Unit * unitB;
        struct SupportTalkEnt * resolvedAB;
        struct SupportTalkEnt * resolvedBA;
        struct SupportBonuses bonuses;
        int ia, ib, rankIdx;

        ResetHostWorld();
        unitA = SetupBlueUnitAt(0, pidA, 4, 5);
        unitB = SetupBlueUnitAt(1, pidB, 5, 5);

        assert(GetUnitSupporterCount(unitA) == ((pidA == CHARACTER_AMELIA || pidA == CHARACTER_DUESSEL
            || pidA == CHARACTER_KNOLL || pidA == CHARACTER_CORMAG || pidA == CHARACTER_NATASHA) ? 5 : 3));
        assert(GetUnitSupporterCount(unitB) == ((pidB == CHARACTER_AMELIA || pidB == CHARACTER_DUESSEL
            || pidB == CHARACTER_KNOLL || pidB == CHARACTER_CORMAG || pidB == CHARACTER_NATASHA) ? 5 : 3));

        ia = GetUnitSupporterNum(unitA, pidB);
        ib = GetUnitSupporterNum(unitB, pidA);
        assert(ia >= 0 && ib >= 0);
        assert(GetUnitSupporterCharacter(unitA, ia) == pidB);
        assert(GetUnitSupporterCharacter(unitB, ib) == pidA);
        assert(GetUnitSupporterUnit(unitA, ia) == unitB);
        assert(GetUnitSupporterUnit(unitB, ib) == unitA);
        assert(GetUnitSupportLevel(unitA, ia) == SUPPORT_LEVEL_NONE);
        assert(GetUnitSupportLevel(unitB, ib) == SUPPORT_LEVEL_NONE);
        assert(GetUnitTotalSupportLevel(unitA) == 0);
        assert(GetUnitTotalSupportLevel(unitB) == 0);
        assert(!HaveCharactersMaxSupport(pidA, pidB));

        resolvedAB = GetSupportTalkEntry(pidA, pidB);
        resolvedBA = GetSupportTalkEntry(pidB, pidA);
        assert(resolvedAB == expectedEnt && resolvedBA == expectedEnt);

        /* Advance NONE -> C -> B -> A using real production bmreliance + bmtarget + eventinfo! */
        for (rankIdx = 0; rankIdx < 3; rankIdx++)
        {
            int cap = expectedThresholds[rankIdx];
            int steps = 0;
            int prevGain = gPlaySt.chapterTotalSupportGain;

            /* Simulate new chapter reset of per-chapter supportBits (src/bmio.c:1353). */
            unitA->supportBits = 0;
            unitB->supportBits = 0;

            assert(!CanUnitSupportNow(unitA, ia));
            assert(!CanUnitSupportNow(unitB, ib));

            while (unitA->supports[ia] < cap && steps < 40)
            {
                UnitGainSupportExp(unitA, ia);
                UnitGainSupportExp(unitB, ib);
                steps++;
            }
            assert(unitA->supports[ia] == cap);
            assert(unitB->supports[ib] == cap);
            assert(gPlaySt.chapterTotalSupportGain > prevGain);
            assert(CanUnitSupportNow(unitA, ia) == TRUE);
            assert(CanUnitSupportNow(unitB, ib) == TRUE);

            MakeTargetListForSupport(unitA);
            assert(TargetListContainsUnit(unitB->index));

            UnitGainSupportLevel(unitA, ia);
            UnitGainSupportLevel(unitB, ib);

            assert(GetUnitSupportLevel(unitA, ia) == expectedLevels[rankIdx]);
            assert(GetUnitSupportLevel(unitB, ib) == expectedLevels[rankIdx]);
            assert(GetUnitTotalSupportLevel(unitA) == expectedLevels[rankIdx]);
            assert(GetUnitTotalSupportLevel(unitB) == expectedLevels[rankIdx]);

            sLastSupportMsg = 0;
            StartSupportTalk(pidA, pidB, expectedLevels[rankIdx]);
            assert(sLastSupportMsg == expectedEnt->msgSupports[rankIdx]);
            assert(sLastSupportMsg != 0);
            assert(sLastBestPidA == pidA && sLastBestPidB == pidB && sLastBestRank == expectedLevels[rankIdx]);
            convsDispatched++;
        }

        assert(HaveCharactersMaxSupport(pidA, pidB) == TRUE);
        assert(unitA->supports[ia] == SUPPORT_EXP_A);
        assert(unitB->supports[ib] == SUPPORT_EXP_A);
        unitA->supportBits = 0;
        unitB->supportBits = 0;
        assert(CanUnitSupportNow(unitA, ia) == FALSE);
        assert(CanUnitSupportNow(unitB, ib) == FALSE);

        /* Verify real affinity bonus computation runs cleanly on A-ranked pair. */
        (void)GetUnitSupportBonuses(unitA, &bonuses);

        /* Verify real InitUnitsupports (called by UnitKill) clears both sides to 0. */
        InitUnitsupports(unitB);
        assert(unitA->supports[ia] == 0 && unitB->supports[ib] == 0);
        assert(GetUnitSupportLevel(unitA, ia) == SUPPORT_LEVEL_NONE);
        assert(GetUnitSupportLevel(unitB, ib) == SUPPORT_LEVEL_NONE);
        chainsVerified++;
    }

    assert(chainsVerified == 44);
    assert(convsDispatched == 132);
    printf("PASS: Test_All44ChainsProductionProgression (44 chains x C/B/A = 132 real bmreliance + GetSupportTalkEntry + StartSupportTalk dispatches + InitUnitsupports)\n");
}

static void Test_SupportThresholdAndGuardNegativeControls(void)
{
    struct Unit * amelia;
    struct Unit * duessel;
    struct Unit * cormag;
    struct Unit * natasha;
    int idxAD, idxDA, idxAC, idxCA, idxAN, idxNA;
    int beforeExp;

    /* 1. Exact threshold negative controls: 79/80 (C), 159/160 (B), 239/240 (A), 241 (capped) */
    ResetHostWorld();
    amelia = SetupBlueUnitAt(0, GRADO_CHAR_AMELIA, 2, 2);
    duessel = SetupBlueUnitAt(1, GRADO_CHAR_DUESSEL, 3, 2);
    idxAD = GetUnitSupporterNum(amelia, GRADO_CHAR_DUESSEL);
    idxDA = GetUnitSupporterNum(duessel, GRADO_CHAR_AMELIA);
    assert(idxAD >= 0 && idxDA >= 0);

    SetPairSupportExp(amelia, duessel, 79);
    assert(GetUnitSupportLevel(amelia, idxAD) == SUPPORT_LEVEL_NONE);
    assert(CanUnitSupportNow(amelia, idxAD) == FALSE);
    MakeTargetListForSupport(amelia);
    assert(!TargetListContainsUnit(duessel->index));

    SetPairSupportExp(amelia, duessel, 80);
    assert(GetUnitSupportLevel(amelia, idxAD) == SUPPORT_LEVEL_NONE);
    assert(CanUnitSupportNow(amelia, idxAD) == TRUE);
    UnitGainSupportLevel(amelia, idxAD);
    UnitGainSupportLevel(duessel, idxDA);
    assert(amelia->supports[idxAD] == 81 && GetUnitSupportLevel(amelia, idxAD) == SUPPORT_LEVEL_C);

    /* 2. Chapter-limit negative control: same-chapter second rank blocked by supportBits! */
    while (amelia->supports[idxAD] < 160)
    {
        UnitGainSupportExp(amelia, idxAD);
        UnitGainSupportExp(duessel, idxDA);
    }
    assert(amelia->supports[idxAD] == 160 && duessel->supports[idxDA] == 160);
    assert(CanUnitSupportNow(amelia, idxAD) == FALSE);
    assert(CanUnitSupportNow(duessel, idxDA) == FALSE);
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);

    /* New chapter resets supportBits -> threshold 159 blocked, 160 unlocked for B */
    amelia->supportBits = 0;
    duessel->supportBits = 0;
    SetPairSupportExp(amelia, duessel, 159);
    assert(GetUnitSupportLevel(amelia, idxAD) == SUPPORT_LEVEL_C);
    assert(CanUnitSupportNow(amelia, idxAD) == FALSE);
    SetPairSupportExp(amelia, duessel, 160);
    assert(CanUnitSupportNow(amelia, idxAD) == TRUE);

    /* Chapter-state guards: PLAY_FLAG_EXTRA_MAP and PLAY_FLAG_TUTORIAL block CanUnitSupportNow */
    gPlaySt.chapterStateBits = PLAY_FLAG_EXTRA_MAP;
    assert(CanUnitSupportNow(amelia, idxAD) == FALSE);
    gPlaySt.chapterStateBits = PLAY_FLAG_TUTORIAL;
    assert(CanUnitSupportNow(amelia, idxAD) == FALSE);
    gPlaySt.chapterStateBits = 0;
    assert(CanUnitSupportNow(amelia, idxAD) == TRUE);

    UnitGainSupportLevel(amelia, idxAD);
    UnitGainSupportLevel(duessel, idxDA);
    assert(amelia->supports[idxAD] == 161 && GetUnitSupportLevel(amelia, idxAD) == SUPPORT_LEVEL_B);

    /* Next chapter: threshold 239 blocked, 240 unlocked for A, 241 capped */
    amelia->supportBits = 0;
    duessel->supportBits = 0;
    SetPairSupportExp(amelia, duessel, 239);
    assert(GetUnitSupportLevel(amelia, idxAD) == SUPPORT_LEVEL_B);
    assert(CanUnitSupportNow(amelia, idxAD) == FALSE);
    SetPairSupportExp(amelia, duessel, 240);
    assert(CanUnitSupportNow(amelia, idxAD) == TRUE);
    UnitGainSupportLevel(amelia, idxAD);
    UnitGainSupportLevel(duessel, idxDA);
    assert(amelia->supports[idxAD] == 241 && GetUnitSupportLevel(amelia, idxAD) == SUPPORT_LEVEL_A);
    amelia->supportBits = 0;
    duessel->supportBits = 0;
    assert(CanUnitSupportNow(amelia, idxAD) == FALSE);

    /* 3. Total-support-limit negative control (MAX_SIMULTANEOUS_SUPPORT_COUNT == 5):
     *    Amelia has A with Duessel (3) + B with Cormag (2) = 5 total ranks -> cannot gain 6th with Natasha! */
    cormag = SetupBlueUnitAt(2, GRADO_CHAR_CORMAG, 2, 3);
    natasha = SetupBlueUnitAt(3, GRADO_CHAR_NATASHA, 1, 2);
    idxAC = GetUnitSupporterNum(amelia, GRADO_CHAR_CORMAG);
    idxCA = GetUnitSupporterNum(cormag, GRADO_CHAR_AMELIA);
    idxAN = GetUnitSupporterNum(amelia, GRADO_CHAR_NATASHA);
    idxNA = GetUnitSupporterNum(natasha, GRADO_CHAR_AMELIA);
    assert(idxAC >= 0 && idxCA >= 0 && idxAN >= 0 && idxNA >= 0);

    SetPairSupportExp(amelia, cormag, SUPPORT_EXP_B);
    assert(GetUnitTotalSupportLevel(amelia) == MAX_SIMULTANEOUS_SUPPORT_COUNT);
    SetPairSupportExp(amelia, natasha, 80);
    assert(CanUnitSupportNow(amelia, idxAN) == FALSE);
    assert(CanUnitSupportNow(natasha, idxNA) == FALSE);
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);

    /* ProcessTurnSupportExp must also refuse EXP gain when unit is already at 5 total ranks */
    SetPairSupportExp(amelia, natasha, 20);
    gPlaySt.chapterTurnNumber = 2;
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAN] == 20 && natasha->supports[idxNA] == 20);

    /* 4. ProcessTurnSupportExp turn-1, distance, extra-map, and availability negative controls */
    ResetHostWorld();
    amelia = SetupBlueUnitAt(0, GRADO_CHAR_AMELIA, 5, 5);
    duessel = SetupBlueUnitAt(1, GRADO_CHAR_DUESSEL, 6, 5);
    idxAD = GetUnitSupporterNum(amelia, GRADO_CHAR_DUESSEL);
    idxDA = GetUnitSupporterNum(duessel, GRADO_CHAR_AMELIA);

    /* Turn 1 grants 0 EXP */
    beforeExp = amelia->supports[idxAD];
    gPlaySt.chapterTurnNumber = 1;
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAD] == beforeExp);

    /* Extra map grants 0 EXP */
    gPlaySt.chapterTurnNumber = 2;
    gPlaySt.chapterStateBits = PLAY_FLAG_EXTRA_MAP;
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAD] == beforeExp);
    gPlaySt.chapterStateBits = 0;

    /* Distance > 1 grants 0 EXP */
    duessel->xPos = 7;
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAD] == beforeExp);

    /* Adjacent on turn >= 2 grants exact configured supportExpGrowth */
    duessel->xPos = 6;
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAD] == beforeExp + amelia->pCharacterData->pSupportData->supportExpGrowth[idxAD]);
    assert(duessel->supports[idxDA] == beforeExp + duessel->pCharacterData->pSupportData->supportExpGrowth[idxDA]);

    /* 5. Availability negative controls: dead, undeployed, rescued, sleep/berserk, and missing partner */
    SetPairSupportExp(amelia, duessel, 80);
    MakeTargetListForSupport(amelia);
    assert(TargetListContainsUnit(duessel->index));

    /* Dead partner */
    duessel->state = US_DEAD;
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);
    SetPairSupportExp(amelia, duessel, 20);
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAD] == 20);
    InitUnitsupports(duessel);
    assert(amelia->supports[idxAD] == 0 && duessel->supports[idxDA] == 0);

    /* Undeployed partner */
    SetPairSupportExp(amelia, duessel, 80);
    duessel->state = US_NOT_DEPLOYED;
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);
    SetPairSupportExp(amelia, duessel, 20);
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAD] == 20);

    /* Rescued / sleeping / berserk partner */
    SetPairSupportExp(amelia, duessel, 80);
    duessel->state = US_RESCUED;
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);
    duessel->state = 0;
    duessel->statusIndex = UNIT_STATUS_SLEEP;
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);
    duessel->statusIndex = UNIT_STATUS_BERSERK;
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);
    duessel->statusIndex = 0;

    /* Missing partner (removed from gUnitArrayBlue -> GetUnitSupporterUnit == NULL) */
    memset(duessel, 0, sizeof(*duessel));
    assert(GetUnitSupporterUnit(amelia, idxAD) == NULL);
    amelia->supports[idxAD] = 80;
    MakeTargetListForSupport(amelia);
    assert(sTargetCount == 0);
    amelia->supports[idxAD] = 20;
    ProcessTurnSupportExp();
    assert(amelia->supports[idxAD] == 20);

    printf("PASS: Test_SupportThresholdAndGuardNegativeControls (79/80, 159/160, 239/240, same-chapter cap, MAX_SIMULTANEOUS_SUPPORT_COUNT=5, dead/undeployed/missing partner)\n");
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
        assert(GetSupportTalkEntry(a, b) == NULL);
        assert(GetSupportTalkEntry(b, a) == NULL);
        if (ca->pSupportData != NULL)
        {
            int j;
            for (j = 0; j < ca->pSupportData->supportCount; j++)
                assert(ca->pSupportData->characters[j] != b);
        }
    }
    printf("PASS: Test_ReservedAndCanonPolicyExclusions (10 reserved/forbidden pairs absent)\n");
}

static void Test_EndingTitleLookupAll26Playable(void)
{
    static const struct { u8 pid; int expectedTitle; int stockSlotTitle; } expected26[26] = {
        /* Core 5 */
        { GRADO_CHAR_AMELIA,  GRADO_MSG_UI_NAME_CHAR_AMELIA,  MSG_7F7 },
        { GRADO_CHAR_DUESSEL, GRADO_MSG_UI_NAME_CHAR_DUESSEL, MSG_80B },
        { GRADO_CHAR_KNOLL,   GRADO_MSG_UI_NAME_CHAR_KNOLL,   MSG_80F },
        { GRADO_CHAR_CORMAG,  GRADO_MSG_UI_NAME_CHAR_CORMAG,  MSG_7EF },
        { GRADO_CHAR_NATASHA, GRADO_MSG_UI_NAME_CHAR_NATASHA, MSG_7ED },
        /* Repurposed original 8 (MUST NOT return stock-slot titles!) */
        { GRADO_CHAR_ODO,     GRADO_MSG_UI_NAME_CHAR_ODO,     MSG_7D9 },
        { GRADO_CHAR_REVA,    GRADO_MSG_UI_NAME_CHAR_REVA,    MSG_7E1 },
        { GRADO_CHAR_REIN,    GRADO_MSG_UI_NAME_CHAR_REIN,    MSG_7E9 },
        { GRADO_CHAR_ELNA,    GRADO_MSG_UI_NAME_CHAR_ELNA,    MSG_7DD },
        { GRADO_CHAR_FALK,    GRADO_MSG_UI_NAME_CHAR_FALK,    MSG_7F5 },
        { GRADO_CHAR_PERRIN,  GRADO_MSG_UI_NAME_CHAR_PERRIN,  MSG_7F3 },
        { GRADO_CHAR_VERA,    GRADO_MSG_UI_NAME_CHAR_VERA,    MSG_813 },
        { GRADO_CHAR_HALRIC,  GRADO_MSG_UI_NAME_CHAR_HALRIC,  MSG_7E7 },
        /* Returning 13 */
        { CHARACTER_GERIK,    MSG_7FB, 0 },
        { CHARACTER_TETHYS,   MSG_7FD, 0 },
        { CHARACTER_MARISA,   MSG_7FF, 0 },
        { CHARACTER_VANESSA,  MSG_7DF, 0 },
        { CHARACTER_FRANZ,    MSG_7DB, 0 },
        { CHARACTER_NEIMI,    MSG_7E3, 0 },
        { CHARACTER_COLM,     MSG_7E5, 0 },
        { CHARACTER_SALEH,    MSG_801, 0 },
        { CHARACTER_EWAN,     MSG_803, 0 },
        { CHARACTER_ARTUR,    MSG_7F9, 0 },
        { CHARACTER_LARACHEL, MSG_805, 0 },
        { CHARACTER_DOZLA,    MSG_807, 0 },
        { CHARACTER_TANA,     MSG_815, 0 },
    };
    size_t i;

    assert(Host_GetPidTitleTextId(GRADO_CHAR_ODO) == GRADO_MSG_UI_NAME_CHAR_ODO);
    assert(Host_GetPidTitleTextId(GRADO_CHAR_ODO) != MSG_7D9);

    for (i = 0; i < 26; i++)
    {
        int got = Host_GetPidTitleTextId(expected26[i].pid);
        assert(got == expected26[i].expectedTitle);
        assert(got != 0);
        if (expected26[i].stockSlotTitle != 0)
            assert(got != expected26[i].stockSlotTitle);
    }

    assert(Host_GetPidTitleTextId(CHARACTER_EIRIKA) == 0);
    assert(Host_GetPidTitleTextId(CHARACTER_SETH) == 0);
    assert(Host_GetPidTitleTextId(CHARACTER_NONE) == 0);
    printf("PASS: Test_EndingTitleLookupAll26Playable (all 26 playable titles resolve to Grado LUT; Odo + 7 repurposed slots never fall back to stock titles)\n");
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
        ResetHostWorld();
        SetupBlueUnitAt(0, GRADO_CHAR_AMELIA, 1, 1);
        SetupBlueUnitAt(1, GRADO_CHAR_DUESSEL, 2, 1);
        SetupBlueUnitAt(2, GRADO_CHAR_REIN, 3, 1);
        SetupBlueUnitAt(3, GRADO_CHAR_REVA, 4, 1);

        assert(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, dir) == GRADO_STATE_VALUE_VALID);
        assert(GradoState_ReadSymbol(GRADO_FLAG_FINAL_ENDING, GRADO_CHAPTER_CHFINAL, &endingVal) == GRADO_STATE_VALUE_VALID && endingVal == dir);

        /* B-rank only -> solo fallback */
        SetPairSupportExp(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_B);
        assert(!GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[0]));
        ent = ResolveEndingForPid(GRADO_CHAR_AMELIA);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO && ent->textId == GRADO_MSG_END_SOLO_AMELIA);

        /* A-rank -> paired ending overlay applies cleanly on every national ending */
        SetPairSupportExp(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_A);
        SetPairSupportExp(&gUnitArrayBlue[2], &gUnitArrayBlue[3], SUPPORT_EXP_A);
        assert(GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[0]));
        ent = ResolveEndingForPid(GRADO_CHAR_AMELIA);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_PAIRED && ent->textId == GRADO_MSG_END_PAIR_SUP_001);
        ent = ResolveEndingForPid(GRADO_CHAR_REIN);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_PAIRED && ent->textId == GRADO_MSG_END_PAIR_SUP_033);
    }

    /* 2. Negative control: partner death (US_DEAD) disqualifies paired ending -> solo fallback */
    ResetHostWorld();
    SetupBlueUnitAt(0, GRADO_CHAR_AMELIA, 1, 1);
    SetupBlueUnitAt(1, GRADO_CHAR_DUESSEL, 2, 1);
    SetPairSupportExp(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_A);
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
        ResetHostWorld();
        SetupBlueUnitAt(0, coreCases[e].corePid, 1, 1);
        SetupBlueUnitAt(1, coreCases[e].partnerPid, 2, 1);
        SetPairSupportExp(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_A);
        assert(GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[1]));
        assert(GradoState_WriteSymbol(coreCases[e].retreatSym, 10u, 1u) == GRADO_STATE_VALUE_VALID);
        assert(!GradoEnding_DoesUnitHavePairedEnding(sCharacterEndings, &gUnitArrayBlue[1]));
        ent = ResolveEndingForPid(coreCases[e].partnerPid);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO && ent->textId == coreCases[e].soloPartnerMsg);
    }

    printf("PASS: Test_PairedEndingOverlayAndExclusionControls (all 4 national endings + death + 4-axis core retirement)\n");
}

static void Test_DefeatClassificationAndDisplayedText(void)
{
    static const struct {
        u8 pid;
        enum GradoStateSymbol retreatSym;
        int retiredMsgId;
        int activeMsgId;
    } coreRetreaters[4] = {
        { GRADO_CHAR_DUESSEL, GRADO_STATE_RETREAT_DUESSEL, GRADO_MSG_END_SOLO_DUESSEL_RETIRED, GRADO_MSG_END_SOLO_DUESSEL },
        { GRADO_CHAR_NATASHA, GRADO_STATE_RETREAT_NATASHA, GRADO_MSG_END_SOLO_NATASHA_RETIRED, GRADO_MSG_END_SOLO_NATASHA },
        { GRADO_CHAR_KNOLL,   GRADO_STATE_RETREAT_KNOLL,   GRADO_MSG_END_SOLO_KNOLL_RETIRED,   GRADO_MSG_END_SOLO_KNOLL },
        { GRADO_CHAR_CORMAG,  GRADO_STATE_RETREAT_CORMAG,  GRADO_MSG_END_SOLO_CORMAG_RETIRED,  GRADO_MSG_END_SOLO_CORMAG },
    };
    size_t i;

    /* 1. Defeat LUT classification for all 26 playable characters:
     *    - Core 4 (Duessel, Natasha, Knoll, Cormag) -> DEFEAT_WOUNDED_REMAINED
     *    - All other 22 (specifically including Rein/CHARACTER_INNES & L'Arachel/CHARACTER_LARACHEL!) -> DEFEAT_DIED */
    assert(Host_GetPidDefeatType(GRADO_CHAR_REIN) == DEFEAT_DIED);
    assert(Host_GetPidDefeatType(CHARACTER_INNES) == DEFEAT_DIED);
    assert(Host_GetPidDefeatType(CHARACTER_LARACHEL) == DEFEAT_DIED);
    for (i = 0; i < 26; i++)
    {
        u8 pid = sPlayable26[i];
        int expectedType = GradoEnding_IsCoreRetreaterPid(pid)
            ? DEFEAT_WOUNDED_REMAINED
            : DEFEAT_DIED;
        assert(Host_GetPidDefeatType(pid) == expectedType);
    }

    /* 2. Actual displayed ending text for all 4 retired core characters across all 3 retirement modes:
     *    (a) GRADO_STATE_RETREAT_* set only, (b) US_DEAD set only, (c) BOTH set! */
    for (i = 0; i < 4; i++)
    {
        int mode;
        const char * directDefeat;

        /* Direct GetPidDefeatedEndingString returns wounded-survivor text, NEVER death text! */
        directDefeat = GetPidDefeatedEndingString(coreRetreaters[i].pid);
        assert(directDefeat != NULL);
        assert(strstr(directDefeat, "Wounded at") != NULL);
        assert(strstr(directDefeat, "Died at") == NULL);

        for (mode = 0; mode < 3; mode++)
        {
            const struct CharacterEndingEnt * ent;
            struct Unit * u;
            const char * displayed;

            ResetHostWorld();
            u = SetupBlueUnitAt(0, coreRetreaters[i].pid, 1, 1);
            if (mode == 0 || mode == 2)
            {
                assert(GradoState_WriteSymbol(coreRetreaters[i].retreatSym, 10u, 1u) == GRADO_STATE_VALUE_VALID);
            }
            if (mode == 1 || mode == 2)
            {
                u->state |= US_DEAD;
            }
            /* Even under DIRECTION=FOREIGN (for Natasha), retirement takes precedence! */
            assert(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, GRADO_DIR_FOREIGN) == GRADO_STATE_VALUE_VALID);

            ent = ResolveEndingForPid(coreRetreaters[i].pid);
            assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO);
            assert(GradoEnding_ResolveEndingTextId(ent, u, NULL) == coreRetreaters[i].retiredMsgId);
            assert(GradoEnding_ResolveEndingTextId(ent, u, NULL) != coreRetreaters[i].activeMsgId);

            displayed = GradoEnding_ResolveDisplayedText(ent, u, NULL);
            assert(displayed != NULL);
            assert(strstr(displayed, "Wounds forced") != NULL);
            assert(strstr(displayed, "Died at") == NULL);
        }
    }

    /* 3. Actual displayed ending text for permanently dead Rein (CHARACTER_INNES),
     *    L'Arachel (CHARACTER_LARACHEL), and all other 19 non-core playable characters! */
    for (i = 0; i < 26; i++)
    {
        u8 pid = sPlayable26[i];
        const struct CharacterEndingEnt * ent;
        struct Unit * u;
        const char * displayed;
        int epitaphId;

        if (pid == GRADO_CHAR_AMELIA || GradoEnding_IsCoreRetreaterPid(pid))
            continue;

        ResetHostWorld();
        u = SetupBlueUnitAt(0, pid, 1, 1);
        u->state |= US_DEAD;

        ent = ResolveEndingForPid(pid);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO);

        epitaphId = GradoEnding_GetPermadeathEpitaphTextId(pid);
        assert(epitaphId != 0);

        displayed = GradoEnding_ResolveDisplayedText(ent, u, NULL);
        assert(displayed != NULL);
        assert(strstr(displayed, "Died at") != NULL);
        assert(strstr(displayed, "Wounded at") == NULL);
        assert(strstr(displayed, "remained until the end") == NULL);
        if (pid == GRADO_CHAR_REIN)
            assert(strstr(displayed, "smuggler who hoped to change") != NULL);
        if (pid == CHARACTER_LARACHEL)
            assert(strstr(displayed, "holy princess left prayers") != NULL);
    }

    printf("PASS: Test_DefeatClassificationAndDisplayedText (4 core retreaters get wounded-retired text; Rein, L'Arachel, and all 19 other non-core US_DEAD units get permanent-death text + epitaph)\n");
}

static void Test_StateDependentEndingPredicatesAllDirectionsAndFlags(void)
{
    struct Unit * uA;
    struct Unit * uB;
    const struct CharacterEndingEnt * ent;

    /* 1. Amelia: FLAG-CH18X-OPEN positive & negative control */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_AMELIA, 1, 1);
    ent = ResolveEndingForPid(GRADO_CHAR_AMELIA);
    assert(GradoEnding_ResolveEndingTextId(ent, uA, NULL) == GRADO_MSG_END_SOLO_AMELIA);
    assert(GradoState_WriteSymbol(GRADO_FLAG_CH18X_OPEN, GRADO_CHAPTER_CH18X, 1u) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ent, uA, NULL) == GRADO_MSG_END_SOLO_AMELIA_CH18X);

    /* 2. All 4 National Directions (CENTRAL=1, AUTONOMY=2, FOREIGN=3, RECKONING=4)
     *    verified across Odo, Perrin, Natasha, Vanessa, Tana, and Pair SUP-019! */
    /* CENTRAL (1) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_ODO, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_PERRIN, 2, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, GRADO_DIR_CENTRAL) == GRADO_STATE_VALUE_VALID);
    ent = ResolveEndingForPid(GRADO_CHAR_ODO);
    assert(GradoEnding_ResolveEndingTextId(ent, uA, NULL) == GRADO_MSG_END_SOLO_ODO_CENTRAL);
    ent = ResolveEndingForPid(GRADO_CHAR_PERRIN);
    assert(GradoEnding_ResolveEndingTextId(ent, uB, NULL) == GRADO_MSG_END_SOLO_PERRIN_CENTRAL);

    /* AUTONOMY (2) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_ODO, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_PERRIN, 2, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, GRADO_DIR_AUTONOMY) == GRADO_STATE_VALUE_VALID);
    ent = ResolveEndingForPid(GRADO_CHAR_ODO);
    assert(GradoEnding_ResolveEndingTextId(ent, uA, NULL) == GRADO_MSG_END_SOLO_ODO);
    ent = ResolveEndingForPid(GRADO_CHAR_PERRIN);
    assert(GradoEnding_ResolveEndingTextId(ent, uB, NULL) == GRADO_MSG_END_SOLO_PERRIN_AUTONOMY);

    /* FOREIGN (3) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_NATASHA, 1, 1);
    uB = SetupBlueUnitAt(1, CHARACTER_VANESSA, 2, 1);
    SetupBlueUnitAt(2, CHARACTER_TANA, 3, 1);
    SetupBlueUnitAt(3, GRADO_CHAR_CORMAG, 4, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, GRADO_DIR_FOREIGN) == GRADO_STATE_VALUE_VALID);
    ent = ResolveEndingForPid(GRADO_CHAR_NATASHA);
    assert(GradoEnding_ResolveEndingTextId(ent, uA, NULL) == GRADO_MSG_END_SOLO_NATASHA_FOREIGN);
    ent = ResolveEndingForPid(CHARACTER_VANESSA);
    assert(GradoEnding_ResolveEndingTextId(ent, uB, NULL) == GRADO_MSG_END_SOLO_VANESSA_FOREIGN);
    ent = ResolveEndingForPid(CHARACTER_TANA);
    assert(GradoEnding_ResolveEndingTextId(ent, &gUnitArrayBlue[2], NULL) == GRADO_MSG_END_SOLO_TANA_FOREIGN);
    /* Paired SUP-019 (Cormag x Tana) with FOREIGN vs non-FOREIGN */
    SetPairSupportExp(&gUnitArrayBlue[3], &gUnitArrayBlue[2], SUPPORT_EXP_A);
    ent = ResolveEndingForPid(GRADO_CHAR_CORMAG);
    assert(ent != NULL && ent->type == CHARACTER_ENDING_PAIRED);
    assert(GradoEnding_ResolveEndingTextId(ent, &gUnitArrayBlue[3], &gUnitArrayBlue[2]) == GRADO_MSG_END_PAIR_SUP_019_FOREIGN);

    /* RECKONING (4) — positive for Odo, negative control for Perrin/Natasha/Vanessa/Tana/SUP-019 */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_ODO, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_PERRIN, 2, 1);
    SetupBlueUnitAt(2, GRADO_CHAR_NATASHA, 3, 1);
    SetupBlueUnitAt(3, CHARACTER_VANESSA, 4, 1);
    SetupBlueUnitAt(4, CHARACTER_TANA, 5, 1);
    SetupBlueUnitAt(5, GRADO_CHAR_CORMAG, 6, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_DIRECTION, GRADO_CHAPTER_CHFINAL, GRADO_DIR_RECKONING) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_ODO), uA, NULL) == GRADO_MSG_END_SOLO_ODO_RECKONING);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_PERRIN), uB, NULL) == GRADO_MSG_END_SOLO_PERRIN);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_NATASHA), &gUnitArrayBlue[2], NULL) == GRADO_MSG_END_SOLO_NATASHA);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_VANESSA), &gUnitArrayBlue[3], NULL) == GRADO_MSG_END_SOLO_VANESSA);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_TANA), &gUnitArrayBlue[4], NULL) == GRADO_MSG_END_SOLO_TANA);
    SetPairSupportExp(&gUnitArrayBlue[5], &gUnitArrayBlue[4], SUPPORT_EXP_A);
    ent = ResolveEndingForPid(GRADO_CHAR_CORMAG);
    assert(ent != NULL && ent->type == CHARACTER_ENDING_PAIRED);
    assert(GradoEnding_ResolveEndingTextId(ent, &gUnitArrayBlue[5], &gUnitArrayBlue[4]) == GRADO_MSG_END_PAIR_SUP_019);

    /* 3. Prior state flags: STATE-VILLAGE (Reva solo + SUP-010 Amelia x Reva) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_AMELIA, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_REVA, 2, 1);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_REVA), uB, NULL) == GRADO_MSG_END_SOLO_REVA);
    assert(GradoState_WriteSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, GRADO_VILLAGE_SELF) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_REVA), uB, NULL) == GRADO_MSG_END_SOLO_REVA_SELF);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_AMELIA), uA, uB) == GRADO_MSG_END_PAIR_SUP_010_SELF);

    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_AMELIA, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_REVA, 2, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, GRADO_VILLAGE_GARRISON) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_REVA), uB, NULL) == GRADO_MSG_END_SOLO_REVA_GARRISON);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_AMELIA), uA, uB) == GRADO_MSG_END_PAIR_SUP_010);

    /* 4. Prior state flags: STATE-SALTROAD (Rein, Halric, SUP-033 Rein x Reva, SUP-046 Tana x Rein) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_REIN, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_REVA, 2, 1);
    SetupBlueUnitAt(2, GRADO_CHAR_HALRIC, 3, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_SUPPRESS) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_HALRIC), &gUnitArrayBlue[2], NULL) == GRADO_MSG_END_SOLO_HALRIC_SUPPRESS);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_REIN), uA, NULL) == GRADO_MSG_END_SOLO_REIN);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_REIN), uA, uB) == GRADO_MSG_END_PAIR_SUP_033);

    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_REIN, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_REVA, 2, 1);
    SetupBlueUnitAt(2, GRADO_CHAR_HALRIC, 3, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_AUTONOMY) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_HALRIC), &gUnitArrayBlue[2], NULL) == GRADO_MSG_END_SOLO_HALRIC);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_REIN), uA, NULL) == GRADO_MSG_END_SOLO_REIN_AUTONOMY);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_REIN), uA, uB) == GRADO_MSG_END_PAIR_SUP_033_AUTONOMY);

    ResetHostWorld();
    uA = SetupBlueUnitAt(0, CHARACTER_TANA, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_REIN, 2, 1);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_TANA), uA, uB) == GRADO_MSG_END_PAIR_SUP_046);
    assert(GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, GRADO_SALTROAD_AUTONOMY) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_TANA), uA, uB) == GRADO_MSG_END_PAIR_SUP_046_AUTONOMY);

    /* 5. Prior state flags: STATE-WYVERN (Falk solo + SUP-017 Cormag x Falk) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_CORMAG, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_FALK, 2, 1);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_FALK), uB, NULL) == GRADO_MSG_END_SOLO_FALK);
    assert(GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_SHIELD) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_FALK), uB, NULL) == GRADO_MSG_END_SOLO_FALK_SHIELD);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_CORMAG), uA, uB) == GRADO_MSG_END_PAIR_SUP_017_WYVERN_SHIELD);

    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_CORMAG, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_FALK, 2, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, GRADO_WYVERN_DISBAND) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_FALK), uB, NULL) == GRADO_MSG_END_SOLO_FALK_DISBAND);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_CORMAG), uA, uB) == GRADO_MSG_END_PAIR_SUP_017);

    /* 6. Prior state flags: STATE-TRUTH & STATE-RETREAT-KNOLL (Vera all 4 combos) + Elna (Natasha retired) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_VERA, 1, 1);
    uB = SetupBlueUnitAt(1, GRADO_CHAR_ELNA, 2, 1);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_VERA), uA, NULL) == GRADO_MSG_END_SOLO_VERA);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_ELNA), uB, NULL) == GRADO_MSG_END_SOLO_ELNA);
    assert(GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, GRADO_TRUTH_FULL) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_VERA), uA, NULL) == GRADO_MSG_END_SOLO_VERA_TRUTH);
    assert(GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, 10u, 1u) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_VERA), uA, NULL) == GRADO_MSG_END_SOLO_VERA_TRUTH_KNOLL_RETIRED);
    assert(GradoState_WriteSymbol(GRADO_STATE_RETREAT_NATASHA, 10u, 1u) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_ELNA), uB, NULL) == GRADO_MSG_END_SOLO_ELNA_NATASHA_RETIRED);

    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_VERA, 1, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_RETREAT_KNOLL, 10u, 1u) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_VERA), uA, NULL) == GRADO_MSG_END_SOLO_VERA_KNOLL_RETIRED);

    /* 7. Prior state flags: STATE-RAUSTEN-MED (L'Arachel solo, SUP-016 Knoll x L'Arachel, SUP-038 Artur x L'Arachel) */
    ResetHostWorld();
    uA = SetupBlueUnitAt(0, CHARACTER_ARTUR, 1, 1);
    uB = SetupBlueUnitAt(1, CHARACTER_LARACHEL, 2, 1);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_LARACHEL), uB, NULL) == GRADO_MSG_END_SOLO_LARACHEL);
    assert(GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, GRADO_RAUSTEN_MED_FULL) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_LARACHEL), uB, NULL) == GRADO_MSG_END_SOLO_LARACHEL_MED_FULL);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_ARTUR), uA, uB) == GRADO_MSG_END_PAIR_SUP_038_MED_FULL);

    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_KNOLL, 1, 1);
    uB = SetupBlueUnitAt(1, CHARACTER_LARACHEL, 2, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, GRADO_RAUSTEN_MED_REFUSE) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_LARACHEL), uB, NULL) == GRADO_MSG_END_SOLO_LARACHEL_MED_REFUSE);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_KNOLL), uA, uB) == GRADO_MSG_END_PAIR_SUP_016_MED_REFUSE);

    ResetHostWorld();
    uA = SetupBlueUnitAt(0, GRADO_CHAR_KNOLL, 1, 1);
    uB = SetupBlueUnitAt(1, CHARACTER_LARACHEL, 2, 1);
    assert(GradoState_WriteSymbol(GRADO_STATE_RAUSTEN_MED, GRADO_CHAPTER_CH15, GRADO_RAUSTEN_MED_LIMITED) == GRADO_STATE_VALUE_VALID);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(CHARACTER_LARACHEL), uB, NULL) == GRADO_MSG_END_SOLO_LARACHEL);
    SetPairSupportExp(uA, uB, SUPPORT_EXP_A);
    assert(GradoEnding_ResolveEndingTextId(ResolveEndingForPid(GRADO_CHAR_KNOLL), uA, uB) == GRADO_MSG_END_PAIR_SUP_016);

    printf("PASS: Test_StateDependentEndingPredicatesAllDirectionsAndFlags (all 4 national directions + CH18X + VILLAGE + SALTROAD + WYVERN + TRUTH + RAUSTEN_MED + RETREAT overlays verified with positive & negative controls)\n");
}

int main(void)
{
    Test_SupportGraphAndTalkList();
    Test_All44ChainsProductionProgression();
    Test_SupportThresholdAndGuardNegativeControls();
    Test_ReservedAndCanonPolicyExclusions();
    Test_EndingTitleLookupAll26Playable();
    Test_PairedEndingOverlayAndExclusionControls();
    Test_DefeatClassificationAndDisplayedText();
    Test_StateDependentEndingPredicatesAllDirectionsAndFlags();
    printf("ALL M7 NATIVE SUPPORT & PAIRED-ENDING TESTS PASSED!\n");
    return 0;
}
