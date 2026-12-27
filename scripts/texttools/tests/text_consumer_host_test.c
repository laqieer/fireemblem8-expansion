#include "global.h"

#include <stdio.h>
#include <string.h>

#include "cgtext.h"
#include "hardware.h"
#include "helpbox.h"
#include "localized_game_text.h"
#include "scene.h"
#include "text_utf8.h"

void GetCgTextDimensions(const char *str, u8 *wOut, u8 *hOut);
void GetCgTextBoxDimensions(const char *str, int *wOut, int *hOut);
s8 DoesStringContainTact(const char *str);
int CgText_TestCopyName(char *buffer, u32 capacity, const char **source);
void GetBoxDialogueSize(const char *str, int *wOut, int *hOut);
void DialogBoxGetGlyphLen(const char *str, u8 *xOut);
int HelpBox_TestGetBoxDialogueVisibleTextWidth(int wBoxFinal, u16 config);
void BoxDialogueInterpreter_Main(struct ProcBoxDialogueDrawTextExt *proc);
extern struct TalkState *sTalkState;
extern int gHelpbox_2[];
extern struct ChoiceEntryInfo gYesNoTalkChoice[2];

static int sFailures;
static int sHelpBoxDrawCallCount;
static int sHelpBoxDrawCallX[6];
static int sHelpBoxDrawCallValue[6];
static const char *sHelpBoxDrawCallText[6];
static char sHelpBoxDrawCallCopy[6][64];
static int sChoiceLocale;
static int sLegacyGetStringFromIndexCalls;
static union {
    struct YesNoChoiceProc yesNo;
    struct TalkChoiceProc talkChoice;
} sLastStartedChoiceProc;
static struct HelpBoxProc sFakeMergeBoxProc;
static struct KeyStatusBuffer sKeyStatus;
struct KeyStatusBuffer * CONST_DATA gKeyStatusPtr = &sKeyStatus;
s8 gUnk_80 = 0;
u16 gBG0TilemapBuffer[0x400];
struct LCDControlBuffer gLCDControlBuffer;

#define CHECK(condition) do { \
    if (!(condition)) { \
        printf("FAIL: %s:%d: %s\n", __FILE__, __LINE__, #condition); \
        sFailures++; \
    } \
} while (0)

static u32 GetTestTokenWidth(const char *str)
{
    struct TextUtf8Token token;

    TextUtf8_Next(str, &token);
    if (token.kind == TEXT_UTF8_TOKEN_INVALID)
        return 7;
    if (token.kind != TEXT_UTF8_TOKEN_SCALAR)
        return 0;
    if (token.scalar == TEXT_UTF8_LEGACY_SPACE_SCALAR)
        return 6;
    if (token.scalar == 0x3000)
        return 16;
    if (token.scalar < 0x80)
        return 8;
    return 12;
}

const char *GetCharTextLen(const char *str, u32 *width)
{
    struct TextUtf8Token token;
    const char *next;

    next = TextUtf8_Next(str, &token);
    *width = GetTestTokenWidth(str);
    return next;
}

int GetStringTextLen(const char *str)
{
    struct TextUtf8Token token;
    const char *next;
    int width;

    width = 0;
    for (;;)
    {
        next = TextUtf8_Next(str, &token);
        if (token.kind == TEXT_UTF8_TOKEN_END)
            return width;
        if (token.kind == TEXT_UTF8_TOKEN_CONTROL
            && token.control == CHFE_L_NL)
            return width;
        width += GetTestTokenWidth(str);
        str = next;
    }
}

void Text_InsertDrawString(struct Text *text, int x, int colorId, const char *str)
{
    (void)text;
    (void)colorId;
    sHelpBoxDrawCallX[sHelpBoxDrawCallCount] = x;
    sHelpBoxDrawCallValue[sHelpBoxDrawCallCount] = -1;
    sHelpBoxDrawCallText[sHelpBoxDrawCallCount] = str;
    if (str != NULL)
        snprintf(
            sHelpBoxDrawCallCopy[sHelpBoxDrawCallCount],
            sizeof(sHelpBoxDrawCallCopy[0]),
            "%s",
            str);
    else
        sHelpBoxDrawCallCopy[sHelpBoxDrawCallCount][0] = '\0';
    sHelpBoxDrawCallCount++;
}

char *GetStringFromIndex(int index)
{
    (void)index;
    sLegacyGetStringFromIndexCalls++;
    return "";
}

char *GetStringFromIndexInBufferWithLimit(int index, char *buffer, u32 bufferCapacity)
{
    const char *text = "";

    if (buffer == NULL || bufferCapacity == 0)
        return buffer;

    if (sChoiceLocale == 1)
    {
        /* zh-Hans: 是的 (24px) / 不要 (24px), 听 (12px) / 退出 (24px) */
        switch (index)
        {
        case 0x0843: text = "\xE6\x98\xAF\xE7\x9A\x84"; break;
        case 0x0844: text = "\xE4\xB8\x8D\xE8\xA6\x81"; break;
        case 0x0845: text = "\xE8\xB4\xAD\xE4\xB9\xB0"; break;
        case 0x0846: text = "\xE5\x8D\x96\xE5\x87\xBA"; break;
        case 0x0847: text = "\xE5\x90\xAC"; break;
        case 0x0848: text = "\xE9\x80\x80\xE5\x87\xBA"; break;
        default: break;
        }
    }
    else if (sChoiceLocale == 2)
    {
        /* ja: はい (24px) / いいえ (36px), 聞く (24px) / やめる (36px) */
        switch (index)
        {
        case 0x0843: text = "\xE3\x81\xAF\xE3\x81\x84"; break;
        case 0x0844: text = "\xE3\x81\x84\xE3\x81\x84\xE3\x81\x88"; break;
        case 0x0845: text = "\xE8\xB2\xB7\xE3\x81\x86"; break;
        case 0x0846: text = "\xE5\xA3\xB2\xE3\x82\x8B"; break;
        case 0x0847: text = "\xE8\x81\x9E\xE3\x81\x8F"; break;
        case 0x0848: text = "\xE3\x82\x84\xE3\x82\x81\xE3\x82\x8B"; break;
        default: break;
        }
    }
    else if (sChoiceLocale == 3)
    {
        /* Wide custom choice pair (> 0x80 = 128px): 8*8=64px + 10*8=80px -> 16+82+80 = 178px */
        switch (index)
        {
        case 0x0843: text = "Confirm!"; break;
        case 0x0844: text = "CancelNow!"; break;
        case 0x0845: text = "Purchase"; break;
        case 0x0846: text = "SellItems!"; break;
        default: break;
        }
    }
    else
    {
        /* en: Yes (24px) / No (16px), Ask (24px) / Exit (32px) */
        switch (index)
        {
        case 0x0843: text = "Yes"; break;
        case 0x0844: text = "No"; break;
        case 0x0845: text = "Buy"; break;
        case 0x0846: text = "Sell"; break;
        case 0x0847: text = "Ask"; break;
        case 0x0848: text = "Exit"; break;
        default: break;
        }
    }

    snprintf(buffer, bufferCapacity, "%s", text);
    return buffer;
}

ProcPtr Proc_StartBlocking(const struct ProcCmd *script, ProcPtr parent)
{
    (void)script;
    (void)parent;
    memset(&sLastStartedChoiceProc, 0, sizeof(sLastStartedChoiceProc));
    return (ProcPtr)&sLastStartedChoiceProc;
}

void PutText(struct Text *th, u16 *tm)
{
    (void)th;
    (void)tm;
}

void BG_EnableSyncByMask(int mask)
{
    (void)mask;
}

int Text_GetCursor(struct Text *th)
{
    return th->x;
}

void SetTextFont(struct Font *font)
{
    (void)font;
}

ProcPtr Proc_Find(const struct ProcCmd *script)
{
    if (script == ProcScr_MergeBoxDialogue)
        return (ProcPtr)&sFakeMergeBoxProc;
    return NULL;
}

u32 GetFaceDisplayBitsById(int slot)
{
    (void)slot;
    return 0;
}

void SetFaceDisplayBitsById(int slot, int disp)
{
    (void)slot;
    (void)disp;
}

void SetFaceBlinkControlById(int slot, int control)
{
    (void)slot;
    (void)control;
}

void Text_InsertDrawNumberOrBlank(struct Text *text, int x, int colorId, int number)
{
    (void)text;
    (void)colorId;
    sHelpBoxDrawCallX[sHelpBoxDrawCallCount] = x;
    sHelpBoxDrawCallValue[sHelpBoxDrawCallCount] = number;
    sHelpBoxDrawCallText[sHelpBoxDrawCallCount] = NULL;
    sHelpBoxDrawCallCount++;
}

char *GetItemDisplayRankString(int item)
{
    (void)item;
    return "D";
}

char *GetItemDisplayRangeString(int item)
{
    (void)item;
    return "\x81\x40\x81\x40\x81\x40" "1";
}

int GetItemWeight(int item)
{
    (void)item;
    return 10;
}

int GetItemMight(int item)
{
    (void)item;
    return 8;
}

int GetItemHit(int item)
{
    (void)item;
    return 75;
}

int GetItemCrit(int item)
{
    (void)item;
    return 0;
}

void SetTextFontGlyphs(int glyphSet)
{
    (void)glyphSet;
}

void NumberToStringAscii(int number, char *buffer)
{
    sprintf(buffer, "%d", number);
}

void Scene_TestGetTalkChoiceLabelLayout(
    int limit,
    int origin,
    int firstWidth,
    int secondWidth,
    int *firstX,
    int *secondX,
    int *step);
void CgText_TestGetYesNoChoiceLabelLayout(
    int limit,
    int firstWidth,
    int secondWidth,
    int *firstX,
    int *secondX,
    int *step);
void DrawHelpBoxWeaponStats(int item);

char *GetTacticianName(void)
{
    return "\xE8\xBB\x8D\xE5\xB8\xAB";
}

static void TestCgDimensionsAndControlCollision(void)
{
    static const char text[] = {
        (char)0xE5, (char)0x80, (char)0x99,
        (char)0x80, (char)0x21,
        (char)0xE8, (char)0xA8, (char)0xBA,
        CHFE_L_NL,
        (char)0xE3, (char)0x80, (char)0x80,
        CHFE_L_A,
        CHFE_L_X
    };
    u8 width;
    u8 height;
    int boxWidth;
    int boxHeight;

    width = 0;
    height = 0;
    GetCgTextDimensions(text, &width, &height);
    CHECK(width == 16);
    CHECK(height == 16);

    GetCgTextBoxDimensions(text, &boxWidth, &boxHeight);
    CHECK(boxWidth == 24);
    CHECK(boxHeight == 32);

    CHECK(DoesStringContainTact(text) == FALSE);
    CHECK(DoesStringContainTact("\xE5\x80\x99\x80\x20") == TRUE);
}

static void TestHelpDimensionsAndGlyphAdvance(void)
{
    static const char text[] = {
        (char)0xE7, (char)0x8C, (char)0xAB,
        (char)0xE3, (char)0x80, (char)0x80,
        CHFE_L_Pause8,
        CHFE_L_NL,
        (char)0xE8, (char)0xA8, (char)0xBA,
        CHFE_L_A,
        CHFE_L_X
    };
    int width;
    int height;
    u8 glyphLen;

    GetBoxDialogueSize(text, &width, &height);
    CHECK(width == 28);
    CHECK(height == 32);

    DialogBoxGetGlyphLen(text, &glyphLen);
    CHECK(glyphLen == 14);
}

static void TestTalkLengthControlsAndSpacing(void)
{
    static const char text[] = {
        (char)0xE7, (char)0x8C, (char)0xAB,
        (char)0xE3, (char)0x80, (char)0x80,
        (char)0x80, (char)0x21,
        CHFE_L_NL,
        (char)0xE8, (char)0xA8, (char)0xBA,
        CHFE_L_A,
        CHFE_L_X
    };
    static const char faceText[] = {
        CHFE_L_OpenFarLeft,
        CHFE_L_LoadFace, (char)0x93, (char)0x94,
        (char)0xE5, (char)0x80, (char)0x99,
        CHFE_L_X
    };
    static const char tactText[] = {
        (char)0x80, (char)0x20,
        CHFE_L_X
    };

    sTalkState->speakingFaceSlot = 0xFF;
    sTalkState->activeFaceSlot = 0xFF;
    CHECK(GetStrTalkLen(text, FALSE) == 28);
    CHECK(GetStrTalkLen(faceText, FALSE) == 24);
    CHECK(GetStrTalkLen(tactText, FALSE) == 24);
}

static void TestVisibleContentAndWidthAwareLayouts(void)
{
    static const char whitespace[] = {
        (char)0xE3, (char)0x80, (char)0x80,
        CHFE_L_Pause8, CHFE_L_X
    };
    static const char visible[] = {
        (char)0xE7, (char)0x8C, (char)0xAB, CHFE_L_X
    };
    int firstX;
    int secondX;
    int step;

    CHECK(TextUtf8_HasVisibleContent(whitespace) == FALSE);
    CHECK(TextUtf8_HasVisibleContent(visible) == TRUE);

    Scene_TestGetTalkChoiceLabelLayout(
        80, 0, 16, 32, &firstX, &secondX, &step);
    CHECK(firstX == 8);
    CHECK(secondX == 48);
    CHECK(secondX + 32 <= 80);
    CHECK(step == 40);

    CgText_TestGetYesNoChoiceLabelLayout(
        72, 16, 32, &firstX, &secondX, &step);
    CHECK(firstX == 0);
    CHECK(secondX == 40);
    CHECK(secondX + 32 <= 72);

    /* Hand clearance & tight-box fitting for Chinese 是的(26px) / 不要(26px). */
    CgText_TestGetYesNoChoiceLabelLayout(
        88, 26, 26, &firstX, &secondX, &step);
    CHECK(firstX == 16);
    CHECK(step == 44);
    CHECK(secondX == 60);
    CHECK(secondX - 18 >= firstX + 26);
    CHECK(secondX + 26 <= 88);

    CgText_TestGetYesNoChoiceLabelLayout(
        72, 26, 26, &firstX, &secondX, &step);
    CHECK(firstX == 2);
    CHECK(step == 44);
    CHECK(secondX == 46);
    CHECK(secondX - 18 >= firstX + 26);
    CHECK(secondX + 26 <= 72);

    CgText_TestGetYesNoChoiceLabelLayout(
        64, 26, 26, &firstX, &secondX, &step);
    CHECK(firstX == 0);
    CHECK(step == 38);
    CHECK(secondX == 38);
    CHECK(secondX + 26 <= 64);

    Scene_TestGetTalkChoiceLabelLayout(
        72, 0, 26, 26, &firstX, &secondX, &step);
    CHECK(firstX == 2);
    CHECK(step == 44);
    CHECK(secondX == 46);
    CHECK(secondX + 26 <= 72);
}

static void TestBoxCgAndTalkChoiceSizingAndClipping(void)
{
    /* Chinese discard prompt: 丢弃「投枪」[NL][No][X] (6 CJK chars = 72px prompt). */
    static const char zhDiscardPrompt[] = {
        (char)0xE4, (char)0xB8, (char)0xA2, /* 丢 */
        (char)0xE5, (char)0xBC, (char)0x83, /* 弃 */
        (char)0xE3, (char)0x80, (char)0x8C, /* 「 */
        (char)0xE6, (char)0x8A, (char)0x95, /* 投 */
        (char)0xE6, (char)0x9E, (char)0xAA, /* 枪 */
        (char)0xE3, (char)0x80, (char)0x8D, /* 」 */
        CHFE_L_NL,
        CHFE_L_No,
        CHFE_L_X
    };
    /* Short English prompt: Drop?[NL][No][X] (40px prompt). */
    static const char enShortPrompt[] = {
        'D', 'r', 'o', 'p', '?', CHFE_L_NL, CHFE_L_No, CHFE_L_X
    };
    /* Japanese prompt: 捨[NL][No][X] (12px prompt). */
    static const char jaShortPrompt[] = {
        (char)0xE6, (char)0x8D, (char)0xA8, CHFE_L_NL, CHFE_L_No, CHFE_L_X
    };
    struct Text th;
    int boxW;
    int boxH;
    int wFinal;
    int visibleW;
    int cgW;
    int cgH;

    /* 1. BoxDialogue zh-Hans: 是的(24px) / 不要(24px) -> required width 16+42+24 = 82px. */
    sLegacyGetStringFromIndexCalls = 0;
    sChoiceLocale = 1;
    boxW = 0;
    boxH = 0;
    GetBoxDialogueSize(zhDiscardPrompt, &boxW, &boxH);
    CHECK(boxW == 82);
    CHECK(boxH == 32);
    wFinal = boxW & 0xF8;
    visibleW = HelpBox_TestGetBoxDialogueVisibleTextWidth(wFinal, 0);
    CHECK(visibleW == 88);
    CHECK(visibleW >= boxW);

    memset(&th, 0, sizeof(th));
    th.tile_width = 32; /* InitSpriteText sets tile_width = 32 (256px) */
    sHelpBoxDrawCallCount = 0;
    StartYesNoChoiceWithLimit(
        gHelpbox_2, &th, 16, 120, visibleW, 6, TALK_CHOICE_NO, NULL);
    CHECK(sHelpBoxDrawCallCount == 2);
    CHECK(sHelpBoxDrawCallX[0] == 16);
    CHECK(sHelpBoxDrawCallX[1] == 58);
    CHECK(sHelpBoxDrawCallX[1] - 18 >= sHelpBoxDrawCallX[0] + 24);
    CHECK(sHelpBoxDrawCallX[1] + 24 <= visibleW);
    CHECK(strcmp(sHelpBoxDrawCallCopy[0], "\xE6\x98\xAF\xE7\x9A\x84") == 0);
    CHECK(strcmp(sHelpBoxDrawCallCopy[1], "\xE4\xB8\x8D\xE8\xA6\x81") == 0);
    CHECK(sLastStartedChoiceProc.yesNo.x == 32);
    CHECK(sLastStartedChoiceProc.yesNo.step == 42);
    CHECK(sLastStartedChoiceProc.yesNo.currentChoice == TALK_CHOICE_NO);

    /* Tight fixed 72px BoxDialogue still keeps 不要 strictly inside 72px even though th.tile_width == 32. */
    sHelpBoxDrawCallCount = 0;
    StartYesNoChoiceWithLimit(
        gHelpbox_2, &th, 16, 120, 72, 6, TALK_CHOICE_NO, NULL);
    CHECK(sHelpBoxDrawCallCount == 2);
    CHECK(sHelpBoxDrawCallX[0] == 6);
    CHECK(sHelpBoxDrawCallX[1] == 48);
    CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);

    /* Borderless BoxDialogue (config & 1) rounds visible width to 32px sprites and compacts step inside 64px. */
    visibleW = HelpBox_TestGetBoxDialogueVisibleTextWidth(64, 1);
    CHECK(visibleW == 64);
    CHECK(HelpBox_TestGetBoxDialogueVisibleTextWidth(80, 1) == 96);
    sHelpBoxDrawCallCount = 0;
    StartYesNoChoiceWithLimit(
        gHelpbox_2, &th, 16, 120, visibleW, 6, TALK_CHOICE_NO, NULL);
    CHECK(sHelpBoxDrawCallCount == 2);
    CHECK(sHelpBoxDrawCallX[0] == 0);
    CHECK(sHelpBoxDrawCallX[1] == 40);
    CHECK(sHelpBoxDrawCallX[1] + 24 <= 64);
    CHECK(sLastStartedChoiceProc.yesNo.step == 40);

    /* StartYesNoChoiceWithLimit falls back to th.tile_width * 8 when limit <= 0 or limit > maxLimit. */
    th.tile_width = 9; /* 72px maxLimit */
    sHelpBoxDrawCallCount = 0;
    StartYesNoChoiceWithLimit(
        gHelpbox_2, &th, 16, 120, 0, 6, TALK_CHOICE_YES, NULL);
    CHECK(sHelpBoxDrawCallX[0] == 6);
    CHECK(sHelpBoxDrawCallX[1] == 48);
    CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);
    sHelpBoxDrawCallCount = 0;
    StartYesNoChoiceWithLimit(
        gHelpbox_2, &th, 16, 120, 300, 6, TALK_CHOICE_YES, NULL);
    CHECK(sHelpBoxDrawCallX[0] == 6);
    CHECK(sHelpBoxDrawCallX[1] == 48);
    CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);

    /* 2. BoxDialogue & CgText ja: はい(24px) / いいえ(36px) -> required width 16+42+36 = 94px. */
    sChoiceLocale = 2;
    GetBoxDialogueSize(jaShortPrompt, &boxW, &boxH);
    CHECK(boxW == 94);
    CHECK(boxH == 32);
    visibleW = HelpBox_TestGetBoxDialogueVisibleTextWidth(boxW & 0xF8, 0);
    CHECK(visibleW == 96);
    CHECK(visibleW >= boxW);

    ClearCgTextFlag(CG_TEXT_FLAG_9);
    GetCgTextBoxDimensions(jaShortPrompt, &cgW, &cgH);
    CHECK(cgW == 94);
    CHECK(((cgW + 7) / 8) * 8 == 96);

    /* 3. CgText Ask/Exit (CG_TEXT_FLAG_9) in en: Ask(24px) / Exit(32px) -> 16+42+32 = 90px. */
    sChoiceLocale = 0;
    SetCgTextFlag(CG_TEXT_FLAG_9);
    GetCgTextBoxDimensions(enShortPrompt, &cgW, &cgH);
    CHECK(cgW == 90);
    ClearCgTextFlag(CG_TEXT_FLAG_9);

    GetBoxDialogueSize(enShortPrompt, &boxW, &boxH);
    CHECK(boxW == 74); /* 16 + max(40, 24+18=42) + 16 = 74px */

    /* 4. TalkChoice bounds against visible bubble interior (activeWidth - 2) * 8, not tile_width * 8 (240px). */
    sChoiceLocale = 1;
    memset(&th, 0, sizeof(th));
    th.tile_width = 30;
    th.x = 0;
    sTalkState->config = 0;
    sTalkState->activeWidth = 11; /* (11 - 2) * 8 = 72px visible bubble interior */
    sHelpBoxDrawCallCount = 0;
    StartTalkChoice(gYesNoTalkChoice, &th, gBG0TilemapBuffer, 2, 1, NULL);
    CHECK(sHelpBoxDrawCallCount == 2);
    CHECK(sHelpBoxDrawCallX[0] == 6);
    CHECK(sHelpBoxDrawCallX[1] == 48);
    CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);
    CHECK(sLastStartedChoiceProc.talkChoice.pad == 42);

    /* Non-zero cursor origin shifts choices right within bubble limit without passing 72px. */
    th.x = 8;
    sTalkState->activeWidth = 12; /* (12 - 2) * 8 = 80px */
    sHelpBoxDrawCallCount = 0;
    StartTalkChoice(gYesNoTalkChoice, &th, gBG0TilemapBuffer, 1, 1, NULL);
    CHECK(sHelpBoxDrawCallX[0] == 14);
    CHECK(sHelpBoxDrawCallX[1] == 56);
    CHECK(sHelpBoxDrawCallX[1] + 24 <= 80);

    /* TALK_FLAG_NOBUBBLE falls back to full text->tile_width * 8 (240px), leaving default firstX=16. */
    th.x = 0;
    sTalkState->config = TALK_FLAG_NOBUBBLE;
    sTalkState->activeWidth = 11;
    sHelpBoxDrawCallCount = 0;
    StartTalkChoice(gYesNoTalkChoice, &th, gBG0TilemapBuffer, 1, 1, NULL);
    CHECK(sHelpBoxDrawCallX[0] == 16);
    CHECK(sHelpBoxDrawCallX[1] == 58);
    sTalkState->config = 0;

    /* 5. GetStrTalkLen reserves at least 0x80 for normal choice pairs and expands when > 0x80. */
    {
        static const char talkYes[] = { CHFE_L_Yes, CHFE_L_X };
        static const char talkBuySell[] = { CHFE_L_BuySell, CHFE_L_X };
        static const char talkShopCont[] = { CHFE_L_ShopContinue, CHFE_L_X };

        sTalkState->speakingFaceSlot = 0xFF;
        sTalkState->activeFaceSlot = 0xFF;
        sChoiceLocale = 1;
        CHECK(GetStrTalkLen(talkYes, FALSE) == 0x80);
        CHECK(GetStrTalkLen(talkBuySell, FALSE) == 0x80);
        CHECK(GetStrTalkLen(talkShopCont, FALSE) == 0x80);

        sChoiceLocale = 3;
        CHECK(GetStrTalkLen(talkYes, FALSE) == 178);
        CHECK(GetStrTalkLen(talkBuySell, FALSE) == 178);
        CHECK(GetStrTalkLen(talkShopCont, FALSE) == 178);
    }

    /* 6. Exercise BOTH real interpreter call sites (BoxDialogueInterpreter_Main and
     *    CgTextInterpreter_Loop_Main) on a 72px visible box while th.tile_width == 32 (256px).
     *    Reverting either interpreter back to StartYesNoChoice(256px) draws 不要 at x=58..82 > 72! */
    {
        static const char choiceNoStr[] = { CHFE_L_No, CHFE_L_X };
        static const char choiceYesStr[] = { CHFE_L_Yes, CHFE_L_X };
        struct ProcBoxDialogueDrawTextExt boxInterp;
        struct CgTextMainProc cgMain;
        struct CgTextInterpreterProc cgInterp;
        struct Text rowTexts[2];

        sChoiceLocale = 1;
        memset(&sKeyStatus, 0, sizeof(sKeyStatus));
        memset(rowTexts, 0, sizeof(rowTexts));
        rowTexts[0].tile_width = 32;
        rowTexts[1].tile_width = 32;

        /* BoxDialogueInterpreter_Main: wBoxFinal=64 -> visible width = 72px. */
        SetDialogueBoxConfig(0);
        memset(&sFakeMergeBoxProc, 0, sizeof(sFakeMergeBoxProc));
        sFakeMergeBoxProc.xBoxFinal = 16;
        sFakeMergeBoxProc.yBoxFinal = 104;
        sFakeMergeBoxProc.wBoxFinal = 64;
        memset(&boxInterp, 0, sizeof(boxInterp));
        boxInterp.texts[0] = &rowTexts[0];
        boxInterp.texts[1] = &rowTexts[1];
        boxInterp.current_line = 1;
        boxInterp.unk_4a = 1;
        boxInterp.unk_4c = 1;
        boxInterp.unk_4e = 1;

        boxInterp.str = choiceNoStr;
        sHelpBoxDrawCallCount = 0;
        BoxDialogueInterpreter_Main(&boxInterp);
        CHECK(sHelpBoxDrawCallCount == 2);
        CHECK(sHelpBoxDrawCallX[0] == 6);
        CHECK(sHelpBoxDrawCallX[1] == 48);
        CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);
        CHECK(sLastStartedChoiceProc.yesNo.x == 16 + 6);
        CHECK(sLastStartedChoiceProc.yesNo.y == 104 + 16);
        CHECK(sLastStartedChoiceProc.yesNo.currentChoice == TALK_CHOICE_NO);

        boxInterp.str = choiceYesStr;
        sHelpBoxDrawCallCount = 0;
        BoxDialogueInterpreter_Main(&boxInterp);
        CHECK(sHelpBoxDrawCallCount == 2);
        CHECK(sHelpBoxDrawCallX[0] == 6);
        CHECK(sHelpBoxDrawCallX[1] == 48);
        CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);
        CHECK(sLastStartedChoiceProc.yesNo.currentChoice == TALK_CHOICE_YES);

        /* CgTextInterpreter_Loop_Main: boxWidth=9 tiles -> 72px visible width. */
        ClearCgTextFlag(CG_TEXT_FLAG_9);
        memset(&cgMain, 0, sizeof(cgMain));
        memset(&cgInterp, 0, sizeof(cgInterp));
        cgMain.x = 2;
        cgMain.y = 10;
        cgMain.boxWidth = 9;
        cgMain.boxHeight = 4;
        cgMain.displaySpeed = 1;
        cgMain.pauseTimer = 1;
        cgMain.numCharsVisible = 1;
        cgMain.pTexts[0] = &rowTexts[0];
        cgMain.pTexts[1] = &rowTexts[1];
        cgInterp.proc_parent = &cgMain;

        cgMain.thIndex = 0;
        cgMain.str = choiceNoStr;
        sHelpBoxDrawCallCount = 0;
        CgTextInterpreter_Loop_Main(&cgInterp);
        CHECK(sHelpBoxDrawCallCount == 2);
        CHECK(sHelpBoxDrawCallX[0] == 6);
        CHECK(sHelpBoxDrawCallX[1] == 48);
        CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);
        CHECK(sLastStartedChoiceProc.yesNo.x == 2 * 8 + 6);
        CHECK(sLastStartedChoiceProc.yesNo.y == (1 * 2 + 10) * 8);
        CHECK(sLastStartedChoiceProc.yesNo.currentChoice == TALK_CHOICE_NO);

        cgMain.thIndex = 0;
        cgMain.pauseTimer = 1;
        cgMain.str = choiceYesStr;
        sHelpBoxDrawCallCount = 0;
        CgTextInterpreter_Loop_Main(&cgInterp);
        CHECK(sHelpBoxDrawCallCount == 2);
        CHECK(sHelpBoxDrawCallX[0] == 6);
        CHECK(sHelpBoxDrawCallX[1] == 48);
        CHECK(sHelpBoxDrawCallX[1] + 24 <= 72);
        CHECK(sLastStartedChoiceProc.yesNo.currentChoice == TALK_CHOICE_YES);
    }

    /* None of the MODERN choice sizing/drawing paths clobber sMsgString via GetStringFromIndex(). */
    CHECK(sLegacyGetStringFromIndexCalls == 0);

    sChoiceLocale = 0;
}

static void TestWeaponHelpBoxFixedValueSlots(void)
{
    sHelpBoxDrawCallCount = 0;

    DrawHelpBoxWeaponStats(0);

    CHECK(sHelpBoxDrawCallCount == 6);
    CHECK(sHelpBoxDrawCallX[0] == 32);
    CHECK(strcmp(sHelpBoxDrawCallText[0], "D") == 0);
    CHECK(sHelpBoxDrawCallX[1] == 67);
    CHECK(strcmp(sHelpBoxDrawCallText[1], "\x81\x40\x81\x40\x81\x40" "1") == 0);
    CHECK(sHelpBoxDrawCallX[2] == 129);
    CHECK(sHelpBoxDrawCallValue[2] == 10);
    CHECK(sHelpBoxDrawCallX[3] == 32);
    CHECK(sHelpBoxDrawCallValue[3] == 8);
    CHECK(sHelpBoxDrawCallX[4] == 81);
    CHECK(sHelpBoxDrawCallValue[4] == 75);
    CHECK(sHelpBoxDrawCallX[5] == 129);
    CHECK(sHelpBoxDrawCallValue[5] == 0);
}

static void TestNameCopyBounds(void)
{
    static const char name[] = {
        (char)0xE5, (char)0x80, (char)0x99,
        (char)0x80, (char)0x21,
        (char)0xE7, (char)0x8C, (char)0xAB,
        CHFE_L_NL,
        'Z',
        CHFE_L_X
    };
    static const char expected[] = {
        (char)0xE5, (char)0x80, (char)0x99,
        (char)0x80, (char)0x21,
        (char)0xE7, (char)0x8C, (char)0xAB,
        0
    };
    const char *cursor;
    u8 guarded[14];
    static const char malformed[] = {(char)0xE8, 0};

    memset(guarded, 0xA5, sizeof(guarded));
    cursor = name;
    CHECK(CgText_TestCopyName(
        (char *)(guarded + 1), 9, &cursor) == TRUE);
    CHECK(memcmp(guarded + 1, expected, sizeof(expected)) == 0);
    CHECK(*cursor == 'Z');
    CHECK(guarded[0] == 0xA5);
    CHECK(guarded[10] == 0xA5);

    memset(guarded, 0xA5, sizeof(guarded));
    cursor = name;
    CHECK(CgText_TestCopyName(
        (char *)(guarded + 1), 8, &cursor) == FALSE);
    CHECK(strcmp((char *)(guarded + 1), "<!LOC_O") == 0);
    CHECK(*cursor == 'Z');
    CHECK(guarded[0] == 0xA5);
    CHECK(guarded[9] == 0xA5);

    memset(guarded, 0xA5, sizeof(guarded));
    cursor = malformed;
    CHECK(CgText_TestCopyName(
        (char *)(guarded + 1), 12, &cursor) == FALSE);
    CHECK(strcmp(
        (char *)(guarded + 1), LOCALIZED_GAME_TEXT_MARKER_CORRUPT) == 0);
    CHECK(guarded[0] == 0xA5);
    CHECK(guarded[13] == 0xA5);
}

int main(void)
{
    TestCgDimensionsAndControlCollision();
    TestHelpDimensionsAndGlyphAdvance();
    TestTalkLengthControlsAndSpacing();
    TestVisibleContentAndWidthAwareLayouts();
    TestBoxCgAndTalkChoiceSizingAndClipping();
    TestWeaponHelpBoxFixedValueSlots();
    TestNameCopyBounds();

    if (sFailures == 0)
    {
        puts("text_consumer_host_test: ok");
        return 0;
    }

    printf("%d failure(s)\n", sFailures);
    return 1;
}
