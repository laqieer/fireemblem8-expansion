# アーカイブ用デコンパイル一致ワークフロー

🌐 [English](../archival-decomp.md) | **日本語** | [简体中文](../zh-Hans/archival-decomp.md)

> ⚠️ **拡張リリースではサポート対象外です。** このドキュメント全体は、
> 原作 *Fire Emblem: The Sacred Stones* (USA) ROM とのバイト単位での
> デコンパイル一致作業のために残されている**アーカイブ用 agbcc 経路**
> （`make legacy` / `make fireemblem8.gba`）を説明するものです。これは
> デフォルト／サポート対象ビルドではありません — 引数なしの `make`/`make all` は
> 代わりに**モダン GCC/AAPCS リリース経路**をビルドします（[`README.ja.md`](../../README.ja.md)
> および [`docs/ja/quickstart.md`](quickstart.md) を参照）。サポート対象のフレームワークで
> ゲームプレイやコンテンツを追加・変更したい場合は、代わりに
> [`docs/ja/architecture.md`](architecture.md) と
> [`docs/ja/generated_data_tutorial.md`](generated_data_tutorial.md) を参照してください。
>
> 歴史的な上流プロジェクトリポジトリおよびその Wiki
> （[`fireemblem8u`](https://github.com/laqieer/fireemblem8u.git)、
> [`fireemblem8u/wiki`](https://github.com/laqieer/fireemblem8u/wiki)）は
> `[historical upstream]` としての文脈のみ — このコードベースが元々どこから派生したかの
> 来歴および参考資料であり、本リポジトリの事実源ではありません。本ドキュメントおよび
> [`docs/upstream-porting.md`](../upstream-porting.md)（正規の上流ドリフト追跡ツール）を
> 含む、本リポジトリ自身が追跡管理するドキュメントのみがこのコードベースにおける権威ある資料です。

## この経路を使うべき場合

`make legacy`/`make fireemblem8.gba` を使用するのは、原作 ROM の逆アセンブル（`asm/`）に対する
バイト単位一致が目的である場合、または agbcc の厳密なコード生成に本質的に依存するツール
（たとえば `mgfembp` サブモジュール経由で FE6 SIO リンクペイロード自身のアーカイブ用サブビルドを
扱う場合）を操作する場合のみに限ってください。それ以外のすべての用途ではモダン経路を使用します。

## アーカイブビルドのセットアップ

1. [devkitPro](https://devkitpro.org/wiki/Getting_Started) または
   [GNU Arm Embedded Toolchain](https://developer.arm.com/tools-and-software/open-source-software/developer-tools/gnu-toolchain/gnu-rm)
   をインストールします。
   ```
   # for Ubuntu/WSL users
   apt install binutils-arm-none-eabi
   ```
2. [agbcc](https://github.com/pret/agbcc) を本プロジェクトにインストールします。
   ```
   cd /path/to/agbcc
   ./build.sh
   ./install.sh /path/to/fireemblem8u
   ```
3. サブモジュールを取得します。FE6 SIO リンクペイロードは（コミット済みバイナリではなく）
   [mgfembp](https://github.com/StanHash/mgfembp) サブモジュールからソースビルドされます。
   初回の `make legacy` では、これ専用の agbcc 派生版も自動的に取得・ビルドされます。
   ```
   cd /path/to/fireemblem8u
   git submodule update --init --recursive
   ```
4. 補助ツールをビルドします。
   ```
   ./build_tools.sh
   ```
5. アーカイブ ROM をビルドします（引数なしの `make`/`make all` は代わりにモダンリリース ROM を
   ビルドするため、アーカイブ経路は明示的に指定する必要があります）。
   ```
   make legacy
   ```
6. `make legacy` が成功すると `fireemblem8.gba` が生成されます。以前のソース全体／オブジェクト／
   ROM 同一性ハッシュゲートは廃止されました。ソース履歴は Git が記録し、合法的に入手した
   `baserom.gba` が手元にある場合の明示的なバイト比較ツールとしては引き続き `./asmdiff.sh` が使えます。

`./scripts/quickstart.sh --legacy` はステップ 1〜6 を自動化します。詳細は
[`docs/ja/quickstart.md`](quickstart.md#アーカイブ用---legacy-経路) を参照してください。

### アーカイブビルド FAQ

Q: `fatal error: png.h: No such file or directory`

A: `tools/gbagfx` をビルドするために [libpng](http://www.libpng.org/pub/png/libpng.html) をインストールしてください。

Q: `make: *** No rule to make target 'baserom.gba', needed by 'xxx'.  Stop.`

A: 現在のソースツリーは原作 ROM なしでビルドできるため、最新のチェックアウトではこのエラーは発生しません。
古いリビジョンで遭遇した場合は、まずソースを更新してください。

Q: `unrecognized option '--add-symbol'`

A: devkitPro または組み込みツールチェインを更新してください。詳細は [こちら](https://github.com/bminor/binutils-gdb/blob/3451a2d7a3501e9c3fc344cbc4950c495f30c16d/binutils/ChangeLog-2015#L120) を参照してください。

Q: `.dep/src/xxx.d:2: *** missing separator.  Stop.`

A: `rm -rf .dep` を実行するか、インストールされている場合は [VSCode 拡張機能: Makefile Tools](https://marketplace.visualstudio.com/items?itemName=ms-vscode.makefile-tools) を無効化してください。

セットアップで問題が生じた場合は、[INSTALL.md](https://github.com/pret/pokeruby/blob/master/INSTALL.md) および [INSTALL.md](https://github.com/pret/pokeemerald/blob/master/INSTALL.md) も確認してください。

agbcc やその他のツールを自前でビルドしたくない場合は、[remove_tools](https://github.com/laqieer/fireemblem8u/tree/remove_tools) ブランチも確認してください。Docker を使ってセットアップを簡略化しています。その場合はそちらの [README.md](https://github.com/laqieer/fireemblem8u/blob/remove_tools/README.md) に従ってください。

## デコンパイルガイド

コードは最初 `asm/` に置かれています。C にデコンパイルしたコードは `src/` に入れます。
このアーカイブワークフローの目標は、残りのコードをすべてデコンパイルして agbcc の下で
バイト単位で一致させることです。

`asm/` 内のコードの一部は手書きアセンブリです。これらはデコンパイルできず、またすべきでもありません。
すでにコメントが書かれているため、これらのファイルに対して追加作業は不要です。
* `asm/crt0.s`
* `asm/libagbsyscall.s`
* `asm/libgcnmultiboot.s`
* `asm/m4a_1.s`
* `asm/m4a_3.s`

`asm/` にあるその他の `.s` ファイルはすべてデコンパイル対象です。

基本的なデコンパイル手順は次のとおりです。
* `asm/` からファイル（例：`asm/x.s`）を選び、対応する C ファイル `src/x.c` を作成する。
* `asm/x.s` の最初の関数を C に変換して `src/x.c` に記述する。
* `make legacy` を実行し、一致するまで関数を調整する。
* コードを整えてコメントを付ける。
* `asm/x.s` が空になるまで、各関数について繰り返す。

### 例として、`asm/cable_car.s` をデコンパイルしてみましょう。

#### 1. `src/cable_car.c` を作成する

```c
#include "global.h"
```

`global.h` には GBA プログラミング用の型定義などが含まれています。
必ずファイルの先頭でインクルードしてください。他のヘッダはこれが既にインクルードされていることを前提とします。

#### 2. ROM に組み込む

`ld_script.txt` に `src/cable_car.o` を追加して、`src/cable_car.c` を ROM に組み込みます。
```diff
         asm/battle_message.o(.text);
         asm/choose_party.o(.text);
+        src/cable_car.o(.text);
         asm/cable_car.o(.text);
         asm/roulette_util.o(.text);
```
`asm/cable_car.o(.text)` は削除しないでください。この段階では `src/cable_car.c` と `asm/cable_car.s` の両方を ROM に含める必要があります。

#### 3. 関数を C に変換する

`asm/cable_car.s` から最初の関数を取り出します。作業しやすい方を選んでコメントアウトするか削除してください。

```asm
	thumb_func_start sub_81231EC
sub_81231EC: @ 81231EC
	push {r4,lr}
	lsls r0, 24
	lsrs r4, r0, 24
	ldr r0, _08123210 @ =gPaletteFade
	ldrb r1, [r0, 0x7]
	movs r0, 0x80
	ands r0, r1
	cmp r0, 0
	bne _0812320A
	ldr r0, _08123214 @ =sub_8123244
	bl SetMainCallback2
	adds r0, r4, 0
	bl DestroyTask
_0812320A:
	pop {r4}
	pop {r0}
	bx r0
	.align 2, 0
_08123210: .4byte gPaletteFade
_08123214: .4byte sub_8123244
	thumb_func_end sub_81231EC
```
---

それでは、`src/cable_car.c` へ少しずつコードを変換していきます。

```asm
	lsls r0, 24
	lsrs r4, r0, 24
```
```c
void sub_81231EC(u8 r4) {
```
---
```asm
	ldr r0, _08123210 @ =gPaletteFade
	ldrb r1, [r0, 0x7]
	movs r0, 0x80
	ands r0, r1
```
```c
	r0 = (u8 *)(&gPaletteFade + 7) & 0x80;
```
---

---
```asm
	cmp r0, 0
	bne _0812320A
```
```c
	if (!r0) {
```
---
```asm
	ldr r0, _08123214 @ =sub_8123244
	bl SetMainCallback2
```
```c
		SetMainCallback2(&sub_8123244);
```
---
```asm
	adds r0, r4, 0
	bl DestroyTask
```
```c
		DestroyTask(r4);
```
---
```asm
_0812320A:
```
```c
	}
```
---
```asm
	pop {r4}
	pop {r0}
	bx r0
```
```c
	return;
```
関数の型シグネチャは戻り値の型に依存します。
* `bx r0`: `void`
* `bx r1`: `*`
* `bx lr`: `void`、`*`

void 以外の正確な型を判定するには、呼び出し元や関数のプロローグを確認する必要があります。

ここでは `bx r0` が使われているため、確実に `void` です。

---

すべてつなぎ合わせると次のようになります。
```c
void sub_81231EC(u8 r4) {
	r0 = (u8 *)(&gPaletteFade + 7) & 0x80;
	if (!r0) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(r4);
	}
	return;
}
```

#### 4. 簡潔化とドキュメント化

この行はあまり自然に見えません。

```c
	r0 = (u8 *)(&gPaletteFade + 7) & 0x80;
```

`gPaletteFade` は何でしょうか？ `git grep` で定義場所を調べられます。

```sh
git grep "gPaletteFade" include/
```
```grep
include/palette.h:extern struct PaletteFadeControl gPaletteFade;
```

`PaletteFadeControl` という構造体でした。`palette.h` を見てみましょう。

```c
struct PaletteFadeControl
{
    u32 multipurpose1;
    u8 delayCounter:6;
    u16 y:5; // blend coefficient
    u16 targetY:5; // target blend coefficient
    u16 blendColor:15;
    u16 active:1;
    u16 multipurpose2:6;
    u16 yDec:1; // whether blend coefficient is decreasing
    u16 bufferTransferDisabled:1;
    u16 mode:2;
    u16 shouldResetBlendRegisters:1;
    u16 hardwareFadeFinishing:1;
    u16 softwareFadeFinishingCounter:5;
    u16 softwareFadeFinishing:1;
    u16 objPaletteToggle:1;
    u8 deltaY:4; // rate of change of blend coefficient
};
```
---

この構造体の 7 バイト目は何でしょうか？
```c
    u32 multipurpose1; // 0-3
    u8 delayCounter:6; // 4
    u16 y:5;           // 5
    u16 targetY:5;     // 5-6
    u16 blendColor:15; // 7
    u16 active:1;      // 7
```

7 バイト目には `.blendColor` と `.active` の両方が入っています。

---

では 0x80 の意味は何でしょうか？ 2 進数で `0b10000000`、つまり 1 バイト中の最上位ビットです。

`.active` は後ろにあるため上位側であり、かつ 1 ビット幅なので、これでまず間違いありません。

```c
	r0 = gPaletteFade.active;
```

ずっと良くなりました。

---

```c
void sub_81231EC(u8 r4) {
	r0 = gPaletteFade.active;
	if (!r0) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(r4);
	}
	return;
}
```

ここで一時変数 `r0` はほとんど不要になりました。次のように簡潔化できます。

```c
void sub_81231EC(u8 taskId) {
	if (!gPaletteFade.active) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(taskId);
	}
}
```

完成したように見えますね。
この関数はかなり単純なので、現時点ではコメントも不要です。

ところで `sub_8123244` はどうでしょうか？ その関数が何をしているかはまだ明らかではありません。後からデコンパイルしたときに確認できます。

#### 5. ビルドする

```sh
make legacy
```
```gcc
src/cable_car.c: In function `sub_81231EC':
src/cable_car.c:4: `gPaletteFade' undeclared (first use in this function)
src/cable_car.c:4: (Each undeclared identifier is reported only once for each function it appears in.)
src/cable_car.c:5: warning: implicit declaration of function `SetMainCallback2'
src/cable_car.c:5: `sub_8123244' undeclared (first use in this function)
src/cable_car.c:6: warning: implicit declaration of function `DestroyTask'
```

いくつかエラーが出ました。`gPaletteFade`、`SetMainCallback2`、`sub_8123244`、`DestroyTask` の宣言をコンパイラに伝える必要があります。

`gPaletteFade` は `palette.h` に定義されていることがわかっています。他も同様に調べて、関数の上でインクルードします。
```c
#include "palette.h"
#include "main.h"
#include "task.h"
```
例外は `sub_8123244` で、これは `asm/cable_car.s` にあります！ ではどうすればよいでしょうか？
```c
void sub_8123244();
```
通常なら `extern void sub_8123244();` と書くところですが、このファイルのデコンパイルを終えるときには `extern` ではなくなるため前方宣言だけにします。

---

これでファイルは次のようになりました。
```c
#include "global.h"
#include "palette.h"
#include "main.h"
#include "task.h"

void sub_8123244();

void sub_81231EC(u8 taskId) {
	if (!gPaletteFade.active) {
		SetMainCallback2(&sub_8123244);
		DestroyTask(taskId);
	}
}
```

---

もう一度ビルドしてみます。
```sh
make legacy
```

これでソースがコンパイルおよびリンクされることが確認できます。命令レベルの一致を調査する必要がある場合は、プロジェクトの逆アセンブル比較ツールを使用してください。

---

ビルドが失敗した場合、`make legacy` は修正すべきコンパイラまたはリンカのエラーを報告します。

---

`asm/cable_car.s` から関数を削除し忘れていると、次のようなエラーが出ます。
```gcc
asm/cable_car.o: In function `sub_81231EC':
(.text+0x0): multiple definition of `sub_81231EC'
src/cable_car.o:(.text+0x0): first defined here
```

#### 6. `asm/cable_car.s` が空になるまで繰り返す

すべて完了したら、`asm/cable_car.s` を削除し、`ld_script.txt` からも取り除きます。

## デコンパイルの心得

* ルール 1：迷ったら C コードを磨き直すこと
* ルール 2：最適化で消されないとは決して思い込まないこと
* ルール 3：答えがどうしても見つからないときは、タイポの可能性を決して除外しないこと
* ルール 4：四角い杭を丸い穴に押し込む覚悟を常に持っておくこと
* ルール 5：それでも一致しないなら、前に試したと思い込んで実際には試していない組み合わせがある
* ルール 6：volatile は爆発しかねない危険な魔法のソースである
* ルール 7：算術を使わなければならないのではないかと恐れているなら、そのまま恐れるべし
* ルール 8：コンパイラを理解したと思った瞬間に、コンパイラは理解していないと突きつけてくる
* ルール 10：ルール 9 は最適化で消された

## 関連するアーカイブ資料

以下の詳細レポートは、原作 ROM データに対して以前に実施したバイナリアセット抽出・型付け作業を
記録したものであり、アーカイブ／デコンパイル一致作業にのみ関係します（サポート対象フレームワーク向けではありません）。

- [`docs/dump_extraction_plan.md`](../dump_extraction_plan.md) — 生の `dump/`
  バイト列をソース形式へ型付けする計画。
- [`docs/lz_suffix_diagnostic.md`](../lz_suffix_diagnostic.md) — 連結・隠蔽された
  圧縮アセットの診断。
- [`docs/tsa_audit.md`](../tsa_audit.md) — タイルマップ（TSA）データ監査。
- [`docs/banim_asset_extraction.md`](../banim_asset_extraction.md)、
  [`docs/Banim_AnimScr_Decompilation_Report.md`](../Banim_AnimScr_Decompilation_Report.md)、
  [`docs/Banim_TSA_Preservation_Report.md`](../Banim_TSA_Preservation_Report.md) —
  戦闘アニメーションアセットの抽出と保全。

## リソース集

- [GitHub ヘルプ](https://help.github.com/en)
- [Compiler Explorer](https://cexplore.karathan.at/z/KhyRi3) [ソースコード](https://github.com/SBird1337/cexplore)
- [オンラインデコンパイラ](https://feuniverse.us/t/use-free-online-service-to-assist-the-routine-analysis/3219)（現在停止中。代わりに [IDA](https://www.hex-rays.com/products/ida/) / [Ghidra](https://ghidra-sre.org/) / [RetDec](https://retdec.com/) を試してください。）
- [Decomp Permuter](https://github.com/laqieer/decomp-permuter-arm)
- [datadump & funchash](https://github.com/TwitchPlaysPokemon/pret3)
- [Pokemon プロジェクト](https://github.com/pret/pokeemerald)
- [GCC オンラインドキュメント](https://gcc.gnu.org/onlinedocs/)
- [GCC 2.95 の機能](https://gcc.gnu.org/gcc-2.95/features.html)
