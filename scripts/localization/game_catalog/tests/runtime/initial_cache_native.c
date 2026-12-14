#include "global.h"
#include "bmlib.h"
#include "native_msg.h"

#ifdef NATIVE_LOCALIZED_TEXT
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
#else
    struct InitialCacheRecord records[6];
#endif
};

volatile struct InitialCacheProbe gInitialCacheProbe;
extern int sActiveMsg;
extern void (*DecodeStringRAMFunc)(const char *, char *);

#ifdef NATIVE_BOUNDED_TEXT
extern struct MsgBuffer sMsgString;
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
    RecordRawLookup(0, 19, 11);
    RecordRawLookup(1, 20, 5);
    RecordRawLookup(2, 21, 5);
    RecordLookup(3, 22);
    RecordRawLookup(4, 26, 12);
    RecordLookup(5, 27);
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
