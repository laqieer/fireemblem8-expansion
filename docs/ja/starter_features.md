# スターター機能 (issue #6)

🌐 [English](../starter_features.md) | **日本語** | [简体中文](../zh-Hans/starter_features.md)

## オプションのカジュアル敗北ポリシー (issue #34)

`EXPANSION_CASUAL_MODE` は独立したデフォルトオフの GNU Autoconf/Make/C フラグです
（`./configure --enable-casual-mode`）。有効時、公開シーム `ExpansionCasualMode_MarkDefeat` は
通常の戦闘および闘技場での味方敗北ハンドラからのみ呼び出されます。`ChapterChangeUnitCleanup` は
章境界でマークされたユニットを復帰させ、PID・クラス・能力値・所持品・BWL 敗北記録・既存の
セーブ／中断シリアライズを保持します。

イベントによる脚本上の死亡、地形ギミック、明示的な永久離脱は引き続き直接 `UnitKill` を呼び出し、
マークされません。マーカーは通常セーブでは既存パック済みユニット状態フラグの未使用ビット、中断セーブでは
既存フル状態ワードを占有するため、セーブレイアウト変更や `EXPANSION_SAVE_COMPAT_EPOCH` の更新は不要です。
無効／デフォルト経路ではユニットを一切マーク・復帰しません。スターターメカニクス／コンテンツ／ローカライズ
各フラグとの依存・競合はなく、サポートされる組合せは厳格な2値検証を受けるデフォルト (`0`) とオプトイン (`1`)
プロファイルのみです。

独立した4つのデフォルトオフビルドフラグが、既存のモダンビルド上にオプトイン型の
*ランタイム／設定／フック／QoL／コンテンツ* スターターサーフェスを追加します。Sprint 1 では
メカニクスシームとプレイヤー向け QoL オーバーレイを提供し、issue #10 の型付き拡張アイテム ID が
`master` にマージされたことを受けて Sprint 2 では同梱の**生成データコンテンツ例**を追加しました。

すべてのフラグの既定値は `0` であるため、デフォルトビルド（およびモダン `-D` フラグを受け取らない
レガシー agbcc ビルド）はこれら機能を一切リンクせず原作挙動を維持します。

Issue #42 の `EXPANSION_AOE_REFERENCE` は別個のオプションモジュールであり、5つ目のスターターフラグでも
スキル／コンテンツカタログでもありません。これら4フラグとの依存・競合はなく、詳細は [`../aoe.md`](../aoe.md)
を参照してください。

## テスター向けケース

登録済み手順と正確なソースプロファイルは [`docs/test-cases/optional-gameplay.md`](../test-cases/optional-gameplay.md)
にあります。[`TC-GAMEPLAY-001`](../test-cases/optional-gameplay.md#tc-gameplay-001-mechanics-registry-applies-ordered-bounded-hooks)
から [`TC-GAMEPLAY-005`](../test-cases/optional-gameplay.md#tc-gameplay-005-casual-defeat-restores-ordinary-player-defeats-only)
がレジストリ・Full-HP Guard・危険範囲・Sample Charm・カジュアル敗北ポリシーを網羅し、
[`TC-PLAYTEST-CAP-DIAGNOSTIC-001`](../test-cases/optional-gameplay.md#tc-playtest-cap-diagnostic-001-starter-content-invalid-cap-diagnostic-remains-actionable)
がスターターコンテンツのデフォルト上限時コンパイル診断を網羅し、
[`TC-GAMEPLAY-007`](../test-cases/optional-gameplay.md#tc-gameplay-007-optional-gameplay-profiles-compose-without-changing-saves)
がサポート組合せと依存エラーを網羅します。カタログはすべての決定論的結果を既存のホスト／ROM 自動化へ
対応付けており、これらデフォルトオフ機能を有効化するものではありません。

## ビルドフラグ

| Autoconf オプション | Make 設定 | C マクロ (`include/expansion_config.h`) | 既定値 | 効果 |
|---|---|---|---|---|
| `--enable-mechanics-hooks` | `EXPANSION_MECHANICS_HOOKS` | `FE8_EXPANSION_MECHANICS_HOOKS` | `0` | 公開の戦闘ステータス計算フックレジストリをリンクする。 |
| `--enable-mechanics-sample` | `EXPANSION_MECHANICS_SAMPLE` | `FE8_EXPANSION_MECHANICS_SAMPLE` | `0` | 同梱サンプルメカニクスを登録する。**メカニクスフック必須。** |
| `--enable-danger-overlay-menu` | `EXPANSION_DANGER_OVERLAY_MENU` | `FE8_EXPANSION_DANGER_OVERLAY_MENU` | `0` | プレイヤー向け危険範囲オーバーレイのマップメニュー項目を有効化する。 |
| `--enable-starter-content` | `EXPANSION_STARTER_CONTENT` | `FE8_EXPANSION_STARTER_CONTENT` | `0` | 同梱の生成データコンテンツ例をリンクする。**メカニクスフックと `--with-item-id-cap=0xCE` 以上が必須。** |

GNU Autoconf でプロファイルを永続化するには次を実行します。

```bash
./configure --enable-mechanics-hooks --enable-mechanics-sample
make

./configure --enable-danger-overlay-menu
make

./configure \
    --enable-starter-content \
    --enable-mechanics-hooks \
    --with-item-id-cap=0xCE
make
```

単発の Make 上書きも引き続き利用できます。

```bash
make expansion-modern-rom EXPANSION_MECHANICS_HOOKS=1 EXPANSION_MECHANICS_SAMPLE=1
make expansion-modern-rom EXPANSION_DANGER_OVERLAY_MENU=1
FE8_ITEM_ID_CAP=0xCE make expansion-modern-rom \
    EXPANSION_STARTER_CONTENT=1 EXPANSION_MECHANICS_HOOKS=1
```

### 検証

`scripts/modernize/expansion_config.py` がすべてのモダンコンパイル／リンク前に各フラグを検証し、
`configure` も生成 Make フラグメントを書き出す前に同じバリデータを呼び出します。

* 各フラグは厳密に `0` または `1` でなければならず、`-1`、`2`、非数値テキストは具体的な対処メッセージ付きで失敗します。
* `EXPANSION_MECHANICS_HOOKS=0` で `EXPANSION_MECHANICS_SAMPLE=1` を指定するとハードエラーになります
  （サンプルはフックオフ時にリンクされないレジストリ*経由*で登録されるため）。同じ関係は多層防御として
  `include/expansion_config.h` のコンパイル時 `#error` にも実装されています。
* `EXPANSION_STARTER_CONTENT=1` は**2つ**の依存関係を持ち、それぞれ個別の対処メッセージおよびコンパイル時
  `#error` で拒否されます。
  * `EXPANSION_MECHANICS_HOOKS=1`（`include/expansion_config.h`）— 同梱コンテンツメカニクスも同じ公開レジストリ経由で登録されるため。
  * `ITEM_EXPANSION_CE` に実際に到達するアクティブアイテム ID 上限（`id_space.h` をインクルードする
    `include/expansion_starter_content.h`）。`modern.mk` は現行の `FE8_ITEM_ID_CAP` を `--item-id-cap`
    として `expansion_config.py` へ渡すため、Python・Make・C のすべてが同じ形で失敗します。

  依存関係は意図的に**一方向**です。issue #10 の ID 空間プラットフォームはこのフラグに一切依存しないため、
  `EXPANSION_STARTER_CONTENT=0` の拡張上限ビルドは任意の上限で引き続き有効かつ独立検証可能な基盤ビルドです。

### 設定アイデンティティとセーブ形式

4つのフラグはすべて SHA-256 設定アイデンティティフィンガープリント（全モダン ROM の `ExpansionMetadata`
に埋め込まれる `FE8_EXPANSION_CONFIG_FINGERPRINT`）へ織り込まれ、生成される `expansion_build_metadata.json`
にも明示フィールドとして現れます。したがっていずれのフラグ切替もフィンガープリントを決定論的に変化させます。

これらフラグは**診断アイデンティティ専用**であり、セーブ形式には一切触れません。どのフラグを切り替えても
`EXPANSION_SAVE_COMPAT_EPOCH` や `ExpansionSaveMeta`/セーブブロック配置は変わらず、フィンガープリントは
意図的にセーブ互換キーに含まれていないため、フラグ変更で既存セーブが非互換扱いになることはありません。
（`EXPANSION_SAVE_COMPAT_EPOCH` は現在の既定値 `2` のままで、これは issue #18 sprint 2 の無関係な
`struct ExpansionUserPrefs` 変更によって `1` から独立更新されたものです — 現行値と履歴は
`docs/save_format.md` と `docs/migration_registry.md` を参照。この更新は本ページのどのフラグとも無関係です。）
埋込 `ExpansionMetadata` 構造体レイアウトも変わらない（新規ビットマスクなし）ため、`verify_rom_header.py` の
レイアウト変更は不要です。

## 公開メカニクスフックレジストリ

`include/expansion_mechanics.h` + `src/expansion_mechanics.c`。`src/bmbattle.c` を手編集する代わりに、
狭く型付けされた単一シームを通じて原作の戦闘ステータス計算を拡張できる小型固定容量レジストリです。
デバッグツールレジストリとはストレージ・ルータ・メニュー結線を一切共有しません。

### API 契約

```c
enum ExpansionMechanicsResult ExpansionMechanicsRegister(
    const char* key, const char* label,
    ExpansionMechanicsBattleStatFunc callback);

int         ExpansionMechanicsCount(void);
const char* ExpansionMechanicsKeyAt(int index);   /* NULL out of range */
const char* ExpansionMechanicsLabelAt(int index); /* NULL out of range */
enum ExpansionMechanicsResult ExpansionMechanicsLastResult(void);
int         ExpansionMechanicsIsApplying(void);
void        ExpansionMechanicsReset(void);
void        ExpansionMechanicsInstallBuiltins(void);
void        ExpansionMechanicsApplyBattleStats(
                struct BattleUnit* subject,
                const struct BattleUnit* opponent, u16 battleConfig);
```

コールバックは完全に型付けされており、変更可能な `struct BattleUnit* subject` と読み取り専用の
`struct ExpansionMechanicsContext`（const な相手 + `BATTLE_CONFIG_*` フラグ）を受け取ります。
`void*` や生のアイテム／キャラクター ID が境界を越えることはありません。

| 特性 | 契約 |
|---|---|
| 容量 | `EXPANSION_MECHANICS_MAX = 8`。9件目の登録は `ERR_CAPACITY` を返す。 |
| 順序 | 決定論的な登録（末尾追加）順。`KeyAt`/`LabelAt` で参照可能。 |
| エラー | 明確に区別されたコード: `DISABLED` / `NULL_ARG` / `KEY_LENGTH` / `LABEL_LENGTH` / `DUPLICATE` / `CAPACITY` / `REENTRANT`。非 OK コード時はレジストリ無変更。 |
| 寿命 | `key`/`label` は固定内部バッファへコピーされるため呼出元文字列の寿命維持不要。双方とも空不可で `EXPANSION_MECHANICS_KEY_SIZE` (24) / `_LABEL_SIZE` (32) 内で NUL 終端必須。 |
| 再入 | 適用中の登録は拒否 (`ERR_REENTRANT`)。走査中のテーブルをメカニクスが増やすことは不可。 |
| 無効時 | `HOOKS=0` では全入口が `ERR_DISABLED` / no-op を返す軽量スタブとなり、常時リンクされる `gExpansionMechanicsProbe`（意味カウンタのみ）は全ゼロ維持。 |

### シームの位置

`ComputeBattleUnitStats()`（`src/bmbattle.c`）は原作の基本ステータス計算完了後かつ特効計算前に、
対象ごとにちょうど1回 `ExpansionMechanicsApplyBattleStats()` を呼び出します。呼出は
`#if FE8_EXPANSION_MECHANICS_HOOKS` で囲まれているため、デフォルト／レガシービルドはシームへの参照を
一切持たず**原作と同一の戦闘ステータス**を計算します。（これはホストテストとデフォルト無効ランタイム負例で
実証される挙動／ステータス同一性の主張であり、他ビルドとの ROM バイト完全一致の主張ではありません。
`docs/issue-resolution-policy.md` のとおりサポート対象モダン経路にバイト一致要件はなく、各ビルドは自身の
コミットと設定フィンガープリントを埋め込むため ROM バイトは正当に異なります。）有効時は初回利用時に組込処理が
登録され、すべての登録メカニクスが順に実行されます。

### サンプルメカニクス ("Full-HP Guard")

`EXPANSION_MECHANICS_SAMPLE=1` はステータス個別分岐ではなく公開 `ExpansionMechanicsRegister()` API
経由で、コンテンツ非依存の汎用メカニクスを登録します。対象ユニットが HP 満タンのとき厳密に上限クランプされた
`+1` の `battleDefense` を付与します。読み取るのは対象自身の HP のみ（数値 ID なし）で、
`ComputeBattleUnitStats()` が走る全コンテキスト（実戦・戦闘予測 UI・闘技場）に適用されるため
戦闘予測と実戦結果が一致します。

### 拡張手順

1. 既に計算済みの `subject` 戦闘ステータスを有界範囲で調整する `static void MyMechanic(struct BattleUnit* subject, const struct ExpansionMechanicsContext* ctx)` を書く。
2. 初期化時に1度だけ `ExpansionMechanicsRegister("my.key", "My Label", MyMechanic)` で登録する。
3. 自身のビルドフラグでゲートし、`ComputeBattleUnitStats()` は直接編集しない。

## 同梱コンテンツ例 (Sprint 2)

`EXPANSION_STARTER_CONTENT=1` は、3つの公開シームが**一切の特別扱いなし**に組み合わさることを示す
フレームワーク唯一の実演サンプルをリンクします。

| シーム | 寄与内容 |
|---|---|
| **config** | 上記2つの依存関係を持つ厳格な 0/1 フラグ `FE8_EXPANSION_STARTER_CONTENT`。 |
| **data** | `src/data/items_expansion.json` に記述され通常の生成データパイプライン経由で `gItemData[ITEM_EXPANSION_CE]` へ出力されるフレームワーク作成アイテムレコード `ITEM_EXPANSION_CE`。生成 C は一切手編集しない。 |
| **hook** | 既存の単一導入点 `ExpansionMechanicsInstallBuiltins()` から公開 `ExpansionMechanicsRegister()` API 経由で登録される1つのメカニクス。`src/bmbattle.c` は無変更。 |

### 作成レコード

| フィールド | 値 | 理由 |
|---|---|---|
| `item` | `ITEM_EXPANSION_CE` | 型付きシンボル拡張 ID。issue #6 の実装ソースには生の `0xCE` が一切出現しない。 |
| `authoringName` | `"Sample Charm"` | レコード自体にリテラル記述され、コンテンツプロファイル専用のビルドローカルテキスト表へ生成される**オリジナル**表示名（下記参照）。 |
| `authoringDescription` / `authoringUseDescription` | オリジナルテキスト | 生成監査カタログにのみ出力される作成／監査用テキスト — 下の「説明文が*行わない*こと」参照。 |
| `nameTextId` / `descTextId` / `useDescTextId` | *未設定* (`0`) | メッセージを一切束縛しない。フレームワーク作成レコードは共有ハフマン圧縮メッセージ表へ追記してはならない（下記参照）。 |
| `weaponType` | `ITYPE_ITEM` | 空スロットではない実在の非武器アイテム。 |
| `attributes` | `IA_UNSELLABLE` | 意味のある実属性ビット。 |
| `maxUses` | `3` | エンドツーエンドで観測可能: `MakeNewItem()` がパックし全ランタイムアイテム半語が `0x03CE` となる。 |
| `iconId` | `222` | **既存**のアイコンスロット。 |

**著作権衛生。** 原作のメッセージ索引・アイテム名・アイコン絵柄を近道として流用せず、**新規グラフィックアセットも
追加しません**。`iconId 222` は何も描かれていない純粋な幾何学プレースホルダ（中空の枠に斜め線が入った原作自身の
未使用タイル `item_icon_unused_9`）を意図的に選んでいます。

**メッセージを束縛しない理由。** `texts/texts.txt` は無条件に1つの共有ハフマン圧縮 blob（`src/msg_data.c`）へ
コンパイルされます。したがってコンテンツ専用メッセージを追加するとデフォルトや機能オフを含む**全ビルド**の
テキスト blob が再エンコードされ、オプトイン機能が起こしてはならないデフォルト同一性の回帰を引き起こします。
本ブランチの初期版はまさにそれを行って 14 個の savecompat ベースラインを再導出していましたが、両方とも
差し戻されました（`reports/issue6_closure.md` の「Policy remediation」参照）。代わりにアイテムのオリジナル
表示名は下記の設定ゲート付きコンテンツテキスト経路で記述します。

### 設定ゲート付きコンテンツテキスト

アイテム表示名は本物のオリジナル作成コンテンツでありながら、デフォルトビルドのコストは完全にゼロです。

```
src/data/items_expansion.json          "authoringName": "Sample Charm"
  -> scripts/generated_data/items/content_text.py   (EXPANSION_STARTER_CONTENT=1 only)
     -> build/generated/data/items_expansion_content_text.h    (typed, ItemId-keyed)
        -> src/expansion_starter_content.c : ExpansionStarterContentItemName(ItemId)
           -> src/bmitem.c : GetItemName()  (#if FE8_EXPANSION_STARTER_CONTENT)
```

| 特性 | 契約 |
|---|---|
| 作成入力 | 通常のサポート対象 JSON 作成サーフェス。`authoringName` は拡張レコード限定・印字可能 7-bit ASCII・前後空白不可・長さ有界としてスキーマ検証され、`nameTextId` と共存不可。 |
| 生成 | `python3 -m scripts.generated_data content-text`（環境／設定値であるため `FE8_ITEM_ID_CAP` と同じ FORCE + write-if-changed スタンプ慣用句で `generated_data.mk` へ配線）。`EXPANSION_STARTER_CONTENT=0` では**何も書かず**前回のコンテンツビルド成果物を削除する。 |
| 生成出力 | ビルドローカルのみ（`build/generated/data/`）。決してコミット・手編集しない。 |
| インクルードパス | `modern.mk` はコンテンツプロファイルでのみ `-I` に `build/generated/data` を追加するため、デフォルトビルドはヘッダ自体を見えずコンパイルフラグもオブジェクトも無変化。 |
| 本番読取 | すべてのアイテム名利用者（道具メニュー、交換、店、ステータス画面、ポップアップ、`[Item]` テキスト置換）が経由する単一関数 `GetItemName()` から呼ばれる狭く型付けされた公開アクセサ `char *ExpansionStarterContentItemName(ItemId)`。`NULL` は「コンテンツレコードではない」を意味し原作経路をそのまま実行。 |
| デフォルトビルド | アクセサは宣言・定義・呼出・リンクいずれもされず、`GetItemName()` は原作本文と完全に同一へ前処理される。オブジェクト単位では `tools/gba-playtest/tests/test_expansion_starter_content.py`（デフォルト `bmitem.o`/コンテンツオブジェクト内に `ExpansionStarterContent*` シンボルも作成バイト列もなし）、ROM 単位ではスターターゲートのコンテンツ無効成果物負例で実証。 |
| 上限 | 生成テーブルが `EXPANSION_CONTENT_TEXT_NAME_CAPACITY` を公開し、モジュール側で `EXPANSION_STARTER_CONTENT_NAME_BUFFER` に収まることを静的アサートするため、長すぎる作成テキストは画面上での途切れではなくビルドエラーになる。 |

**説明文が*行わない*こと（正直な境界）。** 原作のアイテム説明／ヘルプ UI は**専ら**メッセージ ID
（`GetItemDescId()` -> 共有メッセージ表）で参照されており、本フレームワークはメッセージを追加しません。
同梱サンプル1件のためだけに構成別メッセージ表を構築するのはフレームワーク価値に対し大きく危険なテキスト
パイプライン改修になるため、意図的に範囲外としています。結果として以下になります。

* アイテムの `descTextId`/`useDescTextId` は `0` のままでゲーム内ヘルプボックスに文字は出ず、**原作の
  説明文を流用して偽装することもありません**。
* 作成した説明文自体は本物のオリジナル作成入力であり、ドキュメント／レビュー向けに生成監査カタログ
  （`build/generated/data/items_expansion_content_text.json`）へ出力され、ゲーム内非表示である旨が
  明記されます。

生の文字列経路を通るのは**名前**のみです。メッセージ ID なしでレコードが供給できる本番テキスト経路が
それだけだからです。

### 同梱メカニクス

`include/expansion_starter_content.h` + `src/expansion_starter_content.c`。対象ユニットが同梱アイテムを
所持している間、"Content Sample Evade" が厳密に上限 `120` でクランプされた固定 `+5` の `battleAvoidRate`
を付与します。所持判定には本番アクセサ `GetUnitItemSlot()` を用い、アイテムはシンボル名と型付き `ItemId` で
扱います。

| 特性 | 契約 |
|---|---|
| 登録 | 公開 `ExpansionMechanicsRegister()` 経由のみ。レジストリ内部には一切触れない。 |
| 導入点 | 既存の単一 `ExpansionMechanicsInstallBuiltins()`。第2ルータも第2レジストリもなし。 |
| ステータス | コンテンツ非依存サンプルの `battleDefense` と意図的に**異なる** `battleAvoidRate` とすることで、1回の適用で両者を独立観測でき、既存サンプル単独の意味も完全に維持。 |
| 適用順安全性 | 対象自身の所持品と計算済みステータスのみを読み取り `context->opponent->battle*` を読まないため、どちらの適用順でも正当。 |
| 無効時 | 翻訳単位全体が data/bss/rodata **ゼロ** のスタブへコンパイルされる。常時リンクされる意味プローブはゼロのままで、シナリオアドレスは固定仮定せず各リンク済み ELF へ束縛。 |
| セーブ形式 | 無変更。アイテム ID は既存の 14-bit アイテム領域を通るため新セーブ項目もエポック更新もなし。 |

### ランタイム証跡

コンテンツ例は**既存**の issue #10 アイテム拡張ゲート（`expansion-modern-itemexpansion-check`）および
既存 ROM ビルドに相乗りします — 第2ハーネス・第2 ROM・追加 CI コマンドはいずれも不要です。
`run_item_expansion_checks.py` はすべての期待値を正規ソース（生成データスキーマ経由の
`src/data/items_expansion.json`、`ITYPE_*`/`IA_*`/`CHARACTER_*` ヘッダ、およびコンテンツモジュール自身の
補正定数）から読み込むため、ROM とデータの乖離はゲートで失敗します。

| 構成 | 実証内容 |
|---|---|
| debug (`--require-stages all`) | 作成レコードのエンドツーエンド挙動（`GetItemData`、`MakeNewItem`、イベント `GIVEITEM`、道具メニュー＋ステータス画面描画、MultiArena／通信、セーブおよび中断往復、すべて `0x03CE` を保持）、**本番 `GetItemName()` が返したオリジナル作成名**（ポインタではなく `authoringName` から再計算した長さおよび FNV-1a 32 ハッシュのスカラーのみ）、**さらに**コンテンツフラグ・型付きアイテム ID・公開 API 経由で登録された両メカニクス・所持者のみへの発動。 |
| release (`--require-stages boot`) | 実際にコンパイルされたアイテム上限とレコード数、`GetItemData()` が返す作成レコード全体、コンテンツフラグ、型付きアイテム ID、および導入後の公開レジストリ内容を実リリース ROM 上で検証。実マップ連鎖は意図的に主張しません（そのリリース制約は本作業以前からの既知制約であり `docs/id_space.md` の「Release-configuration limitation」参照。リリース ROM 上の確定メカニクス／QoL ランタイム証明はスターターランタイムシナリオが担います）。 |

実行内負例対照はアイテムを受け取らない2人目の**出撃中**ユニットです。同じ適用で回避 `+0` となる一方、
コンテンツ非依存サンプルの守備 `+1` は双方へ適用されます。

**コンテンツ無効**の負例対照には追加 ROM 不要です。`starter-hook-*` シナリオが既に両構成でビルドしている
スタータープロファイル ROM（`EXPANSION_MECHANICS_HOOKS/SAMPLE/DANGER_OVERLAY_MENU=1`、コンテンツ `0`、
原作アイテム上限）がそのまま担います。

* シナリオはその ROM で組込登録1件のみを示す `registerOkCount=1` をアサート（コンテンツプロファイルの
  `contentMechanicsCount=2`/`contentRegisterOk=2` と対比）し、レジストリ件数自体で両者を区別します。
* さらに `expansion-modern-starter-hook-check` が同一のビルド済み ELF/ROM 上で、コンテンツコールバックと
  コンテンツ名アクセサが**一切リンクされていないこと**、作成表示テキストが ROM イメージの**どこにも現れないこと**、
  および `gItemData` が引き続き原作上限テーブルであることをアサートします。

## プレイヤー向け危険範囲オーバーレイ

`EXPANSION_DANGER_OVERLAY_MENU=1` は原作に存在しつつ未使用だった `MapMenu_DangerZone_UnusedEffect` を、
プレイヤーが到達できる実用的なマップメニューコマンドへ昇格させます。

* **サーフェス**: 安定拡張メッセージ ID `danger_overlay.label` (144) と `danger_overlay.help` (145) による
  オリジナルかつ著作権クリアなローカライズ済み **Danger** ラベルおよびヘルプを持つゲート付き `gMapMenuItems`
  項目1件（`src/menu_def.c`）。項目は原作コマンドより前に挿入され、同じ1タイル余白と2タイル行間隔を用い、
  End を末尾表示コマンドのまま保ちます。無効ビルドのコンパイル済み `gMapMenuItems` オブジェクトは原作テーブルと
  バイト単位で同一（ROM レベルではなくテーブルレベルの主張として実オブジェクトに対しホストテストで検証）であり、
  有効テーブルは `MENU_ITEM_MAX` 内でちょうど1つの `MenuItemDef` を追加します。
* **ローカライズ／ヘルプ**: `en`、`ja`、`zh-Hans`、`fr`、`de`、`es`、`it` が有界ラベルと完全な2行ヘルプを
  提供します。拡張ヘルプは無関係な原作メッセージスクラッチバッファではなく永続拡張カタログ経由で解決され、
  その厳密な解決文字列からサイズ算出されます。
* **利用可否／効果契約**: マップメニューが開いているときは常に表示・選択可能です。選択するとメニューを閉じて
  危険範囲表示へ入り、既存経路を無変更で再利用します（`PlayerPhase` ラベル `0xC` ->
  `PlayerPhase_DisplayDangerZone` -> `GenerateDangerZoneRange` -> `DisplayMoveRangeGraphics`）。
  範囲計算の再実装も第2ルータ導入も行いません。
* **キャンセル／復帰**: 原作キャンセル経路は無変更のため、`B` または通常キャンセルでカーソルと操作性を保ったまま
  マップへ復帰し、何度開閉しても安全です。
* **永続化なし**: このサーフェスはコンパイル時ビルドフラグのみであり、オプションビットもセーブ領域も永続化しません。

正規の表示回帰ケースは
[`TC-MAP-MENU-168`](../test-cases/optional-gameplay.md#tc-map-menu-168-optional-map-menu-presentation-and-help-regression)、
オーバーレイライフサイクルは引き続き
[`TC-GAMEPLAY-003`](../test-cases/optional-gameplay.md#tc-gameplay-003-danger-menu-toggles-and-safely-returns-to-the-map)
です。

### QoL セマンティックプローブ

`include/expansion_danger_overlay.h` はポインタを一切含まず意味カウンタのみ（メニュー選択回数、危険範囲表示回数、
直近の非ゼロ危険範囲タイル数、範囲グラフィック有効フラグ、キャンセル／復帰回数）を記録するゼロ初期化 EWRAM 構造体
`gExpansionDangerOverlayProbe` を宣言します。これはすべての**モダン**ビルドで常時リンクされます
（`modern.mk` が全モダン翻訳単位に与える `FE8_EXPANSION_MODERN_BUILD` または機能フラグが有効な場合に定義）ため、
モダンデフォルト／プロファイル ROM 間で `src/playerphase.o` を同一アドレスに保ちます。レガシーデフォルトビルド
（モダン `-D` フラグなし、機能オフ）ではどこにも定義されないため、`src/playerphase.o` が `ewram_data` セクションを
出力せず、`src/playerphase.o` を列挙しない `ldscript.txt` のオブジェクト別 `ewram_data` 規則で孤立セクションに
なることもありません。全書込は `FE8_EXPANSION_DANGER_OVERLAY_MENU` で保護されるため、デフォルト無効の*モダン*
ビルドは負例対照シナリオ向けに全ゼロのプローブシンボルをリンクしつつ原作の `playerphase`/`bmmenu` **挙動**を
維持します。デフォルト無効ランタイム負例はまさにそれを実証し、同じクリーン経路で全プローブ項目 0 のまま同じ
操作可能マップへ到達します。

## ランタイム証跡

issue #13 の gba-playtest ハーネスを再利用（新規フレームワークなし）し、コミット済みプローブはすべて
セマンティックスカラーのみです — ポインタもフレームバッファ／タイミングオラクルも使いません（ポインタオラクル監査は
0件を報告）。

### クリーン起動ルート

Sprint 1 のシナリオは、セーブ／ステートセーブフィクスチャもデバッグ Fast Boot もデバッグツールもテスト専用入口も
使わず、**通常のクリーン起動から実際の序章戦闘マップへ到達**します。実績あるタイトル／セーブメニューの
`A`/`START` 入力、`New Game`、`DOWN` 1回で **Normal** 難易度を選択、最初の空きスロット、続いてエンジン自身の
イベントスキップ経路（`EventEngine_CanStartSkip`/`EventEngine_StartSkip`、`src/event.c`）上で `START` を
11回押して導入ナレーション・世界地図解説・序章開始イベントを通過します。これによりフレーム約 3.4k で
15x10 序章マップの1ターン目自軍フェーズへ有界かつ決定論的に到達します（各シナリオは2回検証）。

Normal 難易度は仮定ではなく実証されます。`SaveMenuWriteNewGame()` は Easy/Normal/Difficult を
`(isTutorial, isDifficult)` = `(0,0)`/`(1,0)`/`(1,1)` へ対応付け、`InitPlayConfig()` が `isTutorial` を
`PlaySt.config.controller` へ格納します。シナリオは `gPlaySt+0x42 == 0x20`（controller 立）**かつ**
`chapterStateBits` の `PLAY_FLAG_HARD` (`0x40`) クリアをアサートすることで Normal を一意に特定します。

### マトリクス

| シナリオ | 構成 | ROM | 実証内容 |
| --- | --- | --- | --- |
| `starter-danger-overlay-modern-{debug,release}` | 両方 | プロファイル | オーバーレイライフサイクル |
| `starter-danger-overlay-negative-modern-{debug,release}` | 両方 | デフォルト | プローブ全ゼロ |
| `starter-hook-clean-modern-release` | release | プロファイル | 実戦でのフック動作 |
| `starter-hook-clean-negative-modern-release` | release | デフォルト | カウンタ全ゼロ |
| `starter-hook-modern-debug` (+ negative) | debug | プロファイル／デフォルト | 第4章起動ルート |

QoL 正例は2回の独立選択にわたる `menuSelectCount`/`dangerDisplayCount` の `0 -> 1 -> 2`、両表示で
非ゼロ `gBmMapRange` タイル数 `lastRangeTileCount` が**厳密に 39**、`B` キャンセルごとの
`rangeGraphicsActive` の `1 -> 0` 切替、`cancelReturnCount` の `0 -> 1 -> 2`、および前後のカーソル移動
（マップ操作性維持かつ敵 HP 23/23 のまま）を実証します。debug と release の正例は**同一**セマンティクスを
アサートします。

release フック正例も同じクリーンルートを通ります。序章開始イベントに実際の脚本戦闘があるため
`ComputeBattleUnitStats()` が本物として動作します。ゼト（`gUnitArrayBlue[0]`）はエンジン解決ダメージで
30/30 -> 13/30 となり、`registerOkCount=1`、`registerErrCount=0`、`applyCount=2`、`lastAppliedCount=1`、
`lastDefenseDelta=+1`、`sampleTriggerCount=2`、`lastResult=0` を記録します。負例はデフォルト ROM 上で
同一入力列を再生し、全カウンタが 0 のまま戦闘結果が同じく 30/30 -> 13/30 になることで、シーム除外時に
原作戦闘計算が無傷であることを実証します。

これらすべては単一入口 `expansion-modern-starter-runtime-check`（`expansion-modern-linker-check` へ
配線済み）から実行され、`(config, abi)` ごとにスターター基盤プロファイル ROM を1度ビルドして全正例シナリオで
再利用します。スキーマ／契約テストは `tools/gba-playtest/tests/test_starter_clean_route_scenarios.py` と
`test_starter_features_scenarios.py`、採取カウンタと要件別マトリクス全体は
`reports/issue6_foundation_evidence.md` にあります。

コミット済みスターターシナリオおよびフィンガープリント内のメカニクス／危険範囲プローブ束縛はシンボル参照
（`gExpansionMechanicsProbe+0xNN` / `gExpansionDangerOverlayProbe+0xNN`）です。これらは
`tools/gba-playtest/check_starter_probe_addresses.py` と `gba_playtest.py` によって現行 debug/release
プロファイル ELF から解決され、対応 Make ゲートは libmGBA のメモリ読取前に設定済み `MODERN_NM` を渡します。
再リンクで実行アドレスが変わっても、シナリオ／フィンガープリント束縛の書換やセマンティック値・ROM アイデンティティ
ハッシュの再生成は行いません。

### 構築過程で見つかったリリース限定ロック不具合

このルート構築中に機能非依存の本物のバグが判明しました。8つのワールドマップ補助関数が NULL チェック前に
`Proc_FindNext()` の戻り値を参照外ししていたため、`arm-none-eabi-gcc -O2` がループ終了条件を削除し
`GmapRmBorder1Exists()` が 1 しか返せなくなっていました。その結果 `EventBA_WmRemoveHighlightNationPart2()` が
永久 yield し、デフォルトの全フラグオフ ROM を含むモダン *release* ROM の**あらゆる**クリーン起動 New Game が
ワールドマップで完全フリーズしていました。これは `src/worldmap_rm.c`/`src/worldmap_automu.c` で修正され、
`tools/gba-playtest/tests/test_worldmap_proc_iter_null_guard.py` で回帰固定されています。

## リソース予算

モダン負例対照計装が確保する EWRAM は厳密に 48 バイトです（`gExpansionDangerOverlayProbe` 20バイト +
`gExpansionMechanicsProbe` 28バイト、無効時は全ゼロ、スカラーカウンタのみ）。スターターコンテンツは
拡張上限プロファイルでのみ `ItemData` レコード1件を追加し、その名前表はビルドローカルかつ
`EXPANSION_CONTENT_TEXT_NAME_CAPACITY` で静的に有界化されます。コンテンツ無効成果物検査がコールバック・
アクセサ・作成テキスト・拡張テーブルの不在を証明します。debug および release のリンカ余白は、ここに書いて
陳腐化する数値ではなくライブの `expansion-modern-linker-check` 予算レポートが所有します。

## 安全性に関する注記

* 共通 C コードは GNU89/C89 準拠（agbcc + モダン GCC）、新規 `//` コメント禁止。
* 任意メモリ／永続メモリなし: 新規 RAM は常時ゼロの2つの EWRAM プローブ構造体（ポインタなし、意味カウンタのみ）のみ。
* 両プローブは診断用であり、機能無効時は全ゼロを維持する。

## 非目標（本スプリント）

* **コンテンツ例はちょうど1件であり、あくまで例示。** Sprint 2 が出荷するのは同梱アイテム1件とそのメカニクス1件のみ。
  新規章・ユニット・クラス・脚本イベント・追加アイテムは含まず、コンテンツ網羅として読んではならない。サンプルメカニクスは
  構造上コンテンツ非依存のまま、コンテンツメカニクスのみがアイテムを認識する。
* 成長 UI・輸送隊機能・デバッグエディタ・永続オプション・追加 QoL サーフェス・大規模書換はなし。
* 生数値コンテンツ ID、生成 C の手編集、第2ルータ／レジストリ／ハーネス、範囲計算書換、新セーブ項目、および
  本コンテンツ例に起因するセーブエポック更新はなし（`EXPANSION_SAVE_COMPAT_EPOCH` は現行既定 `2` のままで、
  `docs/migration_registry.md` で独立管理されている `1` -> `2` 更新は issue #18 sprint 2 の別要因）。
* 新規グラフィックアセットなし、原作メッセージ／名称／アイコン意匠の作成コンテンツへの流用もなし。

Sprint 1 の基盤証跡は引き続き `reports/issue6_foundation_evidence.md` に、Sprint 2 コンテンツクローズ対応は
`reports/issue6_closure.md` に記録されています。
