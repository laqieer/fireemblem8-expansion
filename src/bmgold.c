#include "global.h"
#include "chapterdata.h"

u32 GetPartyGoldAmount(void) {
    s8 id = gPlaySt.chapterIndex;
    if (IsVanillaCh5xIsolatedChapter(id)) {
        return 0;
    }
    else {
        return gPlaySt.partyGoldAmount;
    }
}

void SetPartyGoldAmount(s32 amt) {
    gPlaySt.partyGoldAmount = amt;
    if (amt > 999999) {
        gPlaySt.partyGoldAmount = 999999;
    }
}

// addToPartyGold
void AddPartyGoldAmount(u32 amt) {
    s32 new_amt = gPlaySt.partyGoldAmount + amt;
    gPlaySt.partyGoldAmount = new_amt;
    if (new_amt > 999999) {
        gPlaySt.partyGoldAmount = 999999;
    }
}
