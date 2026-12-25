# アーキテクチャ概要

🌐 [English](../architecture.md) | **日本語** | [简体中文](../zh-Hans/architecture.md)

これは拡張フレームワークのアーキテクチャを簡潔に示す全体マップです。
各セクションは実際に権威あるソースパスと詳細ドキュメントへリンクしており、
本文側で完全な仕様を重複記載しません。

## ビルドとリンカ

- **モダン経路（サポート対象リリース）**: `Makefile` の `all:` ターゲットは
  無条件に `expansion-modern-boot-check MODERN_CONFIG=release
  MODERN_ABI=aapcs` をビルドします。モダンビルドルールは `modern.mk` に、
  リンカスクリプトは `linker/expansion.ld`（ROM・IWRAM・永続 EWRAM・排他的
  EWRAM オーバーレイをセクション単位で管理し、孤立セクション・重複・オーバーフローを
  リンカアサートで拒否）にあります。
- **アーカイブ経路**: `make legacy`（`make fireemblem8.gba`）は旧来の
  `ldscript.txt` と agbcc を使用します。[`docs/archival-decomp.md`](../archival-decomp.md)
  を参照してください。
- 詳細リファレンス: [`docs/ja/quickstart.md`](quickstart.md)（ターゲット、フラグ、
  IWRAM 固定配置の根拠）および [`docs/ja/framework-support.md`](framework-support.md)
  （ターゲット／出力マトリクス）。

## 生成データプラットフォーム

`src/data/` 配下の構造化 JSON（キャラクター、クラス、アイテム、支援、
地形／移動／武器三すくみメカニクス、第2章スライス）は `scripts/generated_data/`
（`generated_data.mk` 経由）によって検証され、型付き C89 へコンパイルされます。
これがサポートされている FE8 コンテンツ作成手順であり、`build/generated/data/`
配下の生成 C ファイルの手編集はサポート対象外です。

- 完全設計・リファレンス: [`docs/generated_data.md`](../generated_data.md)
- コントリビューター向けチュートリアル: [`docs/generated_data_tutorial.md`](../generated_data_tutorial.md)
- 発見可能なテーブル／レコード台帳: [`reports/generated_data_manifest.md`](../../reports/generated_data_manifest.md)

## スターター拡張レイヤ (issue #6)

構成フィンガープリント対象の独立した4つのフラグ（メカニクスフック、
コンテンツ非依存のサンプルメカニクス、危険範囲メニュー、スターターコンテンツ）は
すべてデフォルトでオフです。`include/expansion_mechanics.h` は固定容量の
型付き戦闘ステータスレジストリを公開し、コールバックは変更可能な対象ユニットと
読み取り専用の相手／設定コンテキストを受け取ります（容量・寿命コピー・重複・
長さ・無効時・再入時の挙動を明文化）。型付き例 `ITEM_EXPANSION_CE` は
生成データ／コンテンツテキストパイプラインで生成され、フックフラグと `0xCE` 以上の
アクティブアイテム上限の両方を要求します。完全な API・依存関係・デバッグ／リリース・
正負ランタイム・メモリ予算・セーブ・法的境界は
[`../starter_features.md`](../starter_features.md) を参照してください。

## ローカライズレイヤ (issue #18)

`texts/expansion/registry.json` と `catalog.en.json` は追記専用の
`ExpansionMsgId` 値と英語文字列の安定ソースです。`ExpansionLocaleId` は
安定したロケールスロットを予約します。モダンランタイムは英語カタログと
派生 QA 変換 `qps-ploc`、EWRAM リゾルバキャッシュ、既存セーブメタデータ内の
チェックサム付きロケール設定、初回起動選択／修復、および設定サブメニューを
リンクします。これは原作の `MSG_*`/`GetLang()` 状態から独立しています。
作成手順、セーブ優先順位／移行、ランタイム／シフト／予算マトリクスおよび法的非目標は
[`../localization.md`](../localization.md) と [`../save_format.md`](../save_format.md)
を参照してください。

## 設定アイデンティティとセーブ形式

- ルートのコミット済み `config.mk`、任意の Autoconf 生成 `config.autotools.mk`
  上書き、および `modern.mk` の `MODERN_CONFIG`/`MODERN_ABI`/
  `MODERN_ROM_SIZE`/`MODERN_TEXT_SHIFT` プリセットがフレームワークのバージョン・
  ROM アイデンティティ・機能プロファイル・ABI／レイアウト選択を定義し、
  決定論的な設定アイデンティティフィンガープリントとして全モダン ROM に埋め込みます
  （`struct ExpansionMetadata`、`include/expansion_metadata.h`）。
  完全リファレンス: [`docs/config_identity.md`](../config_identity.md)。
- セーブ形式互換性（メディア上レコード、生バイト分類器、セーブメニュー互換ゲート／UI）は
  上記設定フィンガープリントとは**別個でより狭いキー**（`EXPANSION_SAVE_COMPAT_EPOCH`）で
  管理されます — 更新時期とゲート対象は [`docs/save_format.md`](../save_format.md)
  を参照してください。

## Proc システム・ランタイム・デバッグツール

- エンジンの協調マルチタスク中核は **Proc** システム（`include/proc.h`、`src/proc.c`）です。
  ツリー型スケジューラ、`struct Proc` エンティティ、`struct ProcCmd[]` スクリプト表
  （`PROC_CALL`、`PROC_REPEAT`、`PROC_SLEEP`、`PROC_YIELD`、`PROC_START_CHILD_BLOCKING` 等）で構成されます。
- **デバッグツール（issue #11、マージ済み）**: リリース安全な設定ゲート
  （`FE8_EXPANSION_DEBUGTOOLS_ENABLED`）、固定容量アクション登録 API、
  タイトル／マップ／進撃準備ホットキーハブ入口、5種の有界検証済みツール
  （ユニット／輸送隊／フラグ／乱数／セーブステート）、および構造化診断
  （プローブ／ログリング、非致命アサート記録）がサポート済みサーフェスです —
  [`docs/debugtools.md`](../debugtools.md) および `reports/debugtools_issue11_closure.md`
  を参照してください。同ドキュメント内の「Remaining #11 scope」節が、残された少数の
  意図的な非目標（完全な `mgba_printf` デバッグ出力プロトコル、対話型デバッガ、
  任意メモリエディタは対象外であり、`bmdebug.c`/`uidebug.c` に残る休止中の章・BGM 確定
  ツールの移行は範囲限定の将来課題）の権威ある一覧であり、この Issue の範囲外である
  `mgba_printf`/対話デバッガ/任意メモリエディタは主張しません。

## ランタイム検証・テストサーフェス

- `tools/gba-playtest/` は JSON 入力シナリオを libmGBA 上で再生し、決定論的な
  フレームバッファ／RAM チェックポイントのフィンガープリントを検証します。
  キャプチャ出力は常に ROM 来歴（SHA-1、サイズ、ヘッダタイトル／ゲームコード）を記録し、
  厳密 ROM 検証ではそれを要求する一方、behavior ポリシーの期待ベースラインでは
  未使用メタデータを省略します。シナリオ／フィンガープリント形式およびホストテストは
  同ツールの `README.md` を参照してください。
- `expansion-modern-boot-check` は `boot.json` シナリオのフレーム 0/60/120 を
  `--policy behavior` で検証します（モダン ROM はレガシー ROM とバイト一致しないため
  バイト同一性検証ではありません）。`expansion-modern-linker-check` はさらに
  予算ドリフト・シフト・オーバーレイ監査ゲートを追加検証します。
- **これは単発スポット検査ではなく、issue #13 でマージ済みのサポート対象回帰ハーネスです。**
  `tools/gba-playtest` は完全な決定論的シナリオ／フィンガープリント群（起動、タイトル、
  ニューゲーム、章ロード、戦闘、中断／再開、セーブ／ロード、デバッグツールハブ／ツール —
  同 README の「Deterministic runtime scenario coverage (issue #13)」表を参照）、
  ツールチェイン不要でシナリオ／スキーマ／ジェネレータ／設定／タイムアウト／リトライ規約
  テストを実行し実 ROM 統合テストのみをスキップするホスト専用モード
  （`GBA_PLAYTEST_HOST_ONLY=1`、現行 `scripts/upstream_port/verify.py` 一覧のゲート1）、
  明示的な手動実行専用ベースライン更新ポリシー（`verify --write-baseline` 相当フラグは存在せず、
  更新は常にレビュー済みの `capture -o <path>` コミットとして行う —
  `docs/issue-resolution-policy.md` の「Baseline and fingerprint review」を参照）、
  および proc ROM ポインタ依存ではない再配置独立プローブを提供します。
  サポート対象 CI ホストマトリクスは Ubuntu + `arm-none-eabi` です —
  シナリオ別の完了証跡は [`docs/ja/framework-support.md`](framework-support.md#マージ済みフレームワーク契約)
  および `reports/gba_playtest_issue13_closure.md` を参照してください。

## アップストリーム移植ツール

`scripts/upstream_port/`（issue #12）はデフォルト読み取り専用のツール群で、
正規アップストリームのデコンパイルリポジトリ（`https://github.com/laqieer/fireemblem8u.git`）
との差分を追跡し、未レビューコミットを分類してメンテナが明示的に選択・レビュー・
手動適用できるようにします。明示的なサブコマンドなしに自動適用・マージ・コミット・
ブランチ作成・プッシュ・フェッチを行うことはありません。
完全リファレンス: [`docs/upstream-porting.md`](../upstream-porting.md)。

## 公開拡張境界

**現在のソースツリーへマージ済み**（これはソース状態の記述であり、GitHub Issue の
状態変更・クローズ操作ではありません）:

- **#6 スターター機能:** デフォルトオフの4フラグ、型付きメカニクスレジストリ、
  生成済み `ITEM_EXPANSION_CE` コンテンツテキスト例、危険範囲 QoL。
  第2レジストリ・永続オプション・新規グラフィック・流用バニラテキスト・広範なコンテンツパックは保証しません。
- **#10 型付き ID:** DEFAULT/ACTIVE ID 空間契約およびモダン専用アイテム上限パイロット。
  キャラクター／クラス／章／ユニット枠の拡張は範囲外です。
- **#11 デバッグツール:** リリース安全な登録／ハブ／5種の有界ツールおよびスカラー診断。
  任意メモリエディタや対話デバッガは含みません。
- **#13 回帰ハーネス:** 決定論的ホスト専用および実 ROM libmGBA シナリオ。
  CI ホストは Ubuntu、macOS はローカル限定サポートです。
- **#18 ローカライズ:** 安定ロケール／メッセージ ID、英語と派生疑似カタログ、
  リゾルバ／キャッシュ、チェックサム付き設定、初回起動／設定 UI、ランタイムおよび予算ゲート。
  予約ロケール ID は翻訳ではなく、著作権のある外国語カタログは同梱しません。

**将来の #9 境界のみ:** 現時点でリリース自動化、タグ／変更履歴契約、バージョン付き成果物、
下流アップデータは存在しません。現行のガバナンス方針および
[`../release-migration-template.md`](../release-migration-template.md) はリリース手順ではありません。

## 関連項目

- [`docs/ja/README.md`](README.md) — 完全なドキュメント目次と学習パス。
- [`docs/ja/framework-support.md`](framework-support.md) — ホスト・ツールチェイン・ターゲット・出力一覧。
- [`docs/ja/project-governance.md`](project-governance.md) — コントリビューション・セキュリティ・来歴・互換性ガバナンス。
