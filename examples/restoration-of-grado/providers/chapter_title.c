#include "global.h"

#include "bmlib.h"
#include "chap_title.h"
#include "chapterdata.h"
#include "constants/msg.h"
#include "fontgrp.h"
#include "hardware.h"
#include "localized_ui_graphics.h"
#include "worldmap.h"
#include "../include/grado_roster.h"

#define PutChapterTitleGfx GradoNative_PutChapterTitleGfx
#define _PutChapterTitleGfx GradoNative__PutChapterTitleGfx
#define DrawChapterTitleStrEx GradoNative_DrawChapterTitleStrEx
#define GetChapterTitleWM GradoNative_GetChapterTitleWM
#include "../../../src/chapter_title.c"
#undef PutChapterTitleGfx
#undef _PutChapterTitleGfx
#undef DrawChapterTitleStrEx
#undef GetChapterTitleWM

/* 24 visible columns (192 px) rendered into 2-row interleaved text scratch
 * (+2 guard columns so wide glyphs at the right edge never overrun), then
 * remapped to row-major 32x2 chapter-title VRAM tiles with column 0 blank
 * (ChapterIntro_DrawChapterTitle fills BG0 with tile 0). */
#define GRADO_TITLE_TEXT_TILES 24
#define GRADO_TITLE_VRAM_COLS 32
#define GRADO_TITLE_COL_OFFSET 1

extern struct Font * gActiveFont;

static int GradoChapterTitle_IsProjectTitle(u32 titleId)
{
    return (titleId <= 21u);
}

static u32 GradoChapterTitle_RemapRow(u32 srcRow)
{
    /* Map TEXT_COLOR_SYSTEM_WHITE 4bpp nibbles (0=bg, 1=midtone, 2=white fg, 3=dark outline)
     * onto Pal_ChapterTitleMain / Pal_ChapterTitleAlt (0=bg, 1=white fg, 3=midtone, 6=dark outline). */
    static const u8 sLut[4] = { 0, 3, 1, 6 };
    u32 out = 0;
    int px;

    for (px = 0; px < 8; px++)
    {
        u32 nib = (srcRow >> (px * 4)) & 0xFu;
        u32 mapped = (nib < 4u) ? (u32)sLut[nib] : 0u;
        out |= mapped << (px * 4);
    }
    return out;
}

static void GradoChapterTitle_CopyScratchToDst(const u32 * scratch, u32 * dst64Tiles)
{
    int col;
    int row;

    for (col = 0; col < GRADO_TITLE_VRAM_COLS * 2 * 8; col++)
        dst64Tiles[col] = 0;

    for (col = 0; col < GRADO_TITLE_TEXT_TILES; col++)
    {
        const u32 * srcTop = &scratch[col * 16];
        const u32 * srcBot = &scratch[col * 16 + 8];
        u32 * dstTop = &dst64Tiles[(GRADO_TITLE_COL_OFFSET + col) * 8];
        u32 * dstBot = &dst64Tiles[(GRADO_TITLE_VRAM_COLS + GRADO_TITLE_COL_OFFSET + col) * 8];

        for (row = 0; row < 8; row++)
        {
            dstTop[row] = GradoChapterTitle_RemapRow(srcTop[row]);
            dstBot[row] = GradoChapterTitle_RemapRow(srcBot[row]);
        }
    }
}

int GradoChapterTitle_RenderToBuffer(u32 * dst64Tiles, u32 titleId)
{
    struct Font * savedFont;
    struct Font titleFont;
    struct Text titleText;
    u16 savedPal0[16];
    s8 savedPaletteSync;
    u32 * scratch = (u32 *)gGenericBuffer;
    const char * str;
    int i;

    if (titleId == 0)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_00);
    else if (titleId == 1)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_01);
    else if (titleId == 2)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_02);
    else if (titleId == 3)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_03);
    else if (titleId == 4)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_04);
    else if (titleId == 5)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_05);
    else if (titleId == 6)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_05X);
    else if (titleId == 7)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_06);
    else if (titleId == 8)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_07);
    else if (titleId == 9)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_08);
    else if (titleId == 10)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_09);
    else if (titleId == 11)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_10);
    else if (titleId == 12)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_11);
    else if (titleId == 13)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_12);
    else if (titleId == 14)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_13);
    else if (titleId == 15)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_14);
    else if (titleId == 16)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_15);
    else if (titleId == 17)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_16);
    else if (titleId == 18)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_17);
    else if (titleId == 19)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_18);
    else if (titleId == 20)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_18X);
    else if (titleId == 21)
        str = GetStringFromIndex(GRADO_MSG_UI_TITLE_CH_FINAL);
    else
        return FALSE;

    /* Preserve BG palette 0 (active during ChapterIntro lens-flare) and palette
     * sync state because InitTextFont -> InitSystemTextFont uploads Pal_Text to
     * palette 0 and marks sModifiedPalette. */
    for (i = 0; i < 16; i++)
        savedPal0[i] = gPaletteBuffer[i];
    savedPaletteSync = sModifiedPalette;

    savedFont = gActiveFont;
    InitTextFont(&titleFont, scratch, 0, 0);
    for (i = 0; i < 16; i++)
        gPaletteBuffer[i] = savedPal0[i];
    sModifiedPalette = savedPaletteSync;

    InitText(&titleText, GRADO_TITLE_TEXT_TILES);
    Text_InsertDrawString(
        &titleText,
        GetStringTextCenteredPos(GRADO_TITLE_TEXT_TILES * 8, str),
        TEXT_COLOR_SYSTEM_WHITE,
        str);
    SetTextFont(savedFont);

    GradoChapterTitle_CopyScratchToDst(scratch, dst64Tiles);
    return TRUE;
}

void PutChapterTitleGfx(int chr, u32 titleId)
{
    if (GradoChapterTitle_IsProjectTitle(titleId))
    {
        gChapterTitleFxSt.chr_str = chr & 0x3FF;
        GradoChapterTitle_RenderToBuffer(
            (u32 *)((u8 *)VRAM + (chr * TILE_SIZE_4BPP)),
            titleId);
        return;
    }

    GradoNative_PutChapterTitleGfx(chr, titleId);
}

void _PutChapterTitleGfx(int chr, int titleId)
{
    if (titleId >= 0 && GradoChapterTitle_IsProjectTitle((u32)titleId))
    {
        PutChapterTitleGfx(chr, (u32)titleId);
        return;
    }

    GradoNative__PutChapterTitleGfx(chr, titleId);
}

void DrawChapterTitleStrEx(u16 * tm, int pal, int c)
{
    if (c >= 0 && GradoChapterTitle_IsProjectTitle((u32)c))
    {
        DrawChapterTitleStr(tm, pal);
        return;
    }

    GradoNative_DrawChapterTitleStrEx(tm, pal, c);
}

int GetChapterTitleWM(struct PlaySt * chapterData)
{
    if (chapterData != NULL
        && chapterData->chapterIndex <= GRADO_CHAPTER_CHFINAL
        && !(chapterData->chapterStateBits & (PLAY_FLAG_POSTGAME | PLAY_FLAG_COMPLETE)))
    {
        return GetROMChapterStruct(chapterData->chapterIndex)->chapTitleId;
    }

    return GradoNative_GetChapterTitleWM(chapterData);
}
