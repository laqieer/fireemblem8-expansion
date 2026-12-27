#include "global.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "bm.h"
#include "face.h"
#include "fontgrp.h"
#include "hardware.h"
#include "proc.h"
#include "scene.h"
#include "text_utf8.h"

extern struct TalkState *sTalkState;

struct FaceProc *gFaces[4];
struct PlaySt gPlaySt;

static struct KeyStatusBuffer sKeys;
struct KeyStatusBuffer * CONST_DATA gKeyStatusPtr = &sKeys;
struct LCDControlBuffer gLCDControlBuffer;
u16 gBG0TilemapBuffer[32 * 32];
u16 gBG1TilemapBuffer[32 * 32];
u16 gPaletteBuffer[0x200];

static int sFailures;
static int sBanimActive;
static int sHonorTempLock = 1;
static int sTextDisplaySpeed;
static int sUseLocalizedFont;
static int sLastWrapLimit;
static int sLastDrawnTextX;
static int sProcFindCalls;

static u8 sBossImg[32] = { 0x11 };
static u8 sBossMouth[64 * 32];
static u16 sBossPal[16] = { 0x1111 };

static u8 sAmeliaImg[32] = { 0x22 };
static u8 sAmeliaMouth[64 * 32];
static u16 sAmeliaPal[16] = { 0x2222 };

const struct FaceData portrait_data[0x100] = {
    [0] = {
        .img = sBossImg,
        .imgMouth = sBossMouth,
        .pal = sBossPal,
        .xMouth = 3,
        .yMouth = 5,
        .xEyes = 3,
        .yEyes = 3,
        .blinkKind = 1,
    },
    [1] = {
        .img = sAmeliaImg,
        .imgMouth = sAmeliaMouth,
        .pal = sAmeliaPal,
        .xMouth = 3,
        .yMouth = 5,
        .xEyes = 3,
        .yEyes = 4,
        .blinkKind = 1,
    },
    [0xFF] = {
        .img = sBossImg,
        .imgMouth = sBossMouth,
        .pal = sBossPal,
        .xMouth = 3,
        .yMouth = 5,
        .xEyes = 3,
        .yEyes = 3,
        .blinkKind = 1,
    },
};

static const void *sLastDecompSrc;
static void *sLastDecompDst;
static const void *sLastMouthSrc;
static int sFaceBodySpriteDraws;
static int sEyeSpriteDraws;
static int sBossEyeSpriteDraws;
static int sAmeliaEyeSpriteDraws;
static int sLastEyeOam2;

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

union HostProcSlot
{
    struct Proc base;
    struct FaceProc face;
    struct FaceBlinkProc blink;
    struct { PROC_HEADER; u16 banimFaceIds[8]; } talk;
};

static union HostProcSlot sPool[64];
static int sPoolUsed[64];
struct Proc *gProcTreeRootArray[8];

static void RunScript(struct Proc *p);

static void ResetProcPool(void)
{
    /* Poison non-header payload bytes with 0xA5 so uninitialized proc reuse fails loudly. */
    memset(sPool, 0xA5, sizeof(sPool));
    memset(sPoolUsed, 0, sizeof(sPoolUsed));
    memset(gProcTreeRootArray, 0, sizeof(gProcTreeRootArray));
    memset(gFaces, 0, sizeof(gFaces));
}

enum
{
    HOST_PROC_ENDED    = (1 << 0),
    HOST_PROC_BLOCKING = (1 << 1),
    HOST_PROC_STARTING = (1 << 3),
};

static struct Proc *AllocProcHost(const struct ProcCmd *scr, ProcPtr parent)
{
    int i;

    for (i = 0; i < 64; i++)
    {
        if (!sPoolUsed[i])
        {
            sPoolUsed[i] = 1;
            /* Match src/proc.c:Proc_Start: initialize ONLY PROC_HEADER fields, not payload! */
            sPool[i].base.proc_script = scr;
            sPool[i].base.proc_scrCur = scr;
            sPool[i].base.proc_endCb = NULL;
            sPool[i].base.proc_idleCb = NULL;
            sPool[i].base.proc_name = NULL;
            sPool[i].base.proc_parent = NULL;
            sPool[i].base.proc_child = NULL;
            sPool[i].base.proc_next = NULL;
            sPool[i].base.proc_prev = NULL;
            sPool[i].base.proc_sleepTime = 0;
            sPool[i].base.proc_mark = 0;
            sPool[i].base.proc_lockCnt = 0;
            sPool[i].base.proc_flags = HOST_PROC_STARTING;
            /* Match InsertRootProcess / InsertChildProcess in src/proc.c:157-182. */
            if ((uintptr_t)parent < 8)
            {
                int r = (int)(uintptr_t)parent;
                struct Proc *root = gProcTreeRootArray[r];
                if (root)
                {
                    root->proc_next = &sPool[i].base;
                    sPool[i].base.proc_prev = root;
                }
                sPool[i].base.proc_parent = (ProcPtr)(uintptr_t)r;
                gProcTreeRootArray[r] = &sPool[i].base;
            }
            else
            {
                struct Proc *par = (struct Proc *)parent;
                if (par->proc_child != NULL)
                {
                    ((struct Proc *)par->proc_child)->proc_next = &sPool[i].base;
                    sPool[i].base.proc_prev = par->proc_child;
                }
                par->proc_child = &sPool[i].base;
                sPool[i].base.proc_parent = par;
            }
            RunScript(&sPool[i].base);
            sPool[i].base.proc_flags &= (u8)~HOST_PROC_STARTING;
            return &sPool[i].base;
        }
    }
    return NULL;
}

ProcPtr Proc_Start(const struct ProcCmd *scr, ProcPtr parent)
{
    return AllocProcHost(scr, parent);
}

ProcPtr Proc_StartBlocking(const struct ProcCmd *scr, ProcPtr parent)
{
    struct Proc *p = AllocProcHost(scr, parent);

    if (!p || p->proc_script == NULL)
        return NULL;
    if ((uintptr_t)parent >= 8)
    {
        p->proc_flags |= HOST_PROC_BLOCKING;
        ((struct Proc *)parent)->proc_lockCnt++;
    }
    return p;
}

ProcPtr Proc_Find(const struct ProcCmd *scr)
{
    int i;

    sProcFindCalls++;
    for (i = 0; i < 64; i++)
    {
        if (sPoolUsed[i] && sPool[i].base.proc_script == scr)
            return &sPool[i].base;
    }
    return NULL;
}

void Proc_FindBegin(struct ProcFindIterator *it, const struct ProcCmd *scr)
{
    sProcFindCalls++;
    it->script = scr;
    it->count = 0;
    it->proc = NULL;
}

ProcPtr Proc_FindNext(struct ProcFindIterator *it)
{
    while (it->count < 64)
    {
        int idx = it->count++;
        if (sPoolUsed[idx] && sPool[idx].base.proc_script == it->script)
        {
            it->proc = &sPool[idx].base;
            return it->proc;
        }
    }
    it->proc = NULL;
    return NULL;
}

void Proc_Break(ProcPtr p)
{
    struct Proc *pr = (struct Proc *)p;

    if (pr)
        pr->proc_idleCb = NULL;
}

void Proc_Goto(ProcPtr p, int label)
{
    struct Proc *pr = (struct Proc *)p;
    const struct ProcCmd *c;

    for (c = pr->proc_script; c && c->opcode != 0; c++)
    {
        if (c->opcode == 0x0B && c->dataImm == label)
        {
            pr->proc_scrCur = c;
            pr->proc_idleCb = NULL;
            return;
        }
    }
}

static void DeleteProcRecursiveHost(struct Proc *pr)
{
    int idx;

    if (pr->proc_prev)
        DeleteProcRecursiveHost((struct Proc *)pr->proc_prev);
    if (pr->proc_child)
        DeleteProcRecursiveHost((struct Proc *)pr->proc_child);
    if (pr->proc_flags & HOST_PROC_ENDED)
        return;
    if (pr->proc_endCb)
        pr->proc_endCb(pr);
    idx = (int)((union HostProcSlot *)pr - sPool);
    if (idx >= 0 && idx < 64)
        sPoolUsed[idx] = 0;
    pr->proc_script = NULL;
    pr->proc_idleCb = NULL;
    pr->proc_flags |= HOST_PROC_ENDED;
    if ((pr->proc_flags & HOST_PROC_BLOCKING) && (uintptr_t)pr->proc_parent >= 8)
        ((struct Proc *)pr->proc_parent)->proc_lockCnt--;
}

void Proc_End(ProcPtr p)
{
    struct Proc *pr = (struct Proc *)p;
    int idx;

    if (!pr)
        return;
    idx = (int)((union HostProcSlot *)pr - sPool);
    if (idx < 0 || idx >= 64 || !sPoolUsed[idx])
        return;
    /* Match UnlinkProcess + DeleteProcessRecursive in src/proc.c:185-208, 102-135. */
    if (pr->proc_next)
        ((struct Proc *)pr->proc_next)->proc_prev = pr->proc_prev;
    if (pr->proc_prev)
        ((struct Proc *)pr->proc_prev)->proc_next = pr->proc_next;
    if ((uintptr_t)pr->proc_parent >= 8)
    {
        if (((struct Proc *)pr->proc_parent)->proc_child == pr)
            ((struct Proc *)pr->proc_parent)->proc_child = pr->proc_prev;
    }
    else
    {
        if (gProcTreeRootArray[(uintptr_t)pr->proc_parent] == pr)
            gProcTreeRootArray[(uintptr_t)pr->proc_parent] = pr->proc_prev;
    }
    pr->proc_next = NULL;
    pr->proc_prev = NULL;
    DeleteProcRecursiveHost(pr);
}

void Proc_EndEach(const struct ProcCmd *scr)
{
    int i;

    for (i = 0; i < 64; i++)
    {
        if (sPoolUsed[i] && sPool[i].base.proc_script == scr)
            Proc_End(&sPool[i].base);
    }
}

void Proc_ForEach(const struct ProcCmd *scr, ProcFunc fn)
{
    int i;

    for (i = 0; i < 64; i++)
    {
        if (sPoolUsed[i] && sPool[i].base.proc_script == scr)
            fn(&sPool[i].base);
    }
}

static void SleepRepeat(ProcPtr p)
{
    struct Proc *pr = (struct Proc *)p;

    if (--pr->proc_sleepTime <= 0)
        Proc_Break(pr);
}

static const struct ProcCmd sTempLockScr[] = {
    PROC_REPEAT(SleepRepeat),
    PROC_END,
};

static void RunScript(struct Proc *p)
{
    while (p->proc_script && !p->proc_idleCb && p->proc_lockCnt == 0)
    {
        const struct ProcCmd *c = p->proc_scrCur;

        switch (c->opcode)
        {
        case 0x00:
            Proc_End(p);
            return;
        case 0x01:
        case 0x0B:
            p->proc_scrCur++;
            break;
        case 0x02:
            p->proc_scrCur++;
            ((ProcFunc)c->dataPtr)(p);
            break;
        case 0x03:
            p->proc_idleCb = (ProcFunc)c->dataPtr;
            p->proc_scrCur++;
            return;
        case 0x04:
            p->proc_endCb = (ProcFunc)c->dataPtr;
            p->proc_scrCur++;
            break;
        case 0x08:
            if (Proc_Find(c->dataPtr))
                return;
            p->proc_scrCur++;
            break;
        case 0x0C:
            Proc_Goto(p, c->dataImm);
            break;
        case 0x0E:
            p->proc_scrCur++;
            if (c->dataImm != 0)
            {
                p->proc_sleepTime = c->dataImm;
                p->proc_idleCb = SleepRepeat;
            }
            return;
        case 0x0F:
            p->proc_mark = c->dataImm;
            p->proc_scrCur++;
            break;
        case 0x10:
            return;
        default:
            p->proc_scrCur++;
            break;
        }
    }
}

/* Exact traversal order of RunProcessRecursive in src/proc.c:212-229. */
static void StepTree(struct Proc *p)
{
    if (!p)
        return;
    if (p->proc_prev)
        StepTree((struct Proc *)p->proc_prev);
    if (p->proc_lockCnt == 0 && !(p->proc_flags & HOST_PROC_STARTING))
    {
        if (p->proc_idleCb == NULL)
            RunScript(p);
        if (p->proc_idleCb != NULL)
            p->proc_idleCb(p);
        if (p->proc_flags & HOST_PROC_ENDED)
            return;
    }
    if (p->proc_child)
        StepTree((struct Proc *)p->proc_child);
}

int IsBattleDeamonActive(void)
{
    return sBanimActive;
}

#undef EnablePaletteSync
void EnablePaletteSync(void) {}
void Decompress(const void *src, void *dst)
{
    sLastDecompSrc = src;
    sLastDecompDst = dst;
}
void CopyToPaletteBuffer(const void *src, int offset, int size)
{
    (void)src;
    (void)offset;
    (void)size;
}
void Register2dChrMove(const void *src, void *dst, int w, int h)
{
    (void)dst;
    (void)w;
    (void)h;
    sLastMouthSrc = src;
}
extern u16 gObject_32x16[4], gObject_16x16[4];
void PutSpriteExt(int layer, int xOam1, int yOam0, const u16 *obj, int oam2)
{
    (void)layer;
    (void)xOam1;
    if (obj == gSprite_Face64x96 || obj == gSprite_Face64x96_Flipped
        || obj == gSprite_Face96x96 || obj == gSprite_Face96x96_Flipped)
    {
        sFaceBodySpriteDraws++;
    }
    else if (obj == gObject_32x16 || obj == gObject_16x16)
    {
        int tileOff = (oam2 & 0x3FF) - 0x40;
        if (tileOff == 24 || tileOff == 26 || tileOff == 88 || tileOff == 90)
        {
            int y = yOam0 & 0xFF;
            sEyeSpriteDraws++;
            sLastEyeOam2 = oam2 & 0x3FF;
            if (y == 80 + 3 * 8)
                sBossEyeSpriteDraws++;
            if (y == 80 + 4 * 8)
                sAmeliaEyeSpriteDraws++;
        }
    }
}
void PutSprite(int layer, int x, int y, const u16 *obj, int oam2)
{
    (void)layer;
    (void)x;
    (void)y;
    (void)obj;
    (void)oam2;
}
u32 AdvanceGetLCGRNValue(void)
{
    return 0;
}
u32 GetGameClock(void)
{
    return 0;
}
int GetTextDisplaySpeed(void)
{
    return sTextDisplaySpeed;
}
int Div(int a, int b)
{
    return a / b;
}
int Interpolate(int method, int lo, int hi, int x, int xmax)
{
    (void)method;
    return lo + (hi - lo) * x / (xmax ? xmax : 1);
}
void SetBlackPal(int id)
{
    (void)id;
}
struct PalFadeSt *StartPalFade(const u16 *pal, int bank, int dur, ProcPtr parent)
{
    (void)pal;
    (void)bank;
    (void)dur;
    (void)parent;
    return NULL;
}
void StartPalFadeToBlack(int bank, int dur, ProcPtr parent)
{
    (void)bank;
    (void)dur;
    (void)parent;
}
void StartTemporaryLock(ProcPtr proc, int frames)
{
    struct Proc *lockProc;

    if (!sHonorTempLock || frames <= 0 || proc == NULL)
        return;
    lockProc = (struct Proc *)Proc_StartBlocking(sTempLockScr, proc);
    if (lockProc != NULL)
        lockProc->proc_sleepTime = (s16)frames;
}
void LoadObjUIGfx(void) {}
void BG_SetPosition(u16 bg, u16 x, u16 y)
{
    (void)bg;
    (void)x;
    (void)y;
}
void BG_Fill(void *dest, int b)
{
    (void)dest;
    (void)b;
}
void BG_EnableSyncByMask(int mask)
{
    (void)mask;
}
void BG_EnableSync(int bg)
{
    (void)bg;
}
int GetBackgroundFromBufferPointer(u16 *ptr)
{
    (void)ptr;
    return 0;
}
int GetBackgroundTileDataOffset(int bg)
{
    (void)bg;
    return 0;
}
u16 *BG_GetMapBuffer(int bg)
{
    return bg == 0 ? gBG0TilemapBuffer : gBG1TilemapBuffer;
}
void InitTextFont(struct Font *f, void *vram, int chr, int pal)
{
    (void)f;
    (void)vram;
    (void)chr;
    (void)pal;
}
void SetTextFont(struct Font *f)
{
    (void)f;
}
void InitTalkTextFont(void) {}
void SetTextFontGlyphs(int g)
{
    (void)g;
}
void InitText(struct Text *t, int w)
{
    t->tile_width = (u8)w;
    t->x = 0;
}
void ClearText(struct Text *t)
{
    t->x = 0;
}
void Text_SetColor(struct Text *t, int c)
{
    (void)t;
    (void)c;
}
void Text_SetCursor(struct Text *t, int x)
{
    t->x = (u8)x;
}
int Text_GetCursor(struct Text *t)
{
    return t->x;
}
void PutText(struct Text *t, u16 *tm)
{
    (void)t;
    (void)tm;
}
void Text_InsertDrawString(struct Text *t, int x, int c, const char *s)
{
    (void)t;
    (void)x;
    (void)c;
    (void)s;
}
#ifdef FE8_TEXT_UTF8_ENABLED
#define TEST_TEXT_NEXT(s, tok) TextUtf8_Next((s), (tok))
#else
#define TEST_TEXT_NEXT(s, tok) TextUtf8_NextLegacy((s), (tok))
#endif

const char *Text_DrawCharacter(struct Text *t, const char *str)
{
    struct TextUtf8Token tok;
    const char *next = TEST_TEXT_NEXT(str, &tok);

    t->x = (u8)(t->x + 8);
    sLastDrawnTextX = t->x;
    return next;
}
const char *GetCharTextLen(const char *str, u32 *w)
{
    struct TextUtf8Token tok;

    *w = 8;
    return TEST_TEXT_NEXT(str, &tok);
}
int GetStringTextLen(const char *str)
{
    (void)str;
    return 16;
}
bool8 Text_ShouldAutoWrapWithinLimit(struct Text *t, const char *s, u32 limit)
{
    struct TextUtf8Token tok;

    if (!sUseLocalizedFont || t == NULL || s == NULL || t->x == 0)
        return 0;
    if (TEST_TEXT_NEXT(s, &tok) == s || tok.kind != TEXT_UTF8_TOKEN_SCALAR)
        return 0;
    sLastWrapLimit = (int)limit;
    return ((u32)t->x + 8u > limit) ? 1 : 0;
}
bool8 Text_ShouldAutoWrap(struct Text *t, const char *s)
{
    if (t == NULL)
        return 0;
    return Text_ShouldAutoWrapWithinLimit(t, s, (u32)t->tile_width * 8u);
}
char *GetStringFromIndex(int idx)
{
    (void)idx;
    return "";
}
char *GetStringFromIndexInBufferWithLimit(int idx, char *buf, u32 cap)
{
    (void)idx;
    if (buf != NULL && cap > 0)
        buf[0] = '\0';
    return buf;
}
char *GetTacticianName(void)
{
    return "Tact";
}
void Text_Skip(struct Text *t, int x)
{
    if (t != NULL)
        t->x = (u8)(t->x + x);
}
int NumberToStringAscii(int number, char *buf)
{
    return sprintf(buf, "%d", number);
}
int NumberToStringSJis(int number, char *buf)
{
    return sprintf(buf, "%d", number);
}
void m4aSongNumStart(u16 n)
{
    (void)n;
}
static int sFillRectCalls;
static int sMaxFillRectWidth;
static int sFillRectRowOverflow;

void SetDialogueSkipEvBit(void) {}
void TileMap_FillRect(u16 *tm, int w, int h, int fill)
{
    int x, y;
    sFillRectCalls++;
    if (w > sMaxFillRectWidth)
        sMaxFillRectWidth = w;
    if (tm >= gBG0TilemapBuffer && tm < gBG0TilemapBuffer + (32 * 32))
    {
        int idx = (int)(tm - gBG0TilemapBuffer);
        int col = idx & 31;
        int row = idx >> 5;
        /* Mirror asm/arm.s::TmFillRect inclusive (w + 1) x (h + 1) bounds. */
        if (w < 0 || h < 0 || col + w >= 32 || row + h >= 32)
        {
            sFillRectRowOverflow++;
            return;
        }
        for (y = 0; y <= h; y++)
            for (x = 0; x <= w; x++)
                tm[y * 32 + x] = (u16)fill;
    }
}
void DisplayUiHand(int x, int y)
{
    (void)x;
    (void)y;
}
void TalkChoice_OnBuy(void) {}
void TalkChoice_OnSell(void) {}
void InitSpriteTextFont(struct Font *f, void *v, int p)
{
    (void)f;
    (void)v;
    (void)p;
}
void InitSpriteText(struct Text *t)
{
    (void)t;
}
void SpriteText_Clear(struct Text *t)
{
    (void)t;
}
void SpriteText_DrawBackground(struct Text *t)
{
    (void)t;
}
void SetPrimaryHBlankHandler(void (*h)(void))
{
    (void)h;
}
void CallDelayed(void (*f)(void), int d)
{
    (void)f;
    (void)d;
}
void SetBlendConfig(u16 eff, u8 ca, u8 cb, u8 cy)
{
    (void)eff;
    (void)ca;
    (void)cb;
    (void)cy;
}
void SetBlendTargetA(int a, int b, int c, int d, int e)
{
    (void)a;
    (void)b;
    (void)c;
    (void)d;
    (void)e;
}
void SetBlendTargetB(int a, int b, int c, int d, int e)
{
    (void)a;
    (void)b;
    (void)c;
    (void)d;
    (void)e;
}
void SetBlendBackdropB(int a)
{
    (void)a;
}
void ArchiveCurrentPalettes(void) {}
void WriteFadedPaletteFromArchive(int r, int g, int b, u32 m)
{
    (void)r;
    (void)g;
    (void)b;
    (void)m;
}
int GetUnitPortraitId(struct Unit *u)
{
    (void)u;
    return 1;
}
struct Unit *gActiveUnit = NULL;
u8 Img_TalkBubbleOpening_A[4], Img_TalkBubbleOpening_B[4], Img_TalkBubbleOpening_C[4];
u8 Img_TalkBubbleOpening_D[4], Img_TalkBubbleOpening_E[4], Img_TalkBubble[4];
u16 Pal_TalkBubble[16], Pal_TalkBubble_Inverted[16], Pal_Text[16], Pal_Text_Inverted[16];
u8 Pal_TalkText[32];
u8 gGenericIcon_0[4], gGenericIcon_1[4], gGenericIcon_2[4], gGenericIcon_3[4];
u16 gGenericIcon_4[16], gGenericIcon_5[16], gGenericIcon_6[16];
u8 gBattleForecast_0[8], gBattleForecast_1[8];
u16 gObject_32x16[4] = { 1, 0, 0, 0 };
u16 gObject_16x16[4] = { 1, 0, 0, 0 };
struct ProcCmd ProcScr_CamMove[] = { PROC_END };
void CallARM_FillTileRect(u16 *tm, const void *tsa, int tileref)
{
    (void)tm;
    (void)tsa;
    (void)tileref;
}
void PutAppliedBitmap(u16 *tm, int tileref, int w, int h)
{
    (void)tm;
    (void)tileref;
    (void)w;
    (void)h;
}
void RegisterDataMove(const void *s, void *d, int sz)
{
    (void)s;
    (void)d;
    (void)sz;
}
void CpuFastSet(const void *s, void *d, u32 c)
{
    (void)s;
    (void)d;
    (void)c;
}
void TryLockProc(ProcPtr p)
{
    ((struct Proc *)p)->proc_lockCnt++;
}
void TryUnlockProc(ProcPtr p)
{
    if (((struct Proc *)p)->proc_lockCnt > 0)
        ((struct Proc *)p)->proc_lockCnt--;
}

static void StepFrame(u16 newKeys)
{
    sKeys.newKeys = newKeys;
    sFaceBodySpriteDraws = 0;
    sEyeSpriteDraws = 0;
    sBossEyeSpriteDraws = 0;
    sAmeliaEyeSpriteDraws = 0;
    StepTree(gProcTreeRootArray[3]);
    StepTree(gProcTreeRootArray[5]);
}

static int CountActiveFaces(void)
{
    return (gFaces[0] != NULL) + (gFaces[1] != NULL)
        + (gFaces[2] != NULL) + (gFaces[3] != NULL);
}

static int MouthIsBoss(void)
{
    return sLastMouthSrc >= (const void *)sBossMouth
        && sLastMouthSrc < (const void *)(sBossMouth + sizeof(sBossMouth));
}

static int MouthIsAmelia(void)
{
    return sLastMouthSrc >= (const void *)sAmeliaMouth
        && sLastMouthSrc < (const void *)(sAmeliaMouth + sizeof(sAmeliaMouth));
}

static void TestSequentialUnclearedBanimScript(void)
{
    /* [OpenMidLeft][LoadFace][FID=1]Boss[A][OpenMidRight][LoadFace][FID=2]Amelia[A][X] */
    static const char script[] =
        "\x09\x10\x01\x01" "Boss" "\x03"
        "\x0C\x10\x02\x01" "Amelia" "\x03\x00";
    int f;
    int sawAmeliaTalkingFrameWithBossMouth = 0;

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    sTextDisplaySpeed = 2;
    sUseLocalizedFont = 0;
    SetupFaceGfxData(0);
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);

    for (f = 0; f < 60; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(MouthIsBoss());

    StepFrame(A_BUTTON);
    for (f = 0; f < 60; f++)
    {
        StepFrame(0);
        if (sTalkState->activeFaceSlot == 4
            && sTalkState->faces[4] != NULL
            && (GetFaceDisplayBits(sTalkState->faces[4]) & FACE_DISP_TALK_1) != 0
            && MouthIsBoss())
        {
            sawAmeliaTalkingFrameWithBossMouth = 1;
        }
    }

#ifndef FE8_ARCHIVAL_BUILD
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    CHECK(gFaces[1] == NULL);
    CHECK(gFaces[0]->xPos == 208);
    CHECK(sFaceBodySpriteDraws == 1);
    CHECK(MouthIsAmelia());
    CHECK(!MouthIsBoss());
    CHECK(sawAmeliaTalkingFrameWithBossMouth == 0);

    /* Force blink countdown to 0 and verify only Amelia's eye y=112 renders. */
    gFaces[0]->pBlinkProc->unk_38 = 0;
    StepFrame(0);
    StepFrame(0);
    CHECK(sEyeSpriteDraws == 1);
    CHECK(sAmeliaEyeSpriteDraws == 1);
    CHECK(sBossEyeSpriteDraws == 0);
#else
    /*
     * Archival negative control under real RunProcessRecursive older-first sibling
     * traversal: while Amelia is actively talking (FACE_DISP_TALK_1), gFaces[0]'s
     * idle branch DMAs boss's closed mouth every frame, overwriting Amelia's mouth
     * on frames where gFaces[1]'s --unk_32 >= 0 skips DMA, AND gFaces[0]'s blink
     * proc draws boss-height eye sprites (y=104) alongside Amelia's (y=112).
     */
    CHECK(CountActiveFaces() == 2);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(gFaces[1] != NULL && gFaces[1]->faceId == 2);
    CHECK(sFaceBodySpriteDraws == 2);
    CHECK(sawAmeliaTalkingFrameWithBossMouth == 1);
    gFaces[0]->pBlinkProc->unk_38 = 0;
    gFaces[1]->pBlinkProc->unk_38 = 0;
    StepFrame(0);
    StepFrame(0);
    CHECK(sEyeSpriteDraws == 2);
    CHECK(sBossEyeSpriteDraws == 1);
    CHECK(sAmeliaEyeSpriteDraws == 1);
#endif
    sTextDisplaySpeed = 0;
}

#ifndef FE8_ARCHIVAL_BUILD
static void TestUpfrontDualLoadAndPreTextEyeControlReload(void)
{
    /*
     * [OpenMidLeft][LoadFace][FID=1][OpenMidRight][LoadFace][FID=2]Amelia[A]
     * [OpenMidLeft][CloseEyes]Boss[A][X]
     */
    static const char script[] =
        "\x09\x10\x01\x01"
        "\x0C\x10\x02\x01" "Amelia" "\x03"
        "\x09\x80\x1D" "Boss" "\x03\x00";
    int f;

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);

    for (f = 0; f < 50; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    CHECK(gFaces[0]->xPos == 208);
    CHECK(MouthIsAmelia());

    StepFrame(A_BUTTON);
    for (f = 0; f < 50; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(gFaces[0]->xPos == 32);
    /* [CloseEyes] (0x80 0x1D -> SetFaceEyeControl(..., 2)) must apply AFTER reload! */
    CHECK(gFaces[0]->pBlinkProc != NULL && gFaces[0]->pBlinkProc->unk_32 == 2);
    CHECK(sEyeSpriteDraws == 1);
    CHECK(sBossEyeSpriteDraws == 1);
    CHECK(sLastEyeOam2 == 0x40 + 88);
    CHECK(MouthIsBoss());
}

static void TestStartTalkExtPreservesInheritedFacesForTextShow2(void)
{
    /*
     * 1. Full-width portrait ID >= 0xFF (FID = 0x100 -> encoded \x00\x02) across:
     *    (a) [ClearFace][OpenMidLeft] temporary zero-face fadeout interval within
     *        one TalkProc (r5059829682), and
     *    (b) Two successive talk processes (TEXTSHOW -> TEXTSHOW2, r5059629249).
     */
    static const char clearThenReloadHighIdMsg[] =
        "\x09\x10\x00\x02" "HighBoss" "\x03"
        "\x0C\x10\x02\x01" "Amelia" "\x03"
        "\x11\x09" "Reloaded" "\x03\x00";
    static const char firstMsg[] =
        "\x09\x10\x00\x02" "Oneill" "\x03"
        "\x0C\x10\x02\x01" "Amelia" "\x03\x00";
    static const char secondMsg[] =
        "\x09" "Return" "\x03\x00";
    static const char postRemaMsg[] =
        "\x09\x80\x1D\x00";
    int f;

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, clearThenReloadHighIdMsg);
    for (f = 0; f < 45; f++)
        StepFrame(0);
    StepFrame(A_BUTTON);
    for (f = 0; f < 45; f++)
        StepFrame(0);
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    /* Press A -> [ClearFace] fades out FID=2 (0 faces alive during 16f lock), then [OpenMidLeft] reloads FID=0x100! */
    StepFrame(A_BUTTON);
    for (f = 0; f < 55; f++)
        StepFrame(0);
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 0x100);
    CHECK(gFaces[0]->xPos == 32);
    CHECK(MouthIsBoss());
    EndTalk();

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, firstMsg);
    for (f = 0; f < 40; f++)
        StepFrame(0);
    StepFrame(A_BUTTON);
    for (f = 0; f < 40; f++)
        StepFrame(0);
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    CHECK(sTalkState->faces[1] == NULL);
    StepFrame(A_BUTTON);
    for (f = 0; f < 10; f++)
        StepFrame(0);
    EndTalk();

    /* TEXTSHOW2 continuation without InitTalk: evicted slot 1 reloads FID=0x100! */
    StartTalk(1, 1, secondMsg);
    for (f = 0; f < 40; f++)
        StepFrame(0);
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 0x100);
    CHECK(gFaces[0]->xPos == 32);
    CHECK(MouthIsBoss());
    EndTalk();

    /* After REMA / ResetFaces ends all faces, a fresh StartTalk does NOT resurrect stale IDs. */
    ResetFaces();
    StartTalk(1, 1, postRemaMsg);
    for (f = 0; f < 20; f++)
        StepFrame(0);
    CHECK(CountActiveFaces() == 0);
    EndTalk();

    /*
     * Process-reuse regression (r5059902921): StartFaceAuto reuses a freed sPool[0]
     * slot whose payload still holds stale/poisoned banimFaceIds without InitTalk;
     * StartFace must zero banimFaceIds so StartTalkExt does not copy stale IDs!
     */
    SetupFaceGfxDataInBanim();
    StartFaceAuto(2, 208, 80, 0);
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    StartTalk(1, 1, postRemaMsg);
    for (f = 0; f < 20; f++)
        StepFrame(0);
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    EndTalk();
}

static void TestOrphanedGFacesFromInitTalkAreEvictedCleanly(void)
{
    static const char script[] = "\x0C\x10\x02\x01" "Solo" "\x03\x00";
    int f;

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    ResetFaces();
    SetupFaceGfxDataInBanim();
    StartFaceAuto(1, 32, 80, FACE_DISP_FLIPPED);
    CHECK(CountActiveFaces() == 1);

    /* InitTalk -> ClearTalkFaceRefs orphans gFaces[0] outside sTalkState->faces[]. */
    InitTalk(0x80, 2, 0);
    CHECK(sTalkState->faces[1] == NULL);
    CHECK(CountActiveFaces() == 1);

    StartTalk(1, 1, script);
    for (f = 0; f < 40; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    CHECK(gFaces[1] == NULL);
    CHECK(MouthIsAmelia());
}

static void TestPendingFaceEndAndNullControlsAreSafeInBanim(void)
{
    /* [OpenMidLeft][LoadFace][FID=1]Hi[A][ClearFace][CloseEyes][OpenMidRight][LoadFace][FID=2]Yo[OpenMidLeft][Wink][ClearFace][OpenMidRight]Ok[A][X] */
    static const char script[] =
        "\x09\x10\x01\x01" "Hi" "\x03\x11\x80\x1D"
        "\x0C\x10\x02\x01" "Yo"
        "\x09\x80\x1F\x11"
        "\x0C" "Ok" "\x03\x00";
    int f;

    ResetProcPool();
    sBanimActive = 1;
    /* Bypass StartTemporaryLock so [LoadFace] races an active gProcScr_FaceEndIn8Frames. */
    sHonorTempLock = 0;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);

    for (f = 0; f < 30; f++)
        StepFrame(0);
    StepFrame(A_BUTTON);
    for (f = 0; f < 30; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    CHECK(MouthIsAmelia());
}

#ifdef FE8_TEXT_UTF8_ENABLED
static void TestBanimAutoWrapUses144PxBubbleInnerWidth(void)
{
    /* 19 ASCII scalars * 8px = 152px (> 144px banim Win0, <= 240px map tile_width). */
    static const char script[] =
        "\x0C\x10\x02\x01" "1234567890123456789" "\x03\x00";
    int f;

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    sUseLocalizedFont = 1;
    sLastWrapLimit = 0;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);
    for (f = 0; f < 50; f++)
        StepFrame(0);
    CHECK(sLastWrapLimit == 144);
    CHECK(sTalkState->lineActive == 1);

    /* Map mode keeps full 30-tile (240px) allocation without wrapping at 152px. */
    ResetProcPool();
    sBanimActive = 0;
    sLastWrapLimit = 0;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);
    for (f = 0; f < 50; f++)
        StepFrame(0);
    CHECK(sLastWrapLimit == 240);
    CHECK(sTalkState->lineActive == 0);

    /*
     * 3-line & 4-line auto-wrap scroll regression (r5059551341):
     * 55 scalars * 8px = 3 full 144px lines (3 * 18 = 54) + 1 scalar on line 4 at
     * instant print speed (printDelay == 0). Must invoke TalkShiftClear twice
     * (topTextNum == 2) without stalling when lineActive == lines (2).
     */
    {
        static const char fourLineBanimScript[] =
            "\x0C\x10\x02\x01"
            "123456789012345678"
            "123456789012345678"
            "123456789012345678"
            "Z\x03\x00";
        static const char threeLineMapScript[] =
            "\x0C\x10\x02\x01"
            "123456789012345678901234567890"
            "123456789012345678901234567890"
            "M\x03\x00";

        ResetProcPool();
        sBanimActive = 1;
        sLastDrawnTextX = 0;
        ResetFaces();
        InitTalk(0x80, 2, 0);
        StartTalk(1, 1, fourLineBanimScript);
        for (f = 0; f < 100; f++)
            StepFrame(0);
        CHECK(sTalkState->topTextNum == 2);
        CHECK(sTalkState->lineActive == 1);
        CHECK(sLastDrawnTextX == 8);

        ResetProcPool();
        sBanimActive = 0;
        sLastDrawnTextX = 0;
        ResetFaces();
        InitTalk(0x80, 2, 0);
        StartTalk(1, 1, threeLineMapScript);
        for (f = 0; f < 80; f++)
            StepFrame(0);
        CHECK(sTalkState->topTextNum == 1);
        CHECK(sTalkState->lineActive == 1);
        CHECK(sLastDrawnTextX == 8);
    }

    sUseLocalizedFont = 0;
}

#endif

static void TestCloseSpeechFastSameWidthConcatenatesInRuntime(void)
{
    /*
     * Proves the exact src/scene.c behavior modeled by adapter.py:
     * after "Hi[A][CloseSpeechFast]" sets speakingFaceSlot == 1, the two equal-width
     * 12-char ("A"*12 -> 96px + 12px [A] = 108px -> activeWidth=16) segments across
     * [CloseSpeechFast] keep TalkHasCorrectBubble() == 1 and concatenate onto one
     * 192px line without calling ClearTalkBubble().
     */
    static const char script[] =
        "\x09\x10\x01\x01" "Hi\x03\x14"
        "AAAAAAAAAAAA\x03\x14"
        "AAAAAAAAAAAA\x03\x00";
    int f;

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    sUseLocalizedFont = 0;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);
    for (f = 0; f < 40; f++)
        StepFrame(0);
    StepFrame(A_BUTTON);
    for (f = 0; f < 45; f++)
        StepFrame(0);
    CHECK(sTalkState->activeWidth == 16);
    CHECK(sTalkState->speakingWidth == 16);
    StepFrame(A_BUTTON);
    for (f = 0; f < 45; f++)
        StepFrame(0);
    CHECK(sTalkState->activeWidth == 16);
    /* 24 'A's * 8px = 192px > 144px because ClearTalkBubble() was NOT called! */
    CHECK(sLastDrawnTextX == 192);
}

static void TestMapModePreservesMultiFaceCoexistence(void)
{
    static const char script[] =
        "\x09\x10\x01\x01"
        "\x0C\x10\x02\x01" "Map" "\x03\x00";
    static const char banimScript[] =
        "\x09\x10\x01\x01" "Hit" "\x03\x00";
    union HostProcSlot *talkSlot;
    union HostProcSlot *faceSlot;
    int f;
    int i;

    ResetProcPool();
    sBanimActive = 0;
    sHonorTempLock = 1;
    ResetFaces();
    sProcFindCalls = 0;
    InitTalk(0x80, 2, 0);
    /* Non-banim InitTalk / ClearTalkFaceRefs must not scan sProcArray (SetBackground VBlank budget). */
    CHECK(sProcFindCalls == 0);
    talkSlot = (union HostProcSlot *)StartTalk(1, 1, script);
    CHECK(talkSlot != NULL);

    for (f = 0; f < 45; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 2);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(gFaces[1] != NULL && gFaces[1]->faceId == 2);
    CHECK(gFaces[0]->oam2 != gFaces[1]->oam2);
    CHECK(sFaceBodySpriteDraws == 2);
    /* Non-banim TalkProc payload (+0x2C..+0x3B) must stay completely untouched (0xA5A5). */
    for (i = 0; i < 8; i++)
        CHECK(talkSlot->talk.banimFaceIds[i] == 0xA5A5);

    /* In banim mode, EndTalk and EndFace zero banimFaceIds before freeing proc slots. */
    ResetProcPool();
    sBanimActive = 1;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    talkSlot = (union HostProcSlot *)StartTalk(1, 1, banimScript);
    for (f = 0; f < 40; f++)
        StepFrame(0);
    faceSlot = (union HostProcSlot *)gFaces[0];
    CHECK(talkSlot != NULL && faceSlot != NULL);
    CHECK(talkSlot->talk.banimFaceIds[1] == 1);
    CHECK(faceSlot->face.banimFaceIds[1] == 1);
    EndTalk();
    EndFace(gFaces[0]);
    for (i = 0; i < 8; i++)
    {
        CHECK(talkSlot->talk.banimFaceIds[i] == 0);
        CHECK(faceSlot->face.banimFaceIds[i] == 0);
    }
}

static void TestFaceChangeResetsMouthCountdownImmediately(void)
{
    struct FaceBlinkProc *mouthProc;

    ResetProcPool();
    sBanimActive = 0;
    ResetFaces();
    StartFace(0, 1, 48, 80, FACE_DISP_KIND(FACE_96x80) | FACE_DISP_TALK_1);
    StepFrame(0);
    mouthProc = (struct FaceBlinkProc *)gFaces[0]->unk_44;
    CHECK(mouthProc != NULL);
    mouthProc->unk_32 = 7;
    sLastMouthSrc = sBossMouth;

    StartFaceChange(gFaces[0], 2);
    StepFrame(0);
    StepFrame(0);
    StepFrame(0);
    StepFrame(0);
    StepFrame(0);

    CHECK(gFaces[0]->faceId == 2);
    CHECK(MouthIsAmelia());
}
static void TestMapTalkBubbleBoundsAndWin0Clamp(void)
{
    /* Oversized map dialogue (30 * 8px = 240px + 12px [A] = 252px -> unclamped width=34)
     * on OpenMidRight (xAnchor=22, kind=1) and OpenMidLeft (xAnchor=6, kind=0) must clamp
     * to width<=28, x>=1, x+width<=29 so WIN0H never underflows (left > right) or clips BG0. */
    static const char rightOversized[] =
        "\x0C\x10\x02\x01" "123456789012345678901234567890" "\x03\x00";
    static const char leftOversized[] =
        "\x09\x10\x01\x01" "123456789012345678901234567890" "\x03\x00";
    static const int testWidths[] = { 0, 2, 16, 28, 29, 30, 31, 36 };
    static const int testAnchors[] = { 6, 22 };
    int i, j, f;

    for (i = 0; i < 2; i++)
    {
        for (j = 0; j < 8; j++)
        {
            ResetProcPool();
            sBanimActive = 0;
            memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
            ResetFaces();
            InitTalk(0x80, 2, 0);
            PutTalkBubble(testAnchors[i], 8, testWidths[j], 6);
            CHECK(sTalkState->xText >= 2);
            CHECK(gLCDControlBuffer.win0_left >= 16);
            CHECK(gLCDControlBuffer.win0_right <= 224);
            CHECK(gLCDControlBuffer.win0_left < gLCDControlBuffer.win0_right);
        }
    }

    /* Narrowing-boundary regression (r5066648638): 252 * 8px + 12px [A] = 2028px ->
     * 2 + (2028+7)/8 = 256 tiles, which wraps to 0 if narrowed to u8 before clamping! */
    {
        char wrap256[4 + 252 + 2];
        wrap256[0] = 0x0C; wrap256[1] = 0x10; wrap256[2] = 0x02; wrap256[3] = 0x01;
        memset(wrap256 + 4, 'M', 252);
        wrap256[4 + 252] = 0x03;
        wrap256[4 + 253] = 0x00;

        ResetProcPool();
        sBanimActive = 0;
        sUseLocalizedFont = 0;
        memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
        ResetFaces();
        InitTalk(0x80, 2, 0);
        StartTalk(1, 1, wrap256);
        for (f = 0; f < 40; f++)
            StepFrame(0);
        CHECK(sTalkState->activeWidth == 28);
        CHECK(sTalkState->speakingWidth == 28);
        CHECK(sTalkState->xText == 2);
        CHECK(gLCDControlBuffer.win0_left == 16);
        CHECK(gLCDControlBuffer.win0_right == 224);
    }

    ResetProcPool();
    sBanimActive = 0;
    sUseLocalizedFont = 0;
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, rightOversized);
    for (f = 0; f < 40; f++)
        StepFrame(0);
    CHECK(sTalkState->activeWidth == 28);
    CHECK(sTalkState->speakingWidth == 28);
    CHECK(sTalkState->xText == 2);
    CHECK(gLCDControlBuffer.win0_left == 16);
    CHECK(gLCDControlBuffer.win0_right == 224);

    ResetProcPool();
    sBanimActive = 0;
    memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, leftOversized);
    for (f = 0; f < 40; f++)
        StepFrame(0);
    CHECK(sTalkState->activeWidth == 28);
    CHECK(sTalkState->speakingWidth == 28);
    CHECK(sTalkState->xText == 2);
    CHECK(gLCDControlBuffer.win0_left == 16);
    CHECK(gLCDControlBuffer.win0_right == 224);

    /* Control-recalculation shift/clear regression (r5067561836):
     * 0x12 (NormalPrint), 0x13 (FastPrint), and 0x14 (CloseSpeechFast) followed by a
     * >28-tile suffix must keep sTalkState->activeWidth clamped to <= 28 so subsequent
     * TalkShiftClearAll_OnInit ([NL2]) and TalkShiftClear_OnInit (line 3 [NL]) never
     * write past the 32-column BG0 tilemap row. */
    {
        static const unsigned char recalcCtrls[3] = { 0x12, 0x13, 0x14 };
        int cIdx;
        for (cIdx = 0; cIdx < 3; cIdx++)
        {
            char script[160];
            int pos = 0;
            /* OpenMidRight + LoadFace + short line + [A] + ctrl + 40 'M's + [NL2] + 3 lines */
            script[pos++] = 0x0C; script[pos++] = 0x10; script[pos++] = 0x02; script[pos++] = 0x01;
            script[pos++] = 'H'; script[pos++] = 'i'; script[pos++] = 0x03;
            script[pos++] = (char)recalcCtrls[cIdx];
            memset(script + pos, 'M', 40); pos += 40;
            script[pos++] = 0x02; /* [NL2] -> TalkShiftClearAll_OnInit */
            script[pos++] = 'A'; script[pos++] = 0x01; /* [NL] */
            script[pos++] = 'B'; script[pos++] = 0x01; /* [NL] -> lineActive==2 */
            script[pos++] = 'C'; /* triggers TalkShiftClear_OnInit & OnLoop */
            script[pos++] = 0x03;
            script[pos++] = 0x00;

            ResetProcPool();
            sBanimActive = 0;
            sUseLocalizedFont = 0;
            sFillRectCalls = 0;
            sMaxFillRectWidth = 0;
            sFillRectRowOverflow = 0;
            memset(gBG0TilemapBuffer, 0x5A, sizeof(gBG0TilemapBuffer));
            memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
            ResetFaces();
            InitTalk(0x80, 2, 0);
            StartTalk(1, 1, script);
            for (f = 0; f < 40; f++)
                StepFrame(0);
            StepFrame(A_BUTTON);
            for (f = 0; f < 160; f++)
                StepFrame(0);
            CHECK(sTalkState->activeWidth == 28);
            CHECK(sTalkState->speakingWidth == 28);
            CHECK(sTalkState->xText == 2);
            CHECK(sFillRectCalls >= 2);
            CHECK(sMaxFillRectWidth <= 26);
            CHECK(sFillRectRowOverflow == 0);
            CHECK(gLCDControlBuffer.win0_left == 16);
            CHECK(gLCDControlBuffer.win0_right == 224);

            /* Immediate-[NL2] regression (r5067873813):
             * Right-anchored narrow bubble ([G] with 1-digit number -> xText >= 15,
             * speakingWidth < 28) followed by [NormalPrint]/[FastPrint]/[CloseSpeechFast]
             * + immediate [NL2] + 24 'M's must clear using the displayed bubble's geometry
             * (never spilling past column 32) before reopening the widened 28-tile bubble. */
            pos = 0;
            script[pos++] = 0x0C; script[pos++] = 0x10; script[pos++] = 0x02; script[pos++] = 0x01;
            script[pos++] = (char)0x80; script[pos++] = 0x05; script[pos++] = 0x03; /* [G][A] */
            script[pos++] = (char)recalcCtrls[cIdx];
            script[pos++] = 0x02; /* immediate [NL2] BEFORE bubble repositions */
            memset(script + pos, 'M', 24); pos += 24;
            script[pos++] = 0x03;
            script[pos++] = 0x00;

            ResetProcPool();
            sBanimActive = 0;
            sUseLocalizedFont = 0;
            sFillRectCalls = 0;
            sMaxFillRectWidth = 0;
            sFillRectRowOverflow = 0;
            memset(gBG0TilemapBuffer, 0x5A, sizeof(gBG0TilemapBuffer));
            memset(&gLCDControlBuffer, 0, sizeof(gLCDControlBuffer));
            ResetFaces();
            InitTalk(0x80, 2, 0);
            SetTalkNumber(1);
            StartTalk(1, 1, script);
            for (f = 0; f < 40; f++)
                StepFrame(0);
            StepFrame(A_BUTTON);
            for (f = 0; f < 160; f++)
                StepFrame(0);
            CHECK(sFillRectCalls >= 1);
            CHECK(sFillRectRowOverflow == 0);
            CHECK(sTalkState->activeWidth == 28);
            CHECK(sTalkState->speakingWidth == 28);
            CHECK(sTalkState->xText == 2);
            CHECK(gLCDControlBuffer.win0_left == 16);
            CHECK(gLCDControlBuffer.win0_right == 224);
        }
    }

    /* Narrow-bubble -> wider no-bubble scrolling regression (r5067961685, r5067961700, r5067961712):
     * After a narrow displayed bubble leaves stale speakingWidth=6, starting a wider no-bubble
     * dialogue at xText=8 with activeWidth=28 and [NL2] must:
     * 1) ignore stale speakingWidth (clearing > 4 columns, not 4), and
     * 2) cap inclusive TmFillRect width at 31 - xText = 23 so column 0 of the next BG0 row
     *    remains untouched (0x5A5A) with zero row overflow. */
    {
        static const char narrowBubble[] = "\x0C\x10\x02\x01" "Hi" "\x03\x00";
        char wideNoBubble[64];
        int pos = 0;
        memset(wideNoBubble + pos, 'M', 28); pos += 28;
        wideNoBubble[pos++] = 0x02; /* [NL2] -> TalkShiftClearAll_OnInit */
        wideNoBubble[pos++] = 'Z';
        wideNoBubble[pos++] = 0x03;
        wideNoBubble[pos++] = 0x00;

        ResetProcPool();
        sBanimActive = 0;
        sUseLocalizedFont = 0;
        ResetFaces();
        InitTalk(0x80, 2, 0);
        StartTalk(1, 1, narrowBubble);
        for (f = 0; f < 40; f++)
            StepFrame(0);
        CHECK(sTalkState->speakingWidth == 6);
        EndTalk();

        sFillRectCalls = 0;
        sMaxFillRectWidth = 0;
        sFillRectRowOverflow = 0;
        memset(gBG0TilemapBuffer, 0x5A, sizeof(gBG0TilemapBuffer));
        InitTalk(0x80, 2, 0);
        StartTalkExt(8, 8, wideNoBubble, NULL);
        SetTalkFlag(TALK_FLAG_NOBUBBLE);
        for (f = 0; f < 100; f++)
            StepFrame(0);
        CHECK(sFillRectCalls >= 1);
        CHECK(sFillRectRowOverflow == 0);
        CHECK(sMaxFillRectWidth == 23);
        /* Row yText+4+1 = 13 column 0 must not be clobbered by inclusive row spill. */
        CHECK(gBG0TilemapBuffer[13 * 32 + 0] == 0x5A5A);
    }
}
#endif

int main(void)
{
    TestSequentialUnclearedBanimScript();
#ifndef FE8_ARCHIVAL_BUILD
    TestUpfrontDualLoadAndPreTextEyeControlReload();
    TestStartTalkExtPreservesInheritedFacesForTextShow2();
    TestOrphanedGFacesFromInitTalkAreEvictedCleanly();
    TestPendingFaceEndAndNullControlsAreSafeInBanim();
#ifdef FE8_TEXT_UTF8_ENABLED
    TestBanimAutoWrapUses144PxBubbleInnerWidth();
#endif
    TestCloseSpeechFastSameWidthConcatenatesInRuntime();
    TestMapModePreservesMultiFaceCoexistence();
    TestFaceChangeResetsMouthCountdownImmediately();
    TestMapTalkBubbleBoundsAndWin0Clamp();
#endif
    if (sFailures != 0)
        return 1;
    printf("banim_talk_face_host_test: ok\n");
    return 0;
}
