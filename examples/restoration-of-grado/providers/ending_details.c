#include "global.h"
#include "bmreliance.h"
#include "bmunit.h"
#include "ending_details.h"
#include "constants/characters.h"
#include "constants/msg.h"

void GradoNative_StartSoloEndingBattleDisplay(struct CharacterEndingEnt *, struct Unit *, struct CharacterEndingProc *);
void GradoNative_StartPairedEndingBattleDisplay(struct CharacterEndingEnt *, struct Unit *, struct Unit *, struct CharacterEndingProc *);
void GradoNative_StartEndingBattleText(struct CharacterEndingEnt *, struct Unit *, struct Unit *, struct CharacterEndingProc *);
void GradoNative_EndEndingBattleText(void);

#define gCharacterEndings_Eirika GradoNative_gCharacterEndings_Eirika
#define gCharacterEndings_Ephraim GradoNative_gCharacterEndings_Ephraim
#define gCharacterEndingsByRoute GradoNative_gCharacterEndingsByRoute
#define gCharacterEndingTitleLut GradoNative_gCharacterEndingTitleLut
#define gCharacterEndingDefeatLut GradoNative_gCharacterEndingDefeatLut
#define GetPidTitleTextId GradoNative_GetPidTitleTextId
#define GetPidDefeatType GradoNative_GetPidDefeatType
#define GetPidDefeatedEndingString GradoNative_GetPidDefeatedEndingString
#define CharacterEnding_Init GradoNative_CharacterEnding_Init
#define CharacterEnding_0 GradoNative_CharacterEnding_0
#define DoesUnitHavePairedEnding GradoNative_DoesUnitHavePairedEnding
#define LoadNextCharacterEnding GradoNative_LoadNextCharacterEnding
#define CharacterEnding_StartBattleDisplay GradoNative_CharacterEnding_StartBattleDisplay
#define CharacterEnding_StartBattleDisplayText GradoNative_CharacterEnding_StartBattleDisplayText
#define CharacterEnding_End GradoNative_CharacterEnding_End
#define gProcScr_CharacterEndings GradoNative_gProcScr_CharacterEndings
#define StartCharacterEndings GradoNative_StartCharacterEndings
#define SoloEndingBattleDisp_Init GradoNative_SoloEndingBattleDisp_Init
#define gProcScr_EndingBattleDisplay_Solo GradoNative_gProcScr_EndingBattleDisplay_Solo
#define StartSoloEndingBattleDisplay GradoNative_StartSoloEndingBattleDisplay
#define PairedEndingBattleDisp_Init GradoNative_PairedEndingBattleDisp_Init
#define gProcScr_EndingBattleDisplay_Paired GradoNative_gProcScr_EndingBattleDisplay_Paired
#define StartPairedEndingBattleDisplay GradoNative_StartPairedEndingBattleDisplay
#define EndingBattleInitText GradoNative_EndingBattleInitText
#define gProcScr_EndingBattleDisplay_Text GradoNative_gProcScr_EndingBattleDisplay_Text
#define StartEndingBattleText GradoNative_StartEndingBattleText
#define EndEndingBattleText GradoNative_EndEndingBattleText
#include "../../../src/ending_details.c"
#undef gCharacterEndings_Eirika
#undef gCharacterEndings_Ephraim
#undef gCharacterEndingsByRoute
#undef gCharacterEndingTitleLut
#undef gCharacterEndingDefeatLut
#undef GetPidTitleTextId
#undef GetPidDefeatType
#undef GetPidDefeatedEndingString
#undef CharacterEnding_Init
#undef CharacterEnding_0
#undef DoesUnitHavePairedEnding
#undef LoadNextCharacterEnding
#undef CharacterEnding_StartBattleDisplay
#undef CharacterEnding_StartBattleDisplayText
#undef CharacterEnding_End
#undef gProcScr_CharacterEndings
#undef StartCharacterEndings
#undef SoloEndingBattleDisp_Init
#undef gProcScr_EndingBattleDisplay_Solo
#undef StartSoloEndingBattleDisplay
#undef PairedEndingBattleDisp_Init
#undef gProcScr_EndingBattleDisplay_Paired
#undef StartPairedEndingBattleDisplay
#undef EndingBattleInitText
#undef gProcScr_EndingBattleDisplay_Text
#undef StartEndingBattleText
#undef EndEndingBattleText

/* Include production Grado rules AFTER #undef so no GradoNative_* macro aliases them. */
#include "../include/grado_ending_rules.h"

struct CharacterEndingEnt CONST_DATA gCharacterEndings_Eirika[] =
{
#define GRADO_EMIT_CHARACTER_ENDINGS
#include "grado_support_tables.inc"
#undef GRADO_EMIT_CHARACTER_ENDINGS
    { CHARACTER_ENDING_NONE, CHARACTER_NONE, CHARACTER_NONE, 0 },
};

struct CharacterEndingEnt CONST_DATA gCharacterEndings_Ephraim[] =
{
#define GRADO_EMIT_CHARACTER_ENDINGS
#include "grado_support_tables.inc"
#undef GRADO_EMIT_CHARACTER_ENDINGS
    { CHARACTER_ENDING_NONE, CHARACTER_NONE, CHARACTER_NONE, 0 },
};

struct CharacterEndingEnt * CONST_DATA gCharacterEndingsByRoute[] =
{
    gCharacterEndings_Eirika,
    gCharacterEndings_Ephraim,
};

struct EndingTitleEnt CONST_DATA gCharacterEndingTitleLut[] =
{
    GRADO_ENDING_TITLE_LUT_ENTRIES,
};

struct EndingDefeatEnt CONST_DATA gCharacterEndingDefeatLut[] =
{
    GRADO_ENDING_DEFEAT_LUT_ENTRIES,
};

int GetPidTitleTextId(int pid)
{
    struct EndingTitleEnt * ent;

    for (ent = gCharacterEndingTitleLut; ent->pid != 0; ent++)
    {
        if (ent->pid == pid)
        {
            return ent->titleTextId;
        }
    }

    return 0;
}

int GetPidDefeatType(int pid)
{
    return GradoEnding_GetPidDefeatType(gCharacterEndingDefeatLut, pid);
}

char * GetPidDefeatedEndingString(int pid)
{
    struct UnitUsageStats * bwl;
    int defeatDetails;
    char * str = gpDefeatedEndingLocString;
    int type = GetPidDefeatType(pid);

    bwl = GetPidStats(pid);
    defeatDetails = SetDefeatDetails(bwl->deathLoc, bwl->deathSkirm);

    switch (type)
    {
        case DEFEAT_DIED:
        {
            int epitaphId = GradoEnding_GetPermadeathEpitaphTextId(pid);
            str = PrepareUnitDefeatLocationString(MSG_7D1, defeatDetails, MSG_022, str);
            if (epitaphId != 0)
            {
                const char * epitaph = GetStringFromIndex(epitaphId);
                if (epitaph != NULL && epitaph[0] != '\0')
                {
                    str = AppendCharacter(CHFE_L_NL, str);
                    AppendString(epitaph, str);
                }
            }
            break;
        }

        case DEFEAT_WOUNDED_REMAINED:
            PrepareUnitDefeatLocationString(MSG_7D3, defeatDetails, MSG_7D4, str);
            break;

        case DEFEAT_TYPE_5:
            return NULL;
    }

    return gpDefeatedEndingLocString;
}

void EndingBattleInitText(struct EndingBattleTextProc * proc)
{
    int i;

    proc->text = gpCharacterEndingTexts;

    proc->defaultPauseDelay = 4;
    proc->pauseTimer = 4;

    Text_SetCursor(proc->text, 0);
    Text_SetColor(proc->text, TEXT_COLOR_SYSTEM_WHITE);

    for (i = 0; i < 5; i++)
    {
        int y = TILEMAP_INDEX(0, 6 + i * 2);

        ClearText(gpCharacterEndingTexts + i);
        PutText(gpCharacterEndingTexts + i, gBG0TilemapBuffer + 2 + y);
    }

    BG_EnableSyncByMask(BG0_SYNC_BIT);

    proc->str = GradoEnding_ResolveDisplayedText(
        proc->pCharacterEnding, proc->unitA, proc->unitB);
}

struct ProcCmd CONST_DATA gProcScr_EndingBattleDisplay_Text[] =
{
    PROC_YIELD,

    PROC_CALL(EndingBattleInitText),
    PROC_REPEAT(EndingBattleText_Loop),

    PROC_END,
};

void StartEndingBattleText(struct CharacterEndingEnt * pairingEnt, struct Unit * unitA, struct Unit * unitB, struct CharacterEndingProc * parent)
{
    struct EndingBattleTextProc * proc = Proc_StartBlocking(gProcScr_EndingBattleDisplay_Text, parent);
    proc->pCharacterEnding = pairingEnt;
    proc->unitA = unitA;
    proc->unitB = unitB;
}

void EndEndingBattleText(void)
{
    Proc_EndEach(gProcScr_EndingBattleDisplay_Text);
}

void SoloEndingBattleDisp_Init(struct EndingBattleDisplayProc * proc)
{
    const char * str;

    InitCharacterEndingText();

    CharacterEnding_LoadUnitBattleStats(proc);

    BG_Fill(gSoloEndingBattleDispConf[0], 0);
    BG_Fill(gSoloEndingBattleDispConf[1], 0);
    BG_Fill(gSoloEndingBattleDispConf[2], 0);

    Decompress(gTsa_SoloEndingWindow, gGenericBuffer);
    CallARM_FillTileRect(gSoloEndingBattleDispConf[2], gGenericBuffer, TILEREF(0x260, 12));

    Decompress(gTsa_SoloEndingNameplate, gGenericBuffer);
    CallARM_FillTileRect(gSoloEndingBattleDispConf[1], gGenericBuffer, TILEREF(0x260, 12));

    str = GetStringFromIndex(GetPidTitleTextId(proc->pCharacterEnding->pidA));

    PutDrawText(gpCharacterEndingTexts + 5, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(1, 3), TEXT_COLOR_SYSTEM_WHITE, GetStringTextCenteredPos(120, str), 0, str);

    PutDrawText(gpCharacterEndingTexts + 8, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1), TEXT_COLOR_SYSTEM_GOLD, 0, 0, GetStringFromIndex(MSG_51F));
    PutDrawText(gpCharacterEndingTexts + 8, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1), TEXT_COLOR_SYSTEM_GOLD, 32, 0, GetStringFromIndex(MSG_520));
    PutDrawText(gpCharacterEndingTexts + 8, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1), TEXT_COLOR_SYSTEM_GOLD, 64, 0, GetStringFromIndex(MSG_521));

    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1) + CountDigits(proc->battleAmounts[0]), TEXT_COLOR_SYSTEM_BLUE, proc->battleAmounts[0]);
    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(21, 1) + CountDigits(proc->winAmounts[0]), TEXT_COLOR_SYSTEM_BLUE, proc->winAmounts[0]);
    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(25, 1) + CountDigits(proc->lossAmounts[0]), TEXT_COLOR_SYSTEM_BLUE, proc->lossAmounts[0]);

    StartFace2(
        0,
        ExpansionPortrait_ResolveCharacter(
            &gCharacterData[proc->pCharacterEnding->pidA - 1],
            NULL,
            EXPANSION_PORTRAIT_KIND_FULL,
            0
        ),
        416,
        56,
        FACE_DISP_KIND(FACE_96x80) | FACE_DISP_HLAYER(4) | FACE_DISP_BLEND
    );

    if ((proc->units[0]->state & US_DEAD) && !GradoEnding_IsUnitCoreRetired(proc->units[0]))
    {
        ArchivePalette(0x16);
        WriteFadedPaletteFromArchive(0xc0, 0xc0, 0xc0, 0x400000);
    }

    proc->timer = 0;
    SetDefaultColorEffects();
}

struct ProcCmd CONST_DATA gProcScr_EndingBattleDisplay_Solo[] =
{
    PROC_YIELD,

    PROC_CALL(SoloEndingBattleDisp_Init),
    PROC_REPEAT(SoloEndingBattleDisp_Loop),

    PROC_END,
};

void StartSoloEndingBattleDisplay(struct CharacterEndingEnt * endingEnt, struct Unit * unit, struct CharacterEndingProc * parent)
{
    struct EndingBattleDisplayProc * proc = Proc_StartBlocking(gProcScr_EndingBattleDisplay_Solo, parent);

    proc->units[0] = unit;
    proc->units[1] = NULL;

    proc->pCharacterEnding = endingEnt;
}

void PairedEndingBattleDisp_Init(struct EndingBattleDisplayProc * proc)
{
    const char * str;

    InitCharacterEndingText();

    CharacterEnding_LoadUnitBattleStats(proc);

    BG_Fill(gSoloEndingBattleDispConf[0], 0);
    BG_Fill(gSoloEndingBattleDispConf[1], 0);
    BG_Fill(gSoloEndingBattleDispConf[2], 0);

    Decompress(gTsa_PairedEndingWindow, gGenericBuffer);
    CallARM_FillTileRect(gSoloEndingBattleDispConf[2], gGenericBuffer, TILEREF(0x260, 12));

    Decompress(gTsa_PairedEndingNameplates, gGenericBuffer);
    CallARM_FillTileRect(gSoloEndingBattleDispConf[1], gGenericBuffer, TILEREF(0x260, 12));

    str = GetStringFromIndex(GetPidTitleTextId(proc->pCharacterEnding->pidA));
    PutDrawText(gpCharacterEndingTexts + 5, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(1, 3), TEXT_COLOR_SYSTEM_WHITE, GetStringTextCenteredPos(120, str), 0, str);

    PutDrawText(gpCharacterEndingTexts + 7, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1), TEXT_COLOR_SYSTEM_GOLD, 0, 0, GetStringFromIndex(MSG_51F));
    PutDrawText(gpCharacterEndingTexts + 7, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1), TEXT_COLOR_SYSTEM_GOLD, 32, 0, GetStringFromIndex(MSG_520));
    PutDrawText(gpCharacterEndingTexts + 7, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1), TEXT_COLOR_SYSTEM_GOLD, 64, 0, GetStringFromIndex(MSG_521));

    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(17, 1) + CountDigits(proc->battleAmounts[0]), TEXT_COLOR_SYSTEM_BLUE, proc->battleAmounts[0]);
    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(21, 1) + CountDigits(proc->winAmounts[0]), TEXT_COLOR_SYSTEM_BLUE, proc->winAmounts[0]);
    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(25, 1) + CountDigits(proc->lossAmounts[0]), TEXT_COLOR_SYSTEM_BLUE, proc->lossAmounts[0]);

    str = GetStringFromIndex(GetPidTitleTextId(proc->pCharacterEnding->pidB));
    PutDrawText(gpCharacterEndingTexts + 6, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(14, 17), TEXT_COLOR_SYSTEM_WHITE, GetStringTextCenteredPos(120, str), 0, str);

    PutDrawText(gpCharacterEndingTexts + 8, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(1, 17), TEXT_COLOR_SYSTEM_GOLD, 0, 0, GetStringFromIndex(MSG_51F));
    PutDrawText(gpCharacterEndingTexts + 8, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(1, 17), TEXT_COLOR_SYSTEM_GOLD, 32, 0, GetStringFromIndex(MSG_520));
    PutDrawText(gpCharacterEndingTexts + 8, gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(1, 17), TEXT_COLOR_SYSTEM_GOLD, 64, 0, GetStringFromIndex(MSG_521));

    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(1, 17) + CountDigits(proc->battleAmounts[1]), TEXT_COLOR_SYSTEM_BLUE, proc->battleAmounts[1]);
    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(5, 17) + CountDigits(proc->winAmounts[1]), TEXT_COLOR_SYSTEM_BLUE, proc->winAmounts[1]);
    PutNumber(gSoloEndingBattleDispConf[0] + TILEMAP_INDEX(9, 17) + CountDigits(proc->lossAmounts[1]), TEXT_COLOR_SYSTEM_BLUE, proc->lossAmounts[1]);

    proc->timer = 0;

    SetDefaultColorEffects();

    StartFace2(
        0,
        ExpansionPortrait_ResolveCharacter(
            &gCharacterData[proc->pCharacterEnding->pidA - 1],
            NULL,
            EXPANSION_PORTRAIT_KIND_FULL,
            0
        ),
        304,
        48,
        FACE_DISP_KIND(FACE_96x80_FLIPPED) | FACE_DISP_FLIPPED | FACE_DISP_HLAYER(4) | FACE_DISP_BLEND
    );
    StartFace2(
        1,
        ExpansionPortrait_ResolveCharacter(
            &gCharacterData[proc->pCharacterEnding->pidB - 1],
            NULL,
            EXPANSION_PORTRAIT_KIND_FULL,
            0
        ),
        416,
        48,
        FACE_DISP_KIND(FACE_96x80) | FACE_DISP_HLAYER(4) | FACE_DISP_BLEND
    );
}

struct ProcCmd CONST_DATA gProcScr_EndingBattleDisplay_Paired[] =
{
    PROC_YIELD,

    PROC_CALL(PairedEndingBattleDisp_Init),
    PROC_REPEAT(PairedEndingBattleDisp_Loop_SlideIn),

    PROC_SLEEP(16),

    PROC_CALL(PairedEndingBattleDisp_InitBlend),
    PROC_REPEAT(PairedEndingBattleDisp_Loop_Blend),

    PROC_END,
};

void StartPairedEndingBattleDisplay(struct CharacterEndingEnt * endingEnt, struct Unit * unitA, struct Unit * unitB, struct CharacterEndingProc * parent)
{
    struct EndingBattleDisplayProc * proc = Proc_StartBlocking(gProcScr_EndingBattleDisplay_Paired, parent);

    proc->units[0] = unitA;
    proc->units[1] = unitB;

    proc->pCharacterEnding = endingEnt;
}

void CharacterEnding_0(void)
{
    BG_Fill(gBG0TilemapBuffer, 0);
    BG_Fill(gBG1TilemapBuffer, 0);
    BG_Fill(gBG2TilemapBuffer, 0);

    ResetDialogueScreen();

    EndEndingBattleText();
    SetupCharacterEndingBg();

    BG_EnableSyncByMask(BG0_SYNC_BIT | BG1_SYNC_BIT | BG2_SYNC_BIT);
}

void CharacterEnding_StartBattleDisplay(struct CharacterEndingProc * proc)
{
    switch (proc->pCharacterEnding->type)
    {
        case CHARACTER_ENDING_SOLO:
            StartSoloEndingBattleDisplay(proc->pCharacterEnding, proc->unitA, proc);
            break;

        case CHARACTER_ENDING_PAIRED:
            StartPairedEndingBattleDisplay(proc->pCharacterEnding, proc->unitA, proc->unitB, proc);
            break;
    }
}

void CharacterEnding_StartBattleDisplayText(struct CharacterEndingProc * proc)
{
    StartEndingBattleText(proc->pCharacterEnding, proc->unitA, proc->unitB, proc);
}

void CharacterEnding_End(void)
{
    SetupBackgrounds(NULL);
    ResetDialogueScreen();
    EndEndingBattleText();

    SetBlendDarken(0x10);
    SetBlendTargetA(1, 1, 1, 1, 1);
    SetBlendTargetB(0, 0, 0, 0, 0);

    SetDispEnable(1, 1, 1, 1, 1);
}

void CharacterEnding_Init(struct CharacterEndingProc * proc)
{
    SetupBackgrounds(NULL);
    ResetFaces();
    SetupCharacterEndingGfx();
    SetDefaultColorEffects();

    proc->unk_2e = 0;

    CpuFill16(0, proc->pidShownFlags, sizeof(proc->pidShownFlags));

    switch (gPlaySt.chapterModeIndex)
    {
        case CHAPTER_MODE_COMMON:
        case CHAPTER_MODE_EIRIKA:
            proc->pCharacterEnding = gCharacterEndingsByRoute[0];
            break;

        case CHAPTER_MODE_EPHRAIM:
            proc->pCharacterEnding = gCharacterEndingsByRoute[1];
            break;
    }

    proc->pCharacterEndingBkp = proc->pCharacterEnding;
}

bool DoesUnitHavePairedEnding(struct CharacterEndingEnt * pairingEnt, struct Unit * unit)
{
    return GradoEnding_DoesUnitHavePairedEnding(pairingEnt, unit);
}

void LoadNextCharacterEnding(struct CharacterEndingProc * proc)
{
    const struct CharacterEndingEnt * selected = GradoEnding_SelectNextEntry(
        proc->pCharacterEnding,
        proc->pCharacterEndingBkp,
        proc->pidShownFlags,
        &proc->unitA,
        &proc->unitB);

    proc->pCharacterEnding = (struct CharacterEndingEnt *)selected;
    if (selected->type == CHARACTER_ENDING_NONE)
    {
        Proc_Goto(proc, 100);
    }
}

struct ProcCmd CONST_DATA gProcScr_CharacterEndings[] =
{
    PROC_YIELD,

    PROC_CALL(CharacterEnding_Init),
    PROC_CALL(LoadNextCharacterEnding),

PROC_LABEL(0),
    PROC_CALL(CharacterEnding_0),
    PROC_CALL_ARG(NewFadeIn, 4),
    PROC_WHILE(FadeInExists),

    PROC_CALL(CharacterEnding_StartBattleDisplay),

    PROC_SLEEP(30),
    PROC_CALL(CharacterEnding_StartBattleDisplayText),
    PROC_SLEEP(114),

PROC_LABEL(99),
    PROC_CALL(LoadNextCharacterEnding),

    PROC_CALL_ARG(NewFadeOut, 4),
    PROC_WHILE(FadeOutExists),

    PROC_GOTO(0),

PROC_LABEL(100),
    PROC_CALL_ARG(_FadeBgmOut, 7),

    PROC_CALL_ARG(NewFadeOut, 2),
    PROC_WHILE(FadeOutExists),

    PROC_CALL(CharacterEnding_End),

    PROC_END,
};

void StartCharacterEndings(ProcPtr parent)
{
    Proc_StartBlocking(gProcScr_CharacterEndings, parent);
}
