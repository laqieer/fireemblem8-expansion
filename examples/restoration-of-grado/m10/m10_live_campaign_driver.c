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
#define IA_MAGICDAMAGE           (1u << 6)
#define IA_UNUSABLE              (1u << 16)

#define ITEM_STAFF_HEAL          0x4Bu
#define ITEM_STAFF_MEND          0x4Cu
#define ITEM_STAFF_RECOVER       0x4Du
#define ITEM_STAFF_PHYSIC        0x4Eu
#define ITEM_CHESTKEY            0x69u
#define ITEM_LOCKPICK            0x6Bu
#define ITEM_VULNERARY           0x6Cu
#define ITEM_ELIXIR              0x6Du

#define PID_AMELIA               0x12u
#define PID_BOSS_CH00            0x68u
#define PID_BOSS_CH07            0x52u
#define PID_BOSS_CH12            0x57u
#define PID_BOSS_CHFINAL         0x6Cu
#define PID_CH11_WAGON           0x9Cu
#define PID_CH15_ENVOY           0xA5u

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
    uint32_t TerrainMoveCost_Ballista;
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
    uint32_t sGradoCh18DirMenuDef;
    uint32_t ProcScr_AtMenu;
    uint32_t ProcScr_Config_Field;
    uint32_t ProcScr_SaveMenu;
    uint32_t ProcScr_NewGameDifficultySelect;
    uint32_t gProcScr_SaveMenuPostChapter;
    uint32_t gProcScr_TargetSelection;
    uint32_t gProcScr_BKSEL;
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
        BIND_SYM(TerrainMoveCost_Ballista);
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
        BIND_SYM(sGradoCh18DirMenuDef);
        BIND_SYM(ProcScr_AtMenu);
        BIND_SYM(ProcScr_Config_Field);
        BIND_SYM(ProcScr_SaveMenu);
        BIND_SYM(ProcScr_NewGameDifficultySelect);
        BIND_SYM(gProcScr_SaveMenuPostChapter);
        BIND_SYM(gProcScr_TargetSelection);
        BIND_SYM(gProcScr_BKSEL);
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

static int get_unit_terrain_mov_cost(struct mCore * core, uint32_t unit, uint8_t terrain)
{
    if (terrain >= TERRAIN_COUNT)
        return -1;
    uint32_t tbl = get_unit_mov_cost_table(core, unit);
    if (!tbl)
        return -1;
    return (int)(int8_t)rd8(core, tbl + terrain);
}

/* Exact FE8 engine predicate matching src/bmunit.c:CanUnitCrossTerrain:
 * mov_cost > 0 && mov_cost < 255 (unsigned byte 1..127; 0xFF == -1 == impassable). */
static bool can_unit_cross_terrain(struct mCore * core, uint32_t unit, uint8_t terrain)
{
    if (terrain >= TERRAIN_COUNT)
        return false;
    uint32_t tbl = get_unit_mov_cost_table(core, unit);
    if (!tbl)
        return false;
    uint8_t raw = rd8(core, tbl + terrain);
    return (raw > 0u && raw < 0x80u);
}

/* ---------------- Map & Unit Read Helpers ---------------- */

static int read_perm_flag(struct mCore * core, int flag_num)
{
    int idx = flag_num - 101;
    uint8_t byte = rd8(core, gSym.gPermanentFlagBits + (uint32_t)(idx / 8));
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
            if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_SMOKE_PATH_B) {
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
            if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_SMOKE_PATH_B) {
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
            for (int w = 0; w < 240; ++w) {
                uint32_t ptr = rd32(core, p_ce + 0x30u);
                if (ptr >= 0x08000000u && ptr < 0x0A000000u) {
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
            if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_SMOKE_PATH_B) {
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
    uint32_t menu = find_unlocked_menu(core);
    if (!menu || rd32(core, menu + 0x30u) != expected_menu_def)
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
        *out_trigger = "Seize(17,6)+RenaisChoice";
        return clear_by_seize_smoke(core, amelia, 17, 6);
    case 8:
        *out_trigger = "DefeatBoss(BOSS-CH07-DELVIN)";
        return clear_by_live_boss_smoke(core, amelia, PID_BOSS_CH07);
    case 9:
        *out_trigger = "Seize(13,4)+SaltroadChoice";
        return clear_by_seize_smoke(core, amelia, 13, 4);
    case 10:
        *out_trigger = "DefeatAll";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 11:
        *out_trigger = "DefeatAll+TruthChoice";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 12: {
        *out_trigger = "WagonDelivery+Seize(18,6)+RationChoice";
        uint32_t wagon = find_unit_by_pid(core, gSym.gUnitArrayGreen, 20, PID_CH11_WAGON, true);
        if (!wagon || !relocate_unit_smoke(core, wagon, 17, 6, 0))
            return false;
        return clear_by_seize_smoke(core, amelia, 18, 6);
    }
    case 13:
        *out_trigger = "DefeatBoss(BOSS-NEWLYON)";
        return clear_by_live_boss_smoke(core, amelia, PID_BOSS_CH12);
    case 14:
        *out_trigger = "DefeatAll+WyvernChoice";
        return clear_by_live_defeat_all_smoke(core, amelia);
    case 15:
        *out_trigger = "Seize(16,2)+VillageChoice";
        return clear_by_seize_smoke(core, amelia, 16, 2);
    case 16: {
        *out_trigger = "EnvoyTemple+Seize(15,5)+DualChoice";
        uint32_t envoy = find_unit_by_pid(core, gSym.gUnitArrayGreen, 20, PID_CH15_ENVOY, true);
        if (!envoy || !relocate_unit_smoke(core, envoy, 14, 5, 0))
            return false;
        return clear_by_seize_smoke(core, amelia, 15, 5);
    }
    case 17:
        *out_trigger = "AREA_WestEscape(1,6)";
        buff_amelia_smoke(core, amelia, false);
        return execute_unit_action_smoke(core, amelia, 1, 6, def_wait, false, 0);
    case 18:
        if (mode == MODE_SMOKE_PATH_A) {
            *out_trigger = "Village(10,2)+DefeatAll->CH-18X";
            buff_amelia_smoke(core, amelia, false);
            if (!execute_unit_action_smoke(core, amelia, 10, 2, def_visit, false, 0))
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
        static const int kMems[5][2] = { { 9, 2 }, { 4, 3 }, { 13, 3 }, { 4, 9 }, { 13, 9 } };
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

struct WeaponInfo {
    bool has_weapon;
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
    bool has_chest_key;
};

static void read_unit_weapons(struct mCore * core, uint32_t unit, struct WeaponInfo * out)
{
    memset(out, 0, sizeof(*out));
    out->slot = -1;
    out->staff_slot = -1;
    out->heal_item_slot = -1;

    uint32_t pchar = rd32(core, unit);
    uint32_t pclass = rd32(core, unit + 4u);
    uint32_t cattr = (pchar ? rd32(core, pchar + 0x28u) : 0u)
                   | (pclass ? rd32(core, pclass + 0x28u) : 0u);

    for (int s = 0; s < 5; ++s) {
        uint16_t item = rd16(core, unit + 0x1Eu + (uint32_t)s * 2u);
        uint8_t id = (uint8_t)(item & 0xFFu);
        if (id == 0)
            continue;
        uint32_t idata = gSym.gItemData + (uint32_t)id * ITEM_DATA_STRIDE;
        uint8_t wtype = rd8(core, idata + 0x07u);
        uint32_t attr = rd32(core, idata + 0x08u);
        uint8_t might = rd8(core, idata + 0x15u);
        uint8_t enc_r = rd8(core, idata + 0x19u);
        uint8_t wreq = rd8(core, idata + 0x1Cu);
        int min_r = (enc_r >> 4) & 0xFu;
        int max_r = enc_r & 0xFu;
        if (max_r == 0)
            max_r = 1;

        if (id == ITEM_VULNERARY || id == ITEM_ELIXIR) {
            if (!out->has_heal_item) {
                out->has_heal_item = true;
                out->heal_item_slot = s;
            }
        }
        if (id == ITEM_CHESTKEY || (id == ITEM_LOCKPICK && (cattr & (1u << 3)))) {
            out->has_chest_key = true;
        }
        if ((attr & IA_STAFF) && wtype < 8 && rd8(core, unit + 0x28u + wtype) >= wreq) {
            if (id == ITEM_STAFF_HEAL || id == ITEM_STAFF_MEND
                || id == ITEM_STAFF_RECOVER || id == ITEM_STAFF_PHYSIC) {
                if (!out->has_heal_staff) {
                    out->has_heal_staff = true;
                    out->staff_slot = s;
                    out->staff_max_r = (id == ITEM_STAFF_PHYSIC) ? 5 : 1;
                }
            }
        }
        if ((attr & IA_WEAPON) && !(attr & IA_UNUSABLE) && wtype < 8
            && rd8(core, unit + 0x28u + wtype) >= wreq) {
            if (!out->has_weapon) {
                out->has_weapon = true;
                out->slot = s;
                out->min_r = min_r;
                out->max_r = max_r;
                out->might = might;
                out->is_magic = ((attr & (IA_MAGIC | IA_MAGICDAMAGE)) != 0);
            }
        }
    }
}

struct EnemyThreat {
    int count;
    int x[50], y[50];
    int atk[50];
    int spd[50];
    uint8_t is_magic[50];
    uint8_t stationary[50];
    uint8_t hit[50][MAX_MAP_DIM][MAX_MAP_DIM];
    uint8_t hit_strict[50][MAX_MAP_DIM][MAX_MAP_DIM]; /* respects ai2==3 stationary */
};

static struct EnemyThreat gThreat;
static uint8_t gVisitedTile[MAX_MAP_DIM][MAX_MAP_DIM];

static void compute_enemy_danger_map(struct mCore * core, int w, int h, struct EnemyThreat * dm)
{
    dm->count = 0;
    static const int dx4[4] = { 1, -1, 0, 0 };
    static const int dy4[4] = { 0, 0, 1, -1 };

    for (int i = 0; i < 50 && dm->count < 50; ++i) {
        uint32_t e = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
        if (!rd32(core, e) || (rd32(core, e + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN)))
            continue;
        struct WeaponInfo wi;
        read_unit_weapons(core, e, &wi);
        if (!wi.has_weapon)
            continue;

        int ex = (int)(int8_t)rd8(core, e + 0x10u);
        int ey = (int)(int8_t)rd8(core, e + 0x11u);
        if (ex < 0 || ey < 0 || ex >= w || ey >= h)
            continue;
        uint32_t pclass = rd32(core, e + 4u);
        int mov = (pclass ? (int)(int8_t)rd8(core, pclass + 0x12u) : 5) + (int)(int8_t)rd8(core, e + 0x1Du);
        if (mov < 0) mov = 0;
        if (mov > 10) mov = 10;
        bool is_stat = (rd8(core, e + 0x44u) == 3u);

        int idx = dm->count++;
        dm->x[idx] = ex;
        dm->y[idx] = ey;
        dm->atk[idx] = (int)rd8(core, e + 0x14u) + wi.might;
        dm->spd[idx] = (int)rd8(core, e + 0x16u);
        dm->is_magic[idx] = wi.is_magic ? 1 : 0;
        dm->stationary[idx] = is_stat ? 1 : 0;
        for (int yy = 0; yy < h; ++yy) {
            memset(dm->hit[idx][yy], 0, (size_t)w);
            memset(dm->hit_strict[idx][yy], 0, (size_t)w);
        }

        /* Stationary attack range from (ex, ey) */
        for (int ry = ey - wi.max_r; ry <= ey + wi.max_r; ++ry) {
            if (ry < 0 || ry >= h) continue;
            for (int rx = ex - wi.max_r; rx <= ex + wi.max_r; ++rx) {
                if (rx < 0 || rx >= w) continue;
                int md = abs(rx - ex) + abs(ry - ey);
                if (md >= wi.min_r && md <= wi.max_r)
                    dm->hit_strict[idx][ry][rx] = 1;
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
            for (int ry = cy - wi.max_r; ry <= cy + wi.max_r; ++ry) {
                if (ry < 0 || ry >= h) continue;
                for (int rx = cx - wi.max_r; rx <= cx + wi.max_r; ++rx) {
                    if (rx < 0 || rx >= w) continue;
                    int md = abs(rx - cx) + abs(ry - cy);
                    if (md >= wi.min_r && md <= wi.max_r) {
                        dm->hit[idx][ry][rx] = 1;
                        if (!is_stat)
                            dm->hit_strict[idx][ry][rx] = 1;
                    }
                }
            }
            if (cd >= mov)
                continue;
            for (int dir = 0; dir < 4; ++dir) {
                int nx = cx + dx4[dir], ny = cy + dy4[dir];
                if (nx < 0 || ny < 0 || nx >= w || ny >= h)
                    continue;
                uint8_t occ = bm_map_unit_get(core, nx, ny);
                if (occ != 0 && occ < 0x80u)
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

static int estimate_enemy_phase_dmg(const struct EnemyThreat * dm, struct mCore * core,
                                    uint32_t unit, int x, int y, bool use_conservative, int * out_cnt)
{
    int udef = (int)rd8(core, unit + 0x17u);
    int ures = (int)rd8(core, unit + 0x18u);
    int uspd = (int)rd8(core, unit + 0x16u);
    uint8_t terr = bm_map_terrain_get(core, x, y);
    if (terr == 0x0Au || terr == 0x1Fu) udef += 2;
    else if (terr == 0x0Cu || terr == 0x1Du) udef += 1;

    int total = 0;
    int cnt = 0;
    for (int i = 0; i < dm->count; ++i) {
        if (use_conservative ? !dm->hit[i][y][x] : !dm->hit_strict[i][y][x])
            continue;
        ++cnt;
        int per_hit = dm->atk[i] + 2 - (dm->is_magic[i] ? ures : udef);
        if (per_hit < 0) per_hit = 0;
        int hits = (dm->spd[i] >= uspd + 4) ? 2 : 1;
        total += per_hit * hits;
    }
    if (out_cnt)
        *out_cnt = cnt;
    return total;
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
    case 7:  obj->kind = 2; obj->tx = 17; obj->ty = 6; break;
    case 8:  obj->kind = 0; obj->boss_pid = PID_BOSS_CH07; break;
    case 9:  obj->kind = 2; obj->tx = 13; obj->ty = 4; break;
    case 10: obj->kind = 4; break; /* Survive Turn 8 or Rout */
    case 11: obj->kind = 4; break; /* Survive Turn 10 or Rout */
    case 12: obj->kind = 2; obj->tx = 18; obj->ty = 6; break;
    case 13: obj->kind = 0; obj->boss_pid = PID_BOSS_CH12; break;
    case 14: obj->kind = 1; break;
    case 15: obj->kind = 2; obj->tx = 16; obj->ty = 2; break;
    case 16: obj->kind = 4; obj->tx = 15; obj->ty = 5; break; /* Survive Turn 9 or Seize */
    case 17: obj->kind = 3; obj->tx = 1;  obj->ty = 6; break;
    case 18: obj->kind = 1; break;
    case 19: obj->kind = 4; break; /* Survive Turn 10 or Rout */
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
    ACT_WAIT   = 0,
    ACT_SEIZE  = 1,
    ACT_ATTACK = 2,
    ACT_STAFF  = 3,
    ACT_ITEM   = 4,
    ACT_VISIT  = 5,
    ACT_CHEST  = 6,
    ACT_RESCUE = 7,
};

static bool legal_select_target_uid(struct mCore * core, uint8_t target_uid)
{
    uint32_t start = gFrame;
    uint32_t ts = 0;
    while (gFrame - start < 120) {
        ts = find_proc(core, gSym.gProcScr_TargetSelection);
        if (ts)
            break;
        /* If Weapon/Staff submenu is open, press A to accept slot 0. */
        uint32_t m = find_unlocked_menu(core);
        if (m && rd32(core, m + 0x30u) != gSym.gUnitActionMenuDef) {
            tap_key(core, KEY_A, 2, 6);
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
            /* Confirm Battle Forecast (BKSEL) if open. */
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
    /* Fallback: confirm current target rather than hanging. */
    tap_key(core, KEY_A, 2, 6);
    step_frames(core, 0, 6);
    if (find_proc(core, gSym.gProcScr_BKSEL) || find_proc(core, gSym.gProcScr_TargetSelection))
        tap_key(core, KEY_A, 2, 6);
    return true;
}

static bool legal_act_one_unit(struct mCore * core, uint32_t unit, int ch_idx,
                               const struct ChapterObjective * obj,
                               const struct EnemyThreat * dm)
{
    uint32_t st = rd32(core, unit + 0x0Cu);
    if (!rd32(core, unit) || (st & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_UNSELECTABLE | US_HAS_MOVED | US_BIT16 | US_RESCUED)))
        return false;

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
    int my_hp = (int)rd8(core, unit + 0x13u);
    int my_max_hp = (int)rd8(core, unit + 0x12u);
    int my_pow = (int)rd8(core, unit + 0x14u);
    int my_spd = (int)rd8(core, unit + 0x16u);
    int my_def = (int)rd8(core, unit + 0x17u);
    int my_res = (int)rd8(core, unit + 0x18u);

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

    /* Choose BFS goal for this unit. */
    int gx = obj->tx, gy = obj->ty;
    uint32_t escort_npc = 0;
    bool already_carrying_escort = false;
    bool carrying_amelia = false;
    uint32_t rescue_amelia_target = 0;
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
            gx = (ch_idx == 12) ? 17 : 14;
            gy = (ch_idx == 12) ? 6  : 5;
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
    /* On DefeatBoss / Rout / Survive chapters (not Seize/Escape), a strong mounted tank
     * may legally Rescue squishy Lv1 Amelia to keep her safe from flyers/reinforcements! */
    if (!is_amelia && !escort_npc && !already_carrying_escort
        && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4)) {
        uint32_t amelia_u = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
        if (amelia_u && (int)rd8(core, amelia_u + 0x12u) < 30) {
            uint32_t ast = rd32(core, amelia_u + 0x0Cu);
            if ((ast & US_RESCUED) && rd8(core, amelia_u + 0x1Bu) == rd8(core, unit + 0x0Bu)) {
                carrying_amelia = true;
            } else if (!(ast & (US_RESCUED | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16))
                       && !(st & US_RESCUING) && my_pid != 0x1Du && my_max_hp >= 30 && my_def >= 10) {
                uint32_t pclass = rd32(core, unit + 4u);
                uint32_t cattr = pclass ? rd32(core, pclass + 0x28u) : 0u;
                /* Bulky non-Duessel mounted/flying bodyguard (Cormag / Tana) rescues squishy Amelia,
                 * keeping Duessel at full combat speed and L'Arachel healing safely! */
                if ((cattr & 0x01u) && (ch_idx >= 18)) {
                    rescue_amelia_target = amelia_u;
                }
            }
        }
    }

    if (!already_carrying_escort && !escort_npc && (obj->kind == 1 || (obj->kind == 2 && !is_amelia) || obj->kind == 4)) {
        /* Find nearest living enemy (for non-seizers / rout / defend-counter). */
        int best_ed = 9999;
        for (int i = 0; i < 50; ++i) {
            uint32_t e = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
            if (!rd32(core, e) || (rd32(core, e + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN)))
                continue;
            int ex = (int)(int8_t)rd8(core, e + 0x10u);
            int ey = (int)(int8_t)rd8(core, e + 0x11u);
            int d = abs(ex - ux) + abs(ey - uy);
            if (obj->kind == 2 && obj->tx >= 0) {
                /* On Seize chapters, frontliners prioritize enemies near the Seize gate. */
                d = abs(ex - obj->tx) + abs(ey - obj->ty);
            }
            if (d < best_ed) {
                best_ed = d;
                gx = ex;
                gy = ey;
            }
        }
        /* Healers follow Amelia or the most hurt ally! */
        if (wi.has_heal_staff && !wi.has_weapon) {
            uint32_t amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
            if (amelia) {
                gx = (int)(int8_t)rd8(core, amelia + 0x10u);
                gy = (int)(int8_t)rd8(core, amelia + 0x11u);
            }
            int worst_miss = 0;
            for (int i = 0; i < 62; ++i) {
                uint32_t a = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
                if (!rd32(core, a) || a == unit || (rd32(core, a + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16)))
                    continue;
                int miss = (int)rd8(core, a + 0x12u) - (int)rd8(core, a + 0x13u);
                if (miss > worst_miss) {
                    worst_miss = miss;
                    gx = (int)(int8_t)rd8(core, a + 0x10u);
                    gy = (int)(int8_t)rd8(core, a + 0x11u);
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

    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (bm_map_movement_get(core, x, y) >= 120u)
                continue;
            if (!(x == ux && y == uy) && bm_map_unit_get(core, x, y) != 0)
                continue;

            int ep_cnt = 0;
            bool use_cons = (is_amelia || carrying_amelia) && (obj->kind == 0 || obj->kind == 1 || obj->kind == 4);
            int ep_dmg = estimate_enemy_phase_dmg(dm, core, unit, x, y, use_cons, &ep_cnt);
            if (carrying_amelia) {
                /* Rescuing halves carrier's SPD -> conservatively double enemy threat! */
                ep_dmg *= 2;
            }
            uint8_t terr = bm_map_terrain_get(core, x, y);
            int terr_bonus = 0;
            if (terr == 0x0Au || terr == 0x1Fu) terr_bonus = 450;
            else if (terr == 0x0Cu || terr == 0x1Du) terr_bonus = 250;

            /* 1. Immediate Seize win! */
            if (obj->kind == 2 && is_amelia && x == obj->tx && y == obj->ty) {
                int sc = 10000000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_SEIZE; best_target_uid = 0;
                }
            }

            /* 2. CH-04 / CH-16 Escape tile! */
            if (obj->kind == 3) {
                bool on_escape = false;
                if (ch_idx == 4 && x == 0 && y >= 3 && y <= 5) on_escape = true;
                if (ch_idx == 17 && is_amelia && x == 1 && y >= 4 && y <= 8) on_escape = true;
                if (on_escape) {
                    int sc = (ch_idx == 4 && is_amelia && count_alive_blue(core) > 1) ? 400000 : 9000000;
                    if (sc > best_score) {
                        best_score = sc; best_x = x; best_y = y;
                        best_act = ACT_WAIT; best_target_uid = 0;
                    }
                }
            }

            /* 2b. CH-11 Wagon / CH-15 Envoy legal Rescue-carry escort! */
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

            /* 3. Opportunistic Village visit (only once per tile per chapter, never suicidal!). */
            if (terr == 0x03u && !gVisitedTile[y][x]
                && ep_dmg < my_hp - 8
                && !(is_amelia && (ep_cnt > 0 || ep_dmg >= my_hp - 6))) {
                int sc = 180000 - ep_dmg * 800;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_VISIT; best_target_uid = 0;
                }
            }

            /* 4. Healing Staff on wounded ally! */
            if (wi.has_heal_staff) {
                for (int i = 0; i < 62; ++i) {
                    uint32_t a = gSym.gUnitArrayBlue + (uint32_t)i * UNIT_STRIDE;
                    if (!rd32(core, a) || a == unit || (rd32(core, a + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN | US_BIT16)))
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
                        bool ally_low = (ahp * 100 <= amax * 65);
                        int sc = (ally_low ? 140000 : 60000) + miss * (ally_is_amelia ? 5000 : 2200) + terr_bonus - ep_dmg * 3000 - ep_cnt * 12000;
                        if (ep_dmg >= my_hp - 4) sc -= 200000;
                        if (sc > best_score) {
                            best_score = sc; best_x = x; best_y = y;
                            best_act = ACT_STAFF; best_target_uid = rd8(core, a + 0x0Bu);
                        }
                    }
                }
            }

            /* 5. Vulnerary / Elixir self-heal when wounded! */
            if (wi.has_heal_item && my_hp <= (my_max_hp * (is_amelia ? 75 : 58)) / 100) {
                int sc = 145000 + (my_max_hp - my_hp) * 2000 + terr_bonus - ep_dmg * 3000 - (is_amelia ? ep_cnt * 150000 : 0);
                if (is_amelia && ep_dmg >= my_hp + 4) sc -= 500000;
                if (sc > best_score) {
                    best_score = sc; best_x = x; best_y = y;
                    best_act = ACT_ITEM; best_target_uid = 0;
                }
            }

            /* 6. Attack reachable enemy! */
            if (wi.has_weapon) {
                for (int i = 0; i < 50; ++i) {
                    uint32_t e = gSym.gUnitArrayRed + (uint32_t)i * UNIT_STRIDE;
                    if (!rd32(core, e) || (rd32(core, e + 0x0Cu) & (US_DEAD | US_NOT_DEPLOYED | US_HIDDEN)))
                        continue;
                    int ex = (int)(int8_t)rd8(core, e + 0x10u);
                    int ey = (int)(int8_t)rd8(core, e + 0x11u);
                    int d = abs(ex - x) + abs(ey - y);
                    if (d < wi.min_r || d > wi.max_r)
                        continue;

                    int ehp = (int)rd8(core, e + 0x13u);
                    int edef = (int)rd8(core, e + 0x17u);
                    int eres = (int)rd8(core, e + 0x18u);
                    int espd = (int)rd8(core, e + 0x16u);
                    int hit_dmg = my_pow + wi.might - (wi.is_magic ? eres : edef);
                    if (hit_dmg < 0) hit_dmg = 0;
                    int hits = (my_spd >= espd + 4) ? 2 : 1;
                    int total_dmg = hit_dmg * hits;
                    bool ohko = (hit_dmg >= ehp);
                    bool orko = (total_dmg >= ehp);
                    bool is_boss = (obj->kind == 0 && rd8(core, rd32(core, e) + 4u) == obj->boss_pid);
                    bool on_seize_gate = (obj->kind == 2 && ex == obj->tx && ey == obj->ty);

                    int counter = 0;
                    if (!ohko) {
                        struct WeaponInfo ewi;
                        read_unit_weapons(core, e, &ewi);
                        if (ewi.has_weapon && d >= ewi.min_r && d <= ewi.max_r) {
                            int ehit = (int)rd8(core, e + 0x14u) + ewi.might + 2 - (ewi.is_magic ? my_res : my_def);
                            if (ehit < 0) ehit = 0;
                            int ehits = (espd >= my_spd + 4) ? 2 : 1;
                            counter = ehit * ehits;
                        }
                    }

                    /* Exact remaining enemy-phase threat excluding e if we kill e! */
                    int rem_ep = ep_dmg;
                    int rem_cnt = ep_cnt;
                    if (orko) {
                        for (int ti = 0; ti < dm->count; ++ti) {
                            if (dm->x[ti] == ex && dm->y[ti] == ey && dm->hit[ti][y][x]) {
                                int p = dm->atk[ti] + 2 - (dm->is_magic[ti] ? my_res : my_def);
                                if (p < 0) p = 0;
                                int hh = (dm->spd[ti] >= my_spd + 4) ? 2 : 1;
                                rem_ep -= p * hh;
                                if (rem_ep < 0) rem_ep = 0;
                                --rem_cnt;
                                break;
                            }
                        }
                    }
                    int risk = counter + rem_ep;

                    /* HARD SURVIVAL RULE FOR AMELIA: zero tolerance for lethal or multi-enemy exposure! */
                    if (is_amelia && !(is_boss && ohko)) {
                        if (risk >= my_hp - 6 || (my_max_hp < 32 && (rem_cnt > 0 || counter >= my_hp / 2)))
                            continue;
                    }
                    if (carrying_amelia && risk >= my_hp - 8)
                        continue;

                    int sc = 20000 + total_dmg * 600 + terr_bonus - counter * 1200 - rem_ep * 600;
                    if (is_boss && orko)      sc += 600000;
                    else if (is_boss)         sc += 55000;
                    else if (on_seize_gate)   sc += 300000;
                    else if (orko)            sc += 95000;
                    if (counter == 0)         sc += 15000;
                    if (risk >= my_hp - 3 && !(is_boss && orko))
                        sc -= 250000;

                    if (sc > best_score) {
                        best_score = sc; best_x = x; best_y = y;
                        best_act = ACT_ATTACK; best_target_uid = rd8(core, e + 0x0Bu);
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
                int edge_bonus = carrying_amelia ? (abs(x - w / 2) * 900 + y * 200) : 0;
                int ed_term = carrying_amelia ? (min_edist * 1500 + edge_bonus) : (((min_edist > 10) ? 10 : min_edist) * 350);
                sc = 15000 + terr_bonus * 2 - ep_cnt * 400000 - ep_dmg * 25000 + ed_term;
            } else if (obj->kind == 4) {
                sc = terr_bonus * 4 - ep_dmg * 600 - gdist * 60;
                if (ep_dmg >= my_hp - 4) sc -= 300000;
            } else {
                sc = 10000 - gdist * 700 + terr_bonus - ep_dmg * (is_amelia ? 8000 : 300);
                if (is_amelia) {
                    if (ep_dmg >= my_hp - 6 || (my_max_hp < 32 && ep_cnt > 0))
                        sc -= 600000;
                } else if (wi.has_heal_staff && !wi.has_weapon) {
                    if (ep_cnt > 0 || ep_dmg >= my_hp - 6) sc -= 400000;
                } else if (ep_dmg >= my_hp - 2) {
                    sc -= 180000;
                }
            }
            /* NEVER let a non-Amelia ally camp on Amelia's Seize tile and block victory! */
            if (obj->kind == 2 && !is_amelia && x == obj->tx && y == obj->ty)
                sc -= 1000000;
            if (sc > best_score) {
                best_score = sc; best_x = x; best_y = y;
                best_act = ACT_WAIT; best_target_uid = 0;
            }
        }
    }

    /* Execute chosen move via 100% legal D-PAD + A! */
    if (gTrace && carrying_amelia) {
        int ec = 0;
        int ed = estimate_enemy_phase_dmg(dm, core, unit, best_x, best_y, true, &ec);
        fprintf(stderr, "  CARRY best=(%d,%d) sc=%d ec=%d ed=%d map=%dx%d mov_at_2_13=%u mov_at_16_13=%u\n",
                best_x, best_y, best_score, ec, ed, w, h,
                (unsigned)bm_map_movement_get(core, 2, 13),
                (unsigned)bm_map_movement_get(core, 16, 13));
    }
    if (gTrace) {
        fprintf(stderr, "[TRACE ch=%d t=%u f=%" PRIu32 "] pid=0x%02x (%d,%d)->(%d,%d) act=%d tgt=%u hp=%d/%d carry=%d\n",
                ch_idx, (unsigned)rd16(core, gSym.gPlaySt + 0x10u), gFrame,
                my_pid, ux, uy, best_x, best_y, (int)best_act, (unsigned)best_target_uid, my_hp, my_max_hp,
                carrying_amelia ? 1 : 0);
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
        if (gTrace) {
            fprintf(stderr, "  menu timeout! cur=(%d,%d) mov=%u menu=0x%08" PRIx32 " def=0x%08" PRIx32 "\n",
                    (int)(int16_t)rd16(core, gSym.gBmSt + 0x14u),
                    (int)(int16_t)rd16(core, gSym.gBmSt + 0x16u),
                    (unsigned)bm_map_movement_get(core, best_x, best_y),
                    menu, menu ? rd32(core, menu + 0x30u) : 0u);
            dump_active_procs(core);
        }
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
        ok = select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x5Du);
        break;
    case ACT_ATTACK:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x4Fu))
            ok = legal_select_target_uid(core, best_target_uid);
        break;
    case ACT_RESCUE:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x63u))
            ok = legal_select_target_uid(core, best_target_uid);
        break;
    case ACT_STAFF:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x51u))
            ok = legal_select_target_uid(core, best_target_uid);
        break;
    case ACT_ITEM:
        if (select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x67u)) {
            step_frames(core, 0, 8);
            uint32_t im = find_unlocked_menu(core);
            if (im) {
                for (int k = 0; k < wi.heal_item_slot && k < 5; ++k)
                    tap_key(core, KEY_DOWN, 1, 4);
                tap_key(core, KEY_A, 2, 8); /* select item */
                tap_key(core, KEY_A, 2, 8); /* Use */
                ok = true;
            }
        }
        break;
    case ACT_WAIT:
    default:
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
    (void)mode;
    memset(gVisitedTile, 0, sizeof(gVisitedTile));
    int start_turn = (int)rd16(core, gSym.gPlaySt + 0x10u);
    int last_turn = start_turn;
    int skipped_turn = -1;
    uint64_t skipped_slots = 0;
    int max_turns = 28;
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
                    /* Wait for "Discard this item? [No]" text to finish, then LEFT (Yes) + A! */
                    step_frames(core, 0, 20);
                    tap_key(core, KEY_LEFT, 2, 6);
                    tap_key(core, KEY_A, 2, 10);
                }
                continue;
            }
            uint32_t p_menu = find_unlocked_menu(core);
            if (p_menu) {
                uint32_t def = rd32(core, p_menu + 0x30u);
                if (def == gSym.gUnitActionMenuDef) {
                    if (!select_menu_item_by_override_id(core, gSym.gUnitActionMenuDef, 0x6Bu))
                        tap_key(core, KEY_B, 2, 5);
                } else if (def != gSym.gMapMenuDef) {
                    /* On 6-slot overflow Convoy/Discard menu, select row 5 (overflow item) so we keep equipped weapon! */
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
                /* Mounted unit in Canto: move to safest reachable tile (minimizing enemy threat
                 * and maximizing distance from enemies) before confirming Wait! */
                int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
                int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
                int cx = (int)(int16_t)rd16(core, gSym.gBmSt + 0x14u);
                int cy = (int)(int16_t)rd16(core, gSym.gBmSt + 0x16u);
                int best_cx = cx, best_cy = cy;
                int best_cs = -2000000000;
                compute_enemy_danger_map(core, w, h, &gThreat);
                uint32_t amelia_u = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
                bool canto_has_amelia = (amelia_u && (rd32(core, amelia_u + 0x0Cu) & US_RESCUED));
                if (canto_has_amelia) {
                    for (int yy = 0; yy < h; ++yy) {
                        for (int xx = 0; xx < w; ++xx) {
                            if (bm_map_movement_get(core, xx, yy) >= 120u) continue;
                            if (!(xx == cx && yy == cy) && bm_map_unit_get(core, xx, yy) != 0) continue;
                            int ec = 0;
                            for (int ti = 0; ti < gThreat.count; ++ti)
                                if (gThreat.hit[ti][yy][xx]) ++ec;
                            int md = 999;
                            for (int ti = 0; ti < gThreat.count; ++ti) {
                                int dd = abs(gThreat.x[ti] - xx) + abs(gThreat.y[ti] - yy);
                                if (dd < md) md = dd;
                            }
                            if (md == 999) md = 0;
                            int sc = md * 800 - ec * 500000 + abs(xx - w / 2) * 3500 + yy * 500;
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

        uint32_t amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
        bool amelia_hurt = amelia && ((int)rd8(core, amelia + 0x13u) * 100 < (int)rd8(core, amelia + 0x12u) * 75);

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
            /* Skip sleeping (2), berserked (4), or petrified (11/13) units! */
            uint8_t status_idx = rd8(core, u + 0x30u) & 0x0Fu;
            if (status_idx == 2u || status_idx == 4u || status_idx == 11u || status_idx == 13u)
                continue;
            uint8_t pid = rd8(core, rd32(core, u) + 4u);
            struct WeaponInfo wi;
            read_unit_weapons(core, u, &wi);
            int p = (int)rd8(core, u + 0x17u) * 4 + (int)rd8(core, u + 0x13u);
            if (pid == PID_AMELIA)
                p = (obj.kind == 2 && abs((int)(int8_t)rd8(core, u + 0x10u) - obj.tx) + abs((int)(int8_t)rd8(core, u + 0x11u) - obj.ty) <= 6) ? 900 : -100;
            else if (ch_idx >= 18 && (st & US_RESCUING))
                p = -200; /* Amelia carrier acts AFTER combat units clear threats! */
            else if (ch_idx >= 18 && pid != 0x1Du && !wi.has_weapon && (int)rd8(core, u + 0x12u) >= 30 && (int)rd8(core, u + 0x17u) >= 10)
                p = 1200; /* Bulky flying/mounted bodyguard rescues squishy Amelia first on Turn 1! */
            else if (wi.has_heal_staff && !wi.has_weapon)
                p = amelia_hurt ? 1000 : -50;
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
        for (int i = 1; i < n_ready; ++i)
            if (prio[i] > prio[best_idx])
                best_idx = i;

        if (!legal_act_one_unit(core, order[best_idx], ch_idx, &obj, &gThreat))
            skipped_slots |= (1ULL << slot_ids[best_idx]);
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
    };
    const int n_checks = (int)(sizeof(kChecks) / sizeof(kChecks[0]));

    uint32_t pclass = rd32(core, amelia + 4u);
    uint32_t mov_tbl = get_unit_mov_cost_table(core, amelia);
    bool all_ok = true;

    printf("{\n");
    printf("  \"mode\": \"terrain_self_test\",\n");
    printf("  \"unit_pid\": %u,\n", (unsigned)rd8(core, rd32(core, amelia) + 4u));
    printf("  \"class_id\": %u,\n", pclass ? (unsigned)rd8(core, pclass + 4u) : 0u);
    printf("  \"mov_cost_table_addr\": \"0x%08" PRIx32 "\",\n", mov_tbl);
    printf("  \"ram_mutations\": %" PRIu64 ",\n", gRamMutations);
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

    for (int step = 0; step < max_chapters && step < MAX_CHAIN_CHAPTERS; ++step) {
        if (!drive_to_player_phase_idle(core, mode, 12000, difficulty_choice, step == 0 ? &did_diff : NULL)) {
            stop_reason = "failed_entering_player_phase";
            failed_chapter = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
            break;
        }

        if (step == 0 && !options_set) {
            options_set = legal_configure_options_via_keypad(core);
        }

        int actual_ch = (int)(int8_t)rd8(core, gSym.gPlaySt + 0x0Eu);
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
                tap_key(core, KEY_A, 2, 10);
                continue;
            }
            tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 6);
        }
        if (!saw_post_save || next_ch < 0 || next_ch == actual_ch) {
            stop_reason = "post_chapter_save_timeout";
            failed_chapter = actual_ch;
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

    if (sram_out && core) {
        uint8_t final_sram[GBA_SRAM_SIZE];
        extract_sram_bytes(core, final_sram);
        write_file_bytes(sram_out, final_sram, GBA_SRAM_SIZE);
    }

    clock_gettime(CLOCK_MONOTONIC, &t1);
    double wall_sec = (double)(t1.tv_sec - t0.tv_sec)
                    + (double)(t1.tv_nsec - t0.tv_nsec) * 1e-9;

    bool full_legal_verified = (gRamMutations == 0 && all_reloads_ok
                                && cleared_count >= 20
                                && mnc4_complete && credits_seen && ce_active
                                && cold_reloads == cleared_count - 1);

    printf("{\n");
    printf("  \"run_kind\": \"legal_gameplay_campaign\",\n");
    printf("  \"mode\": \"%s\",\n", (mode == MODE_LEGAL_FULL) ? "legal_full" : "legal_main");
    printf("  \"ram_assisted_transition_smoke\": false,\n");
    printf("  \"ram_mutations\": %" PRIu64 ",\n", gRamMutations);
    printf("  \"keypad_presses\": %" PRIu64 ",\n", gKeypadPresses);
    printf("  \"chapter_index_overwrites\": 0,\n");
    printf("  \"difficulty\": \"%s\",\n", difficulty_choice == 0 ? "easy" : "normal");
    printf("  \"options_set_via_keypad\": %s,\n", options_set ? "true" : "false");
    printf("  \"chapters_cleared\": %d,\n", cleared_count);
    printf("  \"chapter_sequence\": [");
    for (int i = 0; i < cleared_count; ++i)
        printf("%s%d", i ? ", " : "", obs[i].chapter_index);
    printf("],\n");
    printf("  \"cold_sram_reloads\": %d,\n", cold_reloads);
    printf("  \"sram_continuity_verified\": %s,\n", (all_reloads_ok && cold_reloads >= (cleared_count > 0 ? cleared_count - 1 : 0)) ? "true" : "false");
    printf("  \"mnc4_complete\": %s,\n", mnc4_complete ? "true" : "false");
    printf("  \"credits_seen\": %s,\n", credits_seen ? "true" : "false");
    printf("  \"character_endings_active\": %s,\n", ce_active ? "true" : "false");
    printf("  \"ending_entry_ptr\": \"0x%08" PRIx32 "\",\n", ending_ptr);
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
    return (gRamMutations == 0 && all_reloads_ok) ? 0 : 1;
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
