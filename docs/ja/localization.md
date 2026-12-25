# ゲーム内ローカライズフレームワーク (issue #18)

🌐 [English](../localization.md) | **日本語** | [简体中文](../zh-Hans/localization.md)

ステータス: 英語／疑似ロケール、日本語 (`ja`)、簡体字中国語 (`zh-Hans`)、
フランス語 (`fr`)、ドイツ語 (`de`)、スペイン語 (`es`)、およびイタリア語 (`it`) は
本番設定可能です。デフォルトは引き続き英語専用・16 MiB であり、実際の
ローカライズゲームプロファイルはすべて明示的な 32 MiB ビルドとなります。
拡張カタログおよび全ゲームカタログ、ローカライズ済みフォント、UTF-8 描画、
ロケール設定の永続化、キャッシュ切替、およびローカライズ済み静的グラフィックスは
同一の検証済みプロファイルを共有します。最終圧縮カタログにはすべての本番ロケール向けに
FE8U 全 3,414 メッセージが含まれ、フォールバック行および未解決行はゼロです。
CJK の来歴は固定された FE8J／FE8CN ソースに紐づけられており、欧州言語のテキスト、
グリフ、章タイトル、プロローグ、AP、および UI リソースは認可済み FE8EU ROM の SHA-256
`80f94bf10da412e6d8d1ba11c043107f4873bc17fecceb02e6a7da3d1a261d6d` に紐づけられています。
本書はアーキテクチャ・オーサリング・テストのリファレンスであり、リモートの GitHub
Issue 状態に関する主張ではありません。ブランチローカルのクローズ証跡は
`reports/issue18_localization_closure.md` に置かれています。

## テスター向け手順

出荷済みのロケール選択画面、カタログ、ユーザー設定、UTF-8 コンシューマ、軍師名入力、
ローカライズ済みグラフィックス、およびプロファイルに関する正規手順は
[`TC-LOCALIZATION-001` から
`TC-LOCALIZATION-008`](../test-cases/localization.md) です。これらは各決定論的
アサーションを既存のホストネイティブまたは libmGBA の意味論的証跡へ対応づけるものであり、
第 2 のレジストリを作成したり本フレームワーク契約を変更したりするものではありません。

## アーキテクチャ

### 選択済みネイティブテキスト入力とフォントメトリクス

プロジェクトは既定のソース一覧ではなく、自身が選択したネイティブフォントを直接計測できます。
`make expansion-modern-text-inputs` は選択された config／ABI 出力ディレクトリ内に
1 つの `selected-text-inputs.json` を出力します。これは非実行のネイティブ Make プランを
1 件記録するもので、論理ソーススロット、選択された物理パスおよびコンパイラ入力パス、
正確なターゲット専用コンパイラ／プリプロセッサ argv、ならびに選択されたリンカを含みます。
すべての翻訳単位をコンパイルすることも、オブジェクトごとのサイドカーを出力することもしません。
遅延依存ファイル設定およびデータプリプロセッサ手順も、その実プランの一部として維持されます。
キャプチャは Python 標準ライブラリのみを使用し、Linux の procfs または macOS の
`sysctl` を通じて自身の GNU Make 起動元の引数ベクタを読み取ります。空白を含むパスも含め
明示的なエントリポイントファイルをすべて順序どおり保持し、環境変数を複製せずに元の
ゴール依存設定を維持します。読み取れない、または不正形式の起動データ、ならびに標準入力のみの
エントリポイントは、別の設定を再実行するのではなく明示的に失敗します。
既存のコンテキスト生成器は GNU Make のリテラルなインクルード済み Makefile 名を 1 つの
一時転送ファイル経由で受け渡し、成功・失敗にかかわらず終了後に削除します。これはキャッシュでも、
ソーススナップショットでも、第 2 の選択入力レジストリでもありません。
CLI は連続する空白や引用符を含む実際のソースファイル名を復元し、リプレイ前にそれらのファイルを
古いものとして扱います。利用不能または真に曖昧なファイル名はリプレイ前に拒否され、ソース再生成が
実行されることはありません。ネイティブ出力配下の `.d` 接尾辞を持つ作成済み設定ファイルを含め、
実際にインクルードされたファイルはすべて古いものとして保持されます。パスや接尾辞の推測によって
その保護が外れることはありません。
CLI は転送ファイル読込後に argv を組み立て、GNU Make の `.ONESHELL` レシピモードを用いる
呼び出し元も含めて、ウォーム状態の依存関係ファミリー全体を単一のシェル引数に押し込まないようにします。
通常の `-n` 実行では一時転送ファイルは書き込まれません。
ネイティブ C およびアセンブリの依存生成器は同一ディレクトリ内のステージングファイルへ出力し、
コンパイルが成功した後にのみ公開します。フィルタリング済みの SIO 依存も同様に、フィルタリングが
成功した後にのみ公開されます。これは既存のヘッダ／アセット依存公開パターンを再利用するものであり、
並列キャプチャは旧来の完全な依存ファイルまたは完全に置換された依存ファイルのいずれかのみを読み取り、
コンパイラが書き出し途中の状態を読むことはありません。コンパイラが拒否した場合は旧依存が保持され、
明示的なビルド失敗となります。グローバル直列化や新たなロックは使用しません。
同じ成功時限定ルールは `.ONESHELL` でも維持され、レシピローカルのフェイルファスト処理によって
リネーム成功がコンパイラ拒否を覆い隠すことを防ぎます。
SIO アセンブラのペイロードディレクトリ移動はそのコンパイラサブシェル内に閉じ込められます。
フィルタリングと公開は、いずれのシェルモードでも絶対・相対ビルド出力先を問わずリポジトリ作業
ディレクトリを維持します。
プランは選択済み一覧を確定する前に元の実ゴール群を走査するため、継承されるターゲット固有スコープは
ゴール名変数や第 2 の変数スナップショットで近似されるのではなく、GNU Make 自身によって評価されます。
選択されたソースパスはそれらネイティブレシピから直接得られ、並列ソース累積器や選択済み C ソース
一覧サイドファイルは存在しません。既存のイベントリスト復旧生成器はキャプチャ中に古いものとして
保持されるため、GNU Make のドライラン例外下で再帰修復が実行されることはありません。
同じ境界は既存の非 C リンク／マルチブート準備にも適用されます。All／ELF／ROM およびリンカ検証
プランニングは C スコープを保持しつつ宣言済みアセンブリ一覧を分離し、再帰的なアセット／プロファイル
ビルドには入らず、リンカのライブラリ探索コンパイラ問い合わせも展開しません。共通の再帰レシピ
アダプタはメタデータモード時にのみ子 Make コマンドをスキップし、複合的な再帰チェックはアクション
全体を省略します。通常のドライリンクと実ビルドでは既存の再帰コマンドとジョブサーバ挙動が維持されます。
計測ビルドでは、内容安定な既存コンテキストが選択済みフォントオブジェクトおよびローカライズ済み
プリプロセス出力の前提条件になります。ターゲット専用コンパイラ／プリプロセッサ引数のウォーム変更時は
それらの入力が再ビルドされますが、コンテキストが不変であれば不要なフォント再コンパイルや
オブジェクト単位スタンプは追加されません。計測を要求しない通常の英語ビルドは既存経路を維持します。
英語／疑似ロケールの `localized_game_text.o` ビルドは未使用の宣言を強制せず、単独の宣言コマンドも
それらのプロファイルで利用可能なまま維持されます。
実計測ビルドは、直接のカタログ／ヘッダ要求および継承親要求において、既存の選択済みフォントデータ
アセット依存のみを読み取り・再生成します。所有する生 `INCBIN` 入力を変更すると、全ソース一覧を
ブートストラップすることなく計測前にそのプリプロセス／オブジェクトが再ビルドされます。純粋な
ソースのみのキャプチャ／宣言、ツールチェインプローブ、およびクリーンアップはこのスキャンに入りません。
実フォントビルドが古い依存成果物を読み込む前に、既存のカタログツールはそれらフォントオブジェクトに
ついて廃止済みの計測ヘッダ辺のみを除去します。既存の所有成果物がある場合、デフォルトおよび
継承親ビルドを含む実ネイティブコンシューマに対してこの狭い移行が起動されます。
クリーンアップ専用要求は既存のクリーンアップ分類を使用しカタログ移行ヘルパをスキップするため、
ヘルパの失敗によってビルド復旧が妨げられることはありません。純粋なコンテキスト／宣言要求も
ウォーム依存入力を変更せずに残します。
純粋なアーカイブ要求は既存の `ARCHIVAL_KNOWN_GOALS` および `ALL_OBJECTS` 一覧を再利用します。
ネイティブカタログ移行ツールを起動せず、無関係なウォーム状態のモダン依存も書き換えません。
アーカイブ／ネイティブ混在要求ではネイティブ移行とその明示的な失敗挙動を維持します。これは
同一の非コンシューマ分類であり、コピーされた別ゴールレジストリやキャッシュサービスではありません。
その他のエスケープ済み前提条件およびフォニーヘッダ規則はそのまま保持されます。これにより、真の依存を
破棄したり全体クリーンを要求したりすることなく、分割前のペイロード／フォント循環が解消されます。
キャプチャは依然として信頼済みプロジェクト Makefile を評価するものであり、任意の作成済み Make 式に
対する OS サンドボックスではありません。
暗黙のメイン Makefile は `MAKEFILES` が事前読み込みされていても GNU Make の通常探索を使用し、
明示的なエントリポイントは引き続き実際の順序でリプレイされます。
正規の選択済み出力はコンパイラ／プリプロセッサレシピを特定するため、各翻訳単位はグローバルな
プログラム名一致ではなく実際のターゲットスコープツールを記録します。CLI の旧グローバルツール
オプションは互換ヒントとしてのみ残されています。
データプリプロセスおよびアセット依存成果物は、同一パスでの更新を含め実際のターゲットスコープの
プリプロセッサ／スキャナファイルに依存します。各実行ファイルはパスに空白が含まれていても 1 つの
リテラルな Make 前提条件のまま維持されます。既存のメタデータモードはそれらのツールファイル辺を
完全に省略するため、キャプチャにはグローバルまたはターゲット専用の実行ファイルが存在する必要はなく、
コンパイラ／プリプロセッサ／スキャナのセンチネルを実行することもありません。実ビルドはファイル依存と
ウォーム再ビルドを維持し、グローバルな単語分割除外リストは使用しません。
明示的ゴールがない場合、キャプチャは呼び出し元条件分岐のために空の `MAKECMDGOALS` を維持しつつ
実際の `.DEFAULT_GOAL` を走査します。ネイティブリンクターゲットはプライベートおよび継承設定を含む
自身の選択済みリンカを報告し、競合するリンク選択は無関係なグローバル値を選ぶのではなく失敗します。

コンパイラフラグとアイデンティティコンシューマは 1 つのキャッシュ済み設定リゾルバを共有します。
ビルドゴール名の第 2 リストを維持することなく、同一のロケールとアイデンティティがリテラルターゲット、
公開エイリアス、およびカスタム継承親へ到達します。公開モダンゴールは早期検証を維持し、
クリーンアップ／アーカイブ／ホスト専用要求は新たな設定前提条件を獲得しません。
すべての実ネイティブフォントオブジェクトおよびローカライズ済みプリプロセス入力は、英語／疑似ロケールの
直接オブジェクトや、間接的またはデフォルトゴール経由でキャプチャへ到達する親を含め、選択済み
コンテキストに依存します。その依存辺はロケールやトップレベルキャプチャゴール名に条件づけられません。
プライベート／継承フラグの変更時は実フォント入力が再ビルドされ、コンテキスト不変時はオブジェクトの
更新時刻が維持されます。これにより未使用のカタログペイロードが生成されることはありません。

`make expansion-modern-game-localization-declarations` は選択済みプロジェクトのメッセージヘッダ
（または実際の生成器を含む Make グラフの遅延 `TEXT_HEADER`）と有効ロケールのみから
`game_localization_declarations.h` を出力します。ペイロードやフォントは不要です。ペイロード生成器と
宣言生成器は同一の選択済みヘッダ式を共有するため、後段のペイロード生成がコンシューマの宣言済み件数を
暗黙に差し替えることはできません。非互換な英語ソース／ヘッダ範囲は既定値依存のフォールバック出力を
生成するのではなく、明示的に失敗して既存宣言を保持します。完全な計測済み CJK `MsgBuffer` を
所有するのは生成カタログのみであり、他のコンシューマはその不完全型、保持されたレガシー接頭辞、および
公開容量を使用します。割当所有者は重複する Python 下限値ではなく `sizeof(sMsgString)` から
CJK 容量を導出します。英語／疑似ロケールおよびアーカイブ領域は引き続き 4 KiB です。CJK 領域は
既存の `0x1600` 下限を保持し、終端文字を含めた実生成デコード最大値まで拡張されます。

`scripts/localization/game_catalog/compiled_fonts.py` の
`measure_selected_fonts(context_path, output_dir=...)` は選択済みレンダラ ABI を計測し、
両方の選択済みフォントデータスロットを再配置可能リンクします。呼び出し前にコンテキストから
それら 3 つのオブジェクトパスをビルドしてください。型付き結果には System／Talk ASCII マップ、
有効地域マップ、および入力参照が含まれます。`load_width_metrics`、`apply_width_contract`、
`load_talk_font_metrics`、`build_fixed_width_label_metrics`、および `build_game_catalog` は
任意の `font_metrics` 引数を受け付けます。省略時は既存のソース導出経路が維持されます。

通常のローカライズ済みカタログ Make レシピはそれらフォント入力のみをビルドし、既存 CLI を通じて
`--compile-context` を渡します。本基盤は毎回のカタログビルドでの全ソースネイティブスキャン、
残存メッセージ参照／イベント検証、英語デコーダ安全性認定、またはグリフコーパス再生成を追加しません。
機能フラグ、ロケール、セーブ／エポック変更、ツールチェインサービス、またはアーカイブ前提条件も
追加しません。欠落・不正形式の ARM 情報および古い／出力なしのコンパイラ・リンカ結果は計測値ではなく
エラーとなります。コンパイラ依存の Make 生成シナリオは既存の ARM 搭載デバッグリンカグループで
実行され、ソース導出カタログおよびホスト C／ランタイム網羅は ARM GCC から独立したまま維持されます。
[`TC-TEXT-NATIVE-METRICS-001`](../test-cases/core-framework.md#tc-text-native-metrics-001-capture-selected-native-fonts-without-a-payload-cycle)
を参照してください。

### 既存ランタイムレイヤ

フレームワークは階層化されており、各層を独立にテストできます。

1. **安定 ID 契約** (`scripts/localization/schema.py`,
   `include/expansion_locale.h`): 追記専用の `ExpansionLocaleId` リスト
   (`en, ja, zh-Hans, fr, de, es, it, qps-ploc`) および 16 ビット
   `ExpansionMsgId` 空間（`0xFFFF` は「該当メッセージなし」として予約）です。
   採番し直すことはなく、廃止スロットのインデックスも再利用されません。Python 側と
   C 側は手動で同期を保ち、`scripts/localization/tests/test_schema.py` および
   ホスト C ドライバテストで相互検証されます。
2. **ソースカタログ＋レジストリ** (`texts/expansion/registry.json`,
   `texts/expansion/catalog.<locale>.json`, `scripts/localization/catalog.py`):
   存在するメッセージ ID と各ロケールの UTF-8 テキストに関する正規ソースです。
   作成済みマッピングには `en`、`ja`、`zh-Hans`、`fr`、`de`、`es`、および `it` が
   含まれ、`qps-ploc` は英語から導出されます。検証では不正な Unicode スカラ、制御／書式／
   私用領域テキスト、`\n` 以外の空白制御文字、不正なプレースホルダ、プレースホルダ／改行の
   不一致、表示幅オーバーフロー、UTF-8 デコードバイト超過、および未知の疑似ロケールポリシーを
   拒否します。有効なレジストリエントリの既定値は `pseudo_policy: "transform"` です。
   幅制約が厳しい固定行ラベルでは `"compact"` を、ロケール中立の識別子では `"preserve"` を
   明示指定できます。
   ジェネレータは JSON 内の作成済み `\n` をエンジンの `0x01` 改行制御として出力するため、
   同一の 2 行テキストが英語専用プロファイルとローカライズ済みフォントプロファイルの双方で
   動作します。
   `scripts/localization/generate.py` はこれを `expansion_locale_catalog.c`（ROM データ）
   および `expansion_msg_ids.h`（生成ヘッダ）へ変更時のみ書き込み（write-if-unchanged）で
   コンパイルします。そのディスクリプタテーブルは安定 `ExpansionLocaleId` で添字づけられ、
   データのあるロケールは自身のテーブルを指し、未設定スロットは明示的なヌルディスクリプタとなります。
   予算レポートは実際の作成／生成ロケール、有効ディスクリプタ数、欠落エントリ、UTF-8 文字列バイト数、
   ポインタ／ディスクリプタバイト数、デコード最大スクラッチサイズ、および Unicode スカラ／グリフ
   使用量を報告します。
3. **ランタイムリゾルバ** (`src/expansion_locale.c`,
   `include/expansion_locale.h`): `ExpansionLocale_GetCurrent()` /
   `_SetCurrent()` / `_Resolve()` / `_InvalidateCache()`。現在のロケール、
   デコード済み文字列キャッシュ（ロケール＋メッセージ ID をキーとし、任意のロケール変更時に
   無効化）、および小型デコードスクラッチバッファをすべて `EWRAM_DATA` に保持します
   （これが重要な理由は下記の「EWRAM 配置バグ」を参照）。解決では安定ロケール ID で添字づけられた
   生成ディスクリプタを使用し、ディスクリプタまたは要求エントリが欠落している場合に限り最大 1 回だけ
   英語ルックアップを実行します。原作の `GetLang()`／`SetLang()`／`gLanguageMode`／`gMsgTable` は
   一切読み書きせず、原作の多言語 ROM 機構から完全に独立しています。
   `ExpansionLocale_InvalidateCache()` はローカライズ済みプロファイルにおいて全ゲームの
   ローカライズメッセージキャッシュも無効化するため、切替後に拡張 UI と `GetStringFromIndex()` の
   内容が食い違うことはありません。
4. **ユーザー設定** (`include/expansion_save_prefs.h`,
   バージョン・チェックサム付き `ExpansionUserPrefs`, Sprint 2): 独自のバージョンと
   チェックサムを持つ小型 SRAM レコード（ロケール選択＋有効状態）で、
   `ExpansionUserPrefs_Load()` で読み込み、`_Normalize()` により `ExpansionUserPrefsState`
   (`UNSET` / `VALID` / `MIGRATED` / `CORRUPT` / `UNKNOWN_LOCALE` / `DISABLED_LOCALE`) に
   分類し、`_Store()` で書き込みます。原作の `struct SoundRoomSaveData` および既存のすべての
   SRAM フィールドを意図的に除外しています（下記の「消去なし (no-wipe)」契約を参照）。
5. **初回起動セレクタ＋設定画面の言語行**
   (`src/expansion_language_menu.c`, `include/expansion_language_menu.h`,
   Sprint 3): `ExpansionLanguageMenu_DecideStartupAction()` は
   `(prefs state, enabled locale count)` を `SHOW_MENU` / `AUTO_SELECT` / `APPLY_ONLY` の
   いずれかへ写像する純粋でホストテスト可能な関数です。ブロッキング初回起動セレクタ Proc スクリプトは
   起動ごとに 1 回、`ProcScr_GameEarlyStartUI` の直後かつ `ProcScr_OpAnim` の直前
   （`src/gamecontrol.c` の `#ifdef
   MODERN` ガード付き呼び出し箇所）でこの判定を実行します。有効ロケールがちょうど 1 つの場合は
   無音で自動選択し、UI を表示しません。設定画面の言語行は有効ロケールが 4 つ以下の場合は
   すべてインラインで選択でき、5 つ以上ある場合は先頭 3 つの短縮ロケールラベルと `More` を表示し、
   `More` のみが `ExpansionLanguageMenu_OpenSettings()` を開きます。インライン選択または
   サブメニュー選択では、実際にロケールが変わった場合にのみ `ExpansionUserPrefs_Store()` を呼び出し
   リゾルバキャッシュを無効化します。`Back` は何も変更しません。
   `struct ExpansionLanguageMenuProbe gExpansionLanguageMenuProbe`（EWRAM,
   `include/expansion_language_menu.h`）は、この種の診断読み取り専用に
   `active`/`settingsActive`/`promptShown`/`autoSelected`/`promptReason`/`prefsState`/
   `selectedLocale`/`currentLocale`/`enabledLocaleCount`/`cacheGeneration`/
   `startupRunCount`/`settingsOpenCount`/`settingsChangeCount` を公開します。これは
   単純・有界・固定レイアウトの構造体であり、生ポインタや任意ポインタのオラクルではありません。

   ホストネイティブテストでは、CJK および欧州言語の拡張文字列の完全一致解決、汎用的な
   スパースエントリの英語フォールバック、無効／未設定スロット、ならびに拡張・全ゲーム双方の
   キャッシュ無効化を検証します。本番ローカライズプロファイルは 32 MiB の上位バンクを使用します。
   収録済みシナリオでは CJK 切替および実 5 言語欧州プロファイルでの初回起動フランス語選択を
   網羅しています。

6. **ランタイムテキストストリームコンシューマ** (`include/text_utf8.h`,
   `src/text_utf8.c`, `src/msg.c`, `src/scene.c`, `src/cgtext.c`,
   `src/helpbox.c`): モダンローカライズビルドでは FE 制御コードと UTF-8 スカラを単一の
   トークンイテレータでデコードします。下位制御コード、`[LoadFace]` とその FID、拡張 `0x80`
   制御コード、色引数、U+3000／旧来スペーシング、有効スカラ、および不正／途中切断入力には
   明示的なトークン境界があります。会話、CG／名前枠、およびヘルプ枠のインタプリタは UTF-8
   継続バイトを制御コードとして解釈しません。メッセージ置換には、`0x400` バイトの派生出力領域と
   重複しない `0x100` バイトの挿入領域を持つプライベートなローカライズ済み `msg.c` ワークスペースを
   使用します。本番カタログテストは現行の全置換ストリームを保守的に 273 バイト以内に制限しています。
   アクティブなローカライズ済みメッセージキャッシュは独立して維持され、CG 名前枠のコピーは呼び出し元
   所有の `0x100` バイトスタックバッファを使用します。いずれの経路も支援画面／進撃準備オーバーレイの
   ライブ状態である `gBufPrep` を借用しません。英語専用ビルドおよびアーカイブビルドはこの
   ワークスペースを一切出力しません。歴史的な 2 引数 `GetStringFromIndexInBuffer()` ABI は
   レガシービルド向けに維持されており、モダンローカライズビルドでサイズ不明の呼び出しを行うと
   無制限書き込みは行わず `LEGACY_BUFFER_UNBOUNDED` とともに `<!LOC_CAP!>` を返します。
   本番の呼び出し元は `GetStringFromIndexInBufferWithLimit()` を使用します。

7. **軍師名入力** (`src/sio_tactician.c`, `src/bmio.c`): 永続フィールド
   `PlaySt.playerName` は引き続き 11 バイトであるため、すべてのモダン入力・設定経路は最大
   10 エンコードバイト＋NUL 終端 1 バイトまでを受け付けます。上限超過入力はアトミックに拒否され、
   UTF-8 がスカラ途中で切り詰められることはありません。英語、qps-ploc、およびアーカイブグリッドは
   従来の本編 5 文字／通信闘技場 9 文字の挙動を維持します。

   日本語ページ 1 は対応するひらがな五十音、濁音・半濁音仮名、および実用小書き仮名です。
   ページ 2 は対応するカタカナおよび長音符です。すべてのスカラはコミット済み正規化 FE8J ソース
   `texts/locales/ja/indexed.txt` および `fonts/cjk/maps/ja.txt` に出現します。簡体字中国語
   ページは決定論的に生成されます。`texts/locales/zh-Hans/indexed.txt` の `#` メタデータ行を
   除外して U+4E00--U+9FFF の出現回数を集計し、頻度の降順・同頻度はスカラ値の昇順で並べて先頭
   150 スカラを 75 マス×2 ページの行優先配置にします。ページ 3 は既存の ASCII グリッドを使用します。
   ロケールページは 13 ピクセルピッチのセルを使用し、選択されたグリフ幅はコミット済み本番フォントの
   コードポイント／幅データに対して検証されます。

## 設定

`modern.mk`／`make` 実行時に指定します（検証ロジックは
`scripts/modernize/expansion_config.py` を参照）。

- `EXPANSION_ENABLED_LOCALES` -- 本番許可リスト `en`、`ja`、`zh-Hans`、`fr`、`de`、
  `es`、`it`、`qps-ploc` のカンマ区切り部分集合（デフォルト: `en`）。フォールバック用に
  必ず `en` を含めます。入力順は安定ロケール ID 順に正規化されます。
- `EXPANSION_DEFAULT_LOCALE` -- `EXPANSION_ENABLED_LOCALES` の要素でなければなりません
  （デフォルト: `en`）。
- `EXPANSION_PSEUDO_LOCALE` -- `1` で `qps-ploc` を有効化し、`EXPANSION_ENABLED_LOCALES`
  に `qps-ploc` が実際に含まれていることを要求します（両者が暗黙に食い違うことはなく、
  `validate_pseudo_locale` がその組み合わせを直ちに拒否します）。
- `MODERN_ROM_SIZE` -- デフォルトは引き続き `16M` です。実際のローカライズゲームロケールを
  1 つでも有効化する場合は厳密に `32M` が必要です。英語専用および英語＋疑似ロケールはどちらの
  サイズでも有効です。

プロファイル例:

```bash
# Supported default: unchanged English-only 16 MiB ROM.
make expansion-modern-rom

# Existing pseudo-locale test profile, still 16 MiB.
make expansion-modern-rom \
  EXPANSION_ENABLED_LOCALES=en,qps-ploc \
  EXPANSION_PSEUDO_LOCALE=1

# Named 32 MiB production profiles (MODERN_CONFIG=debug or release).
make expansion-modern-localization-profile-en-ja
make expansion-modern-localization-profile-en-zh-hans
make expansion-modern-localization-profile-en-ja-zh-hans
make expansion-modern-localization-profile-en-fr-de-es-it
make expansion-modern-localization-profile-all

# Optional four-locale profile; Config shows EN, JA, ZH, QPS.
make expansion-modern-localization-profile-en-ja-zh-hans-qps
```

同等の直接ビルドでは `EXPANSION_ENABLED_LOCALES`、`EXPANSION_DEFAULT_LOCALE`、および
`MODERN_ROM_SIZE=32M` を明示指定できます。実ローカライズプロファイルに `MODERN_ROM_SIZE=16M` を
指定するとコンパイル前に失敗します。名前付きターゲットは専用のビルド出力先ルートを使用するため、
生成カタログ、フォント、メタデータ、およびオブジェクトが相互汚染することはありません。

`make expansion-modern-localization-profile-headroom-check
MODERN_CONFIG={debug,release}` はそれら 4 つのルートを直列にビルドし、各実マップを ELF に対して
出力セクション名・VMA・サイズ（データ入り `.locale_data` を含む）で検証し、正の EWRAM 余裕と
リンカの IWRAM ユーザースタックマージンを要求します。CJK ランタイムゲートは 3 言語 libmGBA
シナリオの前にこのマトリクスを実行します。0x1600 のデコード済みメッセージキャッシュは EWRAM に
残り、別の 0x500 プライベート変換ワークスペースは一時領域として固定 IWRAM レイアウトの後に
リンクされます。`crt0` は下向きに伸びるシステム／ユーザースタックを `__sp_usr` に初期化し、
従来の固定レイアウトではその下方に 0x1658 バイトの余裕が残っていました。現在の余裕量はリンクされた
プロファイルとツールチェインに依存しますが、リンカおよび予算ゲートは最小 0x1000 のユーザー
スタックマージンを維持します。生成最大値や変換容量が削減されることはありません。実成果物回帰に
ついては
[`TC-LINKER-REAL-ARTIFACT-001`](../test-cases/linker-reports.md#tc-linker-real-artifact-001-validate-linked-overlays-and-cjk-headroom)
を参照してください。

これらの設定は ROM 埋め込みの `ExpansionMetadata`（ビルドコミット、有効ロケールマスク、
デフォルトロケール ID、疑似ロケールフラグ）に焼き込まれるため、任意の ROM の設定はビルド時の
コマンドだけでなくバイナリ自身から常に復元できます。

`modern.mk` はこれら検証済み入力から `FE8_EXPANSION_ENABLED_LOCALE_MASK`、
`FE8_EXPANSION_ENABLED_LOCALE_COUNT`、`FE8_EXPANSION_DEFAULT_LOCALE_ID`、および
`FE8_EXPANSION_PSEUDO_LOCALE_ENABLED` を導出します。正規化された有効リスト／デフォルト／
疑似設定は設定フィンガープリントにも組み込まれるため、セーブ互換キーを増やすことなく設定変更を
診断できます。

## セーブ互換性・移行・優先順位

Issue #18 では `SAVE_FORMAT_VERSION_CURRENT=2` とリポジトリデフォルトの
`EXPANSION_SAVE_COMPAT_EPOCH=2` を使用します。`ExpansionUserPrefs` は
`ExpansionSaveMeta.reserved` 内の固定 0x0C バイト部分領域を占有し、独立したマジック・バージョン・
チェックサムを持ち、末尾に 0x20 バイトの予約余白を残します。外側のメタデータレイアウトや隣接する
XMAP オフセットは移動しません。

分類器の優先順位が重要です。古い `formatVersion` はエポック比較よりも先に
`SAVE_COMPAT_MIGRATABLE_OLDER` として解決されるため、正当な version-1／epoch-1 セーブは
設定非互換ではなく移行可能な旧版として扱われます。ホスト側の `save_format_tool.py migrate` 経路は
別ファイル出力（out-of-place）で動作し、旧版／現行レコードの予約バイト（有効なユーザー設定を含む）を
保持し、アトミック公開前に検証を行い、元ファイルを書き換えることはありません。ランタイム正規化は
未設定／破損／未知／無効なユーザー設定に対して設定済みデフォルトへフォールバックし修復を要求します。
検証済みの有界ストアのみが設定ウィンドウを書き換えます。完全なレコード仕様、移行、消去なし契約、
およびメニュー制限の権威ある記述は [`save_format.md`](../save_format.md) にあります。

## 疑似ロケール (`qps-ploc`) 契約

`qps-ploc` (`scripts/localization/pseudo.py`) は英語カタログに対する決定論的かつ純粋に機械的な
変換（ASCII テストマーカーのアクセント付与・パディング・括弧囲み）であり、ビルド時に
`catalog.en.json` から生成されます -- **決して翻訳ではなく、手書きの外国語テキストでもなく、
いかなる実在言語も表しません**。すべての有効なレジストリエントリにおけるデフォルトポリシーは
`pseudo_policy: "transform"` です。ロケール中立な有効識別子は代わりに
`"pseudo_policy": "preserve"` を宣言でき、その場合生成される qps エントリは英語と完全に同一の
バイト列を使用し、他のエントリは通常変換を維持します。固定行ラベルの有効エントリは
`"pseudo_policy": "compact"` を宣言することで括弧や母音拡張なしに大小文字交互の疑似シグナルのみを
保持できますが、実ランタイムの幾何幅は引き続き検証対象です。ビルドタイムスタンプ診断はこのポリシーを
使用しており、`en`、`ja`、`zh-Hans`、`qps-ploc`、および `gBuildDateTime` はバイト単位で同一のまま
維持されます。未知のポリシーやトゥームストーン上のポリシー指定はスキーマエラーです。表示され得る
すべてのユーザー向け画面（セレクタ一覧および More サブメニュー）では `"Pseudo (Test)"` と表記され、
設定行の短縮ラベルはカタログ済みのコード `QPS` となります。ロケール固有名称・コードは引き続き
`EXPANSION_LOCALE_EN` (`Japanese`/`Simplified Chinese`, `JA`/`ZH`) で解決されるため、ロケール
選択前の初回起動行もすべて判読可能です。日本語／中国語の拡張カタログテキストの大部分は拡張
フレームワーク独自の UI／デバッグテキストです。
例外として意図的に設けられた 2 つの `raw_surface.unit_action.*` キーは、1 つの FE8U メッセージ ID を
共有する 2 つの地域版ゲームコマンドに対する意味論的なモダンアダプタです。それらの日本語／中国語文字列は
`docs/game_locale_sources.md` に記録された認可済み生ソース来歴を保持しており、生アドレスやインポート
ID がランタイムキーになることはありません。日本語・中国語テキストを含む現在ロケールのすべての
ラベル／ヘルプ／戻る／デバッグ文字列は UTF-8 対応の `Text_DrawString` で描画され、拡張リゾルバ経由の
フレームワーク表面で `Text_DrawStringASCII` を使用する箇所はありません。上記のように、6 つの実ロケールは
すべて明示的な 32 MiB ビルドで本番設定可能です。

## オーサリング

### レジストリ出力契約

すべての**有効な**レジストリエントリは公開フィールド `emission` を使用できます。省略時は `always` を
意味します。`debug_only` はエントリの安定数値 ID と各カタログソース内の必須作成済み翻訳をそのまま
保持し、選択された生成プロファイルがそのペイロードを生成ロケールテーブルへ実体化するかどうかのみを
制御します。トゥームストーンは `emission` を宣言できません。

```json
{
  "contract": "registry-emission-v1",
  "field": "emission",
  "active_default": "always",
  "allowed_values": ["always", "debug_only"],
  "stable_ids_and_authored_translations": "retained",
  "materialized_values_by_profile": {
    "debug": ["always", "debug_only"],
    "release": ["always"]
  },
  "cli": {
    "option": "--emission-profile",
    "choices": ["debug", "release"],
    "default": "debug"
  }
}
```

`python3 -m scripts.localization.cli generate`、`check`、および `budget` は
`--emission-profile` を受け付けます。デフォルトの `debug` プロファイルは両方の値を実体化し、
`--emission-profile release` はソース ID と翻訳を保持したまま `debug_only` ペイロードのみを
生成カタログから省略します。

1. `texts/expansion/registry.json`（追記専用 ID。採番変更や廃止 ID の再利用は禁止）および
   作成済みの各 `texts/expansion/catalog.<locale>.json` でエントリを追加・編集します。英語は
   必須フォールバックです。デフォルトの qps 変換を使う場合は `pseudo_policy` を省略し、
   `"pseudo_policy": "compact"` は生成後の qps 幅が実割当に対して検証されている固定行ラベルのみに
   使用し、`"preserve"` は qps バイト列が英語と完全一致でなければならない有効なロケール中立識別子のみに
   使用します。コミット済みの実ロケールカタログは意図的にすべての有効キーを網羅しています。リゾルバは
   不正形式や将来のスパースプロファイルに備えた防御的な欠落エントリフォールバックを保持していますが、
   本番 JA／ZH レポートでは 1 件も使用されません。生データ専用ゲーム表面には ROM アドレスや
   `fe8cn.raw.import-*` 識別子ではなく意味論的な `raw_surface.*` キーを使用し、生表面クローズ台帳へ
   記録する必要があります。
2. `make localization-generate`（またはそれに依存する任意のモダンビルドターゲット）を実行すると、
   `expansion_locale_catalog.c`／`expansion_msg_ids.h`／ローカライズ予算 JSON が変更時のみ書き込みで
   再生成されます。全ゲームの独自作成翻訳は `texts/locales/authored/` の分離された正規化シャード基盤を
   使用します。そのマニフェストは歴史的な 259 行のソースキューとすべてのシャードハッシュを固定しており、
   マージャは正規の 329 キー JA／ZH ランタイムカタログ（充足済みキュー 259 行＋既存の拡張対応または
   ターゲット固有の意味補正 70 件）を生成します。

   ```bash
   python3 -m scripts.localization.game_locales build-authored-catalogs
   python3 -m scripts.localization.game_locales check-authored-catalogs
   python3 -m scripts.localization.game_locales check-final-mapping \
     --require-no-fallback --require-live-origin
   ```

   ホスト呼び出し元はキーワード専用の `locales=("ja",)` または `locales=("zh-Hans",)` を
   `build_authored_catalogs` および `check_authored_catalogs` に渡せます。スコープは空でなく
   一意かつ JA／ZH に限定される必要があり、指定されたカタログのみがビルド・検証されます。スコープ省略時は
   両ロケールおよびそのキー一致検証が維持されます。ライタとデフォルト CLI は変更されていません。
   [TC-LOCALIZATION-AUTHORED-SCOPE-001](../test-cases/localization.md#tc-localization-authored-scope-001-scope-deterministic-authored-validation)
   を参照してください。このホストインタフェースはランタイムフラグ、ROM／RAM コスト、セーブフィールド、
   移行、アーカイブコンパイラ変更、新たな機能競合を一切追加しません。

   本番圧縮カタログはすべての実ロケールで 3,414／3,414 件が揃っており、英語フォールバックおよび
   未解決行はゼロです。欧州言語行は権威ある `fe8eu_to_fe8u.json` 台帳、公式インデックス済みテキスト、
   レビュー済みターゲット固有翻訳、ならびに FE8EU と FE8U で地域別メッセージ境界が異なる箇所での
   明示的な分割メッセージ連結を使用しています。独立した 143 レコードの生表面クローズもフォールバック・
   除外・未解決レコードがゼロです。その日本語生シンボルプロバイダは、固定された FE8J ソースコミットの
   ベンダリング済みコミット／ツリー／ブロブオブジェクトに対してフェイルクローズで検証されます。
   受理されるのは実際の C 初期化子、アセンブリのラベル／データ本体、またはコミット済み FE8J
   ベースラインマップからオフセットを得た正確な認可済み ROM スライスのみであり、コメント、extern 専用
   宣言、およびネストした生成マニフェストはデータとみなされません。ゴールスライスマニフェストは
   FE8J ROM SHA-256、マップブロブ、ROM オフセット、長さ、バイトハッシュ、デコード値、および最小
   23 バイト CP932 成果物を固定します。別個にコミットされた SHA-256 範囲証明はそれらのスライスを
   独立にロックされた既知 ROM のマークルルートへ紐づけており、オフライン検証はこれを消費するのみで
   更新はできません。メンテナは [`game_locale_sources.md`](../game_locale_sources.md) に記載された
   必須のローカルメンテナ・プッシュ前検証を実行する必要があります。この手順は作成済みカタログ、
   フォールバックなし／ライブ由来最終マッピング、生表面クローズ、ランタイム漏洩、およびコミット済み
   CJK フォントを直列に検証し、検証済み ROM SHA-256 と正確なスライスを報告します。
   `refresh-ja-raw-origin` には実物の固定 FE8J ROM が必要です。プロバイダごとのソースパス、シンボル、
   スロット、および CP932 バイト列は厳密一致であり、シンボル裏づけのある判定では `provider_anchor` を
   省略できません。オフラインおよび必須の生クローズゲートについては `docs/game_locale_sources.md` を
   参照してください。共通のモダン英語バンドルは引き続き正規の `en` ロケールであり、CJK フォールバック
   ゼロ化によって削除されたり複製されたりすることはありません。
   `build-final-mapping` は `texts/locales/mapping/ending_layout_metrics.json` も再生成します。
   このゲートは `src/ending_details.c` の実際の `InitText` 割当（全 33 キャラクター称号に 120 ピクセル、
   全 33 単独後日談および 34 ペア後日談に最大 5 行×208 ピクセル）を読み取り、コミット済みランタイム
   システムフォント幅で JA／ZH のすべての行を計測します。欠落グリフ、物理改行、不正行数、または
   幅超過があれば生成は失敗します。
   また `texts/locales/mapping/fixed_width_label_metrics.json` も再生成します。このマニフェストは
   `gCharacterData`、`gClassData`、および `gItemData` から最終 JA／ZH のすべてのキャラクター名・
   クラス名・アイテム名を列挙し、実際の 40／64／56 ピクセル UI 呼び出し箇所とフォントメトリクスを
   固定し、正規表記が幅超過する全項目に表面固有の短縮エイリアスを要求します。エイリアスを選択できるのは
   監査済みの 3 つの `...DisplayNameForWidth(..., maxPixels)` 呼び出しのみであり、いずれも実際の幅に
   収まる場合はまず正規名を返します。すべての呼び出しは
   `FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED` でガードされており、非 CJK モダンおよびレガシーの
   プリプロセスでは元の式が維持されます。正規カタログ名は変更されません。
   最終全ゲームカタログ検証器はターゲット許可リストではなく、存在するすべての JA／ZH ペイロードを
   独立して検査します。すべての `ToggleMouthMove` は会話境界の前に対になっている必要があり、
   会話境界トポロジが FE8U ターゲットと一致する FE8U ドメインペイロードは口パク切替トポロジも一致させる
   必要があります。顔グラを伴うすべての会話ペイロード内の各描画行は、コミット済みランタイム会話フォント
   幅で計測され、240 ピクセルの会話割当内に収まらなければなりません。制御コード、ページ境界、および
   顔セグメント境界は可視幅に寄与せず、ランタイムと同様に計測行をリセットします。
4. `texts/locales/mapping/text_width_contexts.json`（スキーマ v2）は、すべての有効メッセージ ID を
   その選択済みレンダラ要件の**和集合**（`box_dialogue_192`、`cg_dialogue_160`、
   `talk_dialogue_240`、`system_default_240`、`fixed_width_label`、`ending_layout`、
   `subtitle_help_scroll`）へ対応づける型付き正規マッピングです。イベント会話モード（ボックス会話の
   継承フォントによるシステム事前計測、CG 会話、ならびに `TEXTSHOW`、`WM_TEXT`、`EvtTextShow2`、
   `Text_BG`、`SetBackground` にまたがる通常会話を含む）はコンパイル済み `EventScr` 入力から観測され、
   狭幅ラベル（`40`/`56`/`64`px）と説明文は継承テーブルと置換テーブルを統合するため、1 つの
   `SchemaInputs` テーブルを上書きしても継承テーブルが脱落することはありません。英語およびすべての
   有効な EU／CJK ロケールはカタログ件数にかかわらず検証対象となり、SHA-256 が完全に一致する原作
   ベースライン原文のみが除外され、改行挿入後のペイロードも最終格納上限に対して再検証されます。
   `python3 -m scripts.localization.game_catalog check-width` は最終ペイロードを解決し、すべての
   可視行を**対応するコンパイル済みシステムまたは会話 VWF 送り幅**で計測して、欠落グリフ・分割不能スパン・
   幅超過で失敗します。`python3 -m scripts.fonttools.cjk check` も JA／ZH の System／Talk アトラスと
   依存メトリクス／マッピングレポート間の整合性を強制します。両者は `make game-localization-test` および
   `game-localization-check` の一部です。

### 決定論的 CJK 改行とランタイムガード

カタログ生成では圧縮前に同一の幅契約を適用します。作成済みの `[CTRL:0001]`、ページ制御、顔グラ制御、
その他すべての制御コードをバイト単位で保持し、必要な場合にのみ既存の 1 バイト `[NL]` 制御を安全な
スカラ境界へ挿入します。ラテン語の単語は途中で分割せず、CJK の改行は漢字・仮名間では許可しますが、
開き禁則記号の直後および閉じ禁則記号の直前では改行しません。合法な境界を持たないスカラまたは単語は
切り詰めや置換を行わず明示的な生成失敗とします。生成カタログレポートには各ターゲットのコンテキスト、
計測最大幅、および挿入改行数が記録され、ソースカタログは書き換えられることなく作成ソースのまま
維持されます。

`EXPANSION_LOCALIZED_TEXT_AUTO_WRAP=0` がデフォルトであり、従来のランタイム挙動を維持します。
モダン CJK ビルドで `1` に設定すると（例:
`make ... EXPANSION_ENABLED_LOCALES=en,ja MODERN_ROM_SIZE=32M
EXPANSION_LOCALIZED_TEXT_AUTO_WRAP=1`）、`TalkInterpret` に第 2 の割当認識ガードが有効になります。
これは実際の VWF 送り幅とアクティブな `Text::tile_width` を用い、動的置換が幅を超過する直前に
次行へ進め、ストリーム自体は一切編集しません。生成済みの明示改行が引き続き優先されるため、ガードが
二重改行することはありません。このフラグは 0／1 として検証され、モダンビルドフィンガープリントに含まれます。

`SubtitleHelp` は明示的な非標準コンシューマです。`bb.c` はスクロールする会話フォントストリームを
独自に視覚分割しますが、バイト `0x01` を終端文字として扱います。したがって幅レジストリは輸送隊
字幕ターゲットを別分類とし、幅は当該レンダラ基準で監査し、カタログ生成ではそこへ `[NL]` 制御を
絶対に挿入しません。

生成された [原文テキスト編集台帳](../game_locale_text_edits.md) は、インデックス済み JA／ZH ソースの
全編集とレビュー済み来歴を別個に記録します。これは `make game-localization-text-edits-check` で
検証され、カタログ内の新規拡張専用キーはその原作比較の対象外と明示されています。
3. `python3 -m unittest discover -s scripts/localization/tests -p
   'test_*.py' -v`（または `make localization-test`）はスキーマ、厳格 UTF-8／制御コード、
   表示幅および UTF-8 バイト予算、プレースホルダ／改行一致、疑似変換、ディスクリプタ生成、
   ホストネイティブの完全一致／フォールバック／キャッシュ挙動、および原作分離監査を再検証します。
4. CJK ビルドでは必ず `MODERN_ROM_SIZE=32M` を使用してください。英語／qps 専用ビルドは 16 MiB のまま
   維持できます。他の実ロケール ID を追加する場合は、先に充実したカタログ、フォント、ゲームテキスト
   プロバイダ、および設定検証を備える必要があります。翻訳ソースは `CONTRIBUTING.md` と固定来歴
   ワークフローに従わなければならず、未承認の第三者テキストを手動コピーまたは言い換えてはなりません。

### 効率的なローカルおよびマージ後検証

編集中は変更箇所に絞ったローカライズテストを使用してください。候補ブランチでは Build CI と Copilot
レビューが並列に実行されます。同一の統合 Build ゲートが候補リビジョンおよび `master` リビジョンの双方で
並列 CJK／フォント、多言語コーデック、および設定／リンカ予算網羅を実行します。ロケールソース、
クロスウォーク、生表面クローズ、描画幅、およびモダン debug／release 証跡はすべて Build が厳密に 1 回
所有しており、別個の手動ワークフローは存在しません。

## テスト -- 実 libmGBA ランタイム証跡 (Sprint 4)

バイトコンシューマのクローズ検証には 2 つの特化ホストゲートを使用します。

```sh
python3 scripts/texttools/tests/test_text_renderer_native.py
python3 scripts/texttools/tests/test_text_consumers_native.py
```

これらは実際の `msg.c` 有界置換および実際のシーン／CG／ヘルプ計測・名前コピー・ポップアップ合成関数を
ホスト上で実行し、値が `0x80` に等しい UTF-8 継続バイト、`[Tact]`/`[Item]`/FID/`[SetName]`、
U+3000、ポーズ／改行、ちょうど容量ちょうどの出力、ガードバイト、不正・途中切断トークン、英語／qps
挙動、およびサイズ不明呼び出し元ゼロ監査を検証します。
[ポップアップ証跡ケース](../test-cases/localization.md#tc-ci-popup-evidence-001-verify-localized-popup-composition)
では実際のドロップ／送付ラッパーおよびメッセージ ID も検証します。
本番 CJK デバッグシナリオは引き続き `expansion-modern-localization-runtime-cjk-check` であり、
リンク済み 32 MiB ROM が起動し日本語・中国語を切り替えて永続化できることを実証します。現行の
コミット済みシナリオには 1 回の決定論的リプレイ内で会話・ヘルプ枠・CG 名前枠のすべてに到達するまで
章を進めるものがないため、それら 3 つのコンシューマ経路は新たな合成フィンガープリントではなく、
ホストネイティブ実行および debug／release ARM コンパイル／リンクによって網羅されています。

Sprint 4 では、`tools/gba-playtest` のシナリオ／フィンガープリント対を追加し、**実際にコンパイルされた
ROM** を libmGBA 上で起動し、ホスト側入力リプレイだけでなく `gExpansionLanguageMenuProbe` ＋
SRAM ハッシュ＋フレームバッファハッシュのチェックポイントによって実際に到達したランタイム状態を検証します。
すべてのシナリオは既存の `boot.json` 系と同じ起動タイミング手順を用いて実セレクタへ到達します。
すなわち、長めの汎用イントロ連打ではチェックポイントフレーム前にセレクタを誤って自動確定してしまう恐れが
あるため、明示的な `SKIP_HS` 型キー長押しウィンドウで原作タイトル／イントロをスキップします。

シナリオ（`tools/gba-playtest/scenarios/locale-*.json`、対応するフィンガープリントは
`tools/gba-playtest/fingerprints/` 配下の同名ファイル）:

| シナリオ | 実証内容 |
|---|---|
| `locale-blank-sram-no-selector-default-modern-{debug,release}` | 空白 SRAM、単一有効ロケール (`en`): セレクタは無音で自動選択され、イントロ／タイトル前に到達可能。 |
| `locale-blank-sram-selector-multi-modern-{debug,release}` | 空白 SRAM、マルチロケールビルド (`en,qps-ploc`): issue #18 sprint 6 にて、有効ロケール数にかかわらず空白 SRAM 起動時に `BuildCurrentExpansionSaveMeta()` が構文上 VALID な設定レコードを無条件刻印していた不具合を修正。これによりセレクタが実際に表示され（`active=1`、`needsPreferenceRepair=1`）、実 `UNSET` フィクスチャの挙動と一致してタイトル前に表示され続ける。不具合そのものを「期待値」として固定していた修正前の `locale-blank-sram-no-selector-multi-modern-{debug,release}` 対を置き換え、旧対は削除済み。 |
| `locale-auto-select-single-locale-modern-{debug,release}` | 単一有効ロケール下での `UNSET` 設定サブ状態（空白 SRAM ではなく到達可能な実フィクスチャ）: `AUTO_SELECT`、`promptShown=0`、セレクタは一切表示されない -- 契約項目「単一有効 en 時は自動選択し可視セレクタを出さない」を実証。 |
| `locale-selector-multi-switch-qps-modern-debug` | 実セレクタ操作で `qps-ploc` を選択し、`ExpansionUserPrefs_Store` で永続化（プローブ上に `cacheGeneration` の増加が表れる）。 |
| `locale-prefs-corrupt-no-wipe-modern-debug` | 破損した `ExpansionUserPrefs` -> 再プロンプト。全 SRAM ハッシュ（下記 3 件の正当な除外範囲を除く）はフレーム 5 からフレーム 600 まで不変であり消去なしを実証。 |
| `locale-prefs-unknown-locale-no-wipe-modern-debug` | 未知のロケール ID を持つ設定レコードに対する同様の検証。 |
| `locale-prefs-disabled-locale-no-wipe-modern-debug` | 当該ビルドに組み込まれていないロケールを指す設定レコードに対する同様の検証。 |
| `locale-repair-{unset,corrupt,unknown,disabled}-multi-modern-{debug,release}` | Issue #18 sprint 7: 実 4×2 修復マトリクス。上記 3 件の `-no-wipe-modern-debug` 行（単一ロケールビルド・デバッグ限定であり修復が無音 `AUTO_SELECT` に縮退する）とは異なり、これら 8 シナリオは本表の他項目と同じ `en,qps-ploc` マルチロケール ROM を debug と release の**両方**で起動するため、実際のブロッキングセレクタ（`active=1`、`autoSelected=0`、`needsPreferenceRepair=1`、状態ごとの `promptReason`/`prefsState`）が実際に駆動・修復される。各シナリオは起動時に SRAM 全体イメージをハッシュし、プロンプトを表示させ、明示的に下へ `qps-ploc` まで移動してから上へ `en` に戻す（単なる 1 回確定スクリプトではなく実カーソル往復を実証）うえで*デフォルト*の英語行を確定する -- sprint 6 の `mustRepair` 修正（`src/expansion_language_menu.c`）により、選択ロケールがランタイム現在のフォールバックと一致していても `ExpansionUserPrefs_Store()` が発火する -- その後（no-wipe 行と同一の 3 除外範囲を除いた）全 SRAM イメージを再ハッシュして修復を跨ぐ消去なしを実証し、さらに実際の `A+B+SELECT+START` ソフトリセットを送信して得られた真の第 2 回起動で永続レコードが `VALID` と分類されセレクタ／プロンプトが抑止されたままになることを実証する。置換に関する注記: 既存の `-no-wipe-modern-debug` シナリオも引き続き誠実な命名（単一ロケール／デバッグ／消去なしの実収録主張）を維持するが、本マトリクスの代替ではなく、過去にも代替ではなかった。 |
| `locale-settings-inline-single-modern-release` | 単一ロケール時の言語行への実リリース操作。右入力は無操作となり、冗長なサブメニューを開かない（`settingsActive`/`settingsOpenCount` はゼロのまま）。 |
| `locale-settings-real-navigation-multi-modern-debug` | 2 ロケールビルドでの実進撃準備マップ -> オプション -> 環境設定ナビゲーション。RIGHT／LEFT／RIGHT でインラインに `QPS`/`EN`/`QPS` を選択し、毎回の変更を永続化しつつ `settingsActive`/`settingsOpenCount` がゼロのままであることを実証。 |
| `locale-softreset-persistence-multi-modern-debug` | 実初回起動セレクタで `qps-ploc` を選択後、本物の A+B+SELECT+START ソフトリセット同時押し（libmGBA 自身の HLE BIOS を通じて約 20～24 フレーム長押しする実ハードウェア再起動であり、フィクスチャ差し替えではない）で ROM を再起動。連続した未差し替え SRAM 上で、再起動後はセレクタがスキップされ（`promptShown`/`active` は 0 のまま）再選択なしに `currentLocale` が再び `qps-ploc` になることを実証。 |
| `locale-cjk-first-start-{ja,zh-hans}-modern-debug` | 3 ロケール `en,ja,zh-Hans` の初回起動セレクタ収録証跡。ロケール ID 1 または 2 の選択を有界プローブで検証。 |
| `locale-cjk-settings-inline-modern-debug` | 3 ロケールがインラインに収まるため `settingsOpenCount` がゼロのまま EN -> JA -> ZH のインライン切替を行う実設定画面操作の収録証跡。 |
| `locale-cjk-softreset-persistence-modern-debug` | 簡体字中国語の初回起動選択と実ソフトリセット永続化の収録証跡。 |

ロケール設定に対するすべてのセーブ／ロードおよび中断／再開の回帰網羅は、ハーネスを重複実装するのではなく
既存の無改変 `expansion-modern-saveload-check`／`expansion-modern-savefmt-check` ゲート
（下記の `-runtime-save-check` Make ターゲットを参照）を再利用します。

収録済みの本番 CJK マトリクスは次で実行します。

```bash
make expansion-modern-localization-runtime-cjk-check MODERN_CONFIG=debug
```

### 「消去なし (no-wipe)」SRAM ハッシュ除外範囲

3 件の設定安全性シナリオにおける `sram_hash_exclude_ranges` は厳密に次の 3 範囲です。

- `{"offset": "0x7224", "length": "0x24"}` -- 原作の
  `struct SoundRoomSaveData soundRoomSave` (`include/bmsave.h`)。通常の既存サウンドルーム管理として
  毎回の起動時に自身のうち 2 バイトを正当に書き換えるものであり、**ロケール／拡張コードおよび設定状態とは
  無関係**です（バックエンドの 1 チェックポイントあたり 1024 プローブ上限でチャンク分割した 0x8000 バイト全
  SRAM 差分により、3 フィクスチャすべてで同一であることを確認済み）。
- `{"offset": "0x73A0", "length": "0x04"}` -- 原作 `SramInit()` のハードウェア自己診断スクラッチ領域
  (`gSram->reserved`, `include/bmsave.h`)。本体自身の起動時 SRAM 自己診断によって毎回正当に書き換えられ、
  **ロケール／拡張コードおよび設定状態とは無関係**です。
- `{"offset": "0x73D4", "length": "0x0C"}` -- `ExpansionUserPrefs` レコード自体。破損／未知／無効な値が
  拒否されて実効ロケール選択が変わらない場合でも（自身のチェックサム／バージョン管理として）書き換えられることが
  *期待*されています。

これら 3 つの除外領域はいずれも、ランタイム初期化前ベースラインと判定確定後チェックポイントの双方において、
`ExpansionSaveMeta` 自身のマジック／チェックサムおよび無変更の XMAP セーブヘッダのマジック／
チェックサム／`save_magic32` と併せて 1 バイト単位で追加プローブされます（GBA SRAM は 8 ビット幅の
ハードウェアであり複数バイト読出では単一バイトが全レーンへエイリアスされるため、ここの全プローブは
`size: 1` を使用します）。これにより、除外範囲によって変化を黙って隠蔽するのではなく安定・既知である
ことを実証し、かつ期待値を手書きせずに検証します（インラインの `expected` 値を持つのは真に原作由来で
ロケール非依存な上記 2 フィールド、すなわち SoundRoom 構造体と SRAM 自己診断領域のみであり、
`ExpansionSaveMeta`／XMAP のチェックサムはコミット依存のため手入力せず収録値を用います）。

3 フィクスチャのいずれにおいても、0x8000 バイトの SRAM イメージ内の他のバイトは起動前後の
チェックポイント間で 1 バイトも変化しません。これが「破損／未知／無効な設定が SRAM を決して消去しない」
契約項目に対する推測ではない実収録検証済みの証跡です。

### 実マルチロケール修復マトリクス (issue #18 sprint 7)

上記の 3 つの `-no-wipe-modern-debug` シナリオは実収録ですが、単一ロケール（デフォルトの `en` 専用）
ビルドでのみ実行されます。有効ロケールがちょうど 1 つしかないため、`ExpansionLanguageMenu_RuntimeInit()`
自身のセレクタロジックにはユーザーへ提示する選択肢がなく、破損／未知／無効な設定レコードは無音の
`AUTO_SELECT` によって「修復」され、ブロッキングセレクタ自体は実際には表示・操作されません。そのため
契約の真のマルチロケール・プロンプト／デフォルト選択修復経路（およびそのリリースビルド側）は未実証のまま
残っていました。`tools/gba-playtest/scenarios/locale-repair-
{unset,corrupt,unknown,disabled}-multi-modern-{debug,release}.json`（全 8 ファイル、すべて実収録、
`fingerprints/` 一致、`--policy behavior` 検証済み）がそのギャップを埋めます。

- **本表の他シナリオと同じ `en,qps-ploc` ROM** を `debug` と `release` の双方で使用 -- リリース側は
  必須であり決して省略されません。
- **ベースライン**: `RuntimeInit()` 実行前に状態別フィクスチャ（`unset.sav`/`corrupt.sav`/`unknown.sav`/
  `disabled_on_multi.sav` -- 最後の 1 件はこのスプリントで新設され、`qps-ploc` 自身の ID である 7 は
  本マルチロケールビルドで*有効*になっており無効ロケールを指せなくなったため `--disabled-locale-id 1` で
  構築）から（上記と同一の 3 つの no-wipe 除外範囲 `0x7224`/`0x24`、`0x73A0`/`0x04`、`0x73D4`/`0x0C` を
  除く）全 SRAM ハッシュを取得します。
- **プロンプトチェックポイント**: `active=1`、`autoSelected=0`（決して `AUTO_SELECT` にならない --
  これこそ本スプリントが塞ぐ無音修復縮退です）、`needsPreferenceRepair=1`、および各フィクスチャの実分類
  （`UNSET`/`CORRUPT`/`UNKNOWN_LOCALE`/`DISABLED_LOCALE`）に一致する `promptReason`/`prefsState` 対。
- **実カーソル往復**: `A` を押す前に、`DOWN` で `qps-ploc` へ移動（フレームバッファハッシュ取得）し、
  さらに `UP` で `en` へ戻します（元のプロンプトチェックポイントとバイト同一のフレームバッファハッシュ --
  単発確定スクリプトではなく実際の 2 回目のキー入力で元の行に戻った証拠）。
- **明示的デフォルト選択修復**: ここで `en` を確定することはランタイム自身の現在フォールバックロケールを
  選ぶことに相当するため、`ExpansionLanguageMenu_RowSelected()` (`src/expansion_language_menu.c`) に
  おける sprint 6 の `mustRepair = active && needsPreferenceRepair` 修正を直接検証します。この修正が
  なければ、既にフォールバックと一致している行を選んだ際に短絡してしまい `ExpansionUserPrefs_Store()` が
  呼ばれません。
- **コミットチェックポイント**: `active=0`、`needsPreferenceRepair=0`、`cacheGeneration=1`
  （`Store()` が発火した証拠）、永続レコードが
  `magic=0xA5`/`version=0x01`/`localeId=0x00`(`en`)/`flags=0x01`(`EXPLICIT`) を読み出し、
  全 SRAM ハッシュ（同一の 3 除外範囲）がベースラインハッシュとバイト一致 -- 修復を跨いで消去なし。
- **フィクスチャ差し替えではない実ソフトリセット**: 上記の
  `locale-softreset-persistence-multi-modern-debug` とまったく同様に、差し替えなし・同一の SRAM
  イメージ上で文字どおり `A+B+SELECT+START` 同時押しを長押しします。
- **リセット後チェックポイント**: 再起動直後の新規 EWRAM チェックポイントに続き、安定したチェックポイントで
  `active=0`、`promptShown=0`（単に未検査なのではなくセレクタ／プロンプトが真に不在）および
  `prefsState=0x05` (`VALID`) を実証します。このプローブフィールドは起動ごとに 1 回だけ設定され、
  `Store()` 後に起動途中で更新されることはないため、真の第 2 回起動自身の `Load()`+`Normalize()` のみが
  この分類を生み出せます。

`scripts/modernize/tests/test_modern_localization_header_bootstrap.py` の
`ModernLocalizationRepairMatrixTests` は、この厳密な 4×2 マトリクスを静的ホストテストとして列挙します
（ファイル／フィンガープリントの存在、必須チェックポイント名、`A+B+SELECT+START` 入力、上記の
`autoSelected=0`／プロンプト理由／設定状態／消去なし／再起動後 VALID 不変条件、フィクスチャ対応、
および `modern.mk` が 8 対すべてを `ifeq ($(MODERN_CONFIG),debug)` ガード内に閉じ込めず無条件に
`expansion-modern-localization-runtime-multi-check` へ接続していること）。リリース対が欠落したり
シナリオが無音で `AUTO_SELECT` へ後退したりするとテストが失敗します。

### 実インライン設定ナビゲーションとソフトリセット永続化

`locale-settings-real-navigation-multi-modern-debug` は、プレイヤーが実際に操作して到達する
ゲーム内 UI 経路 -- 進撃準備マップ -> `Options` -> 環境設定 -> `Language` -- をすべてリプレイされた
コントローラ入力のみで駆動します。2 ロケールビルドでは当該行に短縮表記の `EN` と `QPS` が表示され、
RIGHT／LEFT／RIGHT によりサブメニューを開くことなく QPS／英語／QPS を切り替えます。
`currentLocale`、`cacheGeneration`、`settingsChangeCount`、および永続設定バイト列が各実選択に
追従して変化する一方、`settingsActive` と `settingsOpenCount` はゼロのまま維持されます。
リリース限定の `locale-settings-inline-single-modern-release` 経路は、英語が唯一の有効ロケールである
場合に右入力が無操作となることを実証します。

`locale-softreset-persistence-multi-modern-debug` はフィクスチャ差し替えではなく実際の再起動を
跨ぐ永続化を実証します。`locale-selector-multi-switch-qps` と同一の実証済みシーケンスで実初回起動
セレクタ入力をリプレイして `qps-ploc` を選択した後、本物の GBA ハードウェアソフトリセット同時押し
(`A+B+SELECT+START`) を約 20～24 フレーム長押しします。libmGBA のデフォルト HLE BIOS はカスタムの
バックエンドやゲームコードなしでこの同時押しを実装しており、長押しすると土台の SRAM イメージを一切
差し替え・置換することなく真の完全再起動（新規 EWRAM／BSS、`startupRunCount` は 0 にリセット）が
発生します。再起動後、セレクタは再表示されず（`promptShown`/`active` は 0 のまま）、再選択なしで
`currentLocale` が `qps-ploc` として読み戻されます -- 連続 SRAM 上の実再起動を跨ぐ真の永続化です。

インラインシナリオのフレームバッファチェックポイントは選択中の青い `EN`/`QPS` 値を視覚的に区別し、
同時に EWRAM／SRAM プローブがピクセルから独立して意味論的な選択・永続化契約を立証します。

### プローブスキーマ／境界ホストテスト

`tools/gba-playtest/tests/test_locale_probe_schema.py` は小型ドライバ（`tools/gba-playtest/tests/c/
expansion_language_menu_probe_offsets_driver.c`）を無改変の実際の
`include/expansion_language_menu.h` に対してコンパイル・実行し、`gExpansionLanguageMenuProbe` の
全フィールドについてコンパイラ自身の `offsetof()`/`sizeof()` を取得します。その上で全ロケールシナリオと
フィンガープリント内のシンボル式 `gExpansionLanguageMenuProbe+0xNN` を `offsetof(field)` と照合し、
各プローブのサイズを構造体の実境界・フィールド幅に対して検証します。リテラルな EWRAM アドレスは
失敗する負の対照テストとなっています。

`tools/gba-playtest/gba_playtest.py --elf <exact-linked.elf>` はバックエンド読取プランを構築する
前に、共有の `probe_bindings.py` ELF シンボル機能を通じてこれらの式を解決します。収録および
フィンガープリント検証では作成済みの式をそのまま保持するため、挙動比較はシンボルのリンク先アドレスに
依存しません。すべてのローカライズランタイムターゲットは、それぞれのデフォルト、マルチロケール、CJK、
欧州、またはシフト済み ROM と対になる正確な ELF および Make ツールチェイン設定の `MODERN_NM` を
渡します。したがって将来の EWRAM レイアウト移動で変わるのはランタイムバインディングのみであり、
コミット済みの意味論的シナリオやフィンガープリントは影響を受けません。

### XMAP / リージョンマジック

`scripts/shiftcheck/scan_build_addrs.py` および既存のシフトリンクゲート
(`expansion-modern-shifted-check`) は本スプリントで変更されていません。さらに下記の
`expansion-modern-localization-runtime-shifted-check` は、`__text_shift=0x40000` 再リンク下で
`shifted.elf` 自体からプローブを解決してもロケールリゾルバ／セレクタプローブシナリオがすべて
合格すること、すなわち本機能によってハードコードされたビルドアドレス依存挙動が一切導入されていないことを
実証します。

### Make ターゲット

- `expansion-modern-localization-runtime-debug-check` /
  `-release-check`: 構成ごとの空白 SRAM セレクタ＋自動選択シナリオ。
- `expansion-modern-localization-runtime-multi-check`: 独立した `en,qps-ploc` ROM（専用ビルド出力先、
  `EXPANSION_ENABLED_
  LOCALES`/`EXPANSION_PSEUDO_LOCALE` 上書き -- 単一ロケールのメタデータ／予算数値とは決して混同されない
  独立した実 ROM ビルド／フィンガープリント組）をビルドし、マルチロケール空白 SRAM ＋セレクタでの qps
  切替シナリオ*および* -- 下の他構成専用シナリオを囲む debug 限定 `ifeq` ガードの内側ではなく、
  `MODERN_CONFIG=debug` と `=release` の双方で無条件に -- 全 8 件の
  `locale-repair-{unset,corrupt,unknown,disabled}-multi-modern-
  {debug,release}` 実修復マトリクスシナリオ（issue #18 sprint 7。上記の「実マルチロケール修復マトリクス」
  参照）を検証します。4 つの新規フィクスチャ前提条件
  （`unset.sav`/`corrupt.sav`/`unknown.sav`/`disabled_on_multi.sav`）も同一ファイル内で既存
  フィクスチャと並べて宣言されています。
- `expansion-modern-localization-runtime-prefs-check`: 誠実に命名された 3 件の単一ロケール／デバッグ限定
  の破損／未知／無効ロケール消去なしシナリオ。これらは引き続き自身の単一ロケール消去なし主張を実収録で
  検証し独自の価値でゲートに残りますが、上記 `-multi-check` に組み込まれたマルチロケール修復マトリクスの
  代替では**なく**、過去にも代替ではありませんでした（有効ロケールが 1 つであるため修復が無音
  `AUTO_SELECT` に縮退し、実ブロッキングセレクタを通らないため）。
- `expansion-modern-localization-runtime-save-check`: 既存の `expansion-modern-saveload-check` ＋
  `expansion-modern-
  savefmt-check` に依存します（回帰網羅のみ。新規セーブ形式シナリオはなし）。
- `expansion-modern-localization-runtime-shifted-check`: `__text_shift=0x40000` 再リンク下で
  `scripts/shiftcheck/
  modern_shifted_boot.sh` を通じて空白 SRAM ＋自動選択シナリオを再実行します。

これら 6 つはすべて `expansion-modern-linker-check` の依存リストに接続されています
（`MODERN_CONFIG=debug` と `=release` の両方が端から端まで直列実行で合格します -- 複数の
サブ `$(MAKE)` 呼び出しを含む複雑なマルチターゲットグラフに対してフルゲートを `-j` 並列実行すると
再現性のない偽失敗が発生することがあるため、フルゲートの検証は常に直列で行ってください）。

## メモリ予算

`make expansion-modern-localization-budget`/`-budget-check`
(`scripts/linker_report/localization_budget.py`,
`reports/linker-budget/modern-localization-{debug,release}.json`) は次を報告します。

- `rom_catalog_index` / `rom_catalog_strings`: 生成されたカタログ／インデックス ROM シンボルの実
  `nm -S` サイズ。
- `ewram_ui_state` / `ewram_resolver_state`: `gExpansionLanguageMenuProbe` およびリゾルバの
  EWRAM キャッシュ／スクラッチシンボルの実 `nm -S` サイズ。
- `source_catalog_budget`: `scripts/localization/generate.py` から得られるソース側の文字列／
  インデックス／デコード最大値／有効ディスクリプタ数、UTF-8 バイト数、Unicode スカラ数、および
  グリフ使用数。
- `regions_headroom`: この正確なビルドの**実際の**リンカ `.map`（`__floating_end` までの浮動
  `.data`/`.bss` 末尾およびその直後に続く固定配置シンボルを含む）から計算されたリージョン別
  (`rom`/`ewram`/`iwram`) の `capacity_bytes`/`occupied_bytes`/`free_bytes`/`overflow`。
  `--check` はマップ自体が報告する実際の `overflow: true` でのみ失敗し、本ツール内に固定バイト閾値は
  一切ありません（特に、初期の調査ノートにあったハードコードの "2820"／"3508" 合格基準はここにはなく、
  それらの数値はもともと仕様上の基準ではありませんでした）。
- `locale_bank`（現在のリンカマップが `.locale_data` および／または
  `__locale_bank_start`/`__locale_bank_end` を公開する場合）: 実際の上位バンク開始／終了アドレス、
  占有量、および `0x0A000000` までの余裕量。それらのシンボルを持たない旧レポート／マップも引き続き
  読込可能であり、この任意フィールドを単に省略します。

汎用のマップ／ELF 比較では、空でないマップ済みセクションのみを割当可能（allocatable）期待値として
扱います。GNU ld は 16 MiB ビルドで `SHF_ALLOC` のない空の `.locale_data` 出力プレースホルダを
出力する一方、データが入った CJK バンクはすべて非空かつ割当可能となるため、空のデフォルトビルドは
問題なく比較に通り、データ入りバンクの真の欠落は確実に失敗します。

## ローカライズ済み静的 UI グラフィックス

`graphics/localized_ui/` には CJK のタイトル、メニュー、プロローグ、章グラフィックスおよび FE8EU 欧州
リソース一式の非圧縮・型付きソースが含まれます。`scripts/localization/eu.py` は欧州各ロケール向けに
言語依存の圧縮リソースグループ 46 件、生 EXP バーグラフィックス、AP 定義 3 件、プロローグスライド 7 件、
および章タイトル全 88 スロットを抽出します。`Decompress`、`RegisterDataMove`、`APProc_Create`、
および戦闘エフェクトグラフィックスローダにおける中央リマッピングにより、既存コンシューマを維持したまま
`src/data/localized_eu_ui_graphics.c` からリソースを選択します。

`graphics/localized_ui/manifest.json` はソース ROM ハッシュ、アドレス、インデックス PNG および
生タイルの往復ハッシュ・寸法、タイトルテーブルレコード、および共通 CJK タイトルスプライトレイアウトを
固定しています。参照 ROM なしでコミット済み成果物を検証するには次を実行します。

```bash
make localized-ui-graphics-check
make eu-localization-check
```

モード選択の背景は `LocalizedUiGraphics_GetDifficultyMenuObjects()` を通じて同一の CJK レジストリを
使用します。この関数は日本語または簡体字中国語が有効な場合にのみ対応する地域ソースを返し、呼び出し元は
英語／デフォルトのフォールバックとして `Img_DifficultyMenuObjs` を保持します。マニフェストは両ロケールの
地域版 `menu/difficulty_mode` ソースアドレス、タイル寸法、および生ハッシュを固定しているため、リソース
欠落やコンシューマによる直接バイパスはホストテスト失敗となります。

#### モード選択 CJK 回帰: `TC-ISSUE18-MODE-SELECT-CJK-001`

全ロケールリリース成果物を次でビルドします。

```sh
make expansion-modern-localization-profile-all \
  MODERN_CONFIG=release MODERN_ABI=aapcs PREFIX=arm-none-eabi-
```

空白 SRAM から起動し、初回起動セレクタで日本語 (`DOWN`, `A`) または簡体字中国語
(`DOWN`, `DOWN`, `A`) を選択します。タイトル画面を進み、**New Game** を選んで難易度確定前の 3 つの
モード選択画面で停止します。画像ベースのラベル／背景はタイルや OAM の破損なしに選択地域のグラフィックを
表示しなければなりません。別のロケールで繰り返す前はテスト用 SRAM のみを削除または置換し、この観察の
前にセーブスロットを作成しないでください。決定論的なマニフェスト／アクセサ／コンシューマテストは両 CJK
ロケールと英語／デフォルトフォールバックのリソース選択契約を網羅しています。残る手動目視基準は、描画された
グリフが FE8J／FE8CN 地域版のモード選択アートワークと視覚的に一致することであり、フレームバッファ収録のみでは
その比較は完結しません。

セーブメニューのメインスプライトシートおよび OBJ OAM 構成は 1 つのロケール紐づけリソースです。
`GetSaveMenuMainOptionSprite()` は `ExpansionLocale_GetCurrent()` を通じて明示的な FE8J または
FE8CN レイアウトを解決し、英語および欧州ロケールは元の FE8U レイアウトを保持します。このディスクリプタ
レジストリは CJK ロケールのいずれかが有効な場合に常に有効となり、ロケール設定・セーブ・設定
アイデンティティは変更しません。

`TC-ISSUE18-ZH-HANS-MAIN-MENU-OAM-001` は `locale-cjk-softreset-persistence-modern-debug` で
収録されています。その zh-Hans セーブメニューチェックポイントは `fnv1a64-rgb24:33ebd93fb62f99e7` を
使用します。修正された FE8CN ディスクリプタ構成はメニューピクセルのみを変更し、永続化ロケールおよび
セレクタ状態プローブは不変のままです。以前の `fnv1a64-rgb24:0be48d3d7170ba97` は、中国語シートを
FE8U OAM レイアウトで描画していた修正前の明示的な負の対照として保持されています。ディスクリプタテストは
ソース ROM バイト列を埋め込むことなく、承認済みソースハッシュに対して FE8CN の個数・形状・サイズ・位置・
タイル意味論を固定しています。日本語、英語、および欧州シナリオのオラクルは変更されていません。

認可済みソースの再抽出は明示的操作であり、コミット済みのインデックス `.png` タイルソース、ヘッダ付き
`.tsa.bin` 入力、および生成レジストリソースのみを再作成します。

```bash
make localized-ui-graphics-extract \
  LOCALIZED_UI_GRAPHICS_FE8J_ROOT=/path/to/fireemblem8j \
  LOCALIZED_UI_GRAPHICS_FE8CN_ROM=/path/to/FE8CN.gba

make eu-localization-extract \
  EU_LOCALIZATION_ROM=/path/to/FE8EU\(EnFrDeEsIt\).gba
```

通常のアセット規則では、ワークツリー／ビルド経路内でのみ PNG から無視対象の `.4bpp` および `.lz`
兄弟ファイルを導出します。これらはいずれもコミット済みのローカライズ UI ソースではありません。
