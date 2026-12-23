#include "global.h"
#include "face.h"
#include "bmlib.h"
#include "hardware.h"
#include "ctc.h"
#include "rng.h"

extern u8 portrait_Proof_mouth[];
extern const unsigned int portrait_Proof_mouth_size;

u8 portrait_Mystery_1_tileset[1];
u8 portrait_Mystery_1_chibi[1];
u8 portrait_Mystery_1_mouth[1];
u16 portrait_Mystery_1_palette[1];

struct SpriteEntry *gSpriteAllocIt;
struct FaceProc *gFaces[FACE_SLOT_COUNT];
u16 gOam[0x200];
u8 gGenericBuffer[0x2000];

volatile u32 gFaceRenderResults[4];

static struct FaceProc sFace;
static struct FaceBlinkProc sMouth;
static struct FaceBlinkProc sBlink;
static u16 sShadowOam[128 * 4];
static u32 sShadowOamCount;

unsigned AdvanceGetLCGRNValue(void)
{
    return 0;
}

void RegisterDataMove(const void *src, void *dst, int size)
{
    const u16 *from = src;
    volatile u16 *to = dst;
    u32 address = (u32)src;
    u32 begin = (u32)portrait_Proof_mouth;
    u32 end = begin + portrait_Proof_mouth_size;
    int i;

    if (size < 0 || address < begin || address > end || (u32)size > end - address)
    {
        ++gFaceRenderResults[2];
        return;
    }

    for (i = 0; i < size / 2; ++i)
        to[i] = from[i];
}

void CallARM_PushToSecondaryOAM(int x, int y, const u16 *oam_list, int oam2)
{
    u16 count = oam_list[0];
    const u16 *src = oam_list + 1;
    u16 x16 = (u16)x;
    u16 y16 = (u16)y;
    u16 i;

    for (i = 0; i < count && sShadowOamCount < 128; ++i)
    {
        u16 *dst = &sShadowOam[sShadowOamCount * 4];
        u16 attr0 = ((src[0] | y16) & 0xFF00) | ((src[0] + y16) & 0x00FF);
        u16 attr1 = ((src[1] | x16) & 0xFE00) | ((src[1] + x16) & 0x01FF);
        u16 attr2 = (u16)(src[2] + oam2);

        dst[0] = attr0;
        dst[1] = attr1;
        dst[2] = attr2;
        dst[3] = 0;
        ++sShadowOamCount;
        src += 3;
    }
}

static void WaitVBlank(void)
{
    volatile u16 *vcount = (volatile u16 *)0x04000006;

    while (*vcount >= 160)
    {
    }
    while (*vcount < 160)
    {
    }
}

static void FlushOam(void)
{
    volatile u16 *hwOam = (volatile u16 *)0x07000000;
    u32 i;

    for (i = 0; i < sShadowOamCount; ++i)
    {
        hwOam[i * 4 + 0] = sShadowOam[i * 4 + 0];
        hwOam[i * 4 + 1] = sShadowOam[i * 4 + 1];
        hwOam[i * 4 + 2] = sShadowOam[i * 4 + 2];
        hwOam[i * 4 + 3] = 0;
    }
    for (; i < 128; ++i)
    {
        hwOam[i * 4 + 0] = 0x0200;
        hwOam[i * 4 + 1] = 0;
        hwOam[i * 4 + 2] = 0;
        hwOam[i * 4 + 3] = 0;
    }
    gFaceRenderResults[1] = sShadowOamCount;
}

static void RenderPhase(u32 phase)
{
    int disp;

    sShadowOamCount = 0;
    ClearSprites();

    if (phase == 0)
    {
        /* Unflipped full 96x80 bust, closed mouth, open eyes. */
        disp = FACE_DISP_KIND(FACE_96x80);
        SetFaceDisplayBits(&sFace, disp);
        Face_OnIdle(&sFace);
        FaceMouth_Loop(&sMouth);
    }
    else if (phase == 1)
    {
        /* Unflipped full 96x80 bust, talking open mouth + half-blink eye frame. */
        disp = FACE_DISP_KIND(FACE_96x80) | FACE_DISP_TALK_1;
        SetFaceDisplayBits(&sFace, disp);
        sMouth.blinkControl = 3;
        sMouth.unk_32 = 0;
        Face_OnIdle(&sFace);
        FaceMouth_Loop(&sMouth);
        FaceBlink_PutEyeSprite(&sBlink, 1);
    }
    else if (phase == 2)
    {
        /* Unflipped full 96x80 bust, closed mouth + fully-closed blink eye frame. */
        disp = FACE_DISP_KIND(FACE_96x80);
        SetFaceDisplayBits(&sFace, disp);
        Face_OnIdle(&sFace);
        FaceMouth_Loop(&sMouth);
        FaceBlink_PutEyeSprite(&sBlink, 0);
    }
    else if (phase == 3)
    {
        /* Flipped full 96x80 bust, talking open mouth + closed blink eye frame. */
        disp = FACE_DISP_KIND(FACE_96x80) | FACE_DISP_FLIPPED | FACE_DISP_TALK_1;
        SetFaceDisplayBits(&sFace, disp);
        sMouth.blinkControl = 3;
        sMouth.unk_32 = 0;
        Face_OnIdle(&sFace);
        FaceMouth_Loop(&sMouth);
        FaceBlink_PutEyeSprite(&sBlink, 0);
    }
    else
    {
        /* Unflipped full 96x80 bust, talking half-open mouth (blinkControl 0 -> phase 1 -> offset+8). */
        disp = FACE_DISP_KIND(FACE_96x80) | FACE_DISP_TALK_1;
        SetFaceDisplayBits(&sFace, disp);
        sMouth.blinkControl = 0;
        sMouth.unk_32 = 0;
        Face_OnIdle(&sFace);
        FaceMouth_Loop(&sMouth);
    }

    PushSpriteLayerObjects(5);
    WaitVBlank();
    FlushOam();
    gFaceRenderResults[0] = phase;
}

void PlannerRuntime_Main(void)
{
    volatile u16 *bgPal = (volatile u16 *)0x05000000;
    volatile u16 *objPal = (volatile u16 *)0x050002C0;
    volatile u16 *dispcnt = (volatile u16 *)0x04000000;
    int i;
    u32 phase;

    SetupFaceGfxData(NULL);

    sFace.pFaceInfo = GetPortraitData(1);
    sFace.faceSlot = 0;
    sFace.faceId = 1;
    sFace.spriteLayer = 5;
    sFace.xPos = 120;
    sFace.yPos = 40;

    sMouth.pFaceProc = &sFace;
    sBlink.pFaceProc = &sFace;

    Face_OnInit(&sFace);

    bgPal[0] = sFace.pFaceInfo->pal[0];
    for (i = 0; i < 16; ++i)
        objPal[i] = sFace.pFaceInfo->pal[i];

    /* Mode 0 + OBJ enabled + 2D OBJ tile mapping (bit 6 = 0). */
    *dispcnt = 0x1000;

    for (phase = 0; phase < 5; ++phase)
    {
        RenderPhase(phase);
        if (phase < 4)
        {
            WaitVBlank();
            WaitVBlank();
            WaitVBlank();
        }
    }
    gFaceRenderResults[3] = 1;
}
