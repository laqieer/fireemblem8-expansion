"""Focused verification for Restoration of Grado title banners, bottom credit line, modern GCC OpAnim OAM window tables, uncut 2,432-frame OP movie A/V sync & Grado 8-hero cut-ins + 12-segment Face Montage, opening cleanup, and World Map OP (#565 / #585 / #586 / #600 / #609 / TC-OPANIM-OBJWIN-001 / TC-GRADO-TITLE-OP-001 / TC-GRADO-OPENING-CLEAN-001 / TC-GRADO-TITLE-CREDIT-001 / TC-GRADO-OP-MOVIE-SYNC-001)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from scripts.localization.game_locales.width_contract import load_width_metrics

ROOT = Path(__file__).resolve().parents[3]
GRADO_DIR = ROOT / "examples/restoration-of-grado"
PRIMARY_ROM = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
PRIMARY_ELF = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"
DEFAULT_ROM = ROOT / "build/expansion-modern/release/aapcs/fireemblem8.gba"
DEFAULT_ELF = ROOT / "build/expansion-modern/release/aapcs/fireemblem8.elf"
REFERENCE_ROM = ROOT / "build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.gba"
REFERENCE_ELF = ROOT / "build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.elf"
GBAGFX = ROOT / "tools/gbagfx/gbagfx"

CLASS_EIRIKA_LORD = 0x02
CLASS_EPHRAIM_LORD = 0x01
CLASS_EIRIKA_MASTER_LORD = 0x04
CLASS_EPHRAIM_MASTER_LORD = 0x03
CLASS_PALADIN = 0x07
CLASS_GENERAL = 0x0B
CLASS_WYVERN_RIDER = 0x1F
CLASS_WYVERN_LORD = 0x21
CLASS_MAGE_KNIGHT_F = 0x2A
CLASS_SHAMAN = 0x2D
CLASS_SUMMONER = 0x31
CLASS_GREAT_KNIGHT = 0x35
CLASS_RECRUIT = 0x47
CLASS_CLERIC = 0x4A
CLASS_SOLDIER = 0x4E
CHARACTER_AMELIA = 0x12
WM_NODE_BORDER_MULAN = 0
CHAPTER_L_PROLOGUE = 0

UNCUT_OPANIM_CUTIN_CALLBACK_SYMBOLS = (
    "OpAnimPreparefxEphraim",
    "OpAnimEphraimDisplayName",
    "OpAnimPreparefxEirika",
    "OpAnimEirikaDisplayName",
    "OpAnimJoshuaScrollIn",
    "OpAnimScrollInLArachel",
    "OpAnimScrollInSeth",
    "OpAnimScrollInMyrrh",
    "OpAnimScrollInSaleh",
    "OpAnimScrollInTethys",
    "OpAnimCharacterFlyIn2",
)

OPANIM_TITLE_FLYIN_SEG_SYMBOLS = tuple(f"OpAnimTitleFlyInSeg{i}" for i in range(1, 13))

UNCUT_OPANIM_SCRIPT_RELOCS = {
    "OpAnimPreparefxEphraim",
    "OpAnimEphraimfxFlyIn",
    "OpAnimEphraimDisplayName",
    "OpAnimPreparefxEirika",
    "OpAnimEirikafxFlyIn",
    "OpAnimEirikaDisplayName",
    "OpAnimJoshuaScrollIn",
    "OpAnimSetupJoshuaScroll",
    "OpAnimScrollInLArachel",
    "OpAnimSetupLArachelScroll",
    "OpAnimScrollInSeth",
    "OpAnimSetupSethScroll",
    "OpAnimScrollInMyrrh",
    "OpAnimSetupMyrrhScroll",
    "OpAnimScrollInSaleh",
    "OpAnimSetupSalehScroll",
    "OpAnimScrollInTethys",
    "OpAnimSetupTethysScroll",
    "OpAnimCharacterFlyIn1",
    "OpAnimCharacterFlyIn2",
    "OpAnimCharacterFlyOut",
    "ProcScr_OpAnimScrollBg3",
    "ProcScr_OpAnimDarkenBg2In",
    "ProcScr_OpAnimDarkenBg2Out",
}

LIBMGBA_PROBE_SOURCE = r"""
#include <mgba/core/core.h>
#include <mgba/core/interface.h>
#include <mgba/core/log.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define KEY_A     (1u << 0)
#define KEY_START (1u << 3)
#define KEY_DOWN  (1u << 7)

static uint32_t gFB[240 * 160];
static void null_log(struct mLogger *l, int c, enum mLogLevel lv, const char *f, va_list a) {
    (void)l; (void)c; (void)lv; (void)f; (void)a;
}
static struct mLogger gNullLogger = { .log = null_log };

static uint8_t rd8(struct mCore *core, uint32_t a) { return (uint8_t)core->busRead8(core, a); }
static uint16_t rd16(struct mCore *core, uint32_t a) { return (uint16_t)core->busRead16(core, a); }
static uint32_t rd32(struct mCore *core, uint32_t a) { return core->busRead32(core, a); }

static uint32_t find_proc(struct mCore *core, uint32_t pa, uint32_t scr) {
    for (uint32_t i = 0; i < 64; i++) {
        uint32_t p = pa + i * 0x6Cu;
        if (rd32(core, p) == scr)
            return p;
    }
    return 0;
}

static void step(struct mCore *core, uint32_t k, int n) {
    core->setKeys(core, k);
    for (int i = 0; i < n; i++)
        core->runFrame(core);
    core->setKeys(core, 0);
}

static void tap(struct mCore *core, uint32_t k, int h, int w) {
    step(core, k, h);
    step(core, 0, w);
}

static uint32_t fnv1a_region(int x0, int y0, int x1, int y1) {
    uint32_t h = 2166136261u;
    for (int y = y0; y < y1; y++) {
        for (int x = x0; x < x1; x++) {
            uint32_t c = gFB[y * 240 + x] & 0xFFFFFFu;
            h ^= (c & 0xFFu); h *= 16777619u;
            h ^= ((c >> 8) & 0xFFu); h *= 16777619u;
            h ^= ((c >> 16) & 0xFFu); h *= 16777619u;
        }
    }
    return h;
}

static int count_nonblack_region(int x0, int y0, int x1, int y1) {
    int n = 0;
    for (int y = y0; y < y1; y++) {
        for (int x = x0; x < x1; x++) {
            if ((gFB[y * 240 + x] & 0xFFFFFFu) != 0u)
                n++;
        }
    }
    return n;
}

static void dump_region(const char *path, int x0, int y0, int w, int h) {
    if (!path || !path[0])
        return;
    FILE *f = fopen(path, "wb");
    if (!f)
        return;
    for (int y = y0; y < y0 + h; y++)
        fwrite(&gFB[y * 240 + x0], sizeof(uint32_t), (size_t)w, f);
    fclose(f);
}

int main(int argc, char **argv) {
    if (argc < 31)
        return 2;
    const char *rom = argv[1];
    int loc = atoi(argv[2]);
    uint32_t pa = (uint32_t)strtoul(argv[3], NULL, 0);
    uint32_t gPlaySt = (uint32_t)strtoul(argv[4], NULL, 0);
    uint32_t gGMData = (uint32_t)strtoul(argv[5], NULL, 0);
    uint32_t langScr = (uint32_t)strtoul(argv[6], NULL, 0);
    uint32_t opAnimScr = (uint32_t)strtoul(argv[7], NULL, 0);
    uint32_t titleScr = (uint32_t)strtoul(argv[8], NULL, 0);
    uint32_t drawTitleScr = (uint32_t)strtoul(argv[9], NULL, 0);
    uint32_t saveScr = (uint32_t)strtoul(argv[10], NULL, 0);
    uint32_t subScr = (uint32_t)strtoul(argv[11], NULL, 0);
    uint32_t wmScr = (uint32_t)strtoul(argv[12], NULL, 0);
    uint32_t bmapScr = (uint32_t)strtoul(argv[13], NULL, 0);
    uint32_t opinfoScr = (uint32_t)strtoul(argv[14], NULL, 0);
    int test_class_reel = atoi(argv[15]);
    int watch_opanim_idle = atoi(argv[16]);
    const char *credit_dump_path = argv[17];
    const char *duessel_name_dump = argv[18];
    const char *amelia_name_dump = argv[19];
    uint32_t mplayBgm1 = (uint32_t)strtoul(argv[20], NULL, 0);
    uint32_t ephNameCb = (uint32_t)strtoul(argv[21], NULL, 0) & ~1u;
    uint32_t eirNameCb = (uint32_t)strtoul(argv[22], NULL, 0) & ~1u;
    uint32_t flyIn2Cb = (uint32_t)strtoul(argv[23], NULL, 0) & ~1u;
    uint32_t gatherCb = (uint32_t)strtoul(argv[24], NULL, 0) & ~1u;
    uint32_t montageBeginCb = (uint32_t)strtoul(argv[25], NULL, 0) & ~1u;
    uint32_t montageEndCb = (uint32_t)strtoul(argv[26], NULL, 0) & ~1u;
    uint32_t blendOutCb = (uint32_t)strtoul(argv[27], NULL, 0) & ~1u;
    uint32_t fadeWhiteCb = (uint32_t)strtoul(argv[28], NULL, 0) & ~1u;
    uint32_t endCb = (uint32_t)strtoul(argv[29], NULL, 0) & ~1u;
    int cutin_cb_count = atoi(argv[30]);
    if (argc < 31 + cutin_cb_count + 12 || cutin_cb_count > 30)
        return 2;

    uint32_t cutin_cbs[30];
    for (int i = 0; i < cutin_cb_count; i++)
        cutin_cbs[i] = (uint32_t)strtoul(argv[31 + i], NULL, 0) & ~1u;
    uint32_t seg_cbs[12];
    for (int i = 0; i < 12; i++)
        seg_cbs[i] = (uint32_t)strtoul(argv[31 + cutin_cb_count + i], NULL, 0) & ~1u;

    mLogSetDefaultLogger(&gNullLogger);
    struct mCore *core = mCoreFind(rom);
    if (!core)
        return 3;
    core->init(core);
    mCoreInitConfig(core, NULL);
    core->setVideoBuffer(core, gFB, 240);
    if (!mCoreLoadFile(core, rom))
        return 4;
    core->reset(core);

    if (langScr != 0) {
        for (int f = 0; f < 1200; f++) {
            step(core, 0, 1);
            if (find_proc(core, pa, opAnimScr))
                break;
            if (find_proc(core, pa, langScr)) {
                step(core, 0, 20);
                for (int k = 0; k < loc; k++)
                    tap(core, KEY_DOWN, 2, 10);
                /* Confirm locale and return immediately so frame 1 of ProcScr_OpAnim is observed. */
                step(core, KEY_A, 3);
                break;
            }
            if (f > 90 && (f % 30) == 0)
                tap(core, KEY_A, 2, 2);
        }
    }

    bool reached_title = false;
    bool op_started = false, op_completed_idle = false;
    bool saw_gather = false, saw_montage_begin = false;
    bool saw_montage_end = false, saw_blend_out = false, saw_fade_white = false;
    int op_frames = 0, gather_frame = -1, montage_frame = -1;
    uint32_t end_bgm_status = 0, vram_op_name_hash = 0;
    uint32_t cutin_hit_mask = 0;
    uint32_t fly_hashes[6] = {0, 0, 0, 0, 0, 0};
    int seg_max_nonblack[12] = {0};
    uint32_t seg_peak_hashes[12] = {0};
    int seg2_marisa_nonblack = 0;
    int seg10_col_nonblack[4] = {0, 0, 0, 0};
    int fly_idx = 0, fly_dumped_mask = 0;
    bool dumped_duessel = false, dumped_amelia = false, hashed_vram_name = false;
    uint32_t prev_cb = 0;

    for (int f = 0; f < 3600; f++) {
        step(core, 0, 1);
        uint32_t op = find_proc(core, pa, opAnimScr);
        if (op) {
            op_started = true;
            op_frames++;
            uint32_t cb = rd32(core, op + 0x0Cu) & ~1u;
            uint16_t timer = rd16(core, op + 0x2Au);
            if (!hashed_vram_name && op_frames >= 4) {
                uint32_t nh = 2166136261u;
                for (uint32_t off = 0; off < 2176u; off++) {
                    nh ^= rd8(core, 0x060108C0u + off);
                    nh *= 16777619u;
                }
                vram_op_name_hash = nh;
                hashed_vram_name = true;
            }
            if (cb == gatherCb && gather_frame < 0) {
                saw_gather = true;
                gather_frame = op_frames;
            }
            if (cb == montageBeginCb && montage_frame < 0) {
                saw_montage_begin = true;
                montage_frame = op_frames;
            }
            if (cb == montageEndCb) saw_montage_end = true;
            if (cb == blendOutCb) saw_blend_out = true;
            if (cb == fadeWhiteCb) saw_fade_white = true;
            if (cb == endCb && end_bgm_status == 0)
                end_bgm_status = rd32(core, mplayBgm1 + 0x04u);
            for (int j = 0; j < cutin_cb_count; j++) {
                if (cb == cutin_cbs[j])
                    cutin_hit_mask |= (1u << j);
            }
            for (int s = 0; s < 12; s++) {
                if (cb == seg_cbs[s]) {
                    int nb = count_nonblack_region(0, 0, 240, 160);
                    if (nb >= seg_max_nonblack[s]) {
                        seg_max_nonblack[s] = nb;
                        seg_peak_hashes[s] = fnv1a_region(0, 0, 240, 160);
                        if (s == 1)
                            seg2_marisa_nonblack = count_nonblack_region(124, 82, 236, 130);
                        if (s == 9) {
                            seg10_col_nonblack[0] = count_nonblack_region(2, 8, 58, 152);
                            seg10_col_nonblack[1] = count_nonblack_region(62, 8, 118, 152);
                            seg10_col_nonblack[2] = count_nonblack_region(122, 8, 178, 152);
                            seg10_col_nonblack[3] = count_nonblack_region(182, 8, 238, 152);
                        }
                    }
                }
            }
            if (cb == ephNameCb && timer == 20 && !dumped_duessel) {
                dump_region(duessel_name_dump, 152, 136, 80, 16);
                dumped_duessel = true;
            }
            if (cb == eirNameCb && timer == 20 && !dumped_amelia) {
                dump_region(amelia_name_dump, 8, 136, 56, 16);
                dumped_amelia = true;
            }
            if (cb == flyIn2Cb && prev_cb != flyIn2Cb)
                fly_idx++;
            if (cb == flyIn2Cb && timer == 15 && fly_idx >= 1 && fly_idx <= 6
                && !(fly_dumped_mask & (1 << fly_idx))) {
                fly_hashes[fly_idx - 1] = fnv1a_region(0, 0, 240, 160);
                fly_dumped_mask |= (1 << fly_idx);
            }
            prev_cb = cb;
            if (!watch_opanim_idle && hashed_vram_name)
                tap(core, KEY_START, 2, 15);
        } else if (watch_opanim_idle && op_started && !op_completed_idle) {
            op_completed_idle = true;
            if (end_bgm_status == 0)
                end_bgm_status = rd32(core, mplayBgm1 + 0x04u);
        }
        if (find_proc(core, pa, titleScr) && find_proc(core, pa, drawTitleScr)) {
            step(core, 0, 60);
            reached_title = true;
            break;
        }
    }
    uint32_t ribbon_hash = fnv1a_region(16, 84, 224, 120);
    uint32_t credit_fb_hash = fnv1a_region(24, 148, 216, 156);
    if (credit_dump_path && credit_dump_path[0]) {
        FILE *cf = fopen(credit_dump_path, "wb");
        if (cf) {
            fwrite(&gFB[148 * 240], sizeof(uint32_t), 240 * 8, cf);
            fclose(cf);
        }
    }
    uint32_t vram_credit_hash = 2166136261u;
    for (uint32_t off = 0; off < 1024u; off++) {
        vram_credit_hash ^= rd8(core, 0x06013000u + off);
        vram_credit_hash *= 16777619u;
    }
    int credit_white_count = 0, credit_white_min_x = 240, credit_white_max_x = -1;
    for (int y = 148; y < 156; y++) {
        for (int x = 0; x < 240; x++) {
            uint32_t c = gFB[y * 240 + x];
            uint32_t r = c & 0xFFu, g = (c >> 8) & 0xFFu, b = (c >> 16) & 0xFFu;
            if (r >= 248u && g >= 248u && b >= 248u) {
                credit_white_count++;
                if (x < credit_white_min_x) credit_white_min_x = x;
                if (x > credit_white_max_x) credit_white_max_x = x;
            }
        }
    }

    int cr_class = -1;
    if (test_class_reel) {
        for (int f = 0; f < 1200; f++) {
            step(core, 0, 1);
            uint32_t p = find_proc(core, pa, opinfoScr);
            if (p) {
                for (int w = 0; w < 60; w++) {
                    step(core, 0, 1);
                    uint32_t ent = rd32(core, p + 0x4Cu);
                    if (ent >= 0x08000000u && ent < 0x0A000000u) {
                        cr_class = rd8(core, ent + 5);
                        break;
                    }
                }
                tap(core, KEY_START, 3, 40);
                break;
            }
        }
    }

    bool in_wm = false, exited_wm = false, reached_bmap = false, saw_opsubtitle = false;
    int wm_frames = 0, lord_id = -1, lord_loc = -1, chapter_index = -1;
    for (int iter = 0; wmScr != 0 && iter < 2000; iter++) {
        if (find_proc(core, pa, subScr))
            saw_opsubtitle = true;
        if (find_proc(core, pa, bmapScr)) {
            reached_bmap = true;
            chapter_index = (int8_t)rd8(core, gPlaySt + 0x0Eu);
            break;
        }
        if (find_proc(core, pa, wmScr)) {
            in_wm = true;
            for (int sf = 0; sf < 6; sf++) {
                step(core, 0, 1);
                if (find_proc(core, pa, subScr))
                    saw_opsubtitle = true;
            }
            wm_frames += 6;
            int lid = (int16_t)rd16(core, gGMData + 0x12u);
            if (lid != 0) {
                lord_id = lid;
                lord_loc = rd8(core, gGMData + 0x11u);
            }
            /* Strictly A-button only during World Map OP (never START skip). */
            if ((iter % 3) == 0)
                tap(core, KEY_A, 2, 4);
            continue;
        }
        if (in_wm && !exited_wm)
            exited_wm = true;
        if (find_proc(core, pa, saveScr)) {
            core->setKeys(core, KEY_A);
            for (int sf = 0; sf < 2; sf++) {
                core->runFrame(core);
                if (find_proc(core, pa, subScr))
                    saw_opsubtitle = true;
            }
            core->setKeys(core, 0);
            for (int sf = 0; sf < 15; sf++) {
                core->runFrame(core);
                if (find_proc(core, pa, subScr))
                    saw_opsubtitle = true;
            }
            continue;
        }
        if (find_proc(core, pa, titleScr) || find_proc(core, pa, opAnimScr)) {
            tap(core, KEY_START, 2, 15);
            continue;
        }
        core->setKeys(core, KEY_A);
        for (int sf = 0; sf < 2; sf++) {
            core->runFrame(core);
            if (find_proc(core, pa, subScr))
                saw_opsubtitle = true;
        }
        core->setKeys(core, 0);
        for (int sf = 0; sf < 8; sf++) {
            core->runFrame(core);
            if (find_proc(core, pa, subScr))
                saw_opsubtitle = true;
        }
    }

    printf("{\"locale\":%d,\"reached_title\":%s,\"ribbon_hash\":%u,"
           "\"vram_credit_hash\":%u,\"vram_op_name_hash\":%u,\"credit_fb_hash\":%u,"
           "\"credit_white_count\":%d,\"credit_white_min_x\":%d,\"credit_white_max_x\":%d,"
           "\"class_reel_class\":%d,"
           "\"op_completed_idle\":%s,\"op_frames\":%d,\"gather_frame\":%d,\"montage_frame\":%d,"
           "\"end_bgm_status\":%u,\"cutin_hit_mask\":%u,"
           "\"fly_hashes\":[%u,%u,%u,%u,%u,%u],"
           "\"seg_max_nonblack\":[%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d],"
           "\"seg_peak_hashes\":[%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u],"
           "\"seg2_marisa_nonblack\":%d,"
           "\"seg10_col_nonblack\":[%d,%d,%d,%d],"
           "\"saw_gather\":%s,\"saw_montage_begin\":%s,\"saw_montage_end\":%s,"
           "\"saw_blend_out\":%s,\"saw_fade_white\":%s,\"saw_opsubtitle\":%s,"
           "\"in_wm\":%s,\"exited_wm\":%s,\"wm_frames\":%d,\"lord_id\":%d,\"lord_loc\":%d,"
           "\"reached_bmap\":%s,\"chapter_index\":%d}\n",
           loc, reached_title ? "true" : "false", ribbon_hash,
           vram_credit_hash, vram_op_name_hash, credit_fb_hash,
           credit_white_count, credit_white_min_x, credit_white_max_x,
           cr_class,
           op_completed_idle ? "true" : "false", op_frames, gather_frame, montage_frame,
           end_bgm_status, cutin_hit_mask,
           fly_hashes[0], fly_hashes[1], fly_hashes[2], fly_hashes[3], fly_hashes[4], fly_hashes[5],
           seg_max_nonblack[0], seg_max_nonblack[1], seg_max_nonblack[2], seg_max_nonblack[3],
           seg_max_nonblack[4], seg_max_nonblack[5], seg_max_nonblack[6], seg_max_nonblack[7],
           seg_max_nonblack[8], seg_max_nonblack[9], seg_max_nonblack[10], seg_max_nonblack[11],
           seg_peak_hashes[0], seg_peak_hashes[1], seg_peak_hashes[2], seg_peak_hashes[3],
           seg_peak_hashes[4], seg_peak_hashes[5], seg_peak_hashes[6], seg_peak_hashes[7],
           seg_peak_hashes[8], seg_peak_hashes[9], seg_peak_hashes[10], seg_peak_hashes[11],
           seg2_marisa_nonblack,
           seg10_col_nonblack[0], seg10_col_nonblack[1], seg10_col_nonblack[2], seg10_col_nonblack[3],
           saw_gather ? "true" : "false",
           saw_montage_begin ? "true" : "false", saw_montage_end ? "true" : "false",
           saw_blend_out ? "true" : "false", saw_fade_white ? "true" : "false",
           saw_opsubtitle ? "true" : "false",
           in_wm ? "true" : "false", exited_wm ? "true" : "false",
           wm_frames, lord_id, lord_loc, reached_bmap ? "true" : "false", chapter_index);
    core->deinit(core);
    return (reached_title && (wmScr == 0 || (!saw_opsubtitle && in_wm && exited_wm && reached_bmap && chapter_index == 0))) ? 0 : 1;
}
"""


def _make_work_root() -> Path:
    work_base = ROOT / "build"
    work_base.mkdir(parents=True, exist_ok=True)
    return work_base


def _eval_make_var(var: str, project: str, profile: str | None = None) -> list[str]:
    cmd = [
        "make", "-sf", "project_selection.mk",
        f"--eval=probe:;@printf '%s\\n' '$({var})'",
        "probe",
        f"FE8_PROJECT={project}",
    ]
    if profile is not None:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True, timeout=30)
    return res.stdout.split()


def _fnv1a_bytes(data: bytes) -> int:
    h = 2166136261
    for b in data:
        h ^= b
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def _gbagfx_to_4bpp(png_path: Path, work_dir: Path, stem: str) -> bytes:
    raw_4bpp = work_dir / f"{stem}.4bpp"
    subprocess.run([str(GBAGFX), str(png_path), str(raw_4bpp)], check=True, timeout=30)
    return raw_4bpp.read_bytes()


def _decode_4bpp_tile_row(raw_4bpp: bytes, tile_row: int) -> list[list[int]]:
    grid = [[0] * 256 for _ in range(8)]
    for tx in range(32):
        toff = (tile_row * 32 + tx) * 32
        for ty in range(8):
            for px in range(4):
                byte = raw_4bpp[toff + ty * 4 + px]
                grid[ty][tx * 8 + px * 2] = byte & 0xF
                grid[ty][tx * 8 + px * 2 + 1] = (byte >> 4) & 0xF
    return grid


def _gbagfx_compress(png_path: Path, work_dir: Path, stem: str) -> bytes:
    raw_4bpp = work_dir / f"{stem}.4bpp"
    lz_4bpp = work_dir / f"{stem}.4bpp.lz"
    subprocess.run([str(GBAGFX), str(png_path), str(raw_4bpp)], check=True, timeout=30)
    subprocess.run([str(GBAGFX), str(raw_4bpp), str(lz_4bpp)], check=True, timeout=30)
    return lz_4bpp.read_bytes()


def _arm_compile(src: Path, obj: Path, extra_flags: list[str] | None = None) -> None:
    cc = shutil.which("arm-none-eabi-gcc")
    assert cc is not None, "arm-none-eabi-gcc required"
    cmd = [
        cc,
        "-mcpu=arm7tdmi", "-mthumb", "-mthumb-interwork",
        "-std=gnu11", "-fgnu89-inline", "-ffreestanding", "-fno-builtin",
        "-DMODERN=1", "-DNONMATCHING=1", "-DBUGFIX=1",
        "-Iinclude", "-I.",
        "-Wall", "-Wextra",
        "-Werror=strict-prototypes", "-Werror=implicit-function-declaration",
        "-Werror=incompatible-pointer-types",
        "-O2", "-c", str(src), "-o", str(obj),
    ]
    if extra_flags:
        cmd.extend(extra_flags)
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        raise AssertionError(f"ARM compile failed for {src}:\n{res.stderr}")


def _read_elf_symbols(elf_path: Path) -> dict[str, int]:
    nm = subprocess.check_output(["arm-none-eabi-nm", "-n", str(elf_path)], text=True, timeout=30)
    syms: dict[str, int] = {}
    for line in nm.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            syms[parts[2]] = int(parts[0], 16)
    return syms


def _read_object_symbol_bytes(obj_path: Path, symbol_name: str) -> bytes:
    """Extract raw bytes of a defined symbol from an ELF relocatable object via readelf/objcopy."""
    readelf = subprocess.check_output(
        ["arm-none-eabi-readelf", "-s", "-W", str(obj_path)], text=True, timeout=30
    )
    sec_hdrs = subprocess.check_output(
        ["arm-none-eabi-readelf", "-S", "-W", str(obj_path)], text=True, timeout=30
    )
    sec_offsets: dict[int, int] = {}
    for line in sec_hdrs.splitlines():
        m = re.match(r"\s*\[\s*(\d+)\]\s+\S+\s+\S+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)", line)
        if m:
            sec_offsets[int(m.group(1))] = int(m.group(2), 16)
    for line in readelf.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[7] == symbol_name:
            val = int(parts[1], 16)
            size = int(parts[2], 0)
            ndx = int(parts[6])
            raw = obj_path.read_bytes()
            start = sec_offsets[ndx] + val
            return raw[start : start + size]
    raise AssertionError(f"symbol {symbol_name!r} not found in {obj_path}")


def _read_object_relocs_for_symbol(obj_path: Path, symbol_name: str) -> list[str]:
    """Return relocation target symbol names referenced within symbol_name's address range."""
    readelf_s = subprocess.check_output(
        ["arm-none-eabi-readelf", "-s", "-W", str(obj_path)], text=True, timeout=30
    )
    sym_start = sym_size = sym_sec = None
    for line in readelf_s.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[7] == symbol_name:
            sym_start = int(parts[1], 16)
            sym_size = int(parts[2], 0)
            sym_sec = int(parts[6])
            break
    assert sym_start is not None and sym_size is not None and sym_sec is not None, (
        f"symbol {symbol_name!r} missing in {obj_path}"
    )

    sec_hdrs = subprocess.check_output(
        ["arm-none-eabi-readelf", "-S", "-W", str(obj_path)], text=True, timeout=30
    )
    sec_names: dict[int, str] = {}
    for line in sec_hdrs.splitlines():
        m = re.match(r"\s*\[\s*(\d+)\]\s+(\S+)", line)
        if m:
            sec_names[int(m.group(1))] = m.group(2)
    target_sec_name = sec_names[sym_sec]

    readelf_r = subprocess.check_output(
        ["arm-none-eabi-readelf", "-r", "-W", str(obj_path)], text=True, timeout=30
    )
    in_sec = False
    targets: list[str] = []
    for line in readelf_r.splitlines():
        m = re.match(r"Relocation section '(\.rel[a]?\.\S+)'", line)
        if m:
            in_sec = m.group(1) in (f".rel{target_sec_name}", f".rela{target_sec_name}")
            continue
        if not in_sec:
            continue
        parts = line.split()
        if len(parts) >= 5 and re.fullmatch(r"[0-9a-fA-F]+", parts[0]):
            off = int(parts[0], 16)
            if sym_start <= off < sym_start + sym_size:
                targets.append(parts[4])
    return targets


class GradoTitleOpeningOpTests(unittest.TestCase):
    def test_data_aa6bfa_obj_window_tables_preserve_full_oam_entries(self) -> None:
        """TC-OPANIM-OBJWIN-001: verify modern GCC emits full OAM0_WINDOW tables in src/data/data_AA6BFA.c and negative control catches zero-length objects[0] truncation."""
        if shutil.which("arm-none-eabi-gcc") is None:
            self.skipTest("arm-none-eabi-gcc unavailable")

        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="opanim-objwin-") as td:
            work = Path(td)
            obj_path = work / "data_AA6BFA.o"
            _arm_compile(
                ROOT / "src/data/data_AA6BFA.c",
                obj_path,
                extra_flags=["-DINCBIN_U16(x)={0}"],
            )

            expected_tables = [
                ("Obj_OpanimTitleFlyInSeg2ObjWindow", 2, 14, (0x0000, 0xC000, 0x03C0), (0x8000, 0xC040, 0x03C0)),
                ("Obj_OpanimTitleFlyInSeg3ObjWindow", 7, 44, (0x4000, 0xC000, 0x03C0), (0x0020, 0x4060, 0x03C0)),
                ("Obj_OpanimTitleFlyInSeg4ObjWindow", 3, 20, (0x0000, 0xC000, 0x03C0), (0x4040, 0x8020, 0x03C0)),
                ("Obj_OpanimTitleFlyInSeg10ObjWindow", 8, 50, (0x8000, 0xC000, 0x03C0), (0x8040, 0x0030, 0x03C0)),
                ("Obj_OpanimTitleFlyInSeg9ObjWindow", 9, 56, (0x4000, 0xC000, 0x03C0), (0x4020, 0x80A0, 0x03C0)),
                ("Obj_OpanimTitleFlyInSeg12ObjWindow", 8, 52, (0x0000, 0xC000, 0x03C0), (0x0040, 0x4060, 0x03C0)),
            ]

            def _validate_oam_window_symbol(
                raw: bytes,
                exp_count: int,
                exp_size: int,
                first_entry: tuple[int, int, int],
                last_entry: tuple[int, int, int],
                sym: str,
            ) -> None:
                if len(raw) != exp_size or len(raw) < 2 + exp_count * 6:
                    raise AssertionError(
                        f"{sym}: expected {exp_size} bytes (>= {2 + exp_count * 6}), got {len(raw)}"
                    )
                (count,) = struct.unpack_from("<H", raw, 0)
                if count != exp_count:
                    raise AssertionError(f"{sym}: expected count={exp_count}, got {count}")
                entries = [struct.unpack_from("<3H", raw, 2 + idx * 6) for idx in range(exp_count)]
                if entries[0] != first_entry or entries[-1] != last_entry:
                    raise AssertionError(f"{sym}: endpoints {entries[0]}..{entries[-1]} != {first_entry}..{last_entry}")
                for idx, (oam0, _oam1, oam2) in enumerate(entries):
                    if (oam0 & 0x3F00) != 0:
                        raise AssertionError(f"{sym}[{idx}] unexpected OAM0 mode bits: 0x{oam0:04X}")
                    if oam2 != 0x03C0:
                        raise AssertionError(f"{sym}[{idx}] unexpected oam2=0x{oam2:04X}")

            for sym, exp_count, exp_size, first_e, last_e in expected_tables:
                raw = _read_object_symbol_bytes(obj_path, sym)
                _validate_oam_window_symbol(raw, exp_count, exp_size, first_e, last_e, sym)

            # Negative control: pre-fix GNU zero-length array `objects[0]` under -std=gnu11
            # silently discards all brace-initialized OAM entries down to 2 bytes!
            broken_c = work / "broken_objwin.c"
            broken_o = work / "broken_objwin.o"
            broken_c.write_text(
                "#include <stdint.h>\n"
                "struct OamObj { uint16_t a, b, c; };\n"
                "struct BrokenList { uint16_t count; struct OamObj objects[0]; } __attribute__((packed));\n"
                "const struct BrokenList gBrokenSeg2 = { 2, { {0x0000, 0xC000, 0x03C0}, {0x8000, 0xC040, 0x03C0} } };\n",
                encoding="utf-8",
            )
            broken_res = subprocess.run(
                [
                    "arm-none-eabi-gcc", "-std=gnu11", "-O2", "-mcpu=arm7tdmi", "-mthumb",
                    "-c", str(broken_c), "-o", str(broken_o),
                ],
                capture_output=True, text=True, check=True, timeout=30,
            )
            self.assertIn("excess elements in array initializer", broken_res.stderr)
            broken_raw = _read_object_symbol_bytes(broken_o, "gBrokenSeg2")
            self.assertEqual(len(broken_raw), 2)
            with self.assertRaises(AssertionError):
                _validate_oam_window_symbol(
                    broken_raw, 2, 14, (0x0000, 0xC000, 0x03C0), (0x8000, 0xC040, 0x03C0), "gBrokenSeg2"
                )

    def test_trilingual_title_banners_geometry_gbagfx_and_default_isolation(self) -> None:
        self.assertTrue(GBAGFX.is_file(), f"missing {GBAGFX}; run make -C tools/gbagfx")

        # 1. Verify EN/JA/ZH-Hans PNG geometry, modes, non-ribbon/non-credit preservation,
        # and ribbon + bottom credit replacement.
        en_stock = Image.open(ROOT / "graphics/titlescreen/title_logos.png")
        en_grado = Image.open(ROOT / "graphics/titlescreen/grado/title_logos.png")
        self.assertEqual(en_grado.size, (256, 40))
        self.assertEqual(en_grado.mode, "L")
        # Press Start and ribbon silhouette outside interior (30, 13, 177, 25) stay pixel-identical.
        self.assertEqual(en_grado.crop((208, 8, 256, 40)).tobytes(), en_stock.crop((208, 8, 256, 40)).tobytes())
        for box in ((0, 8, 208, 13), (0, 25, 208, 40), (0, 13, 30, 25), (177, 13, 208, 25)):
            self.assertEqual(en_grado.crop(box).tobytes(), en_stock.crop(box).tobytes(), f"EN box {box}")
        self.assertNotEqual(en_grado.crop((30, 13, 177, 25)).tobytes(), en_stock.crop((30, 13, 177, 25)).tobytes())
        self.assertNotEqual(en_grado.crop((0, 0, 256, 8)).tobytes(), en_stock.crop((0, 0, 256, 8)).tobytes())

        for loc in ("ja", "zh-Hans"):
            stock = Image.open(ROOT / f"graphics/localized_ui/{loc}/title/labels.png")
            grado = Image.open(ROOT / f"graphics/localized_ui/{loc}/title/grado_labels.png")
            self.assertEqual(grado.size, (256, 64), loc)
            self.assertEqual(grado.mode, "P", loc)
            self.assertEqual(grado.getpalette(), stock.getpalette(), loc)
            # CJK main-logo shadow (y=0..15), FIREEMBLEM, Press start, and ribbon silhouette stay byte-identical.
            self.assertEqual(grado.crop((0, 0, 256, 16)).tobytes(), stock.crop((0, 0, 256, 16)).tobytes(), loc)
            self.assertEqual(grado.crop((128, 24, 256, 64)).tobytes(), stock.crop((128, 24, 256, 64)).tobytes(), loc)
            for box in ((0, 24, 128, 28), (0, 41, 128, 64), (0, 28, 28, 41), (99, 28, 128, 41)):
                self.assertEqual(grado.crop(box).tobytes(), stock.crop(box).tobytes(), f"{loc} box {box}")
            # Subtitle ribbon interior and bottom credit row (y=16..23) must differ from stock FE8J/FE8CN.
            self.assertNotEqual(grado.crop((28, 28, 99, 41)).tobytes(), stock.crop((28, 28, 99, 41)).tobytes(), loc)
            self.assertNotEqual(grado.crop((0, 16, 256, 24)).tobytes(), stock.crop((0, 16, 256, 24)).tobytes(), loc)

        # 2. Verify real gbagfx 4bpp + LZ77 conversion produces valid, distinct payloads.
        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-title-gfx-") as td:
            work = Path(td)
            en_stock_lz = _gbagfx_compress(ROOT / "graphics/titlescreen/title_logos.png", work, "en_stock")
            en_grado_lz = _gbagfx_compress(ROOT / "graphics/titlescreen/grado/title_logos.png", work, "en_grado")
            self.assertEqual(en_grado_lz[0], 0x10)
            self.assertEqual(int.from_bytes(en_grado_lz[1:4], "little"), 256 * 40 // 2)
            self.assertNotEqual(en_grado_lz, en_stock_lz)

            for loc in ("ja", "zh-Hans"):
                s_lz = _gbagfx_compress(ROOT / f"graphics/localized_ui/{loc}/title/labels.png", work, f"{loc}_stock")
                g_lz = _gbagfx_compress(ROOT / f"graphics/localized_ui/{loc}/title/grado_labels.png", work, f"{loc}_grado")
                self.assertEqual(g_lz[0], 0x10, loc)
                self.assertEqual(int.from_bytes(g_lz[1:4], "little"), 256 * 64 // 2, loc)
                self.assertNotEqual(g_lz, s_lz, loc)

        # 3. Verify project wiring & strict default/reference negative control.
        expected_repls = {
            "src/data/data_titlescreen.c=examples/restoration-of-grado/providers/data_titlescreen.c",
            "src/data/localized_ui_graphics.c=examples/restoration-of-grado/providers/localized_ui_graphics.c",
            "src/data/data_opanim_gfx.c=examples/restoration-of-grado/providers/data_opanim_gfx.c",
            "src/gamecontrol.c=examples/restoration-of-grado/providers/gamecontrol.c",
            "src/opinfo.c=examples/restoration-of-grado/providers/opinfo.c",
        }
        removed_cut_repls = {
            "src/data/opanim.c=examples/restoration-of-grado/providers/data_opanim.c",
            "src/opanim-main.c=examples/restoration-of-grado/providers/opanim-main.c",
        }
        self.assertFalse((GRADO_DIR / "providers/data_opanim.c").exists())
        self.assertFalse((GRADO_DIR / "providers/opanim-main.c").exists())
        for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
            repls = set(_eval_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", prof))
            self.assertTrue(expected_repls.issubset(repls), f"missing replacements in {prof}")
            self.assertTrue(removed_cut_repls.isdisjoint(repls), f"custom opanim override still wired in {prof}")

        default_repls = set(_eval_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "default"))
        ref_repls = set(_eval_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", "reference"))
        self.assertTrue(expected_repls.isdisjoint(default_repls))
        self.assertTrue(expected_repls.isdisjoint(ref_repls))

    def test_trilingual_title_credit_strip_palette_oam_bounds_and_parity(self) -> None:
        """TC-GRADO-TITLE-CREDIT-001: verify 4bpp palette indices, OAM bounds, centering, and EN/JA/ZH-Hans parity."""
        self.assertTrue(GBAGFX.is_file(), f"missing {GBAGFX}; run make -C tools/gbagfx")

        # (locale, grado_png, stock_png, tile_row, screen_base_x, oam_max_width)
        specs = [
            (
                "en",
                ROOT / "graphics/titlescreen/grado/title_logos.png",
                ROOT / "graphics/titlescreen/title_logos.png",
                0,
                4,
                232,  # gSprite_Title_CopyrightInfo: 7x(32x8) + 1x(8x8)
            ),
            (
                "ja",
                ROOT / "graphics/localized_ui/ja/title/grado_labels.png",
                ROOT / "graphics/localized_ui/ja/title/labels.png",
                2,
                16,
                200,  # sLocalizedUiTitleCopyright: 6x(32x8) + 1x(8x8)
            ),
            (
                "zh-Hans",
                ROOT / "graphics/localized_ui/zh-Hans/title/grado_labels.png",
                ROOT / "graphics/localized_ui/zh-Hans/title/labels.png",
                2,
                16,
                200,  # sLocalizedUiTitleCopyright: 6x(32x8) + 1x(8x8)
            ),
        ]
        allowed_indices = {0, 11, 14, 15}
        screen_strips: dict[str, list[list[int]]] = {}

        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-credit-4bpp-") as td:
            work = Path(td)
            for loc, grado_png, stock_png, tile_row, base_x, oam_w in specs:
                g_4bpp = _gbagfx_to_4bpp(grado_png, work, f"{loc}_g")
                s_4bpp = _gbagfx_to_4bpp(stock_png, work, f"{loc}_s")
                g_grid = _decode_4bpp_tile_row(g_4bpp, tile_row)
                s_grid = _decode_4bpp_tile_row(s_4bpp, tile_row)

                self.assertNotEqual(g_grid, s_grid, f"{loc}: credit strip still matches stock")
                used = {v for row in g_grid for v in row}
                self.assertEqual(used, allowed_indices, f"{loc}: unexpected 4bpp indices {sorted(used)}")

                # Top and bottom rows (y=0, y=7) hold only transparent (0) or dark outline (15).
                for edge_y in (0, 7):
                    self.assertTrue(
                        set(g_grid[edge_y]).issubset({0, 15}),
                        f"{loc}: non-outline pixel on credit edge y={edge_y}",
                    )
                    self.assertIn(15, g_grid[edge_y], f"{loc}: missing outline on y={edge_y}")

                # All non-zero pixels stay strictly inside the locale's OAM copyright sprite width.
                nz_x = [x for row in g_grid for x, v in enumerate(row) if v != 0]
                self.assertTrue(nz_x, f"{loc}: empty credit strip")
                min_x, max_x = min(nz_x), max(nz_x)
                self.assertGreaterEqual(min_x, 0, loc)
                self.assertLess(max_x, oam_w, f"{loc}: credit pixel clips past OAM width {oam_w}: max_x={max_x}")

                # Exact frozen 176px centered footprint on the 240px GBA screen (x=32..207).
                scr_min_x = base_x + min_x
                scr_max_x = base_x + max_x
                self.assertEqual(
                    (scr_min_x, scr_max_x),
                    (32, 207),
                    f"{loc}: credit strip screen bounds must be exact [32..207] (176px), got [{scr_min_x}..{scr_max_x}]",
                )

                # Project into 240x8 GBA screen coordinates for exact cross-locale visual parity.
                scr = [[0] * 240 for _ in range(8)]
                for y in range(8):
                    for x in range(oam_w):
                        sx = base_x + x
                        if 0 <= sx < 240:
                            scr[y][sx] = g_grid[y][x]
                screen_strips[loc] = scr

        self.assertEqual(screen_strips["en"], screen_strips["ja"], "EN vs JA screen credit mismatch")
        self.assertEqual(screen_strips["en"], screen_strips["zh-Hans"], "EN vs ZH-Hans screen credit mismatch")

        # Stable canonical 4bpp bitmap oracle for the exact 176x8
        # "© 2026 laqieer / fireemblem8-expansion" strip at screen_x=32..207,
        # ensuring wording/glyph regressions fail instead of matching only shape/palette.
        expected_credit_4bpp_sha256 = (
            "b822fb1a09d528c91ed53dbf4e6b8eb41f447871aef36ac17bd567e38568a911"
        )
        canonical_strip = bytes(
            screen_strips["en"][y][sx] for y in range(8) for sx in range(32, 208)
        )
        self.assertEqual(
            hashlib.sha256(canonical_strip).hexdigest(),
            expected_credit_4bpp_sha256,
            "decoded 176x8 4bpp credit bitmap drifted from canonical '© 2026 laqieer / fireemblem8-expansion' oracle",
        )
        # Negative control: mutating a single pixel invalidates the content oracle.
        tampered = bytearray(canonical_strip)
        tampered[0] ^= 0x0F
        self.assertNotEqual(
            hashlib.sha256(bytes(tampered)).hexdigest(),
            expected_credit_4bpp_sha256,
        )

    def test_opening_class_reel_and_face_montage_providers_and_stock_control(self) -> None:
        if shutil.which("arm-none-eabi-gcc") is None:
            self.skipTest("arm-none-eabi-gcc unavailable")

        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-op-arm-") as td:
            work = Path(td)
            # 1. Compile Grado & stock opinfo.c and verify real Class Set 0 entries.
            grado_opinfo_o = work / "grado_opinfo.o"
            stock_opinfo_o = work / "stock_opinfo.o"
            _arm_compile(GRADO_DIR / "providers/opinfo.c", grado_opinfo_o)
            _arm_compile(ROOT / "src/opinfo.c", stock_opinfo_o)

            def _decode_class_set_0(obj: Path) -> tuple[list[int], set[int]]:
                reel_data = _read_object_symbol_bytes(obj, "gClassReelData")
                lut_offsets = _read_object_symbol_bytes(obj, "sClassReelClassSetLut")
                # Read pointer relocations of gClassReelOrderedLut in exact slot order
                readelf_r = subprocess.check_output(
                    ["arm-none-eabi-readelf", "-r", "-W", str(obj)], text=True, timeout=30
                )
                # Also decode pointer addends stored directly in .data for gClassReelOrderedLut
                ord_bytes = _read_object_symbol_bytes(obj, "gClassReelOrderedLut")
                slot_count = len(ord_bytes) // 4
                class_ids_all: list[int | None] = []
                for i in range(slot_count):
                    addend = struct.unpack_from("<I", ord_bytes, i * 4)[0]
                    # NULL terminator has no relocation and 0 addend (last entry)
                    if i == slot_count - 1 and addend == 0:
                        class_ids_all.append(None)
                    else:
                        # struct ClassReelEnt is 20 bytes (0x14); classId is byte +5
                        class_ids_all.append(reel_data[addend + 5])
                start0 = lut_offsets[0]
                set0 = [cid for cid in class_ids_all[start0:] if cid is not None]
                all_present = {cid for cid in class_ids_all if cid is not None}
                return set0, all_present

            grado_set0, grado_all = _decode_class_set_0(grado_opinfo_o)
            stock_set0, stock_all = _decode_class_set_0(stock_opinfo_o)

            self.assertEqual(
                grado_set0,
                [
                    CLASS_RECRUIT,
                    CLASS_GREAT_KNIGHT,
                    CLASS_CLERIC,
                    CLASS_SHAMAN,
                    CLASS_WYVERN_RIDER,
                    CLASS_PALADIN,
                    CLASS_GENERAL,
                    CLASS_SOLDIER,
                    CLASS_MAGE_KNIGHT_F,
                    CLASS_SUMMONER,
                    CLASS_WYVERN_LORD,
                ],
            )
            for vanilla_lord in (
                CLASS_EIRIKA_LORD,
                CLASS_EPHRAIM_LORD,
                CLASS_EIRIKA_MASTER_LORD,
                CLASS_EPHRAIM_MASTER_LORD,
            ):
                self.assertNotIn(vanilla_lord, grado_all)
            # Negative control: stock FE8 Class Set 0 still opens with Eirika Lord.
            self.assertEqual(stock_set0[0], CLASS_EIRIKA_LORD)
            self.assertIn(CLASS_EIRIKA_LORD, stock_all)

            # 2. Compile stock src/opanim-main.c (shared by Grado & default) and verify
            # all 12 official Face Montage groups and OAM window references remain intact,
            # while Grado's data_opanim_gfx.c supplies Grado's replacement portraits.
            stock_opanim_o = work / "stock_opanim.o"
            _arm_compile(ROOT / "src/opanim-main.c", stock_opanim_o)

            stock_begin_refs = set(_read_object_relocs_for_symbol(stock_opanim_o, "OpAnimFaceMontageBegin"))
            self.assertTrue(
                {"Img_OpAnimFaceRennac", "Img_OpAnimFaceLArachel", "Img_OpAnimFaceDozla"}.issubset(stock_begin_refs)
            )
            stock_seg2_refs = set(_read_object_relocs_for_symbol(stock_opanim_o, "OpAnimFaceMontageEwanGroup"))
            self.assertTrue(
                {"Img_OpAnimFaceEwan", "Img_OpAnimFaceTethys", "Img_OpAnimFaceGerik", "Img_OpAnimFaceMarisa"}.issubset(
                    stock_seg2_refs
                )
            )
            stock_seg7_refs = set(_read_object_relocs_for_symbol(stock_opanim_o, "OpAnimFaceMontageKnollGroup"))
            self.assertTrue(
                {"Img_OpAnimFaceKnoll", "Img_OpAnimFaceCormag", "Img_OpAnimFaceAmelia", "Img_OpAnimFaceNatasha"}.issubset(
                    stock_seg7_refs
                )
            )
            stock_seg9_refs = set(_read_object_relocs_for_symbol(stock_opanim_o, "OpAnimFaceMontageDuesselGroup"))
            self.assertTrue(
                {"Img_OpAnimFaceDuessel", "Img_OpAnimFaceSelena", "Img_OpAnimFaceGlen"}.issubset(stock_seg9_refs)
            )
            stock_finale_refs = set(_read_object_relocs_for_symbol(stock_opanim_o, "OpAnimFaceMontageLyonGroup"))
            self.assertTrue({"Img_OpAnimFaceLyon", "Img_OpAnimFaceVigarde"}.issubset(stock_finale_refs))

    def test_grado_uncut_op_movie_graphics_and_lord_names_invariants(self) -> None:
        """TC-GRADO-OP-MOVIE-SYNC-001: verify 8-hero 11-bank palettes, VRAM tile budgets, Blur2 +0x100 safety, BG_HOFS windows, 11 Face Montage OAM window portraits, and Duessel/Amelia 1D OAM name sprites."""
        self.assertTrue(GBAGFX.is_file(), f"missing {GBAGFX}; run make -C tools/gbagfx")
        grado_op_dir = ROOT / "graphics/op_anim/grado"

        def _validate_single_256x160(raw_4bpp: bytes, raw_map: bytes, label: str) -> tuple[int, int]:
            self.assertEqual(len(raw_4bpp), 8192, label)
            self.assertEqual(len(raw_map), 1280, label)
            # Tile 0 must be all-zero transparent for bank-15 silhouette shadow and Blur2 +0x100.
            if raw_4bpp[:32] != bytes(32):
                raise AssertionError(f"{label}: tile 0 is not all-zero transparent")
            entries = struct.unpack("<640H", raw_map)
            min_px, max_px = 256, -1
            for idx, e in enumerate(entries):
                tid = e & 0x3FF
                hf = (e >> 10) & 1
                pal = (e >> 12) & 0xF
                # Must stay <= 255 so Blur2 dst[i] += 0x100 never carries into HFLIP bit 10!
                if tid > 255:
                    raise AssertionError(f"{label}: tile index {tid} exceeds 255")
                if pal > 10:
                    raise AssertionError(f"{label}: palette bank {pal} exceeds 10")
                if tid != 0:
                    tx = idx % 32
                    toff = tid * 32
                    for py in range(8):
                        for pxi in range(8):
                            sx = 7 - pxi if hf else pxi
                            b = raw_4bpp[toff + py * 4 + (sx // 2)]
                            c = (b >> 4) & 0xF if (sx & 1) else (b & 0xF)
                            if c != 0:
                                x = tx * 8 + pxi
                                min_px = min(min_px, x)
                                max_px = max(max_px, x)
            self.assertLessEqual(min_px, max_px, f"{label}: completely empty map")
            return min_px, max_px

        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-op-gfx-") as td:
            work = Path(td)
            # 1. Verify all 8 (Core 5 + Original 3: Vera, Perrin, Reva) 11-bank (176-color = 352-byte) palettes.
            for who in ("Duessel", "Amelia", "Cormag", "Vera", "Knoll", "Natasha", "Perrin", "Reva"):
                pal_src = grado_op_dir / f"OpAnim{who}.pal"
                gbapal = work / f"OpAnim{who}.gbapal"
                subprocess.run([str(GBAGFX), str(pal_src), str(gbapal)], check=True, timeout=30)
                pal_bytes = gbapal.read_bytes()
                self.assertEqual(len(pal_bytes), 352, who)
                u16s = struct.unpack("<176H", pal_bytes)
                for b in range(11):
                    self.assertEqual(u16s[b * 16], 0x7C1F, f"{who} bank {b} index 0 must be 0x7C1F")
                opaque_unique = {u16s[b * 16 + c] for b in range(11) for c in range(1, 16)}
                self.assertGreaterEqual(len(opaque_unique), 35, f"{who}: insufficient BGR555 color richness")

            # 2. Verify Lord single-sheet full-body + progressive horizontal motion-blur sets.
            for who, exp_max_px in (("Duessel", 124), ("Amelia", 112)):
                spans: list[int] = []
                for suffix in ("", "Blur1", "Blur2", "Blur3"):
                    stem = f"OpAnim{who}{suffix}"
                    b4 = _gbagfx_to_4bpp(grado_op_dir / f"{stem}.png", work, stem)
                    bm = (grado_op_dir / f"{stem}.map.bin").read_bytes()
                    min_px, max_px = _validate_single_256x160(b4, bm, stem)
                    if suffix == "":
                        self.assertLessEqual(max_px, exp_max_px, f"{stem} overflows split-screen silhouette half")
                    spans.append(max_px - min_px)
                self.assertLess(spans[0], spans[1], f"{who} Blur1 must widen Full: {spans}")
                self.assertLess(spans[1], spans[2], f"{who} Blur2 must widen Blur1: {spans}")
                self.assertLess(spans[2], spans[3], f"{who} Blur3 must widen Blur2: {spans}")

                # Negative control: non-zero tile 0 or tid > 255 in Blur2 must fail validation.
                bad_4bpp = b"\x11" + bytes(8191)
                with self.assertRaises(AssertionError):
                    _validate_single_256x160(bad_4bpp, (grado_op_dir / f"OpAnim{who}Blur2.map.bin").read_bytes(), "bad_tile0")
                bad_map = struct.pack("<640H", 256, *([0] * 639))
                with self.assertRaises(AssertionError):
                    _validate_single_256x160(
                        _gbagfx_to_4bpp(grado_op_dir / f"OpAnim{who}Blur2.png", work, f"{who}_nc"),
                        bad_map,
                        "bad_tid256",
                    )

            # 3. Verify all 5 dual-sheet 512x160 close-up & scroll-in pairs and BG_HOFS windows
            # using actual decoded non-transparent 4bpp tile bytes (plus all-transparent negative control).
            def _validate_dual_512x160(
                b1_bytes: bytes,
                b2_bytes: bytes,
                m1_raw: bytes,
                m2_raw: bytes,
                min_col: int,
                max_col: int,
                label: str,
            ) -> None:
                self.assertEqual(len(b1_bytes), 8192, label)
                self.assertEqual(len(b2_bytes), 8192, label)
                self.assertEqual(len(m1_raw), 1280, label)
                self.assertEqual(len(m2_raw), 1280, label)
                if b1_bytes[:32] != bytes(32):
                    raise AssertionError(f"{label}: sheet 1 tile 0 must be transparent")
                comb_4bpp = b1_bytes + b2_bytes
                m1_u16 = struct.unpack("<640H", m1_raw)
                m2_u16 = struct.unpack("<640H", m2_raw)
                occupied_cols: set[int] = set()
                for half_idx, entries in ((0, m1_u16), (32, m2_u16)):
                    for i, e in enumerate(entries):
                        tid = e & 0x3FF
                        pal = (e >> 12) & 0xF
                        if tid > 511:
                            raise AssertionError(f"{label}: tile index {tid} exceeds 511")
                        if pal > 10:
                            raise AssertionError(f"{label}: palette bank {pal} exceeds 10")
                        if tid != 0 and any(comb_4bpp[tid * 32 : (tid + 1) * 32]):
                            occupied_cols.add(half_idx + (i % 32))
                if not any(min_col <= c <= max_col for c in occupied_cols):
                    raise AssertionError(
                        f"{label}: no non-transparent 4bpp tiles inside active BG_HOFS columns {min_col}..{max_col}"
                    )

            dual_specs = [
                ("OpAnimDuesselClose1", "OpAnimDuesselClose2", 21, 38),  # src_x=168..312 -> screen left
                ("OpAnimAmeliaClose1", "OpAnimAmeliaClose2", 2, 24),     # src_x=0..200   -> screen right
                ("OpAnimCormag", "OpAnimCormag2", 0, 24),                # src_x=0..232   -> screen left
                ("OpAnimVera", "OpAnimVera2", 4, 25),                    # src_x=0..208   -> screen right
                ("OpAnimKnoll", "OpAnimKnoll2", 4, 28),                  # src_x=48..280  -> screen left
                ("OpAnimNatasha", "OpAnimNatasha2", 4, 25),              # src_x=0..208   -> screen right
                ("OpAnimPerrin", "OpAnimPerrin2", 2, 24),                # src_x=16..248  -> screen left
                ("OpAnimReva", "OpAnimReva2", 4, 25),                    # src_x=0..208   -> screen right
            ]
            for s1, s2, req_min_col, req_max_col in dual_specs:
                b1 = _gbagfx_to_4bpp(grado_op_dir / f"{s1}.png", work, s1)
                b2 = _gbagfx_to_4bpp(grado_op_dir / f"{s2}.png", work, s2)
                m1_raw = (grado_op_dir / f"{s1}.map.bin").read_bytes()
                m2_raw = (grado_op_dir / f"{s2}.map.bin").read_bytes()
                _validate_dual_512x160(b1, b2, m1_raw, m2_raw, req_min_col, req_max_col, s1)
                # Negative control: all-transparent 4bpp tile sheets with non-zero map IDs must fail!
                with self.assertRaises(AssertionError):
                    _validate_dual_512x160(
                        bytes(8192), bytes(8192), m1_raw, m2_raw, req_min_col, req_max_col, f"{s1}_all_transparent_nc"
                    )

            # 3b. Verify all 11 second-half OpAnimFace* (Img + Pal + Shadow) replacements fit strictly
            # inside their target segment's OAM0_WINDOW geometry in Obj_OpanimClassReelUnitSprite 1D layout.
            face_oam_subsprites = [
                (0, 0, 8, 8, 0),
                (64, 0, 4, 8, 64),
                (0, 64, 4, 2, 96),
                (32, 64, 4, 2, 104),
                (64, 64, 4, 2, 112),
            ]

            def _decode_opanim_face_96x80(raw_4bpp: bytes) -> list[list[int]]:
                self.assertEqual(len(raw_4bpp), 3840)
                grid = [[0] * 96 for _ in range(80)]
                for x0, y0, tw, th, base_t in face_oam_subsprites:
                    for ty in range(th):
                        for tx in range(tw):
                            tid = base_t + ty * tw + tx
                            for py in range(8):
                                for pxi in range(8):
                                    b = raw_4bpp[tid * 32 + py * 4 + (pxi // 2)]
                                    grid[y0 + ty * 8 + py][x0 + tx * 8 + pxi] = (b >> 4) & 0xF if (pxi & 1) else (b & 0xF)
                return grid

            def _validate_face_window_bounds(
                grid: list[list[int]],
                win_x0: int,
                win_x1: int,
                win_y0: int,
                win_y1: int,
                dx: int,
                dy: int,
                label: str,
            ) -> None:
                nz = [(x, y) for y in range(80) for x in range(96) if grid[y][x] != 0]
                if len(nz) < 800:
                    raise AssertionError(f"{label}: too few opaque pixels ({len(nz)})")
                for x, y in nz:
                    rx = x + dx
                    ry = y + dy
                    if not (win_x0 <= rx <= win_x1 and win_y0 <= ry <= win_y1):
                        raise AssertionError(
                            f"{label}: pixel at ({x},{y}) + ({dx},{dy}) -> ({rx},{ry}) "
                            f"overflows OAM0_WINDOW [{win_x0}..{win_x1}, {win_y0}..{win_y1}]"
                        )

            # Exact (win_x0, win_x1, win_y0, win_y1) in portrait-origin coordinates from src/opanim-main.c;
            # every shadow sprite is rendered by PutSpriteExt at (portrait_x + 4, portrait_y) (dx=4, dy=0).
            face_window_specs = [
                ("Ingrid", 0, 95, 24, 71),
                ("Halric", -24, 87, 24, 71),
                ("Reva", 8, 119, 24, 71),
                ("Vera", 16, 79, 0, 79),
                ("Odo", 16, 79, 0, 79),
                ("Rein", 16, 79, 0, 79),
                ("Elna", 16, 79, 0, 79),
                ("Weiss", -24, 87, 24, 71),
                ("Falk", 20, 75, 0, 79),
                ("Perrin", 20, 75, 0, 79),
                ("Roderich", 20, 75, 0, 79),
            ]
            for who, wx0, wx1, wy0, wy1 in face_window_specs:
                f_4bpp = _gbagfx_to_4bpp(grado_op_dir / f"OpAnimFace{who}.png", work, f"face_{who}")
                sh_4bpp = _gbagfx_to_4bpp(grado_op_dir / f"OpAnimFace{who}Shadow.png", work, f"facesh_{who}")
                f_gbapal = work / f"face_{who}.gbapal"
                subprocess.run([str(GBAGFX), str(grado_op_dir / f"OpAnimFace{who}.pal"), str(f_gbapal)], check=True, timeout=30)
                self.assertEqual(len(f_gbapal.read_bytes()), 32, who)
                f_grid = _decode_opanim_face_96x80(f_4bpp)
                sh_grid = _decode_opanim_face_96x80(sh_4bpp)
                _validate_face_window_bounds(f_grid, wx0, wx1, wy0, wy1, 0, 0, f"OpAnimFace{who}")
                _validate_face_window_bounds(sh_grid, wx0, wx1, wy0, wy1, 4, 0, f"OpAnimFace{who}Shadow")
                # Negative control 1: portrait pixel outside [wx0..wx1, wy0..wy1] must fail dx=0!
                bad_f = [row[:] for row in f_grid]
                bad_fx = 0 if wx0 > 0 else 95
                bad_fy = 0 if wy0 > 0 else 79
                if wx0 > 0 or wy0 > 0 or wx1 < 95:
                    bad_f[bad_fy][bad_fx] = 1
                    with self.assertRaises(AssertionError):
                        _validate_face_window_bounds(bad_f, wx0, wx1, wy0, wy1, 0, 0, f"OpAnimFace{who}_nc")
                # Negative control 2: shadow pixel inside unshifted portrait right edge (x = wx1 <= 95)
                # MUST fail when validated with the renderer's +4px shadow translation (wx1 + 4 > wx1)!
                if wx1 <= 95:
                    bad_sh = [row[:] for row in sh_grid]
                    bad_sh[wy0][wx1] = 1
                    with self.assertRaises(AssertionError):
                        _validate_face_window_bounds(bad_sh, wx0, wx1, wy0, wy1, 4, 0, f"OpAnimFace{who}Shadow_dx4_nc")

            # 4. Verify 68-tile 1D OAM name sprite sheet (Duessel 80x16 & Amelia 56x16, blur + sharp).
            grado_name_4bpp = _gbagfx_to_4bpp(grado_op_dir / "duessel_amelia_name.png", work, "grado_names")
            stock_name_4bpp = _gbagfx_to_4bpp(ROOT / "graphics/op_anim/eph_eirika_name.png", work, "stock_names")
            self.assertEqual(len(grado_name_4bpp), 2176)
            self.assertNotEqual(grado_name_4bpp, stock_name_4bpp)

            def _decode_1d_oam(raw: bytes, local_base: int, shapes: list[tuple[int, int, int, int]]) -> list[list[int]]:
                w = sum(s[1] * 8 for s in shapes)
                grid = [[0] * w for _ in range(16)]
                for xoff, wt, ht, dt in shapes:
                    for ty in range(ht):
                        for tx in range(wt):
                            tid = local_base + dt + ty * wt + tx
                            for py in range(8):
                                for pxi in range(8):
                                    b = raw[tid * 32 + py * 4 + (pxi // 2)]
                                    grid[ty * 8 + py][xoff + tx * 8 + pxi] = (b >> 4) & 0xF if (pxi & 1) else (b & 0xF)
                return grid

            eph_shapes = [(0, 4, 2, 0), (32, 4, 2, 8), (64, 2, 2, 16)]
            eir_shapes = [(0, 4, 2, 0), (32, 2, 2, 8), (48, 1, 2, 12)]
            d_blur = _decode_1d_oam(grado_name_4bpp, 0, eph_shapes)
            d_sharp = _decode_1d_oam(grado_name_4bpp, 20, eph_shapes)
            a_blur = _decode_1d_oam(grado_name_4bpp, 40, eir_shapes)
            a_sharp = _decode_1d_oam(grado_name_4bpp, 54, eir_shapes)
            for lbl, g in (("Duessel blur", d_blur), ("Duessel sharp", d_sharp), ("Amelia blur", a_blur), ("Amelia sharp", a_sharp)):
                used = {v for row in g for v in row if v != 0}
                self.assertTrue(used, f"{lbl} empty")
                self.assertIn(15, used | {14}, f"{lbl} missing dark outline")
            # Sharp frames must carry pure-white core pixels (index 1) and align flush to their split lines.
            d_xs = [x for row in d_sharp for x, v in enumerate(row) if v != 0]
            a_xs = [x for row in a_sharp for x, v in enumerate(row) if v != 0]
            self.assertIn(1, {v for row in d_sharp for v in row})
            self.assertIn(1, {v for row in a_sharp for v in row})
            self.assertGreaterEqual(max(d_xs), 74, f"Duessel sharp should align flush near x=80: {max(d_xs)}")
            self.assertLessEqual(min(a_xs), 4, f"Amelia sharp should align flush near x=0: {min(a_xs)}")

    def test_opening_cleanup_bypasses_opsubtitle_and_restores_uncut_opanim_with_stock_controls(self) -> None:
        if shutil.which("arm-none-eabi-gcc") is None:
            self.skipTest("arm-none-eabi-gcc unavailable")

        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-op-clean-arm-") as td:
            work = Path(td)
            # 1. GameCtrlStartIntroMonologue bypasses StartIntroMonologue in Grado,
            # while stock src/gamecontrol.c (used by default & reference) retains it.
            grado_gc_o = work / "grado_gamecontrol.o"
            stock_gc_o = work / "stock_gamecontrol.o"
            _arm_compile(GRADO_DIR / "providers/gamecontrol.c", grado_gc_o)
            _arm_compile(ROOT / "src/gamecontrol.c", stock_gc_o)

            grado_mono_refs = set(_read_object_relocs_for_symbol(grado_gc_o, "GameCtrlStartIntroMonologue"))
            stock_mono_refs = set(_read_object_relocs_for_symbol(stock_gc_o, "GameCtrlStartIntroMonologue"))
            grado_gc_script_refs = set(_read_object_relocs_for_symbol(grado_gc_o, "gProcScr_GameControl"))
            self.assertNotIn("StartIntroMonologue", grado_mono_refs)
            self.assertIn("GameCtrlStartIntroMonologue", grado_gc_script_refs)
            self.assertNotIn("GradoNative_GameCtrlStartIntroMonologue", grado_gc_script_refs)
            # Negative control: stock GameCtrlStartIntroMonologue still invokes StartIntroMonologue.
            self.assertIn("StartIntroMonologue", stock_mono_refs)

            # 2. Grado uses stock uncut src/data/opanim.c and stock src/opanim-main.c
            # (preserving all 8 cut-in beats, GatherUnits, all 12 official Face Montage
            # segments, BlendOut, FadeToWhite, and PROC_LABEL(99)) paired with Grado's
            # providers/data_opanim_gfx.c.
            stock_data_opanim_o = work / "stock_data_opanim.o"
            stock_opanim_main_o = work / "stock_opanim_main.o"
            _arm_compile(ROOT / "src/data/opanim.c", stock_data_opanim_o)
            _arm_compile(ROOT / "src/opanim-main.c", stock_opanim_main_o)

            stock_scr_refs = set(_read_object_relocs_for_symbol(stock_data_opanim_o, "ProcScr_OpAnim"))
            self.assertTrue(UNCUT_OPANIM_SCRIPT_RELOCS.issubset(stock_scr_refs))
            self.assertTrue(set(OPANIM_TITLE_FLYIN_SEG_SYMBOLS).issubset(stock_scr_refs))
            scr_bytes = _read_object_symbol_bytes(stock_data_opanim_o, "ProcScr_OpAnim")
            self.assertEqual(len(scr_bytes) % 8, 0)
            cmds = [struct.unpack_from("<HHI", scr_bytes, off) for off in range(0, len(scr_bytes), 8)]
            self.assertIn((0x0B, 99, 0), cmds, "PROC_LABEL(99) missing from ProcScr_OpAnim")
            self.assertEqual(cmds[-1], (0x00, 0, 0), "PROC_END missing from ProcScr_OpAnim")

            opanim_main_syms = _read_elf_symbols(stock_opanim_main_o)
            for seg_sym in OPANIM_TITLE_FLYIN_SEG_SYMBOLS:
                self.assertIn(seg_sym, opanim_main_syms)

    def test_sequel_worldmap_op_narration_glyphs_widths_and_bytecode(self) -> None:
        text_dir = GRADO_DIR / "text"
        bdoc = json.loads((text_dir / "bindings.json").read_text(encoding="utf-8"))
        seg = next(s for s in bdoc["segments"] if s["segment_id"] == "SCN-WM-PROLOGUE-OP")
        self.assertEqual(seg["macro"], "GRADO_MSG_SCN_WM_PROLOGUE_OP")
        self.assertEqual(seg["renderer"], "talk_dialogue_240")
        self.assertEqual(seg["continuations"], 4)
        self.assertEqual(seg["speakers"], ["NARRATION"])

        en_talk = load_width_metrics(ROOT, locale="en", style="talk").ascii_widths
        cjk_talk: dict[str, dict[int, int]] = {}
        for loc in ("ja", "zh-Hans"):
            cp_raw = (ROOT / f"graphics/fonts/grado/{loc}.talk.codepoints.u32le").read_bytes()
            w_raw = (ROOT / f"graphics/fonts/grado/{loc}.talk.widths.u8").read_bytes()
            cps = struct.unpack(f"<{len(w_raw)}I", cp_raw)
            cjk_talk[loc] = {cp: int(w) for cp, w in zip(cps, w_raw)}

        for loc in ("en", "ja", "zh-Hans"):
            cat = json.loads((text_dir / f"catalog.{loc}.json").read_text(encoding="utf-8"))
            txt = cat["strings"]["SCN-WM-PROLOGUE-OP"]
            self.assertEqual(txt.count("[BreakTalk]"), 4, loc)
            self.assertTrue(txt.endswith("[A][X]"), loc)
            # In TALK_FLAG_7 World Map sprite mode, every [NL2] consumes the next byte
            # (src/scene.c CHFE_L_2NL), so every [NL2] MUST be paired as [NL2][NL].
            self.assertEqual(txt.count("[NL2]"), txt.count("[NL2][NL]"), f"{loc}: bare [NL2] corrupts TALK_FLAG_7 stream")
            clean = re.sub(r"\[(?:A|X|BreakTalk)\]", "", txt)
            for line in (l for l in re.split(r"\[NL2?\]", clean) if l):
                px = 0
                for ch in line:
                    cp = ord(ch)
                    if cp < 128:
                        px += en_talk[cp]
                    else:
                        self.assertIn(cp, cjk_talk[loc], f"{loc}: missing talk glyph U+{cp:04X} ({ch})")
                        px += cjk_talk[loc][cp]
                self.assertLessEqual(px, 212, f"{loc} line exceeds 212px WM box: {px}px {line!r}")

        # Compile static_guide_worldmap.c both with stock msg.h (negative control) and Grado msg.h.
        if shutil.which("arm-none-eabi-gcc") is not None:
            with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-wm-arm-") as td:
                work = Path(td)
                stock_wm_o = work / "stock_wm.o"
                grado_wm_o = work / "grado_wm.o"
                _arm_compile(GRADO_DIR / "src/static_guide_worldmap.c", stock_wm_o)
                _arm_compile(
                    GRADO_DIR / "src/static_guide_worldmap.c",
                    grado_wm_o,
                    extra_flags=["-DGRADO_MSG_SCN_WM_PROLOGUE_OP=0x1141"],
                )
                stock_scr = _read_object_symbol_bytes(stock_wm_o, "EventScrWM_Prologue_Beginning")
                grado_scr = _read_object_symbol_bytes(grado_wm_o, "EventScrWM_Prologue_Beginning")
                self.assertNotEqual(grado_scr, stock_scr)

                def _parse_wm_script(blob: bytes) -> dict[str, object]:
                    off = 0
                    spawn_lords: list[tuple[int, int]] = []
                    wm_texts: list[int] = []
                    portrait_events: list[tuple[int, int]] = []
                    textcont = 0
                    textend = 0
                    stall_since_portrait = 999
                    min_portrait_gap = 999
                    while off + 4 <= len(blob):
                        hdr = struct.unpack_from("<H", blob, off)[0]
                        opcode = hdr >> 8
                        cmd_len = ((hdr >> 4) & 0xF) * 2
                        assert cmd_len >= 4 and off + cmd_len <= len(blob)
                        if opcode == 0x0E:  # EV_CMD_STALL (STAL)
                            stall_since_portrait += struct.unpack_from("<H", blob, off + 2)[0]
                        elif opcode == 0xC3:  # EV_CMD_WM_SPAWNLORD: (hdr, 0), (wm_uid, pid), (node, 0)
                            char_id = struct.unpack_from("<H", blob, off + 6)[0]
                            node_id = struct.unpack_from("<H", blob, off + 8)[0]
                            spawn_lords.append((char_id, node_id))
                        elif opcode in (0xC4, 0xC5):  # EV_CMD_WM_SHOWPORTRAIT / EV_CMD_WM_CLEARPORTRAIT
                            if portrait_events:
                                min_portrait_gap = min(min_portrait_gap, stall_since_portrait)
                            portrait_events.append((opcode, stall_since_portrait))
                            stall_since_portrait = 0
                        elif opcode == 0xC6:  # EV_CMD_WM_TEXT
                            msg_id = struct.unpack_from("<H", blob, off + 2)[0] | struct.unpack_from("<H", blob, off + 4)[0]
                            wm_texts.append(msg_id)
                        elif opcode == 0x1C:  # EV_CMD_CONTINUETEXT (TEXTCONT)
                            textcont += 1
                        elif opcode == 0x1D:  # EV_CMD_ENDTEXT (TEXTEND)
                            textend += 1
                        off += cmd_len
                    return {
                        "spawn_lords": spawn_lords,
                        "wm_texts": wm_texts,
                        "textcont": textcont,
                        "textend": textend,
                        "portrait_count": len(portrait_events),
                        "min_portrait_gap": min_portrait_gap,
                    }

                grado_ops = _parse_wm_script(grado_scr)
                stock_ops = _parse_wm_script(stock_scr)
                self.assertEqual(grado_ops["spawn_lords"], [(CHARACTER_AMELIA, WM_NODE_BORDER_MULAN)])
                self.assertEqual(grado_ops["wm_texts"], [0x1141])
                self.assertEqual(grado_ops["textcont"], 4)
                self.assertEqual(grado_ops["textend"], 5)
                self.assertEqual(grado_ops["portrait_count"], 12)
                # Every paired WM_SHOWPORTRAIT / WM_CLEARPORTRAIT must be staggered by >= 32 frames
                # so slot 1 never overwrites slot 0's shared transition tiles/palette.
                self.assertGreaterEqual(grado_ops["min_portrait_gap"], 32)
                # Negative control: stock/reference profile preserves vanilla Eirika & 0x08DB.
                self.assertEqual(stock_ops["spawn_lords"], [(0x01, 0x00)])
                self.assertEqual(stock_ops["wm_texts"], [0x08DB])

    def _run_built_primary_rom_check(self, rom_path: Path, elf_path: Path) -> None:
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM") == "1"
        if not rom_path.is_file() or not elf_path.is_file():
            msg = (
                f"primary ROM/ELF not built at {rom_path} "
                "(build with: make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary)"
            )
            if require_live:
                self.fail(msg)
            self.skipTest(msg)

        rom_bytes = rom_path.read_bytes()
        syms = _read_elf_symbols(elf_path)

        # 1. Verify exact embedded Grado EN/JA/ZH title banner payloads in the built 32 MiB ROM,
        # and compute exact expected live OBJ VRAM 0x06013000 (tile 0x180) credit-row hashes
        # plus screen-projected source strips for pixel-exact live PPU verification.
        expected_vram_credit_hashes: dict[int, int] = {}
        stock_vram_credit_hashes: dict[int, int] = {}
        expected_white_pixels: dict[int, int] = {}
        expected_credit_grids: dict[int, tuple[list[list[int]], int, int]] = {}
        pal_lines = (ROOT / "graphics/titlescreen/title_copyright.pal").read_text(
            encoding="ascii"
        ).splitlines()
        credit_pal_rgb: dict[int, tuple[int, int, int]] = {}
        for idx in range(16):
            r8, g8, b8 = (int(v) for v in pal_lines[3 + idx].split())
            credit_pal_rgb[idx] = tuple(
                ((ch >> 3) << 3) | ((ch >> 3) >> 2) for ch in (r8, g8, b8)
            )
        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-rom-check-") as td:
            work = Path(td)
            checks = [
                (0, 0, 4, 232, "gGfx_SubtitlePressStart", ROOT / "graphics/titlescreen/grado/title_logos.png", ROOT / "graphics/titlescreen/title_logos.png"),
                (1, 2, 16, 200, "sLocalizedUiJaTitleLabelsPng", ROOT / "graphics/localized_ui/ja/title/grado_labels.png", ROOT / "graphics/localized_ui/ja/title/labels.png"),
                (2, 2, 16, 200, "sLocalizedUiZhHansTitleLabelsPng", ROOT / "graphics/localized_ui/zh-Hans/title/grado_labels.png", ROOT / "graphics/localized_ui/zh-Hans/title/labels.png"),
            ]
            for loc_idx, tile_row, base_x, oam_w, sym_name, grado_png, stock_png in checks:
                addr = syms[sym_name]
                rom_off = addr - 0x08000000
                g_lz = _gbagfx_compress(grado_png, work, f"{sym_name}_g")
                s_lz = _gbagfx_compress(stock_png, work, f"{sym_name}_s")
                self.assertEqual(rom_bytes[rom_off : rom_off + len(g_lz)], g_lz, f"ROM mismatch at {sym_name}")
                self.assertNotEqual(rom_bytes[rom_off : rom_off + len(s_lz)], s_lz, f"stock leaked at {sym_name}")
                g_4bpp = (work / f"{sym_name}_g.4bpp").read_bytes()
                s_4bpp = (work / f"{sym_name}_s.4bpp").read_bytes()
                row_off = tile_row * 32 * 32
                expected_vram_credit_hashes[loc_idx] = _fnv1a_bytes(g_4bpp[row_off : row_off + 1024])
                stock_vram_credit_hashes[loc_idx] = _fnv1a_bytes(s_4bpp[row_off : row_off + 1024])
                g_grid = _decode_4bpp_tile_row(g_4bpp, tile_row)
                expected_white_pixels[loc_idx] = sum(1 for row in g_grid for v in row if v == 14)
                expected_credit_grids[loc_idx] = (g_grid, base_x, oam_w)

            # Verify ALL 90 replaced Grado OP movie symbols (25 Img_*, 24 Tsa_*, 8 Pal_* in
            # the first half + 33 OpAnimFace* Img/Shadow/Pal symbols in the second half)
            # byte-for-byte against their gbagfx-converted sources in the built ROM, plus
            # all 72 preserved returning-Grado OpAnimFace* symbols and miswiring controls.
            grado_op_dir = ROOT / "graphics/op_anim/grado"
            stock_op_dir = ROOT / "graphics/op_anim"

            def _gbagfx_lz_raw(raw_src: Path, stem: str) -> bytes:
                out_lz = work / f"{stem}.lz"
                subprocess.run([str(GBAGFX), str(raw_src), str(out_lz)], check=True, timeout=30)
                return out_lz.read_bytes()

            def _gbagfx_pal_raw(pal_or_png: Path, stem: str) -> bytes:
                out_pal = work / f"{stem}.gbapal"
                subprocess.run([str(GBAGFX), str(pal_or_png), str(out_pal)], check=True, timeout=30)
                return out_pal.read_bytes()

            def _assert_rom_symbol_payload(
                buf: bytes | bytearray,
                sym_name: str,
                expected_payload: bytes,
                stock_distinct_payload: bytes | None = None,
            ) -> None:
                rom_off = syms[sym_name] - 0x08000000
                actual = bytes(buf[rom_off : rom_off + len(expected_payload)])
                if actual != expected_payload:
                    raise AssertionError(f"ROM payload mismatch at {sym_name}")
                if stock_distinct_payload is not None:
                    actual_stock_slice = bytes(buf[rom_off : rom_off + len(stock_distinct_payload)])
                    if actual_stock_slice == stock_distinct_payload:
                        raise AssertionError(f"stock payload leaked into {sym_name}")

            # 1) All 25 replaced first-half Img_* (.4bpp.lz) symbols (Core 5 + Vera/Perrin/Reva + Lord names):
            op_img_specs = [
                ("Img_OpAnimEphraim", "OpAnimDuessel", None),
                ("Img_OpAnimEphraimBlur1", "OpAnimDuesselBlur1", None),
                ("Img_OpAnimEphraimBlur2", "OpAnimDuesselBlur2", "OpAnimEphraimBlur2"),
                ("Img_OpAnimEphraimBlur3", "OpAnimDuesselBlur3", "OpAnimEphraimBlur3"),
                ("Img_OpAnimEphraimClose1", "OpAnimDuesselClose1", "OpAnimEphraimClose1"),
                ("Img_OpAnimEphraimClose2", "OpAnimDuesselClose2", "OpAnimEphraimClose2"),
                ("Img_OpAnimEirika", "OpAnimAmelia", None),
                ("Img_OpAnimEirikaBlur1", "OpAnimAmeliaBlur1", None),
                ("Img_OpAnimEirikaBlur2", "OpAnimAmeliaBlur2", None),
                ("Img_OpAnimEirikaBlur3", "OpAnimAmeliaBlur3", None),
                ("Img_OpAnimEirikaClose1", "OpAnimAmeliaClose1", "OpAnimEirikaClose1"),
                ("Img_OpAnimEirikaClose2", "OpAnimAmeliaClose2", "OpAnimEirikaClose2"),
                ("Img_OpAnimJoshua", "OpAnimCormag", "OpAnimJoshua"),
                ("Img_OpAnimJoshua2", "OpAnimCormag2", None),
                ("Img_OpAnimLArachel", "OpAnimVera", "OpAnimLArachel"),
                ("Img_OpAnimLArachel2", "OpAnimVera2", "OpAnimLArachel2"),
                ("Img_OpAnimSeth", "OpAnimKnoll", "OpAnimSeth"),
                ("Img_OpAnimSeth2", "OpAnimKnoll2", "OpAnimSeth2"),
                ("Img_OpAnimMyrrh", "OpAnimNatasha", "OpAnimMyrrh"),
                ("Img_OpAnimMyrrh2", "OpAnimNatasha2", None),
                ("Img_OpAnimSaleh", "OpAnimPerrin", "OpAnimSaleh"),
                ("Img_OpAnimSaleh2", "OpAnimPerrin2", "OpAnimSaleh2"),
                ("Img_OpAnimTethys", "OpAnimReva", "OpAnimTethys"),
                ("Img_OpAnimTethys2", "OpAnimReva2", "OpAnimTethys2"),
                ("Img_OpAnimEphEirikaName", "duessel_amelia_name", "eph_eirika_name"),
            ]
            self.assertEqual(len(op_img_specs), 25)
            for sym_name, g_stem, s_stem in op_img_specs:
                g_lz = _gbagfx_compress(grado_op_dir / f"{g_stem}.png", work, f"op_{sym_name}_g")
                s_lz = (
                    _gbagfx_compress(stock_op_dir / f"{s_stem}.png", work, f"op_{sym_name}_s")
                    if s_stem is not None
                    else None
                )
                _assert_rom_symbol_payload(rom_bytes, sym_name, g_lz, s_lz)

            # 2) All 24 replaced first-half Tsa_* (.map.bin.lz) symbols:
            op_tsa_specs = [
                ("Tsa_OpAnimEphraim", "OpAnimDuessel", None),
                ("Tsa_OpAnimEphraimBlur1", "OpAnimDuesselBlur1", None),
                ("Tsa_OpAnimEphraimBlur2", "OpAnimDuesselBlur2", "OpAnimEphraimBlur2"),
                ("Tsa_OpAnimEphraimBlur3", "OpAnimDuesselBlur3", "OpAnimEphraimBlur3"),
                ("Tsa_OpAnimEphraimClose1", "OpAnimDuesselClose1", "OpAnimEphraimClose1"),
                ("Tsa_OpAnimEphraimClose2", "OpAnimDuesselClose2", "OpAnimEphraimClose2"),
                ("Tsa_OpAnimEirika", "OpAnimAmelia", None),
                ("Tsa_OpAnimEirikaBlur1", "OpAnimAmeliaBlur1", None),
                ("Tsa_OpAnimEirikaBlur2", "OpAnimAmeliaBlur2", None),
                ("Tsa_OpAnimEirikaBlur3", "OpAnimAmeliaBlur3", None),
                ("Tsa_OpAnimEirikaClose1", "OpAnimAmeliaClose1", "OpAnimEirikaClose1"),
                ("Tsa_OpAnimEirikaClose2", "OpAnimAmeliaClose2", "OpAnimEirikaClose2"),
                ("Tsa_OpAnimJoshua", "OpAnimCormag", "OpAnimJoshua"),
                ("Tsa_OpAnimJoshua2", "OpAnimCormag2", None),
                ("Tsa_OpAnimLArachel", "OpAnimVera", "OpAnimLArachel"),
                ("Tsa_OpAnimLArachel2", "OpAnimVera2", "OpAnimLArachel2"),
                ("Tsa_OpAnimSeth", "OpAnimKnoll", "OpAnimSeth"),
                ("Tsa_OpAnimSeth2", "OpAnimKnoll2", "OpAnimSeth2"),
                ("Tsa_OpAnimMyrrh", "OpAnimNatasha", "OpAnimMyrrh"),
                ("Tsa_OpAnimMyrrh2", "OpAnimNatasha2", None),
                ("Tsa_OpAnimSaleh", "OpAnimPerrin", "OpAnimSaleh"),
                ("Tsa_OpAnimSaleh2", "OpAnimPerrin2", "OpAnimSaleh2"),
                ("Tsa_OpAnimTethys", "OpAnimReva", "OpAnimTethys"),
                ("Tsa_OpAnimTethys2", "OpAnimReva2", "OpAnimTethys2"),
            ]
            self.assertEqual(len(op_tsa_specs), 24)
            cormag_tsa_lz = b""
            joshua_stock_tsa_lz = b""
            for sym_name, g_stem, s_stem in op_tsa_specs:
                g_lz = _gbagfx_lz_raw(grado_op_dir / f"{g_stem}.map.bin", f"tsa_{sym_name}_g")
                s_lz = (
                    _gbagfx_lz_raw(stock_op_dir / f"{s_stem}.map.bin", f"tsa_{sym_name}_s")
                    if s_stem is not None
                    else None
                )
                if sym_name == "Tsa_OpAnimJoshua":
                    cormag_tsa_lz = g_lz
                    joshua_stock_tsa_lz = s_lz or b""
                _assert_rom_symbol_payload(rom_bytes, sym_name, g_lz, s_lz)

            # 3) All 8 replaced first-half Pal_* (.gbapal, 352-byte) symbols:
            op_pal_specs = [
                ("Pal_OpAnimEphraimBlur", grado_op_dir / "OpAnimDuessel.pal", stock_op_dir / "OpAnimEphraim.png"),
                ("Pal_OpAnimEirikaBlur", grado_op_dir / "OpAnimAmelia.pal", stock_op_dir / "OpAnimEirika.png"),
                ("Pal_OpAnimJoshua", grado_op_dir / "OpAnimCormag.pal", stock_op_dir / "OpAnimJoshua.pal"),
                ("Pal_OpAnimLArachel", grado_op_dir / "OpAnimVera.pal", stock_op_dir / "OpAnimLArachel.pal"),
                ("Pal_OpAnimSeth", grado_op_dir / "OpAnimKnoll.pal", stock_op_dir / "OpAnimSeth.pal"),
                ("Pal_OpAnimMyrrh", grado_op_dir / "OpAnimNatasha.pal", stock_op_dir / "OpAnimMyrrh.pal"),
                ("Pal_OpAnimSaleh", grado_op_dir / "OpAnimPerrin.pal", stock_op_dir / "OpAnimSaleh.pal"),
                ("Pal_OpAnimTethys", grado_op_dir / "OpAnimReva.pal", stock_op_dir / "OpAnimTethys.pal"),
            ]
            self.assertEqual(len(op_pal_specs), 8)
            cormag_pal_raw = b""
            joshua_stock_pal_raw = b""
            for sym_name, g_pal_src, s_pal_src in op_pal_specs:
                g_pal = _gbagfx_pal_raw(g_pal_src, f"pal_{sym_name}_g")
                s_pal = _gbagfx_pal_raw(s_pal_src, f"pal_{sym_name}_s")[:352]
                if sym_name == "Pal_OpAnimJoshua":
                    cormag_pal_raw = g_pal
                    joshua_stock_pal_raw = s_pal
                _assert_rom_symbol_payload(rom_bytes, sym_name, g_pal, s_pal)

            # Miswiring negative controls: splicing stock Pal_OpAnimJoshua or stock Tsa_OpAnimJoshua
            # into a ROM buffer copy must fail _assert_rom_symbol_payload!
            tampered_rom = bytearray(rom_bytes)
            pal_off = syms["Pal_OpAnimJoshua"] - 0x08000000
            tampered_rom[pal_off : pal_off + len(joshua_stock_pal_raw)] = joshua_stock_pal_raw
            with self.assertRaises(AssertionError):
                _assert_rom_symbol_payload(tampered_rom, "Pal_OpAnimJoshua", cormag_pal_raw, joshua_stock_pal_raw)

            tampered_rom2 = bytearray(rom_bytes)
            tsa_off = syms["Tsa_OpAnimJoshua"] - 0x08000000
            tampered_rom2[tsa_off : tsa_off + len(joshua_stock_tsa_lz)] = joshua_stock_tsa_lz
            with self.assertRaises(AssertionError):
                _assert_rom_symbol_payload(tampered_rom2, "Tsa_OpAnimJoshua", cormag_tsa_lz, joshua_stock_tsa_lz)

            # 4) All 33 replaced second-half OpAnimFace* symbols (11 non-returning faces x Img/Shadow/Pal):
            replaced_face_specs = [
                ("Rennac", "Ingrid"),
                ("Garcia", "Halric"),
                ("Ross", "Reva"),
                ("Syrene", "Vera"),
                ("Gilliam", "Odo"),
                ("Innes", "Rein"),
                ("Moulder", "Elna"),
                ("Lute", "Weiss"),
                ("Kyle", "Falk"),
                ("Forde", "Perrin"),
                ("Seth", "Roderich"),
            ]
            self.assertEqual(len(replaced_face_specs), 11)
            ingrid_face_lz = b""
            rennac_stock_lz = b""
            for stock_who, grado_who in replaced_face_specs:
                g_face_lz = _gbagfx_compress(grado_op_dir / f"OpAnimFace{grado_who}.png", work, f"gf_{grado_who}")
                s_face_lz = _gbagfx_compress(stock_op_dir / f"OpAnimFace{stock_who}.png", work, f"sf_{stock_who}")
                g_sh_lz = _gbagfx_compress(grado_op_dir / f"OpAnimFace{grado_who}Shadow.png", work, f"gfsh_{grado_who}")
                s_sh_lz = _gbagfx_compress(stock_op_dir / f"OpAnimFace{stock_who}Shadow.png", work, f"sfsh_{stock_who}")
                g_fpal = _gbagfx_pal_raw(grado_op_dir / f"OpAnimFace{grado_who}.pal", f"gfpal_{grado_who}")
                s_fpal = _gbagfx_pal_raw(stock_op_dir / f"OpAnimFace{stock_who}.png", f"sfpal_{stock_who}")[:32]
                if stock_who == "Rennac":
                    ingrid_face_lz = g_face_lz
                    rennac_stock_lz = s_face_lz
                _assert_rom_symbol_payload(rom_bytes, f"Img_OpAnimFace{stock_who}", g_face_lz, s_face_lz)
                _assert_rom_symbol_payload(rom_bytes, f"Img_OpAnimFace{stock_who}Shadow", g_sh_lz, s_sh_lz)
                _assert_rom_symbol_payload(rom_bytes, f"Pal_OpAnimFace{stock_who}", g_fpal, s_fpal)

            tampered_rom3 = bytearray(rom_bytes)
            rf_off = syms["Img_OpAnimFaceRennac"] - 0x08000000
            tampered_rom3[rf_off : rf_off + len(rennac_stock_lz)] = rennac_stock_lz
            with self.assertRaises(AssertionError):
                _assert_rom_symbol_payload(tampered_rom3, "Img_OpAnimFaceRennac", ingrid_face_lz, rennac_stock_lz)

            # 5) All 24 returning Grado Face Montage portraits (72 symbols, including Marisa in Seg 2,
            # Franz in Seg 10, Core 5 in Seg 7/9, and Lyon/Vigarde in Seg 12) remain preserved byte-for-byte.
            preserved_faces = (
                "LArachel", "Dozla", "Ewan", "Tethys", "Gerik", "Marisa",
                "Vanessa", "Tana", "Colm", "Neimi", "Knoll", "Cormag", "Amelia", "Natasha",
                "Artur", "Duessel", "Selena", "Glen", "Franz", "Valter", "Riev", "Caellach",
                "Lyon", "Vigarde",
            )
            self.assertEqual(len(preserved_faces), 24)
            for who in preserved_faces:
                p_img = _gbagfx_compress(stock_op_dir / f"OpAnimFace{who}.png", work, f"pf_{who}")
                p_sh = _gbagfx_compress(stock_op_dir / f"OpAnimFace{who}Shadow.png", work, f"pfsh_{who}")
                p_pal = _gbagfx_pal_raw(stock_op_dir / f"OpAnimFace{who}.png", f"pfpal_{who}")[:32]
                _assert_rom_symbol_payload(rom_bytes, f"Img_OpAnimFace{who}", p_img)
                _assert_rom_symbol_payload(rom_bytes, f"Img_OpAnimFace{who}Shadow", p_sh)
                _assert_rom_symbol_payload(rom_bytes, f"Pal_OpAnimFace{who}", p_pal)

            grado_op_name_4bpp = (work / "op_Img_OpAnimEphEirikaName_g.4bpp").read_bytes()
            stock_op_name_4bpp = (work / "op_Img_OpAnimEphEirikaName_s.4bpp").read_bytes()
            expected_vram_op_name_hash = _fnv1a_bytes(grado_op_name_4bpp)
            stock_vram_op_name_hash = _fnv1a_bytes(stock_op_name_4bpp)

            op_name_gbapal = work / "eph_eirika_name.gbapal"
            subprocess.run(
                [str(GBAGFX), str(ROOT / "graphics/op_anim/eph_eirika_name.png"), str(op_name_gbapal)],
                check=True, timeout=30,
            )
            op_name_pal_u16 = struct.unpack("<256H", op_name_gbapal.read_bytes())
            op_name_pal_rgb: dict[int, tuple[int, int, int]] = {}
            for idx in range(16):
                v = op_name_pal_u16[idx]
                c5 = (v & 31, (v >> 5) & 31, (v >> 10) & 31)
                op_name_pal_rgb[idx] = tuple((ch << 3) | (ch >> 2) for ch in c5)

            def _decode_oam_name(local_base: int, shapes: list[tuple[int, int, int, int]]) -> list[list[int]]:
                w = sum(s[1] * 8 for s in shapes)
                grid = [[0] * w for _ in range(16)]
                for xoff, wt, ht, dt in shapes:
                    for ty in range(ht):
                        for tx in range(wt):
                            tid = local_base + dt + ty * wt + tx
                            for py in range(8):
                                for pxi in range(8):
                                    b = grado_op_name_4bpp[tid * 32 + py * 4 + (pxi // 2)]
                                    grid[ty * 8 + py][xoff + tx * 8 + pxi] = (b >> 4) & 0xF if (pxi & 1) else (b & 0xF)
                return grid

            expected_duessel_sharp = _decode_oam_name(20, [(0, 4, 2, 0), (32, 4, 2, 8), (64, 2, 2, 16)])
            expected_amelia_sharp = _decode_oam_name(54, [(0, 4, 2, 0), (32, 2, 2, 8), (48, 1, 2, 12)])

        if os.environ.get("GBA_PLAYTEST_HOST_ONLY") == "1":
            if require_live:
                self.fail("GRADO_REQUIRE_LIVE_ROM=1 conflicts with GBA_PLAYTEST_HOST_ONLY=1")
            self.skipTest("GBA_PLAYTEST_HOST_ONLY=1")

        # 2. Live libmGBA ARM7TDMI check across EN, JA, ZH-Hans.
        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="grado-mgba-probe-") as td:
            work = Path(td)
            src_c = work / "probe.c"
            exe = work / "probe"
            src_c.write_text(LIBMGBA_PROBE_SOURCE, encoding="utf-8")
            cc = subprocess.run(
                ["gcc", "-O2", str(src_c), "-lmgba", "-o", str(exe)],
                capture_output=True, text=True, timeout=60,
            )
            if cc.returncode != 0:
                msg = f"libmGBA host compiler unavailable: {cc.stderr.strip()}"
                if require_live:
                    self.fail(msg)
                self.skipTest(msg)

            def _assert_rendered_credit_matches(
                fb_rows: list[list[tuple[int, int, int]]],
                src_grid: list[list[int]],
                base_x: int,
                oam_w: int,
                label: str,
            ) -> None:
                mismatches = 0
                checked_opaque = 0
                for y in range(8):
                    for x in range(oam_w):
                        idx = src_grid[y][x]
                        if idx == 0:
                            continue
                        sx = base_x + x
                        if 0 <= sx < 240:
                            checked_opaque += 1
                            if fb_rows[y][sx] != credit_pal_rgb[idx]:
                                mismatches += 1
                self.assertGreater(checked_opaque, 500, f"{label}: too few opaque credit pixels")
                self.assertEqual(
                    mismatches,
                    0,
                    f"{label}: {mismatches}/{checked_opaque} opaque rendered credit pixels mismatched source strip",
                )

            ribbon_hashes: list[int] = []
            cutin_cb_hex = [hex(syms[name]) for name in UNCUT_OPANIM_CUTIN_CALLBACK_SYMBOLS]
            seg_cb_hex = [hex(syms[name]) for name in OPANIM_TITLE_FLYIN_SEG_SYMBOLS]
            expected_cutin_mask = (1 << len(UNCUT_OPANIM_CUTIN_CALLBACK_SYMBOLS)) - 1

            def _assert_rendered_oam_name_matches(
                raw_rgba: bytes,
                src_grid: list[list[int]],
                w: int,
                label: str,
            ) -> None:
                self.assertEqual(len(raw_rgba), w * 16 * 4, label)
                mismatches = 0
                checked = 0
                for y in range(16):
                    for x in range(w):
                        idx = src_grid[y][x]
                        if idx == 0:
                            continue
                        checked += 1
                        off = (y * w + x) * 4
                        rgb = (raw_rgba[off], raw_rgba[off + 1], raw_rgba[off + 2])
                        if rgb != op_name_pal_rgb[idx]:
                            mismatches += 1
                self.assertGreater(checked, 150, f"{label}: too few opaque name pixels")
                self.assertEqual(mismatches, 0, f"{label}: {mismatches}/{checked} rendered name pixels mismatched")

            for loc_idx, test_cr, watch_idle in ((0, 1, 1), (1, 0, 0), (2, 0, 0)):
                credit_dump = work / f"credit_strip_{loc_idx}.rgba"
                duessel_dump = work / f"duessel_name_{loc_idx}.rgba" if watch_idle else Path("")
                amelia_dump = work / f"amelia_name_{loc_idx}.rgba" if watch_idle else Path("")
                res = subprocess.run(
                    [
                        str(exe), str(rom_path), str(loc_idx),
                        hex(syms["sProcArray"]), hex(syms["gPlaySt"]), hex(syms["gGMData"]),
                        hex(syms["ProcScr_ExpansionLanguageSelector"]),
                        hex(syms["ProcScr_OpAnim"]), hex(syms["gProcScr_TitleScreen"]),
                        hex(syms["gProcScr_DrawTitleSprites"]),
                        hex(syms["ProcScr_SaveMenu"]), hex(syms["gProcScr_OpSubtitle"]),
                        hex(syms["ProcScr_WorldMapWrapper"]), hex(syms["gProc_BMapMain"]),
                        hex(syms["gProcScr_opinfo"]), str(test_cr), str(watch_idle),
                        str(credit_dump), str(duessel_dump), str(amelia_dump),
                        hex(syms["gMPlayInfo_BGM1"]),
                        hex(syms["OpAnimEphraimDisplayName"]),
                        hex(syms["OpAnimEirikaDisplayName"]),
                        hex(syms["OpAnimCharacterFlyIn2"]),
                        hex(syms["OpAnimGatherUnitsMain"]),
                        hex(syms["OpAnimFaceMontageBegin"]),
                        hex(syms["OpAnimFaceMontageLyonGroup"]),
                        hex(syms["OpAnimFaceMontageBlendOut"]),
                        hex(syms["OpAnimFadeToWhite"]),
                        hex(syms["OpAnimEnd"]),
                        str(len(cutin_cb_hex)),
                        *cutin_cb_hex,
                        *seg_cb_hex,
                    ],
                    capture_output=True, text=True, check=True, timeout=90,
                )
                obs = json.loads(res.stdout.strip())
                self.assertTrue(obs["reached_title"], obs)
                self.assertFalse(obs["saw_opsubtitle"], obs)
                self.assertTrue(obs["in_wm"], obs)
                self.assertTrue(obs["exited_wm"], obs)
                self.assertTrue(obs["reached_bmap"], obs)
                self.assertEqual(obs["chapter_index"], CHAPTER_L_PROLOGUE, obs)
                self.assertEqual(obs["lord_id"], CHARACTER_AMELIA, obs)
                self.assertEqual(obs["lord_loc"], WM_NODE_BORDER_MULAN, obs)
                self.assertGreater(obs["wm_frames"], 600, obs)
                self.assertEqual(
                    obs["vram_op_name_hash"],
                    expected_vram_op_name_hash,
                    f"live OBJ VRAM 0x060108C0 Duessel/Amelia name mismatch for locale {loc_idx}: {obs}",
                )
                self.assertNotEqual(
                    obs["vram_op_name_hash"],
                    stock_vram_op_name_hash,
                    f"stock Ephraim/Eirika name leaked into live OBJ VRAM for locale {loc_idx}: {obs}",
                )
                self.assertEqual(
                    obs["vram_credit_hash"],
                    expected_vram_credit_hashes[loc_idx],
                    f"live OBJ VRAM 0x06013000 credit mismatch for locale {loc_idx}: {obs}",
                )
                self.assertNotEqual(
                    obs["vram_credit_hash"],
                    stock_vram_credit_hashes[loc_idx],
                    f"stock 2004 copyright leaked into live OBJ VRAM for locale {loc_idx}: {obs}",
                )
                self.assertEqual(
                    obs["credit_white_count"],
                    expected_white_pixels[loc_idx],
                    f"live PPU credit stroke count mismatch for locale {loc_idx}: {obs}",
                )
                self.assertGreaterEqual(obs["credit_white_min_x"], 32, obs)
                self.assertLessEqual(obs["credit_white_max_x"], 207, obs)
                self.assertNotEqual(obs["credit_fb_hash"], 0, obs)
                raw_fb = credit_dump.read_bytes()
                self.assertEqual(len(raw_fb), 240 * 8 * 4)
                fb_rows = [
                    [
                        (
                            raw_fb[(y * 240 + x) * 4 + 0],
                            raw_fb[(y * 240 + x) * 4 + 1],
                            raw_fb[(y * 240 + x) * 4 + 2],
                        )
                        for x in range(240)
                    ]
                    for y in range(8)
                ]
                src_grid, base_x, oam_w = expected_credit_grids[loc_idx]
                _assert_rendered_credit_matches(
                    fb_rows, src_grid, base_x, oam_w, f"locale {loc_idx} live credit"
                )
                # Negative control: vertically flipping the rendered strip must fail
                # exact opaque-pixel geometry comparison even though white-pixel counts match.
                with self.assertRaises(AssertionError):
                    _assert_rendered_credit_matches(
                        list(reversed(fb_rows)),
                        src_grid,
                        base_x,
                        oam_w,
                        f"locale {loc_idx} flipped negative control",
                    )
                ribbon_hashes.append(obs["ribbon_hash"])
                if watch_idle:
                    self._assert_live_opanim_montage_obs(obs, expected_cutin_mask, "Grado primary")
                    self._last_grado_idle_obs = obs

                    duessel_raw = duessel_dump.read_bytes()
                    amelia_raw = amelia_dump.read_bytes()
                    _assert_rendered_oam_name_matches(duessel_raw, expected_duessel_sharp, 80, "live Duessel OAM name")
                    _assert_rendered_oam_name_matches(amelia_raw, expected_amelia_sharp, 56, "live Amelia OAM name")
                    with self.assertRaises(AssertionError):
                        _assert_rendered_oam_name_matches(
                            duessel_raw, list(reversed(expected_duessel_sharp)), 80, "flipped Duessel control"
                        )
                if test_cr:
                    self.assertEqual(obs["class_reel_class"], CLASS_RECRUIT, obs)

            # EN, JA, and ZH-Hans must render three distinct title-banner ribbon framebuffers.
            self.assertEqual(len(set(ribbon_hashes)), 3, f"expected 3 distinct locale title banners: {ribbon_hashes}")

    def _assert_live_opanim_montage_obs(
        self, obs: dict[str, object], expected_cutin_mask: int, label: str
    ) -> None:
        self.assertTrue(obs["op_completed_idle"], f"{label}: {obs}")
        # Uncut ~2,433-frame ProcScr_OpAnim lifetime & SONG_THE_VALIANT cadence sync
        # (pre-fix cut regression ran only ~1,040 frames with gather=365, montage=577).
        self.assertGreaterEqual(obs["op_frames"], 2428, f"{label}: {obs}")
        self.assertLessEqual(obs["op_frames"], 2440, f"{label}: {obs}")
        self.assertGreaterEqual(obs["gather_frame"], 1752, f"{label}: {obs}")
        self.assertLessEqual(obs["gather_frame"], 1764, f"{label}: {obs}")
        self.assertGreaterEqual(obs["montage_frame"], 1965, f"{label}: {obs}")
        self.assertLessEqual(obs["montage_frame"], 1976, f"{label}: {obs}")
        self.assertEqual(obs["end_bgm_status"], 0x000000DB, f"{label}: {obs}")
        self.assertEqual(obs["cutin_hit_mask"], expected_cutin_mask, f"{label}: {obs}")
        self.assertEqual(len(set(obs["fly_hashes"])), 6, f"{label}: {obs}")
        self.assertNotIn(0, obs["fly_hashes"], f"{label}: {obs}")
        # Every single one of the 12 Face Montage segments (Seg 1..12) must render
        # substantial visible window pixels (pre-fix Seg 2, 3, 6, 7, 8, 9, 11 had 0!).
        self.assertEqual(len(obs["seg_max_nonblack"]), 12, f"{label}: {obs}")
        for seg_i, nb_cnt in enumerate(obs["seg_max_nonblack"], start=1):
            self.assertGreaterEqual(
                nb_cnt, 5500, f"{label} Seg {seg_i} rendered blank/truncated window: {obs}"
            )
        self.assertEqual(len(set(obs["seg_peak_hashes"])), 12, f"{label}: {obs}")
        self.assertNotIn(0, obs["seg_peak_hashes"], f"{label}: {obs}")
        # Marisa's bottom-right quadrant in Seg 2 and all 4 tall columns in Seg 10 must be complete!
        self.assertGreaterEqual(obs["seg2_marisa_nonblack"], 3500, f"{label}: {obs}")
        for col_i, col_nb in enumerate(obs["seg10_col_nonblack"]):
            self.assertGreaterEqual(
                col_nb, 4000, f"{label} Seg 10 column {col_i} clipped or black: {obs}"
            )
        self.assertTrue(obs["saw_gather"], f"{label}: {obs}")
        self.assertTrue(obs["saw_montage_begin"], f"{label}: {obs}")
        self.assertTrue(obs["saw_montage_end"], f"{label}: {obs}")
        self.assertTrue(obs["saw_blend_out"], f"{label}: {obs}")
        self.assertTrue(obs["saw_fade_white"], f"{label}: {obs}")

    def _probe_live_opanim_montage_only(
        self, rom_path: Path, elf_path: Path, require_live: bool
    ) -> dict[str, object]:
        syms = _read_elf_symbols(elf_path)
        cutin_cb_hex = [hex(syms[name]) for name in UNCUT_OPANIM_CUTIN_CALLBACK_SYMBOLS]
        seg_cb_hex = [hex(syms[name]) for name in OPANIM_TITLE_FLYIN_SEG_SYMBOLS]
        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="stock-mgba-probe-") as td:
            work = Path(td)
            src_c = work / "probe.c"
            exe = work / "probe"
            src_c.write_text(LIBMGBA_PROBE_SOURCE, encoding="utf-8")
            cc = subprocess.run(
                ["gcc", "-O2", str(src_c), "-lmgba", "-o", str(exe)],
                capture_output=True, text=True, timeout=60,
            )
            if cc.returncode != 0:
                msg = f"libmGBA host compiler unavailable: {cc.stderr.strip()}"
                if require_live:
                    self.fail(msg)
                self.skipTest(msg)

            lang_sym = syms.get("ProcScr_ExpansionLanguageSelector", 0)
            res = subprocess.run(
                [
                    str(exe), str(rom_path), "0",
                    hex(syms["sProcArray"]), hex(syms["gPlaySt"]), hex(syms["gGMData"]),
                    hex(lang_sym),
                    hex(syms["ProcScr_OpAnim"]), hex(syms["gProcScr_TitleScreen"]),
                    hex(syms["gProcScr_DrawTitleSprites"]),
                    hex(syms["ProcScr_SaveMenu"]), hex(syms["gProcScr_OpSubtitle"]),
                    "0x0", "0x0", hex(syms["gProcScr_opinfo"]), "0", "1",
                    "", "", "",
                    hex(syms["gMPlayInfo_BGM1"]),
                    hex(syms["OpAnimEphraimDisplayName"]),
                    hex(syms["OpAnimEirikaDisplayName"]),
                    hex(syms["OpAnimCharacterFlyIn2"]),
                    hex(syms["OpAnimGatherUnitsMain"]),
                    hex(syms["OpAnimFaceMontageBegin"]),
                    hex(syms["OpAnimFaceMontageLyonGroup"]),
                    hex(syms["OpAnimFaceMontageBlendOut"]),
                    hex(syms["OpAnimFadeToWhite"]),
                    hex(syms["OpAnimEnd"]),
                    str(len(cutin_cb_hex)),
                    *cutin_cb_hex,
                    *seg_cb_hex,
                ],
                capture_output=True, text=True, check=True, timeout=90,
            )
            return json.loads(res.stdout.strip())

    def _run_built_stock_rom_opanim_check(self, rom_path: Path, elf_path: Path) -> dict[str, object]:
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM") == "1"
        if not rom_path.is_file() or not elf_path.is_file():
            msg = (
                f"stock/reference ROM/ELF not built at {rom_path} "
                "(build with: make FE8_PROJECT=default MODERN_CONFIG=release MODERN_ABI=aapcs)"
            )
            if require_live:
                self.fail(msg)
            self.skipTest(msg)

        rom_bytes = rom_path.read_bytes()
        syms = _read_elf_symbols(elf_path)
        stock_op_dir = ROOT / "graphics/op_anim"
        with tempfile.TemporaryDirectory(dir=_make_work_root(), prefix="stock-op-check-") as td:
            work = Path(td)
            stock_joshua_lz = _gbagfx_compress(stock_op_dir / "OpAnimJoshua.png", work, "sj")
            stock_rennac_lz = _gbagfx_compress(stock_op_dir / "OpAnimFaceRennac.png", work, "sr")
            stock_name_4bpp = _gbagfx_to_4bpp(stock_op_dir / "eph_eirika_name.png", work, "sn")
            stock_vram_op_name_hash = _fnv1a_bytes(stock_name_4bpp)
            for sym_name, exp_lz in (("Img_OpAnimJoshua", stock_joshua_lz), ("Img_OpAnimFaceRennac", stock_rennac_lz)):
                rom_off = syms[sym_name] - 0x08000000
                self.assertEqual(rom_bytes[rom_off : rom_off + len(exp_lz)], exp_lz, sym_name)

        if os.environ.get("GBA_PLAYTEST_HOST_ONLY") == "1":
            if require_live:
                self.fail("GRADO_REQUIRE_LIVE_ROM=1 conflicts with GBA_PLAYTEST_HOST_ONLY=1")
            self.skipTest("GBA_PLAYTEST_HOST_ONLY=1")

        expected_cutin_mask = (1 << len(UNCUT_OPANIM_CUTIN_CALLBACK_SYMBOLS)) - 1
        obs = self._probe_live_opanim_montage_only(rom_path, elf_path, require_live)
        self.assertTrue(obs["reached_title"], obs)
        self.assertEqual(obs["vram_op_name_hash"], stock_vram_op_name_hash, obs)
        self._assert_live_opanim_montage_obs(obs, expected_cutin_mask, "stock/reference")
        return obs

    def test_built_stock_rom_opanim_montage_windows_and_vanilla_preservation(self) -> None:
        """TC-OPANIM-OBJWIN-001: verify all 12 Face Montage segments render cleanly on stock/reference ROM while preserving vanilla assets."""
        if DEFAULT_ROM.is_file() and DEFAULT_ELF.is_file():
            rom_path, elf_path = DEFAULT_ROM, DEFAULT_ELF
        elif REFERENCE_ROM.is_file() and REFERENCE_ELF.is_file():
            rom_path, elf_path = REFERENCE_ROM, REFERENCE_ELF
        else:
            rom_path, elf_path = DEFAULT_ROM, DEFAULT_ELF
        stock_obs = self._run_built_stock_rom_opanim_check(rom_path, elf_path)
        if PRIMARY_ROM.is_file() and PRIMARY_ELF.is_file():
            grado_obs = getattr(self, "_last_grado_idle_obs", None)
            if grado_obs is None:
                grado_obs = self._probe_live_opanim_montage_only(
                    PRIMARY_ROM, PRIMARY_ELF, os.environ.get("GRADO_REQUIRE_LIVE_ROM") == "1"
                )
            # Replaced Face Montage segments (Seg 1, 3, 4, 5, 8, 10) must differ from stock,
            # while 100%-returning segments (Seg 2, 6, 7, 9, 11, 12) match stock byte-for-byte!
            for seg_idx in (0, 2, 3, 4, 7, 9):
                self.assertNotEqual(
                    grado_obs["seg_peak_hashes"][seg_idx],
                    stock_obs["seg_peak_hashes"][seg_idx],
                    f"Seg {seg_idx + 1} should reflect Grado portrait replacement",
                )
            for seg_idx in (1, 5, 6, 8, 10, 11):
                self.assertEqual(
                    grado_obs["seg_peak_hashes"][seg_idx],
                    stock_obs["seg_peak_hashes"][seg_idx],
                    f"Seg {seg_idx + 1} returning cast should match stock rendering",
                )

    def test_built_primary_rom_embedded_banners_and_live_libmgba_boot(self) -> None:
        self._run_built_primary_rom_check(PRIMARY_ROM, PRIMARY_ELF)

    def test_require_live_rom_env_fails_closed_when_rom_missing(self) -> None:
        prev = os.environ.get("GRADO_REQUIRE_LIVE_ROM")
        os.environ["GRADO_REQUIRE_LIVE_ROM"] = "1"
        try:
            with self.assertRaises(AssertionError):
                self._run_built_primary_rom_check(
                    ROOT / "build/_nonexistent_grado_primary.gba",
                    ROOT / "build/_nonexistent_grado_primary.elf",
                )
            with self.assertRaises(AssertionError):
                self._run_built_stock_rom_opanim_check(
                    ROOT / "build/_nonexistent_default_stock.gba",
                    ROOT / "build/_nonexistent_default_stock.elf",
                )
        finally:
            if prev is None:
                os.environ.pop("GRADO_REQUIRE_LIVE_ROM", None)
            else:
                os.environ["GRADO_REQUIRE_LIVE_ROM"] = prev


if __name__ == "__main__":
    unittest.main()
