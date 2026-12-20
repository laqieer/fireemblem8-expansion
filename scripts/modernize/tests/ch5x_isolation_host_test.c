#include "global.h"

#include <stdio.h>
#include <string.h>

#include "bmcontainer.h"
#include "bmdifficulty.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "prepscreen.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"

static int sFailures;
static struct ROMChapterData sChapterSlot5;
static int sReturnNullChapter5;

struct PlaySt gPlaySt;
struct GMapData gGMData;

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

const struct ROMChapterData *GetROMChapterStruct(unsigned chIndex)
{
    static const struct ROMChapterData sNormalChapter = {
        .internalName = "L02",
        .hasPrepScreen = TRUE,
    };

    if (chIndex == CHAPTER_L_5X)
    {
        if (sReturnNullChapter5)
            return NULL;
        return &sChapterSlot5;
    }
    return &sNormalChapter;
}

u32 GetNextUnclearedChapter(void)
{
    return CHAPTER_L_5X;
}

u32 GetBattleMapKind(void)
{
    return BATTLEMAP_KIND_STORY;
}

struct Unit *GetUnitFromCharId(int charId)
{
    (void)charId;
    return NULL;
}

struct Unit *GetUnit(int id)
{
    (void)id;
    return NULL;
}

static void SetupChapter5(const char *internalName, bool8 hasPrepScreen, int returnNull)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(&sChapterSlot5, 0, sizeof(sChapterSlot5));

    gPlaySt.chapterIndex = CHAPTER_L_5X;
    gPlaySt.chapterModeIndex = CHAPTER_MODE_EIRIKA;
    gPlaySt.partyGoldAmount = 5000;

    sChapterSlot5.internalName = internalName;
    sChapterSlot5.hasPrepScreen = hasPrepScreen;
    sReturnNullChapter5 = returnNull;
}

static void TestCh5xIsolationContract(void)
{
    struct CharacterData eirikaChar;
    struct CharacterData ephraimChar;
    struct Unit eirikaUnit;
    struct Unit ephraimUnit;

    memset(&eirikaChar, 0, sizeof(eirikaChar));
    memset(&ephraimChar, 0, sizeof(ephraimChar));
    memset(&eirikaUnit, 0, sizeof(eirikaUnit));
    memset(&ephraimUnit, 0, sizeof(ephraimUnit));
    eirikaChar.number = CHARACTER_EIRIKA;
    ephraimChar.number = CHARACTER_EPHRAIM;
    eirikaUnit.pCharacterData = &eirikaChar;
    ephraimUnit.pCharacterData = &ephraimChar;

    /* Negative control 1: vanilla FE8 Ch5x ("I05", hasPrepScreen=FALSE). */
    SetupChapter5("I05", FALSE, 0);
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X) == TRUE);
    CHECK(GetPartyGoldAmount() == 0);
    CHECK(HasConvoyAccess() == FALSE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EPHRAIM);
    CHECK(CanUnitSeize(&ephraimUnit) == TRUE);
    CHECK(CanUnitSeize(&eirikaUnit) == FALSE);

    /* Negative control 2: zeroed stub chapter entry (NULL internalName, !hasPrepScreen). */
    SetupChapter5(NULL, FALSE, 0);
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X) == TRUE);
    CHECK(GetPartyGoldAmount() == 0);
    CHECK(HasConvoyAccess() == FALSE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EPHRAIM);
    CHECK(CanUnitSeize(&ephraimUnit) == TRUE);

    /* Negative control 3: NULL chapter pointer falls back safely to vanilla Ch5x. */
    SetupChapter5(NULL, FALSE, 1);
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X) == TRUE);
    CHECK(GetPartyGoldAmount() == 0);
    CHECK(HasConvoyAccess() == FALSE);

#if defined(MODERN)
    /* Positive control 1: Restoration of Grado CH-05 at slot 5 ("GRADO_CH05", hasPrepScreen=TRUE). */
    SetupChapter5("GRADO_CH05", TRUE, 0);
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X) == FALSE);
    CHECK(GetPartyGoldAmount() == 5000);
    CHECK(HasConvoyAccess() == TRUE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EIRIKA);
    CHECK(CanUnitSeize(&eirikaUnit) == TRUE);
    CHECK(CanUnitSeize(&ephraimUnit) == FALSE);

    /* Positive control 2: custom project chapter 5 with non-vanilla name even without prep screen. */
    SetupChapter5("CUSTOM_CH05", FALSE, 0);
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X) == FALSE);
    CHECK(GetPartyGoldAmount() == 5000);
    CHECK(HasConvoyAccess() == TRUE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EIRIKA);
    CHECK(CanUnitSeize(&eirikaUnit) == TRUE);
    CHECK(CanUnitSeize(&ephraimUnit) == FALSE);

    /* Positive control 3: custom chapter 5 with hasPrepScreen=TRUE and NULL internalName. */
    SetupChapter5(NULL, TRUE, 0);
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X) == FALSE);
    CHECK(GetPartyGoldAmount() == 5000);
    CHECK(HasConvoyAccess() == TRUE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EIRIKA);
    CHECK(CanUnitSeize(&eirikaUnit) == TRUE);
#else
    /* Archival non-MODERN build preserves exact vanilla chapterIndex == 5 check. */
    SetupChapter5("GRADO_CH05", TRUE, 0);
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_5X) == TRUE);
    CHECK(GetPartyGoldAmount() == 0);
    CHECK(HasConvoyAccess() == FALSE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EPHRAIM);
    CHECK(CanUnitSeize(&ephraimUnit) == TRUE);
#endif

    /* Non-5x chapters preserve normal gold, convoy, leader, and seize behavior. */
    SetupChapter5("I05", FALSE, 0);
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_PROLOGUE) == FALSE);
    CHECK(GetPartyGoldAmount() == 5000);
    CHECK(HasConvoyAccess() == FALSE);

    gPlaySt.chapterIndex = CHAPTER_L_1;
    CHECK(HasConvoyAccess() == FALSE);

    gPlaySt.chapterIndex = CHAPTER_CASTLE_FRELIA;
    CHECK(HasConvoyAccess() == FALSE);

    gPlaySt.chapterIndex = CHAPTER_L_2;
    CHECK(GetPartyGoldAmount() == 5000);
    CHECK(HasConvoyAccess() == TRUE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EIRIKA);
    CHECK(CanUnitSeize(&eirikaUnit) == TRUE);
    CHECK(CanUnitSeize(&ephraimUnit) == FALSE);
}

int main(void)
{
    TestCh5xIsolationContract();

    if (sFailures != 0)
    {
        printf("ch5x_isolation_host_test: %d failure(s)\n", sFailures);
        return 1;
    }

    printf("ch5x_isolation_host_test: ok\n");
    return 0;
}
