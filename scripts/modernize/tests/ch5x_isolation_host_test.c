#include "global.h"

#include <stdio.h>
#include <string.h>

#include "bm.h"
#include "bmcontainer.h"
#include "bmdifficulty.h"
#include "bmitem.h"
#include "bmmind.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "convoymenu.h"
#include "functions.h"
#include "prepscreen.h"
#include "uimenu.h"
#include "worldmap.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/items.h"

extern int ConvoyMenuProc_StarMenu(ProcPtr proc);
extern void ConvoyMenuProc_ExecBootlegPopup(ProcPtr proc);
extern u8 MenuCommand_SendItemToConvoy(struct MenuProc * proc_menu, struct MenuItemProc * proc_cmd);

static int sFailures;
static struct ROMChapterData sChapterSlot0;
static struct ROMChapterData sChapterSlot1;
static struct ROMChapterData sChapterSlot5;
static struct ROMChapterData sChapterSlotFrelia;
static int sReturnNullChapter[0x40];
static u32 sNextUnclearedChapter = CHAPTER_L_5X;

struct PlaySt gPlaySt;
struct BmSt gBmSt;
struct GMapData gGMData;
struct ActionData gActionData;
struct Unit * gActiveUnit = NULL;
u8 gGenericBuffer[0x2000];

const struct MenuDef gSendToConvoyMenuDef = { { 1, 1, 14, 0 }, 0, NULL, NULL, NULL, NULL, NULL, NULL, NULL };
const struct MenuDef gConvoyMenuDef = { { 1, 1, 14, 0 }, 0, NULL, NULL, NULL, NULL, NULL, NULL, NULL };

static int sLastSubtitleMsgId = -1;
static const struct MenuDef * sLastStartedMenu = NULL;
static int sLastPopupSendItem = 0;
static int sLastPopupDropItem = 0;
static int sPopupSendCount = 0;
static int sPopupDropCount = 0;
static int sProcBlockingStartCount = 0;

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

    if (chIndex < (unsigned)(sizeof(sReturnNullChapter) / sizeof(sReturnNullChapter[0]))
        && sReturnNullChapter[chIndex])
        return NULL;

    switch (chIndex)
    {
    case CHAPTER_L_PROLOGUE:
        return &sChapterSlot0;
    case CHAPTER_L_1:
        return &sChapterSlot1;
    case CHAPTER_L_5X:
        return &sChapterSlot5;
    case CHAPTER_CASTLE_FRELIA:
        return &sChapterSlotFrelia;
    default:
        return &sNormalChapter;
    }
}

u32 GetNextUnclearedChapter(void)
{
    return sNextUnclearedChapter;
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

void CpuSet(const void * src, void * dst, u32 mode)
{
    u32 count = mode & 0x1FFFFFu;
    u32 i;

    if (mode & CPU_SET_32BIT)
    {
        const u32 * s32 = (const u32 *)src;
        u32 * d32 = (u32 *)dst;
        for (i = 0; i < count; i++)
            d32[i] = (mode & CPU_SET_SRC_FIXED) ? s32[0] : s32[i];
    }
    else
    {
        const u16 * s16 = (const u16 *)src;
        u16 * d16 = (u16 *)dst;
        for (i = 0; i < count; i++)
            d16[i] = (mode & CPU_SET_SRC_FIXED) ? s16[0] : s16[i];
    }
}

int GetItemIndex(int item)
{
    return item & 0xFF;
}

s8 UnitAddItem(struct Unit * unit, int item)
{
    int i;
    for (i = 0; i < UNIT_ITEM_COUNT; i++)
    {
        if (unit->items[i] == 0)
        {
            unit->items[i] = (u16)item;
            return TRUE;
        }
    }
    return FALSE;
}

void UnitRemoveItem(struct Unit * unit, int slot)
{
    int i;
    if (slot < 0 || slot >= UNIT_ITEM_COUNT)
        return;
    for (i = slot; i < UNIT_ITEM_COUNT - 1; i++)
        unit->items[i] = unit->items[i + 1];
    unit->items[UNIT_ITEM_COUNT - 1] = 0;
}

int GetUnitPortraitId(struct Unit * unit)
{
    (void)unit;
    return 1;
}

struct FaceProc * StartFace(int faceSlot, int portraitId, int x, int y, int disp)
{
    (void)faceSlot;
    (void)portraitId;
    (void)x;
    (void)y;
    (void)disp;
    return NULL;
}

void SetFaceBlinkControlById(int faceSlot, int control)
{
    (void)faceSlot;
    (void)control;
}

void ForceMenuItemPanel(ProcPtr parent, struct Unit * unit, int x, int y)
{
    (void)parent;
    (void)unit;
    (void)x;
    (void)y;
}

char * GetStringFromIndex(int index)
{
    sLastSubtitleMsgId = index;
    return "";
}

ProcPtr StartSubtitleHelp(ProcPtr parent, const char * str)
{
    (void)parent;
    (void)str;
    return NULL;
}

int SetTalkChoiceResult(int result)
{
    return result;
}

ProcPtr Proc_StartBlocking(const struct ProcCmd * script, ProcPtr parent)
{
    (void)script;
    (void)parent;
    sProcBlockingStartCount++;
    return NULL;
}

void LoadIconPalettes(int palId)
{
    (void)palId;
}

struct MenuProc * StartMenu(const struct MenuDef * def, ProcPtr parent)
{
    (void)parent;
    sLastStartedMenu = def;
    return NULL;
}

void NewPopup2_SendItem(ProcPtr parent, int item)
{
    (void)parent;
    sPopupSendCount++;
    sLastPopupSendItem = item;
}

void NewPopup2_DropItem(ProcPtr parent, int item)
{
    (void)parent;
    sPopupDropCount++;
    sLastPopupDropItem = item;
}

void LoadHelpBoxGfx(void * dest, int pal)
{
    (void)dest;
    (void)pal;
}

void StartBoxDialogue(int x, int y, int msgId, ProcPtr parent)
{
    (void)x;
    (void)y;
    (void)msgId;
    (void)parent;
}

static void ResetVanillaChapterSlots(void)
{
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&gGMData, 0, sizeof(gGMData));
    memset(&gActionData, 0, sizeof(gActionData));
    memset(sReturnNullChapter, 0, sizeof(sReturnNullChapter));
    memset(&sChapterSlot0, 0, sizeof(sChapterSlot0));
    memset(&sChapterSlot1, 0, sizeof(sChapterSlot1));
    memset(&sChapterSlot5, 0, sizeof(sChapterSlot5));
    memset(&sChapterSlotFrelia, 0, sizeof(sChapterSlotFrelia));

    sChapterSlot0.internalName = "L00";
    sChapterSlot0.hasPrepScreen = FALSE;

    sChapterSlot1.internalName = "L01";
    sChapterSlot1.hasPrepScreen = FALSE;

    sChapterSlot5.internalName = "I05";
    sChapterSlot5.hasPrepScreen = FALSE;

    sChapterSlotFrelia.internalName = "C00";
    sChapterSlotFrelia.hasPrepScreen = FALSE;

    sNextUnclearedChapter = CHAPTER_L_5X;
    gPlaySt.chapterModeIndex = CHAPTER_MODE_EIRIKA;
    gPlaySt.partyGoldAmount = 5000;
    ClearSupplyItems();
}

static void SetupChapter5(const char *internalName, bool8 hasPrepScreen, int returnNull)
{
    ResetVanillaChapterSlots();

    gPlaySt.chapterIndex = CHAPTER_L_5X;
    sChapterSlot5.internalName = internalName;
    sChapterSlot5.hasPrepScreen = hasPrepScreen;
    sReturnNullChapter[CHAPTER_L_5X] = returnNull;
}

static void ResetConvoyHooks(void)
{
    sLastSubtitleMsgId = -1;
    sLastStartedMenu = NULL;
    sLastPopupSendItem = 0;
    sLastPopupDropItem = 0;
    sPopupSendCount = 0;
    sPopupDropCount = 0;
    sProcBlockingStartCount = 0;
    gActionData.item = 0;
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

    /* Non-5x vanilla chapters preserve normal gold, convoy, leader, and seize behavior. */
    ResetVanillaChapterSlots();
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    CHECK(IsVanillaCh5xIsolatedChapter(CHAPTER_L_PROLOGUE) == FALSE);
    CHECK(IsVanillaConvoylessChapter(CHAPTER_L_PROLOGUE) == TRUE);
    CHECK(GetPartyGoldAmount() == 5000);
    CHECK(HasConvoyAccess() == FALSE);

    gPlaySt.chapterIndex = CHAPTER_L_1;
    CHECK(IsVanillaConvoylessChapter(CHAPTER_L_1) == TRUE);
    CHECK(HasConvoyAccess() == FALSE);

    gPlaySt.chapterIndex = CHAPTER_CASTLE_FRELIA;
    CHECK(IsVanillaConvoylessChapter(CHAPTER_CASTLE_FRELIA) == TRUE);
    CHECK(HasConvoyAccess() == FALSE);

    gPlaySt.chapterIndex = CHAPTER_L_2;
    CHECK(IsVanillaConvoylessChapter(CHAPTER_L_2) == FALSE);
    CHECK(GetPartyGoldAmount() == 5000);
    CHECK(HasConvoyAccess() == TRUE);
    CHECK(GetPlayerLeaderPid() == CHARACTER_EIRIKA);
    CHECK(CanUnitSeize(&eirikaUnit) == TRUE);
    CHECK(CanUnitSeize(&ephraimUnit) == FALSE);
}

static void TestConvoyChapterAccessAndFullHandOverflow(void)
{
    struct Unit unit;
    struct MenuItemProc cmd;
    int i;
    const u16 newJavelin = (u16)(ITEM_LANCE_JAVELIN | (20 << 8));
    const u16 ironAxe = (u16)(ITEM_AXE_IRON | (42 << 8));

    /* 1. World-map vanilla negative controls preserve stock convoyless checks
     *    (Prologue/Ch1/Frelia -> FALSE; Ch5x -> TRUE on world map). */
    ResetVanillaChapterSlots();
    gGMData.state.bits.state_0 = 1;
    sNextUnclearedChapter = CHAPTER_L_PROLOGUE;
    CHECK(HasConvoyAccess() == FALSE);
    sNextUnclearedChapter = CHAPTER_L_1;
    CHECK(HasConvoyAccess() == FALSE);
    sNextUnclearedChapter = CHAPTER_CASTLE_FRELIA;
    CHECK(HasConvoyAccess() == FALSE);
    sNextUnclearedChapter = CHAPTER_L_5X;
    CHECK(HasConvoyAccess() == TRUE);
    sNextUnclearedChapter = (u32)-1;
    CHECK(IsVanillaConvoylessChapter((int)sNextUnclearedChapter) == FALSE);
    CHECK(HasConvoyAccess() == TRUE);
    sNextUnclearedChapter = CHAPTER_L_2;
    CHECK(HasConvoyAccess() == TRUE);

    /* 2. Null/stub metadata on slots 0, 1, 0x38 fails closed to convoyless. */
    ResetVanillaChapterSlots();
    sChapterSlot0.internalName = NULL;
    sChapterSlot1.internalName = NULL;
    sReturnNullChapter[CHAPTER_CASTLE_FRELIA] = 1;
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    CHECK(HasConvoyAccess() == FALSE);
    gPlaySt.chapterIndex = CHAPTER_L_1;
    CHECK(HasConvoyAccess() == FALSE);
    gPlaySt.chapterIndex = CHAPTER_CASTLE_FRELIA;
    CHECK(HasConvoyAccess() == FALSE);

    /* 3. Vanilla Ch1 full-hand item drop opens discard menu (0x866 / gConvoyMenuDef). */
    ResetVanillaChapterSlots();
    gPlaySt.chapterIndex = CHAPTER_L_1;
    memset(&unit, 0, sizeof(unit));
    unit.items[0] = ironAxe;
    unit.items[1] = (u16)(ITEM_SWORD_STEEL | (30 << 8));
    unit.items[2] = (u16)(ITEM_AXE_STEEL | (30 << 8));
    unit.items[3] = (u16)(ITEM_LANCE_SILVER | (20 << 8));
    unit.items[4] = (u16)(ITEM_VULNERARY | (3 << 8));

    ResetConvoyHooks();
    HandleNewItemGetFromDrop(&unit, newJavelin, NULL);
    CHECK(sLastSubtitleMsgId == 0x866);
    CHECK(sProcBlockingStartCount == 1);
    ConvoyMenuProc_StarMenu(NULL);
    CHECK(sLastStartedMenu == &gConvoyMenuDef);

    /* 4. Custom non-vanilla chapters in slots 0, 1, 0x38 (e.g. Restoration of Grado CH-00/CH-01). */
    ResetVanillaChapterSlots();
    sChapterSlot0.internalName = "GRADO_CH00";
    sChapterSlot0.hasPrepScreen = FALSE;
    sChapterSlot1.internalName = "GRADO_CH01";
    sChapterSlot1.hasPrepScreen = TRUE;
    sChapterSlotFrelia.internalName = "CUSTOM_CH38";
    sChapterSlotFrelia.hasPrepScreen = FALSE;

#if defined(MODERN)
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    CHECK(IsVanillaConvoylessChapter(CHAPTER_L_PROLOGUE) == FALSE);
    CHECK(HasConvoyAccess() == TRUE);

    gPlaySt.chapterIndex = CHAPTER_L_1;
    CHECK(IsVanillaConvoylessChapter(CHAPTER_L_1) == FALSE);
    CHECK(HasConvoyAccess() == TRUE);

    gPlaySt.chapterIndex = CHAPTER_CASTLE_FRELIA;
    CHECK(IsVanillaConvoylessChapter(CHAPTER_CASTLE_FRELIA) == FALSE);
    CHECK(HasConvoyAccess() == TRUE);

    /* World map state with custom CH-00 / CH-01 / Frelia slots also grants convoy access. */
    gGMData.state.bits.state_0 = 1;
    sNextUnclearedChapter = CHAPTER_L_PROLOGUE;
    CHECK(HasConvoyAccess() == TRUE);
    sNextUnclearedChapter = CHAPTER_L_1;
    CHECK(HasConvoyAccess() == TRUE);
    sNextUnclearedChapter = CHAPTER_CASTLE_FRELIA;
    CHECK(HasConvoyAccess() == TRUE);
    gGMData.state.bits.state_0 = 0;

    /* 4a. Grado CH-01 full-hand item get sends newly obtained Javelin directly to Supply. */
    gPlaySt.chapterIndex = CHAPTER_L_1;
    ResetConvoyHooks();
    HandleNewItemGetFromDrop(&unit, newJavelin, NULL);
    CHECK(sLastSubtitleMsgId == 0x867);
    CHECK(sProcBlockingStartCount == 1);
    ConvoyMenuProc_StarMenu(NULL);
    CHECK(sLastStartedMenu == &gSendToConvoyMenuDef);
    memset(&cmd, 0, sizeof(cmd));
    cmd.itemNumber = UNIT_ITEM_COUNT;
    MenuCommand_SendItemToConvoy(NULL, &cmd);
    CHECK(GetConvoyItemCount() == 1);
    CHECK(GetConvoyItemArray()[0] == newJavelin);
    CHECK(gActionData.item == newJavelin);
    CHECK(gBmSt.itemUnk2E == 0);
    ConvoyMenuProc_ExecBootlegPopup(NULL);
    CHECK(sLastPopupSendItem == newJavelin);
    CHECK(sLastPopupDropItem == 0);

    /* 4b. Grado CH-00 full-hand item get can also swap held slot 0 to Supply and keep new item. */
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    ResetConvoyHooks();
    HandleNewItemGetFromDrop(&unit, newJavelin, NULL);
    CHECK(sLastSubtitleMsgId == 0x867);
    ConvoyMenuProc_StarMenu(NULL);
    CHECK(sLastStartedMenu == &gSendToConvoyMenuDef);
    cmd.itemNumber = 0;
    SendToConvoyMenu_NormalEffect(NULL, &cmd);
    CHECK(GetConvoyItemCount() == 2);
    CHECK(GetConvoyItemArray()[1] == ironAxe);
    CHECK(unit.items[4] == newJavelin);
    ConvoyMenuProc_ExecBootlegPopup(NULL);
    CHECK(sLastPopupSendItem == ironAxe);

    /* 4c. Negative control: when convoy is full (CONVOY_ITEM_COUNT), falls back to discard prompt. */
    ClearSupplyItems();
    for (i = 0; i < CONVOY_ITEM_COUNT; i++)
        AddItemToConvoy((u16)(ITEM_VULNERARY | (3 << 8)));
    CHECK(GetConvoyItemCount() == CONVOY_ITEM_COUNT);
    ResetConvoyHooks();
    HandleNewItemGetFromDrop(&unit, newJavelin, NULL);
    CHECK(sLastSubtitleMsgId == 0x866);
    ConvoyMenuProc_StarMenu(NULL);
    CHECK(sLastStartedMenu == &gConvoyMenuDef);
    cmd.itemNumber = UNIT_ITEM_COUNT;
    SendToConvoyMenu_Selected2(NULL, &cmd);
    CHECK(gActionData.item == newJavelin);
    ConvoyMenuProc_ExecBootlegPopup(NULL);
    CHECK(sPopupDropCount == 1);
    CHECK(sLastPopupDropItem == newJavelin);
    CHECK(sPopupSendCount == 0);
    CHECK(sLastPopupSendItem == 0);
#else
    /* Archival non-MODERN build preserves hardcoded vanilla slot checks. */
    gPlaySt.chapterIndex = CHAPTER_L_PROLOGUE;
    CHECK(HasConvoyAccess() == FALSE);
    gPlaySt.chapterIndex = CHAPTER_L_1;
    CHECK(HasConvoyAccess() == FALSE);
    gPlaySt.chapterIndex = CHAPTER_CASTLE_FRELIA;
    CHECK(HasConvoyAccess() == FALSE);

    gPlaySt.chapterIndex = CHAPTER_L_1;
    ResetConvoyHooks();
    HandleNewItemGetFromDrop(&unit, newJavelin, NULL);
    CHECK(sLastSubtitleMsgId == 0x866);
    ConvoyMenuProc_StarMenu(NULL);
    CHECK(sLastStartedMenu == &gConvoyMenuDef);
#endif
}

int main(void)
{
    TestCh5xIsolationContract();
    TestConvoyChapterAccessAndFullHandOverflow();

    if (sFailures != 0)
    {
        printf("ch5x_isolation_host_test: %d failure(s)\n", sFailures);
        return 1;
    }

    printf("ch5x_isolation_host_test: ok\n");
    return 0;
}
