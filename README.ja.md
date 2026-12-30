# Fire Emblem 8 Expansion

🌐 [English](README.md) | **日本語** | [简体中文](README.zh-Hans.md)

[![Build CI](https://github.com/laqieer/fireemblem8-expansion/actions/workflows/build.yml/badge.svg)](https://github.com/laqieer/fireemblem8-expansion/actions/workflows/build.yml)

![Fire Emblem 8 Expansion — モダン GCC/AAPCS エンジン＆拡張フレームワーク](preview/social-preview.png)

モダンな `arm-none-eabi` GCC/AAPCS ツールチェインで構築・リリースされる
**『ファイアーエムブレム 聖魔の光石』(GBA) 拡張フレームワーク**です。
このリポジトリは **GitHub テンプレートリポジトリ**として設定されており、
クリーンなコミット履歴から独自の改造 ROM や拡張キャンペーンをすぐに始められます。
拡張 ROM はソースからビルドされ、原作ゲームとバイト単位で一致する
必要は**ありません**。従来の agbcc ベースのデコンパイルビルドは、
バイト一致デコンパイル作業専用の明示的かつ分離された**アーカイブ**経路として
維持されています — [`docs/ja/archival-decomp.md`](docs/ja/archival-decomp.md)
を参照してください。

## 対応言語

本番ローカライズフレームワークは **英語**、**日本語**、**簡体字中国語**、
**フランス語**、**ドイツ語**、**スペイン語**、**イタリア語**に対応しています。
デフォルトは英語のままで、実用の多言語プロファイルはすべて 32 MiB ROM を
使用します。UI 検証用の派生疑似ロケール `qps-ploc` も利用できますが、
実際の翻訳ではありません。

永続プロファイルには `./configure --with-enabled-locales=... --with-default-locale=... \
--with-rom-size=32M`
を使用し、単発ビルドには名前付きの `expansion-modern-localization-profile-*`
Make ターゲットを使用します。完全なロケール対応表、テキスト作成手順、
来歴ルール、ランタイム言語切替の挙動、検証コマンドは
[`docs/ja/localization.md`](docs/ja/localization.md) を参照してください。

📚 **[ドキュメント完全目次](docs/ja/README.md)** — アーキテクチャ、
サポート対象一覧、ガバナンス、移行ガイドはこちらから確認できます。
**[プロジェクト Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-JA)**
ではこれらリポジトリの権威あるドキュメントへのナビゲーションポータルを提供すると同時に、
同梱のサンプル作品 **『グラド復興記』(Restoration of Grado)** の
3言語プレイヤー向け攻略・ゲームデータ Wiki も公開しています
（[简体中文](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-ZH) ·
[English](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-EN) ·
[日本語](https://github.com/laqieer/fireemblem8-expansion/wiki/Restoration-of-Grado-JA)）。

## 独自プロジェクトを始める

`fireemblem8-expansion` は **GitHub テンプレートリポジトリ**であるため、
自身のゲームや改造 ROM を作るためにフォークする必要はありません
（**Fork** はフレームワーク自体へ変更を還元する場合のみ使用します —
[`docs/ja/CONTRIBUTING.md`](docs/ja/CONTRIBUTING.md) 参照）。

> **実験的プレビュー:** フレームワーク向け全構成テスト、アーカイブ用 `agbcc` 経路、
> Git サブモジュール、同梱サンプルキャンペーンを省いた軽量なゲーム制作向け
> テンプレートをお探しの場合は、独立リポジトリ
> [`fireemblem8-starter`](https://github.com/laqieer/fireemblem8-starter)
> （**実験的プレビュー** — 最小プレイ可能スターター章・単一ジョブ Build CI）もお試しいただけます。

1. **テンプレートから新しいリポジトリを作成する:** GitHub 上で
   **[Use this template](https://github.com/laqieer/fireemblem8-expansion/generate)**
   （または **Use this template → Create a new repository**）をクリックするか、
   GitHub CLI (`gh`) で作成してサブモジュール込みで初期化します。

   ```bash
   gh repo create my-fe8-project --template laqieer/fireemblem8-expansion --public --clone
   cd my-fe8-project
   git submodule update --init --recursive
   ./scripts/quickstart.sh
   ```

   非公開リポジトリにする場合は `--public` の代わりに `--private` を指定してください。
   後からクローンする場合は `git clone --recurse-submodules <your-repo-url>` を使用します。
2. **プロジェクトのアイデンティティを設定する:** `config.mk` 内の
   `EXPANSION_ROM_TITLE`、`EXPANSION_ROM_GAME_CODE`、`EXPANSION_ROM_MAKER_CODE`、
   `EXPANSION_VERSION_*`、および（セーブ構造や意味を変更する場合）
   `EXPANSION_SAVE_COMPAT_EPOCH` を自身の作品に合わせて更新し
   （[`docs/config_identity.md`](docs/config_identity.md)・
   [`docs/save_format.md`](docs/save_format.md) 参照）、機能やロケール選択は
   `./configure` で永続化します。
3. **作品コンテンツを作成する:** リポジトリ内の `src/data/*.json`、`texts/`、
   `texts/expansion/`、`assets/`、`src/` を直接編集するか、
   [`docs/project_selection.md`](docs/project_selection.md) および同梱の
   [`examples/restoration-of-grado`](examples/restoration-of-grado/README.md)
   キャンペーンに倣って `examples/<name>/project.mk`（`FE8_PROJECT=<name>`）として
   プロジェクト入力を分離構成します。
4. **健全性検証と公開:** 著作権保護された ROM・セーブ・ステートセーブ・パッチを
   Git に含めないよう `python3 scripts/artifact_guard.py --revision HEAD` を守り、
   `make` と `make expansion-modern-linker-check` で検証してください。
   テンプレート活用の詳しい手順やフレームワーク更新の取り込み方法は
   [`docs/ja/quickstart.md`](docs/ja/quickstart.md#テンプレートから独自プロジェクトを開始する)
   を参照してください。

## クイックスタート

テンプレートから作成したリポジトリ（またはフレームワークのチェックアウト）のルートにて、
Ubuntu/WSL、Arch Linux、または macOS/Homebrew 環境で次を実行します。

```bash
./scripts/quickstart.sh [--rom /path/to/baserom.gba] [--legacy] [--refresh-agbcc]
```

デフォルトではモダンツールチェイン、ARM GDB デバッガ、mGBA GDB サーバーフロントエンド、
libmGBA プレイテストバックエンドを導入し（**agbcc は一切導入しません**）、
**サポート対象のモダン AAPCS リリース ROM**
(`build/expansion-modern/release/aapcs/fireemblem8.gba`) をビルド・起動検証します。
アーカイブ用の agbcc ベース `fireemblem8.gba` をビルドする場合のみ `--legacy` を指定してください。
ビルドに原作 ROM は**不要**です — `baserom.gba` は逆アセンブル比較ツール
`asmdiff.sh` でのみ使用します。

全フラグとトラブルシューティングは [`docs/ja/quickstart.md`](docs/ja/quickstart.md)、
正確なサポート対象ホスト・ツールチェイン・ターゲット一覧は
[`docs/ja/framework-support.md`](docs/ja/framework-support.md) を参照してください。

デフォルトは英語のみ・全スターター機能オフのため、設定手順は不要です。
永続的に機能を有効化する場合は GNU Autoconf フロントエンドを使用します。

```bash
./configure --enable-mechanics-hooks --enable-mechanics-sample
make
```

`configure` はプロファイル全体を検証し、Git 管理外の
`config.autotools.mk`/`GNUmakefile` を生成します。単発ビルド向けの直接
`make VAR=value` 上書きも引き続き利用できます。オプションコンテンツや
ロケールを有効化する前に
[`docs/config_identity.md`](docs/config_identity.md)、
[`docs/ja/starter_features.md`](docs/ja/starter_features.md)、
[`docs/ja/localization.md`](docs/ja/localization.md) を確認してください。

## デフォルトビルドの挙動

引数なしの `make`（または `make all`）は決定論的にモダンリリース AAPCS ROM を
ビルド・起動検証します — `tools/agbcc` 実行ファイルやライブラリを要求・ビルド・参照することは
一切ありません。

```bash
make                # equivalent to: make all
```

生成される GNUmakefile もすべての設定済みプロファイルでこの不変条件を維持します。
オートプレイプランナーはデバッグ専用のため、
`./configure --enable-autoplay-planner && make` は暗黙に別ターゲットへ切り替えず
明示的にフェイルクローズします。その永続プロファイルは次のように明示ビルドしてください。

```bash
make expansion-modern-boot-check MODERN_CONFIG=debug
```

同等の明示コマンドは次のとおりです。

```bash
make expansion-modern-toolchain-check
make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs -j$(nproc)
```

ビルド成果物を削除するには `make clean`（時間のかかる戦闘アニメ圧縮成果物を残す場合は
`make clean_fast`）を実行します。

## コントリビューター向けガイド

| やりたいこと | 参照先 |
| --- | --- |
| このテンプレートから独自のゲーム／改造 ROM プロジェクトを始める | [`docs/ja/quickstart.md`](docs/ja/quickstart.md#テンプレートから独自プロジェクトを開始する), [`docs/project_selection.md`](docs/project_selection.md) |
| ゲームデータを作成する（キャラクター・クラス・アイテム・章） | [`docs/ja/generated_data_tutorial.md`](docs/ja/generated_data_tutorial.md) |
| 型付きスターターコンテンツやメカニクス例を有効化・拡張する | [`docs/ja/starter_features.md`](docs/ja/starter_features.md) |
| 拡張 UI テキストやロケールカタログを作成する | [`docs/ja/localization.md`](docs/ja/localization.md) |
| モダンフレームワーク下で C ランタイムコードを書く・改修する | [`docs/ja/architecture.md`](docs/ja/architecture.md), [`docs/ja/quickstart.md`](docs/ja/quickstart.md) |
| ビルドをデバッグする、またはランタイム挙動を調査する | [`docs/ja/debugtools.md`](docs/ja/debugtools.md), `tools/gba-playtest/README.md` |
| 正規アップストリームのデコンパイル変更を追跡・移植する | [`docs/upstream-porting.md`](docs/upstream-porting.md) |
| 原作 ROM とバイト単位で一致するデコンパイル作業を行う | [`docs/ja/archival-decomp.md`](docs/ja/archival-decomp.md) |

完全なコントリビューション手順（準備、高速チェック、完全ゲート、PR 証跡）は
[`docs/ja/CONTRIBUTING.md`](docs/ja/CONTRIBUTING.md) を参照してください。

リポジトリ完結の開発フローは「quickstart → configure → JSON/コンテンツ・ロケールカタログ作成 →
ビルド → ホスト/ROM ゲート実行 → デバッグツールと libmGBA シナリオハーネスによる検証」です。
プロジェクト Wiki は任意のナビゲーション補助であり、開発フローに Wiki は不要です。

## このフレームワークで構築されたプロジェクト

`fireemblem8-expansion` を基盤に構築された作品の一覧は、同梱サンプルキャンペーン
**[『グラド復興記』(Restoration of Grado)](examples/restoration-of-grado/README.md)**
を含む
**[Fire Emblem 8 Expansion 製プロジェクト一覧](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-JA)**
Wiki ページをご覧ください。

このフレームワークを使ってゲーム・キャンペーン・ツールを構築された方は、
`docs/i18n/wiki_portal.json` への Pull Request または
[GitHub Issue](https://github.com/laqieer/fireemblem8-expansion/issues/new/choose)
を通じてぜひプロジェクトを追加してください。

## サポート・互換性・ガバナンス

- **サポート範囲**: [`docs/ja/framework-support.md`](docs/ja/framework-support.md)
- **アーキテクチャ概要**: [`docs/ja/architecture.md`](docs/ja/architecture.md)
- **コントリビューション・セキュリティ・著作権ガバナンス**: [`docs/ja/project-governance.md`](docs/ja/project-governance.md)
- **Issue クローズ・レビューポリシー**: [`docs/ja/issue-resolution-policy.md`](docs/ja/issue-resolution-policy.md)
- **多言語 README / ドキュメント / Wiki 同期仕様**: [`docs/ja/multilingual_docs.md`](docs/ja/multilingual_docs.md)

## 歴史的アップストリーム `[historical upstream]`

以下はこの拡張ベースが派生した元のデコンパイルプロジェクトの指標です。
来歴およびクレジットのための参考情報であり、このリポジトリの権威ある仕様ではありません —
[`docs/ja/project-governance.md`](docs/ja/project-governance.md#クレジットと下流コンテキスト)
を参照してください。

[![Code](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_code_percent&label=Code)](https://decomp.dev/laqieer/fireemblem8u/us)
[![Data](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_data_percent&label=Data)](https://decomp.dev/laqieer/fireemblem8u/us)
[![Functions](https://decomp.dev/laqieer/fireemblem8u/us.svg?mode=shield&measure=matched_functions_percent&label=Functions)](https://decomp.dev/laqieer/fireemblem8u/us)

[Upstream wiki](https://github.com/laqieer/fireemblem8u/wiki) · [FE Decomp Portal](https://laqieer.github.io/fe-decomp-portal/) · [decomp.dev](https://decomp.dev/laqieer/fireemblem8u/us)
