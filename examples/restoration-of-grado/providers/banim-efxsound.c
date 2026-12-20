#include "global.h"
#include "bmunit.h"
#include "ekrbattle.h"
#include "constants/characters.h"
#include "constants/songs.h"
#include "../include/grado_roster.h"

int GradoNative_GetBanimBossBGM(struct Unit * unit);

#define gBanimBossBGMs GradoNative_gBanimBossBGMs
#define GetBanimBossBGM GradoNative_GetBanimBossBGM
#define EkrPlayMainBGM GradoNative_EkrPlayMainBGM
#include "../../../src/banim-efxsound.c"
#undef EkrPlayMainBGM
#undef GetBanimBossBGM
#undef gBanimBossBGMs

/* Project-scoped Restoration of Grado boss battle BGM table covering all 22 chapters'
 * bosses and recurring antagonists, including CH-17's Glen and Valter phantoms. */
CONST_DATA int gBanimBossBGMs[] = {
    GRADO_CHAR_BOSS_CH00_RAIDER,   SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_BOSS_CH01_GARR,     SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_BOSS_CH02_DRUS,     SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_BALDRIC,            SONG_POWERFUL_FOE,
    GRADO_CHAR_BOSS_CH04_HAGEN,    SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_BOSS_CH05_CORBIN,   SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_BOSS_CH05X_ECHO,    SONG_POWERFUL_FOE,
    GRADO_CHAR_BOSS_CH06_SELAS,    SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_BOSS_CH07_DELVIN,   SONG_POWERFUL_FOE,
    GRADO_CHAR_KRAHL,              SONG_POWERFUL_FOE,
    GRADO_CHAR_BOSS_CH09_AGITATOR, SONG_POWERFUL_FOE,
    GRADO_CHAR_WEISS,              SONG_POWERFUL_FOE,
    GRADO_CHAR_BOSS_NEWLYON,       SONG_THE_PRINCES_DESPAIR,
    GRADO_CHAR_BOSS_CH14_VOSK,     SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_LUND,               SONG_POWERFUL_FOE,
    GRADO_CHAR_BOSS_CH15_HOLK,     SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_PHANTOM_VALTER,     SONG_POWERFUL_FOE,
    GRADO_CHAR_PHANTOM_SELENA,     SONG_POWERFUL_FOE,
    GRADO_CHAR_PHANTOM_CAELLACH,   SONG_POWERFUL_FOE,
    GRADO_CHAR_PHANTOM_RIEV,       SONG_POWERFUL_FOE,
    GRADO_CHAR_PHANTOM_GLEN,       SONG_POWERFUL_FOE,
    GRADO_CHAR_RODERICH,           SONG_POWERFUL_FOE,
    GRADO_CHAR_BOSS_DREAM,         SONG_RETURN_OF_THE_DEMON_KING,
    GRADO_CHAR_NPC_CH03_KAHN,      SONG_THE_BATTLE_MUST_BE_WON,
    GRADO_CHAR_NPC_CH07_ORAN,      SONG_THE_BATTLE_MUST_BE_WON,
    CHARACTER_ENTOUMBED_CH4,       SONG_THE_BATTLE_MUST_BE_WON,
    CHARACTER_WIGHT_CHUnk,         SONG_THE_BATTLE_MUST_BE_WON,
    CHARACTER_DEATHGOYLE_CHUnk,    SONG_THE_BATTLE_MUST_BE_WON,
    CHARACTER_MAELDUIN_CHUnk,      SONG_THE_BATTLE_MUST_BE_WON,
    CHARACTER_CYCLOPS_CHUnk,       SONG_THE_BATTLE_MUST_BE_WON,
    CHARACTER_GORGON_CHUnk,        SONG_POWERFUL_FOE,
    CHARACTER_LYON,                SONG_THE_PRINCES_DESPAIR,
    CHARACTER_FOMORTIIS,           SONG_RETURN_OF_THE_DEMON_KING,
    -1, -1
};

int GetBanimBossBGM(struct Unit * unit)
{
    int i;
    int pid = UNIT_CHAR_ID(unit);

    for (i = 0; gBanimBossBGMs[i] != -1; i += 2)
    {
        if (pid == gBanimBossBGMs[i])
            return gBanimBossBGMs[i + 1];
    }

    return -1;
}

void EkrPlayMainBGM(void)
{
    if (!(gBmSt.gameStateBits & BM_FLAG_5)
        && GetBattleAnimArenaFlag() != 1
        && GetBanimLinkArenaFlag() != 1
        && gEkrDistanceType != EKR_DISTANCE_PROMOTION)
    {
        struct BattleUnit * sides[2];
        int valid[2];
        int i;

        sides[0] = gpEkrBattleUnitLeft;
        sides[1] = gpEkrBattleUnitRight;
        valid[0] = gBanimValid[POS_L];
        valid[1] = gBanimValid[POS_R];

        for (i = 0; i < 2; i++)
        {
            struct BattleUnit * bossSide = sides[i];
            struct BattleUnit * otherSide = sides[1 - i];
            int pid;
            int sacredOverride;
            struct Unit * mapUnit;
            int faction;
            int songid;

            if (!valid[i] || bossSide == NULL || bossSide->unit.pCharacterData == NULL)
                continue;

            pid = UNIT_CHAR_ID(&bossSide->unit);
            sacredOverride = (otherSide != NULL)
                && EkrCheckWeaponSieglindeSiegmund(otherSide->weaponBefore)
                && EkrCheckAttackRound(1)
                && pid != CHARACTER_LYON
                && pid != CHARACTER_LYON_FINAL
                && pid != CHARACTER_FOMORTIIS;

            if (sacredOverride || pid == CHARACTER_FOMORTIIS)
                break;

            mapUnit = GetUnitFromCharId(pid);
            faction = (mapUnit != NULL) ? UNIT_FACTION(mapUnit) : UNIT_FACTION(&bossSide->unit);
            if (faction == FACTION_BLUE)
                continue;

            songid = GetBanimBossBGM(&bossSide->unit);
            if (songid != -1)
            {
                gEkrMainBgmPlaying = 1;
                EfxOverrideBgm(songid, 0x100);
                return;
            }
        }
    }

    GradoNative_EkrPlayMainBGM();
}
