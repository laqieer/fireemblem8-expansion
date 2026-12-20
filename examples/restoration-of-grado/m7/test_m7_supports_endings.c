#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "bm.h"
#include "bmreliance.h"
#include "bmsave.h"
#include "bmtarget.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "ending_details.h"
#include "event.h"
#include "eventinfo.h"
#include "fontgrp.h"
#include "hardware.h"
#include "proc.h"
#include "scene.h"
#include "uiselecttarget.h"
#include "worldmap.h"
#include "constants/characters.h"
#include "constants/msg.h"
#include "../include/grado_ending_rules.h"

/*
 * Native host test suite for Restoration of Grado M7 (#335 / TC-GRADO-M7-001):
 * compiles and executes REAL generated data_supports.c, REAL generated
 * data_characters.c, REAL generated msg_data.c (Huffman-encoded release text),
 * REAL src/bmreliance.c + src/bmreliance-data.c, REAL src/bmtarget.c
 * (MakeTargetListForSupport), REAL providers/data_event_trigger.c
 * (gSupportTalkList), REAL providers/ending_details.c (gCharacterEndings_*,
 * gCharacterEndingTitleLut, gCharacterEndingDefeatLut, GetPidTitleTextId,
 * GetPidDefeatType, GetPidDefeatedEndingString, PrepareUnitDefeatLocationString,
 * EndingBattleInitText, DoesUnitHavePairedEnding, LoadNextCharacterEnding,
 * GetUnitForCharacterEnding), REAL src/sysutil.c (AppendString, AppendCharacter),
 * REAL src/native_flags.c (GetSupportTalkEntry, StartSupportTalk, flags),
 * and REAL Grado campaign_state.c!
 */

#include "grado_m7_generated_tables.inc"
#include "grado_m7_locale_msgs.inc"

/* Production symbols linked from examples/restoration-of-grado/providers/ending_details.c */
extern struct CharacterEndingEnt CONST_DATA gCharacterEndings_Eirika[];
extern struct CharacterEndingEnt CONST_DATA gCharacterEndings_Ephraim[];
extern struct CharacterEndingEnt * CONST_DATA gCharacterEndingsByRoute[];
extern struct EndingTitleEnt CONST_DATA gCharacterEndingTitleLut[];
extern struct EndingDefeatEnt CONST_DATA gCharacterEndingDefeatLut[];
extern struct Text * CONST_DATA gpCharacterEndingTexts;
extern int GetPidTitleTextId(int pid);
extern int GetPidDefeatType(int pid);
extern char * GetPidDefeatedEndingString(int pid);
extern void EndingBattleInitText(struct EndingBattleTextProc * proc);
extern bool DoesUnitHavePairedEnding(struct CharacterEndingEnt * pairingEnt, struct Unit * unit);
extern void LoadNextCharacterEnding(struct CharacterEndingProc * proc);

struct PlaySt gPlaySt;
struct BmSt gBmSt;
struct Unit gUnitArrayBlue[62];
struct Unit * gActiveUnit = NULL;
u8 gPermanentFlagBits[0x20];
u8 gChapterFlagBits[0x10];
u16 gBG0TilemapBuffer[32 * 32];

int GetUnitItemSlot(struct Unit * unit, int itemIndex)
{
    (void)unit;
    (void)itemIndex;
    return -1;
}

/* Minimal GBA hardware/display/text/BWL/proc stubs at the platform boundary */
static struct UnitUsageStats sHostBwlStats[0x100];
static struct ROMChapterData sHostChapterCh00;
static struct ROMChapterData sHostChapterCh02;
static int sClearTextCount = 0;
static int sPutTextCount = 0;
static int sBgSyncMask = 0;
static int sLastTextCursor = -1;
static int sLastTextColor = -1;
static int sLastProcGotoLabel = -1;

struct UnitUsageStats * GetPidStats(u8 pid)
{
    return &sHostBwlStats[pid];
}

const struct ROMChapterData * GetROMChapterStruct(unsigned chIndex)
{
    if (chIndex == 2u)
    {
        sHostChapterCh02.chapTitleTextId = GRADO_MSG_UI_TITLE_CH_02;
        return &sHostChapterCh02;
    }
    sHostChapterCh00.chapTitleTextId = GRADO_MSG_UI_TITLE_CH_00;
    return &sHostChapterCh00;
}

const char * GetWorldMapNodeName(u32 nodeId)
{
    (void)nodeId;
    return GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_00);
}

void Text_SetCursor(struct Text * text, int x)
{
    (void)text;
    sLastTextCursor = x;
}

void Text_SetColor(struct Text * text, int colorId)
{
    (void)text;
    sLastTextColor = colorId;
}

void ClearText(struct Text * text)
{
    (void)text;
    sClearTextCount++;
}

void PutText(struct Text * th, u16 * dest)
{
    (void)th;
    (void)dest;
    sPutTextCount++;
}

void BG_EnableSyncByMask(int bg)
{
    sBgSyncMask |= bg;
}

void Proc_Goto(ProcPtr proc, int label)
{
    (void)proc;
    sLastProcGotoLabel = label;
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

/*
 * Real message decoder for host tests:
 *  - HOST_LOCALE_EN: decodes REAL Huffman-encoded gMsgTable[index] from msg_data.c
 *  - HOST_LOCALE_JA / HOST_LOCALE_ZH: returns REAL Huffman-round-tripped release
 *    locale bytes from grado_m7_locale_msgs.inc
 */
enum HostTestLocale {
    HOST_LOCALE_EN = 0,
    HOST_LOCALE_JA = 1,
    HOST_LOCALE_ZH = 2,
};

static enum HostTestLocale sHostLocale = HOST_LOCALE_EN;
static char sHostMsgBuf[2048];

static void DecodeMsgDataHuffmanInto(int index, char * outBuf, size_t outCap)
{
    const u8 * input;
    const u32 * current;
    u32 rootIndex;
    u32 nodeCount;
    u32 inputByteIndex = 0;
    u32 bitIndex = 8;
    u8 inputByte = 0;
    size_t outLen = 0;

    assert(index >= 0);
    assert(gMsgHuffmanTableRoot >= gMsgHuffmanTable);
    input = gMsgTable[index];
    assert(input != NULL);

    rootIndex = (u32)(gMsgHuffmanTableRoot - gMsgHuffmanTable);
    nodeCount = rootIndex + 1u;

    for (;;)
    {
        u32 node;
        u32 steps = 0;
        u32 symbol;
        u8 low, high;

        current = gMsgHuffmanTableRoot;
        for (;;)
        {
            u32 bit, childIndex;
            assert(steps++ < nodeCount);
            node = *current;
            assert((node & 0x80000000u) == 0u);
            if (bitIndex == 8u)
            {
                inputByte = input[inputByteIndex++];
                bitIndex = 0u;
            }
            bit = (inputByte >> bitIndex) & 1u;
            bitIndex++;
            childIndex = bit ? ((node >> 16) & 0xFFFFu) : (node & 0xFFFFu);
            assert(childIndex < nodeCount);
            current = &gMsgHuffmanTable[childIndex];
            node = *current;
            if ((node & 0x80000000u) != 0u)
                break;
        }

        symbol = node & 0xFFFFu;
        low = (u8)(symbol & 0xFFu);
        high = (u8)((symbol >> 8) & 0xFFu);

        assert(outLen + 1 < outCap);
        outBuf[outLen++] = (char)low;
        if (low == 0)
            return;
        if (high != 0)
        {
            assert(outLen + 1 < outCap);
            outBuf[outLen++] = (char)high;
        }
    }
}

static const char * LookupHostLocaleMsg(const struct HostLocaleMsgEnt * table, int index)
{
    int i;
    for (i = 0; table[i].msgId >= 0; i++)
    {
        if (table[i].msgId == index)
            return table[i].text;
    }
    return NULL;
}

char * GetStringFromIndex(int index)
{
    if (sHostLocale == HOST_LOCALE_JA || sHostLocale == HOST_LOCALE_ZH)
    {
        const struct HostLocaleMsgEnt * tbl =
            (sHostLocale == HOST_LOCALE_JA) ? sHostLocaleMsgs_ja : sHostLocaleMsgs_zh;
        const char * locStr = LookupHostLocaleMsg(tbl, index);
        assert(locStr != NULL);
        assert(strlen(locStr) < sizeof(sHostMsgBuf));
        strcpy(sHostMsgBuf, locStr);
        return sHostMsgBuf;
    }

    DecodeMsgDataHuffmanInto(index, sHostMsgBuf, sizeof(sHostMsgBuf));
    return sHostMsgBuf;
}

static void CopyMsgFromIndex(int index, char * dst, size_t cap)
{
    const char * s = GetStringFromIndex(index);
    assert(s != NULL && strlen(s) < cap);
    strcpy(dst, s);
}

static void ResetHostWorld(void)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gBG0TilemapBuffer, 0, sizeof(gBG0TilemapBuffer));
    memset(sHostBwlStats, 0, sizeof(sHostBwlStats));
    ResetPermanentFlags();
    gPlaySt.chapterTurnNumber = 2;
    sLastSupportSong = 0;
    sLastSupportMsg = 0;
    sSupportTalkDispatchCount = 0;
    sLastBestPidA = 0;
    sLastBestPidB = 0;
    sLastBestRank = 0;
    sTargetCount = 0;
    sClearTextCount = 0;
    sPutTextCount = 0;
    sBgSyncMask = 0;
    sLastTextCursor = -1;
    sLastTextColor = -1;
    sLastProcGotoLabel = -1;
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

static struct CharacterEndingEnt * ResolveEndingForPid(int targetPid)
{
    struct CharacterEndingProc proc;

    memset(&proc, 0, sizeof(proc));
    proc.pCharacterEnding = gCharacterEndingsByRoute[0];
    proc.pCharacterEndingBkp = gCharacterEndingsByRoute[0];

    while (proc.pCharacterEnding->type != CHARACTER_ENDING_NONE)
    {
        sLastProcGotoLabel = -1;
        LoadNextCharacterEnding(&proc);
        if (proc.pCharacterEnding->type == CHARACTER_ENDING_NONE)
        {
            assert(sLastProcGotoLabel == 100);
            break;
        }
        if (proc.pCharacterEnding->pidA == targetPid || proc.pCharacterEnding->pidB == targetPid)
            return proc.pCharacterEnding;
        proc.pCharacterEnding++;
    }
    return NULL;
}

static const char * RunProductionEndingBattleInitText(
    struct CharacterEndingEnt * ent,
    struct Unit * unitA,
    struct Unit * unitB)
{
    struct EndingBattleTextProc proc;

    memset(&proc, 0, sizeof(proc));
    proc.pCharacterEnding = ent;
    proc.unitA = unitA;
    proc.unitB = unitB;

    sClearTextCount = 0;
    sPutTextCount = 0;
    sBgSyncMask = 0;
    sLastTextCursor = -1;
    sLastTextColor = -1;

    EndingBattleInitText(&proc);

    assert(proc.text == gpCharacterEndingTexts);
    assert(proc.defaultPauseDelay == 4);
    assert(proc.pauseTimer == 4);
    assert(sLastTextCursor == 0);
    assert(sLastTextColor == TEXT_COLOR_SYSTEM_WHITE);
    assert(sClearTextCount == 5);
    assert(sPutTextCount == 5);
    assert((sBgSyncMask & BG0_SYNC_BIT) != 0);
    assert(proc.str != NULL);
    return proc.str;
}

static int CountNewlines(const char * s)
{
    int n = 0;
    while (*s != '\0')
    {
        if (*s == CHFE_L_NL)
            n++;
        s++;
    }
    return n;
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

    for (i = 0; gCharacterEndings_Eirika[i].type != CHARACTER_ENDING_NONE; i++)
    {
        assert(gCharacterEndings_Eirika[i].textId != 0);
        assert(gCharacterEndings_Ephraim[i].type == gCharacterEndings_Eirika[i].type);
        assert(gCharacterEndings_Ephraim[i].textId == gCharacterEndings_Eirika[i].textId);
        if (gCharacterEndings_Eirika[i].type == CHARACTER_ENDING_PAIRED)
            pairedEndCount++;
        else if (gCharacterEndings_Eirika[i].type == CHARACTER_ENDING_SOLO)
            soloEndCount++;
    }
    assert(gCharacterEndings_Ephraim[i].type == CHARACTER_ENDING_NONE);
    assert(pairedEndCount == 44);
    assert(soloEndCount == 26);
    printf("PASS: Test_SupportGraphAndTalkList (26 owners, 44 reciprocal pairs, 132 C/B/A convs via real GetSupportTalkEntry, 44 paired + 26 solo production endings, 0 stale links)\n");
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

    sHostLocale = HOST_LOCALE_EN;
    assert(GetPidTitleTextId(GRADO_CHAR_ODO) == GRADO_MSG_UI_NAME_CHAR_ODO);
    assert(GetPidTitleTextId(GRADO_CHAR_ODO) != MSG_7D9);
    assert(strcmp(GetStringFromIndex(GetPidTitleTextId(GRADO_CHAR_ODO)), "Odo") == 0);
    assert(strcmp(GetStringFromIndex(GetPidTitleTextId(GRADO_CHAR_REIN)), "Rein") == 0);

    for (i = 0; i < 26; i++)
    {
        int got = GetPidTitleTextId(expected26[i].pid);
        assert(got == expected26[i].expectedTitle);
        assert(got != 0);
        if (expected26[i].stockSlotTitle != 0)
            assert(got != expected26[i].stockSlotTitle);
        assert(GetStringFromIndex(got)[0] != '\0');
    }

    assert(GetPidTitleTextId(CHARACTER_EIRIKA) == 0);
    assert(GetPidTitleTextId(CHARACTER_SETH) == 0);
    assert(GetPidTitleTextId(CHARACTER_NONE) == 0);
    printf("PASS: Test_EndingTitleLookupAll26Playable (all 26 playable titles resolve via production providers/ending_details.c:GetPidTitleTextId + msg_data.c)\n");
}

static void Test_PairedEndingOverlayAndExclusionControls(void)
{
    struct CharacterEndingEnt * ent;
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
        assert(!DoesUnitHavePairedEnding(gCharacterEndings_Eirika, &gUnitArrayBlue[0]));
        ent = ResolveEndingForPid(GRADO_CHAR_AMELIA);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO && ent->textId == GRADO_MSG_END_SOLO_AMELIA);

        /* A-rank -> paired ending overlay applies cleanly on every national ending */
        SetPairSupportExp(&gUnitArrayBlue[0], &gUnitArrayBlue[1], SUPPORT_EXP_A);
        SetPairSupportExp(&gUnitArrayBlue[2], &gUnitArrayBlue[3], SUPPORT_EXP_A);
        assert(DoesUnitHavePairedEnding(gCharacterEndings_Eirika, &gUnitArrayBlue[0]));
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
    assert(!DoesUnitHavePairedEnding(gCharacterEndings_Eirika, &gUnitArrayBlue[0]));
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
        assert(DoesUnitHavePairedEnding(gCharacterEndings_Eirika, &gUnitArrayBlue[1]));
        assert(GradoState_WriteSymbol(coreCases[e].retreatSym, 10u, 1u) == GRADO_STATE_VALUE_VALID);
        assert(!DoesUnitHavePairedEnding(gCharacterEndings_Eirika, &gUnitArrayBlue[1]));
        ent = ResolveEndingForPid(coreCases[e].partnerPid);
        assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO && ent->textId == coreCases[e].soloPartnerMsg);
    }

    printf("PASS: Test_PairedEndingOverlayAndExclusionControls (production DoesUnitHavePairedEnding + LoadNextCharacterEnding across 4 national endings + death + 4-axis core retirement)\n");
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
    int locIdx;

    /* 1. Production providers/ending_details.c:GetPidDefeatType for all 26 playable characters:
     *    - Core 4 (Duessel, Natasha, Knoll, Cormag) -> DEFEAT_WOUNDED_REMAINED
     *    - All other 22 (specifically including Rein/CHARACTER_INNES & L'Arachel/CHARACTER_LARACHEL!) -> DEFEAT_DIED */
    assert(GetPidDefeatType(GRADO_CHAR_REIN) == DEFEAT_DIED);
    assert(GetPidDefeatType(CHARACTER_INNES) == DEFEAT_DIED);
    assert(GetPidDefeatType(CHARACTER_LARACHEL) == DEFEAT_DIED);
    for (i = 0; i < 26; i++)
    {
        u8 pid = sPlayable26[i];
        int expectedType = GradoEnding_IsCoreRetreaterPid(pid)
            ? DEFEAT_WOUNDED_REMAINED
            : DEFEAT_DIED;
        assert(GetPidDefeatType(pid) == expectedType);
    }

    /* 2. Exercise ACTUAL production GetPidDefeatedEndingString & EndingBattleInitText
     *    across ALL 3 locales (en from real msg_data.c Huffman; ja & zh-Hans from real
     *    Huffman-round-tripped release authored catalogs)! */
    for (locIdx = 0; locIdx < 3; locIdx++)
    {
        char diedPrefix[128];
        char periodSuffix[64];
        char woundedPrefix[128];
        char woundedSuffix[256];
        char ch00Title[128];
        char ch02Title[128];
        char expectedBuf[1024];

        sHostLocale = (enum HostTestLocale)locIdx;
        CopyMsgFromIndex(MSG_7D1, diedPrefix, sizeof(diedPrefix));
        CopyMsgFromIndex(MSG_022, periodSuffix, sizeof(periodSuffix));
        CopyMsgFromIndex(MSG_7D3, woundedPrefix, sizeof(woundedPrefix));
        CopyMsgFromIndex(MSG_7D4, woundedSuffix, sizeof(woundedSuffix));
        CopyMsgFromIndex(GRADO_MSG_UI_TITLE_CH_00, ch00Title, sizeof(ch00Title));
        CopyMsgFromIndex(GRADO_MSG_UI_TITLE_CH_02, ch02Title, sizeof(ch02Title));

        /* 2a. Retired Core 4 (Duessel, Natasha, Knoll, Cormag) */
        for (i = 0; i < 4; i++)
        {
            int mode;
            char expectedRetired[512];
            char expectedActive[512];
            char * directDefeat;

            ResetHostWorld();
            sHostBwlStats[coreRetreaters[i].pid].deathLoc = 0;
            sHostBwlStats[coreRetreaters[i].pid].deathSkirm = 0;

            /* Production GetPidDefeatedEndingString returns exact wounded-remained composition, NEVER death text! */
            snprintf(
                expectedBuf, sizeof(expectedBuf), "%s\x01%s%s",
                woundedPrefix, ch00Title, woundedSuffix);
            directDefeat = GetPidDefeatedEndingString(coreRetreaters[i].pid);
            assert(directDefeat == gpDefeatedEndingLocString);
            assert(strcmp(directDefeat, expectedBuf) == 0);
            assert(strstr(directDefeat, diedPrefix) == NULL);

            CopyMsgFromIndex(coreRetreaters[i].retiredMsgId, expectedRetired, sizeof(expectedRetired));
            CopyMsgFromIndex(coreRetreaters[i].activeMsgId, expectedActive, sizeof(expectedActive));
            assert(strcmp(expectedRetired, expectedActive) != 0);

            for (mode = 0; mode < 3; mode++)
            {
                struct CharacterEndingEnt * ent;
                struct Unit * u;
                const char * displayed;

                ResetHostWorld();
                sHostBwlStats[coreRetreaters[i].pid].deathLoc = 0;
                sHostBwlStats[coreRetreaters[i].pid].deathSkirm = 0;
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

                /* Production providers/ending_details.c:EndingBattleInitText */
                displayed = RunProductionEndingBattleInitText(ent, u, NULL);
                assert(strcmp(displayed, expectedRetired) == 0);
                assert(strstr(displayed, diedPrefix) == NULL);
                assert(strstr(displayed, woundedPrefix) == NULL);
                assert(CountNewlines(displayed) <= 4);
                if (sHostLocale == HOST_LOCALE_EN)
                    assert(strstr(displayed, "Wounds forced") != NULL);
            }
        }

        /* 2b. Permanently dead Rein (CHARACTER_INNES), L'Arachel (CHARACTER_LARACHEL),
         *     and ALL 19 other dead non-core playable characters! */
        for (i = 0; i < 26; i++)
        {
            u8 pid = sPlayable26[i];
            struct CharacterEndingEnt * ent;
            struct Unit * u;
            const char * displayed;
            char epitaphCopy[512];
            int epitaphId;

            if (pid == GRADO_CHAR_AMELIA || GradoEnding_IsCoreRetreaterPid(pid))
                continue;

            ResetHostWorld();
            sHostBwlStats[pid].deathLoc = (pid == CHARACTER_LARACHEL) ? 2u : 0u;
            sHostBwlStats[pid].deathSkirm = 0;
            u = SetupBlueUnitAt(0, pid, 1, 1);
            u->state |= US_DEAD;

            ent = ResolveEndingForPid(pid);
            assert(ent != NULL && ent->type == CHARACTER_ENDING_SOLO);

            epitaphId = GradoEnding_GetPermadeathEpitaphTextId(pid);
            assert(epitaphId != 0);
            CopyMsgFromIndex(epitaphId, epitaphCopy, sizeof(epitaphCopy));
            assert(epitaphCopy[0] != '\0');

            snprintf(
                expectedBuf, sizeof(expectedBuf), "%s\x01%s%s\x01%s",
                diedPrefix, (pid == CHARACTER_LARACHEL) ? ch02Title : ch00Title, periodSuffix, epitaphCopy);

            /* Production EndingBattleInitText -> production GetPidDefeatedEndingString -> PrepareUnitDefeatLocationString + #324 epitaph append! */
            displayed = RunProductionEndingBattleInitText(ent, u, NULL);
            assert(displayed == gpDefeatedEndingLocString);
            assert(strcmp(displayed, expectedBuf) == 0);
            assert(strstr(displayed, woundedPrefix) == NULL);
            assert(CountNewlines(displayed) <= 4);

            if (sHostLocale == HOST_LOCALE_EN)
            {
                if (pid == GRADO_CHAR_REIN)
                {
                    assert(strcmp(
                        displayed,
                        "Died at\x1F\x01""Prologue: Funeral of an Empire.\x1F\x01"
                        "The smuggler who hoped to change never\x01""lived to see that day.") == 0);
                }
                else if (pid == CHARACTER_LARACHEL)
                {
                    assert(strcmp(
                        displayed,
                        "Died at\x1F\x01""Ch.2: An Empire Without an Emperor.\x1F\x01"
                        "Rausten's holy princess left prayers yet\x01""unfulfilled.") == 0);
                }
            }
            else if (sHostLocale == HOST_LOCALE_JA)
            {
                if (pid == GRADO_CHAR_REIN || pid == CHARACTER_LARACHEL)
                {
                    assert(strncmp(displayed, "\xE6\x88\xA6\xE6\xAD\xBB\xE5\x9C\xB0\xEF\xBC\x9A\x1F\x01", 14) == 0);
                    assert(strstr(displayed, epitaphCopy) != NULL);
                }
            }
            else if (sHostLocale == HOST_LOCALE_ZH)
            {
                if (pid == GRADO_CHAR_REIN || pid == CHARACTER_LARACHEL)
                {
                    assert(strncmp(displayed, "\xE6\x88\x98\xE6\xAD\xBB\xE4\xBA\x8E\x1F\x01", 11) == 0);
                    assert(strstr(displayed, epitaphCopy) != NULL);
                }
            }
        }

        /* 2c. Production EndingBattleInitText on living END-PAIR-SUP-015 (Knoll x Saleh):
         *     asserts BOTH 'knowledge harmed' AND 'can save' sentences are preserved in all 3 locales! */
        {
            struct Unit * knoll;
            struct Unit * saleh;
            struct CharacterEndingEnt * ent;
            const char * displayed;
            char flat[512];
            size_t fi = 0;
            const char * p;

            ResetHostWorld();
            knoll = SetupBlueUnitAt(0, GRADO_CHAR_KNOLL, 1, 1);
            saleh = SetupBlueUnitAt(1, CHARACTER_SALEH, 2, 1);
            SetPairSupportExp(knoll, saleh, SUPPORT_EXP_A);
            ent = ResolveEndingForPid(GRADO_CHAR_KNOLL);
            assert(ent != NULL && ent->type == CHARACTER_ENDING_PAIRED && ent->textId == GRADO_MSG_END_PAIR_SUP_015);
            displayed = RunProductionEndingBattleInitText(ent, knoll, saleh);
            assert(CountNewlines(displayed) <= 4);
            for (p = displayed; *p != '\0' && fi + 1 < sizeof(flat); p++)
            {
                if (*p == CHFE_L_NL)
                {
                    if (sHostLocale == HOST_LOCALE_EN)
                        flat[fi++] = ' ';
                }
                else
                {
                    flat[fi++] = *p;
                }
            }
            flat[fi] = '\0';
            if (sHostLocale == HOST_LOCALE_EN)
            {
                assert(strstr(flat, "Knowledge has harmed people.") != NULL);
                assert(strstr(flat, "It can save them too") != NULL);
                assert(strstr(flat, "Caer Pelyn") != NULL);
            }
            else if (sHostLocale == HOST_LOCALE_JA)
            {
                assert(strstr(flat, "\xE7\x9F\xA5\xE8\xAD\x98\xE3\x81\xAF\xE4\xBA\xBA\xE3\x82\x92\xE5\x82\xB7\xE3\x81\xA4\xE3\x81\x91\xE3\x81\x9F") != NULL);
                assert(strstr(flat, "\xE6\x95\x91\xE3\x81\x86\xE3\x81\x93\xE3\x81\xA8\xE3\x82\x82\xE3\x81\xA7\xE3\x81\x8D\xE3\x81\xBE\xE3\x81\x99") != NULL);
            }
            else
            {
                assert(strstr(flat, "\xE7\x9F\xA5\xE8\xAF\x86\xE5\xAE\xB3\xE8\xBF\x87\xE4\xBA\xBA") != NULL);
                assert(strstr(flat, "\xE4\xB9\x9F\xE8\x83\xBD\xE6\x95\x91\xE4\xBA\xBA") != NULL);
            }
        }
    }

    sHostLocale = HOST_LOCALE_EN;
    printf("PASS: Test_DefeatClassificationAndDisplayedText (production providers/ending_details.c GetPidDefeatedEndingString + EndingBattleInitText verified across en/ja/zh-Hans for 4 retired core + 21 dead non-core incl. Rein & L'Arachel + SUP-015 parity)\n");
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
