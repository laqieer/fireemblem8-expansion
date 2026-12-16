#include "global.h"

extern u8 gUnk_68[];  // buffer to copy the code to

// pointers to the loaded functions
extern void (*gUnk_67)(u16 *, u32 *, u32 *, int);
extern void (*DecodeStringRAMFunc)(const char *, char *);
extern void (*gUnk_66)(int, int, const u16 *, int);
extern void (*gUnk_69)(int, int, const u16 *, int);
extern void (*gUnk_70)(int, int, int);
extern void (*gUnk_65)(void);

// arm.s symbols
extern const u8 ARMCodeToCopy_Start[];
extern const u8 DrawGlyph[];
extern const u8 DecodeString[];
extern const u8 PutOamHi[];
extern const u8 PutOamLo[];
extern const u8 MapFloodCoreStep[];
extern const u8 MapFloodCore[];
extern const u8 ARMCodeToCopy_End[];

#if defined(MODERN) && !FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
typedef u32 (*BoundedDecodeRamFn)(const u8 *, char *, u32, const u32 *, u32);
#define ARM_IRAM_BUFFER_BYTES 0x0A00u
#define ARM_IRAM_BOUNDED_DECODE_SLOT_OFFSET (ARM_IRAM_BUFFER_BYTES - sizeof(BoundedDecodeRamFn))

static BoundedDecodeRamFn ReadBoundedDecodeRamSlot(void)
{
    BoundedDecodeRamFn fn;
    __builtin_memcpy(&fn, gUnk_68 + ARM_IRAM_BOUNDED_DECODE_SLOT_OFFSET, sizeof(fn));
    return fn;
}

static void WriteBoundedDecodeRamSlot(BoundedDecodeRamFn fn)
{
    __builtin_memcpy(gUnk_68 + ARM_IRAM_BOUNDED_DECODE_SLOT_OFFSET, &fn, sizeof(fn));
}

/* Position-independent ARM bounded Huffman decoder copied into the unused tail
 * of gUnk_68 (IWRAM) by StoreRoutinesToIRAM(). Passing table/root as arguments
 * avoids PC-relative literal pool references to external symbols across the copy.
 * Returns decoded length including NUL on success, or 0 on overflow. */
__attribute__((target("arm"), optimize("O2"), noinline))
static u32 DecodeStringBoundedCore(
    const u8 *input,
    char *buffer,
    u32 capacity,
    const u32 *table,
    u32 rootNode)
{
    u32 length = 0;
    u32 bits = 0;
    s32 remainingBits = 0;

    for (;;)
    {
        u32 node = rootNode;
        u32 symbol;

        do
        {
            if (--remainingBits < 0)
            {
                bits = *input++;
                remainingBits = 7;
            }
            node = table[(bits & 1u) ? (node >> 16) : (node & 0xFFFFu)];
            bits >>= 1;
        } while ((s32)node >= 0);

        symbol = node & 0xFFFFu;
        if (symbol & 0xFF00u)
        {
            if (capacity < 2u || length > capacity - 2u)
                return 0u;
            buffer[length] = (char)(symbol & 0xFFu);
            buffer[length + 1u] = (char)(symbol >> 8);
            length += 2u;
        }
        else
        {
            if (length >= capacity)
                return 0u;
            buffer[length++] = (char)symbol;
            if (symbol == 0u)
                return length;
        }
    }
}

__attribute__((target("arm"), optimize("O2"), noinline))
static void DecodeStringBoundedCore_End(void)
{
}

static size_t BoundedDecodeRamOffset(void)
{
    size_t armCodeSize = (size_t)(ARMCodeToCopy_End - ARMCodeToCopy_Start);
    return (armCodeSize + 3u) & ~3u;
}

static size_t BoundedDecodeCoreSize(void)
{
    const u8 *start = (const u8 *)(uintptr_t)DecodeStringBoundedCore;
    const u8 *end = (const u8 *)(uintptr_t)DecodeStringBoundedCore_End;
    if (end <= start)
        return 0u;
    return (size_t)(end - start);
}
#endif

void StoreRoutinesToIRAM(void)
{
    size_t armCodeSize = (ARMCodeToCopy_End - ARMCodeToCopy_Start);

    // Copy all of the ARM code into RAM
    CpuCopy16(ARMCodeToCopy_Start, gUnk_68, armCodeSize + (armCodeSize >> 31));

    // Set pointers to each of the functions
    gUnk_67 = (void *)(gUnk_68 + (DrawGlyph    - ARMCodeToCopy_Start));
    DecodeStringRAMFunc = (void *)(gUnk_68 + (DecodeString - ARMCodeToCopy_Start));
    gUnk_66 = (void *)(gUnk_68 + (PutOamHi - ARMCodeToCopy_Start));
    gUnk_69 = (void *)(gUnk_68 + (PutOamLo   - ARMCodeToCopy_Start));
    gUnk_70 = (void *)(gUnk_68 + (MapFloodCoreStep              - ARMCodeToCopy_Start));
    gUnk_65 = (void *)(gUnk_68 + (MapFloodCore    - ARMCodeToCopy_Start));

#if defined(MODERN) && !FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
    WriteBoundedDecodeRamSlot(NULL);
    {
        size_t offset = BoundedDecodeRamOffset();
        size_t coreSize = BoundedDecodeCoreSize();
        if (coreSize != 0u && offset + coreSize <= ARM_IRAM_BOUNDED_DECODE_SLOT_OFFSET)
        {
            CpuCopy16(
                (const void *)(uintptr_t)DecodeStringBoundedCore,
                gUnk_68 + offset,
                (coreSize + 1u) & ~1u);
            WriteBoundedDecodeRamSlot((BoundedDecodeRamFn)(uintptr_t)(gUnk_68 + offset));
        }
    }
#endif
}

#if defined(MODERN) && !FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED
u32 CallARM_DecompTextBounded(
    const u8 *input,
    char *buffer,
    u32 capacity,
    const u32 *table,
    u32 rootNode)
{
    BoundedDecodeRamFn ramFn = ReadBoundedDecodeRamSlot();
    if (ramFn != NULL)
        return ramFn(input, buffer, capacity, table, rootNode);
    return DecodeStringBoundedCore(input, buffer, capacity, table, rootNode);
}
#endif

void DrawGlyphRam(u16 *pal, u32 *dest, u32 *src, int subx)
{
    gUnk_67(pal, dest, src, subx);
}

void CallARM_DecompText(const char *a, char *b)
{
    DecodeStringRAMFunc(a, b);
}

void CallARM_PushToSecondaryOAM(int a, int b, const u16 *c, int d)
{
    gUnk_66(a, b, c, d);
}

void CallARM_PushToPrimaryOAM(int a, int b, const u16 *c, int d)
{
    gUnk_69(a, b, c, d);
}

void CallARM_Func5(int a, int b, int c)
{
    gUnk_70(a, b, c);
}

void CallARM_FillMovementMap(void)
{
    gUnk_65();
}
