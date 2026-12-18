# NeeView enhance filters

[English](README.md) | 日本語

[NeeView](https://github.com/neelabo/NeeView) の画質向上フィルター用の GPU フィルター集です。AI による超解像、
網点除去、圧縮ノイズ除去、シャープ化、従来型のリサンプラーなどを、NeeView のフィルター形式の HLSL ファイルとして
収録しています。元の形式から変換するツールも含みます。

> **アルファ版です。** 画質向上フィルター機能はまだ NeeView の正式リリースに含まれておらず、フィルター形式も
> 変わる可能性があります。この機能を持つ NeeView（フィルター形式 v1）が必要です。

## 導入

1. リポジトリ、またはリリースの zip をダウンロードします。
2. NeeView の画質向上フィルターの設定で「フィルター フォルダーを開く」を使います。
3. `filters` フォルダーから必要なものをそのフォルダーにコピーします。サブフォルダーはサブメニューとして表示されます。

フィルターは初回使用時にコンパイルされます。1 秒未満で終わるものから、大きなものでは数分かかるものまであります。
結果はキャッシュされるため、2 回目以降はすぐに使えます。

## おすすめ

時間は NVIDIA GeForce RTX 3060 で 1000×1500 のページを 1440×2160 で表示した場合のものです。

| 用途 | フィルター | 時間 |
|---|---|---|
| 漫画や線画、画質重視 | `opencomic-ai/opencomic-ai-upscale-2x-compact-v2` | 約 560 ms |
| 高速な拡大 | `CuNNy2/CuNNy-4x16-NVL` | 約 60 ms |
| 高速な拡大 | `ACNet` | 約 60 ms |
| その中間 | `CuNNy2/CuNNy-8x32-NVL` | 約 150 ms |

拡大フィルターは、ページを元のサイズの 1.2 倍を超えて表示するときだけ動作します。この条件は NeeView の仕様では
なく、各拡大フィルターのファイル先頭近くにある `//!WHEN` の行によるもので、処理の負荷を考えて入れてあります。
フィルターはテキスト ファイルなので、この行を変更または削除してから NeeView で「フィルター一覧を更新」を使えば
反映されます。条件はコンパイルされたシェーダーには含まれないため、再コンパイルは必要ありません。

### 組み合わせの例

この順番でレイヤーとして追加します。先頭のフィルターから順に処理されます。

| 組み合わせ | 用途 |
|---|---|
| `CuNNy2/CuNNy-8x32-NVL` | 拡大。画質と速度のバランス型 |
| `Anime4K/Anime4K_Restore_CNN_Soft_L` → `CuNNy2/CuNNy-4x12-NVL` | 線を控えめに補正してから高速に拡大 |
| `opencomic-ai/opencomic-ai-artifact-removal-compact-v2` → `CuNNy2/CuNNy-4x12-NVL` | JPEG の圧縮ノイズを除去してから高速に拡大 |
| `opencomic-ai/opencomic-ai-descreen-hard-compact-v2` | 網点の除去（拡大なし） |
| `opencomic-ai/opencomic-ai-artifact-removal-compact-v2` → `opencomic-ai/opencomic-ai-upscale-2x-compact-v2` | 圧縮ノイズを除去してから高画質に拡大。最も重い組み合わせです |

補正・ノイズ除去・網点除去のフィルターは表示サイズに関係なく動作します。1.2 倍の条件があるのは拡大フィルターだけです。

## 内容

| パス | 内容 |
|---|---|
| `filters/` | フィルター。フォルダー構成がそのままフィルター ID になります |
| `docs/FORMAT.md` | NeeView フィルター形式 v1 の仕様（英語） |
| `tools/` | 変換・検証ツール |
| `original-filters/ported/` | NeeView 形式で直接書いたフィルター。`filters/` にある同名ファイルの元です |
| `THIRD-PARTY-NOTICES.md`、`LICENSES/` | 各フィルターの出典とライセンス |

フィルターの作り方と検証方法は [README.md](README.md#making-the-filters)（英語）をご覧ください。

## ライセンス

各フィルターは元の作品のライセンスに従います。詳しくは [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) を
ご覧ください。このリポジトリのために書いたファイル（ツールを含む）は GNU General Public License バージョン 3
以降です（[LICENSE](LICENSE)）。`Ani4Kv2_ArtCNN_C4F32_i2` のモデルの重みは非営利目的のみ使用できます
（CC BY-NC 4.0）。
