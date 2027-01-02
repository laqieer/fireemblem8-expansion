#ifndef GUARD_GRADO_M10_ARMORY_SHOP_PLAN_H
#define GUARD_GRADO_M10_ARMORY_SHOP_PLAN_H

#include <stdint.h>

/* Pure armory shopping-list and purchase-counting helpers shared by
 * m10_live_campaign_driver.c and host unit tests in test_m10_playable_alpha.c. */

#define M10_SHOP_ITEM_LANCE_STEEL  0x16u
#define M10_SHOP_ITEM_LANCE_SILVER 0x17u
#define M10_SHOP_ITEM_LANCE_KILLER 0x1Au
#define M10_SHOP_ITEM_LANCE_JAVELIN 0x1Cu
#define M10_SHOP_ITEM_AXE_STEEL    0x20u
#define M10_SHOP_ITEM_AXE_SILVER   0x21u
#define M10_SHOP_ITEM_CHESTKEY     0x69u
#define M10_SHOP_ITEM_ELIXIR       0x6Du
#define M10_SHOP_ITEM_MASTERSEAL   0x88u
#define M10_SHOP_ITEM_AXE_GARM     0x93u

#define M10_SHOP_PID_CORMAG        0x0Eu
#define M10_SHOP_PID_SALEH         0x17u
#define M10_SHOP_PID_DOZLA         0x1Au
#define M10_SHOP_PID_DUESSEL       0x1Du
#define M10_SHOP_PID_TANA          0x22u

static int m10_armory_count_item(const uint8_t inv[5], uint8_t item_id)
{
    int s;
    int cnt = 0;

    for (s = 0; s < 5; ++s)
    {
        if (inv[s] == item_id)
            ++cnt;
    }
    return cnt;
}

static int m10_build_armory_shopping_list(
    uint8_t pid,
    int ch_idx,
    uint32_t gold,
    uint8_t lance_rank,
    uint8_t axe_rank,
    int is_promoted,
    int level,
    const uint8_t inv[5],
    uint8_t out_items[4])
{
    int n = 0;

    if (ch_idx == 2) /* CH-02 Capital Armory (1, 10) */
    {
        if (pid == M10_SHOP_PID_DUESSEL)
        {
            uint32_t rem = gold;

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_STEEL) == 0 && rem >= 480u)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_STEEL;
                rem -= 480u;
            }
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_AXE_STEEL) == 0 && rem >= 360u)
            {
                out_items[n++] = M10_SHOP_ITEM_AXE_STEEL;
                rem -= 360u;
            }
        }
    }
    else if (ch_idx == 9) /* CH-08 Salt Road Armory (5, 13) */
    {
        if (pid == M10_SHOP_PID_CORMAG)
        {
            uint32_t rem = gold;

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_STEEL) < 2 && rem >= 480u)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_STEEL;
                rem -= 480u;
            }
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_JAVELIN) == 0 && rem >= 400u)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_JAVELIN;
                rem -= 400u;
            }
        }
        else if (pid == M10_SHOP_PID_DUESSEL)
        {
            uint32_t rem = gold;

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_STEEL) == 0 && rem >= 480u)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_STEEL;
                rem -= 480u;
            }
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_AXE_STEEL) == 0 && rem >= 360u)
            {
                out_items[n++] = M10_SHOP_ITEM_AXE_STEEL;
                rem -= 360u;
            }
        }
    }
    else if (ch_idx == 15) /* CH-14 Armory (5, 15) */
    {
        if (pid == M10_SHOP_PID_CORMAG)
        {
            uint32_t rem = gold;

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_KILLER) == 0 && lance_rank >= 71u && rem >= 1200u)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_KILLER;
                rem -= 1200u;
            }
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_SILVER) == 0 && lance_rank >= 181u && rem >= 1200u)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_SILVER;
                rem -= 1200u;
            }
        }
        else if (pid == M10_SHOP_PID_DUESSEL)
        {
            uint32_t rem = gold;

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_SILVER) == 0 && lance_rank >= 181u && rem >= 1200u)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_SILVER;
                rem -= 1200u;
            }
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_AXE_SILVER) == 0 && axe_rank >= 181u && rem >= 1000u)
            {
                out_items[n++] = M10_SHOP_ITEM_AXE_SILVER;
                rem -= 1000u;
            }
        }
        else if (pid == M10_SHOP_PID_TANA)
        {
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_SILVER) == 0 && lance_rank >= 181u && gold >= 1200u)
                out_items[n++] = M10_SHOP_ITEM_LANCE_SILVER;
        }
    }
    else if (ch_idx == 17) /* CH-16 Imperial Vault Armory (16, 3) - weapons only */
    {
        if (pid == M10_SHOP_PID_CORMAG)
        {
            int need_seal = (!is_promoted && m10_armory_count_item(inv, M10_SHOP_ITEM_MASTERSEAL) == 0
                             && level >= 10 && gold >= 20000u);
            uint32_t rem = need_seal ? (gold - 20000u) : gold;

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_SILVER) == 0 && rem >= 1200u)
                out_items[n++] = M10_SHOP_ITEM_LANCE_SILVER;
        }
        else if (pid == M10_SHOP_PID_DUESSEL)
        {
            int need_key = (m10_armory_count_item(inv, M10_SHOP_ITEM_CHESTKEY) == 0
                            && m10_armory_count_item(inv, M10_SHOP_ITEM_AXE_GARM) == 0);
            int need_elix1 = (m10_armory_count_item(inv, M10_SHOP_ITEM_ELIXIR) < 1);
            uint32_t vendor_reserve = (need_key ? 300u : 0u) + (need_elix1 ? 3000u : 0u);
            uint32_t rem = (gold > vendor_reserve) ? (gold - vendor_reserve) : 0u;

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_AXE_SILVER) == 0
                && axe_rank >= 181u && rem >= 1000u && n < 4)
            {
                out_items[n++] = M10_SHOP_ITEM_AXE_SILVER;
                rem -= 1000u;
            }
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_LANCE_SILVER) == 0
                && lance_rank >= 181u && rem >= 1200u && n < 4)
            {
                out_items[n++] = M10_SHOP_ITEM_LANCE_SILVER;
                rem -= 1200u;
            }
        }
        else if (pid == M10_SHOP_PID_DOZLA)
        {
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_AXE_SILVER) == 0 && axe_rank >= 181u && gold >= 1000u)
                out_items[n++] = M10_SHOP_ITEM_AXE_SILVER;
        }
    }
    return n;
}

static int m10_build_vendor_shopping_list(
    uint8_t pid,
    int ch_idx,
    uint32_t gold,
    int is_promoted,
    int level,
    const uint8_t inv[5],
    uint8_t out_items[4])
{
    int n = 0;

    if (ch_idx == 17) /* CH-16 Imperial Vault Vendor (17, 3) - items/staves/magic only */
    {
        if (pid == M10_SHOP_PID_CORMAG)
        {
            int need_seal = (!is_promoted && m10_armory_count_item(inv, M10_SHOP_ITEM_MASTERSEAL) == 0
                             && level >= 10 && gold >= 20000u);
            uint32_t rem = need_seal ? (gold - 20000u) : gold;

            if (need_seal)
                out_items[n++] = M10_SHOP_ITEM_MASTERSEAL;
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_ELIXIR) == 0 && rem >= (need_seal ? 7500u : 4200u))
                out_items[n++] = M10_SHOP_ITEM_ELIXIR;
        }
        else if (pid == M10_SHOP_PID_DUESSEL)
        {
            int elix_cnt = m10_armory_count_item(inv, M10_SHOP_ITEM_ELIXIR);

            if (m10_armory_count_item(inv, M10_SHOP_ITEM_CHESTKEY) == 0
                && m10_armory_count_item(inv, M10_SHOP_ITEM_AXE_GARM) == 0
                && gold >= 300u && n < 4)
                out_items[n++] = M10_SHOP_ITEM_CHESTKEY;
            if (elix_cnt < 1 && gold >= 3300u && n < 4)
                out_items[n++] = M10_SHOP_ITEM_ELIXIR;
            if (elix_cnt < 2 && gold >= 9500u && n < 4)
                out_items[n++] = M10_SHOP_ITEM_ELIXIR;
        }
        else if (pid == M10_SHOP_PID_DOZLA)
        {
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_ELIXIR) == 0 && gold >= 4000u)
                out_items[n++] = M10_SHOP_ITEM_ELIXIR;
        }
        else if (pid == M10_SHOP_PID_SALEH)
        {
            if (m10_armory_count_item(inv, M10_SHOP_ITEM_ELIXIR) == 0 && gold >= 3000u)
                out_items[n++] = M10_SHOP_ITEM_ELIXIR;
        }
    }
    return n;
}

/* Count requested purchases through want_pos IN ADDITION TO starting inventory,
 * so a unit starting with 1 Elixir and requesting 1 more reaches target count 2. */
static int m10_armory_target_count_for_want(
    const uint8_t start_inv[5],
    const uint8_t want[4],
    int want_pos)
{
    uint8_t wid = want[want_pos];
    int need_cnt = m10_armory_count_item(start_inv, wid);
    int k;

    for (k = 0; k <= want_pos; ++k)
    {
        if (want[k] == wid)
            ++need_cnt;
    }
    return need_cnt;
}

static int m10_armory_select_next_purchase(
    const uint8_t start_inv[5],
    const uint8_t cur_inv[5],
    const uint8_t want[4],
    int n_want,
    int * io_want_pos,
    const uint8_t shop_items[20],
    const uint32_t shop_prices[20],
    int shop_cnt,
    uint32_t gold)
{
    while (*io_want_pos < n_want)
    {
        uint8_t wid = want[*io_want_pos];
        int need_cnt = m10_armory_target_count_for_want(start_inv, want, *io_want_pos);
        int have_cnt = m10_armory_count_item(cur_inv, wid);
        int found_idx = -1;
        int i;

        if (have_cnt >= need_cnt)
        {
            ++(*io_want_pos);
            continue;
        }
        for (i = 0; i < shop_cnt && i < 20; ++i)
        {
            if (shop_items[i] == wid)
            {
                if (shop_prices[i] <= gold)
                    found_idx = i;
                break;
            }
        }
        if (found_idx >= 0)
            return found_idx;
        ++(*io_want_pos);
    }
    return -1;
}

#endif /* GUARD_GRADO_M10_ARMORY_SHOP_PLAN_H */
