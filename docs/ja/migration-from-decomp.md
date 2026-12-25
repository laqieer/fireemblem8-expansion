# デコンパイルベース／agbcc ワークフローからモダンフレームワークへの移行

🌐 [English](../migration-from-decomp.md) | **日本語** | [简体中文](../zh-Hans/migration-from-decomp.md)

従来のデコンパイルベース／agbcc ワークフロー（`make fireemblem8.gba`、`asm/` に対する
バイト一致検証）に慣れたコントリビューターが、**サポート対象のモダン GCC/AAPCS
フレームワーク**へ移行するための実践ガイドです。
[`docs/ja/quickstart.md`](quickstart.md) や [`docs/archival-decomp.md`](../archival-decomp.md)
を置き換えるものではなく、両者の橋渡しを行います。

## このガイドの目的

歴史的に本リポジトリのデフォルトビルド・ツール・コントリビューションガイドは
すべてデコンパイル一致優先（agbcc、バイト完全一致出力）でした。現在はそれが
**明示的なアーカイブ専用のサポート外支線**となり、デフォルトかつサポート対象は
原作 ROM とのバイト一致を要しないモダンな `arm-none-eabi` GCC/AAPCS リリースビルドです。
理由については [`docs/ja/architecture.md`](architecture.md)、ガバナンスの位置づけは
[`docs/ja/issue-resolution-policy.md`](issue-resolution-policy.md#サポート対象のモダン経路とアーカイブ用デコンパイル経路)
を参照してください。

## ステップ別移行手順

1. **`make`/`make all` が agbcc ROM をビルドする前提を捨てる。** 現在は無条件に
   モダンリリース ROM（`build/expansion-modern/release/aapcs/fireemblem8.gba`）を
   ビルド・起動検証します。アーカイブ ROM をビルドする場合は明示的に指定してください。
   ```bash
   make legacy -j$(nproc)      # identical output to the old `make fireemblem8.gba`
   ```
2. **`--legacy` なしで quickstart を再実行する。**
   ```bash
   ./scripts/quickstart.sh
   ```
   これによりモダンツールチェイン + libmGBA（agbcc なし）を導入し、モダンリリース ROM を
   ビルド・起動検証します。全フラグとトラブルシューティングは
   [`docs/ja/quickstart.md`](quickstart.md) を参照し、`--legacy`/`--refresh-agbcc` は
   実際にデコンパイル一致作業を行う場合のみ指定してください。
3. **コンテンツ作成を生 C テーブルではなく生成データへ切り替える。**
   キャラクター・クラス・アイテム・支援・第2章スライスは `src/data/` 配下の
   検証済み JSON として記述し、型付き C89 へコンパイルします —
   [`docs/generated_data_tutorial.md`](../generated_data_tutorial.md) を参照してください。
   `build/generated/data/*.c` の手編集はいずれのビルド経路でもサポート対象外です。
4. **検証基準をバイト差分ではなくコンパイル／リンク／起動成功へ切り替える。**
   モダン経路の正当性は原作 ROM との一致ではなく、
   `expansion-modern-boot-check`/`expansion-modern-linker-check`（フレーム 0/60/120 の
   決定論的ランタイムフィンガープリント、予算／シフト／オーバーレイゲート）で判定します。
   `asmdiff.sh` やバイト一致検証はアーカイブ経路でのみ意味を持ちます。
5. **設定とデータの違いを把握する。**
   - モダン経路にはすべての ROM に埋め込まれる明示的かつバージョン付きの
     設定アイデンティティフィンガープリント（`config.mk` + `modern.mk` プリセット）があります —
     [`docs/config_identity.md`](../config_identity.md) 参照。アーカイブ経路にはこれがなく、
     `config.mk` の影響を受けない固定アイデンティティ（`src/rom_header.s`）を維持します。
   - チェックサム付きロケール設定サブレコードが予約末尾領域に明確な意味を与えたため、
     セーブ形式互換性は現在フォーマット／エポック 2 です。分類器はエポックより先に
     フォーマットを確認し、ホスト移行は非インプレースで行われます —
     [`docs/save_format.md`](../save_format.md) 参照。
   - issue #6 の4つのスタータースイッチはデフォルトオフで依存関係チェックを持ち、
     拡張ローカライズ文字列は原作の `MSG_*` から独立した安定 ID／カタログを使用します。
     [`../starter_features.md`](../starter_features.md) および
     [`../localization.md`](../localization.md) を参照してください。
6. **作成とテストをセットで切り替える。** データ編集後は `make generated-data-check`、
   カタログ／ロケール編集後は `make localization-test` を実行します。ランタイム変更時は
   デバッグ・リリース双方のモダンリンカチェックを実行し、アーカイブのバイト比較で
   モダン挙動証跡を代用しないでください。
7. **適切な Issue／PR 証跡テンプレートを選ぶ。** 変更対象経路（モダン／アーカイブ）を明記し、
   [`../../CONTRIBUTING.md`](../../CONTRIBUTING.md) の高速チェック／完全ゲート節にある
   該当経路のコマンドを実行してください。

## 変わらないこと

- アーカイブ agbcc 経路（`make legacy`）は削除されておらず、デコンパイル一致作業向けに
  壊れずそのまま利用できます。
- 個別の `asm/` 関数を `src/*.c` にデコンパイルする手順は、それが目的であれば引き続き
  [`docs/archival-decomp.md`](../archival-decomp.md) のとおりです。
- 生成データ一覧とマニフェスト（`reports/generated_data_*`）は最終的にどの ROM を
  ビルドするかに関わらず同じプラットフォームから生成されます。

## ロールバック境界

モダン経路の変更で即座に解決できない回帰が起きた場合でも、デコンパイル一致作業には
いつでも `make legacy`/`make fireemblem8.gba` へ戻れます — アーカイブ経路のビルド手順、
リンカスクリプト（`ldscript.txt`）、ヘッダ（`src/rom_header.s`）はモダン経路のいかなる変更からも
影響を受けません。アーカイブ経路を削除する、または削除を要求する移行手順は存在せず、
2つのビルド経路は設計上独立しています（[`docs/ja/framework-support.md`](framework-support.md) 参照）。
