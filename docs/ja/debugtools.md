# デバッグツール・サブシステム（課題 #11、#125、#126）

🌐 [English](../debugtools.md) | **日本語** | [简体中文](../zh-Hans/debugtools.md)

この文書は、課題 #11 のために構築され（さらに課題 #123–#128、#583、#584、#599、#610 で拡張された）デバッグツール・サブシステムの単一リファレンスです。手動テスターの方は下の[テスター向けユーザーガイドとマニュアル](#テスター向けユーザーガイドとマニュアル)から直接読み始めることができ、エンジニアおよびコントリビューターの方はそれに続く[実装および API リファレンス](#ファイル一覧)へジャンプできます。

課題 #11 の当初の凍結済みチェックリスト対応表については `reports/debugtools_issue11_closure.md` を、[`TC-DEBUGTOOLS-PROTOTYPE-003`](../test-cases/debugtools.md#tc-debugtools-prototype-003-cursor-selected-bounded-unit-inspectoreditor)、[`TC-DEBUGTOOLS-PROTOTYPE-004`](../test-cases/debugtools.md#tc-debugtools-prototype-004-preview-bounded-music-and-restore-its-owner)、[`TC-DEBUGTOOLS-USABILITY-001`](../test-cases/debugtools.md#tc-debugtools-usability-001-functional-weatherfog-titleprep-context-gating-direct-fast-boot-unitconvoyflag-usability-and-r-helpbox)、および [`TC-DEBUGTOOLS-DIAGNOSTICS-REFRESH-001`](../test-cases/debugtools.md#tc-debugtools-diagnostics-refresh-001-diagnostics-refresh-vram-safety-consistent-engine-proc-count-flag-prep-gatingpending-turn-banner-and-savebgm-polish) を含む索引付き検証手順については [`docs/test-cases/debugtools.md`](../test-cases/debugtools.md) を参照してください。

## テスター向けユーザーガイドとマニュアル

このマニュアルでは、デバッグ ROM のビルド方法、ゲーム内のデバッグツール・ハブを開いて操作する方法、および手動プレイテスト中にすべての組み込みツールと診断ビューを扱う方法を説明します。

### 1. デバッグ ROM とリリース ROM のビルド

すべての対話型デバッグ機能——デバッグツール・ハブ、診断ビュー、セーブフィクスチャ、および 4 陣営対応マップユニット能力デバッグメニュー（`EXPANSION_UNIT_STAT_DEBUG_MENU`、課題 #578 / #634 で統合）——は**単一の統合モダン debug ビルド**（`MODERN_CONFIG=debug`、パッチ配布名は `-debug.bps`）で**自動的に有効**になり、**モダン release ビルドからは完全にコンパイル除外**されます（リリースへの影響は `0` バイト）。

```bash
# Default English modern debug ROM (Debug Tools enabled)
make MODERN_CONFIG=debug

# Project / CJK example: Restoration of Grado primary debug ROM (en,ja,zh-Hans; default en — switch locale in-game, or use FE8_PROJECT_PROFILE=zh-Hans-backup for zh-Hans default)
make FE8_PROJECT=restoration-of-grado FE8_PROJECT_PROFILE=primary MODERN_CONFIG=debug

# Modern release ROM (Debug Tools omitted; SELECT+R does nothing)
make MODERN_CONFIG=release
```

出力 ROM は `build/expansion-modern/debug/aapcs/fireemblem8.gba`（プロジェクトビルドでは `build/projects/<project>/<profile>/debug/aapcs/fireemblem8.gba`）に生成されます。この `.gba` ファイルを mGBA やその他の GBA エミュレータで読み込んでください。

### 2. デバッグハブの開閉と操作

| 操作 | 有効な画面 | 効果 |
| --- | --- | --- |
| **`SELECT + R`** | タイトル画面（待機中）、出撃準備 `AtMenu` / `PrepMapMenu` / マップ確認、マップのプレイヤーフェイズ（待機中） | **デバッグツール**ハブ（`DBGTOOLS` / `调试工具`）を開きます。すでに開いている間に `SELECT + R` を再入力しても安全に無視されます。 |
| **`UP` / `DOWN`** | ハブおよび全サブメニュー | 選択カーソルを行間で移動します。 |
| **`L` / `R`** | ハブのルートメニュー内 | ページを切り替えます：**アクション ページ 1（`1/2`）** ↔ **アクション ページ 2（`2/2`）** ↔ **`State`（`状态`）** ↔ **`Engine`（`系统`）**（コントリビューターのアクションが登録されている場合は追加のアクションページも含みます）。 |
| **`R`** | マップ／出撃準備のサブメニュー内（`Weather`、`Fog`、`Unit Inspect` および各エディタ、`Convoy Inspect`、`Flag/Chapter`、`RNG Inspect`、`Save State`、`Music Preview`） | 選択中の行の操作を説明するローカライズ済みオンスクリーン **ヘルプボックス** を開きます（`B` でヘルプボックスを閉じます）。タイトル画面では無効です。 |
| **`A`** | ハブおよびサブメニュー | 選択したツールを開く、プレビュー中の編集を確定する、またはアクションを実行します。 |
| **`B`** または **`Back`（`返回`）** | ハブおよびサブメニュー | 未確定のプレビューを破棄して 1 階層戻る、またはハブを閉じて元の画面をきれいに復元します。 |

**`SELECT + R` が意図的に開かない状況:**
- 進行中の**戦闘**、**戦闘アニメーション**、**カットシーン／イベントスクリプト**、**画面フェード**、**カメラ移動**、**ユニット移動**、または**通信闘技場（Link Arena）**の間 — タイトル画面、出撃準備画面、またはプレイヤーフェイズの通常待機状態に戻るまで待ってください。

### 3. コンテキスト別の利用可否マトリクス

ハブは常に組み込みアクションの表示位置を固定し、現在の画面に適用できないツールはグレーアウト（`MENU_DISABLED`）します。グレーアウトされた行で `A` を押すと、状態を変更せずに拒否音を鳴らします。

| 組み込みツール（EN / `zh-Hans`） | ハブページ | タイトル画面 | 出撃準備 `AtMenu` | 出撃準備 マップ確認 | マップ プレイヤーフェイズ | 戦闘 / イベント |
| --- | --- | --- | --- | --- | --- | --- |
| 1. `Fast Boot: Chapter 2` / `快速启动: 第2章` | `1/2` | 有効（即時起動） | タイトル専用ハンドオフ（ここでは `Chapter/Skirmish` を使用） | タイトル専用ハンドオフ（ここでは `Chapter/Skirmish` を使用） | タイトル専用ハンドオフ（ここでは `Chapter/Skirmish` を使用） | 利用不可（ハブが開かない） |
| 2. `Weather` / `天气` | `1/2` | 無効（グレー） | 無効（グレー） | 有効 | 有効 | 利用不可（ハブが開かない） |
| 3. `Fog` / `迷雾` | `1/2` | 無効（グレー） | 無効（グレー） | 有効 | 有効 | 利用不可（ハブが開かない） |
| 4. `Chapter/Skirmish` / `章节/魔物战` | `1/2` | 有効 | 有効 | 有効 | 有効 | 利用不可（ハブが開かない） |
| 5. `Unit Inspect` / `单位查看` | `1/2` | 無効（グレー） | 無効（グレー） | 有効 | 有効 | 利用不可（ハブが開かない） |
| 6. `Convoy Inspect` / `运输队查看` | `1/2` | 無効（グレー） | 有効 | 有効 | 有効 | 利用不可（ハブが開かない） |
| 7. `Flag/Chapter` / `标记/章节` | `1/2` | 無効（グレー） | 有効（フラグのみ有効、フェイズ行はグレー） | 有効（フラグのみ有効、フェイズ行はグレー） | 有効（全行） | 利用不可（ハブが開かない） |
| 8. `RNG Inspect` / `RNG查看` | `2/2` | 有効 | 有効 | 有効 | 有効 | 利用不可（ハブが開かない） |
| 9. `Save State` / `保存状态` | `2/2` | 有効（揮発性 RAM フィクスチャローダ、または有効時は `Save Blocked`） | 有効（読み取り専用状態 / `Save Blocked` バナー） | 有効（読み取り専用状態 / `Save Blocked` バナー） | 有効（読み取り専用状態 / `Save Blocked` バナー） | 利用不可（ハブが開かない） |
| 10. `Music Preview` / `BGM查看` | `2/2` | 有効 | 有効 | 有効 | 有効 | 利用不可（ハブが開かない） |
| 11. `Unit Stat Editor` / `能力编辑器` | `2/2` | 無効（グレー） | 無効（グレー） | 無効（グレー） | 有効（マップ上で `SELECT + A` 直接起動も可） | 利用不可（ハブが開かない） |
| 12. `Face Viewer` / `头像查看` | `2/2` | 有効 | 有効 | 有効 | 有効 | 利用不可（ハブが開かない） |
| 13. `Clear Chapter` / `直接过关` | `2/2` | 無効（グレー） | 無効（グレー） | 無効（グレー） | 有効（マップメニューの `End` 直上に `Clear` / `过关` も表示） | 利用不可（ハブが開かない） |
| `State` / `状态` & `Engine` / `系统` | `L` / `R` | 有効（共通＋RNG 項目のみ。マップ／ユニットは `<Field> N/A` 表示） | 有効（マップ項目あり。空きマスではユニットは `<Field> N/A` 表示） | 有効（全マップ＋カーソル下ユニット） | 有効（全マップ＋カーソル下ユニット） | 利用不可（ハブが開かない） |

### 4. 組み込みツールリファレンス

#### 1. `Fast Boot: Chapter 2` (`快速启动: 第2章`)
- **機能:** **タイトル画面**から、ワールドマップのチュートリアルや章導入カットシーンをスキップして第 2 章の戦闘マップへ即座に直接起動します（`LGAMECTRL_EXEC_BM_EXT`）。
- **操作:** タイトル画面のハブで **`A`** を押すと即座に起動します。
- **コンテキストに関する注意:** 保留中の起動フラグは `Title_IDLE` / `GameControl_PostIntro` でのみ消費されます。出撃準備またはマップ画面からこの行を選んでも即時起動しません（次回タイトル画面へ戻ったときに発動するよう保留フラグが立ったままになります）。出撃準備やマップ画面から直接別章へ移動したい場合は、代わりにツール #4（**`Chapter/Skirmish`**）を使用してください。
- **セーブ安全性:** ジャンプ中の自動ブート時中断セーブやサウンドルーム SRAM 書き込みを抑制するため、既存のセーブファイルは一切変更されません。

#### 2. `Weather` (`天气`)
- **機能:** GBA マップの 7 種類の天候効果をリアルタイムにプレビューして適用します（`Clear`、`Sand`、`Snow`、`Flurry`、`Rain`、`Night`、`Lave`［原作 FE8 の `MSG_6B7` における Lava のそのままの綴り］ / `晴朗`、`沙暴`、`雪`、`风雪`、`雨`、`夜晚`、`熔岩`）。
- **操作:**
  - **`LEFT` / `RIGHT`**: 全 7 種類の天候を循環し、それぞれを即座にライブ適用します。
  - **`A`**: 表示中の天候を再適用します（Weather サブメニューに留まります）。
  - **`R`**: ヘルプボックスを開きます。
  - **`B`**: 現在表示されている天候を有効にしたままハブへ戻ります。
- **利用可能画面:** マップのプレイヤーフェイズおよび出撃準備マップ確認のみ（タイトル画面および出撃準備 `AtMenu` ではグレーアウト）。

#### 3. `Fog` (`迷雾`)
- **機能:** 索敵（Fog of War）を切り替え、視界範囲を調整します（`0` = `OFF` / `关`、`1`–`8` = `ON <N>` / `开 <N>`）。通常は索敵がない章でも索敵を有効化できます。
- **操作:**
  - **`LEFT` / `RIGHT`**: 視界範囲を段階変更します（`0` ↔ `1..8`。`0` から `RIGHT` を押すと、その章本来の索敵視界、または非索敵章では `3` へ直接ジャンプします）。
  - **`A`**: `OFF`（`0`）とデフォルト索敵（`3` または章の初期索敵範囲）を直接トグルします。
  - **`R`**: ヘルプボックスを開きます。
  - **`B`**: ハブへ戻ります。
- **利用可能画面:** マップのプレイヤーフェイズおよび出撃準備マップ確認のみ（タイトル画面および出撃準備 `AtMenu` の背景が真っ暗にならないようグレーアウト）。

#### 4. `Chapter/Skirmish` (`章节/魔物战`)
- **機能:** 有効な ROM の章メタデータから検出された任意のキャンペーン章または遭遇戦（魔物戦）へ直接ジャンプします（エイリーク／エフラム両ルートおよびプロジェクト固有の章構成に対応）。
- **操作:**
  - **`LEFT` / `RIGHT`**: 利用可能な章および遭遇戦ターゲットを循環します。
  - **`A`**: 選択したターゲットへ直接起動します。
  - **`L + A`**（第 4 章で `L` を押しながら `A`）: 第 4 章の出撃準備画面へ遷移する互換ルートを使用します。
  - **`B`**: キャンセルしてハブへ戻ります。
- **セーブ安全性:** 一時的な RAM 上の章状態のみを作成し、起動時の自動 SRAM 書き込みを抑制します。

#### 5. `Unit Inspect` (`单位查看`)
- **ユニットの指定方法:** `SELECT + R` を押す前に、マップカーソルを任意のユニット（青・赤・緑）の上に直接合わせてください。空きマスで `Unit Inspect` を開くと、`UNIT N/A`（`无单位`）のステータス行を表示して安全に拒否されます。
- **ルートメニュー構成:**
  - 上部バナー: `<Unit Name> <curHP>/<maxHP>`
  - 行 0–1（読み取り専用）: ローカライズされた **`Unit`**（`人物`）名および **`Class`**（`职业`）名。カーソルは自動的に行 2 から開始します。
  - 行 2 — **`Confirm Heal to Full`**（`完全恢复`）: **`A`** を押すと現在 HP を最大 HP まで即座に回復し、マップを再描画します。
  - 行 3 — **`Edit HP`**（`编辑生命`）: 現在 HP エディタを開きます（`1` から現在の最大 HP まで）。
  - 行 4 — **`Edit Stats`**（`编辑能力`）: `Max HP`、`Power`、`Skill`、`Speed`、`Defense`、`Resistance`、`Luck` の有界エディタを開きます（ユニットのクラス上限にクランプされます）。
  - 行 5 — **`Edit AI`**（`编辑AI`）: `AI A`（`AI1`）および `AI B`（`AI2`）の数値 ID を、各数値の横に簡潔なプリセット説明（例：`0 AtkRng` / `0 范围攻击`、`0 Pursue` / `0 主动追击`、`3 Stay` / `3 原地待命`）付きで調整します。
  - 行 6 — **`Confirm Clear Status`**（`清除状态`）: 現在の状態異常と残りターン数（例：`Poison 5` / `中毒 5`、健康時は `--`）を表示します。**`A`** を押すと解除可能な状態異常（`Poison`、`Sleep`、`Silence`、`Berserk`、`Petrify` など）を解除します。解除対象の状態異常がない場合は無効（グレー）です。
  - 行 7 — **`Back`**（`返回`）: ハブへ戻ります。
- **`Edit HP`、`Edit Stats`、`Edit AI` 内での操作:**
  - **`LEFT` / `RIGHT`**: ユニットをまだ変更せず `-1` / `+1` をプレビューします。
  - **`A`**: ハイライト中の項目のプレビュー値をユニットへ確定反映します。
  - **`R`**: ヘルプボックスを開きます。
  - **`B`**: 未確定のプレビューを破棄して `Unit Inspect` へ戻ります。
- **利用可能画面:** マップのプレイヤーフェイズおよび出撃準備マップ確認のみ（タイトル画面および出撃準備 `AtMenu` ではグレーアウト）。補足：全 4 陣営向けのフルスクリーン戦闘／能力バランス調整エディタが必要な場合は、別のオプトイン機能 [`docs/unit_stat_debug_menu.md`](../unit_stat_debug_menu.md)（`EXPANSION_UNIT_STAT_DEBUG_MENU=1`）を参照してください。

#### 6. `Convoy Inspect` (`运输队查看`)
- **機能:** 輸送隊の格納数（`CONVOY <used>/100` / `运输队 <used>/100`）を表示し、任意の有効アイテムを最大耐久で追加したり、輸送隊に格納されている全アイテムを閲覧したりできます。
- **操作:**
  - 行 0 — **`+<ID> <Item Name>`**: **`LEFT` / `RIGHT`** で有効なアイテム ID（`1..ITEM_ID_CONFIGURED_CAP`、スターター／拡張アイテムを含む。初期値は傷薬 `+6C`）を 1 つずつ移動し、**`L`** で有効アイテムを `+10` 先へスキップし、**`A`** で最大耐久のアイテムを 1 個輸送隊へ追加します（輸送隊が `100/100` で満杯の場合はログ記録付きの安全なノーオペレーションになります）。
  - 行 1 — **`View`**（`查看`）: 空のときは `View: Empty`（`查看: 空`）、格納があるときは `<slot>/<count> <Item Name>(<uses>)` を表示します。行 1 にカーソルがある状態で **`LEFT` / `RIGHT`** を押すと、何も変更せずに格納中の全スロットを閲覧できます。
  - **`R`**: 行 0 または行 1 のヘルプボックスを開きます。
  - **`B`** / **`Back`**: ハブへ戻ります。
- **利用可能画面:** マップのプレイヤーフェイズ、出撃準備 `AtMenu`、出撃準備マップ確認（タイトル画面ではグレーアウト）。

#### 7. `Flag/Chapter` (`标记/章节`)
- **機能:** 章イベントフラグの参照・切り替えおよび、次フェイズ境界で適用される一時的なターン数または赤軍／緑軍フェイズ制御オーバーライドの予約を行います。
- **上部バナー:**
  - 通常時: `C<chapter> T<turn> R:<mode> G:<mode>`（例：`C2 T1 R:CPU G:CPU` / `C2 T1 R:电脑 G:电脑`）。
  - ターン変更が予約されているとき: `C<chapter> T<current>><target>`（例：`C2 T1>2`）となり、対応するターン行が緑色で強調表示されます。
- **操作:**
  - 行 0 — **`FLAG <id>:ON/OFF`**（`标记 <id>:开/关`）: 初期値はスクラッチフラグ `39` です。**`LEFT` / `RIGHT`** で任意の有効な章フラグ ID（`1` から `GetChapterFlagBitsSize()*8 - 1`、通常は `1..39`）を選び、**`A`** で `ON` / `OFF` を切り替えます。
  - 行 1–2 — **`Apply Turn +1`** / **`Apply Turn -1`**（`回合数 +1` / `回合数 -1`）: **次フェイズ境界**で適用されるターン数オーバーライド（`current + 1` または `current - 1`）を予約します。次のフェイズ切り替え時（プレイヤーフェイズ終了時）に反映され、永続的な中断セーブや章統計のターン数は自動的にクリーンな状態を保ちます。
  - 行 3–6 — **`Apply R CPU`**、**`Apply R Block`**、**`Apply G CPU`**、**`Apply G Block`**（`红军:电脑控制`、`红军:禁止行动`、`绿军:电脑控制`、`绿军:禁止行动`）: 現在有効または予約中のモードを緑色で強調します。`Block` を選ぶと直後の当該陣営フェイズの AI 行動がスキップされ（トラップ処理は通常通り実行されます）、その後自動的に通常の AI へ復帰します。
  - **`R`**: ハイライト中の行のヘルプボックスを開きます。
  - **`B`** / **`Back`**: オーバーライドを予約せずにハブへ戻ります。
- **重要なルール:**
  - **同時に保留できるフェイズ制御オーバーライドは 1 件だけです。** `Apply Turn +1`（`C2 T1>2`）を予約した状態で続けて `Apply R Block` や `Apply Turn +1` を押しても、次のフェイズ遷移で保留中の要求が消費されるまで拒否されます。
  - **行 1–6 はマップのプレイヤーフェイズ専用です:** 出撃準備画面（`AtMenu` またはマップ確認）では行 1–6 がグレーアウト（`MENU_DISABLED`）になり、行 0（`FLAG`）のみ利用可能です。

#### 8. `RNG Inspect` (`RNG查看`)
- **機能:** 現在の最初の RNG シードワードを上部バナー（`RNG SEED <XXXX>` / `随机种子 <XXXX>`）に表示し、RNG を決定論的なデバッグシード（`0x1EE7C0DE`）へ再シードできます。
- **操作:** **`Confirm Reseed`**（`重设随机数`）で **`A`** を押すと即座に再シードされ、**`R`** でヘルプボックスを表示、**`B`** / **`Back`** で RNG 状態を変更せずにキャンセルします。

#### 9. `Save State` (`保存状态`)
- **マップ画面および出撃準備画面（読み取り専用インスペクタ）:**
  - 通常は上部バナーに `Title Only (S:<N>)` / `仅标题画面 (S:<N>)` を表示し、揮発性 RAM セーブフィクスチャが有効で SRAM 書き込みがブロックされている場合は `Save Blocked` / `禁止保存` を表示します。**`Back`**（`返回`）とヘルプボックス用の **`R`** のみを提供し、SRAM へ書き込むことは決してありません。
  - `<N>` のステータスコードは `enum SaveCompatState`（`include/save_format.h`）に対応します：`0` = 空／消去済み SRAM、`1` = レガシー／原作セーブ（拡張メタデータなし）、`2` = ヘッダ破損、`3` = メタデータ破損、`4` = 現行互換ビルド、`5` = 移行可能な旧形式、`6` = 未対応の新形式、`7` = 設定非互換エポック。
- **タイトル画面（揮発性 RAM フィクスチャローダ）:**
  - 既存の任意の SRAM セーブスロット（`Game 0`、`Game 1`、`Game 2`、または `Suspend` / `最新中断`）を**揮発性 RAM 上のみ**でテストでき、SRAM 書き込みを厳格にブロックするため実際の `.sav` ファイルは一切書き換わりません：
    1. コピー元スロット（`Game 0`–`Game 2` または `Suspend`）を選択します。
    2. プレビュー画面での任意の上書き：**`Clears:`**（`通关次数:`）で **`A`** を押すと `0..12` を循環し、**`Name:`**（`军师名:`）で **`A`** を押すと `Fixture`（`测试`）と `Keep`（`保留`）を切り替えます。
    3. **`Arm RAM`**（`准备临时数据`）を選択します。
    4. 最終確認画面で **`L + R`** を押しながら **`Run RAM`**（`从RAM继续`）上で **`A`** を押して揮発性コピーから起動します（安全ガードのため通常の `A` 単押しは意図的に拒否されます）。
    5. ソフトリセット（`A + B + START + SELECT`）または再起動で揮発性フィクスチャは解除され、通常セーブが再び有効になります。契約の詳細は [`docs/debug_save_fixtures.md`](../debug_save_fixtures.md) を参照してください。

#### 10. `Music Preview` (`BGM查看`)
- **機能:** サウンドルームカタログから楽曲を閲覧・試聴でき、閉じると直前の BGM（または無音）を自動的に復元します。
- **上部バナー:** `BGM <index>/<total> (#<hex song ID>)` が閲覧に合わせてリアルタイムに更新されます。
- **操作:**
  - **`LEFT` / `RIGHT`**: 有効なサウンドルーム楽曲を循環します。
  - **`A`**: メニューを閉じずに表示中の楽曲の試聴を開始します。
  - **`R`**: ヘルプボックスを開きます。
  - **`B`** / **`Back`**: 試聴を停止し、前の楽曲を復元してハブへ戻ります。

#### 11. `Unit Stat Editor` (`能力编辑器` / `能力エディタ`)
- **機能:** ハブをきれいに閉じ、統合された全 4 陣営（青／赤／緑／4P）フルスクリーン RAM 能力エディタ（[`docs/unit_stat_debug_menu.md`](../unit_stat_debug_menu.md)）を開きます。マップ上で直接 **`SELECT + A`** を押して開くこともできます。
- **利用可能画面:** `EXPANSION_UNIT_STAT_DEBUG_MENU=1` のマップ・プレイヤーフェイズのみ（すべての `MODERN_CONFIG=debug` ビルドでデフォルト有効。タイトル画面、出撃準備画面、または明示的に `EXPANSION_UNIT_STAT_DEBUG_MENU=0` を指定した場合はグレーアウト）。

#### 12. `Face Viewer` (`顔グラ表示` / `头像查看`)
- **機能:** 実際の `StartFace`、`FaceMouth`、`FaceBlink` エンジン Proc を用いて、すべての有効な 96×80 キャラクター顔グラフィック（クラスカードは自動除外）をライブのまばたき・口パクアニメーション付きで閲覧します。ゲーム状態や SRAM は一切変更しません（[`TC-DEBUGTOOLS-FACE-VIEWER-001`](../test-cases/debugtools.md#tc-debugtools-face-viewer-001-browse-full-96x80-portraits-with-live-eye-blink-and-talking-mouth-animation)）。
- **操作:**
  - **`LEFT` / `RIGHT`**: 有効な顔グラフィックを `-1` / `+1` ずつ循環移動。
  - **`L` / `R`**: `-10` / `+10` ずつ移動。
  - **`A`**: 口パクモードを切替（`Talk`、`Smile+T`、`Closed`、`Smile`）。
  - **`UP` / `DOWN`**: 目モードを切替（`Auto`、`Open`、`Half`、`Closed`、`Wink`）。
  - **`START`**: 即時まばたき（`Wink` モードではウインク）を再生。
  - **`SELECT`**: 左右反転を切替（`Normal` / `Flipped`）。
  - **`B`**: 顔グラフィック表示を閉じ、`PAL_OBJ(8)` および表示制御を復元してハブ 2 ページ目へ戻る。
- **利用可能画面:** すべての `MODERN_CONFIG=debug` ビルドにおけるタイトル画面・出撃準備画面・マップのプレイヤーフェイズ（`MODERN_CONFIG=release` およびアーカイブビルドでは完全にコンパイル除外され、SRAM 影響ゼロ）。

#### 13. `Clear Chapter` (`章クリア` / `直接过关`) およびマップメニュー `クリア` (`Clear` / `过关`)
- **機能:** 勝利フラグ（`EVFLAG_WIN` + `EVFLAG_HIDE_BLINKING_ICON`）を即座に立てて `CallEndEvent()` を実行し、章本来のクリアイベント（ストーリー／ダンジョンは `endingSceneEvents`、遭遇戦は `EventScr_SkirmishCommonEnd`）へ直接遷移します。手動プレイテスト時に各マップを毎回手動クリアせず、章クリア後のストーリーや選択肢・次章遷移を連続検証できます（[`TC-DEBUGTOOLS-WIN-CHAPTER-001`](../test-cases/debugtools.md#tc-debugtools-win-chapter-001-one-click-chapter-victory-from-map-menu-and-debug-tools-hub)）。
- **入口と操作:**
  - **マップメニュー（プレイヤーフェイズ中に空きマスまたは行動済みユニット上で `A`）:** 終了（`End`）直上の **`Clear`**（`过关` / `クリア`）を選び、**`R`** でヘルプを表示、**`A`** で即座に章勝利イベントを開始します。遭遇戦・ダンジョン等で他の表示項目が GBA 20 タイル上限（9 行）をすでに満たしている場合は表示崩れ防止のためマップメニュー側のみ自動的に非表示となり、下のデバッグハブ入口から実行できます。
  - **デバッグハブ（`SELECT + R` → 2 ページ目 → 6 行目）:** **`Clear Chapter`**（`直接过关` / `章クリア`）で **`A`** を押すとハブをきれいに閉じて同じ勝利シーケンスを起動します。
- **プロジェクト拡張点:** コアは `SetFlag(EVFLAG_WIN)` / `CallEndEvent()` 直前に呼ばれる弱シンボルフック `int DebugTools_PrepareChapterVictory(int chapterIndex)` を提供します。Restoration of Grado の第 11 章・第 15 章のように終了イベント内で護衛／輸送条件を再検証するキャンペーンは、これを上書きして前提条件を満たした上で本来の終了イベントへ入れます。
- **利用可能画面:** 青軍プレイヤーフェイズの戦闘マップ上のみ有効（タイトル画面・出撃準備画面・通信闘技場・敵／友軍フェイズ・イベント実行中は無効）。`MODERN_CONFIG=release` およびアーカイブビルドでは完全にコンパイル除外されます（リリース／アーカイブ影響 `0` バイト、セーブ形式変更なし）。

### 5. 診断ビュー: `State` (`状态`) および `Engine` (`系统`)

デバッグハブのルートメニュー内で **`L`** または **`R`** を押すと、2 つの読み取り専用ライブ診断ページへ切り替わります。カーソルは **`Refresh`**（`更新`）から開始するため、いつでも **`A`** で再取得でき、**`B`** / **`Back`**（`返回`）で終了できます。

- **`State`（`状态`）の各行:**
  - 行 0: `CTX <TITLE|MAP|PREP> CLK <frames>`（`场景 … 时钟 …`）
  - 行 1: `CH <id> T <turn> <PLAYER|ENEMY|NPC>`（タイトル画面では `CH N/A` / `章节 不可用`）
  - 行 2: `W <weather> F <fog> XY <x>,<y>`（タイトル画面では `W N/A` / `天气 不可用`）
  - 行 3: `U <slot> C <charId> J <classId>`（カーソル下にユニットがいない場合は `U N/A` / `单位 不可用`）
  - 行 4: `HP <cur>/<max>`（カーソル下にユニットがいない場合は `HP N/A` / `生命 不可用`）
  - 行 5: `RNG <w0> <w1> <w2>`（16 ビット RNG 状態ワード 3 つすべてを 16 進で表示）
- **`Engine`（`系统`）の各行:**
  - 行 0: `PROC <live proc count> EVENT <0|1>`（`进程 … 事件 …`）
  - 行 1: `ACT <registered actions> LOG <retained>/8`（`操作 … 日志 …`）
  - 行 2: `WRITES <total log events>`（`写入 …`）
  - 行 3: `LAST LOG <event code>`（`末日志 …`）
  - 行 4: `ASSERT <non-fatal assert count>`（`断言 …`）
  - 行 5: `LAST ASSERT <assert code>`（`末断言 …`）

### 6. クイックトラブルシューティング＆FAQ

- **`Apply Turn +1` を押したのにターン数がすぐ変わらないのはなぜですか？**
  ターン数および陣営のオーバーライドは**次フェイズ境界**に対する要求です（`TC-DEBUGTOOLS-PROTOTYPE-002`）。`Flag/Chapter` をもう一度開いてバナーに `C<ch> T<cur>><target>` と表示され該当行が緑色になっていることを確認し、プレイヤーフェイズを終了（`End` / `结束`）すると反映されます。なお、1 ターン目に `Turn +1`（`T1>2`）を予約した場合、赤軍／緑軍は 2 ターン目として動作し、通常の緑→青フェイズ遷移でさらに 3 ターン目へ進みます。
- **`Apply Turn +1` を押した直後に `Apply R Block` がブザー音で拒否されるのはなぜですか？**
  フェイズ制御要求は一度に 1 件しか予約できません。保留中のターン数オーバーライドがフェイズ切り替えで実行されるまで待ってから陣営ブロックを予約してください。
- **マップ上で `Save State` が `Title Only (S:4)` と表示されるのはなぜですか？**
  揮発性 RAM セーブフィクスチャの読み込みはタイトル画面からのみ安全です。マップ／出撃準備画面でも、`Save State` は稼働中の SRAM 互換性コード `(S:<N>)` を読み取り専用で検査します。
- **`Convoy Inspect` でアイテムを追加したのに、カスタムプロジェクトの章でゲーム内の `Supply` / `Convoy` が使えないのはなぜですか？**
  `Convoy Inspect` はエンジンの輸送隊配列へ直接アイテムを追加しますが、派生プロジェクト（例：Restoration of Grado 第 1 章）では意図的に後の章までゲーム内の輸送隊コマンドをロックしている場合があります。格納済みアイテムはいつでも `Convoy Inspect` 内の行 1（`View`）で確認できます。
- **全陣営対応のフルスクリーン・ユニット能力バランス調整メニューはどこにありますか？**
  それは別のオプトインのコンパイルフラグ（`EXPANSION_UNIT_STAT_DEBUG_MENU=1`、ライブマップメニューから開く）です。[`docs/unit_stat_debug_menu.md`](../unit_stat_debug_menu.md) を参照してください。

---

## ファイル一覧

| ファイル | 役割 |
| --- | --- |
| `include/expansion_debugtools.h` | 公開契約：設定ゲート、タイトル／マップ／出撃準備ホットキーマスク＋コンパイル時衝突ガード、登録 API、保留要求／ブート時抑制 API、`struct DebugToolsProbe` |
| `src/debugtools_registry.c` | レジストリ記憶域、ハブメニュー構築／診断、タイトル／マップ／出撃準備ホットキー判定、`gDebugToolsProbe` |
| `src/debugtools_launcher.c` | 組み込み「Fast Boot: Chapter 2」アクション、ブート時抑制オブザーバ、およびソース互換の第 4 章初期化エイリアス |
| `src/debugtools_selector.c` | 組み込み ID-4 章／遭遇戦サブメニュー、メタデータ由来のターゲット列挙、型付き単発要求、および遅延ライブマップ／出撃準備 GameControl ハンドオフ |
| `src/debugtools_actions.c`（スライス 2 ＋ 課題 #599） | 組み込み天候／索敵アクション：コンテキストガードと `R` ボタンのヘルプボックスを備え、`SetWeather()` と `UpdateMapViewWithFog()` を直接呼び出す自己完結型の有界 1 項目サブメニュー（`ProcScr_DebugMonitor` 依存なし、`src/bmdebug.c` は未変更のまま） |
| `src/titlescreen.c` | タイトル画面ホットキー呼び出し箇所（`Title_IDLE`）。また、遅延アロケータ解放がセッション所有権を手放す前、ハブの MenuProc 終了後に保留中の起動要求を検出 |
| `src/playerphase.c`（スライス 2） | マップフェイズのホットキー呼び出し箇所：`PlayerPhase_MainIdle` は先頭文で `DebugTools_MapHotkeyCheck()` を呼び出し、ハブが有効な間は即座にリターン |
| `src/prep_menuproc.c`（課題 #583） | メイン出撃準備メニュー／出撃準備マップメニューのホットキー呼び出し箇所：`PrepMenu_CtrlLoop` は有効なハブをガードし、待機時（`!proc->do_help && !CheckInLinkArena() && (gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN)`）に素の `R`/`A`/`B`/`START` 処理より先立って `DebugTools_PrepHotkeyCheck()` を呼び出し、ハブ終了時に `AtMenu` / `PrepMapMenu` をきれいに再描画 |
| `src/prep_sallycursor.c`（スライス 2） | 出撃準備マップ確認のホットキー呼び出し箇所：`PrepScreenProc_MapIdle` は有効なハブをガードし、`DebugTools_PrepHotkeyCheck()` を呼び出してハブ有効中は即座にリターン |
| `src/gamecontrol.c` | `GameControl_PostIntro` が保留要求を厳密に 1 回だけ消費し、実際の決定論的起動を実行 |
| `src/bm.c`、`src/playerphase.c`、`src/soundwrapper.c` | フェイズ毎の自動中断セーブ呼び出し（`BmMain_SuspendBeforePhase`、`PlayerPhase_Suspend`）およびサウンドルーム解放書き込み（`UnlockSoundRoomSong`）に対する狭い単発ブート時抑制ガード |
| `tools/gba-playtest/scenarios/debugtools-hub-modern-{debug,release}.json` | スライス 1 のタイトルハブ・プレイテストシナリオ（入力スクリプト＋プローブ期待値） |
| `tools/gba-playtest/scenarios/debugtools-map-hub-modern-debug.json`（スライス 2） | ライブマップフェイズ・ハブシナリオ：実際に操作可能な第 2 章マップ上でマップ用マスクによりハブを開き、天候→索敵を操作し、ハブ終了後もマップが操作可能なままであることを実証 |
| `tools/gba-playtest/scenarios/debugtools-{map,prep}-hub-modern-release.json`（スライス 2） | 両新規ホットキーがコンパイル除外されていること（`gDebugToolsProbe` が全ゼロ維持）をライブのオープニング・ワールドマップ上で実証するリリースミラー — 意味論的な `gPlaySt`/カーソル進行プローブのみ、フレームバッファオラクルなし |
| `tools/gba-playtest/fingerprints/debugtools-{hub,map-hub,prep-hub}-modern-{debug,release}.json` | 上記シナリオのキャプチャ済みフィンガープリント |
| `src/debugtools_diag.c`（クロージャ） | 診断基盤：有界ログリング（`DebugTools_LogEvent`/`GetLogEntry`/`GetLogCount`）および非致命アサート記録（`DEBUGTOOLS_ASSERT`/`DebugTools_RecordAssertFailure`） |
| `src/debugtools_tools.c`（クロージャ ＋ 課題 #125/#128） | 5 つの有界検証済みツール。Unit Inspect は稼働中カーソル対象を解決し型付き HP／能力／AI／状態編集を公開。Convoy Inspect、Flag/Chapter、RNG Inspect は課題 #11 の契約を維持。Save State は隔離されたタイトル専用の揮発性フィクスチャ手順のみを追加 |
| `src/gamecontrol.c`（課題 #123） | `GameControl_PostIntro` が検証済みの型付きセレクタ要求を消費し、一時的な章／遭遇戦状態のみを生成し、起動時書き込み抑制を武装し、要求の由来に応じて直接ルートまたは明示的な第 4 章互換ルートを選択 |
| `tools/gba-playtest/scenarios/debugtools-selector-{chapter,skirmish}-modern-debug.json` | タイトル起点の第 4 章およびライブマップ起点の第 4 章遭遇戦ルート（厳密 1 回の要求／消費／ハンドオフ、操作可能な遷移先、および前後バイト一致の SRAM ハッシュを含む） |
| `tools/gba-playtest/scenarios/debugtools-selector-modern-release.json` | 同一入力のリリースミラー：セレクタ／アクション／要求／ハンドオフ動作および非公開セレクタ状態シンボルが省略され、未変更のモダン release デバッグツールプローブがゼロのままであることを実証 |
| `src/debugtools_music.c`（課題 #126） | 組み込み ID 10：権威ある楽曲ナビゲーション、ローカライズ曲名、単一の型付きプレビュー所有者、厳密な復元、テレメトリ、および強制クリーンアップ |
| `tools/gba-playtest/scenarios/debugtools-ch4-prep-positive-modern-debug.json`（クロージャ ＋ 課題 #583） | ライブ出撃準備画面到達（debug 専用）：第 4 章ワールドマップ遷移＋実際の `PREP` オペコードによりライブのメイン出撃準備メニュー（`AtMenu` / `PrepMenu_CtrlLoop`）およびライブ出撃準備マップ確認（`PrepScreenProc_MapIdle`）の両方へ到達し、それぞれで統合 `SELECT+R` 出撃準備ホットキーを発火。`prepScreenObservedCount` の `0->1->2->3->4`、冪等な再入、`gBmSt.lock` の `2->3->2->1`、および終始 `PLAY_FLAG_PREPSCREEN` が維持されることを実証。ゲート：`expansion-modern-debugtools-prep-check` の DEBUG 分岐 |
| `tools/gba-playtest/tests/test_debugtools_registry.py` ＋ `tools/gba-playtest/tests/c/*.c` | ホストテスト（下の「ホストテスト」参照） |

この機能は意図的に `src/bmdebug.c`、`src/uidebug.c`、`src/menu_def.c` に**一切手を加えません** — それらの休眠ツールは到達不能のまま維持され、`src/debugtools_actions.c`（課題 #599 で更新）、`src/debugtools_diag.c`、および `src/debugtools_tools.c` は既存のエンジンヘルパーのみを呼び出します（`SetWeather`、`UpdateMapViewWithFog`、`SetUnitHp`、`UnitCheckStatCaps`、`ChangeUnitAi`、`SetUnitStatus`、`AddItemToConvoy`、`SetFlag`/`ClearFlag`、`SetLCGRNValue`、`ClassifySramSaveCompat` 等 — 下の「5 つの有界検証済みツール」を参照）。

## 設定ゲート

`FE8_EXPANSION_DEBUGTOOLS_ENABLED` は課題 #8 自身の `FE8_EXPANSION_DEBUG`/`NDEBUG` 規約をそのまま踏襲しています：

```c
#ifndef FE8_EXPANSION_DEBUGTOOLS_ENABLED
#define FE8_EXPANSION_DEBUGTOOLS_ENABLED FE8_EXPANSION_DEBUG
#endif
```

- サポート対象のモダン **debug** ビルド（`MODERN_CONFIG=debug`、`-DNDEBUG` なし、`FE8_EXPANSION_DEBUG=1`）ではデフォルトでこのサブシステムが有効になります。
- サポート対象のモダン **release** ビルド（`MODERN_CONFIG=release`、`-DNDEBUG`、`FE8_EXPANSION_DEBUG=0`）では無効になります：`src/debugtools_registry.c`/`src/debugtools_launcher.c`/`src/debugtools_music.c` 内の全関数は `#else /* !FE8_EXPANSION_DEBUGTOOLS_ENABLED */` の下で自明な無効時スタブとしてコンパイルされ、ハブメニュー表（`gDebugToolsHubMenuDef`）、すべてのハブ内部 static 関数、およびランチャーのアクション本体は実行時に到達不能なだけでなく**リンク結果に一切存在しません**。リンク済みリリース ELF に対する `nm`（`DebugToolsHub_*`/`gDebugToolsHubMenuDef`/`DebugToolsLauncher_*`/`DebugToolsMusic_*`/型付きプレビュー所有者・一時サウンドヘルパー・セレクタ各シンボルが存在しないこと）および同等のホストコンパイル検証（`test_registry_disabled_path_behavior_and_symbol_omission`）で確認されています。
- アーカイブ agbcc 経路では `FE8_ARCHIVAL_BUILD` の下でサポート対象サブシステムを除外します。課題 #123、#125、および #126 はアーカイブ経路に対してランタイム動作やバイト一致要件を追加しません。

`gDebugToolsProbe`（下の「プレイテスト用プローブ面」を参照）が唯一の例外です：モダン debug と release の両ビルドで常にリンクされるため、リリースシナリオ側で実行全体を通して全ゼロであることをアサートできます。

## 登録 API

既存の `MenuProc`/`MenuItemDef` エンジン（`include/uimenu.h`、`src/uimenu.c`）を置き換えるのではなく、そのまま適合させます：

- `MENU_ITEM_MAX` は 11 であり、`StartMenuCore` は `MenuProc::menuItems` への追記時に**境界チェックを行いません** — 12 個目の有効項目を書き込むと隣接する `MenuProc` フィールドを破壊します。高さ 20 タイル（`160px`）の GBA 画面では、すべてのデバッグツールメニューウィンドウは行 `0..1` に配置された専用の不透明 2 タイルステータスバナー直下の `rect.y = 2` から開始するため（`header_bottom_tile = 1 <
  item0_top_tile = 3`）、各ハブページは最大でも `DEBUGTOOLS_HUB_PAGE_ACTION_MAX`（7）個のアクション＋ Back/Exit（8 有効行 -> 18 タイル、行 `2..19`）しか描画せず、ヘッダ重なりゼロ・縦方向オーバーフローゼロを保証しつつ 11 スロット中 3 スロットを安全マージンとして残します。組み込み 1–7 が 1 ページ目、組み込み 8–13 が 2 ページ目、コントリビューター項目（存在する場合）が 3・4 ページ目を占め、`R`（次へ）または `L`（前へ）でアクションページと簡潔な 6 行の State/Engine 診断ページを循環します。`ProcessMenuSelectInput()` は意図的に `onRPress` の戻り値を無視し、そのコールバック後も `Menu_OnIdle()` が現在の `MenuProc` を使い続けます。そのためハブは `onRPress`/`onIdle` 内で移動先ページを記録して遷移 Proc を予約し入力を凍結するだけにとどめ、現在のディスパッチャ呼び出しが返った後に Proc 先頭の yield で安全な地点へ到達してから旧メニューを終了し、所有する `18x20` の `BG0`/`BG1` 領域をクリアして次ページを開始します。`onRPress` から同期的に `EndMenu()` を呼ぶことは決してありません。
- コントリビューターは `DebugTools_RegisterAction()` のみを通じて登録し、エンジン所有の `const MenuItemDef` テーブルを直接編集することはありません。ハブを開くたびに現在のレジストリページから RAM 常駐の `MenuItemDef` アダプタ（`sHubMenuItemDefs`、サイズ `DEBUGTOOLS_HUB_MENU_SLOTS = 11`）が再構築されます。組み込みアクション、Back/Confirm 行、転送進捗、およびステータス診断は `en`/`ja`/`zh-Hans` 向けの安定した拡張メッセージ ID を解決し、CJK 診断では UTF-8 対応のシステムテキストレンダラを使用します。ID 1–13 は予約済みの組み込み ID であり非公開の組み込み登録経路からのみ登録できるため、コントリビューター制御の ID によってローカライズ済みラベル参照が選択されることはありません。コントリビューター ID は明示的に 14–65535 に制限され、従来の生文字列 ABI／描画経路を維持します。
- 配列は毎回の再構築前に完全にゼロクリアされるため、最初の未使用スロット（およびそれ以降すべて）が全ゼロの `MenuItemsEnd` として読み取られます — これはまさに `StartMenuCore` の走査ループを停止させる番兵です。予約済みの Back エントリは常にそのページに表示される最後のアクション直後に書き込まれ、終端番兵は Back の次のスロットに置かれます。
- 記憶域は 2 つの固定サイズ EWRAM 配列です：不変 ID の組み込みスロット 13 個（`DEBUGTOOLS_BUILTIN_ACTION_MAX`）と公開コントリビュータースロット 9 個（`DEBUGTOOLS_CONTRIBUTOR_ACTION_MAX`）です。`DEBUGTOOLS_ACTION_MAX` は両者を合わせたイントロスペクション容量（22）です。追加されたコントリビューター／ページ状態は既存の EWRAM レイアウト末尾にリンクされるため、公開プローブや後続ランタイム状態は既存のアドレスを維持します。ヒープ割り当てはありません。
- 組み込み記憶域は ID インデックス方式で、ID `N` は常にスロット `N-1` を占めます。イントロスペクションは疎なスロットを ID 昇順に走査するため、どの公開組み込み初期化関数（`DebugTools_RegisterBuiltinActions`、`DebugTools_RegisterWeatherFogActions`、`DebugTools_RegisterChapter4PrepAction`、`DebugTools_RegisterExtendedToolActions`、`DebugTools_RegisterMusicPreviewAction`、`DebugTools_RegisterFaceViewerAction`、または `DebugTools_RegisterWinChapterAction`）が最初に呼ばれても組み込み項目は ID／メニュー順 1–13 を保ちます。したがって Weather と Fog は常にハブ行インデックス 1 と 2 のままです。任意の初期化関数を再実行しても現在の件数・結果・ラベル・コールバックを保持する成功ノーオペレーションになります。コントリビューター項目は専用ページ上で追記登録順に続きます。

### 結果コード

`DebugTools_RegisterAction()` は常に `enum DebugToolsResult` のいずれかを返し、登録失敗が黙殺されることはありません：

| コード | 意味 |
| --- | --- |
| `DEBUGTOOLS_OK` | 登録成功 |
| `DEBUGTOOLS_ERR_DISABLED` | サブシステムがコンパイル除外されている（リリースビルド） |
| `DEBUGTOOLS_ERR_INVALID_ACTION` | アクションポインタ、`label`、または `onSelected` が `NULL` |
| `DEBUGTOOLS_ERR_DUPLICATE` | `id` または `label` がすでに登録済み |
| `DEBUGTOOLS_ERR_CAPACITY_FULL` | 9 スロットのコントリビューター記憶域（または非公開組み込み記憶域）が満杯 |
| `DEBUGTOOLS_ERR_ALREADY_ACTIVE` | ハブがすでに開いている状態で `DebugTools_OpenHub()` が呼ばれた |
| `DEBUGTOOLS_ERR_ID_INVALID`（クロージャ） | `action->id == 0`（予約／未初期化に見える番兵値。出荷済みアクションはすべて ID 1–13 を使用） |
| `DEBUGTOOLS_ERR_LABEL_INVALID`（クロージャ） | `label` が空（`""`）または `DEBUGTOOLS_LABEL_MAX_LENGTH`（24）を超過 |
| `DEBUGTOOLS_ERR_ID_RESERVED` | 公開コントリビューターが組み込み ID 1–13 を要求した（有効なコントリビューター ID は 14–65535） |
| `DEBUGTOOLS_ERR_TEXT_CAPACITY` | アクティブフォントが最大ハブ／ステータス 1 回分の割り当てを収容できない |

追加されたクロージャ用コードはすべて `enum DebugToolsResult` の**末尾**に追記されており、既存のすべての名前付き値が元の整数値を維持します — 複数のシナリオ JSON ファイルが `gDebugToolsProbe.lastRegisterResult` を生の整数値でプローブしているため、既存値の番号変更は一切許されません。ラベル検証はポインタ自体以外のバイト列をコピー・保持しません（`src/debugtools_registry.c` の `sContributorActions[sContributorActionCount] = *action` は引き続きポインタのみを格納します）— コントリビューターは静的／永続記憶域期間を持つラベルを渡す責任を負い（このコードベースの全アクションは通常の C 文字列リテラルを使用しておりすでに満たしています）、長さ制限は C89 が実行時に検証できる寿命チェックではなく描画／ポリシー契約です。両新規コードのホスト実行証明（ちょうど `DEBUGTOOLS_LABEL_MAX_LENGTH` 文字のラベルは受理し、1 文字超えると拒否する厳密境界を含む）については `tools/gba-playtest/tests/c/debugtools_registry_label_validation_driver.c` を参照してください。

`DebugTools_GetLastRegistrationResult()` は常に直前の呼び出し結果を反映します。`gDebugToolsProbe.lastRegisterResult` もプレイテストプローブ用に同じ値を反映します。

有効な公開コントリビューター登録が受理される前に、組み込み項目はメニュー／ID 順 1–13 で厳密に 1 回だけ初期化されます。そのため初回のハブオープン前に行われたコントリビューター呼び出しが組み込みスロットを占有し、後から別のコールバックを保持したままその組み込み項目のローカライズ済みラベルを乗っ取ることはできません。最初の有効なコントリビューター ID（14 以上）は成功し、文書化された 9 個のコントリビュータースロットすべてが 13 個の組み込み項目すべてと共存でき、10 人目のコントリビューターのみが `DEBUGTOOLS_ERR_CAPACITY_FULL` を受け取ります。

## テキストアロケータのライフサイクル

`StartMenuCore()` は有効な各行について `InitText(&item->text, rect.w - 1)` を呼び出し、`InitText` はアクティブフォントの `chr_counter` を単調増加させます。かつてのデバッグハブはハブ終了前に各サブメニューを開始し、サブメニューの `onEnd` から新しいハブを再オープンしていたため、ハブ→サブメニュー→ハブの反復によって割り当てが無限に蓄積していました。

デバッグ所有の各 `StartOrphanMenu()` の直前で、`DebugTools_StartOwnedMenu()` は行割り当てを所有することになる正確なアクティブフォント、割り当て前の `chr_counter`、および後から復元すべきアクティブフォントを捕捉します。これは `StartMenuCore()` の行割り当てと同期し、メニュー Proc が `MenuDef::onInit` に到達する前に行われるため、コントリビューターのサブメニューが `onInit` 内で `gActiveFont` を切り替えても、すでに割り当て済みの行をどのフォントが所有しているかは変わりません。

サブメニューを選択すると `gProcScr_DebugToolsMenuTransition` が起動し、Back は `onEnd` から同じヘルパーを起動します。R によるページ送りも同じ遷移を起動しますが、通常の `MENU_ACT_END` 選択とは異なり依然生存しているハブポインタを保存してメニューを凍結し、先頭の `PROC_YIELD` の後にのみ遷移 Proc が `EndMenu()` を呼び出すようにします。その後、遷移 Proc は捕捉した行所有者フォントのカウンタのみを巻き戻し、別操作として捕捉したアクティブフォントを復元してから次のメニューを開始します。コントリビューターの `onInit` 後にたまたまグローバルに設定されているだけのフォントを巻き戻したり、その無関係なフォントのカウンタを上書きしたりすることは決してありません。最終的な Back もセッションガードを解放する前に同じ遅延経路を使用します。生存中の Text が早期に巻き戻されることはなく、タイトル／マップ／出撃準備の入力ガードはサブメニュー中および 1 フレームの遷移中も維持されます。

デフォルトの BG フォントにはタイル `0x80` からタイルインデックス `0x3FF` まで 448 アロケータ列の空きがあります（テキスト 1 列あたり 8x8 タイル 2 枚）。最大のハブページ 1 枚は 7 アクション＋ Back で `8 * 17 = 136` 列を使用し、ローカライズ済みステータスバナーが 17 列を加えるため、検査される最悪ケース予算は `DEBUGTOOLS_HUB_TEXT_ALLOC_BUDGET = 153` 列となります。現在のベースラインにこの予算を足すとアクティブフォントの容量を超える場合、オープンは `DEBUGTOOLS_ERR_TEXT_CAPACITY` で拒否されます。通常の `DebugTools_OpenHub()` はすべて表示所有者セッション（`DebugToolsDiagnostics_BeginSession()`）を開始します：タイトル画面では `BG0`/`BG1` の UI フレームとテキストタイルを未使用の上位 VRAM（`0x06008000..0x0600F7FF`）へ隔離し、未変更のタイトルレイヤを `BG2`/`BG3` に表示したまま終了時に全タイトルレジスタ・パレット・マップを復元します。マップおよび出撃準備マップ確認では `PlayerPhaseSideWindows()` をきれいに終了・再開することで、サイドウィンドウのフォント／顔グラフィック VRAM（`0xF0..0x17F`）が決して破損しないようにします。ホストテストは全 19 件の登録を埋め、全ページを遷移し、64 回のハブ→サブメニュー→ハブ／ページ切り替えサイクルを実行して、再オープンした各ページが毎回同じ 153 列のピークへ収まり、最終クリーンアップで元のベースラインへ戻ることを実証します。

### コントリビューターのサブメニュー契約

独自の `MenuDef` を必要とするコントリビューターアクションは、`include/expansion_debugtools.h` の公開ハンドオフペアを使用しなければなりません。アクションコールバックから `StartOrphanMenu` を直接呼び出すことは、アロケータ／セッション所有権を迂回するためサポート対象外です：

```c
static struct Font gMyDebugFont;

static void MyDebugSubmenu_OnInit(struct MenuProc* menu)
{
    (void)menu;
    SetTextFont(&gMyDebugFont);
    /* Any gMyDebugFont allocations remain contributor-owned. */
}

static void MyDebugSubmenu_OnEnd(struct MenuProc* menu)
{
    DebugTools_ReturnToHubAfterMenuEnd(menu);
}

static u8 MyDebugAction_Selected(struct MenuProc* menu, struct MenuItemProc* item)
{
    (void)item;

    MyDebugSubmenu_BuildMenuItems();
    DebugTools_QueueSubmenuTransition(menu, &gMyDebugSubmenuDef);

    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}
```

アクションは `MENU_ACT_END` を含む結果を返す**前**にサブメニューを予約しなければなりません。この予約済み所有権マーカーによりハブの通常の `MenuDef::onEnd` が最終クリーンアップをスキップするため、生存中のハブ `Text` が早期に巻き戻されることはありません。サブメニュー自身の `MenuDef::onEnd` では `DebugTools_ReturnToHubAfterMenuEnd` を呼び出す必要があります。これによりサブメニューオブジェクトが消滅するまで 1 yield 待機し、同一の有界行割り当てスコープを回収し、`MyDebugSubmenu_OnInit` より前にアクティブだったフォントを復元して、セッション／再入ガードを解放せずにハブを再オープンします。`gMyDebugFont.chr_counter` はリセットしないため、そのフォントから意図的に行った割り当ての管理責任はコントリビューター側にあります。無効ビルドでは不活性スタブが公開され、有効なデバッグセッション外での呼び出しは安全なノーオペレーションになります。

### イントロスペクション

`DebugTools_GetRegisteredCount()` / `DebugTools_GetRegisteredAction(index)`（境界チェック付き、`[0, count)` 外では `NULL`）は結合された並びを公開します：先頭に 10 個の組み込み項目、続いて登録順のコントリビューター項目です。

## 診断と視覚的フィードバック

登録／入力の失敗は黙殺されません：`DebugToolsHub_ShowDiagnostics()` は既存のオンスクリーン・デバッグフォント（`SetupDebugFontForBG`/`PrintDebugStringToBG`、`src/fontgrp.c` — 休眠デバッグメニューで実績済みの同一機構）を再利用し、直前の登録結果が `DEBUGTOOLS_OK` でない場合は `"DBGTOOLS ERR <code>"` を、コントリビューターが存在する場合は件数／ページ形式 `"DBGTOOLS <n>/18 <page>/2"` を描画します。組み込みのみのプロファイルでは既存の `"DBGTOOLS 9/9"` 行を維持します。完全な `mgba_printf`/AGB プリントプロトコル実装はこのスライスには広すぎると判断され明示的に先送りされており（下の「残余の課題 #11 スコープ」参照）、当面はこの画面表示行が常時可視なフィードバック機構として維持されます。

## タイトル画面のハブ・ホットキー

このスライスにおけるグローバルなハブ入口経路は厳密に 1 箇所です：タイトル画面専用の単一待機呼び出し箇所である `Title_IDLE`（`src/titlescreen.c`）が毎フレーム 1 回 `DebugTools_TitleHotkeyCheck()` を呼び出します。デフォルトマスクは `SELECT_BUTTON | R_BUTTON` であり、`FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK` で上書き可能です：

```c
#ifndef FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK
#define FE8_EXPANSION_DEBUGTOOLS_HOTKEY_MASK (SELECT_BUTTON | R_BUTTON)
#endif
```

コンパイル時ガードレール（誤った上書きがそのまま出荷されないよう、リリースビルドを含め無条件に `#error` で検査）：

- `0` であってはなりません。
- `L_BUTTON | R_BUTTON | A_BUTTON | B_BUTTON`（`SoftResetIfKeyComboPressed`、`src/hardware.c` が毎フレーム検査する既存のソフトリセット入力）と完全一致してはなりません。
- `A_BUTTON | B_BUTTON | SELECT_BUTTON | START_BUTTON`（もう一つの既存ソフトリセット入力）と完全一致してはなりません。

ホットキーは入力コンボが*成立したフレーム*に厳密に 1 回だけ発火します（全ビットが押されている状態で少なくとも 1 ビットが新規押下された瞬間）— 押し続けている毎フレームで発火するわけではありません。リリースビルドでは入口自体が不可能です：サブシステム無効時、`DebugTools_TitleHotkeyCheck()` は空スタブ（キー読み取りなし、`DebugTools_OpenHub()` 呼び出しなし）にコンパイルされます。

### 兄弟 Proc の競合と `DebugTools_IsHubActive()`

`Title_IDLE` は `gProcScr_GameControl` 自身の Proc ツリー内に存在します（`src/gamecontrol.c` のスクリプトが直接 `StartTitleScreen_WithMusic` を `PROC_CALL` します）。ハブのメニュー（`StartOrphanMenu`）は `Title_IDLE` の*内部から*開始されるため、一度開くとハブのメニュー Proc と `Title_IDLE` は同一ツリー下の**独立した兄弟 Proc** となり、両者が毎フレーム `newKeys` を読み取ります。ガードがなければ、ハブ項目を選ぶつもりで押した「A」が同じフレームで下の `Title_IDLE` 自身の無条件 `A_BUTTON | START_BUTTON` チェックにも拾われ、通常のタイトル→ゲーム開始遷移とハブアクションが競合してしまいます。

`DebugTools_IsHubActive()`（静的フラグに裏付けられ、`DebugTools_OpenHub` でセット、ハブの `MenuDef::onEnd` でクリア）がこの隙間を塞ぎます：ハブが有効な間、`Title_IDLE` はホットキーチェック直後に即リターンし、通常の A/START 処理を完全にスキップします。リリースビルドでは常に 0 を返します。

### 再入ガード: ホットキーの再入力で第 2 のハブが生成されない保証

`DebugTools_OpenHub()` はハブ入口全体に対する単一の権威ある再入ガードです：いかなる副作用（組み込み初期化、メニュー項目構築、診断表示、`hubOpenCount` インクリメント、`StartOrphanMenu()`）よりも最上部で完全なデバッグメニュー・セッション状態を確認し、ハブ・サブメニュー・アロケータ遷移のいずれかがすでに有効であれば純粋なノーオペレーションとして `DEBUGTOOLS_ERR_ALREADY_ACTIVE` を返します。

これが重要なのは、`DebugTools_TitleHotkeyCheck()` のエッジ検出がマスクの*新規成立*のみを条件としているためです — ハブが開いたまま `SELECT + R` を離して再度押すと初回押下とまったく同様に `newKeys` が再発火し、`DebugTools_OpenHub()` がもう一度呼ばれます。ガードがなければ 2 回目の呼び出しが無条件にメニューを再構築して 2 つ目の並行 `MenuProc` を起動してしまいます（レビュー時に再現した実不具合：初回オープン中のフレーム 600–606 と 650–656 の 2 回の別個パルスで `hubOpenCount` が 2 に到達）。ガードは各呼び出し元に重複実装するのではなく `DebugTools_OpenHub()` 自身に置かれているため、現在（`DebugTools_TitleHotkeyCheck`）および将来（マップ／出撃準備）のすべての入口が自動的に保護され、呼び出し元が独自のビジーチェックを持つ必要はありません。

`tools/gba-playtest/scenarios/debugtools-hub-modern-debug.json` およびホストテスト `test_debugtools_registry.DebugToolsRegistryHostTests
.test_registry_capacity_order_and_errors` はどちらもこれを直接検証します：シナリオは A を押す前に別個のホットキーパルスを 2 回再生し、両方の直後に `hubOpenCount` が厳密に `1` のままであることをアサートします。ホストテストは `DebugTools_OpenHub()` を 3 回連続で呼び出し、1 回目が `DEBUGTOOLS_OK`（カウント 1）、2 回目・3 回目がともに `DEBUGTOOLS_ERR_ALREADY_ACTIVE`（カウント 1 のまま）を返すことをアサートします。

## マップ／出撃準備画面のハブ入口（スライス 2、課題 #583 で統合）

スライス 2 で上述の同一 `DebugTools_OpenHub()` 再入ガードを経由するマップフェイズおよび出撃準備画面の入口経路が追加され、課題 #583 によってタイトル・マップ・出撃準備（メイン出撃準備メニューと出撃準備マップ確認の両方）のデフォルトホットキーが **`SELECT + R`** に統合されました。同時にソース互換の上書き用に 3 つのコンテキスト別マクロ名はすべて保持されています：

```c
#ifndef FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK
#define FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK (SELECT_BUTTON | R_BUTTON)
#endif
#ifndef FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK
#define FE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK (SELECT_BUTTON | R_BUTTON)
#endif
```

- `PlayerPhase_MainIdle`（`src/playerphase.c`）は**最初の**文として `DebugTools_MapHotkeyCheck()` を呼び、直後に `if (DebugTools_IsHubActive()) return;` を実行するため — 自身のカーソル／メニュー／ステータス画面処理より先立つため — 発火した `SELECT+R` が同一フレームで素の `R` や他のマップ操作を同時に起動することは決してありません。
- `PrepMenu_CtrlLoop`（`src/prep_menuproc.c`）は先頭で `if (DebugTools_IsHubActive()) return;` をガードし、実際の出撃準備画面で待機中のとき（`!proc->do_help && !CheckInLinkArena() && (gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN)`）に `ShowSysHandCursor()` および素の `R`/`A`/`B`/`START` 処理より先立って `DebugTools_PrepHotkeyCheck()` を呼び出し、ハブが開いたら即座にリターンします。ハブ終了時には `PrepMenu_CtrlLoop` が `BG0`/`BG1` をクリアし、新規テキストハンドルを割り当てずに `AtMenu` のパネル／ラベル（または `PrepMapMenu` の枠）を再描画します。`AtMenu` から章／遭遇戦ターゲット起動が予約された場合は、`DebugTools_QueueMapLaunchHandoff()` に引き継ぐ前に `PrepMenu_CtrlLoop` が通常のラベル 6 クリーンアップ経路で `AtMenu` を終了します。
- `PrepScreenProc_MapIdle`（`src/prep_sallycursor.c`）は `if (DebugTools_IsHubActive()) return;` でガードしたうえで `DebugTools_PrepHotkeyCheck()` を呼び出し、ハブ有効中は `HandlePlayerCursorMovement()` や素の `R`/`L`/`B`/`A`/`START` 処理より前に即座にリターンします。
- 各マスクは完全な安全用コンパイル時 `#error` ガードを維持し、（リリースビルドでも）無条件に検査されます：`0` でないこと、既存の 2 種類のソフトリセットコンボ（`L+R+A+B` または `A+B+SELECT+START`）と一致しないこと、そして素の `R_BUTTON`（マップ／出撃準備のステータス画面）、素の `L_BUTTON`（ユニット切替）、素の `START_BUTTON`（ミニマップ）と一致しないことです。課題 #583 ではタイトル・マップ・出撃準備が統合デフォルト `SELECT+R`（または安全な統一カスタム上書き）を共有できるよう、旧来の相互不一致 `#error` のみを削除しました。
- `DebugTools_TryOpenFromContext()` と `DebugToolsHub_ConsumeEntryCombo()` はタイトル・マップ・出撃準備のすべてにおいて初回オープン時および再入反復押下時の両方で `gKeyStatusPtr->newKeys` から入口コンボビットを消費し、素の `R` がステータス画面・ヘルプボックス・意図しないハブページ送りを誤発火させるのを防ぎます。
- 両者ともサブシステム無効時は `DebugTools_TitleHotkeyCheck()` と同じく空の明示的な無効／リリーススタブへコンパイルされ（キー読み取りなし、`DebugTools_OpenHub()` 呼び出しなし、`PrepMenu_RedrawAfterDebugTools` も物理的に省略）、リリースに影響しません。
- どのフェイズからハブを開いても登録は決定論的なままです：レジストリは最終メニュー順で組み込み初期化シーケンスを厳密に 1 回だけ実行します。以降のハブオープンでは再登録せず `lastRegisterResult` も乱しません。[`TC-DEBUGTOOLS-HOTKEY-001`](../test-cases/debugtools.md#tc-debugtools-hotkey-001-unified-selectr-debug-tools-hotkey-across-title-prep-and-map-screens) を参照してください。

## 天候／索敵デバッグアクション（スライス 2）

`src/debugtools_actions.c` は非公開の組み込み経路を通じて 2 つの組み込みアクション、ID `2`（「Weather」）と ID `3`（「Fog」）を登録します。公開 API はこれら予約済み ID を拒否するため、コントリビューターに対してラベル／コールバックの同一性が不変に保たれます — `gDebugToolsHubMenuDef`/`sHubMenuItemDefs`、`src/bmdebug.c`、`src/menu_def.c`、`src/uidebug.c` への直接編集はありません。

レジストリアクションは `onSelected` のみ（ハブメニューがその行を選択した際に発火する単一コールバック）であり、`src/bmdebug.c` の休眠 `DebugMenu_Weather*`/`DebugMenu_Fog*` 関数群はそれ自体が完全な `MenuItemDef` コールバック組（`onDraw`/`onIdle`）であるため、各アクションの `onSelected` ハンドラ（`DebugToolsActions_WeatherSelected`/`DebugToolsActions_FogSelected`）は、単一エントリの `MenuDef` による**有界の 1 項目サブメニュー**（`StartOrphanMenu`）を開き、その唯一の `MenuItemDef` が既存の休眠 `DebugMenu_WeatherDraw`/`DebugMenu_WeatherIdle`（または `DebugMenu_FogDraw`/`DebugMenu_FogIdle`）関数ポインタを直接再利用していました — 休眠コード自体は一切編集・複製・再実装されません。各サブメニューは独自の `B`/Back 処理（`onCancel`/サブメニュー自身の「Back」行）を追加し、その `onEnd` が共有の 1-yield 遷移を予約して、サブメニュー消滅後にのみテキストを回収してからハブを再オープンします。

### 実績により確認された既存の休眠コード／データ上の 2 つの制約

スライス 2 当初、Weather と Fog はどちらも実運用上目に見えて**休眠状態**であり — 第 2 章で切り替えても画面に変化が起きませんでした — その原因はこのスライスが修正しない（かつ WHERE 制約上修正できない）2 つの異なる完全に特定済みの既存理由によるものでした：

- **Weather**: `DebugMenu_WeatherIdle`/`DebugMenu_WeatherDraw`（`src/bmdebug.c`）はどちらも `Proc_Find(ProcScr_DebugMonitor)` を参照外しします。これは同ファイルの `DebugMenu_WeatherSelected`（または本スライスのサブメニュー開始時）が `Proc_Start(ProcScr_DebugMonitor, PROC_TREE_3)` で起動する Proc です。しかし `ProcScr_DebugMonitor` 自身のスクリプト（`src/bmdebug.c`）は単一の `PROC_END` 命令のみであり、`Proc_Start()` は返却前にスクリプトを同期実行するため、`PROC_END` のハンドラ（`ProcCmd_DELETE`、`src/proc.c`）が即座にその Proc を終了してしまいます — したがって `Proc_Find()` が非 `NULL` を見る前に、同一の `Proc_Start()` 呼び出しの中で Proc が生成*かつ*破棄されていました。これは編集不可の `bmdebug.c` に元から存在する真の不具合であり（同一の `ProcScr_DebugMonitor` パターンは `src/sio_menu.c` と `src/mapanim_debug.c` でも使われ同じ現象を起こします）、本スライスが持ち込んだものではなく `bmdebug.c` を編集せずに直すこともできませんでした。
- **Fog**: `DebugMenu_FogIdle`（`src/bmdebug.c`）は非遭遇戦マップにおいて `GetROMChapterStruct(gPlaySt.chapterIndex)->initialFogLevel` から視界範囲を再計算します。`src/data/chapter_settings.h` では第 2 章の `initialFogLevel` が `0`（少数の他章のみ `3`）であるため、第 2 章で索敵を切り替えても元のデータ値へ正当に戻ってしまいます。これはコード不具合ではなく既存の章データ仕様です。

両者ともここに明記され、下のプレイテスト証跡で裏付けられており（天候／索敵サイクル前後でプローブがこの根本原因分析の予測通りに事前値を維持）、当時のスライスではそのまま残されました — いずれの修正もそのスライスの WHERE/HOW MUCH 範囲外でした（「Weather/Fog… 休眠かつ非永続」であること自体が、これら 2 つを安全な公開対象に選んだ理由でした）。

## 有界の章／遭遇戦セレクタ（課題 #123）

課題 #123 は**フレームワーク機能**です：プロジェクト、プレイテスト自動化、およびコンテンツ制作者が、プロトタイプ／製品版デバッグメニューを復活させることなく権威ある章またはサポート対象のワールドマップ遭遇戦へ進入できるようにします。既存のハブ、サブメニュー遷移、および GameControl の継ぎ目のみを利用し、第 2 のレジストリ、機能フラグ、章カタログ、または起動コールバックを追加しません。

### アクションと操作

組み込み ID 4 は現在 `Chapter/Skirmish` となっています。これは既存の安定した組み込み ID、9 個の組み込みスロット、コントリビューター ID `10..65535`、公開 `struct DebugToolsAction` ABI、9 行のページ上限、18 アクション総容量のいずれをも変えずに、旧単機能の `Fast Boot: Ch4 Prep` 行を意図的に発展させたものです。`DebugTools_RegisterChapter4PrepAction()` は ID-4 セレクタ向けのソース互換初期化エイリアスとして残り、`expansion-modern-debugtools-ch4prep-check` もセレクタゲートを実行する互換ビルドターゲットとして残ります。

ID 4 を選択すると既存の遅延ハブ→サブメニューハンドオフを使用します。サブメニューは有効行 1 行＋全ゼロ終端で構成されます：

- 左右キーで前後ターゲットを折り返し付きで選択します。
- 行にはローカライズ済みの章／遭遇戦およびルートラベルと数値の章 ID が表示されます。
- A は再検証の上で型付き要求を厳密に 1 件予約し、遅延 Text クリーンアップを通じてサブメニューとデバッグセッション全体を閉じます。
- A より前の B または強制終了では何も予約せず、同一の有界ハブセッション経由で戻ります。

不変の 2 エントリ `MenuItemDef` テーブル（1 行＋終端）は ROM 常駐です。セレクタは 18 列のメニュー `Text` を 1 つだけ割り当て、左右キーでの再描画はそれを再利用して `InitText` を二度と呼び出しません。最終クリーンアップは両 MenuProc が終了した後にのみ捕捉した所有者フォントを巻き戻します。ヒープ割り当ては使用しません。

### 権威あるターゲット列挙

手書きの章リストは存在しません。`src/debugtools_selector.c` はエンジンがすでに所有する型付きランタイムソースを走査します：

- `gWMNodeData[0..NODE_MAX)` がノード、ルート、遭遇戦、およびルート別の章 ID を供給します。
- `gChapterDataTable` と生成されたデバッグ専用の `gChapterDataCount = ARRAY_COUNT(gChapterDataTable)` が章参照に境界を与え、空でない内部名、マップイベント参照、章タイトルテキスト参照、通常の味方リスト、および開始イベントを要求します。
- エイリーク編／エフラム編の章 ID が一致するノードは単一の Common ターゲットを生成し、ルート分岐では独立した Eirika ターゲットと Ephraim ターゲットを生成します。
- 遭遇戦ターゲットはさらに、有界の `gWMMonsterSpawnLocations[0..min(gWMMonsterSpawnsSize, WM_MON_LOC_MAX))` テーブルへの所属、`GMAP_ENCOUNTERS_MONSTERS`、および選択された `ChapterEventGroup` 内の 3 つの型付き味方遭遇リストと 3 つの型付き敵遭遇リストすべての存在を要求します。

標準メタデータからは 45 個のターゲットが得られますが、その個数はセレクタにハードコードされていません。生成データプロジェクトはデバッグツールを編集するのではなく、所有元の章／ワールドマップ／イベントメタデータを変更することで結果を変えます。不正・プレースホルダ・範囲外・非スポーン・不完全な遭遇行は一切表示されません。

出力される各ターゲットは安定した型付き ID を持ちます：

```text
(DebugToolsLaunchTargetKind << 12) |
(chapterMode << 8) |
worldMapNode
```

4 バイトの非公開状態はその ID と保留／ハンドオフビットのみを保持します。消費時には現在のメタデータに対して再解決し、GameControl スタック上で型付きの kind/mode/node/chapter 要求を構築します。不正形式の ID は `DEBUGTOOLS_LAUNCH_REQUEST_INVALID`、形式は正しいがメタデータが利用不能な ID は `DEBUGTOOLS_LAUNCH_REQUEST_UNAVAILABLE`、1 件の要求が保留中の 2 回目の武装は `DEBUGTOOLS_LAUNCH_REQUEST_BUSY` になります。ホスト自動化テストはこれら 3 つの明示的結果と、それらが稼働中のメニュー／所有者を一切変更しないことをアサートします。

### ライフサイクル安全な GameControl ハンドオフ

サブメニューコールバックは `EndBMapMain`、`Proc_Goto`、`Proc_EndEach`、`StartBattleMap`、再起動ヘルパー、セーブ API のいずれも決して呼び出しません。

1. **タイトル:** A が型付き要求を予約します。サブメニューの `onEnd` が最終デバッグセッション・クリーンアップを予約します。`Title_IDLE` は `DebugTools_IsHubActive()` が偽になった後にのみ反応し、通常の `GAME_ACTION_EVENT_RETURN`/`Proc_Break` 経路を取ります。
2. **ライブマップまたは出撃準備:** 所有側の `PlayerPhase_MainIdle` または `PrepScreenProc_MapIdle` はセッションクリーンアップ後にのみ保留要求を検出し、1 回 yield するハンドオフ Proc を予約します。この独立 Proc は BMap と GameControl が依然生存していることを確認し、BMap を 1 回だけ終了させ、既存の GameControl を `LGAMECTRL_POST_TITLE_IDLE` へ誘導します。GameControl を破棄・再生成することは決してありません。重複予約はノーオペレーションであり、所有者が失われた場合は 60 フレームのキャンセルタイムアウトで有界化されています。
3. **GameControl:** `GameControl_PostIntro` は通常のセーブメニュー分岐より前に 1 回だけ消費し、決定論的 RNG をシードします。通常のセレクタ確定では一時的なプレイ状態を初期化し、エンジン既存の直接戦闘マップラベルである `LGAMECTRL_EXEC_BM_EXT` に入ります。デフォルトの Common ルート第 4 章ターゲットを確定する際に L を押し続けると互換起点としてマークされ、`LGAMECTRL_EXEC_BM` を通る既存の `NODE_BORGO_RIDGE` 遷移を維持します。ストーリーターゲットはその一時選択ノードのみを有効／クリア済みにマークします。遭遇戦は権威あるスポーンノードを有効／未クリアにマークし、遭遇バリアント 0 を選び、`PLAY_FLAG_EXTRA_MAP` をセットします。遭遇戦の味方リストは既存パーティを再配置する仕組みのため、GameControl はまず選択章の権威ある通常味方リストからパーティをシードします。独立したユニットフィクスチャを保持することは決してありません。

既存のブート時オブザーバ／書き込み抑制が、最初の安定したプレイヤーフェイズまで遷移期間を保護します。章および遭遇戦の libmGBA シナリオは選択前と出撃準備／マップ操作可能チェックポイントの 32 KiB 全 SRAM ハッシュを比較し、すべての値が厳密に `fnv1a64-sram:1fb2612031f74d22` となります。

### 互換性、制約、および競合

| 対象領域 | 契約 |
| --- | --- |
| 設定 | 既存の `FE8_EXPANSION_DEBUGTOOLS_ENABLED`。新規の Autoconf オプション、Make 変数、C ゲートは追加しない |
| モダン debug | ID-4 セレクタ／アクション／要求／ハンドオフおよび生成カウントがリンクされる |
| モダン release | セレクタ本体／呼び出し箇所、非公開セレクタ状態、`gChapterDataCount` がすべて省略される。同一入力でも未変更のリリースプローブはゼロ維持 |
| アーカイブ | `FE8_ARCHIVAL_BUILD` はセレクタを空にコンパイルする。ソース／レイアウト／同一性要件に変更なし |
| セーブ | フィールド、エポック、移行、スロット書き込み、クリア回数変更、軍師変更のいずれもなし |
| 生成データ | 生成済みの章テーブル／カウントおよび型付きワールドマップ／イベントメタデータを参照する。生成出力のコミットなし |
| ローカライズ | 制作済み全 7 ロケールでアクション、種別、ルート、利用不可ラベルの安定した拡張メッセージ ID を使用 |
| ROM/RAM | 選択ターゲット／保留／ハンドオフ状態用の固定 debug EWRAM 4 バイト（残余はデフォルト debug で 1,700 バイト、en+ja/en+zh-Hans で 112 バイト、en+ja+zh-Hans で 76 バイト、全ロケール+pseudo で 40 バイト、拡張アイテム実行プロファイルで 8 バイト）。不変メニュー定義は ROM 配置、一時 Proc は 1 個、ヒープ不使用、release の EWRAM レイアウト不変 |
| 依存関係 | 課題 #11 レジストリ、遅延メニュー所有権、タイトル／マップ／出撃準備ホットキー、GameControl PostIntro、ブート時抑制、生成章メタデータ、型付きワールドマップ／イベントメタデータ |
| 被依存対象 | なし |
| 競合 | プロトタイプ／デバッグパッチ、エンジン所有メニューの直接編集、セーブ書き込みを行うランチャー、重複レジストリ／カタログ、またはメニューコールバックからの直接再起動／BMap 破棄 |
| 明示的な非対象 | スターターゲームプレイ機能、カスタム魔法、ロケール選択、オートプレイ戦略、およびセーブ移行 |

選択可能なのはワールドマップノードに裏付けられた章 ID のみです。プレースホルダの章テーブル行、任意メモリアドレス、未登録プロジェクトマップ、非スポーン遭遇、遭遇バリアント 1/2、およびワールドマップ進行ムービーは意図的に非対応です。直接進入は選択した戦闘／出撃準備のライフサイクルを開始するのみであり、先行ストーリーノードをクリア済みに見せかけることはしません。

正規手順は [`TC-DEBUGTOOLS-PROTOTYPE-001`](../test-cases/debugtools.md#tc-debugtools-prototype-001-bounded-chapter-and-skirmish-selector) です。ホスト自動化テストはメタデータ境界、安定 ID、不正／利用不可、重複、キャンセル、強制終了、再入、厳密 1 回消費、リリースシンボル省略を網羅します。`make expansion-modern-debugtools-selector-check
MODERN_CONFIG=debug MODERN_ABI=aapcs` がタイトル起点の第 4 章およびライブマップ起点の第 4 章遭遇戦ルートを検証し、`MODERN_CONFIG=release` の同ターゲットが無効経路を検証します。手動専用の基準はありません。

ロールバックは単一コミットの revert で完了します：ID 4 は単独の第 4 章アクションへ戻り、生成カウント、型付き要求、セレクタ UI、シナリオ、カタログ ID が取り除かれます。セーブ／コンテンツ変換や ID 移行は不要です。

## 決定論的ランチャー: 「Fast Boot: Chapter 2」

このランチャーの初期版は、自身の孤立 `MenuProc` の `onSelected` コールバック内部から `GameCtrlProc` ツリー全体を破棄して再起動（`Proc_EndEach(gProcScr_GameControl)` ＋ `Proc_Start` ＋ `Proc_Goto(..., LGAMECTRL_EXEC_BM_EXT)`）していたため、Proc ツリーのライフサイクル破壊を引き起こし、後続の序章／第 1 章／第 2 章の実験が無関係なイベント／フェード段階でハングしてしまいました。現在のランチャーは、既存の Proc ライフサイクルを横断する 3 段階の**保留要求ハンドオフ**となっており、どこでも Proc の破棄や再生成は行いません：

1. **ハブアクションはフラグを武装するのみ**（`src/debugtools_launcher.c`、`DebugToolsLauncher_FastBootChapter2`）。「Fast Boot: Chapter 2」を選ぶと `DebugTools_RequestChapter2Launch()` を呼び（冪等 — 重複武装しても観測可能な変化なし）、`MENU_ACT_END` を返してハブを閉じます。`gProcScr_GameControl`/`gProc_BMapMain` に一切触れず、ゲーム制御 Proc に対して `Proc_EndEach`/`Proc_Start` を呼ばず、ユニット読み込みもイベント操作も行いません。
2. **`Title_IDLE` が余分なクリーンアップフレームを待たずに要求を検出**（`src/titlescreen.c`）：アクションは `MENU_ACT_END` を返す直前にのみ要求を武装できるため、次の `Title_IDLE` ターンにはすでにハブの `MenuProc` は終了しています。遅延テキストクリーンアップがさらに 1 yield 分アロケータ／再入所有権を保持するため、保留チェックは意図的に広範囲の `DebugTools_IsHubActive()` セッションガードより前に置かれています。保留中の場合、`Title_IDLE` は通常の `A`/`START` 分岐とまったく同じ `SetNextGameActionId(GAME_ACTION_EVENT_RETURN); Proc_Break(proc);` の組で応答するため、この `TitleScreen` Proc 本来のフェード／終了／親アンブロックのライフサイクルは一切改変されずに実行されます。`A`/`START` の擬似キー入力は決して生成しません。
3. **`GameControl_PostIntro` が通常の `StartSaveMenu` 分岐より前に要求を厳密に 1 回消費**（`src/gamecontrol.c`）：`DebugTools_ConsumePendingChapter2Launch()` が条件分岐を開き、固定の決定論的 RNG（`SetLCGRNValue(DEBUGTOOLS_FASTBOOT_RNG_SEED)` ＋ `InitRN`）をシードし、`GameControl_InitTutorialGame` と同じ `InitPlayConfig`/`ResetPermanentFlags`/`ResetChapterFlags`/`InitUnits` のブートストラップ手順（`CHAPTER_MODE_COMMON`、非チュートリアル）を再利用し、`gPlaySt.chapterIndex`/`proc->nextChapter = CHAPTER_L_2` を設定し、`GmDataInit()` を呼び、ワールドマップ上のパーティを `NODE_CASTLE_FRELIA`（通常の第 1 章→第 2 章進行で通過する同一拠点 — これを設定しないと `GmDataInit()` は序章の拠点 `NODE_BORDER_MULAN` をデフォルトにし、通常の `LGAMECTRL_EXEC_BM` 経路の `WorldMap_CallBeginningEvent` がパーティの拠点から `chapterIndex` を無条件に再計算して先ほどの章設定を黙って序章へ上書きしてしまう）へ配置し、単発の永続書き込み抑制（`DebugTools_ArmBootstrapSuppression()`）を武装し、最後に `Proc_Goto(proc, LGAMECTRL_EXEC_BM)` を実行します — これは起動時から動作し続けている**同一の** `GameCtrlProc` 上の**通常の** Proc スクリプト状態です。Proc ツリーの破棄も再生成も行われず、章固有のイベント／戦闘ロジックも迂回されません：以降の実際の `EventScr_Ch2_BeginningScene`、実際の操作可能なワールドマップ（プレイヤー自身による `L` カーソルジャンプ＋ `A` ノード確定でのイーデへの移動を含む）、そして実際の第 2 章戦闘マップまですべて未改変のまま実行されます。

### 単発の永続書き込み抑制

ブート確定（`DebugTools_ArmBootstrapSuppression()`）から最初の安定したプレイヤーフェイズ到達までの間、小さな**シングルトン**のブート時オブザーバ Proc（`DebugToolsObserver_WaitForStablePlayerPhase`、`PROC_TREE_3`、`src/debugtools_launcher.c`）が抑制フラグの解除を担います。`DebugTools_ArmBootstrapSuppression()` は冪等であり、まず `DebugTools_CleanupBootstrapObserver()` を呼んで前回の中断された実行などから残った古いオブザーバやフラグを終了させた後にのみ、新規オブザーバを厳密に 1 個だけ `Proc_Start` します — そのため連続武装（または中断後の再武装）でオブザーバが 2 個生存したり前回の抑制フラグが残留したりすることは決してありません。

オブザーバ自身の毎フレームポーリング本体には厳密に **2 つ**の終了分岐があり、どちらも `Proc_Break(proc)` で終了します：

- **成功** — `gPlaySt.faction == FACTION_BLUE && Proc_Find(gProcScr_PlayerPhase)
  != NULL`（最初の安定したプレイヤーフェイズへ到達）、または
- **タイムアウト** — `DEBUGTOOLS_BOOTSTRAP_OBSERVER_TIMEOUT_FRAMES`（通常の第 2 章ブートから操作可能になるまでの時間を十分上回る 21600 フレーム）が成功なしに経過した場合。万一ブートがハングしたりプレイヤーフェイズへ到達しなかったりしても抑制が永久に張り付かないことを保証します。

**3 つ目**のイベント駆動経路は、ブート完了前にタイトル画面へ戻った場合（例：プレイヤーがキャンセルした場合）を処理します：`src/titlescreen.c` の 3 つの `StartTitleScreen_*` 関数（`_WithMusic`、`_FlagFalse`、`_FlagTrue` — `gProcScr_TitleScreen` を `gProcScr_GameControl` のブロッキング子として（再）起動する唯一の呼び出し箇所）がそれぞれ `DebugTools_NotifyTitleScreenStarting()` を呼び出し、抑制が有効でない場合はノーオペレーションとなります。これを意図的にオブザーバ内の `Proc_Find
(gProcScr_TitleScreen)` ポーリングで実装していないのは、`FreeProcess`（`src/proc.c`）が解放済み Proc の `proc_script` ポインタをクリアしないため、すでに終了した古い Proc のスロットが自然終了したまさにそのフレームで `Proc_Find` の誤陽性ヒットになり得るからです — 実際、オブザーバ起動前後の本物の `TitleScreen` Proc でまさにその現象が起きます。本機能の初期リビジョンではそのポーリングを使ってしまい、オブザーバがほぼ即座に抑制を解除して `BmMain_SuspendBeforePhase` が起動途中に書き込みを行い第 2 章の進行を停止させる実リグレッションを引き起こしました。直接関数呼び出しによる通知にはそのような陳腐化ウィンドウがありません。

3 つの終了経路はすべて、`PROC_SET_END_CB` で登録された単一の終了コールバック（`DebugToolsObserver_OnEnd`）に合流して無条件に `sBootstrapSuppressionActive` をクリアします — したがってオブザーバがどの経路で停止しても（自身の `Proc_Break` でも外部の `DebugTools_CleanupBootstrapObserver()` 呼び出しでも）まったく同じ方法で抑制が解除され、フラグをクリアする箇所はコード中で厳密に 1 箇所だけです。オブザーバが `gProcScr_PlayerPhase`、`gProc_BMapMain`、その他の Proc をリダイレクトすることは決してありません。

抑制が有効な間、`DebugTools_IsBootstrapSuppressionActive()` は、放置すると決定論的ブート自身の冒頭 NPC フェイズ→プレイヤーフェイズ遷移中に自動発火してしまう 3 つの無条件な永続書き込み呼び出し箇所をゲートします（これら 3 箇所すべてを止めない限り、ユーザーに見えるセーブ操作を一切行わなくても起動前と初回操作可能チェックポイントの間で全 SRAM ハッシュが変化することを実証済み）：

- `BmMain_SuspendBeforePhase`（`src/bm.c`）— 各戦闘マップフェイズ開始時の自動中断セーブ。
- `PlayerPhase_Suspend`（`src/playerphase.c`）— 各プレイヤーフェイズ開始直後（`gProcScr_PlayerPhase` の `PROC_LABEL(0)`）の同様な自動中断セーブ。これは `gProcScr_PlayerPhase` が最初に存在した同一フレームで上記オブザーバ Proc が抑制を解除し得る前に実行されます。
- `UnlockSoundRoomSong`（`src/soundwrapper.c`）— ブートシーケンス中に再生される楽曲によって発生するサウンドルーム解放 SRAM 書き込み。

この狭い単発ブート期間の外側（武装前およびオブザーバによる解除後のずっと先）では、3 箇所すべてが従来とまったく同じように動作します — 通常のユーザー操作による中断セーブやサウンドルーム解放が抑制されることはありません。`src/playerphase.c` のガードは `src/bm.c`/`src/soundwrapper.c` がすでに用いていた同一パターンの意図的かつ狭小な拡張であり、本機能当初の許可ファイル一覧には入っていませんでしたが、下の厳格な「SRAM 差分ゼロ」基準を満たすために不可欠でした — これがないと、本物のプレイヤーフェイズへ到達する（本機能が必ず到達する）あらゆる決定論的第 2 章ブートにおいて、`PlayerPhase_Suspend` 自身の無条件書き込みが抑制ウィンドウ内で到達可能になってしまいます。

## プレイテスト証跡

このスライス以前、本リポジトリのどのシナリオ／フィンガープリントもアドレスベースのプローブを使っておらず、先行シナリオはすべて `framebuffer_hash`/`sram_hash` のみに依存していました。`struct DebugToolsProbe`（両ビルドで常にリンクされるゼロ初期化 EWRAM）が新たな安定した状態証跡面です：

```c
struct DebugToolsProbe
{
    u32 hubOpenCount;
    u32 registeredActionCount;
    u32 lastRegisterResult;         /* enum DebugToolsResult */
    u32 launcherArmed;              /* DEBUGTOOLS_LAUNCHER_ARMED_MAGIC ("DBL1") once the boot commits */
    u32 titleIdleTimerSample;       /* mirrors proc->timer_idle every Title_IDLE frame */
    u32 pendingLaunchRequest;       /* DEBUGTOOLS_LAUNCH_REQUEST_MAGIC ("DBL2") while armed, 0 once consumed */
    u32 launchRequestConsumedCount; /* increments once per GameControl_PostIntro consume */
    u32 bootstrapSuppressionActive; /* 1 while the one-shot suppression window is open */
    u32 playerPhaseObservedCount;   /* increments once, on the success termination path */
    u32 bootstrapObserverArmCount;  /* increments once per DebugTools_ArmBootstrapSuppression() call */
    u32 observerTitleReturnCount;   /* increments once per DebugTools_NotifyTitleScreenStarting() cleanup */
    u32 observerTimeoutCount;       /* increments once, on the timeout termination path */
};
extern struct DebugToolsProbe gDebugToolsProbe;
```

`tools/gba-playtest/scenarios/debugtools-hub-modern-{debug,release}.json` はこの構造体をリンクアドレスで直接プローブします（`MODERN_CONFIG` ごとにアドレスが異なるため、いずれのシナリオを編集する前にも `nm build/expansion-modern/<config>/aapcs/fireemblem8.elf | grep gDebugToolsProbe` で確認してください）。共有の `title-progression.json` シナリオ（`modern.mk` で `$(MODERN_CONFIG)` サフィックスが付くのは*フィンガープリント*のパスだけ）とは異なり、このチェックではシナリオとフィンガープリントの**両方**のパスにコンフィグ別サフィックス（`MODERN_DEBUGTOOLS_SCENARIO`/`MODERN_DEBUGTOOLS_FINGERPRINT`）を付けています。debug と release のシナリオでは単にアドレスが違うだけではなく、まったく異なる結果（実際にハブが開く vs 永久に存在しない）をアサートするからです。

### 入力タイミング（ホットキーパルスがフレーム 0 でない理由）

両シナリオはフレーム単位でまったく同一の入力スクリプトを再生します：

1. 健康・安全上の注意画面（`src/opanim-healthsafetyscreen.c`）はイントロシーケンスが解除するまで `SetKeyStatus_IgnoreMask(0x3FF)` によりハードコードされた `A+B+START+SELECT` 解除コンボ以外の全入力をマスクします。
2. `Title_IDLE` 自体に到達できるのは、`title-progression.json` がすでに使っているのと同じイントロ送り `A`/`START` タップ（同シナリオの「early-title-sequence」→「title-input-progression」→「intro-menu-progression」各チェックポイント）を再生した後だけです。
3. フレーム 600 でホットキー（`SELECT + R`）をパルス入力し、さらにフレーム 650–656 で**2 回目**のパルス入力（再入ガードのリグレッション検証 — 上の「再入ガード」参照）を行ってから、フレーム 700 の `A` 押下でハブの先頭項目を選び保留中の第 2 章起動要求を武装します。
4. フレーム 750 以降は、通常の `A` タップ（`EventScr_Ch2_BeginningScene` 会話中は 30 フレーム毎、その後章導入イベントと冒頭 NPC フェイズ中は 60 フレーム毎）で本物の未改変第 2 章フローを進め、フレーム 1650/1700 の `L` 1 回（ワールドマップのカーソルをフレリア城→イーデへジャンプ）＋ `A` 1 回（ノード確定）で本物の戦闘マップに入り、最後にフレーム 14700/14760 の `RIGHT`/`DOWN` 入力対によって、マップが操作可能になった後に戦闘マップカーソルが通常入力に応答することを実証します。

debug シナリオには 7 つのチェックポイントがあります：ホットキー前のベースライン（フレーム 300、基本プローブ 4 項目すべてゼロ）、1 回目のホットキーパルス直後（フレーム 630、`hubOpenCount == 1`）、2 回目の反復パルス直後（フレーム 680、`hubOpenCount` が依然 `== 1` — 再入リグレッション証明チェックポイント）、`pre-launch`（フレーム 706、要求が武装されハブが閉じた直後 — `pendingLaunchRequest == DEBUGTOOLS_LAUNCH_REQUEST_MAGIC`、全 SRAM ハッシュ取得）、`gamecontrol-consumed-launch`（フレーム 950、`launcherArmed == DEBUGTOOLS_LAUNCHER_ARMED_MAGIC`、`launchRequestConsumedCount == 1`、`bootstrapSuppressionActive == 1`、`chapterIndex == CHAPTER_L_2`）、`chapter2-interactive-stable`（フレーム 14000、`bootstrapSuppressionActive == 0`、`playerPhaseObservedCount == 1`、キャラクター ID で確認する青／緑／赤の全ユニット編成 — 青にエイリーク・ゼト・ギリアム・フランツ・モルダ・ヴァネッサ、緑にロス、赤にボーン＋一般山賊 — エイリークの `items[0]` 下位バイト `== ITEM_SWORD_RAPIER`、そして除外範囲ゼロで `pre-launch` と**バイト単位で完全一致**する全 SRAM ハッシュ）、および `post-interactive-cursor-response`（フレーム 14900、`RIGHT`/`DOWN` タップ後、戦闘マップカーソルが移動したことを証明 — `chapter2-interactive-stable` 以降は通常の中断セーブが抑制されないため、このチェックポイントの SRAM ハッシュは前の 2 つと異なることが期待されます）。

**release** シナリオ（`debugtools-hub-modern-release.json`）は、デバッグツール・サブシステム全体がコンパイル除外されているリリースビルドに対し、まったく同じフレーム単位入力（全 259 フレームエントリ、debug シナリオと同一）を再生するため、`gDebugToolsProbe` は全 7 チェックポイントで全ゼロのままとなります（コンパイル除外の証明）。このシナリオはフレームバッファオラクルを**一切持ちません**。初期リビジョンでは最後の 2 チェックポイントで凍結画面ハッシュ `fnv1a64-rgb24:d11078d0ec60076d` をアサートしていましたが、それは空虚な検証でした：ワールドマップの UB（`-O2` リリースビルドが無限ループへ誤最適化した `Proc_FindNext` の NULL 参照外し、`src/worldmap_rm.c` / `src/worldmap_automu.c` で修正済み、`reports/issue6_foundation_evidence.md` 参照）によって画面がフリーズしていたため、デバッグツールがリンクされていようがいまいが凍結画面ハッシュが一致してしまい、修正で画面が動き出すと逆に偽陰性になったのです。リリースではデバッグホットキーが不活性であるため、同じ `START`/`A` タップは通常のタイトル→ニューゲーム経路を素直に進んでゲームの**ライブのオープニング・ワールドマップシーケンス**へ到達し、現在のチェックポイントはそれに対して再配置非依存の意味論的 `gPlaySt`/カーソル・スカラー値をアサートします：`chapterIndex` がフレーム 300–950 の `0x00`（タイトル）からフレーム 14000–14900 までに実在の非タイトル値 `0x10`（`faction == 0x40` NPC フェイズ、マップカーソル初期化値 `0x0e`）へ進行します。このタイトル→ワールドマップ進行は修正前ビルド（`chapterIndex` が `0x00` のままロック）では不可能なため、両方で空虚に合格するのではなく**凍結ビルドで確実に失敗し修正ビルドで合格する**真の検証になっています。このワールドマップシーケンスは通常の原作経路であり — デバッグハブでも**なく**実章マップでも**ない**（`gBmSt` の戦術メインループは未起動）ため — リリース側チェックポイント名も紛らわしい旧 debug 風の名称から（`title-idle-preboot-inert`、`title-hotkey-pulse{1,2}-inert`、`title-a-press-inert`、`newgame-intro-pre-worldmap-inert`、`worldmap-intro-live-progress`、`worldmap-intro-live-progress-sustained`）へ改名されました。

### タイトル待機タイマー凍結（`titleIdleTimerSample`）

`gDebugToolsProbe.titleIdleTimerSample`（他のすべてのプローブ項目と同じパターンで、唯一の書き込み関数 `DebugTools_RecordTitleIdleTimer()` が毎 `Title_IDLE` フレームに記録）は、レビュー修正の中重要度（MEDIUM）不具合が修正されたままであることを実証します：`Title_IDLE` の `proc->timer_idle`/`proc->timer` インクリメントは現在 `if (!DebugTools_IsHubActive())` で囲まれているため、ハブが開いている間カウンタ自体がまったく進みません。単にカウンタが 815 を通り過ぎた*後*で原作の `== 815` デモ画面遷移チェックだけをスキップした場合（単調増加値に対する厳密一致判定のため、そのタイトル画面インスタンスの間ずっとデモ遷移が永久に無効化されてしまう）とは異なります。

`tools/gba-playtest/scenarios/debugtools-timer-freeze-modern-debug.json` はハブを 1 回開き（フレーム 600–606）、ハブなし実行で経験的に観測される `timer_idle == frame - 477` が 815 の閾値を超える地点（フレーム 1292 付近）を跨いで追加操作なしで開いたまま保持し、フレーム 620 とフレーム 1290 で `titleIdleTimerSample` がバイト単位で同一であること — すなわちブロック中に一切進んでいないこと — をアサートします。その後 B 押下（`MenuCancelSelect` の `MENU_ACT_END` 経路、フレーム 1300–1306）でハブを閉じ、フレーム 1450 でより大きい値になることをアサートして、ハブ終了後に待機カウントが再開することを実証します。全期間を通じて `hubOpenCount` は `== 1` をアサートしており、1 回の開閉で第 2 のハブが生成・要求されることはありません。これは実際のデモ画面遷移まで走らせるよりも軽量かつ明示的に許容された証跡基準（「少なくともブロック中にタイマーが進まないこと」）です。

リリース対応シナリオは不要です：リリースビルドでは `DebugTools_IsHubActive()` が定数 `0` にコンパイルされるため `Title_IDLE` の凍結分岐は証明可能なデッドコードとなり、さらに `debugtools-hub-modern-release.json` が同等の入力時間窓で `gDebugToolsProbe` が全ゼロ維持であることをすでに実証しています。

### 決定論的な起動前 SRAM フィクスチャ

`expansion-modern-debugtools-check`（`modern.mk` の両コンフィグ）は完全に白紙の SRAM ではなく、`$(MODERN_OUTPUT_DIR)/debugtools-fixtures/` 配下に生成した `debugtools-current.sav` を `--sram-image` に渡してハブシナリオを起動します。これがないと初回アクセス時に `EnsureGlobalSaveInfoLoaded()`（`src/bmsave-lib.c`）が `SAVE_COMPAT_EMPTY` を検出して `BuildCurrentExpansionSaveMeta()` を呼び、*実行中の* `FE8_EXPANSION_BUILD_COMMIT` を `ExpansionSaveMeta.buildCommitShort` へ刻印してしまうため、ハブシナリオが意図的に `sram_hash_exclude_ranges` をゼロにしている関係上（代わりに該当フィールドを正規化除外する `savecompat-current.json` と異なる）、コミット毎に `pre-launch`/`chapter2-interactive-stable` の全 SRAM ハッシュが変わってしまいます。このフィクスチャは `tools/gba-playtest/tests/sram_fixture.py write-deterministic-current
<path>` で生成されます：通常の `STATE_CURRENT` フィクスチャと同一の `SAVE_COMPAT_CURRENT` イメージを構築しつつ、`buildCommitShort` のみを固定番兵（`00000000`）に上書きしてチェックサムを再計算しているため、SRAM は最初から非空と分類され `BuildCurrentExpansionSaveMeta()` は実行されません。よって得られる全 SRAM ハッシュは構造上コミットを跨いで安定し、バイナリフィクスチャをリポジトリにコミットする必要もありません。これは通常の `modern.mk` ビルドツリー内ファイルターゲット（`MODERN_DEBUGTOOLS_SRAM_FIXTURE`）であり、`build/` 配下に一度生成されてキャッシュされ、欠落しているか宣言済みの依存元 — `sram_fixture.py` 自体、その実生成ロジックのインポート先（`scripts/modernize/save_format_tool.py`、`scripts/modernize/expansion_config.py`、`scripts/modernize/tests/test_save_format_tool.py`）、または `config.mk` — が変わったときにのみ再生成されます。`expansion-modern-debugtools-check` の両コンフィグにこのフィクスチャが渡されます（リリースシナリオはそもそも `sram_hash` チェックポイントを持たないため自身のフィンガープリントは影響を受けません）。一方、`expansion-modern-debugtools-timer-check` には意図的に渡し**ません** — そのシナリオも SRAM を観測しないため、渡しても利点ゼロで不要な WipeSram タイミングリスクだけが増えてしまうからです。

### シナリオ／フィンガープリントファイルの再生成

```sh
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/expansion-modern/<debug|release>/aapcs/fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/debugtools-hub-modern-<config>.json \
  --sram-image build/expansion-modern/<debug|release>/aapcs/debugtools-fixtures/debugtools-current.sav \
  -o tools/gba-playtest/fingerprints/debugtools-hub-modern-<config>.json
```

タイマー凍結シナリオ（debug 専用）も同様に再生成します：

```sh
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom build/expansion-modern/debug/aapcs/fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/debugtools-timer-freeze-modern-debug.json \
  -o tools/gba-playtest/fingerprints/debugtools-timer-freeze-modern-debug.json
```

その後、次で検証します：

```sh
make expansion-modern-debugtools-check MODERN_CONFIG=<debug|release> PREFIX=arm-none-eabi-
make expansion-modern-debugtools-timer-check MODERN_CONFIG=<debug|release> PREFIX=arm-none-eabi-
```

`expansion-modern-debugtools-check` と `expansion-modern-debugtools-timer-check` はともに `expansion-modern-boot-check`/`-title-check`/`-savefmt-check` と並んで `expansion-modern-linker-check` に組み込まれているため、ワークフローファイルを編集せずに既存の CI リンカーチェックワークフローが自動的に実行します。`expansion-modern-debugtools-timer-check` は `MODERN_CONFIG=release` では文書化されたノーオペレーション（暗黙の欠落／無言スキップではなく明示的なスキップメッセージを出力）です。

### マップ／出撃準備ハブのプレイテスト証跡（スライス 2）

`tools/gba-playtest/scenarios/debugtools-map-hub-modern-debug.json`（13 チェックポイント、debug 専用、ライブ）はタイトルハブシナリオと同じイントロ／第 2 章起動プレフィックスを再利用し、第 2 章マップが操作可能になった後に*マップ*用ホットキーマスクを 2 回パルス入力（タイトルハブと同一パターンの再入ガード証明）し、Weather アクションを選んで `DebugMenu_WeatherEffect`/`Idle`/`Draw` 経由で循環させ実際の天候状態が変化することをアサートし、`B` でアクション一覧に戻って Fog を選び、循環させて視界／索敵状態が変化することをアサートし、再び戻ってハブを閉じ、最後にハブ終了後も戦闘マップが完全に操作可能であること（タイトルハブシナリオの `post-interactive-cursor-response` と同形のカーソル移動プローブ）を実証します。これが、`src/debugtools_actions.c` のレジストリ裏付けアダプタ経由で Weather/Fog に到達・動作できること、およびマップハブの開閉が通常のマップフェイズ入力処理を一切ずらさないことの具体的な証跡です。

`debugtools-map-hub-modern-release.json` と `debugtools-prep-hub-modern-release.json` はリリースミラーシナリオです：各々が `debugtools-hub-modern-release.json` の厳密な入力スクリプトをそのまま再生し、末尾にホットキー入力（それぞれマップ用マスク＋ `B`/方向タップ、出撃準備用マスク＋ `B`/方向タップ）を追加します。リリースビルドではマップ／出撃準備ホットキーマスクがコンパイル除外されているため、出撃準備固有の `pendingCh4PrepLaunchRequest`/`ch4PrepLauncherArmed`/`ch4PrepLaunchRequestConsumedCount`/`prepScreenObservedCount` フィールドを含め `gDebugToolsProbe` は全パルスを通じて全ゼロを維持します。これらシナリオはフレームバッファオラクルを**一切持ちません**。初期リビジョンでは末尾入力が「これ以上何も変えない」という理由で全チェックポイントに凍結画面ハッシュ `fnv1a64-rgb24:d11078d0ec60076d` をアサートしていましたが、そのハッシュが凍結していたのはワールドマップ UB で画面がロックしていたためだけであり、デバッグツールのコンパイル除外を何ら証明していませんでした（修正で画面が動き出すと偽陰性になりました）。共通プレフィックスはすでに通常経路をライブのオープニング・ワールドマップシーケンス（`gPlaySt.chapterIndex == 0x10`、`faction == 0x40` NPC、マップカーソル `== 0x0e`）まで進めており、追加したホットキー末尾入力は全 4 チェックポイントを通じてこれらの意味論的進行スカラー値を**不変**に保ちます。これこそが、正常に動作している非凍結ワールドマップの上でマップ／出撃準備ホットキー末尾が不活性であることの真の証明です（修正前ビルドではここで `chapterIndex` が `0x00` のままロックしました）。**誠実なスコープ:** このリリース入力が到達するのはオープニングのワールドマップムービーであり、デバッグハブにも実在の出撃準備画面にも到達しません（`gPlaySt.chapterStateBits` に `PLAY_FLAG_PREPSCREEN` は立ちません）。チェックポイント名もその事実を反映しています。

実在のエンジン稼働中の出撃準備画面へ到達するライブ出撃準備画面シナリオは、このクロージャにおいて第 4 章経由で**達成済み**です（下の「Fast Boot: Chapter 4 (Prep)」参照）。`src/data/chapter_settings.h` では全 79 章で `hasPrepScreen` が `FALSE`（FE7 時代の名残フィールド）ですが、`PREP` イベントスクリプト命令（`src/eventscr.c` の `EventScr_CommonPrep`）はデッドコードでは**なく**、多くのリンク済み・組み込み済み章スクリプト（例：`ch4`/`ch5`/`ch6`/`ch7`/`tower`/`ruin`-eventscript.h など）から実際に `CALL` されているため、通常ゲームプレイを通じて本物の出撃準備画面に到達できます。スライス 2 自身のランチャーは第 2 章専用であり第 2 章のイベントスクリプト（`src/events/ch2-eventscript.h`）は `EventScr_CommonPrep` を決して呼ばないため、クロージャの第 2 ランチャーは `EventScr_Ch4_BeginningScene` がそれを呼ぶ第 4 章を対象とし、章データ改変や遭遇戦セレクタなしで決定論的にライブ出撃準備画面へ到達するようにしました。`PrepScreenProc_MapIdle` のホットキー入口は追加および単体テスト済み（呼び出し順序、マスク衝突検査、無効／リリーススタブ）であり、リリースミラーシナリオはリリースビルドでホットキーが不活性であることを証明し、本物の出撃準備画面に対するライブ ROM 上の debug プレイテスト証明は現在 `debugtools-ch4-prep-positive-modern-debug.json` によって提供されています。

## 歴史的な第 4 章ランチャー互換性

第 2 章では `EventScr_CommonPrep` に到達できないため、課題 #11 は独立した第 2 の第 4 章要求ペアを導入しました。それらの要求関数とプローブ項目は特殊なランタイムプローブ向けに引き続き利用可能ですが、課題 #123 によって可視の ID-4 アクションは上述のセレクタへ置き換えられました。`DebugTools_RegisterChapter4PrepAction()` は現在そのセレクタを初期化し、旧 `expansion-modern-debugtools-ch4prep-check` ターゲットは `expansion-modern-debugtools-selector-check` のエイリアスとなっています。

そのため Weather と Fog は引き続き行 1 と行 2 に留まり、行 3 が Chapter/Skirmish となりました。1 ページ目全体は 9 個の有界アクションのままです：Chapter 2 (0)、Weather (1)、Fog (2)、Chapter/Skirmish (3)、Unit Inspect (4)、Convoy Inspect (5)、Flag/Chapter (6)、RNG Inspect (7)、Save State (8)、そして Back (9)。コントリビューターの順序および容量も不変です。

第 4 章の要求／確定／無セーブ証跡は現在セレクタの章シナリオが所有し、ライブ出撃準備画面へ直接到達します。既存の `debugtools-ch4-prep-positive-modern-debug.json` も独立したライブ出撃準備ホットキー／ライフサイクル証明として残り、発展後の行に対しても引き続き合格します。

## 有界の楽曲プレビュー（課題 #126）

`src/debugtools_music.c` は他のすべての出荷済み行と同じ非公開組み込み経路で 1 つのアクションを登録します。そのサブメニューは厳密に 2 つの有効行、すなわち選択中の楽曲とローカライズ済み Back のみで構成されます。`LEFT`/`RIGHT` で `gSoundRoomTable` を折り返し走査し、`A` で試聴、`B`/Back で既存の遅延サブメニューライフサイクルを通じて復帰します。休眠中の `DebugMenu_BgmDraw` や `DebugMenu_BgmIdle` は決して呼ばず、生の数値 ID も受け付けず、ヒープメモリを割り当てず、ゲームプレイルータも追加しません。

`IsSoundRoomCatalogEntryValid()` がサウンドルームと共有される権威ある境界です。これは制作者向けカタログインスペクタであるため有効な隠し／未解放行も意図的に含め、不正形式の行はスキップして `DEBUGTOOLS_LOG_MUSIC_REJECTED` を記録します。列挙も試聴もサウンドルーム解放ビットを読み取り・変更・書き込みしません。

プレビューは `EXPANSION_BGM_PREVIEW_OWNER_DEBUGTOOLS_MUSIC` を取得し、完全な型付き BGM コンテキストに加えて再生／停止状態、楽曲、オーバーライド、フェード、およびチャンネル状態をスナップショット捕捉します。連続選択してもその単一スナップショットが維持されます。Back／キャンセルはそれを復元して所有者をクリアし、試聴前キャンセルは所有権解放のみを行い、元々無音だったコンテキストは厳密な無音へ戻ります。最終デバッグセッション・クリーンアップ、タイトル復帰、および章遷移は `DebugTools_ForceSessionCleanup` を呼び出してプレビュー音声を 1 回復元し、予約済み遷移をキャンセルしてセッションガードを解放します。末尾追加の `gDebugToolsMusicProbe` と有界診断イベントが意味論的正しさの証跡を提供し、音声の聴感確認は補助的なものです。

### ライブ出撃準備画面への到達: `DebugTools_PrepHotkeyCheck` による観測（達成済み）

上記ランチャーとは独立して、`DebugTools_PrepHotkeyCheck()`（`src/debugtools_registry.c`）は出撃準備ホットキーが発火したまさにその瞬間に `gPlaySt.chapterStateBits &
PLAY_FLAG_PREPSCREEN`（`include/types.h`）を観測し、真にセットされている場合にのみ `gDebugToolsProbe.prepScreenObservedCount` をインクリメントします。`PLAY_FLAG_PREPSCREEN` は本物の `PrepScreenProc`（`gProcScr_SALLYCURSOR`）が稼働している間、実際のエンジン出撃準備ライフサイクル（`InitPrepScreenUnitsAndCamera`、`src/prep_sallycursor.c`）によってセットされるため、このカウンタは*ホットキー呼び出し箇所自体*の具体的かつホスト／ランタイム検証可能な証跡であり、本物のライブ出撃準備画面の実行中にハブが開かれない限り非ゼロになり得ません。コミット済みのライブシナリオ `debugtools-ch4-prep-positive-modern-debug.json` は現在、本物の出撃準備画面を十分に進め、統合 `SELECT+R` による**両方**の出撃準備入口経路を実地検証しています：
- **メイン出撃準備メニュー（`AtMenu` / `PrepMenu_CtrlLoop`）上**: `gPlaySt.chapterStateBits`（`0x020210b8`）が `PLAY_FLAG_PREPSCREEN`（`0x10`）を、`gBmSt.lock`（`0x020210f1`）が `2`（`StdEventEngine` ＋ `AtMenu`）を保持する状態で `gDebugToolsProbe.prepScreenObservedCount`（`0x02031854`）が `0 -> 1` へ遷移し、ハブが開き（`hubOpenCount` `0x02031818` が `1 -> 2`、`sHubActive` `0x02031614` が `0 -> 1`、`gBmSt.lock` が `2 -> 3`）、2 回目の `SELECT+R` は冪等（`hubOpenCount` は `2` のまま、`prepScreenObservedCount` は `1 -> 2`）、`B` でまだ生きている `AtMenu` へきれいに戻る（`sHubActive -> 0`、`gBmSt.lock -> 2`）。
- 通常の `B` で `AtMenu` を抜けて（`gBmSt.lock -> 1`）`A` で**出撃準備マップ確認（`PrepScreenProc_MapIdle`）**に入った後：`SELECT+R` で `prepScreenObservedCount` が `2 -> 3` へ進みハブが開き（`hubOpenCount` `2 -> 3`、`sHubActive` `0 -> 1`）、2 回目の `SELECT+R` は冪等（`hubOpenCount` は `3` のまま、`prepScreenObservedCount` `3 -> 4`）、そして `B` で出撃準備が稼働したままきれいに終了します。このフィールドは常にリンクされ、リリースビルドでは他の全プローブと同じくデフォルトゼロ契約に従います。

## 診断基盤: 構造化プローブ／ログリング ＋ 非致命アサート記録（課題 #11 クロージャ）

課題 #11 クロージャ要件 6：「エミュレータログ出力／アサート／クラッシュ診断／メモリ検査の基盤」。`src/debugtools_diag.c` は明示的に `mgba_printf`/AGB プリントプロトコル実装では**なく**、対話型デバッガでも**なく**、任意メモリエディタでも**ありません** — `reports/debugtools_issue11_closure.md` の明示的非目標を参照してください。代わりに次を提供します：

- **有界ログリング**（`DEBUGTOOLS_LOG_RING_SIZE` = `struct DebugToolsLogEntry { code; a; b; }` の 8 エントリ）— `DebugTools_LogEvent(code,
  a, b)` は常に成功し、満杯になると最古エントリを静かに上書きします（構造上有界で、肥大化する割り当てなし）。`DebugTools_GetLogCount()`/`DebugTools_GetLogEntry(index)` はインデックス 0 を最新とする有界・読み取り専用のイントロスペクション（範囲外は `NULL`/0）を提供します。`gDebugToolsProbe.logEventCount` は上限なしの累計書き込み数を反映し（退避が起きてもカウントが止まらない証明）、`gDebugToolsProbe.lastLogCode` は最新のコードを反映します。
- **非致命アサート記録** — `DEBUGTOOLS_ASSERT(cond, code)` は `cond` を評価し、失敗時に `DebugTools_RecordAssertFailure(code)` を呼び出して `gDebugToolsProbe.assertFailureCount` をインクリメントし、`gDebugToolsProbe.lastAssertCode` を設定し、さらに失敗コードを含む `DEBUGTOOLS_LOG_ASSERT_FAILURE` リングエントリを追記します。これは**決してアボート・クラッシュ・ゲーム停止を行いません** — `src/debugtools_tools.c` のすべての呼び出し箇所が「アサートして抜ける（変更をスキップして通常リターン）」イディオムを使い、各ツールの安全復帰契約に一致させています。これが有界の「クラッシュ診断」基盤であり、デバッガブレークや致命的停止ではなく「何が異常になり得たか」の記録です。
- **有界・読み取り専用・ホワイトリスト制のイントロスペクション** — `DebugTools_GetLogEntry`/`DebugTools_GetLogCount`/`DebugTools_GetAssertFailureCount`/`DebugTools_GetLastAssertCode` が唯一の読み取り面であり、この API のどこにもアドレス引数は存在しないため、構造上任意のメモリリーダーとして使うことは不可能です。

「Diagnostics」ビューアのために専用のハブメニュー行を消費することはありません：1 ページ目は上の「ハブメニュー順序」に列挙した当初の 9 個の組み込み行を維持し、既存の行 ID やフレームバッファ／操作の前提を保ちます。リングおよびアサート状態は代わりに `gDebugToolsProbe` フィールドと上記の単純なイントロスペクション関数のみを通じて公開され、ホストテスト（`DebugToolsDiagHostTests`、`tools/gba-playtest/tests/test_debugtools_registry.py`）と今後のランタイムシナリオの両方でアサートするのに十分です。

すべての有界ツールは検査ステップおよび該当する確定ステップで `DebugTools_LogEvent` を呼びます。Flag は固定インデックスに `DEBUGTOOLS_ASSERT` を使用し、ユニットエディタは確定時の対象／競合／値失敗に対して型付き拒否結果と非致命アサート記録を使用します。

リリース不活性：`FE8_EXPANSION_DEBUGTOOLS_ENABLED` が 0 のとき、`src/debugtools_diag.c` の全関数は自明な無効スタブ（0/`NULL` を返し何も記録しない）へコンパイルされます — `nm` で確認済み（無効時の翻訳単位は 6 つの公開エントリポイントのみを定義し、`sLogRing`/`sLogRingTotalWrites` 記憶域は一切存在しません）。

## 5 つの有界検証済みツール（課題 #11 クロージャ）

課題 #11 クロージャ要件 5。各ツールは非公開の組み込み経路（ID 5–9）で登録される単一のレジストリアクション（`src/debugtools_tools.c`）であり、`gDebugToolsHubMenuDef`/`sHubMenuItemDefs` への直接編集はありません。いずれも選択直後に読み取り専用状態をサンプリング／表示（`DEBUGTOOLS_LOG_*_INSPECT` でログ記録）します。Convoy、Flag、RNG は当初の有界 Confirm/Back メニューを使用します。Unit は 1 つの固定ルートメニュー＋固定の HP／能力／AI サブメニューを使用し、左右キーはプレビュー状態のみを変え、A が別個の確定操作になります。どのツールも生／任意アドレス書き込みを行わず、未検証のインデックスも受け付けません。固定操作には文書化された定数を用い、Unit は型付きエンジンヘルパーでカーソル対象を解決・再検証します。いずれも SRAM やセーブブロック構造体に直接触れません（RNG／フラグ／ユニット／輸送隊は通常の EWRAM ランタイム状態であり、Save State はタイトル専用の揮発性フィクスチャ手順を除いて読み取り専用、その手順も検証済みコピー元を EWRAM へ無害化展開するだけで SRAM へは一切書き込みません）。

1. **Unit Inspect**（ID 5、課題 #125 で拡張）— 実際のライブマップカーソル上のユニットのみを解決します：`gBmSt.playerCursor` の境界を検査し、`gBmMapUnit` からスロットを読み取り、`GetUnit` で解決します。空きマス、紫／通信闘技場スロット、欠落または非正規のキャラクター／クラスポインタ、スロット／座標／マップセルの不一致、非表示／救出中／未出撃／死亡／HP 0 のユニット、タイトル／出撃準備コンテキスト、および稼働中の通常イベント・戦闘イベント・戦闘デーモンはいずれも拒否します。有効な検査は読み取り専用で、スロット、キャラクター／クラス番号、座標、完全な `Unit::state`、現在／最大 HP、状態異常、および AI A/B をスナップショット記録します。

   固定ルートメニューは **Confirm Heal to Full** を維持しつつ有界の HP・能力・AI サブメニューを追加し、キャラクター／クラス／状態を無効（読み取り専用）行として表示し、**Confirm Clear Status** は名前付きの一時状態異常（Poison、Sleep、Silence、Berserk、Attack、Defense、Crit、Avoid、Sick、Petrify）のときのみ有効化します。`UNIT_STATUS_RECOVER`、`UNIT_STATUS_12`、`UNIT_STATUS_13` は引き続き利用不可であり、プロトタイプ由来の Recovery/Condition 仕様を推測することは決してありません。

   編集可能な各行は左右キーで EWRAM プレビューのみを変更します。別個の A 確定操作は最初の書き込み前に、ライブマップコンテキスト、完全な対象同一性、元のフィールド値、現行クラス上限、および列挙範囲を再検証します。現在 HP は `SetUnitHp` 経由で `1..GetUnitMaxHp(unit)`、生の最大 HP／力／技／速さ／守備／魔防／幸運は現行クラス／エンジン上限を適用した上で `UnitCheckStatCaps`、AI A/B は `AI_A_00..AI_A_INVALID-1` と `AI_B_00..AI_B_INVALID-1` に制限して `ChangeUnitAi`、状態異常解除は `SetUnitStatus(..., UNIT_STATUS_NONE)` を通します。生の最大 HP を現在 HP 未満へ下げる操作は、2 フィールドを黙って同時変更せず拒否されます。Heal は現在 HP のみを変更し、状態異常解除を隠れて兼ねることはなくなりました。

   成功した変更では `RefreshEntityBmMaps`、`RenderBmMap`、`RefreshUnitSprites` を呼び出します。末尾追加のプローブ項目と閉じた構造化ログコードが、課題 #11 の既存プローブオフセットを動かさずに操作、フィールド、正確な変更前後値、および結果（プレビュー済み、適用済み、変更なし、キャンセル、強制クリーンアップ、または型付き拒否）を記録します。キャンセル、対象の移動／差し替え／値ドリフト、新規に開始されたイベント／戦闘、範囲外プレビュー、未対応の状態異常、および強制終了はいずれも無書き込み経路です。強制終了はハブを再オープンせず最終セッションクリーンアップを予約します。実装はヒープメモリを割り当てず、SRAM へ一切書き込まず、クラス／アイテム／所持品／支援を編集せず、アドレス・オフセット・生構造体・任意クラス・任意アイテムを受け付けません。

   課題 #125 の厳密なベースに対するレビュー済みモダン debug 予算増分は、リンク済み浮動 ROM ＋8,256 バイト、EWRAM ＋672 バイト（EWRAM 残余は依然 1,032 バイト、IWRAM 変化なし）です。排他的な HP／能力／AI サブメニューは単一の 9 スロット `MenuItemDef` 配列を共有します。モダン release はエディタコード・メニュー・状態・テレメトリプローブがすべて省略されるため、従来の予算を厳密に維持します。
2. **Convoy Inspect**（ID 6）— 検査時に `GetConvoyItemCount()` を `gDebugToolsProbe.convoyLastItemCount` へサンプリングします。確定時は `AddItemToConvoy(ITEM_VULNERARY)`（固定の安全な消耗品定数）を呼び出します。`AddItemToConvoy`（`src/bmcontainer.c`）は内部で容量境界をチェックして満杯時には何も変更せず `-1` を返すため、満杯の輸送隊はオーバーフローにならずログ記録付き（`DEBUGTOOLS_LOG_CONVOY_ADD_SKIPPED_FULL`）の安全なノーオペレーションになります。追加に成功すると `gDebugToolsProbe.convoyAddTransactionCount` がインクリメントされます。
3. **Flag/Chapter**（ID 7）— 検査時に `gPlaySt.chapterIndex` を `gDebugToolsProbe.chapterIndexSample`（読み取り専用）へ、`CheckFlag(DEBUGTOOLS_DEBUG_EVENT_FLAG_ID)` を `gDebugToolsProbe.debugFlagLastValue` へサンプリングします。`DEBUGTOOLS_DEBUG_EVENT_FLAG_ID`（39）は、`include/constants/event-flags.h` の文書化された「空き」／スクラッチ範囲（インデックス 7–40、0–6 は実ゲームプレイフラグ）内に意図的に置かれた単一の固定・文書化済み・章スコープ（決して永続ではない）イベントフラグインデックスであり、呼び出し元指定インデックスではありません。確定時は `SetFlag`/`ClearFlag`（`src/eventinfo.c`）自身が章スコープインデックスの境界チェックを行わないため、多層防御として `DEBUGTOOLS_ASSERT(..., DEBUGTOOLS_ASSERT_FLAG_ID_OUT_OF_RANGE)` により `DEBUGTOOLS_DEBUG_EVENT_FLAG_ID < GetChapterFlagBitsSize() * 8` を再検証した上で反転（現在立っていれば `ClearFlag`、そうでなければ `SetFlag`）し、`gDebugToolsProbe.debugFlagToggleCount` をインクリメントします。
4. **RNG Inspect**（ID 8）— 検査時に `StoreRNState(seeds)`（`src/rng.c`）を呼び `seeds[0]` を `gDebugToolsProbe.rngInspectSeedSample0` にサンプリングします（再実装ではなく実際の現行 LCG／フィボナッチ生成器状態）。確定時は `GameControl_PostIntro` の第 2 章／第 4 章ランチャーが決定論的起動で用いているのとまったく同じ固定再シードイディオムで `SetLCGRNValue(DEBUGTOOLS_TOOLS_RNG_SEED)` ＋ `InitRN(AdvanceGetLCGRNValue())` を呼び（ログ／テストで混同しないよう `DEBUGTOOLS_TOOLS_RNG_SEED` は `DEBUGTOOLS_FASTBOOT_RNG_SEED` とは別の定数）、`gDebugToolsProbe.rngReseedTransactionCount` をインクリメントします。
5. **Save State**（ID 9）— その互換性検査は引き続き**読み取り専用**です：グローバルセーブヘッダ／拡張メタデータレコードのみを検査し SRAM やセーブブロック構造体を一切書き換えない `ClassifySramSaveCompat()`（`src/bmsave-lib.c`）を呼び、結果を `gDebugToolsProbe.saveCompatLastState` に記録して `gDebugToolsProbe.saveCompatInspectCount` をインクリメントします。このツールは稼働中の SRAM 対象に対して `BuildCurrentExpansionSaveMeta`、`InitGlobalSaveInfodata`、その他いかなるライターも呼び出しません。課題 #128 はこの同じ安定行をタイトル画面でのみ拡張し、検証済み RAM クローン／プレビュー／Arm／最終 `L+R+A`／単発コンティニュー手順を追加します。マップ／出撃準備では読み取り専用の Back サブメニューのみを維持します。その Back 経路は実際の `MenuProc::backBg` フレーム形状を捕捉し、無クリアキャンセル動作を保持し、遅延復帰結果を報告します。[`debug_save_fixtures.md`](../debug_save_fixtures.md) を参照してください。

### ホスト実行による証跡

`DebugToolsExtendedToolsHostTests`（`tools/gba-playtest/tests/test_debugtools_registry.py`）は、未改変の実ソース `src/debugtools_tools.c` を実ソース `src/debugtools_registry.c` および `src/debugtools_diag.c` とともに、`tools/gba-playtest/tests/c/debugtools_tools_driver.c` および `debugtools_tools_host_stubs.c`（各ツールが呼び出すエンジンサブシステム — カーソル／マップ／コンテキスト所有権、`GetConvoyItemCount`/`AddItemToConvoy`、`SetFlag`/`ClearFlag`/`CheckFlag`、`StoreRNState`/`SetLCGRNValue`/`InitRN`、`ClassifySramSaveCompat` — の関連ヘルパー仕様を忠実に模し正確な呼び出し効果を記録する小規模なテスト制御可能フェイク）に対してコンパイル・リンク・実行します。ユニットドライバはすべての HP／能力／AI／状態コールバックを実行し、空き・死亡・紫・非正規・陳腐化・値ドリフト・範囲外・Recovery/Condition・イベント／戦闘競合・キャンセル・変更なし・強制終了の各制御条件を網羅します。`test_unit_editor_executes_authoritative_engine_helpers` はさらに実ソース `src/bmunit.c` と `src/eventscr3.c` をセクション・ガベージコレクション付きで個別リンクし、フィクスチャのコピーではなく `SetUnitHp`、`UnitCheckStatCaps`、`SetUnitStatus[Ext]`、`ChangeUnitAi` 本体そのものをホスト実行します。同一スイートが登録（ID 5–9、決定論的かつ冪等）、残りツールの仕様、満杯輸送隊の拒否、および Save State の読み取り専用契約を実証します。課題 #128 のタイトル専用フィクスチャ状態機械には独自の実ソース・ホストおよび libmGBA スイートがあります。無効経路テストは無効構成をコンパイルして動作と物理シンボル省略の両方を証明します — 無効オブジェクトが定義するのは単一のノーオペレーション `DebugTools_RegisterExtendedToolActions()` エントリポイントだけであり、エンジン／メニュー／ハードウェアスタブを**一切使わず**クリーンにリンクされます（もし未定義参照が出れば無効経路が実ランタイム依存を帯びたことを意味します）。マップハブ経由で 5 ツールすべてを駆動するライブランタイムシナリオ（`debugtools-map-hub-modern-debug.json` のライブ Weather/Fog 証明と同形）も含まれています：`debugtools-tools-modern-debug.json`（ゲート `expansion-modern-debugtools-tools-check`、ホストテスト `tools/gba-playtest/tests/test_tools_scenario.py`）が実カーソル対象、HP `17 -> 16 -> 17`、空きマス拒否、全 SRAM ハッシュ一致、リリース全ゼロ動作、およびクリーンアップ後のマップ操作可能性を実証します。正規の人間向け手順と自動化対応付けは `TC-DEBUGTOOLS-PROTOTYPE-003` です。


## ホストテスト

`tools/gba-playtest/tests/test_debugtools_registry.py`（`python3 -m unittest discover -s tools/gba-playtest/tests -v` で実行）は、ロジックを再実装したりパターンマッチしたりするのではなく、ネイティブのホストコンパイラで未改変の実ソースを直接検証します。課題 #11 クロージャでは、下のスライス 1/2 クラス群に加えて `DebugToolsDiagHostTests`（ログリング／アサート記録）、`DebugToolsExtendedToolsHostTests`（5 つの有界ツール）、`test_registry_id_and_label_validation`（新規の 2 つの `DebugToolsResult` コード）、および `DebugToolsCh4PrepLaunchScenarioSchemaTests`（第 4 章出撃準備起動シナリオ）を追加しました — それぞれの証明内容については上の「Fast Boot: Chapter 4 (Prep)」「診断基盤」「5 つの有界検証済みツール」を参照してください。

- `scripts/localization/tests/test_debugtools_localization.py` は生成された `en`/`ja`/`zh-Hans`/`qps-ploc` カタログとコミット済みシステムフォントメトリクスを読み込み、すべてのハブ／確定／Back ラベルを実際の `(MenuDef.rect.w - 1) * 8` の Text 割り当てに対して検査します。また、組み立てたステータス行を実 BG ジオメトリに対して、ローカライズ済み Weather/Fog のラベル／値列と合わせて検査します。共有デバッグメニュー幅は 19 タイル（テキスト 18 タイル）、CJK ステータス割り当ては 24 タイルであり、いずれも 30 タイル幅の GBA 画面内に収まります。
- **`DebugToolsOverrideIdRegistryTests`** は実ソース `src/debugtools_actions.c`、`src/debugtools_tools.c`、`src/debugtools_music.c`、および `src/menu_def.c` に対して単一の共有本番ガード（`_assert_override_registry_valid`）を実行します（任意の C 構文網羅を主張せず、明示的な `DEBUGTOOLS_*_OVERRIDE_ID = <int>` 宣言、`.overrideId` 代入、および稼働中の `overrideId == <int>` ディスパッチ検査を解析）：`DEBUGTOOLS_MUSIC_OVERRIDE_ID == 0xFB`、課題 #124 の厳密な予約フェイズ制御ブロック（`0xF6`–`0xFA`、`0xFC`）、解析された全オーバーライド定数と稼働中の `menu_def.c` ディスパッチ ID 全体にわたる一意性、および生成 C `switch` の GNU C11（`-std=gnu11`）コンパイルを検証します。維持されている負の対照テストは、一時的に改変した `src/debugtools_tools.c` のコピーに対して同一の共有ガードを呼び出し、予約フェイズ ID 衝突（`0xF6`）、重複オーバーライド ID 衝突、`menu_def.c` ディスパッチ衝突を拒否する一方で意味的に等価な空白のみの整形変更を受理することを実証します（[`TC-DEBUGTOOLS-OVERRIDE-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-override-dedup-001-real-guard-debug-override-id-registry-and-negative-controls) 参照）。
- **`DebugToolsRegistryHostTests`** は実ソース `src/debugtools_registry.c`（有効経路）を小規模ドライバ（`tools/gba-playtest/tests/c/debugtools_registry_driver.c`）と厳密な公開 API（`include/expansion_debugtools.h`）経由でコンパイル・リンク・実行し、別枠の組み込み記憶域の横にコントリビューター容量が厳密に 9 であること、決定論的な追記順、範囲外読み取りの `NULL` 返却、重複 ID／ラベルの拒否、不正アクション（`NULL` アクション／ラベル／コールバック）の拒否、10 件目のコントリビューター試行時の容量超過拒否 — いずれも登録を黙って落とさず拒否呼び出しで件数を変えないこと — を実証します。そのライフサイクルケースではさらに未改変の実ソース `src/uimenu.c` の `ProcessMenuSelectInput()`/`Menu_OnIdle()`/`EndMenu()` 経路をリンクし `qps-ploc` 下で実行します：全 10 組み込みと全 9 コントリビューターが容量／順序／コールバック同一性を保持し、QPS は組み込み行のみを適応しコントリビューターラベルは生レンダラのまま維持され、R ディスパッチは旧メニュー生存のまま完了し yield 後の Proc のみが終了させ、64 回のハブ／ページ／フォント切替サブメニューサイクル後に厳密な行所有者フォントベースラインが復元される一方、コントリビューターの別フォントから行われたすべての割り当てが保持されることを実証します。2 つ目のテストは同一ソースを `-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0` でコンパイルし、動作（全エントリポイントが無効スタブに縮退し `gDebugToolsProbe` が全ゼロ維持）と物理シンボル省略（`nm` で無効オブジェクト内に `gDebugToolsHubMenuDef`/`DebugToolsHub_*` が見つからないこと）の両方を証明します。ホストコンパイルは `-I include -I include/generated` のみを使用します — `tools/agbcc/include` はその newlib `stdio.h` がシステム側を隠してホスト libc とのリンク時に未解決 `_impure_ptr` エラーを起こすため意図的に使い**ません**。
- **`DebugToolsHotkeyCollisionHostTests`** は実ファイル `include/expansion_debugtools.h` に対して小さなスニペットをコンパイルし、その `#error` ガードが実際に発火すること（ゼロマスク、予約済み両ソフトリセットコンボ）、および未変更のデフォルトタイトル／マップ／出撃準備マスク（`test_default_mask_compiles` で 1 回網羅、[`TC-DEBUGTOOLS-DEFAULT-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-default-dedup-001-deduplicated-default-debug-hotkey-compile) 参照）と正当なカスタムマスクがクリーンにコンパイルされることを証明します。
- **`DebugToolsOneEntryPathTests`** は実ソースを grep して `DebugTools_TitleHotkeyCheck()` の呼び出し箇所が厳密に 1 箇所（`src/titlescreen.c`）および有効定義 1 つ＋無効定義 1 つであることを証明し、`src/bmdebug.c`、`src/uidebug.c`、`src/menu_def.c` に対する単一の統合コンパイル済みシンボル境界を強制します（`test_dormant_tools_untouched`、[`TC-DEBUGTOOLS-DORMANT-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-dormant-dedup-001-consolidated-dormant-menu-debug-symbol-boundary) 参照）。このホスト検査は 3 つの翻訳単位すべてをサポート対象のアーカイブ（`-std=gnu89`、`FE8_ARCHIVAL_BUILD=1`）、モダン release（`-std=gnu11 -fgnu89-inline`、`MODERN=1`、`NDEBUG=1`、`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`）、モダン debug（`FE8_EXPANSION_DEBUGTOOLS_ENABLED=1`）、およびモダン debug マップメニュー・オプトイン（`FE8_EXPANSION_DANGER_OVERLAY_MENU=1`、`FE8_EXPANSION_BLUE_PHASE_DELEGATE=1`）の各プリプロセッサモードでコンパイルし、POSIX `nm -P` により定義済み（グローバルおよびローカル/`static`）と未定義のオブジェクトシンボルすべてを検査して、いずれも `DebugTools` シンボルを定義も参照もしていないことを検証します。これはホストコンパイルのシンボル境界証跡のみであり、ファイル全体の不変性やターゲット ROM 実行を主張するものではありません（それらは debug および release の ROM プレイテストゲートで個別にカバーされます）。
- **`DebugToolsScenarioSchemaTests`** は両ハブシナリオ JSON ファイルを `gba_playtest` 自身のスキーマパーサで検証し、debug/release シナリオが同一の（2 重パルス化された）入力スクリプトを使いつつ各コンフィグ固有アドレスを相補的（同一ではない）期待値でプローブしていること、debug シナリオが `A` 押下前に厳密に 2 回の別個 `SELECT + R` パルス（レビューアの離して押し直す再現形そのまま）を再生すること、および 1 回目と 2 回目のパルス直後の両チェックポイントで `hubOpenCount` が `1` を読むこと（再入ガード修正の要となるリグレッション証明アサート）をアサートします。
- **`DebugToolsTimerFreezeTests`** は待機タイマー凍結修正を 2 通りの方法で証明します：構造的には `Title_IDLE` の関数本体を grep して `DebugTools_IsHubActive()` ガードがテキスト上で `proc->timer_idle++` 文より前にあり実際にそれを囲んでいること（無関係なチェックが前にあるだけではなく本当に条件付きインクリメントであること）を確認し、さらにタイマー凍結シナリオ自身の JSON から `titleIdleTimerSample` の期待 16 進値を整数として解析し、2 つの「ハブ開状態保持」チェックポイントが厳密に等しく（凍結）、終了後チェックポイントが厳密に大きい（再開）ことをアサートします — シナリオ JSON スキーマ自体では表現できない関係演算子による推論をこのホストテスト側でアサートしています。
- **`DebugToolsChapter2LaunchLifecycleHostTests`** は保留要求ハンドオフ自体を証明し、ホスト実行動作とリンク時および構造的証明（コメントを除去した上で検査するため、コードが*やってはならない*ことの説明コメント自体がアサートを満たしたり失敗させたりすることはない）を組み合わせます：
  - `test_launcher_pending_request_lifecycle_host_executed` は実ソース `src/debugtools_launcher.c`（有効経路）を — 実公開 API を直接呼ぶ `tools/gba-playtest/tests/c/debugtools_launcher_driver.c` で駆動し — `tools/gba-playtest/tests/c/debugtools_launcher_host_stubs.c` に対してコンパイル・リンク・実行します。このスタブは `Proc_Start`/`Proc_Find`/`Proc_Break` の呼び出し回数を計測する一方で `Proc_EndEach`、`gProcScr_GameControl`、`gProc_BMapMain` を**意図的に一切定義しない**ため、リンクされたオブジェクトグラフのどこかにそれらへの参照があればアサート漏れ以前にリンク失敗となります。これにより、要求の武装は `Proc_Start`/`Proc_Break` を一切呼ばないこと、重複武装で観測可能な変化がないこと、消費が単発であること（`DebugTools_ConsumePendingChapter2Launch()` が 1 回の武装につき厳密に 1 回真を返しその後は偽を返すこと）、空の要求の消費はノーオペレーションであること、ブート時抑制の武装が厳密に 1 個の Proc（オブザーバ）を起動すること、そして一連のサイクルが複数回の起動にわたり再武装可能であることを証明します。
  - `test_launcher_disabled_path_is_noop` は `tools/gba-playtest/tests/c/debugtools_launcher_disabled_driver.c` を `-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0` で単独（スタブ／レジストリ不要）コンパイル・リンク・実行し、すべての公開保留要求／抑制エントリポイントが不活性スタブへ縮退すること、および `nm` でハブ内部シンボルが物理的に省略されていることを確認します。
  - `test_launcher_never_references_gamectrl_or_proc_endeach` と `test_gamecontrol_chapter2_boot_never_bypasses_events_or_manually_loads_units` は（まず C コメントを除去した）実ソーステキストを grep し、`src/debugtools_launcher.c` がコード中で `Proc_EndEach`/`gProcScr_GameControl`/`gProc_BMapMain` に一切言及しないこと、および `GameControl_PostIntro` の第 2 章起動分岐が `gGMData.units[0].location`（単一の文書化された通常ワールドマップ遷移用の配置）以外のどの `gGMData.units[]` フィールドにも書き込まないことを構造的に確認します。
  - `test_title_idle_consumes_pending_request_before_session_guard` と `test_title_idle_pending_branch_never_synthesizes_input` は `Title_IDLE` の関数本体を grep し、より広いセッションガードがアロケータ・クリーンアップの 1 yield 分遅延させるより前に保留要求が消費されること、および保留分岐が擬似キー入力ではなく通常の `A`/`START` 分岐と同じ `SetNextGameActionId`/`Proc_Break` の組で応答することを確認します。
  - `test_gamecontrol_consumes_pending_launch_exactly_once_before_savemenu` は `DebugTools_ConsumePendingChapter2Launch()` が `src/gamecontrol.c` 内で通常の `LGAMECTRL_EXEC_SAVEMENU` 分岐よりテキスト上で前に厳密に 1 回だけ呼ばれることを確認します。
- **オブザーバのライフサイクル安全性ホストテスト**（中断された実行で抑制やオブザーバがリークし得ることをレビューゲートで指摘された後に追加）は、同一の実ソース `src/debugtools_launcher.c` を `tools/gba-playtest/tests/c/debugtools_launcher_driver.c` で駆動し、公開 API と `gDebugToolsProbe` カウンタのみから次を証明します：
  - 2 回連続で武装しても同時に生存するオブザーバ Proc は厳密に 1 個だけであること（`bootstrapObserverArmCount` は呼び出し毎に増えるが、`Proc_Start` の正味生存オブザーバ数は決して 1 を超えない — 2 回目の武装内部の `DebugTools_CleanupBootstrapObserver()` が 2 個目を起動する前に 1 個目を終了させる）、かつ両方の後で抑制が有効であること；
  - 明示的な `DebugTools_CleanupBootstrapObserver()` 呼び出しがオブザーバを終了させ `bootstrapSuppressionActive` を偽へクリアすること；
  - `DebugTools_NotifyTitleScreenStarting()` は抑制無効時にはノーオペレーション、有効時には抑制をクリアして（かつ `observerTitleReturnCount` をインクリメントして）繰り返し呼んでも安全であること；
  - クリーンアップ後に再武装すると新しいオブザーバが起動して抑制が再び有効になること（このサイクルが永久 1 回限りのラッチではないことの証明）。
  - `test_wait_for_stable_player_phase_never_polls_title_screen_via_proc_find`、`test_observer_has_exactly_two_poll_termination_conditions_each_ending_via_proc_break`、および `test_notify_title_screen_starting_is_a_noop_unless_suppression_active` は実ソーステキストを grep し、オブザーバのポーリング本体がタイトル検出のために `gProcScr_TitleScreen`/`Proc_Find` を一切参照しないこと（各々が `Proc_Break` で終了する成功／タイムアウトの 2 分岐のみが残ること）、およびタイトル復帰検出が非アクティブ時ノーオペレーションのイベント駆動エントリポイント `DebugTools_NotifyTitleScreenStarting()` のみに限定されていることを構造的に確認します。
  - `test_titlescreen_calls_notify_title_screen_starting_from_all_three_start_functions` は `src/titlescreen.c` を grep し、3 つすべての `StartTitleScreen_*` 関数が `gProcScr_TitleScreen` 起動前に `DebugTools_NotifyTitleScreenStarting()` を呼び出していること — すなわちタイトル画面を（再）表示するすべての実経路が網羅されており 1 箇所だけではないこと — を確認します。

### スライス 2 ホストテスト: マップ／出撃準備マスクと天候／索敵アクション

- **`DebugToolsMapPrepHotkeyCollisionHostTests`** は `FE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK`/`_PREP_HOTKEY_MASK` ガードに対する `DebugToolsHotkeyCollisionHostTests` の対称テストです：各マスクについてゼロマスクと両ソフトリセットコンボの `#error` が発火すること、各マスク固有の素の `R`/`L`/`START` 衝突ガード（マップ／出撃準備フェイズ固有の原作操作）が発火すること、タイトル・マップ・出撃準備で統一マスクがクリーンにコンパイルされること（課題 #583）、およびいずれかの正当なカスタム上書きがクリーンにコンパイルされること（3 マスク共通の未変更デフォルトコンパイルは `DebugToolsHotkeyCollisionHostTests.test_default_mask_compiles` に委譲）を証明します。
- **`DebugToolsUnifiedHotkeyHostTests`**（課題 #583）は未改変の実ソース `src/debugtools_registry.c` と `src/prep_menuproc.c` を `tools/gba-playtest/tests/c/debugtools_unified_hotkey_driver.c` に対して有効・無効両ビルドでコンパイル・リンク・実行し、統一 `SELECT+R` がタイトル・マップ・メイン出撃準備メニュー（`PrepMenu_CtrlLoop`）でハブを開き素の `R`/`B` より先に `newKeys` を消費すること、ハブ終了時に `AtMenu`/`PrepMapMenu` をきれいに再描画すること、旧 `SELECT+L`/`SELECT+B`・モーダルヘルプボックス・通信闘技場コンテキストを拒否すること、保留中のセレクタ起動を `AtMenu` からきれいに引き継ぐこと、およびリリースでは不活性のまま `PrepMenu_RedrawAfterDebugTools` を省略することを証明します。
- **`DebugToolsMapPrepOneEntryPathTests`** はマップ／出撃準備呼び出し箇所に対する `DebugToolsOneEntryPathTests` の対称テストです：`DebugTools_MapHotkeyCheck()` の呼び出し箇所が厳密に 1 箇所（`src/playerphase.c`）、`DebugTools_PrepHotkeyCheck()` の呼び出し箇所が厳密に 2 箇所（メイン出撃準備メニュー／出撃準備マップメニュー用の `src/prep_menuproc.c` と出撃準備マップ確認用の `src/prep_sallycursor.c`）、`src/debugtools_registry.c` 内にそれぞれの有効定義 1 つ＋無効定義 1 つがあることを検証し、`PlayerPhase_MainIdle`、`PrepMenu_CtrlLoop`、`PrepScreenProc_MapIdle` を解析して通常操作より先立つアクティブハブ入力所有権と早期リターンを確認します。`src/bmdebug.c`、`src/uidebug.c`、`src/menu_def.c` に対する共有休眠メニューのコンパイル済みシンボル境界は 2 つ目の生ソーススキャンとして重複させず、`DebugToolsOneEntryPathTests.test_dormant_tools_untouched`（[`TC-DEBUGTOOLS-DORMANT-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-dormant-dedup-001-consolidated-dormant-menu-debug-symbol-boundary)）で 1 回網羅します。
- **`DebugToolsWeatherFogActionsHostTests`** は未改変の実ソース `src/debugtools_actions.c`（有効経路）を実ソース `src/debugtools_registry.c` とともに `tools/gba-playtest/tests/c/debugtools_actions_driver.c` に対してコンパイル・リンク・実行し、両アクション（ID 2/3、「Weather」/「Fog」）の冪等な登録、第 2 章ランチャー相当のダミー集合と並んでも非公開組み込みレジストリが有界に保たれること、両 1 項目サブメニューの厳密な `MenuDef`/`MenuItemDef` 番兵および `onDraw`/`onIdle`/`onSelected` コールバック配線（手書きの複製ではなく本物の休眠 `DebugMenu_Weather*`/`DebugMenu_Fog*` 関数ポインタを再利用）、`ProcScr_DebugMonitor` のライフサイクル所有権（Weather は未生存時のみ起動し自分が起動した場合のみ終了し、Fog は一切触れない）、および Back/`B` でハブのアクション一覧へ戻ることを証明します。2 つ目のテストは無効経路をコンパイルし、アダプタ内部（両静的アクション／メニュー項目テーブル、両 `MenuDef`、両 `*Selected`/`BuildMenuItems`/`OnEnd` 関数、モニタ所有フラグ）がすべて物理的に省略されること — 無効オブジェクトが定義するのは単一のノーオペレーション `DebugTools_RegisterWeatherFogActions()` エントリポイントのみであり、メニュー／Proc／ハードウェアスタブを**一切使わず**クリーンにリンクされること（未定義参照が出れば無効経路が実ランタイム依存を帯びたことを意味） — を証明します。3 つ目の構造テストは（コメント除去後の）実ソースを grep し、`SaveGame`/`Sram`/`WriteSaveBlock`/`Proc_Break`/`Proc_End`/`Proc_Delete` に一切言及しないこと、および唯一の `Proc_EndEach` 対象が `ProcScr_DebugMonitor` であることを確認します。4 つ目は `src/debugtools_actions.o`/`src/debugtools_actions.c` が `ldscript.txt`（レガシー）と `modern.mk`（モダン）の両方に組み込まれていることを確認します。
- **`DebugToolsMapPrepScenarioSchemaTests`** は新規 3 シナリオファイルに対する `DebugToolsScenarioSchemaTests` の対称テストです：3 つすべてを `gba_playtest` のスキーマパーサで検証し、`debugtools-map-hub-modern-debug.json` の 2 回のホットキーパルスがタイトルハブと同一の再入ガード形状を再利用していること（反復パルス前後で `hubOpenCount` 不変）および最終チェックポイントでハブ終了後もマップがカーソル操作可能であることを確認し、両 `-modern-release.json` ミラーシナリオが（手書き近似ではなく）`debugtools-hub-modern-release.json` 自身のフレームスクリプトをそのままプレフィックスとして再利用しフレームバッファオラクルを持たず — 代わりに全ゼロの `gDebugToolsProbe` フィールドと追加ホットキー末尾を通じて不変なライブワールドマップ意味論的進行スカラー（`chapterIndex`/`faction`/カーソル）をアサートしていること（常設ガード `test_release_negatives_forbid_any_framebuffer_and_require_semantic_probes` もフレームバッファまたはポインタオラクルの再導入を拒否）を確認し、さらに各入力スクリプトで使われるマップ／出撃準備マスクがヘッダの実際の既定構成マスクと一致すること（シナリオが実コンパイル済みホットキーから黙って乖離しないこと）を確認します。

`tools/gba-playtest/tests/c/` 配下のテスト専用フィクスチャソース（登録ロジックが参照するものの登録特化ホストテストでは実行不要な少数のハードウェア／メニューエンジン・シンボルのスタブ実装）は `modern.mk`/`Makefile` から一切参照されず、出荷機能の一部ではありません。

## 安全境界と拡張ルール

- コントリビューターは ID 14–65535 を使い `DebugTools_RegisterAction()` を通じて**のみ**デバッグアクションを追加します。ID 1–13 は予約済み組み込み ID であり `DEBUGTOOLS_ERR_ID_RESERVED` を返します。`gDebugToolsHubMenuDef` や `sHubMenuItemDefs` を直接編集してはならず、2 つ目のタイトル画面（またはその他任意の）ホットキー呼び出し箇所を追加してもなりません — このスライスの単一入口経路は単なる開始慣例ではなく厳格な制約です。
- `src/bmdebug.c`、`src/uidebug.c`、`src/menu_def.c` の休眠デバッグメニューは `DebugTools` から分離され（コンパイル済み `DebugTools` シンボルの定義も参照もなし、ホスト上で `DebugToolsOneEntryPathTests.test_dormant_tools_untouched` により検証済み）、到達不能のまま維持されます。サポート対象のユニット／輸送隊／フラグ／RNG ツールは型付き・有界・debug 専用のアクションであり、セーブ／所持金／生メモリエディタは存在しません。
- この機能によってゲームプレイ Proc が破棄・再生成されることは決してありません（`gProcScr_GameControl` への `Proc_EndEach`/`Proc_Start` なし、`gProc_BMapMain` リダイレクトなし）。追加される Proc は上述の有界 1-yield メニュー遷移ヘルパーのみです。ハブは保留要求フラグを武装／消費するだけであり、`Title_IDLE` の `Proc_Break` と `GameControl_PostIntro` の `Proc_Goto` はどちらもすでに存在し通常ライフサイクルを実行し続けている Proc 上に作用します。
- 単発ブート時抑制ウィンドウ（`src/bm.c`、`src/playerphase.c`、`src/soundwrapper.c`）は、決定論的第 2 章ブート自身の冒頭遷移内に偶然入る自動フェイズ別中断セーブ／楽曲解放の永続書き込みのみをゲートします。1 回の起動につき 1 回武装され、3 つの有界経路 — 最初の安定したプレイヤーフェイズ、タイトル画面へ戻る中断実行（`DebugTools_NotifyTitleScreenStarting()`）、または通常の起動時間を十分上回るタイムアウト — のいずれかによって必ず解除されるため、中断・失敗した起動が後の通常ユーザーセッションに抑制（またはオブザーバ Proc）を残留させることはありません。再武装は冪等であり、新規に厳密に 1 個を起動する前に必ず古いオブザーバ／フラグを片付けます。抑制ウィンドウの外側および通常のユーザー操作による中断セーブ・楽曲解放のすべてにおいて、このスライスは永続 SRAM 書き込み、実時間／時刻依存状態、または非決定論的 RNG を一切持ち込みません。

## 下流での利用: 課題 #2 の深い書き込み→再読み込み証明

このランチャーは、課題 #2 のセーブ形式作業が依存していたものの自身では所有していなかった汎用クリーンブート・ゲーム状態フィクスチャです。`tools/gba-playtest/
scenarios/savesuspend-resume-modern-debug.json` はハブシナリオ自身のフレームをそのままプレフィックスとして再利用し（Fast Boot: Chapter 2 ホットキー → ハブ → ランチャー）、通常のマップメニューからの手動**中断（Suspend）**、本物の**ソフトリセット**コンボ、および通常のタイトル／セーブメニューからの**再開（Resume）**経路を駆動して、エンジンの通常セーブ経路を通じた本物の SRAM 書き込み／読み込み永続性を実証します — 完全な証明とプローブについては `docs/save_format.md` の「Save/load acceptance status」節を参照してください。これにより課題 #2 で従来先送りされていた書き込み→再読み込み受入ギャップが閉じられ、これが上記ランチャーをリリース対象外のまま debug 専用にとどめる理由でもあります：リリースビルドにはこのシナリオを駆動できる同等の決定論的入口が存在しないため、この証明は（ランチャー自体と同じく）`MODERN_CONFIG=release` には存在しません。

## 残余の課題 #11 スコープ（課題 #11 クロージャ）

課題 #11 の凍結済みクロージャチェックリストは端から端まで対応済みです — コードおよびテスト／コマンド証跡への項目別完全対応表は `reports/debugtools_issue11_closure.md` を参照してください。従来未達成だったライブ出撃準備画面への到達は現在**達成済み**です（1 つ目の箇条書き）。それ以外で明示的かつ誠実に未実施のまま残っている範囲は限定的です：

- **ライブ出撃準備画面への到達 — 達成済み。** 両面ともライブで実証済みです：セレクタによる直接第 4 章型付き要求／確定および出撃準備到達（`debugtools-selector-chapter-modern-debug.json`：ターゲット `0x1104`、厳密 1 回消費、`gPlaySt.chapterIndex == CHAPTER_L_4`、出撃準備ビット点灯、SRAM 不変）、および統合 `SELECT+R` 出撃準備ホットキー（`debugtools-ch4-prep-positive-modern-debug.json`、ホストテスト `tools/gba-playtest/tests/test_prep_positive_scenario.py`、テスターケース [`TC-DEBUGTOOLS-HOTKEY-001`](../test-cases/debugtools.md#tc-debugtools-hotkey-001-unified-selectr-debug-tools-hotkey-across-title-prep-and-map-screens)）。正例シナリオはライブのメイン出撃準備メニュー（`AtMenu` / `PrepMenu_CtrlLoop`、`gBmSt.lock` `2 -> 3 -> 2`）上で直接 `SELECT+R` を発火させ、さらにライブ出撃準備マップ確認（`PrepScreenProc_MapIdle`、`gBmSt.lock == 1`）上でも再発火させます：`gPlaySt.chapterStateBits`（`0x020210b8`）が `PLAY_FLAG_PREPSCREEN`（`0x10`）を保持する間、`DebugTools_PrepHotkeyCheck()` による `PLAY_FLAG_PREPSCREEN` 観測（`gDebugToolsProbe.prepScreenObservedCount`、`0x02031854`）が実行時に `0 -> 1 -> 2 -> 3 -> 4` へ進み、2 回目の `SELECT+R` 押下は冪等で、終了後も稼働中の出撃準備画面へ安全に復帰します。ゲート：`expansion-modern-debugtools-prep-check` の DEBUG 分岐（RELEASE はコンパイル除外された `SELECT+R` ミラーを検証）。ランチャー＋ホットキーがリリースビルドではコンパイル除外されるため debug 専用です。
- **マップハブ経由で 5 つの有界ツールすべてを駆動するライブランタイムシナリオ — 達成済み。** `debugtools-tools-modern-debug.json`（ゲート `expansion-modern-debugtools-tools-check`、ホストテスト `tools/gba-playtest/tests/test_tools_scenario.py`）は実績ある Fast Boot: Chapter 2 マップハブ・プレフィックスを再利用し、本物のマップハブを開き（`registeredActionCount == 10`）、各ツールを実際のハブ行から駆動して、それぞれについて意味論的効果と安全なハブ復帰の両方をアサートします（すべて再配置非依存の `gDebugToolsProbe`/`gPlaySt`/`gBmSt` スカラー）：Unit Inspect はエイリーク（16/16）を解決したうえで別個の確定操作により完全回復を適用し（`unitHealTransactionCount 0 -> 1`；エイリークが満タン開始のため負傷→満タンのバイト厳密 HP 差分はホスト証明が担当）、Convoy 件数は検査／確定追加／再検査を通じて `0 -> 1`、Flag は検査／確定トグルで `0 -> 1`（`chapterIndex == 2`）、RNG シードは検査／確定再シード／再検査を通じて `0x0000ee77 ->
  0x0000690b`、Save State は読み取り専用で `SAVE_COMPAT_CURRENT` と分類（検査回数 `0 -> 1`、Back で不変）。最後のツールの後、最終の `B` でハブが閉じてマップが引き続き操作可能（プレイヤーカーソル `0x06 -> 0x07`）です。ホスト実行テスト（未改変の実ソース `src/debugtools_tools.c`）がライブランタイムを補完するバイト厳密な変更／不正入力証明を担い、コンフィグ引数化されたリリース対称シナリオは同一入力がコンパイル除外済みの全ゼロ・ノーオペレーションであることを証明します。
- **任天堂の旧 `AGBPrint*` プリントプロトコル、対話型デバッガ、および任意メモリエディタ**は引き続き明示的かつ意図的な非目標です。課題 #68 の独立した有界 mGBA デバッグレジスタ転送経路は、これら旧宣言に mGBA 固有のセマンティクスを与えるものではありません。根拠については `reports/debugtools_issue11_closure.md` の「Explicit non-goals」節を参照してください。オンスクリーン BG2 診断行と有界ログリング／アサート記録（`src/debugtools_diag.c`）が本サブシステムの維持される常時可視／照会可能な代替手段です。
- **`bmdebug.c`/`uidebug.c`/`menu_def.c` に残る休眠の章セレクタ／BGM 確定ツールを新しい登録 API へ移行する作業**（天候／索敵が先に移行済み。特に章／遭遇戦セレクタは上記のライブ出撃準備画面ギャップも解消する）はこのクロージャの WHAT には含まれず、スコープの明確な将来作業として残されています。

## リリース安全な mGBA ログ出力（課題 #68）

`include/expansion_log.h` はモダンフレームワーク向けの小型で型付きなメインスレッド専用診断トランスポートを提供します。これは構造化デバッグツールリングとは別個であり、リングが有界な ROM 内診断記録の役割を維持する一方、この API は一時的な開発者メッセージを mGBA の `gba.debug` ロガーへ送信します。

この API は `EXPANSION_LOG_FATAL` から `EXPANSION_LOG_DEBUG` までを受け取り、明示的な `enum ExpansionLogStatus` を返します。`ExpansionLog_Write` は NUL 終端文字列を受け取り、`ExpansionLog_Printf`/`ExpansionLog_VPrintf` は有界な `%`、`%c`、`%s`、`%d`/`%i`、`%u`、`%x`/`%X`、および `%p` 書式化に対応します。メッセージは最大 255 バイトの可視 ASCII と終端文字を収容します。より長いメッセージは `EXPANSION_LOG_TRUNCATED` を返し、未対応の書式や不正な引数は明示的なエラーを返します。

これを制御するのは既存の `FE8_EXPANSION_LOGGING_ENABLED` ゲートのみです。モダン debug ビルドでは有効になり、モダン release ビルドではすべての利便マクロが引数を評価せず `((void)0)` にコンパイルされ、バックエンド・mGBA レジスタアクセス・debug 専用メッセージリテラルがすべて省略されます。アーカイブ agbcc 経路では `src/expansion_log.c` をコンパイルしないため、オブジェクト・レイアウト・動作への影響はありません。意図的に第 2 のログ機能フラグは設けていません。

有効ビルドでは、`ExpansionLog_Init` が mGBA 公式のハンドシェイク値 `0xC0DE` を `0x04FFF780` へ書き込み、`0x04FFF600` の 256 バイトペイロード領域や `0x04FFF700` の送信レジスタへ一切書き込む前に `0x1DEA` の読み戻しを要求します。利用可否はキャッシュされます。ハンドシェイクに失敗すると `EXPANSION_LOG_UNAVAILABLE` を返して何も送信しないため、実機および非対応エミュレータは配信されたかのように装わずフェイルクローズします。この API を割り込みハンドラから、または再入して呼び出してはなりません。

対話型の mGBA SDL キャプチャでは、隔離された設定／ログパスを使用してください：

```bash
mgba -C logToStdout=1 -C logLevel.gba.debug=127 build/expansion-modern/debug/aapcs/fireemblem8.gba
mgba -C logToFile=1 -C logFile=build/mgba-debug.log \
  -C logLevel.gba.debug=127 build/expansion-modern/debug/aapcs/fireemblem8.gba
```

`expansion-modern-debuglog-check MODERN_CONFIG=debug MODERN_ABI=aapcs` は本物の libmGBA コアを通じて決定論的な `FE8LOG ready` 起動メッセージを捕捉します。対応するリリース側コマンドを実行して負例を証明できます：

```bash
make expansion-modern-debuglog-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-debuglog-check MODERN_CONFIG=release MODERN_ABI=aapcs
```

1 つ目のコマンドは **TC-DEBUGLOG-001** を実装します：クリーンな debug ROM から通常起動し、mGBA の `gba.debug` 出力の info レベルで `FE8LOG ready` エントリ 1 件を観測します。ホストスタブも成功・失敗ハンドシェイク、全重大度エンコーディング、書式化、256 バイト境界を実証します。2 つ目は **TC-DEBUGLOG-002** を実装します：release で同一経路を起動してエントリが 0 件であることを観測し、ターゲット ELF がバックエンドシンボルと ready 文字列を省略していることを検証します。両ケースともセーブ・生成データ・ローカライズ・リソース割り当て・デバッグツールリングへの干渉はなく、debug 側のリソース消費は通常のリンカー予算チェックで計測されるコード／ROM データのみです。

## テスター向け手順

[`TC-CORE-006`](../test-cases/core-framework.md#tc-core-006-debug-tools-are-debug-only) はクリーンブートのデバッグハブ手順、各有界ツールの意味論的効果、安全なマップ復帰、およびリリースのコンパイル除外負対照を記録しています。

## 一時的なターンおよび陣営制御（課題 #124）

課題 [#124](https://github.com/laqieer/fireemblem8-expansion/issues/124) は、既存のデバッグツールセッションと課題 #85/#87 のフェイズ制御契約の上に直接重ねられた**フレームワーク機能**です。新たなハブ、フェイズルータ、プロトタイプコールバック、または永続設定面を追加するのではなく、既存のローカライズ済み **Flag/Chapter** サブメニューを拡張します。

サブメニューはステータス行に現在のターン数と赤／緑モードをサンプリング表示します。その有界かつ明示的な確定行は厳密に 1 件の要求を予約します：

- **Apply Turn +1** および **Apply Turn -1** はエンジン範囲 `1..999` のみを受理します。メニューオーバーライド ID は独立して `0xF6` および `0xFC` に予約されており、`0xFC` が Music Preview の `0xFB` オーバーライドと衝突してはなりません（`DebugToolsOverrideIdRegistryTests` で検証、[`TC-DEBUGTOOLS-OVERRIDE-DEDUP-001`](../test-cases/debugtools.md#tc-debugtools-override-dedup-001-real-guard-debug-override-id-registry-and-negative-controls) 参照）。
- **Apply Red/Green CPU** は明示的な 1 フェイズ分の通常コンピュータ経路を記録します。
- **Apply Red/Green Block** は要求された直後の赤または緑コンピュータフェイズのみを抑制し、その次のフェイズ開始前に通常のコンピュータ経路へ復元します。

要求が受理されるのは、マップが安定した操作可能な青 `PLAYER` フェイズにある間だけです：マップとプレイヤーフェイズの Proc が生存しており、プレイヤー行動・コンピュータ／バーサークフェイズ・イベント・戦闘・フェード・カメラ Proc のいずれもマップを所有しておらず、かつ課題 #85 が失敗を報告していないことが必要です。`GetGameLock()` は通常の安定マップ時の 1、または稼働中のデバッグツールセッションが追加ロック 1 つを所有している間の厳密な 2 に等しくなければならず、孤立ロックや過剰ロックは拒否されます。これら所有権ガード下での直接要求 API 呼び出しはフェイルクローズし、拒否テレメトリをインクリメントして `DEBUGTOOLS_PHASE_CONTROL_ERR_UNSAFE_BOUNDARY` を記録し、サンプリングされたターン／モードを更新しますが、要求の予約・適用・復元は決して行いません。保留できる要求は 1 件のみで、2 件目は元の要求を上書きせず型付き保留エラーを返し、元の要求はその後通常ライフサイクルで消費または失効します。要求はメニューコールバックから直接適用されません。`BmMain_StartPhase` が引き続き唯一の陣営ルータであり、該当境界で一致する赤／緑要求を消費します。ターン要求はフェイズ切り替え後かつ `RunPhaseSwitchEvents` より前に適用されるため、遷移先陣営のイベントは要求されたターンを観測します。`BLOCKED` 要求は通常およびバーサークの両コンピュータ子を迂回してマップメインをトラップ前末尾へ直接ジャンプさせます。そのため赤軍は架空のトラップ処理なしに進行し、緑軍は次フェイズ前に原作の `gProcScr_UpdateTraps` および `DecayTraps` 処理を維持します。

赤軍および緑軍に対する `PLAYER` は閉じた型付き拒否です。既存の `PlayerPhase_CommitActiveUnitMove` は青軍ユニットしか確定しないため、他陣営をそこへ流しても安全なセマンティクスを証明できないためです。青軍も同様に閉じた拒否です：課題 #85 が唯一の青軍コントローラであり、課題 #87 がその 1 フェイズ委譲アダプタであり続けます。したがって稼働中の #85/#87 青軍コンピュータフェイズでは、重複所有者を作るのではなく本サブメニューの要求を拒否します。

要求はポインタやヒープ割り当てのない固定サイズ EWRAM 状態です。新規マップ、リスタート、再開、`EndBMapMain`、および強制デバッグツールセッション・クリーンアップによってクリアされます。予約済み要求のリセットは失効／復元を記録し、セーブ・中断・章変更・タイトル復帰・ソフトリセットへ持ち越されることはありません。完了したターン編集は編集前のターン数をデバッグ所有 EWRAM にのみ保持します：すべての `WriteSuspendSave` 経路は不変のプレイ状態スナップショットを通じて一時的にその元のターン数をシリアライズし、フェイズイベント用にライブの要求ターンを復元します。最終中断フィールドもセーブブロック公開前に同一の保持値から書き込まれます。自然な緑→青のターン増加のたびにその保持ベースラインもエンジンの 999 上限付きで進むため、以降のセーブは編集前値で凍結されず通常の永続ターン進行に従います。よって新規の Resume は現在の永続ベースラインを復元し、対照側と編集側の全 SRAM イメージは既定のビルドメタデータ正規化範囲を除き一致します。さらに PlayerPhase スケジューラが `PlayerPhase_MainIdle` 外にある間、アクティブユニットが生存中の MU を所有している間、またはユニット行動パイプラインが稼働中の間も要求は拒否されます。移動・戦闘・アイテム・救出の各段階では境界オーバーライドを予約できません。debug ビルドではプローブがサンプリングされたターン／モードに加え、要求・適用・拒否・失効・復元の各カウンタと最後の型付き要求・結果を記録します。release ビルドは課題 #124 以前の `gDebugToolsProbe` サイズとゼロ契約を維持したまま、要求状態・フェイズ制御プローブ拡張・すべての `DebugToolsPhaseControl*` コードを物理的に省略します。`gPlaySt.config.debugControlRed`/`debugControlGreen` ビットの読み書きは一切行わないため、セーブレイアウト・エポック・設定アイデンティティ・生成データ・アーカイブ動作はいずれも不変です。

既存のサブメニューは引き続き有界であり、8 有効行＋終端で `MENU_ITEM_MAX == 11` 未満です。新規 9 メッセージ ID（121–129）はすべて安定しており制作済み全カタログで翻訳済みですが、`debug_only` 出力によりリリース ROM からはカタログ索引と UTF-8 ペイロードが省略されます。debug 専用要求状態は ARM オブジェクト検査により 16 バイト以内に有界化され、48 バイトのプローブ拡張も debug 専用で release の EWRAM／レイアウトを保持します。

### TC-DEBUGTOOLS-PROTOTYPE-002: 一時的なターンおよび陣営制御

- **機能／起票課題:** `transient-debugtools-phase-control` / [#124](https://github.com/laqieer/fireemblem8-expansion/issues/124)。
- **サポート対象構成または成果物:** 正例経路はモダン AAPCS debug ROM、省略負例は対応するモダン AAPCS release ROM。
- **前提条件とクリーンな開始状態:** 手動利用時はイベント・戦闘・フェード・カメラ移動・アクティブユニット行動のない通常の青 `PLAYER` フェイズのクリーンなライブマップから開始します。決定論的自動化は課題 #87 の再開済み第 2 章マップフィクスチャを再利用して同一の安定状態へ到達します。
- **操作手順:** マップデバッグハブを開き、**Flag/Chapter** を開いてターン／赤／緑の状態を確認し、ローカライズ済みの **Apply** 行を 1 つ選択してハブを閉じ、現在の青フェイズを終了します。`BLOCKED` の場合は要求された赤または緑フェイズがいずれのコンピュータ子も動作せずに通過することを確認します。緑軍は通常のトラップ更新／減衰末尾を引き続き実行し、その次の同陣営フェイズで通常のコンピュータ制御に戻ることを確認します。
- **期待結果:** 1 回の確定要求が要求・適用・復元のテレメトリ遷移を 1 回生成します。ターンは切り替え後かつ遷移先陣営フェイズイベント前に変化し、ブロックされた陣営は 1 回スキップされ、赤／緑 CPU は既存経路のままで、サブメニュー／ハブ終了後にマップ入力が復帰します。自動境界中断セーブは編集前ターンを保存し、ライブ境界が要求ターンを観測しても新規の通常 Resume はその永続元ターンを復元します。その後の自然な緑→青遷移で、ライブと永続の両ターンが通常の 999 上限スケジューラを通じて 1 つ進みます。
- **負の対照:** Back／キャンセルは状態を変更しません。範囲外ターン、青／不明陣営、`PLAYER` モード、稼働中イベント／戦闘／カメラ状態、保留中要求、移動／MU、戦闘、アイテム、救出、稼働中の #85/#87 青コンピュータ所有権、強制ライフサイクルリセット、およびリリース入力は永続書き込みを行わずに拒否／失効します。リリースオブジェクトは要求シンボルを省略しプローブ項目をゼロのままにします。反復・失敗・失効・リセットされた中断セーブ経路もライブターンを復元しシリアライズ差し替え状態を残しません。
- **相互作用およびセーブ互換性:** 課題 #85 に依存し課題 #87 のスタック子であり、独立コントローラを持たず、課題 #87 の青マーカーとも競合せず、機能フラグ・セーブフィールド・移行・エポック・設定アイデンティティ入力のいずれもありません。
- **自動化:** `test_debugtools_phase_control.py` が有効／敵対的状態のもとで実要求関数、`BmMain_ChangePhase`、`BmMain_StartPhase`、強制マップ終了、および強制デバッグツールセッション・クリーンアップを実行し、フェイズイベント順序、BLOCKED 下で対象バーサーク子が迂回されつつ緑トラップ更新／減衰が維持されること、戦闘／フェード拒否、ARM 要求状態上限、リリースレイアウト／シンボル省略、全制作ロケール、および反復／失敗／失効中断ライター敵対条件を検証します。`expansion-modern-debugtools-phase-control-check` の libmGBA シナリオはライブサブメニューから **Apply Turn +1** を選び、課題 #87 のネイティブ 1 フェイズ Charge プロファイルと再開済みマップフィクスチャで本物の赤軍境界を跨ぎ、実際の自動中断を捕捉して既存メタデータ範囲のみ正規化した編集側／対照側の全 SRAM イメージを比較し、続いて新しいエミュレータプロセスを起動して保存された元ターンを再開します。さらに後続の青軍境界捕捉により、保持中断ベースラインが本来の次ターンへ進んでから 2 回目の新規 Resume が行われることを証明します。対応するリリースの全ゼロ負例も実行します。
- **後始末と制約:** Back で終了し、無視対象成果物の削除にのみ `make clean_fast` を使用してください。本機能は赤／緑軍の手動操作、永続 AI ポリシー、任意ターン編集、戦略システム、または原型プロトタイプメニュー移植ではありません。

## 型付きの視覚／状態診断（課題 #127）

課題 #127 は既存のハブに対して読み取り専用・固定レイアウトの診断プロバイダと 2 つの有界ビューを追加します。新たなアクションは登録しないため、組み込み ID `1..10`、コントリビューター ID `11..65535`、両 9 エントリ容量、および結合レジストリのイントロスペクションは不変のままです。

```c
enum DebugToolsResult DebugTools_CaptureDiagnostics(
    struct DebugToolsDiagnosticsSnapshot* out);
```

`struct DebugToolsDiagnosticsSnapshot` は厳密に `0x40` バイトです。その有効性マスクが共通・マップ・カーソル・ユニット項目を分離しているため、利用不可の値が本物のゼロと取り違えられることはありません。共通項目は捕捉シーケンス、ゲームクロック、Proc 数、3 ワード RNG 状態、登録アクション数、構造化ログ件数／最終コード、およびアサート件数／最終コードです。マップ／出撃準備項目は章、ターン、陣営、天候、索敵範囲、カーソル座標、および境界検査済みカーソル下ユニットのスロット、キャラクター／クラス ID、現在／最大 HP です。

プロバイダはメインスレッド専用であり、権威あるホットキー呼び出し箇所から開かれたセッション中のみ成功します。`NULL` は `DEBUGTOOLS_ERR_INVALID_ARGUMENT`、タイトル／マップ／出撃準備の競合時は `DEBUGTOOLS_ERR_CONTEXT_UNAVAILABLE`、無効ビルドでは非 NULL 出力をゼロクリアして `DEBUGTOOLS_ERR_DISABLED` を返します。捕捉処理は RNG を進めず、ログも書かず、ゲームプレイ状態を変更せず、SRAM にも一切触れません。

登録済みアクションページの先で `R` を押すと State、次に Engine へ進み、さらに最初のアクションページへ戻ります。各診断ビューは読み取り専用行 8 行、Refresh、Back の 10 有効行で構成され、`MENU_ITEM_MAX == 11` 未満に収まります。捕捉はビュー進入時とエッジ検出された Refresh 押下ごとに 1 回実行され、タイマーや毎フレーム更新は行いません。

| コンテキスト | 利用可否 |
| --- | --- |
| タイトル | `Title_IDLE`；共通／RNG／ログ／アサート／Proc／アクション項目のみ |
| ライブマップ | `PlayerPhase_MainIdle`；全マップ／カーソル項目、有効なカーソル下ユニットがいる場合のみユニット項目 |
| 出撃準備 | `PLAY_FLAG_PREPSCREEN` 付きの `PrepScreenProc_MapIdle`；同様の検証済みマップ／ユニット項目 |
| 戦闘、戦闘イベント、マップアニメ、フェード、その他画面 | 表示書き込み前に利用不可 |

戦闘画面ではそのレンダラが BG、OBJ、ウィンドウ、ブレンド、パレット、場合によっては HBlank 状態まで所有しているため、引き続き利用不可です。休眠中のモノクロ／状態ショートカット、製品版の `DebugMapMenu_DisplayInfo*`、任意イベント／メモリ／Proc ブラウザ、VRAM/OAM 見積もり、およびパフォーマンスプロファイリングは引き続き非目標です。

### 表示所有者と復元

`PROC_SET_END_CB` を備えた単一の Proc が組み込みセッションを所有し、すべてのメニューはそのブロッキング子となるため、通常の Back、遅延アクション／ビュー／サブメニュー遷移、`EndAllMenus`、明示的な強制終了、所有者の `Proc_End`、およびソフトリセットのすべてが冪等な所有者終了コールバックへ収束します。最初のメニューより前に BG0/BG1 の矩形領域、BG オフセット、アクティブフォントポインタ／カウンタ、アニメパレットエントリ、およびゲームロック基準値を退避します。終了時にはそれらを復元し、BG 同期を予約した後にのみセッションガードを解放します。

診断所有者と診断ビューは、カーソル下ユニットエディタの有界サブメニュー状態とは独立に、捕捉された矩形内で通常の `MenuProc`/`Text` 描画を使用します。この機能は通常の debug ビルドに永続的なシーケンス／コンテキスト状態として `0x08` バイトを追加します。専用スカラーランタイム成果物はテスト定義の下でのみプローブを追加します。release は所有者／ビュー／退避領域を省略し、公開の無効スタブのみを保持します。アーカイブ経路にはソース・リンカ・レイアウトのいずれも変更がありません。

正規の人間向け手順およびスカラーのみのホスト／libmGBA 対応付けは [`TC-DEBUGTOOLS-DIAGNOSTICS-001`](../test-cases/debugtools.md#tc-debugtools-diagnostics-001-typed-state-and-engine-diagnostics) です。スクリーンショットやフレームバッファハッシュは受入オラクルではありません。

## 手動テストでの使い勝手修正（課題 #599）

課題 #599 は `MODERN_CONFIG=release`（`FE8_EXPANSION_DEBUGTOOLS_ENABLED=0`）および `FE8_ARCHIVAL_BUILD` を一切変更せず（リリース差分 `0` バイト）、モダン `debug` ビルドにおけるライブ手動テスト（`2026-12-22 16-16-57.mp4`）で報告された 7 件の使い勝手および正確性の不具合を修正します：

- **Weather（`src/debugtools_actions.c`）**: `DebugMenu_WeatherDraw`/`Idle` が `NULL->unk_58`（GBA BIOS `0x00000058`、`zh-Hans` で `"被盗走了"` と表示）を参照外しする原因となっていた壊れた `ProcScr_DebugMonitor`（`{ PROC_END }`）依存を、自前の `sWeatherSelectedIndex` 状態、`SetWeather()`、および `MSG_6B1..MSG_6B7` へ置き換え（`src/bmdebug.c` は未改変のまま）。
- **Fog（`src/debugtools_actions.c`）**: 反転していた `gTextIds_OnOff[]` 表示（`chapterVisionRange == 0` のとき `OFF`、有効時は `ON <N>`）を修正し、非索敵章でのライブ索敵有効化に対応（`0` から `RIGHT` でデフォルト視界 `3` または `initialFogLevel` を有効化、`LEFT`/`RIGHT` で `0..8` を段階変更、`A` で `UpdateMapViewWithFog()` 経由の `0 <-> default` トグル）。
- **コンテキストゲーティング（`src/debugtools_registry.c`、`src/debugtools_diagnostics.c`）**: タイトル画面ではマップ／キャンペーン専用アクション（`Weather`、`Fog`、`Unit Inspect`、`Convoy Inspect`、`Flag/Chapter`）を `MENU_DISABLED` とし、出撃準備 `AtMenu` では `Weather`、`Fog`、`Unit Inspect` を `MENU_DISABLED` とすることで、行インデックスを安定させたままタイトル／出撃準備背景の破損を防止。
- **直接 Fast Boot: Chapter 2（`src/gamecontrol.c`）**: `DebugTools_ConsumePendingChapter2Launch()` を（`Chapter/Skirmish` と同様に）`NODE_IDE` での `LGAMECTRL_EXEC_BM_EXT` へルーティングし、ワールドマップのチュートリアルとカットシーンをスキップ。
- **Unit Inspect（`src/debugtools_tools.c`）**: 行 0–1 にローカライズ済みキャラクター名とクラス名を表示（`DebugToolsTools_UnitMenuOnInit` で初期カーソルを行 2 の `Confirm Heal to Full` へ配置）、ステータスバナーに `<Name> cur/max` を表示、生 16 進の代わりに `GetUnitStatusName()` による可読状態異常表示、および AI1/AI2 値の横に簡潔なローカライズ済みプリセット説明を表示。
- **Convoy Inspect（`src/debugtools_tools.c`）**: 耐久 0 の `ITEM_VULNERARY` が無言追加されていた問題を、`MakeNewItem()` で最大耐久を付与する対話型の有効アイテムピッカー（`LEFT`/`RIGHT`、`L` で `1..ITEM_ID_CONFIGURED_CAP` を +10 送り、初期値 `ITEM_VULNERARY`）および格納済みアイテム名と残回数を表示する輸送隊スロット閲覧行へ置換。
- **Flag/Chapter および R-HelpBox（`src/debugtools_tools.c`、`src/debugtools_registry.c`、`texts/expansion/*`）**: ライブ `ON`/`OFF` 表示付きの `LEFT`/`RIGHT` 章フラグ ID 選択、より分かりやすい `C<ch> T<turn>` ステータスと `zh-Hans` の `禁止行动` ラベル、およびネイティブの `R` ボタンヘルプボックス（`MenuAutoHelpBoxSelect` ＋ `StartHelpBoxString`、タイトル画面外に制限し強制クリーンアップ時に閉鎖）を追加。新規追加のカタログキーはすべて `"emission": "debug_only"` を指定。

依存関係：既存の Debug-Tools レジストリ／診断／アクション／ツール／gamecontrol および `texts/expansion/` カタログ（`debug_only`）。競合：なし。テスター向け手順：[`TC-DEBUGTOOLS-USABILITY-001`](../test-cases/debugtools.md#tc-debugtools-usability-001-functional-weatherfog-titleprep-context-gating-direct-fast-boot-unitconvoyflag-usability-and-r-helpbox)。

### 課題 #610 診断更新、フラグフェイズ制御の視認性、およびサブメニュー仕上げ

- **診断 `Refresh` の VRAM 安全性（`src/debugtools_registry.c`、`src/debugtools_registry_legacy.inc`、`src/debugtools_tools.c`）**: `DebugToolsHub_BuiltinActionRowDraw`、`DebugToolsTools_LocalizedMenuItemDraw`、`DebugToolsFlag_TurnMenuItemDraw`、および `DebugToolsFlag_ModeMenuItemDraw` のすべてで描画前に `ClearText(&item->text)` を呼び出し既定の白文字色をリセットすることで、`State`/`Engine` の `Refresh` で `RedrawMenu(menu)` を繰り返しても `item->text` に追記されず隣接バナーの VRAM タイルへ溢れないように修正。
- **一貫した `Engine` の `PROC` スナップショットとラベル付き `State` の N/A 行（`src/debugtools_registry.c`）**: 診断ビューは `StartMenuCore` が診断用 `MenuProc` と `MenuItemProc` 群を生成した直後に初期スナップショットを再取得し（初回 `Refresh` 時の `8 -> 17` の `PROC` ジャンプを解消しつつ厳密な `captureCount == 6` を維持）、利用不可の `State` マップ／ユニット行は `N/A` の前にローカライズ済み項目ラベル（`CH`/`W`/`U`/`HP`）を前置。
- **Flag/Chapter の出撃準備ゲーティングと保留ターン視認性（`src/debugtools_tools.c`、`texts/expansion/*`）**: 安全なプレイヤーフェイズ境界外（出撃準備画面など）ではフェイズ制御の行 1–6 を `MENU_DISABLED` で無効化し、保留中のターンオーバーライドはバナーで `T<cur>><target>` として緑色行ハイライト付きで描画し、`debug.help.flag_turn`/`debug.help.flag_faction` で 1 件保留・次フェイズ適用の契約を明示。
- **Save State の `(S:<state>)` バナー、BGM ヘッダ、および R-HelpBox（`src/debugtools_tools.c`、`src/debugtools_music.c`、`texts/expansion/*`）**: 非タイトル時の `Save State` が `Title Only` と並んで検査済み `(S:<state>)` コードを保持し、`BGM Preview` がライブの `BGM <idx>/<total> (#<id>)` ヘッダバナーを描画し、`RNG Inspect`、`Save State`、`BGM Preview` にローカライズ済み `debug_only` の `R` ボタンヘルプボックス（`170..172`、リリース差分ゼロ）を配線。

依存関係：既存の Debug-Tools レジストリ／診断／ツール／音楽および `texts/expansion/` カタログ（`debug_only`）。競合：なし。テスター向け手順：[`TC-DEBUGTOOLS-DIAGNOSTICS-REFRESH-001`](../test-cases/debugtools.md#tc-debugtools-diagnostics-refresh-001-diagnostics-refresh-vram-safety-consistent-engine-proc-count-flag-prep-gatingpending-turn-banner-and-savebgm-polish)。

