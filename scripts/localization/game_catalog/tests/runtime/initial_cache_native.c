#include "global.h"
#include "bmio.h"
#include "bmlib.h"
#include "native_msg.h"

#ifdef NATIVE_LOCALIZED_TEXT
#include "bmitem.h"
#include "bmmind.h"
#include "bmunit.h"
#include "game_localization_declarations.h"
#include "localized_game_text_storage.h"
#endif

struct InitialCacheRecord
{
    u32 id;
    u32 length;
    char bytes[16];
};

struct InitialCacheProbe
{
    u32 phase;
    u32 messageCount;
    u32 bufferBytes;
    u32 decoderAddress;
    u32 initialActiveId;
#ifdef NATIVE_BOUNDED_TEXT
    struct InitialCacheRecord records[7];
#elif defined(NATIVE_LOCALIZED_TEXT)
    struct InitialCacheRecord records[11];
#else
    struct InitialCacheRecord records[6];
#endif
};

volatile struct InitialCacheProbe gInitialCacheProbe;
extern int sActiveMsg;
extern void (*DecodeStringRAMFunc)(const char *, char *);

#if defined(NATIVE_BOUNDED_TEXT) || defined(NATIVE_LOCALIZED_TEXT)
extern struct MsgBuffer sMsgString;
#endif
#ifdef NATIVE_LOCALIZED_TEXT
struct ActionData gActionData;
struct ItemData gItemData[1] = { { .nameTextId = 18 } };

const struct CharacterData *GetCharacterData(int id)
{
    static const struct CharacterData character = { .nameTextId = 15 };
    (void)id;
    return &character;
}
#endif
#ifdef NATIVE_BOUNDED_TEXT
extern volatile u8 gNativeCacheGuard;

static void RecordBoundedLookup(unsigned slot, int id, unsigned capacity)
{
    struct
    {
        u8 before;
        char buffer[8];
        u8 after;
    } guarded;
    unsigned index;
    volatile struct InitialCacheRecord *record;

    guarded.before = 0xA5;
    guarded.after = 0xA5;
    for (index = 0; index < sizeof(guarded.buffer); index++)
        guarded.buffer[index] = (char)0xCC;
    GetStringFromIndexInBufferWithLimit(id, guarded.buffer, capacity);
    record = &gInitialCacheProbe.records[slot];
    record->id = id;
    record->length = sizeof(guarded);
    record->bytes[0] = guarded.before;
    for (index = 0; index < sizeof(guarded.buffer); index++)
        record->bytes[index + 1] = guarded.buffer[index];
    record->bytes[9] = guarded.after;
}

static void RecordCacheGuard(unsigned slot, int id)
{
    volatile struct InitialCacheRecord *record = &gInitialCacheProbe.records[slot];
    const char *text;
    unsigned index;

    gNativeCacheGuard = 0x5A;
    text = GetStringFromIndex(id);
    record->id = id;
    if (id == MSG_FACE_AFTER_ODD)
    {
        record->length = 3;
        record->bytes[0] = ((const char *)&sMsgString)[4094];
        record->bytes[1] = ((const char *)&sMsgString)[4095];
        record->bytes[2] = gNativeCacheGuard;
    }
    else
    {
        record->length = 13;
        for (index = 0; index < 12; index++)
            record->bytes[index] = text[index];
        record->bytes[12] = gNativeCacheGuard;
    }
}
#endif

#ifdef NATIVE_SINGLETON_TEXT
const u8 gSingletonSentinel[] __attribute__((section(".singleton_sentinel"))) = { 1 };
const u32 gSingletonPoison __attribute__((section(".singleton_poison"))) = 0xFFFF0041;
#endif

static void RecordLookup(unsigned slot, int id)
{
    const char *text;
    unsigned index;
    volatile struct InitialCacheRecord *record;

    text = GetStringFromIndex(id);
    record = &gInitialCacheProbe.records[slot];
    record->id = id;
    for (index = 0; index + 1 < sizeof(record->bytes) && text[index] != 0; index++)
        record->bytes[index] = text[index];
    record->bytes[index] = 0;
    record->length = index;
}

static void RecordRawLookup(unsigned slot, int id, unsigned length)
{
    const char *text;
    unsigned index;
    volatile struct InitialCacheRecord *record;

    text = GetStringFromIndex(id);
    record = &gInitialCacheProbe.records[slot];
    record->id = id;
    record->length = length;
    for (index = 0; index < record->length; index++)
        record->bytes[index] = text[index];
}

void AgbMain(void)
{
    gInitialCacheProbe.phase = 1;
#ifdef NATIVE_LOCALIZED_TEXT
    gInitialCacheProbe.messageCount = GAME_LOCALIZATION_TARGET_COUNT;
#else
    gInitialCacheProbe.messageCount = MSG_COUNT;
#endif
    gInitialCacheProbe.bufferBytes = sizeof(struct MsgBuffer);
    gInitialCacheProbe.initialActiveId = sActiveMsg;
    StoreRoutinesToIRAM();
    gInitialCacheProbe.decoderAddress = (u32)DecodeStringRAMFunc;
#ifdef NATIVE_BOUNDED_TEXT
    RecordBoundedLookup(0, MSG_CACHE_ZERO, 8);
    RecordBoundedLookup(1, MSG_CACHE_ONE, 8);
    RecordBoundedLookup(2, MSG_ODD, 6);
    RecordBoundedLookup(3, MSG_CACHE_ZERO, 0);
    RecordCacheGuard(4, MSG_FACE_AFTER_ODD);
    RecordCacheGuard(5, MSG_OVERFLOW);
    RecordBoundedLookup(6, MSG_COUNT, 8);
#elif defined(NATIVE_LOCALIZED_TEXT)
    {
        const char *result;
        volatile struct InitialCacheRecord *record;
        unsigned index;

        gPlaySt.playerName[0] = 'T';
        gPlaySt.playerName[1] = 0;

        RecordRawLookup(0, 19, 11);
        RecordRawLookup(1, 20, 5);
        RecordRawLookup(2, 21, 5);
        RecordLookup(3, 22);
        RecordRawLookup(4, 26, 12);
        RecordLookup(5, 27);

        /* Exact 0x400 transform-output boundary (1023 'E' + NUL): delegates and fits. */
        GetStringFromIndex(28);
        result = StringInsertSpecialPrefixIfNeeded();
        record = &gInitialCacheProbe.records[6];
        record->id = 28;
        record->length = 5;
        record->bytes[0] = (char)(result == (const char *)&sMsgString);
        record->bytes[1] = result[0];
        record->bytes[2] = result[1021];
        record->bytes[3] = result[1022];
        record->bytes[4] = result[1023];

        /* Beyond 0x400 substitution-free (1024 'L' + NUL): bypasses ByCtrl and returns cache intact. */
        GetStringFromIndex(29);
        result = StringInsertSpecialPrefixIfNeeded();
        record = &gInitialCacheProbe.records[7];
        record->id = 29;
        record->length = 5;
        record->bytes[0] = (char)(result == (const char *)&sMsgString);
        record->bytes[1] = result[0];
        record->bytes[2] = result[1022];
        record->bytes[3] = result[1023];
        record->bytes[4] = result[1024];

        /* Negative control: direct ByCtrl on the same message 29 overflows with <!LOC_OVF!>. */
        result = StringInsertSpecialPrefixByCtrl();
        record = &gInitialCacheProbe.records[8];
        record->id = 29;
        record->length = 12;
        for (index = 0; index < 12; index++)
            record->bytes[index] = result[index];

        /* Beyond 0x400 with [Tact]: must still delegate to ByCtrl and overflow cleanly. */
        GetStringFromIndex(30);
        result = StringInsertSpecialPrefixIfNeeded();
        record = &gInitialCacheProbe.records[9];
        record->id = 30;
        record->length = 13;
        record->bytes[0] = (char)(result == (const char *)&sMsgString);
        for (index = 0; index < 12; index++)
            record->bytes[index + 1] = result[index];

        /* Within 0x400 with [Tact]: delegates and expands tactician name. */
        GetStringFromIndex(31);
        result = StringInsertSpecialPrefixIfNeeded();
        record = &gInitialCacheProbe.records[10];
        record->id = 31;
        record->length = 7;
        record->bytes[0] = (char)(result == (const char *)&sMsgString);
        for (index = 0; index < 6; index++)
            record->bytes[index + 1] = result[index];
    }
#elif defined(NATIVE_CONTROL_TEXT)
    RecordRawLookup(0, MSG_CACHE_ZERO, 7);
    RecordRawLookup(1, MSG_CACHE_ONE, 6);
    RecordRawLookup(2, MSG_ODD, 5);
    RecordRawLookup(3, MSG_FACE_AFTER_ODD, 7);
    RecordRawLookup(4, MSG_COLOR_ZERO, 4);
    RecordRawLookup(5, MSG_COLOR_ARG_ZERO, 5);
#else
    RecordLookup(0, MSG_CACHE_ZERO);
    RecordLookup(1, MSG_CACHE_ZERO);
    RecordLookup(2, MSG_CACHE_ONE);
    RecordLookup(3, MSG_CACHE_ZERO);
    RecordLookup(4, MSG_ODD);
#if defined(NATIVE_SINGLETON_TEXT) || defined(NATIVE_TERMINATOR_TEXT)
    RecordLookup(5, MSG_FACE_AFTER_ODD);
#else
    RecordRawLookup(5, MSG_FACE_AFTER_ODD, 5);
#endif
#endif
    gInitialCacheProbe.phase = 2;
    for (;;)
        __asm__ volatile ("nop");
}
