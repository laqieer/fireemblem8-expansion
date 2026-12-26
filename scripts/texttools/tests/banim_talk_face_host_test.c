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

static u8 sBossImg[32] = { 0x11 };
static u8 sBossMouth[64 * 32];
static u16 sBossPal[16] = { 0x1111 };

static u8 sAmeliaImg[32] = { 0x22 };
static u8 sAmeliaMouth[64 * 32];
static u16 sAmeliaPal[16] = { 0x2222 };

const struct FaceData portrait_data[4] = {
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
        .yEyes = 3,
        .blinkKind = 1,
    },
};

static const void *sLastDecompSrc;
static void *sLastDecompDst;
static const void *sLastMouthSrc;
static int sFaceBodySpriteDraws;

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

static struct Proc sPool[64];
static int sPoolUsed[64];
struct Proc *gProcTreeRootArray[8];

static void RunScript(struct Proc *p);

static void ResetProcPool(void)
{
    memset(sPool, 0, sizeof(sPool));
    memset(sPoolUsed, 0, sizeof(sPoolUsed));
    memset(gProcTreeRootArray, 0, sizeof(gProcTreeRootArray));
    memset(gFaces, 0, sizeof(gFaces));
}

static struct Proc *AllocProcHost(const struct ProcCmd *scr, ProcPtr parent)
{
    int i;

    for (i = 0; i < 64; i++)
    {
        if (!sPoolUsed[i])
        {
            sPoolUsed[i] = 1;
            memset(&sPool[i], 0, sizeof(sPool[i]));
            sPool[i].proc_script = scr;
            sPool[i].proc_scrCur = scr;
            sPool[i].proc_parent = parent;
            if ((uintptr_t)parent >= 8 && parent != NULL)
            {
                struct Proc *par = (struct Proc *)parent;
                sPool[i].proc_next = par->proc_child;
                if (par->proc_child)
                    ((struct Proc *)par->proc_child)->proc_prev = &sPool[i];
                par->proc_child = &sPool[i];
            }
            else
            {
                int r = (int)(uintptr_t)parent;
                sPool[i].proc_next = gProcTreeRootArray[r];
                if (gProcTreeRootArray[r])
                    gProcTreeRootArray[r]->proc_prev = &sPool[i];
                gProcTreeRootArray[r] = &sPool[i];
            }
            RunScript(&sPool[i]);
            return &sPool[i];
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

    if (p && p->proc_script && (uintptr_t)parent >= 8)
    {
        p->proc_flags |= 2;
        ((struct Proc *)parent)->proc_lockCnt++;
    }
    return p;
}

ProcPtr Proc_Find(const struct ProcCmd *scr)
{
    int i;

    for (i = 0; i < 64; i++)
    {
        if (sPoolUsed[i] && sPool[i].proc_script == scr)
            return &sPool[i];
    }
    return NULL;
}

void Proc_FindBegin(struct ProcFindIterator *it, const struct ProcCmd *scr)
{
    it->script = scr;
    it->count = 0;
    it->proc = NULL;
}

ProcPtr Proc_FindNext(struct ProcFindIterator *it)
{
    while (it->count < 64)
    {
        int idx = it->count++;
        if (sPoolUsed[idx] && sPool[idx].proc_script == it->script)
        {
            it->proc = &sPool[idx];
            return it->proc;
        }
    }
    it->proc = NULL;
    return NULL;
}

void Proc_Break(ProcPtr p)
{
    struct Proc *pr = (struct Proc *)p;

    if (pr && pr->proc_idleCb)
    {
        pr->proc_idleCb = NULL;
        pr->proc_scrCur++;
    }
}

void Proc_Goto(ProcPtr p, int label)
{
    struct Proc *pr = (struct Proc *)p;
    const struct ProcCmd *c;

    for (c = pr->proc_script; c && c->opcode != 0; c++)
    {
        if (c->opcode == 0x0B && c->dataImm == label)
        {
            pr->proc_scrCur = c + 1;
            pr->proc_idleCb = NULL;
            return;
        }
    }
}

void Proc_End(ProcPtr p)
{
    struct Proc *pr = (struct Proc *)p;
    int idx;

    if (!pr)
        return;
    idx = (int)(pr - sPool);
    if (idx < 0 || idx >= 64 || !sPoolUsed[idx])
        return;
    while (pr->proc_child)
        Proc_End(pr->proc_child);
    if (pr->proc_endCb)
        pr->proc_endCb(pr);
    if (pr->proc_prev)
        ((struct Proc *)pr->proc_prev)->proc_next = pr->proc_next;
    else if ((uintptr_t)pr->proc_parent < 8)
        gProcTreeRootArray[(uintptr_t)pr->proc_parent] = pr->proc_next;
    else
        ((struct Proc *)pr->proc_parent)->proc_child = pr->proc_next;
    if (pr->proc_next)
        ((struct Proc *)pr->proc_next)->proc_prev = pr->proc_prev;
    if ((pr->proc_flags & 2) && (uintptr_t)pr->proc_parent >= 8)
        ((struct Proc *)pr->proc_parent)->proc_lockCnt--;
    sPoolUsed[idx] = 0;
    pr->proc_script = NULL;
    pr->proc_idleCb = NULL;
}

void Proc_EndEach(const struct ProcCmd *scr)
{
    int i;

    for (i = 0; i < 64; i++)
    {
        if (sPoolUsed[i] && sPool[i].proc_script == scr)
            Proc_End(&sPool[i]);
    }
}

void Proc_ForEach(const struct ProcCmd *scr, ProcFunc fn)
{
    int i;

    for (i = 0; i < 64; i++)
    {
        if (sPoolUsed[i] && sPool[i].proc_script == scr)
            fn(&sPool[i]);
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
            break;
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
            p->proc_sleepTime = c->dataImm;
            p->proc_idleCb = SleepRepeat;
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

static void StepTree(struct Proc *p)
{
    while (p)
    {
        struct Proc *next = p->proc_next;

        if (p->proc_lockCnt == 0)
        {
            if (p->proc_idleCb)
                p->proc_idleCb(p);
            if (p->proc_script && !p->proc_idleCb && p->proc_lockCnt == 0)
                RunScript(p);
        }
        if (p->proc_script && p->proc_child)
            StepTree(p->proc_child);
        p = next;
    }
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
void PutSpriteExt(int layer, int xOam1, int yOam0, const u16 *obj, int oam2)
{
    (void)layer;
    (void)xOam1;
    (void)yOam0;
    (void)oam2;
    if (obj == gSprite_Face64x96 || obj == gSprite_Face64x96_Flipped
        || obj == gSprite_Face96x96 || obj == gSprite_Face96x96_Flipped)
    {
        sFaceBodySpriteDraws++;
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
    return 0;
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
const char *Text_DrawCharacter(struct Text *t, const char *str)
{
    struct TextUtf8Token tok;
    const char *next = TextUtf8_Next(str, &tok);

    t->x = (u8)(t->x + 8);
    return next;
}
const char *GetCharTextLen(const char *str, u32 *w)
{
    struct TextUtf8Token tok;

    *w = 8;
    return TextUtf8_Next(str, &tok);
}
int GetStringTextLen(const char *str)
{
    (void)str;
    return 16;
}
bool8 Text_ShouldAutoWrap(struct Text *t, const char *s)
{
    (void)t;
    (void)s;
    return 0;
}
char *GetStringFromIndex(int idx)
{
    (void)idx;
    return "";
}
char *GetTacticianName(void)
{
    return "Tact";
}
void NumberToStringAscii(int number, char *buf)
{
    sprintf(buf, "%d", number);
}
void m4aSongNumStart(u16 n)
{
    (void)n;
}
void SetDialogueSkipEvBit(void) {}
void TileMap_FillRect(u16 *tm, int w, int h, int fill)
{
    (void)tm;
    (void)w;
    (void)h;
    (void)fill;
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
    /* [OpenMidRight][LoadFace][FID=1]Boss[A][OpenMidLeft][LoadFace][FID=2]Amelia[A][X] */
    static const char script[] =
        "\x0C\x10\x01\x01" "Boss" "\x03"
        "\x09\x10\x02\x01" "Amelia" "\x03\x00";
    int f;

    ResetProcPool();
    sBanimActive = 1;
    sHonorTempLock = 1;
    SetupFaceGfxData(0);
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);

    for (f = 0; f < 40; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(MouthIsBoss());

    StepFrame(A_BUTTON);
    for (f = 0; f < 35; f++)
        StepFrame(0);

#ifndef FE8_ARCHIVAL_BUILD
    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    CHECK(gFaces[1] == NULL);
    CHECK(gFaces[0]->xPos == 32);
    CHECK(sFaceBodySpriteDraws == 1);
    CHECK(MouthIsAmelia());
    CHECK(!MouthIsBoss());
#else
    /* Archival negative control reproduces the exact pre-fix defect. */
    CHECK(CountActiveFaces() == 2);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(gFaces[1] != NULL && gFaces[1]->faceId == 2);
    CHECK(sFaceBodySpriteDraws == 2);
    CHECK(MouthIsBoss());
#endif
}

#ifndef FE8_ARCHIVAL_BUILD
static void TestUpfrontDualLoadBanimScriptReloadsEvictedSpeaker(void)
{
    /* [OpenMidLeft][LoadFace][FID=2][OpenMidRight][LoadFace][FID=1]Boss[A][OpenMidLeft]Amelia[A][X] */
    static const char script[] =
        "\x09\x10\x02\x01"
        "\x0C\x10\x01\x01" "Boss" "\x03"
        "\x09" "Amelia" "\x03\x00";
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
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(gFaces[0]->xPos == 208);
    CHECK(MouthIsBoss());

    StepFrame(A_BUTTON);
    for (f = 0; f < 40; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 1);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 2);
    CHECK(gFaces[0]->xPos == 32);
    CHECK(sFaceBodySpriteDraws == 1);
    CHECK(MouthIsAmelia());
    CHECK(!MouthIsBoss());
}

static void TestPendingFaceEndAndNullControlsAreSafeInBanim(void)
{
    /* [OpenMidLeft][LoadFace][FID=1]Hi[A][ClearFace][OpenMidRight][LoadFace][FID=2]Yo[OpenMidLeft][Wink][ClearFace][OpenMidRight]Ok[A][X] */
    static const char script[] =
        "\x09\x10\x01\x01" "Hi" "\x03\x11"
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

static void TestMapModePreservesMultiFaceCoexistence(void)
{
    static const char script[] =
        "\x09\x10\x01\x01"
        "\x0C\x10\x02\x01" "Map" "\x03\x00";
    int f;

    ResetProcPool();
    sBanimActive = 0;
    sHonorTempLock = 1;
    ResetFaces();
    InitTalk(0x80, 2, 0);
    StartTalk(1, 1, script);

    for (f = 0; f < 45; f++)
        StepFrame(0);

    CHECK(CountActiveFaces() == 2);
    CHECK(gFaces[0] != NULL && gFaces[0]->faceId == 1);
    CHECK(gFaces[1] != NULL && gFaces[1]->faceId == 2);
    CHECK(gFaces[0]->oam2 != gFaces[1]->oam2);
    CHECK(sFaceBodySpriteDraws == 2);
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
#endif

int main(void)
{
    TestSequentialUnclearedBanimScript();
#ifndef FE8_ARCHIVAL_BUILD
    TestUpfrontDualLoadBanimScriptReloadsEvictedSpeaker();
    TestPendingFaceEndAndNullControlsAreSafeInBanim();
    TestMapModePreservesMultiFaceCoexistence();
    TestFaceChangeResetsMouthCountdownImmediately();
#endif
    if (sFailures != 0)
        return 1;
    printf("banim_talk_face_host_test: ok\n");
    return 0;
}
