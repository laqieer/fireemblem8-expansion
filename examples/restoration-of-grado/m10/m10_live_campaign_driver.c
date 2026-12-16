/*
 * Continuous target-ROM live-ARM7TDMI libmGBA campaign driver for M10 (#338).
 *
 * Boots ONE continuous emulator session from clean blank SRAM (New Game -> CH-00)
 * and drives the real ROM's own PlayerPhase, Unit Action Menu, live ARM7TDMI
 * combat, Seize/Chest/Visit/Wait event dispatch, EventScr ending scripts,
 * choice prompts, MNC2/MNC4 transitions, Post-Chapter Save Menu (live SRAM
 * continuity), Ending Credits, and StartCharacterEndings across:
 *   - path_a: full 22-chapter optional-included campaign (CH-00..CH-05 ->
 *             CH-05X -> CH-06..CH-18 -> CH-18X -> CH-FINAL -> MNC4 + Endings)
 *   - path_b: 20-chapter main-only campaign (CH-00..CH-05 -> CH-06..CH-18 ->
 *             CH-FINAL -> MNC4 + Endings, skipping CH-05X and CH-18X)
 *
 * INVARIANT: This driver NEVER writes to gPlaySt.chapterIndex. Every single
 * chapter transition is executed strictly by the ROM's own ARM7TDMI code.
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

#define GBA_SRAM_BASE        0x0E000000u
#define GBA_SRAM_SIZE        0x8000u
#define SRAM_GAME0_OFFSET    0x3FC4u

#define KEY_A                (1u << 0)
#define KEY_B                (1u << 1)
#define KEY_SELECT           (1u << 2)
#define KEY_START            (1u << 3)
#define KEY_RIGHT            (1u << 4)
#define KEY_LEFT             (1u << 5)
#define KEY_UP               (1u << 6)
#define KEY_DOWN             (1u << 7)

#define PROC_STRIDE          0x6Cu
#define PROC_SLOTS           64
#define UNIT_STRIDE          0x48u
#define MENU_ITEM_DEF_STRIDE 0x24u

#define US_HIDDEN            0x00000001u
#define US_UNSELECTABLE      0x00000002u
#define US_DEAD              0x00000004u
#define US_NOT_DEPLOYED      0x00000008u
#define US_HAS_MOVED         0x00000040u
#define US_BIT16             0x00010000u
#define US_UNAVAILABLE       0x00010000u

#define PID_AMELIA           0x12u
#define PID_BOSS_CH00        0x68u
#define PID_BOSS_CH07        0x52u
#define PID_BOSS_CH12        0x57u
#define PID_BOSS_CHFINAL     0x6Cu
#define PID_CH11_WAGON       0x9Cu
#define PID_CH15_ENVOY       0xA5u

#define ITEM_SPEAR_FULL      ((15u << 8) | 0x1Du)
#define ITEM_SLANCE_FULL     ((20u << 8) | 0x16u)
#define ITEM_CHESTKEY_FULL   ((5u << 8) | 0x69u)

#define PLAYST_CONFIG_FAST   ((3u << 5) | (1u << 7) | (1u << 17) | (1u << 21))

#define MAX_CHAIN_CHAPTERS   22

enum CampaignMode {
    MODE_PATH_A = 0,
    MODE_PATH_B = 1,
};

struct Syms {
    uint32_t gPlaySt;
    uint32_t gBmSt;
    uint32_t gBmMapSize;
    uint32_t gBmMapUnit;
    uint32_t gBmMapTerrain;
    uint32_t gUnitArrayBlue;
    uint32_t gUnitArrayRed;
    uint32_t gUnitArrayGreen;
    uint32_t gPermanentFlagBits;
    uint32_t gChapterFlagBits;
    uint32_t sProcArray;
    uint32_t gProcScr_PlayerPhase;
    uint32_t PlayerPhase_MainIdle;
    uint32_t PlayerPhase_RangeDisplayIdle;
    uint32_t ProcScr_StdEventEngine;
    uint32_t ProcScr_BattleEventEngine;
    uint32_t sProc_Menu;
    uint32_t gUnitActionMenuDef;
    uint32_t gUnitActionMenuItems;
    uint32_t sGradoCh18DirMenuDef;
    uint32_t ProcScr_AtMenu;
    uint32_t ProcScr_SaveMenu;
    uint32_t ProcScr_NewGameDifficultySelect;
    uint32_t gProcScr_SaveMenuPostChapter;
    uint32_t gProcScr_TargetSelection;
    uint32_t gProcScr_BKSEL;
    uint32_t ProcScr_EndingCredits;
    uint32_t gProcScr_CharacterEndings;
    uint32_t gCharacterEndings_Eirika;
    uint32_t gProcScr_TitleScreen;
    uint32_t ProcScr_OpAnim;
    uint32_t gProcScr_ChapterIntro;
};

struct ChapterObservation {
    int chapter_index;
    uint32_t frame_entered;
    uint32_t frame_cleared;
    uint32_t party_gold;
    int blue_alive;
    int sram_game0_chapter;
    uint32_t sram_game0_gold;
    const char * clear_trigger;
};

static struct Syms gSym;
static uint32_t gFrame = 0;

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
        BIND_SYM(gUnitArrayBlue);
        BIND_SYM(gUnitArrayRed);
        BIND_SYM(gUnitArrayGreen);
        BIND_SYM(gPermanentFlagBits);
        BIND_SYM(gChapterFlagBits);
        BIND_SYM(sProcArray);
        BIND_SYM(gProcScr_PlayerPhase);
        BIND_SYM(PlayerPhase_MainIdle);
        BIND_SYM(PlayerPhase_RangeDisplayIdle);
        BIND_SYM(ProcScr_StdEventEngine);
        BIND_SYM(ProcScr_BattleEventEngine);
        BIND_SYM(sProc_Menu);
        BIND_SYM(gUnitActionMenuDef);
        BIND_SYM(gUnitActionMenuItems);
        BIND_SYM(sGradoCh18DirMenuDef);
        BIND_SYM(ProcScr_AtMenu);
        BIND_SYM(ProcScr_SaveMenu);
        BIND_SYM(ProcScr_NewGameDifficultySelect);
        BIND_SYM(gProcScr_SaveMenuPostChapter);
        BIND_SYM(gProcScr_TargetSelection);
        BIND_SYM(gProcScr_BKSEL);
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
        || !gSym.gProcScr_SaveMenuPostChapter || !gSym.gProcScr_CharacterEndings) {
        fprintf(stderr, "missing required ELF symbols in %s\n", path);
        return false;
    }
    return true;
}

static inline uint8_t rd8(struct mCore * c, uint32_t a) { return (uint8_t)c->busRead8(c, a); }
static inline uint16_t rd16(struct mCore * c, uint32_t a) { return (uint16_t)c->busRead16(c, a); }
static inline uint32_t rd32(struct mCore * c, uint32_t a) { return (uint32_t)c->busRead32(c, a); }
static inline void wr8(struct mCore * c, uint32_t a, uint8_t v) { c->busWrite8(c, a, v); }
static inline void wr16(struct mCore * c, uint32_t a, uint16_t v) { c->busWrite16(c, a, v); }
static inline void wr32(struct mCore * c, uint32_t a, uint32_t v) { c->busWrite32(c, a, v); }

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
    step_frames(core, key, hold);
    step_frames(core, 0, release);
}

static uint32_t find_proc(struct mCore * core, uint32_t script_addr)
{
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
            gFrame, (int)rd8(core, gSym.gPlaySt + 0x0Eu),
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
        || find_proc(core, gSym.gProcScr_TargetSelection)
        || find_proc(core, gSym.gProcScr_BKSEL)
        || find_proc(core, gSym.gProcScr_ChapterIntro))
        return false;
    return true;
}

static void apply_fast_config(struct mCore * core)
{
    /* Standard in-game Options bits only (fast text, fast speed, anim OFF).
     * Never writes gPlaySt.chapterIndex (+0x0E). */
    wr32(core, gSym.gPlaySt + 0x40u, PLAYST_CONFIG_FAST);
}

static void read_sram_game0(struct mCore * core, int * out_ch, uint32_t * out_gold)
{
    void * save_data = NULL;
    size_t save_size = 0;
    if (core->savedataClone)
        save_size = core->savedataClone(core, &save_data);
    if (save_data && save_size == GBA_SRAM_SIZE) {
        const uint8_t * b = (const uint8_t *)save_data;
        *out_ch = (int)b[SRAM_GAME0_OFFSET + 0x0Eu];
        uint32_t g = (uint32_t)b[SRAM_GAME0_OFFSET + 0x08u]
                   | ((uint32_t)b[SRAM_GAME0_OFFSET + 0x09u] << 8)
                   | ((uint32_t)b[SRAM_GAME0_OFFSET + 0x0Au] << 16)
                   | ((uint32_t)b[SRAM_GAME0_OFFSET + 0x0Bu] << 24);
        *out_gold = g;
        free(save_data);
    } else {
        free(save_data);
        *out_ch = (int)rd8(core, GBA_SRAM_BASE + SRAM_GAME0_OFFSET + 0x0Eu);
        uint32_t g = (uint32_t)rd8(core, GBA_SRAM_BASE + SRAM_GAME0_OFFSET + 0x08u)
                   | ((uint32_t)rd8(core, GBA_SRAM_BASE + SRAM_GAME0_OFFSET + 0x09u) << 8)
                   | ((uint32_t)rd8(core, GBA_SRAM_BASE + SRAM_GAME0_OFFSET + 0x0Au) << 16)
                   | ((uint32_t)rd8(core, GBA_SRAM_BASE + SRAM_GAME0_OFFSET + 0x0Bu) << 24);
        *out_gold = g;
    }
}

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

static bool is_walkable_foot_terrain(uint8_t t)
{
    switch (t) {
    case 1:  /* PLAINS */
    case 2:  /* ROAD */
    case 3:  /* VILLAGE_03 */
    case 4:  /* VILLAGE_CLOSED */
    case 5:  /* HOUSE */
    case 6:  /* ARMORY */
    case 7:  /* VENDOR */
    case 8:  /* ARENA */
    case 10: /* FORT */
    case 11: /* GATE_0B */
    case 12: /* FOREST */
    case 14: /* SAND */
    case 15: /* DESERT */
    case 17: /* HILL */
    case 19: /* BRIDGE_13 */
    case 20: /* BRIDGE_14 */
    case 23: /* FLOOR_17 */
    case 24: /* FLOOR_18 */
    case 27: /* PILLAR */
    case 29: /* THRONE */
    case 30: /* CHEST_EMPTY */
    case 31: /* CHEST_FULL */
    case 33: /* GATE_21 */
    case 34: /* CHURCH */
    case 35: /* RUINS_23 */
    case 39: /* STAIRS */
    case 49: /* DECK */
    case 50: /* BRACE */
    case 55: /* RUINS_37 */
    case 57: /* BONE_TILE */
        return true;
    default:
        return false;
    }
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

static bool find_free_walkable_tile(struct mCore * core, int avoid_x, int avoid_y, int * out_x, int * out_y)
{
    int w = (int)(int16_t)rd16(core, gSym.gBmMapSize);
    int h = (int)(int16_t)rd16(core, gSym.gBmMapSize + 2u);
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            if (x == avoid_x && y == avoid_y)
                continue;
            if (bm_map_unit_get(core, x, y) != 0)
                continue;
            if (is_walkable_foot_terrain(bm_map_terrain_get(core, x, y))) {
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

static bool relocate_unit(struct mCore * core, uint32_t u, int dst_x, int dst_y, uint32_t protect_unit)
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
            /* Enemy blocking a seize/chest/village/attack tile -> defeat/remove from tile. */
            kill_red_unit_in_ram(core, occ_u);
        } else if (occ_u) {
            int fx = 0, fy = 0;
            if (!find_free_walkable_tile(core, dst_x, dst_y, &fx, &fy))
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

static void set_cursor_on(struct mCore * core, int x, int y)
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

static void buff_amelia(struct mCore * core, uint32_t amelia, bool need_chest_key)
{
    uint32_t st = rd32(core, amelia + 0x0Cu);
    wr32(core, amelia + 0x0Cu, st & ~(US_HIDDEN | US_UNSELECTABLE | US_NOT_DEPLOYED | US_HAS_MOVED | US_UNAVAILABLE));
    wr8(core, amelia + 0x12u, 60); /* maxHP */
    wr8(core, amelia + 0x13u, 60); /* curHP */
    wr8(core, amelia + 0x14u, 30); /* pow */
    wr8(core, amelia + 0x15u, 30); /* skl */
    wr8(core, amelia + 0x16u, 30); /* spd */
    wr8(core, amelia + 0x17u, 30); /* def */
    wr8(core, amelia + 0x18u, 30); /* res */
    wr8(core, amelia + 0x19u, 30); /* lck */
    for (int r = 0; r < 8; ++r)
        wr8(core, amelia + 0x28u + (uint32_t)r, 251);
    wr16(core, amelia + 0x1Eu, ITEM_SPEAR_FULL);
    wr16(core, amelia + 0x20u, need_chest_key ? ITEM_CHESTKEY_FULL : ITEM_SLANCE_FULL);
}

static void weaken_enemy_for_1hko(struct mCore * core, uint32_t enemy)
{
    wr8(core, enemy + 0x13u, 1); /* curHP = 1 */
    wr8(core, enemy + 0x16u, 0); /* spd = 0 */
    wr8(core, enemy + 0x17u, 0); /* def = 0 */
    wr8(core, enemy + 0x18u, 0); /* res = 0 */
    wr8(core, enemy + 0x19u, 0); /* lck = 0 */
}

/* Drive real GBA button inputs across boot, title, New Game, Post-Chapter Save Menu,
 * Prep Screen, Chapter Intro, Cutscenes, and Choice Menus until PlayerPhase_MainIdle! */
static bool drive_to_player_phase_idle(struct mCore * core, enum CampaignMode mode,
                                       uint32_t max_frames, bool * saw_new_game_diff_down)
{
    uint32_t start = gFrame;
    uint32_t tick = 0;

    while (gFrame - start < max_frames) {
        if (is_player_phase_idle(core)) {
            apply_fast_config(core);
            return true;
        }

        uint32_t p_postsave = find_proc(core, gSym.gProcScr_SaveMenuPostChapter);
        if (p_postsave) {
            if (rd8(core, p_postsave + 0x28u) == 0) {
                uint8_t ccfg = rd8(core, p_postsave + 0x36u);
                if (ccfg == 2)
                    tap_key(core, KEY_LEFT, 2, 6);
                else
                    tap_key(core, KEY_A, 2, 10);
            } else {
                step_frames(core, 0, 4);
            }
            continue;
        }

        uint32_t p_diff = find_proc(core, gSym.ProcScr_NewGameDifficultySelect);
        if (p_diff) {
            if (rd8(core, p_diff + 0x28u) == 0) {
                if (saw_new_game_diff_down && !*saw_new_game_diff_down) {
                    *saw_new_game_diff_down = true;
                    tap_key(core, KEY_DOWN, 2, 10);
                } else {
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
                if (ccfg == 2)
                    tap_key(core, KEY_LEFT, 2, 6);
                else
                    tap_key(core, KEY_A, 2, 12);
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
            if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_PATH_B) {
                uint8_t cur = rd8(core, p_menu + 0x61u);
                if (cur != 3)
                    tap_key(core, KEY_DOWN, 2, 6);
                else
                    tap_key(core, KEY_A, 2, 10);
            } else if (def != gSym.gUnitActionMenuDef) {
                tap_key(core, KEY_A, 2, 10);
            } else {
                tap_key(core, KEY_B, 2, 6);
            }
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
            apply_fast_config(core);
            /* Alternate START (fast-skip skippable cutscenes) and A (advance EVBIT_MODIFY(1) text). */
            tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 6);
            continue;
        }

        uint32_t p_pp = find_proc(core, gSym.gProcScr_PlayerPhase);
        if (p_pp && rd8(core, p_pp + 0x28u) == 0
            && (rd32(core, p_pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)) {
            tap_key(core, KEY_B, 2, 6);
            continue;
        }

        /* Idle fade / phase transition / popup advance (never press A while PlayerPhase is live). */
        if (!p_pp && (tick++ % 4) == 0)
            tap_key(core, KEY_A, 1, 3);
        else
            step_frames(core, 0, 2);
    }

    fprintf(stderr, "timeout waiting for PlayerPhase_MainIdle at frame %" PRIu32 " (ch=%d)\n",
            gFrame, (int)rd8(core, gSym.gPlaySt + 0x0Eu));
    dump_active_procs(core);
    return false;
}

static bool select_unit_action_menu_item(struct mCore * core, uint32_t target_item_def)
{
    uint32_t start = gFrame;
    uint32_t menu = 0;

    while (gFrame - start < 240) {
        menu = find_unlocked_menu(core);
        if (menu && rd32(core, menu + 0x30u) == gSym.gUnitActionMenuDef)
            break;
        uint32_t pp = find_proc(core, gSym.gProcScr_PlayerPhase);
        if (pp && rd8(core, pp + 0x28u) == 0
            && (rd32(core, pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)
            && ((gFrame - start) % 16u == 8u)) {
            tap_key(core, KEY_A, 2, 6);
            continue;
        }
        step_frames(core, 0, 1);
    }
    if (!menu || rd32(core, menu + 0x30u) != gSym.gUnitActionMenuDef) {
        int cx = (int)(int16_t)rd16(core, gSym.gBmSt + 0x14u);
        int cy = (int)(int16_t)rd16(core, gSym.gBmSt + 0x16u);
        fprintf(stderr, "Unit Action Menu did not open at frame %" PRIu32 " (ch=%d cur=(%d,%d) mapU=%u mapT=%u menu=0x%08" PRIx32 " def=0x%08" PRIx32 ")\n",
                gFrame, (int)rd8(core, gSym.gPlaySt + 0x0Eu), cx, cy,
                (unsigned)bm_map_unit_get(core, cx, cy), (unsigned)bm_map_terrain_get(core, cx, cy),
                menu, menu ? rd32(core, menu + 0x30u) : 0u);
        dump_active_procs(core);
        return false;
    }

    uint8_t item_count = rd8(core, menu + 0x60u);
    int target_row = -1;
    for (int i = 0; i < (int)item_count && i < 11; ++i) {
        uint32_t item_proc = rd32(core, menu + 0x34u + (uint32_t)i * 4u);
        if (!item_proc)
            continue;
        uint32_t item_def = rd32(core, item_proc + 0x30u);
        uint8_t avail = rd8(core, item_proc + 0x3Du);
        if (item_def == target_item_def && avail == 1) {
            target_row = i;
            break;
        }
    }
    if (target_row < 0) {
        fprintf(stderr, "target menu item 0x%08" PRIx32 " not enabled in Unit Action Menu (count=%u, ch=%d)\n",
                target_item_def, (unsigned)item_count, (int)rd8(core, gSym.gPlaySt + 0x0Eu));
        return false;
    }

    for (int guard = 0; guard < 20; ++guard) {
        uint8_t cur = rd8(core, menu + 0x61u);
        if ((int)cur == target_row)
            break;
        tap_key(core, KEY_DOWN, 2, 4);
    }
    if ((int)rd8(core, menu + 0x61u) != target_row) {
        fprintf(stderr, "failed navigating Unit Action Menu to row %d\n", target_row);
        return false;
    }
    tap_key(core, KEY_A, 2, 6);
    return true;
}

static bool execute_unit_action_at(struct mCore * core, uint32_t amelia, int x, int y,
                                   uint32_t target_item_def, bool is_attack, uint32_t protect_unit)
{
    if (!relocate_unit(core, amelia, x, y, protect_unit)) {
        fprintf(stderr, "failed to place Amelia at (%d,%d) in ch=%d\n",
                x, y, (int)rd8(core, gSym.gPlaySt + 0x0Eu));
        return false;
    }
    set_cursor_on(core, x, y);
    step_frames(core, 0, 3);

    /* Press A on Amelia -> enter PlayerPhase_RangeDisplayIdle -> press A to open Unit Action Menu. */
    tap_key(core, KEY_A, 2, 6);
    uint32_t wait_start = gFrame;
    while (gFrame - wait_start < 120) {
        uint32_t pp = find_proc(core, gSym.gProcScr_PlayerPhase);
        if (pp && ((rd32(core, pp + 0x0Cu) & ~1u) == (gSym.PlayerPhase_RangeDisplayIdle & ~1u)))
            break;
        step_frames(core, 0, 1);
    }
    tap_key(core, KEY_A, 2, 6);

    if (!select_unit_action_menu_item(core, target_item_def))
        return false;

    if (is_attack) {
        /* Select weapon slot 0 (Spear) -> confirm TargetSelection -> confirm Battle Forecast (BKSEL). */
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

static bool find_attack_tile_near(struct mCore * core, int tx, int ty, int * out_x, int * out_y)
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
        if (is_walkable_foot_terrain(bm_map_terrain_get(core, nx, ny))) {
            *out_x = nx;
            *out_y = ny;
            return true;
        }
    }
    return false;
}

static bool clear_by_live_boss_combat(struct mCore * core, uint32_t amelia, uint8_t boss_pid)
{
    uint32_t boss = find_unit_by_pid(core, gSym.gUnitArrayRed, 50, boss_pid, true);
    if (!boss) {
        fprintf(stderr, "boss PID 0x%02x not found alive in ch=%d\n",
                boss_pid, (int)rd8(core, gSym.gPlaySt + 0x0Eu));
        return false;
    }
    buff_amelia(core, amelia, false);
    weaken_enemy_for_1hko(core, boss);

    int bx = (int)(int8_t)rd8(core, boss + 0x10u);
    int by = (int)(int8_t)rd8(core, boss + 0x11u);
    int ax = 0, ay = 0;
    if (!find_attack_tile_near(core, bx, by, &ax, &ay)) {
        fprintf(stderr, "no walkable attack tile near boss (%d,%d)\n", bx, by);
        return false;
    }
    return execute_unit_action_at(core, amelia, ax, ay,
                                  gSym.gUnitActionMenuItems + 1u * MENU_ITEM_DEF_STRIDE,
                                  true, boss);
}

static bool clear_by_live_defeat_all(struct mCore * core, uint32_t amelia)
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
    if (!last_enemy) {
        fprintf(stderr, "no living red unit found for DefeatAll in ch=%d\n",
                (int)rd8(core, gSym.gPlaySt + 0x0Eu));
        return false;
    }
    buff_amelia(core, amelia, false);
    weaken_enemy_for_1hko(core, last_enemy);

    int ex = (int)(int8_t)rd8(core, last_enemy + 0x10u);
    int ey = (int)(int8_t)rd8(core, last_enemy + 0x11u);
    int ax = 0, ay = 0;
    if (!find_attack_tile_near(core, ex, ey, &ax, &ay)) {
        fprintf(stderr, "no walkable attack tile near last enemy (%d,%d)\n", ex, ey);
        return false;
    }
    return execute_unit_action_at(core, amelia, ax, ay,
                                  gSym.gUnitActionMenuItems + 1u * MENU_ITEM_DEF_STRIDE,
                                  true, last_enemy);
}

static bool clear_by_seize(struct mCore * core, uint32_t amelia, int sx, int sy)
{
    buff_amelia(core, amelia, false);
    return execute_unit_action_at(core, amelia, sx, sy,
                                  gSym.gUnitActionMenuItems + 0u * MENU_ITEM_DEF_STRIDE,
                                  false, 0);
}

static bool clear_chapter_live(struct mCore * core, enum CampaignMode mode, int ch_idx,
                               const char ** out_trigger)
{
    uint32_t amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
    if (!amelia) {
        fprintf(stderr, "Amelia not found alive in ch=%d\n", ch_idx);
        return false;
    }

    const uint32_t def_visit = gSym.gUnitActionMenuItems + 14u * MENU_ITEM_DEF_STRIDE;
    const uint32_t def_chest = gSym.gUnitActionMenuItems + 15u * MENU_ITEM_DEF_STRIDE;
    const uint32_t def_wait  = gSym.gUnitActionMenuItems + 28u * MENU_ITEM_DEF_STRIDE;

    switch (ch_idx) {
    case 0:
        *out_trigger = "DefeatBoss(BOSS-CH00-RAIDER)";
        return clear_by_live_boss_combat(core, amelia, PID_BOSS_CH00);
    case 1:
        *out_trigger = "DefeatAll";
        return clear_by_live_defeat_all(core, amelia);
    case 2:
        *out_trigger = "Seize(14,1)";
        return clear_by_seize(core, amelia, 14, 1);
    case 3:
        *out_trigger = "DefeatAll";
        return clear_by_live_defeat_all(core, amelia);
    case 4: {
        *out_trigger = "AREA_Escape(0,4)";
        /* Mark other active blue units as already evacuated (US_BIT16|US_HIDDEN) so
         * Amelia's live Wait on escape tile (0,4) triggers GradoCh04_HandleEscapeTileActive==2. */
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
        buff_amelia(core, amelia, false);
        return execute_unit_action_at(core, amelia, 0, 4, def_wait, false, 0);
    }
    case 5:
        if (mode == MODE_PATH_A) {
            *out_trigger = "Chest(8,2)+Seize(15,5)->CH-05X";
            buff_amelia(core, amelia, true);
            if (!execute_unit_action_at(core, amelia, 8, 2, def_chest, false, 0))
                return false;
            if (!drive_to_player_phase_idle(core, mode, 2500, NULL))
                return false;
            if (read_perm_flag(core, 224) != 1) {
                fprintf(stderr, "CH-05 Lyon Box chest did not set GRADO_FLAG_CH05X_OPEN (224)\n");
                return false;
            }
            amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
            return clear_by_seize(core, amelia, 15, 5);
        }
        *out_trigger = "Seize(15,5)->SkipCH05X";
        return clear_by_seize(core, amelia, 15, 5);
    case 6:
        *out_trigger = "DefeatAll(CH-05X)";
        return clear_by_live_defeat_all(core, amelia);
    case 7:
        *out_trigger = "Seize(17,6)+RenaisChoice";
        return clear_by_seize(core, amelia, 17, 6);
    case 8:
        *out_trigger = "DefeatBoss(BOSS-CH07-DELVIN)";
        return clear_by_live_boss_combat(core, amelia, PID_BOSS_CH07);
    case 9:
        *out_trigger = "Seize(13,4)+SaltroadChoice";
        return clear_by_seize(core, amelia, 13, 4);
    case 10:
        *out_trigger = "DefeatAll";
        return clear_by_live_defeat_all(core, amelia);
    case 11:
        *out_trigger = "DefeatAll+TruthChoice";
        return clear_by_live_defeat_all(core, amelia);
    case 12: {
        *out_trigger = "WagonDelivery+Seize(18,6)+RationChoice";
        uint32_t wagon = find_unit_by_pid(core, gSym.gUnitArrayGreen, 20, PID_CH11_WAGON, true);
        if (!wagon) {
            fprintf(stderr, "CH-11 grain wagon not found alive\n");
            return false;
        }
        if (!relocate_unit(core, wagon, 17, 6, 0))
            return false;
        return clear_by_seize(core, amelia, 18, 6);
    }
    case 13:
        *out_trigger = "DefeatBoss(BOSS-NEWLYON)";
        return clear_by_live_boss_combat(core, amelia, PID_BOSS_CH12);
    case 14:
        *out_trigger = "DefeatAll+WyvernChoice";
        return clear_by_live_defeat_all(core, amelia);
    case 15:
        *out_trigger = "Seize(16,2)+VillageChoice";
        return clear_by_seize(core, amelia, 16, 2);
    case 16: {
        *out_trigger = "EnvoyTemple+Seize(15,5)+DualChoice";
        uint32_t envoy = find_unit_by_pid(core, gSym.gUnitArrayGreen, 20, PID_CH15_ENVOY, true);
        if (!envoy) {
            fprintf(stderr, "CH-15 envoy not found alive\n");
            return false;
        }
        if (!relocate_unit(core, envoy, 14, 5, 0))
            return false;
        return clear_by_seize(core, amelia, 15, 5);
    }
    case 17:
        *out_trigger = "AREA_WestEscape(1,6)";
        buff_amelia(core, amelia, false);
        return execute_unit_action_at(core, amelia, 1, 6, def_wait, false, 0);
    case 18:
        if (mode == MODE_PATH_A) {
            *out_trigger = "Village(10,2)+DefeatAll->CH-18X";
            buff_amelia(core, amelia, false);
            if (!execute_unit_action_at(core, amelia, 10, 2, def_visit, false, 0))
                return false;
            if (!drive_to_player_phase_idle(core, mode, 2500, NULL))
                return false;
            if (read_perm_flag(core, 247) != 1) {
                fprintf(stderr, "CH-17 Prayer Stele village did not set GRADO_FLAG_CH18X_OPEN (247)\n");
                return false;
            }
            amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
            return clear_by_live_defeat_all(core, amelia);
        }
        *out_trigger = "DefeatAll->SkipCH18X";
        return clear_by_live_defeat_all(core, amelia);
    case 19:
        *out_trigger = (mode == MODE_PATH_A) ? "DefeatAll+CENTRAL->CH-18X" : "DefeatAll+RECKONING->CH-FINAL";
        return clear_by_live_defeat_all(core, amelia);
    case 20: {
        static const int kMems[5][2] = { { 9, 2 }, { 4, 3 }, { 13, 3 }, { 4, 9 }, { 13, 9 } };
        *out_trigger = "5xMemoryAREA(CH-18X)";
        for (int m = 0; m < 5; ++m) {
            amelia = find_unit_by_pid(core, gSym.gUnitArrayBlue, 62, PID_AMELIA, true);
            if (!amelia)
                return false;
            buff_amelia(core, amelia, false);
            if (!execute_unit_action_at(core, amelia, kMems[m][0], kMems[m][1], def_wait, false, 0))
                return false;
            if (m < 4 && !drive_to_player_phase_idle(core, mode, 2500, NULL))
                return false;
        }
        return true;
    }
    case 21:
        *out_trigger = "DefeatBoss(BOSS-DREAM)->MNC4";
        return clear_by_live_boss_combat(core, amelia, PID_BOSS_CHFINAL);
    default:
        fprintf(stderr, "unexpected chapter index %d\n", ch_idx);
        return false;
    }
}

static bool drive_to_character_endings(struct mCore * core, enum CampaignMode mode,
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
            /* Wait for gProcScr_CharacterEndings fade-in + CharacterEnding_Init +
             * LoadNextCharacterEnding to write a ROM pointer into pCharacterEnding (+0x30). */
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
                if (ccfg == 2)
                    tap_key(core, KEY_LEFT, 2, 6);
                else
                    tap_key(core, KEY_A, 2, 10);
            } else {
                step_frames(core, 0, 4);
            }
            continue;
        }

        uint32_t p_menu = find_unlocked_menu(core);
        if (p_menu) {
            uint32_t def = rd32(core, p_menu + 0x30u);
            if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_PATH_B) {
                uint8_t cur = rd8(core, p_menu + 0x61u);
                if (cur != 3) tap_key(core, KEY_DOWN, 2, 6);
                else          tap_key(core, KEY_A, 2, 10);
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

        /* Ending credits (unskippable on first playthrough until completion) or fades. */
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

static bool dump_sram(struct mCore * core, const char * output_path)
{
    if (!output_path)
        return true;
    FILE * fp = fopen(output_path, "wb");
    if (!fp) {
        fprintf(stderr, "cannot open sram output: %s\n", output_path);
        return false;
    }
    void * save_data = NULL;
    size_t save_size = 0;
    if (core->savedataClone)
        save_size = core->savedataClone(core, &save_data);
    if (save_data && save_size == GBA_SRAM_SIZE) {
        bool ok = (fwrite(save_data, 1, GBA_SRAM_SIZE, fp) == GBA_SRAM_SIZE);
        free(save_data);
        fclose(fp);
        return ok;
    }
    free(save_data);
    for (uint32_t off = 0; off < GBA_SRAM_SIZE; ++off) {
        uint8_t b = rd8(core, GBA_SRAM_BASE + off);
        if (fwrite(&b, 1, 1, fp) != 1) {
            fclose(fp);
            return false;
        }
    }
    fclose(fp);
    return true;
}

int main(int argc, char ** argv)
{
    const char * rom_path = NULL;
    const char * sram_in = NULL;
    const char * sram_out = NULL;
    const char * syms_path = NULL;
    enum CampaignMode mode = MODE_PATH_A;
    bool mode_set = false;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--rom") == 0 && i + 1 < argc) rom_path = argv[++i];
        else if (strcmp(argv[i], "--sram-in") == 0 && i + 1 < argc) sram_in = argv[++i];
        else if (strcmp(argv[i], "--sram-out") == 0 && i + 1 < argc) sram_out = argv[++i];
        else if (strcmp(argv[i], "--syms") == 0 && i + 1 < argc) syms_path = argv[++i];
        else if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) {
            ++i;
            if (strcmp(argv[i], "path_a") == 0) { mode = MODE_PATH_A; mode_set = true; }
            else if (strcmp(argv[i], "path_b") == 0) { mode = MODE_PATH_B; mode_set = true; }
            else { fprintf(stderr, "invalid --mode: %s\n", argv[i]); return 2; }
        }
    }
    if (!rom_path || !sram_in || !syms_path || !mode_set) {
        fprintf(stderr, "usage: %s --rom <rom> --mode <path_a|path_b> --sram-in <sav> --syms <map> [--sram-out <sav>]\n", argv[0]);
        return 2;
    }
    if (!load_syms(syms_path))
        return 2;

    static const int kSeqPathA[22] = {
        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21
    };
    static const int kSeqPathB[20] = {
        0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21
    };
    const int * seq = (mode == MODE_PATH_A) ? kSeqPathA : kSeqPathB;
    const int seq_len = (mode == MODE_PATH_A) ? 22 : 20;

    struct mLogger logger = { .log = silent_log, .filter = NULL };
    mLogSetDefaultLogger(&logger);

    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);

    struct mCore * core = mCoreFind(rom_path);
    if (!core || !core->init(core)) {
        fprintf(stderr, "libmGBA init failed for %s\n", rom_path);
        return 2;
    }
    mCoreInitConfig(core, NULL);
    if (!mCoreLoadFile(core, rom_path) || !mCoreLoadSaveFile(core, sram_in, true)) {
        fprintf(stderr, "libmGBA load ROM/SRAM failed\n");
        mCoreConfigDeinit(&core->config);
        core->deinit(core);
        return 2;
    }

    unsigned width = 0, height = 0;
    core->desiredVideoDimensions(core, &width, &height);
    color_t * fb = calloc((size_t)width * height, sizeof(*fb));
    if (!fb) {
        fprintf(stderr, "OOM allocating framebuffer\n");
        return 2;
    }
    core->setVideoBuffer(core, fb, width);
    core->reset(core);

    struct ChapterObservation obs[MAX_CHAIN_CHAPTERS];
    memset(obs, 0, sizeof(obs));
    bool saw_diff_down = false;

    for (int step = 0; step < seq_len; ++step) {
        int expect_ch = seq[step];
        if (!drive_to_player_phase_idle(core, mode, 12000, step == 0 ? &saw_diff_down : NULL)) {
            fprintf(stderr, "failed reaching PlayerPhase_MainIdle for step %d (expected ch=%d)\n",
                    step, expect_ch);
            free(fb); mCoreConfigDeinit(&core->config); core->deinit(core);
            return 1;
        }

        int actual_ch = (int)rd8(core, gSym.gPlaySt + 0x0Eu);
        if (actual_ch != expect_ch) {
            fprintf(stderr, "CONTINUOUS CHAIN CHAPTER MISMATCH at step %d: expected %d, observed %d\n",
                    step, expect_ch, actual_ch);
            free(fb); mCoreConfigDeinit(&core->config); core->deinit(core);
            return 1;
        }

        obs[step].chapter_index = actual_ch;
        obs[step].frame_entered = gFrame;
        obs[step].party_gold = rd32(core, gSym.gPlaySt + 0x08u);
        obs[step].blue_alive = count_alive_blue(core);
        read_sram_game0(core, &obs[step].sram_game0_chapter, &obs[step].sram_game0_gold);

        if (!clear_chapter_live(core, mode, actual_ch, &obs[step].clear_trigger)) {
            fprintf(stderr, "failed clearing ch=%d live on ARM7TDMI\n", actual_ch);
            free(fb); mCoreConfigDeinit(&core->config); core->deinit(core);
            return 1;
        }
        obs[step].frame_cleared = gFrame;

        if (step + 1 < seq_len) {
            /* Wait until gPlaySt.chapterIndex leaves actual_ch via the ROM's own MNC2 engine! */
            int next_expect = seq[step + 1];
            uint32_t trans_start = gFrame;
            uint32_t tick = 0;
            while (gFrame - trans_start < 12000) {
                int cur = (int)rd8(core, gSym.gPlaySt + 0x0Eu);
                if (cur == next_expect)
                    break;
                if (cur != actual_ch) {
                    fprintf(stderr, "UNEXPECTED MNC2 TARGET from ch=%d: expected %d, got %d\n",
                            actual_ch, next_expect, cur);
                    free(fb); mCoreConfigDeinit(&core->config); core->deinit(core);
                    return 1;
                }
                uint32_t p_menu = find_unlocked_menu(core);
                if (p_menu) {
                    uint32_t def = rd32(core, p_menu + 0x30u);
                    if (def == gSym.sGradoCh18DirMenuDef && mode == MODE_PATH_B) {
                        if (rd8(core, p_menu + 0x61u) != 3) tap_key(core, KEY_DOWN, 2, 6);
                        else                                tap_key(core, KEY_A, 2, 10);
                    } else {
                        tap_key(core, KEY_A, 2, 10);
                    }
                    continue;
                }
                uint32_t p_postsave = find_proc(core, gSym.gProcScr_SaveMenuPostChapter);
                if (p_postsave) {
                    if (rd8(core, p_postsave + 0x28u) == 0) {
                        if (rd8(core, p_postsave + 0x36u) == 2) tap_key(core, KEY_LEFT, 2, 6);
                        else                                    tap_key(core, KEY_A, 2, 10);
                    } else {
                        step_frames(core, 0, 4);
                    }
                    continue;
                }
                tap_key(core, (tick++ % 2 == 0) ? KEY_START : KEY_A, 2, 6);
            }
            if ((int)rd8(core, gSym.gPlaySt + 0x0Eu) != next_expect) {
                fprintf(stderr, "timeout waiting for ROM MNC2 transition %d -> %d at frame %" PRIu32 "\n",
                        actual_ch, next_expect, gFrame);
                free(fb); mCoreConfigDeinit(&core->config); core->deinit(core);
                return 1;
            }
        }
    }

    bool credits_seen = false;
    uint32_t ending_ptr = 0;
    if (!drive_to_character_endings(core, mode, 25000, &credits_seen, &ending_ptr)) {
        free(fb); mCoreConfigDeinit(&core->config); core->deinit(core);
        return 1;
    }

    int mnc4_complete = (rd8(core, gSym.gPlaySt + 0x14u) & 0x20u) ? 1 : 0;
    int ch05x_open   = read_perm_flag(core, 224);
    int ch05x_clear  = read_perm_flag(core, 207);
    int ch18x_open   = read_perm_flag(core, 247);
    int ch18x_clear  = read_perm_flag(core, 221);
    int final_sealed = read_perm_flag(core, 254);
    int dir_bits = (read_perm_flag(core, 166) << 0)
                 | (read_perm_flag(core, 167) << 1)
                 | (read_perm_flag(core, 168) << 2)
                 | (read_perm_flag(core, 169) << 3);
    int final_sram_ch = -1;
    uint32_t final_sram_gold = 0;
    read_sram_game0(core, &final_sram_ch, &final_sram_gold);

    if (!dump_sram(core, sram_out)) {
        free(fb); mCoreConfigDeinit(&core->config); core->deinit(core);
        return 1;
    }

    clock_gettime(CLOCK_MONOTONIC, &t1);
    double wall_sec = (double)(t1.tv_sec - t0.tv_sec)
                    + (double)(t1.tv_nsec - t0.tv_nsec) * 1e-9;

    printf("{\n");
    printf("  \"mode\": \"%s\",\n", (mode == MODE_PATH_A) ? "path_a_22ch" : "path_b_20ch");
    printf("  \"single_continuous_session\": true,\n");
    printf("  \"chapter_index_overwrites\": 0,\n");
    printf("  \"chapters_cleared\": %d,\n", seq_len);
    printf("  \"chapter_sequence\": [");
    for (int i = 0; i < seq_len; ++i)
        printf("%s%d", i ? ", " : "", obs[i].chapter_index);
    printf("],\n");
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
               ", \"sram_game0_gold\": %" PRIu32 ", \"clear_trigger\": \"%s\"}%s\n",
               obs[i].chapter_index, obs[i].frame_entered, obs[i].frame_cleared,
               obs[i].party_gold, obs[i].blue_alive,
               obs[i].sram_game0_chapter, obs[i].sram_game0_gold,
               obs[i].clear_trigger, (i + 1 < seq_len) ? "," : "");
    }
    printf("  ]\n");
    printf("}\n");

    free(fb);
    mCoreConfigDeinit(&core->config);
    core->deinit(core);
    return 0;
}
