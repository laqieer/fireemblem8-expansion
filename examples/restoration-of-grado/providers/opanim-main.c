#include "global.h"
#include "opanim.h"

/* Restoration of Grado Opening Animation provider.
 * Preserves the exact 2,432-frame uncut ProcScr_OpAnim sequence and BGM
 * synchronization with SONG_THE_VALIANT (paired with providers/data_opanim_gfx.c
 * for Duessel, Amelia, Cormag, Knoll, and Natasha full-screen cut-ins and name
 * sprites), while replacing all 12 Opening Face Montage portrait groups with
 * Restoration of Grado's cast and Imperial legacy. */

#define OpAnimFaceMontageBegin GradoNative_OpAnimFaceMontageBegin
#define OpAnimFaceMontageEwanGroup GradoNative_OpAnimFaceMontageEwanGroup
#define OpAnimFaceMontageGarciaGroup GradoNative_OpAnimFaceMontageGarciaGroup
#define OpAnimFaceMontageVanessaGroup GradoNative_OpAnimFaceMontageVanessaGroup
#define OpAnimFaceMontageGilliamGroup GradoNative_OpAnimFaceMontageGilliamGroup
#define OpAnimFaceMontageColmGroup GradoNative_OpAnimFaceColmGroup_Unused
#define OpAnimFaceMontageKnollGroup GradoNative_OpAnimFaceMontageKnollGroup
#define OpAnimFaceMontageLuteGroup GradoNative_OpAnimFaceMontageLuteGroup
#define OpAnimFaceMontageDuesselGroup GradoNative_OpAnimFaceMontageDuesselGroup
#define OpAnimFaceMontageKyleGroup GradoNative_OpAnimFaceMontageKyleGroup
#define OpAnimFaceMontageValterGroup GradoNative_OpAnimFaceMontageValterGroup
#define OpAnimFaceMontageLyonGroup GradoNative_OpAnimFaceMontageLyonGroup
#include "../../../src/opanim-main.c"
#undef OpAnimFaceMontageBegin
#undef OpAnimFaceMontageEwanGroup
#undef OpAnimFaceMontageGarciaGroup
#undef OpAnimFaceMontageVanessaGroup
#undef OpAnimFaceMontageGilliamGroup
#undef OpAnimFaceMontageColmGroup
#undef OpAnimFaceMontageKnollGroup
#undef OpAnimFaceMontageLuteGroup
#undef OpAnimFaceMontageDuesselGroup
#undef OpAnimFaceMontageKyleGroup
#undef OpAnimFaceMontageValterGroup
#undef OpAnimFaceMontageLyonGroup

static void GradoOpAnim_UpdateFaceBlend(struct ProcOpAnim * proc, int period)
{
    int ret = DivRem(proc->unk3E, period);
    ret = Interpolate(INTERPOLATE_LINEAR, 0, 0x1a, ret, period);

    if (ret < 0xd)
        SetBlendConfig(BLEND_EFFECT_ALPHA, ret, 0x10, 8);
    else
        SetBlendConfig(BLEND_EFFECT_ALPHA, 0x19 - ret, 0x10, 8);

    proc->unk3E++;
}

static void GradoOpAnim_LoadFaceSlot(int slot, const void * img, const void * pal, const void * shadow)
{
    static const u32 sImgAddr[4] = { 0x06010000, 0x06011E00, 0x06013C00, 0x06015A00 };
    static const u32 sShadowAddr[4] = { 0x06010F00, 0x06012D00, 0x06014B00, 0x06016900 };
    static const u16 sPalOffset[4] = { 0x200, 0x240, 0x280, 0x2C0 };

    Decompress(img, (void *)sImgAddr[slot]);
    CopyToPalOpAnim(pal, sPalOffset[slot], 0x20);
    Decompress(shadow, (void *)sShadowAddr[slot]);
}

/* Seg 1 (3 faces): CH-00 founding trio — Amelia, Duessel, Natasha */
void OpAnimFaceMontageBegin(struct ProcOpAnim * proc)
{
    int ret;
    int i;

    GradoOpAnim_UpdateFaceBlend(proc, 0x4c);
    CopyToPalOpAnim(pal_OpanimGfx_0, 0, 0x100);

    ret = Interpolate(INTERPOLATE_LINEAR, 0xc, 0, proc->timer, 0x26);
    for (i = 0; i < 8; i++)
        BlendPaletteToColor(gPaletteBuffer + i * 0x10, 0, ret);

    switch (proc->timer)
    {
        case 2:
            CopyToPalOpAnim(Pal_OpanimGfx_0, 0x220, 0x20);
            CopyToPalOpAnim(Pal_OpanimGfx_0, 0x260, 0x20);
            CopyToPalOpAnim(Pal_OpanimGfx_0, 0x2a0, 0x20);
            CopyToPalOpAnim(Pal_OpanimGfx_0, 0x2e0, 0x20);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceAmelia, Pal_OpAnimFaceAmelia, Img_OpAnimFaceAmeliaShadow);
            break;
        case 4:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceDuessel, Pal_OpAnimFaceDuessel, Img_OpAnimFaceDuesselShadow);
            break;
        case 5:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceNatasha, Pal_OpAnimFaceNatasha, Img_OpAnimFaceNatashaShadow);
            break;
    }

    if (proc->timer == 0x26)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 2 (4 faces): Grado's core cast — Amelia, Duessel, Natasha, Knoll */
void OpAnimFaceMontageEwanGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 0x12);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceAmelia, Pal_OpAnimFaceAmelia, Img_OpAnimFaceAmeliaShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceDuessel, Pal_OpAnimFaceDuessel, Img_OpAnimFaceDuesselShadow);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceNatasha, Pal_OpAnimFaceNatasha, Img_OpAnimFaceNatashaShadow);
            break;
        case 4:
            GradoOpAnim_LoadFaceSlot(3, Img_OpAnimFaceKnoll, Pal_OpAnimFaceKnoll, Img_OpAnimFaceKnollShadow);
            break;
    }

    if (proc->timer == 7)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 3 (2 faces): Fallen Imperial Throne — Vigarde & Lyon */
void OpAnimFaceMontageGarciaGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 0xe);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceVigarde, Pal_OpAnimFaceVigarde, Img_OpAnimFaceVigardeShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceLyon, Pal_OpAnimFaceLyon, Img_OpAnimFaceLyonShadow);
            break;
    }

    if (proc->timer == 8)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 4 (3 faces): Honored Imperial Three — Duessel, Selena, Glen */
void OpAnimFaceMontageVanessaGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 0xc);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceDuessel, Pal_OpAnimFaceDuessel, Img_OpAnimFaceDuesselShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceSelena, Pal_OpAnimFaceSelena, Img_OpAnimFaceSelenaShadow);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceGlen, Pal_OpAnimFaceGlen, Img_OpAnimFaceGlenShadow);
            break;
    }

    if (proc->timer == 9)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 5 (3 faces): Wings, Faith, and Truth of Grado — Cormag, Natasha, Knoll */
void OpAnimFaceMontageGilliamGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 10);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceCormag, Pal_OpAnimFaceCormag, Img_OpAnimFaceCormagShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceNatasha, Pal_OpAnimFaceNatasha, Img_OpAnimFaceNatashaShadow);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceKnoll, Pal_OpAnimFaceKnoll, Img_OpAnimFaceKnollShadow);
            break;
    }

    if (proc->timer == 10)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 6 (2 faces): Wyvern Corps Brothers — Cormag & Glen */
void OpAnimFaceMontageColmGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 9);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceCormag, Pal_OpAnimFaceCormag, Img_OpAnimFaceCormagShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceGlen, Pal_OpAnimFaceGlen, Img_OpAnimFaceGlenShadow);
            break;
    }

    if (proc->timer == 11)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 7 (4 faces): Grado Vanguard — Knoll, Natasha, Cormag, Amelia */
void OpAnimFaceMontageKnollGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 8);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceKnoll, Pal_OpAnimFaceKnoll, Img_OpAnimFaceKnollShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceNatasha, Pal_OpAnimFaceNatasha, Img_OpAnimFaceNatashaShadow);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceCormag, Pal_OpAnimFaceCormag, Img_OpAnimFaceCormagShadow);
            break;
        case 4:
            GradoOpAnim_LoadFaceSlot(3, Img_OpAnimFaceAmelia, Pal_OpAnimFaceAmelia, Img_OpAnimFaceAmeliaShadow);
            break;
    }

    if (proc->timer == 12)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 8 (2 faces): Neighboring Renais & Frelia Envoys — Franz & Vanessa */
void OpAnimFaceMontageLuteGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 7);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceFranz, Pal_OpAnimFaceFranz, Img_OpAnimFaceFranzShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceVanessa, Pal_OpAnimFaceVanessa, Img_OpAnimFaceVanessaShadow);
            break;
    }

    if (proc->timer == 13)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 9 (3 faces): Rausten & Frelian Medical / Diplomatic Envoys — L'Arachel, Dozla, Tana */
void OpAnimFaceMontageDuesselGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 6);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceLArachel, Pal_OpAnimFaceLArachel, Img_OpAnimFaceLArachelShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceDozla, Pal_OpAnimFaceDozla, Img_OpAnimFaceDozlaShadow);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceTana, Pal_OpAnimFaceTana, Img_OpAnimFaceTanaShadow);
            break;
    }

    if (proc->timer == 14)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 10 (4 faces): Jehanna & Borderland Mercenaries — Gerik, Tethys, Marisa, Ewan */
void OpAnimFaceMontageKyleGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 5);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceGerik, Pal_OpAnimFaceGerik, Img_OpAnimFaceGerikShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceTethys, Pal_OpAnimFaceTethys, Img_OpAnimFaceTethysShadow);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceMarisa, Pal_OpAnimFaceMarisa, Img_OpAnimFaceMarisaShadow);
            break;
        case 4:
            GradoOpAnim_LoadFaceSlot(3, Img_OpAnimFaceEwan, Pal_OpAnimFaceEwan, Img_OpAnimFaceEwanShadow);
            break;
    }

    if (proc->timer == 15)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 11 (3 faces): Shadows of the Old Empire — Valter, Riev, Caellach */
void OpAnimFaceMontageValterGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 4);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceValter, Pal_OpAnimFaceValter, Img_OpAnimFaceValterShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceRiev, Pal_OpAnimFaceRiev, Img_OpAnimFaceRievShadow);
            break;
        case 3:
            GradoOpAnim_LoadFaceSlot(2, Img_OpAnimFaceCaellach, Pal_OpAnimFaceCaellach, Img_OpAnimFaceCaellachShadow);
            break;
    }

    if (proc->timer == 16)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}

/* Seg 12 (2 faces): Finale — The New Future of Grado: Amelia & Duessel */
void OpAnimFaceMontageLyonGroup(struct ProcOpAnim * proc)
{
    GradoOpAnim_UpdateFaceBlend(proc, 3);

    switch (proc->timer)
    {
        case 1:
            GradoOpAnim_LoadFaceSlot(0, Img_OpAnimFaceAmelia, Pal_OpAnimFaceAmelia, Img_OpAnimFaceAmeliaShadow);
            break;
        case 2:
            GradoOpAnim_LoadFaceSlot(1, Img_OpAnimFaceDuessel, Pal_OpAnimFaceDuessel, Img_OpAnimFaceDuesselShadow);
            break;
    }

    if (proc->timer == 18)
    {
        proc->timer = 0;
        Proc_Break(proc);
    }
    else
        proc->timer++;
}
