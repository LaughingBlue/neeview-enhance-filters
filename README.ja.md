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

拡大フィルターは、ページを元のサイズの 1.2 倍を超えて表示するときだけ動作します。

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
