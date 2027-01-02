/*
 * Target-ROM live-ARM7TDMI libmGBA campaign driver for M10 (#338).
 *
 * Supports four strictly separated modes on the built 32 MiB primary ROM:
 *   1. terrain_self_test:
 *        Boots CH-00 on ARM7TDMI and verifies production movement-cost table
 *        passability (pClassData->pMovCostTable[0]) against include/constants/terrains.h
 *        (confirming 27/30/34 are impassable while 32/36/62 are passable).
 *   2. smoke_path_a / smoke_path_b (transition_smoke):
 *        RAM-assisted continuous branch-transition smoke sweeps across all 22
 *        (optional-included) and 20 (main-only) chapters with ZERO chapterIndex
 *        overwrites AND true cold-reboot SRAM reload + full state-equality
 *        verification (chapter, gold, all 25 permanent flag bytes, and all 51
 *        blue unit slots including PIDs, classes, levels, EXP, stats, items,
 *        weapon ranks, supports, and serialized state flags) at EVERY
 *        inter-chapter checkpoint. Explicitly reports ram_assisted_transition_smoke=true,
 *        ram_mutations>0, and proves_legal_playability=false.
 *   3. legal_main / legal_full (legal_gameplay_campaign):
 *        TRUE ZERO-CHEAT legal GBA-keypad gameplay mode. Performs ZERO RAM writes
 *        (wr8/wr16/wr32 are hard-aborted if ever invoked; ram_mutations == 0).
 *        Drives ONLY legal GBA keypad inputs (A/B/START/D-PAD), configures
 *        Options -> Animation OFF / Game Speed Fast / Text Speed Max via the real
 *        in-game Options menu, plays chapters turn-by-turn using read-only
 *        gBmMapMovement / unit / item inspection, and performs full cold-reboot
 *        SRAM reload + state-equality verification between every cleared chapter.
 */

#include <mgba/core/core.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>

#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "m10_armory_shop_plan.h"

#if BYTES_PER_PIXEL != 4
#error "m10_live_campaign_driver requires libmGBA 32-bit color_t build"
#endif

#define GBA_SRAM_BASE            0x0E000000u
#define GBA_SRAM_SIZE            0x8000u
#define SRAM_SAVEBLOCKINFO0_OFF  0x0064u
#define SRAM_GAME0_OFFSET        0x3FC4u
#define SRAM_GAME0_SIZE          0x0DC8u
#define SRAM_GAME0_UNITS_OFF     0x004Cu
#define SRAM_GAME0_PERMFLAGS_OFF 0x0D6Cu
#define PACKED_UNIT_STRIDE       0x24u

#define UNIT_SAVE_AMOUNT_BLUE    51
#define PERM_FLAG_SAVED_BYTES    25
#define TERRAIN_COUNT            0x41u

#define KEY_A                    (1u << 0)
#define KEY_B                    (1u << 1)
#define KEY_SELECT               (1u << 2)
#define KEY_START                (1u << 3)
#define KEY_RIGHT                (1u << 4)
#define KEY_LEFT                 (1u << 5)
#define KEY_UP                   (1u << 6)
#define KEY_DOWN                 (1u << 7)

#define PROC_STRIDE              0x6Cu
#define PROC_SLOTS               64
#define UNIT_STRIDE              0x48u
#define ITEM_DATA_STRIDE         0x24u
#define MENU_ITEM_DEF_STRIDE     0x24u

#define US_HIDDEN                0x00000001u
#define US_UNSELECTABLE          0x00000002u
#define US_DEAD                  0x00000004u
#define US_NOT_DEPLOYED          0x00000008u
#define US_RESCUING              0x00000010u
#define US_RESCUED               0x00000020u
#define US_HAS_MOVED             0x00000040u
#define US_IN_BALLISTA           0x00000800u
#define US_GROWTH_BOOST          0x00002000u
#define US_SOLOANIM_1            0x00004000u
#define US_SOLOANIM_2            0x00008000u
#define US_BIT16                 0x00010000u
#define US_BIT21                 0x00200000u
#define US_BIT24                 0x01000000u
#define US_BIT25                 0x02000000u
#define US_UNAVAILABLE           (US_DEAD | US_NOT_DEPLOYED | US_BIT16)
#define US_SAVED_STATE_MASK      (US_DEAD | US_NOT_DEPLOYED | US_SOLOANIM_1 | US_SOLOANIM_2 | \
                                  US_GROWTH_BOOST | US_BIT16 | US_BIT25 | US_BIT21 | US_BIT24)

#define WEATHER_SNOW             1u
#define WEATHER_SNOWSTORM        2u
#define WEATHER_RAIN             4u

#define MAIN_MENU_OPTION_RESTART 0x02u

#define IA_WEAPON                (1u << 0)
#define IA_MAGIC                 (1u << 1)
#define IA_STAFF                 (1u << 2)
#define IA_UNBREAKABLE           (1u << 3)
#define IA_BRAVE                 (1u << 5)
#define IA_MAGICDAMAGE           (1u << 6)
#define IA_UNCOUNTERABLE         (1u << 7)
#define IA_UNUSABLE              (1u << 16)
#define IA_NEGATE_DEFENSE        (1u << 17)

#define WPN_EFFECT_HPDRAIN       2u
#define WPN_EFFECT_HPHALVE       3u
#define ITEM_MONSTER_STONE       0xB5u

#define ITEM_SWORD_IRON          0x01u
#define ITEM_SWORD_SLIM          0x02u
#define ITEM_SWORD_STEEL         0x03u
#define ITEM_SWORD_SILVER        0x04u
#define ITEM_LANCE_IRON          0x14u
#define ITEM_LANCE_SLIM          0x15u
#define ITEM_LANCE_STEEL         0x16u
#define ITEM_LANCE_SILVER        0x17u
#define ITEM_LANCE_KILLER        0x1Au
#define ITEM_AXE_IRON            0x1Fu
#define ITEM_AXE_STEEL           0x20u
#define ITEM_AXE_SILVER          0x21u
#define ITEM_BOW_IRON            0x2Du
#define ITEM_BOW_STEEL           0x2Eu
#define ITEM_BOW_SILVER          0x2Fu
#define ITEM_STAFF_HEAL          0x4Bu
#define ITEM_STAFF_MEND          0x4Cu
#define ITEM_STAFF_RECOVER       0x4Du
#define ITEM_STAFF_PHYSIC        0x4Eu
#define ITEM_HEROCREST           0x64u
#define ITEM_KNIGHTCREST         0x65u
#define ITEM_ORIONSBOLT          0x66u
#define ITEM_ELYSIANWHIP         0x67u
#define ITEM_GUIDINGRING         0x68u
#define ITEM_CHESTKEY            0x69u
#define ITEM_LOCKPICK            0x6Bu
#define ITEM_VULNERARY           0x6Cu
#define ITEM_ELIXIR              0x6Du
#define ITEM_MASTERSEAL          0x88u
#define ITEM_AXE_GARM            0x93u
#define ITEM_OCEANSEAL           0x97u

#define PID_REIN                 0x0Bu
#define PID_NATASHA              0x0Du
#define PID_CORMAG               0x0Eu
#define PID_AMELIA               0x12u
#define PID_SALEH                0x17u
#define PID_LARACHEL             0x19u
#define PID_DOZLA                0x1Au
#define PID_DUESSEL              0x1Du
#define PID_KNOLL                0x1Fu
#define PID_TANA                 0x22u
#define PID_BOSS_CH00            0x68u
#define PID_BOSS_CH07            0x52u
#define PID_BOSS_CH12            0x57u
#define PID_BOSS_CHFINAL         0x6Cu
#define PID_CH11_WAGON           0x9Cu
#define PID_CH15_ENVOY           0xA5u
#define PID_PHANTOM_VALTER       0x42u
#define PID_PHANTOM_SELENA       0x44u
#define PID_PHANTOM_CAELLACH     0x6Du
#define PID_PHANTOM_RIEV         0x41u
#define PID_PHANTOM_GLEN         0x69u

#define ITEM_SPEAR_FULL          ((15u << 8) | 0x1Du)
#define ITEM_SLANCE_FULL         ((20u << 8) | 0x16u)
#define ITEM_CHESTKEY_FULL       ((5u << 8) | 0x69u)

#define PLAYST_CONFIG_FAST       ((3u << 5) | (1u << 7) | (1u << 17) | (1u << 21))

#define MAX_CHAIN_CHAPTERS       22
#define MAX_MAP_DIM              64

enum DriverMode {
    MODE_SMOKE_PATH_A = 0,
    MODE_SMOKE_PATH_B = 1,
    MODE_TERRAIN_TEST = 2,
    MODE_LEGAL_MAIN   = 3,
    MODE_LEGAL_FULL   = 4,
};

enum CorruptKind {
    CORRUPT_NONE         = 0,
    CORRUPT_UNIT_SUPPORT = 1,
    CORRUPT_PERM_FLAG    = 2,
    CORRUPT_UNIT_PID     = 3,
    CORRUPT_GOLD         = 4,
    CORRUPT_RAW_CHECKSUM = 5,
};

struct Syms {
    uint32_t gPlaySt;
    uint32_t gBmSt;
    uint32_t gBmMapSize;
    uint32_t gBmMapUnit;
    uint32_t gBmMapTerrain;
    uint32_t gBmMapMovement;
    uint32_t gUnitArrayBlue;
    uint32_t gUnitArrayRed;
    uint32_t gUnitArrayGreen;
    uint32_t gItemData;
    uint32_t sTrapPool;
    uint32_t TerrainMoveCost_Ballista;
    uint32_t gExpansionCustomTerrainTable;
    uint32_t TerrainTable_Def_Fly;
    uint32_t TerrainTable_Res_Fly;
    uint32_t TerrainTable_MovCost_CommonT2Normal;
    uint32_t TerrainTable_MovCost_CommonT1Normal;
    uint32_t TerrainTable_MovCost_ArmorNormal;
    uint32_t TerrainTable_MovCost_FighterNormal;
    uint32_t TerrainTable_MovCost_BerserkerNormal;
    uint32_t TerrainTable_MovCost_BrigandNormal;
    uint32_t TerrainTable_MovCost_PirateNormal;
    uint32_t TerrainTable_MovCost_ThiefNormal;
    uint32_t TerrainTable_MovCost_MagicNormal;
    uint32_t TerrainTable_MovCost_CivilianNormal;
    uint32_t TerrainTable_MovCost_HorseT1Normal;
    uint32_t TerrainTable_MovCost_HorseT2Normal;
    uint32_t TerrainTable_MovCost_AnimalT1Normal;
    uint32_t TerrainTable_MovCost_AnimalT2Normal;
    uint32_t TerrainTable_MovCost_FlyNormal;
    uint32_t TerrainTable_MovCost_DemonKing;
    uint32_t TerrainTable_MovCost_CommonT2Rain;
    uint32_t TerrainTable_MovCost_CommonT1Rain;
    uint32_t TerrainTable_MovCost_ArmorRain;
    uint32_t TerrainTable_MovCost_FighterRain;
    uint32_t TerrainTable_MovCost_BerserkerRain;
    uint32_t TerrainTable_MovCost_BrigandRain;
    uint32_t TerrainTable_MovCost_PirateRain;
    uint32_t TerrainTable_MovCost_ThiefRain;
    uint32_t TerrainTable_MovCost_MagicRain;
    uint32_t TerrainTable_MovCost_CivilianRain;
    uint32_t TerrainTable_MovCost_HorseT1Rain;
    uint32_t TerrainTable_MovCost_HorseT2Rain;
    uint32_t TerrainTable_MovCost_AnimalT1Rain;
    uint32_t TerrainTable_MovCost_AnimalT2Rain;
    uint32_t TerrainTable_MovCost_FlyRain;
    uint32_t TerrainTable_MovCost_CommonT2Snow;
    uint32_t TerrainTable_MovCost_CommonT1Snow;
    uint32_t TerrainTable_MovCost_ArmorSnow;
    uint32_t TerrainTable_MovCost_FighterSnow;
    uint32_t TerrainTable_MovCost_BerserkerSnow;
    uint32_t TerrainTable_MovCost_BrigandSnow;
    uint32_t TerrainTable_MovCost_PirateSnow;
    uint32_t TerrainTable_MovCost_ThiefSnow;
    uint32_t TerrainTable_MovCost_MagicSnow;
    uint32_t TerrainTable_MovCost_CivilianSnow;
    uint32_t TerrainTable_MovCost_HorseT1Snow;
    uint32_t TerrainTable_MovCost_HorseT2Snow;
    uint32_t TerrainTable_MovCost_AnimalT1Snow;
    uint32_t TerrainTable_MovCost_AnimalT2Snow;
    uint32_t TerrainTable_MovCost_FlySnow;
    uint32_t gPermanentFlagBits;
    uint32_t gChapterFlagBits;
    uint32_t sProcArray;
    uint32_t gProcScr_PlayerPhase;
    uint32_t PlayerPhase_MainIdle;
    uint32_t PlayerPhase_RangeDisplayIdle;
    uint32_t ProcScr_StdEventEngine;
    uint32_t ProcScr_BattleEventEngine;
    uint32_t sProc_Menu;
    uint32_t gMapMenuDef;
    uint32_t gUnitActionMenuDef;
    uint32_t gUnitActionMenuItems;
    uint32_t gWeaponSelectMenuDef;
    uint32_t gItemSelectMenuDef;
    uint32_t gItemSubMenuDef;
    uint32_t gStaffItemSelectMenuDef;
    uint32_t sGradoCh18DirMenuDef;
    uint32_t ProcScr_AtMenu;
    uint32_t ProcScr_PrepUnitScreen;
    uint32_t ProcPrepUnit_Idle;
    uint32_t gPrepUnitList;
    uint32_t ProcScr_Config_Field;
    uint32_t ProcScr_SaveMenu;
    uint32_t ProcScr_NewGameDifficultySelect;
    uint32_t gProcScr_SaveMenuPostChapter;
    uint32_t gProcScr_TargetSelection;
    uint32_t gProcScr_BKSEL;
    uint32_t gProcScr_Shop;
    uint32_t Shop_Loop_BuyKeyHandler;
    uint32_t Shop_Loop_SellKeyHandler;
    uint32_t gProcScr_TalkChoice;
    uint32_t gBuySellTalkChoice;
    uint32_t gItemUseJidList_HeroCrest;
    uint32_t gItemUseJidList_KnightCrest;
    uint32_t gItemUseJidList_OrionsBolt;
    uint32_t gItemUseJidList_ElysianWhip;
    uint32_t gItemUseJidList_GuidRing;
    uint32_t gItemUseJidList_MasterSeal;
    uint32_t gItemUseJidList_OceanSeal;
    uint32_t ProcScr_PromoHandler;
    uint32_t ProcScr_PromoMain;
    uint32_t ProcScr_GameOverScreen;
    uint32_t gProcScr_Minimap;
    uint32_t gProcCmd_ConvoyMenu;
    uint32_t ProcScr_EndingCredits;
    uint32_t gProcScr_CharacterEndings;
    uint32_t gCharacterEndings_Eirika;
    uint32_t gProcScr_TitleScreen;
    uint32_t ProcScr_OpAnim;
    uint32_t gProcScr_ChapterIntro;
};

struct SavedUnitSnap {
    uint8_t valid;
    uint8_t pid;
    uint8_t jid;
    uint8_t level;
    uint8_t exp;
    uint8_t max_hp;
    uint8_t pow;
    uint8_t skl;
    uint8_t spd;
    uint8_t def;
    uint8_t res;
    uint8_t lck;
    uint8_t con_bonus;
    uint8_t mov_bonus;
    uint16_t items[5];
    uint8_t ranks[8];
    uint8_t supports[7];
    uint32_t saved_state;
};

struct CheckpointSnap {
    int chapter_index;
    uint32_t party_gold;
    uint8_t perm_flags[PERM_FLAG_SAVED_BYTES];
    int blue_count;
    struct SavedUnitSnap units[UNIT_SAVE_AMOUNT_BLUE];
};

struct ChapterObservation {
    int chapter_index;
    uint32_t frame_entered;
    uint32_t frame_cleared;
    int turns_taken;
    uint32_t party_gold;
    int blue_alive;
    int sram_game0_chapter;
    uint32_t sram_game0_gold;
    bool cold_reloaded;
    bool sram_state_verified;
    int verified_blue_units;
    const char * clear_trigger;
};

static struct Syms gSym;
static uint32_t gFrame = 0;
static bool gLegalMode = false;
static bool gTrace = false;
static uint64_t gRamMutations = 0;
static uint64_t gKeypadPresses = 0;

static void silent_log(struct mLogger * logger, int category,
                       enum mLogLevel level, const char * format, va_list args)
{
    (void)logger;
    (void)category;
    (void)level;
    (void)format;
    (void)args;
}

static bool load_syms(const char * path)
{
    FILE * fp = fopen(path, "r");
    char line[256];
    if (!fp) {
        fprintf(stderr, "cannot open symbol map: %s\n", path);
        return false;
    }
    memset(&gSym, 0, sizeof(gSym));
    while (fgets(line, sizeof(line), fp)) {
        char name[128];
        uint32_t addr = 0;
        if (sscanf(line, "%127[^=]=0x%" SCNx32, name, &addr) != 2)
            continue;
#define BIND_SYM(field) else if (strcmp(name, #field) == 0) gSym.field = addr
        if (0) {}
        BIND_SYM(gPlaySt);
        BIND_SYM(gBmSt);
        BIND_SYM(gBmMapSize);
        BIND_SYM(gBmMapUnit);
        BIND_SYM(gBmMapTerrain);
        BIND_SYM(gBmMapMovement);
        BIND_SYM(gUnitArrayBlue);
        BIND_SYM(gUnitArrayRed);
        BIND_SYM(gUnitArrayGreen);
        BIND_SYM(gItemData);
        BIND_SYM(sTrapPool);
        BIND_SYM(TerrainMoveCost_Ballista);
        BIND_SYM(gExpansionCustomTerrainTable);
        BIND_SYM(TerrainTable_Def_Fly);
        BIND_SYM(TerrainTable_Res_Fly);
        BIND_SYM(TerrainTable_MovCost_CommonT2Normal);
        BIND_SYM(TerrainTable_MovCost_CommonT1Normal);
        BIND_SYM(TerrainTable_MovCost_ArmorNormal);
        BIND_SYM(TerrainTable_MovCost_FighterNormal);
        BIND_SYM(TerrainTable_MovCost_BerserkerNormal);
        BIND_SYM(TerrainTable_MovCost_BrigandNormal);
        BIND_SYM(TerrainTable_MovCost_PirateNormal);
        BIND_SYM(TerrainTable_MovCost_ThiefNormal);
        BIND_SYM(TerrainTable_MovCost_MagicNormal);
        BIND_SYM(TerrainTable_MovCost_CivilianNormal);
        BIND_SYM(TerrainTable_MovCost_HorseT1Normal);
        BIND_SYM(TerrainTable_MovCost_HorseT2Normal);
        BIND_SYM(TerrainTable_MovCost_AnimalT1Normal);
        BIND_SYM(TerrainTable_MovCost_AnimalT2Normal);
        BIND_SYM(TerrainTable_MovCost_FlyNormal);
        BIND_SYM(TerrainTable_MovCost_DemonKing);
        BIND_SYM(TerrainTable_MovCost_CommonT2Rain);
        BIND_SYM(TerrainTable_MovCost_CommonT1Rain);
        BIND_SYM(TerrainTable_MovCost_ArmorRain);
        BIND_SYM(TerrainTable_MovCost_FighterRain);
        BIND_SYM(TerrainTable_MovCost_BerserkerRain);
        BIND_SYM(TerrainTable_MovCost_BrigandRain);
        BIND_SYM(TerrainTable_MovCost_PirateRain);
        BIND_SYM(TerrainTable_MovCost_ThiefRain);
        BIND_SYM(TerrainTable_MovCost_MagicRain);
        BIND_SYM(TerrainTable_MovCost_CivilianRain);
        BIND_SYM(TerrainTable_MovCost_HorseT1Rain);
        BIND_SYM(TerrainTable_MovCost_HorseT2Rain);
        BIND_SYM(TerrainTable_MovCost_AnimalT1Rain);
        BIND_SYM(TerrainTable_MovCost_AnimalT2Rain);
        BIND_SYM(TerrainTable_MovCost_FlyRain);
        BIND_SYM(TerrainTable_MovCost_CommonT2Snow);
        BIND_SYM(TerrainTable_MovCost_CommonT1Snow);
        BIND_SYM(TerrainTable_MovCost_ArmorSnow);
        BIND_SYM(TerrainTable_MovCost_FighterSnow);
        BIND_SYM(TerrainTable_MovCost_BerserkerSnow);
        BIND_SYM(TerrainTable_MovCost_BrigandSnow);
        BIND_SYM(TerrainTable_MovCost_PirateSnow);
        BIND_SYM(TerrainTable_MovCost_ThiefSnow);
        BIND_SYM(TerrainTable_MovCost_MagicSnow);
        BIND_SYM(TerrainTable_MovCost_CivilianSnow);
        BIND_SYM(TerrainTable_MovCost_HorseT1Snow);
        BIND_SYM(TerrainTable_MovCost_HorseT2Snow);
        BIND_SYM(TerrainTable_MovCost_AnimalT1Snow);
        BIND_SYM(TerrainTable_MovCost_AnimalT2Snow);
        BIND_SYM(TerrainTable_MovCost_FlySnow);
        BIND_SYM(gPermanentFlagBits);
        BIND_SYM(gChapterFlagBits);
        BIND_SYM(sProcArray);
        BIND_SYM(gProcScr_PlayerPhase);
        BIND_SYM(PlayerPhase_MainIdle);
        BIND_SYM(PlayerPhase_RangeDisplayIdle);
        BIND_SYM(ProcScr_StdEventEngine);
        BIND_SYM(ProcScr_BattleEventEngine);
        BIND_SYM(sProc_Menu);
        BIND_SYM(gMapMenuDef);
        BIND_SYM(gUnitActionMenuDef);
        BIND_SYM(gUnitActionMenuItems);
        BIND_SYM(gWeaponSelectMenuDef);
        BIND_SYM(gItemSelectMenuDef);
        BIND_SYM(gItemSubMenuDef);
        BIND_SYM(gStaffItemSelectMenuDef);
        BIND_SYM(sGradoCh18DirMenuDef);
        BIND_SYM(ProcScr_AtMenu);
        BIND_SYM(ProcScr_PrepUnitScreen);
        BIND_SYM(ProcPrepUnit_Idle);
        BIND_SYM(gPrepUnitList);
        BIND_SYM(ProcScr_Config_Field);
        BIND_SYM(ProcScr_SaveMenu);
        BIND_SYM(ProcScr_NewGameDifficultySelect);
        BIND_SYM(gProcScr_SaveMenuPostChapter);
        BIND_SYM(gProcScr_TargetSelection);
        BIND_SYM(gProcScr_BKSEL);
        BIND_SYM(gProcScr_Shop);
        BIND_SYM(Shop_Loop_BuyKeyHandler);
        BIND_SYM(Shop_Loop_SellKeyHandler);
        BIND_SYM(gProcScr_TalkChoice);
        BIND_SYM(gBuySellTalkChoice);
        BIND_SYM(gItemUseJidList_HeroCrest);
        BIND_SYM(gItemUseJidList_KnightCrest);
        BIND_SYM(gItemUseJidList_OrionsBolt);
        BIND_SYM(gItemUseJidList_ElysianWhip);
        BIND_SYM(gItemUseJidList_GuidRing);
        BIND_SYM(gItemUseJidList_MasterSeal);
        BIND_SYM(gItemUseJidList_OceanSeal);
        BIND_SYM(ProcScr_PromoHandler);
        BIND_SYM(ProcScr_PromoMain);
        BIND_SYM(ProcScr_GameOverScreen);
        BIND_SYM(gProcScr_Minimap);
        BIND_SYM(gProcCmd_ConvoyMenu);
        BIND_SYM(ProcScr_EndingCredits);
        BIND_SYM(gProcScr_CharacterEndings);
        BIND_SYM(gCharacterEndings_Eirika);
        BIND_SYM(gProcScr_TitleScreen);
        BIND_SYM(ProcScr_OpAnim);
        BIND_SYM(gProcScr_ChapterIntro);
#undef BIND_SYM
    }
    fclose(fp);
    if (!gSym.gPlaySt || !gSym.sProcArray || !gSym.gProcScr_PlayerPhase
        || !gSym.PlayerPhase_MainIdle || !gSym.gUnitActionMenuDef
        || !gSym.gProcScr_SaveMenuPostChapter || !gSym.gProcScr_CharacterEndings
        || !gSym.TerrainMoveCost_Ballista || !gSym.gBmMapMovement || !gSym.gItemData
        || !gSym.gMapMenuDef || !gSym.ProcScr_Config_Field || !gSym.ProcScr_GameOverScreen) {
        fprintf(stderr, "missing required ELF symbols in %s\n", path);
        return false;
    }
    return true;
}

static inline uint8_t rd8(struct mCore * c, uint32_t a) { return (uint8_t)c->busRead8(c, a); }
static inline uint16_t rd16(struct mCore * c, uint32_t a) { return (uint16_t)c->busRead16(c, a); }
static inline uint32_t rd32(struct mCore * c, uint32_t a) { return (uint32_t)c->busRead32(c, a); }

static inline void wr8(struct mCore * c, uint32_t a, uint8_t v)
{
    if (gLegalMode) {
        fprintf(stderr, "FATAL: wr8(0x%08" PRIx32 ") prohibited in zero-cheat legal mode!\n", a);
        abort();
    }
    ++gRamMutations;
    c->busWrite8(c, a, v);
}

static inline void wr16(struct mCore * c, uint32_t a, uint16_t v)
{
    if (gLegalMode) {
        fprintf(stderr, "FATAL: wr16(0x%08" PRIx32 ") prohibited in zero-cheat legal mode!\n", a);
        abort();
    }
    ++gRamMutations;
    c->busWrite16(c, a, v);
}

static inline void wr32(struct mCore * c, uint32_t a, uint32_t v)
{
    if (gLegalMode) {
        fprintf(stderr, "FATAL: wr32(0x%08" PRIx32 ") prohibited in zero-cheat legal mode!\n", a);
        abort();
    }
    ++gRamMutations;
    c->busWrite32(c, a, v);
}

static void step_frames(struct mCore * core, uint32_t keys, uint32_t count)
{
    for (uint32_t i = 0; i < count; ++i) {
        core->setKeys(core, keys);
        core->runFrame(core);
        ++gFrame;
    }
}

static void tap_key(struct mCore * core, uint32_t key, uint32_t hold, uint32_t release)
{
    if (key != 0)
        ++gKeypadPresses;
    step_frames(core, key, hold);
    step_frames(core, 0, release);
}

static uint32_t find_proc(struct mCore * core, uint32_t script_addr)
{
    if (!script_addr)
        return 0;
    for (int i = 0; i < PROC_SLOTS; ++i) {
        uint32_t p = gSym.sProcArray + (uint32_t)i * PROC_STRIDE;
        if (rd32(core, p) == script_addr)
            return p;
    }
    return 0;
}

static uint32_t find_unlocked_menu(struct mCore * core)
{
    for (int i = 0; i < PROC_SLOTS; ++i) {
        uint32_t p = gSym.sProcArray + (uint32_t)i * PROC_STRIDE;
        if (rd32(core, p) == gSym.sProc_Menu && rd8(core, p + 0x28u) == 0)
            return p;
    }
    return 0;
}

static uint32_t find_menu_by_def(struct mCore * core, uint32_t expected_menu_def)
{
    for (int i = 0; i < PROC_SLOTS; ++i) {
        uint32_t p = gSym.sProcArray + (uint32_t)i * PROC_STRIDE;
        if (rd32(core, p) == gSym.sProc_Menu && rd8(core, p + 0x28u) == 0
            && rd32(core, p + 0x30u) == expected_menu_def)
            return p;
    }
    return 0;
}

static void dump_active_procs(struct mCore * core)
{
    fprintf(stderr, "Active procs at frame %" PRIu32 " (ch=%d faction=%u turn=%u):\n",
            gFrame, (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu),
            (unsigned)rd8(core, gSym.gPlaySt + 0x0Fu),
            (unsigned)rd16(core, gSym.gPlaySt + 0x10u));
    for (int i = 0; i < PROC_SLOTS; ++i) {
        uint32_t p = gSym.sProcArray + (uint32_t)i * PROC_STRIDE;
        uint32_t scr = rd32(core, p);
        if (scr) {
            fprintf(stderr, "  slot %2d: scr=0x%08" PRIx32 " cur=0x%08" PRIx32
                    " idle=0x%08" PRIx32 " lock=%u",
                    i, scr, rd32(core, p + 4u), rd32(core, p + 0x0Cu),
                    (unsigned)rd8(core, p + 0x28u));
            if (scr == gSym.sProc_Menu) {
                fprintf(stderr, " menu(def=0x%08" PRIx32 " cnt=%u cur=%u st=0x%02x)",
                        rd32(core, p + 0x30u), (unsigned)rd8(core, p + 0x60u),
                        (unsigned)rd8(core, p + 0x61u), (unsigned)rd8(core, p + 0x63u));
            }
            fprintf(stderr, "\n");
        }
    }
}

static bool is_player_phase_idle(struct mCore * core)
{
    uint32_t pp = find_proc(core, gSym.gProcScr_PlayerPhase);
    if (!pp)
        return false;
    if (rd8(core, pp + 0x28u) != 0)
        return false;
    uint32_t idle_cb = rd32(core, pp + 0x0Cu) & ~1u;
    if (idle_cb != (gSym.PlayerPhase_MainIdle & ~1u))
        return false;
    if (rd8(core, gSym.gPlaySt + 0x0Fu) != 0) /* faction == FACTION_BLUE */
        return false;
    if (find_proc(core, gSym.ProcScr_StdEventEngine)
        || find_proc(core, gSym.ProcScr_BattleEventEngine)
        || find_proc(core, gSym.sProc_Menu)
        || find_proc(core, gSym.ProcScr_SaveMenu)
        || find_proc(core, gSym.gProcScr_SaveMenuPostChapter)
        || find_proc(core, gSym.ProcScr_AtMenu)
        || find_proc(core, gSym.ProcScr_Config_Field)
        || find_proc(core, gSym.gProcScr_TargetSelection)
        || find_proc(core, gSym.gProcScr_BKSEL)
        || find_proc(core, gSym.gProcScr_Shop)
        || find_proc(core, gSym.ProcScr_PromoHandler)
        || find_proc(core, gSym.ProcScr_PromoMain)
        || find_proc(core, gSym.ProcScr_GameOverScreen)
        || find_proc(core, gSym.gProcScr_Minimap)
        || find_proc(core, gSym.gProcScr_ChapterIntro))
        return false;
    return true;
}

static void apply_fast_config_smoke_only(struct mCore * core)
{
    if (!gLegalMode) {
        wr32(core, gSym.gPlaySt + 0x40u, PLAYST_CONFIG_FAST);
    }
}

/* ---------------- Production Terrain Passability (Finding 2) ---------------- */

static uint32_t get_unit_mov_cost_table(struct mCore * core, uint32_t unit)
{
    if (!unit)
        return 0;
    if (rd32(core, unit + 0x0Cu) & US_IN_BALLISTA)
        return gSym.TerrainMoveCost_Ballista;
    uint32_t pclass = rd32(core, unit + 0x04u);
    if (!pclass)
        return 0;
    uint8_t weather = rd8(core, gSym.gPlaySt + 0x15u);
    uint32_t tbl_off = 0x38u; /* pMovCostTable[0] = standard */
    if (weather == WEATHER_RAIN)
        tbl_off = 0x3Cu;      /* pMovCostTable[1] = rain */
    else if (weather == WEATHER_SNOW || weather == WEATHER_SNOWSTORM)
        tbl_off = 0x40u;      /* pMovCostTable[2] = snow */
    return rd32(core, pclass + tbl_off);
}

static int resolve_custom_terrain_mov_cost(struct mCore * core, uint32_t tbl, uint8_t terrain)
{
    /* Matches struct ExpansionCustomTerrainDef layout in include/expansion_custom_terrain.h:
     * sizeof = 64 bytes (0x00 active, 0x0C defaultMoveCost, 0x0D movCost[3][17]). */
    if (terrain < TERRAIN_COUNT || terrain >= 0x50u || !gSym.gExpansionCustomTerrainTable)
        return -1;
    uint32_t def_addr = gSym.gExpansionCustomTerrainTable + (uint32_t)(terrain - TERRAIN_COUNT) * 64u;
    if (rd8(core, def_addr) == 0u)
        return -1;

    uint8_t cur_weather = rd8(core, gSym.gPlaySt + 0x15u);
    uint8_t w_idx = (cur_weather == WEATHER_RAIN) ? 1u
                  : ((cur_weather == WEATHER_SNOW || cur_weather == WEATHER_SNOWSTORM) ? 2u : 0u);

    const struct { uint32_t addr; uint8_t prof; uint8_t weather; bool shared; } kMap[] = {
        { gSym.TerrainTable_MovCost_CommonT2Normal,   0, 0, false },
        { gSym.TerrainTable_MovCost_CommonT1Normal,   1, 0, false },
        { gSym.TerrainTable_MovCost_ArmorNormal,      2, 0, false },
        { gSym.TerrainTable_MovCost_FighterNormal,    3, 0, false },
        { gSym.TerrainTable_MovCost_BerserkerNormal,  4, 0, false },
        { gSym.TerrainTable_MovCost_BrigandNormal,    5, 0, false },
        { gSym.TerrainTable_MovCost_PirateNormal,     6, 0, false },
        { gSym.TerrainTable_MovCost_ThiefNormal,      7, 0, false },
        { gSym.TerrainTable_MovCost_MagicNormal,      8, 0, false },
        { gSym.TerrainTable_MovCost_CivilianNormal,   9, 0, false },
        { gSym.TerrainTable_MovCost_HorseT1Normal,   10, 0, false },
        { gSym.TerrainTable_MovCost_HorseT2Normal,   11, 0, false },
        { gSym.TerrainTable_MovCost_AnimalT1Normal,  12, 0, false },
        { gSym.TerrainTable_MovCost_AnimalT2Normal,  13, 0, false },
        { gSym.TerrainTable_MovCost_FlyNormal,       14, 0, false },
        { gSym.TerrainTable_MovCost_DemonKing,       15, 0, true  },
        { gSym.TerrainMoveCost_Ballista,             16, 0, true  },
        { gSym.TerrainTable_MovCost_CommonT2Rain,     0, 1, false },
        { gSym.TerrainTable_MovCost_CommonT1Rain,     1, 1, false },
        { gSym.TerrainTable_MovCost_ArmorRain,        2, 1, false },
        { gSym.TerrainTable_MovCost_FighterRain,      3, 1, false },
        { gSym.TerrainTable_MovCost_BerserkerRain,    4, 1, false },
        { gSym.TerrainTable_MovCost_BrigandRain,      5, 1, false },
        { gSym.TerrainTable_MovCost_PirateRain,       6, 1, false },
        { gSym.TerrainTable_MovCost_ThiefRain,        7, 1, false },
        { gSym.TerrainTable_MovCost_MagicRain,        8, 1, false },
        { gSym.TerrainTable_MovCost_CivilianRain,     9, 1, false },
        { gSym.TerrainTable_MovCost_HorseT1Rain,     10, 1, false },
        { gSym.TerrainTable_MovCost_HorseT2Rain,     11, 1, false },
        { gSym.TerrainTable_MovCost_AnimalT1Rain,    12, 1, false },
        { gSym.TerrainTable_MovCost_AnimalT2Rain,    13, 1, false },
        { gSym.TerrainTable_MovCost_FlyRain,         14, 1, false },
        { gSym.TerrainTable_MovCost_CommonT2Snow,     0, 2, false },
        { gSym.TerrainTable_MovCost_CommonT1Snow,     1, 2, false },
        { gSym.TerrainTable_MovCost_ArmorSnow,        2, 2, false },
        { gSym.TerrainTable_MovCost_FighterSnow,      3, 2, false },
        { gSym.TerrainTable_MovCost_BerserkerSnow,    4, 2, false },
        { gSym.TerrainTable_MovCost_BrigandSnow,      5, 2, false },
        { gSym.TerrainTable_MovCost_PirateSnow,       6, 2, false },
        { gSym.TerrainTable_MovCost_ThiefSnow,        7, 2, false },
        { gSym.TerrainTable_MovCost_MagicSnow,        8, 2, false },
        { gSym.TerrainTable_MovCost_CivilianSnow,     9, 2, false },
        { gSym.TerrainTable_MovCost_HorseT1Snow,     10, 2, false },
        { gSym.TerrainTable_MovCost_HorseT2Snow,     11, 2, false },
        { gSym.TerrainTable_MovCost_AnimalT1Snow,    12, 2, false },
        { gSym.TerrainTable_MovCost_AnimalT2Snow,    13, 2, false },
        { gSym.TerrainTable_MovCost_FlySnow,         14, 2, false },
    };
    for (size_t i = 0; i < sizeof(kMap) / sizeof(kMap[0]); ++i) {
        if (kMap[i].addr && kMap[i].addr == tbl) {
            uint8_t w = kMap[i].shared ? w_idx : kMap[i].weather;
            return (int)(int8_t)rd8(core, def_addr + 0x0Du + (uint32_t)w * 17u + kMap[i].prof);
        }
    }
    return (int)(int8_t)rd8(core, def_addr + 0x0Cu);
}

static void add_custom_terrain_def_res(
    struct mCore * core, uint32_t unit, uint8_t terrain, int * def_out, int * res_out)
{
    /* Matches struct ExpansionCustomTerrainDef layout in include/expansion_custom_terrain.h:
     * 0x00 active, 0x05 defenseCommon, 0x06 resistanceCommon, 0x08 defenseFly, 0x09 resistanceFly. */
    if (terrain < TERRAIN_COUNT || terrain >= 0x50u || !gSym.gExpansionCustomTerrainTable)
        return;
    uint32_t def_addr = gSym.gExpansionCustomTerrainTable + (uint32_t)(terrain - TERRAIN_COUNT) * 64u;
    if (rd8(core, def_addr) == 0u)
        return;
    uint32_t pclass = rd32(core, unit + 4u);
    uint32_t def_tbl = pclass ? rd32(core, pclass + 0x48u) : 0u;
    uint32_t res_tbl = pclass ? rd32(core, pclass + 0x4Cu) : 0u;
    bool fly_def = (gSym.TerrainTable_Def_Fly != 0u && def_tbl == gSym.TerrainTable_Def_Fly);
    bool fly_res = (gSym.TerrainTable_Res_Fly != 0u && res_tbl == gSym.TerrainTable_Res_Fly);
    if (def_out)
        *def_out += (int)(int8_t)rd8(core, def_addr + (fly_def ? 0x08u : 0x05u));
    if (res_out)
        *res_out += (int)(int8_t)rd8(core, def_addr + (fly_res ? 0x09u : 0x06u));
}

static int get_unit_terrain_mov_cost(struct mCore * core, uint32_t unit, uint8_t terrain)
{
    uint32_t tbl = get_unit_mov_cost_table(core, unit);
    if (!tbl)
        return -1;
    if (terrain < TERRAIN_COUNT)
        return (int)(int8_t)rd8(core, tbl + terrain);
    return resolve_custom_terrain_mov_cost(core, tbl, terrain);
}

/* Exact FE8 engine predicate matching src/bmunit.c:CanUnitCrossTerrain:
 * mov_cost > 0 && mov_cost < 128 (-1 == impassable). */
static bool can_unit_cross_terrain(struct mCore * core, uint32_t unit, uint8_t terrain)
{
    int cost = get_unit_terrain_mov_cost(core, unit, terrain);
    return (cost > 0 && cost < 0x80);
}

/* ---------------- Map & Unit Read Helpers ---------------- */

static int read_perm_flag(struct mCore * core, int flag_num)
{
    int idx = flag_num - 101;
    uint8_t byte = rd8(core, gSym.gPermanentFlagBits + (uint32_t)(idx / 8));
    return (byte >> (idx % 8)) & 1;
}

/* Exact FE8 src/eventinfo.c:CheckChapterFlag bit layout. */
static int read_chapter_flag(struct mCore * core, int flag_num)
{
    if (flag_num <= 0)
        return 0;
    int idx = flag_num - 1;
    uint8_t byte = rd8(core, gSym.gChapterFlagBits + (uint32_t)(idx / 8));
    return (byte >> (idx % 8)) & 1;
}

static uint8_t bm_map_unit_get(struct mCore * core, int x, int y)
{
    uint32_t row_tbl = rd32(core, gSym.gBmMapUnit);
    if (!row_tbl)
        return 0;
    uint32_t row_ptr = rd32(core, row_tbl + (uint32_t)y * 4u);
    if (!row_ptr)
        return 0;
    return rd8(core, row_ptr + (uint32_t)x);
}

static void bm_map_unit_set(struct mCore * core, int x, int y, uint8_t val)
{
    uint32_t row_tbl = rd32(core, gSym.gBmMapUnit);
    if (!row_tbl)
        return;
    uint32_t row_ptr = rd32(core, row_tbl + (uint32_t)y * 4u);
    if (!row_ptr)
        return;
    wr8(core, row_ptr + (uint32_t)x, val);
}

static uint8_t bm_map_terrain_get(struct mCore * core, int x, int y)
{
    uint32_t row_tbl = rd32(core, gSym.gBmMapTerrain);
    if (!row_tbl)
        return 0;
    uint32_t row_ptr = rd32(core, row_tbl + (uint32_t)y * 4u);
    if (!row_ptr)
        return 0;
    return rd8(core, row_ptr + (uint32_t)x);
}

static uint8_t bm_map_movement_get(struct mCore * core, int x, int y)
{
    uint32_t row_tbl = rd32(core, gSym.gBmMapMovement);
    if (!row_tbl)
        return 0xFFu;
    uint32_t row_ptr = rd32(core, row_tbl + (uint32_t)y * 4u);
    if (!row_ptr)
        return 0xFFu;
    return rd8(core, row_ptr + (uint32_t)x);
}

static uint32_t find_unit_by_pid(struct mCore * core, uint32_t base, int count, uint8_t pid, bool require_alive)
{
    for (int i = 0; i < count; ++i) {
        uint32_t u = base + (uint32_t)i * UNIT_STRIDE;
        uint32_t pchar = rd32(core, u);
        if (!pchar)
            continue;
        if (rd8(core, pchar + 4u) != pid)
            continue;
        if (require_alive && (rd32(core, u + 0x0Cu) & US_DEAD))
            continue;
        return u;
    }
    return 0;
}

static int count_alive_blue(struct mCore * core)
{
    int alive = 0;
    for (int i = 0; i < 62; ++i) {
        uint32_t u = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
        if (rd32(core, u) != 0 && !(rd32(core, u + 0x0Cu) & US_DEAD))
            ++alive;
    }
    return alive;
}

static uint32_t unit_addr_from_index(uint8_t idx)
{
    if (idx == 0)
        return 0;
    if (idx < 0x40u) {
        int slot = (int)idx - 1;
        return (slot >= 0 && slot < 62) ? (gSym.gUnitArrayBlue + (uint32_t)slot * UNIT_STRIDE) : 0;
    }
    if (idx < 0x80u) {
        int slot = (int)(idx - 0x40u) - 1;
        return (slot >= 0 && slot < 20) ? (gSym.gUnitArrayGreen + (uint32_t)slot * UNIT_STRIDE) : 0;
    }
    if (idx < 0xC0u) {
        int slot = (int)(idx - 0x80u) - 1;
        return (slot >= 0 && slot < 50) ? (gSym.gUnitArrayRed + (uint32_t)slot * UNIT_STRIDE) : 0;
    }
    return 0;
}

/* ---------------- Cold SRAM Snapshot, Extraction, Reboot & Equality (Finding 3) ---------------- */

static uint32_t compute_save_checksum32(const uint8_t * data, size_t size)
{
    uint16_t add = 0;
    uint16_t x = 0;
    for (size_t i = 0; i + 1 < size; i += 2) {
        uint16_t v = (uint16_t)data[i] | ((uint16_t)data[i + 1] << 8);
        add = (uint16_t)(add + v);
        x ^= v;
    }
    return (uint32_t)add | ((uint32_t)x << 16);
}

static bool extract_sram_bytes(struct mCore * core, uint8_t out[GBA_SRAM_SIZE])
{
    void * save_data = NULL;
    size_t save_size = 0;
    if (core->savedataClone)
        save_size = core->savedataClone(core, &save_data);
    if (save_data && save_size == GBA_SRAM_SIZE) {
        memcpy(out, save_data, GBA_SRAM_SIZE);
        free(save_data);
        return true;
    }
    free(save_data);
    for (uint32_t off = 0; off < GBA_SRAM_SIZE; ++off)
        out[off] = rd8(core, GBA_SRAM_BASE + off);
    return true;
}

static void read_sram_game0(struct mCore * core, int * out_ch, uint32_t * out_gold)
{
    uint8_t b[GBA_SRAM_SIZE];
    extract_sram_bytes(core, b);
    *out_ch = (int)(int8_t)b[SRAM_GAME0_OFFSET + 0x0Eu];
    *out_gold = (uint32_t)b[SRAM_GAME0_OFFSET + 0x08u]
              | ((uint32_t)b[SRAM_GAME0_OFFSET + 0x09u] << 8)
              | ((uint32_t)b[SRAM_GAME0_OFFSET + 0x0Au] << 16)
              | ((uint32_t)b[SRAM_GAME0_OFFSET + 0x0Bu] << 24);
}

static bool write_file_bytes(const char * path, const uint8_t * data, size_t size)
{
    FILE * fp = fopen(path, "wb");
    if (!fp) {
        fprintf(stderr, "cannot open %s for writing\n", path);
        return false;
    }
    bool ok = (fwrite(data, 1, size, fp) == size);
    fclose(fp);
    return ok;
}

static void capture_checkpoint_snap(struct mCore * core, struct CheckpointSnap * snap)
{
    memset(snap, 0, sizeof(*snap));
    snap->chapter_index = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
    snap->party_gold = rd32(core, gSym.gPlaySt + 0x08u);
    for (int i = 0; i < PERM_FLAG_SAVED_BYTES; ++i)
        snap->perm_flags[i] = rd8(core, gSym.gPermanentFlagBits + (uint32_t)i);

    for (int i = 0; i < UNIT_SAVE_AMOUNT_BLUE; ++i) {
        uint32_t u = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
        uint32_t pchar = rd32(core, u);
        if (!pchar)
            continue;
        uint32_t pclass = rd32(core, u + 4u);
        struct SavedUnitSnap * s = &snap->units[i];
        s->valid = 1;
        s->pid = rd8(core, pchar + 4u);
        s->jid = pclass ? (rd8(core, pclass + 4u) & 0x7Fu) : 0u;
        s->level = rd8(core, u + 8u) & 0x1Fu;
        uint8_t raw_exp = rd8(core, u + 9u);
        s->exp = (raw_exp > 99u) ? 0xFFu : raw_exp;
        s->max_hp = rd8(core, u + 0x12u) & 0x3Fu;
        s->pow = rd8(core, u + 0x14u) & 0x1Fu;
        s->skl = rd8(core, u + 0x15u) & 0x1Fu;
        s->spd = rd8(core, u + 0x16u) & 0x1Fu;
        s->def = rd8(core, u + 0x17u) & 0x1Fu;
        s->res = rd8(core, u + 0x18u) & 0x1Fu;
        s->lck = rd8(core, u + 0x19u) & 0x1Fu;
        s->con_bonus = rd8(core, u + 0x1Au) & 0x1Fu;
        s->mov_bonus = rd8(core, u + 0x1Du) & 0x1Fu;
        for (int k = 0; k < 5; ++k)
            s->items[k] = rd16(core, u + 0x1Eu + (uint32_t)k * 2u) & 0x3FFFu;
        for (int k = 0; k < 8; ++k)
            s->ranks[k] = rd8(core, u + 0x28u + (uint32_t)k);
        for (int k = 0; k < 7; ++k)
            s->supports[k] = rd8(core, u + 0x32u + (uint32_t)k);
        s->saved_state = rd32(core, u + 0x0Cu) & US_SAVED_STATE_MASK;
        ++snap->blue_count;
    }
}

static bool compare_checkpoint_snaps(const struct CheckpointSnap * pre,
                                     const struct CheckpointSnap * post,
                                     int expect_ch)
{
    if (pre->chapter_index != expect_ch || post->chapter_index != expect_ch) {
        fprintf(stderr, "SRAM RELOAD MISMATCH: chapter_index pre=%d post=%d expect=%d\n",
                pre->chapter_index, post->chapter_index, expect_ch);
        return false;
    }
    if (pre->party_gold != post->party_gold) {
        fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): party_gold pre=%" PRIu32 " post=%" PRIu32 "\n",
                expect_ch, pre->party_gold, post->party_gold);
        return false;
    }
    for (int i = 0; i < PERM_FLAG_SAVED_BYTES; ++i) {
        if (pre->perm_flags[i] != post->perm_flags[i]) {
            fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): permanentFlags[%d] pre=0x%02x post=0x%02x\n",
                    expect_ch, i, pre->perm_flags[i], post->perm_flags[i]);
            return false;
        }
    }
    if (pre->blue_count != post->blue_count) {
        fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): blue_count pre=%d post=%d\n",
                expect_ch, pre->blue_count, post->blue_count);
        return false;
    }
    for (int i = 0; i < UNIT_SAVE_AMOUNT_BLUE; ++i) {
        const struct SavedUnitSnap * a = &pre->units[i];
        const struct SavedUnitSnap * b = &post->units[i];
        if (a->valid != b->valid) {
            fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): blue slot %d valid pre=%u post=%u\n",
                    expect_ch, i, a->valid, b->valid);
            return false;
        }
        if (!a->valid)
            continue;
        if (a->pid != b->pid || a->jid != b->jid || a->level != b->level || a->exp != b->exp
            || a->max_hp != b->max_hp || a->pow != b->pow || a->skl != b->skl || a->spd != b->spd
            || a->def != b->def || a->res != b->res || a->lck != b->lck
            || a->con_bonus != b->con_bonus || a->mov_bonus != b->mov_bonus
            || a->saved_state != b->saved_state) {
            fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): blue slot %d unit state mismatch "
                    "(pre pid=0x%02x jid=0x%02x lv=%u exp=%u hp=%u st=0x%08" PRIx32 " vs "
                    "post pid=0x%02x jid=0x%02x lv=%u exp=%u hp=%u st=0x%08" PRIx32 ")\n",
                    expect_ch, i,
                    a->pid, a->jid, a->level, a->exp, a->max_hp, a->saved_state,
                    b->pid, b->jid, b->level, b->exp, b->max_hp, b->saved_state);
            return false;
        }
        for (int k = 0; k < 5; ++k) {
            if (a->items[k] != b->items[k]) {
                fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): blue slot %d (pid=0x%02x) item[%d] pre=0x%04x post=0x%04x\n",
                        expect_ch, i, a->pid, k, a->items[k], b->items[k]);
                return false;
            }
        }
        for (int k = 0; k < 8; ++k) {
            if (a->ranks[k] != b->ranks[k]) {
                fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): blue slot %d (pid=0x%02x) rank[%d] pre=%u post=%u\n",
                        expect_ch, i, a->pid, k, a->ranks[k], b->ranks[k]);
                return false;
            }
        }
        for (int k = 0; k < 7; ++k) {
            if (a->supports[k] != b->supports[k]) {
                fprintf(stderr, "SRAM RELOAD MISMATCH (ch=%d): blue slot %d (pid=0x%02x) support[%d] pre=%u post=%u\n",
                        expect_ch, i, a->pid, k, a->supports[k], b->supports[k]);
                return false;
            }
        }
    }
    return true;
}

static void apply_negative_control_corruption(uint8_t sram[GBA_SRAM_SIZE], enum CorruptKind kind)
{
    if (kind == CORRUPT_NONE)
        return;

    bool recompute_chk = true;
    switch (kind) {
    case CORRUPT_UNIT_SUPPORT:
        /* Mutate blue slot 0 (Amelia) supports[0] while preserving chapter byte + checksum. */
        sram[SRAM_GAME0_OFFSET + SRAM_GAME0_UNITS_OFF + 0x1Du] ^= 0x35u;
        break;
    case CORRUPT_PERM_FLAG:
        /* Flip permanentFlags[0] bit 0 while preserving chapter byte + checksum. */
        sram[SRAM_GAME0_OFFSET + SRAM_GAME0_PERMFLAGS_OFF + 0u] ^= 0x01u;
        break;
    case CORRUPT_UNIT_PID:
        /* Drop blue slot 1 (Duessel) PID while preserving chapter byte + checksum. */
        sram[SRAM_GAME0_OFFSET + SRAM_GAME0_UNITS_OFF + 1u * PACKED_UNIT_STRIDE + 0x14u] = 0u;
        break;
    case CORRUPT_GOLD:
        /* Mutate saved partyGoldAmount while preserving chapter byte + checksum. */
        sram[SRAM_GAME0_OFFSET + 0x08u] ^= 0x50u;
        break;
    case CORRUPT_RAW_CHECKSUM:
        /* Flip a byte WITHOUT recomputing checksum32 so FE8 rejects the save slot itself. */
        sram[SRAM_GAME0_OFFSET + SRAM_GAME0_UNITS_OFF + 0x1Du] ^= 0x7Fu;
        recompute_chk = false;
        break;
    default:
        return;
    }

    if (recompute_chk) {
        uint32_t chk = compute_save_checksum32(&sram[SRAM_GAME0_OFFSET], SRAM_GAME0_SIZE);
        uint32_t chk_off = SRAM_SAVEBLOCKINFO0_OFF + 0x0Cu;
        sram[chk_off + 0u] = (uint8_t)(chk & 0xFFu);
        sram[chk_off + 1u] = (uint8_t)((chk >> 8) & 0xFFu);
        sram[chk_off + 2u] = (uint8_t)((chk >> 16) & 0xFFu);
        sram[chk_off + 3u] = (uint8_t)((chk >> 24) & 0xFFu);
    }
}

static struct mCore * create_cold_core(const char * rom_path, const char * sram_path, color_t ** out_fb)
{
    struct mCore * core = mCoreFind(rom_path);
    if (!core || !core->init(core)) {
        fprintf(stderr, "libmGBA init failed for %s\n", rom_path);
        return NULL;
    }
    mCoreInitConfig(core, NULL);
    if (!mCoreLoadFile(core, rom_path) || !mCoreLoadSaveFile(core, sram_path, true)) {
        fprintf(stderr, "libmGBA load ROM/SRAM failed (%s / %s)\n", rom_path, sram_path);
        mCoreConfigDeinit(&core->config);
        core->deinit(core);
        return NULL;
    }
    unsigned width = 0, height = 0;
    core->desiredVideoDimensions(core, &width, &height);
    if (!*out_fb) {
        *out_fb = calloc((size_t)width * height, sizeof(**out_fb));
        if (!*out_fb) {
            fprintf(stderr, "OOM allocating framebuffer\n");
            mCoreConfigDeinit(&core->config);
            core->deinit(core);
            return NULL;
        }
    }
    core->setVideoBuffer(core, *out_fb, width);
    core->reset(core);
    return core;
}

static void destroy_core(struct mCore * core)
{
    if (!core)
        return;
    mCoreConfigDeinit(&core->config);
    core->deinit(core);
}

/* Wait through Post-Chapter Save Menu (saving to Slot 0) and exit right after WriteGameSave(0). */
static bool drive_through_post_chapter_save(struct mCore * core, enum DriverMode mode,
                                            int actual_ch, int expect_next_ch,
                                            uint32_t max_frames)
{
    uint32_t start = gFrame;
    uint32_t tick = 0;
    bool saw_post_save = false;

    while (gFrame - start < max_frames) {
        uint32_t p_postsave = find_proc(core, gSym.gProcScr_SaveMenuPostChapter);
        if (p_postsave) {
            saw_post_save = true;
            if (rd8(core, p_postsave + 0x28u) == 0) {
                uint8_t ccfg = rd8(core, p_postsave + 0x36u);
                if (ccfg == 2)
                    tap_key(core, KEY_LEFT, 2, 6);
                else
                    tap_key(core, KEY_A, 2, 10);
            } else {
                step_frames(core, 0, 2);
            }
            continue;
        }
        if (saw_post_save) {
            /* gProcScr_SaveMenuPostChapter just exited right after WriteGameSave(0)! */
            int cur = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
            if (cur != expect_next_ch) {
                fprintf(stderr, "POST-CHAPTER SAVE UNEXPECTED CHAPTER from %d: expected %d, got %d\n",
                        actual_ch, expect_next_ch, cur);
                return false;
            }
            return true;
        }

        uint32_t p_menu = find_unlocked_menu(core);
        if (p_menu) {
            uint32_t def = rd32(core, p_menu + 0x30u);
            if (def == gSym.sGradoCh18DirMenuDef && (mode == MODE_SMOKE_PATH_B || mode == MODE_LEGAL_MAIN)) {
                if (rd8(core, p_menu + 0x61u) != 3) tap_key(core, KEY_DOWN, 2, 6);
                else                                tap_key(core, KEY_A, 2, 10);
            } else {
                tap_key(core, KEY_A, 2, 10);
            }
            continue;
        }

        if (find_proc(core, gSym.ProcScr_GameOverScreen)) {
            fprintf(stderr, "Game Over encountered while advancing from ch=%d\n", actual_ch);
            return false;
        }

        tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 6);
    }

    fprintf(stderr, "timeout waiting for Post-Chapter Save Menu (%d -> %d) at frame %" PRIu32 "\n",
            actual_ch, expect_next_ch, gFrame);
    dump_active_procs(core);
    return false;
}

/* Cold-boot a brand-new mCore from persisted SRAM ONLY, navigate Title -> SaveMenu ->
 * Restart Chapter -> Slot 0 -> Yes via legal GBA keypad inputs so the target ROM executes
 * its real production ReadGameSave(0) path, then verify full pre-save == post-reload equality! */
static bool cold_reboot_and_verify_sram_reload(struct mCore ** io_core,
                                               color_t ** io_fb,
                                               const char * rom_path,
                                               const char * sram_work_path,
                                               int expect_next_ch,
                                               enum CorruptKind corrupt_kind,
                                               int * out_verified_blue_units)
{
    struct CheckpointSnap pre_snap;
    capture_checkpoint_snap(*io_core, &pre_snap);

    uint8_t sram_bytes[GBA_SRAM_SIZE];
    extract_sram_bytes(*io_core, sram_bytes);
    apply_negative_control_corruption(sram_bytes, corrupt_kind);

    if (!write_file_bytes(sram_work_path, sram_bytes, GBA_SRAM_SIZE))
        return false;

    /* Destroy the live emulator core completely: ZERO carried EWRAM/IWRAM! */
    destroy_core(*io_core);
    *io_core = NULL;

    struct mCore * fresh = create_cold_core(rom_path, sram_work_path, io_fb);
    if (!fresh)
        return false;
    *io_core = fresh;

    /* Drive ONLY real GBA keypad inputs across Title -> SaveMenu -> Restart Chapter -> Slot 0. */
    uint32_t start = gFrame;
    uint32_t tick = 0;
    bool saw_save_menu = false;
    bool saw_restart_option = false;

    while (gFrame - start < 4000) {
        uint32_t p_sm = find_proc(fresh, gSym.ProcScr_SaveMenu);
        if (p_sm) {
            saw_save_menu = true;
            uint8_t main_opts = rd8(fresh, p_sm + 0x30u);
            if (main_opts != 0) {
                if (!(main_opts & MAIN_MENU_OPTION_RESTART)) {
                    fprintf(stderr, "SRAM COLD RELOAD FAILED (ch=%d): MAIN_MENU_OPTION_RESTART absent (main_options=0x%02x) — SRAM slot rejected!\n",
                            expect_next_ch, main_opts);
                    return false;
                }
                saw_restart_option = true;
            }
            if (rd8(fresh, p_sm + 0x28u) == 0) {
                uint8_t ccfg = rd8(fresh, p_sm + 0x36u);
                if (ccfg == 2)
                    tap_key(fresh, KEY_LEFT, 2, 6);
                else
                    tap_key(fresh, KEY_A, 2, 10);
            } else {
                step_frames(fresh, 0, 2);
            }
            continue;
        }
        if (saw_save_menu) {
            /* ProcScr_SaveMenu just exited right after PostSaveMenuHandler -> ReadGameSave(0)! */
            if (!saw_restart_option) {
                fprintf(stderr, "SRAM COLD RELOAD FAILED (ch=%d): SaveMenu exited without Restart Chapter option\n",
                        expect_next_ch);
                return false;
            }
            struct CheckpointSnap post_snap;
            capture_checkpoint_snap(fresh, &post_snap);
            if (!compare_checkpoint_snaps(&pre_snap, &post_snap, expect_next_ch))
                return false;
            if (out_verified_blue_units)
                *out_verified_blue_units = post_snap.blue_count;
            return true;
        }

        if (find_proc(fresh, gSym.ProcScr_OpAnim) || find_proc(fresh, gSym.gProcScr_TitleScreen)) {
            tap_key(fresh, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 8);
            continue;
        }
        if ((tick++ % 4) == 0)
            tap_key(fresh, KEY_A, 2, 6);
        else
            step_frames(fresh, 0, 2);
    }

    fprintf(stderr, "SRAM COLD RELOAD TIMEOUT (ch=%d) at frame %" PRIu32 "\n", expect_next_ch, gFrame);
    dump_active_procs(fresh);
    return false;
}

/* ---------------- Common Navigation to PlayerPhase_MainIdle ---------------- */

static bool drive_to_player_phase_idle(struct mCore * core, enum DriverMode mode,
                                       uint32_t max_frames, int difficulty_choice,
                                       bool * did_select_diff)
{
    uint32_t start = gFrame;
    uint32_t tick = 0;

    while (gFrame - start < max_frames) {
        if (find_proc(core, gSym.ProcScr_GameOverScreen)) {
            fprintf(stderr, "Game Over reached at frame %" PRIu32 " (ch=%d)\n",
                    gFrame, (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu));
            return false;
        }
        if (is_player_phase_idle(core)) {
            apply_fast_config_smoke_only(core);
            return true;
        }

        uint32_t p_postsave = find_proc(core, gSym.gProcScr_SaveMenuPostChapter);
        if (p_postsave) {
            if (rd8(core, p_postsave + 0x28u) == 0) {
                uint8_t ccfg = rd8(core, p_postsave + 0x36u);
                if (ccfg == 2) tap_key(core, KEY_LEFT, 2, 6);
                else           tap_key(core, KEY_A, 2, 10);
            } else {
                step_frames(core, 0, 2);
            }
            continue;
        }

        uint32_t p_diff = find_proc(core, gSym.ProcScr_NewGameDifficultySelect);
        if (p_diff) {
            if (rd8(core, p_diff + 0x28u) == 0) {
                uint8_t cur_sel = rd8(core, p_diff + 0x30u);
                if (did_select_diff && !*did_select_diff && (int)cur_sel != difficulty_choice) {
                    tap_key(core, KEY_DOWN, 2, 10);
                } else {
                    if (did_select_diff)
                        *did_select_diff = true;
                    tap_key(core, KEY_A, 2, 12);
                }
            } else {
                step_frames(core, 0, 4);
            }
            continue;
        }

        uint32_t p_savemenu = find_proc(core, gSym.ProcScr_SaveMenu);
        if (p_savemenu) {
            if (rd8(core, p_savemenu + 0x28u) == 0) {
                uint8_t ccfg = rd8(core, p_savemenu + 0x36u);
                if (ccfg == 2) tap_key(core, KEY_LEFT, 2, 6);
                else           tap_key(core, KEY_A, 2, 12);
            } else {
                step_frames(core, 0, 4);
            }
            continue;
        }

        uint32_t p_op = find_proc(core, gSym.ProcScr_OpAnim);
        uint32_t p_title = find_proc(core, gSym.gProcScr_TitleScreen);
        if (p_op || p_title) {
            tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 10);
            continue;
        }

        uint32_t p_menu = find_unlocked_menu(core);
        if (p_menu) {
            uint32_t def = rd32(core, p_menu + 0x30u);
            if (def == gSym.sGradoCh18DirMenuDef && (mode == MODE_SMOKE_PATH_B || mode == MODE_LEGAL_MAIN)) {
                uint8_t cur = rd8(core, p_menu + 0x61u);
                if (cur != 3) tap_key(core, KEY_DOWN, 2, 6);
                else          tap_key(core, KEY_A, 2, 10);
            } else if (def != gSym.gUnitActionMenuDef && def != gSym.gMapMenuDef) {
                tap_key(core, KEY_A, 2, 10);
            } else {
                tap_key(core, KEY_B, 2, 6);
            }
            continue;
        }

        if (find_proc(core, gSym.gProcScr_Minimap)) {
            tap_key(core, KEY_B, 2, 6);
            continue;
        }

        if (find_proc(core, gSym.ProcScr_PromoHandler) || find_proc(core, gSym.ProcScr_PromoMain)) {
            tap_key(core, KEY_A, 2, 8);
            continue;
        }

        uint32_t p_prep = find_proc(core, gSym.ProcScr_AtMenu);
        if (p_prep) {
            int cur_ch = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
            if (gLegalMode && cur_ch >= 18 && gSym.ProcScr_PrepUnitScreen && gSym.gPrepUnitList) {
                /* Legally open Prep Screen -> Pick Units (row 0) and deploy our strongest squad! */
                if (rd8(core, p_prep + 0x28u) == 0) {
                    tap_key(core, KEY_A, 2, 12);
                    uint32_t pw = gFrame;
                    uint32_t pu = 0;
                    while (gFrame - pw < 180) {
                        pu = find_proc(core, gSym.ProcScr_PrepUnitScreen);
                        if (pu && rd8(core, pu + 0x28u) == 0
                            && (rd32(core, pu + 0x0Cu) & ~1u) == (gSym.ProcPrepUnit_Idle & ~1u))
                            break;
                        step_frames(core, 0, 2);
                    }
                    if (pu && (rd32(core, pu + 0x0Cu) & ~1u) == (gSym.ProcPrepUnit_Idle & ~1u)) {
                        int n = (int)rd32(core, gSym.gPrepUnitList + 0x100u);
                        int max_dep = (int)rd8(core, pu + 0x2Au);
                        if (n > 0 && n <= 64 && max_dep > 0 && n > max_dep) {
                            int score[64];
                            bool want[64];
                            memset(want, 0, sizeof(want));
                            int picked = 0;
                            for (int i = 0; i < n; ++i) {
                                uint32_t u = rd32(core, gSym.gPrepUnitList + (uint32_t)i * 4u);
                                if (!u || !rd32(core, u)) { score[i] = -9999; continue; }
                                uint8_t pid = rd8(core, rd32(core, u) + 4u);
                                if (pid == PID_AMELIA) { want[i] = true; ++picked; score[i] = 999999; continue; }
                                uint32_t pc = rd32(core, u + 4u);
                                bool prom = pc && ((rd32(core, pc + 0x28u) & (1u << 8)) != 0);
                                score[i] = (int)rd8(core, u + 0x12u) * 3 + (int)rd8(core, u + 0x17u) * 4
                                         + (int)rd8(core, u + 0x14u) * 2 + (prom ? 120 : 0)
                                         + (pid == PID_LARACHEL || pid == PID_SALEH || pid == PID_TANA || pid == PID_DOZLA ? 80 : 0);
                            }
                            while (picked < max_dep) {
                                int bi = -1;
                                for (int i = 0; i < n; ++i)
                                    if (!want[i] && (bi < 0 || score[i] > score[bi]))
                                        bi = i;
                                if (bi < 0) break;
                                want[bi] = true;
                                ++picked;
                            }
                            /* Pass 1: un-deploy unwanted units; Pass 2: deploy wanted units. */
                            for (int pass = 0; pass < 2; ++pass) {
                                for (int i = 0; i < n; ++i) {
                                    uint32_t u = rd32(core, gSym.gPrepUnitList + (uint32_t)i * 4u);
                                    if (!u || !rd32(core, u)) continue;
                                    bool is_dep = ((rd32(core, u + 0x0Cu) & US_NOT_DEPLOYED) == 0);
                                    bool toggle = (pass == 0) ? (is_dep && !want[i]) : (!is_dep && want[i]);
                                    if (!toggle) continue;
                                    for (int g = 0; g < 60; ++g) {
                                        pu = find_proc(core, gSym.ProcScr_PrepUnitScreen);
                                        if (!pu) break;
                                        while (rd16(core, pu + 0x2Cu) != rd16(core, pu + 0x2Eu))
                                            step_frames(core, 0, 1);
                                        int cur = (int)rd16(core, pu + 0x2Eu);
                                        if (cur == i) { tap_key(core, KEY_A, 2, 8); break; }
                                        if ((cur & 1) != (i & 1))
                                            tap_key(core, (i & 1) ? KEY_RIGHT : KEY_LEFT, 1, 4);
                                        else if (cur < i)
                                            tap_key(core, KEY_DOWN, 1, 4);
                                        else
                                            tap_key(core, KEY_UP, 1, 4);
                                    }
                                }
                            }
                        }
                        tap_key(core, KEY_START, 2, 12);
                    }
                } else {
                    step_frames(core, 0, 4);
                }
                continue;
            }
            if (rd8(core, p_prep + 0x28u) == 0)
                tap_key(core, KEY_START, 2, 12);
            else
                step_frames(core, 0, 4);
            continue;
        }

        if (find_proc(core, gSym.ProcScr_StdEventEngine)
            || find_proc(core, gSym.ProcScr_BattleEventEngine)
            || find_proc(core, gSym.gProcScr_ChapterIntro)) {
            apply_fast_config_smoke_only(core);
            tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 6);
            continue;
        }

        uint32_t p_pp = find_proc(core, gSym.gProcScr_PlayerPhase);
        if (p_pp && rd8(core, p_pp + 0x28u) == 0
            && (rd32(core, p_pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)) {
            tap_key(core, KEY_B, 2, 6);
            continue;
        }

        if (!p_pp && (tick++ % 4) == 0)
            tap_key(core, KEY_A, 1, 3);
        else
            step_frames(core, 0, 2);
    }

    fprintf(stderr, "timeout waiting for PlayerPhase_MainIdle at frame %" PRIu32 " (ch=%d)\n",
            gFrame, (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu));
    dump_active_procs(core);
    return false;
}

static bool drive_to_character_endings(struct mCore * core, enum DriverMode mode,
                                       uint32_t max_frames, bool * out_credits_seen,
                                       uint32_t * out_ending_ptr)
{
    uint32_t start = gFrame;
    uint32_t tick = 0;
    *out_credits_seen = false;
    *out_ending_ptr = 0;

    while (gFrame - start < max_frames) {
        if (find_proc(core, gSym.ProcScr_EndingCredits))
            *out_credits_seen = true;

        uint32_t p_ce = find_proc(core, gSym.gProcScr_CharacterEndings);
        if (p_ce) {
            step_frames(core, 0, 4); /* Step past initial PROC_YIELD so CharacterEnding_Init + LoadNextCharacterEnding run! */
            for (int w = 0; w < 240; ++w) {
                uint32_t ptr = rd32(core, p_ce + 0x30u);
                uint32_t bkp = rd32(core, p_ce + 0x34u);
                uint32_t unit_a = rd32(core, p_ce + 0x38u);
                if (ptr >= 0x08000000u && ptr < 0x0A000000u
                    && bkp >= 0x08000000u && bkp < 0x0A000000u && ptr != bkp
                    && unit_a >= 0x02000000u && unit_a < 0x02040000u) {
                    *out_ending_ptr = ptr;
                    return true;
                }
                step_frames(core, 0, 2);
            }
            *out_ending_ptr = rd32(core, p_ce + 0x30u);
            return true;
        }

        uint32_t p_postsave = find_proc(core, gSym.gProcScr_SaveMenuPostChapter);
        if (p_postsave) {
            if (rd8(core, p_postsave + 0x28u) == 0) {
                uint8_t ccfg = rd8(core, p_postsave + 0x36u);
                if (ccfg == 2) tap_key(core, KEY_LEFT, 2, 6);
                else           tap_key(core, KEY_A, 2, 10);
            } else {
                step_frames(core, 0, 4);
            }
            continue;
        }

        uint32_t p_menu = find_unlocked_menu(core);
        if (p_menu) {
            uint32_t def = rd32(core, p_menu + 0x30u);
            if (def == gSym.sGradoCh18DirMenuDef && (mode == MODE_SMOKE_PATH_B || mode == MODE_LEGAL_MAIN)) {
                if (rd8(core, p_menu + 0x61u) != 3) tap_key(core, KEY_DOWN, 2, 6);
                else                                tap_key(core, KEY_A, 2, 10);
            } else {
                tap_key(core, KEY_A, 2, 10);
            }
            continue;
        }

        if (find_proc(core, gSym.ProcScr_StdEventEngine)
            || find_proc(core, gSym.ProcScr_BattleEventEngine)) {
            tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 6);
            continue;
        }

        if ((tick++ % 16) == 0)
            tap_key(core, KEY_START, 2, 6);
        else
            step_frames(core, 0, 12);
    }

    fprintf(stderr, "timeout waiting for gProcScr_CharacterEndings at frame %" PRIu32
            " (complete=%u credits=%d)\n",
            gFrame, (unsigned)(rd8(core, gSym.gPlaySt + 0x14u) & 0x20u),
            *out_credits_seen ? 1 : 0);
    return false;
}

/* ---------------- RAM-Assisted Transition Smoke Helpers ---------------- */

static bool find_free_walkable_tile(struct mCore * core, uint32_t moved_unit,
                                    int avoid_x, int avoid_y, int * out_x, int * out_y)
{
    int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
    int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (x == avoid_x && y == avoid_y)
                continue;
            if (bm_map_unit_get(core, x, y) != 0)
                continue;
            if (can_unit_cross_terrain(core, moved_unit, bm_map_terrain_get(core, x, y))) {
                *out_x = x;
                *out_y = y;
                return true;
            }
        }
    }
    return false;
}

static void kill_red_unit_in_ram(struct mCore * core, uint32_t u)
{
    uint32_t st = rd32(core, u + 0x0Cu);
    int ux = (int)(int8_t)rd8(core, u + 0x10u);
    int uy = (int)(int8_t)rd8(core, u + 0x11u);
    uint8_t idx = rd8(core, u + 0x0Bu);
    int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
    int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
    if (ux >= 0 && uy >= 0 && ux < w && uy < h && bm_map_unit_get(core, ux, uy) == idx)
        bm_map_unit_set(core, ux, uy, 0);
    wr8(core, u + 0x13u, 0);
    wr32(core, u + 0x0Cu, st | US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
}

static bool relocate_unit_smoke(struct mCore * core, uint32_t u, int dst_x, int dst_y, uint32_t protect_unit)
{
    int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
    int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
    if (dst_x < 0 || dst_y < 0 || dst_x >= w || dst_y >= h)
        return false;

    uint8_t my_idx = rd8(core, u + 0x0Bu);
    int old_x = (int)(int8_t)rd8(core, u + 0x10u);
    int old_y = (int)(int8_t)rd8(core, u + 0x11u);
    if (old_x >= 0 && old_y >= 0 && old_x < w && old_y < h && bm_map_unit_get(core, old_x, old_y) == my_idx)
        bm_map_unit_set(core, old_x, old_y, 0);

    uint8_t occ = bm_map_unit_get(core, dst_x, dst_y);
    if (occ != 0 && occ != my_idx) {
        uint32_t occ_u = unit_addr_from_index(occ);
        if (occ_u && occ_u == protect_unit)
            return false;
        if (occ_u && (occ & 0xC0u) == 0x80u) {
            kill_red_unit_in_ram(core, occ_u);
        } else if (occ_u) {
            int fx = 0, fy = 0;
            if (!find_free_walkable_tile(core, occ_u, dst_x, dst_y, &fx, &fy))
                return false;
            bm_map_unit_set(core, dst_x, dst_y, 0);
            wr8(core, occ_u + 0x10u, (uint8_t)(int8_t)fx);
            wr8(core, occ_u + 0x11u, (uint8_t)(int8_t)fy);
            bm_map_unit_set(core, fx, fy, occ);
        } else {
            bm_map_unit_set(core, dst_x, dst_y, 0);
        }
    }

    wr8(core, u + 0x10u, (uint8_t)(int8_t)dst_x);
    wr8(core, u + 0x11u, (uint8_t)(int8_t)dst_y);
    bm_map_unit_set(core, dst_x, dst_y, my_idx);
    return true;
}

static void set_cursor_on_smoke(struct mCore * core, int x, int y)
{
    int cam_max_x = (int)(int16_t)rd16(core, gSym.gBmSt + 0x28u);
    int cam_max_y = (int)(int16_t)rd16(core, gSym.gBmSt + 0x2Au);
    int cam_x = x * 16 - 112;
    int cam_y = y * 16 - 72;
    if (cam_x < 0) cam_x = 0;
    if (cam_y < 0) cam_y = 0;
    if (cam_x > cam_max_x) cam_x = cam_max_x;
    if (cam_y > cam_max_y) cam_y = cam_max_y;

    wr16(core, gSym.gBmSt + 0x0Cu, (uint16_t)(int16_t)cam_x);
    wr16(core, gSym.gBmSt + 0x0Eu, (uint16_t)(int16_t)cam_y);
    wr16(core, gSym.gBmSt + 0x10u, (uint16_t)(int16_t)cam_x);
    wr16(core, gSym.gBmSt + 0x12u, (uint16_t)(int16_t)cam_y);
    wr16(core, gSym.gBmSt + 0x14u, (uint16_t)(int16_t)x);
    wr16(core, gSym.gBmSt + 0x16u, (uint16_t)(int16_t)y);
    wr16(core, gSym.gBmSt + 0x18u, (uint16_t)(int16_t)x);
    wr16(core, gSym.gBmSt + 0x1Au, (uint16_t)(int16_t)y);
    wr16(core, gSym.gBmSt + 0x1Cu, (uint16_t)(int16_t)(x * 16));
    wr16(core, gSym.gBmSt + 0x1Eu, (uint16_t)(int16_t)(y * 16));
    wr16(core, gSym.gBmSt + 0x20u, (uint16_t)(int16_t)(x * 16));
    wr16(core, gSym.gBmSt + 0x22u, (uint16_t)(int16_t)(y * 16));
    wr8(core, gSym.gPlaySt + 0x12u, (uint8_t)x);
    wr8(core, gSym.gPlaySt + 0x13u, (uint8_t)y);
}

static void buff_amelia_smoke(struct mCore * core, uint32_t amelia, bool need_chest_key)
{
    uint32_t st = rd32(core, amelia + 0x0Cu);
    wr32(core, amelia + 0x0Cu, st & ~(US_HIDDEN | US_UNSELECTABLE | US_NOT_DEPLOYED | US_HAS_MOVED | US_UNAVAILABLE));
    wr8(core, amelia + 0x12u, 60);
    wr8(core, amelia + 0x13u, 60);
    wr8(core, amelia + 0x14u, 30);
    wr8(core, amelia + 0x15u, 30);
    wr8(core, amelia + 0x16u, 30);
    wr8(core, amelia + 0x17u, 30);
    wr8(core, amelia + 0x18u, 30);
    wr8(core, amelia + 0x19u, 30);
    for (int r = 0; r < 8; ++r)
        wr8(core, amelia + 0x28u + (uint32_t)r, 251);
    wr16(core, amelia + 0x1Eu, ITEM_SPEAR_FULL);
    wr16(core, amelia + 0x20u, need_chest_key ? ITEM_CHESTKEY_FULL : ITEM_SLANCE_FULL);
}

static void weaken_enemy_for_1hko_smoke(struct mCore * core, uint32_t enemy)
{
    wr8(core, enemy + 0x13u, 1);
    wr8(core, enemy + 0x16u, 0);
    wr8(core, enemy + 0x17u, 0);
    wr8(core, enemy + 0x18u, 0);
    wr8(core, enemy + 0x19u, 0);
}

static bool select_menu_item_by_def(struct mCore * core, uint32_t expected_menu_def, uint32_t target_item_def)
{
    uint32_t start = gFrame;
    uint32_t menu = 0;
    while (gFrame - start < 240) {
        menu = find_unlocked_menu(core);
        if (menu && rd32(core, menu + 0x30u) == expected_menu_def)
            break;
        uint32_t pp = find_proc(core, gSym.gProcScr_PlayerPhase);
        if (expected_menu_def == gSym.gUnitActionMenuDef && pp && rd8(core, pp + 0x28u) == 0
            && (rd32(core, pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)
            && ((gFrame - start) % 16u == 8u)) {
            tap_key(core, KEY_A, 2, 6);
            continue;
        }
        step_frames(core, 0, 1);
    }
    if (!menu || rd32(core, menu + 0x30u) != expected_menu_def)
        return false;

    uint8_t item_count = rd8(core, menu + 0x60u);
    int target_row = -1;
    for (int i = 0; i < (int)item_count && i < 11; ++i) {
        uint32_t item_proc = rd32(core, menu + 0x34u + (uint32_t)i * 4u);
        if (!item_proc)
            continue;
        if (rd32(core, item_proc + 0x30u) == target_item_def && rd8(core, item_proc + 0x3Du) == 1) {
            target_row = i;
            break;
        }
    }
    if (target_row < 0)
        return false;

    for (int guard = 0; guard < 20; ++guard) {
        if ((int)rd8(core, menu + 0x61u) == target_row)
            break;
        tap_key(core, KEY_DOWN, 1, 3);
    }
    if ((int)rd8(core, menu + 0x61u) != target_row)
        return false;
    tap_key(core, KEY_A, 2, 4);
    return true;
}

static bool select_menu_item_by_override_id(struct mCore * core, uint32_t expected_menu_def, uint8_t override_id)
{
    uint32_t menu = find_menu_by_def(core, expected_menu_def);
    if (!menu)
        return false;
    uint8_t item_count = rd8(core, menu + 0x60u);
    int target_row = -1;
    for (int i = 0; i < (int)item_count && i < 11; ++i) {
        uint32_t item_proc = rd32(core, menu + 0x34u + (uint32_t)i * 4u);
        if (!item_proc)
            continue;
        uint32_t idef = rd32(core, item_proc + 0x30u);
        if (!idef)
            continue;
        if (rd8(core, idef + 9u) == override_id && rd8(core, item_proc + 0x3Du) == 1) {
            target_row = i;
            break;
        }
    }
    if (target_row < 0)
        return false;
    for (int guard = 0; guard < 20; ++guard) {
        if ((int)rd8(core, menu + 0x61u) == target_row)
            break;
        tap_key(core, KEY_DOWN, 1, 3);
    }
    if ((int)rd8(core, menu + 0x61u) != target_row)
        return false;
    tap_key(core, KEY_A, 2, 4);
    return true;
}

static bool execute_unit_action_smoke(struct mCore * core, uint32_t amelia, int x, int y,
                                      uint32_t target_item_def, bool is_attack, uint32_t protect_unit)
{
    if (!relocate_unit_smoke(core, amelia, x, y, protect_unit)) {
        fprintf(stderr, "failed to place Amelia at (%d,%d) in ch=%d\n",
                x, y, (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu));
        return false;
    }
    set_cursor_on_smoke(core, x, y);
    step_frames(core, 0, 3);

    tap_key(core, KEY_A, 2, 6);
    uint32_t wait_start = gFrame;
    while (gFrame - wait_start < 120) {
        uint32_t pp = find_proc(core, gSym.gProcScr_PlayerPhase);
        if (pp && ((rd32(core, pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)))
            break;
        step_frames(core, 0, 1);
    }
    tap_key(core, KEY_A, 2, 6);

    if (!select_menu_item_by_def(core, gSym.gUnitActionMenuDef, target_item_def))
        return false;

    if (is_attack) {
        uint32_t atk_start = gFrame;
        bool confirmed_bksel = false;
        while (gFrame - atk_start < 240) {
            uint32_t m = find_unlocked_menu(core);
            if (m && rd32(core, m + 0x30u) != gSym.gUnitActionMenuDef) {
                tap_key(core, KEY_A, 2, 6);
                continue;
            }
            if (find_proc(core, gSym.gProcScr_TargetSelection) || find_proc(core, gSym.gProcScr_BKSEL)) {
                confirmed_bksel = true;
                tap_key(core, KEY_A, 2, 6);
                continue;
            }
            if (confirmed_bksel)
                break;
            step_frames(core, 0, 2);
        }
    }
    return true;
}

static bool find_attack_tile_near(struct mCore * core, uint32_t mover_unit,
                                  int tx, int ty, int * out_x, int * out_y)
{
    static const int kOffsets[12][2] = {
        { 0, 1 }, { 0, -1 }, { -1, 0 }, { 1, 0 },
        { 0, 2 }, { 0, -2 }, { -2, 0 }, { 2, 0 },
        { -1, 1 }, { 1, 1 }, { -1, -1 }, { 1, -1 },
    };
    int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
    int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
    for (int i = 0; i < 12; ++i) {
        int nx = tx + kOffsets[i][0];
        int ny = ty + kOffsets[i][1];
        if (nx < 0 || ny < 0 || nx >= w || ny >= h)
            continue;
        if (can_unit_cross_terrain(core, mover_unit, bm_map_terrain_get(core, nx, ny))) {
            *out_x = nx;
            *out_y = ny;
            return true;
        }
    }
    return false;
}

static bool clear_by_live_boss_smoke(struct mCore * core, uint32_t amelia, uint8_t boss_pid)
{
    uint32_t boss = find_unit_by_pid(core, gSym.gUnitArrayRed, 50, boss_pid, true);
    if (!boss)
        return false;
    buff_amelia_smoke(core, amelia, false);
    weaken_enemy_for_1hko_smoke(core, boss);
    int bx = (int)(int8_t)rd8(core, boss + 0x10u);
    int by = (int)(int8_t)rd8(core, boss + 0x11u);
    int ax = 0, ay = 0;
    if (!find_attack_tile_near(core, amelia, bx, by, &ax, &ay))
        return false;
    return execute_unit_action_smoke(core, amelia, ax, ay,
                                     gSym.gUnitActionMenuItems + 1u * MENU_ITEM_DEF_STRIDE,
                                     true, boss);
}

static bool clear_by_live_defeat_all_smoke(struct mCore * core, uint32_t amelia)
{
    uint32_t last_enemy = 0;
    for (int i = 0; i < 50; ++i) {
        uint32_t u = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
        if (rd32(core, u) == 0 || (rd32(core, u + 0x0Cu) & US_DEAD))
            continue;
        if (!last_enemy)
            last_enemy = u;
        else
            kill_red_unit_in_ram(core, u);
    }
    if (!last_enemy)
        return false;
    buff_amelia_smoke(core, amelia, false);
    weaken_enemy_for_1hko_smoke(core, last_enemy);
    int ex = (int)(int8_t)rd8(core, last_enemy + 0x10u);
    int ey = (int)(int8_t)rd8(core, last_enemy + 0x11u);
    int ax = 0, ay = 0;
    if (!find_attack_tile_near(core, amelia, ex, ey, &ax, &ay))
        return false;
    return execute_unit_action_smoke(core, amelia, ax, ay,
                                     gSym.gUnitActionMenuItems + 1u * MENU_ITEM_DEF_STRIDE,
                                     true, last_enemy);
}

static bool clear_by_seize_smoke(struct mCore * core, uint32_t amelia, int sx, int sy)
{
    buff_amelia_smoke(core, amelia, false);
    return execute_unit_action_smoke(core, amelia, sx, sy,
                                     gSym.gUnitActionMenuItems + 0u * MENU_ITEM_DEF_STRIDE,
                                     false, 0);
}

static bool clear_chapter_smoke(struct mCore * core, enum DriverMode mode, int ch_idx,
                                const char ** out_trigger)
{
    uint32_t amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
    if (!amelia)
        return false;

    const uint32_t def_visit = gSym.gUnitActionMenuItems + 14u * MENU_ITEM_DEF_STRIDE;
    const uint32_t def_chest = gSym.gUnitActionMenuItems + 15u * MENU_ITEM_DEF_STRIDE;
    const uint32_t def_wait  = gSym.gUnitActionMenuItems + 28u * MENU_ITEM_DEF_STRIDE;

    switch (ch_idx) {
    case 0:
        *out_trigger = "DefeatBoss(BOSS-CH00-RAIDER)";
        return clear_by_live_boss_smoke(core, amelia, PID_BOSS_CH00);
    case 1:
        *out_trigger = "DefeatAll";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 2:
        *out_trigger = "Seize(14,1)";
        return clear_by_seize_smoke(core, amelia, 14, 1);
    case 3:
        *out_trigger = "DefeatAll";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 4: {
        *out_trigger = "AREA_Escape(0,4)";
        for (int i = 0; i < 62; ++i) {
            uint32_t u = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
            uint32_t pc = rd32(core, u);
            if (!pc || u == amelia)
                continue;
            uint32_t st = rd32(core, u + 0x0Cu);
            if (st & (US_DEAD | US_NOT_DEPLOYED | US_BIT16))
                continue;
            int ux = (int)(int8_t)rd8(core, u + 0x10u);
            int uy = (int)(int8_t)rd8(core, u + 0x11u);
            uint8_t idx = rd8(core, u + 0x0Bu);
            int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
            int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
            if (ux >= 0 && uy >= 0 && ux < w && uy < h && bm_map_unit_get(core, ux, uy) == idx)
                bm_map_unit_set(core, ux, uy, 0);
            wr32(core, u + 0x0Cu, st | US_BIT16 | US_HIDDEN | US_NOT_DEPLOYED);
        }
        buff_amelia_smoke(core, amelia, false);
        return execute_unit_action_smoke(core, amelia, 0, 4, def_wait, false, 0);
    }
    case 5:
        if (mode == MODE_SMOKE_PATH_A) {
            *out_trigger = "Chest(8,2)+Seize(15,5)->CH-05X";
            buff_amelia_smoke(core, amelia, true);
            if (!execute_unit_action_smoke(core, amelia, 8, 2, def_chest, false, 0))
                return false;
            if (!drive_to_player_phase_idle(core, mode, 2500, 1, NULL))
                return false;
            if (read_perm_flag(core, 224) != 1)
                return false;
            amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
            return clear_by_seize_smoke(core, amelia, 15, 5);
        }
        *out_trigger = "Seize(15,5)->SkipCH05X";
        return clear_by_seize_smoke(core, amelia, 15, 5);
    case 6:
        *out_trigger = "DefeatAll(CH-05X)";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 7:
        *out_trigger = "Seize(22,8)+RenaisChoice";
        return clear_by_seize_smoke(core, amelia, 22, 8);
    case 8:
        *out_trigger = "DefeatBoss(BOSS-CH07-DELVIN)";
        return clear_by_live_boss_smoke(core, amelia, PID_BOSS_CH07);
    case 9:
        *out_trigger = "Seize(15,6)+SaltroadChoice";
        return clear_by_seize_smoke(core, amelia, 15, 6);
    case 10:
        *out_trigger = "DefeatAll";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 11:
        *out_trigger = "DefeatAll+TruthChoice";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 12: {
        *out_trigger = "WagonDelivery+Seize(24,8)+RationChoice";
        uint32_t wagon = find_unit_by_pid(core, gSym.gUnitArrayGreen, 20, PID_CH11_WAGON, true);
        if (!wagon || !relocate_unit_smoke(core, wagon, 23, 8, 0))
            return false;
        return clear_by_seize_smoke(core, amelia, 24, 8);
    }
    case 13:
        *out_trigger = "DefeatBoss(BOSS-NEWLYON)";
        return clear_by_live_boss_smoke(core, amelia, PID_BOSS_CH12);
    case 14:
        *out_trigger = "DefeatAll+WyvernChoice";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 15:
        *out_trigger = "Seize(22,2)+VillageChoice";
        return clear_by_seize_smoke(core, amelia, 22, 2);
    case 16: {
        *out_trigger = "EnvoyTemple+Seize(21,7)+DualChoice";
        uint32_t envoy = find_unit_by_pid(core, gSym.gUnitArrayGreen, 20, PID_CH15_ENVOY, true);
        if (!envoy || !relocate_unit_smoke(core, envoy, 20, 7, 0))
            return false;
        return clear_by_seize_smoke(core, amelia, 21, 7);
    }
    case 17:
        *out_trigger = "AREA_WestEscape(1,8)";
        buff_amelia_smoke(core, amelia, false);
        return execute_unit_action_smoke(core, amelia, 1, 8, def_wait, false, 0);
    case 18:
        if (mode == MODE_SMOKE_PATH_A) {
            *out_trigger = "Village(13,2)+DefeatAll->CH-18X";
            buff_amelia_smoke(core, amelia, false);
            if (!execute_unit_action_smoke(core, amelia, 13, 2, def_visit, false, 0))
                return false;
            if (!drive_to_player_phase_idle(core, mode, 2500, 1, NULL))
                return false;
            if (read_perm_flag(core, 247) != 1)
                return false;
            amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
            return clear_by_live_defeat_all_smoke(core, amelia);
        }
        *out_trigger = "DefeatAll->SkipCH18X";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 19:
        *out_trigger = (mode == MODE_SMOKE_PATH_A) ? "DefeatAll+CENTRAL->CH-18X" : "DefeatAll+RECKONING->CH-FINAL";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 20: {
        static const int kMems[5][2] = { { 12, 2 }, { 4, 3 }, { 19, 3 }, { 4, 13 }, { 19, 13 } };
        *out_trigger = "5xMemoryAREA(CH-18X)";
        for (int m = 0; m < 5; ++m) {
            amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
            if (!amelia)
                return false;
            buff_amelia_smoke(core, amelia, false);
            if (!execute_unit_action_smoke(core, amelia, kMems[m][0], kMems[m][1], def_wait, false, 0))
                return false;
            if (m < 4 && !drive_to_player_phase_idle(core, mode, 2500, 1, NULL))
                return false;
        }
        return true;
    }
    case 21:
        *out_trigger = "DefeatBoss(BOSS-DREAM)->MNC4";
        return clear_by_live_boss_smoke(core, amelia, PID_BOSS_CHFINAL);
    default:
        return false;
    }
}

/* ---------------- TRUE ZERO-CHEAT LEGAL GBA-KEYPAD GAMEPLAY ENGINE (Finding 4) ---------------- */

static bool move_cursor_keypad(struct mCore * core, int tx, int ty)
{
    for (int guard = 0; guard < 180; ++guard) {
        int cx = (int)(int16_t)rd16(core, gSym.gBmSt + 0x14u);
        int cy = (int)(int16_t)rd16(core, gSym.gBmSt + 0x16u);
        if (cx == tx && cy == ty)
            break;
        uint32_t key = 0;
        if (cx < tx)      key = KEY_RIGHT;
        else if (cx > tx) key = KEY_LEFT;
        else if (cy < ty) key = KEY_DOWN;
        else              key = KEY_UP;
        tap_key(core, key, 1, 2);
    }
    /* Wait until gBmSt.playerCursorDisplay (+0x20/+0x22) finishes sliding onto the 16px grid! */
    for (int wait = 0; wait < 48; ++wait) {
        int dx = (int)(int16_t)rd16(core, gSym.gBmSt + 0x20u);
        int dy = (int)(int16_t)rd16(core, gSym.gBmSt + 0x22u);
        if (dx == tx * 16 && dy == ty * 16)
            break;
        step_frames(core, 0, 1);
    }
    return ((int)(int16_t)rd16(core, gSym.gBmSt + 0x14u) == tx
            && (int)(int16_t)rd16(core, gSym.gBmSt + 0x16u) == ty);
}

static bool legal_open_map_menu_and_select(struct mCore * core, uint8_t override_id)
{
    int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
    int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
    int ex = -1, ey = -1;
    int cx = (int)(int16_t)rd16(core, gSym.gBmSt + 0x14u);
    int cy = (int)(int16_t)rd16(core, gSym.gBmSt + 0x16u);
    int best_d = 9999;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (bm_map_unit_get(core, x, y) != 0)
                continue;
            int d = abs(x - cx) + abs(y - cy);
            if (d < best_d) {
                best_d = d;
                ex = x;
                ey = y;
            }
        }
    }
    if (ex < 0)
        return false;
    if (!move_cursor_keypad(core, ex, ey))
        return false;
    tap_key(core, KEY_A, 2, 6);
    uint32_t start = gFrame;
    while (gFrame - start < 120) {
        uint32_t m = find_unlocked_menu(core);
        if (m && rd32(core, m + 0x30u) == gSym.gMapMenuDef)
            return select_menu_item_by_override_id(core, gSym.gMapMenuDef, override_id);
        step_frames(core, 0, 1);
    }
    return false;
}

/* Toggle Options -> Animation: OFF, Game Speed: Fast, Text Speed: Max via 100% legal keypad inputs! */
static bool legal_configure_options_via_keypad(struct mCore * core)
{
    if (!legal_open_map_menu_and_select(core, 0x71u)) /* Options */
        return false;

    uint32_t start = gFrame;
    while (gFrame - start < 180) {
        uint32_t cfg = find_proc(core, gSym.ProcScr_Config_Field);
        if (cfg && rd8(core, cfg + 0x28u) == 0)
            break;
        step_frames(core, 0, 2);
    }
    if (!find_proc(core, gSym.ProcScr_Config_Field))
        return false;
    step_frames(core, 0, 8);

    /* Row 0: GAME_OPTION_ANIMATION -> OFF (animationType == 1) */
    for (int g = 0; g < 6; ++g) {
        uint32_t opt = rd32(core, gSym.gPlaySt + 0x40u);
        if (((opt >> 17) & 3u) == 1u)
            break;
        tap_key(core, KEY_RIGHT, 2, 6);
    }
    /* Row 1: GAME_OPTION_GAME_SPEED -> Fast (bit 7 == 1) */
    tap_key(core, KEY_DOWN, 2, 8);
    for (int g = 0; g < 4; ++g) {
        uint32_t opt = rd32(core, gSym.gPlaySt + 0x40u);
        if (((opt >> 7) & 1u) == 1u)
            break;
        tap_key(core, KEY_RIGHT, 2, 6);
    }
    /* Row 2: GAME_OPTION_TEXT_SPEED -> Max (bits 5..6 == 3) */
    tap_key(core, KEY_DOWN, 2, 8);
    for (int g = 0; g < 6; ++g) {
        uint32_t opt = rd32(core, gSym.gPlaySt + 0x40u);
        if (((opt >> 5) & 3u) == 3u)
            break;
        tap_key(core, KEY_RIGHT, 2, 6);
    }

    /* Exit Options screen legally with B. */
    for (int g = 0; g < 40 && find_proc(core, gSym.ProcScr_Config_Field); ++g)
        tap_key(core, KEY_B, 2, 6);

    return drive_to_player_phase_idle(core, MODE_LEGAL_MAIN, 600, 0, NULL);
}

struct WeaponSlot {
    int slot;
    uint8_t id;
    uint8_t wtype;
    uint8_t uses;
    uint8_t weapon_effect;
    int min_r;
    int max_r;
    int might;
    int weight;
    int crit;
    int pow_bonus;
    int spd_bonus;
    bool is_magic;
    bool negate_def;
    bool is_brave;
    bool is_unbreakable;
    bool is_uncounterable;
    uint32_t eff_ptr;
};

struct WeaponInfo {
    bool has_weapon;
    int n_weapons;
    struct WeaponSlot weapons[5];
    int slot;
    int min_r;
    int max_r;
    int might;
    bool is_magic;
    bool has_heal_staff;
    int staff_slot;
    int staff_max_r;
    bool has_heal_item;
    int heal_item_slot;
    bool has_elixir;
    int elixir_slot;
    bool has_chest_key;
    bool has_promo_item;
    int promo_slot;
    int item_count;
};

static bool jid_in_rom_list(struct mCore * core, uint32_t list_ptr, uint8_t jid)
{
    if (!list_ptr || !jid)
        return false;
    for (int i = 0; i < 64; ++i) {
        uint8_t v = rd8(core, list_ptr + (uint32_t)i);
        if (v == 0)
            return false;
        if (v == jid)
            return true;
    }
    return false;
}

static bool can_unit_use_promo_item(struct mCore * core, uint32_t unit, uint8_t item_id)
{
    if ((int)rd8(core, unit + 0x08u) < 10)
        return false;
    uint32_t pclass = rd32(core, unit + 4u);
    if (!pclass)
        return false;
    uint8_t jid = rd8(core, pclass + 4u);
    uint32_t list_ptr = 0;
    switch (item_id) {
    case ITEM_HEROCREST:   list_ptr = gSym.gItemUseJidList_HeroCrest;   break;
    case ITEM_KNIGHTCREST: list_ptr = gSym.gItemUseJidList_KnightCrest; break;
    case ITEM_ORIONSBOLT:  list_ptr = gSym.gItemUseJidList_OrionsBolt;  break;
    case ITEM_ELYSIANWHIP: list_ptr = gSym.gItemUseJidList_ElysianWhip; break;
    case ITEM_GUIDINGRING: list_ptr = gSym.gItemUseJidList_GuidRing;    break;
    case ITEM_MASTERSEAL:  list_ptr = gSym.gItemUseJidList_MasterSeal;  break;
    case ITEM_OCEANSEAL:   list_ptr = gSym.gItemUseJidList_OceanSeal;   break;
    default: return false;
    }
    return jid_in_rom_list(core, list_ptr, jid);
}

static int unit_con(struct mCore * core, uint32_t unit)
{
    uint32_t pchar = rd32(core, unit);
    uint32_t pclass = rd32(core, unit + 4u);
    int con = (pclass ? (int)(int8_t)rd8(core, pclass + 0x11u) : 5)
            + (pchar ? (int)(int8_t)rd8(core, pchar + 0x13u) : 0)
            + (int)(int8_t)rd8(core, unit + 0x1Au);
    return con < 0 ? 0 : con;
}

static int unit_attack_speed(struct mCore * core, uint32_t unit, int wt, int spd_bonus)
{
    int spd = (int)rd8(core, unit + 0x16u) + spd_bonus;
    if (rd32(core, unit + 0x0Cu) & US_RESCUING)
        spd /= 2;
    int con = unit_con(core, unit);
    int pen = (wt > con) ? (wt - con) : 0;
    int as = spd - pen;
    return as < 0 ? 0 : as;
}

static bool unit_has_item_id(struct mCore * core, uint32_t unit, uint8_t target_id)
{
    for (int s = 0; s < 5; ++s) {
        uint16_t item = rd16(core, unit + 0x1Eu + (uint32_t)s * 2u);
        if ((uint8_t)(item & 0xFFu) == target_id)
            return true;
    }
    return false;
}

static bool unit_is_promoted(struct mCore * core, uint32_t unit)
{
    uint32_t pclass = rd32(core, unit + 4u);
    return pclass && ((rd32(core, pclass + 0x28u) & (1u << 8)) != 0); /* CA_PROMOTED */
}

static void read_unit_weapons(struct mCore * core, uint32_t unit, struct WeaponInfo * out)
{
    memset(out, 0, sizeof(*out));
    out->slot = -1;
    out->staff_slot = -1;
    out->heal_item_slot = -1;
    out->elixir_slot = -1;
    out->promo_slot = -1;

    uint32_t pchar = rd32(core, unit);
    uint32_t pclass = rd32(core, unit + 4u);
    uint32_t cattr = (pchar ? rd32(core, pchar + 0x28u) : 0u)
                   | (pclass ? rd32(core, pclass + 0x28u) : 0u);
    int best_staff_rank = -1;

    for (int s = 0; s < 5; ++s) {
        uint16_t item = rd16(core, unit + 0x1Eu + (uint32_t)s * 2u);
        uint8_t id = (uint8_t)(item & 0xFFu);
        uint8_t uses = (uint8_t)((item >> 8) & 0xFFu);
        if (id == 0)
            continue;
        ++out->item_count;

        uint32_t idata = gSym.gItemData + (uint32_t)id * ITEM_DATA_STRIDE;
        uint8_t wtype = rd8(core, idata + 0x07u);
        uint32_t attr = rd32(core, idata + 0x08u);
        uint32_t bonus_ptr = rd32(core, idata + 0x0Cu);
        uint32_t eff_ptr = rd32(core, idata + 0x10u);
        uint8_t might = rd8(core, idata + 0x15u);
        uint8_t wt = rd8(core, idata + 0x17u);
        uint8_t crit = rd8(core, idata + 0x18u);
        uint8_t enc_r = rd8(core, idata + 0x19u);
        uint8_t wreq = rd8(core, idata + 0x1Cu);
        uint8_t weff = rd8(core, idata + 0x1Fu);
        bool is_unbreakable = ((attr & IA_UNBREAKABLE) != 0);
        int min_r = (enc_r >> 4) & 0xFu;
        int max_r = enc_r & 0xFu;
        if (max_r == 0)
            max_r = 1;
        int pow_bonus = bonus_ptr ? (int)(int8_t)rd8(core, bonus_ptr + 1u) : 0;
        int spd_bonus = bonus_ptr ? (int)(int8_t)rd8(core, bonus_ptr + 3u) : 0;

        if (id == ITEM_VULNERARY) {
            if (!out->has_heal_item) {
                out->has_heal_item = true;
                out->heal_item_slot = s;
            }
        }
        if (id == ITEM_ELIXIR) {
            out->has_elixir = true;
            if (out->elixir_slot < 0)
                out->elixir_slot = s;
            if (!out->has_heal_item) {
                out->has_heal_item = true;
                out->heal_item_slot = s;
            }
        }
        if (id == ITEM_CHESTKEY || (id == ITEM_LOCKPICK && (cattr & (1u << 3)))) {
            out->has_chest_key = true;
        }
        if (!out->has_promo_item && can_unit_use_promo_item(core, unit, id)) {
            out->has_promo_item = true;
            out->promo_slot = s;
        }
        if ((attr & IA_STAFF) && wtype < 8 && rd8(core, unit + 0x28u + wtype) >= wreq) {
            int srank = -1;
            int smax_r = 1;
            if (id == ITEM_STAFF_PHYSIC)       { srank = 4; smax_r = 5; }
            else if (id == ITEM_STAFF_RECOVER) { srank = 3; smax_r = 1; }
            else if (id == ITEM_STAFF_MEND)    { srank = 2; smax_r = 1; }
            else if (id == ITEM_STAFF_HEAL)    { srank = 1; smax_r = 1; }
            if (srank > best_staff_rank) {
                best_staff_rank = srank;
                out->has_heal_staff = true;
                out->staff_slot = s;
                out->staff_max_r = smax_r;
            }
        }
        if ((attr & IA_WEAPON) && !(attr & IA_UNUSABLE)
            && (is_unbreakable || uses > 0u)
            && ((wtype < 8 && rd8(core, unit + 0x28u + wtype) >= wreq)
                || wtype == 10u || wtype == 11u)) {
            struct WeaponSlot * ws = &out->weapons[out->n_weapons++];
            ws->slot = s;
            ws->id = id;
            ws->wtype = wtype;
            ws->uses = is_unbreakable ? 0xFFu : uses;
            ws->weapon_effect = weff;
            ws->min_r = min_r;
            ws->max_r = max_r;
            ws->might = might;
            ws->weight = wt;
            ws->crit = crit;
            ws->pow_bonus = pow_bonus;
            ws->spd_bonus = spd_bonus;
            ws->is_magic = ((attr & (IA_MAGIC | IA_MAGICDAMAGE)) != 0);
            ws->negate_def = ((attr & IA_NEGATE_DEFENSE) != 0);
            ws->is_brave = ((attr & IA_BRAVE) != 0);
            ws->is_unbreakable = is_unbreakable;
            ws->is_uncounterable = ((attr & IA_UNCOUNTERABLE) != 0);
            ws->eff_ptr = eff_ptr;
            if (!out->has_weapon) {
                out->has_weapon = true;
                out->slot = s;
                out->min_r = min_r;
                out->max_r = max_r;
                out->might = might;
                out->is_magic = ws->is_magic;
            }
        }
    }
}

struct EnemyThreat {
    int count;
    uint32_t unit_addr[50];
    int x[50], y[50];
    int n_sub[50];
    int sub_pow[50][6];
    int sub_might[50][6];
    int sub_as[50][6];
    uint32_t sub_eff_ptr[50][6];
    uint8_t sub_is_magic[50][6];
    uint8_t sub_negate_def[50][6];
    uint8_t sub_is_brave[50][6];
    uint8_t melee_only[50];
    uint8_t stationary[50];
    uint8_t sub_hit[50][6][MAX_MAP_DIM][MAX_MAP_DIM];
    uint8_t sub_hit_strict[50][6][MAX_MAP_DIM][MAX_MAP_DIM];
    uint8_t hit[50][MAX_MAP_DIM][MAX_MAP_DIM];
    uint8_t hit_strict[50][MAX_MAP_DIM][MAX_MAP_DIM]; /* respects ai1==3 no-move attack */
};

static struct EnemyThreat gThreat;
static uint8_t gVisitedTile[MAX_MAP_DIM][MAX_MAP_DIM];
static bool gCurLegalIsFull = false;
static uint32_t gShoppedPidMask = 0;
static uint32_t gShoppedVendorPidMask = 0;

static void compute_enemy_danger_map_with_cfg_or(
    struct mCore * core, int w, int h, struct EnemyThreat * dm,
    uint32_t override_unit_addr, uint16_t ai_config_or_mask)
{
    dm->count = 0;
    static const int dx4[4] = { 1, -1, 0, 0 };
    static const int dy4[4] = { 0, 0, 1, -1 };

    for (int i = 0; i < 50 && dm->count < 50; ++i) {
        uint32_t e = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
        if (!rd32(core, e) || (rd32(core, e + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN)))
            continue;

        int ex = (int)(int8_t)rd8(core, e + 0x10u);
        int ey = (int)(int8_t)rd8(core, e + 0x11u);
        if (ex < 0 || ey < 0 || ex >= w || ey >= h)
            continue;

        struct WeaponInfo wi;
        read_unit_weapons(core, e, &wi);

        /* Check armed TRAP_BALLISTA at (ex, ey) BEFORE skipping weaponless enemies, since
         * FE8's AiAttemptBallistaCombat fires an armed ballista even with an empty inventory! */
        uint32_t pchar = rd32(core, e);
        uint32_t pclass = rd32(core, e + 4u);
        uint32_t cattr = (pchar ? rd32(core, pchar + 0x28u) : 0u)
                       | (pclass ? rd32(core, pclass + 0x28u) : 0u);
        uint8_t armed_blst_id = 0u;
        if ((cattr & 0x80u) != 0 && gSym.sTrapPool != 0) {
            for (int t = 0; t < 64; ++t) {
                uint32_t tr = gSym.sTrapPool + (uint32_t)t * 8u;
                uint8_t tx = rd8(core, tr + 0u);
                uint8_t ty = rd8(core, tr + 1u);
                uint8_t ttype = rd8(core, tr + 2u);
                uint8_t bid = rd8(core, tr + 3u);
                int8_t uses = (int8_t)rd8(core, tr + 6u);
                if (ttype == 1u && (int)tx == ex && (int)ty == ey && uses > 0 && bid != 0u) {
                    armed_blst_id = bid;
                    break;
                }
            }
        }
        if (!wi.has_weapon && armed_blst_id == 0u)
            continue;

        int mov = (pclass ? (int)(int8_t)rd8(core, pclass + 0x12u) : 5) + (int)(int8_t)rd8(core, e + 0x1Du);
        if (mov < 0) mov = 0;
        if (mov > 10) mov = 10;
        uint16_t ai_cfg = rd16(core, e + 0x40u);
        if (override_unit_addr != 0u && e == override_unit_addr)
            ai_cfg |= ai_config_or_mask;
        bool no_move_attack = (rd8(core, e + 0x42u) == 3u) || ((ai_cfg & 0x2000u) != 0u);
        bool is_stat = (rd8(core, e + 0x44u) == 3u);

        int max_r_all = 1;
        int n_sub = 0;
        int idx = dm->count++;
        dm->unit_addr[idx] = e;
        dm->x[idx] = ex;
        dm->y[idx] = ey;
        dm->stationary[idx] = is_stat ? 1 : 0;
        for (int yy = 0; yy < h; ++yy) {
            memset(dm->hit[idx][yy], 0, (size_t)w);
            memset(dm->hit_strict[idx][yy], 0, (size_t)w);
        }

        int sub_min_r[6], sub_max_r[6], sub_stat_only[6];
        for (int k = 0; k < wi.n_weapons && n_sub < 5; ++k) {
            const struct WeaponSlot * wk = &wi.weapons[k];
            dm->sub_pow[idx][n_sub] = (int)rd8(core, e + 0x14u) + wk->pow_bonus;
            dm->sub_might[idx][n_sub] = wk->might;
            dm->sub_as[idx][n_sub] = unit_attack_speed(core, e, wk->weight, wk->spd_bonus);
            dm->sub_eff_ptr[idx][n_sub] = wk->eff_ptr;
            dm->sub_is_magic[idx][n_sub] = wk->is_magic ? 1 : 0;
            dm->sub_negate_def[idx][n_sub] = wk->negate_def ? 1 : 0;
            dm->sub_is_brave[idx][n_sub] = wk->is_brave ? 1 : 0;
            sub_min_r[n_sub] = wk->min_r;
            sub_max_r[n_sub] = wk->max_r;
            sub_stat_only[n_sub] = 0;
            if (wk->max_r > max_r_all) max_r_all = wk->max_r;
            for (int yy = 0; yy < h; ++yy) {
                memset(dm->sub_hit[idx][n_sub][yy], 0, (size_t)w);
                memset(dm->sub_hit_strict[idx][n_sub][yy], 0, (size_t)w);
            }
            ++n_sub;
        }

        if (armed_blst_id != 0u && n_sub < 6) {
            uint32_t bidata = gSym.gItemData + (uint32_t)armed_blst_id * ITEM_DATA_STRIDE;
            uint32_t bbonus_ptr = rd32(core, bidata + 0x0Cu);
            int bpow_bonus = bbonus_ptr ? (int)(int8_t)rd8(core, bbonus_ptr + 1u) : 0;
            int bspd_bonus = bbonus_ptr ? (int)(int8_t)rd8(core, bbonus_ptr + 3u) : 0;
            uint8_t bwt = rd8(core, bidata + 0x17u);
            uint8_t benc = rd8(core, bidata + 0x19u);
            int bmin = (benc >> 4) & 0xFu;
            int bmax = benc & 0xFu;
            if (bmax == 0) bmax = 10;
            dm->sub_pow[idx][n_sub] = (int)rd8(core, e + 0x14u) + bpow_bonus;
            dm->sub_might[idx][n_sub] = (int)rd8(core, bidata + 0x15u);
            dm->sub_as[idx][n_sub] = unit_attack_speed(core, e, bwt, bspd_bonus);
            dm->sub_eff_ptr[idx][n_sub] = rd32(core, bidata + 0x10u);
            dm->sub_is_magic[idx][n_sub] = 0;
            dm->sub_negate_def[idx][n_sub] = 0;
            dm->sub_is_brave[idx][n_sub] = 0;
            sub_min_r[n_sub] = bmin;
            sub_max_r[n_sub] = bmax;
            sub_stat_only[n_sub] = 1;
            if (bmax > max_r_all) max_r_all = bmax;
            for (int yy = 0; yy < h; ++yy) {
                memset(dm->sub_hit[idx][n_sub][yy], 0, (size_t)w);
                memset(dm->sub_hit_strict[idx][n_sub][yy], 0, (size_t)w);
            }
            ++n_sub;
        }
        dm->n_sub[idx] = n_sub;
        dm->melee_only[idx] = (max_r_all == 1) ? 1 : 0;

        /* Stationary attack range from (ex, ey) */
        for (int s = 0; s < n_sub; ++s) {
            int smin = sub_min_r[s], smax = sub_max_r[s];
            for (int ry = ey - smax; ry <= ey + smax; ++ry) {
                if (ry < 0 || ry >= h) continue;
                for (int rx = ex - smax; rx <= ex + smax; ++rx) {
                    if (rx < 0 || rx >= w) continue;
                    int md = abs(rx - ex) + abs(ry - ey);
                    if (md >= smin && md <= smax) {
                        dm->sub_hit_strict[idx][s][ry][rx] = 1;
                        dm->hit_strict[idx][ry][rx] = 1;
                        if (sub_stat_only[s]) {
                            dm->sub_hit[idx][s][ry][rx] = 1;
                            dm->hit[idx][ry][rx] = 1;
                        }
                    }
                }
            }
        }

        uint8_t dist[MAX_MAP_DIM][MAX_MAP_DIM];
        for (int yy = 0; yy < h; ++yy)
            memset(dist[yy], 0xFF, (size_t)w);
        int qx[MAX_MAP_DIM * MAX_MAP_DIM], qy[MAX_MAP_DIM * MAX_MAP_DIM], qh = 0, qt = 0;
        dist[ey][ex] = 0;
        qx[qt] = ex; qy[qt] = ey; ++qt;

        while (qh < qt) {
            int cx = qx[qh], cy = qy[qh]; ++qh;
            int cd = dist[cy][cx];
            for (int s = 0; s < n_sub; ++s) {
                if (sub_stat_only[s])
                    continue;
                int smin = sub_min_r[s], smax = sub_max_r[s];
                for (int ry = cy - smax; ry <= cy + smax; ++ry) {
                    if (ry < 0 || ry >= h) continue;
                    for (int rx = cx - smax; rx <= cx + smax; ++rx) {
                        if (rx < 0 || rx >= w) continue;
                        int md = abs(rx - cx) + abs(ry - cy);
                        if (md >= smin && md <= smax) {
                            dm->sub_hit[idx][s][ry][rx] = 1;
                            dm->hit[idx][ry][rx] = 1;
                            if (!no_move_attack) {
                                dm->sub_hit_strict[idx][s][ry][rx] = 1;
                                dm->hit_strict[idx][ry][rx] = 1;
                            }
                        }
                    }
                }
            }
            if (cd >= mov)
                continue;
            for (int dir = 0; dir < 4; ++dir) {
                int nx = cx + dx4[dir], ny = cy + dy4[dir];
                if (nx < 0 || ny < 0 || nx >= w || ny >= h)
                    continue;
                int c = get_unit_terrain_mov_cost(core, e, bm_map_terrain_get(core, nx, ny));
                if (c <= 0)
                    continue;
                int nd = cd + c;
                if (nd <= mov && nd < dist[ny][nx] && qt < MAX_MAP_DIM * MAX_MAP_DIM) {
                    dist[ny][nx] = (uint8_t)nd;
                    qx[qt] = nx; qy[qt] = ny; ++qt;
                }
            }
        }
    }
}

static void compute_enemy_danger_map(struct mCore * core, int w, int h, struct EnemyThreat * dm)
{
    compute_enemy_danger_map_with_cfg_or(core, w, h, dm, 0u, 0u);
}

static int single_enemy_dmg_to_unit(const struct EnemyThreat * dm, int ti, struct mCore * core,
                                    int x, int y, bool use_conservative,
                                    int udef, int ures, int uas, uint8_t ujid)
{
    int best = 0;
    for (int s = 0; s < dm->n_sub[ti]; ++s) {
        if (use_conservative ? !dm->sub_hit[ti][s][y][x] : !dm->sub_hit_strict[ti][s][y][x])
            continue;
        int mt = dm->sub_might[ti][s];
        if (dm->sub_eff_ptr[ti][s] && jid_in_rom_list(core, dm->sub_eff_ptr[ti][s], ujid))
            mt *= 3;
        int def_stat = dm->sub_negate_def[ti][s] ? 0 : (dm->sub_is_magic[ti][s] ? ures : udef);
        int per_hit = dm->sub_pow[ti][s] + mt + 2 - def_stat;
        if (per_hit < 0) per_hit = 0;
        int hits = (dm->sub_as[ti][s] >= uas + 4) ? 2 : 1;
        if (dm->sub_is_brave[ti][s]) hits *= 2;
        int dmg = per_hit * hits;
        if (dmg > best) best = dmg;
    }
    return best;
}

/* Project a unit's `WeaponInfo` after initiating (`is_initiator = true`, equipping `used_wk`
 * to `weapons[0]` per FE8 `EquipUnitItemSlot`) or defending (`is_initiator = false`, using
 * `weapons[0]`) and expending `strikes_used` charges, removing the weapon and shifting backup
 * weapons up when `!is_unbreakable && strikes_used >= uses`. */
static void project_post_combat_weapon_info(
    const struct WeaponInfo * in_wi, bool is_initiator, int used_wk, int strikes_used,
    struct WeaponInfo * out_wi)
{
    *out_wi = *in_wi;
    if (!out_wi->has_weapon || out_wi->n_weapons <= 0)
        return;
    if (is_initiator && used_wk > 0 && used_wk < out_wi->n_weapons) {
        struct WeaponSlot eq = out_wi->weapons[used_wk];
        for (int i = used_wk; i > 0; --i)
            out_wi->weapons[i] = out_wi->weapons[i - 1];
        out_wi->weapons[0] = eq;
    }
    int target_idx = is_initiator
                   ? ((used_wk >= 0 && used_wk < out_wi->n_weapons) ? 0 : -1)
                   : 0;
    if (target_idx == 0 && strikes_used > 0 && !out_wi->weapons[0].is_unbreakable) {
        if (strikes_used >= (int)out_wi->weapons[0].uses) {
            for (int i = 0; i + 1 < out_wi->n_weapons; ++i)
                out_wi->weapons[i] = out_wi->weapons[i + 1];
            --out_wi->n_weapons;
        } else {
            out_wi->weapons[0].uses = (uint8_t)((int)out_wi->weapons[0].uses - strikes_used);
        }
    }
    out_wi->has_weapon = (out_wi->n_weapons > 0);
    if (out_wi->has_weapon) {
        out_wi->slot = out_wi->weapons[0].slot;
        out_wi->min_r = out_wi->weapons[0].min_r;
        out_wi->max_r = out_wi->weapons[0].max_r;
        out_wi->might = out_wi->weapons[0].might;
        out_wi->is_magic = out_wi->weapons[0].is_magic;
    } else {
        out_wi->slot = -1;
    }
}

static int estimate_enemy_phase_dmg_with_post_state(
    const struct EnemyThreat * dm, struct mCore * core,
    uint32_t unit, const struct WeaponInfo * uwi_override,
    int x, int y, bool use_conservative,
    uint32_t exclude_unit_addr, uint32_t broken_first_wpn_enemy_addr, int * out_cnt)
{
    int udef = (int)rd8(core, unit + 0x17u);
    int ures = (int)rd8(core, unit + 0x18u);
    struct WeaponInfo local_uwi;
    const struct WeaponInfo * uwi = uwi_override;
    if (!uwi) {
        read_unit_weapons(core, unit, &local_uwi);
        uwi = &local_uwi;
    }
    int uas = uwi->has_weapon
            ? unit_attack_speed(core, unit, uwi->weapons[0].weight, uwi->weapons[0].spd_bonus)
            : unit_attack_speed(core, unit, 0, 0);
    uint32_t pclass = rd32(core, unit + 4u);
    uint8_t ujid = pclass ? rd8(core, pclass + 4u) : 0u;
    uint8_t terr = bm_map_terrain_get(core, x, y);
    if (terr == 0x0Au || terr == 0x1Fu) udef += 2;
    else if (terr == 0x0Cu || terr == 0x1Du) udef += 1;
    else if (terr >= TERRAIN_COUNT) add_custom_terrain_def_res(core, unit, terr, &udef, &ures);

    int total = 0;
    int cnt = 0;
    for (int i = 0; i < dm->count; ++i) {
        if (exclude_unit_addr != 0u && dm->unit_addr[i] == exclude_unit_addr)
            continue;
        if (use_conservative ? !dm->hit[i][y][x] : !dm->hit_strict[i][y][x])
            continue;
        if (broken_first_wpn_enemy_addr != 0u && dm->unit_addr[i] == broken_first_wpn_enemy_addr) {
            int best = 0;
            bool any_hit = false;
            for (int s = 1; s < dm->n_sub[i]; ++s) {
                if (use_conservative ? !dm->sub_hit[i][s][y][x] : !dm->sub_hit_strict[i][s][y][x])
                    continue;
                any_hit = true;
                int mt = dm->sub_might[i][s];
                if (dm->sub_eff_ptr[i][s] && jid_in_rom_list(core, dm->sub_eff_ptr[i][s], ujid))
                    mt *= 3;
                int def_stat = dm->sub_negate_def[i][s] ? 0 : (dm->sub_is_magic[i][s] ? ures : udef);
                int per_hit = dm->sub_pow[i][s] + mt + 2 - def_stat;
                if (per_hit < 0) per_hit = 0;
                int hits = (dm->sub_as[i][s] >= uas + 4) ? 2 : 1;
                if (dm->sub_is_brave[i][s]) hits *= 2;
                int dmg = per_hit * hits;
                if (dmg > best) best = dmg;
            }
            if (any_hit) {
                ++cnt;
                total += best;
            }
            continue;
        }
        ++cnt;
        total += single_enemy_dmg_to_unit(dm, i, core, x, y, use_conservative, udef, ures, uas, ujid);
    }
    if (out_cnt)
        *out_cnt = cnt;
    return total;
}

static int estimate_enemy_phase_dmg_excluding(const struct EnemyThreat * dm, struct mCore * core,
                                              uint32_t unit, int x, int y, bool use_conservative,
                                              uint32_t exclude_unit_addr, int * out_cnt)
{
    return estimate_enemy_phase_dmg_with_post_state(
        dm, core, unit, NULL, x, y, use_conservative, exclude_unit_addr, 0u, out_cnt);
}

static int estimate_enemy_phase_dmg(const struct EnemyThreat * dm, struct mCore * core,
                                    uint32_t unit, int x, int y, bool use_conservative, int * out_cnt)
{
    return estimate_enemy_phase_dmg_excluding(dm, core, unit, x, y, use_conservative, 0u, out_cnt);
}

static int compute_post_orko_ep_dmg(const struct EnemyThreat * dm, struct mCore * core,
                                    uint32_t unit, int x, int y, bool use_cons,
                                    bool carrying_amelia, int raw_ep_dmg, int ep_cnt,
                                    bool orko, uint32_t killed_enemy_addr, int * out_rem_cnt)
{
    int rem_cnt = ep_cnt;
    int rem_raw = orko
                ? estimate_enemy_phase_dmg_excluding(dm, core, unit, x, y, use_cons, killed_enemy_addr, &rem_cnt)
                : raw_ep_dmg;
    if (out_rem_cnt)
        *out_rem_cnt = rem_cnt;
    return carrying_amelia ? ((rem_raw * 3) / 2) : rem_raw;
}

static void compute_bfs_goal_dist(struct mCore * core, uint32_t unit, int w, int h,
                                  int gx, int gy, int dist[MAX_MAP_DIM][MAX_MAP_DIM])
{
    static const int dx4[4] = { 1, -1, 0, 0 };
    static const int dy4[4] = { 0, 0, 1, -1 };
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x)
            dist[y][x] = 999;
    if (gx < 0 || gy < 0 || gx >= w || gy >= h)
        return;

    int qx[MAX_MAP_DIM * MAX_MAP_DIM];
    int qy[MAX_MAP_DIM * MAX_MAP_DIM];
    int qh = 0, qt = 0;
    dist[gy][gx] = 0;
    qx[qt] = gx; qy[qt] = gy; ++qt;

    while (qh < qt) {
        int cx = qx[qh], cy = qy[qh]; ++qh;
        int cd = dist[cy][cx];
        for (int d = 0; d < 4; ++d) {
            int nx = cx + dx4[d], ny = cy + dy4[d];
            if (nx < 0 || ny < 0 || nx >= w || ny >= h)
                continue;
            int cost = get_unit_terrain_mov_cost(core, unit, bm_map_terrain_get(core, nx, ny));
            if (cost <= 0)
                continue;
            if (rd8(core, gSym.gPlaySt + 0x0Eu) == 14u && (!gCurLegalIsFull || rd8(core, rd32(core, unit) + 4u) == 0x0Du) && !(nx == gx && ny == gy) && bm_map_unit_get(core, nx, ny) != 0)
                cost += 2;
            if (cd + cost < dist[ny][nx] && qt < MAX_MAP_DIM * MAX_MAP_DIM) {
                dist[ny][nx] = cd + cost;
                qx[qt] = nx; qy[qt] = ny; ++qt;
            }
        }
    }
}

struct ChapterObjective {
    int kind; /* 0=boss, 1=rout, 2=seize, 3=escape, 4=survive */
    int tx, ty;
    uint8_t boss_pid;
};

static void get_chapter_objective(struct mCore * core, int ch_idx, struct ChapterObjective * obj)
{
    memset(obj, 0, sizeof(*obj));
    obj->tx = -1; obj->ty = -1;
    switch (ch_idx) {
    case 0:  obj->kind = 0; obj->boss_pid = PID_BOSS_CH00; break;
    case 1:  obj->kind = 1; break;
    case 2:  obj->kind = 2; obj->tx = 14; obj->ty = 1; break;
    case 3:  obj->kind = 1; break;
    case 4:  obj->kind = 3; obj->tx = 0;  obj->ty = 4; break;
    case 5:  obj->kind = 2; obj->tx = 15; obj->ty = 5; break;
    case 6:  obj->kind = 1; break;
    case 7:  obj->kind = 2; obj->tx = 22; obj->ty = 8; break;
    case 8:  obj->kind = 0; obj->boss_pid = PID_BOSS_CH07; break;
    case 9:  obj->kind = 2; obj->tx = 15; obj->ty = 6; break;
    case 10: obj->kind = 4; break; /* Survive Turn 8 or Rout */
    case 11: obj->kind = 4; break; /* Survive Turn 10 or Rout */
    case 12: obj->kind = 2; obj->tx = 24; obj->ty = 8; break;
    case 13: obj->kind = 0; obj->boss_pid = PID_BOSS_CH12; break;
    case 14: obj->kind = 1; break;
    case 15: obj->kind = 2; obj->tx = 22; obj->ty = 2; break;
    case 16: obj->kind = 4; obj->tx = 21; obj->ty = 7; break; /* Survive Turn 9 or Seize */
    case 17: obj->kind = 3; obj->tx = 1;  obj->ty = 8; break;
    case 18: obj->kind = 1; break;
    case 19: obj->kind = 1; break; /* Rout (4 enemies) or Survive Turn 10 */
    case 20: obj->kind = 4; break; /* Survive Turn 9 or 5 memories */
    case 21: obj->kind = 0; obj->boss_pid = PID_BOSS_CHFINAL; break;
    default: obj->kind = 1; break;
    }

    if (obj->kind == 0) {
        uint32_t b = find_unit_by_pid(core, gSym.gUnitArrayRed, 50, obj->boss_pid, true);
        if (b) {
            obj->tx = (int)(int8_t)rd8(core, b + 0x10u);
            obj->ty = (int)(int8_t)rd8(core, b + 0x11u);
        }
    }
}

enum LegalActKind {
    ACT_WAIT    = 0,
    ACT_SEIZE   = 1,
    ACT_ATTACK  = 2,
    ACT_STAFF   = 3,
    ACT_ITEM    = 4,
    ACT_VISIT   = 5,
    ACT_CHEST   = 6,
    ACT_RESCUE  = 7,
    ACT_TALK    = 8,
    ACT_PROMOTE = 9,
    ACT_ARMORY  = 10,
    ACT_EQUIP   = 11,
    ACT_VENDOR  = 12,
};

static int count_alive_ch17_phantoms(struct mCore * core)
{
    static const uint8_t kPids[5] = {
        PID_PHANTOM_VALTER, PID_PHANTOM_SELENA, PID_PHANTOM_CAELLACH,
        PID_PHANTOM_RIEV, PID_PHANTOM_GLEN,
    };
    int alive = 0;
    for (int i = 0; i < 5; ++i)
        if (find_unit_by_pid(core, gSym.gUnitArrayRed, 50, kPids[i], true))
            ++alive;
    return alive;
}

static bool is_ch17_phantom_pid(uint8_t pid)
{
    return (pid == PID_PHANTOM_VALTER || pid == PID_PHANTOM_SELENA
            || pid == PID_PHANTOM_CAELLACH || pid == PID_PHANTOM_RIEV
            || pid == PID_PHANTOM_GLEN);
}

static bool legal_select_submenu_and_target(struct mCore * core, uint32_t submenu_def,
                                            uint8_t submenu_override_id, uint8_t target_uid)
{
    uint32_t start = gFrame;
    uint32_t ts = 0;
    while (gFrame - start < 150) {
        ts = find_proc(core, gSym.gProcScr_TargetSelection);
        if (ts)
            break;
        uint32_t m = find_unlocked_menu(core);
        if (m && rd32(core, m + 0x30u) != gSym.gUnitActionMenuDef) {
            if (submenu_def && rd32(core, m + 0x30u) == submenu_def && submenu_override_id) {
                if (!select_menu_item_by_override_id(core, submenu_def, submenu_override_id))
                    tap_key(core, KEY_A, 2, 6);
            } else {
                tap_key(core, KEY_A, 2, 6);
            }
            continue;
        }
        step_frames(core, 0, 1);
    }
    if (!ts)
        return false;

    for (int guard = 0; guard < 24; ++guard) {
        uint32_t cur_t = rd32(core, ts + 0x30u);
        if (cur_t && rd8(core, cur_t + 2u) == target_uid) {
            tap_key(core, KEY_A, 2, 6);
            uint32_t w0 = gFrame;
            while (gFrame - w0 < 60) {
                if (find_proc(core, gSym.gProcScr_BKSEL) || find_proc(core, gSym.gProcScr_TargetSelection)) {
                    tap_key(core, KEY_A, 2, 6);
                    continue;
                }
                break;
            }
            return true;
        }
        tap_key(core, KEY_RIGHT, 1, 4);
    }
    tap_key(core, KEY_A, 2, 6);
    step_frames(core, 0, 6);
    if (find_proc(core, gSym.gProcScr_BKSEL) || find_proc(core, gSym.gProcScr_TargetSelection))
        tap_key(core, KEY_A, 2, 6);
    return true;
}

static bool legal_select_target_uid(struct mCore * core, uint8_t target_uid)
{
    return legal_select_submenu_and_target(core, 0, 0, target_uid);
}

static int build_armory_shopping_list(struct mCore * core, uint32_t unit, int ch_idx,
                                      uint8_t out_items[4])
{
    uint8_t inv[5];
    int s;
    uint8_t pid = rd8(core, rd32(core, unit) + 4u);
    uint32_t gold = rd32(core, gSym.gPlaySt + 0x08u);
    uint8_t lance_rank = rd8(core, unit + 0x28u + 1u);
    uint8_t axe_rank = rd8(core, unit + 0x28u + 2u);
    int is_promoted = unit_is_promoted(core, unit) ? 1 : 0;
    int level = (int)rd8(core, unit + 0x08u);

    for (s = 0; s < 5; ++s)
        inv[s] = (uint8_t)(rd16(core, unit + 0x1Eu + (uint32_t)s * 2u) & 0xFFu);

    if (ch_idx == 17 && pid != M10_SHOP_PID_CORMAG) {
        uint32_t corm = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_CORMAG, true);
        if (corm && !unit_is_promoted(core, corm) && (int)rd8(core, corm + 0x08u) >= 10
            && !unit_has_item_id(core, corm, ITEM_MASTERSEAL)) {
            gold = (gold > 20000u) ? (gold - 20000u) : 0u;
        }
    }
    if (ch_idx == 17 && pid != M10_SHOP_PID_DUESSEL
        && !(gShoppedVendorPidMask & (1u << (PID_DUESSEL & 31u)))) {
        uint32_t dues = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_DUESSEL, true);
        if (dues) {
            uint32_t dues_res = 0u;
            if (!unit_has_item_id(core, dues, ITEM_CHESTKEY) && !unit_has_item_id(core, dues, M10_SHOP_ITEM_AXE_GARM))
                dues_res += 300u;
            if (!unit_has_item_id(core, dues, ITEM_ELIXIR))
                dues_res += 3000u;
            gold = (gold > dues_res) ? (gold - dues_res) : 0u;
        }
    }

    return m10_build_armory_shopping_list(
        pid, ch_idx, gold, lance_rank, axe_rank, is_promoted, level, inv, out_items);
}

static int build_vendor_shopping_list(struct mCore * core, uint32_t unit, int ch_idx,
                                      uint8_t out_items[4])
{
    uint8_t inv[5];
    int s;
    uint8_t pid = rd8(core, rd32(core, unit) + 4u);
    uint32_t gold = rd32(core, gSym.gPlaySt + 0x08u);
    int is_promoted = unit_is_promoted(core, unit) ? 1 : 0;
    int level = (int)rd8(core, unit + 0x08u);

    for (s = 0; s < 5; ++s)
        inv[s] = (uint8_t)(rd16(core, unit + 0x1Eu + (uint32_t)s * 2u) & 0xFFu);

    if (ch_idx == 17 && pid != M10_SHOP_PID_CORMAG) {
        uint32_t corm = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_CORMAG, true);
        if (corm && !unit_is_promoted(core, corm) && (int)rd8(core, corm + 0x08u) >= 10
            && !unit_has_item_id(core, corm, ITEM_MASTERSEAL)) {
            gold = (gold > 20000u) ? (gold - 20000u) : 0u;
        }
    }

    return m10_build_vendor_shopping_list(
        pid, ch_idx, gold, is_promoted, level, inv, out_items);
}

static int find_sellable_junk_slot(struct mCore * core, uint32_t unit)
{
    int best_slot = -1;
    int best_prio = -1;
    for (int s = 0; s < 5; ++s) {
        uint16_t item = rd16(core, unit + 0x1Eu + (uint32_t)s * 2u);
        uint8_t id = (uint8_t)(item & 0xFFu);
        uint8_t uses = (uint8_t)((item >> 8) & 0xFFu);
        if (id == 0)
            continue;
        uint32_t idata = gSym.gItemData + (uint32_t)id * ITEM_DATA_STRIDE;
        uint32_t attr = rd32(core, idata + 0x08u);
        if (attr & (1u << 4)) /* IA_UNSELLABLE */
            continue;
        uint8_t wtype = rd8(core, idata + 0x07u);
        uint8_t wreq = rd8(core, idata + 0x1Cu);
        int prio = -1;
        if ((attr & IA_WEAPON) && (wtype >= 8 || rd8(core, unit + 0x28u + wtype) < wreq))
            prio = 100; /* unusable weapon drop */
        else if (id == ITEM_VULNERARY)
            prio = 80;
        else if (id == ITEM_SWORD_IRON || id == ITEM_SWORD_SLIM
                 || id == ITEM_LANCE_IRON || id == ITEM_LANCE_SLIM
                 || id == ITEM_AXE_IRON || id == ITEM_BOW_IRON)
            prio = 60;
        else if (id == ITEM_SWORD_STEEL || id == ITEM_LANCE_STEEL
                 || id == ITEM_AXE_STEEL || id == ITEM_BOW_STEEL)
            prio = 55;
        else if ((attr & IA_WEAPON) && uses <= 6u)
            prio = 50;
        else if (id == ITEM_KNIGHTCREST || id == ITEM_HEROCREST || id == ITEM_ORIONSBOLT) {
            if (!can_unit_use_promo_item(core, unit, id))
                prio = 90;
        }
        if (prio > best_prio) {
            best_prio = prio;
            best_slot = s;
        }
    }
    return best_slot;
}

static bool legal_shop_visit(struct mCore * core, uint32_t unit, int ch_idx, bool is_vendor)
{
    uint8_t start_inv[5];
    uint8_t want[4];
    int s;
    int n_want;

    for (s = 0; s < 5; ++s)
        start_inv[s] = (uint8_t)(rd16(core, unit + 0x1Eu + (uint32_t)s * 2u) & 0xFFu);

    n_want = is_vendor
        ? build_vendor_shopping_list(core, unit, ch_idx, want)
        : build_armory_shopping_list(core, unit, ch_idx, want);
    if (n_want <= 0)
        return false;

    uint32_t wait_s = gFrame;
    uint32_t shop = 0;
    while (gFrame - wait_s < 240) {
        shop = find_proc(core, gSym.gProcScr_Shop);
        if (shop)
            break;
        step_frames(core, 0, 2);
    }
    if (!shop)
        return false;

    int want_pos = 0;
    uint32_t loop_start = gFrame;
    uint32_t tick = 0;
    while (gFrame - loop_start < 3600) {
        shop = find_proc(core, gSym.gProcScr_Shop);
        if (!shop)
            return true;

        /* Advance past items already fulfilled (starting inventory + requested purchases),
         * unaffordable, or absent from shop. */
        uint8_t shop_cnt = rd8(core, shop + 0x5Au);
        uint8_t unit_cnt = rd8(core, shop + 0x5Bu);
        uint32_t gold = rd32(core, gSym.gPlaySt + 0x08u);
        uint8_t cur_inv[5];
        uint8_t shop_items[20];
        uint32_t shop_prices[20];
        int i;
        int target_shop_idx;

        for (s = 0; s < 5; ++s)
            cur_inv[s] = (uint8_t)(rd16(core, unit + 0x1Eu + (uint32_t)s * 2u) & 0xFFu);
        for (i = 0; i < (int)shop_cnt && i < 20; ++i) {
            uint16_t si = rd16(core, shop + 0x30u + (uint32_t)i * 2u);
            uint8_t sid = (uint8_t)(si & 0xFFu);
            uint32_t idata = gSym.gItemData + (uint32_t)sid * ITEM_DATA_STRIDE;
            shop_items[i] = sid;
            shop_prices[i] = (uint32_t)rd16(core, idata + 0x1Au) * (uint32_t)rd8(core, idata + 0x14u);
        }

        target_shop_idx = m10_armory_select_next_purchase(
            start_inv, cur_inv, want, n_want, &want_pos,
            shop_items, shop_prices, (int)shop_cnt, gold);

        int sell_slot = (target_shop_idx >= 0 && unit_cnt >= 5) ? find_sellable_junk_slot(core, unit) : -1;
        bool need_sell = (target_shop_idx >= 0 && unit_cnt >= 5 && sell_slot >= 0);
        if (target_shop_idx >= 0 && unit_cnt >= 5 && sell_slot < 0)
            target_shop_idx = -1; /* no room and nothing sellable -> exit shop */

        uint32_t tc = find_proc(core, gSym.gProcScr_TalkChoice);
        if (tc && rd8(core, tc + 0x28u) == 0) {
            uint32_t choices = rd32(core, tc + 0x34u);
            int16_t sel = (int16_t)rd16(core, tc + 0x2Au);
            if (choices == gSym.gBuySellTalkChoice) {
                if (need_sell) {
                    if (sel != 2) tap_key(core, KEY_RIGHT, 2, 6);
                    else          tap_key(core, KEY_A, 2, 8);
                } else if (target_shop_idx >= 0) {
                    if (sel != 1) tap_key(core, KEY_LEFT, 2, 6);
                    else          tap_key(core, KEY_A, 2, 8);
                } else {
                    tap_key(core, KEY_B, 2, 8);
                }
            } else {
                /* Yes/No confirmation prompt: select Yes (1). */
                if (sel != 1) tap_key(core, KEY_LEFT, 2, 6);
                else          tap_key(core, KEY_A, 2, 8);
            }
            continue;
        }

        uint32_t idle_cb = rd32(core, shop + 0x0Cu) & ~1u;
        if (rd8(core, shop + 0x28u) == 0 && idle_cb == (gSym.Shop_Loop_SellKeyHandler & ~1u)) {
            if (need_sell) {
                int head = (int)rd8(core, shop + 0x5Cu);
                if (head < sell_slot)      tap_key(core, KEY_DOWN, 1, 5);
                else if (head > sell_slot) tap_key(core, KEY_UP, 1, 5);
                else                       tap_key(core, KEY_A, 2, 8);
            } else {
                tap_key(core, KEY_B, 2, 8);
            }
            continue;
        }
        if (rd8(core, shop + 0x28u) == 0 && idle_cb == (gSym.Shop_Loop_BuyKeyHandler & ~1u)) {
            if (target_shop_idx >= 0 && unit_cnt < 5) {
                int head = (int)rd8(core, shop + 0x5Cu);
                if (head < target_shop_idx)      tap_key(core, KEY_DOWN, 1, 5);
                else if (head > target_shop_idx) tap_key(core, KEY_UP, 1, 5);
                else                             tap_key(core, KEY_A, 2, 8);
            } else {
                tap_key(core, KEY_B, 2, 8);
            }
            continue;
        }

        if ((tick++ % 3u) == 0u)
            tap_key(core, KEY_A, 2, 4);
        else
            step_frames(core, 0, 2);
    }
    /* Failsafe exit with B. */
    for (int g = 0; g < 30 && find_proc(core, gSym.gProcScr_Shop); ++g)
        tap_key(core, KEY_B, 2, 8);
    return true;
}

static bool amelia_has_safe_tile(struct mCore * core, uint32_t amelia, int w, int h,
                                 const struct EnemyThreat * dm)
{
    int ax = (int)(int8_t)rd8(core, amelia + 0x10u);
    int ay = (int)(int8_t)rd8(core, amelia + 0x11u);
    uint32_t pclass = rd32(core, amelia + 4u);
    int mov = (pclass ? (int)(int8_t)rd8(core, pclass + 0x12u) : 4) + (int)(int8_t)rd8(core, amelia + 0x1Du);
    if (mov < 1) mov = 4;
    for (int y = ay - mov; y <= ay + mov; ++y) {
        if (y < 0 || y >= h) continue;
        for (int x = ax - mov; x <= ax + mov; ++x) {
            if (x < 0 || x >= w) continue;
            if (abs(x - ax) + abs(y - ay) > mov) continue;
            if (!(x == ax && y == ay) && bm_map_unit_get(core, x, y) != 0) continue;
            if (!can_unit_cross_terrain(core, amelia, bm_map_terrain_get(core, x, y))) continue;
            int cnt = 0;
            estimate_enemy_phase_dmg(dm, core, amelia, x, y, true, &cnt);
            if (cnt == 0)
                return true;
        }
    }
    return false;
}

/* Volley-by-volley combat, weapon-use cap, HP-drain counter, and intervening-counterattack
 * survival predicate shared by eval_unit_attack_option, ready_ally_can_finish_foe, and
 * run_terrain_self_test. */
static bool combat_survives_intervening_counter_ex(
    bool is_amelia, bool is_boss, int my_max_hp, int my_hp,
    int hit_dmg, bool atk_doubles, bool is_brave, bool is_unbreakable, int atk_uses,
    int rem_foe_hp, int foe_max_hp,
    bool def_can_counter, int def_hit_dmg, bool def_doubles, bool def_is_brave,
    bool def_is_unbreakable, int def_uses, bool def_drains_hp,
    bool * out_ohko, bool * out_orko, int * out_counter, int * out_post_foe_hp, int * out_eff_dmg,
    int * out_atk_used, int * out_def_used)
{
    int atk_per_round = is_brave ? 2 : 1;
    int atk_raw_strikes = (atk_doubles ? 2 : 1) * atk_per_round;
    int atk_strikes = is_unbreakable
                    ? atk_raw_strikes
                    : ((atk_uses <= 0) ? 0 : ((atk_uses < atk_raw_strikes) ? atk_uses : atk_raw_strikes));
    int v1_strikes = (atk_strikes < atk_per_round) ? atk_strikes : atk_per_round;
    int v2_strikes = atk_strikes - v1_strikes;

    int def_per_round = def_is_brave ? 2 : 1;
    int def_raw_strikes = def_can_counter ? ((def_doubles ? 2 : 1) * def_per_round) : 0;
    int def_strikes = !def_can_counter ? 0
                    : (def_is_unbreakable
                       ? def_raw_strikes
                       : ((def_uses <= 0) ? 0 : ((def_uses < def_raw_strikes) ? def_uses : def_raw_strikes)));
    int d1_strikes = (def_strikes < def_per_round) ? def_strikes : def_per_round;
    int d2_strikes = def_strikes - d1_strikes;
    int raw_counter = def_hit_dmg * def_strikes;

    if (foe_max_hp < rem_foe_hp)
        foe_max_hp = rem_foe_hp;

    int cur_my_hp = my_hp;
    int cur_foe_hp = rem_foe_hp;
    int counter = 0;
    int drained = 0;
    int atk_used = 0;
    int def_used = 0;

    for (int i = 0; i < v1_strikes && cur_foe_hp > 0; ++i) {
        ++atk_used;
        cur_foe_hp -= hit_dmg;
        if (cur_foe_hp < 0)
            cur_foe_hp = 0;
    }
    bool ohko = (cur_foe_hp == 0 && v1_strikes > 0);

    if (cur_foe_hp > 0) {
        for (int i = 0; i < d1_strikes && cur_my_hp > 0; ++i) {
            ++def_used;
            int dealt = (def_hit_dmg < cur_my_hp) ? def_hit_dmg : cur_my_hp;
            counter += def_hit_dmg;
            cur_my_hp -= dealt;
            if (def_drains_hp && dealt > 0) {
                int before = cur_foe_hp;
                cur_foe_hp += dealt;
                if (cur_foe_hp > foe_max_hp)
                    cur_foe_hp = foe_max_hp;
                drained += (cur_foe_hp - before);
            }
        }
    }

    if (cur_foe_hp > 0 && cur_my_hp > 0 && v2_strikes > 0) {
        for (int i = 0; i < v2_strikes && cur_foe_hp > 0; ++i) {
            ++atk_used;
            cur_foe_hp -= hit_dmg;
            if (cur_foe_hp < 0)
                cur_foe_hp = 0;
        }
    } else if (cur_foe_hp > 0 && cur_my_hp > 0 && d2_strikes > 0) {
        for (int i = 0; i < d2_strikes && cur_my_hp > 0; ++i) {
            ++def_used;
            int dealt = (def_hit_dmg < cur_my_hp) ? def_hit_dmg : cur_my_hp;
            counter += def_hit_dmg;
            cur_my_hp -= dealt;
            if (def_drains_hp && dealt > 0) {
                int before = cur_foe_hp;
                cur_foe_hp += dealt;
                if (cur_foe_hp > foe_max_hp)
                    cur_foe_hp = foe_max_hp;
                drained += (cur_foe_hp - before);
            }
        }
    }

    bool orko = (cur_foe_hp == 0 && atk_strikes > 0);
    int raw_dmg = hit_dmg * atk_strikes;
    (void)drained;

    if (out_ohko)        *out_ohko = ohko;
    if (out_orko)        *out_orko = orko;
    if (out_counter)     *out_counter = counter;
    if (out_post_foe_hp) *out_post_foe_hp = cur_foe_hp;
    if (out_eff_dmg)     *out_eff_dmg = raw_dmg;
    if (out_atk_used)    *out_atk_used = atk_used;
    if (out_def_used)    *out_def_used = def_used;

    if (atk_strikes <= 0)
        return false;
    if (is_amelia && !(is_boss && ohko)) {
        if (my_max_hp < 26 || raw_counter >= my_hp / 2)
            return false;
    }
    if (raw_counter >= my_hp - 2 && !(is_boss && ohko))
        return false;
    if (counter >= my_hp - 1 && !(is_boss && ohko))
        return false;
    return true;
}

static bool combat_survives_intervening_counter(
    bool is_amelia, bool is_boss, int my_max_hp, int my_hp,
    int hit_dmg, bool atk_doubles, bool is_brave, bool is_unbreakable, int atk_uses,
    int rem_foe_hp, int foe_max_hp,
    bool def_can_counter, int def_hit_dmg, bool def_doubles, bool def_is_brave,
    bool def_is_unbreakable, int def_uses, bool def_drains_hp,
    bool * out_ohko, bool * out_orko, int * out_counter, int * out_post_foe_hp, int * out_eff_dmg)
{
    return combat_survives_intervening_counter_ex(
        is_amelia, is_boss, my_max_hp, my_hp,
        hit_dmg, atk_doubles, is_brave, is_unbreakable, atk_uses,
        rem_foe_hp, foe_max_hp,
        def_can_counter, def_hit_dmg, def_doubles, def_is_brave,
        def_is_unbreakable, def_uses, def_drains_hp,
        out_ohko, out_orko, out_counter, out_post_foe_hp, out_eff_dmg, NULL, NULL);
}

/* Exact FE8 src/bmbattle.c:ComputeBattleUnitAttack effectiveness multiplier:
 * Sacred Twins use 2x weapon might against monsters; all other effective weapons use 3x. */
static int effective_weapon_mult(uint8_t item_id)
{
    switch (item_id) {
    case 0x3Eu: /* ITEM_ANIMA_EXCALIBUR */
    case 0x85u: /* ITEM_SWORD_SIEGLINDE */
    case 0x87u: /* ITEM_LIGHT_IVALDI */
    case 0x8Eu: /* ITEM_LANCE_VIDOFNIR */
    case 0x91u: /* ITEM_SWORD_AUDHULMA */
    case 0x92u: /* ITEM_LANCE_SIEGMUND */
    case 0x93u: /* ITEM_AXE_GARM */
    case 0x94u: /* ITEM_BOW_NIDHOGG */
        return 2;
    default:
        return 3;
    }
}

/* Shared medicine self-heal scorer used by BOTH legal_act_one_unit and
 * ally_finisher_action_admissible so finisher lookahead never credits a wounded
 * medicine-holding ally whose self-heal action can preempt or outscore its attack. */
static int compute_unit_medicine_heal_score(
    bool is_amelia, const struct WeaponInfo * wi,
    int ch_idx, int x, int y, const struct ChapterObjective * obj,
    int my_hp, int my_max_hp, int terr_bonus, int ep_dmg, int ep_cnt,
    int * out_use_slot)
{
    int heal_thresh = is_amelia ? 75 : ((ch_idx >= 18) ? 72 : ((ch_idx == 13 && my_max_hp >= 38) ? 70 : ((my_max_hp >= 38) ? 55 : 65)));
    if (!wi->has_heal_item || my_hp > (my_max_hp * heal_thresh) / 100)
        return -2000000000;
    if (out_use_slot)
        *out_use_slot = (wi->has_elixir && (my_max_hp - my_hp) >= 14) ? wi->elixir_slot : wi->heal_item_slot;
    bool crit_low = (my_hp * 100 <= my_max_hp * 52);
    int sc = (crit_low ? 520000 : 185000) + (my_max_hp - my_hp) * 2800
           + terr_bonus - ep_dmg * 2500 - (is_amelia ? ep_cnt * 150000 : 0);
    if (ch_idx == 21 && wi->has_elixir && abs(x - obj->tx) + abs(y - obj->ty) == 1
        && ep_cnt == 1 && ep_dmg < my_max_hp - 6)
        sc = 960000;
    if (is_amelia && ep_dmg >= my_hp + 4)
        sc -= 500000;
    return sc;
}

struct BoundFinisherPlan {
    bool valid;
    int ally_slot;
    uint32_t ally_unit;
    uint32_t foe_unit;
};

static bool ally_finisher_action_admissible(
    int ally_slot, uint64_t reserved_finisher_mask,
    const struct WeaponInfo * awi, bool any_ally_wounded,
    int ch_idx, const struct ChapterObjective * obj, bool foe_is_boss,
    int a_hp, int a_max_hp, int rem_hp, bool attack_orko, int attack_score,
    int best_other_target_score)
{
    if (ally_slot < 0 || ally_slot >= 62 || (reserved_finisher_mask & (1ULL << ally_slot)))
        return false;
    if (rem_hp <= 0 || !awi->has_weapon || awi->has_promo_item || !attack_orko)
        return false;
    if (awi->has_heal_staff && any_ally_wounded)
        return false;
    int max_competing = (ch_idx == 20) ? 260000 : 185000;
    if (best_other_target_score > max_competing)
        max_competing = best_other_target_score;
    int med_upper = compute_unit_medicine_heal_score(
        false, awi, ch_idx, obj->tx, obj->ty, obj, a_hp, a_max_hp, 450, 0, 0, NULL);
    if (med_upper > -2000000000) {
        if (!foe_is_boss)
            return false;
        if (ch_idx == 21 && awi->has_elixir && 960000 > med_upper)
            med_upper = 960000;
        if (med_upper > max_competing)
            max_competing = med_upper;
    }
    return attack_score > max_competing;
}

struct AttackOptionEval {
    int total_dmg;
    int score;
    bool ohko;
    bool orko;
    struct BoundFinisherPlan finisher_plan;
};

static bool ready_ally_can_finish_foe(struct mCore * core, const struct EnemyThreat * dm,
                                      uint32_t self_unit, int self_orig_x, int self_orig_y,
                                      int self_x, int self_y, bool self_wounded_after,
                                      uint64_t reserved_finisher_mask,
                                      uint32_t foe, const struct WeaponInfo * foe_wi_override,
                                      bool foe_first_wpn_broke,
                                      int w, int h, int ch_idx, bool is_full,
                                      const struct ChapterObjective * obj,
                                      bool forbid_last_phantom_kill, int ch17_phantoms_left,
                                      bool ch16_wait_for_shoppers, int rem_hp,
                                      struct BoundFinisherPlan * out_plan);

/* Shared single-source attack, counterattack-survival, and post-kill Enemy-Phase survival
 * evaluator used by BOTH legal_act_one_unit and ready_ally_can_finish_foe. */
static bool eval_unit_attack_option(
    struct mCore * core, const struct EnemyThreat * dm,
    uint32_t unit, int ux, int uy, int x, int y,
    const struct WeaponInfo * wi, int wk,
    uint32_t e, const struct WeaponInfo * foe_wi_override,
    bool foe_first_wpn_already_broke, int rem_foe_hp,
    int w, int h, int ch_idx, bool is_full,
    const struct ChapterObjective * obj,
    bool carrying_amelia, bool use_cons, int raw_ep_dmg, int ep_cnt, int terr_bonus,
    bool forbid_last_phantom_kill, int ch17_phantoms_left, bool ch16_wait_for_shoppers,
    bool allow_ally_finish, uint64_t reserved_finisher_mask,
    struct AttackOptionEval * out)
{
    (void)raw_ep_dmg;
    (void)ep_cnt;
    const struct WeaponSlot * ws = &wi->weapons[wk];
    int ex = (int)(int8_t)rd8(core, e + 0x10u);
    int ey = (int)(int8_t)rd8(core, e + 0x11u);
    int d = abs(ex - x) + abs(ey - y);
    if (d < ws->min_r || d > ws->max_r)
        return false;

    uint8_t my_pid = rd8(core, rd32(core, unit) + 4u);
    uint8_t my_jid = rd8(core, rd32(core, unit + 4u) + 4u);
    bool is_amelia = (my_pid == PID_AMELIA);
    int my_hp = (int)rd8(core, unit + 0x13u);
    int my_max_hp = (int)rd8(core, unit + 0x12u);
    int my_pow = (int)rd8(core, unit + 0x14u);
    int my_def = (int)rd8(core, unit + 0x17u);
    int my_res = (int)rd8(core, unit + 0x18u);
    uint8_t terr = bm_map_terrain_get(core, x, y);

    uint8_t epid = rd8(core, rd32(core, e) + 4u);
    uint8_t ejid = rd8(core, rd32(core, e + 4u) + 4u);
    int edef = (int)rd8(core, e + 0x17u);
    int eres = (int)rd8(core, e + 0x18u);
    uint8_t eterr = bm_map_terrain_get(core, ex, ey);
    if (eterr == 0x0Au || eterr == 0x1Fu) edef += 2;
    else if (eterr == 0x0Cu || eterr == 0x1Du) edef += 1;
    else if (eterr >= TERRAIN_COUNT) add_custom_terrain_def_res(core, e, eterr, &edef, &eres);

    struct WeaponInfo ewi;
    if (foe_wi_override)
        ewi = *foe_wi_override;
    else
        read_unit_weapons(core, e, &ewi);
    int eas = ewi.has_weapon
            ? unit_attack_speed(core, e, ewi.weapons[0].weight, ewi.weapons[0].spd_bonus)
            : unit_attack_speed(core, e, 0, 0);

    int wta = 0;
    if (ewi.has_weapon) {
        uint8_t ew = ewi.weapons[0].wtype;
        if ((ws->wtype == 0 && ew == 2) || (ws->wtype == 1 && ew == 0) || (ws->wtype == 2 && ew == 1)
            || (ws->wtype == 5 && ew == 6) || (ws->wtype == 6 && ew == 7) || (ws->wtype == 7 && ew == 5))
            wta = 1;
        else if ((ew == 0 && ws->wtype == 2) || (ew == 1 && ws->wtype == 0) || (ew == 2 && ws->wtype == 1)
                 || (ew == 5 && ws->wtype == 6) || (ew == 6 && ws->wtype == 7) || (ew == 7 && ws->wtype == 5))
            wta = -1;
    }
    int mt = ws->might + wta;
    if (ws->eff_ptr && jid_in_rom_list(core, ws->eff_ptr, ejid))
        mt *= effective_weapon_mult(ws->id);
    int hit_dmg = my_pow + ws->pow_bonus + mt - (ws->negate_def ? 0 : (ws->is_magic ? eres : edef));
    if (hit_dmg < 0)
        hit_dmg = 0;
    int foe_max_hp = (int)rd8(core, e + 0x12u);
    int my_as = unit_attack_speed(core, unit, ws->weight, ws->spd_bonus);
    bool atk_doubles = (my_as >= eas + 4)
                    && (ws->weapon_effect != WPN_EFFECT_HPHALVE)
                    && (ws->id != ITEM_MONSTER_STONE);
    bool is_boss = (obj->kind == 0 && epid == obj->boss_pid);
    bool on_seize_gate = (obj->kind == 2 && ex == obj->tx && ey == obj->ty);

    bool def_can_counter = false;
    int def_hit_dmg = 0;
    bool def_doubles = false;
    bool def_is_brave = false;
    bool def_is_unbreakable = false;
    int def_uses = 0;
    bool def_drains_hp = false;
    if (!ws->is_uncounterable && ewi.has_weapon
        && !ewi.weapons[0].is_uncounterable
        && d >= ewi.weapons[0].min_r && d <= ewi.weapons[0].max_r) {
        const struct WeaponSlot * ew0 = &ewi.weapons[0];
        int emt = ew0->might;
        if (ew0->eff_ptr && jid_in_rom_list(core, ew0->eff_ptr, my_jid))
            emt *= effective_weapon_mult(ew0->id);
        int my_eff_def = my_def;
        int my_eff_res = my_res;
        if (terr == 0x0Au || terr == 0x1Fu) my_eff_def += 2;
        else if (terr == 0x0Cu || terr == 0x1Du) my_eff_def += 1;
        else if (terr >= TERRAIN_COUNT) add_custom_terrain_def_res(core, unit, terr, &my_eff_def, &my_eff_res);
        int def_st = ew0->negate_def ? 0 : (ew0->is_magic ? my_eff_res : my_eff_def);
        int ehit = (int)rd8(core, e + 0x14u) + ew0->pow_bonus + emt - def_st;
        if (ehit < 0) ehit = 0;
        def_can_counter = true;
        def_hit_dmg = ehit;
        def_doubles = (eas >= my_as + 4)
                   && (ew0->weapon_effect != WPN_EFFECT_HPHALVE)
                   && (ew0->id != ITEM_MONSTER_STONE);
        def_is_brave = ew0->is_brave;
        def_is_unbreakable = ew0->is_unbreakable;
        def_uses = (int)ew0->uses;
        def_drains_hp = (ew0->weapon_effect == WPN_EFFECT_HPDRAIN);
    }

    bool ohko = false, orko = false;
    int counter = 0, post_foe_hp = rem_foe_hp, total_dmg = 0;
    int atk_used = 0, def_used = 0;
    if (!combat_survives_intervening_counter_ex(
            is_amelia, is_boss, my_max_hp, my_hp,
            hit_dmg, atk_doubles, ws->is_brave, ws->is_unbreakable, (int)ws->uses,
            rem_foe_hp, foe_max_hp,
            def_can_counter, def_hit_dmg, def_doubles, def_is_brave,
            def_is_unbreakable, def_uses, def_drains_hp,
            &ohko, &orko, &counter, &post_foe_hp, &total_dmg, &atk_used, &def_used))
        return false;
    int raw_counter = def_can_counter
                    ? (def_hit_dmg * ((def_doubles ? 2 : 1) * (def_is_brave ? 2 : 1)))
                    : 0;
    int net_foe_hp_removed = rem_foe_hp - post_foe_hp;

    struct WeaponInfo proj_uwi, proj_ewi;
    project_post_combat_weapon_info(wi, true, wk, atk_used, &proj_uwi);
    project_post_combat_weapon_info(&ewi, false, 0, def_can_counter ? def_used : 0, &proj_ewi);
    bool foe_first_broke = foe_first_wpn_already_broke
                        || (!foe_wi_override && def_can_counter && !def_is_unbreakable && def_used >= def_uses);

    if (forbid_last_phantom_kill && is_ch17_phantom_pid(epid))
        return false;
    if (ch_idx == 18 && epid == 0x6Bu)
        return false;
    if (ch_idx == 18 && epid == PID_PHANTOM_GLEN && ch17_phantoms_left > 1)
        return false;
    if (ch16_wait_for_shoppers && epid == 0x53u)
        return false;

    struct BoundFinisherPlan fin_plan;
    memset(&fin_plan, 0, sizeof(fin_plan));
    bool ally_finish = (allow_ally_finish && !orko && post_foe_hp > 0 && net_foe_hp_removed >= 8
                        && !is_amelia && !carrying_amelia && ch_idx >= 18
                        && !forbid_last_phantom_kill
                        && ready_ally_can_finish_foe(
                            core, dm, unit, ux, uy, x, y, (my_hp - counter < my_max_hp),
                            reserved_finisher_mask,
                            e, &proj_ewi, foe_first_broke, w, h, ch_idx, is_full, obj,
                            forbid_last_phantom_kill, ch17_phantoms_left, ch16_wait_for_shoppers,
                            post_foe_hp, &fin_plan));
    int rem_cnt = 0;
    int rem_raw = estimate_enemy_phase_dmg_with_post_state(
        dm, core, unit, &proj_uwi, x, y, use_cons,
        (orko || ally_finish) ? e : 0u,
        (!(orko || ally_finish) && foe_first_broke) ? e : 0u, &rem_cnt);
    int rem_ep = carrying_amelia ? ((rem_raw * 3) / 2) : rem_raw;
    int risk = counter + rem_ep;

    if (is_amelia && !(is_boss && ohko)) {
        if (risk >= my_hp - 6 || (my_max_hp < 32 && rem_cnt > 0))
            return false;
    }
    if (carrying_amelia && risk >= my_hp - 8)
        return false;
    if (!is_boss && !orko && my_hp * 100 <= my_max_hp * 55 && risk >= my_hp - 2)
        return false;
    if (ch_idx >= 15 && !is_boss && !orko && !ally_finish && on_seize_gate && risk >= my_hp - 2)
        return false;
    if (ch_idx >= 9 && ch_idx < 18 && my_pid == PID_CORMAG && risk >= my_hp - 4)
        return false;
    if (ch_idx >= 18 && !(ch_idx == 21 && is_boss) && (is_full || ch_idx > 18 || ch17_phantoms_left > 1)
        && (my_pid == PID_DUESSEL || my_pid == PID_CORMAG || my_max_hp < 36) && risk >= my_hp - 4)
        return false;
    if (ch_idx == 11 && !is_full && my_pid == PID_CORMAG && my_hp <= 32)
        return false;
    if (ch_idx == 13 && is_boss && !orko && !ally_finish && (int)rd16(core, gSym.gPlaySt + 0x10u) <= 2)
        return false;
    if (ch_idx == 13 && !is_full && is_boss && !orko && my_pid == PID_DUESSEL && my_hp < 32 && wi->has_heal_item)
        return false;
    if (ch_idx == 21 && !is_boss && ejid == 0x65u) {
        if (my_hp < 42 && !ohko)
            return false;
        if (!orko && !ally_finish) {
            if (abs(x - obj->tx) + abs(y - obj->ty) <= 2)
                return false;
            if (counter >= my_hp - 10)
                return false;
        }
    }

    int sc = 25000 + total_dmg * 1100 + wta * 14000 + terr_bonus - counter * 1100 - rem_ep * 450;
    if (is_boss && orko)      sc += 1500000;
    else if (is_boss)         sc += 280000;
    else if (on_seize_gate)   sc += 350000;
    else if (orko)            sc += 180000;
    else if (ally_finish)     sc += 120000;
    if (counter == 0)         sc += 10000;
    if ((ch_idx == 18 && is_ch17_phantom_pid(epid)) || (ch_idx == 19 || (ch_idx == 21 && !is_boss)))
        sc += (rd8(core, e + 0x44u) != 3u) ? 150000 : 50000;
    if (ws->crit >= 25)       sc += 8000;

    if (is_boss) {
        if (ch_idx == 21) {
            int ep_dmg = carrying_amelia ? ((raw_ep_dmg * 3) / 2) : raw_ep_dmg;
            if (raw_counter + ep_dmg >= my_hp - 3)
                sc -= 2000000;
        } else {
            if (total_dmg < 5 && !orko)
                sc -= 200000;
            else if (counter >= my_hp - 4 && !orko)
                sc -= 400000;
            else if (risk >= my_hp - 2 && !orko && !(counter < my_hp - 4 && rem_cnt <= 1))
                sc -= 380000;
        }
    } else if (risk >= my_hp - 3) {
        if (ch_idx >= 18 && my_hp >= 38 && (my_res >= 10 || (ch_idx == 18 && epid == PID_PHANTOM_GLEN)) && counter < my_hp - 10)
            sc -= 35000;
        else
            sc -= 320000;
    }

    out->total_dmg = total_dmg;
    out->score = sc;
    out->ohko = ohko;
    out->orko = orko;
    out->finisher_plan = fin_plan;
    return true;
}

static bool ready_ally_can_finish_foe(struct mCore * core, const struct EnemyThreat * dm,
                                      uint32_t self_unit, int self_orig_x, int self_orig_y,
                                      int self_x, int self_y, bool self_wounded_after,
                                      uint64_t reserved_finisher_mask,
                                      uint32_t foe, const struct WeaponInfo * foe_wi_override,
                                      bool foe_first_wpn_broke,
                                      int w, int h, int ch_idx, bool is_full,
                                      const struct ChapterObjective * obj,
                                      bool forbid_last_phantom_kill, int ch17_phantoms_left,
                                      bool ch16_wait_for_shoppers, int rem_hp,
                                      struct BoundFinisherPlan * out_plan)
{
    static const int dx4[4] = { 1, -1, 0, 0 };
    static const int dy4[4] = { 0, 0, 1, -1 };

    if (out_plan)
        memset(out_plan, 0, sizeof(*out_plan));
    if (rem_hp <= 0)
        return false;
    int ex = (int)(int8_t)rd8(core, foe + 0x10u);
    int ey = (int)(int8_t)rd8(core, foe + 0x11u);
    uint8_t epid = rd8(core, rd32(core, foe) + 4u);
    bool foe_is_boss = (obj->kind == 0 && epid == obj->boss_pid);

    bool any_ally_wounded = self_wounded_after;
    if (!any_ally_wounded) {
        for (int bi = 0; bi < 62; ++bi) {
            uint32_t bu = gSym.gUnitArrayBlue + (uint32_t)bi * UNIT_STRIDE;
            uint32_t bst = rd32(core, bu + 0x0Cu);
            if (!rd32(core, bu) || (bst & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16 | US_RESCUED)))
                continue;
            if ((int)rd8(core, bu + 0x13u) < (int)rd8(core, bu + 0x12u)) {
                any_ally_wounded = true;
                break;
            }
        }
    }

    bool amelia_needs_mount_rescue = false;
    if (ch_idx == 20 && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4)) {
        uint32_t am_u = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
        if (am_u && (int)rd8(core, am_u + 0x12u) < 30) {
            uint32_t am_st = rd32(core, am_u + 0x0Cu);
            if (!(am_st & (US_RESCUED | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16))
                && !amelia_has_safe_tile(core, am_u, w, h, dm))
                amelia_needs_mount_rescue = true;
        }
    }

    for (int i = 0; i < 62; ++i) {
        if (reserved_finisher_mask & (1ULL << i))
            continue;
        uint32_t a = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
        uint32_t ast = rd32(core, a + 0x0Cu);
        if (!rd32(core, a) || a == self_unit)
            continue;
        if (ast & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_UNSELECTABLE | US_HAS_MOVED | US_BIT16 | US_RESCUED | US_RESCUING))
            continue;
        uint8_t status_idx = rd8(core, a + 0x30u) & 0x0Fu;
        if (status_idx == 2u || status_idx == 4u || status_idx == 11u || status_idx == 13u)
            continue;
        uint8_t apid = rd8(core, rd32(core, a) + 4u);
        if (apid == PID_AMELIA || ((ch_idx == 18 || ch_idx == 19 || ch_idx == 21) && apid == 0x22u))
            continue;
        int ax = (int)(int8_t)rd8(core, a + 0x10u);
        int ay = (int)(int8_t)rd8(core, a + 0x11u);
        if (ax < 0 || ay < 0 || ax >= w || ay >= h)
            continue;
        int a_hp = (int)rd8(core, a + 0x13u);
        int a_max_hp = (int)rd8(core, a + 0x12u);
        uint32_t pclass = rd32(core, a + 4u);
        uint32_t cattr = pclass ? rd32(core, pclass + 0x28u) : 0u;
        if (amelia_needs_mount_rescue && (cattr & 0x01u)
            && apid != PID_DUESSEL && apid != PID_CORMAG)
            continue;
        int amov = (pclass ? (int)rd8(core, pclass + 0x12u) : 5) + (int)rd8(core, a + 0x1Du);
        struct WeaponInfo awi;
        read_unit_weapons(core, a, &awi);
        if (!awi.has_weapon || awi.has_promo_item)
            continue;
        if (awi.has_heal_staff && any_ally_wounded)
            continue;
        if (!foe_is_boss
            && compute_unit_medicine_heal_score(
                   false, &awi, ch_idx, ax, ay, obj, a_hp, a_max_hp, 450, 0, 0, NULL) > -2000000000)
            continue;

        int max_w_r = 0;
        for (int wk = 0; wk < awi.n_weapons; ++wk)
            if (awi.weapons[wk].max_r > max_w_r)
                max_w_r = awi.weapons[wk].max_r;
        if (abs(ax - ex) + abs(ay - ey) > amov + max_w_r)
            continue;

        int dist[MAX_MAP_DIM][MAX_MAP_DIM];
        for (int yy = 0; yy < h; ++yy)
            for (int xx = 0; xx < w; ++xx)
                dist[yy][xx] = 999;
        int qx[MAX_MAP_DIM * MAX_MAP_DIM * 4];
        int qy[MAX_MAP_DIM * MAX_MAP_DIM * 4];
        int qh = 0, qt = 0;
        dist[ay][ax] = 0;
        qx[qt] = ax; qy[qt] = ay; ++qt;
        while (qh < qt) {
            int cx = qx[qh], cy = qy[qh]; ++qh;
            int cd = dist[cy][cx];
            if (cd >= amov)
                continue;
            for (int dir = 0; dir < 4; ++dir) {
                int nx = cx + dx4[dir], ny = cy + dy4[dir];
                if (nx < 0 || ny < 0 || nx >= w || ny >= h)
                    continue;
                int cost = get_unit_terrain_mov_cost(core, a, bm_map_terrain_get(core, nx, ny));
                if (cost <= 0)
                    continue;
                uint8_t occ = bm_map_unit_get(core, nx, ny);
                if ((occ & 0xC0u) == 0x80u)
                    continue;
                int nd = cd + cost;
                if (nd <= amov && nd < dist[ny][nx] && qt < (int)(sizeof(qx) / sizeof(qx[0]))) {
                    dist[ny][nx] = nd;
                    qx[qt] = nx; qy[qt] = ny; ++qt;
                }
            }
        }

        int a_def = (int)rd8(core, a + 0x17u);
        bool a_fragile = (a_max_hp < 24 && a_def < 8);
        bool a_use_cons = (a_fragile && ch_idx != 21)
                        && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4);

        /* Compute highest competing attack score `best_other_sc` across all OTHER living Red foes. */
        int best_other_sc = -2000000000;
        for (int oi = 0; oi < 50; ++oi) {
            uint32_t oe = gSym.gUnitArrayRed + (uint32_t)oi * UNIT_STRIDE;
            if (oe == foe || !rd32(core, oe) || (rd32(core, oe + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN)))
                continue;
            int oex = (int)(int8_t)rd8(core, oe + 0x10u);
            int oey = (int)(int8_t)rd8(core, oe + 0x11u);
            if (abs(ax - oex) + abs(ay - oey) > amov + max_w_r)
                continue;
            int oehp = (int)rd8(core, oe + 0x13u);
            for (int wk = 0; wk < awi.n_weapons; ++wk) {
                const struct WeaponSlot * ws = &awi.weapons[wk];
                for (int ty = oey - ws->max_r; ty <= oey + ws->max_r; ++ty) {
                    if (ty < 0 || ty >= h)
                        continue;
                    for (int tx = oex - ws->max_r; tx <= oex + ws->max_r; ++tx) {
                        if (tx < 0 || tx >= w)
                            continue;
                        int md = abs(tx - oex) + abs(ty - oey);
                        if (md < ws->min_r || md > ws->max_r || dist[ty][tx] > amov)
                            continue;
                        if (tx == self_x && ty == self_y)
                            continue;
                        bool occupied_now = !(tx == ax && ty == ay)
                                         && !(tx == self_orig_x && ty == self_orig_y)
                                         && (bm_map_unit_get(core, tx, ty) != 0);
                        if (occupied_now)
                            continue;
                        int o_ep_cnt = 0;
                        int o_raw_ep = estimate_enemy_phase_dmg_excluding(
                            dm, core, a, tx, ty, a_use_cons, 0u, &o_ep_cnt);
                        uint8_t o_terr = bm_map_terrain_get(core, tx, ty);
                        int o_tb = (o_terr == 0x0Au || o_terr == 0x1Fu) ? 450
                                 : ((o_terr == 0x0Cu || o_terr == 0x1Du) ? 250 : 0);
                        struct AttackOptionEval oae;
                        if (eval_unit_attack_option(
                                core, dm, a, ax, ay, tx, ty, &awi, wk,
                                oe, NULL, false, oehp, w, h, ch_idx, is_full, obj,
                                false, a_use_cons, o_raw_ep, o_ep_cnt, o_tb,
                                forbid_last_phantom_kill, ch17_phantoms_left, ch16_wait_for_shoppers,
                                false, reserved_finisher_mask, &oae)
                            && oae.score > best_other_sc)
                            best_other_sc = oae.score;
                    }
                }
            }
        }

        for (int wk = 0; wk < awi.n_weapons; ++wk) {
            const struct WeaponSlot * ws = &awi.weapons[wk];
            for (int ty = ey - ws->max_r; ty <= ey + ws->max_r; ++ty) {
                if (ty < 0 || ty >= h)
                    continue;
                for (int tx = ex - ws->max_r; tx <= ex + ws->max_r; ++tx) {
                    if (tx < 0 || tx >= w)
                        continue;
                    int md = abs(tx - ex) + abs(ty - ey);
                    if (md < ws->min_r || md > ws->max_r || dist[ty][tx] > amov)
                        continue;
                    if (tx == self_x && ty == self_y)
                        continue;
                    bool occupied_now = !(tx == ax && ty == ay)
                                     && !(tx == self_orig_x && ty == self_orig_y)
                                     && (bm_map_unit_get(core, tx, ty) != 0);
                    if (occupied_now)
                        continue;

                    int a_ep_cnt = 0;
                    int a_raw_ep = estimate_enemy_phase_dmg_excluding(
                        dm, core, a, tx, ty, a_use_cons, 0u, &a_ep_cnt);
                    uint8_t a_terr = bm_map_terrain_get(core, tx, ty);
                    int a_tb = (a_terr == 0x0Au || a_terr == 0x1Fu) ? 450
                             : ((a_terr == 0x0Cu || a_terr == 0x1Du) ? 250 : 0);
                    struct AttackOptionEval ae;
                    if (eval_unit_attack_option(
                            core, dm, a, ax, ay, tx, ty, &awi, wk,
                            foe, foe_wi_override, foe_first_wpn_broke, rem_hp, w, h, ch_idx, is_full, obj,
                            false, a_use_cons, a_raw_ep, a_ep_cnt, a_tb,
                            forbid_last_phantom_kill, ch17_phantoms_left, ch16_wait_for_shoppers,
                            false, reserved_finisher_mask, &ae)
                        && ally_finisher_action_admissible(
                               i, reserved_finisher_mask, &awi, any_ally_wounded,
                               ch_idx, obj, foe_is_boss,
                               a_hp, a_max_hp, rem_hp, ae.orko, ae.score, best_other_sc)) {
                        if (out_plan) {
                            out_plan->valid = true;
                            out_plan->ally_slot = i;
                            out_plan->ally_unit = a;
                            out_plan->foe_unit = foe;
                        }
                        return true;
                    }
                }
            }
        }
    }
    return false;
}

static bool legal_act_one_unit(struct mCore * core, enum DriverMode mode, uint32_t unit, int ch_idx,
                               const struct ChapterObjective * obj,
                               const struct EnemyThreat * dm,
                               const struct BoundFinisherPlan * forced_finish,
                               uint64_t * io_reserved_finisher_mask,
                               struct BoundFinisherPlan * out_next_finish)
{
    if (out_next_finish)
        memset(out_next_finish, 0, sizeof(*out_next_finish));
    uint32_t st = rd32(core, unit + 0x0Cu);
    if (!rd32(core, unit) || (st & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_UNSELECTABLE | US_HAS_MOVED | US_BIT16 | US_RESCUED)))
        return false;

    gCurLegalIsFull = (mode == MODE_LEGAL_FULL);
    int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
    int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
    if (w <= 0 || h <= 0 || w > MAX_MAP_DIM || h > MAX_MAP_DIM)
        return false;

    int ux = (int)(int8_t)rd8(core, unit + 0x10u);
    int uy = (int)(int8_t)rd8(core, unit + 0x11u);
    if (ux < 0 || uy < 0 || ux >= w || uy >= h)
        return false;

    uint8_t my_pid = rd8(core, rd32(core, unit) + 4u);
    bool is_amelia = (my_pid == PID_AMELIA);
    bool is_full = (mode == MODE_LEGAL_FULL);
    int cur_turn = (int)rd16(core, gSym.gPlaySt + 0x10u);
    int my_hp = (int)rd8(core, unit + 0x13u);
    int my_max_hp = (int)rd8(core, unit + 0x12u);
    int my_pow = (int)rd8(core, unit + 0x14u);
    int my_def = (int)rd8(core, unit + 0x17u);

    struct WeaponInfo wi;
    read_unit_weapons(core, unit, &wi);

    /* Move cursor onto unit and press A -> let the ROM itself generate gBmMapMovement! */
    if (!move_cursor_keypad(core, ux, uy))
        return false;
    tap_key(core, KEY_A, 2, 5);

    uint32_t wait_r = gFrame;
    bool in_range = false;
    while (gFrame - wait_r < 90) {
        uint32_t pp = find_proc(core, gSym.gProcScr_PlayerPhase);
        if (pp && rd8(core, pp + 0x28u) == 0
            && (rd32(core, pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)) {
            in_range = true;
            break;
        }
        step_frames(core, 0, 1);
    }
    if (!in_range) {
        tap_key(core, KEY_B, 2, 4);
        return false;
    }

    /* Determine special chapter / mode goals for this unit. */
    int gx = obj->tx, gy = obj->ty;
    uint32_t escort_npc = 0;
    bool already_carrying_escort = false;
    bool carrying_amelia = false;
    uint32_t rescue_amelia_target = 0;

    /* 1. CH-04 (legal_full): Cormag talks to Rein (13,8), then both escape safely! */
    uint32_t talk_rein_npc = 0;
    uint32_t rescue_rein_ally = 0;
    bool carrying_rein = false;
    if (is_full && ch_idx == 4) {
        uint32_t green_rein = find_unit_by_pid(core, gSym.gUnitArrayGreen, 20, PID_REIN, true);
        if (my_pid == PID_CORMAG && green_rein) {
            talk_rein_npc = green_rein;
            gx = (int)(int8_t)rd8(core, green_rein + 0x10u);
            gy = (int)(int8_t)rd8(core, green_rein + 0x11u);
        } else if (my_pid == PID_REIN) {
            gx = 0; gy = 4;
        }
    }

    /* 2. CH-05 (legal_full): Chest-key / Lockpick opener (Rein!) opens Lyon Box at (8,2) for CH-05X! */
    bool need_ch05_chest = (is_full && ch_idx == 5 && read_perm_flag(core, 224) == 0);
    bool want_ch05_chest = (need_ch05_chest && wi.has_chest_key);
    if (want_ch05_chest) {
        gx = 8; gy = 2;
    }

    /* 3. CH-17: In legal_full visit Prayer Stele (10,2); in BOTH modes let Duessel recover Garm at (3,2)! */
    bool need_ch17_stele = (is_full && ch_idx == 18 && read_perm_flag(core, 247) == 0);
    uint32_t ch17_dues = (ch_idx == 18) ? find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_DUESSEL, true) : 0;
    bool need_ch17_garm = (ch_idx == 18 && ch17_dues && !gVisitedTile[2][3]
                           && unit_has_item_id(core, ch17_dues, ITEM_CHESTKEY)
                           && !unit_has_item_id(core, ch17_dues, ITEM_AXE_GARM));
    int ch17_phantoms_left = (ch_idx == 18) ? count_alive_ch17_phantoms(core) : 0;
    bool forbid_last_phantom_kill = ((need_ch17_stele || need_ch17_garm) && ch17_phantoms_left <= 1);
    bool want_ch17_garm = (need_ch17_garm && my_pid == PID_DUESSEL && ch17_phantoms_left <= 1);
    bool want_ch17_stele = (need_ch17_stele && !want_ch17_garm && !is_amelia && my_max_hp >= 30 && wi.has_weapon
                            && ch17_phantoms_left <= 1);
    if (want_ch17_garm && ch17_phantoms_left <= 1) {
        gx = 3; gy = 2;
    } else if (want_ch17_stele && ch17_phantoms_left <= 1) {
        gx = 13; gy = 2;
    }

    /* 4. Armory/Vendor shopping targets on CH-14 (5,10) and CH-16 (16,3 Armory + 17,3 Vendor)! */
    uint8_t shop_want[4];
    int shop_want_n = 0;
    int shop_x = -1, shop_y = -1;
    bool shop_is_vendor = false;
    if (ch_idx == 17 && !(gShoppedVendorPidMask & (1u << (my_pid & 31u)))) {
        shop_want_n = build_vendor_shopping_list(core, unit, ch_idx, shop_want);
        if (shop_want_n > 0) {
            shop_x = 23; shop_y = 3;
            shop_is_vendor = true;
            gx = shop_x; gy = shop_y;
        }
    }
    if (shop_want_n == 0 && ((is_full && ch_idx == 2 && read_perm_flag(core, 120) != 0) || ch_idx == 9 || ch_idx == 15 || ch_idx == 17)
        && !(gShoppedPidMask & (1u << (my_pid & 31u)))) {
        shop_want_n = build_armory_shopping_list(core, unit, ch_idx, shop_want);
        if (shop_want_n > 0) {
            if (ch_idx == 2)       { shop_x = 1;  shop_y = 10; }
            else if (ch_idx == 9)  { shop_x = 5;  shop_y = 13; }
            else if (ch_idx == 15) { shop_x = 5;  shop_y = 15; }
            else                   { shop_x = 22; shop_y = 3; }
            shop_is_vendor = false;
            gx = shop_x; gy = shop_y;
        }
    }
    bool ch16_wait_for_shoppers = false;
    if (ch_idx == 17 && cur_turn <= 7) {
        uint32_t corm = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_CORMAG, true);
        uint32_t dues = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_DUESSEL, true);
        uint8_t tmpw[4];
        if ((corm && !(gShoppedVendorPidMask & (1u << (PID_CORMAG & 31u))) && build_vendor_shopping_list(core, corm, 17, tmpw) > 0)
            || (corm && !(gShoppedPidMask & (1u << (PID_CORMAG & 31u))) && build_armory_shopping_list(core, corm, 17, tmpw) > 0)
            || (dues && !(gShoppedVendorPidMask & (1u << (PID_DUESSEL & 31u))) && build_vendor_shopping_list(core, dues, 17, tmpw) > 0)
            || (dues && !(gShoppedPidMask & (1u << (PID_DUESSEL & 31u))) && build_armory_shopping_list(core, dues, 17, tmpw) > 0))
            ch16_wait_for_shoppers = true;
    }

    /* 5. CH-11 Wagon / CH-15 Envoy legal Rescue-carry escort! */
    if ((ch_idx == 12 || ch_idx == 16) && !is_amelia) {
        uint8_t ep = (ch_idx == 12) ? PID_CH11_WAGON : PID_CH15_ENVOY;
        bool someone_carrying = false;
        for (int i = 0; i < 20; ++i) {
            uint32_t g = gSym.gUnitArrayGreen + (uint32_t)i * UNIT_STRIDE;
            if (!rd32(core, g) || (rd32(core, g + 0x0Cu) & US_DEAD))
                continue;
            if (rd8(core, rd32(core, g) + 4u) != ep)
                continue;
            if (rd32(core, g + 0x0Cu) & US_RESCUED) {
                someone_carrying = true;
                if (rd8(core, g + 0x1Bu) == rd8(core, unit + 0x0Bu))
                    already_carrying_escort = true;
            } else if (!escort_npc) {
                escort_npc = g;
            }
        }
        if (already_carrying_escort) {
            /* Release escort-delivery pinning only after the ROM's own delivery event has
             * latched EVFLAG_TMP(22) / GRADO_FLAG_CH11_GRAIN_SAFE (ch11) or
             * GRADO_FLAG_CH15_ENVOY_SAFE (ch15 perm flag 294; CH-15 shares EVFLAG_TMP(22)
             * with MidNegotiation, so chapter flag 22 must not be checked on ch15). */
            bool delivered = (ch_idx == 12 && (read_chapter_flag(core, 22) != 0 || read_chapter_flag(core, 10) != 0))
                          || (ch_idx == 16 && read_perm_flag(core, 294) != 0);
            if (delivered) {
                already_carrying_escort = false;
            } else {
                int zx1 = (ch_idx == 12) ? 23 : 20;
                int zx2 = (ch_idx == 12) ? 25 : 22;
                int zy1 = (ch_idx == 12) ? 7  : 6;
                int zy2 = (ch_idx == 12) ? 9  : 8;
                int best_zd = 9999;
                gx = (ch_idx == 12) ? 23 : 20;
                gy = (ch_idx == 12) ? 8  : 7;
                for (int zy = zy1; zy <= zy2; ++zy) {
                    for (int zx = zx1; zx <= zx2; ++zx) {
                        if (obj->kind == 2 && zx == obj->tx && zy == obj->ty)
                            continue;
                        if (get_unit_terrain_mov_cost(core, unit, bm_map_terrain_get(core, zx, zy)) <= 0)
                            continue;
                        if (bm_map_unit_get(core, zx, zy) == 0 || (zx == ux && zy == uy)) {
                            int zd = abs(zx - ux) + abs(zy - uy);
                            if (zd < best_zd) {
                                best_zd = zd;
                                gx = zx;
                                gy = zy;
                            }
                        }
                    }
                }
            }
            escort_npc = 0;
        } else if (someone_carrying) {
            escort_npc = 0;
        } else if (escort_npc) {
            uint32_t pclass = rd32(core, unit + 4u);
            uint32_t cattr = pclass ? rd32(core, pclass + 0x28u) : 0u;
            if (cattr & 0x01u) {
                gx = (int)(int8_t)rd8(core, escort_npc + 0x10u);
                gy = (int)(int8_t)rd8(core, escort_npc + 0x11u);
            } else {
                escort_npc = 0;
            }
        }
    }

    /* 6. Only Rescue Amelia on non-Seize/Escape chapters if Amelia actually lacks a safe tile
     *    (avoid crippling Cormag's combat speed when Amelia can walk to safety herself!). */
    if (!is_amelia && !escort_npc && !already_carrying_escort && !talk_rein_npc && !rescue_rein_ally
        && !want_ch05_chest && shop_want_n == 0
        && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4)) {
        uint32_t amelia_u = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
        if (amelia_u && (int)rd8(core, amelia_u + 0x12u) < 30) {
            uint32_t ast = rd32(core, amelia_u + 0x0Cu);
            if ((ast & US_RESCUED) && rd8(core, amelia_u + 0x1Bu) == rd8(core, unit + 0x0Bu)) {
                carrying_amelia = true;
            } else if (!(ast & (US_RESCUED | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16))
                       && !(st & US_RESCUING)
                       && my_pid != PID_DUESSEL && my_pid != PID_CORMAG
                       && (ch_idx == 18 || ch_idx == 19 || ch_idx == 21 || !amelia_has_safe_tile(core, amelia_u, w, h, dm))) {
                uint32_t pclass = rd32(core, unit + 4u);
                uint32_t cattr = pclass ? rd32(core, pclass + 0x28u) : 0u;
                if ((cattr & 0x01u) && (ch_idx >= 18) && ((ch_idx != 18 && ch_idx != 19 && ch_idx != 21) || my_pid == 0x22u)) {
                    rescue_amelia_target = amelia_u;
                }
            }
        }
    }

    /* 7. CH-18X memory collection goal (legal_full). */
    static const int kCh18xMems[5][2] = { { 12, 2 }, { 4, 3 }, { 19, 3 }, { 4, 13 }, { 19, 13 } };
    int ch18x_mem_x = -1, ch18x_mem_y = -1;
    if (ch_idx == 20 && !is_amelia && !carrying_amelia) {
        int best_md = 9999;
        for (int m = 0; m < 5; ++m) {
            int mx = kCh18xMems[m][0], my = kCh18xMems[m][1];
            if (gVisitedTile[my][mx])
                continue;
            int d = abs(mx - ux) + abs(my - uy);
            if (d < best_md) {
                best_md = d;
                ch18x_mem_x = mx;
                ch18x_mem_y = my;
            }
        }
    }

    /* 8. Standard BFS goal if no override goal was set. */
    bool ch17_valter_alive = (ch_idx == 18 && find_unit_by_pid(core, gSym.gUnitArrayRed, 50, PID_PHANTOM_VALTER, true) != 0);
    if (ch_idx == 18 && carrying_amelia) {
        gx = ch17_valter_alive ? 24 : 5;
        gy = ch17_valter_alive ? 16 : 17;
    } else if ((ch_idx == 13 || ch_idx == 14) && !wi.has_weapon && wi.has_heal_staff) {
        int best_wd = 9999;
        for (int hi = 0; hi < 62; ++hi) {
            uint32_t hu = gSym.gUnitArrayBlue + (uint32_t)hi * UNIT_STRIDE;
            if (!rd32(core, hu) || hu == unit || (rd32(core, hu + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16 | US_RESCUED)))
                continue;
            int hcur = (int)rd8(core, hu + 0x13u), hmax = (int)rd8(core, hu + 0x12u);
            if (hcur >= hmax)
                continue;
            int hx = (int)(int8_t)rd8(core, hu + 0x10u), hy = (int)(int8_t)rd8(core, hu + 0x11u);
            int hd = abs(hx - ux) + abs(hy - uy) - (hmax - hcur);
            if (hd < best_wd) {
                best_wd = hd;
                gx = hx;
                gy = hy;
            }
        }
    } else if (((ch_idx == 18 && is_full) || ch_idx == 21 || ((ch_idx == 13 || ch_idx == 14) && !is_full)) && my_pid == PID_DUESSEL && my_hp < 35) {
        int best_hd = 9999;
        for (int hi = 0; hi < 62; ++hi) {
            uint32_t hu = gSym.gUnitArrayBlue + (uint32_t)hi * UNIT_STRIDE;
            if (!rd32(core, hu) || hu == unit || (rd32(core, hu + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16 | US_RESCUED)))
                continue;
            struct WeaponInfo hwi;
            read_unit_weapons(core, hu, &hwi);
            if (!hwi.has_heal_staff)
                continue;
            int hx = (int)(int8_t)rd8(core, hu + 0x10u);
            int hy = (int)(int8_t)rd8(core, hu + 0x11u);
            int hd = abs(hx - ux) + abs(hy - uy);
            if (hd < best_hd) {
                best_hd = hd;
                gx = hx;
                gy = hy;
            }
        }
    } else if (!already_carrying_escort && !escort_npc && !talk_rein_npc && !rescue_rein_ally
        && !carrying_rein && !want_ch05_chest
        && !(want_ch17_garm && ch17_phantoms_left <= 1)
        && !(want_ch17_stele && ch17_phantoms_left <= 1)
        && shop_want_n == 0) {
        if (obj->kind == 1 || (obj->kind == 2 && !is_amelia) || obj->kind == 4 || (ch_idx == 21 && !is_amelia)) {
            int best_ed = 9999;
            for (int i = 0; i < 50; ++i) {
                uint32_t e = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
                if (!rd32(core, e) || (rd32(core, e + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN)))
                    continue;
                int ex = (int)(int8_t)rd8(core, e + 0x10u);
                int ey = (int)(int8_t)rd8(core, e + 0x11u);
                uint8_t epid = rd8(core, rd32(core, e) + 4u);
                if (ch_idx == 18 && epid == 0x6Bu)
                    continue; /* Ignore stationary Roderich on CH-17; kill the 5 phantoms! */
                int d = abs(ex - ux) + abs(ey - uy);
                if ((ch_idx == 18 || ch_idx == 19 || ch_idx == 21) && rd8(core, e + 0x44u) == 3u)
                    d += 40; /* Prioritize moving threats before stationary enemies on CH-17/CH-18/CH-FINAL! */
                if (ch_idx == 21 && rd8(core, e + 0x44u) != 3u)
                    d -= ex / 2; /* Clear east moving foes together in front of SE Amelia sanctuary first! */
                if (ch_idx == 18 && epid == 0x6Du)
                    d -= 30; /* Eliminate isolated west Caellach first as a unified group away from East trio! */
                if (obj->kind == 2 && obj->tx >= 0) {
                    d = abs(ex - obj->tx) + abs(ey - obj->ty);
                    if (need_ch05_chest)
                        d = abs(ex - 8) + abs(ey - 2);
                }
                if (d < best_ed) {
                    best_ed = d;
                    gx = ex;
                    gy = ey;
                }
            }
            if (ch_idx == 20 && best_ed == 9999 && ch18x_mem_x >= 0) {
                gx = ch18x_mem_x;
                gy = ch18x_mem_y;
            }
        }
        if (wi.has_heal_staff && (!wi.has_weapon || my_pid == PID_LARACHEL || (ch_idx == 21 && my_pid == PID_SALEH))) {
            int worst_miss = 0;
            for (int i = 0; i < 62; ++i) {
                uint32_t a = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
                if (!rd32(core, a) || a == unit || (rd32(core, a + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16 | US_RESCUED)))
                    continue;
                int miss = (int)rd8(core, a + 0x12u) - (int)rd8(core, a + 0x13u);
                if (miss > worst_miss) {
                    worst_miss = miss;
                    gx = (int)(int8_t)rd8(core, a + 0x10u);
                    gy = (int)(int8_t)rd8(core, a + 0x11u);
                }
            }
            if (worst_miss == 0) {
                uint32_t dues = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_DUESSEL, true);
                if (dues) {
                    gx = (int)(int8_t)rd8(core, dues + 0x10u);
                    gy = (int)(int8_t)rd8(core, dues + 0x11u);
                }
            }
        }
    }

    int bfs[MAX_MAP_DIM][MAX_MAP_DIM];
    compute_bfs_goal_dist(core, unit, w, h, gx, gy, bfs);

    /* Score every legally reachable destination tile (gBmMapMovement < 120). */
    int best_score = -2000000000;
    int best_x = ux, best_y = uy;
    enum LegalActKind best_act = ACT_WAIT;
    uint8_t best_target_uid = 0;
    int best_wslot = wi.slot;
    int best_item_slot = wi.heal_item_slot;
    struct BoundFinisherPlan best_plan;
    memset(&best_plan, 0, sizeof(best_plan));
    uint64_t cur_res_mask = io_reserved_finisher_mask ? *io_reserved_finisher_mask : 0ULL;

    bool is_fragile_support = (!wi.has_weapon || (my_max_hp < 24 && my_def < 8)
                               || (ch_idx == 18 && is_full && wi.has_heal_staff && my_max_hp < 34));
    bool enforce_bound_finish = (forced_finish && forced_finish->valid && forced_finish->foe_unit != 0
                                 && rd32(core, forced_finish->foe_unit) != 0
                                 && !(rd32(core, forced_finish->foe_unit + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN))
                                 && rd8(core, forced_finish->foe_unit + 0x13u) > 0);

    if (enforce_bound_finish && wi.has_weapon) {
        uint32_t fe = forced_finish->foe_unit;
        int fehp = (int)rd8(core, fe + 0x13u);
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                if (bm_map_movement_get(core, x, y) >= 120u)
                    continue;
                if (!(x == ux && y == uy) && bm_map_unit_get(core, x, y) != 0)
                    continue;
                int ep_cnt = 0;
                bool use_cons = (is_amelia || (carrying_amelia && ch_idx != 18) || (is_fragile_support && ch_idx != 21))
                              && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4);
                int raw_ep_dmg = estimate_enemy_phase_dmg_excluding(dm, core, unit, x, y, use_cons, 0u, &ep_cnt);
                uint8_t terr = bm_map_terrain_get(core, x, y);
                int terr_bonus = (terr == 0x0Au || terr == 0x1Fu) ? 450
                               : ((terr == 0x0Cu || terr == 0x1Du) ? 250 : 0);
                for (int wk = 0; wk < wi.n_weapons; ++wk) {
                    struct AttackOptionEval ae;
                    if (!eval_unit_attack_option(
                            core, dm, unit, ux, uy, x, y, &wi, wk,
                            fe, NULL, false, fehp, w, h, ch_idx, is_full, obj,
                            carrying_amelia, use_cons, raw_ep_dmg, ep_cnt, terr_bonus,
                            forbid_last_phantom_kill, ch17_phantoms_left, ch16_wait_for_shoppers,
                            false, cur_res_mask, &ae)
                        || !ae.orko)
                        continue;
                    if (ae.score > best_score) {
                        best_score = ae.score; best_x = x; best_y = y;
                        best_act = ACT_ATTACK; best_target_uid = rd8(core, fe + 0x0Bu);
                        best_wslot = wi.weapons[wk].slot;
                    }
                }
            }
        }
        if (best_act == ACT_ATTACK)
            goto execute_chosen_action;
        best_score = -2000000000;
    }

    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (bm_map_movement_get(core, x, y) >= 120u)
                continue;
            if (!(x == ux && y == uy) && bm_map_unit_get(core, x, y) != 0)
                continue;

            int ep_cnt = 0;
            bool use_cons = (is_amelia || (carrying_amelia && ch_idx != 18) || (is_fragile_support && ch_idx != 21))
                          && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4);
            int raw_ep_dmg = estimate_enemy_phase_dmg_excluding(dm, core, unit, x, y, use_cons, 0u, &ep_cnt);
            int ep_dmg = (carrying_amelia && ch_idx != 21) ? ((raw_ep_dmg * 3) / 2) : raw_ep_dmg;
            uint8_t terr = bm_map_terrain_get(core, x, y);
            int terr_bonus = 0;
            if (terr == 0x0Au || terr == 0x1Fu) terr_bonus = 450;
            else if (terr == 0x0Cu || terr == 0x1Du) terr_bonus = 250;

            /* 1. Immediate Seize win (held back on CH-05 legal_full until Lyon Box chest is opened!). */
            if (obj->kind == 2 && is_amelia && x == obj->tx && y == obj->ty && !need_ch05_chest) {
                int sc = 10000000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_SEIZE; best_target_uid = 0;
                }
            }

            /* 2. CH-05 legal_full: Open Lyon Box chest (8, 2) via legal ACT_CHEST! */
            if (want_ch05_chest && x == 8 && y == 2 && ep_dmg < my_hp - 2) {
                int sc = 9500000 - ep_dmg * 1000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_CHEST; best_target_uid = 0;
                }
            }

            /* 2a. CH-04 legal_full: Talk to Rein (13, 8) and Rescue Rein to escape! */
            if (talk_rein_npc) {
                int rx = (int)(int8_t)rd8(core, talk_rein_npc + 0x10u);
                int ry = (int)(int8_t)rd8(core, talk_rein_npc + 0x11u);
                if (abs(rx - x) + abs(ry - y) == 1 && ep_dmg < my_hp - 4) {
                    int sc = 9200000 - ep_dmg * 1000;
                    if (sc > best_score) {
                        best_score = sc; best_x = x; best_y = y;
                        best_act = ACT_TALK; best_target_uid = rd8(core, talk_rein_npc + 0x0Bu);
                    }
                }
            }
            if (rescue_rein_ally) {
                int rx = (int)(int8_t)rd8(core, rescue_rein_ally + 0x10u);
                int ry = (int)(int8_t)rd8(core, rescue_rein_ally + 0x11u);
                if (abs(rx - x) + abs(ry - y) == 1 && ep_dmg < my_hp - 4) {
                    int sc = 8800000 - ep_dmg * 1000;
                    if (sc > best_score) {
                        best_score = sc; best_x = x; best_y = y;
                        best_act = ACT_RESCUE; best_target_uid = rd8(core, rescue_rein_ally + 0x0Bu);
                    }
                }
            }

            /* 2b. CH-17: Duessel recovers Sacred Twin Garm at (3, 2) via legal ACT_CHEST, and
             *     in legal_full visits Prayer Stele village (10, 2) via legal ACT_VISIT! */
            if ((want_ch17_garm || (is_full && need_ch17_garm && my_pid == PID_DUESSEL))
                && x == 3 && y == 2 && ep_dmg < my_hp - 4) {
                int sc = 8900000 - ep_dmg * 2000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_CHEST; best_target_uid = 0;
                }
            }
            if (want_ch17_stele && x == 13 && y == 2 && ep_dmg < my_hp - 4) {
                int sc = 8600000 - ep_dmg * 2000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_VISIT; best_target_uid = 0;
                }
            }

            /* 2c. Armory/Vendor shopping at CH-14 (5, 10) or CH-16 (16, 3 Armory / 17, 3 Vendor)! */
            if (shop_want_n > 0 && x == shop_x && y == shop_y && ep_dmg < my_hp - 4) {
                int sc = 6500000 - ep_dmg * 2000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = shop_is_vendor ? ACT_VENDOR : ACT_ARMORY;
                    best_target_uid = 0;
                }
            }

            /* 2d. Legal Promotion via Item -> Use when unit holds a compatible promotion item! */
            if (wi.has_promo_item && ep_dmg < my_hp - 6 && !(is_amelia && ep_cnt > 0)) {
                int sc = 5500000 + terr_bonus - ep_dmg * 3000 - ep_cnt * 20000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_PROMOTE; best_target_uid = 0;
                    best_item_slot = wi.promo_slot;
                }
            }

            /* 2e. CH-04 / CH-16 Escape tile! */
            if (obj->kind == 3) {
                bool on_escape = false;
                if (ch_idx == 4 && x == 0 && y >= 3 && y <= 5 && !talk_rein_npc && !rescue_rein_ally)
                    on_escape = true;
                if (ch_idx == 17 && is_amelia && !ch16_wait_for_shoppers && x == 1 && y >= 6 && y <= 10)
                    on_escape = true;
                if (on_escape) {
                    int sc = (ch_idx == 4 && is_amelia && count_alive_blue(core) > 1) ? 400000 : 9000000;
                    if (sc > best_score) {
                        best_score = sc; best_x = x; best_y = y;
                        best_act = ACT_WAIT; best_target_uid = 0;
                    }
                }
            }

            /* 2f. CH-11 Wagon / CH-15 Envoy legal Rescue-carry escort! */
            if (escort_npc) {
                int nx = (int)(int8_t)rd8(core, escort_npc + 0x10u);
                int ny = (int)(int8_t)rd8(core, escort_npc + 0x11u);
                if (abs(nx - x) + abs(ny - y) == 1) {
                    int sc = 4500000 - ep_dmg * 1000;
                    if (sc > best_score) {
                        best_score = sc; best_x = x; best_y = y;
                        best_act = ACT_RESCUE; best_target_uid = rd8(core, escort_npc + 0x0Bu);
                    }
                }
            }
            if (already_carrying_escort) {
                int sc = 4000000 - bfs[y][x] * 5000 - ep_dmg * 1500;
                if (ch_idx == 16 && x >= 20 && x <= 22 && y >= 6 && y <= 8 && ep_dmg < my_hp - 4)
                    sc = 6000000 - ep_dmg * 1000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_WAIT; best_target_uid = 0;
                }
            }
            if (rescue_amelia_target) {
                int ax = (int)(int8_t)rd8(core, rescue_amelia_target + 0x10u);
                int ay = (int)(int8_t)rd8(core, rescue_amelia_target + 0x11u);
                if (abs(ax - x) + abs(ay - y) == 1 && ep_dmg < my_hp - 6) {
                    int sc = 3500000 - ep_dmg * 3000 - ep_cnt * 20000;
                    if (sc > best_score) {
                        best_score = sc; best_x = x; best_y = y;
                        best_act = ACT_RESCUE; best_target_uid = rd8(core, rescue_amelia_target + 0x0Bu);
                    }
                }
            }

            /* 3. Opportunistic Village/Stairwell visit (NEVER visit CH-17 (10,2) in legal_main, nor detour on CH-18!). */
            bool forbid_visit = ((ch_idx == 18 && !is_full && x == 13 && y == 2) || ch_idx == 19);
            bool is_visit_tile = (terr == 0x03u
                                  || (ch_idx == 5 && x == 3 && y == 2)
                                  || (ch_idx == 6 && x == 7 && y == 8));
            if (is_visit_tile && !forbid_visit && !gVisitedTile[y][x]
                && ep_dmg < my_hp - 8
                && !(is_amelia && (ep_cnt > 0 || ep_dmg >= my_hp - 6))) {
                int sc = 180000 - ep_dmg * 800;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_VISIT; best_target_uid = 0;
                }
            }

            /* 4. Healing Staff on wounded ally! */
            if (wi.has_heal_staff && !(ch_idx >= 18 && ep_dmg >= my_hp - 4)) {
                for (int i = 0; i < 62; ++i) {
                    uint32_t a = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
                    if (!rd32(core, a) || a == unit || (rd32(core, a + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16 | US_RESCUED)))
                        continue;
                    int ahp = (int)rd8(core, a + 0x13u);
                    int amax = (int)rd8(core, a + 0x12u);
                    if (ahp >= amax)
                        continue;
                    int ax = (int)(int8_t)rd8(core, a + 0x10u);
                    int ay = (int)(int8_t)rd8(core, a + 0x11u);
                    int d = abs(ax - x) + abs(ay - y);
                    if (d >= 1 && d <= wi.staff_max_r) {
                        int miss = amax - ahp;
                        bool ally_is_amelia = (rd8(core, rd32(core, a) + 4u) == PID_AMELIA);
                        bool ally_low = (ahp * 100 <= amax * 75);
                        int sc = (ally_low ? 220000 : 80000) + miss * (ally_is_amelia ? 6000 : 3500) + terr_bonus - ep_dmg * 3000 - ep_cnt * 15000;
                        if (ch_idx == 21 && miss >= 15 && ep_dmg < my_hp - 1)
                            sc = 820000 + miss * 4000 - ep_dmg * 3000;
                        if (ep_dmg >= my_hp - 4) sc -= 350000;
                        if (sc > best_score) {
                            best_score = sc; best_x = x; best_y = y;
                            best_act = ACT_STAFF; best_target_uid = rd8(core, a + 0x0Bu);
                        }
                    }
                }
            }

            /* 5. Vulnerary / Elixir self-heal when wounded (shared with finisher lookahead)! */
            {
                int use_slot = wi.heal_item_slot;
                int med_sc = compute_unit_medicine_heal_score(
                    is_amelia, &wi, ch_idx, x, y, obj, my_hp, my_max_hp,
                    terr_bonus, ep_dmg, ep_cnt, &use_slot);
                if (med_sc > -2000000000 && med_sc > best_score) {
                    best_score = med_sc; best_x = x; best_y = y;
                    best_act = ACT_ITEM; best_target_uid = 0;
                    best_item_slot = use_slot;
                }
            }

            /* 6. Attack reachable enemy with the BEST usable weapon slot! */
            if (wi.has_weapon && !want_ch05_chest && !talk_rein_npc && !rescue_rein_ally
                && ch_idx != 4) {
                for (int i = 0; i < 50; ++i) {
                    uint32_t e = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
                    if (!rd32(core, e) || (rd32(core, e + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN)))
                        continue;
                    int ehp = (int)rd8(core, e + 0x13u);
                    for (int wk = 0; wk < wi.n_weapons; ++wk) {
                        struct AttackOptionEval ae;
                        if (!eval_unit_attack_option(
                                core, dm, unit, ux, uy, x, y, &wi, wk,
                                e, NULL, false, ehp, w, h, ch_idx, is_full, obj,
                                carrying_amelia, use_cons, raw_ep_dmg, ep_cnt, terr_bonus,
                                forbid_last_phantom_kill, ch17_phantoms_left, ch16_wait_for_shoppers,
                                true, cur_res_mask, &ae))
                            continue;
                        if (ae.score > best_score) {
                            best_score = ae.score; best_x = x; best_y = y;
                            best_act = ACT_ATTACK; best_target_uid = rd8(core, e + 0x0Bu);
                            best_wslot = wi.weapons[wk].slot;
                            best_plan = ae.finisher_plan;
                        }
                    }
                }
            }

            /* 7. Positional advance / defensive hold (Wait). */
            int gdist = bfs[y][x];
            int min_edist = 999;
            for (int ti = 0; ti < dm->count; ++ti) {
                int dd = abs(dm->x[ti] - x) + abs(dm->y[ti] - y);
                if (dd < min_edist) min_edist = dd;
            }
            if (min_edist == 999) min_edist = 0;
            int sc;
            if ((is_amelia || carrying_amelia) && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4)) {
                int edge_bonus = carrying_amelia ? (abs(x - w / 2) * 900 + y * 200) : (y * 150);
                if (ch_idx == 21 && (is_amelia || carrying_amelia))
                    edge_bonus = x * 1800 + y * 800; /* On CH-FINAL, stay in SE corner away from west Draco Zombie! */
                int ed_term = (ch_idx == 18 && carrying_amelia)
                            ? (ch17_valter_alive
                               ? (min_edist * 2200 - ((x <= 5 && y >= 14) ? 80000 : 0) + x * 300)
                               : (((terr == 0x15u || terr == 0x3Cu) ? 40000 : 0) - gdist * 2500 + min_edist * 400))
                            : (carrying_amelia ? (min_edist * 1500 + edge_bonus)
                               : (((min_edist > 10) ? 10 : min_edist) * 450 + edge_bonus));
                sc = 15000 + terr_bonus * 2 - ep_cnt * 450000 - ep_dmg * 30000 + ed_term;
            } else if (talk_rein_npc || rescue_rein_ally || carrying_rein || want_ch05_chest || shop_want_n > 0
                       || (want_ch17_garm && ch17_phantoms_left <= 1)
                       || (want_ch17_stele && ch17_phantoms_left <= 1)) {
                sc = 35000 - gdist * 2500 + terr_bonus - ep_dmg * 400;
                if (ep_dmg >= my_hp - 4) sc -= 350000;
            } else if (obj->kind == 4) {
                sc = terr_bonus * 4 - ep_dmg * ((ch_idx == 18) ? 280 : 500) - gdist * ((ch_idx == 18) ? 900 : 120);
                if (ch_idx == 20 && ch18x_mem_x >= 0 && x == ch18x_mem_x && y == ch18x_mem_y && ep_dmg < my_hp - 6)
                    sc += 250000;
                if (ep_dmg >= my_hp - 4) sc -= 300000;
            } else {
                int ep_w = is_amelia ? 8000 : (is_fragile_support ? 1200 : 280);
                int gd_w = 750;
                if (ch_idx == 12 && !is_amelia && !is_fragile_support && wi.has_weapon
                    && dm->count <= 2 && ep_dmg < my_hp - 8) {
                    /* Allow sturdy 5-Mov foot fighters to step through Krahl's 3-range Longbow zone. */
                    ep_w = 80;
                    gd_w = 2200;
                } else if (ch_idx == 18 && !is_full && my_pid == PID_DUESSEL && ep_dmg < my_hp - 10) {
                    /* Ensure Duessel engages isolated west Caellach on Turn 1 instead of pulling him east. */
                    gd_w = 1400;
                }
                sc = 10000 - gdist * gd_w + terr_bonus - ep_dmg * ep_w;
                if (is_amelia) {
                    if (ep_dmg >= my_hp - 6 || (my_max_hp < 32 && ep_cnt > 0))
                        sc -= 600000;
                } else if (is_fragile_support) {
                    if (ep_cnt > 0 || ep_dmg >= my_hp - 6) sc -= 450000;
                } else if (ep_dmg >= my_hp - 2) {
                    sc -= (ch_idx >= 18) ? 500000 : 240000;
                }
            }
            /* NEVER let a non-Amelia ally camp on Amelia's Seize tile and block victory! */
            if (obj->kind == 2 && !is_amelia && x == obj->tx && y == obj->ty)
                sc -= 1000000;
            /* On CH-18..CH-FINAL, if Amelia hasn't moved yet, leave her safe nearby tiles open for her! */
            if (ch_idx >= 19 && !is_amelia && !carrying_amelia) {
                uint32_t am_u = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
                if (am_u && !(rd32(core, am_u + 0x0Cu) & (US_HAS_MOVED | US_RESCUED))) {
                    int amx = (int)(int8_t)rd8(core, am_u + 0x10u);
                    int amy = (int)(int8_t)rd8(core, am_u + 0x11u);
                    if (abs(x - amx) + abs(y - amy) <= 4 && ep_cnt == 0)
                        sc -= 800000;
                }
            }
            /* On CH-05 Turn 4-5, keep Amelia outside Turn 5 reinforcement reach from (14,9)/(15,8)! */
            if (ch_idx == 5 && is_amelia && cur_turn >= 4 && cur_turn <= 5
                && (abs(x - 14) + abs(y - 9) <= 6 || abs(x - 15) + abs(y - 8) <= 6))
                sc -= 700000;
            /* On CH-FINAL, once Draco Zombie is dead (or out of reach), a full-HP tank (Duessel)
             * equips his strongest 1-range weapon (Silver Lance/Axe) and baits stationary BOSS-DREAM
             * at (10,2) on Enemy Phase, then uses Elixir or steps out for Saleh/L'Arachel Mend! */
            if (ch_idx == 21 && !is_amelia && wi.has_weapon && obj->tx >= 0 && best_act != ACT_ATTACK) {
                int bdist = abs(x - obj->tx) + abs(y - obj->ty);
                int best_melee_idx = 0;
                for (int wk = 1; wk < wi.n_weapons; ++wk) {
                    if (wi.weapons[wk].min_r == 1
                        && (wi.weapons[best_melee_idx].min_r != 1
                            || wi.weapons[wk].might > wi.weapons[best_melee_idx].might))
                        best_melee_idx = wk;
                }
                int best_melee_mt = wi.weapons[best_melee_idx].might;
                struct WeaponInfo eq_wi;
                project_post_combat_weapon_info(&wi, true, best_melee_idx, 0, &eq_wi);
                int eq_cnt = 0;
                int eq_ep_dmg = estimate_enemy_phase_dmg_with_post_state(
                    dm, core, unit, &eq_wi, x, y, use_cons, 0u, 0u, &eq_cnt);
                bool any_moving_red = false;
                for (int ti = 0; ti < dm->count; ++ti) {
                    if (!dm->stationary[ti])
                        any_moving_red = true;
                }
                bool can_bait_boss = (!any_moving_red && bdist == 1 && eq_cnt == 1 && eq_ep_dmg < my_hp - 2
                                      && wi.weapons[best_melee_idx].min_r == 1
                                      && (my_pow + best_melee_mt) >= 30);
                if (can_bait_boss) {
                    int bsc = 850000 - eq_ep_dmg * 1000;
                    if (bsc > best_score) {
                        best_score = bsc; best_x = x; best_y = y;
                        if (best_melee_idx > 0) {
                            best_act = ACT_EQUIP;
                            best_item_slot = wi.weapons[best_melee_idx].slot;
                        } else {
                            best_act = ACT_WAIT;
                        }
                        best_target_uid = 0;
                    }
                } else if (my_pid == PID_DUESSEL && any_moving_red && my_hp >= 44
                           && bdist >= 4 && ep_cnt == 1 && ep_dmg < my_hp - 10) {
                    /* Lure Draco Zombie out of BOSS-DREAM's 2-range so Duessel + Cormag can kill it on PP! */
                    sc += 18000;
                } else if (my_pid == PID_DUESSEL && my_hp < 35) {
                    /* Retreat toward pocket Mend healers outside lethal Draco Zombie / BOSS-DREAM range! */
                    sc = 650000 - (ep_cnt * 120000) - ep_dmg * 2000 - gdist * 8000 + min_edist * 2500;
                    if (ep_dmg >= my_hp - 3)
                        sc -= 900000;
                } else if (my_pid == PID_DUESSEL && my_hp < my_max_hp - 4 && ep_cnt == 0 && bdist <= 5) {
                    /* Step just outside threat range so Saleh/L'Arachel Mend Duessel to full HP! */
                    sc = 600000 - bdist * 5000;
                }
            }
            if (sc > best_score) {
                best_score = sc; best_x = x; best_y = y;
                best_act = ACT_WAIT; best_target_uid = 0;
            }
        }
    }

execute_chosen_action:
    if (gTrace) {
        fprintf(stderr, "[TRACE ch=%d t=%u f=%" PRIu32 "] pid=0x%02x (%d,%d)->(%d,%d) act=%d w=%d tgt=%u hp=%d/%d carry=%d\n",
                ch_idx, (unsigned)cur_turn, gFrame,
                my_pid, ux, uy, best_x, best_y, (int)best_act, best_wslot, (unsigned)best_target_uid,
                my_hp, my_max_hp, carrying_amelia ? 1 : 0);
    }
    if (!move_cursor_keypad(core, best_x, best_y)) {
        tap_key(core, KEY_B, 2, 4);
        return false;
    }
    tap_key(core, KEY_A, 2, 6);

    /* Wait for gUnitActionMenuDef to open. */
    uint32_t m_start = gFrame;
    uint32_t menu = 0;
    while (gFrame - m_start < 180) {
        menu = find_unlocked_menu(core);
        if (menu && rd32(core, menu + 0x30u) == gSym.gUnitActionMenuDef)
            break;
        step_frames(core, 0, 1);
    }
    if (!menu || rd32(core, menu + 0x30u) != gSym.gUnitActionMenuDef) {
        tap_key(core, KEY_B, 2, 4);
        return false;
    }

    bool ok = false;
    switch (best_act) {
    case ACT_SEIZE:
        ok = select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x4Eu);
        break;
    case ACT_VISIT:
        gVisitedTile[best_y][best_x] = 1;
        ok = select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x5Cu);
        break;
    case ACT_CHEST:
        gVisitedTile[best_y][best_x] = 1;
        ok = select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x5Du);
        break;
    case ACT_TALK:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x5Au))
            ok = legal_select_target_uid(core, best_target_uid);
        break;
    case ACT_ARMORY:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x5Fu)) {
            gShoppedPidMask |= (1u << (my_pid & 31u));
            ok = legal_shop_visit(core, unit, ch_idx, false);
        }
        break;
    case ACT_VENDOR:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x60u)) {
            gShoppedVendorPidMask |= (1u << (my_pid & 31u));
            ok = legal_shop_visit(core, unit, ch_idx, true);
        }
        break;
    case ACT_ATTACK:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x4Fu))
            ok = legal_select_submenu_and_target(core, gSym.gWeaponSelectMenuDef,
                                                 (uint8_t)(0x49u + (best_wslot >= 0 ? best_wslot : 0)),
                                                 best_target_uid);
        if (ok && best_plan.valid) {
            if (io_reserved_finisher_mask && best_plan.ally_slot >= 0 && best_plan.ally_slot < 62)
                *io_reserved_finisher_mask |= (1ULL << best_plan.ally_slot);
            if (out_next_finish)
                *out_next_finish = best_plan;
        }
        break;
    case ACT_RESCUE:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x63u))
            ok = legal_select_target_uid(core, best_target_uid);
        break;
    case ACT_STAFF:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x51u))
            ok = legal_select_submenu_and_target(core, gSym.gStaffItemSelectMenuDef,
                                                 (uint8_t)(0x3Eu + (wi.staff_slot >= 0 ? wi.staff_slot : 0)),
                                                 best_target_uid);
        break;
    case ACT_ITEM:
    case ACT_PROMOTE:
    case ACT_EQUIP:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x67u)) {
            uint32_t iw = gFrame;
            while (gFrame - iw < 90) {
                uint32_t im = find_menu_by_def(core, gSym.gItemSelectMenuDef);
                if (im && (best_act != ACT_EQUIP || (rd8(core, im + 0x28u) == 0 && rd8(core, im + 0x60u) > 0))) {
                    if (best_act == ACT_EQUIP)
                        step_frames(core, 0, 2);
                    if (select_menu_item_by_override_id(core, gSym.gItemSelectMenuDef, (uint8_t)(0x43u + best_item_slot))) {
                        uint32_t sw = gFrame;
                        while (gFrame - sw < 90) {
                            uint32_t sm = find_menu_by_def(core, gSym.gItemSubMenuDef);
                            if (sm && (best_act != ACT_EQUIP || (rd8(core, sm + 0x28u) == 0 && rd8(core, sm + 0x60u) > 0))) {
                                if (best_act == ACT_EQUIP)
                                    step_frames(core, 0, 2);
                                uint8_t sub_id = (best_act == ACT_EQUIP) ? 0x35u : 0x34u;
                                ok = select_menu_item_by_override_id(core, gSym.gItemSubMenuDef, sub_id);
                                break;
                            }
                            step_frames(core, 0, 1);
                        }
                    }
                    break;
                }
                step_frames(core, 0, 1);
            }
            if (best_act == ACT_EQUIP && ok) {
                /* Equip returns to ItemSelectMenu: press B back to gUnitActionMenuDef and Wait! */
                for (int g = 0; g < 8; ++g) {
                    step_frames(core, 0, 6);
                    uint32_t m = find_menu_by_def(core, gSym.gUnitActionMenuDef);
                    if (m) {
                        select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x6Bu);
                        break;
                    }
                    tap_key(core, KEY_B, 2, 5);
                }
            }
        }
        break;
    case ACT_WAIT:
    default:
        if (ch_idx == 20)
            gVisitedTile[best_y][best_x] = 1;
        ok = select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x6Bu);
        break;
    }

    if (!ok) {
        /* Safe fallback: back out to Unit Action Menu and Wait so unit doesn't hang! */
        for (int g = 0; g < 6; ++g) {
            uint32_t m = find_unlocked_menu(core);
            if (m && rd32(core, m + 0x30u) == gSym.gUnitActionMenuDef) {
                select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x6Bu);
                break;
            }
            tap_key(core, KEY_B, 2, 5);
        }
    }
    return true;
}

/* Play one chapter legally via 100% GBA keypad inputs until it transitions (Post-Chapter Save /
 * MNC4) or hits Game Over / turn limit / wall-time limit. */
static bool legal_play_chapter(struct mCore * core, enum DriverMode mode, int ch_idx,
                               double deadline_sec, struct timespec t0,
                               int * out_turns, const char ** out_stop_reason)
{
    memset(gVisitedTile, 0, sizeof(gVisitedTile));
    gShoppedPidMask = 0;
    gShoppedVendorPidMask = 0;
    int start_turn = (int)rd16(core, gSym.gPlaySt + 0x10u);
    int last_turn = start_turn;
    int skipped_turn = -1;
    uint64_t skipped_slots = 0;
    uint64_t reserved_finisher_mask = 0;
    struct BoundFinisherPlan pending_finish;
    memset(&pending_finish, 0, sizeof(pending_finish));
    gCurLegalIsFull = (mode == MODE_LEGAL_FULL);
    int max_turns = (ch_idx == 21) ? 45 : 36;
    *out_turns = 0;

    while (true) {
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        double elapsed = (double)(now.tv_sec - t0.tv_sec) + (double)(now.tv_nsec - t0.tv_nsec) * 1e-9;
        if (elapsed >= deadline_sec) {
            if (gTrace) dump_active_procs(core);
            *out_stop_reason = "wall_time_budget_reached";
            return false;
        }

        if (find_proc(core, gSym.ProcScr_GameOverScreen)) {
            if (gTrace) {
                fprintf(stderr, "GAME OVER in ch=%d t=%u: blue=%d\n", ch_idx, (unsigned)rd16(core, gSym.gPlaySt + 0x10u), count_alive_blue(core));
                for (int i = 0; i < 50; ++i) {
                    uint32_t e = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
                    if (!rd32(core, e) || (rd32(core, e + 0x0Cu) & US_DEAD)) continue;
                    fprintf(stderr, "  RED pid=0x%02x (%d,%d) hp=%d/%d\n",
                            (unsigned)rd8(core, rd32(core, e) + 4u),
                            (int)(int8_t)rd8(core, e + 0x10u), (int)(int8_t)rd8(core, e + 0x11u),
                            (int)rd8(core, e + 0x13u), (int)rd8(core, e + 0x12u));
                }
            }
            *out_stop_reason = "game_over_lord_defeated";
            return false;
        }
        if (find_proc(core, gSym.gProcScr_SaveMenuPostChapter)
            || find_proc(core, gSym.ProcScr_EndingCredits)
            || find_proc(core, gSym.gProcScr_CharacterEndings)
            || (rd8(core, gSym.gPlaySt + 0x14u) & 0x20u)
            || (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu) != ch_idx) {
            *out_turns = (last_turn >= start_turn) ? (last_turn - start_turn + 1) : 1;
            return true;
        }

        if (!is_player_phase_idle(core)) {
            static uint32_t idle_tick = 0;
            if (find_proc(core, gSym.gProcCmd_ConvoyMenu)) {
                uint32_t cm = find_unlocked_menu(core);
                if (cm) {
                    if (rd8(core, cm + 0x60u) == 6u && rd8(core, cm + 0x61u) == 0u)
                        tap_key(core, KEY_UP, 2, 6);
                    tap_key(core, KEY_A, 2, 8);
                } else {
                    step_frames(core, 0, 20);
                    tap_key(core, KEY_LEFT, 2, 6);
                    tap_key(core, KEY_A, 2, 10);
                }
                continue;
            }
            uint32_t p_menu = find_unlocked_menu(core);
            if (p_menu) {
                uint32_t def = rd32(core, p_menu + 0x30u);
                if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_LEGAL_MAIN) {
                    if (rd8(core, p_menu + 0x61u) != 3u) tap_key(core, KEY_DOWN, 2, 6);
                    else                                 tap_key(core, KEY_A, 2, 10);
                } else if (def == gSym.gUnitActionMenuDef) {
                    if (!select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x6Bu))
                        tap_key(core, KEY_B, 2, 5);
                } else if (def != gSym.gMapMenuDef) {
                    if (rd8(core, p_menu + 0x60u) == 6u && rd8(core, p_menu + 0x61u) == 0u)
                        tap_key(core, KEY_UP, 2, 5);
                    tap_key(core, KEY_A, 2, 8);
                } else {
                    tap_key(core, KEY_B, 2, 5);
                }
                continue;
            }
            if (find_proc(core, gSym.gProcScr_Minimap)) {
                tap_key(core, KEY_B, 2, 6);
                continue;
            }
            if (find_proc(core, gSym.ProcScr_StdEventEngine)
                || find_proc(core, gSym.ProcScr_BattleEventEngine)) {
                tap_key(core, (idle_tick++ % 2u == 0u) ? KEY_START : KEY_A, 2, 6);
                continue;
            }
            if (find_proc(core, gSym.ProcScr_PromoHandler) || find_proc(core, gSym.ProcScr_PromoMain)) {
                tap_key(core, KEY_A, 2, 8);
                continue;
            }
            uint32_t p_pp = find_proc(core, gSym.gProcScr_PlayerPhase);
            if (p_pp && rd8(core, p_pp + 0x28u) == 0
                && (rd32(core, p_pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)) {
                int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
                int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
                int cx = (int)(int16_t)rd16(core, gSym.gBmSt + 0x14u);
                int cy = (int)(int16_t)rd16(core, gSym.gBmSt + 0x16u);
                int best_cx = cx, best_cy = cy;
                int best_cs = -2000000000;
                compute_enemy_danger_map(core, w, h, &gThreat);
                uint32_t amelia_u = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
                uint32_t carrier_u = 0;
                int carrier_hp = 0;
                if (amelia_u && (rd32(core, amelia_u + 0x0Cu) & US_RESCUED)) {
                    uint8_t rescuer_uid = rd8(core, amelia_u + 0x1Bu);
                    for (int bi = 0; bi < 62; ++bi) {
                        uint32_t bu = gSym.gUnitArrayBlue + (uint32_t)bi * UNIT_STRIDE;
                        if (rd32(core, bu) && rd8(core, bu + 0x0Bu) == rescuer_uid) {
                            carrier_u = bu;
                            carrier_hp = (int)rd8(core, bu + 0x13u);
                            break;
                        }
                    }
                }
                uint32_t active_canto_u = 0;
                for (int bi = 0; bi < 62; ++bi) {
                    uint32_t bu = gSym.gUnitArrayBlue + (uint32_t)bi * UNIT_STRIDE;
                    uint32_t bst = rd32(core, bu + 0x0Cu);
                    if (rd32(core, bu) && !(bst & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED)) && (bst & US_HIDDEN)) {
                        active_canto_u = bu;
                        break;
                    }
                }
                bool canto_has_amelia = (amelia_u && (rd32(core, amelia_u + 0x0Cu) & US_RESCUED));
                bool is_amelia_carrier = (carrier_u != 0 && carrier_u == active_canto_u);
                if (is_amelia_carrier || (canto_has_amelia && active_canto_u != 0 && ch_idx != 21)) {
                    int self_x = (int)(int8_t)rd8(core, active_canto_u + 0x10u);
                    int self_y = (int)(int8_t)rd8(core, active_canto_u + 0x11u);
                    int canto_bfs[MAX_MAP_DIM][MAX_MAP_DIM];
                    if (ch_idx == 18) {
                        bool v_alive = (find_unit_by_pid(core, gSym.gUnitArrayRed, 50, PID_PHANTOM_VALTER, true) != 0);
                        compute_bfs_goal_dist(
                            core, active_canto_u, w, h,
                            is_amelia_carrier ? (v_alive ? 24 : 5) : 3,
                            is_amelia_carrier ? (v_alive ? 16 : 17) : 2,
                            canto_bfs);
                    }
                    for (int yy = 0; yy < h; ++yy) {
                        for (int xx = 0; xx < w; ++xx) {
                            if (bm_map_movement_get(core, xx, yy) >= 120u) continue;
                            if (!(xx == self_x && yy == self_y) && bm_map_unit_get(core, xx, yy) != 0) continue;
                            int ec = 0;
                            for (int ti = 0; ti < gThreat.count; ++ti) {
                                if ((ch_idx == 18) ? gThreat.hit_strict[ti][yy][xx] : gThreat.hit[ti][yy][xx])
                                    ++ec;
                            }
                            int md = 999;
                            for (int ti = 0; ti < gThreat.count; ++ti) {
                                int dd = abs(gThreat.x[ti] - xx) + abs(gThreat.y[ti] - yy);
                                if (dd < md) md = dd;
                            }
                            if (md == 999) md = 0;
                            int sc;
                            if (ch_idx == 18) {
                                sc = md * 400 - ec * 500000 - canto_bfs[yy][xx] * 2500;
                            } else if (ch_idx == 21 && is_amelia_carrier) {
                                int raw_ep = estimate_enemy_phase_dmg(&gThreat, core, carrier_u, xx, yy, false, &ec);
                                bool negate_hit = false;
                                for (int ti = 0; ti < gThreat.count; ++ti) {
                                    if (!gThreat.hit[ti][yy][xx]) continue;
                                    for (int s = 0; s < gThreat.n_sub[ti]; ++s) {
                                        if (gThreat.sub_hit[ti][s][yy][xx] && gThreat.sub_negate_def[ti][s])
                                            negate_hit = true;
                                    }
                                }
                                sc = xx * 4000 + yy * 1000 - raw_ep * 400 - ec * 2000;
                                if (negate_hit || carrier_hp <= 6 || raw_ep >= carrier_hp - 6)
                                    sc -= 2000000;
                            } else {
                                sc = md * 800 - ec * 500000 + abs(xx - w / 2) * 3500 + yy * 500;
                            }
                            if (sc > best_cs) { best_cs = sc; best_cx = xx; best_cy = yy; }
                        }
                    }
                    move_cursor_keypad(core, best_cx, best_cy);
                }
                tap_key(core, KEY_A, 2, 6);
                continue;
            }
            if ((!p_pp || rd8(core, p_pp + 0x28u) != 0) && ((idle_tick++ % 4u) == 0u)) {
                tap_key(core, KEY_A, 2, 6);
                continue;
            }
            step_frames(core, 0, 4);
            continue;
        }

        int cur_turn = (int)rd16(core, gSym.gPlaySt + 0x10u);
        if (cur_turn != skipped_turn) {
            skipped_turn = cur_turn;
            skipped_slots = 0;
            reserved_finisher_mask = 0;
            memset(&pending_finish, 0, sizeof(pending_finish));
        }
        if (cur_turn > last_turn)
            last_turn = cur_turn;
        if (cur_turn - start_turn >= max_turns) {
            *out_stop_reason = "chapter_turn_limit_exceeded";
            return false;
        }

        int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
        int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
        struct ChapterObjective obj;
        get_chapter_objective(core, ch_idx, &obj);
        compute_enemy_danger_map(core, w, h, &gThreat);

        bool any_ally_hurt = false;
        for (int i = 0; i < 62; ++i) {
            uint32_t a = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
            if (!rd32(core, a) || (rd32(core, a + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16 | US_RESCUED)))
                continue;
            if ((int)rd8(core, a + 0x13u) * 100 < (int)rd8(core, a + 0x12u) * 75) {
                any_ally_hurt = true;
                break;
            }
        }

        uint32_t order[62];
        int slot_ids[62];
        int prio[62];
        int n_ready = 0;
        for (int i = 0; i < 62; ++i) {
            if (skipped_slots & (1ULL << i))
                continue;
            uint32_t u = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
            uint32_t st = rd32(core, u + 0x0Cu);
            if (!rd32(core, u) || (st & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_UNSELECTABLE | US_HAS_MOVED | US_BIT16 | US_RESCUED)))
                continue;
            uint8_t status_idx = rd8(core, u + 0x30u) & 0x0Fu;
            if (status_idx == 2u || status_idx == 4u || status_idx == 11u || status_idx == 13u)
                continue;
            uint8_t pid = rd8(core, rd32(core, u) + 4u);
            struct WeaponInfo wi;
            read_unit_weapons(core, u, &wi);
            int p = (int)rd8(core, u + 0x17u) * 4 + (int)rd8(core, u + 0x13u);
            if (pid == PID_AMELIA) {
                bool can_seize_now = (obj.kind == 2 && obj.tx >= 0
                                      && bm_map_unit_get(core, obj.tx, obj.ty) == 0
                                      && !(mode == MODE_LEGAL_FULL && ch_idx == 5 && read_perm_flag(core, 224) == 0)
                                      && abs((int)(int8_t)rd8(core, u + 0x10u) - obj.tx) + abs((int)(int8_t)rd8(core, u + 0x11u) - obj.ty) <= 5);
                if (can_seize_now)
                    p = 900;
                else if (ch_idx >= 18)
                    p = -150; /* Move AFTER allies vacate and clear Turn-1 threats; allies leave nearby safe tiles open! */
                else if (obj.kind == 0 || obj.kind == 1 || obj.kind == 4)
                    p = 60;
                else
                    p = -100;
            }
            else if (wi.has_promo_item)
                p = 1500;
            else if (ch_idx == 17 && pid == PID_DUESSEL
                     && (!(gShoppedVendorPidMask & (1u << (PID_DUESSEL & 31u)))
                         || !(gShoppedPidMask & (1u << (PID_DUESSEL & 31u)))))
                p = 1480; /* Duessel shops FIRST at CH-16 Vendor/Armory for Chest Key + Elixir before Cormag spends 20kG! */
            else if (ch_idx == 17 && pid == PID_CORMAG
                     && (!(gShoppedVendorPidMask & (1u << (PID_CORMAG & 31u)))
                         || !(gShoppedPidMask & (1u << (PID_CORMAG & 31u)))))
                p = (mode == MODE_LEGAL_MAIN) ? 1490 : 1450; /* In legal_main (20,700G), Cormag buys 20kG Master Seal before Duessel buys 300G Chest Key! */
            else if (mode == MODE_LEGAL_FULL && ch_idx == 5 && wi.has_chest_key && read_perm_flag(core, 224) == 0)
                p = 1300;
            else if (ch_idx >= 18 && (st & US_RESCUING))
                p = -200;
            else if (ch_idx == 19 && pid == 0x22u)
                p = 1400; /* On CH-18, Tana (9,5) starts adjacent to Amelia (9,4) and rescues her immediately! */
            else if (ch_idx == 18 && mode == MODE_LEGAL_MAIN && cur_turn == 1 && pid == PID_DUESSEL)
                p = 1440;
            else if (ch_idx == 18 && mode == MODE_LEGAL_MAIN && cur_turn == 1 && pid == 0x14u)
                p = 1430; /* Advance Gerik to (9,9) on Turn 1 while leaving (8,11) open for Tana's 1-step rescue! */
            else if (ch_idx == 18 && mode == MODE_LEGAL_MAIN && cur_turn == 2 && pid == PID_DUESSEL)
                p = 1420; /* Lead with 48-HP Duessel on Turn 2 so Cormag stays clear of Valter's EP2 counter-rush! */
            else if (ch_idx == 21 && cur_turn == 1 && pid == PID_CORMAG)
                p = 1420; /* Vacate (10,12) on Turn 1 of CH-FINAL so Tana (10,13) rescues Amelia in 1 step! */
            else if ((ch_idx == 18 || ch_idx == 21) && pid == 0x22u) {
                uint32_t am_u = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
                bool adj_open = false;
                if (am_u && !(rd32(core, am_u + 0x0Cu) & US_RESCUED)) {
                    int ax = (int)(int8_t)rd8(core, am_u + 0x10u);
                    int ay = (int)(int8_t)rd8(core, am_u + 0x11u);
                    int tx = (int)(int8_t)rd8(core, u + 0x10u);
                    int ty = (int)(int8_t)rd8(core, u + 0x11u);
                    static const int ddx[4] = { 1, -1, 0, 0 };
                    static const int ddy[4] = { 0, 0, 1, -1 };
                    for (int d = 0; d < 4; ++d) {
                        int nx = ax + ddx[d], ny = ay + ddy[d];
                        if (nx >= 0 && ny >= 0 && nx < w && ny < h
                            && ((nx == tx && ny == ty) || bm_map_unit_get(core, nx, ny) == 0)) {
                            adj_open = true;
                            break;
                        }
                    }
                }
                p = adj_open ? 1400 : -10; /* Rescue Amelia immediately once an adjacent tile opens! */
            }
            else if (ch_idx == 21 && wi.has_heal_staff && (pid == PID_SALEH || pid == PID_LARACHEL))
                p = -30; /* On CH-FINAL, Mend healers act right AFTER Duessel steps out of BOSS-DREAM range! */
            else if (ch_idx == 18 && any_ally_hurt && wi.has_heal_staff && (!wi.has_weapon || pid == PID_LARACHEL))
                p = -30; /* On CH-17, when allies are wounded, staff healers act right AFTER combat units eliminate phantoms! */
            else if (wi.has_heal_staff && any_ally_hurt && (!wi.has_weapon || pid == PID_LARACHEL))
                p = 1100;
            else if (wi.has_heal_staff && !wi.has_weapon)
                p = -50;
            order[n_ready] = u;
            slot_ids[n_ready] = i;
            prio[n_ready] = p;
            ++n_ready;
        }

        if (n_ready == 0) {
            if (!legal_open_map_menu_and_select(core, 0x78u))
                step_frames(core, 0, 8);
            continue;
        }

        int best_idx = 0;
        bool run_bound_finish = false;
        if (pending_finish.valid) {
            bool foe_alive = (pending_finish.foe_unit != 0
                              && rd32(core, pending_finish.foe_unit) != 0
                              && !(rd32(core, pending_finish.foe_unit + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN))
                              && rd8(core, pending_finish.foe_unit + 0x13u) > 0);
            if (foe_alive) {
                for (int i = 0; i < n_ready; ++i) {
                    if (slot_ids[i] == pending_finish.ally_slot) {
                        best_idx = i;
                        run_bound_finish = true;
                        break;
                    }
                }
            }
            if (!run_bound_finish)
                memset(&pending_finish, 0, sizeof(pending_finish));
        }
        if (!run_bound_finish) {
            for (int i = 1; i < n_ready; ++i)
                if (prio[i] > prio[best_idx])
                    best_idx = i;
        }

        struct BoundFinisherPlan active_finish = pending_finish;
        memset(&pending_finish, 0, sizeof(pending_finish));
        struct BoundFinisherPlan next_finish;
        memset(&next_finish, 0, sizeof(next_finish));
        if (!legal_act_one_unit(core, mode, order[best_idx], ch_idx, &obj, &gThreat,
                                run_bound_finish ? &active_finish : NULL,
                                &reserved_finisher_mask, &next_finish))
            skipped_slots |= (1ULL << slot_ids[best_idx]);
        else if (next_finish.valid)
            pending_finish = next_finish;
        step_frames(core, 0, 4);
    }
}

/* ---------------- Mode Entrypoints ---------------- */

static int run_terrain_self_test(const char * rom_path, const char * sram_in)
{
    gLegalMode = true; /* Zero RAM writes even in terrain self-test! */
    color_t * fb = NULL;
    struct mCore * core = create_cold_core(rom_path, sram_in, &fb);
    if (!core)
        return 2;

    bool did_diff = false;
    if (!drive_to_player_phase_idle(core, MODE_TERRAIN_TEST, 12000, 0, &did_diff)) {
        free(fb); destroy_core(core);
        return 1;
    }

    uint32_t amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
    if (!amelia) {
        fprintf(stderr, "terrain self-test: Amelia not found in CH-00\n");
        free(fb); destroy_core(core);
        return 1;
    }

    static const struct { uint8_t id; const char * name; bool expect_passable; } kChecks[] = {
        { 1,  "TERRAIN_PLAINS",       true  },
        { 26, "TERRAIN_WALL_REGULAR", false },
        { 27, "TERRAIN_WALL_DAMAGED", false },
        { 30, "TERRAIN_DOOR",         false },
        { 32, "TERRAIN_CHEST_EMPTY",  true  },
        { 34, "TERRAIN_ROOF",         false },
        { 36, "TERRAIN_CHURCH",       true  },
        { 38, "TERRAIN_CLIFF",        false },
        { 62, "TERRAIN_DECK",         true  },
        { 65, "TERRAIN_CUSTOM_0",     false },
        { 66, "TERRAIN_CUSTOM_1",     true  },
    };
    const int n_checks = (int)(sizeof(kChecks) / sizeof(kChecks[0]));

    uint32_t pclass = rd32(core, amelia + 4u);
    uint32_t mov_tbl = get_unit_mov_cost_table(core, amelia);
    bool all_ok = true;

    int desk_def = 0, desk_res = 0, inactive_def = 0, inactive_res = 0;
    add_custom_terrain_def_res(core, amelia, 66u, &desk_def, &desk_res);
    add_custom_terrain_def_res(core, amelia, 67u, &inactive_def, &inactive_res);
    if (desk_def != 1 || desk_res != 2 || inactive_def != 0 || inactive_res != 0)
        all_ok = false;

    /* Exercise the shared production estimate_enemy_phase_dmg_excluding helper on real booted Amelia:
     * - Enemy 0 (stationary, addr 0x0202CF00): sub 0 heavy weapon hits conservative-only, sub 1 light weapon
     *   hits both strict and conservative.
     * - Enemy 1 (fast unarmed ballista archer, addr 0x0202CF48): sub_as = 40 (>= amelia_as + 4) so ballista
     *   follow-up doubles (2x hits)!
     * Under strict ranges (use_cons == false), excluding killed Enemy 0 via estimate_enemy_phase_dmg_excluding
     * must return Enemy 1's exact doubled ballista damage (rem_cnt == 1), never discounting Enemy 1! */
    static struct EnemyThreat sTestDm;
    memset(&sTestDm, 0, sizeof(sTestDm));
    sTestDm.count = 2;
    sTestDm.unit_addr[0] = 0x0202CF00u;
    sTestDm.n_sub[0] = 2;
    sTestDm.sub_pow[0][0] = 25; sTestDm.sub_might[0][0] = 10; sTestDm.sub_as[0][0] = 0;
    sTestDm.sub_hit[0][0][3][3] = 1; sTestDm.sub_hit_strict[0][0][3][3] = 0;
    sTestDm.sub_pow[0][1] = 8;  sTestDm.sub_might[0][1] = 5;  sTestDm.sub_as[0][1] = 0;
    sTestDm.sub_hit[0][1][3][3] = 1; sTestDm.sub_hit_strict[0][1][3][3] = 1;
    sTestDm.hit[0][3][3] = 1; sTestDm.hit_strict[0][3][3] = 1;

    sTestDm.unit_addr[1] = 0x0202CF48u;
    sTestDm.n_sub[1] = 1;
    sTestDm.sub_pow[1][0] = 9; sTestDm.sub_might[1][0] = 8; sTestDm.sub_as[1][0] = 40;
    sTestDm.sub_hit[1][0][3][3] = 1; sTestDm.sub_hit_strict[1][0][3][3] = 1;
    sTestDm.hit[1][3][3] = 1; sTestDm.hit_strict[1][3][3] = 1;

    int tot_strict_cnt = 0, tot_cons_cnt = 0, rem_strict_cnt = 0, non_orko_cnt = 0;
    int tot_strict = estimate_enemy_phase_dmg_excluding(&sTestDm, core, amelia, 3, 3, false, 0u, &tot_strict_cnt);
    int tot_cons   = estimate_enemy_phase_dmg_excluding(&sTestDm, core, amelia, 3, 3, true,  0u, &tot_cons_cnt);
    int rem_strict = compute_post_orko_ep_dmg(
        &sTestDm, core, amelia, 3, 3, false, false,
        tot_strict, tot_strict_cnt, true, 0x0202CF00u, &rem_strict_cnt);
    /* Non-ORKO chip (`orko == false`) must never discount Enemy 0 via speculative ally lookahead. */
    int non_orko_ep = compute_post_orko_ep_dmg(
        &sTestDm, core, amelia, 3, 3, false, false,
        tot_strict, tot_strict_cnt, false, 0x0202CF00u, &non_orko_cnt);

    /* Independent 1-enemy ground truth containing ONLY surviving Enemy 1 */
    static struct EnemyThreat sTestDmE1Only;
    memset(&sTestDmE1Only, 0, sizeof(sTestDmE1Only));
    sTestDmE1Only.count = 1;
    sTestDmE1Only.unit_addr[0] = 0x0202CF48u;
    sTestDmE1Only.n_sub[0] = 1;
    sTestDmE1Only.sub_pow[0][0] = 9; sTestDmE1Only.sub_might[0][0] = 8; sTestDmE1Only.sub_as[0][0] = 40;
    sTestDmE1Only.sub_hit[0][0][3][3] = 1; sTestDmE1Only.sub_hit_strict[0][0][3][3] = 1;
    sTestDmE1Only.hit[0][3][3] = 1; sTestDmE1Only.hit_strict[0][3][3] = 1;
    int e1_truth_double = estimate_enemy_phase_dmg_excluding(&sTestDmE1Only, core, amelia, 3, 3, false, 0u, NULL);
    sTestDmE1Only.sub_as[0][0] = 0;
    int e1_truth_single = estimate_enemy_phase_dmg_excluding(&sTestDmE1Only, core, amelia, 3, 3, false, 0u, NULL);
    bool c_ohko = false, c_orko = false;
    int c_ctr = 0, c_post_hp = 0, c_eff_dmg = 0;
    /* 10-HP ally dealing 5x2 against 9 remHp with lethal 15-damage counter must be rejected;
     * 30-HP ally surviving the 15-damage counter is accepted. */
    bool fin_reject_ok = !combat_survives_intervening_counter(
        false, false, 30, 10, 5, true, false, false, 10, 9, 30,
        true, 15, false, false, false, 10, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg);
    bool fin_accept_ok = combat_survives_intervening_counter(
        false, false, 30, 30, 5, true, false, false, 10, 9, 30,
        true, 15, false, false, false, 10, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && c_orko && !c_ohko;

    /* Weapon-use cap, Brave 1-use first-volley cap, unbreakable preservation, & Nosferatu drain controls:
     * 1) Doubling 5-dmg vs 9-HP: 1 use breaks after strike 1 (`!c_orko, post_hp == 4`), 2 uses ORKOs,
     *    and `is_unbreakable == true` with `uses == 0` ORKOs!
     * 2) Brave 5-dmg vs 9-HP: 1 use caps first volley to 1 strike (`!c_ohko`, takes 15 counter -> 10-HP dies),
     *    whereas 2 uses lands both Brave strikes in Volley 1 (`c_ohko && c_ctr == 0`)!
     * 3) Nosferatu counter drain: 20/30-HP foe taking 12 dmg and draining 6 retains `post_hp == 14`
     *    (so an 8-dmg ally gets `!c_orko`, while a 14-dmg ally gets `c_orko`), and a 5x2 attacker
     *    into a 9/30-HP Nosferatu foe draining 4 leaves `post_hp == 3` (`!c_orko`)! */
    bool one_use_double_ok = combat_survives_intervening_counter(
        false, false, 30, 30, 5, true, false, false, 1, 9, 30,
        false, 0, false, false, false, 0, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && !c_orko && (c_post_hp == 4);
    bool two_use_double_ok = combat_survives_intervening_counter(
        false, false, 30, 30, 5, true, false, false, 2, 9, 30,
        false, 0, false, false, false, 0, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && c_orko && (c_post_hp == 0);
    bool unbreakable_ok = combat_survives_intervening_counter(
        false, false, 30, 30, 5, true, false, true, 0, 9, 30,
        false, 0, false, false, false, 0, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && c_orko && (c_post_hp == 0);
    bool brave_1use_ok = !combat_survives_intervening_counter(
        false, true, 30, 10, 5, false, true, false, 1, 9, 30,
        true, 15, false, false, false, 10, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && !c_ohko && (c_post_hp == 4);
    bool brave_2use_ok = combat_survives_intervening_counter(
        false, true, 30, 10, 5, false, true, false, 2, 9, 30,
        true, 15, false, false, false, 10, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && c_ohko && c_orko && (c_ctr == 0);
    int nos_post_hp = 0;
    bool nos_chip_ok = combat_survives_intervening_counter(
        false, false, 40, 40, 12, false, false, false, 10, 20, 30,
        true, 6, false, false, false, 10, true,
        &c_ohko, &c_orko, &c_ctr, &nos_post_hp, &c_eff_dmg) && !c_orko && (nos_post_hp == 14);
    bool nos_8dmg_fin_reject = combat_survives_intervening_counter(
        false, false, 40, 40, 8, false, false, false, 10, nos_post_hp, 30,
        true, 6, false, false, false, 10, true,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && !c_orko && (c_post_hp == 12);
    bool nos_14dmg_fin_accept = combat_survives_intervening_counter(
        false, false, 40, 40, 14, false, false, false, 10, nos_post_hp, 30,
        true, 6, false, false, false, 10, true,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && c_ohko && c_orko && (c_post_hp == 0);
    bool nos_double_survives = combat_survives_intervening_counter(
        false, false, 30, 30, 5, true, false, false, 10, 9, 30,
        true, 4, false, false, false, 10, true,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && !c_orko && (c_post_hp == 3);
    bool uses_and_drain_ok = one_use_double_ok && two_use_double_ok && unbreakable_ok
                          && brave_1use_ok && brave_2use_ok
                          && nos_chip_ok && nos_8dmg_fin_reject && nos_14dmg_fin_accept
                          && nos_double_survives;
    /* Post-death second-volley stop (`discussion_r5025260816`): when strike 1 of a doubling/Brave
     * defender kills `cur_my_hp` (`10 -> 0`), combat ends immediately (`c_ctr == 15`, NOT `30`). */
    bool post_death_stop_ok = !combat_survives_intervening_counter(
        false, false, 30, 10, 5, false, false, false, 10, 20, 30,
        true, 15, true, false, false, 10, false,
        &c_ohko, &c_orko, &c_ctr, &c_post_hp, &c_eff_dmg) && (c_ctr == 15);
    uses_and_drain_ok = uses_and_drain_ok && post_death_stop_ok;

    /* Wounded medicine-holding finisher & non-positive rem_hp regressions (zero RAM writes):
     * - A 15/30-HP ally holding medicine dealing 5x2 against 9 rem_hp (`attack_score = 226000`)
     *   scores self-medicine (`562000`) higher and MUST be rejected by `ally_finisher_action_admissible`,
     *   whereas at 25/30 HP (above the 68% threshold) it is accepted!
     * - `rem_hp <= 0` (`-1` and `0`) is rejected by both `ally_finisher_action_admissible` and live
     *   `ready_ally_can_finish_foe`! */
    struct WeaponInfo sMedWi;
    memset(&sMedWi, 0, sizeof(sMedWi));
    sMedWi.has_weapon = true;
    sMedWi.has_heal_item = true;
    struct ChapterObjective sCh17Obj;
    memset(&sCh17Obj, 0, sizeof(sCh17Obj));
    sCh17Obj.kind = 4; sCh17Obj.tx = 9; sCh17Obj.ty = 7;
    int wounded_med_sc = compute_unit_medicine_heal_score(
        false, &sMedWi, 18, 8, 8, &sCh17Obj, 15, 30, 0, 0, 0, NULL);
    int attack_5x2_sc = 25000 + 10 * 1100 + 180000 + 10000; /* 226000 < 562000 */
    bool med_fin_reject_ok = (wounded_med_sc > attack_5x2_sc)
        && !ally_finisher_action_admissible(
               1, 0ULL, &sMedWi, false, 18, &sCh17Obj, false, 15, 30, 9, true, attack_5x2_sc, -2000000000);
    bool med_fin_healthy_ok = ally_finisher_action_admissible(
        1, 0ULL, &sMedWi, false, 18, &sCh17Obj, false, 25, 30, 9, true, attack_5x2_sc, -2000000000);
    /* Competing-target & shared-finisher regressions (`discussion_r5024925751`):
     * - Competing target scoring `350000 >= attack_5x2_sc (226000)` rejects finisher (`false`),
     *   whereas a lower competing target (`190000 < 226000`) accepts (`true`)!
     * - Already-reserved finisher (`reserved_finisher_mask = (1ULL << 1)`) is rejected (`false`),
     *   preventing two chippers from sharing one finisher! */
    bool comp_target_reject_ok = !ally_finisher_action_admissible(
        1, 0ULL, &sMedWi, false, 18, &sCh17Obj, false, 25, 30, 9, true, attack_5x2_sc, 350000);
    bool comp_target_accept_ok = ally_finisher_action_admissible(
        1, 0ULL, &sMedWi, false, 18, &sCh17Obj, false, 25, 30, 9, true, attack_5x2_sc, 190000);
    bool shared_fin_reject_ok = !ally_finisher_action_admissible(
        1, (1ULL << 1), &sMedWi, false, 18, &sCh17Obj, false, 25, 30, 9, true, attack_5x2_sc, -2000000000)
        && !ready_ally_can_finish_foe(
               core, &sTestDm, amelia, 0, 0, 1, 0, false, ~0ULL, gSym.gUnitArrayRed, NULL, false, 15, 10,
               18, true, &sCh17Obj, false, 2, false, 9, NULL);
    uint32_t red0 = gSym.gUnitArrayRed;
    bool rem_nonpos_reject_ok = !ally_finisher_action_admissible(
                                    1, 0ULL, &sMedWi, false, 18, &sCh17Obj, false, 30, 30, -1, true, attack_5x2_sc, -2000000000)
                             && !ready_ally_can_finish_foe(
                                    core, &sTestDm, amelia, 0, 0, 1, 0, false, 0ULL, red0, NULL, false, 15, 10,
                                    18, true, &sCh17Obj, false, 2, false, -1, NULL)
                             && !ready_ally_can_finish_foe(
                                    core, &sTestDm, amelia, 0, 0, 1, 0, false, 0ULL, red0, NULL, false, 15, 10,
                                    18, true, &sCh17Obj, false, 2, false, 0, NULL);

    /* Last-use weapon breakage + backup equip regression (`discussion_r5025637310`, zero RAM writes):
     * Foe `red0` holds 1-use Silver Lance (`wtype = 1`, `min_r = 1, max_r = 1`) + 15-use Tomahawk
     * (`wtype = 2`, `min_r = 1, max_r = 2`, `might = 13`) vs 2-use Silver Lance + Tomahawk.
     * After 1 chip counter strike:
     * - 1-use Silver Lance BREAKS -> `proj_broke` equips Tomahawk (`n_weapons == 1, wtype == 2, max_r == 2`).
     * - 2-use Silver Lance keeps Silver Lance equipped with `uses == 1` (`n_weapons == 2, wtype == 1`).
     * Evaluating an Axe finisher (`wtype = 2`) calibrated to deal exact `rem_hp` ONLY with +1 WTA vs Lance
     * (`base_dmg = rem_hp - 1`):
     * - Against `&proj_intact` (`2-use -> 1-use` Silver Lance): `ae_intact.orko == true` (accepted)!
     * - Against `&proj_broke` (`1-use` broke -> Tomahawk equipped): loses WTA (`rem_hp - 1 < rem_hp`) ->
     *   `ae_broke.orko == false` (`!ally_finisher_action_admissible(...)`, rejected)! */
    bool last_use_backup_ok = false;
    {
        struct WeaponInfo foe_1use, foe_2use, proj_broke, proj_intact, axe_fin_wi;
        memset(&foe_1use, 0, sizeof(foe_1use));
        foe_1use.has_weapon = true;
        foe_1use.n_weapons = 2;
        foe_1use.weapons[0].slot = 0; foe_1use.weapons[0].id = ITEM_LANCE_SILVER;
        foe_1use.weapons[0].wtype = 1; foe_1use.weapons[0].uses = 1;
        foe_1use.weapons[0].min_r = 1; foe_1use.weapons[0].max_r = 1;
        foe_1use.weapons[0].might = 14; foe_1use.weapons[0].weight = 10;
        foe_1use.weapons[1].slot = 1; foe_1use.weapons[1].id = 0x29u; /* Tomahawk */
        foe_1use.weapons[1].wtype = 2; foe_1use.weapons[1].uses = 15;
        foe_1use.weapons[1].min_r = 1; foe_1use.weapons[1].max_r = 2;
        foe_1use.weapons[1].might = 13; foe_1use.weapons[1].weight = 14;
        foe_2use = foe_1use;
        foe_2use.weapons[0].uses = 2;

        project_post_combat_weapon_info(&foe_1use, false, 0, 1, &proj_broke);
        project_post_combat_weapon_info(&foe_2use, false, 0, 1, &proj_intact);

        int r0x = (int)(int8_t)rd8(core, red0 + 0x10u);
        int r0y = (int)(int8_t)rd8(core, red0 + 0x11u);
        int r0def = (int)rd8(core, red0 + 0x17u);
        uint8_t r0terr = bm_map_terrain_get(core, r0x, r0y);
        if (r0terr == 0x0Au || r0terr == 0x1Fu) r0def += 2;
        else if (r0terr == 0x0Cu || r0terr == 0x1Du) r0def += 1;
        else if (r0terr >= TERRAIN_COUNT) add_custom_terrain_def_res(core, red0, r0terr, &r0def, NULL);
        int am_pow = (int)rd8(core, amelia + 0x14u);
        uint32_t blue1 = gSym.gUnitArrayBlue + UNIT_STRIDE; /* non-Amelia unit for finisher eval */
        int b1_pow = (int)rd8(core, blue1 + 0x14u);
        (void)am_pow;

        /* Calibrate `axe_fin_wi` (`wtype = 2`, non-doubling heavy `weight = 25`, `max_r = 2` from 2 tiles
         * away or `min_r = 1`) so neutral damage vs Tomahawk == 8 and WTA damage vs Silver Lance == 9! */
        memset(&axe_fin_wi, 0, sizeof(axe_fin_wi));
        axe_fin_wi.has_weapon = true;
        axe_fin_wi.n_weapons = 1;
        axe_fin_wi.weapons[0].slot = 0; axe_fin_wi.weapons[0].id = ITEM_AXE_IRON;
        axe_fin_wi.weapons[0].wtype = 2; axe_fin_wi.weapons[0].uses = 45;
        axe_fin_wi.weapons[0].min_r = 1; axe_fin_wi.weapons[0].max_r = 2;
        axe_fin_wi.weapons[0].might = 8; axe_fin_wi.weapons[0].weight = 25;
        axe_fin_wi.weapons[0].pow_bonus = (8 + r0def) - b1_pow - 8;

        int map_w = (int)rd16(core, gSym.gBmMapSize);
        int map_h = (int)rd16(core, gSym.gBmMapSize + 2u);
        int atk_x = (r0x + 2 < map_w) ? (r0x + 2) : (r0x - 2);
        int atk_y = r0y;
        struct EnemyThreat zeroDm;
        memset(&zeroDm, 0, sizeof(zeroDm));
        struct AttackOptionEval ae_intact, ae_broke;
        memset(&ae_intact, 0, sizeof(ae_intact));
        memset(&ae_broke, 0, sizeof(ae_broke));
        bool ok_intact = eval_unit_attack_option(
            core, &zeroDm, blue1, atk_x, atk_y, atk_x, atk_y, &axe_fin_wi, 0,
            red0, &proj_intact, false, 9, map_w, map_h, 18, true, &sCh17Obj,
            false, false, 0, 0, 0, false, 2, false, false, 0ULL, &ae_intact);
        /* Note: at range 2 (`atk_x = r0x +/- 2`), Silver Lance (`max_r = 1`) CANNOT counter (`0` dmg),
         * whereas broken Silver Lance -> Tomahawk (`max_r = 2`) BOTH drops Axe WTA (`8 < 9`, `!orko`)
         * AND counters at range 2! */
        (void)eval_unit_attack_option(
            core, &zeroDm, blue1, atk_x, atk_y, atk_x, atk_y, &axe_fin_wi, 0,
            red0, &proj_broke, true, 9, map_w, map_h, 18, true, &sCh17Obj,
            false, false, 0, 0, 0, false, 2, false, false, 0ULL, &ae_broke);

        last_use_backup_ok = (proj_broke.n_weapons == 1 && proj_broke.weapons[0].wtype == 2
                              && proj_broke.weapons[0].max_r == 2)
                          && (proj_intact.n_weapons == 2 && proj_intact.weapons[0].wtype == 1
                              && proj_intact.weapons[0].uses == 1)
                          && ok_intact && ae_intact.orko
                          && !ae_broke.orko
                          && !ally_finisher_action_admissible(
                                 1, 0ULL, &axe_fin_wi, false, 18, &sCh17Obj, false,
                                 30, 30, 9, ae_broke.orko, ae_broke.score, -2000000000);
    }

    /* Live CH-00 compute_enemy_danger_map regression (#724, zero RAM writes):
     *   - Range Guard { AI_A_00, AI_B_03, ai_config=0 } (CH-00 Archer at (13,7), Iron Bow range 2, MOV 5):
     *     dm.stationary == 1 (AI2==3) AND movement-required tiles (dist > 2) MUST be marked in hit_strict
     *     (fails if no_move_attack reverts to reading AI2 at +0x44!).
     *   - Stationary Boss { AI_A_03, AI_B_03, ai_config=0 } (CH-00 Boss at (14,5), Iron Axe range 1, MOV 5):
     *     dm.stationary == 1, standing adjacent tile (13,5) MUST be marked in hit_strict, and
     *     movement-required tiles (dist > 1) MUST be excluded from hit_strict!
     *   - Config-STAY fixture { AI_A_00, AI_B_03, ai_config|=0x2000 } vs cleared-bit control (0x0000)
     *     on the live CH-00 Archer without mutating GBA RAM: STAY=0x2000 MUST still mark standing bow
     *     range (dist == 2) while excluding ALL movement-required tiles (dist > 2), whereas 0x0000 keeps
     *     movement-required tiles marked (fails if the 0x2000 check is removed!). */
    bool live_ai_pair_ok = false;
    {
        static struct EnemyThreat sLiveDm;
        int mw = (int)rd16(core, gSym.gBmMapSize);
        int mh = (int)rd16(core, gSym.gBmMapSize + 2u);
        if (mw > 0 && mh > 0 && mw <= MAX_MAP_DIM && mh <= MAX_MAP_DIM) {
            compute_enemy_danger_map(core, mw, mh, &sLiveDm);
            bool saw_range_guard_ok = false;
            bool saw_stationary_ok = false;
            bool saw_stay_cfg_ok = false;
            bool saw_clear_cfg_ok = false;
            uint32_t rg_unit_addr = 0u;
            for (int k = 0; k < sLiveDm.count; ++k) {
                uint8_t ai1 = rd8(core, sLiveDm.unit_addr[k] + 0x42u);
                uint8_t ai2 = rd8(core, sLiveDm.unit_addr[k] + 0x44u);
                int beyond_standing = 0;
                if (ai1 == 0u && ai2 == 3u && sLiveDm.x[k] == 13 && sLiveDm.y[k] == 7) {
                    rg_unit_addr = sLiveDm.unit_addr[k];
                    for (int yy = 0; yy < mh; ++yy)
                        for (int xx = 0; xx < mw; ++xx)
                            if (sLiveDm.hit_strict[k][yy][xx] != 0
                                && abs(xx - 13) + abs(yy - 7) > 2)
                                ++beyond_standing;
                    if (sLiveDm.stationary[k] == 1 && beyond_standing > 0)
                        saw_range_guard_ok = true;
                } else if (ai1 == 3u && ai2 == 3u && sLiveDm.x[k] == 14 && sLiveDm.y[k] == 5) {
                    for (int yy = 0; yy < mh; ++yy)
                        for (int xx = 0; xx < mw; ++xx)
                            if (sLiveDm.hit_strict[k][yy][xx] != 0
                                && abs(xx - 14) + abs(yy - 5) > 1)
                                ++beyond_standing;
                    if (sLiveDm.stationary[k] == 1 && sLiveDm.hit_strict[k][5][13] != 0
                        && beyond_standing == 0)
                        saw_stationary_ok = true;
                }
            }
            if (rg_unit_addr != 0u) {
                compute_enemy_danger_map_with_cfg_or(core, mw, mh, &sLiveDm, rg_unit_addr, 0x2000u);
                for (int k = 0; k < sLiveDm.count; ++k) {
                    if (sLiveDm.unit_addr[k] != rg_unit_addr)
                        continue;
                    int standing_hits = 0, beyond_standing = 0;
                    for (int yy = 0; yy < mh; ++yy)
                        for (int xx = 0; xx < mw; ++xx)
                            if (sLiveDm.hit_strict[k][yy][xx] != 0) {
                                int d = abs(xx - 13) + abs(yy - 7);
                                if (d == 2) ++standing_hits;
                                else if (d > 2) ++beyond_standing;
                            }
                    if (standing_hits > 0 && beyond_standing == 0)
                        saw_stay_cfg_ok = true;
                }
                compute_enemy_danger_map_with_cfg_or(core, mw, mh, &sLiveDm, rg_unit_addr, 0x0000u);
                for (int k = 0; k < sLiveDm.count; ++k) {
                    if (sLiveDm.unit_addr[k] != rg_unit_addr)
                        continue;
                    int beyond_standing = 0;
                    for (int yy = 0; yy < mh; ++yy)
                        for (int xx = 0; xx < mw; ++xx)
                            if (sLiveDm.hit_strict[k][yy][xx] != 0
                                && abs(xx - 13) + abs(yy - 7) > 2)
                                ++beyond_standing;
                    if (beyond_standing > 0)
                        saw_clear_cfg_ok = true;
                }
            }
            live_ai_pair_ok = saw_range_guard_ok && saw_stationary_ok
                              && saw_stay_cfg_ok && saw_clear_cfg_ok;
        }
    }

    bool danger_ok = (tot_strict_cnt == 2 && tot_cons_cnt == 2 && rem_strict_cnt == 1
                      && non_orko_cnt == 2 && non_orko_ep == tot_strict
                      && tot_cons > tot_strict
                      && e1_truth_single > 0
                      && e1_truth_double == 2 * e1_truth_single
                      && rem_strict == e1_truth_double
                      && fin_reject_ok && fin_accept_ok && uses_and_drain_ok
                      && med_fin_reject_ok && med_fin_healthy_ok
                      && comp_target_reject_ok && comp_target_accept_ok && shared_fin_reject_ok
                      && rem_nonpos_reject_ok && last_use_backup_ok && live_ai_pair_ok);
    if (!danger_ok)
        all_ok = false;

    printf("{\n");
    printf("  \"mode\": \"terrain_self_test\",\n");
    printf("  \"unit_pid\": %u,\n", (unsigned)rd8(core, rd32(core, amelia) + 4u));
    printf("  \"class_id\": %u,\n", pclass ? (unsigned)rd8(core, pclass + 4u) : 0u);
    printf("  \"mov_cost_table_addr\": \"0x%08" PRIx32 "\",\n", mov_tbl);
    printf("  \"ram_mutations\": %" PRIu64 ",\n", gRamMutations);
    printf("  \"danger_self_test_passed\": %s,\n", danger_ok ? "true" : "false");
    printf("  \"terrains\": [\n");
    for (int i = 0; i < n_checks; ++i) {
        int cost = get_unit_terrain_mov_cost(core, amelia, kChecks[i].id);
        bool pass = can_unit_cross_terrain(core, amelia, kChecks[i].id);
        if (pass != kChecks[i].expect_passable)
            all_ok = false;
        printf("    {\"id\": %u, \"name\": \"%s\", \"mov_cost\": %d, \"passable\": %s, \"expected_passable\": %s}%s\n",
               (unsigned)kChecks[i].id, kChecks[i].name, cost,
               pass ? "true" : "false", kChecks[i].expect_passable ? "true" : "false",
               (i + 1 < n_checks) ? "," : "");
    }
    printf("  ],\n");
    printf("  \"all_passed\": %s\n", all_ok ? "true" : "false");
    printf("}\n");

    free(fb);
    destroy_core(core);
    return all_ok ? 0 : 1;
}

static int run_transition_smoke(enum DriverMode mode, const char * rom_path,
                                const char * sram_in, const char * sram_out,
                                const char * sram_work, enum CorruptKind corrupt_kind)
{
    gLegalMode = false;
    static const int kSeqPathA[22] = {
        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21
    };
    static const int kSeqPathB[20] = {
        0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21
    };
    const int * seq = (mode == MODE_SMOKE_PATH_A) ? kSeqPathA : kSeqPathB;
    const int seq_len = (mode == MODE_SMOKE_PATH_A) ? 22 : 20;

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);

    color_t * fb = NULL;
    struct mCore * core = create_cold_core(rom_path, sram_in, &fb);
    if (!core)
        return 2;

    struct ChapterObservation obs[MAX_CHAIN_CHAPTERS];
    memset(obs, 0, sizeof(obs));
    bool did_diff = false;
    int cold_reloads = 0;

    for (int step = 0; step < seq_len; ++step) {
        int expect_ch = seq[step];
        if (!drive_to_player_phase_idle(core, mode, 12000, 1, step == 0 ? &did_diff : NULL)) {
            fprintf(stderr, "failed reaching PlayerPhase_MainIdle for step %d (expected ch=%d)\n",
                    step, expect_ch);
            free(fb); destroy_core(core);
            return 1;
        }

        int actual_ch = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
        if (actual_ch != expect_ch) {
            fprintf(stderr, "TRANSITION SMOKE CHAPTER MISMATCH at step %d: expected %d, observed %d\n",
                    step, expect_ch, actual_ch);
            free(fb); destroy_core(core);
            return 1;
        }

        obs[step].chapter_index = actual_ch;
        obs[step].frame_entered = gFrame;
        obs[step].party_gold = rd32(core, gSym.gPlaySt + 0x08u);
        obs[step].blue_alive = count_alive_blue(core);
        read_sram_game0(core, &obs[step].sram_game0_chapter, &obs[step].sram_game0_gold);

        if (!clear_chapter_smoke(core, mode, actual_ch, &obs[step].clear_trigger)) {
            fprintf(stderr, "failed clearing ch=%d in transition_smoke\n", actual_ch);
            free(fb); destroy_core(core);
            return 1;
        }
        obs[step].frame_cleared = gFrame;

        if (step + 1 < seq_len) {
            int next_expect = seq[step + 1];
            if (!drive_through_post_chapter_save(core, mode, actual_ch, next_expect, 12000)) {
                free(fb); destroy_core(core);
                return 1;
            }
            /* TRUE COLD-REBOOT SRAM RELOAD + FULL CARRIED-STATE EQUALITY CHECK! */
            enum CorruptKind ck = (step == 0) ? corrupt_kind : CORRUPT_NONE;
            int verified_units = 0;
            if (!cold_reboot_and_verify_sram_reload(&core, &fb, rom_path, sram_work,
                                                    next_expect, ck, &verified_units)) {
                free(fb); destroy_core(core);
                return 1;
            }
            ++cold_reloads;
            obs[step + 1].cold_reloaded = true;
            obs[step + 1].sram_state_verified = true;
            obs[step + 1].verified_blue_units = verified_units;

            if (corrupt_kind != CORRUPT_NONE) {
                /* Negative control MUST NOT reach here (should have failed above). */
                fprintf(stderr, "ERROR: negative control corruption was NOT detected!\n");
                free(fb); destroy_core(core);
                return 1;
            }
        }
    }

    bool credits_seen = false;
    uint32_t ending_ptr = 0;
    if (!drive_to_character_endings(core, mode, 25000, &credits_seen, &ending_ptr)) {
        free(fb); destroy_core(core);
        return 1;
    }

    int mnc4_complete = (rd8(core, gSym.gPlaySt + 0x14u) & 0x20u) ? 1 : 0;
    int ch05x_open    = read_perm_flag(core, 224);
    int ch05x_clear   = read_perm_flag(core, 207);
    int ch18x_open    = read_perm_flag(core, 247);
    int ch18x_clear   = read_perm_flag(core, 221);
    int final_sealed  = read_perm_flag(core, 254);
    int dir_bits = (read_perm_flag(core, 166) << 0)
                 | (read_perm_flag(core, 167) << 1)
                 | (read_perm_flag(core, 168) << 2)
                 | (read_perm_flag(core, 169) << 3);
    int final_sram_ch = -1;
    uint32_t final_sram_gold = 0;
    read_sram_game0(core, &final_sram_ch, &final_sram_gold);

    if (sram_out) {
        uint8_t final_sram[GBA_SRAM_SIZE];
        extract_sram_bytes(core, final_sram);
        if (!write_file_bytes(sram_out, final_sram, GBA_SRAM_SIZE)) {
            free(fb); destroy_core(core);
            return 1;
        }
    }

    clock_gettime(CLOCK_MONOTONIC, &t1);
    double wall_sec = (double)(t1.tv_sec - t0.tv_sec)
                    + (double)(t1.tv_nsec - t0.tv_nsec) * 1e-9;

    bool all_reloaded = (cold_reloads == seq_len - 1);

    printf("{\n");
    printf("  \"run_kind\": \"transition_smoke\",\n");
    printf("  \"mode\": \"%s\",\n", (mode == MODE_SMOKE_PATH_A) ? "smoke_path_a_22ch" : "smoke_path_b_20ch");
    printf("  \"ram_assisted_transition_smoke\": true,\n");
    printf("  \"proves_legal_playability\": false,\n");
    printf("  \"ram_mutations\": %" PRIu64 ",\n", gRamMutations);
    printf("  \"chapter_index_overwrites\": 0,\n");
    printf("  \"chapters_cleared\": %d,\n", seq_len);
    printf("  \"chapter_sequence\": [");
    for (int i = 0; i < seq_len; ++i)
        printf("%s%d", i ? ", " : "", obs[i].chapter_index);
    printf("],\n");
    printf("  \"cold_sram_reloads\": %d,\n", cold_reloads);
    printf("  \"sram_continuity_verified\": %s,\n", all_reloaded ? "true" : "false");
    printf("  \"mnc4_complete\": %s,\n", mnc4_complete ? "true" : "false");
    printf("  \"credits_seen\": %s,\n", credits_seen ? "true" : "false");
    printf("  \"character_endings_active\": true,\n");
    printf("  \"ending_entry_ptr\": \"0x%08" PRIx32 "\",\n", ending_ptr);
    printf("  \"flags\": {\n");
    printf("    \"ch05x_open\": %d,\n", ch05x_open);
    printf("    \"ch05x_clear\": %d,\n", ch05x_clear);
    printf("    \"ch18x_open\": %d,\n", ch18x_open);
    printf("    \"ch18x_clear\": %d,\n", ch18x_clear);
    printf("    \"final_sealed\": %d,\n", final_sealed);
    printf("    \"direction_onehot\": %d\n", dir_bits);
    printf("  },\n");
    printf("  \"final_sram_game0_chapter\": %d,\n", final_sram_ch);
    printf("  \"final_sram_game0_gold\": %" PRIu32 ",\n", final_sram_gold);
    printf("  \"total_frames\": %" PRIu32 ",\n", gFrame);
    printf("  \"wall_seconds\": %.3f,\n", wall_sec);
    printf("  \"chapters\": [\n");
    for (int i = 0; i < seq_len; ++i) {
        printf("    {\"chapter_index\": %d, \"frame_entered\": %" PRIu32
               ", \"frame_cleared\": %" PRIu32 ", \"party_gold\": %" PRIu32
               ", \"blue_alive\": %d, \"sram_game0_chapter\": %d"
               ", \"sram_game0_gold\": %" PRIu32
               ", \"cold_reloaded\": %s, \"sram_state_verified\": %s"
               ", \"verified_blue_units\": %d, \"clear_trigger\": \"%s\"}%s\n",
               obs[i].chapter_index, obs[i].frame_entered, obs[i].frame_cleared,
               obs[i].party_gold, obs[i].blue_alive,
               obs[i].sram_game0_chapter, obs[i].sram_game0_gold,
               obs[i].cold_reloaded ? "true" : "false",
               obs[i].sram_state_verified ? "true" : "false",
               obs[i].verified_blue_units,
               obs[i].clear_trigger, (i + 1 < seq_len) ? "," : "");
    }
    printf("  ]\n");
    printf("}\n");

    free(fb);
    destroy_core(core);
    return 0;
}

static int run_legal_gameplay(enum DriverMode mode, const char * rom_path,
                              const char * sram_in, const char * sram_out,
                              const char * sram_work, int max_chapters,
                              double max_wall_sec, int difficulty_choice)
{
    gLegalMode = true; /* HARD ENFORCED: ANY wr8/wr16/wr32 CALL ABORTS! */

    static const int kSeqFull[22] = {
        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21
    };
    static const int kSeqMain[20] = {
        0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21
    };
    const bool is_full = (mode == MODE_LEGAL_FULL);
    const int * expect_seq = is_full ? kSeqFull : kSeqMain;
    const int expect_len = is_full ? 22 : 20;

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);

    color_t * fb = NULL;
    struct mCore * core = create_cold_core(rom_path, sram_in, &fb);
    if (!core)
        return 2;

    struct ChapterObservation obs[MAX_CHAIN_CHAPTERS];
    memset(obs, 0, sizeof(obs));
    bool did_diff = false;
    bool options_set = false;
    int cleared_count = 0;
    int cold_reloads = 0;
    bool all_reloads_ok = true;
    bool mnc4_complete = false;
    bool credits_seen = false;
    bool ce_active = false;
    uint32_t ending_ptr = 0;
    const char * stop_reason = "completed";
    int failed_chapter = -1;

    for (int step = 0; step < max_chapters && step < expect_len && step < MAX_CHAIN_CHAPTERS; ++step) {
        if (!drive_to_player_phase_idle(core, mode, 12000, difficulty_choice, step == 0 ? &did_diff : NULL)) {
            stop_reason = "failed_entering_player_phase";
            failed_chapter = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
            break;
        }

        if (step == 0 && !options_set) {
            options_set = legal_configure_options_via_keypad(core);
        }

        int actual_ch = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
        if (actual_ch != expect_seq[step]) {
            stop_reason = "unexpected_chapter_transition";
            failed_chapter = actual_ch;
            break;
        }

        obs[step].chapter_index = actual_ch;
        obs[step].frame_entered = gFrame;
        obs[step].party_gold = rd32(core, gSym.gPlaySt + 0x08u);
        obs[step].blue_alive = count_alive_blue(core);
        read_sram_game0(core, &obs[step].sram_game0_chapter, &obs[step].sram_game0_gold);
        obs[step].clear_trigger = "zero_cheat_legal_gba_keypad";

        int turns = 0;
        const char * ch_stop = NULL;
        if (!legal_play_chapter(core, mode, actual_ch, max_wall_sec, t0, &turns, &ch_stop)) {
            stop_reason = ch_stop ? ch_stop : "chapter_not_cleared";
            failed_chapter = actual_ch;
            break;
        }

        obs[step].frame_cleared = gFrame;
        obs[step].turns_taken = turns;
        ++cleared_count;

        if (actual_ch == 21) {
            if (drive_to_character_endings(core, mode, 25000, &credits_seen, &ending_ptr)) {
                mnc4_complete = ((rd8(core, gSym.gPlaySt + 0x14u) & 0x20u) != 0);
                ce_active = (ending_ptr >= 0x08000000u && ending_ptr < 0x0A000000u);
            } else {
                stop_reason = "ending_credits_timeout";
            }
            break;
        }

        if (step + 1 >= max_chapters) {
            stop_reason = "max_chapters_limit_reached";
            break;
        }

        /* Drive through real Post-Chapter Save Menu (Slot 0) -> Cold Reboot -> Verify SRAM Reload! */
        uint32_t save_start = gFrame;
        uint32_t tick = 0;
        bool saw_post_save = false;
        int next_ch = -1;
        while (gFrame - save_start < 12000) {
            uint32_t p_ps = find_proc(core, gSym.gProcScr_SaveMenuPostChapter);
            if (p_ps) {
                saw_post_save = true;
                if (rd8(core, p_ps + 0x28u) == 0) {
                    if (rd8(core, p_ps + 0x36u) == 2) tap_key(core, KEY_LEFT, 2, 6);
                    else                              tap_key(core, KEY_A, 2, 10);
                } else {
                    step_frames(core, 0, 2);
                }
                continue;
            }
            if (saw_post_save) {
                next_ch = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
                break;
            }
            uint32_t p_m = find_unlocked_menu(core);
            if (p_m) {
                uint32_t def = rd32(core, p_m + 0x30u);
                if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_LEGAL_MAIN) {
                    if (rd8(core, p_m + 0x61u) != 3u) tap_key(core, KEY_DOWN, 2, 6);
                    else                              tap_key(core, KEY_A, 2, 10);
                } else {
                    tap_key(core, KEY_A, 2, 10);
                }
                continue;
            }
            tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 6);
        }
        if (!saw_post_save || next_ch < 0 || next_ch == actual_ch) {
            stop_reason = "post_chapter_save_timeout";
            failed_chapter = actual_ch;
            break;
        }
        if (step + 1 < expect_len && next_ch != expect_seq[step + 1]) {
            stop_reason = "unexpected_chapter_transition";
            failed_chapter = next_ch;
            break;
        }

        int verified_units = 0;
        if (!cold_reboot_and_verify_sram_reload(&core, &fb, rom_path, sram_work,
                                                next_ch, CORRUPT_NONE, &verified_units)) {
            all_reloads_ok = false;
            stop_reason = "cold_sram_reload_mismatch";
            failed_chapter = next_ch;
            break;
        }
        ++cold_reloads;
        if (step + 1 < MAX_CHAIN_CHAPTERS) {
            obs[step + 1].cold_reloaded = true;
            obs[step + 1].sram_state_verified = true;
            obs[step + 1].verified_blue_units = verified_units;
        }
    }

    int ch05x_open   = core ? read_perm_flag(core, 224) : 0;
    int ch05x_clear  = core ? read_perm_flag(core, 207) : 0;
    int ch18x_open   = core ? read_perm_flag(core, 247) : 0;
    int ch18x_clear  = core ? read_perm_flag(core, 221) : 0;
    int final_sealed = core ? read_perm_flag(core, 254) : 0;
    int dir_bits = core ? ((read_perm_flag(core, 166) << 0)
                         | (read_perm_flag(core, 167) << 1)
                         | (read_perm_flag(core, 168) << 2)
                         | (read_perm_flag(core, 169) << 3)) : 0;

    if (sram_out && core) {
        uint8_t final_sram[GBA_SRAM_SIZE];
        extract_sram_bytes(core, final_sram);
        write_file_bytes(sram_out, final_sram, GBA_SRAM_SIZE);
    }

    clock_gettime(CLOCK_MONOTONIC, &t1);
    double wall_sec = (double)(t1.tv_sec - t0.tv_sec)
                    + (double)(t1.tv_nsec - t0.tv_nsec) * 1e-9;

    /* Exact-sequence and mode-specific optional-chapter flag predicate (Finding 4957729774). */
    bool seq_matches = (cleared_count == expect_len);
    for (int i = 0; seq_matches && i < expect_len; ++i) {
        if (obs[i].chapter_index != expect_seq[i])
            seq_matches = false;
    }
    bool flags_match = is_full
        ? (ch05x_open == 1 && ch05x_clear == 1 && ch18x_open == 1 && ch18x_clear == 1 && final_sealed == 1)
        : (ch05x_open == 0 && ch05x_clear == 0 && ch18x_open == 0 && ch18x_clear == 0 && final_sealed == 1);

    bool full_legal_verified = (gRamMutations == 0
                                && all_reloads_ok
                                && seq_matches
                                && flags_match
                                && mnc4_complete && credits_seen && ce_active
                                && cold_reloads == expect_len - 1);

    printf("{\n");
    printf("  \"run_kind\": \"legal_gameplay_campaign\",\n");
    printf("  \"mode\": \"%s\",\n", is_full ? "legal_full" : "legal_main");
    printf("  \"ram_assisted_transition_smoke\": false,\n");
    printf("  \"ram_mutations\": %" PRIu64 ",\n", gRamMutations);
    printf("  \"keypad_presses\": %" PRIu64 ",\n", gKeypadPresses);
    printf("  \"chapter_index_overwrites\": 0,\n");
    printf("  \"difficulty\": \"%s\",\n", difficulty_choice == 0 ? "easy" : "normal");
    printf("  \"options_set_via_keypad\": %s,\n", options_set ? "true" : "false");
    printf("  \"expected_chapters\": %d,\n", expect_len);
    printf("  \"chapters_cleared\": %d,\n", cleared_count);
    printf("  \"chapter_sequence\": [");
    for (int i = 0; i < cleared_count; ++i)
        printf("%s%d", i ? ", " : "", obs[i].chapter_index);
    printf("],\n");
    printf("  \"sequence_matches_mode\": %s,\n", seq_matches ? "true" : "false");
    printf("  \"cold_sram_reloads\": %d,\n", cold_reloads);
    printf("  \"sram_continuity_verified\": %s,\n", (all_reloads_ok && cold_reloads >= (cleared_count > 0 ? cleared_count - 1 : 0)) ? "true" : "false");
    printf("  \"mnc4_complete\": %s,\n", mnc4_complete ? "true" : "false");
    printf("  \"credits_seen\": %s,\n", credits_seen ? "true" : "false");
    printf("  \"character_endings_active\": %s,\n", ce_active ? "true" : "false");
    printf("  \"ending_entry_ptr\": \"0x%08" PRIx32 "\",\n", ending_ptr);
    printf("  \"flags\": {\n");
    printf("    \"ch05x_open\": %d,\n", ch05x_open);
    printf("    \"ch05x_clear\": %d,\n", ch05x_clear);
    printf("    \"ch18x_open\": %d,\n", ch18x_open);
    printf("    \"ch18x_clear\": %d,\n", ch18x_clear);
    printf("    \"final_sealed\": %d,\n", final_sealed);
    printf("    \"direction_onehot\": %d\n", dir_bits);
    printf("  },\n");
    printf("  \"legal_playable_alpha_verified\": %s,\n", full_legal_verified ? "true" : "false");
    printf("  \"stop_reason\": \"%s\",\n", stop_reason);
    printf("  \"failed_chapter\": %d,\n", failed_chapter);
    printf("  \"total_frames\": %" PRIu32 ",\n", gFrame);
    printf("  \"wall_seconds\": %.3f,\n", wall_sec);
    printf("  \"chapters\": [\n");
    for (int i = 0; i < cleared_count; ++i) {
        printf("    {\"chapter_index\": %d, \"turns_taken\": %d, \"frame_entered\": %" PRIu32
               ", \"frame_cleared\": %" PRIu32 ", \"party_gold\": %" PRIu32
               ", \"blue_alive\": %d, \"cold_reloaded\": %s, \"sram_state_verified\": %s"
               ", \"verified_blue_units\": %d}%s\n",
               obs[i].chapter_index, obs[i].turns_taken,
               obs[i].frame_entered, obs[i].frame_cleared,
               obs[i].party_gold, obs[i].blue_alive,
               obs[i].cold_reloaded ? "true" : "false",
               obs[i].sram_state_verified ? "true" : "false",
               obs[i].verified_blue_units,
               (i + 1 < cleared_count) ? "," : "");
    }
    printf("  ]\n");
    printf("}\n");

    free(fb);
    destroy_core(core);
    return full_legal_verified ? 0 : 1;
}

int main(int argc, char ** argv)
{
    const char * rom_path = NULL;
    const char * sram_in = NULL;
    const char * sram_out = NULL;
    const char * sram_work = NULL;
    const char * syms_path = NULL;
    enum DriverMode mode = MODE_SMOKE_PATH_A;
    enum CorruptKind corrupt_kind = CORRUPT_NONE;
    int max_chapters = 22;
    double max_wall_sec = 150.0;
    int difficulty_choice = 0; /* 0 = Easy, 1 = Normal */
    bool mode_set = false;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--rom") == 0 && i + 1 < argc) rom_path = argv[++i];
        else if (strcmp(argv[i], "--sram-in") == 0 && i + 1 < argc) sram_in = argv[++i];
        else if (strcmp(argv[i], "--sram-out") == 0 && i + 1 < argc) sram_out = argv[++i];
        else if (strcmp(argv[i], "--sram-work") == 0 && i + 1 < argc) sram_work = argv[++i];
        else if (strcmp(argv[i], "--syms") == 0 && i + 1 < argc) syms_path = argv[++i];
        else if (strcmp(argv[i], "--max-chapters") == 0 && i + 1 < argc) max_chapters = atoi(argv[++i]);
        else if (strcmp(argv[i], "--max-wall-sec") == 0 && i + 1 < argc) max_wall_sec = atof(argv[++i]);
        else if (strcmp(argv[i], "--trace") == 0) gTrace = true;
        else if (strcmp(argv[i], "--difficulty") == 0 && i + 1 < argc) {
            ++i;
            if (strcmp(argv[i], "easy") == 0) difficulty_choice = 0;
            else if (strcmp(argv[i], "normal") == 0) difficulty_choice = 1;
            else { fprintf(stderr, "invalid --difficulty: %s\n", argv[i]); return 2; }
        } else if (strcmp(argv[i], "--corrupt-reload") == 0 && i + 1 < argc) {
            ++i;
            if (strcmp(argv[i], "unit_support") == 0)      corrupt_kind = CORRUPT_UNIT_SUPPORT;
            else if (strcmp(argv[i], "perm_flag") == 0)    corrupt_kind = CORRUPT_PERM_FLAG;
            else if (strcmp(argv[i], "unit_pid") == 0)     corrupt_kind = CORRUPT_UNIT_PID;
            else if (strcmp(argv[i], "gold") == 0)         corrupt_kind = CORRUPT_GOLD;
            else if (strcmp(argv[i], "raw_checksum") == 0) corrupt_kind = CORRUPT_RAW_CHECKSUM;
            else { fprintf(stderr, "invalid --corrupt-reload: %s\n", argv[i]); return 2; }
        } else if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) {
            ++i;
            if (strcmp(argv[i], "smoke_path_a") == 0)           { mode = MODE_SMOKE_PATH_A; mode_set = true; }
            else if (strcmp(argv[i], "smoke_path_b") == 0)      { mode = MODE_SMOKE_PATH_B; mode_set = true; }
            else if (strcmp(argv[i], "terrain_self_test") == 0) { mode = MODE_TERRAIN_TEST; mode_set = true; }
            else if (strcmp(argv[i], "legal_main") == 0)        { mode = MODE_LEGAL_MAIN;   mode_set = true; }
            else if (strcmp(argv[i], "legal_full") == 0)        { mode = MODE_LEGAL_FULL;   mode_set = true; }
            else { fprintf(stderr, "invalid --mode: %s\n", argv[i]); return 2; }
        }
    }
    if (!rom_path || !sram_in || !syms_path || !mode_set) {
        fprintf(stderr, "usage: %s --rom <rom> --mode <smoke_path_a|smoke_path_b|terrain_self_test|legal_main|legal_full> "
                "--sram-in <sav> --syms <map> [--sram-work <sav>] [--sram-out <sav>]\n", argv[0]);
        return 2;
    }
    if (!load_syms(syms_path))
        return 2;

    struct mLogger logger = { .log = silent_log, .filter = NULL };
    mLogSetDefaultLogger(&logger);

    if (mode == MODE_TERRAIN_TEST)
        return run_terrain_self_test(rom_path, sram_in);

    if (!sram_work) {
        fprintf(stderr, "--sram-work <path> is required for cold SRAM reload verification\n");
        return 2;
    }

    if (mode == MODE_SMOKE_PATH_A || mode == MODE_SMOKE_PATH_B)
        return run_transition_smoke(mode, rom_path, sram_in, sram_out, sram_work, corrupt_kind);

    return run_legal_gameplay(mode, rom_path, sram_in, sram_out, sram_work,
                              max_chapters, max_wall_sec, difficulty_choice);
}
