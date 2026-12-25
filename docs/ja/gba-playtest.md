# GBA ヘッドレスプレイテスト・フィンガープリント

🌐 [English](../../tools/gba-playtest/README.md) | **日本語** | [简体中文](../zh-Hans/gba-playtest.md)

## mGBA デバッグレジスタログの取得

独立した実コア取得を行うには、`capture` または `verify` を実行する前に書き込み可能なファイルパスを
`GBA_PLAYTEST_LOG_CAPTURE` に設定してください。libmGBA バックエンドは通常のログコールバックを
タブ区切りのカテゴリ・レベル・メッセージ行としてそのファイルへ記録します。未設定の場合は何も出力しません。
Issue #68 の `tools/gba-playtest/run_debuglog_checks.py` はこの境界を使い、デバッグ ROM では
`FE8LOG ready` の mGBA メッセージが 1 件出力され、リリース ROM では出力されないことを検証します。
システム一時ディレクトリへの書き込みを禁止する環境でコマンドを実行する場合は、`TMPDIR` に
リポジトリ内のビルドディレクトリを指定してください。

`tools/gba-playtest/gba_playtest.py` は厳密な JSON 入力シナリオを libmGBA 上で再生し、名前付きの
フレームバッファ／RAM チェックポイントを取得して決定論的な JSON を出力します。ROM バイト列や
リンクアドレスが正当に変化した場合に挙動を比較することが目的です。すべての取得結果には、
SHA-1・バイトサイズ・ヘッダタイトル・ヘッダゲームコードといった機械可読な ROM 来歴が紐づけられます。
バックエンドはハッシュ計算対象と同一の不変な一時 ROM コピーを実行するため、ハッシュ計算とロードパスの
競合を防ぎます。取得出力には常にこの診断用アイデンティティが含まれます。挙動検証では ROM アイデンティティを
比較しないため、behavior ポリシーの期待ベースラインではこれを省略できますが、exact-ROM 検証では依然として必須です。

このツールはセーブファイル・スクリーンショット・ステートセーブを読み込みません。フレームバッファハッシュは
正規化された 24 ビット RGB バイト列（アルファ／パディングおよびホストのエンディアンを除外）に対する
FNV-1a-64 です。小型 C バックエンドはコマンド実行ごとに一時ディレクトリへコンパイルされるため、
エミュレータ生成バイナリが作業ツリーに残ることはありません。コンパイラ・pkg-config・エミュレータの各プロセスには
有界タイムアウトと対処可能な診断メッセージが設定されています。`--retries N`（既定 0、つまり 1 回のみ実行）は
最大 `N` 回の追加再試行を許可し、指定値にかかわらず上限は `MAX_RETRIES_CAP`（5）に制限され、
一時的なホストのスケジューリング／負荷要因になり得るプロセス**タイムアウト**のみに適用されます。
非ゼロ終了コード、不正な形式のバックエンド／コンパイラ診断出力、またはフィンガープリント不一致は
決定論的な結果であり、本ツールのどのコードパスでも再試行されません。これらを再試行すると、再現可能な
本当の不具合が間欠的なフレークのように隠蔽されてしまいます。再試行されたすべての試行（最終試行だけでなく）は
試行番号付きで stderr に出力されるため、後続試行が成功した場合でも不安定なタイムアウトは常に可視化されます。

## 依存関係

解析・シリアライズ・診断・ホストテストには Python 3.10+ で十分です。
取得・検証には追加で C コンパイラと libmGBA 開発ファイルが必要です。

Linux (Debian/Ubuntu):

```sh
sudo apt-get install build-essential libmgba-dev
python3 tools/gba-playtest/gba_playtest.py backend-check
```

macOS (Homebrew):

```sh
brew install pkg-config mgba
python3 tools/gba-playtest/gba_playtest.py backend-check
```

libmGBA またはコンパイラが利用できない場合、`capture`、`verify`、`backend-check` はインストール案内付きの
診断メッセージとともに終了コード 2 で失敗します。サイレントに成功することはありません。スキップが許されるテストは
バックエンド統合ユニットテストのみであり、そのスキップ理由にもバックエンド診断情報が含まれます。

## コマンド

```sh
# Host tests (no ROM and no libmGBA needed, except the explicit integration test)
python3 -m unittest discover -s tools/gba-playtest/tests -v

# Same suite, explicitly host-only: every ROM-dependent live-integration test
# skips by mode, regardless of which ROMs exist in the worktree (see
# "Host-only test mode" below). This is the exact CI `host-tests` command.
GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v

# Capture sorted, reproducible JSON
python3 tools/gba-playtest/gba_playtest.py capture \
  --rom fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/boot.json \
  --output build/boot-capture.json

# Replay and compare every checkpoint/hash/probe
python3 tools/gba-playtest/gba_playtest.py verify \
  --rom fireemblem8.gba \
  --scenario tools/gba-playtest/scenarios/boot.json \
  --expected tools/gba-playtest/fingerprints/boot.json

# Explicit behavior comparison: report the candidate ROM identity, while an
# older baseline identity is shown when the expected file retains one.
python3 tools/gba-playtest/gba_playtest.py verify \
  --policy behavior \
  --rom candidate.gba \
  --scenario tools/gba-playtest/scenarios/boot.json \
  --expected tools/gba-playtest/fingerprints/boot.json

# Run a finite, normal-fidelity seed batch. The specification declares the
# profile/configuration, explicit writable seed binding, and semantic metrics.
python3 tools/gba-playtest/autoplay_batch.py run \
  --rom fireemblem8.gba --elf fireemblem8.elf \
  --scenario build/my-bounded-scenario.json \
  --specification build/my-batch-specification.json \
  --seeds 1,2,3 --max-jobs 3 \
  --max-frames 18001 --max-turns 3 --max-actions 62 \
  --output build/autoplay-batches/my-report.json

# Compare two immutable reports without rewriting either input.
python3 tools/gba-playtest/autoplay_batch.py compare \
  --baseline build/autoplay-batches/baseline.json \
  --candidate build/autoplay-batches/candidate.json \
  --output build/autoplay-batches/comparison.json
```

`tools/gba-playtest/gba_playtest.py` では、終了コード 0 は取得・検証・`backend-check` の成功、1 は有効な検証で
フィンガープリントが一致しなかった場合、2 は不正入力・依存不足・バックエンド／セットアップ失敗を意味します。
検証失敗時の診断出力には、正確な JSON パス・期待値・実測値が示されます。

### 有界オートプレイ・バッチレポート

`tools/gba-playtest/autoplay_batch.py` は issue #91 の `TC-AUTOPLAY-BATCH-001` 向けホスト専用コレクタです。
最大 256 個の重複しない uint32 値からなる有限かつ明示的な `--seeds` リスト、1〜16 の `--max-jobs`、および
3 つすべての正の実行上限を受け付けます。各上限は選択したスキーマバージョン 2 の `run_until` シナリオと厳密に
一致する必要があります。バージョン 3 およびすべての `execution_profile` は拒否されます。このコレクタは
通常フィデリティのスキーマバージョン 2 実行のみを受け付けます。不正なスキーマ／プロファイル、ターン／アクション上限の
欠落、またはより緩い CLI 指定値は、バックエンドのコンパイルやエミュレータ起動の前に拒否されます。

必須の仕様ファイルはバージョン付き JSON です。構成と戦略プロファイル名を宣言し、`"fidelity": "normal"` を要求し、
書き込み可能な EWRAM/IWRAM のシード注入バインディング、正規化された解決済み数値アドレス、および注入フレームを
宣言します。1/2/4 バイト書き込み範囲全体が書き込み可能なワーク RAM 内に収まり、フレームは正規シナリオ上限より
小さい必要があります。ランナーは新しい libmGBA 起動後にその位置だけへ各シードを書き込みます。シードを単なるラベルとして
扱ったり、未知の RNG 状態を暗黙に書き換えたりすることはありません。すべてのシードはバックエンド準備前に宣言済みプローブ幅へ
収まる必要があります。汎用 `gba_playtest.capture` も固定フレームシナリオに対する `ScheduledWrite` を、
プランのシリアライズやバックエンド起動より前に拒否します。スケジュール書き込みプラン形式は有界 run-until 専用です。
`backend_path` および `sram_output` までの既存の位置引数順序は維持され、バッチ専用の `scheduled_write` と
`work_dir` オプションが末尾に追加されています。終端チェックポイントには、選択したメトリクスが使用するすべての
セマンティックプローブを宣言しなければなりません。インポートされたメトリクス定義は正規化された解決済みアドレスと
サイズを保持し、複数のメトリクスが意図的に同一プローブを共有する場合でも、終端チェックポイントの 1 つのプローブに
一致する必要があります。仕様またはインポート済みレポートには、終端／フレーム／ターン／アクションメトリクス、
陣営カウントメトリクス、イベント結果メトリクスを各 1 つずつ、さらに EXP／アイテム／リソース差分メトリクスをちょうど
1 つ含めなければなりません。サポートされるメトリクス種別は、これらの型付き値、陣営／グループ別の生存・離脱人数、
選択された加入／村／宝箱イベントの結果、および構成された EXP／アイテム／リソースグループの差分を網羅します。
未知のメトリクス種別、必須種別の欠落または重複、あるいは未記録プローブは実行前に失敗します。各陣営・イベント・
差分定義には 1〜64 件のソート済み一意レコードが含まれます。インポートされた生存・離脱数および差分値は、宣言された
1/2/4 バイトプローブの範囲内に収まらなければなりません。

`autoplay_batch.py run` はすべてのシードが成功した場合のみ 0 を返し、少なくとも 1 件の終端失敗または実行失敗を含む
有効なレポートを公開できた場合は 1 を、セットアップ・入力・検証・シリアライズ・出力公開のいずれかで失敗した場合は
2 を返します。`autoplay_batch.py compare` はセマンティック差異がある場合を含め有効な比較を完了したときに 0 を返し、
不正なレポート・パス衝突・書き込み／公開失敗に対しては 2 を返します。

EXP／アイテム／リソースメトリクスは終端スナップショットではなく符号付き差分です。現在のフォーマット 7 プランを
出力する前に、`run_batch` は意図的なシンボル／リテラル差分エイリアスを数値 `(address, size)` で解決・重複排除します。
バックエンドは重複してシリアライズされたベースラインレコードを拒否し、宣言された各ペアをシードフレームの入力および
シード書き込み直前（したがって正規フレーム 0 フィクスチャではリセット直後）に 1 回読み取り、終端チェックポイントで
同じペアを再度読み取ります。`ScheduledWrite` 経由で直接渡された重複ベースライン項目もバックエンド起動前に拒否されます。
各レポートエントリは符号なし幅制限付きの `baseline` と `terminal` 観測値、およびそのプローブ幅に対して
`[-max, +max]` の範囲に収まる符号付き `delta = terminal - baseline` を保持します。フォーマット 7 は
フォーマット 6 の入力レコードを維持しつつ、フレーム・解決済みアドレス・サイズ・観測値を含む必須の
`SEED_WRITE_APPLIED` 応答を 1 件追加します。パーサーはすべてのベースラインプローブの後かつ最初の終端レコードより前に
一致する応答がちょうど 1 件あることを要求します。バックエンドは入力互換性のためだけにフォーマット 6 プランも引き続き受け付けます。

レポートは `format_version: 2`、ソート済みオブジェクトキー、ソート済み数値シードレコード、完全な ROM／構成／
シナリオ／プロファイル／シードバインディング／上限の来歴、ならびに正規化されたシナリオ意味論および仕様／メトリクス定義全体に
対する SHA-256 アイデンティティを使用します。比較レポートは来歴フィールドの差分を列挙するため、表示名やバージョンが同じでも
挙動定義が異なる 2 つの入力が同一実験として扱われることはありません。インラインチェックポイントのプローブ期待値も
その有無を含めて正規化シナリオ意味論の一部です。レポート読み込み時は比較の前に、入れ子になったすべての来歴・ROM・終端・
メトリクス・集計・実行値を検証します。`success` および `terminal_failure` レコードには、シード・ステータス・ROM 来歴・
終端・メトリクスのみが厳密に含まれます。明示的な `execution_failure` 例外は、信頼できる終端／メトリクス観測値を
得られなかったため、シード・ステータス・安定したエラー文言・ROM 来歴のみを含みます。ストールや上限到達などの非成功終端も
レポートに残り、`run` の終了コードは 1 になります。実行失敗テキストは安定した `PlaytestError`、要求された ROM ベース名、
およびシナリオ文脈を保持しつつ、ランダムな `gba-playtest-*`／バックエンド作業ディレクトリパスのみを固定プレースホルダへ
置換することで、対処可能な入力文脈を隠すことなく直列／並列実行のバイト同一性を維持します。インポート済みレポートは
1〜256 件の昇順一意シードを含みます。来歴の上限値は正規シナリオの必須フレーム／ターン／アクション上限と厳密に等しく、
終端カウンタは宣言済みプローブを使用し、終端値およびメトリクス値はそれら上限を超えてはなりません。バッチレポートの
ターン／アクションアドレスは解決済み数値リテラルとして保存されるため、`gPlaySt+0x10` のようなシンボル指定シナリオでも
同一の実行時アイデンティティとして検証されます。インポートされた目的失敗は事前宣言されている必要があり、ストールには
構成済みのストール検出が必要、`max_frames` は最終有界フレームで発生しなければならず、`max_turns`/`max_actions` は
対応する上限に達していなければなりません。また `engine_stall` フレームはバックエンドが発出し得る最早フレームに一致するよう、
構成済みの `max_unchanged_frames` 以上でなければなりません。直列実行と並列実行はいずれもスケジューリング／タイミング情報を
JSON から除外するため、同一入力からバイト単位で同一のレポートが生成されます。サマリーには個別レコードを省略せずに、
決定論的な終端理由別件数およびメトリクスごとの値分布が追加されます。

出力先は Git 無視対象の `build/` 配下に新規作成されるファイルでなければなりません。存在しないルートや
そこへ解決されるシンボリックリンクを含め、`build/` 自体はディレクトリ作成前に拒否されます。既存パスや並行実行中の兄弟予約との
衝突は上書きではなくエラーとなり、解決前に字句レベルの存在確認を行うため、リンク切れ出力シンボリックリンクも破壊せず
拒否されます。ランナーはワーカー起動前に共有バックエンドを 1 つコンパイルします。コンパイラ・libmGBA・バックエンドビルドなど
全体のセットアップ失敗はシードレコードなしで終了コード 2 を返す一方、個別シードの実行失敗は公開レポート内に保持され
終了コード 1 を返します。出力は排他作成した同一ディレクトリ内のステージングファイルへ書き出してフラッシュし、すべての実行・
検証・シリアライズが成功した後にのみ、既存ファイルを破壊しないハードリンクで未存在の出力先へ配置してディレクトリを
fsync します。失敗時はこの実行が作成したステージング／リンクのみを削除し、無関係な競合先ファイルには一切触れません。
バッチモードは `--sram-image` を拒否するため、書き込み可能なセーブフィクスチャが再利用されることはありません。`compare` は
厳密に検証された 2 つのレポートを読み込み、来歴・追加／削除シード・終端・メトリクス変化を含む第 3 の新規ファイルを書き出します。
更新／リフレッシュモードはなく、どちらの入力レポートも書き換えません。比較結果は観測された差異のみを記述し、統計的・難易度・
バランス上の結論は下しません。

最新の承認済み issue #91 アーキテクチャ引き継ぎ修正が当初の Issue 本文に優先します。高速フィデリティ（#88）は任意の
統合先であり、この初期コレクタの依存関係やサポート対象モードではありません。このバッチ契約は意図的に通常フィデリティの
スキーマバージョン 2 に固定されています。

### ベースライン更新ポリシー

リポジトリにチェックインされたフィンガープリント（`--expected`）は審査済みのオラクルであり、`verify` 自身が書き出し・
上書き・自動更新できる出力ではありません。成功時・失敗時を問わず `verify --write-baseline` のようなフラグはこのツールの
どこにも存在しません（`tools/gba-playtest/tests/test_baseline_no_autorefresh.py` を参照）。ベースラインの更新は
人間が明示的に `capture -o <path>` を実行し、その変更ファイルに対して通常のレビュー付きコミット手続きを踏むことのみに
限定されます。これは `docs/issue-resolution-policy.md` の「ベースラインおよびフィンガープリント審査」と一致しており、
不一致は黙ってフィンガープリントを再生成する合図ではなく挙動変化を調査すべきシグナルです。更新したフィンガープリントを
コミットする前に、変更されたチェックポイント、旧／新ハッシュ・プローブ値、および意味的な理由をコミット／PR に記録してください
（本ハーネスにおける「フィンガープリント取得は明示的でなければならない」契約）。

### 検証ポリシー

`verify` の既定値は `--policy exact-rom` です。これが安全な回帰テストポリシーであり、ROM の SHA-1・サイズ・タイトル・
ゲームコード・シナリオアイデンティティ・ハッシュ・プローブがすべて一致しなければなりません。したがって誤った ROM を
テストした場合は即座に不一致として失敗します。

`--policy behavior` は明示的なベースライン対候補の移行比較モードです。ROM 来歴の違いを意図的に許容しつつ、
シナリオ／チェックポイントの挙動を比較します。このモードの期待ベースラインでは未使用となる `"rom"` オブジェクトを
省略でき、診断出力はそのベースラインアイデンティティ省略を明示したうえで常に取得した候補アイデンティティを表示します。
ROM バイト変化が想定される場合にのみ使用してください。取得時のアイデンティティ報告が暗黙に無効化されることはありません。
後続の検証ポリシーにかかわらず、取得 JSON には常に `"rom"` 配下に ROM 来歴が含まれます。固定フレームシナリオは
スキーマバージョン 1 を使用し、exact-ROM 期待フィンガープリントはフォーマットバージョン 2 で有効な来歴を要求します。
有界セマンティック run-until シナリオはスキーマバージョン 2 およびフィンガープリントフォーマットバージョン 3 を使用し、
型付きの終端結果 1 件とその動的チェックポイントフレームを含みます。

## ホスト専用テストモード

`GBA_PLAYTEST_HOST_ONLY=1` はこのテストスイートをホスト専用にする唯一の公開スイッチです。ROM 依存テストを
実行するか否かを決めるのはこの変数だけであり、ビルド成果物の有無・鮮度・内容によって切り替わることは決してありません。

```sh
# Exactly what CI `host-tests` (and the first gate of
# `scripts/upstream_port/verify.py`) runs: fast, deterministic and
# artifact-independent.
GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover -s tools/gba-playtest/tests -v
```

* **ホスト専用モード**: すべての Category B（実機統合）テストは、作業ツリーにデバッグ／リリース／レガシー ROM が
  すべて存在していても、さらには並行ビルドによって実行途中で ROM が出現した場合であっても、ROM／ELF／セーブ成果物を
  開く・stat する・ハッシュ化する・libmGBA へ渡す**前に**明示的な `unittest.SkipTest` を送出します。Category A テスト
  （シナリオ／スキーマ解析、ジェネレータ、構成、セーブ／移行フィクスチャ、タイムアウト、再試行ポリシー、決定論的ソート済み
  JSON 出力、来歴／診断、ホストコンパイル済み debugtools ドライバ、および自作 homebrew libmGBA バックエンド統合）は
  すべて引き続き実行されます。スイート全体を一括スキップする仕組みではありません。
* **通常モード**（変数未設定、または `0`/`false`/`no`/`off`）: 従来と同じ挙動です。ROM がビルド済みであれば
  実機シナリオがそれに対して実行され、未ビルドであれば従来どおりスキップします。ローカルのランタイムデバッグには影響しません。
* 認識されない値（例：`GBA_PLAYTEST_HOST_ONLY=maybe`）は暗黙に実機統合へフォールバックせず、対処可能なエラーで拒否されます。

理由：`build/` は Git 管理外かつユーザー所有のディレクトリであるため、「ROM ファイルが存在するか」で実機実行を切り替えると、
*ホスト*レーンがローカル成果物のタイミングに依存してしまいます。クリーンなチェックアウトではスキップする一方、古い ROM や
並行再ビルド中の ROM が残る作業ツリーでは実機取得が走ってしまい、テスト対象コミットと無関係なフィンガープリント失敗を
報告していました（特に後続ゲートがまさにそれら成果物を書き換える `python3 -m scripts.upstream_port verify --jobs 2` で
顕著でした）。実機／ランタイムカバレッジは ROM ゲートである `make expansion-modern-linker-check` および
`make expansion-modern-itemexpansion-check`（build.yml の `build` ジョブおよび対応する `verify` ゲート）が所有し、
自らビルドした ROM をそのまま起動するため、ホストレーンでの場当たり的な実機実行を取り除いてもカバレッジは一切失われません。
どちらのモードでもフィンガープリント更新や `clean` は伴いません。

各テストモジュールの分類、実機 TestCase クラスのレジストリ、および強制テストは `tools/gba-playtest/tests/host_mode.py` と
`tools/gba-playtest/tests/test_host_only_mode.py` に置かれています。新しい実機テストを追加する場合は、リポジトリの ROM
または ELF パスを `host_mode` 経由で取得し、クラスを登録し、実機成果物ガードを使用する必要があります。デフォルト以外の
ビルドルートを使う場合は、`build_root` 経由でプロジェクトスコープのルート（選択時は `projects/<project>/<profile>` を含む）を
`modern_rom` と `modern_elf` に渡してください。所有権検査は既存のファイル相対リポジトリルート式および直接エイリアスを、
既存のヘルパー検査や一時／homebrew 検査と併せて認識します。汎用的な Python 解析器ではなく、より広いヘルパー由来形式は
#405 で別途追跡されています。

## シナリオ形式

シナリオは 1 つの厳密な JSON オブジェクトです。未知のフィールド、重複 JSON キー、重複または順序不正なフレーム範囲、
重複チェックポイント／プローブ、不正な期待値、および無効なキー名／アドレス名はすべてエラーとなります。

```json
{
  "schema_version": 1,
  "name": "example",
  "description": "Optional human context.",
  "frames": [
    {"start": 90, "end": 95, "keys": ["A", "RIGHT"]},
    {"start": 150, "end": 155, "keys": ["START"]}
  ],
  "checkpoints": [
    {
      "name": "after-input",
      "frame": 180,
      "framebuffer": true,
      "expected_framebuffer_hash": "fnv1a64-rgb24:0123456789abcdef",
      "probes": []
    }
  ]
}
```

フレーム範囲は両端を含みます。`keys` はその範囲で押し続ける完全なキー状態を表します。キーは `start` で押下され、
`end` の後に解放されます。範囲の隙間はすべてのキーを離した状態です。有効なキー名は `A`、`B`、`SELECT`、`START`、
`RIGHT`、`LEFT`、`UP`、`DOWN`、`R`、`L` です。フレーム N では入力が適用され、1 フレーム実行された後、フレーム N の
チェックポイントが取得されます。

プローブは EWRAM（`0x02000000`〜`0x0203ffff`）または IWRAM（`0x03000000`〜`0x03007fff`）内のアラインされた
1・2・4 バイトを指定できます。アドレス文字列は 8 桁の 16 進数、または `gExpansionLanguageMenuProbe+0x04` のような
有界 ELF バインディングを使用できます。シンボルプローブの取得／検証実行には `--elf` が必須です。`--nm` で使用する
ツールを明示指定でき、構成済みフォールバックとして `MODERN_NM` と `MODERN_TOOLCHAIN_ROOT` が参照されます。
バックエンドプランには解決済み RAM アドレスが渡されますが、取得されたフィンガープリントにはシンボル式が保持されます。
そのため再リンクで実行アドレスが変わっても、シナリオやフィンガープリントの意味論を書き換える必要はありません。
任意のプローブ値は小文字・固定幅のリトルエンディアン整数表記です。任意のインライン期待値を指定すると取得時点で即座に
失敗しますが、通常の回帰検証では別ファイルのチェックイン済みフィンガープリントを使用します。対象とするコンパイラ／リンカ移行の
もとでアドレスと意味が安定している、文書化されたセマンティック状態のみをプローブしてください。任意の領域先頭ワード、
アロケータのスクラッチ領域、再配置されるポインタは有効な挙動オラクルではありません。起動／タイトルシナリオは意図的に
フレームバッファのみのチェックポイントを使用しています。ソース生成統合フィクスチャが `0x02000000` を使っているのは、
自身の文書化プログラムが明示的にそこへ KEYINPUT をミラーリングしているためだけです。

無効化されたスキーマ準拠スタブでは、追加で `"disabled": true` と空でない `"blocker"` を使用します。チェックポイントを
持たないことも許されますが、取得処理はこれらを明示的に拒否します。

スキーマバージョン 1 とそのフォーマットバージョン 2 フィンガープリントは変更されていません。既存の固定フレームファイルは
移行不要であり、これまでと同じプランおよびフィンガープリント構造を生成します。

### 有界セマンティック run-until スキーマ バージョン 2

スキーマバージョン 2 では、固定の `checkpoints` 配列が 1 つの有界 `run_until` プロファイルと 1 つの終端チェックポイント
テンプレートに置き換わります。

```json
{
  "schema_version": 2,
  "name": "bounded-example",
  "frames": [
    {"start": 90, "end": 95, "keys": ["SELECT", "START", "R"]}
  ],
  "run_until": {
    "max_frames": 18001,
    "terminal_conditions": [
      {
        "reason": "success",
        "all": [
          {
            "address": "gExpansionAutoplayTelemetry+0x04",
            "size": 4,
            "operator": "eq",
            "value": "0x00000003"
          }
        ]
      },
      {
        "reason": "objective_failure",
        "all": [
          {
            "address": "gExpansionAutoplayTelemetry+0x04",
            "size": 4,
            "operator": "eq",
            "value": "0x00000004"
          }
        ]
      }
    ],
    "stall": {
      "max_unchanged_frames": 1800,
      "progress": {
        "address": "gExpansionAutoplayTelemetry+0x18",
        "size": 4
      },
      "work_expected": {
        "address": "gExpansionAutoplayTelemetry+0x04",
        "size": 4,
        "operator": "eq",
        "value": "0x00000002"
      }
    },
    "turn_limit": {
      "maximum": 3,
      "address": "gPlaySt+0x10",
      "size": 2
    },
    "action_limit": {
      "maximum": 62,
      "address": "gExpansionAutoplayTelemetry+0x18",
      "size": 4
    },
    "checkpoint": {
      "name": "semantic-terminal",
      "framebuffer": false,
      "probes": [
        {"address": "gExpansionAutoplayTelemetry+0x18", "size": 4}
      ]
    }
  }
}
```

`max_frames` は無条件の正のフレーム数です。値 N は最大で 0 始まりのフレーム 0 から N-1 までを実行し、すべての入力範囲は
N より前に終了している必要があります。終端チェックポイントには意図的に固定の `frame` を記述せず、バックエンドが最初の
終端フレームでちょうど 1 回だけ取得します。

各終端条件は、チェックポイントと同じ有界 1/2/4 バイトのリテラルまたは ELF シンボルプローブに対する符号なし比較の
論理積（`all`）です。演算子は `eq`、`ne`、`lt`、`le`、`gt`、`ge` で、値は小文字固定幅の 16 進文字列です。
`success` 定義はちょうど 1 つ必須です。`objective_failure` と `controller_exhausted` 定義は任意です。
重複した述語／理由、論理積として成立不可能な条件、または互いに重複し得る 2 つの終端定義は ROM 実行前に拒否されます。
また、宣言されたターン／アクション上限によって静的に到達不能となる success 定義もパーサーが拒否します。

`turn_limit` と `action_limit` は任意の名前付きセマンティックカウンタです。正の `maximum` は明示的な終端条件の
後に評価されるため、カウンタ上限ちょうどで観測された成功は成功のまま扱われます。`stall` は任意であり、ROM が提供する
単調増加の進捗エポックと個別の `work_expected` 比較を要求します。作業が期待されている間にエポックが連続して変化しなかった
遷移だけが `max_unchanged_frames` に加算されます。防衛／待機目標では作業非期待を報告することで、静止していてもストールと
誤認されません。エポックの逆行はいずれも決定論的なバックエンドエラーとなり、終端結果へ丸め込まれることはありません。

終端優先順位は、明示的条件、`engine_stall`、`max_turns`、`max_actions`、最後に `max_frames` です。次の安定した理由の
うちちょうど 1 つが出力されます。

- `success` - 定義された成功状態が観測可能になった。
- `objective_failure` - ROM が定義された敗北／失敗状態を報告した。
- `controller_exhausted` - 明示的な ROM テレメトリが合法手なしを報告した。
- `engine_stall` - 作業が期待されている間に単調進捗エポックが停止した。
- `max_frames`、`max_turns`、または `max_actions` - 対応するハード上限に先に到達した。

run-until 取得ではフィンガープリントフォーマットバージョン 3 を使用します。通常のシナリオおよび ROM 来歴を保持し、
ちょうど 1 つのチェックポイントを含み、さらに `terminal.reason`、`terminal.frame`、およびプローブ形式の
`terminal.turn` と `terminal.actions` 値（カウンタ未設定時は `null`）を追加します。チェックポイントのフレームは
終端フレームと一致しなければなりません。behavior ポリシー検証では、チェックポイントデータに加えてこの型付き終端レコードも
比較します。

これら 7 つの理由はいずれもホストプロセスタイムアウトではなく決定論的なセマンティック結果です。1 つのフィンガープリントを返し、
再試行されることはありません。`--retries` は引き続き一時的なコンパイラ／pkg-config／バックエンドプロセスのタイムアウトのみに
適用され、目的失敗・コントローラ枯渇・ストール・上限到達を成功に変えることはできません。

### 高速フィデリティ・スキーマ バージョン 3

Issue #88 は有界 run-until シナリオに厳密な `execution_profile`（`normal-fidelity` または `accelerated-fidelity`）を
追加します。スキーマ v1/v2 入力およびフィンガープリント形式は変更されません。どちらのプロファイルも選択された全フレームを
同一の `core->runFrame()` 経路で実行し、エンジン・Proc・イベント・戦闘・移動・カメラ・トラップ・フェーズ・コントローラ・
セーブ処理のいずれもスキップできません。

高速プロファイルには明示的な `play_state_config` バインディングと `config_apply_frame` が 1 組あります。そのフレームでは、
使い捨ての libmGBA コア内部で既存の `gPlaySt.config` ゲーム速度ビットおよび `BANIM_PRESENTATION_POLICY_OFF` が選択する
アニメーション設定のみが適用されます。バインディングはアラインされた書き込み可能な EWRAM/IWRAM ワードでなければならず、
ROM・VRAM・パレット・OAM・SRAM バインディングは拒否されます。またバックエンドは読み戻し値が要求値と一致することを検証してから
`PROFILE` を出力します。外部フォーマット 4 フィンガープリントは、速度有効・アニメーション OFF・無関係な全ビット不変という
`config_before` に対する厳密に同一の変換を符号化しなければなりません。通常フィデリティは構成書き込みを受け付けません。
このプロファイルはさらに空でない `trace` 配列（通常の 1/2/4 バイトセマンティックプローブ）を持ち、入力順序によって
フィンガープリント形状が変わらないようバインディングとサイズで正規化されます。バックエンドはフレーム 0 で初期全量
スナップショットを出力し、以降はセマンティック変化が生じたときだけ追加スナップショットを出力します。外部フォーマット 4
フィンガープリントはその初期スナップショットを保持し、後続スナップショットのフレーム番号が狭義単調増加であり、各スナップショットが
512 プローブ以下かつ全体で 450,000 レコード上限以内に収まる必要があります。これにより、ホストの実経過時間を挙動オラクルにせず
アクション／RNG 順序を保持できます。専用の高速検証用テスト ROM のみがコミット境界で初回観測状態および以降の有界な順序付き
コマンド／スロット C／カウンタ／名前付き目的フラグ遷移を追記し、終端チェックポイントが全レコードを比較してオーバーフローを
拒否します。エンドポイントはアクティブな青・赤・緑ユニットスロットを対象とします。宣言されたフレーム上限とトレースプローブ数の
積は 450,000 レコードを超えてはならず、バックエンド標準出力およびホストのトレース取得メモリを上界で制限します。

スキーマ v3 はプランフォーマット 5 およびフィンガープリントフォーマット 4 を使用します。フォーマット 5 はフレームバッファの
確保・描画を維持しつつチェックポイントフラグを 1 つ追加します。セマンティック専用チェックポイントが `framebuffer: false` の場合、
未使用の全画面ハッシュは計算も出力も行いません。領域／ピクセル取得には引き続き `framebuffer: true` が必要です。フォーマット 4
フィンガープリントは、通常の ROM 来歴・終端理由／カウンタ・終端セマンティックチェックポイントを保持しつつ、プロファイル適用詳細と
順序付きトレースを記録します。

再現可能なフォーカス検証コマンドは次のとおりです。

```sh
make expansion-modern-autoplay-accelerated-fidelity-check \
  MODERN_CONFIG=debug MODERN_ABI=aapcs
```

このコマンドはデバッグ ROM の隣に Git 無視対象のベンチマーク JSON を出力します。レポートには libmGBA バージョン、ホスト／
ランナー情報、ソースコミット、ROM 来歴／構成、エミュレート済みフレーム数、および 3 回の実時間サンプルが記録されます。
検証済みの第 2 章フィクスチャでは、通常フィデリティ 17,135 フレーム・高速フィデリティ 16,869 フレーム（266 フレーム削減）で
固定されており、実時間サンプルは参考証跡のみです。ペア比較器は ROM 来歴・終端セマンティック状態・順序付きトレース・RNG 値・
ユニット状態／アイテム・フラグ／目的結果・ターン／アクションカウンタの一致を要求し、トレース摂動を与えた負例テストは失敗しなければ
なりません。同一プロファイルの反復取得では終端およびトレースフレームを含むフォーマット 4 フィンガープリント全体を比較し、
フォーマット 4 検証は終端後のプロファイル適用やトレースフレームを拒否します。高速ランタイムは単に設定ビットが一致するだけでなく、
既存の演出ポリシー境界が `BANIM_PRESENTATION_POLICY_OFF` を返すことも検証します。既存のベンチマーク成果物は取得前に削除され、
すべてのセマンティック・再現性・固定フレーム検証が通過した後にのみ新しいレポートがアトミックに公開されます。描画・音声・
タイミングに関するテストケースは引き続き通常フィデリティシナリオで実行されます。

## 初期カバレッジと制限事項

`boot.json` は無入力の初期起動取得です。`title-progression.json` は `scripts/shiftcheck/mgba_oracle.c` と同じ決定論的な
6 フレーム A/START タップ方式を採用しており、クレジット表示は `tools/gba-playtest/backend.c` に保持されています。モダン GCC は
最適化によって後続タイトルアニメーションのタイミングが変わるため、構成別の `title-progression-modern-{debug,release}.json`
フィンガープリントを使用します。シフトリンクされたビルドは自身の構成に対応するベースラインと一致する必要があります。
レガシーフィンガープリントは、プロジェクトチェックサム `c25b145e37456171ada4b0d440bf88a19f4d509f` のベースライン ROM から
libmGBA 0.10.2 で取得したものです。モダンタイトルフィンガープリントはデバッグ／リリース ROM の来歴を直接記録します。
描画ピクセルを変えるエミュレータバージョン変更は意図的にフィンガープリント差分として報告され、黙って正規化するのではなく
レビューされるべきです。`tools/gba-playtest/tests/homebrew_fixture.py` は一時ディレクトリに小型の自作 homebrew ROM を生成し、
未押下／A 押下／解放フレーム、ピクセル、およびセマンティック RAM 値を取得および両検証ポリシーで検証します。リポジトリに
コミットされているのはジェネレータのソースコードのみです。

### 決定論的ランタイムシナリオのカバレッジ（issue #13）

以下の全シナリオはコミット済みのステートセーブ／セーブファイルを使わずクリーン起動から到達します。フレームバッファ以外の
「到達」主張はすべてフレームバッファ類似度のみに頼らず、当該ビルド自身のシンボルテーブルまたは文書化された構造体オフセットから
導出したセマンティックプローブ（EWRAM/SRAM フィールド、または SRAM 全体ハッシュ）によって証明されます。

| シナリオ | 証明する内容 | 構成 |
| --- | --- | --- |
| `boot.json` | 初期起動の進行 | debug + release（behavior ポリシー） |
| `title-progression.json` | タイトル／イントロ／メニューの進行 | debug + release |
| `new-game.json` | 通常のセーブメニュー新規ゲーム作成：New Game → Easy → 最初の空きスロット。前後の SRAM 全体ハッシュにより実際の `SaveMenuWriteNewGame`/`WriteGameSave` 系の書き込み発生を証明し、`gPlaySt.chapterIndex`/`faction` プローブで作成されたゲームが序章（`CHAPTER_L_PROLOGUE`、プレイヤーフェーズ）から開始することを確認 | debug + release |
| `debugtools-hub-modern-{debug,release}.json` (issue #11) | デバッグ専用「Fast Boot: Chapter 2」ランチャーによる決定論的なクリーン起動からの章／マップ**到達**：再配置非依存のカーソル／フェーズ／Proc 状態／ハブ回数セマンティックプローブ、スロット別 `struct Unit.state` フィールド、およびフィクスチャシード済みの安定した SRAM 全体ハッシュにより、実第 2 章マップの操作可能な初回安定プレイヤーフェーズ到達を証明（ユニットの `pCharacterData` ROM ポインタはオラクルとして使用しない）。リリースミラーではハブ／ランチャーがコンパイル除外され不活性であることを証明 | debug（実機）/ release（負例） |
| `debugtools-map-hub-modern-{debug,release}.json` (issue #11) | マップフェーズのデバッグハブへ到達でき、閉じた後も実第 2 章マップが本当に操作可能なまま残ること | debug（実機）/ release（負例） |
| `debugtools-{prep,timer}-*` (issue #11) | その他のデバッグツールホットキー／診断挙動およびリリース不活性負例 — `docs/debugtools.md` を参照 | ファイルごとに debug + release |
| `debugtools-selector-{chapter,skirmish}-modern-debug.json` + `debugtools-selector-modern-release.json` (issue #123) | メタデータ由来の ID-4 セレクタ：タイトルからの第 4 章要求と実マップからの第 4 章遭遇戦要求がセッション清掃後にちょうど 1 回消費され、操作可能な進撃準備／マップ状態へ到達し、同一の SRAM 全体ハッシュを保つこと。同一入力のリリースミラーでは全セレクタプローブがゼロのまま維持される | debug（2 つの実機経路）/ release（負例） |
| `savecompat-current.json` / `savecompat-dialog-back.json` / `savecompat-erase.json` | すべての `SaveCompatState` 値にわたるセーブ互換分類、非破壊の「戻る」、および確認済み「消去」 | debug + release |
| `savesuspend-resume-modern-debug.json` | 書き込み → ソフトリセット → 再読み込みの完全ラウンドトリップ：通常のマップメニュー **Suspend**、実ソフトリセットキー入力、および `ReadSuspendSave()` 経由の **Resume** を行い、`gPlaySt.chapterIndex`/`faction`/カーソルとユニットアイテムプローブにより（先行オートセーブではなく）手動中断した正確な状態が復元されることを証明 | debug のみ（デバッグ専用第 2 章ランチャーに依存） |
| `combat.json` (issue #13) | セレクタの既定第 4 章ターゲットが明示的な `L+A` 互換要求経由で章固有のスクリプト戦闘 `FIGHT` に到達し、本物の戦闘エンジン（`Event3F_ScriptBattle`、`EV_CMD_SCRIPT_BATTLE`）で解決されること：対象敵 `gUnitArrayRed[0]` は満タン HP で生存（`maxHP` `0x0202eba6` と `curHP` `0x0202eba7` がともに `15`）、解決する SCRIPT_BATTLE フレームで `maxHP` は `15` のまま `curHP` が `15 -> 0` へ遷移し、その後 `pCharacterData`（`0x0202eb94`）がヌル `0x00000000`（撃破）へクリアされる — 非ゼロポインタ・フレームバッファ・タイミングではなく、再配置非依存のセマンティック HP スカラーとヌルフィールド指標で証明 | debug のみ（セレクタ互換第 4 章起動） |
| `save-load.json` (issue #13) | 通常（中断ではない）ゲームセーブの書き込み＋読み込み：SaveMenu New Game → スロット 0 書き込み、実 A+B+SELECT+START ソフトリセット、続いて SaveMenu RESTART → `PostSaveMenuHandler` → `ReadGameSave(0)` を実行し、`playthroughIdentifier`（`0x020210bc`）/`chapterModeIndex`（`0x020210bf`）が `1 -> 0 -> 1`、`gameSaveSlot`（`0x020210b0`）が `== 0` となり、前後の SRAM 全体ハッシュが異なることを証明 | debug のみ（デバッグ調整済みソフトリセット） |
| `debugtools-ch4-prep-positive-modern-debug.json` (issue #11、#123 と #583 で発展) | セレクタの既定第 4 章ターゲット経由の実進撃準備画面到達＋統合 `SELECT+R` 進撃準備ホットキーを、メイン進撃準備メニュー（`AtMenu` / `PrepMenu_CtrlLoop`、`gBmSt.lock` `2 -> 3 -> 2`）と進撃準備マップ確認（`PrepScreenProc_MapIdle`、`gBmSt.lock` `1`）の両方で検証：`prepScreenObservedCount`（`0x02031854`）が `0 -> 1 -> 2 -> 3 -> 4`、終始 `PLAY_FLAG_PREPSCREEN` 保持、2 回目押下の冪等性、進撃準備への安全な復帰 — Proc の ROM ポインタオラクルなし | debug のみ（デバッグ専用セレクタ＋ホットキー） |
| `debugtools-tools-modern-{debug,release}.json` (issues #11/#125) | 実装済み 5 つの有界ツールを実第 2 章マップハブから**実機駆動**。Issue #125 によりカーソル位置のスロット／キャラクター／クラス検査、読み取り専用 HP プレビュー、正確な確定 HP `17 -> 16`、回復 `16 -> 17`、型付きの空きマス拒否、前後一致の SRAM ハッシュ、および終了後のカーソル移動が追加。既存の輸送隊 `0 -> 1`、フラグ `0 -> 1`、RNG 再シード、読み取り専用セーブ検証も維持。シンボル結合セマンティックプローブのみを使用。リリースでは同一入力を再生して既存プローブがゼロのままで、エディタコード／状態／プローブシンボル自体が除外される | debug（実機）/ release（負例） |
| `tools/gba-playtest/run_autoplay_checks.py` 生成シナリオ (issue #85) | `TC-AUTOPLAY-001`：クリーンな第 2 章デバッグ専用起動キー入力により既存 AI で青軍フェーズ全体を実行し、合法手・陣営関係チェック・完了・進行を記録。クリーンな序章デバッグ／リリース既定状態は PLAYER のままで青軍 AI 行動ゼロ | debug（正例＋負例）/ release（負例） |
| `tools/gba-playtest/run_blue_phase_delegate_checks.py` 生成シナリオ (issues #87/#168) | `TC-AUTOPLAY-CHARGE-001`：有効化デバッグ ROM がローカライズ済み Charge 先頭行を使い完全な R ヘルプを取得し、現在の青軍フェーズを委譲して PLAYER 復元済みの次期操作可能青軍フェーズへ到達。対応する既定デバッグ／リリース ROM は青軍 AI 行動ゼロを維持 | debug（正例＋負例）/ release（負例） |
| `tools/gba-playtest/run_map_menu_presentation_checks.py` 生成シナリオ (issue #168) | `TC-MAP-MENU-168`：全ロケール／全機能リリースビルドがローカライズ済み Danger 先頭行と完全ヘルプを取得し、オーバーレイのライフサイクルを実行・キャンセルしてマップ操作性を証明。フォーカス済みデバッグプロファイルは Guide 解放済み遭遇戦に到達し、全 9 行・有界フレーム／End 幾何・下画面フレームバッファ領域を固定検証。ホスト側カバレッジが全 7 ロケール出力、機能組合せ、9 行遭遇戦／ダンジョン幾何、および短い／ストーリー対照を所有 | release + debug |
| `tools/gba-playtest/run_autoplay_bounds_checks.py` 生成シナリオ (issue #86) | `TC-AUTOPLAY-BOUNDS-001`：同一のデバッグ COMPUTER 経路が最初のセマンティック完了（検証候補ではフレーム 13834）で停止する一方、クリーンなデバッグ／リリース PLAYER 対照は行動ゼロのままフレーム 3950 で `max_frames` に到達。生成 homebrew フィクスチャは 7 種すべての終端理由を個別に網羅 | debug（正例＋負例）/ release（負例） |
| `tools/gba-playtest/run_accelerated_fidelity_checks.py` 生成ペアシナリオ (issue #88) | `TC-AUTOPLAY-ACCEL-001`：同一 ROM の通常／高速第 2 章プロファイルが終端プローブ・順序付きテレメトリ／RNG トレース・アクティブユニット状態／アイテム・目的結果・ターン／アクション数を完全に一致させたまま 17,135 フレームを 16,869 フレームへ短縮。ベンチマークは非ゲート実時間サンプルを報告し、摂動対照が乖離を拒否 | debug のみ |

新規ゲーム、章／マップ到達、戦闘、および通常セーブ／ロードはいずれも有効化・検証済みのシナリオです（上記カバレッジ表を参照）。
**リポジトリ内に `*.stub.json` ファイルは残っていません**（`scenarios/stubs/` ディレクトリは廃止されました）。
`combat.json` と `save-load.json` が以前の戦闘／セーブスタブを置き換え、`debugtools-ch4-prep-positive-modern-debug.json` が
実進撃準備画面への到達を証明しています。現在 `tools/gba-playtest/tests/test_stub_scenarios.py` はスタブシナリオが残存しないこと、
および `combat.json`/`save-load.json` がセマンティック（非フレームバッファ）チェックポイント付きで有効化されていることを
アサートしており、スタブを成功として扱うテストはありません。近道としてステートセーブやセーブバイナリを使用することは引き続き
禁止されています。すべてのシナリオはクリーン起動から到達し、フレームバッファやタイミングの類似性のみではなく、セマンティックプローブ
（EWRAM/SRAM フィールドまたは SRAM 全体ハッシュ）によって意図した状態を証明します。

### サポート対象 CI ホストマトリクス

CI（`.github/workflows/build.yml`）は `ubuntu-latest` のみで、2 つの独立ジョブとして実行されます。高速な `host-tests` レーン
（本テストスイートのみ、`arm-none-eabi` ツールチェインなし）と、`build` レーン（`debug` および `release` の両構成、
`MODERN_ABI=aapcs` のみの完全なモダン ROM／リンカゲート — `docs/config_identity.md` を参照）です。macOS（Homebrew）は
ローカル開発向けに上記で案内していますが CI では実行されません。アーカイブ／デコンパイル `agbcc` による `fireemblem8.gba` 経路
（`docs/issue-resolution-policy.md` の「サポート対象のモダン経路とアーカイブ用デコンパイル経路」を参照）は本ハーネスとは
無関係かつ非影響のままローカルビルド可能ですが、ここのいかなる CI ゲートにも属しておらず、モダン経路の代替ランタイムゲートとして
解釈してはなりません。

## テスター向け手順

[`TC-CORE-007`](../test-cases/core-framework.md#tc-core-007-runtime-harness-detects-mismatch)
はクリーンな behavior ポリシーでの取得／検証手順、ホスト専用スイッチ、意図的な不一致対照、および自動更新禁止境界を記録しています。
[`TC-PLAYTEST-STUB-AUDIT-001`](../test-cases/core-framework.md#tc-playtest-stub-audit-001-dedicated-former-stub-scenario-checks-and-retained-stub-guards)
はフォーカスされたホスト専用の元スタブ重複排除チェック、変異対照、および残存スタブ／セマンティックチェックポイントガードを記録しています。
[`TC-PLAYTEST-STARTER-HOST-001`](../test-cases/core-framework.md#tc-playtest-starter-host-001-honor-host-only-mode-in-starter-elf-binding-tests)
はスターター ELF プローブバインディングにおけるホスト専用アクセス前スキップおよび通常モードバインディング対照を記録しています。
[`TC-PLAYTEST-SRAM-EXCLUSION-001`](../test-cases/core-framework.md#tc-playtest-sram-exclusion-001-reject-null-sram-hash-exclusion-ranges)
は v1、v2、および両 v3 プロファイルにわたって `null`・空配列・非配列の `sram_hash_exclude_ranges` 宣言を拒否しつつ、
フィールド省略と有効な非空配列を保持するホスト専用スキーマ検証回帰を記録しています。
