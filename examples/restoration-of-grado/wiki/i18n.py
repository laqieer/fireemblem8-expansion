"""Trilingual (zh-Hans, en, ja) labels, terminology, recruitment guides, choices, mechanics, and play guide."""

from __future__ import annotations

UI: dict[str, dict[str, str]] = {
    "zh-Hans": {
        "lang_name": "简体中文",
        "game_title": "火焰之纹章：古拉德复兴录",
        "game_subtitle": "Fire Emblem: Restoration of Grado — 玩家攻略与全资料 Wiki",
        "back_to_portal": "返回攻略首页",
        "back_to_framework": "返回框架 Wiki 首页",
        "prev_ch": "上一章",
        "next_ch": "下一章",
        "prev_ch_story": "上一章剧情",
        "next_ch_story": "下一章剧情",
        "tbl_story_page": "剧情对话",
        "link_story_script": "剧情与对话文本",
        "link_walkthrough": "本章流程攻略",
        "story_page_suffix": "剧情与对话文本",
        "story_page_intro": "本页直接从源代码（`examples/restoration-of-grado/text/bindings.json` 与 `catalog.zh-Hans.json`）生成本章全部剧情旁白、人物对话、分支抉择及战斗/撤退/结局台词；每段均标注源码 `segment_id` 与触发条件，便于完整检阅。",
        "story_nav_from_walkthrough": "查看本章完整剧情与逐句对话文本（独立页面）：",
        "section_overview": "游戏简介",
        "section_walkthrough": "全22章流程攻略",
        "section_story_choices": "剧情、重大抉择与多结局",
        "section_data": "详细游戏资料",
        "section_play": "游玩、构建与多语言指南",
        "act_1": "第一部：帝国余烬（序章 ～ 第4章）",
        "act_2": "第二部：重建之路（第5章 ～ 第8章，含第5章外传）",
        "act_3": "第三部：危机与清算（第9章 ～ 第12章）",
        "act_4": "第四部：裂痕与新政（第13章 ～ 终章，含第18章外传）",
        "gaiden_tag": "外传",
        "page_recruit": "人物加入与角色一览",
        "page_stats": "人物初期能力与武器熟练度",
        "page_growths": "人物成长率与20级期待值",
        "page_classes": "职业基本能力、上限与转职表",
        "page_items": "全武器、杖与道具一览",
        "page_shops": "全章节商店、宝箱与村庄报酬一览",
        "page_supports": "支援关系表、属性加成与支援对话一览",
        "page_mechanics": "计算公式、地形、武器相克与特技系统",
        "page_choices": "全剧情路线、分支抉择与全结局条件",
        "page_bosses": "全章节 Boss 与强敌资料",
        "page_play": "构建、多语言切换与游玩指南",
        "page_differences": "与原版《圣魔之光石》的主要区别",
        "tbl_idx": "编号",
        "tbl_live_map": "实机地图与单位/区域事件标注",
        "tbl_live_map_legend": "地图标注说明：蓝圈 `1..` = 我方出击/初始位（`P#`），绿圈 `1..` = 友军/中立 NPC（`N#`），红圈 `1..` = 初期敌军（`E#`），实心红金圈 = Boss，橙圈 `R1..` = 增援/条件波出现点（`R#`），红框 `A, B..` = 区域事件触发范围。",
        "tbl_area_events": "区域事件索引（地图红框 A, B...）",
        "tbl_player_starts": "我方初期配置 / 出击位置（地图蓝圈 P#）",
        "tbl_deploy_slot": "出击位",
        "tbl_prep_slot_note": "> 战前整备关卡按出击顺位依次填入下方坐标（1 号位固定为主角阿米莉娅，其余出击位由玩家在整备界面自由编排）。",
        "tbl_slot_leader": "1 号出击位（阿米莉娅／主帅）",
        "tbl_slot_n": "第 {n} 出击位（整备编排）",
        "tbl_reinf_tables": "各阶段增援与条件敌军详细数据",
        "tbl_area_range": "坐标范围（宽×高）",
        "tbl_area_desc": "区域事件说明",
        "section_differences_highlight": "与原版《圣魔之光石》的核心区别（必读）",
        "tbl_chapter": "章节",
        "tbl_title": "章节名称",
        "tbl_objective": "胜利条件",
        "tbl_map": "地图",
        "tbl_deploy": "出击数",
        "tbl_recruits": "加入角色",
        "tbl_char": "角色",
        "tbl_portrait": "头像",
        "tbl_group": "分类",
        "tbl_class": "职业",
        "tbl_lv": "Lv",
        "tbl_hp": "HP",
        "tbl_pow": "力/魔",
        "tbl_skl": "技",
        "tbl_spd": "速",
        "tbl_lck": "运",
        "tbl_def": "守",
        "tbl_res": "魔防",
        "tbl_con": "体格",
        "tbl_mov": "移动",
        "tbl_affin": "属性",
        "tbl_ranks": "武器等级",
        "tbl_items": "初期携带 / 装备",
        "tbl_join_ch": "加入章节",
        "tbl_join_how": "加入方式",
        "tbl_defeat_rule": "阵亡判定",
        "tbl_desc": "角色简介 / 说明",
        "tbl_total": "总计",
        "tbl_promo_to": "转职路线",
        "tbl_promo_gain": "转职加成",
        "tbl_skills": "职业特性 / 特技",
        "tbl_item": "名称",
        "tbl_option": "选项",
        "tbl_rank": "等级",
        "tbl_range": "射程",
        "tbl_wt": "重量",
        "tbl_mt": "威力",
        "tbl_hit": "命中",
        "tbl_crit": "必杀",
        "tbl_uses": "耐久",
        "tbl_price": "价格",
        "tbl_notes": "特效 / 说明",
        "tbl_coord": "坐标",
        "tbl_type": "类型",
        "tbl_reward": "内容 / 报酬",
        "tbl_cond": "触发 / 解锁条件",
        "tbl_partner": "支援对象",
        "tbl_base_pts": "初期值",
        "tbl_growth_pts": "每回合+",
        "tbl_turns_cba": "C / B / A 回合数",
        "tbl_relation": "关系",
        "tbl_theme": "对话主题",
        "tbl_paired_end": "双人结局",
        "tbl_yes": "有",
        "tbl_no": "无",
        "tbl_drop": "掉落",
        "tbl_ai": "行动倾向",
        "tbl_enemy_roster": "敌军配置（普通/困难基准）",
        "tbl_easy_roster": "简单模式配置差异",
        "tbl_reinforcements": "增援部队与触发条件",
        "tbl_npc_units": "友军 / 中立 NPC 单位",
        "tbl_tactical_map": "战术地形示意图（基于游戏实际地图解码）",
        "tbl_map_legend": "图例说明",
        "tbl_walkthrough": "流程攻略与战术要点",
        "tbl_story_notes": "剧情概要与关键事件",
        "tbl_choices_sec": "本章分支抉择与影响",
        "tbl_locations_sec": "村庄、民家、宝箱与商店",
        "tbl_recruits_sec": "本章加入与说得事件",
        "tbl_chapter_meta": "章节基本情报",
        "meta_map_size": "地图尺寸",
        "meta_prep": "战前整备",
        "meta_deploy": "最大出击人数",
        "meta_victory": "胜利条件",
        "meta_defeat": "败北条件",
        "meta_diff": "难度等级修正",
        "meta_bgm": "我方 / 敌方 BGM",
        "defeat_amelia": "阿米莉娅阵亡即 Game Over；核心4将（杜塞尔、娜塔莎、克诺鲁、科玛古）败退为负伤隐退；其余我方角色永久阵亡。",
        "role_core": "核心5将",
        "role_original": "古拉德原创8人",
        "role_returning": "圣魔回归13人",
        "defeat_game_over": "阵亡即 Game Over",
        "defeat_core_retreater": "负伤隐退（触发隐退剧情）",
        "defeat_permadeath": "永久阵亡",
        "shop_armory": "武器店",
        "shop_vendor": "道具店",
        "shop_secret": "秘密武器店",
        "gold_unit": "G",
        "footer_note": "本页数据自动提取自 `examples/restoration-of-grado/` 与框架数据表，与实际编译 ROM 一致。",
    },
    "en": {
        "lang_name": "English",
        "game_title": "Fire Emblem: Restoration of Grado",
        "game_subtitle": "Complete Player Walkthrough & Game Data Wiki",
        "back_to_portal": "Back to Grado Wiki Home",
        "back_to_framework": "Back to Framework Wiki Home",
        "prev_ch": "Previous Chapter",
        "next_ch": "Next Chapter",
        "prev_ch_story": "Previous Chapter Story",
        "next_ch_story": "Next Chapter Story",
        "tbl_story_page": "Story Script",
        "link_story_script": "Story & Dialogue Script",
        "link_walkthrough": "Chapter Walkthrough",
        "story_page_suffix": "Story & Dialogue Script",
        "story_page_intro": "Generated directly from source (`examples/restoration-of-grado/text/bindings.json` and `catalog.en.json`). Includes every chapter narration, dialogue line, strategic choice, and battle/retreat/ending quote with its source `segment_id` and branch condition for full script review.",
        "story_nav_from_walkthrough": "Read the complete chapter story & dialogue script (separate page):",
        "section_overview": "Game Overview",
        "section_walkthrough": "22-Chapter Walkthrough Guide",
        "section_story_choices": "Story, Strategic Choices & Endings",
        "section_data": "Detailed Game Data",
        "section_play": "Build, Languages & Player Guide",
        "act_1": "Act I: Ashes of Empire (Prologue – Ch.4)",
        "act_2": "Act II: Roads of Rebuilding (Ch.5 – Ch.8, incl. Ch.5x)",
        "act_3": "Act III: Crisis & Reckoning (Ch.9 – Ch.12)",
        "act_4": "Act IV: Fissure & New Order (Ch.13 – Final, incl. Ch.18x)",
        "gaiden_tag": "Gaiden",
        "page_recruit": "Character Recruitment & Profiles",
        "page_stats": "Character Base Stats & Weapon Ranks",
        "page_growths": "Growth Rates & Lv.20 Expected Stats",
        "page_classes": "Classes: Base Stats, Caps & Promotions",
        "page_items": "Weapons, Staves & Items Database",
        "page_shops": "All Shops, Chests & Village Rewards",
        "page_supports": "Supports, Affinity Bonuses & Conversations",
        "page_mechanics": "Combat Formulas, Terrain, Weapon Triangle & Skills",
        "page_choices": "Story Arc, Strategic Choices & All Endings",
        "page_bosses": "Bosses & Antagonists Encyclopedia",
        "page_play": "How to Build, Switch Languages & Play",
        "page_differences": "Key Differences from Original FE8",
        "tbl_idx": "#",
        "tbl_live_map": "Live Game Map (Annotated Units & Area Events)",
        "tbl_live_map_legend": "Map Markers: Blue circle `1..` = Player start/deploy (`P#`), Green circle `1..` = Allied/Neutral NPC (`N#`), Red circle `1..` = Initial Enemy (`E#`), Solid Red/Gold circle = Boss, Amber circle `R1..` = Reinforcement/Conditional spawn (`R#`), Red box `A, B..` = Area Event zone.",
        "tbl_area_events": "Area Events Index (Red Boxes A, B...)",
        "tbl_player_starts": "Player Starting / Deployment Positions (Blue P#)",
        "tbl_deploy_slot": "Deployment Slot",
        "tbl_prep_slot_note": "> Prep-screen chapters assign living deployed allies sequentially to these coordinates (Slot 1 is always Amelia; remaining slots are arranged freely on the Prep screen).",
        "tbl_slot_leader": "Slot 1 (Amelia / Party Leader)",
        "tbl_slot_n": "Deployment Slot {n} (Prep Screen)",
        "tbl_reinf_tables": "Detailed Reinforcement & Conditional Wave Unit Data",
        "tbl_area_range": "Rect Coords (W×H)",
        "tbl_area_desc": "Area Event Effect",
        "section_differences_highlight": "Key Differences from Original FE8 (Must-Read for Returning Players)",
        "tbl_chapter": "Chapter",
        "tbl_title": "Title",
        "tbl_objective": "Objective",
        "tbl_map": "Map",
        "tbl_deploy": "Deploy",
        "tbl_recruits": "Recruits",
        "tbl_char": "Character",
        "tbl_portrait": "Portrait",
        "tbl_group": "Group",
        "tbl_class": "Class",
        "tbl_lv": "Lv",
        "tbl_hp": "HP",
        "tbl_pow": "Str/Mag",
        "tbl_skl": "Skl",
        "tbl_spd": "Spd",
        "tbl_lck": "Lck",
        "tbl_def": "Def",
        "tbl_res": "Res",
        "tbl_con": "Con",
        "tbl_mov": "Mov",
        "tbl_affin": "Affinity",
        "tbl_ranks": "Weapon Ranks",
        "tbl_items": "Starting / Equipped Items",
        "tbl_join_ch": "Join Ch.",
        "tbl_join_how": "Recruitment Method",
        "tbl_defeat_rule": "Defeat Rule",
        "tbl_desc": "Description",
        "tbl_total": "Total",
        "tbl_promo_to": "Promotes To",
        "tbl_promo_gain": "Promo Gains",
        "tbl_skills": "Class Traits / Skills",
        "tbl_item": "Item",
        "tbl_option": "Option",
        "tbl_rank": "Rank",
        "tbl_range": "Rng",
        "tbl_wt": "Wt",
        "tbl_mt": "Mt",
        "tbl_hit": "Hit",
        "tbl_crit": "Crit",
        "tbl_uses": "Uses",
        "tbl_price": "Price",
        "tbl_notes": "Effects / Notes",
        "tbl_coord": "Coords",
        "tbl_type": "Type",
        "tbl_reward": "Contents / Reward",
        "tbl_cond": "Trigger / Unlock Condition",
        "tbl_partner": "Partner",
        "tbl_base_pts": "Base",
        "tbl_growth_pts": "+/Turn",
        "tbl_turns_cba": "Turns to C / B / A",
        "tbl_relation": "Relation",
        "tbl_theme": "Conversation Theme",
        "tbl_paired_end": "Paired Ending",
        "tbl_yes": "Yes",
        "tbl_no": "No",
        "tbl_drop": "Drop",
        "tbl_ai": "AI Behavior",
        "tbl_enemy_roster": "Enemy Roster (Normal/Hard Baseline)",
        "tbl_easy_roster": "Easy Mode Roster Differences",
        "tbl_reinforcements": "Reinforcements & Turn Triggers",
        "tbl_npc_units": "Allied / Neutral NPC Units",
        "tbl_tactical_map": "Tactical Terrain Map (Decoded from Live Game Map)",
        "tbl_map_legend": "Map Legend",
        "tbl_walkthrough": "Walkthrough & Tactical Strategy",
        "tbl_story_notes": "Story Summary & Key Events",
        "tbl_choices_sec": "Chapter Strategic Choices & Consequences",
        "tbl_locations_sec": "Villages, Houses, Chests & Shops",
        "tbl_recruits_sec": "Recruitments & Talk Events",
        "tbl_chapter_meta": "Chapter Overview",
        "meta_map_size": "Map Dimensions",
        "meta_prep": "Prep Screen",
        "meta_deploy": "Max Deployment",
        "meta_victory": "Victory Condition",
        "meta_defeat": "Defeat Condition",
        "meta_diff": "Difficulty Scaling",
        "meta_bgm": "Player / Enemy BGM",
        "defeat_amelia": "Amelia's defeat causes Game Over. The 4 core veterans (Duessel, Natasha, Knoll, Cormag) retreat wounded; all other allies suffer permadeath.",
        "role_core": "Core 5",
        "role_original": "Original 8",
        "role_returning": "Returning 13",
        "defeat_game_over": "Game Over on defeat",
        "defeat_core_retreater": "Retreats wounded (story impact)",
        "defeat_permadeath": "Permadeath",
        "shop_armory": "Armory",
        "shop_vendor": "Vendor",
        "shop_secret": "Secret Armory",
        "gold_unit": "G",
        "footer_note": "Data on this page is generated directly from `examples/restoration-of-grado/` and framework tables to match the compiled ROM.",
    },
    "ja": {
        "lang_name": "日本語",
        "game_title": "ファイアーエムブレム グラド復興記",
        "game_subtitle": "Fire Emblem: Restoration of Grado — 攻略ガイド＆詳細データベース Wiki",
        "back_to_portal": "攻略トップへ戻る",
        "back_to_framework": "フレームワーク Wiki トップへ",
        "prev_ch": "前の章",
        "next_ch": "次の章",
        "prev_ch_story": "前の章のストーリー",
        "next_ch_story": "次の章のストーリー",
        "tbl_story_page": "ストーリー会話",
        "link_story_script": "ストーリー・会話テキスト",
        "link_walkthrough": "本章の攻略ページ",
        "story_page_suffix": "ストーリー・会話テキスト",
        "story_page_intro": "ソースコード（`examples/restoration-of-grado/text/bindings.json` および `catalog.ja.json`）から本章の全ナレーション・会話・選択肢・戦闘/離脱/結末台詞を直接自動生成した専用ページです。各項目にソース `segment_id` と分岐条件を併記しており、テキスト全文のレビューに対応します。",
        "story_nav_from_walkthrough": "本章のストーリー・会話テキスト全文はこちら（別ページ）：",
        "section_overview": "作品概要",
        "section_walkthrough": "全22章 攻略チャート",
        "section_story_choices": "ストーリー・選択分岐・エンディング",
        "section_data": "詳細攻略データ",
        "section_play": "ビルド・言語切替・プレイガイド",
        "act_1": "第1部：帝国の残火（序章 ～ 第4章）",
        "act_2": "第2部：再建の道（第5章 ～ 第8章・第5章外伝含む）",
        "act_3": "第3部：危機と清算（第9章 ～ 第12章）",
        "act_4": "第4部：裂け目と新政（第13章 ～ 終章・第18章外伝含む）",
        "gaiden_tag": "外伝",
        "page_recruit": "仲間加入条件・キャラクター一覧",
        "page_stats": "キャラクター初期能力・武器レベル",
        "page_growths": "成長率・Lv20期待値一覧",
        "page_classes": "クラス基本能力・上限・クラスチェンジ",
        "page_items": "全武器・杖・アイテム一覧",
        "page_shops": "全章 ショップ・宝箱・村報酬一覧",
        "page_supports": "支援関係表・属性補正・支援会話一覧",
        "page_mechanics": "計算式・地形効果・三すくみ・スキル解説",
        "page_choices": "ストーリー展開・重大選択・全エンディング条件",
        "page_bosses": "全章 ボス・強敵データ一覧",
        "page_play": "ビルド手順・多言語切替・プレイガイド",
        "page_differences": "原作『聖魔の光石』との主な違い",
        "tbl_idx": "番号",
        "tbl_live_map": "実機マップ（ユニット番号・エリアイベント表示）",
        "tbl_live_map_legend": "マップ凡例：青丸 `1..`＝自軍出撃/初期位置（`P#`）、緑丸 `1..`＝友軍/中立NPC（`N#`）、赤丸 `1..`＝初期敵（`E#`）、赤塗金枠＝ボス、橙丸 `R1..`＝増援/条件出現地点（`R#`）、赤枠 `A, B..`＝エリアイベント範囲。",
        "tbl_area_events": "エリアイベント一覧（マップ赤枠 A, B...）",
        "tbl_player_starts": "自軍初期配置／出撃枠（マップ青丸 P#）",
        "tbl_deploy_slot": "出撃枠",
        "tbl_prep_slot_note": "> 進撃準備ありの章では、編成した生存ユニットが順番に下記座標へ配置されます（1枠目は常にアメリア、2枠目以降は進撃準備画面で自由に変更可能）。",
        "tbl_slot_leader": "出撃枠 1（アメリア／主将）",
        "tbl_slot_n": "出撃枠 {n}（進撃準備編成）",
        "tbl_reinf_tables": "フェイズ別 増援・条件敵ユニット詳細データ",
        "tbl_area_range": "範囲座標（幅×高）",
        "tbl_area_desc": "エリアイベント内容",
        "section_differences_highlight": "原作『聖魔の光石』との主な違い（プレイ前必読）",
        "tbl_chapter": "章",
        "tbl_title": "章タイトル",
        "tbl_objective": "勝利条件",
        "tbl_map": "マップ",
        "tbl_deploy": "出撃枠",
        "tbl_recruits": "加入仲間",
        "tbl_char": "キャラクター",
        "tbl_portrait": "顔グラフィック",
        "tbl_group": "区分",
        "tbl_class": "クラス",
        "tbl_lv": "Lv",
        "tbl_hp": "HP",
        "tbl_pow": "力/魔",
        "tbl_skl": "技",
        "tbl_spd": "速",
        "tbl_lck": "運",
        "tbl_def": "守",
        "tbl_res": "魔防",
        "tbl_con": "体格",
        "tbl_mov": "移動",
        "tbl_affin": "属性",
        "tbl_ranks": "武器レベル",
        "tbl_items": "初期所持品 / 装備",
        "tbl_join_ch": "加入章",
        "tbl_join_how": "加入条件",
        "tbl_defeat_rule": "敗退扱い",
        "tbl_desc": "プロフィール / 解説",
        "tbl_total": "合計",
        "tbl_promo_to": "CC先クラス",
        "tbl_promo_gain": "CC補正",
        "tbl_skills": "クラス特性・スキル",
        "tbl_item": "名称",
        "tbl_option": "選択肢",
        "tbl_rank": "Lv",
        "tbl_range": "射程",
        "tbl_wt": "重さ",
        "tbl_mt": "威力",
        "tbl_hit": "命中",
        "tbl_crit": "必殺",
        "tbl_uses": "回数",
        "tbl_price": "価格",
        "tbl_notes": "特効・効果・解説",
        "tbl_coord": "座標",
        "tbl_type": "種別",
        "tbl_reward": "内容・報酬",
        "tbl_cond": "発生・解放条件",
        "tbl_partner": "支援相手",
        "tbl_base_pts": "初期値",
        "tbl_growth_pts": "毎T+",
        "tbl_turns_cba": "C / B / A 所要ターン",
        "tbl_relation": "関係",
        "tbl_theme": "会話テーマ",
        "tbl_paired_end": "ペアED",
        "tbl_yes": "あり",
        "tbl_no": "なし",
        "tbl_drop": "ドロップ",
        "tbl_ai": "AI傾向",
        "tbl_enemy_roster": "敵配置（ノーマル／ハード基準）",
        "tbl_easy_roster": "イージーモード配置差分",
        "tbl_reinforcements": "増援・ターンイベント",
        "tbl_npc_units": "友軍・中立NPCユニット",
        "tbl_tactical_map": "戦術マップ概略図（実マップデータより生成）",
        "tbl_map_legend": "凡例",
        "tbl_walkthrough": "攻略チャート・戦術ポイント",
        "tbl_story_notes": "あらすじ・重要イベント",
        "tbl_choices_sec": "本章の重大選択と影響",
        "tbl_locations_sec": "村・民家・宝箱・ショップ",
        "tbl_recruits_sec": "仲間の加入・会話イベント",
        "tbl_chapter_meta": "章の基本情報",
        "meta_map_size": "マップサイズ",
        "meta_prep": "進撃準備",
        "meta_deploy": "最大出撃数",
        "meta_victory": "勝利条件",
        "meta_defeat": "敗北条件",
        "meta_diff": "難易度補正",
        "meta_bgm": "自軍 / 敵軍 BGM",
        "defeat_amelia": "アメリア撃破でゲームオーバー。中核4名（デュッセル・ナターシャ・ノール・クーガー）は負傷離脱、その他味方はロスト（永久戦死）。",
        "role_core": "中核5名",
        "role_original": "グラド新キャラ8名",
        "role_returning": "聖魔再登場13名",
        "defeat_game_over": "撃破でゲームオーバー",
        "defeat_core_retreater": "負傷離脱（分岐に影響）",
        "defeat_permadeath": "ロスト（戦死）",
        "shop_armory": "武器屋",
        "shop_vendor": "道具屋",
        "shop_secret": "秘密の武器屋",
        "gold_unit": "G",
        "footer_note": "本ページのデータは `examples/restoration-of-grado/` およびフレームワーク実データから自動生成されています。",
    },
}

AFFINITY_NAMES: dict[str, dict[str, str]] = {
    "UNIT_AFFIN_FIRE":    {"zh-Hans": "炎", "en": "Fire",    "ja": "炎"},
    "UNIT_AFFIN_THUNDER": {"zh-Hans": "雷", "en": "Thunder", "ja": "雷"},
    "UNIT_AFFIN_WIND":    {"zh-Hans": "风", "en": "Wind",    "ja": "風"},
    "UNIT_AFFIN_ICE":     {"zh-Hans": "冰", "en": "Ice",     "ja": "氷"},
    "UNIT_AFFIN_DARK":    {"zh-Hans": "暗", "en": "Dark",    "ja": "闇"},
    "UNIT_AFFIN_LIGHT":   {"zh-Hans": "光", "en": "Light",   "ja": "光"},
    "UNIT_AFFIN_ANIMA":   {"zh-Hans": "理", "en": "Anima",   "ja": "理"},
}

WPN_TYPE_NAMES: dict[str, dict[str, str]] = {
    "ITYPE_SWORD":   {"zh-Hans": "剑",   "en": "Sword",   "ja": "剣"},
    "ITYPE_LANCE":   {"zh-Hans": "枪",   "en": "Lance",   "ja": "槍"},
    "ITYPE_AXE":     {"zh-Hans": "斧",   "en": "Axe",     "ja": "斧"},
    "ITYPE_BOW":     {"zh-Hans": "弓",   "en": "Bow",     "ja": "弓"},
    "ITYPE_STAFF":   {"zh-Hans": "杖",   "en": "Staff",   "ja": "杖"},
    "ITYPE_ANIMA":   {"zh-Hans": "理",   "en": "Anima",   "ja": "理"},
    "ITYPE_LIGHT":   {"zh-Hans": "光",   "en": "Light",   "ja": "光"},
    "ITYPE_DARK":    {"zh-Hans": "暗",   "en": "Dark",    "ja": "闇"},
    "ITYPE_ITEM":    {"zh-Hans": "道具", "en": "Item",    "ja": "道具"},
    "ITYPE_MONSTER": {"zh-Hans": "魔物", "en": "Monster", "ja": "魔物"},
    "ITYPE_DANCE":   {"zh-Hans": "舞蹈", "en": "Dance",   "ja": "踊り"},
}

RELATION_NAMES: dict[str, dict[str, str]] = {
    "mentor":    {"zh-Hans": "师徒",     "en": "Mentor",    "ja": "師弟"},
    "comrades":  {"zh-Hans": "战友",     "en": "Comrades",  "ja": "戦友"},
    "friends":   {"zh-Hans": "挚友",     "en": "Friends",   "ja": "友人"},
    "family":    {"zh-Hans": "家人/主从", "en": "Family / Retainer", "ja": "家族・主従"},
    "ambiguous": {"zh-Hans": "暧昧情缘", "en": "Romantic-Open", "ja": "恋仲候補"},
}

EFFECTIVENESS_NAMES: dict[str, dict[str, str]] = {
    "ItemEffectiveness_Armor":              {"zh-Hans": "重甲特效",       "en": "Eff: Armor",           "ja": "重装特効"},
    "ItemEffectiveness_Horse":              {"zh-Hans": "骑兵特效",       "en": "Eff: Cavalry",         "ja": "騎馬特効"},
    "ItemEffectiveness_ArmorAndHorse":      {"zh-Hans": "重甲·骑兵特效",  "en": "Eff: Armor & Cavalry", "ja": "重装・騎馬特効"},
    "ItemEffectiveness_Flier":              {"zh-Hans": "飞行特效",       "en": "Eff: Fliers",          "ja": "飛行特効"},
    "ItemEffectiveness_FlierAndMonsters":   {"zh-Hans": "飞行·魔物特效",  "en": "Eff: Fliers & Monsters", "ja": "飛行・魔物特効"},
    "ItemEffectiveness_Dragons":            {"zh-Hans": "龙族特效",       "en": "Eff: Dragons",         "ja": "竜特効"},
    "ItemEffectiveness_Monsters":           {"zh-Hans": "魔物特效",       "en": "Eff: Monsters",        "ja": "魔物特効"},
    "ItemEffectiveness_Myrmidon":           {"zh-Hans": "剑士特效",       "en": "Eff: Swordfighters",   "ja": "剣士特効"},
}

TERRAIN_NAMES: dict[str, dict[str, str]] = {
    "TERRAIN_PLAINS":          {"zh-Hans": "平原",   "en": "Plains",        "ja": "平地"},
    "TERRAIN_ROAD":            {"zh-Hans": "道路",   "en": "Road",          "ja": "道"},
    "TERRAIN_FOREST":          {"zh-Hans": "森林",   "en": "Forest",        "ja": "森"},
    "TERRAIN_THICKET":         {"zh-Hans": "密林",   "en": "Thicket",       "ja": "深い森"},
    "TERRAIN_MOUNTAIN":        {"zh-Hans": "山地",   "en": "Mountain",      "ja": "山"},
    "TERRAIN_PEAK":            {"zh-Hans": "高山",   "en": "Peak",          "ja": "高山"},
    "TERRAIN_FORT":            {"zh-Hans": "砦",     "en": "Fort",          "ja": "砦"},
    "TERRAIN_GATE_CASTLE":     {"zh-Hans": "城门",   "en": "Gate",          "ja": "城門"},
    "TERRAIN_THRONE":          {"zh-Hans": "玉座",   "en": "Throne",        "ja": "玉座"},
    "TERRAIN_PILLAR":          {"zh-Hans": "柱",     "en": "Pillar",        "ja": "柱"},
    "TERRAIN_FLOOR_REGULAR":   {"zh-Hans": "地板",   "en": "Floor",         "ja": "床"},
    "TERRAIN_FLOOR_MAGIC":     {"zh-Hans": "魔法阵", "en": "Magic Seal",    "ja": "魔法床"},
    "TERRAIN_VILLAGE_REGULAR": {"zh-Hans": "村庄",   "en": "Village",       "ja": "村"},
    "TERRAIN_HOUSE":           {"zh-Hans": "民家",   "en": "House",         "ja": "民家"},
    "TERRAIN_ARMORY":          {"zh-Hans": "武器店", "en": "Armory",        "ja": "武器屋"},
    "TERRAIN_VENDOR":          {"zh-Hans": "道具店", "en": "Vendor",        "ja": "道具屋"},
    "TERRAIN_ARENA_REGULAR":   {"zh-Hans": "斗技场", "en": "Arena",         "ja": "闘技場"},
    "TERRAIN_SAND":            {"zh-Hans": "沙地",   "en": "Sand",          "ja": "砂地"},
    "TERRAIN_DESERT":          {"zh-Hans": "沙漠",   "en": "Desert",        "ja": "砂漠"},
    "TERRAIN_RIVER":           {"zh-Hans": "河川",   "en": "River",         "ja": "川"},
    "TERRAIN_SEA":             {"zh-Hans": "海",     "en": "Sea",           "ja": "海"},
    "TERRAIN_LAKE":            {"zh-Hans": "湖",     "en": "Lake",          "ja": "湖"},
    "TERRAIN_BRIDGE_REGULAR":  {"zh-Hans": "桥梁",   "en": "Bridge",        "ja": "橋"},
    "TERRAIN_RUINS_REGULAR":   {"zh-Hans": "废墟",   "en": "Ruins",         "ja": "廃墟"},
    "TERRAIN_STAIRS":          {"zh-Hans": "楼梯",   "en": "Stairs",        "ja": "階段"},
    "TERRAIN_CHEST_FULL":      {"zh-Hans": "宝箱",   "en": "Chest",         "ja": "宝箱"},
    "TERRAIN_WALL_REGULAR":    {"zh-Hans": "墙壁",   "en": "Wall",          "ja": "壁"},
    "TERRAIN_CLIFF":           {"zh-Hans": "悬崖",   "en": "Cliff",         "ja": "崖"},
    "TERRAIN_CUSTOM_0":        {"zh-Hans": "书架",   "en": "Bookshelf",     "ja": "本棚"},
    "TERRAIN_CUSTOM_1":        {"zh-Hans": "书桌",   "en": "Study Desk",    "ja": "書机"},
}

PORTAL_INFO_CARD: dict[str, list[tuple[str, str]]] = {
    "zh-Hans": [
        ("作品名称", "《火焰之纹章：古拉德复兴录》（Fire Emblem: Restoration of Grado）"),
        ("平台 / 架构", "Game Boy Advance（基于 `fireemblem8-expansion` 现代 `arm-none-eabi` GCC/AAPCS 框架）"),
        ("支持语言", "**简体中文（zh-Hans）**、**English（en）**、**日本語（ja）**（单 32 MiB ROM 内置三语实时切换）"),
        ("章节规模", "全 **22 章**（序章 + 第1～18章 + 第5章外传 + 第18章外传 + 终章）"),
        ("可操作角色", "全 **26 名**（核心5将 + 古拉德原创8人 + 圣魔回归13人），共 **44 组支援 / 132 段 C/B/A 对话**"),
        ("分支与结局", "**10 项重大政治/战略抉择**、2 名人类反派多结局判定、**4 大国家平行结局** + 全员个人/双人结局"),
        ("ROM 容量 / 存档", "32 MiB（`GRADO RESTOR`），独立存档世代 Epoch 256（与原版圣魔存档隔离）"),
        ("作品定位", "承接《圣魔之光石》战后半年的续篇故事：以年轻新兵**阿米莉娅**、老将**杜塞尔**与圣女**娜塔莎**等为核心，在废墟与饥荒中直面帝国遗骸、旧部叛乱、邻国博弈与“帝国之梦”的残响，重塑古拉德的未来。"),
    ],
    "en": [
        ("Title", "**Fire Emblem: Restoration of Grado** (Example Campaign Project)"),
        ("Platform / Engine", "Game Boy Advance (built on `fireemblem8-expansion` modern `arm-none-eabi` GCC/AAPCS framework)"),
        ("Supported Languages", "**English (`en`)**, **Japanese (`ja`)**, and **Simplified Chinese (`zh-Hans`)** in a single 32 MiB trilingual ROM"),
        ("Campaign Length", "**22 Chapters** (Prologue + Ch.1–Ch.18 + Gaiden Ch.5x + Gaiden Ch.18x + Final Chapter)"),
        ("Playable Roster", "**26 Playable Units** (Core 5 + Original 8 + Returning 13), **44 Support Pairs / 132 C–B–A Conversations**"),
        ("Branching & Endings", "**10 Major Strategic Choices**, multi-outcome antagonist fates, **4 Parallel National Endings** + Solo/Paired Epilogues"),
        ("ROM Size / Save", "32 MiB (`GRADO RESTOR`), dedicated Save Compatibility Epoch 256"),
        ("Premise", "Set six months after *The Sacred Stones*, follow **Amelia**, **Duessel**, **Natasha**, **Knoll**, and **Cormag** as they rebuild a shattered Grado amid famine, rogue generals, diplomatic pressure from Renais and Rausten, and lingering echoes of the Demon King's war."),
    ],
    "ja": [
        ("作品名", "『ファイアーエムブレム グラド復興記』（Fire Emblem: Restoration of Grado）"),
        ("対応機種・基盤", "ゲームボーイアドバンス（`fireemblem8-expansion` モダン `arm-none-eabi` GCC/AAPCS フレームワーク製）"),
        ("対応言語", "**日本語（ja）**・**英語（en）**・**簡体字中国語（zh-Hans）**（32 MiB ROM 1本に3言語収録・切替対応）"),
        ("収録章数", "全 **22 章**（序章＋第1～18章＋第5章外伝＋第18章外伝＋終章）"),
        ("味方ユニット", "全 **26 名**（中核5名＋オリジナル8名＋聖魔再登場13名）、全 **44 組・132 本の C/B/A 支援会話**"),
        ("分岐・エンディング", "**10 の重大政策選択**・敵将の生死/捕縛分岐・**4 種の国家エンディング**＋全キャラ個人/ペア後日談"),
        ("ROM容量・セーブ", "32 MiB（`GRADO RESTOR`）、専用セーブ互換エポック 256"),
        ("あらすじ", "『聖魔の光石』戦役から半年後。崩壊したグラド帝国を舞台に、若き兵士**アメリア**、老将**デュッセル**、シスター**ナターシャ**らが、残党の蜂起・飢饉・隣国との外交・そして『帝国の夢』の残響に向き合いながら新たな国の形を模索する長編キャンペーン。"),
    ],
}

RECRUIT_HOW: dict[str, dict[str, str]] = {
    "AMELIA": {
        "zh-Hans": "序章初期自动加入（主角，兼任运输队与制压者）",
        "en": "Joins automatically at Prologue opening (Lord, Convoy carrier, Seizer)",
        "ja": "序章開始時に自動加入（主人公・輸送隊兼任・制圧可能）",
    },
    "DUESSEL": {
        "zh-Hans": "序章初期自动加入（第2章亦可制压）",
        "en": "Joins automatically at Prologue opening (can also Seize in Ch.2 if active)",
        "ja": "序章開始時に自動加入（第2章は生存中なら制圧も可能）",
    },
    "NATASHA": {
        "zh-Hans": "序章初期自动加入",
        "en": "Joins automatically at Prologue opening",
        "ja": "序章開始時に自動加入",
    },
    "REVA": {
        "zh-Hans": "第1章由**阿米莉娅**访问右下村庄 `(11, 7)` 加入；若第1章未收，则第2章开场自动补入",
        "en": "Have **Amelia** visit the southeast village `(11, 7)` in Ch.1 (fallback auto-join at Ch.2 start if missed)",
        "ja": "第1章で**アメリア**が南東の村 `(11, 7)` を訪問して加入（取り逃した場合は第2章開始時に自動加入）",
    },
    "ODO": {
        "zh-Hans": "第2章由**阿米莉娅**或**杜塞尔**对话加入（友军 NPC）",
        "en": "Talk with **Amelia** or **Duessel** in Ch.2 (starts as Green NPC)",
        "ja": "第2章で**アメリア**または**デュッセル**で会話して加入（友軍NPC）",
    },
    "PERRIN": {
        "zh-Hans": "第2章由**阿米莉娅**或**杜塞尔**对话加入（友军 NPC）",
        "en": "Talk with **Amelia** or **Duessel** in Ch.2 (starts as Green NPC)",
        "ja": "第2章で**アメリア**または**デュッセル**で会話して加入（友軍NPC）",
    },
    "KNOLL": {
        "zh-Hans": "第2章过关后自动加入",
        "en": "Joins automatically upon clearing Ch.2",
        "ja": "第2章クリア後に自動加入",
    },
    "CORMAG": {
        "zh-Hans": "第3章开场自动加入",
        "en": "Joins automatically at Ch.3 opening",
        "ja": "第3章開始時に自動加入",
    },
    "REIN": {
        "zh-Hans": "第4章由**任意我方单位**对话加入（友军 NPC）",
        "en": "Talk with **any player unit** in Ch.4 (starts as Green NPC)",
        "ja": "第4章で**任意の味方ユニット**で会話して加入（友軍NPC）",
    },
    "VERA": {
        "zh-Hans": "第5章由**任意我方单位**对话加入；若以友军存活至过关亦会自动加入",
        "en": "Talk with **any player unit** in Ch.5 (or survives as Green NPC to auto-join at clear)",
        "ja": "第5章で**任意の味方ユニット**で会話して加入（友軍のまま生存クリアでも自動加入）",
    },
    "FRANZ": {
        "zh-Hans": "第6章开场随鲁内斯使节团自动加入",
        "en": "Joins automatically at Ch.6 opening with the Renais envoys",
        "ja": "第6章開始時にルネス使節団として自動加入",
    },
    "VANESSA": {
        "zh-Hans": "第6章开场随鲁内斯使节团自动加入",
        "en": "Joins automatically at Ch.6 opening with the Renais envoys",
        "ja": "第6章開始時にルネス使節団として自動加入",
    },
    "NEIMI": {
        "zh-Hans": "第6章开场随鲁内斯使节团自动加入",
        "en": "Joins automatically at Ch.6 opening with the Renais envoys",
        "ja": "第6章開始時にルネス使節団として自動加入",
    },
    "COLM": {
        "zh-Hans": "第6章开场随鲁内斯使节团自动加入",
        "en": "Joins automatically at Ch.6 opening with the Renais envoys",
        "ja": "第6章開始時にルネス使節団として自動加入",
    },
    "FALK": {
        "zh-Hans": "第7章必须由**科玛古**对话加入（友军 NPC；阿米莉娅对话会被拒绝，不影响之后由科玛古招募）",
        "en": "Talk with **Cormag** ONLY in Ch.7 (starts as Green NPC; Amelia's talk is rejected without locking out Cormag)",
        "ja": "第7章で**クーガーのみ**で会話して加入（友軍NPC。アメリアの会話は断られるが、後からクーガーで加入可能）",
    },
    "HALRIC": {
        "zh-Hans": "第8章由**任意我方单位**对话加入（友军 NPC）",
        "en": "Talk with **any player unit** in Ch.8 (starts as Green NPC)",
        "ja": "第8章で**任意の味方ユニット**で会話して加入（友軍NPC）",
    },
    "GERIK": {
        "zh-Hans": "第8章开场随佣兵团自动加入",
        "en": "Joins automatically at Ch.8 opening with Gerik's Mercenaries",
        "ja": "第8章開始時にジスト傭兵団として自動加入",
    },
    "MARISA": {
        "zh-Hans": "第8章开场随佣兵团自动加入（剑等级自动提升至 C）",
        "en": "Joins automatically at Ch.8 opening (Sword rank raised to C for Killing Edge)",
        "ja": "第8章開始時に自動加入（剣レベルC補正あり・キルソード装備可）",
    },
    "TETHYS": {
        "zh-Hans": "第8章开场随佣兵团自动加入（舞者）",
        "en": "Joins automatically at Ch.8 opening (Dancer)",
        "ja": "第8章開始時に自動加入（踊り子）",
    },
    "ELNA": {
        "zh-Hans": "第9章由**任意我方单位**对话加入（友军 NPC）",
        "en": "Talk with **any player unit** in Ch.9 (starts as Green NPC)",
        "ja": "第9章で**任意の味方ユニット**で会話して加入（友軍NPC）",
    },
    "ARTUR": {
        "zh-Hans": "第9章由**任意我方单位**对话加入（友军 NPC）",
        "en": "Talk with **any player unit** in Ch.9 (starts as Green NPC)",
        "ja": "第9章で**任意の味方ユニット**で会話して加入（友軍NPC）",
    },
    "SALEH": {
        "zh-Hans": "第12章开场与尤恩一同自动加入",
        "en": "Joins automatically at Ch.12 opening alongside Ewan",
        "ja": "第12章開始時にユアンと共に自動加入",
    },
    "EWAN": {
        "zh-Hans": "第12章开场以二阶见习魔道士（Lv5）身份与塞勒夫一同自动加入",
        "en": "Joins automatically at Ch.12 opening as Lv.5 Pupil (Tier 1) alongside Saleh",
        "ja": "第12章開始時に魔道士見習い（Lv5）としてサレフと共に自動加入",
    },
    "TANA": {
        "zh-Hans": "第13章开场以隼骑士（Lv3，枪等级 A）自动加入",
        "en": "Joins automatically at Ch.13 opening as Lv.3 Falcon Knight (Lance rank A)",
        "ja": "第13章開始時にファルコンナイト（Lv3・槍A）として自動加入",
    },
    "LARACHEL": {
        "zh-Hans": "第15章开场以女武神（Lv3，杖/光等级 C）自动加入",
        "en": "Joins automatically at Ch.15 opening as Lv.3 Valkyrie (Staff & Light rank C)",
        "ja": "第15章開始時にヴァルキュリア（Lv3・杖/光C）として自動加入",
    },
    "DOZLA": {
        "zh-Hans": "第15章开场以狂战士（Lv5）随拉切尔自动加入",
        "en": "Joins automatically at Ch.15 opening as Lv.5 Berserker alongside L'Arachel",
        "ja": "第15章開始時にバーサーカー（Lv5）としてラーチェルと共に自動加入",
    },
}

CHOICES_MATRIX: list[dict[str, Any]] = [
    {
        "chapter": "CH02",
        "state": "STATE-LEGITIMACY",
        "title": {"zh-Hans": "第2章：过渡政权合法性抉择", "en": "Ch.2: Interim Legitimacy Mandate", "ja": "第2章：暫定政権の正統性選択"},
        "options": [
            ("CHOICE-CH02-LEGITIMACY.CENTRAL.LABEL", {
                "zh-Hans": "动摇守军立即转为友军绿方；帝都武器店第2回合即开放；增援最轻（无第2波）。",
                "en": "Wavering garrison turns Green immediately; Capital Armory opens Turn 2; lightest reinforcements (no Wave 2).",
                "ja": "動揺守備隊が即座に友軍化。武器屋が2T目から開放され、増援も最軽量（第2波なし）。",
            }),
            ("CHOICE-CH02-LEGITIMACY.COUNCIL.LABEL", {
                "zh-Hans": "默认折中路线：武器店第4回合开放，标准增援配置。",
                "en": "Default balanced path: Capital Armory opens Turn 4; standard reinforcement waves.",
                "ja": "標準の折衷ルート。武器屋は4T目開放、標準増援。",
            }),
            ("CHOICE-CH02-LEGITIMACY.LOCAL.LABEL", {
                "zh-Hans": "武器店延后至第5回合开放；第3章额外增加1名强硬派飞龙敌兵。",
                "en": "Capital Armory delayed to Turn 5; spawns an extra holdout wyvern in Ch.3.",
                "ja": "武器屋開放が5T目に遅延し、第3章に強硬派のドラゴンナイトが1体追加。",
            }),
        ],
    },
    {
        "chapter": "CH06",
        "state": "STATE-RENAIS",
        "title": {"zh-Hans": "第6章：对鲁内斯援军协定", "en": "Ch.6: Renais Relief Accord", "ja": "第6章：ルネス救援協定"},
        "options": [
            ("CHOICE-CH06-RENAIS-FULL-LABEL", {
                "zh-Hans": "立即获得 **+2,000G** 援助金，且第11章战前整备后额外发放 **+1,000G** 补贴；影响国家结局外交段。",
                "en": "Immediate **+2,000G** grant plus **+1,000G** post-prep subsidy in Ch.11; shapes diplomatic epilogue overlay.",
                "ja": "即時 **+2,000G** 獲得、さらに第11章進撃準備後に **+1,000G** 補助支給。国家EDの外交節に反映。",
            }),
            ("CHOICE-CH06-RENAIS-LIMITED-LABEL", {
                "zh-Hans": "立即获得 **+1,000G** 援助金（无第11章追加补贴），保留对等主权立场。",
                "en": "Immediate **+1,000G** grant (no Ch.11 subsidy) while preserving equal-sovereignty terms.",
                "ja": "即時 **+1,000G** 獲得（第11章補助なし）。対等な主権立場を維持。",
            }),
            ("CHOICE-CH06-RENAIS-DECLINE-LABEL", {
                "zh-Hans": "不领取鲁内斯资金（0G），体现独立重建路线（第6章加入的4名使节仍留队参战）。",
                "en": "0G gold grant for strict self-reliance (the 4 Renais allies recruited at opening remain in your army).",
                "ja": "資金援助なし（0G）で単独再建を選択（開幕加入の4名は引き続き自軍に同行）。",
            }),
        ],
    },
    {
        "chapter": "CH08",
        "state": "STATE-SALTROAD",
        "title": {"zh-Hans": "第8章：盐路税关自治抉择", "en": "Ch.8: Salt Road Customs Settlement", "ja": "第8章：塩の道・税関の処遇"},
        "options": [
            ("CHOICE-CH08-SALTROAD-SUPPRESS-LABEL", {
                "zh-Hans": "中央强力接管盐路，影响哈里克个人结局分支与第14章治安压力。",
                "en": "Centralized takeover of Salt Road; unlocks Halric's suppress solo ending variant and adds Ch.14 hostility.",
                "ja": "中央直轄で塩の道を統制。ハルリクの個人ED差分および第14章の敵増派に影響。",
            }),
            ("CHOICE-CH08-SALTROAD-CONCEDE-LABEL", {
                "zh-Hans": "减税与商民共治的折中方案，局势平稳过渡。",
                "en": "Balanced tax-reduction charter shared between crown and merchants.",
                "ja": "減税と共同規約による折衷案。安定した移行をもたらす。",
            }),
            ("CHOICE-CH08-SALTROAD-AUTONOMY-LABEL", {
                "zh-Hans": "承认地方公会自治；解锁莱因个人结局、莱因×蕾娃（SUP-033）及塔娜×莱因（SUP-046）双人结局差分。",
                "en": "Grants regional guild autonomy; unlocks Rein solo, Rein×Reva (SUP-033), and Tana×Rein (SUP-046) ending variants.",
                "ja": "地域ギルド自治を容認。ライン個人ED、ライン×レーヴァ（SUP-033）、ターナ×ライン（SUP-046）の差分を解放。",
            }),
        ],
    },
    {
        "chapter": "CH10",
        "state": "STATE-TRUTH",
        "title": {"zh-Hans": "第10章：战犯审判档案公开度", "en": "Ch.10: War-Crimes Archive Disclosure", "ja": "第10章：戦争責任記録の公開範囲"},
        "options": [
            ("CHOICE-CH10-TRUTH.FULL.LABEL", {
                "zh-Hans": "需至少存活1名证人！全面公开真相，解锁薇拉个人结局差分，终章不触发证人怨影。",
                "en": "Requires ≥1 surviving witness. Unlocks Vera's Truth ending variant; avoids Ch.Final Witness wave.",
                "ja": "証人1名以上の生存が必須。ヴェラの個人ED差分を解放し、終章の証人増援を回避。",
            }),
            ("CHOICE-CH10-TRUTH.LIMITED.LABEL", {
                "zh-Hans": "有限度公开核心事实，平衡社会震荡与历史责任。",
                "en": "Partial disclosure balancing stability and accountability.",
                "ja": "核心部分のみ限定公開し、社会動揺を抑える折衷案。",
            }),
            ("CHOICE-CH10-TRUTH.SEALED.LABEL", {
                "zh-Hans": "封存档案（证人全灭时强制触发）：**终章额外刷出敌方蛇发女妖（暗影射）增援波！**",
                "en": "Seals records (forced if all witnesses die): **spawns an extra Shadowshot Gorgon wave in Ch.Final!**",
                "ja": "記録を封印（証人全滅時は強制）。**終章にシャドウショット持ちゴーゴンが増援出現！**",
            }),
        ],
    },
    {
        "chapter": "CH11",
        "state": "STATE-RATION",
        "title": {"zh-Hans": "第11章：寒冬粮荒配给方案", "en": "Ch.11: Winter Famine Rationing", "ja": "第11章：飢饉の冬・食糧配給方針"},
        "options": [
            ("CHOICE-CH11-RATION.CAPITAL.LABEL", {
                "zh-Hans": "优先保障帝都：**终章额外刷出敌方银枪死灵骑士（遗弃之影）增援波！**",
                "en": "Prioritizes the capital: **spawns an extra Silver Lance Wight wave in Ch.Final!**",
                "ja": "帝都優先配給。**終章に銀の槍持ちワイト（見捨てられた影）が増援出現！**",
            }),
            ("CHOICE-CH11-RATION.FRONTIER.LABEL", {
                "zh-Hans": "优先救济边疆灾区，改善第13章难民生存状况并影响结局民生段。",
                "en": "Prioritizes frontier famine relief; improves Ch.13 refugee resilience and epilogue welfare.",
                "ja": "辺境災区を優先救済。第13章の難民保護や国家EDの民生記述に好影響。",
            }),
            ("CHOICE-CH11-RATION.EVEN.LABEL", {
                "zh-Hans": "全境平均配给，避免极端反弹且终章无额外惩罚波。",
                "en": "Even distribution across all provinces with no Ch.Final penalty wave.",
                "ja": "全土均等配給。極端な反発や終章の追加増援を回避。",
            }),
        ],
    },
    {
        "chapter": "CH13",
        "state": "STATE-WYVERN",
        "title": {"zh-Hans": "第13章：飞龙骑士团改制去向", "en": "Ch.13: Future of the Wyvern Corps", "ja": "第13章：飛竜騎士団の再編方針"},
        "options": [
            ("CHOICE-CH13-WYVERN-SHIELD-LABEL", {
                "zh-Hans": "改组为救灾防卫队“人民之盾”；第16章开场额外支援 +500G，解锁法尔克个人及科玛古×法尔克双人结局差分。",
                "en": "Reforms into rescue-defense corps; grants +500G in Ch.16 and unlocks Falk & Cormag×Falk (SUP-017) ending variants.",
                "ja": "災害救援・防衛組織へ改編。第16章で+500G支援、ファルク個人＆クーガー×ファルク（SUP-017）ED差分を解放。",
            }),
            ("CHOICE-CH13-WYVERN-ARMY-LABEL", {
                "zh-Hans": "保留为国家正规常备军。",
                "en": "Retains the corps as a formal standing national military wing.",
                "ja": "国家の正規常備軍として再編維持する。",
            }),
            ("CHOICE-CH13-WYVERN-DISBAND-LABEL", {
                "zh-Hans": "大幅裁编仅留最小编制（若科玛古已负伤隐退则降级锁定）；解锁法尔克裁军差分结局。",
                "en": "Minimizes/disbands the corps (degraded default if Cormag retired); unlocks Falk's disband solo ending.",
                "ja": "最小限まで縮小（クーガー離脱時は縮退）。ファルクの縮小版個人ED差分を解放。",
            }),
        ],
    },
    {
        "chapter": "CH14",
        "state": "STATE-VILLAGE",
        "title": {"zh-Hans": "第14章：阿米莉娅故乡（希鲁巴村）治理权", "en": "Ch.14: Governance of Silva Village", "ja": "第14章：アメリアの故郷（シルバ村）統治"},
        "options": [
            ("CHOICE-CH14-VILLAGE-SELF-LABEL", {
                "zh-Hans": "赋予村民自治权；解锁蕾娃自治差分与阿米莉娅×蕾娃（SUP-010）双人结局差分。",
                "en": "Grants village self-rule; unlocks Reva solo & Amelia×Reva (SUP-010) paired ending variants.",
                "ja": "村の自治を承認。レーヴァ個人EDおよびアメリア×レーヴァ（SUP-010）ペアED差分を解放。",
            }),
            ("CHOICE-CH14-VILLAGE-GARRISON-LABEL", {
                "zh-Hans": "派遣正规军直接驻守；解锁蕾娃驻军差分结局。",
                "en": "Establishes a direct regular garrison; unlocks Reva's garrison solo ending variant.",
                "ja": "正規軍の直接駐屯を選択。レーヴァの駐屯版個人ED差分を解放。",
            }),
            ("CHOICE-CH14-VILLAGE-MEDIATE-LABEL", {
                "zh-Hans": "订立村政与中央共同调停协约。",
                "en": "Establishes a mediated charter balancing local elders and central oversight.",
                "ja": "村と中央による調停協約を締結。",
            }),
        ],
    },
    {
        "chapter": "CH15",
        "state": "STATE-RAUSTEN-MED",
        "title": {"zh-Hans": "第15章（双重抉择之一）：罗斯顿医疗援助条件", "en": "Ch.15 (Dual Choice 1): Rausten Medical Aid", "ja": "第15章（二重選択1）：ロストン医療協力"},
        "options": [
            ("CHOICE-CH15-MED-FULL-LABEL", {
                "zh-Hans": "获得 **+1,500G** 援助金；商店保持开放；终章派驻友军司祭（治愈之杖+复原之杖）；解锁阿斯雷×拉切尔（SUP-038）差分。",
                "en": "**+1,500G** aid, Vendor stays open, allied Physic/Restore Bishop joins Ch.Final; unlocks Artur×L'Arachel (SUP-038) variant.",
                "ja": "**+1,500G** 獲得、道具屋維持、終章に友軍司祭（リブロー/レスト）参戦。アスレイ×ラーチェル（SUP-038）差分解放。",
            }),
            ("CHOICE-CH15-MED-LIMITED-LABEL", {
                "zh-Hans": "不领额外援助金，但保持商店开放与终章医疗支援，兼顾内政自主权。",
                "en": "No extra gold, but keeps the Ch.15 Vendor open and retains the Ch.Final allied Medical Bishop.",
                "ja": "追加資金なしだが道具屋と終章友軍司祭を維持し、内政自主性を確保。",
            }),
            ("CHOICE-CH15-MED-REFUSE-LABEL", {
                "zh-Hans": "**立即关闭第15章道具店，且取消终章友军医疗司祭！** 解锁克诺鲁×拉切尔（SUP-016）拒绝差分。",
                "en": "**Closes the Ch.15 Vendor immediately and cancels the Ch.Final Medical Bishop!** Unlocks Knoll×L'Arachel (SUP-016) variant.",
                "ja": "**第15章の道具屋が即閉鎖され、終章の友軍司祭も不参加に！** ノール×ラーチェル（SUP-016）差分を解放。",
            }),
        ],
    },
    {
        "chapter": "CH15",
        "state": "STATE-RAUSTEN-DATA",
        "title": {"zh-Hans": "第15章（双重抉择之二）：暗魔石研究资料归属", "en": "Ch.15 (Dual Choice 2): Dark Stone Research Custody", "ja": "第15章（二重選択2）：闇魔石研究資料の帰属"},
        "options": [
            ("CHOICE-CH15-DATA-SURRENDER-LABEL", {
                "zh-Hans": "全数移交罗斯顿圣教国封存，避免第16章与终章的资料反噬敌兵。",
                "en": "Surrenders research to Rausten; prevents extra dark-monster nodes in Ch.16 and Ch.Final.",
                "ja": "ロストン聖教国へ全資料を譲渡。第16章および終章の追加魔物出現を回避。",
            }),
            ("CHOICE-CH15-DATA-JOINT-LABEL", {
                "zh-Hans": "古拉德与罗斯顿共同监管（若克诺鲁未隐退可自由选择），安全稳健。",
                "en": "Joint Grado–Rausten custody with no Ch.16/Ch.Final penalty spawns.",
                "ja": "グラドとロストンによる共同管理。追加魔物ペナルティなし。",
            }),
            ("CHOICE-CH15-DATA-RETAIN-LABEL", {
                "zh-Hans": "强硬留存古拉德：**第16章 `(22, 10)` 额外刷出暗影射蛇发女妖（Lv5），终章 `(14, 4)` 额外刷出红莲之眼魔眼怪（Lv15）！**",
                "en": "Retains data in Grado: **spawns an extra Lv.5 Shadowshot Gorgon at `(22, 10)` in Ch.16 AND a Lv.15 Crimson Eye Mogall at `(14, 4)` in Ch.Final!**",
                "ja": "グラドで独自保持。**第16章 `(22, 10)` にシャドウショット持ちゴーゴン（Lv5）、終章 `(14, 4)` にクリムゾンアイ持ちビグル（Lv15）が追加出現！**",
            }),
        ],
    },
    {
        "chapter": "CH18",
        "state": "STATE-DIRECTION",
        "title": {"zh-Hans": "第18章：新古拉德国家政体（决定 4 大平行国家结局！）", "en": "Ch.18: New Grado Constitutional Direction (Selects the 4 National Endings!)", "ja": "第18章：新グラド国家体制（4大国家エンディングを決定！）"},
        "options": [
            ("CHOICE-CH18-DIR-CENTRAL-LABEL", {
                "zh-Hans": "进入**【中央统一政体】**国家结局；解锁奥多与佩兰中央线个人结局差分。",
                "en": "Selects the **Central Republic** National Ending; unlocks Odo & Perrin Central solo variants.",
                "ja": "**【中央統一政体】**国家EDへ分岐。オド・ペランの中央版個人ED差分を解放。",
            }),
            ("CHOICE-CH18-DIR-AUTONOMY-LABEL", {
                "zh-Hans": "进入**【地方自治联合】**国家结局；解锁佩兰自治线个人结局差分。",
                "en": "Selects the **Federated Autonomy** National Ending; unlocks Perrin Autonomy solo variant.",
                "ja": "**【地方自治連合】**国家EDへ分岐。ペランの自治版個人ED差分を解放。",
            }),
            ("CHOICE-CH18-DIR-FOREIGN-LABEL", {
                "zh-Hans": "进入**【周边协约政体】**国家结局；解锁娜塔莎与科玛古×塔娜（SUP-019）协约线差分。",
                "en": "Selects the **Treaty Protectorate** National Ending; unlocks Natasha & Cormag×Tana (SUP-019) Foreign variants.",
                "ja": "**【周辺同盟協約】**国家EDへ分岐。ナターシャ個人およびクーガー×ターナ（SUP-019）ED差分を解放。",
            }),
            ("CHOICE-CH18-DIR-RECKONING-LABEL", {
                "zh-Hans": "进入**【真相清算政体】**国家结局；解锁奥多清算线个人结局差分。",
                "en": "Selects the **Civic Reckoning** National Ending; unlocks Odo Reckoning solo variant.",
                "ja": "**【真相清算政体】**国家EDへ分岐。オドの清算版個人ED差分を解放。",
            }),
        ],
    },
]

MECHANICS_SECTIONS: dict[str, str] = {
    "zh-Hans": """## 1. 战斗核心计算公式

《古拉德复兴录》沿用并完整保留了 GBA《火焰之纹章：圣魔之光石》引擎的底层战斗公式，所有武器、职业与地形数值均实时生效：

| 计算项目 | 计算公式 | 备注 |
| --- | --- | --- |
| **攻击速度（AS）** | `速度 - max(0, 武器重量 - 体格)` | 攻速 ≥ 敌方攻速 + 4 时触发**追击（二连击）** |
| **物理攻击力（Atk）** | `力 + 武器威力 × 特效倍率 + 武器相克修正 + 支援攻击加成` | 特效倍率：圣魔引擎为 **×3**（武器威力 ×3） |
| **魔法攻击力（Atk）** | `魔力 + 魔法威力 × 特效倍率 + 魔法相克修正 + 支援攻击加成` | 魔力与力共用角色 `pow` 栏位 |
| **最终伤害（Dmg）** | `max(0, 攻击力 - (敌守备或魔防 + 地形防御 + 支援防御加成))` | 必杀触发时最终伤害 **×3** |
| **命中率（Hit）** | `武器命中 + 技 × 2 + 运 ÷ 2 + 相克命中修正 + 支援命中加成 + S级熟练(+5)` | GBA 采用 **2RN 真实命中**（取两次 0–99 随机数的平均值） |
| **回避率（Avo）** | `攻速 × 2 + 运 + 地形回避 + 支援回避加成` | 实际命中 = `clamp(攻方命中 - 守方回避, 0, 100)` |
| **必杀率（Crit）** | `武器必杀 + 技 ÷ 2 + 职业必杀加成 + 支援必杀加成 + S级熟练(+5)` | 剑圣 / 狂战士自带 **+15% 必杀** |
| **必杀回避（Dodge）** | `运 + 支援必杀回避加成` | 实际必杀 = `max(0, 攻方必杀 - 守方必杀回避)` |
| **杖类治疗量** | `杖基础回复量 + 魔力` | 回复之杖（Heal）基础 10、治疗之杖（Mend）基础 20、治愈之杖（Physic）基础 10 |
| **杖类最大射程** | 远疗 / 异常杖：`max(5, 魔力 ÷ 2)` 格 | 魔力越高，远疗与状态杖射程越远 |
| **救出值（Aid）** | 步兵：`体格 - 1`；男性骑兵/飞行：`25 - 体格`；女性骑兵/飞行：`20 - 体格` | 当我方 `Aid ≥ 目标体格` 时可救出；救出状态下**技与速减半** |

## 2. 职业专属特技与行动机制

| 职业 | 特技 / 机制 | 触发条件与效果 |
| --- | --- | --- |
| **剑圣 / 狂战士** | 必杀强化 | 常驻必杀率 **+15%** |
| **狙击手** | 必中（Sure Shot） | 以 `等级%` 概率发动，跳过命中判定必定命中（普通伤害，弩车不触发） |
| **龙骑统帅（Wyvern Knight）** | 贯通（Pierce） | 以 `等级%` 概率发动，无视敌方防御（仅限近战或投枪，弓/魔法除外） |
| **将军（General）** | 大盾（Great Shield） | 以 `敌方等级%` 概率发动，将本次受到的伤害完全无效化（0 伤害） |
| **暗杀者（Assassin）** | 瞬杀（Silencer） | 发动必杀时以 **50%** 概率直接秒杀非 Boss 敌人（对最终 Boss 无效） |
| **司祭（Bishop）** | 魔物克星（Slayer） | 装备光魔法攻击所有魔物单位时武器威力 **×3** |
| **召唤师（Summoner）** | 召唤（Summon） | 召唤 1 名 1 HP 斧系幻灵（Phantom）吸引火力或探路 |
| **盗贼 / 游侠（Rogue）** | 偷窃 / 开锁 | 盗贼与游侠可偷取速度更低敌人的非武器道具；游侠开箱/开门**无需钥匙** |
| **舞者（Dancer）** | 舞蹈（Dance） | 让相邻1名已行动的我方单位立刻再行动一次 |
| **骑兵 / 飞行单位** | 再移动（Canto） | 执行非攻击操作（救出、交易、访问、开箱、购物等）后可消耗剩余移动力继续移动 |

## 3. 《古拉德复兴录》专属系统规则

1. **阿米莉娅的主角职权**：
   - **运输队（Supply）**：自**第2章**起解锁（含第5章），阿米莉娅本人及与她相邻的我方单位均可存取运输队（序章、第1章暂未开放）。
   - **制压（Seize）**：所有制压关均由阿米莉娅执行制压；**第2章**在杜塞尔未隐退时，杜塞尔也可以制压议事厅裁决台。
   - **败北判定**：只有阿米莉娅阵亡会立即触发 Game Over（第11章粮车全灭、第15章罗斯顿使节阵亡亦会败北）。
2. **核心4将负伤隐退 vs 其余全员永久阵亡**：
   - **杜塞尔、娜塔莎、克诺鲁、科玛古** 4人在战斗中 HP 归零时不会死亡，而是触发**负伤隐退**（无法继续出击，并记录永久隐退状态 `STATE-RETREAT-*`，直接影响后续剧情、抉择可用项与个人隐退结局卡片）。
   - 其余 **21 名非核心同伴**（包括原版可隐退的拉切尔，以及占用原版海因斯栏位的莱因）在战斗中阵亡均为**永久阵亡（Permadeath）**，并在通关结局中显示专属悼词！
3. **三档难度动态平衡**：
   - **简单（Easy）**：敌方等级降低 `2～3` 级（固定数值的 Boss 亦同步下调 HP/力/技/速/守/魔防，防止原版引擎反向强化），早期章节减少敌兵与增援波次。
   - **普通（Normal）**：标准平衡配置，无需刷级即可流畅通关全 22 章。
   - **困难（Hard）**：敌方等级提升 `+2～+3` 级，增加额外敌兵与高强度增援波次；终章 Boss「帝国之梦」三档属性分别为：简单 `HP66/力22/速16/双防20`、普通 `HP72/力24/速18/双防22`、困难 `HP78/力26/速20/双防24`。
4. **独立存档世代（Epoch 256）**：
   - 本作使用扩展框架的独立存档兼容世代 `Epoch 256`（仍兼容标准 32 KiB GBA SRAM 与中断存档），与原版 FE8（Epoch 2）存档自动隔离，内置存档一致性预检防止状态错乱。
""",
    "en": """## 1. Core Combat Formulas

*Restoration of Grado* runs on the full GBA *Fire Emblem: The Sacred Stones* combat engine with every weapon, class, affinity, and terrain table active:

| Stat / Formula | Equation | Notes |
| --- | --- | --- |
| **Attack Speed (AS)** | `Spd - max(0, Weapon Wt - Con)` | Doubles when `Attacker AS >= Defender AS + 4` |
| **Physical Attack** | `Str + (Weapon Mt × Eff) + WTA + Support Atk` | Effectiveness multiplier is **×3** weapon Might in FE8 |
| **Magical Attack** | `Mag + (Tome Mt × Eff) + Magic Triangle + Support Atk` | Magic shares the `pow` stat slot |
| **Damage** | `max(0, Attack - (Def or Res + Terrain Def + Support Def))` | Critical hits multiply final damage by **×3** |
| **Hit Rate** | `Weapon Hit + (Skl × 2) + (Lck ÷ 2) + Triangle + Support Hit + S-Rank(+5)` | Uses GBA **2RN True Hit** (average of two 0–99 rolls) |
| **Avoid** | `(AS × 2) + Lck + Terrain Avo + Support Avo` | Displayed Hit = `clamp(Hit - Avo, 0, 100)` |
| **Critical Rate** | `Weapon Crit + (Skl ÷ 2) + Class Bonus + Support Crit + S-Rank(+5)` | Swordmaster & Berserker gain **+15% Crit** |
| **Critical Avoid** | `Lck + Support Dodge` | Displayed Crit = `max(0, Crit - Dodge)` |
| **Staff Healing** | `Base Staff Heal + Mag` | Heal = `10 + Mag`, Mend = `20 + Mag`, Physic = `10 + Mag` |
| **Long-Range Staves** | `max(5, Mag ÷ 2)` tiles | Applies to Physic, Warp, Rescue, and Status Staves |
| **Rescue Aid** | Foot: `Con - 1`; Male Mounted/Flier: `25 - Con`; Female Mounted/Flier: `20 - Con` | Can rescue when `Aid >= Target Con`; halves Skl & Spd while rescuing |

## 2. Class Skills & Special Actions

| Class | Skill / Action | Trigger & Effect |
| --- | --- | --- |
| **Swordmaster / Berserker** | Crit Boost | Passive **+15% Critical** rate |
| **Sniper** | Sure Shot | `Level%` activation: bypasses the hit roll for a guaranteed hit (normal damage; excluded on ballistae) |
| **Wyvern Knight** | Pierce | `Level%` activation: ignores enemy Defense completely |
| **General** | Great Shield | `Enemy Level%` activation: negates all incoming damage (0 dmg) |
| **Assassin** | Silencer | **50%** chance on a critical hit to instantly KO non-boss foes |
| **Bishop** | Slayer | **×3** weapon Might when attacking any Monster unit |
| **Summoner** | Summon | Conjures a 1-HP axe-wielding Phantom unit to bait or scout |
| **Thief / Rogue** | Steal / Pick | Steal non-weapon items from slower foes; Rogues open chests/doors **without keys** |
| **Dancer** | Dance | Refreshes an adjacent ally who has already acted |
| **Mounted / Flying** | Canto | Spend remaining movement after non-combat commands (Rescue, Trade, Visit, Chest, Shop) |

## 3. Restoration of Grado Custom Rules

1. **Amelia's Lord Authority**:
   - **Convoy (Supply)**: Unlocks from **Ch.2 onward** (including Ch.5; unavailable in Prologue & Ch.1); Amelia and any unit adjacent to her can access the Supply convoy.
   - **Seize**: Amelia can seize every chapter throne/gate; in **Ch.2**, active **Duessel** can also seize the Assembly Hall dais.
   - **Game Over Conditions**: Amelia's defeat always triggers Game Over. Chapter-specific loss conditions also apply in **Ch.11** (all grain wagons destroyed before delivery) and **Ch.15** (Rausten Envoy defeated).
2. **Core-4 Retirement vs. Permadeath**:
   - **Duessel, Natasha, Knoll, and Cormag** retreat wounded (`STATE-RETREAT-*`) instead of dying, locking them out of future deployment while altering later dialogue, choice availability (e.g. Ch.13 Cormag, Ch.15 Natasha/Knoll), and ending cards.
   - All **21 other allies** (explicitly including **L'Arachel** and **Rein**) suffer **true permadeath** with custom epilogue epitaphs if lost!
3. **3-Tier Difficulty Scaling**:
   - **Easy**: Enemies receive a `-2` to `-3` level malus (with direct bounded stat reductions on fixed-stat bosses so non-autoleveled bosses never accidentally gain stats) and fewer early reinforcements.
   - **Normal**: Balanced no-grind progression across all 22 chapters.
   - **Hard**: Enemies gain `+2` to `+3` bonus levels plus heavier reinforcement waves. Final Boss *Dream of Empire* scales across modes: Easy `HP66/Pow22/Spd16/Def20/Res20`, Normal `HP72/Pow24/Spd18/Def22/Res22`, Hard `HP78/Pow26/Spd20/Def24/Res24`.
4. **Save Compatibility Epoch 256**:
   - Uses dedicated Save Compatibility Epoch `256` within the standard 32 KiB GBA SRAM envelope (isolated from vanilla FE8 Epoch `2`) with built-in preflight state validation on normal and Suspend loads.
""",
    "ja": """## 1. 戦闘計算式

『グラド復興記』は GBA『ファイアーエムブレム 聖魔の光石』エンジンの戦闘計算式をそのまま採用しており、全武器・クラス・支援・地形補正がそのまま適用されます。

| 項目 | 計算式 | 補足 |
| --- | --- | --- |
| **攻速（AS）** | `速さ - max(0, 武器の重さ - 体格)` | 相手より攻速が **+4 以上** で追撃（2回攻撃） |
| **攻撃力（物理）** | `力 + 武器威力 × 特効倍率 + 三すくみ補正 + 支援攻撃補正` | 聖魔エンジンの特効倍率は武器威力 **×3** |
| **攻撃力（魔法）** | `魔力 + 魔法威力 × 特効倍率 + 魔法三すくみ + 支援攻撃補正` | 力と魔力は共通ステータス枠 |
| **最終ダメージ** | `max(0, 攻撃力 - (敵守備または魔防 + 地形防御 + 支援防御補正))` | 必殺発動時はダメージ **×3** |
| **命中率** | `武器命中 + 技 × 2 + 幸運 ÷ 2 + 三すくみ命中 + 支援命中 + Sランク(+5)` | GBA版は **2RN方式**（0〜99乱数2回の平均） |
| **回避率** | `攻速 × 2 + 幸運 + 地形回避 + 支援回避補正` | 実効命中 = `clamp(攻撃側命中 - 防御側回避, 0, 100)` |
| **必殺率** | `武器必殺 + 技 ÷ 2 + クラス補正 + 支援必殺 + Sランク(+5)` | ソードマスター・バーサーカーは常時 **+15%** |
| **必殺回避** | `幸運 + 支援必殺回避` | 実効必殺 = `max(0, 必殺 - 必殺回避)` |
| **杖の回復量** | `杖の基礎回復量 + 魔力` | ライブ基礎10・リカバー基礎20・リブロー基礎10 |
| **遠距離杖の射程** | `max(5, 魔力 ÷ 2)` マス | リブロー・ワープ・レスキュー・状態異常杖に適用 |
| **救出値（体格）** | 歩兵:`体格-1` / 男性騎馬・飛行:`25-体格` / 女性騎馬・飛行:`20-体格` | `救出値 ≥ 対象体格` で救出可能。救出中は**技・速さ半減** |

## 2. クラススキル・特殊行動

| クラス | スキル・特性 | 発動条件と効果 |
| --- | --- | --- |
| **ソードマスター / バーサーカー** | 必殺補正 | 常時 必殺 **+15%** |
| **スナイパー** | 必的（Sure Shot） | `レベル%` で発動、命中判定をスキップして必ず命中（通常ダメージ・シューター対象外） |
| **ワイバーンナイト** | 貫通（Pierce） | `レベル%` で発動、相手の守備を無視してダメージ |
| **ジェネラル** | 大盾（Great Shield） | `敵レベル%` で発動、受けるダメージを完全に 0 に無効化 |
| **アサシン** | 瞬殺（Silencer） | 必殺発動時に **50%** でボス以外の敵を即死させる |
| **司祭（Bishop）** | 魔物特効（Slayer） | すべての魔物ユニットに対して武器威力 **×3** |
| **サマナー** | 召喚（Summon） | 斧装備のHP1亡霊戦士を1体召喚して囮や偵察に活用可能 |
| **盗賊 / ローグ** | 盗む・鍵開け | 速さが低い敵から非武器アイテムを盗める。ローグは**鍵なしで扉・宝箱を開錠** |
| **踊り子** | 踊る（Dance） | 隣接する行動済み味方1人を再行動させる |
| **騎馬 / 飛行系** | 再移動（Canto） | 攻撃以外の行動（救出・交換・訪問・宝箱・店など）後に残移動力で移動可能 |

## 3. 『グラド復興記』固有のシステム仕様

1. **アメリアの主人公権限**：
   - **輸送隊**：**第2章以降**（第5章を含む／序章・第1章は未開放）より利用可能。アメリア本人および隣接する味方から輸送隊へアクセスできます。
   - **制圧**：すべての制圧マップはアメリアが制圧可能。**第2章のみ**、デュッセルが現役（未離脱）であればデュッセルでも制圧可能。
   - **敗北条件**：アメリア撃破は常にゲームオーバー（加えて第11章の糧車全滅、第15章のロストン使節撃破も敗北）。
2. **中核4名の負傷離脱 vs その他21名の完全ロスト**：
   - **デュッセル・ナターシャ・ノール・クーガー** の4名は撃破されても戦死せず**負傷離脱（`STATE-RETREAT-*`）**となり、以後の出撃不可に加えて後半の会話・選択肢（第13章・第15章など）と専用離脱エンディングに反映されます。
   - その他 **21 名の味方**（原作では離脱扱いだったラーチェルやライン含む）は**完全ロスト（永久戦死）**となり、エンディングに専用追悼文が表示されます。
3. **3段階の難易度スケーリング**：
   - **イージー**：敵レベル `-2〜-3` 補正（固定ステータスのボスにも直接下方補正を適用）および序盤増援の軽減。
   - **ノーマル**：稼ぎ不要で全22章を攻略可能な標準バランス。
   - **ハード**：敵レベル `+2〜+3` 補正と増援強化。終章ボス『帝国の夢』はイージー `HP66/力22/速16/守魔20`・ノーマル `HP72/力24/速18/守魔22`・ハード `HP78/力26/速20/守魔24`。
4. **専用セーブ互換エポック（Epoch 256）**：
   - 通常の 32 KiB GBA SRAM 形式のまま専用エポック `256` を採用し、原作 FE8（Epoch 2）のセーブデータと安全に分離。ロード・中断再開時の状態整合性チェックを内蔵しています。
""",
}

PLAY_GUIDE_CONTENT: dict[str, str] = {
    "zh-Hans": """## 1. 如何从源码构建 ROM

在 `fireemblem8-expansion` 仓库根目录执行以下命令即可构建包含**简体中文、English、日本語**三种语言的完整 32 MiB 发布版 ROM（首次构建请先运行 `./scripts/quickstart.sh` 安装 `arm-none-eabi` 工具链与 mGBA）：

```bash
# 构建默认三语主版本（primary：内置 en / ja / zh-Hans，32 MiB）
make FE8_PROJECT=restoration-of-grado -j$(nproc)
```

构建完成后，ROM 位于项目构建输出目录中（可通过 mGBA、RetroArch mGBA 核心或 GBA 烧录卡运行）。

## 2. 全部 4 种官方发布配置（Profile）

| 配置名 (`FE8_PROJECT_PROFILE`) | 内置语言 | 默认启动语言 | ROM 大小 | 适用场景 |
| --- | --- | --- | --- | --- |
| `primary`（默认推荐） | `en`, `ja`, `zh-Hans` | `en`（可游戏内随时切换） | 32 MiB | **三语完整版**，支持在游戏菜单中实时切换简中 / 英文 / 日文 |
| `zh-Hans-backup` | `en`, `zh-Hans` | `zh-Hans` | 32 MiB | 启动即默认**简体中文**的专用镜像 |
| `ja-backup` | `en`, `ja` | `ja` | 32 MiB | 启动即默认**日本語**的专用镜像 |
| `en-backup` | `en` | `en` | 32 MiB | 仅包含英文的轻量字体备份配置 |

指定备用配置的构建方式示例：

```bash
# 构建默认启动即为简体中文的版本
make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=zh-Hans-backup -j$(nproc)
```

## 3. 游戏内语言切换方法

1. 启动游戏，在标题画面或地图菜单中打开 **选项（Options / 環境設定 / 设置）** 菜单。
2. 移动至 **Language / 言語 / 语言** 选项，按左右方向键即可在 **English**、**日本語**、**简体中文** 之间实时切换。
3. 语言选择会自动保存至 GBA SRAM 偏好设置中；全 22 章剧情、UI 菜单、武器/职业/技能说明、44 组支援对话以及全结局文本均完整支持三语显示（内置全字符集 CJK 点阵字体）。

## 4. 基本操作按键

| GBA 按键 | 功能说明 |
| --- | --- |
| **十字键** | 移动光标 / 选择菜单与目标 |
| **A 键** | 确认 / 选中单位 / 对话翻页 |
| **B 键** | 取消 / 退出菜单 / 按住加快移动 |
| **L 键** | 快速切换至下一名尚未行动的我方单位 |
| **R 键** | 查看单位详细能力面板 / 查看武器与菜单说明 |
| **Select 键** | 查看全体敌方危险范围（若启用 Threat Range）或快速菜单 |
| **Start 键** | 跳过过场动画（注意：关键分支抉择点位于跳过保护边界之后，不会误跳过） |

## 5. 存档与新周目建议

- 本作使用独立存档世代 **Epoch 256**，与原版 FE8 存档互不兼容；请为《古拉德复兴录》使用全新的 `.sav` 存档文件。
- 所有重大战略抉择（如第2、6、8、10、11、13、14、15、18章）均有二次确认菜单，建议在**第18章制宪会场战前整备**单独保留一个手动存档，便于体验全部 **4 大平行国家结局**。
- 本仓库不直接分发预编译 ROM、原版游戏文件或补丁，请始终从本仓库源码自行编译游玩。
""",
    "en": """## 1. Building the ROM from Source

From the root of `fireemblem8-expansion` (after running `./scripts/quickstart.sh` once to install the modern `arm-none-eabi` toolchain and mGBA), build the complete trilingual 32 MiB ROM with:

```bash
# Build the default trilingual primary release (en, ja, zh-Hans; 32 MiB)
make FE8_PROJECT=restoration-of-grado -j$(nproc)
```

Launch the resulting `.gba` ROM in mGBA, RetroArch (mGBA core), or GBA flashcart hardware.

## 2. Supported Build Profiles

| Profile (`FE8_PROJECT_PROFILE`) | Included Locales | Default Locale | ROM Size | Purpose |
| --- | --- | --- | --- | --- |
| `primary` *(default)* | `en`, `ja`, `zh-Hans` | `en` (switchable in-game) | 32 MiB | **Full trilingual release** supporting live switching between English, Japanese, and Simplified Chinese |
| `zh-Hans-backup` | `en`, `zh-Hans` | `zh-Hans` | 32 MiB | Boots directly into **Simplified Chinese** |
| `ja-backup` | `en`, `ja` | `ja` | 32 MiB | Boots directly into **Japanese** |
| `en-backup` | `en` | `en` | 32 MiB | English-only profile without CJK font tables |

Example building a specific backup profile:

```bash
make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=ja-backup -j$(nproc)
```

## 3. Switching Languages In-Game

1. Open the **Options** menu from the map menu or title/prep screen.
2. Scroll to **Language** and press Left/Right to toggle live between **English**, **日本語 (Japanese)**, and **简体中文 (Simplified Chinese)**.
3. Your choice persists in SRAM preferences. Every chapter title, UI label, weapon/class description, story scene, choice prompt, all 132 support conversations, and all ending scripts render natively in all three languages using the project's full-corpus CJK fonts.

## 4. Controls Quick Reference

| GBA Input | Action |
| --- | --- |
| **D-Pad** | Move cursor / navigate menus and targets |
| **A** | Confirm / select unit / advance dialogue |
| **B** | Cancel / back out / hold to speed up cursor & animations |
| **L** | Cycle to the next unacted player unit |
| **R** | Inspect unit stat screen / item & UI help boxes |
| **Select** | Map quick actions / danger zone toggle |
| **Start** | Skip cutscenes (major political choices sit safely after the skip boundary so you will never accidentally skip a decision) |

## 5. Save & Playthrough Tips

- *Restoration of Grado* uses **Save Compatibility Epoch 256** (separate from vanilla FE8 Epoch 2). Start with a clean `.sav` file rather than loading a vanilla Sacred Stones save.
- Keep a dedicated save file before **Ch.18** so you can easily replay the 4-way constitutional choice and view all **4 parallel National Endings** (`Central Republic`, `Federated Autonomy`, `Treaty Protectorate`, `Civic Reckoning`).
- In accordance with repository policy, prebuilt ROMs and patches are not distributed here—always compile cleanly from source.
""",
    "ja": """## 1. ソースからのビルド手順

`fireemblem8-expansion` リポジトリ直下（初回は `./scripts/quickstart.sh` で `arm-none-eabi` ツールチェインと mGBA を導入）で以下を実行すると、**日本語・英語・簡体字中国語**の3言語を収録した 32 MiB ROM をビルドできます。

```bash
# 3言語収録の標準プロファイル（primary：en / ja / zh-Hans、32 MiB）をビルド
make FE8_PROJECT=restoration-of-grado -j$(nproc)
```

生成された `.gba` ROM は mGBA や GBA 実機フラッシュカート等で動作します。

## 2. 公式ビルドプロファイル一覧（全4種）

| プロファイル (`FE8_PROJECT_PROFILE`) | 収録言語 | 初期言語 | ROM容量 | 用途 |
| --- | --- | --- | --- | --- |
| `primary`（標準推奨） | `en`, `ja`, `zh-Hans` | `en`（ゲーム内切替可） | 32 MiB | **3言語フル収録版**。オプション画面から日・英・中を即時切替可能 |
| `ja-backup` | `en`, `ja` | `ja` | 32 MiB | 起動時から**日本語**がデフォルトの専用ビルド |
| `zh-Hans-backup` | `en`, `zh-Hans` | `zh-Hans` | 32 MiB | 起動時から**簡体字中国語**がデフォルトの専用ビルド |
| `en-backup` | `en` | `en` | 32 MiB | 英語専用（CJKフォント非搭載）バックアップ構成 |

日本語デフォルト版をビルドする例：

```bash
make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=ja-backup -j$(nproc)
```

## 3. ゲーム内での言語切替方法

1. マップメニューや進撃準備画面から **環境設定（Options）** を開きます。
2. **言語（Language）** 項目で左右キーを押すと、**日本語**・**English**・**简体中文** をリアルタイムに切り替えられます。
3. 選択した言語は SRAM の設定領域に保存され、全22章の会話・章タイトル・武器/クラス解説・全132本の支援会話・全エンディングが専用CJKフォントで表示されます。

## 4. 基本操作

| GBA ボタン | 操作内容 |
| --- | --- |
| **十字キー** | カーソル移動・メニュー選択 |
| **A ボタン** | 決定・ユニット選択・メッセージ送り |
| **B ボタン** | キャンセル・押しっぱなしで高速移動 |
| **L ボタン** | 未行動の味方ユニットへカーソルを順次移動 |
| **R ボタン** | ユニット能力画面・アイテム/スキルの詳細ヘルプ表示 |
| **Select** | マップ補助機能 |
| **Start** | イベントスキップ（重大な政策選択はスキップ保護境界の後に配置されており誤スキップしません） |

## 5. セーブと周回プレイのヒント

- 本作は専用セーブ互換エポック **Epoch 256** を使用するため、原作『聖魔の光石』（Epoch 2）のセーブファイルとは互換性がありません。新規の `.sav` で開始してください。
- 全 **4 種類の国家エンディング** を回収したい場合は、**第18章の進撃準備画面**で別スロットにセーブを残しておくのがおすすめです。
- 本リポジトリではビルド済み ROM やパッチの配布を行っていません。必ずソースからビルドしてお楽しみください。
""",
}

ENDINGS_GUIDE_EXTRA: dict[str, str] = {
    "zh-Hans": """## 外传章节开启条件

| 外传章节 | 解锁所在章 | 精确开启条件 | 主要报酬与剧情意义 |
| --- | --- | --- | --- |
| **第5章外传：未寄出的信** | 第5章 | 开启皇室书库内的 **利昂研究箱宝箱 `(8, 2)`**（触发 `GRADO_FLAG_CH05X_OPEN = 1`），随后制压过关即可进入。 | 阅读利昂未寄出的两封书信，调查终桌 `(11, 2)` 获得 **能量之环（力/魔+2）**，宝箱 `(10, 9)` 获得 `1,000G`。 |
| **第18章外传：希望大家都能幸福** | 第17章 | 访问帝国皇陵中的 **祈愿石碑 `(13, 2)`**（触发 `GRADO_FLAG_CH18X_OPEN = 1`），完成第18章后于终章前进入。 | 踩踏5处记忆坐标收集五人轴记忆，宝箱 `(12, 14)` 获得 **特效药 + 1,500G**，并解锁阿米莉娅专属 CH-18X 个人结局追加段！ |

## 第18章：人类反派多重结局判定

| 反派角色 | 全部可能结果 | 精确达成方式 | 对终章与结局的影响 |
| --- | --- | --- | --- |
| **摄政罗德里希（Roderich）** | **捕缚（CAPTURED）** | 在第18章中，用**阿米莉娅**或**杜塞尔**与罗德里希相邻并执行**对话（Talk）**，在确认菜单中选择非致命捕缚！ | 最稳妥处理：罗德里希接受公开审判，终章**不会**触发殉道者增援波。 |
| | **击杀（KILLED）** | 在战斗中直接将其击倒（HP 归 0）。 | **终章额外刷出敌方投枪圣骑士（殉道者之影）增援波！** |
| | **流亡（EXILED）** | 防守满 10 回合过关且既未捕缚也未击杀。 | 政变失败后流亡海外，终章无额外增援。 |
| **伦德伯爵（Lund）** | **被弃捕缚（ABANDONED）** | **前置条件**：第14章保住**埃尔文**存活 → 第18章访问禁闭室 `(22, 14)` 解救埃尔文 → 第5回合起封锁出口拦截伦德撤退！ | 阴谋当众败露、后台全数切割，伦德束手就擒。 |
| | **击倒（CAPTURED / 击败）** | 直接在会场内击败伦德。 | 当场伏法。 |
| | **逃脱（ESCAPED）** | 未救出埃尔文且放任伦德于第5回合后抵达右下撤退区 `(17..18, 10..12)`。 | 伦德潜逃海外，结局中留下隐患。 |

## 终章「帝国之梦」实名因果波次（`FEAT-DREAM-READ`）

本作**不存在**隐藏好感度总分或唯一“真结局”！终章开场时，Boss「帝国之梦」会逐一读取你此前的**具体单点抉择**并生成对应的实体回响：

| 前置抉择 / 结局条件 | 终章即时战场变化 |
| --- | --- |
| 第10章选择 **封存审判记录（`TRUTH = SEALED`）** | 地图 `{witness_coord}` 额外生成敌方 **蛇发女妖 Lv13（暗影射）** |
| 第11章选择 **优先保障帝都（`RATION = CAPITAL`）** | 地图 `{abandon_coord}` 额外生成敌方 **死灵骑士 Lv13（银枪）** |
| 第15章选择 **古拉德自留研究资料（`RAUSTEN-DATA = RETAIN`）** | 地图 `{data_coord}` 额外生成敌方 **魔眼怪 Lv15（红莲之眼）** |
| 第18章 **直接击杀罗德里希（`RODERICH = KILLED`）** | 地图 `{martyr_coord}` 额外生成敌方 **圣骑士 Lv14（投枪）** |
| 第15章选择 **拒绝罗斯顿医疗监督（`RAUSTEN-MED = REFUSE`）** | **取消**我方 `{med_npc_coord}` 友军罗斯顿医疗司祭（治愈之杖 + 复原之杖）增援！ |

## 4 大平行国家结局与人物结局规则

1. **4 大平行国家结局（无高下之分）**：由第18章最终政体投票 `STATE-DIRECTION` 直接决定（**中央统一政体 / 地方自治联合 / 周边协约政体 / 真相清算政体**），每个国家结局内部还包含 **14 组独立条件动态段落**（根据第18章代表存活数、合法性、鲁内斯、盐路、真相、粮荒、飞龙、村政、罗斯顿医疗/资料、罗德里希/伦德结局、核心4将隐退等实时拼装）。
2. **人物个人与双人结局**：
   - 全 **26 名**我方角色均拥有独立个人结局，其中核心4将拥有**负伤隐退专属卡片**，21 名非核心角色阵亡后显示**永久阵亡悼词**。
   - 全 **44 组支援组合**达成 **A 级支援**且双方存活（核心将未隐退）时，优先触发对应的**双人结局**（每人最多 1 组 A 级支援决定双人结局配对）；其中 **7 组双人结局**与 **24 项个人结局**还会根据上述政治/外传状态展示专属追加剧情！
""",
    "en": """## Gaiden Chapter Unlock Conditions

| Gaiden Chapter | Unlocked In | Exact Unlock Condition | Key Rewards & Impact |
| --- | --- | --- | --- |
| **Ch.5x: Unsent Letters** | Ch.5 | Open **Lyon's Research Box chest at `(8, 2)`** (`GRADO_FLAG_CH05X_OPEN = 1`) before seizing the archive. | Read Lyon's unsent letters, inspect Final Desk `(11, 2)` for an **Energy Ring (+2 Str/Mag)**, and loot `1,000G` from chest `(10, 9)`. |
| **Ch.18x: May Everyone Be Happy** | Ch.17 | Visit the **Prayer Stele at `(13, 2)`** in the Imperial Tomb (`GRADO_FLAG_CH18X_OPEN = 1`), then clear Ch.18 to enter before Ch.Final. | Step on all 5 Memory Axes, loot **Elixir + 1,500G** at `(12, 14)`, and unlock Amelia's special Ch.18x solo ending overlay! |

## Ch.18 Human Antagonist Resolutions

| Antagonist | Possible Outcomes | Exact Trigger | Endgame & Epilogue Impact |
| --- | --- | --- | --- |
| **Regent Roderich** | **Captured (`CAPTURED`)** | In Ch.18, have **Amelia** or **Duessel** **Talk** to Roderich and confirm non-lethal capture. | Clean constitutional trial; **avoids** the Ch.Final Martyr Paladin spawn. |
| | **Killed (`KILLED`)** | Defeat Roderich in combat (0 HP). | **Spawns an extra Spear Paladin (Martyr Wave) in Ch.Final!** |
| | **Exiled (`EXILED`)** | Survive Turn 10 defense without killing or capturing him. | Flees into exile; no Ch.Final penalty wave. |
| **Count Lund** | **Abandoned (`ABANDONED`)** | Keep **Elwin** alive in Ch.14 → Visit holding cell `(22, 14)` in Ch.18 to free Elwin → Elwin's testimony seals the exits from Turn 5+ when Lund tries to flee! | Exposed publicly; abandoned by his backers. |
| | **Captured / Defeated** | Defeat Lund directly on the map. | Apprehended on site. |
| | **Escaped (`ESCAPED`)** | Fail to free Elwin and let Lund reach the southeast exit `(17..18, 10..12)` on Turn 5+. | Escapes abroad, casting a shadow in the epilogue. |

## Ch.Final Concrete Consequence Waves (`FEAT-DREAM-READ`)

There is **no hidden morality meter** and **no single "True Ending."** Instead, *Dream of Empire* reads exact individual campaign flags at Ch.Final opening:

| Prior Campaign Flag | Exact Ch.Final Battlefield Consequence |
| --- | --- |
| Ch.10 **Seal Records (`TRUTH = SEALED`)** | Spawns an extra **Lv.13 Gorgon (Shadowshot)** at `{witness_coord}` |
| Ch.11 **Feed Capital (`RATION = CAPITAL`)** | Spawns an extra **Lv.13 Wight (Silver Lance)** at `{abandon_coord}` |
| Ch.15 **Retain Research (`RAUSTEN-DATA = RETAIN`)** | Spawns an extra **Lv.15 Mogall (Crimson Eye)** at `{data_coord}` |
| Ch.18 **Roderich Killed (`RODERICH = KILLED`)** | Spawns an extra **Lv.14 Paladin (Spear)** at `{martyr_coord}` |
| Ch.15 **Refuse Medical Aid (`RAUSTEN-MED = REFUSE`)** | **Cancels** the allied Rausten Medical Bishop (Physic + Restore) at `{med_npc_coord}`! |

## The 4 Parallel National Endings & Character Epilogues

1. **4 Equal Parallel National Endings**: Selected at the end of Ch.18 via `STATE-DIRECTION` (**Central Republic**, **Federated Autonomy**, **Treaty Protectorate**, or **Civic Reckoning**). Every national ending dynamically assembles **14 conditional overlay domains** reflecting delegate survival, all 9 earlier policy choices, Roderich/Lund outcomes, and core-veteran retirements.
2. **Solo & Paired Character Endings**:
   - All **26 playable characters** have authored solo endings (plus dedicated retirement cards for the 4 core veterans and permadeath epitaphs for all 21 other allies).
   - Reaching **A-Support** between any of the **44 adopted support pairs** (with both partners alive and unretired) plays their authored **Paired Ending**. Furthermore, **7 paired endings** and **24 solo ending overlays** dynamically react to your political and gaiden choices!
""",
    "ja": """## 外伝マップ解放条件

| 外伝章 | 解放元 | 正確な解放条件 | 主な報酬・特典 |
| --- | --- | --- | --- |
| **第5章外伝：届かぬ手紙** | 第5章 | 書庫内の **リオンの研究箱 `(8, 2)`** を開錠（`GRADO_FLAG_CH05X_OPEN = 1`）してクリア。 | リオンの未投函の手紙を回収。机 `(11, 2)` で **エナジーリング（力/魔+2）**、宝箱 `(10, 9)` で `1,000G`。 |
| **第18章外伝：皆が幸せであるように** | 第17章 | 皇陵の **祈りの石碑 `(13, 2)`** を訪問（`GRADO_FLAG_CH18X_OPEN = 1`）し、第18章クリア後に突入。 | 5か所の記憶マスを踏破し、宝箱 `(12, 14)` で **特効薬＋1,500G**。アメリアの専用外伝ED差分が解放！ |

## 第18章：宿敵2名の結末分岐

| 敵将 | 結末パターン | 正確な条件 | 終章・後日談への影響 |
| --- | --- | --- | --- |
| **摂政ローデリヒ** | **捕縛（CAPTURED）** | 第18章で**アメリア**または**デュッセル**が隣接して**会話**し、非殺傷捕縛を選択。 | 公正な裁判へ移行し、終章の殉教者増援を回避。 |
| | **討伐（KILLED）** | 戦闘でHPを0にして撃破する。 | **終章にスレンドスピア持ちパラディン（殉教者の影）が増援出現！** |
| | **亡命（EXILED）** | 捕縛も撃破もせず10ターン防衛クリア。 | 国外逃亡扱い。終章ペナルティなし。 |
| **ルンド伯** | **見捨てられ捕縛（ABANDONED）** | 第14章で**エルウィン**を生還させる → 第18章の監禁室 `(22, 14)` を訪問して救出 → 5ターン目以降、出口封鎖により逃亡失敗！ | 偽造工作が暴かれ、後ろ盾から見放されて捕縛。 |
| | **撃破（CAPTURED相当）** | マップ上で直接撃破する。 | その場で拘束。 |
| | **逃亡（ESCAPED）** | エルウィン未救出のまま、5ターン目以降に南東脱出エリア `(17..18, 10..12)` へ到達される。 | 国外へ逃走し、後日談に影を落とす。 |

## 終章『帝国の夢』個別因果増援（`FEAT-DREAM-READ`）

本作に隠し好感度スコアや唯一の「真エンディング」は存在しません。終章開始時、これまでの**具体的な個別選択**に応じて戦場が直接変化します：

| 過去の選択・結果 | 終章マップへの直接変化 |
| --- | --- |
| 第10章 **記録を封印（`TRUTH = SEALED`）** | `{witness_coord}` に敵 **ゴーゴン Lv13（シャドウショット）** が追加出現 |
| 第11章 **帝都を優先（`RATION = CAPITAL`）** | `{abandon_coord}` に敵 **ワイト Lv13（ぎんの槍）** が追加出現 |
| 第15章 **研究資料をグラドで保持（`RAUSTEN-DATA = RETAIN`）** | `{data_coord}` に敵 **ビグル Lv15（クリムゾンアイ）** が追加出現 |
| 第18章 **ローデリヒを討伐（`RODERICH = KILLED`）** | `{martyr_coord}` に敵 **パラディン Lv14（スレンドスピア）** が追加出現 |
| 第15章 **医療監督を拒否（`RAUSTEN-MED = REFUSE`）** | `{med_npc_coord}` の友軍ロストン医療司祭（リブロー＋レスト）の参戦が**取り消される**！ |

## 4大国家エンディングと個人・ペア後日談の仕組み

1. **4つの並列国家エンディング**：第18章クリア時の国家体制選択（**中央統一政体／地方自治連合／周辺同盟協約／真相清算政体**）によって決定され、さらに代表者の生存数・9つの政策選択・敵将の結末・中核4名の離脱状況など **14 ドメインの条件分岐テキスト**が動的に組み込まれます。
2. **個人・ペアエンディング**：
   - 全 **26 名**の個人後日談（中核4名の離脱専用カード＋その他21名の戦死追悼文を含む）を収録。
   - 全 **44 組**の支援ペアのいずれかで **支援A** に到達し双方健在（未離脱）なら専用の **ペアエンディング** が再生され、うち **7組のペアED** と **24種の個人ED** は政策・外伝フラグによる追加差分を持ちます。
""",
}

DIFFERENCES_PORTAL_BULLETS: dict[str, list[str]] = {
    "zh-Hans": [
        "**主角与运输队变更**：**阿米莉娅**（新人兵 Lv1）取代艾瑞柯/艾弗拉姆成为唯一领主（`CA_LORD`），亲自兼任**运输队（Supply）**与全章**制压者**（第2章活跃状态的**杜塞尔**亦可制压）。",
        "**阵亡与隐退规则大改（老玩家必看！）**：仅核心4将（**杜塞尔、娜塔莎、克诺鲁、科玛古**）战败触发负伤隐退；原版可隐退的**拉切尔**与占用海因斯栏位的**莱因**在内，其余 21 人均为**永久阵亡（Permadeath）**！",
        "**角色数值重做与新角色**：阿米莉娅大幅强化为开局主力（HP 20 / 力 7 / 速 8 / 枪 D / 总成长 335%），杜塞尔调整为开局即入队的经典老将（Jagen）但拥有惊人的 395% 总成长（力 75% / 速 85%）；新增 8 名古拉德原创角色，塔娜/拉切尔/尤恩等回归角色以更高职业或等级加入。",
        "**全新支援与多结局系统**：完全替换原版支援表为 **44 组古拉德专属支援**（极快成长：`15/+8` 与 `25/+15`），全配对均有双人结局；新增 **10 项重大政治抉择**、第18章非致命捕缚 Boss、2 章可解锁外传与 **4 大平行国家结局**；无原版双主角分线与维尔尼塔/拉格杜遗迹刷级。",
        "**三语实时切换与独立存档**：单 32 MiB ROM 内置简中 / 英文 / 日文实时切换，采用独立存档世代 **Epoch 256**（与原版 FE8 存档互不兼容）。",
    ],
    "en": [
        "**New Lord, Convoy & Seize Rules**: **Amelia** (Lv.1 Recruit with `CA_LORD`) replaces Eirika/Ephraim as sole Lord, carries the **Supply Convoy** (accessible by Amelia and adjacent allies), and seizes every gate/throne (active **Duessel** can also seize in Ch.2).",
        "**Defeat & Permadeath Warning (Critical for Vanilla FE8 Players!)**: ONLY the **4 Core Veterans (Duessel, Natasha, Knoll, Cormag)** retreat wounded (`STATE-RETREAT-*`, blocking future deployment and altering choices/endings). **L'Arachel**, **Rein** (Innes's slot), and all other 19 non-core allies suffer **TRUE PERMADEATH**!",
        "**Major Roster & Stat Rebalance**: Amelia is heavily buffed (`HP 16→20, Str 4→7, Spd 4→8, Lance E→D`, 335% growth total); Duessel joins in the Prologue as a classic Jagen (`Str 17→12, Spd 12→7`) with massive late-game growths (`Str 75%, Spd 85%`, 395% total). Eight brand-new original Grado allies replace non-returning FE8 slots, while returning allies like **Tana** (Lv.3 Falcon Knight, Lance A) and **L'Arachel** (Lv.3 Valkyrie, Staff/Light C) join pre-promoted.",
        "**Overhauled Supports, Branching Politics & 4 National Endings**: All vanilla supports are replaced by **44 reciprocal Grado pairs** with much faster turn rates (`9/19/29` and `4/10/16` turns) and 44 paired endings. Features **10 major political choices**, Ch.18 non-lethal Boss capture, 2 optional Gaidens (`CH-05X`, `CH-18X`), Ch.Final consequence waves (`FEAT-DREAM-READ`), and **4 parallel National Endings**—with no Eirika/Ephraim split or Tower/Ruins postgame grind.",
        "**Trilingual ROM & Isolated Save Epoch 256**: One 32 MiB ROM switches live between English, Japanese, and Simplified Chinese, using Save Epoch `256` (isolated from vanilla FE8 Epoch `2` `.sav` files).",
    ],
    "ja": [
        "**主人公・輸送隊・制圧の変更**：**アメリア**（新人兵 Lv1・`CA_LORD` 付与）がエイリーク／エフラムに代わる唯一主人公となり、**輸送隊**および全章の**制圧**を担当（第2章のみ現役**デュッセル**も制圧可能）。",
        "**ロスト・負傷離脱ルールの重大変更（原作経験者必見！）**：負傷離脱になるのは中核4名（**デュッセル・ナターシャ・ノール・クーガー**）のみ。原作では離脱扱いだった**ラーチェル**やヒーニアス枠の**ライン**を含むその他21名はすべて**完全ロスト（永久戦死）**となります！",
        "**能力再調整＆オリジナル8名**：アメリアは序盤から戦えるよう大幅強化（HP20・力7・速8・槍D・成長率計335%）、デュッセルは序章参戦のジェイガン調整つつ驚異の成長率計395%（力75%・速85%）。オリジナル8名が参戦し、**ターナ**（ファルコンナイトLv3・槍A）や**ラーチェル**（ヴァルキュリアLv3・杖/光C）など再登場組も大幅調整。",
        "**支援刷新・政治分岐・4大国家ED**：原作支援を完全刷新した**44組の専用支援**（所要ターン大幅短縮：`9/19/29`・`4/10/16`）・全組ペアED完備。**10の重大選択**・第18章ボス非殺傷捕縛・外伝2章・終章因果増援・**4種の国家ED**を実装（原作の主人公ルート分岐やヴェルニの塔／ラグドゥ遺跡の稼ぎはなし）。",
        "**3言語リアルタイム切替＆専用セーブ Epoch 256**：32 MiB ROM 1本で日・英・中を即時切替可能。セーブ互換エポック `256` 採用（原作 FE8 の `.sav` とは非互換）。",
    ],
}

DIFFERENCES_SECTIONS: dict[str, dict[str, str]] = {
    "zh-Hans": {
        "intro": """如果你熟悉 GBA 官方原版《火焰之纹章：圣魔之光石》（FE8），游玩《古拉德复兴录》前请务必重点关注以下改动！本作基于原版引擎构建，但从战役结构、主角权限、阵亡规则、角色平衡、支援系统到分支结局均进行了深度重制。""",
        "core_table": """## 1. 核心系统与流程差异总览

| 维度 | 官方原版《圣魔之光石》（FE8） | 《古拉德复兴录》（Restoration of Grado） | 玩家注意事项 |
| --- | --- | --- | --- |
| **战役与地图** | 序章 + 第1～20章 + 终章（含第8章后艾瑞柯/艾弗拉姆双路线分歧）；开放自由遭遇战、维尔尼之塔与拉格杜遗迹 | **全 22 章原创战后主线**（序章 + 第1～18章 + **第5章外传** + **第18章外传** + 终章），22 张按圣魔原版图块拼接规则精制的多地形原创地图（完整 3×3 / 3×2 城门村落、室内王城回廊、沙漠绿洲、皇陵下沉水池等），无双线分歧与塔/遗迹刷级 | 属于紧凑的**无刷级设计**，请合理分配经验、善用商店与宝箱，并务必拿齐两个外传触发点！ |
| **主角与制压** | 艾瑞柯 / 艾弗拉姆；运输队随主帅出击自动解锁 | **阿米莉娅**为唯一领主（`CA_LORD`），自**第2章**起兼任**运输队**（含第5章，本人及相邻队友均可存取），负责全章制压；**第2章**活跃杜塞尔亦可制压 | 不要把阿米莉娅当作原版脆弱的“新人兵”雪藏——她是本作唯一不能阵亡的主角且开局就很强！ |
| **败北与阵亡判定** | 艾瑞柯/艾弗拉姆阵亡 Game Over；海因斯、拉切尔、梅尔等多名重要角色战败仅负伤隐退 | 仅**阿米莉娅**阵亡直接 Game Over（另：第11章粮车全灭、第15章特使阵亡亦败北）；**仅核心4将（杜塞尔、娜塔莎、克诺鲁、科玛古）负伤隐退**；**拉切尔、莱因（占用海因斯栏位）及全部其余 19 人均为永久阵亡！** | **特别警告**：拉切尔在本作会永久死亡！而核心4将隐退虽不 Game Over，但会永久剥夺出击权并导致第13/15/18章选项降级或关闭。 |
| **支援系统** | 原版角色支援表；相邻成长极慢（通常需 40～80+ 回合达到 A 级），部分配对无双人结局 | **完全清除原版支援**，重制为 **44 组互惠支援（132 段全新三语对话）**；核心5将每人 5 位对象，其余 21 人每人 3 位；成长极快（`15/+8` 需 9/19/29 回合，后期角色 `25/+15` 仅需 **4/10/16 回合**！），**44 组全部拥有双人结局** | 原版中如阿米莉娅×弗朗茨/梅米/尤恩等配对已不存在；请按本作[支援表](Restoration-of-Grado-ZH-Supports)规划站位，很容易在通关前刷出多组 A 级支援！ |
| **抉择与结局** | 单一线性主结局（无政策选项）；除双主角路线外无重大政治分支 | **10 项重大政策抉择**（带防误跳过边界与二次确认）直接影响商店开闭、友军/敌军配置、终章 4 组实名因果波（`FEAT-DREAM-READ`）、**4 大平行国家结局**（各含 14 组动态段落）与 31 项角色结局差分 | 本作**没有唯一“真结局”或隐藏善恶总分**；建议在第18章整备单独留档体验全部 4 种国家结局。 |
| **Boss 特殊互动** | Boss 仅能击杀或剧情撤退 | 新增**第 18 章非致命捕缚 Boss**（阿米莉娅或杜塞尔与摄政罗德里希对话捕缚，可避免终章殉道者圣骑士增援）、**第 14→18 章救出埃尔文封锁伦德逃跑**、以及第3/7/13章战地说得动摇敌将机制 | 第 18 章千万别直接砍死罗德里希，先看清是否想用对话捕缚！ |
| **难度平衡机制** | 简单模式部分固定数值 Boss 因原版 `UnitAutolevelPenalty` 机制可能出现意外强化 | 修复了固定数值 Boss 的简单模式降级逻辑，确保三档难度（简单 `-2/-3` < 普通 < 困难 `+2/+3`）全程单调递增，且早期章节增援波次按难度精细分级 | 困难模式前期增援显著更凶猛（如第1/3章额外敌兵、第4/5章多波增援），注意查看每章攻略的增援数据表。 |
| **特殊地形/商店机制** | 商店固定开放；地图变化以普通开门/毁村为主 | 第2章武器店按合法性抉择延迟开放（T2/T4/T5）；第9章 `(19,3)` 需先**访问**救护站才在同格解锁道具店；第15章若拒绝医疗会**立即关闭** `(4,2)` 道具店；第16章第4回合地震会撕裂中路悬崖，右上并排设有终盘武器店 `(22,3)` 与道具店 `(23,3)`（含统帅之证，**无需会员卡**）！ | 留意各章攻略中的商店解锁/关闭条件与第16章第4回合地形剧变。 |
| **语言与存档** | 单一语言 16 MiB ROM（日/美/欧分版）；存档世代 Epoch 2 | 单一 **32 MiB 三语 ROM**（选项菜单实时切换**简体中文 / English / 日本語**）；独立存档世代 **Epoch 256** 并内置读档/中断状态预检 | **切勿**将原版 FE8 的 `.sav` 存档直接用于本作，请使用全新存档文件。 |""",
        "unchanged": """## 4. 与原版《圣魔之光石》保持一致的底层机制

为了让《圣魔之光石》老玩家能够无缝上手，以下经典核心引擎规则**完全保留与原版一致**：

- **全部战斗计算公式**：2RN 真实命中、攻速 `速 - max(0, 重 - 体)`、追击阈值 `+4`、特效 `×3`、必杀 `×3`、治疗与远疗公式 `1–max(5, 魔÷2)`。
- **武器相克与魔法三角**：剑/枪/斧与理/光/暗均保持 `±15% 命中 / ±1 威力`。
- **基础职业树、上限与职业特技**：除角色自带属性微调外，所有基础与上位职业的转职分支（`gPromoJidLut`）、转职加成、能力上限、地形回避/防御加成以及职业特技（剑圣/狂战 +15% 必杀、狙击必中、龙骑统帅贯通、将军大盾、暗杀瞬杀、司祭魔物克星、召唤师召唤、盗贼/游侠开锁偷窃、舞者再行动、骑飞再移动）均与原版一致。
- **标准武器与道具属性**：除部分双圣器与特效武器的获取章节重新分布外，武器威力、命中、必杀、重量、耐久与价格均沿用 `src/data/items.json` 原版标准表。""",
    },
    "en": {
        "intro": """If you already know official GBA *Fire Emblem: The Sacred Stones* (FE8), read this page carefully before starting *Restoration of Grado*! While built on the authentic FE8 combat engine, the campaign makes major changes to protagonist authority, permadeath rules, roster stats, support mechanics, branching politics, and save compatibility.""",
        "core_table": """## 1. Core System & Campaign Differences

| Category | Original Official FE8 (*The Sacred Stones*) | *Restoration of Grado* | What Players Need to Watch For |
| --- | --- | --- | --- |
| **Campaign & Maps** | Prologue + Ch.1–20 + Final with Ch.8 Eirika/Ephraim route split; World Map skirmishes, Tower of Valni, Lagdou Ruins, and Creature Campaign postgame | **22 original post-war chapters** (Prologue + Ch.1–18 + **Ch.5x** + **Ch.18x** + Final) with 22 setting-matched custom maps crafted with coherent FE8 multi-tile transitions (full 3×3 / 3×2 gated villages, indoor castle halls, desert oases, and sunken crypt basins); linear campaign with **no route split and no Tower/Ruins grinding** | Designed as a tight **no-grind campaign**—manage XP, chests, and shops carefully, and don't miss the two Gaiden triggers (`Ch.5 (8,2)` and `Ch.17 (13,2)`)! |
| **Lord, Convoy & Seize** | Eirika / Ephraim; Convoy auto-available from Ch.2 | **Amelia** is the sole Lord (`CA_LORD` on Recruit), carries the **Supply Convoy** from **Ch.2 onward** (incl. Ch.5; Amelia + adjacent allies), and seizes every gate/throne; active **Duessel** can also seize in **Ch.2** | Don't bench Amelia expecting fragile vanilla Recruit stats—she is your mandatory Lord and a strong frontliner from Turn 1! |
| **Defeat & Permadeath** | Eirika/Ephraim cause Game Over; Innes, L'Arachel, Myrrh, etc. retreat wounded rather than dying | Only **Amelia** triggers standard Game Over (plus Ch.11 all grain wagons lost & Ch.15 Rausten Envoy killed); **ONLY the 4 Core Veterans (Duessel, Natasha, Knoll, Cormag)** retreat wounded (`STATE-RETREAT-*`); **L'Arachel, Rein (Innes's slot), and all 19 other non-core allies suffer TRUE PERMADEATH!** | **Big Vanilla Trap:** L'Arachel permanently dies if defeated! Meanwhile, losing any Core-4 veteran permanently locks them out and degrades/closes Ch.13, Ch.15, and Ch.18 choices. |
| **Support System** | Vanilla FE8 support pairs; very slow growth (often 40–80+ turns to A-Rank); several pairs lack paired endings | **All vanilla supports stripped** and replaced with **44 authored reciprocal Grado pairs (132 trilingual conversations)**; Core 5 have 5 partners, all other 21 have 3; **dramatically faster growth** (`9/19/29` turns, or **`4/10/16` turns** for late joiners!), and **all 44 pairs have Paired Endings** | Vanilla pairs like Amelia×Franz/Neimi/Ewan do not exist here—check the [Supports](Restoration-of-Grado-EN-Supports) table; reaching A-Rank is fast and rewarding! |
| **Choices & Endings** | Single linear ending with no policy choices | **10 major strategic/political choices** (protected past Start-skip with 2-step confirmation) alter shops, NPC/enemy spawns, Ch.Final consequence waves (`FEAT-DREAM-READ`), **4 parallel National Endings** (each with 14 dynamic overlays), and 31 character ending variants | There is **no hidden morality score or single "True Ending."** Keep a backup save before Ch.18 to experience all 4 National Endings. |
| **Unique Boss Interactions** | Bosses are simply defeated or retreat via script | Adds **Ch.18 Non-Lethal Boss Capture** (Amelia or Duessel Talks to Regent Roderich, avoiding Ch.Final's Martyr Paladin wave), **Ch.14→Ch.18 Elwin rescue** trapping Count Lund, and Ch.3/7/13 battlefield persuasion of wavering enemy squads | In Ch.18, think twice before killing Roderich—Talk with Amelia or Duessel to capture him cleanly! |
| **Difficulty Scaling** | Vanilla Easy `UnitAutolevelPenalty` could inadvertently buff non-autoleveled bosses whose level exceeded `baseLevel` | Fixed Easy scaling applies bounded direct stat drops to fixed-stat bosses so `Easy < Normal < Hard` is strictly monotonic across all 22 chapters; Hard adds extra enemies and reinforcement waves | Check each chapter's new per-phase Reinforcement tables before pushing forward on Hard! |
| **Dynamic Shops & Map Events** | Shops stay open permanently; Secret Shops require a Member Card | Ch.2 Armory unlocks by legitimacy turn (`T2/T4/T5`); Ch.9 `(19,3)` must be **Visited** first to unlock the Vendor on the same tile; Ch.15 `MED=REFUSE` **closes** Vendor `(4,2)` immediately; Ch.16 Turn 4 quake tears cliff fissures across the center road, and the northeast Armory `(22,3)` + Vendor `(23,3)` stock endgame Silver/Killer gear and Master Seals with **no Member Card**! | Always review chapter shop unlock/closure triggers and Ch.16's Turn 4 terrain split. |
| **Languages & Save Format** | Single-language 16 MiB regional ROMs; Save Epoch 2 | Single **32 MiB Trilingual ROM** switching live among **English, Japanese, and Simplified Chinese**; dedicated **Save Compatibility Epoch 256** with preflight integrity checks | **Do not** load vanilla FE8 `.sav` files; start with a fresh save file for *Restoration of Grado*. |""",
        "unchanged": """## 4. What Remains Identical to Official FE8

Returning *Sacred Stones* veterans can rely on these core engine rules remaining unchanged:

- **Core Combat Formulas**: 2RN True Hit, `AS = Spd - max(0, Wt - Con)`, `+4 AS` doubling threshold, `×3` effectiveness, `×3` critical damage, and dynamic staff range `1–max(5, Mag/2)`.
- **Weapon Triangle & Trinity of Magic**: `±15% Hit / ±1 Atk` across Sword/Lance/Axe and Anima/Light/Dark.
- **Class Trees, Caps & Class Skills**: Branching promotions (`gPromoJidLut`), promotion stat gains, class stat caps, terrain bonuses, and class skills (Swordmaster/Berserker +15% Crit, Sniper Sure Shot, Wyvern Knight Pierce, General Great Shield, Assassin Silencer, Bishop Slayer, Summoner Summon, Thief/Rogue Steal & Pick, Dancer Dance, Mounted/Flier Canto) all follow stock FE8 tables.
- **Weapon & Item Stats**: Stock weapon stats, ranks, uses, prices, and effects come directly from `src/data/items.json` (only where and when items are obtained has been redesigned for Grado's 22-chapter economy).""",
    },
    "ja": {
        "intro": """GBA 原作『ファイアーエムブレム 聖魔の光石』（FE8）をプレイ済みの方向けに、『グラド復興記』における重要な変更点をまとめました。戦闘計算式やクラス体系は原作ベースですが、主人公権限・ロスト規定・能力バランス・支援・政策分岐・セーブ仕様が大きく異なります。""",
        "core_table": """## 1. システム・キャンペーン構成の主な違い

| 項目 | 原作『聖魔の光石』（FE8） | 『グラド復興記』（Restoration of Grado） | プレイヤー注意点 |
| --- | --- | --- | --- |
| **キャンペーン構成** | 序章＋第1〜20章＋終章（第8章後にエイリーク／エフラム編分岐）、フリーマップ・ヴェルニの塔・ラグドゥ遺跡あり | **全22章のオリジナル戦後編**（序章＋第1〜18章＋**第5章外伝**＋**第18章外伝**＋終章）、原作タイル隣接規則に基づき精製された全22マップ（3×3／3×2城門村・王城回廊・砂漠オアシス・皇陵水路など）。ルート分岐・塔/遺跡稼ぎなし | **稼ぎ不要のタイトな構成**です。経験値配分・宝箱・ショップ活用と、外伝2章の解放条件（第5章 `(8,2)`・第17章 `(13,2)`）に要注意！ |
| **主人公・輸送隊・制圧** | エイリーク／エフラム（第2章以降、主人公出撃で輸送隊利用可） | **アメリア**が唯一主人公（`CA_LORD`）。**第2章以降**（第5章含む）本人および隣接味方から**輸送隊**利用可、全制圧マップを担当（**第2章**は現役**デュッセル**も制圧可） | 原作の非力な新人兵とは別物！最初から主力として育てて問題ありません。 |
| **敗北・ロスト規定** | 主人公撃破でゲームオーバー。ヒーニアス・ラーチェル・ミルラ等は負傷離脱扱い | ゲームオーバーは**アメリア**撃破（＋第11章糧車全滅・第15章特使撃破）。**負傷離脱は中核4名（デュッセル・ナターシャ・ノール・クーガー）のみ**で、**ラーチェル・ライン（ヒーニアス枠）を含むその他21名は全員完全ロスト（戦死）！** | **最大の落とし穴**：ラーチェルもロストします！また中核4名が離脱すると以後の出撃不可に加え、第13・15・18章の選択肢が制限・縮退します。 |
| **支援システム** | 原作支援テーブル。非常に遅く（Aまで40〜80ターン超）、ペアEDがない組も多数 | **原作支援を完全刷新し全44組・132会話**を新規収録（中核5名は各5相手、他21名は各3相手）。**成長が大幅高速化**（`9/19/29`T、後半加入組は **`4/10/16`T**！）、**全44組にペアEDあり** | 原作のアメリア×フランツ／ネイミー／ユアン等は存在しません。[支援一覧](Restoration-of-Grado-JA-Supports)を見て計画的に隣接させましょう。 |
| **分岐・エンディング** | 単一エンディング（政策選択なし） | **10の重大選択**（Startスキップ保護＋2段階確認付き）により店・敵配置・終章因果増援（`FEAT-DREAM-READ`）・**4種の並列国家ED**（各14ドメイン差分）・31種の個人/ペアED差分が変化 | **唯一の「真ED」や隠し好感度スコアはありません**。第18章進撃準備に別セーブを残すと全4種の国家EDを回収できます。 |
| **ボス特殊イベント** | 基本的に撃破またはイベント撤退 | **第18章ボスの非殺傷捕縛**（アメリア／デュッセルがローデリヒに会話→終章殉教者増援を回避）、**第14→18章エルウィン救出によるルンド逃亡阻止**、第3・7・13章の敵動揺隊説得を導入 | 第18章でローデリヒをそのまま倒すと終章に増援が追加されます。まずは会話捕縛を検討しましょう！ |
| **難易度補正** | イージーの `UnitAutolevelPenalty` が固定ステータスボスを逆に強化する場合があった | 固定ボスへのイージー下方補正を修正し、全22章で `イージー < ノーマル < ハード` の単調スケーリングを実現。ハードは増援や追加敵も強化 | ハード攻略時は各章のフェイズ別増援テーブルを要チェック！ |
| **ショップ・地形ギミック** | ショップ常時営業、秘密の店はメンバーカード必須 | 第2章武器屋は選択で開店ターン変化（2T/4T/5T）。第9章 `(19,3)` は**先に訪問**すると同マスに道具屋開店。第15章医療拒否で `(4,2)` 道具屋即閉鎖。第16章4Tに地割れ崖出現、北東の武器屋 `(22,3)` と道具屋 `(23,3)` で銀・キラー武器やマスタープルフを**メンバーカード不要**で購入可能！ | 買い物タイミングと第16章4ターン目の分断に注意。 |
| **言語・セーブ互換** | 各地域別 16 MiB 単言語ROM・セーブ Epoch 2 | **32 MiB 3言語収録ROM**（設定画面から**日本語／English／简体中文**を即時切替）。専用 **Epoch 256** セーブ（ロード整合性チェック付き） | 原作 FE8 の `.sav` は流用不可です。新規セーブで開始してください。 |""",
        "unchanged": """## 4. 原作『聖魔の光石』から変更されていない基礎仕様

以下のコアシステムは原作 FE8 と完全に同じ仕様を維持しています：

- **戦闘計算式**：2RN方式・攻速 `速さ - max(0, 重さ - 体格)`・追撃条件 `+4`・特効 `×3`・必殺 `×3`・遠距離杖射程 `1–max(5, 魔力÷2)`。
- **武器・魔法三すくみ**：剣/槍/斧および理/光/闇とも `命中±15% / 威力±1`。
- **クラス体系・上限・スキル**：分岐CC（`gPromoJidLut`）・CC補正・能力上限・地形効果・各クラススキル（必殺+15%・必的・貫通・大盾・瞬殺・魔物特効・召喚・盗む/鍵開け・踊る・再移動）はすべて原作準拠。
- **武器・アイテム基礎性能**：入手章やショップ構成は本作向けに再設計されていますが、武器の威力・命中・重さ・回数・価格自体は `src/data/items.json` の原作データを使用しています。""",
    },
}

