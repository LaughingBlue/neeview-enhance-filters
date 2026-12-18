# NeeView enhance filters

[English](README.md) | 日本語

[NeeView](https://github.com/neelabo/NeeView) の画質向上フィルター用の GPU フィルター集です。AI による超解像、網点除去、圧縮ノイズ除去、シャープ化、従来型のリサンプラーなどを、NeeView のフィルター形式の HLSL ファイルとして収録しています。元の形式から変換するツールも含みます。

> **アルファ版です。** 画質向上フィルター機能はまだ NeeView の正式リリースに含まれておらず、フィルター形式も変わる可能性があります。この機能を持つ NeeView（フィルター形式 v1）が必要です。

## 導入

1. リポジトリ、またはリリースの zip をダウンロードします。
2. NeeView のエフェクト パネルにある「フィルター フォルダーを開く」をクリックします。
3. `filters` フォルダーから必要なものをそのフォルダーにコピーします。サブフォルダーはサブメニューとして表示されます。

フィルターは初回使用時にコンパイルされます。1 秒未満で終わるものから、大きなものでは数分かかるものまであります。結果はキャッシュされるため、2 回目以降はすぐに使えます。

## 使い方

<img src="docs/images/ui-ja.png" width="266" align="right" alt="エフェクト パネルの画質向上フィルター">

エフェクト パネルの「画質向上フィルター」で設定します。

- スイッチで画質向上フィルター全体のオン/オフを切り替えます。**+** でレイヤーを追加します。
- レイヤーは上から順に処理されます。チェック ボックスでレイヤーごとにオン/オフを切り替えられます。名前をクリックするとフィルターの選択メニューが開き、フォルダーごとにサブメニューで表示されます。
- レイヤーにマウス ポインターを合わせると、上下移動と削除のボタンが表示されます。各レイヤーの下には、現在のページに適用されたかどうかなどの状態が表示されます。
- フィルターのファイルを追加・編集したあとは、「フィルター一覧を更新」でフォルダーを読み込み直してください。

<br clear="right">

## おすすめ

時間は、NVIDIA GeForce RTX 3060 で 1000×1500 のページを 1440×2160 で表示したときの目安です。

| 用途 | フィルター | 時間 |
|---|---|---|
| 漫画や線画、画質重視 | `opencomic-ai/opencomic-ai-upscale-2x-compact-v2` | 約 560 ms |
| 高速な拡大 | `CuNNy2/CuNNy-4x16-NVL` | 約 60 ms |
| 高速な拡大 | `ACNet` | 約 60 ms |
| その中間 | `CuNNy2/CuNNy-8x32-NVL` | 約 150 ms |

拡大フィルターは、ページを元のサイズの 1.2 倍を超えて表示するときだけ動作します。この条件は NeeView の仕様ではなく、各拡大フィルターのファイル先頭近くにある `//!WHEN` の行によるもので、処理の負荷を考えて入れてあります。フィルターはテキスト ファイルなので、この行を書き換えるか削除して「フィルター一覧を更新」をクリックすれば反映されます。条件はコンパイルされたシェーダーには含まれないため、再コンパイルは必要ありません。

### 組み合わせの例

この順番でレイヤーとして追加します。先頭のフィルターから順に処理されます。

| # | 組み合わせ | 用途 |
|---|---|---|
| 1 | `CuNNy2/CuNNy-8x32-NVL` | 拡大。画質と速度のバランス型 |
| 2 | `Anime4K/Anime4K_Restore_CNN_Soft_L` → `CuNNy2/CuNNy-4x12-NVL` | カラーのイラスト向け。線を控えめに補正してから高速に拡大。白黒のページではうっすら色が付きます |
| 3 | `opencomic-ai/opencomic-ai-artifact-removal-compact-v2` → `CuNNy2/CuNNy-4x12-NVL` | JPEG の圧縮ノイズを除去してから高速に拡大 |
| 4 | `opencomic-ai/opencomic-ai-descreen-hard-compact-v2` | 白黒の漫画向け。網点の除去（拡大なし） |
| 5 | `opencomic-ai/opencomic-ai-artifact-removal-compact-v2` → `opencomic-ai/opencomic-ai-upscale-2x-compact-v2` | 圧縮ノイズを除去してから高画質に拡大。最も重い組み合わせです |

補正・ノイズ除去・網点除去のフィルターは表示サイズに関係なく動作します。1.2 倍の条件があるのは拡大フィルターだけです。

### 元画像との比較

画像をいったん bicubic で半分に縮小し、ネットでよく見かける画質を想定して JPEG（品質 80）で保存したうえで、元のサイズまで拡大し直して元画像と比べています。組み合わせ 4 は拡大しないため除いています。画像をクリックすると、切り出した部分が等倍で表示されます。

実写の写真（`FSRCNNX/FSRCNNX`）。元画像が大きいため、先に 2000×1334 に縮小しています：

![写真での元画像との比較](docs/images/gt-photo.png)

白黒の漫画（組み合わせ 1、3、5）：

![漫画のページでの元画像との比較](docs/images/gt-manga.png)

カラーのイラスト（組み合わせ 1、2、3、5）：

![カラーのイラストでの元画像との比較](docs/images/gt-color.png)

### 画質の比較

上の組み合わせで 2 倍に拡大した結果を切り出し、画質向上フィルターを使わずに bicubic で拡大した場合と並べています。組み合わせ 4 は拡大しないため、処理後に bicubic で拡大しています。画像をクリックすると原寸で表示されます。

白黒の漫画（組み合わせ 1、3、4、5）：

![漫画のページでの比較：顔](docs/images/compare-manga-face.png)

![漫画のページでの比較：目](docs/images/compare-manga-eye.png)

カラーのイラスト（組み合わせ 1、2、3、5）。元画像が大きいため、先に 1062×1500 に縮小しています：

![カラーのイラストでの比較](docs/images/compare-color.png)

サンプル画像ソース： r19様の[https://www.pixiv.net/artworks/153223041](https://www.pixiv.net/artworks/153223041)、@Yu_C_Blossom様の[https://x.com/Yu_C_Blossom/status/2049115331390816526](https://x.com/Yu_C_Blossom/status/2049115331390816526)、写真はWilfredo Rodríguez様の[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Autumnal_Retreat_in_Old_Quebec-_A_Canvas_of_Fading_Reds_and_Vibrant_Oranges.jpg)（CC0）

## 内容

| パス | 内容 |
|---|---|
| `filters/` | フィルター。フォルダー構成がそのままフィルター ID になります |
| `docs/FORMAT.md` | NeeView フィルター形式 v1 の仕様（英語） |
| `tools/` | 変換・検証ツール |
| `original-filters/ported/` | NeeView 形式で直接書いたフィルター。`filters/` にある同名ファイルはここから作られます |
| `THIRD-PARTY-NOTICES.md`、`LICENSES/` | 各フィルターの出典とライセンス |

フィルターの作り方と検証方法は [README.md](README.md#making-the-filters)（英語）をご覧ください。

## ライセンス

各フィルターは元の作品のライセンスに従います。詳しくは [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) をご覧ください。このリポジトリのために書いたファイル（ツールを含む）は GNU General Public License バージョン 3 以降です（[LICENSE](LICENSE)）。`Ani4Kv2_ArtCNN_C4F32_i2` のモデルの重みは非営利目的のみ使用できます（CC BY-NC 4.0）。
