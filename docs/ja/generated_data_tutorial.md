# 生成データ作成チュートリアル (Issue #5)

🌐 [English](../generated_data_tutorial.md) | **日本語** | [简体中文](../zh-Hans/generated_data_tutorial.md)

これは決定論的な生成データプラットフォームの**コントリビューター向け実践ガイド**です。
生成済み C ファイルを手編集することなく、サポート対象の全入力種別を追加・変更する方法を
実行可能コマンドと実ソースパス付きで解説します。完全な設計／リファレンス（各フィールドの意味、
全検証ルール、リンク機構）は `docs/generated_data.md`、全テーブルとそのレコード数を一覧できる
台帳は `reports/generated_data_manifest.md` を参照してください。

すべて Python 標準ライブラリのみで動作します。テーブル別ディスパッチはなく、同じ3つのサブコマンドが
すべてのテーブルを駆動します。

## 基本ループ（全テーブル共通）

```sh
# 1. Edit the JSON source under src/data/ (see each section below).
# 2. Validate: reports every diagnostic with file:line:column, not just the first.
python3 -m scripts.generated_data validate --table <table>

# 3. Regenerate C89 output (build/generated/data/) + the committed inventory.
python3 -m scripts.generated_data generate --table <table>

# 4. Drift gate (CI-safe: writes nothing committed, non-zero exit on drift).
python3 -m scripts.generated_data check --table <table>
```

プラットフォーム全体（全テーブル一括）に対応する Make ターゲットは次のとおりです。

```sh
make generated-data-validate     # validate every registered table
make generated-data-generate     # regenerate every table's C + inventory + manifest
make generated-data-check        # CI drift gate: per-table + aggregate manifest
make generated-data-test         # the Python unittest suite
make generated-data-manifest     # (re)write reports/generated_data_manifest.md
```

`--table <name>` は登録済みの任意テーブルを受け付けます。全テーブル一覧（および各テーブルの
現行レコード数／容量／依存順序）は `reports/generated_data_manifest.md`、またはコンパイル時に
生成される `build/generated/data/generated_data_manifest.h`
（`GENERATED_DATA_<TABLE>_RECORD_COUNT`、`GENERATED_DATA_TABLE_COUNT`）で確認できます。

診断メッセージはそのまま修正に使える形式です。重複・不正・範囲外・参照切れは
`src/data/<file>.json:LINE:COL: <message> (at
<breadcrumb>)` の形式で報告され、1回の実行で見つかった*すべての*問題を列挙するため、
1件ずつではなくまとめて修正できます。

---

## グローバルテーブル

### **キャラクター**を追加・変更する (`--table characters`)

ソース: `src/data/characters.json`（`CHARACTER_*` ごとに1レコード並ぶ `characters` 配列）。
例としてエイリークの幸運成長率を引き上げるには、対象フィールドを直接変更します。

```json
{
  "character": "CHARACTER_EIRIKA",
  "defaultClass": "CLASS_EIRIKA_LORD",
  "growth": { "hp": 70, "pow": 40, "skl": 60, "spd": 60, "def": 30, "res": 30, "lck": 65 },
  "supportData": "SupportData_Eirika"
}
```

`characters` は固定 **256 スロット** 配列（`gCharacterData[]`）です。マニフェストは使用量を
`256/256` と報告し、ソースが 256 レコードを超えた場合 `manifest` コマンドが失敗します
（レコード予算診断）。テーブル間検証により `defaultClass` は `classes`、`supportData` は
`supports` に対して検査されるため、参照切れの変更は `file:line:column` 付きで拒否されます。

```sh
python3 -m scripts.generated_data validate --table characters
python3 -m scripts.generated_data generate --table characters   # -> build/generated/data/data_characters.c
```

### **クラス**を追加・変更する (`--table classes`)

ソース: `src/data/classes.json`（`CLASS_*` ごとに1レコード並ぶ `classes` 配列）。
各レコードは `base`/`max`/`growth`/`promotionGain` 能力ブロックに加え、`terrainstats` および
`movecost` テーブルに対して相互検証される地形参照フィールドを持ちます。同じ validate/generate/check
ループで処理します（出力: `data_classes.c`）。

### **アイテム**を追加・変更する (`--table items`)

ソース: `src/data/items.json`（`ITEM_*` ごとに1レコード並ぶ `items` 配列）。
例として鉄の剣の威力を上げる場合:

```json
{
  "item": "ITEM_SWORD_IRON",
  "weaponType": "ITYPE_SWORD",
  "attributes": ["IA_WEAPON"],
  "might": 6,
  "range": { "min": 1, "max": 1 }
}
```

`nameTextId`/`descTextId`/`useDescTextId` は現行の `MSG_COUNT` 上限に対して範囲検査され、
`attributes`/`requiredWexp`/`weaponType` はシンボル解決されます。出力: `data_items.c`。

テキスト ID は `include/constants/msg.h` に対して解決される `MSG_*` シンボル名でも記述できます。

```json
{ "item": "ITEM_SWORD_STEEL", "nameTextId": "MSG_SAVE_COMPAT_BACK" }
```

（現行ヘッダで定義されている任意の `MSG_*` 定数が使えます。上記は記法例にすぎません。）
未知シンボルは後続テキスト番号へ誤ってずれるのではなく、データビルド時に明確な診断で失敗します。
バニラ 206 レコードは従来どおり数値形式を保ち、バイト単位でラウンドトリップします。

**フレームワーク作成（拡張）レコードはメッセージを一切追加してはなりません。**
`texts/texts.txt` は共有の単一ハフマン圧縮 blob へコンパイルされるため、メッセージを末尾追加すると
デフォルトビルドを含む全ビルドのテキストが再エンコードされてしまいます。こうしたレコードではテキスト ID を
未設定のままにし、代わりに設定ゲート付きコンテンツテキスト経路で表示テキストを記述してください —
同梱の具体例は `docs/starter_features.md` を参照してください。

マージ済みの型付き例では、`include/constants/items_expansion.h` にシンボル ID を追加し、
`src/data/items_expansion.json` で `ITEM_EXPANSION_CE` を記述して `authoringName`/
`authoringDescription`/`authoringUseDescription` を指定します。`EXPANSION_STARTER_CONTENT=1`
のとき `python3 -m scripts.generated_data
content-text` がビルドローカルの型付き名前テーブルと監査カタログを生成し、フラグがオフのときは
古い出力を削除して何も書き出しません。このプロファイルはメカニクスフックと `0xCE` 以上の
アクティブアイテム上限も要求します。正確なマトリクスとゲーム内説明文の境界は
[`starter_features.md`](starter_features.md) を参照してください。

### 拡張ローカライズ UI 文字列を作成する

拡張フレームワーク UI テキストはアイテムの `MSG_*` ID から独立しています。追記専用の
メッセージレコードを `texts/expansion/registry.json` に、対応する英語テキストを
`texts/expansion/catalog.en.json` に追加した上で次を実行します。

```sh
make localization-validate
make localization-generate
make localization-test
```

`qps-ploc` は英語から自動派生するため手編集しません。予約ロケールスロットには現在翻訳内容がなく、
将来の実ロケールを有効化するには完全なカタログと同等のホスト／ランタイム検証マトリクスが必要です。
詳細は [`localization.md`](localization.md) を参照してください。

### **支援**を追加・変更する (`--table supports`)

ソース: `src/data/supports.json`。1レコードが1人の所有者と並列配列
`characters[]`/`supportExpBase[]`/`supportExpGrowth[]`（すべて同一長、`<= UNIT_SUPPORT_MAX_COUNT`、
`supportCount` と一致必須）を表します。エイリークに支援相手を追加する例:

```json
{
  "owner": "CHARACTER_EIRIKA",
  "symbol": "SupportData_Eirika",
  "characters": ["CHARACTER_EPHRAIM", "CHARACTER_SETH"],
  "supportExpBase": [30, 25],
  "supportExpGrowth": [4, 3],
  "supportCount": 2
}
```

支援は**双方向（対称）**です。エイリークがエフラムを特定の `(base, growth)` で記載した場合、
エフラム側のレコードでも同じ値組でエイリークを記載する必要があります — 両方向を同時に編集してください。
配列長の不一致、容量超過の `supportCount`、重複所有者、片方向／非対称支援、未知の `CHARACTER_*` は
いずれも `file:line:column` 付きで報告されます。出力: `data_supports.c`。

---

## 第2章バーティカルスライス

### **ユニットグループ**を追加・変更する (`--table units`)

ソース: `src/data/ch2_units.json`（`groups` 配列。各 `symbol` が `charIndex`/`classIndex`/
`allegiance`/座標/`items[]`/`redas[]` 増援レコードを持つ配置ユニット一覧 `UnitDef_*`）。
すべての `charIndex`/`classIndex`/`items` はシンボル解決され、アイテム一覧と `redas` は
容量検査されます。出力: `data_ch2_units.c`。

### **ショップ**を追加・変更する (`--table shops`)

ソース: `src/data/ch2_shops.json`（`shops` 配列。各 `symbol` が `items[]` を持つ `ShopList_*`）。
品目を追加する例:

```json
{
  "symbol": "ShopList_Event_Ch2Armory",
  "items": ["ITEM_SWORD_SLIM", "ITEM_SWORD_IRON", "ITEM_LANCE_IRON"]
}
```

出力: `data_ch2_shops.c`。

### **トラップ**を追加・変更する (`--table traps`)

ソース: `src/data/ch2_traps.json`（`traps` 配列。各 `symbol` が `TRAP_MAX_COUNT` に対して
容量検査される `entries[]` を持つ `TrapData_*`）。出力: `data_ch2_traps.c`。

### **イベントシンボル**を追加・変更する (`--table eventscripts`)

ソース: `src/data/ch2_eventscripts.json`（`scripts` 配列）。これはメタデータ専用テーブル
（生成 C なし）で、手書きの `EventScr_*`/`EventListScr_*` シンボル、所有カテゴリ `owner`
（`turn_based`、`character_based`、`location_based`、`misc_based`、`tutorial` 等）、`kind`、
および宣言ヘッダを登録します。ここへ登録することで `eventlists` からそのシンボルを参照できます。

### **イベントリスト**を追加・変更する (`--table eventlists`)

ソース: `src/data/ch2_eventlists.json`（`lists` 配列 + 30 エントリの `tutorial` 配列 + `Ch2Events`
マニフェスト）。各エントリは `{ "macro": ..., "args": [...] }` 形式のイベントマクロ呼出です。
シンボル名を指す文字列引数（例: `"EventScr_Ch2_Turn1Player"`）は `eventscripts` テーブルで
解決され、未知シンボル・範囲外チュートリアル配列・必須マニフェスト欠落はすべて位置付きで報告されます。
出力: `data_ch2_eventlists.c`。

`eventlists` は `dependency_tables()`（`units`、`shops`、`traps`、`eventscripts`）を宣言しており、
`validate` が相互参照解決のため自動的にそれらを読み込みます。ローカル反復時に依存ソースを上書きするには
`--dep-source NAME=PATH` を使用してください。

#### 型付きイベントスクリプトヘルパー

任意の `helperScripts` 配列により、新しいイベントルータやバイトコード言語を導入せずに有界かつ型付きの
操作を記述できます。各エントリは `symbol` と `entries` を持ち、各要素は
`{"helper": FAMILY, "operation": NAME, "args": [...]}` オブジェクトです。ジェネレータはこれを
既存の `EAstdlib.h`/`eventscript.h` マクロ1つへ変換し、末尾に `ENDA` を付与します。任意の `owner`
（`turn_based`、`character_based`、`location_based`、`misc_based`、または `tutorial`）を指定すると、
別個の eventscript 宣言なしで既存リスト／チュートリアルから生成スクリプトを参照できます。
また既存イベントリスト配列のエントリとしてもヘルパーを受け付け、`TURN`、`AFEV`、`AREA`、`Armory`、
`Vendor`、`SecretShop` へ変換されます。

サポートされるスクリプト系統は以下のとおりです。

* `flag.set` / `flag.clear` -> `ENUT` / `ENUF`;
* `unit.spawn_ally`, `unit.spawn_npc`, `unit.spawn_enemy` -> 対応する `SPAWN_*` マクロ、
  `unit.load1`..`unit.load4` -> `LOAD1`..`LOAD4`;
* `bgm.start`, `bgm.fade_in`, `bgm.override`, `bgm.restore` -> `MUSC`, `EvtBgmFadeIn`, `MUSS`, `MURE`;
* `recovery.set_hp` -> `SET_HP`（既存のイベントスロット1 HP 契約）;
* `escape.warp_out` -> `WARP_OUT`;
* `strategy.activate` / `strategy.deactivate` -> 型付き戦略／フラグスロットと対応する安全境界 `ASMC` ブリッジ。

リストヘルパーは `shop.armory`/`shop.vendor`/`shop.secret_shop`、`turn.event`、`flag.event`、
`escape.area` です。各 ID は現行のキャラクター・曲・イベントフラグ・勢力・イベントスクリプト・ショップ・
ユニットテーブルに対して解決され、座標とコマンド幅も範囲検査されます。未知の系統・操作・参照・引数数・型・
範囲はソースの `file:line:column` と JSON ブレッドクラムで報告されます。デフォルトの第2章ソースには
`helperScripts` がないため、その生成 C は変化しません。

### 章全体を統合する：**チャプターバンドル** (`--table chapterbundle`)

ソース: `src/data/ch2_bundle.json`。これは整合性検証レイヤで、章（`CHAPTER_L_2`、
`chapterSettingsIndex` 等）、`Ch2Events` マニフェスト、およびその章が使う全
`units`/`shops`/`traps`/`eventscripts` シンボルを列挙し、スライス全体が1つのバンドルとして
内部整合していること（全参照シンボルの存在と到達可能性、支援所有者の対称性、参照キャラ／クラス／
アイテム ID の存在）を横断検査します。メタデータ専用（生成 C なし）であり、バンドル全体のドリフトゲート
`make generated-data-ch2-check` を担います。

### 型付き**章目標と AI グループ**を追加する (`--table chapterobjectives`)

ソース: `src/data/chapter_objectives.json`。このモダン専用生成テーブルはデフォルト空であり、
既存章には目標／グループレコードが存在せず従来挙動を維持します。将来の章では安定シンボル、
大文字マシン ID、有界な `aiGroups`、有界な `objectives` を持つ1バンドルを追加します。

```json
{
  "chapter": "CHAPTER_L_2",
  "symbol": "ChapterObjectives_ProjectChapter2",
  "aiGroups": [{
    "id": "AI_GROUP_PROJECT_ESCORT",
    "members": [{
      "character": "CHARACTER_EIRIKA",
      "unitGroup": "UnitDef_Event_Ch2Ally"
    }]
  }],
  "objectives": [{
    "id": "OBJECTIVE_PROJECT_REACH",
    "kind": "reach_area",
    "group": "AI_GROUP_PROJECT_ESCORT",
    "area": { "xMin": 4, "yMin": 2, "xMax": 6, "yMax": 4 }
  }],
  "dependencies": {
    "characters": ["CHARACTER_EIRIKA"],
    "eventFlags": [],
    "unitGroups": ["UnitDef_Event_Ch2Ally"]
  }
}
```

初期サポート種別は `protect`（キャラクターと別目標の組合せ）、`reach_area`、`defeat_group`、
`event_flag`、`hold_until_turn` のみです。各章は最大8目標、8 AI グループ、グループあたり16メンバーに
制限されます。グループメンバーは `CHARACTER_*` と `UnitDef_*` シンボルの双方を指定し、目標スキーマは
所有チャプターバンドルの `tables.units.symbols` を通じてそのシンボルを解決するため、参照切れ・不一致・
章横断参照はメンバーのソース位置と JSON ブレッドクラムで失敗します。必須の `dependencies` 一覧は
厳密宣言であり、欠落・重複・陳腐化・空・容量超過・矛盾・循環・不正範囲・未知参照はいずれもソース位置と
JSON ブレッドクラムで失敗します。

### 型付き**オートプレイ戦略プロファイルと割当**を追加する (`--table autoplaystrategies`)

ソース: `src/data/autoplay_strategies.json`。このモダン専用テーブルはデフォルト空のため、
既存の `Unit.ai[]` 値が引き続き従来の低レベル AI を駆動します。1つのレジストリと章ごと1つの割当バンドルを
所有し、キャンペーンルータ・プレイヤー選択 UI・セーブ領域・作品固有ポリシーは追加しません。章目標と同様に
`--source` は単一ファイルまたはディレクトリを選択でき、ディレクトリ指定ではソート済みの `*_strategies.json`
メンバーを合成し、全メンバーが依存無効化・所有検証・チャプターバンドル棚卸しダイジェストに参加します。

各戦略は大文字の安定 ID、`bool Callback(const struct ExpansionAutoplayStrategyContext*)` を実装する
C コールバック1つ、明示的な `objectiveKinds`、および明示的な `actionKinds` を持ちます。組込リファレンス
ID は `AUTOPLAY_STRATEGY_AGGRESSIVE` と `AUTOPLAY_STRATEGY_OBJECTIVE_FIRST` です。リファレンス
プロファイルは `EXPANSION_AUTOPLAY_STRATEGIES=1` のときのみ呼び出し可能で、下流プロファイルは
ディスパッチャを編集せず3つ目のコールバックと JSON レコードを追加できます。ジェネレータは重複／未知 ID、
不正コールバックシンボル／能力、容量超過、未知の目標グループ／キャラ／イベントフラグ、および古い
チャプターバンドル参照を拒否します。

割当は決定論的な `unit > group > chapter > Unit.ai[]` の優先順位を持ちます。任意の `activationFlag` は
既存の `EVFLAG_*` であり、作成するイベントスクリプトは生の `flag.set` / `flag.clear` ではなく
`{"helper": "strategy", "operation": "activate", "args": [STRATEGY_ID, EVFLAG]}` または対応する
`deactivate` 操作経由でのみ変更する必要があります。ペア検証はイベントリストマニフェストを所有する
チャプターバンドル単位でスコープされるため、別章の割当は型付き操作を認可せず通常フラグヘルパーに対する
フラグ予約も行いません。イベントリスト検証は `data_autoplay_strategies.c` と同じリファレンスプロファイル
選択も受け取り、リファレンス無効時はそれらの型付きヘルパーが拒否されフラグ予約も行われず、選択された下流
カスタム記述子／割当のみ利用可能です。ファイル／ディレクトリ入力は同一の選択および依存鮮度契約を使います。
イベントリスト所有者は `autoplayStrategies` を通じてその正確なファイル／ディレクトリメンバー集合と選択済み
チャプターバンドルシンボルを宣言する必要があり、正規または陳腐化した所有者とカスタムソースを組み合わせた場合は
生成前に拒否されます。同一章内で戦略が割り当てられた2つのグループはキャラクターまたは所有 `UnitDef_*` グループを
共有できません。JSON 順序や同一戦略 ID、ユニット単位上書きの有無に関わらず、検証は重複アイデンティティと双方の
安定割当パスを報告します。戦略割当を持たない目標専用グループ同士の重複は引き続き有効です。レジストリ容量、
能力検査、割当重複、生成、およびビルドローカル ACTIVE マニフェストはすべて同一の選択済みレコードビューを
使用します。リファレンス無効時は正規2記述子が有効件数ゼロとして数えられ、有効時は2件として数えられ、
選択済み下流カスタム記述子はどちらのプロファイルでも計上されます。
`ExpansionAutoplayStrategies_ActivateAssignment()` と
`ExpansionAutoplayStrategies_DeactivateAssignment()` は宣言済みペアのみ受理し、安全境界でのみ
既存フラグをセット／クリアします。青軍コンピュータフェーズ実行中の直接 C 呼出は
`EXPANSION_AUTOPLAY_STRATEGY_ERR_PHASE_ACTIVE` を返し、要求を**キューイングしません**。その検証済み結果を
1件の保留ペア＋操作へ変換するのは生成済み `EventActivate` / `EventDeactivate` ラッパーのみです。
最新の異なる有効イベント要求が保留操作を上書きし、重複は統合され、コンピュータフェーズ完了時にちょうど1回
適用されます。8バイトの一時状態はマップ／章ライフサイクル初期化（中断再開を含む）でクリアされ、決して
シリアライズされません。選択戦略と目標の能力不一致は暗黙フォールバックせず AI 行動前に停止します。

### C コードからの直接割当変更

直接呼出側はすべての戻り値を処理し、自身の後続安全境界で再試行する必要があります。`ERR_PHASE_ACTIVE` は
遅延成功ではなく拒否です。

```c
enum ExpansionAutoplayStrategyResult RequestProjectStrategy(void)
{
    enum ExpansionAutoplayStrategyResult result;

    result = ExpansionAutoplayStrategies_ActivateAssignment(
        EXPANSION_AUTOPLAY_STRATEGY_OBJECTIVE_FIRST_ID,
        EVFLAG_HIDE_BLINKING_ICON
    );
    if (result == EXPANSION_AUTOPLAY_STRATEGY_ERR_PHASE_ACTIVE)
        return result; /* Nothing was queued; the caller may retry later. */

    return result;
}
```

`activationFlag` と `deactivationFlag` は既存の `EVFLAG_*` 状態を使用します。戦略割当フラグは
宣言済みペアを検証して青軍フェーズ中の変更を遅延する `strategy.activate` / `strategy.deactivate` のみを
使用し、非戦略の目標フラグは既存の `helperScripts` `flag.set` / `flag.clear` 操作または従来イベント
スクリプトを使用します。目標機能は新たなイベント言語、章マニフェスト、ルータ、隠しランタイム有効ビットを
導入しません。`protect` は異なる既存の `failureFlag` と `completionFlag` 値を要求します。保護対象
メンバーの死亡・不在・救出状態をラッチするのは完了目標が未確定の間のみであり、初回完了成功で
`completionFlag` がラッチされるため、動的完了条件が後から後退しても成功は終端状態を保ちます。
`hold_until_turn` は独自の `failureFlag` を要求し、そのラッチなしで期限ターンに到達すると以後の離脱後も含め
終端成功となります。どちらも新規セーブデータなしで中断／再開を通じて再構築されます。状態変化を伴う評価は
エンジンの開始イベント完了後にのみ始まるため、開始イベント時のユニットロードが準備時失敗ラッチを作ることは
ありません。接続された protect 完了連鎖全体では、すべての `deactivationFlag` が参照される全 `eventFlag`・
`failureFlag`・`completionFlag` と異なる必要があり、さもなければ終端完了または失敗ラッチが観測される前に
非アクティブへ戻る恐れがあります。また各章内のすべての `protect` 完了ラッチはすべての `protect` または
`hold_until_turn` 失敗ラッチとも異ならなければならず、ある目標が別目標の終端失敗を成功へ変えることを防ぎます。
例えば継続防衛では `group`、`area`、`untilTurn` と併せて `"failureFlag": "EVFLAG_PROJECT_ESCORT_FAILED"`
を指定し、プロジェクト定義済みの既存 `EVFLAG_*` 値を用い、同目標の activation／deactivation／event フラグと
共有できません。作成された全 `src/data/*_bundle.json` は章アイデンティティで読み込まれ索引化されます。
その `chapterObjectives` 宣言が当該章シンボルの所有宣言となり、一致する所有者がちょうど1つ存在し、その
`tables.units.symbols` のみが目標で利用できるユニットグループ集合となります。各バンドルの `units`、
`eventlists`、関連テーブル依存は他章の既定テーブルではなく当該バンドル自身の `TableRef.source` パスから
読み込まれます。ジェネレータが読み込む正規目標ソースパスは `chapterObjectives.source` と厳密一致する必要があり、
無関係ファイルの同名レコードは拒否されます。ディレクトリ入力は各レコードのソースアイデンティティを保ったまま
`*_objectives.json` と `*_bundle.json` をソート順で読み込みます。章に独自レコードがない場合は宣言を空のままにします。

モダン目標フックは、その同じ正規目標ローダが1件以上のレコードを見つけた場合のみ有効化されます。そのため
空でない単一ファイルと空でないソート済みディレクトリはまったく同じマップ／フェーズテレメトリフックをコンパイルし、
空レコード集合ではそれらを省略します。不正形式または読取不能なソースは無効経路へ静かに倒れず、ローダ診断で
Make を停止させます。

`reach_area` と `hold_until_turn` の矩形は所有章の実際のマップ寸法に収まらなければなりません。検証は
`gChapterDataAssetTable` 経由で章の `mainLayerId` を解決し、マップの TMX またはレイアウトメタデータを
読み取ります。末尾の有効タイル座標は受理され、一部または全体がマップ外の矩形は違反座標の JSON ブレッドクラムで
拒否されます。ビルドはこれら目標／バンドルソース、バンドル別テーブルソース、章設定、アセット表、マップ
マニフェスト、TMX／レイアウトメタデータを決定論的に自動発見するため、検証入力のいずれかを変更すれば古い出力を
再利用せず必ず再生成が走ります。

```sh
python3 -m scripts.generated_data validate --table chapterobjectives
python3 -m scripts.generated_data generate --table chapterobjectives
python3 -m scripts.generated_data check --table chapterobjectives
make generated-data-ch2-check
```

生成 C はモダンフレームワークのみがリンクします。作成章ごとに12バイトのバンドルレコード、AI グループごとに
12バイト＋メンバー1人あたり1バイト、目標ごとに28バイトを出力し、デフォルトの空テーブルには12バイトの番兵のみが
含まれます。ランタイム状態は16バイトの EWRAM テレメトリレコード1つのみで、セーブデータにはなりません。
テレメトリ更新は 1 KiB スタックユニット索引を用いて 255 ユニットスロットを1回走査し、メンバー別キャラ走査を
置き換えつつ 4 KiB スタック上限内に収まります。ID はソース所有の大文字マシン ID であり、検証済み FNV-1a 値は
テレメトリ専用でローカライズ不要です。

---

## カスタム C シンボル／コールバック（エスケープハッチ）

ジェネレータが生成する値ではなく既存の手書き C（コールバックポインタや共通定数／テーブル）を参照する必要が
あるフィールドは、特定ヘッダへ束縛された `CSymbolRefField` としてスキーマ宣言されます。バリデータは不正識別子
およびそのヘッダで*宣言*されていないシンボルをすべて拒否（構造上ホワイトリスト化）し、ジェネレータは引用符なしの
生 C トークンとして出力して実参照としてコンパイルさせます。これにより生成出力を一切手編集せずに生成データから
手書きコードを参照できます。エンドツーエンドの契約は `scripts/generated_data/escape_hatch.py` およびその
テストを参照してください。

---

## 「完了」の基準

```sh
make generated-data-check   # per-table drift + aggregate manifest/budget gate, all OK
make generated-data-test    # full unittest suite green
```

CI はすべてのプッシュで `make generated-data-check` を実行する（`.github/workflows/build.yml`）ため、
古い棚卸し、参照切れ、容量／予算超過、マニフェスト乖離は、時間のかかる ROM リンカゲートが走る前に
明確な診断で即座に失敗します。

## テスター向け手順

[`TC-CORE-004`](../test-cases/core-framework.md#tc-core-004-generated-data-loop-reports-diagnostics)
は検証用の validate/generate/check/test ループとテーブル横断診断の負例対照を網羅しています。
[`TC-CORE-010`](../test-cases/core-framework.md#tc-core-010-typed-authoring-lowers-through-existing-routes)
はデフォルトの第2章ソース挙動を変えずに型付きクラス・ユニット・イベントリスト・ヘルパー変換経路を検証します。
設定可能な視覚／サブタイルルールに基づく `.mar` および `.tmx` 章マップの Lint と決定論的自動修復については
[`docs/map_quality_lint.md`](../map_quality_lint.md) および
[`TC-ASSETS-MAP-LINT-001`](../test-cases/map-lint.md#tc-assets-map-lint-001-audit-and-auto-repair-map-edge-halo-and-shadow-defects-via-declarative-rules)
を参照してください。
