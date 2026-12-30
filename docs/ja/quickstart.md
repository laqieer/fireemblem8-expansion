# Fire Emblem 8U クイックスタート

🌐 [English](../quickstart.md) | **日本語** | [简体中文](../zh-Hans/quickstart.md)

> [ドキュメント目次](README.md) の一部です。これはサポート対象のモダンフレームワーク
> （デフォルト）とアーカイブ agbcc 経路（`--legacy`）の両方を対象とした導入ガイドです —
> 完全なサポート対象ホスト／ツールチェイン／ターゲット一覧は
> [`framework-support.md`](framework-support.md)、手動のアーカイブ導入手順と
> デコンパイル作業自体は [`archival-decomp.md`](archival-decomp.md) を参照してください。

同梱の `scripts/quickstart.sh` ヘルパーを使って1コマンドでビルド環境を構築できます。
未対応パッケージマネージャ環境で実行する場合は下記トラブルシューティングの「未対応ディストリビューション」
または自動導入対象と CI 検証対象ホストの区別を示す [`framework-support.md`](framework-support.md)
を参照してください。

## 前提条件

- _（任意）_ 合法的に入手した **Fire Emblem: The Sacred Stones (USA)** の ROM。
  ビルドには**不要**であり、`asmdiff.sh` による逆アセンブル比較でのみ使用します。
  所持している場合はリポジトリルートに `baserom.gba` として配置するか、
  `--rom /path/to/rom.gba`（または `FIREEMBLEM8U_ROM=/path/to/rom.gba`）を指定します。
- sudo／管理者権限のある Ubuntu/WSL (apt)、Arch Linux/pacman、または macOS/Homebrew。
  スクリプトが依存パッケージを自動導入するのはこれらパッケージマネージャのみで、
  その他の環境でも手動導入で実行できます。
- 約 2.5 GB の空きディスク容量と、初回フルビルド用に最大 15 分程度の時間。

## テンプレートから独自プロジェクトを開始する

`laqieer/fireemblem8-expansion` は **GitHub テンプレートリポジトリ**です。
独自の『ファイアーエムブレム 聖魔の光石』改造 ROM、キャンペーン、またはメカニクス作品を
構築したい場合は、フォークではなくテンプレートから独立したリポジトリを作成してください
（**Fork** は `fireemblem8-expansion` へ変更を還元する場合のみ使用します —
[`CONTRIBUTING.md`](CONTRIBUTING.md) 参照）。

> **実験的プレビュー:** フレームワーク研究開発用テスト、アーカイブ用 `agbcc` ツール、
> Git サブモジュール、同梱サンプルキャンペーンを含まない軽量なゲーム制作向け
> 独立テンプレートとして、
> [`fireemblem8-starter`](https://github.com/laqieer/fireemblem8-starter)
> （**実験的プレビュー**）もお試しいただけます。

1. **プロジェクト用リポジトリを作成する:**
   - **GitHub Web UI:**
     **[Use this template](https://github.com/laqieer/fireemblem8-expansion/generate)**
     を開く（または GitHub 上で **Use this template → Create a new repository** を
     クリックする）ことで所有者とリポジトリ名を指定し、サブモジュール付きでクローンします。
     ```bash
     git clone --recurse-submodules <your-repo-url>
     cd <your-repo-dir>
     ```
   - **GitHub CLI (`gh`):** 1ステップで作成・クローンし、サブモジュールを初期化します
     （非公開にする場合は `--public` の代わりに `--private` を指定します）。
     ```bash
     gh repo create my-fe8-project --template laqieer/fireemblem8-expansion --public --clone
     cd my-fe8-project
     git submodule update --init --recursive
     ```
2. **ベースラインビルドを検証する:** 下の「ワンコマンド導入」にある
   `./scripts/quickstart.sh` を実行し、モダンツールチェイン／libmGBA を導入して
   初期 ROM のビルドと起動チェックが通ることを確認します。
3. **プロジェクトのアイデンティティとセーブ互換性を設定する:** `config.mk` を編集して
   `EXPANSION_ROM_TITLE`、`EXPANSION_ROM_GAME_CODE`、`EXPANSION_ROM_MAKER_CODE`、
   `EXPANSION_ROM_REVISION`、`EXPANSION_VERSION_*` を独自設定にします。
   セーブ構造体のレイアウトやフラグ／ブロックの意味を変更する場合は
   `EXPANSION_SAVE_COMPAT_EPOCH` を上げて、他ビルドのセーブデータが誤読されず安全に
   分類されるようにしてください（[`../config_identity.md`](../config_identity.md) と
   [`../save_format.md`](../save_format.md) 参照）。オプション機能フラグ、アイテム ID 上限、
   ROM サイズ（英語以外の実ロケールを使う場合は `32M`）、およびロケール選択は
   `./configure` で永続化できます。
4. **プロジェクトソースの構成方法を選ぶ:**
   - *リポジトリを直接カスタマイズする:* テンプレートから作成したリポジトリ内の
     `src/data/*.json`、`texts/`、`texts/expansion/`、`assets/`、`src/` を直接編集します。
   - *分離された `FE8_PROJECT` プロファイルを使う:* フレームワークのコアファイルを保ったまま、
     作品の差し替えテーブル・C プロバイダ・テキストカタログ・フォント・アセットを
     `examples/<name>/` 配下と `examples/<name>/project.mk` にまとめ、
     `make FE8_PROJECT=<name>` または `./configure --with-project=<name>` でビルドします
     （[`../project_selection.md`](../project_selection.md) および同梱の
     [`../../examples/restoration-of-grado/README.md`](../../examples/restoration-of-grado/README.md) 参照）。
5. **クリーンなリポジトリ履歴の維持とフレームワーク更新の取り込み（任意）:**
   - 著作権保護された ROM、ELF、SRAM セーブ、ステートセーブ、パッチ、または生成済みの
     `.lz`/`.4bpp`/`.8bpp`/`.gbapal` 出力は絶対にコミットしないでください —
     `python3 scripts/artifact_guard.py --revision HEAD` で検証できます。
   - テンプレートリポジトリは単一の新しい初期コミット履歴から始まるため、後から
     フレームワークの改善を取り込みたい場合はリモートを追加して cherry-pick またはマージします。
     ```bash
     git remote add framework https://github.com/laqieer/fireemblem8-expansion.git
     git fetch framework
     ```
   - 作品が公開できる状態になったら、
     **[Fire Emblem 8 Expansion 製プロジェクト一覧](https://github.com/laqieer/fireemblem8-expansion/wiki/Projects-Built-on-FE8-Expansion-JA)**
     への登録もぜひご検討ください。

## ワンコマンド導入

リポジトリルートで次を実行します。

```bash
./scripts/quickstart.sh [--rom /path/to/baserom.gba] [--legacy] [--refresh-agbcc]
```

デフォルト（`--legacy` なし）でスクリプトが行う処理は以下のとおりです —
**この経路ではいかなる agbcc も導入・実行されません**:

1. `--rom` パス（または `FIREEMBLEM8U_ROM`）が指定されている場合、`baserom.gba` をコピーします。ROM がなくても問題ありません（任意でありビルドに不要です）。
2. パッケージマネージャ（`apt`、`pacman`、または `brew`）を検出し、未導入の前提パッケージのみインストールします。
   - ツールチェイン（`arm-none-eabi-binutils`、`arm-none-eabi-gcc`、newlib ヘッダ、macOS では公式 Arm cask）
   - ARM デバッガ（apt では `gdb-multiarch`、pacman／Homebrew では `arm-none-eabi-gdb`）
   - libmGBA プレイテストバックエンドおよび GDB サーバーフロントエンド（apt では `libmgba-dev` + `mgba-sdl`、pacman／Homebrew では `mgba`）
   - `pkg-config` / `pkgconf`
   - `libpng`
   - `python3`, `pip3`, `numpy`, `pillow`
3. サブモジュールを取得します（`git submodule update --init --recursive`）。FE6 SIO リンクペイロードはモダン GCC を用いて [mgfembp](https://github.com/StanHash/mgfembp) サブモジュールからソースビルドされます — この経路ではいかなる agbcc 派生版も取得・ビルドされません。
4. `./build_tools.sh` で補助ツールをビルドします。
5. `arm-none-eabi-gdb` または `gdb-multiarch` を検査し、`make expansion-modern-toolchain-check` を実行した上で、`make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs -j"${jobs}"`（`nproc`、`sysctl -n hw.logicalcpu`、1 の順で並列数を決定）を実行し、完全なモダンオブジェクト／ELF／ROM チェーンをビルドして3つの起動チェックポイント（フレーム 0/60/120）を検証します。

成功すると次のように出力されます。

```
[✓] Modern build complete: /path/to/fireemblem8-expansion/build/expansion-modern/release/aapcs/fireemblem8.gba
```

## 永続的な機能設定 (GNU Autotools)

コミット済みのデフォルトを使う場合は設定手順は不要です。長い Make コマンドを毎回入力せず
機能・ロケール選択を永続化したい場合は、コミット済みの Autoconf 生成 `configure` スクリプトを実行してから
通常どおりビルドします。

```bash
./configure \
    --enable-mechanics-hooks \
    --enable-mechanics-sample \
    --enable-danger-overlay-menu
make
```

同梱のスターターコンテンツ例では、型付きアイテム上限の依存関係も指定する必要があります。

```bash
./configure \
    --enable-mechanics-hooks \
    --enable-starter-content \
    --with-item-id-cap=0xCE
make
```

本番 CJK プロファイルではロケールと必要な ROM サイズを指定できます。

```bash
./configure \
    --with-enabled-locales=en,ja,zh-Hans \
    --with-default-locale=ja \
    --with-rom-size=32M
make
```

`./configure --help` でサポートされる全オプションを確認できます。設定は出力書き出し前に検証され、
不正なフラグ依存・ロケール組合せ・アイテム上限・ROM サイズ・テキストシフトは即座に失敗します。
生成される `config.autotools.mk`、`GNUmakefile`、`config.status`、`config.log` は
Git 管理外の作業ツリーファイルであり、`make distclean` で通常のビルド成果物とともに削除されます。
専用の ROM／アセットレシピはコミット済み Makefile に残るため、従来の直接 `make VAR=value`
コマンドや引数なし `make` のデフォルト挙動も引き続き動作します。

引数なしの `make` と `make all` は `--enable-autoplay-planner` 指定後であっても常にモダンリリース
ターゲットを選択します。その永続プランナーフラグはデバッグ専用のため、引数なし Make は
暗黙にプロファイルを切り替えず明示的な案内を出してフェイルクローズします。設定済みプランナーは
`make expansion-modern-boot-check MODERN_CONFIG=debug` で明示ビルドしてください。
プランナー有効のまま明示的にリリースビルドを要求した場合もコンパイル前に失敗します。

## 導入後の流れ：設定・作成・テスト・デバッグ

1. サポート対象のリンク ABI は `MODERN_ABI=aapcs` に維持し、開発中は `MODERN_CONFIG=debug`、
   デフォルト経路では `release` を選びます。
2. 永続的なロケール／スターター機能選択は `./configure` で設定し、高度なアイデンティティ設定や
   単発ビルドでは [`../config_identity.md`](../config_identity.md)、
   [`starter_features.md`](starter_features.md)、
   [`localization.md`](localization.md) に従って `config.mk` または直接 `make`
   上書きを使用します。不正なロケール／フラグ／依存組合せはコンパイル前に失敗します。
3. 型付きゲームデータは `src/data/` 配下、拡張 UI テキストは `texts/expansion/` 配下で編集し、
   `build/generated/` 出力は手編集しないでください。手順は
   [`generated_data_tutorial.md`](generated_data_tutorial.md) を参照してください。
4. [`CONTRIBUTING.md`](CONTRIBUTING.md) の高速ホストチェックを実行し、
   その後デバッグ・リリース両方の `expansion-modern-linker-check` ゲートで
   ランタイム・セーブ・予算・シフトリンク・スターター・ローカライズ網羅を検証します。
5. 不具合診断には [`debugtools.md`](debugtools.md) および
   [`gba-playtest.md`](gba-playtest.md) の
   シナリオハーネスを使用します。レジスタ・スタック・シンボル・メモリ・制御フローの証跡が
   必要な場合は `arm-none-eabi-gdb`（推奨）または `gdb-multiarch` を使用してください。

### mGBA エミュレータ経由の ARM GDB

クロスコンパイル済み GBA 成果物はホスト上で直接実行できません。完全なデバッガチェーンを
次で検証してください。

```bash
make expansion-modern-gdb-smoke
```

このターゲットはモダンデバッグ ELF/ROM をビルドし、既定のローカルポート `2345` で
`mgba --gdb` をヘッドレス起動して ELF シンボル付きで ARM GDB をアタッチし、ARM レジスタ取得、
シンボルブレークポイント `AgbMain` の設定と到達、バックトレース表示、切断、および一時 ROM／
セーブディレクトリの削除までを実行します。バージョン確認だけではデバッガ証跡として認められません。

### アーカイブ用 `--legacy` 経路

代わりにアーカイブ用 agbcc ベースの `fireemblem8.gba` をビルドする場合は `--legacy`
（または暗黙にこれを含む `--refresh-agbcc`）を指定します — これはデコンパイル一致作業用の経路
（`CONTRIBUTING.md` 参照）であり、デフォルト／サポート対象ビルドではありません。
`--legacy` 指定時、スクリプトは追加で以下を行います。

1. `tools/agbcc/bin/agbcc` が既に存在するか確認します。存在すれば再利用し、なければ `.deps/agbcc`（Git 無視対象）に [`pret/agbcc`](https://github.com/pret/agbcc) をクローン＆ビルドして `tools/agbcc` へ導入します。いつでも `--refresh-agbcc` で強制再導入できます。
2. モダン起動チェックの代わりに `make legacy -j"${jobs}"`（既存の `make fireemblem8.gba -j"${jobs}"` と同一の明示的なアーカイブ別名）を実行して `fireemblem8.gba` を生成します。引数なしの `make`/`make all` は無条件にモダンリリース経路をビルドする仕様（issue #15）であり、アーカイブビルドへ振り向ける環境変数や `make` コマンドライン変数は存在しないため、quickstart は上書き変数ではなく `legacy` ターゲットを直接指定します。初回ビルドでは FE6 SIO サブビルド向けに mgfembp 独自の agbcc 派生版 (`010110-ThumbPatch`) も取得・ビルドされますが、これが使用されるのはアーカイブ経路のみです。

成功すると次のように出力されます。

```
[✓] Legacy build complete: /path/to/fireemblem8-expansion/fireemblem8.gba
```

## トラブルシューティング

- **ROM がない** – `baserom.gba` は任意であり、なくてもビルドできます。`asmdiff.sh` を
  使う場合のみ `--rom /path/to/rom.gba`（または `FIREEMBLEM8U_ROM=/path/to/rom.gba`）を指定してください。
- **sudo/root 権限がない** – apt/pacman による導入には管理者権限が必要です。sudo がない場合、
  スクリプトは停止して前提パッケージの手動導入を案内します。Homebrew は sudo なしで動作します。
- **未対応ディストリビューション** – 前提ツール（`arm-none-eabi` ツールチェインおよび GDB、
  libmGBA、pkg-config、libpng、python3、pip、numpy、pillow）を手動導入してからスクリプトを再実行してください。
  PATH 上にツールがあればパッケージ導入をスキップします。
- **デバッガ不足** – Ubuntu/WSL では `gdb-multiarch`、Arch/Homebrew では `arm-none-eabi-gdb` を
  導入してください。どちらのデバッガでも ARM アーキテクチャを選択できない場合、quickstart は対処可能なエラーで失敗します。
- **エミュレータ GDB サーバー不足** – Ubuntu/WSL では `mgba-sdl`、Arch/Homebrew では `mgba` を
  導入してください。デフォルトの quickstart は `mgba --gdb` を要求します。実際のリモートデバッグ経路の検証には
  `make expansion-modern-gdb-smoke` を実行してください。
- **導入済みツールチェイン** – スクリプトは `arm-none-eabi-*` バイナリを検出し再導入をスキップします。`--legacy` の既存 `tools/agbcc` も再利用されます。新しく入れ直す場合は `./scripts/quickstart.sh --legacy --refresh-agbcc` を実行してください。
- **古い Arch パッケージデータベース** – スクリプトは部分的な `pacman` アップグレードを決して行いません。
  完全な `sudo pacman --sync --refresh --sysupgrade` を完了してから再実行してください。
- **再ビルドが遅い** – 2回目以降は高速です。モダンの差分ビルドでは
  `make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs -j4`
  （または適切な並列数）を手動実行するか、同等の引数なし `make -j4`/`make all -j4`
  （現在はこれがデフォルトリリース経路）を実行してください。`--legacy` 再ビルドには
  `make legacy -j4`（または既存の `make fireemblem8.gba -j4`）を明示指定します。

スクリプト完了後は、表示された ROM パスをお好みのエミュレータで起動するか、ソース改変を始められます。

## モダン GCC コンパイル専用オブジェクトコホート

モダンブートストラップは、検証済みの C ファイル集合（ここに固定数を書かず、現在の作業ツリーに対する実数は
`make print-MODERN_COHORT_C_OBJECTS` で再現してください）と少数の手書きアセンブリファイル（後述）を
ARM 再配置可能オブジェクトへコンパイルします。このコホートターゲット自体は ELF や ROM をリンク**しません** —
より完全なモダンチェーン（`expansion-modern-elf` → `expansion-modern-rom` →
`expansion-modern-boot-check`、後述）こそがデフォルト quickstart 経路でビルド・起動検証される
サポート対象リリース ROM であり、レガシー ROM に代わるデフォルト／サポート対象出力です。
`--legacy` はアーカイブ／デコンパイル作業用に残されています。引数なしの `make`/`make all`（issue #15）は
quickstart スクリプト不要かつ `tools/agbcc` 実行ファイル・ライブラリを一切参照せずに同じモダンリリース ROM を
直接ビルド・起動検証します。アーカイブ経路へ入るには明示的に `make legacy`（既存の
`make fireemblem8.gba` と同等）を指定します。モダン版の `ap.o`、セーブオブジェクト群
（`bmsave-misc.o`、`bmsave-gmap.o`、`bmsave-lib.o`、`bmsave.o`、`bmsave-xmap.o`）、
輸送隊／コンテナオブジェクト（セーブ依存閉包のため `ClearSupplyItems` と `GetConvoyItemArray` を
定義するがセーブオブジェクト自体ではない `bmcontainer.o`）、Proc スケジューラオブジェクト（`proc.o`）、
ハードウェア／入力オブジェクト（`proc.o` の `Proc_Start` を呼ぶ `hardware.o`）、および `AgbMain` を
定義するオブジェクトは*このターゲットの下では*コンパイル専用です。`expansion-modern-cohort` 自体は
ELF や ROM をリンクしないため、このターゲット単体ではリンク・実行されません。ただし、これらが
まったくリンクされないという意味ではありません — コホートの C ソースは `MODERN_ALL_C_SOURCES` の
厳密な部分集合であり、コホートとフル／リンクターゲットは同じ分離出力ツリー
`build/expansion-modern/<config>/<abi>/` を共有するため、所定の `MODERN_CONFIG`/`MODERN_ABI` で
構築済みのコホートオブジェクトは、一致する `MODERN_CONFIG` と `MODERN_ABI=aapcs`（リンク系ターゲットが
受け入れる唯一の ABI）で後続の `expansion-modern-elf`/`-rom`/`-boot-check` を実行する際に再コンパイルされず
再利用されます — すなわち、完全チェーン実行時にモダン AAPCS ROM へリンク・実行されるオブジェクト群そのものです。
`proc.o` と `hardware.o` はセーブでもコンテナでもなく、コホート内部の Proc・キー／VBlank 依存を閉じるもので、
単体で OAM・ソフトリセット・コールバック・ABI・SRAM・EWRAM オーバーレイ等のランタイム準備完了を
主張するものではありません。クロス ABI レイアウト検査はワールドマップセーブ構造体を対象としますが、
コールバック・ABI・SRAM・EWRAM オーバーレイ・セーブ永続化の準備完了を主張するものではありません。

コホートはまたデコンパイルしてはならない手書きアセンブリファイル（`CONTRIBUTING.md` 参照）もアセンブルします。
`libagbsyscall.o` は自己完結した BIOS SWI トランポリン群（`SoftReset`、`SoundBiasReset`、
`SoundBiasSet` など）であり、`arm.o` と `arm_call.o` は結合した ARM/Thumb インターワークペア
（`arm_call.o` の Thumb トランポリンが `arm.o` の ARM 関数へ直接分岐するため同時昇格）です。
これらにより以前の未解決シンボル 17 個（debug/aapcs 未解決集合は 139 から 131 へ移行、
`ClearOAMBuffer`、`SoftReset`、`SoundBiasReset`、`SoundBiasSet` を含む）が閉じられる一方、
`arm.o` が参照し未定義の 9 個の IWRAM/ROM データグローバル（`gBmMapTerrain`、`gBmMapUnit`、
`gMovMapFillStPool1`、`gMovMapFillStPool2`、`gMovMapFillState`、`gMsgHuffmanTable`、
`gMsgHuffmanTableRoot`、`gWorkingBmMap`、`gWorkingTerrainMoveCosts`）が露出します。
`arm.s` のエクスポート関数 13 個は `include/functions.h` でまだ型定義されていません
（多くは仮の `// ??? Name(???);` コメントです）。このコホート昇格は手書きソースをそのまま
アセンブルするだけで、それらの型付け・リンク・起動・ランタイム準備完了は主張しません。

GCC、binutils、newlib ヘッダ、および ARM デバッガを導入してください。パッケージ名は
Ubuntu/WSL で `gcc-arm-none-eabi`、`binutils-arm-none-eabi`、`libnewlib-arm-none-eabi` と
`gdb-multiarch`、Arch で `arm-none-eabi-gcc`、`arm-none-eabi-binutils`、`arm-none-eabi-newlib`、
`arm-none-eabi-gdb`、macOS では公式 Homebrew cask の `gcc-arm-embedded` と `arm-none-eabi-gdb` です。

```bash
brew install --cask gcc-arm-embedded
brew install arm-none-eabi-gdb
```

このコホートに Homebrew core の `arm-none-eabi-gcc` formula を使用しないでください。
ターゲットヘッダなしで構成されています。既に導入済みで優先されている場合は
`brew uninstall arm-none-eabi-gcc` を実行して上記 cask を導入し、quickstart を再実行してください。
スクリプトは導入後に `<stdlib.h>` と `global.h` の両方を検証します。

デフォルトでは既存の `PREFIX`（既定 `arm-none-eabi-`）で選ばれるシステムツールチェインが使われます。
Ubuntu の `/usr/include/newlib` は存在すれば自動検出されるため、apt 環境では単純に以下を実行できます。

```bash
make expansion-modern-toolchain-check
make expansion-modern-cohort
```

出力は `build/expansion-modern/<config>/<abi>/` 配下に分離されます（C オブジェクトは `src/` 配下、
手書きアセンブリオブジェクトは各ソースのディレクトリに合わせ `src/` と `asm/` 配下、ソースごとに `.o`/`.d` ペア1組）。
現在の作業ツリーにおける C・アセンブリ・合計オブジェクト数はここに書かれた数値を当てにせず
`make print-MODERN_COHORT_C_OBJECTS`、`make print-MODERN_COHORT_ASM_OBJECTS`、
`make print-MODERN_COHORT_OBJECTS` で再現してください。`MODERN_CONFIG=debug`（`-Og -g`、既定）または
`MODERN_CONFIG=release`（`-O2 -g0 -DNDEBUG`）を選択でき、`MODERN_ABI=aapcs`（GCC 標準 ABI、
リンク出力でサポートされる唯一の選択）または `MODERN_ABI=apcs-gnu`（EABI5 ランタイムライブラリと
非互換なコンパイル専用レイアウト比較用）を選択できます。言語モードは `-std=gnu11` のまま、
通常の（non-static）`inline` 定義が旧 agbcc と同様に外部シンボルを出力し続ける目的でのみ
`-fgnu89-inline` を追加しており、全面的な GNU89 言語モードへの切替ではありません。

展開済み／ローカルツールチェインを使う場合は Makefile を編集せず汎用上書き変数を使用してください。
スペースを含むパスにも対応しています。

```bash
make expansion-modern-cohort \
  MODERN_TOOLCHAIN_ROOT="/path with spaces/toolchain/usr" \
  MODERN_BINUTILS_DIR="/path with spaces/binutils" \
  MODERN_NEWLIB_INCLUDE="/path with spaces/newlib"
```

`MODERN_BINUTILS_DIR` は GCC へ `-B<dir>/` として渡され、GCC が既にターゲットヘッダを見つけられる場合
`MODERN_NEWLIB_INCLUDE` は任意です。実行ファイルを直接指定するには `MODERN_CC` と `MODERN_OBJDUMP`
を使用できます。`build/expansion-modern` のみを削除するには `make expansion-modern-clean` を実行します
（共有の分離出力ツリーを使っているため、後述のフルソース出力もあわせて削除されます）。

### フルソースモダンコンパイルターゲット

`expansion-modern-all` は現在サポートされているすべての翻訳単位 — すべての権威ある C ファイル
（生成される `src/msg_data.c` を含む通常の `src/*.c` ソースと、`src/data/**` 配下の前処理データファイル。
現在の内訳は `make print-MODERN_ALL_C_OBJECTS` と `make print-MODERN_ALL_DATA_OBJECTS` で再現）および
高速コホートと同じ手書きアセンブリファイル（`make print-MODERN_ALL_ASM_OBJECTS`） — を
再配置可能オブジェクトへコンパイルします。`expansion-modern-cohort` と同様に ELF やモダン ROM は
リンクしません。`expansion-modern-cohort` が高速・デフォルトの依存閉包向け移行ターゲットであり、
`expansion-modern-all` はソースツリーの拡大に伴い全サポート対象ソースがモダン GCC で引き続き
コンパイルできることを証明する包括ターゲットです。

```bash
make expansion-modern-toolchain-check
make expansion-modern-all
```

出力は高速コホートと同じ分離ツリー `build/expansion-modern/<config>/<abi>/` へ配置されます
（コホートの C ソースは `MODERN_ALL_C_SOURCES` の厳密部分集合であるため、`expansion-modern-cohort` で
構築済みのオブジェクトは再コンパイルされません）。ソースごとに `.o` と主 `.d` のペアが生成され、
合計数は本文の数値ではなく `make print-MODERN_ALL_OBJECTS` で再現してください。
`MODERN_CONFIG`、`MODERN_ABI`、および上記のツールチェイン上書き変数もすべて同様に適用されます。

`src/data/**` 配下のデータファイルはモダン GCC が直接扱えない `INCBIN_U8`/`INCBIN_U16` の
バイナリ／グラフィックアセットを埋め込んでいます。各ファイルは2段階でコンパイルされます。まず
`tools/preproc` が `#include` 指令をそのまま残しつつ `INCBIN_*` マクロを中間ファイル `<name>.pre.c` に
展開し、次にモダン GCC が自身の `-MMD`/`-MP` ヘッダ追跡付きでそれをコンパイルします。
純粋な `expansion-modern-all` 要求はレガシー依存機構を省略する暗黙の `NODEP=1` 抑止を継承するため、
モダンビルド自身のアセット追跡を `NODEP` で無効化しません（無効化すると INCBIN 再ビルド検出が
静かに失われるため）。直接レガシー非 C オブジェクトを併記する混在要求では、そのオブジェクトの
scaninc 鮮度を意図的に保持します。代わりに各データ C ソースでは `tools/scaninc` が未前処理の元ソースを
1度走査し、`<name>.pre.c` の真の前提（`<name>.c` と走査された全 `INCBIN_*`/`#include` パス）を
宣言する決定論的な `<name>.assets.d` を生成します。通常の（非データ）C ソースには GCC 自身の
`cpp -MM -MG`（未生成ヘッダを生成対象とみなす）による並列 `<name>.headers.d` を生成します。
scaninc の `#include` 走査はディスク上にまだ存在しないヘッダ（例：`json_data_rules.mk` 由来の
JSON 生成ヘッダ）を静かにスキップして発見できないためです。`.assets.d`/`.headers.d` はどちらも
`$(wildcard ...)` 経由ではなく直接 `include` されるため、GNU Make の「include 済み makefile を
再生成して再起動する」仕様により、不足する生成アセットやヘッダが通常の前提として（その `Makefile` が `modern.mk` を
`include` しているため、トップレベル `Makefile` の既存生成／圧縮ルール経由で同一実行内に）解決され、
事前ビルドなしの初回実行でも `.pre.c`/`.o` レシピより前に生成されます。参照アセットの一部
（例：`.4bpp.lz` グラフィック）自体も、コミット済みの非圧縮ソースからこれらルールで生成されます。
一致ファイルも生成ルールもない参照を持つデータ／通常 C ソースは、不足アセットやヘッダ名を明示する
GNU Make の「No rule to make target」エラーで即座に失敗します。このターゲットも再配置可能オブジェクト
のみを生成し、ELF や ROM はリンクしません。`MODERN_ALL_C_SOURCES`、`MODERN_ALL_DATA_C_SOURCES`、
`MODERN_ALL_ASM_SOURCES`（一方の上書きが他方を空にしないよう `MODERN_COHORT_ASM_SOURCES` とは
別リスト）はサポート対象ソース全体が既定値であり、コホート変数と同様に上書きできます。

### モダン拡張 ELF ターゲット

`expansion-modern-elf` はすべてのモダンオブジェクト（作業ツリーでの実数は
`make print-MODERN_ALL_OBJECTS` で再現）、モダンランタイムライブラリ（`-lc -lnosys -lgcc`）を
使用し、agbcc ライブラリを一切使わず完全なモダン ELF をリンクします。セクション指向の
`linker/expansion.ld` が ROM、IWRAM、永続 EWRAM、排他的 EWRAM オーバーレイを管理します。
永続 EWRAM は最大オーバーレイの直後から開始され、リンカアサートが孤立セクション・重複・メモリ超過を拒否します。

```bash
make expansion-modern-elf MODERN_CONFIG=debug MODERN_ABI=aapcs
```

出力は `build/expansion-modern/<config>/<abi>/` 配下に生成されます。
- `fireemblem8.elf` — リンク済みモダン ELF（エントリ `Init` は `0x08000000`）
- `fireemblem8.map` — リンカマップ
- `link/` — 決定論的オブジェクト一覧とリンク設定スタンプ

このターゲットはレシピ実行時に設定済み `MODERN_CC` からモダン `libgcc.a`、`libc.a`、`libnosys.a` の
パスを自動探索します。自動探索に失敗した場合は `MODERN_NEWLIB_LIB` で特定の newlib ライブラリ
ディレクトリを指定してください。`MODERN_LD` の既定値は `$(PREFIX)ld` または
`$(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)ld` です。

FE6 SIO マルチブートペイロードはモダン GCC を用いて `mgfembp` サブモジュールソースからビルドされます
（`expansion-modern-mgfembp`）。コンパイラと最適化の違いによりモダンバイナリは設計上過去の SHA と
異なりますが、親側の起動挙動は検証済みです。自動マルチブートテストが存在しないため、SIO 通信ケーブル
プロトコルのタイミングは文書化された残余リスクのままです。mgfembp 自身のビルド系を通るレガシーアーカイブ経路では
引き続き元のバイト一致バイナリを別途生成できます。

ELF ターゲット単体は未定義シンボルゼロの完全リンクを証明します。挙動検証には下記の ROM／ランタイム
ターゲットを使用してください。

**IWRAM シンボル配置**: 性能上重要な8つのシンボル（`ReadSramFast`、`VerifySramFast`、
`gSoundInfo`、`gMPlayJumpTable`、`gCgbChans`、`gMPlayMemAccArea`、`SoundMainRAM_Buffer`、
`gText_GoldBox`）はシンボル単位の BSS セクション経由でレガシーと同一の IWRAM オフセットへ配置されます。
この扱いが必要なソースファイルには `-fdata-sections` を与え、モダン GCC がクリーンリンカで固定配置
できる `.bss.<symbol>` セクションを出力するようにします。どのソースにこの上書きを適用しているかの
現行ソースは `modern.mk` の「IWRAM-placed symbols need per-symbol BSS sections」ブロックであり、
IWRAM 配置が増えるにつれ拡張されるため、固定リストを信用せずそのファイル内で `-fdata-sections` を
検索してください（例：`grep -n -- '-fdata-sections' modern.mk`）。
前処理されるアセット／データ C コンパイルはすべて `-fno-toplevel-reorder` を使用します。これらソースには
意図的な宣言順およびバイト隣接契約が残っており、難易度メニューのパレットは隣接シンボルをまたぎ、
章タイトル／セーブスロットのパレットブロックはモダン GCC が論理パレット表へパディングを挿入しないよう
明示的な2バイトアライメントも必要とします。いずれの契約に違反してもパレットコピーが無関係なバイトを
読み出します（issue #19）。また固定配置の戦闘アニメテーブルオブジェクトは `linker/expansion.ld` で
ベース名により選択されます。`EXCLUDE_FILE` が入力ベース名に一致する一方、モダンオブジェクトパスは
ビルドルート配下に配置されるためです。シフトレイアウト検証器はテーブル先頭と配列をレガシーの
`0x08C00000`/`0x08EE0000`/`0x08EF8000` アドレスへ固定していることを検査します。

`src/banim-ekrbattle.o` も `-fno-toplevel-reorder` を使用します。そのオーバーレイ EWRAM バッファには
ランタイムのシンボル間オフセット契約（`gBanimOaml + 0x5800`、`gBanimScrLeft + 0x2A00`、および隣接する
4つの `0x1000` 画像バッファ）があるためです。宣言順が反転すると戦闘開始スプライト変換がスタックバッファを
超過して未定義命令ベクタへ落ちます。シフトレイアウト検証器はベース ELF とシフト ELF の双方で
これらの相対スパンを検査します。

ユニット一覧のソート・タイルマップ・テキスト・ページ切替・アイコンバッファは1つの順序付きオーバーレイです。
モダンビルドでは番号付きサブセクション `ewram_overlay_0.unitlist.*` に出力し、リンカがオーバーレイ 0 の
残りより先にそれらをソート配置します。検証器は `gSortedUnitsBuf` から `gUnitlistscreen_9` までの
全スパン連鎖を検査します。モダン設定画面に追加された Language 行は14番目の項目で、2タイル描画が
BG 行 31 から始まるため、32x32 タイルマップバッファ外へ書き込まないよう2行目タイルを明示的に行 0 へ
折り返してアイコンとテキストを描画します。Language 行は有効ロケールが4つまでならインライン選択
（簡潔なロケールラベルが同じ値行を共有）を行い、5つ以上のビルドでは先頭3つと `More` を表示し、
`More` を選んだ場合のみ残りロケールのサブメニューを開きます。そのサブメニュー動作中は設定画面の
ヘッダを表示したまま自身のカーソル／スクロールスプライトを抑止し、終了コールバックが後始末後に
表示6行とヘルプテキストを再描画します。

`UnpackUiFrameBuffered()` は UI フレームグラフィックを `gFadeComponentStep` で終わるスクラッチ領域へ
展開します。そのためモダンリンカは同シンボルを `gGenericBuffer` と `gOpAnimSt` の直後に配置し、
`gMainCallback` がその範囲外にあることをアサートします。仮に GCC がコールバックをフェード配列の直前に
配置すると、戦闘予測を閉じた際に展開フレームデータで上書きされ、攻撃確定のたびにハングしたように見えます。

`src/agb_sram.o` は別途 `-fno-toplevel-reorder -fno-reorder-functions` を受け取ります。
`SetSramFastFunc()` が隣接関数アドレスの差分からコピーサイズを計算して
`ReadSramFast_Core`/`VerifySramFast_Core` をランタイムで IWRAM スクラッチバッファへ転送するため、
ソース宣言順の連続性を前提とするレガシー agbcc の慣用句を明示的な関数順序フラグで安全に保護しています。

### モダン ROM および決定論的起動チェックターゲット

`expansion-modern-rom` はモダン ELF を分離された 16 MiB または 32 MiB の GBA ROM へ変換して
ヘッダを検証し、`expansion-modern-boot-check` はその ROM に対してリポジトリ既存の behavior ポリシー
プレイテストフィンガープリントを実行し、（単なるリンク成功ではなく）フレーム 0/60/120 における
決定論的な実行進行を証明します。

```bash
make expansion-modern-rom MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-rom MODERN_CONFIG=release MODERN_ABI=aapcs
make expansion-modern-boot-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-boot-check MODERN_CONFIG=release MODERN_ABI=aapcs
make expansion-modern-linker-check MODERN_CONFIG=debug MODERN_ABI=aapcs
make expansion-modern-linker-check MODERN_CONFIG=release MODERN_ABI=aapcs
```

出力は `build/expansion-modern/<config>/<abi>/` 配下に生成されます。
- `fireemblem8.gba` — パディングおよびヘッダ検証済みのフラットなモダン ROM

`expansion-modern-rom` はレガシー `%.gba` ルールと同じ `--strip-debug -O binary --pad-to 0x9000000 --gap-fill=0xff`
フラグで `$(MODERN_ELF)` を objcopy し、続けて `scripts/modernize/verify_rom_header.py` により
厳密な 16 MiB サイズ、タイトル／ゲームコード／メーカーコード／固定バイト、および `0xA0..0xBC` から
再計算したオフセット `0xBD` のチェックサムバイトをその場で検証します。検証に失敗した場合は
古い不正イメージが静かに再利用されないよう ROM を削除します。`MODERN_OBJCOPY` は
`MODERN_LD`/`MODERN_OBJDUMP` と同様に解決され（`$(PREFIX)objcopy` または
`$(MODERN_TOOLCHAIN_ROOT)/bin/$(PREFIX)objcopy`）、直接上書きすることも可能です。

`expansion-modern-boot-check` はまず `expansion-modern-boot-preflight` を実行し、
`tools/gba-playtest/scenarios/boot.json` と `tools/gba-playtest/fingerprints/boot.json` の存在および
libmGBA プレイテストバックエンドの可用性（`gba_playtest.py backend-check`）を確認します。
問題があれば分かりにくい下流クラッシュではなく（再実行すべき正確な backend-check コマンドを含む）
対処可能なエラーで失敗します。続いて ROM をビルドし、3つのチェックポイントすべて（フレーム 0/60/120）に
対して `gba_playtest.py verify --policy behavior` を実行します（フレーム 0 のみの検査へ弱体化することは
ありません）。モダン ROM はレガシーベースラインとバイト一致しないため、`--policy exact-rom` ではなく
`--policy behavior` が必須です。このターゲットは ROM バイト同一性を主張せず、両 ROM が同じ決定論的
ランタイム状態へ到達することのみを検証するため、behavior ポリシーの期待フィンガープリントでは
未使用の ROM アイデンティティメタデータを省略しています。

libmGBA プレイテストバックエンドの導入手順は他の `tools/gba-playtest` 利用者と同じです —
コンパイラ／ライブラリ要件は同ツールのドキュメントを参照してください。`expansion-modern-linker-check` は
さらに設定固有のタイトルフィンガープリント、決定論的予算ドリフト、残存再配置のオーバーレイ横断解析、
生アドレススキャン、およびスタートアップと戦闘アニメの固定配置を保ったまま `+0x40000` シフトさせた
起動／タイトル実行検証を追加します。

## テスター向け手順

[`TC-CORE-001`](../test-cases/core-framework.md#tc-core-001-modern-default-build-and-archival-split)
には、サポート対象のモダンデフォルトビルド手順、明示的なアーカイブ境界、および対応する
セマンティックツールチェイン／リンカ自動化が記録されています。
