# Fire Emblem 8 Expansion へのコントリビューションガイド

🌐 [English](../../CONTRIBUTING.md) | **日本語** | [简体中文](../zh-Hans/CONTRIBUTING.md)

このプロジェクトのデフォルトかつサポート対象のコントリビューション経路は
**モダン `arm-none-eabi` GCC/AAPCS フレームワーク**です。従来の agbcc ベース
デコンパイルワークフローは明示的な**アーカイブ**経路として保持されています —
本ドキュメント末尾の「アーカイブ／デコンパイル作業」節および完全ガイド
[`docs/ja/archival-decomp.md`](archival-decomp.md) を参照してください。

作業に入る前のアーキテクチャ把握には [`docs/ja/architecture.md`](architecture.md)
および [ドキュメント完全目次](README.md) を参照してください。

新しい機能要求やバグ修正に取り組む際、Copilot CLI コントリビューターは
[`SKILL.md`](../../.github/skills/development-workflow/SKILL.md) にあるプロジェクト固有の
`/development-workflow` スキルを呼び出してください。同スキルが機能分類、
バグ再現・原因切り分け、変更ゲート判断、依存関係／競合追跡、ローカル IDA/Ghidra/GDB と
参照リソース選定、自動ランタイム証跡、客観的証跡完備時の自律マージ、および
エージェントが検証できない基準に対する厳密な保留境界を一元管理します。機能要求および
バグ修正では、一般的なレビュー・クローズ記述と競合するあらゆる箇所で同スキルが優先され、
人手によるレビューや承認は不要です。

## 1. 準備

1. [GitHub](https://github.com/) のアカウントをお持ちでない場合は登録します。
2. `fireemblem8-expansion` 本体へ変更を貢献する場合はリポジトリをフォークしてクローンし、
   サブモジュールを取得します（独自のゲームや改造 ROM プロジェクトを始める場合は、フォークではなく
   **[Use this template](https://github.com/laqieer/fireemblem8-expansion/generate)**
   からリポジトリを作成してください —
   [`docs/ja/quickstart.md`](quickstart.md#テンプレートから独自プロジェクトを開始する) 参照）。
   ```bash
   git submodule update --init --recursive
   ```
3. クイックスタートを実行して動作するモダンビルドを構築します。
   ```bash
   ./scripts/quickstart.sh
   ```
   フラグとトラブルシューティングは [`docs/ja/quickstart.md`](quickstart.md)、
   サポート対象ホスト／ツールチェインは [`docs/ja/framework-support.md`](framework-support.md)
   を参照してください。
4. `config.mk` および [`docs/config_identity.md`](../config_identity.md) を確認します。
   デフォルトは英語のみ・issue #6 スターターフラグ全オフです。永続的で検証済みの
   機能／プロファイル選択には `./configure --help` を使用し、単発ビルドには直接
   `make VAR=value` 上書きも引き続き利用できます。

### ローカル解析ツールと MCP トラブルシューティング

逆アセンブル／デコンパイルには IDA Pro/IDALib CLI または IDA MCP を優先します。
Ghidra/PyGhidra CLI はクロスチェック・フォールバック・バッチ解析向けに引き続き
利用できますが、並列プロセスごとに別々のプロジェクトを使用してください。共有プロジェクトを
使うローカル Ghidra stdio MCP 構成は廃止されました。同一プロジェクトに対して Copilot セッションごとに
サーバーを起動すると Ghidra のプロジェクトロックで競合するためです。Claude と Copilot で
別プロジェクトに分けても複数の Copilot セッション同士は分離されません。これは当該構成の制約であり、
Ghidra MCP の HTTP トランスポートが複数クライアントに対応できないという主張ではありません。
ツールのアンインストールや新たな共有 HTTP サービスの構築は不要です。

ローカルサーバーの管理は `copilot mcp list` と `copilot mcp remove ghidra`、または
対話セッション内の `/mcp` で行い、IDA エントリは変更せず維持してください。ユーザー MCP 設定は
マシンローカルでありリポジトリ成果物ではありません。既存セッションは生成済み設定スナップショットを
保持している場合があるため、削除を反映するにはセッションを再起動してください。

`Failed to register MCP configuration watches: Too many open files (os error
24)` はサーバー並列性の問題が確定する前段階、設定ウォッチャー登録時に発生します。
Linux では、失敗プロセスのオープンファイル上限（`/proc/<pid>/limits`）と記述子数
（`/proc/<pid>/fd`）、およびユーザー単位の inotify インスタンス上限
（`/proc/sys/fs/inotify/max_user_instances`）の双方を確認してください。inotify 記述子は
`anon_inode:inotify` として表示され、カウント時に角括弧を前提としないでください。
計測値は時点スナップショットであり、アクセス不能プロセスが欠落したり複製記述子を含んだり
する場合があります。オープンファイル上限が大きくても inotify 枯渇は否定されません。
枯渇リソースを特定せずに無関係なセッションを終了したりシステム上限を変更したりせず、
サーバー削除のみでウォッチャーエラー修正の証明とみなさないでください。

**TC-TOOLS-MCP-001** ([#285](https://github.com/laqieer/fireemblem8-expansion/issues/285)):
IDA と共有プロジェクト Ghidra サーバーを含むローカル設定から非公開の事前スナップショットを
保存し、`ghidra` のみを削除して解析済み設定を比較します。期待結果は `ghidra` エントリがなく
IDA エントリが同一であることです。既定ユーザー設定では次を実行します。

```bash
(
set -eu
before=$(mktemp)
trap 'rm -f -- "$before"' EXIT
trap 'exit 1' HUP INT TERM
cp "$HOME/.copilot/mcp-config.json" "$before"
copilot mcp remove ghidra
python3 -c 'import json, sys; before, after = [json.load(open(path))["mcpServers"] for path in sys.argv[1:]]; assert "ghidra" in before; assert "ghidra" not in after; assert before["ida"] == after["ida"]' "$before" "$HOME/.copilot/mcp-config.json"
)
```

スナップショットには資格情報が含まれ得るため非公開に保ち、決してコミット・公開しないでください。
サブシェルはスナップショット作成／コピーや削除が失敗すると停止し、終了時または捕捉可能割込時に
自動清掃しますが、SIGKILL や電源断ではトラップが実行されないため中断後に残存スナップショットが
あれば手動削除してください。JSON キー順序はこの検査に影響しませんが、IDA エントリの変更や
欠落は失敗になります。新しいプロセスで `copilot mcp list` を実行し、IDA が維持され Ghidra が
消えていることを確認し、設定スナップショットを使う既存セッションを再起動してください。
削除前設定が負例対照であり、ロック再現のためだけに実プロジェクトへ競合サーバーを起動しないでください。
これは設定選択の検証であり、IDA ランタイム接続性やウォッチャー枯渇からの復旧検証ではありません。
Ghidra のインストール本体とプロジェクトは一切変更されません。フレームワーク機能の依存関係、競合、
セーブ互換性、ROM/RAM、生成データ、ローカライズへの変更もありません。

## 2. 変更種別を選ぶ

| 変更種別 | 対象場所 | 主なコマンド |
| --- | --- | --- |
| **コンテンツ作成**（キャラクター、クラス、アイテム、支援、第2章スライス） | `src/data/*.json` | `make generated-data-validate`, `make generated-data-generate`, `make generated-data-test` — [`docs/ja/generated_data_tutorial.md`](generated_data_tutorial.md) 参照 |
| **スターターコンテンツ／メカニクス／QoL** | `src/data/items_expansion.json`、`src/`/`include/` 配下の型付きコールバック | [`docs/ja/starter_features.md`](starter_features.md) の依存安全プロファイルとマトリクスを参照 |
| **ローカライズ** | `texts/expansion/registry.json`, `texts/expansion/catalog.<locale>.json` | `make localization-validate`, `make localization-generate`, `make localization-test` — [`docs/ja/localization.md`](localization.md) 参照 |
| **共通テキスト生成** | `scripts/texttools/textprocess.py`, `texts/` | `python3 -m unittest scripts.texttools.tests.test_textprocess_publication -v` — アトミックなファイル単位公開と並行読取証跡は [`docs/text_generation.md`](../text_generation.md) 参照 |
| **C／ランタイムコード**（モダンフレームワーク） | `src/`, `include/` | `make expansion-modern-toolchain-check`, `make expansion-modern-cohort` (または `-all`), `make expansion-modern-elf`, `make expansion-modern-rom`, `make expansion-modern-boot-check` — [`docs/ja/quickstart.md`](quickstart.md) 参照 |
| **ドキュメント** | `README*.md`, `CONTRIBUTING.md`, `docs/*.md`, `docs/{ja,zh-Hans}/*.md`, `docs/i18n/*.json` | `docs/i18n/manifest.json` 登録文書は `en`・`ja`・`zh-Hans` を同時更新し、`python3 scripts/docs_i18n.py --check --check-diff origin/master` と `python3 scripts/check_docs.py --check --check-examples` を実行 — [`docs/ja/multilingual_docs.md`](multilingual_docs.md) 参照 |
| **アップストリーム移植追跡** | `config/upstream-port-state.json`（CLI 経由のみ） | `python3 -m scripts.upstream_port scan/drift/report/update-state/verify` — [`docs/upstream-porting.md`](../upstream-porting.md) 参照 |
| **アーカイブ／バイト一致デコンパイル** | `asm/`, `src/`（agbcc 一致） | `make legacy` — [`docs/ja/archival-decomp.md`](archival-decomp.md) 参照 |

## 3. 高速チェック（ROM 不要、最初に実行）

```bash
python3 scripts/artifact_guard.py --revision HEAD
make generated-data-validate
python3 -m unittest discover -s scripts/artifact_guard_tests -p 'test_*.py'
python3 -m unittest discover -s scripts/modernize/tests -v          # modern build/config/save-format host tests
GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v
python3 -m unittest discover -s scripts/localization/tests -p 'test_*.py' -v
python3 -m unittest discover -s scripts/docs_check_tests -v
python3 scripts/check_docs.py --check --check-examples
python3 -m scripts.upstream_port scan                               # only if your change touches upstream-port tracking
```

`scripts/modernize/tests` と `tools/gba-playtest/tests` は `./build_tools.sh` と
`git submodule update --init --recursive` の実行済みを前提とします（quickstart が両方実施します）。
環境依存テストの一部（補助ツール未ビルドや `pkg-config` メタデータ欠如の libmGBA バックエンド等）は
不完全環境で黙ってスキップせず対処可能なエラーを返します — 各テストの診断に従ってください。

ワークフローパイロットのスキーマテストはさらに、Linux x86_64（glibc >= 2.17）上で所有・固定された
CPython 3.12 環境を使用します。必要に応じてディストリビューションの `python3-venv` パッケージを導入し、
ソースルートから次を実行してください。

```bash
/usr/bin/python3 -I scripts/host_python.py create
build/host-python/bin/python3 -I scripts/workflow_pilot/isolated_launcher.py reporter-tests
```

ブートストラップは既存ターゲットを拒否し、すべての wheel のハッシュを検証し、`build/host-python`
内部にのみ導入します。システム Python や `pip --user` を代替にしないでください。レポーターは `-I` を
維持するためユーザーサイトパッケージで依存関係を満たすことはできません。詳細は
[ホスト Python セットアップおよび清掃手順](../workflow-pilot.md#isolated-host-python-dependencies) と
[テストケース](../test-cases/workflow-governance.md#tc-workflow-host-python-deps-001-bootstrap-isolated-schema-test-dependencies)
を参照してください。

### 有界独立レビュー

高リスク／大規模変更では、初回リモートレビュー前に実装者・コーディネータとは別の所有者が
1回の新規読み取り専用レビューを実施します。妥当な指摘には1行パッチの繰り返しではなく
ソース根拠に基づく完全な兄弟ファミリー横断修正で応じます。1・2回目の修正要求は有界ハンドオフを
生成し、3回目は保留ラウンド／ヘッドに紐づくアーキテクチャ決定が下るまで新たな局所作業と適格性を
保留します。既存コミットは引き続き割り当てブランチへ不適格 WIP として即時公開され、すべての最終ゲートが
必須のまま残ります。

[レビューファミリー契約](../workflow-pilot.md#sibling-family-review-convergence) と
[テストケース](../test-cases/workflow-governance.md#tc-workflow-review-family-001-expand-valid-findings-across-complete-sibling-families)
を使用してください。既存ケース結合は同一機能 PR 内でレビューでき、ブローカー・署名サービス・
保護インストールは不要です。

## 4. 完全検証ポリシー

開発反復中は変更コードに直結する高速チェックと該当する1つの ROM プロファイルのみを実行します。
Pull Request 候補は並列動作する必須 Build CI と Copilot レビューでゲートされ、両方クリーンになれば
そのままマージします。マージにより `master` 上で拡張 Build CI が自動起動します。

PR と master の Build 実行はいずれも `host-tests`、`workflow-pilot-tests`、`build`、
`extended-host-tests`、`ownership-probe-tests`、`game-localization-tests`、`legacy` を並列実行し、
秒単位のフェイルクローズな `summary` で合流します。master ではさらに `build` 内の master 専用ステップで
既存リリース ROM をパッケージ化します。成果物・ドキュメント・生成データ・ローカライズ・クロスウォーク・
生クロージャ・モダンデバッグ／リリースランタイム証跡はそれぞれ指定 Build 所有者で実行され、重複した
Matrix 経路は存在しません。レビュー先行候補のフル実行は文書化された手動ディスパッチを使用します。
所要時間は最遅ワーカーとランナー空き状況に依存するため、実測時間を納品証跡として使用してください。
ブランチ保護／ルールセットは独立したセキュリティ／レビューコンテキストを維持しつつ本ワークフローの
正規 `host-tests`、`build`、`summary` コンテキストを必須化します。メタデータのみの PR 編集では、
`host-tests`/`build` でチェックアウト不要の信頼済み継続性アテステーションのみを実行して必須コンテキストを
緑に保ち、他5ワーカーはプラットフォームスキップ、`summary` は後続メタデータ継続実行へ進み、候補適格性は
現行全ワーカーを含む直近の完全 Build CI 成功に束縛されます。分割前の過去フル実行は継続性を承認できません。

マージ後 Build が失敗した場合は、該当 `master` 変更を即座に前方修正またはリバートします。
その失敗は該当 Issue のクローズと `make remote-completion-check` をブロックしますが、無関係な独立 PR は
ブロックしません。

固定アップストリーム移植検証器は `python3 -m scripts.upstream_port verify --dry-run --jobs 2` で
現行 master の Build CI コマンド一覧を表示します。変更が起動・セーブ・ゲームプレイ挙動に影響し得る場合は
`tools/gba-playtest` シナリオ証跡（シナリオ・環境・コマンド・結果）も記録してください —
[`docs/ja/issue-resolution-policy.md`](issue-resolution-policy.md#issue-クローズの証跡) 参照。

## 5. Pull Request を Issue 単位に保つ

独立した Issue ごとに1つの専用ブランチと PR を作成します。ファイル・Discussion・マイルストーン・
リリース計画を共有しているという理由だけで複数の独立 Issue を1つの PR にまとめないでください。
複数 Issue にまたがる施策の追跡には依存グラフとチェックリストを持つアンブレラ Issue または Discussion を
使用し、アンブレラ実装 PR は作らないでください。

独立 Issue のブランチは `master` から直接切ります。子 Issue をスタックするのは親の未マージコードや
契約が本当に必要な場合のみです。非ルート PR には `Depends on #...`、直近のベースブランチ、スタック位置、
既知の依存先を記載し、各層をそのベース上でビルド・テスト可能に保ちます。親が開いている間は子を直近の親ベースに
保ち、そこで厳密ヘッド Build CI と Copilot レビューを実行します。親ヘッドが変わったら通常のマージコミットで
親を子へ取り込み、子専用差分を再検証して子ゲートを再実行します。親のみのプッシュでは子の `pull_request` イベントは
発火せず、子ヘッド更新で必要な `synchronize` イベントが発火します。CI 起動目的だけで子を一時的に `master` へ
付け替えたり開閉したりしてスタックを偽装しないでください。マージは下から順に行い、必須の親より先に子を
マージしないでください。親マージ後は子を1回だけ `master` へ付け替え、差分に子 Issue のみが含まれることを
確認し、発生する `pull_request` `edited` イベントで新しい厳密ヘッド Build CI を起動し、候補ベース／ツリー証跡が
変わったため Copilot レビューも再実行してください。`edited` イベント単体は十分な証跡ではなく、Build が
`pull_request.head.sha` に束縛され、子専用差分検証と全ゲート通過が依然必須です。

1つの Issue の実装・テスト・ドキュメント・生成出力・移行・来歴証跡は同一 PR にまとめ、未完成層を残す
ファイル種別や行数による機械分割は行わないでください。1つの要求に独立納品可能な複数契約が含まれる場合は
先に明示的な依存サブ Issue を作成し、各サブ Issue が独自のブランチ・確定契約・PR・検証・マージ・
マージ後 Build 検証・Issue クローズ・`make remote-completion-check` を持ちます。

### アンブレラおよびスタック運用の具体例

Discussion `#100` が3つの採択済み Issue を追跡しているとします。

| Issue | ブランチと PR ベース | 関係 | マージ順 |
| --- | --- | --- | --- |
| `#101` ドキュメント検索 | `feat/101-doc-search`, base `master` | 独立ルート | 自身のゲート通過後いつでも |
| `#102` 型付きレジストリ | `feat/102-registry`, base `master` | 独立ルート | `#103` より前 |
| `#103` レジストリ利用セレクタ | `feat/103-selector`, base `feat/102-registry` | `Depends on #102` とその PR | `#102` の後 |

Discussion `#100` は3つの PR へのリンクと完了状態を保持しますが、アンブレラ実装 PR は持ちません。
PR `#101` と `#102` は共通ガイドを編集しても独立です。PR `#103` は `#102` マージまで `master` 上で
ビルドできないため真の子 PR です。親が開いている間は PR `#103` を `feat/102-registry` ベースに保ち、
その正当ベース上で厳密ヘッド Build CI と Copilot レビューを実行し、CI 起動目的だけで `master` へ
切り替えないでください。`feat/102-registry` に追加コミットが入ったら更新親を `feat/103-selector` へ
マージし、発生する `synchronize` イベントで新しい親ツリーに対する厳密ヘッド Build CI とレビューを
再実行します。リポジトリのマージコミット方針で `#102` をマージした後、`gh pr edit <child-pr-number> --base master`
で1回だけベースを付け替え、`git diff master...feat/103-selector` を確認し、結果の `pull_request`
`edited` イベントで新たな厳密ヘッド Build CI を起動し、候補ベース／ツリー証跡変更に伴い Copilot レビューも
再実行します。ワークフローは変更されていない子の `pull_request.head.sha` に束縛されたままであり、
edited イベントは差分検証やゲート成功を代替しません。マージ後は自動 master Build で同一統合証跡を
再実行させ、3つの Issue すべてが独立マージ・`master` 検証・クローズされて初めて Discussion `#100` を完了します。

### レビュー規模の事前確認

レビュー依頼前に、直近のベース、変更ファイル、追加行数、削除行数、総変更行数を記録します。

```bash
base_ref=master # or the genuine parent branch for a stacked child
git diff --name-only "$base_ref"...HEAD
git diff --numstat "$base_ref"...HEAD
git diff --shortstat "$base_ref"...HEAD
```

GitHub Copilot レビューの 20,000 行上限は目標ではなく厳格な天井です。到達する見込みなら事前に
計画を見直してください。独立契約は独立 Issue に分け、1つの Issue 内の独立納品可能部分は明示的な
依存サブ Issue にします。必須テスト・生成証跡・移行・ドキュメント・来歴は実装と一緒に保ちます。

例外は本当に分割不可能な単一 Issue のみ認められます。より小さい完全契約が存在しない理由、
完全な変更ファイル・差分規模、および代替の自動検証・領域別レビュー証跡を記録してください。
例外によって独立 Issue を結合したり人手承認を要求したりすることはできません。通常ライフサイクルは
`git` と `gh` のみを使用し、Graphite や Git Town 等のスタック補助サービスは任意であり必須ではありません。

## 6. 機能要求またはバグ報告の起票

[`.github/ISSUE_TEMPLATE/`](../../.github/ISSUE_TEMPLATE/) の構造化フォームを使用してください。

- **機能要求**では、詳細な機能説明、要求理由、再利用ユースケース、依存関係／競合レビュー、
  設定・互換性影響、受入基準、明示的非目標、および少なくとも1つのテスター向けケース案が必要です。
- **バグ報告**では、厳密なコミット、詳細なビルド構成と環境、決定論的再現手順、期待挙動対実際挙動、
  修正後の回帰ケース案、およびゲームスクリーンショットが必要です。失敗ログ／フィンガープリントを
  保持し、使用した場合は GDB/IDA/Ghidra 証跡を添えてください。回帰ケースは決定論的再現を代替せず補完します。

一般コントリビューター向けの空 Issue は無効化されているため、質問や初期設計検討には
リンクされた Discussions ページを利用してください。

## 7. テスター向けケースの記述

採択された全機能要求および確認済み全バグ修正は、実装前に安定したテスター向けケースを少なくとも1つ
確定します。ケース ID は無断で振り直したり再利用したりせず、`TC-SAVE-001` のような可読形式を
使います。正規インデックスカタログと網羅ガードは
[issue #54](https://github.com/laqieer/fireemblem8-expansion/issues/54) で追跡されています。
定着までは別レジストリを作らず、起票 Issue と該当機能／バグ文書へ提案 ID と完全手順を記載します。

各ケースには次を明記します。

- 関連 Issue と安定ケース ID
- 正確なサポート対象設定／プロファイルまたは任意のダウンロード可能成果物
- 前提条件、クリーン開始状態、およびリセット／清掃要件
- 番号付きの操作／入力と観測可能な期待結果
- デフォルト／無効または修正前の負例対照、または該当しない理由
- 依存関係、競合、機能間相互作用、セーブ互換性前提
- 各アサーションを網羅する決定論的ホスト／ROM テスト・コマンド・シナリオ、または厳密な手動限定理由
- 既知の制限と非サポート構成

テスター手順と自動証跡は相補的です。ユニットテストや `tools/gba-playtest` シナリオが全項目を
検証していても人間向け手順を保持し、テスターが自動化コードを逆解析せずに済むようにしてください。
逆に決定論的結果はすべて自動化し、記述手順だけを証明扱いしないでください。手動判断は自動検証が
困難な視覚・音声・UX 基準に厳密限定されます。その基準が重要かつ未検証の場合は、包括レビュー依頼ではなく
その正確な保留項目を明記して PR と Issue を開いたままにします。

ケースは文書化されたソースプロファイルから実行可能でなければなりません。ダウンロード可能成果物や
統合成果物は併記できても唯一の手段にはできません。PR 証跡では実行したケース ID、定義／カタログリンク、
正確なプロファイル／成果物、環境、正負の実測結果、相互作用／セーブ前提、および自動化結果または
厳密な手動限定理由を記録してください。

### 実行可能な手動テストハンドオフ

正規の機械可読プロトコルは
[`.github/manual-testing-handoff.json`](../../.github/manual-testing-handoff.json) にあります。
その適格性・成果物プレビュー・起動・保留・完了・キュー各項目に厳密従ってください。これは人手レビューゲートでは
なく、決定論的基準は引き続き自動化が必要です。識別された両方の非計装成果物ロールには、決定論的エミュレータ
スクリーンショットまたは同期エミュレータ A/V 証跡が必要です。GitHub 関連オープン PR 探索が起動対象を
決定し、完了処理はクローズ済み・置換済み PR を含む全ラベル付き項目を清掃しつつ、独立所有権が残る場合のみ
担当者を保持します。各ハンドオフコメントには厳密な `@laqieer` メンション、空でない番号付き手順一覧、
真のマージ／クローズ保留を含みます。対応が必要な各 Issue と関連オープン PR はそれぞれ安定ケース ID、
完全 Git SHA、成果物パスと SHA-256 値、空でない環境・状態・期待・判断フィールドを持つ型付きコメントペイロードを
備えます。清掃および自動再開には、元のケース ID とコミットに一致する実測結果および GitHub 証跡リンクを備えた
項目ごとの完了コメントが必要です。清掃を許可するのは承認結果のみであり、却下結果は両保留と要対応状態を
維持します。証跡は同一リポジトリの Issue／PR コメント、レビューコメント、ワークフロー実行／成果物、
コミット固定 blob、または GitHub 添付ファイルへのリンクである必要があり、単なる Issue や PR ページは不可です。
正例と対照のパス＋SHA-256 アイデンティティは異ならなければなりません。承認清掃では全オープン PR の現行
GitHub ヘッドが起動コメントのコミットと一致していることも必要で、ヘッド変更時は新規証跡が必要です。
担当保持には空でない独立所有理由が必要であり、却下証跡ではラベル・担当者・保留・要対応状態が維持されます。

- **適格性:** 重要な視覚・音声・UX 基準であり、自動化が信頼できないことを要求します。
- **起動:** 起票 Issue と各オープン実装 PR に `waiting-for-manual-testing` を付与し、`laqieer` を
  アサインして各コメントで `@laqieer` にメンションします。
- **保留:** 手動基準のためマージと Issue クローズをブロックします。
- **完了:** 承認証跡の後に起票 Issue と全ラベル付き実装 PR から `waiting-for-manual-testing` を外し、
  独立所有がない限り一時 `laqieer` アサインを外して、厳密候補ゲートと自律マージを再開します。

要対応キューは
  [`repo:laqieer/fireemblem8-expansion is:open assignee:laqieer label:"waiting-for-manual-testing"`](https://github.com/laqieer/fireemblem8-expansion/issues?q=repo%3Alaqieer%2Ffireemblem8-expansion+is%3Aopen+assignee%3Alaqieer+label%3A%22waiting-for-manual-testing%22)
です。起票 Issue 単独で出現してよいのは独立した GitHub 関連探索でオープン実装 PR が見つからない場合のみであり、
それ以外は発見されたすべてのオープン PR が同一契約に従います。空のキューは定期通知もコメントも生成しません。

ソース完結のライフサイクル手順は
[`TC-WORKFLOW-MANUAL-HANDOFF-001`](../test-cases/workflow-governance.md#tc-workflow-manual-handoff-001-surface-actionable-manual-testing-and-resume-automatically)
にあります。

## 8. 回帰起票前のデバッグ

リリース安全なデバッグ機能には [`docs/ja/debugtools.md`](debugtools.md)、決定論的シナリオ／
フィンガープリント診断には [`docs/ja/gba-playtest.md`](gba-playtest.md) を使用してください。
不一致を消すためだけに審査済みフィンガープリントを更新せず、失敗出力を保持して原因を特定し、
正当なオラクル変更がある場合のみ文書化してください。ライブのソースレベルデバッグでは、デバッガ証跡に
依拠する前に `make expansion-modern-gdb-smoke` を実行し、mGBA リモートサーバー経由で ARM GDB が
モダンデバッグ ROM を制御できることを実証してください。

## 9. PR 来歴と納品

クローズ前に PR／Issue へ記録すべき一般 Wave 0 ガバナンス基準は
[`docs/ja/issue-resolution-policy.md`](issue-resolution-policy.md) に記載されています。
機能要求とバグ修正では一般的なレビュー・クローズ記述と競合する箇所すべてで `/development-workflow` が
優先されます。要点は以下のとおりです。

- WIP／チェックポイントを含むすべての新規タスクコミットは即座にオーナー権限でプッシュし、レビュー・
  追加検証・CI・まとめ処理のためにローカルへ溜め込まないでください。実装エージェントはプッシュせず
  厳密コミットを即時ハンドオフします。他者や他エージェントの重複作業を防ぐため、専用 PR（未完時は
  ドラフト）と正規証跡コメントに Issue・ブランチ／ヘッド・所有者・範囲・状態・残作業・ブロッカーを
  明示してください。永続化は受理や完了を意味せず、最終品質ゲートはすべて維持し、プッシュ失敗は明示的に
  報告します。正規の [公開プロトコル](../../.github/skills/development-workflow/SKILL.md#immediate-publication-and-visible-work) と
  [テストケース](../test-cases/workflow-governance.md#tc-workflow-immediate-push-001-publish-new-commits-immediately-and-expose-wip-ownership)
  に従ってください。
- Issue クローズは機械可読スキーマではなく、PR／Issue スレッドへ記録された証跡（確定範囲、実行コマンドと
  結果、該当時のランタイム／プレイテスト証跡）に基づく判断です。機能要求とバグ修正では証跡完備時に
  プロジェクトスキルが自律マージとクローズを許可し、人手レビューや承認は不要です。
- [`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md) の確定契約形式を
  使用します。変化するコマンド結果・テスター観測・レビュー規模計測・候補 SHA・ワークフロー／レビュー ID・
  完了状態は [`docs/workflow-pilot.md`](../workflow-pilot.md#build-event-classification-and-candidate-evidence)
  の定めどおり単一の正規コメントをインプレース更新して記録し、そのマーカーを PR 本文やテンプレートへ
  コピーしないでください。
- 候補プッシュ前に安定した PR タイトル／本文を確定し、厳密ヘッドのフル Build が動作している間は
  タイトル／本文を凍結して正規証跡コメントのみ更新してください。後からの修正にはリポジトリの隔離された
  `pr-metadata edit` ヘルパーを使用します（既定経路はアクティブなフル Build との競合を回避して延期）。
  必須修正には空でない理由と、同一 SHA フル Build 成功後の確認コメント束縛 `pr-metadata reconcile`
  実行が必要です。返却された intent／confirmation コメント ID を保持してください。追記専用のオーナー投稿ペアと
  メタデータ固有 GitHub バージョンが呼び出し側データや可変ローカル台帳より権威を持ちます。ヘルパーは
  これらトランザクションコメントを編集・削除せず、フル Build のキャンセル／ディスパッチも行いません —
  [`docs/workflow-pilot.md`](../workflow-pilot.md#safe-pull-request-metadata-ordering) 参照。
- `reports/baseline/`、`tools/gba-playtest/fingerprints/`、`scripts/shiftcheck/tas/fingerprint.lua` は
  審査済みオラクルです。PR 本文には確定ベースライン／フィンガープリント計画のみを残し、候補が実際に
  オラクルを変更する場合は正確な変更内容・根拠・独立検証を上記の単一正規マーク付きコメントへ記録してください。
- `python3 scripts/artifact_guard.py --revision HEAD` は追跡対象の ROM/ELF/セーブ/ステートセーブ/
  パッチ/生成圧縮アセットを拒否する構造検査であり、**法的・著作権クリアランスではありません** —
  [`docs/ja/project-governance.md`](project-governance.md#著作権と来歴) 参照。

**初めて Pull Request を作成されますか？** 無料シリーズ
[How to Contribute to an Open Source Project on GitHub](https://egghead.io/series/how-to-contribute-to-an-open-source-project-on-github)
で基礎を学べます。

## アーカイブ／デコンパイル作業

変更内容が（サポート対象のモダンフレームワークではなく）原作 ROM とのバイト一致デコンパイル作業である場合は、
アーカイブ agbcc 経路を使用してください。

```bash
make legacy -j$(nproc)
```

完全なデコンパイルチュートリアル、規約、導入手順、関連アセット抽出リファレンスは
[`docs/ja/archival-decomp.md`](archival-decomp.md) にまとめられています — 同文書は拡張リリース向けには
明示的に非サポートと位置づけられており、デフォルトフレームワーク経路の指針として扱わないでください。
