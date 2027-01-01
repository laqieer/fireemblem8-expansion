# 多言語ドキュメントおよび Wiki 同期仕様

🌐 [English](../multilingual_docs.md) | **日本語** | [简体中文](../zh-Hans/multilingual_docs.md)

このドキュメントは、`README.md`、`docs/` 配下のコアフレームワークガイド、および
[プロジェクト Wiki](https://github.com/laqieer/fireemblem8-expansion/wiki/Home-JA)
における**英語 (`en`)**・**日本語 (`ja`)**・**簡体字中国語 (`zh-Hans`)** の
同期契約（issue #627）を定義します。目的は、ファイルごとのコンテンツハッシュ台帳を
コミットすることなく、CI 上で言語間の内容矛盾を決定論的に防止することです。

## 単一ソースと登録済みミラー

- **多言語ドキュメントマニフェスト:** `docs/i18n/manifest.json` は、すべての
  3言語ドキュメントセット（`README.md`、`docs/README.md`、および主要オンボーディング・
  ガバナンスガイド）について正規の `en` ファイルと同期対象の `ja`・`zh-Hans`
  ファイルを宣言します。`docs/ja/`、`docs/zh-Hans/`、またはルート直下の
  `README.<locale>.md` にあるすべてのファイルはここへ登録する必要があり、未登録の
  孤立翻訳ファイルは CI で即座に失敗します。
- **3言語 Wiki フレームワークポータル:** `docs/i18n/wiki_portal.json` は
  フレームワーク Wiki ページ（`Home.md`、`Home-JA.md`、`Home-ZH.md`、
  `Projects-Built-on-FE8-Expansion.md`、`Projects-Built-on-FE8-Expansion-JA.md`、
  `Projects-Built-on-FE8-Expansion-ZH.md`、`_Sidebar.md`）
  の単一ソースです。`scripts/docs_i18n.py` と
  `examples/restoration-of-grado/wiki/generate_wiki.py` の双方がこの同じ仕様から
  ページを生成し、全 178 ページの生成 Wiki がリポジトリの実ドキュメントと
  常に一致することを保証します。
- **ハッシュ台帳なし:** 同期検証はコミット済み SHA-256 台帳ではなく、
  現在の作業ツリーと Git 差分から直接計算されます。

## 自動化された矛盾防止不変条件

`scripts/check_docs.py --check` は毎回の Build CI 実行時に `scripts/docs_i18n.py`
を自動呼び出しし、次の不変条件のいずれかが破られた場合にフェイルクローズします。

| チェック項目 | 強制内容 | 防止する問題 |
| --- | --- | --- |
| マニフェストと孤立ファイル検証 | `en`/`ja`/`zh-Hans` の完全登録、`README.md` + `docs/README.md` の必須登録、`docs/ja/`・`docs/zh-Hans/` 配下の未登録ファイルゼロ | 翻訳欠落や監視外の分岐コピー |
| 双方向言語スイッチャー | 3言語すべてへのリンクと現在言語の太字表示を備えた標準上部 `🌐` バー | 壊れた、または非対称な言語ナビゲーション |
| 見出し階層パリティ | `en`・`ja`・`zh-Hans` 間で ATX 見出しレベル列が完全一致 | 特定言語のみでのセクション追加・削除・順序変更・階層変更 |
| コードブロックパリティ | 各セクション内の言語タグとコード／コマンド行が完全一致 | ビルドコマンド・CLI フラグ・出力例の乖離 |
| インライン技術トークンパリティ | 各セクション内の正規化済みバッククォートトークンの多重集合が一致 | 古い Make ターゲット・C シンボル・ファイルパス・設定名 |
| テーブル構造パリティ | 各セクション内の全 Markdown テーブルの列数・データ行数が一致 | サポート表・API 一覧・ドキュメント一覧の行欠落や余剰行 |
| リンクおよび URL パリティ | 各セクションの正規内部リンク・外部 URL が一致し、翻訳版が存在する場合は同言語ミラーを優先（`ja` → `docs/ja/...`、`zh-Hans` → `docs/zh-Hans/...`、言語別 Wiki Home リンク） | 壊れた相互参照や英語ページへの意図しない戻り |
| Issue / テストケース ID パリティ | 各セクションの `#NNN` および `TC-...` 参照多重集合が一致 | Issue やテストケース参照の未同期 |
| ロケール文字衛生 | `ja` に仮名必須、`zh-Hans` に漢字必須かつ不要な仮名禁止、`en` に不要な CJK 禁止、`TODO`/`TBD`/`FIXME` プレースホルダ禁止 | 未翻訳コピペや異言語文字の混入 |
| Wiki ポータル実パス検証 | 生成される `Home.md`/`Home-JA.md`/`Home-ZH.md`/`_Sidebar.md` 内の全 `blob/master/...` リンク、`raw/master/...` アセット、および `make TARGET` が実リポジトリで解決可能 | リンク切れ Wiki、プレビューアセット欠落、または翻訳ポータル経路の欠落 |

## コントリビューターの手順とコマンド

`docs/i18n/manifest.json` に登録された正規の英語ドキュメントを更新する場合は、
同じコミット内で `ja` および `zh-Hans` 版も更新し、次を実行してください。

```bash
python3 scripts/docs_i18n.py --check --check-diff origin/master
python3 scripts/check_docs.py --check --check-examples
```

- `--check` はリポジトリ全体の構造・技術事実・文字衛生・Wiki ポータル不変条件を検証します。
- `--check-diff <base>` は `git diff --name-only <base>...HEAD` を検査し、
  正規の `en` ドキュメントが変更されたにもかかわらず `ja` と `zh-Hans` の両方が
  更新されていない場合に失敗します（構造変更だけでなく純粋な本文修正も検知します）。
- `--status` は登録済みの全 3言語ドキュメントセットを表示します。

別リポジトリ `fireemblem8-expansion.wiki.git` のローカルチェックアウトを
再生成または検証するには次を実行します。

```bash
python3 examples/restoration-of-grado/wiki/generate_wiki.py --validate
python3 scripts/docs_i18n.py --check-wiki /path/to/fireemblem8-expansion.wiki
```

## 対象ドキュメントを拡張する手順

1. 正規の英語ドキュメントを `docs/ja/<name>.md` と `docs/zh-Hans/<name>.md` に翻訳し、
   見出し構造・コードブロック・インライン技術トークン・テーブル・リンク・Issue/ケース参照を一致させます。
2. 3ファイルすべてに双方向 `🌐` 言語スイッチャーを追加し、既存翻訳ドキュメントからのリンク先を
   新しい翻訳ミラーへ更新します。
3. 新しいドキュメントセットを `docs/i18n/manifest.json` に登録し、追加した2ファイルを
   `docs/documentation-inventory.md` に追記します。
4. `python3 scripts/check_docs.py --check --check-examples` と
   `python3 -m unittest discover -s scripts/docs_check_tests -v` を実行します。

## 依存関係・競合・テストケース

- **依存関係:** `scripts/check_docs.py`、
  `examples/restoration-of-grado/wiki/generate_wiki.py`。
- **競合 / ROM / RAM / セーブへの影響:** なし (`none`)。ホスト専用のドキュメントガバナンス
  ツールであり、ターゲット ROM やアーカイブ経路への影響はありません。
- **テスター向け手順:** [`TC-DOCS-I18N-001`](../test-cases/foundation.md#tc-docs-i18n-001-multilingual-readme-docs-and-wiki-sync-enforces-trilingual-parity)。
