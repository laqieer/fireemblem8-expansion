# プロジェクトガバナンス

🌐 [English](../project-governance.md) | **日本語** | [简体中文](../zh-Hans/project-governance.md)

このドキュメントはコントリビューションガバナンス、セキュリティ報告、
著作権・来歴の境界、クレジット、およびサポート・互換性ポリシーの入口です。
内容を重複させるのではなく、より深い単一ソースの権威ドキュメントへリンクします。

## コントリビューションガバナンス

Issue のクローズ、レビュー運用、およびベースライン／フィンガープリント審査に関する
一般的なガバナンス文書は [`docs/ja/issue-resolution-policy.md`](issue-resolution-policy.md)
です。機能要求およびバグ修正では、一般的なレビュー・クローズ記述と競合するあらゆる箇所で
プロジェクト固有スキル [`development-workflow`](../../.github/skills/development-workflow/SKILL.md)
が優先されます。要約すると次のとおりです。

- Issue クローズはチェッカー出力ではなく、関連 PR／Issue 内に平文で記録する
  証跡ベースの判断です（確定スコープ、実際に実行した全検証コマンドと結果、
  挙動に影響し得る場合のランタイム／プレイテスト証跡）。機能要求とバグ修正では
  プロジェクトスキルが権威を持ち、人手レビューや承認を要求せず、証跡が揃えば
  自律マージとクローズを許可します。意図的に機械可読な証跡スキーマは設けていません。
- `.github/CODEOWNERS` はベースライン／フィンガープリントおよび成果物ガバナンスパスに
  対して `@laqieer` をレビュアーとしてリクエストしますが、**それ単体では何も必須化・
  ブロックしません** — 強制するのはリポジトリのブランチ保護／ルールセットのみです。
- `python3 scripts/artifact_guard.py --revision HEAD` は構造的な Git オブジェクト
  チェッカー（ROM/ELF/セーブ/ステートセーブ/パッチ/生成圧縮アセットおよび特定のルート
  出力を拒否）です。**法的または著作権クリアランスではありません** —
  下記の「著作権と来歴」を参照してください。
- すべての PR で [`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md)
  のチェックリスト形式を使用します。
- [`.github/ISSUE_TEMPLATE/`](../../.github/ISSUE_TEMPLATE/) 配下の構造化機能要求・
  バグ報告フォームを使用します。開発ワークフローが参照するレビュー／トリアージ証跡を
  入力する設計になっています。

高リスクまたは大規模な変更では、[有界兄弟ファミリーレビュー契約](../workflow-pilot.md#sibling-family-review-convergence)
および対応する[登録済みケース](../test-cases/workflow-governance.md#tc-workflow-review-family-001-expand-valid-findings-across-complete-sibling-families)
も使用します。リモートレビュー前に1回の独立した読み取り専用レビューを実施し、
妥当な指摘は有限のソース根拠に基づく兄弟ファミリー全体へ展開します。3回目の
アーキテクチャ保留は既存コミットを隠蔽せず、必須最終ゲートを置き換えません。

## セキュリティ報告

現在このリポジトリには `SECURITY.md` がありません。実在するファイルやプラットフォーム機能に
裏付けられていない連絡先や手順を捏造しないでください。**機密性の高い脆弱性の詳細を
公開 Issue、Pull Request、または PR レビューコメントに決して記載しないでください** —
GitHub では既定でこれらすべてが世界中に公開されており、「公開 Issue を避けるために PR コメントに書く」
ことも同様に公開となるため不適切です。`SECURITY.md` が追加されるまでの手順は次のとおりです。

- このリポジトリで GitHub の Private Vulnerability Reporting が有効な場合はそれを利用してください
  （リポジトリ → Security タブ → "Report a vulnerability"）。利用可否はプラットフォーム設定に依存し、
  この文書では保証しません — 有効と決めつけず Security タブを直接確認してください。
- 無効であるか確認できない場合は、リポジトリ内の公開箇所に脆弱性詳細を一切投稿せず、
  最小限の非機密リクエストを開いてメンテナ（唯一の `CODEOWNERS` である `@laqieer`）に
  非公開報告チャネルの整備または案内を依頼し、チャネル確認まで詳細を控えてください。

この文書は非公開開示用メールアドレス・連絡手段・SLA の保証を作成するものではなく、
そのように解釈してもなりません。

## 著作権と来歴

- **現在このリポジトリには `LICENSE` ファイルがありません。** 他のドキュメントで特定の
  ライセンスを仮定・記載・示唆しないでください。ライセンス判断が必要な場合は沈黙に頼らず
  独立した Issue を立ててください。
- `scripts/artifact_guard.py` の通過は**構造的互換性上の許可に過ぎません** —
  狭く許可されているソースアセット類（`graphics/`、`preview/`、`sound/` を含む）が
  法的にクリアされ、適切にライセンスされ、再配布を許可されていることを証明しません。
  正確な許可／拒否リストは
  [`docs/ja/issue-resolution-policy.md`](issue-resolution-policy.md#法的および著作権の境界)
  を参照してください。
- Wave 0（現行ガバナンスベースライン）は配布可能な「ソースリリース」マニフェスト／
  許可リストについて決定を行いません。これは issue #9 として別管理され、この文書の範囲外です。
- **ROM/GBA ファイル、ELF ファイル、セーブ／SRAM、ステートセーブ、パッチ、生成圧縮アセット
  （`.lz`/`.4bpp`/`.8bpp`/`.gbapal`）、またはルートビルド出力（`fireemblem8.map`、
  `fireemblem8_relocs.map`、`objects.lst`、`build/`）をコミットしないでください。**
  これらこそ `scripts/artifact_guard.py` が拒否する対象です。

## クレジットと下流コンテキスト

### プロジェクト Wiki

[fireemblem8-expansion プロジェクト Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-JA)
はフレームワークドキュメントのナビゲーションポータルとして維持され、同梱キャンペーン
`examples/restoration-of-grado` の生成済み3言語（`zh-Hans`・`en`・`ja`）プレイヤー攻略・
ゲームデータ Wiki も公開しています
（[`examples/restoration-of-grado/wiki/README.md`](../../examples/restoration-of-grado/wiki/README.md) 参照）。
コアフレームワークについては、Home ページとサイドバーが技術ガイドを複製せずに
リポジトリのバージョン管理済みドキュメントへリンクし、`docs/` およびルート配下の
Markdown ファイルが権威であり CI の `scripts/check_docs.py` で検証されます。

Wiki の変更は別リポジトリ `fireemblem8-expansion.wiki.git` で手動反映されます。
リポジトリ CI は Wiki をネットワーク取得・ライブ検査しません。下記のアップストリーム
`fireemblem8u` Wiki は別個かつ歴史的な来歴参照です。

このリポジトリの ELF／デコンパイル出力を利用する下流プロジェクト:

- [**fe-maps**](https://github.com/laqieer/fe-maps) ([site](https://laqieer.github.io/fe-maps/)) — `readelf`/`nm -l` で抽出した閲覧可能な ROM/RAM データマップ。
- [**FE_GBA_Function_Library**](https://github.com/laqieer/FE_GBA_Function_Library) ([site](https://laqieer.github.io/FE_GBA_Function_Library/)) — 作品横断の関数ドキュメントプロジェクト。
- [**FE-Clib-Decomp**](https://github.com/laqieer/FE-Clib-Decomp) — 本リポジトリの ELF から生成される ROM ハック向けリンカスクリプト・Event Assembler 定義。

`[historical upstream]` 参照 — 来歴のために保持しており、本リポジトリの権威ではありません:

- [Wiki](https://github.com/laqieer/fireemblem8u/wiki)
- [FE Decomp Portal](https://laqieer.github.io/fe-decomp-portal/)
- [decomp.dev match tracker](https://decomp.dev/laqieer/fireemblem8u/us)

## サポートと互換性ポリシー

- **サポート対象モダン経路**（`arm-none-eabi` GCC/AAPCS、`expansion-modern-*` ターゲット）が
  CI でビルド・起動検証される経路です。正確なホスト／ツールチェイン／ターゲット一覧は
  [`docs/ja/framework-support.md`](framework-support.md) を参照してください。
- **アーカイブ agbcc 経路**（`make legacy`）は壊れず維持されますが、明示的にデフォルト・
  サポート対象リリース経路ではありません。[`docs/archival-decomp.md`](../archival-decomp.md) を参照してください。
- 互換性前提（ABI、構造体レイアウト、レガシー制約、セーブ形式エポック）は2経路で異なります —
  [`docs/ja/issue-resolution-policy.md`](issue-resolution-policy.md#サポート対象のモダン経路とアーカイブ用デコンパイル経路)
  に従い、Issue／PR 証跡ではどちらの経路を対象とするか明記してください。
- （バージョンリリース導入後の）バージョン間移行ガイドは
  [`docs/release-migration-template.md`](../release-migration-template.md) に従います。

## マージ済み実装と将来リリース範囲

Issue **#6**、**#10**、**#11**、**#13**、**#18** の実装は現在のソースツリーへ
マージ済みです。これは GitHub Issue の状態変更やクローズではなく、それらの現行 API を
有効サーフェスとして文書化・レビューする必要があることを意味します。
[`architecture.md`](architecture.md#公開拡張境界) および
[`framework-support.md`](framework-support.md#マージ済みフレームワーク契約) を参照してください。

Issue **#9** は将来のリリース／移行作業として残っています。現在のリポジトリには
リリース自動化、タグ／変更履歴ポリシー、バージョン付き成果物、および下流アップデータは存在しません。
[`../release-migration-template.md`](../release-migration-template.md) はひな形のみであり、
現行リリース手順として表現してはなりません。
