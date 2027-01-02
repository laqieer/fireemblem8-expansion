/*
 * Issue #714 -- real-code host verification for Restoration of Grado's strong
 * DebugTools_PrepareChapterVictory() override (examples/restoration-of-grado/
 * src/native_flags.c) linked directly with real src/debugtools_win.c, real
 * Grado state (state.c/values.c/campaign_state.c), and real CH-11/CH-15
 * ending-predicate code (ch11_events.c/ch15_events.c).
 */
#include <stdio.h>
#include <string.h>

#include "global.h"
#include "proc.h"
#include "uimenu.h"
#include "bm.h"
#include "bmunit.h"
#include "bmmap.h"
#include "bmudisp.h"
#include "chapterdata.h"
#include "worldmap.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "EAstdlib.h"
#include "bmbattle.h"
#include "bmmind.h"
#include "expansion_debugtools.h"
#include "debugtools_internal.h"
#include "constants/event-flags.h"

#include "examples/restoration-of-grado/include/grado_campaign_state.h"
#include "examples/restoration-of-grado/include/grado_roster.h"

#define CHECK(cond) \
    do { \
        if (!(cond)) { \
            fprintf(stderr, "DEBUGTOOLS_WIN_GRADO_TEST: FAIL:%d: %s\n", __LINE__, #cond); \
            return 1; \
        } \
    } while (0)

extern CONST_DATA struct ChapterEventGroup gGradoCh11Events;
extern CONST_DATA struct ChapterEventGroup gGradoCh15Events;

extern int GradoCh11_IsGrainDelivered(void);
extern int GradoCh11_IsConvoyLost(void);
extern void GradoCh11_CheckGrainDelivered(void);
extern void GradoCh11_CheckConvoyLoss(void);

extern int GradoCh15_IsEnvoyAlive(void);
extern int GradoCh15_HasEnvoyArrivedAtTemple(void);
extern void GradoCh15_CheckEndingEscortArrived(void);

/* Real flag storage consumed by native_flags.c / src/eventinfo.c. */
u8 gChapterFlagBits[5];
u8 gPermanentFlagBits[0x19];
u32 gEventSlots[EVENT_SLOT_COUNT];
struct BmSt gBmSt;
struct PlaySt gPlaySt;
struct Unit gUnitArrayBlue[62];
struct Unit gUnitArrayRed[50];
struct Unit gUnitArrayGreen[20];
struct Unit gUnitArrayPurple[5];
struct Unit* gActiveUnit;
u8** gBmMapTerrain;
u8** gBmMapUnit;
struct ProcCmd CONST_DATA gProc_BMapMain[] = { PROC_END };
struct ProcCmd CONST_DATA gProcScr_PlayerPhase[] = { PROC_END };
CONST_DATA EventListScr EventScr_CommonPrep[] = { ENDA };
CONST_DATA EventListScr EventScr_GameOver[] = { ENDA };
CONST_DATA EventListScr EventScr_SkirmishCommonEnd[] = { ENDA };

static const EventScr sDummyCh02Ending[] = { ENDA };
static CONST_DATA struct ChapterEventGroup sDummyCh02Events = {
    .endingSceneEvents = sDummyCh02Ending,
};

static struct CharacterData sWagonCharData = { .number = GRADO_CHAR_CH11_GRAIN_WAGON };
static struct CharacterData sEnvoyCharData = { .number = GRADO_CHAR_CH15_ENVOY };
static struct CharacterData sAmeliaCharData = { .number = GRADO_CHAR_AMELIA };
static struct ClassData sDummyClassData = { .number = 1 };

static const u16* sLastCalledEvent;
static u8 sLastCalledExecType;
static int sCallEventCount;
static int sRefreshAlliesCount;

static void ResetBattleState(u8 chapterIndex)
{
    memset(gChapterFlagBits, 0, sizeof(gChapterFlagBits));
    memset(gPermanentFlagBits, 0, sizeof(gPermanentFlagBits));
    memset(gEventSlots, 0, sizeof(gEventSlots));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&gPlaySt, 0, sizeof(gPlaySt));
    memset(gUnitArrayBlue, 0, sizeof(gUnitArrayBlue));
    memset(gUnitArrayRed, 0, sizeof(gUnitArrayRed));
    memset(gUnitArrayGreen, 0, sizeof(gUnitArrayGreen));
    memset(gUnitArrayPurple, 0, sizeof(gUnitArrayPurple));

    ResetPermanentFlags();
    ResetChapterFlags();

    gPlaySt.chapterIndex = (s8)chapterIndex;
    gPlaySt.faction = FACTION_BLUE;
    gUnitArrayBlue[0].pCharacterData = &sAmeliaCharData;
    gUnitArrayBlue[0].pClassData = &sDummyClassData;
    gUnitArrayBlue[0].index = FACTION_BLUE + 1;
    gUnitArrayBlue[0].xPos = 2;
    gUnitArrayBlue[0].yPos = 5;

    sLastCalledEvent = NULL;
    sLastCalledExecType = 0;
    sCallEventCount = 0;
    sRefreshAlliesCount = 0;
}

struct Unit* GetUnit(int id)
{
    if (id >= FACTION_BLUE + 1 && id < FACTION_BLUE + 1 + 62)
        return &gUnitArrayBlue[id - (FACTION_BLUE + 1)];
    if (id >= FACTION_GREEN + 1 && id < FACTION_GREEN + 1 + 20)
        return &gUnitArrayGreen[id - (FACTION_GREEN + 1)];
    if (id >= FACTION_RED + 1 && id < FACTION_RED + 1 + 50)
        return &gUnitArrayRed[id - (FACTION_RED + 1)];
    return NULL;
}

struct Unit* GetUnitFromCharId(int charId)
{
    int i;

    for (i = 1; i < 0xC0; ++i)
    {
        struct Unit* u = GetUnit(i);
        if (u != NULL && u->pCharacterData != NULL && u->pCharacterData->number == charId)
            return u;
    }
    return NULL;
}

s8 EventEngineExists(void) { return 0; }

ProcPtr Proc_Find(const struct ProcCmd* script)
{
    static struct Proc sBMapProc;
    static struct Proc sPlayerPhaseProc;

    if (script == gProc_BMapMain)
        return &sBMapProc;
    if (script == gProcScr_PlayerPhase)
        return &sPlayerPhaseProc;
    return NULL;
}

void Proc_Goto(ProcPtr proc, int label) { (void)proc; (void)label; }
u32 GetBattleMapKind(void) { return BATTLEMAP_KIND_STORY; }

const struct ChapterEventGroup* GetChapterEventDataPointer(unsigned chIndex)
{
    if (chIndex == GRADO_CHAPTER_CH11)
        return &gGradoCh11Events;
    if (chIndex == GRADO_CHAPTER_CH15)
        return &gGradoCh15Events;
    return &sDummyCh02Events;
}

void CallEvent(const u16* events, u8 execType)
{
    sLastCalledEvent = events;
    sLastCalledExecType = execType;
    sCallEventCount++;
}

void RefreshAllies(void) { sRefreshAlliesCount++; }
void EndPlayerPhaseSideWindows(void) {}
void EndAllMus(void) {}
void RefreshEntityBmMaps(void) {}
void RenderBmMap(void) {}
void RefreshUnitSprites(void) {}
void DebugTools_QueueChapterVictory(void) {}
int DebugTools_RegisterBuiltinAction(const struct DebugToolsAction* action) { (void)action; return DEBUGTOOLS_OK; }

/* Unused link stubs referenced by non-ending helpers in ch11/ch15/native_flags. */
struct LCDControlBuffer gLCDControlBuffer;
int LoadUnits(const struct UnitDefinition* defs) { (void)defs; return 0; }
int Grado_LoadUnitsSafe(const struct UnitDefinition* defs) { (void)defs; return 0; }
int GradoM4_LoadEnemyUnits(const struct UnitDefinition* defs, u8 ch) { (void)defs; (void)ch; return 0; }
int Grado_IsHardMode(void) { return (gPlaySt.chapterStateBits & PLAY_FLAG_HARD) != 0; }
void SetCursorMapPosition(int x, int y) { (void)x; (void)y; }
void Grado_RefreshMapUnits(void) {}
void SetBlendConfig(u16 eff, u8 a, u8 b, u8 y) { (void)eff; (void)a; (void)b; (void)y; }
struct MenuProc* StartMenu(const struct MenuDef* def, ProcPtr parent) { (void)def; (void)parent; return NULL; }
u8 MenuAlwaysEnabled(const struct MenuItemDef* def, int number) { (void)def; (void)number; return MENU_ENABLED; }
void Grado_SlotCIsUnitVisibleOnMap(void) {}
int GetMapChangeIdAt(int x, int y) { (void)x; (void)y; return -1; }
void CallTileChangeEvent(u16 id) { (void)id; }
struct Unit* GetUnitStructFromEventParameter(s16 pid) { (void)pid; return NULL; }
int NextRN_100(void) { return 0; }
void CallChestOpeningEvent(u16 a, u16 b) { (void)a; (void)b; }
void StartArmoryScreenOrphaned(struct Unit* u, u16* items) { (void)u; (void)items; }
void StartVendorScreenOrphaned(struct Unit* u, u16* items) { (void)u; (void)items; }
void StartSecretShopScreenOrphaned(struct Unit* u, u16* items) { (void)u; (void)items; }
int GetConvoyItemSlot(int item) { (void)item; return -1; }
int GetItemIndex(int item) { return item & 0xFF; }
int GetUnitItemSlot(struct Unit* u, int item) { (void)u; (void)item; return -1; }
int AreAnyEnemyUnitDead(void) { return 1; }
u16 CountAvailableBlueUnits(void) { return 1; }
void CallGameOverEvent(void) {}
void CallBattleQuoteEventInBattle(u16 msg) { (void)msg; }
void EventEngine_CreateBattle(const u16* events) { (void)events; }
const struct ROMChapterData* GetROMChapterStruct(unsigned chIndex) { (void)chIndex; return NULL; }
void ExpansionBgm_Start(int ctx, int song, int speed, ProcPtr parent) { (void)ctx; (void)song; (void)speed; (void)parent; }
void PidStatsRecordDefeatInfo(u8 pid, u8 killer, int cause) { (void)pid; (void)killer; (void)cause; }
void UnitKill(struct Unit* u) { (void)u; }
void SetUnitHp(struct Unit* u, int hp) { (void)u; (void)hp; }
void UnitDrop(struct Unit* u, int x, int y) { (void)u; (void)x; (void)y; }
void UnitGetDeathDropLocation(struct Unit* u, int* x, int* y) { (void)u; *x = 0; *y = 0; }
void CallMapSupportEvent(u16 song, u16 msg) { (void)song; (void)msg; }
void UpdateBestGlobalSupportValue(u16 a, u16 b, int rank) { (void)a; (void)b; (void)rank; }
void CallSupportViewerEvent(u16 msg) { (void)msg; }
struct GMapData gGMData;
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
struct ActionData gActionData;

int main(void)
{
    memset(&gDebugToolsWinChapterProbe, 0, sizeof(gDebugToolsWinChapterProbe));

    /* --- Case 1: Real Grado CH-11 (undelivered grain wagons at spawn) --- */
    ResetBattleState(GRADO_CHAPTER_CH11);
    gUnitArrayGreen[0].pCharacterData = &sWagonCharData;
    gUnitArrayGreen[0].pClassData = &sDummyClassData;
    gUnitArrayGreen[0].index = FACTION_GREEN + 1;
    gUnitArrayGreen[0].xPos = 4;
    gUnitArrayGreen[0].yPos = 6;
    SetFlag(EVFLAG_TMP(25));

    /* Negative control BEFORE trigger: grain is NOT delivered yet. */
    CHECK(!GradoCh11_IsGrainDelivered());
    CHECK(!GradoCh11_IsConvoyLost());
    GradoCh11_CheckGrainDelivered();
    CHECK(gEventSlots[EVT_SLOT_C] == 0);

    /* Real DebugTools_TriggerChapterVictory -> real native_flags.c override -> real CallEndEvent! */
    CHECK(DebugTools_TriggerChapterVictoryFromOrigin(DEBUGTOOLS_WIN_ORIGIN_MAP_MENU) == 1);
    CHECK(gDebugToolsWinChapterProbe.triggerCount == 1);
    CHECK(gDebugToolsWinChapterProbe.prepareHookCount == 1);
    CHECK(gDebugToolsWinChapterProbe.lastChapterIndex == GRADO_CHAPTER_CH11);
    CHECK(CheckFlag(EVFLAG_WIN) == 1);
    CHECK(CheckFlag(EVFLAG_GAMEOVER) == 0);
    CHECK(sCallEventCount == 1);
    CHECK(sLastCalledEvent == (const u16*)gGradoCh11Events.endingSceneEvents);
    CHECK(sLastCalledExecType == EV_EXEC_CUTSCENE);

    /* Verify CH-11 ending predicates now pass cleanly (no abort, no Game Over). */
    CHECK(GradoCh11_IsGrainDelivered());
    CHECK(!GradoCh11_IsConvoyLost());
    GradoCh11_CheckConvoyLoss();
    CHECK(gEventSlots[EVT_SLOT_C] == 0);
    GradoCh11_CheckGrainDelivered();
    CHECK(gEventSlots[EVT_SLOT_C] == 1);
    CHECK(CheckFlag(EVFLAG_WIN) == 1);

    /* --- Case 2: Real Grado CH-15 (alive envoy at spawn, outside temple) --- */
    ResetBattleState(GRADO_CHAPTER_CH15);
    gUnitArrayGreen[0].pCharacterData = &sEnvoyCharData;
    gUnitArrayGreen[0].pClassData = &sDummyClassData;
    gUnitArrayGreen[0].index = FACTION_GREEN + 1;
    gUnitArrayGreen[0].xPos = 6;
    gUnitArrayGreen[0].yPos = 5;

    /* Negative control BEFORE trigger: envoy alive, NOT yet arrived at temple. */
    CHECK(GradoCh15_IsEnvoyAlive());
    CHECK(!GradoCh15_HasEnvoyArrivedAtTemple());
    GradoCh15_CheckEndingEscortArrived();
    CHECK(gEventSlots[EVT_SLOT_C] == 0);
    CHECK(CheckFlag(EVFLAG_GAMEOVER) == 1);

    /* Clear pre-check Game Over and invoke real one-click victory trigger. */
    ClearFlag(EVFLAG_GAMEOVER);
    CHECK(DebugTools_TriggerChapterVictoryFromOrigin(DEBUGTOOLS_WIN_ORIGIN_HUB) == 1);
    CHECK(gDebugToolsWinChapterProbe.triggerCount == 2);
    CHECK(gDebugToolsWinChapterProbe.prepareHookCount == 2);
    CHECK(gDebugToolsWinChapterProbe.lastChapterIndex == GRADO_CHAPTER_CH15);
    CHECK(CheckFlag(EVFLAG_WIN) == 1);
    CHECK(CheckFlag(EVFLAG_GAMEOVER) == 0);
    CHECK(sCallEventCount == 1);
    CHECK(sLastCalledEvent == (const u16*)gGradoCh15Events.endingSceneEvents);
    CHECK(sLastCalledExecType == EV_EXEC_CUTSCENE);

    /* Verify CH-15 ending escort predicate now passes cleanly (no Game Over!). */
    CHECK(GradoCh15_HasEnvoyArrivedAtTemple());
    GradoCh15_CheckEndingEscortArrived();
    CHECK(gEventSlots[EVT_SLOT_C] == 1);
    CHECK(CheckFlag(EVFLAG_GAMEOVER) == 0);
    CHECK(CheckFlag(EVFLAG_WIN) == 1);

    /* --- Case 3: Non-escort chapter (CH-02) returns 0 from prepare hook --- */
    ResetBattleState(2);
    CHECK(DebugTools_TriggerChapterVictory() == 1);
    CHECK(gDebugToolsWinChapterProbe.triggerCount == 3);
    CHECK(gDebugToolsWinChapterProbe.prepareHookCount == 2);
    CHECK(CheckFlag(EVFLAG_WIN) == 1);
    CHECK(sLastCalledEvent == (const u16*)sDummyCh02Ending);

    puts("DEBUGTOOLS_WIN_GRADO_TEST: PASS");
    return 0;
}
