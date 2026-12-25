# フレームワークサポートマトリクス

🌐 [English](../framework-support.md) | **日本語** | [简体中文](../zh-Hans/framework-support.md)

この文書は本リポジトリで**実際にサポートされているホスト・ツールチェイン・
ビルドターゲット・出力成果物**、およびセットアップ手順やトラブルシューティングの
参照先を示す権威あるリファレンスです。[`docs/ja/quickstart.md`](quickstart.md) や
[`docs/config_identity.md`](../config_identity.md) に既にあるコマンド手順は
意図的に重複させずリンクします。

## サポート対象ホスト

| ホスト | パッケージマネージャ | `scripts/quickstart.sh` 自動導入 | CI 検証済み |
| --- | --- | --- | --- |
| Ubuntu / Debian / WSL | `apt` | はい | はい — `ubuntu-latest` 上で `.github/workflows/build.yml` を自動実行し、PR・master 双方で拡張ホストとアーカイブ経路を並列検証 |
| Arch Linux | `pacman` | はい | いいえ（コミュニティサポート、Ubuntu と同一スクリプト経路） |
| macOS | Homebrew (`brew`) | はい | いいえ（コミュニティサポート） |

根拠: `scripts/quickstart.sh` は `apt-get`、`pacman`、`brew` をこの順に検出し、
その他のパッケージマネージャでは対処可能なメッセージを出して停止します —
[`docs/ja/quickstart.md`](quickstart.md#トラブルシューティング) の「未対応ディストリビューション」
を参照してください。ネイティブ Windows パッケージマネージャ経路はなく、Windows ユーザーは
WSL（上記 Ubuntu/`apt` 経路）を利用します。`scripts/quickstart.sh`、Makefile、CI のいずれも
Windows ネイティブを直接対象としておらず、ネイティブ Windows 保証とは解釈しないでください。

**自動 Build CI が、ソース変更を伴う全プッシュ／PR ごとに本リポジトリが再検証する唯一のホストです。**
PR 候補では完全な統合 Build ゲートと Copilot レビューが並列実行されます。解析された本文／タイトルのみ
編集では、アイデンティティ検証器／ルータと実行中の `metadata-classifier` コンテキスト、および
正規ワーカーチェック `host-tests`、`workflow-pilot-tests`、`build`、`extended-host-tests`、
`ownership-probe-tests`、`game-localization-tests`、`legacy`、`summary` が維持されます。
メタデータモードでは `host-tests` と `build` が既存の必須ライブコンテキストを緑に保つために
チェックアウト不要の信頼済み継続性アテステーションのみを実行し、他5ワーカーはランナーを使わず
プラットフォームスキップとなります。このアテステーションは PR の本文／タイトル／変更 JSON を
環境変数経由でコピーせず、ランナー所有のファイル裏付け `GITHUB_EVENT_PATH` ペイロードを直接読み込みます。
メタデータ `summary` も継続性専用アテステーションであり、信頼済み・チェックアウト不要の Actions API 証明が
過去実行を新しい順に厳密分類し、確定的にメタデータ実行のみをスキップして、同一リポジトリ・PR 番号・
権威ベース SHA・不変ヘッド SHA の最新かつ確定的な完全 Build CI 実行が成功完了したことを確認した場合のみ
成功します。その証明ではまず安定した `total_count`、単一ページでの `Link` 省略、非最終ページの厳密な
`next`/`last` 関係、最終ページに `next` がないこと、ページごとの厳密な件数、安定した `workflow_id`、
正の単調増加な `run_number`/`run_attempt` 値、現在の実行1件の厳密観測を含む完全なページネーション結果を
要求し、2回目以降の認証付きリクエスト前のリダイレクトを拒否します。より新しい失敗・キャンセル・進行中・
不正形式の完全実行があれば過去の成功を無効化します。分割前の完全実行は履歴として認識されますが
継続性を承認できず、現行全ワーカーを含む新しい完全実行の成功が必要です。したがってライブブランチ保護は
既存の独立したセキュリティ／レビューコンテキストを維持したまま現行の正規 `host-tests` + `build` +
`summary` Build 契約を保ち、メタデータ専用実行単体では依然として候補証跡として不適格です。
ベース変更、混在、不明／不完全、opened、synchronize、reopened の完全アイデンティティ付きイベントは
完全グラフへフェイルクローズします。有効な厳密 PR ヘッドがある一方でベース ref/SHA が欠落・不正・不整合な
場合もそのヘッドで7ワーカーすべてを実行し通常の summary を失敗させます（有効なベース SHA は診断用にのみ保持可）。
ヘッドアイデンティティが欠落・不正・陳腐化・偽装されている場合はワーカーを実行しません。検証済み権威 PR ヘッドが
ある状態で分類器が失敗した場合は、正規ワーカー名でその厳密ヘッドの全7ワーカーを実行した上で summary を失敗させます。
master プッシュの分類器失敗も検証済み `github.sha` で同様に実行し、失敗前に master 専用パブリッシャを監査します。
検証済みのイベント固有フォールバック SHA がなければワーカーもパブリッシャも起動しません。分類器ブートストラップは
PR ベースアイデンティティが欠落または使用不能な場合に信頼済みデフォルトブランチを使用できますが、ワーカーの
チェックアウトはマージ／デフォルトフォールバックを決して使用しません。デフォルトブランチ検証はそのブートストラップが
必要になるまで遅延され、デフォルトブランチの欠落・不正によって独立に有効な PR ヘッドやプッシュフォールバックが
無効化されることはありません。分類器権限が残らない場合、ルータはチェックアウトなしで失敗し、分類器は失敗、
厳密フォールバックワーカー（およびプッシュパブリッシャ）は実行され、summary は失敗のままとなります。
ベース ref は 1024 UTF-8 バイト以内に制限され、完全な `git check-ref-format refs/heads/<base.ref>` セマンティクスを
満たす必要があります（`--branch` 短縮形は使わず単独 `@` は拒否）。Python はサブプロセスなしで同等文法を適用し、
信頼済みブートストラップは完全 ref をシステム Git へクォートして渡しチェックアウトはしません。不正なベース ref は
不完全アイデンティティ扱いとなり、有効な厳密ヘッドなら7ワーカーを実行して summary を失敗させ、無効なヘッドなら
何も実行しません。信頼済みイベント設定は厳密な小文字40桁16進 SHA のみを受理します。PR は数値イベント番号と
厳密な `refs/pull/<number>/merge` ref を、プッシュは `refs/heads/master` と一致するイベント `after`/`github.sha` を
要求します。すべての成功した完全／メタデータ分類、ワーカー、summary はその種別と SHA に束縛されます。欠落・大文字・
桁不足・非16進・ref 名・ref 番号不一致・不正形式・クロスイベントアイデンティティではワーカーを実行せず成功 summary も
生成できません。候補正規化は両モードで共通のアイデンティティおよびルータ設定の成功を要求し、欠落・失敗・スキップ・
改名・重複・不明な設定コンテキストを拒否します。両モードで正規の成功した `event-identity` コンテキストが必須です。
両モードで正規の成功した `event-router` コンテキストが必須です。メタデータ専用モードは PR 専用であり、プッシュ形状の
メタデータ出力は検証済み完全フォールバックへ倒れます。ワーカーはその検証済み SHA のみを使用します。
パッチパッケージ化は通常の CI と同様にレビュー・マージ済み master ソースと固定／宣言ツールを信頼するものであり、
悪意あるリポジトリ書込者、敵対的同一 UID コード、侵害済み依存、ランナー侵害に対するサンドボックスではありません。
通常のモダンジョブは新鮮な厳密チェックアウトから名前付きリリースプロファイルを1回ビルド・検証します。認証済み
master プッシュのみが同ジョブ内でその既存 ROM とメタデータをパッケージ化し、PR やフォークには非公開ベースを渡さず
パッチもアップロードしません。パッケージ化スクリプトは Make ターゲットを呼び出しません。既存プロデューサは承認済み
ベースハッシュ／ヘッダ、ターゲットヘッダと埋込メタデータ、厳密コミット／プロファイル、BPS ラウンドトリップ、3ファイル
成果物を検証します。非公開入力は固有の mode-0700 ディレクトリ、mode-0400 ベース、失敗／シグナル時クリーンアップを
使用し、ダウンロード診断に URL や非公開バイトを露出しません。非公開クリーンアップ後に検証済み BPS／マニフェスト／README
ファイルのみをアップロードし、ROM 自体はビルドジョブ内に留め成果物／キャッシュ受け渡しは行いません。パッケージ化または
クリーンアップ失敗は `build` と必須 summary を失敗させます。カスタム UID、名前空間、cgroup、スーパーバイザ、ブローカー、
ケイパビリティ基盤はこの契約に含まれず、廃止された隔離提案は撤回済みでありテスト通過を主張しません。

モダン `build` ジョブ（master 専用パッケージ化を含む）と5つのホストワーカーの上限は 90 分、アーカイブジョブは
60 分、アイデンティティ／ルータ／分類器および summary は 5 分です。候補と master で同一の検証ジョブが実行され、
パッケージ化／アップロード工程のみが master 専用です。ホストランタイム修復の候補および自動 master ジョブ注釈は
ソース専用パイロットベースライン手順とは別個のリモート納品証跡です。全11ジョブの成功を必須とし、1時間期限による
キャンセルは完了したホスト証跡とはなりません。ローカルの構文トポロジ検査はエンドツーエンドの CI 完了を証明しません。
Arch および macOS サポートは同一スクリプト経路で動作しますが CI では再実行されないため、それらの回帰は CI 検出ではなく
コミュニティ報告扱いとします。

## サポート対象ツールチェイン

| ツールチェイン | ステータス | 用途 |
| --- | --- | --- |
| `arm-none-eabi` GCC (モダン、AAPCS) | **サポート対象リリース経路** | 既定の `make`/`make all` ターゲット、すべての `expansion-modern-*` ターゲット、および CI のリンカ／起動ゲート |
| `arm-none-eabi-gdb` または `gdb-multiarch` | **サポート対象開発デバッガ** | レジスタ・スタック・シンボル・メモリ・制御フロー診断。quickstart で導入および ARM 検証されるが、無人の Build CI では不要 |
| mGBA SDL GDB サーバー | **サポート対象デバッグターゲット** | `mgba --gdb` 下でクロスコンパイル済みデバッグ ROM を実行。`make expansion-modern-gdb-smoke` でリモート接続・レジスタ・シンボルブレークポイント・継続・バックトレースを実証 |
| agbcc（旧 GBA 世代 GCC 2.95 フォーク） | **アーカイブ専用、サポート対象リリース経路ではない** | `make legacy`（`make fireemblem8.gba`）— バイト一致デコンパイル作業専用。[`docs/archival-decomp.md`](../archival-decomp.md) 参照 |

引数なしの `make`/`make all` は `tools/agbcc` 実行ファイルやライブラリを決して要求・ビルド・参照しません
（issue #15、`Makefile` の `all:` ターゲットおよび `docs/quickstart.md` の「Modern GCC compile-only object cohort」参照）。
agbcc が取得・ビルドされるのは `make legacy`、`make fireemblem8.gba`、または `./scripts/quickstart.sh --legacy` を
明示指定した場合**のみ**です。

## ビルドターゲットと出力

| コマンド | 生成物 | ROM をビルドするか | libmGBA が必要か |
| --- | --- | --- | --- |
| `make` / `make all` | 起動検証済みモダンリリース AAPCS ROM: `build/expansion-modern/release/aapcs/fireemblem8.gba` | はい | はい |
| `make expansion-modern-toolchain-check` | モダンコンパイラ／アセンブラ／フラグの解決を検証（ビルド出力なし） | いいえ | いいえ |
| `make expansion-modern-cohort` | 高速依存閉包サブセット用のコンパイル専用モダンオブジェクト（`modern.mk` の `MODERN_COHORT_OBJECTS`、`src/*.c` 部分集合と少数の手書きアセンブリオブジェクト。最新内訳はここに書かれた数ではなく `make print-MODERN_COHORT_C_OBJECTS`/`print-MODERN_COHORT_ASM_OBJECTS`/`print-MODERN_COHORT_OBJECTS` を権威とする）。`MODERN_ABI=aapcs`（既定）または `MODERN_ABI=apcs-gnu` を受理し、どちらもリンクしないため安全なコンパイル専用比較として利用可能 — 表下の ABI 契約注記を参照。 | いいえ | いいえ |
| `make expansion-modern-all` | 現在サポートされている全ソース集合用のコンパイル専用モダンオブジェクト（`modern.mk` の `MODERN_ALL_OBJECTS`、`src/*.c`/`src/data/**/*.c` + 手書き asm から `wildcard` 導出。最新内訳は `make print-MODERN_ALL_C_OBJECTS`/`print-MODERN_ALL_DATA_OBJECTS`/`print-MODERN_ALL_ASM_OBJECTS`/`print-MODERN_ALL_OBJECTS` で確認）。ソース増減で変動するため数値ではなくコマンドを権威とする。`expansion-modern-cohort` と同じコンパイル専用比較用途で `MODERN_ABI=apcs-gnu` を受理。 | いいえ | いいえ |
| `make expansion-modern-elf MODERN_CONFIG=<debug\|release> MODERN_ABI=aapcs` | リンク済みモダン ELF + マップ。これ（および以下の全リンク／ROM／ランタイムターゲット）が受理する唯一の ABI は `aapcs` であり、`MODERN_ABI=apcs-gnu` は EABI5 非互換リンクを作る前に `modern.mk` のリンク目標ガードで即座に失敗する — 表下の ABI 契約注記参照。 | いいえ | いいえ |
| `make expansion-modern-rom MODERN_CONFIG=... MODERN_ABI=aapcs` | ヘッダ検証済みモダン ROM | はい | いいえ |
| `make expansion-modern-boot-check MODERN_CONFIG=... MODERN_ABI=aapcs` | モダン ROM + 決定論的起動フィンガープリント検証（フレーム 0/60/120） | はい | はい |
| `make expansion-modern-gdb-smoke` | デバッグ ELF/ROM + ヘッドレス mGBA GDB サーバー経由のライブ ARM GDB セッション | はい | mGBA SDL フロントエンド |
| `make expansion-modern-linker-check MODERN_CONFIG=... MODERN_ABI=aapcs` | 起動チェックに加え、予算・シフト・オーバーレイ・タイトルフィンガープリントゲートを実行 | はい | はい |
| `make legacy` / `make fireemblem8.gba` | アーカイブ agbcc 版 `fireemblem8.gba` | はい | いいえ（初回利用時に agbcc を取得） |
| `make clean` / `make clean_fast` | ビルド成果物を削除（[`README.ja.md`](../../README.ja.md) 参照） | — | — |
| `make assets-validate` / `make assets-generate` / `make assets-check` / `make assets-test` | アセットマニフェスト作成・生成・ドリフト検査・ホストテスト（[`../asset_manifest.md`](../asset_manifest.md) 参照） | いいえ | いいえ |
| `make generated-data-validate` / `-generate` / `-check` / `-test` | 構造化コンテンツ作成（[`docs/generated_data_tutorial.md`](../generated_data_tutorial.md) 参照） | いいえ | いいえ |
| `make localization-validate` / `make localization-generate` / `make localization-check` / `make localization-test` | 拡張ロケールレジストリ／カタログ作成とホストテスト（[`../localization.md`](../localization.md) 参照） | いいえ | いいえ |
| `make expansion-modern-starter-runtime-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #6 の有効／無効メカニクス + 危険範囲ランタイムマトリクス | はい | はい |
| `make expansion-modern-aoe-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #42 の型付き AoE 有効リファレンス + デフォルト無効セマンティックランタイムマトリクス | はい | はい |
| `make expansion-modern-hq-mixer-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #83 の有効／無効 HQ PCM ミキサー、リンカ予算、libmGBA PCM／割込バッファマトリクス | はい | はい |
| `make expansion-modern-flashcart-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #558 の有効／無効 EZ-FLASH OMEGA ヘッダマスク、ゼロオートセーブ実行、手動中断／再開マトリクス | はい | はい |
| `make expansion-modern-unit-stat-debug-menu-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #578 の有効／無効マップユニット能力デバッグメニューのメタデータ、シンボル除外、ライブ libmGBA 青／赤 RAM 編集ランタイムマトリクス | はい | はい |
| `make expansion-modern-localization-budget-check MODERN_CONFIG=... MODERN_ABI=aapcs` | Issue #18 のカタログ／リゾルバ／UI のソース＋リンカ予算と実領域ヘッドルーム検証 | リンク前提以上の新規 ROM なし | いいえ |
| `python3 -m scripts.upstream_port {scan,drift,report,verify,...}` | アップストリーム差分追跡（[`docs/upstream-porting.md`](../upstream-porting.md) 参照） | `scan`/`drift`/`report` はいいえ、`verify` は完全ゲート集合をビルド | `scan`/`drift`/`report` はいいえ、`verify` はゲート集合に依存 |

上記の純ホスト向けアセット／生成データ／ローカライズターゲット、ならびに引数なし `make`/`make all` および
`MODERN_GOALS` に明示登録されたモダンターゲット単体では、アーカイブ経路を選択せず、レガシーオブジェクト
ルールに由来する無関係なアーカイブ C depfile 再生成や scaninc 展開も先行実行しません。
`make legacy`/`make fireemblem8.gba` が明示的なアーカイブ選択子です。未登録の modern 名入口を含む
その他のターゲットでは保守的な依存処理を維持し、ターゲット名だけで安全性を推測しません。コマンドラインで
安全ターゲットとアーカイブ／C オブジェクト／未知ターゲットを混在させた場合、GNU Make はアーカイブ依存ファイルを
生成・読込し、レガシーオブジェクトのコンパイル前にレガシー scaninc 前提を復元します。同じ安全レジストリは
`expansion-modern-localization-profile-headroom-check` が使用する再帰純モダンローカライズプロファイル
ヘルパーにも適用されるため、サブ Make 間で無関係なアーカイブ依存再生成に落ちません。
`make expansion-modern-clean asm/arm.o` のような混在要求も同様で、純モダン目標は無関係 depfile 再生成を
避けつつ明示指定のレガシー非 C オブジェクトでは scaninc 鮮度を維持します。既知の非 C アセンブリ・MIDI・
banim オブジェクト台帳は depfile 側でのみ安全であり、モダンビルドの再帰 `NODEP=0` 準備では引き続き
それらの実 scaninc とアセット鮮度を維持し、C オブジェクト名（台帳と重複するものを含む）・任意の `.o` 名・
独自エイリアスが誤ってホスト／デフォルト走査抑止を得ることはありません。

**ABI 契約:** `MODERN_ABI=aapcs` が上記のすべてのリンク・ROM 生成・ランタイムゲートターゲット
（`expansion-modern-elf`、`-rom`、`-boot-check`、`-linker-check`、およびそれらに推移依存する
`-savefmt-check`/`-title-check`/`-debugtools-*-check`/`-budget`/`-budget-check`/`-relocs`/
`-overlay-audit`/`-shifted-check` 等すべて）でサポートされる唯一の選択肢です。いずれかに対して
`MODERN_ABI=apcs-gnu` を要求すると、壊れたリンクを静かに作る代わりに `modern.mk` で即座に失敗します
（`... requires MODERN_ABI=aapcs; ... apcs-gnu objects are incompatible with EABI5 newlib/libgcc`）—
`make -n expansion-modern-elf MODERN_CONFIG=debug MODERN_ABI=apcs-gnu`（ドライラン、レシピ実行前に
エラー発生）で自身で確認できます。`MODERN_ABI=apcs-gnu` を受理する**唯一**のターゲットは
クロス ABI 構造体レイアウト比較用のコンパイル専用 `expansion-modern-cohort`/`expansion-modern-all`
のみであり（[`docs/save_format.md`](../save_format.md#cross-compiler-persisted-struct-layout-compatibility) 参照）、
いずれもリンクしないため apcs-gnu オブジェクトがリンカへ渡ることはありません。

このページ上のすべての `make TARGET` 呼び出しは [`scripts/check_docs.py`](../../scripts/check_docs.py)
（`Makefile`/`modern.mk`/`generated_data.mk` の include グラフを静的解析する `parse_make_targets`/
`make_target_exists` — 詳細は
[`reports/issue17_documentation_audit.md`](../../reports/issue17_documentation_audit.md#stale-reference-and-command-existence-evidence)）
によって検証されるため、改名・削除されたターゲットはマージ前に `scripts/check_docs.py --check` で失敗します。
現在の作業ツリーに対するターゲット解決やオブジェクト数を自分で再現するには `make -n <target>`
（コンパイラを起動しないドライラン）または `make print-<VARIABLE>`（例：`make print-MODERN_COHORT_OBJECTS`）を
実行してください — いずれも ROM ビルドやネットワークアクセスは不要です。

### 高速（ROM 不要）コマンドとフル（ROM、任意で + libmGBA）コマンド

- **高速／ROM 不要**: `expansion-modern-toolchain-check`、`expansion-modern-cohort`、
  `expansion-modern-all`、`expansion-modern-elf`、
  `generated-data-validate`/`-generate`/`-check`/`-test`、
  `scripts.upstream_port scan`/`drift`/`report`、`scripts/artifact_guard.py`、
  各種 `python3 -m unittest discover -s .../tests`。
- **フル／ROM ビルドあり**: `expansion-modern-rom`（libmGBA 不要）、
  `make legacy`/`make fireemblem8.gba`（libmGBA 不要）、引数なしの既定 `make`/`make all`、
  `expansion-modern-boot-check`、`expansion-modern-linker-check`、
  `expansion-modern-debugtools-*-check`、`expansion-modern-savefmt-check`
  （この5つは libmGBA も必要）、および `scripts.upstream_port verify`。

### 統合 Build CI

開発反復中は変更対象に絞ったローカル検証を優先してください。チェックアウト不要の `event-identity`
検証器、ベース権威の `event-router`、モード別分類器チェックが7つの検証ワーカーとフェイルクローズの
`summary` ジョブ、および並列 Copilot レビューに先行します。メタデータ編集時はランナー実行の
`host-tests`/`build` 継続性アダプタが動作して正規 `summary` を維持し、チェックアウトや候補コードの
インポートなしにランナー所有ファイル `GITHUB_EVENT_PATH` の生編集 PR イベント、厳密な本文／タイトル専用
`changes` キー、および実際の値変更を独立検証します。同一所有者の 1 MiB 以下の通常イベントファイルのみを受理し、
追加 EOF バイトは最大1バイトのみ読み込み、巨大な本文／タイトル／変更 JSON を環境変数経由でコピーしません。
メタデータ `summary` は、信頼済みチェックアウト不要 Actions API 証明が過去実行を新しい順に厳密分類し、
確定的にメタデータ実行のみをスキップし、同一リポジトリ・PR 番号・権威ベース SHA・不変ヘッド SHA の
最新かつ確定的な完全 Build CI 実行の成功を確認した場合のみ成功します。その証明では安定した `total_count`、
単一ページでの `Link` 省略、非最終ページの厳密な `next`/`last` 関係、最終ページに `next` がないこと、
ページごとの厳密件数、安定した `workflow_id`、正の単調増加 `run_number`/`run_attempt`、現在実行の1件厳密観測を
要求し、2回目以降の認証付きリクエスト前のリダイレクトを拒否します。より新しい失敗・キャンセル・進行中・不正な
完全実行があれば過去の成功を無効化します。通常の `summary` が唯一の候補アテステーションであり、
`candidate_evidence` はメタデータ専用実行単体を引き続き不適格扱いとします。重いワーカー実行が抑止されるのは
解析済み本文／タイトル専用編集時のみであり、必須アダプタ2件と正規 summary 継続ジョブは固定の信頼済み
アテステーション／API 証明のために短時間ランナーを使用する場合があります。マージ後の `master` プッシュでは
完全な統合ゲートが再実行され、`build` に master 専用パッケージ化工程のみが追加されます。固有の CJK／フォント、
コーデック、設定／予算、アーカイブ証跡は Build 所有のモダンデバッグ／リリース、成果物、ドキュメント、
生成データ、ローカライズコマンドと並列実行されます。想定所要時間は約 35〜40 分であり、厳格な時間ゲートではありません。

正規の Build CI ゲートは `expansion-modern-linker-check` を `-j4` で実行します。戦闘アニメプロデューサは
置換オブジェクトをステージングする間も直前の完全オブジェクトを保持し、同一ディレクトリでのアトミック置換により
公開するため、並列リンカコンシューマが欠落や破損途中オブジェクトを観測することはありません。オブジェクト本体と
`.sym.o` サイドカーは世代ペアを構成し、サポート対象リンカコンシューマは双方を開く間同じ出力ロックを保持して、
個別置換の隙間ではなく完全な旧ペアまたは完全な新ペアのいずれかを観測します。
`TC-BUILD-BANIM-001` はこのプロデューサ／コンシューマ重なりを
`python3 -m unittest scripts.modernize.tests.test_arm_compressing_linker_lock -v` に対応付けており、
明示的な旧 delete-before-build 対照実験が修正前の入力欠落障害を保持する一方、ステージ出力と初回ビルド
アサーションが失敗／中断時の後始末と事前公開なし挙動を検証します。

## 設定サーフェス

完全な設定リファレンス（バージョン、ROM アイデンティティ、`MODERN_CONFIG`/`MODERN_ABI`/
`MODERN_ROM_SIZE`/`MODERN_TEXT_SHIFT`、設定アイデンティティフィンガープリント、およびセーブ互換性に
関係する項目・しない項目）は [`docs/config_identity.md`](../config_identity.md) にあり、ここでは
重複記載しません。永続的な機能／プロファイル選択には GNU Autoconf フロントエンド（`./configure --help`
ののち `make`）を使用し、単発ビルドには直接 Make 上書きも引き続き利用できます。

## トラブルシューティング

導入時のトラブルシューティング（sudo 不足、古い Arch パッケージ DB、既存ツールチェイン、再ビルド速度）は
[`docs/ja/quickstart.md`](quickstart.md#トラブルシューティング) に一元管理されています。
モダンツールチェインのコンパイル検証失敗や Homebrew の cask 対 formula の注意点は
[`docs/ja/quickstart.md`](quickstart.md#モダン-gcc-コンパイル専用オブジェクトコホート) で解説しています。

## マージ済みフレームワーク契約

Issue **#6**、**#10**、**#11**、**#13**、**#18** の実装は現在のソースツリーへマージ済みです。
これは Issue クローズ操作ではなく、各サーフェスは現行リファレンスおよび証跡レポートの範囲で定義されます。

- **#6 スターター機能:** `EXPANSION_MECHANICS_HOOKS`、`EXPANSION_MECHANICS_SAMPLE`、
  `EXPANSION_DANGER_OVERLAY_MENU`、`EXPANSION_STARTER_CONTENT` はすべてデフォルト `0` です。
  sample は hooks を要求し、starter content は hooks と `FE8_ITEM_ID_CAP>=0xCE` を要求します。
  メカニクスレジストリは型付きコールバック、8スロット、キー／ラベルのコピー保持、決定論的順序、明示的エラーコード、
  再入ガードを備えます。debug・release 双方で有効時およびデフォルト無効時のランタイム負例を実行し、コンテンツ
  プロファイルは現行 `scripts/upstream_port/verify.py` 手順の `modern-itemexpansion-check-debug` と
  `modern-itemexpansion-check-release` で検証されます。[`../starter_features.md`](../starter_features.md) 参照。
- **#10 型付き ID:** コミット済み DEFAULT とビルドローカル ACTIVE 契約、利用者棚卸し、モダン専用
  アイテム上限 `0xCE` パイロットがサポート対象であり、そのデバッグ／リリースランタイムコマンドは現行
  アップストリーム移植検証器の `modern-itemexpansion-check-debug` と `modern-itemexpansion-check-release` です。
  `modern-all-locales-all-features-profile` はパッチプロファイルを1回ビルドし必須マップメニュー演出シナリオを
  実行します。クラス／章／ユニット／キャラクターの枠拡張や暗黙のセーブ移行はありません。
  [`../id_space.md`](../id_space.md) 参照。
- **#11 デバッグツール:** リリース安全な設定ゲート、固定容量アクション API、タイトル／マップ／進撃準備入口、
  5種の有界ツール、スカラー診断がサポート対象です。完全デバッグ出力プロトコル、任意メモリエディタ、ROM 内対話型
  デバッガは主張しません。外部 ARM GDB は quickstart が導入する別個のサポート対象開発ツールです。
  [`../debugtools.md`](../debugtools.md) 参照。
- **#13 ランタイムハーネス:** 決定論的 JSON シナリオ／フィンガープリント、`GBA_PLAYTEST_HOST_ONLY=1`、
  タイムアウト／リトライ／来歴ポリシー、実 ROM 検証がサポート対象です。CI マトリクスは Ubuntu + `arm-none-eabi`
  のみであり、macOS/Homebrew は CI 証跡ではなく文書化されたローカルサポートです。
- **#18 ローカライズ:** 追記専用ロケール／メッセージ ID、英語と生成 `qps-ploc`、ビルド設定／派生定義、
  リゾルバ／キャッシュ、独立チェックサム付き設定、セーブ形式／エポック 2 移行優先順位、初回起動選択／修復、
  設定画面およびソフトリセット永続化、ソース／リンカ予算、ホスト／デバッグ／リリース／シフト／セーブの
  ランタイムマトリクスがサポート対象です。予約ロケールスロットにカタログ内容はなく、疑似ロケールは翻訳ではありません。
  [`../localization.md`](../localization.md) および [`../save_format.md`](../save_format.md) 参照。
- **#42 型付き AoE:** 固定容量の形状／フィルタ対象選定、決定論的効果実行、共通のアイテム／行動／AI 経路レジストリ、
  明示的な経験値／アニメ／イベント／AI／セーブ契約、およびデフォルトオフのプロジェクト中立な範囲回復リファレンスが
  モダン AAPCS ビルドでサポートされます。[`../aoe.md`](../aoe.md) 参照。

アーカイブ agbcc 経路はこれら拡張機能に対して明示的かつデフォルト専用に留まります。モダン出力の正当性は
原作 ROM バイト一致ではなく、リンク／起動／ランタイム挙動で判定されます。

## テスター向け手順

[`TC-CORE-009`](../test-cases/core-framework.md#tc-core-009-reproduce-default-release-from-a-successful-build-ci-run)
では、成功した Build CI の URL／ヘッド SHA をローカル再現したデフォルト AAPCS リリースへ結び付け、
ヘッダを検証し、その再現物を issue #49 の公開最大 BPS 成果物と区別する手順を定めています。

## 将来のバージョンリリース作業 (issue #9)

現在のツリーにはリリース自動化、セマンティックバージョン／タグ／変更履歴契約、バージョン付き成果物公開、
および下流アップデータは存在しません。[`../release-migration-template.md`](../release-migration-template.md) は
未記入の将来用ひな形であり、現行リリース手順ではありません。
