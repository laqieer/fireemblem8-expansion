#include "global.h"
#include "opinfo.h"

/* Forward-declare our Restoration of Grado callbacks before the function-like
 * macros below so PROC_REPEAT(ClassReel_Loop) and
 * StartParallelWorker(ClassInfoDisplay_AutoAdvanceWorker, ...) bind to them. */
void ClassReel_Loop(struct OpInfoProc * proc);
void ClassInfoDisplay_AutoAdvanceWorker(struct OpInfoClassDisplayProc * proc);

#define ClassReel_Loop(proc) GradoNative_ClassReel_Loop(proc)
#define ClassInfoDisplay_AutoAdvanceWorker(proc) GradoNative_ClassInfoDisplay_AutoAdvanceWorker(proc)
#define IsClassReelFinished GradoNative_IsClassReelFinished
#define GetClassReelEntry GradoNative_GetClassReelEntry
#define sClassReelClassSetLut GradoNative_sClassReelClassSetLut
#define gClassReelOrderedLut GradoNative_gClassReelOrderedLut
#include "../../../src/opinfo.c"
#undef ClassReel_Loop
#undef ClassInfoDisplay_AutoAdvanceWorker
#undef IsClassReelFinished
#undef GetClassReelEntry
#undef sClassReelClassSetLut
#undef gClassReelOrderedLut

/* Restoration of Grado Class Reel ordering:
 * Leads Class Set 0 (fresh boot) and Class Set 9 (post-clear) with Grado's
 * core cast and Imperial classes (Amelia Recruit/Paladin, Duessel Great Knight,
 * Natasha Cleric, Knoll Shaman/Summoner, Cormag Wyvern Rider/Wyvern Lord,
 * Imperial General/Soldier, Selena Mage Knight), omitting vanilla Eirika/Ephraim
 * Lord entries. All entries reuse authentic FE8 battle animations and palettes
 * from gClassReelData[]. */
u8 CONST_DATA sClassReelClassSetLut[] = {
    [0x0] = 0x2F,
    [0x1] = 0x29,
    [0x2] = 0x23,
    [0x3] = 0x1D,
    [0x4] = 0x18,
    [0x5] = 0x12,
    [0x6] = 0x0C,
    [0x7] = 0x06,
    [0x8] = 0x06,
    [0x9] = 0x00,
    [0xA] = 0x00,
    [0xB] = 0x00,
};

struct ClassReelEnt * CONST_DATA gClassReelOrderedLut[] = {
    /* Class Set 9 (Post-clear Grado Imperial & Master classes) */
    [0x00] = &gClassReelData[0x1C], /* CLASS_RECRUIT (Amelia) */
    [0x01] = &gClassReelData[0x26], /* CLASS_GREAT_KNIGHT (Duessel) */
    [0x02] = &gClassReelData[0x12], /* CLASS_CLERIC (Natasha) */
    [0x03] = &gClassReelData[0x3C], /* CLASS_SUMMONER (Knoll promoted) */
    [0x04] = &gClassReelData[0x33], /* CLASS_WYVERN_LORD (Cormag/Glen) */
    [0x05] = &gClassReelData[0x3B], /* CLASS_NECROMANCER (Lyon's legacy) */

    /* Class Set 7 / 8 (Late monsters & promoted imperial ranks) */
    [0x06] = &gClassReelData[0x36], /* CLASS_ELDER_BAEL */
    [0x07] = &gClassReelData[0x37], /* CLASS_TARVOS */
    [0x08] = &gClassReelData[0x38], /* CLASS_DEATHGOYLE */
    [0x09] = &gClassReelData[0x39], /* CLASS_GWYLLGI */
    [0x0A] = &gClassReelData[0x3A], /* CLASS_GORGON */
    [0x0B] = &gClassReelData[0x3E], /* CLASS_ARCH_MOGALL */

    /* Class Set 6 (Promoted allies & Grado corps) */
    [0x0C] = &gClassReelData[0x31], /* CLASS_WYVERN_KNIGHT */
    [0x0D] = &gClassReelData[0x32], /* CLASS_BISHOP (Natasha promoted) */
    [0x0E] = &gClassReelData[0x34], /* CLASS_HERO */
    [0x0F] = &gClassReelData[0x35], /* CLASS_FALCON_KNIGHT */
    [0x10] = &gClassReelData[0x2D], /* CLASS_VALKYRIE */
    [0x11] = &gClassReelData[0x2E], /* CLASS_DRUID */

    /* Class Set 5 (Promoted frontier & mercenary classes) */
    [0x12] = &gClassReelData[0x28], /* CLASS_RANGER */
    [0x13] = &gClassReelData[0x2A], /* CLASS_ASSASSIN */
    [0x14] = &gClassReelData[0x30], /* CLASS_SWORDMASTER */
    [0x15] = &gClassReelData[0x25], /* CLASS_SAGE */
    [0x16] = &gClassReelData[0x23], /* CLASS_BERSERKER */
    [0x17] = &gClassReelData[0x24], /* CLASS_ROGUE */

    /* Class Set 4 (Mid monsters) */
    [0x18] = &gClassReelData[0x1E], /* CLASS_MAELDUIN */
    [0x19] = &gClassReelData[0x1F], /* CLASS_CYCLOPS */
    [0x1A] = &gClassReelData[0x20], /* CLASS_MAUTHEDOOG */
    [0x1B] = &gClassReelData[0x21], /* CLASS_WIGHT */
    [0x1C] = &gClassReelData[0x0D], /* CLASS_ENTOUMBED */

    /* Class Set 3 (Allied & regional classes) */
    [0x1D] = &gClassReelData[0x17], /* CLASS_SNIPER */
    [0x1E] = &gClassReelData[0x18], /* CLASS_MERCENARY */
    [0x1F] = &gClassReelData[0x19], /* CLASS_DANCER */
    [0x20] = &gClassReelData[0x1A], /* CLASS_PUPIL */
    [0x21] = &gClassReelData[0x22], /* CLASS_TROUBADOUR */
    [0x22] = &gClassReelData[0x29], /* CLASS_WARRIOR */

    /* Class Set 2 (Early frontier & bandit foes) */
    [0x23] = &gClassReelData[0x11], /* CLASS_MYRMIDON */
    [0x24] = &gClassReelData[0x07], /* CLASS_FIGHTER */
    [0x25] = &gClassReelData[0x08], /* CLASS_THIEF */
    [0x26] = &gClassReelData[0x09], /* CLASS_ARCHER */
    [0x27] = &gClassReelData[0x0A], /* CLASS_MAGE_F */
    [0x28] = &gClassReelData[0x15], /* CLASS_BRIGAND */

    /* Class Set 1 (Standard cavalry, armor, and undead) */
    [0x29] = &gClassReelData[0x02], /* CLASS_ARMOR_KNIGHT */
    [0x2A] = &gClassReelData[0x03], /* CLASS_CAVALIER */
    [0x2B] = &gClassReelData[0x04], /* CLASS_PEGASUS_KNIGHT */
    [0x2C] = &gClassReelData[0x0B], /* CLASS_MONK */
    [0x2D] = &gClassReelData[0x0C], /* CLASS_REVENANT */
    [0x2E] = &gClassReelData[0x0E], /* CLASS_BONEWALKER */

    /* Class Set 0 (Default fresh-boot Restoration of Grado core cast showcase) */
    [0x2F] = &gClassReelData[0x1C], /* CLASS_RECRUIT (Amelia) */
    [0x30] = &gClassReelData[0x26], /* CLASS_GREAT_KNIGHT (Duessel) */
    [0x31] = &gClassReelData[0x12], /* CLASS_CLERIC (Natasha) */
    [0x32] = &gClassReelData[0x16], /* CLASS_SHAMAN (Knoll) */
    [0x33] = &gClassReelData[0x3F], /* CLASS_WYVERN_RIDER (Cormag) */
    [0x34] = &gClassReelData[0x01], /* CLASS_PALADIN (Amelia promoted / Imperial Knight) */
    [0x35] = &gClassReelData[0x2F], /* CLASS_GENERAL (Imperial General) */
    [0x36] = &gClassReelData[0x40], /* CLASS_SOLDIER (Imperial Soldier) */
    [0x37] = &gClassReelData[0x2B], /* CLASS_MAGE_KNIGHT_F (Selena / Imperial Mage Corps) */
    [0x38] = &gClassReelData[0x3C], /* CLASS_SUMMONER (Knoll promoted) */
    [0x39] = &gClassReelData[0x33], /* CLASS_WYVERN_LORD (Cormag promoted / Glen) */

    NULL,
};

struct ClassReelEnt * GetClassReelEntry(int classSet, int index)
{
    if (classSet < 0 || classSet >= (int)(sizeof(sClassReelClassSetLut) / sizeof(sClassReelClassSetLut[0])))
        classSet = 0;
    return gClassReelOrderedLut[sClassReelClassSetLut[classSet] + index];
}

s8 IsClassReelFinished(void)
{
    struct OpInfoProc * proc = Proc_Find(gProcScr_opinfo);

    if (proc && !GetClassReelEntry(proc->classSet, proc->index))
        return 1;

    return 0;
}

void ClassReel_Loop(struct OpInfoProc * proc)
{
    switch (proc->mode)
    {
        case 2:
            proc->classReelEnt = GetClassReelEntry(proc->classSet, proc->index);

            if (proc->classReelEnt == 0)
            {
                SetNextGameActionId(GAME_ACTION_CLASS_REEL);
                Proc_Goto(proc, 4);
            }
            else
            {
                proc->index++;
                proc->mode = 1;
                StartClassNameIntro(proc, proc->classReelEnt);
            }
            break;

        case 3:
            StartClassAnimDisplay(proc, proc->classReelEnt);
            proc->mode = 1;
            break;

        case 1:
            if (gKeyStatusPtr->heldKeys & (A_BUTTON | B_BUTTON | START_BUTTON))
                ClassReel_ButtonPress_GoToTitle(proc);
            break;
    }
}

void ClassInfoDisplay_AutoAdvanceWorker(struct OpInfoClassDisplayProc * proc)
{
    if (proc->unk_2c == 400)
    {
        if (IsClassReelFinished() != 0)
        {
            Sound_FadeOutBGM(60);
            Proc_Goto(proc, 7);
        }
        else
        {
            Proc_Goto(proc, 4);
        }
    }

    proc->unk_2c++;
}
