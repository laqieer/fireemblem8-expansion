# ドキュメント目次

🌐 [English](../README.md) | **日本語** | [简体中文](../zh-Hans/README.md)

このページは本リポジトリのドキュメントにおける権威ある総合目次です。
本プロジェクトのデフォルトかつサポート対象経路は**モダン `arm-none-eabi`
GCC/AAPCS リリースフレームワーク**であり、従来の agbcc ベースのデコンパイル
ワークフローは明示的に分離された**アーカイブ**経路として保持されています。
プロジェクト全体の概要は [`../../README.ja.md`](../../README.ja.md) を参照してください。
[プロジェクト Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-JA)
はナビゲーションポータルを提供し、`examples/restoration-of-grado` の生成済み
3言語プレイヤー向け攻略・データ Wiki
（[ジェネレータガイド](../../examples/restoration-of-grado/wiki/README.md)）も公開していますが、
ここに登録されたバージョン管理済みファイルが権威ある技術ドキュメントであり、CI で検証されます。

## ここから始める

| やりたいこと | 参照先 |
| --- | --- |
| この GitHub テンプレートから独自プロジェクトを始める | [`quickstart.md`](quickstart.md#テンプレートから独自プロジェクトを開始する), [`../project_selection.md`](../project_selection.md), [`../config_identity.md`](../config_identity.md) |
| 初めてプロジェクトをビルドする | [`quickstart.md`](quickstart.md) |
| 実際にサポートされている範囲（ホスト・ツールチェイン・ターゲット）を確認する | [`framework-support.md`](framework-support.md) |
| ソースコードを読む前に全体アーキテクチャを把握する | [`architecture.md`](architecture.md) |
| ゲームデータ（キャラクター／クラス／アイテム等）を作成する | [`generated_data_tutorial.md`](generated_data_tutorial.md) |
| 同梱プロジェクトの入力と分離ビルドプロファイルを選択する | [`../project_selection.md`](../project_selection.md) |
| スターターコンテンツ、メカニクス、または危険範囲 QoL を有効化・拡張する | [`starter_features.md`](starter_features.md) |
| 有界な範囲効果（AoE）の対象／効果やアイテム経路を追加する | [`../aoe.md`](../aoe.md) |
| 既存 AI を通じて青軍ユニットを操作・任意委任し、有界意味ランタイムシナリオを実行する | [`../autoplay.md`](../autoplay.md) |
| 有界オートプレイ用の型付き章目標と AI グループ所属を作成する | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| 有界オートプレイ戦略割当または下流プロファイルを作成する | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| 厳格なカスタム戦闘魔法エフェクトパッケージを作成・有効化する | [`../custom_spell_effects.md`](../custom_spell_effects.md) |
| カジュアル敗北復帰ポリシーを設定する | [`starter_features.md`](starter_features.md#オプションのカジュアル敗北ポリシー-issue-34) |
| オプションの高解像度 MP2K PCM ミキサーを有効化する | [`../audio.md`](../audio.md) |
| フラッシュカート安全版または EZ-FLASH OMEGA 用 ROM をビルドする（オートセーブ無効化／原作ヘッダマスク） | [`../flashcart.md`](../flashcart.md) |
| マップ上で青／赤／緑／第4勢力ユニットの能力を RAM 上で調整してバランス検証する | [`../unit_stat_debug_menu.md`](../unit_stat_debug_menu.md) |
| 顔グラフィック／ミニマグの解決ルールを設定する | [`../portrait_resolver.md`](../portrait_resolver.md) |
| テスター向け機能検証手順を実行する | [`../test-cases/README.md`](../test-cases/README.md) |
| アダプタ提案前にコミュニティ製アセット形式を監査する | [`../community_asset_coverage.md`](../community_asset_coverage.md) |
| ソース所有アセットレコードを作成する、またはアセットアダプタを追加する | [`../asset_manifest.md`](../asset_manifest.md) |
| 厳格なコミュニティ戦闘アニメテキスト／PNG パッケージを作成する | [`../battle_animation_packages.md`](../battle_animation_packages.md) |
| 厳格な整形済み顔グラフィックパッケージを作成する | [`../portrait_packages.md`](../portrait_packages.md) |
| 安全な Tiled 章マップレイアウトを作成する | [`../tmx_map_layouts.md`](../tmx_map_layouts.md) |
| 章マップのタイル境界・ハロー・影を Lint または自動修正する | [`../map_quality_lint.md`](../map_quality_lint.md) |
| 拡張ローカライズ UI テキスト／ロケールを作成する | [`localization.md`](localization.md) |
| 英語・日本語・簡体字中国語の間で README・コアドキュメント・GitHub Wiki を同期維持する | [`multilingual_docs.md`](multilingual_docs.md) |
| パッチ専用の最大プロファイル成果物をビルド・検証する | [`../patch_release.md`](../patch_release.md) |
| ローカライズ済み全ゲームメッセージカタログを生成・テストする | [`../game_localization_catalog.md`](../game_localization_catalog.md) |
| Copilot で機能要求やバグ修正を評価・納品する | [`development-workflow`](../../.github/skills/development-workflow/SKILL.md) |
| エンジニアリングスキル用の Issue トラッカー・トリアージ・ドメイン文書を設定する | [`../../AGENTS.md`](../../AGENTS.md) |
| ワークフロー効率ベースライン・イベント選別・厳密 SHA ハンドオフを再現する | [`../workflow-pilot.md`](../workflow-pilot.md) |
| コード／ドキュメントに貢献しレビュープロセスを確認する | [`CONTRIBUTING.md`](CONTRIBUTING.md), [`project-governance.md`](project-governance.md) |
| 旧デコンパイルベース／agbcc ワークフローから移行する | [`migration-from-decomp.md`](migration-from-decomp.md) |
| バイト一致デコンパイル作業を行う | [`archival-decomp.md`](archival-decomp.md) |
| 将来のバージョン間移行ガイドを作成する | [`../release-migration-template.md`](../release-migration-template.md) |

## 学習パス

**テンプレートから独自のゲーム／改造 ROM を始める（下流プロジェクト作者）:**
1. [`quickstart.md`](quickstart.md#テンプレートから独自プロジェクトを開始する) — **Use this template**（`gh repo create --template`）でリポジトリを作成し、ベースラインの起動検証を行う。
2. [`../config_identity.md`](../config_identity.md) と [`../save_format.md`](../save_format.md) — 独自の `EXPANSION_ROM_TITLE`、ゲームコード、バージョン、および `EXPANSION_SAVE_COMPAT_EPOCH` を設定する。
3. [`../project_selection.md`](../project_selection.md) — リポジトリ直接編集か、`examples/<name>/project.mk` を使う分離 `FE8_PROJECT` プロファイルかを選ぶ。
4. [`generated_data_tutorial.md`](generated_data_tutorial.md)、[`../asset_manifest.md`](../asset_manifest.md)、[`starter_features.md`](starter_features.md)、および [`localization.md`](localization.md) — ゲームデータ・アセット・メカニクス・対応言語を作成する。
5. [`debugtools.md`](debugtools.md) と [`gba-playtest.md`](gba-playtest.md) — 決定論的シナリオを用いてデバッグ・検証をクリーンに行う。

**新規コントリビューター（モダンフレームワーク、大半のケース）:**
1. [`quickstart.md`](quickstart.md) — 導入してビルドと起動検証を行う。
2. [`../config_identity.md`](../config_identity.md) — アイデンティティ、デバッグ／リリース、スターターフラグ、ロケールを設定する。
3. [`architecture.md`](architecture.md) — 全体構造を把握する。
4. [`generated_data_tutorial.md`](generated_data_tutorial.md) および
   [`localization.md`](localization.md) — 型付きコンテンツと拡張 UI テキストを作成する。
5. [`CONTRIBUTING.md`](CONTRIBUTING.md) — ホストチェックと両 ROM ゲートを実行し PR 証跡を記録する。
6. [`debugtools.md`](debugtools.md) および
   [`gba-playtest.md`](gba-playtest.md) — 有界ランタイム挙動をデバッグする。

**旧デコンパイル優先ワークフローからの移行:**
1. [`migration-from-decomp.md`](migration-from-decomp.md) — 変更点とその理由。
2. [`archival-decomp.md`](archival-decomp.md) — バイト一致作業が目的であれば、従来どおり*その目的向けに*サポートされています。

**フレームワークアイデンティティ・セーブ・型付き ID・デバッグツールの保守:**
1. [`../config_identity.md`](../config_identity.md)
2. [`../save_format.md`](../save_format.md)
3. [`../id_space.md`](../id_space.md) — 型付き ID / DEFAULT 対 ACTIVE 契約 (issue #10)
4. [`debugtools.md`](debugtools.md)

**アップストリームのデコンパイル変更の追跡・適用:**
1. [`../upstream-porting.md`](../upstream-porting.md)

## 公開 API 一覧（サブシステム別の正規ソース）

下流コントリビューターが実際に呼び出し・インクルード・拡張する具体的入口 —
各行は構想ではなく実在リファレンスへリンクし、Issue 番号はマージ済み（クローズ済み）契約のみを表します。

| サブシステム | 公開入口 | リファレンス |
| --- | --- | --- |
| 生成データ作成 | `src/data/*.json` の JSON ソース + `scripts/generated_data/*/schema.py` のテーブルスキーマ; `make generated-data-check`/`generated-data-active-heal-check` | [`../generated_data.md`](../generated_data.md), [`generated_data_tutorial.md`](generated_data_tutorial.md) |
| 型付き BGM ルーティングと継続制御 | 公開コンテキストルータ、検証済み章／フラグ分岐、踊り子／杖セレクタ、および維持／再開／再始動ポリシー | [`../bgm_routing.md`](../bgm_routing.md), [`../config_identity.md`](../config_identity.md) |
| オプション HQ PCM ミキサー (issue #83) | デフォルトオフのモダン MP2K ミキサー選択、IWRAM 予算、ターゲット PCM 手順 | [`../audio.md`](../audio.md) |
| 型付き ID／上限 (issue #10) | `include/id_space.h` (DEFAULT)、`build/generated/data/id_space_active.h` (ACTIVE)、`FE8_ITEM_ID_CAP` | [`../id_space.md`](../id_space.md), [`../../reports/id_space_audit.md`](../../reports/id_space_audit.md) |
| 設定／ROM アイデンティティ | `struct ExpansionMetadata` (`include/expansion_metadata.h`)、`EXPANSION_SAVE_COMPAT_EPOCH` | [`../config_identity.md`](../config_identity.md), [`../save_format.md`](../save_format.md) |
| プロジェクト入力選択 | `FE8_PROJECT`、`FE8_PROJECT_PROFILE`、レビュー済み `examples/NAME/project.mk`、既存 inherit/replace プロバイダ | [`../project_selection.md`](../project_selection.md) |
| デバッグツール拡張 (issues #11/#128) | アクション登録 API (`include/expansion_debugtools.h`)、`FE8_EXPANSION_DEBUGTOOLS_ENABLED`、隔離揮発セーブフィクスチャ | [`debugtools.md`](debugtools.md), [`../debug_save_fixtures.md`](../debug_save_fixtures.md) |
| リリース安全な mGBA ロギング (issue #68) | 有界型付き API (`include/expansion_log.h`)、既存 `FE8_EXPANSION_LOGGING_ENABLED` デバッグプロファイルゲート | [`debugtools.md`](debugtools.md#リリース安全な-mgba-ログ出力課題-68) |
| スターター機能 (issue #6) | デフォルトオフの4フラグ; `include/expansion_mechanics.h`; `include/expansion_starter_content.h`; 危険範囲メニュー | [`starter_features.md`](starter_features.md) |
| 型付き範囲効果アクション (issue #42) | `include/expansion_aoe.h`; 有界対象／効果 API と共通アイテム／行動／AI 経路レジストリ | [`../aoe.md`](../aoe.md) |
| 一時的青軍コンピュータ制御 (issue #85) | `include/expansion_autoplay.h`; `PLAYER`/`COMPUTER` 制御とポインタ非依存セマンティックテレメトリ | [`../autoplay.md`](../autoplay.md) |
| 有界セマンティック run-until シナリオ (issue #86) | `tools/gba-playtest` スキーマ v2、フィンガープリント形式 v3、7種の型付き終了理由、固定フレーム互換性 | [`../autoplay.md`](../autoplay.md), [`gba-playtest.md`](gba-playtest.md) |
| 型付き章目標と AI グループ (issue #89) | `include/expansion_chapter_objectives.h`; 生成済み `chapterobjectives` レコード、章バンドル所有権、セマンティックテレメトリ | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| 型付きオートプレイ戦略プロファイル (issue #90) | `include/expansion_autoplay_strategies.h`; 生成済み `autoplaystrategies` レジストリと章／グループ／ユニット割当 | [`generated_data_tutorial.md`](generated_data_tutorial.md), [`../autoplay.md`](../autoplay.md) |
| オプション1フェーズ突撃委任 (issue #87) | `include/expansion_autoplay.h`; #85 制御／テレメトリ API 上に構築されたデフォルトオフの1フェーズマップコマンド | [`../autoplay.md`](../autoplay.md) |
| 高速化忠実度比較 (issue #88) | `tools/gba-playtest` スキーマ v3、プロファイル内完結のゲーム速度／BANIM オフ構成、意味差分トレース、固定フレーム削減 | [`../autoplay.md`](../autoplay.md), [`gba-playtest.md`](gba-playtest.md) |
| カスタム戦闘魔法エフェクト (issues #77/#78) | `include/custom_spell_effect.h` と `custom-spell-effect` マニフェスト種別; 型付きランタイムと厳格生成パッケージ結合 | [`../custom_spell_effects.md`](../custom_spell_effects.md) |
| 顔グラフィック／ミニマグ解決器 (issue #35) | レガシーフォールバック付き型付きキャラクター／クラス／章／フラグレジストリ | [`../portrait_resolver.md`](../portrait_resolver.md) |
| コミュニティ製アセット網羅表 (issue #59) | アセット系統の所有／ギャップカタログ（インポータやランタイム API ではない） | [`../community_asset_coverage.md`](../community_asset_coverage.md) |
| アセットマニフェスト (issue #60) | バージョン付きソース所有アセットレコードと既存シーム向け生成依存関係 | [`../asset_manifest.md`](../asset_manifest.md) |
| 戦闘アニメパッケージ (issue #62) | 既存戦闘アニメおよび圧縮シームを通す厳格なテキスト／PNG パッケージアダプタ | [`../battle_animation_packages.md`](../battle_animation_packages.md) |
| 整形済み顔グラフィックパッケージ (issue #63) | 厳格シート契約、生成済み FaceData 登録、テスター手順 | [`../portrait_packages.md`](../portrait_packages.md) |
| 安全な TMX 章マップ (issue #64) | フェイルクローズな Tiled 1.10 マップレイアウト部分集合とソースワークフロー | [`../tmx_map_layouts.md`](../tmx_map_layouts.md) |
| マップ品質 Lint・自動修正 CLI (issue #617) | `python3 -m scripts.assets.map_lint` (`check`/`dry-run`/`autofix`) + 宣言的ルールセット `scripts/assets/fe8_map_rules.json` | [`../map_quality_lint.md`](../map_quality_lint.md) |
| カスタムマップタイル＆カスタム地形 (issue #708) | `include/expansion_custom_terrain.h` (`TERRAIN_CUSTOM_0..14`) + `python3 -m scripts.assets.custom_tiles` | [`../custom_terrains.md`](../custom_terrains.md) |
| 新規カスタムマップタイルセット構築パイプライン (issue #709) | `python3 -m scripts.assets.custom_tileset` (`fe8.custom-tileset.v1`) + `include/expansion_custom_tileset.h` (スロット `236..255`) | [`../custom_map_tilesets.md`](../custom_map_tilesets.md) |
| ローカライズ (issue #18) | `ExpansionLocaleId`/`ExpansionMsgId`、`texts/expansion/`、設定永続化 + 選択／設定 API | [`localization.md`](localization.md), [`../save_format.md`](../save_format.md) |
| ランタイムテストハーネス (issue #13) | JSON シナリオ形式 + フィンガープリント、`GBA_PLAYTEST_HOST_ONLY` | [`gba-playtest.md`](gba-playtest.md) |
| アップストリーム移植レビューツール | `python3 -m scripts.upstream_port {scan,drift,verify,update-state}` | [`../upstream-porting.md`](../upstream-porting.md) |
| Proc／ランタイムコア | `include/proc.h` (`struct Proc`, `struct ProcCmd[]`) | [`architecture.md`](architecture.md) |

現時点で公開 API ではないもの: issue #9 の将来的なバージョンリリース／下流
アップグレードツール。現在このリポジトリにはリリース自動化、タグ／変更履歴契約、
バージョン付き成果物パイプライン、下流アップデータは存在せず、移行テンプレートは
ひな形にすぎません。

## ドキュメントガバナンス

この文書は人間向けの案内目次です。本リポジトリ内のすべての Markdown ファイル
（所有者・状態・範囲）を対象とする**機械検証済み・完全網羅台帳**は
[`../documentation-inventory.md`](../documentation-inventory.md) にあり、
全ドキュメントで使用される外部 URL は
[`../external-link-registry.md`](../external-link-registry.md) に分類されています。
どちらも CI で [`scripts/check_docs.py`](../../scripts/check_docs.py)（標準ライブラリのみ、
ネットワーク不使用）によって強制されます — `--help` および
[`scripts/docs_check_tests/`](../../scripts/docs_check_tests/) を参照してください。
ドキュメントガバナンス自体のクローズ対応候補証跡は
[`reports/issue7_documentation_foundation.md`](../../reports/issue7_documentation_foundation.md) と
[`reports/issue17_documentation_audit.md`](../../reports/issue17_documentation_audit.md)
にありますが、いずれも GitHub Issue のクローズを主張するものではありません —
[`docs/ja/issue-resolution-policy.md`](issue-resolution-policy.md#issue-クローズの証跡)
を参照してください。

## 全ドキュメント一覧とステータス

| ドキュメント | ステータス | 範囲 |
| --- | --- | --- |
| [`../../AGENTS.md`](../../AGENTS.md) | Current | リポジトリガバナンスとエンジニアリングスキル設定への指針 |
| [`../agents/issue-tracker.md`](../agents/issue-tracker.md) | Current | GitHub Issue トラッカー、チケット操作、Wayfinder 規約 |
| [`../agents/triage-labels.md`](../agents/triage-labels.md) | Current | 標準エンジニアリングスキルのトリアージ役割と GitHub ラベル対応 |
| [`../agents/domain.md`](../agents/domain.md) | Current | 単一コンテキストのドメイン文書参照ルールと設定保守 |
| [`quickstart.md`](quickstart.md) | Current | ワンコマンド導入、モダン既定経路 + アーカイブ `--legacy` 経路 |
| [`framework-support.md`](framework-support.md) | Current | サポート対象ホスト／ツールチェイン／ターゲット／出力一覧 |
| [`architecture.md`](architecture.md) | Current | 簡潔なアーキテクチャマップ + 拡張境界への指針 |
| [`project-governance.md`](project-governance.md) | Current | コントリビューション／セキュリティ／著作権／クレジット／互換性方針 |
| [`migration-from-decomp.md`](migration-from-decomp.md) | Current | 旧デコンパイル／agbcc → モダンフレームワーク移行ガイド |
| [`../release-migration-template.md`](../release-migration-template.md) | Template | 将来の実バージョン移行時に記入するひな形 |
| [`archival-decomp.md`](archival-decomp.md) | Current, archival scope | リリース非対応のバイト一致デコンパイル作業手順 |
| [`../workflow-pilot.md`](../workflow-pilot.md) | Current | ワークフロー効率ベースライン、イベント／証跡プロトコル、成果物ライフサイクル、厳密 SHA ハンドオフ (issues #176/#177/#178) |
| [`../ownership-probe-foundation.md`](../ownership-probe-foundation.md) | Current | 制限付きネイティブ Make／レジストリ実行権限、総量予算、ソース受理と下流グラフシーム (issue #206) |
| [`../ownership-probe-producers.md`](../ownership-probe-producers.md) | Current | ライブ登録プロデューサ、有界公開、ネイティブ再生成と残余総量リソース (issue #225) |
| [`../ownership-probe-dependencies.md`](../ownership-probe-dependencies.md) | Current | 制限付き依存専用 C プリプロセス、実行結合ヘッダ来歴と実 Make 公開 (issue #228) |
| [`../config_identity.md`](../config_identity.md) | Current | 設定サーフェス + ROM アイデンティティフィンガープリント (issue #8) |
| [`../save_format.md`](../save_format.md) | Current | セーブ形式 + 互換性ゲート (issue #2) |
| [`../id_space.md`](../id_space.md) | Current | 型付き ID DEFAULT 対 ACTIVE 契約と上限切替 (issue #10) |
| [`debugtools.md`](debugtools.md) | Current | デバッグツールのテスター向けマニュアル＆技術リファレンス (issues #11/#599/#610/#621); 少数の非目標は同文書「Remaining #11 scope」参照 |
| [`../generated_data.md`](../generated_data.md) | Current, reference | 生成データプラットフォーム完全設計リファレンス (issue #5) |
| [`generated_data_tutorial.md`](generated_data_tutorial.md) | Current, tutorial | コントリビューター向け生成データ作成チュートリアル |
| [`starter_features.md`](starter_features.md) | Current | オプトイン4フラグ、型付きメカニクス／コンテンツ API、QoL と検証マトリクス (issue #6) |
| [`../aoe.md`](../aoe.md) | Current | 型付き有界 AoE 対象／効果、共通アイテムシーム、デフォルトオフ参照 (issue #42) |
| [`../autoplay.md`](../autoplay.md) | Current | 一時的青軍制御／テレメトリ、有界セマンティック終了、任意突撃委任、高速化忠実度比較 (issues #85/#86/#87/#88) |
| [`../custom_spell_effects.md`](../custom_spell_effects.md) | Current | デフォルトオフ型付きカスタム魔法ランタイム、厳格 FEditor サブセットアダプタ、パッケージ仕様、リソースとテストケース (issues #77/#78) |
| [`../portrait_resolver.md`](../portrait_resolver.md) | Current | 型付きデータ駆動顔グラフィック／ミニマグ解決器と検証契約 (issue #35) |
| [`../community_asset_coverage.md`](../community_asset_coverage.md) | Current | コミュニティ製アセット系統の所有・ビルド／ランタイムシーム・ギャップ一覧 (issue #59) |
| [`../asset_manifest.md`](../asset_manifest.md) | Current | バージョン付きアセットマニフェスト、生成既存シーム依存とアダプタ契約 (issue #60) |
| [`../battle_animation_packages.md`](../battle_animation_packages.md) | Current | 厳格バージョン付きコミュニティ戦闘アニメテキスト／PNG パッケージアダプタ (issue #62) |
| [`../portrait_packages.md`](../portrait_packages.md) | Current | 厳格整形済み顔グラフィックパッケージ、生成 FaceData 登録、テスター手順 (issue #63) |
| [`../tmx_map_layouts.md`](../tmx_map_layouts.md) | Current | フェイルクローズ TMX マップレイアウトアダプタと Tiled 作成境界 (issue #64) |
| [`../map_quality_lint.md`](../map_quality_lint.md) | Current | 宣言的ルール駆動マップ品質 Linter・自動修正 CLI (`check`/`dry-run`/`autofix`, issue #617) |
| [`../custom_terrains.md`](../custom_terrains.md) | Current | カスタムマップタイル量子化 CLI と汎用カスタム地形拡張シーム `TERRAIN_CUSTOM_0..14` (issue #708) |
| [`../custom_map_tilesets.md`](../custom_map_tilesets.md) | Current | GBA FE8 タイルセットハードウェア仕様・新規カスタムタイルセット作成パイプライン・章アセット拡張スロット `236..255` (issue #709) |
| [`localization.md`](localization.md) | Current | 安定ロケール／メッセージ ID、カタログ作成、設定／UI、予算とマトリクス (issue #18) |
| [`../patch_release.md`](../patch_release.md) | Current | 信頼済み BPS 専用最大プロファイル成果物とローカル検証契約 (issue #49) |
| [`../ui_presentation_registry.md`](../ui_presentation_registry.md) | Current | 型付き戦闘アニメ、章／画面マニフェスト、ユーティリティ設定レジストリ (issues #41/#43/#44) |
| [`../test-cases/README.md`](../test-cases/README.md) | Current | 登録済みテスター向けテストケースカタログ、スキーマ、段階網羅ライフサイクル (issue #54) |
| [`../test-cases/template.md`](../test-cases/template.md) | Template | 再利用可能なテスター手順テンプレート (issue #54) |
| [`../test-cases/foundation.md`](../test-cases/foundation.md) | Current | カタログ／チェッカー基盤テスト手順 (issue #54) |
| [`../test-cases/core-framework.md`](../test-cases/core-framework.md) | Current | コアフレームワーク・データ作成手順、プロファイル、負例、自動化 (issue #57) |
| [`../test-cases/optional-gameplay.md`](../test-cases/optional-gameplay.md) | Current | オプションゲームプレイ手順、プロファイル、負例、自動化 (issue #55) |
| [`../test-cases/presentation-audio-utility.md`](../test-cases/presentation-audio-utility.md) | Current | 演出・オーディオ・ユーティリティ手順、プロファイル、負例、自動化 (issue #58) |
| [`../test-cases/asset-authoring.md`](../test-cases/asset-authoring.md) | Current | ソースアセットアダプタ手順、負例、ランタイム証跡、後始末 (issue #62) |
| [`../test-cases/map-lint.md`](../test-cases/map-lint.md) | Current | ルール駆動マップ品質 Linter・自動修正手順 `TC-ASSETS-MAP-LINT-001` (issue #617) |
| [`../test-cases/workflow-governance.md`](../test-cases/workflow-governance.md) | Current | 信頼／即時プッシュ、WIP 可視化、CI 待機、手動ハンドオフ、スタック CI、ワークフローパイロット、兄弟ファミリーレビュー、メタデータ編集、安全な完了ワークツリー整理手順 (issues #93/#169/#171/#176/#177/#179/#207/#208) |
| [`../test-cases/debugtools.md`](../test-cases/debugtools.md) | Current | カーソルユニットエディタと有界音楽プレビュー手順、終了時負例、セーブ中立証跡 (issues #125 and #126) |
| [`../test-cases/localization.md`](../test-cases/localization.md) | Current | ローカライズとロケール永続化手順、セマンティックランタイム対応、負例 (issue #56) |
| [`../test-cases/patch-release.md`](../test-cases/patch-release.md) | Current | 信頼済み BPS 成果物の検証／適用と不正入力手順 (issue #49) |
| [`../test-cases/autoplay.md`](../test-cases/autoplay.md) | Current | 制御スモーク、有界セマンティック終了、1フェーズ突撃委任、高速化忠実度手順 (issues #85/#86/#87/#88) |
| [`../test-cases/codeql-alerts.md`](../test-cases/codeql-alerts.md) | Current | 通信闘技場および確認済み CodeQL アラート回帰手順 (issue #84) |
| [`../flashcart.md`](../flashcart.md) | Current | フラッシュカート安全ゲート: オートセーブ抑止、ヘッダマスク、EZ-FLASH OMEGA プロファイル (issue #558) |
| [`../test-cases/flashcart.md`](../test-cases/flashcart.md) | Current | 登録済みフラッシュカート安全および EZ-FLASH OMEGA テスター手順 (issue #558) |
| [`../unit_stat_debug_menu.md`](../unit_stat_debug_menu.md) | Current | 青／赤／緑／第4勢力の RAM 能力調整用マップデバッグメニュー (issue #578) |
| [`../test-cases/unit-stat-debug-menu.md`](../test-cases/unit-stat-debug-menu.md) | Current | マップユニット能力デバッグメニュー手順 `TC-UNITSTAT-001` (issue #578) |
| [`../test-cases/muzaipixel-fallback.md`](../test-cases/muzaipixel-fallback.md) | Current | MuzaiPixel CJK 欠字フォールバック手順 `TC-FONTS-MUZAIPIXEL-001` (issue #655) |
| [`../story_autoplay.md`](../story_autoplay.md) | Current | デフォルト有効のストーリー自動送り設定項目および会話中 `L` 切替機能 (issue #710) |
| [`../test-cases/story-autoplay.md`](../test-cases/story-autoplay.md) | Current | ストーリー自動送りテスター手順 `TC-UI-STORY-AUTOPLAY-001` (issue #710) |
| [`../game_localization_catalog.md`](../game_localization_catalog.md) | Current | FE8U 索引 CJK フルゲームカタログ生成、有界ランタイム、合成リンクゲート |
| [`../documentation-inventory.md`](../documentation-inventory.md) | Current | 認識対象 Markdown 完全網羅台帳 |
| [`../external-link-registry.md`](../external-link-registry.md) | Current | オフライン URL 所有・ステータス網羅台帳 |
| [`multilingual_docs.md`](multilingual_docs.md) | Current | 3言語 (`en`, `ja`, `zh-Hans`) README・コアドキュメント・Wiki 同期契約 (issue #627) |
| [`../upstream-porting.md`](../upstream-porting.md) | Current | 正規アップストリーム差分追跡ツール (issue #12) |
| [`issue-resolution-policy.md`](issue-resolution-policy.md) | Current, general policy | Issue 証跡／レビュー／法的境界の一般方針（競合時は開発ワークフロースキル優先） |
| [`../dump_extraction_plan.md`](../dump_extraction_plan.md) | Archival | 生バイナリからソースへの抽出ワークフロー |
| [`../lz_suffix_diagnostic.md`](../lz_suffix_diagnostic.md) | Archival | 隠しアセット LZ 診断手法 |
| [`../tsa_audit.md`](../tsa_audit.md) | Archival, point-in-time | タイルマップデータ監査スナップショット |
| [`../banim_asset_extraction.md`](../banim_asset_extraction.md) | Archival | 戦闘アニメアセット抽出手順 |
| [`../Banim_AnimScr_Decompilation_Report.md`](../Banim_AnimScr_Decompilation_Report.md) | Archival | 戦闘アニメスクリプトデコンパイル報告 |
| [`../Banim_TSA_Preservation_Report.md`](../Banim_TSA_Preservation_Report.md) | Archival | 戦闘アニメ TSA 保全報告 |

「Current」は継続保守され `master` と整合する文書を意味します。
「Archival」は特定時点またはアーカイブ経路専用の文書であり、モダンフレームワークに対する
再検証対象外です。「Template」は意図的に未記入のひな形です。

## マージ済み契約と将来リリース枠

Issue **#6**、**#10**、**#11**、**#13**、**#18** の実装は現在のソースツリーへ
マージ済みです。これは GitHub Issue の状態を主張・変更するものではありません。
それぞれのサポート対象サーフェスと明示的非目標は
[`architecture.md`](architecture.md#公開拡張境界) および
[`framework-support.md`](framework-support.md#マージ済みフレームワーク契約) に要約されています。

Issue **#9** は将来の作業として残っています。存在するのは現行の Issue 解決ポリシーと
未記入の移行テンプレートのみであり、いずれからもリリース自動化や現行リリース手順が
存在すると推測しないでください。
