<p align="center">
  <img src="assets/app_icon.png" alt="EasingCreate Icon" width="96" />
</p>

# EasingCreate

Maya の Graph Editor 風の GUI でマルチポイント・ベジェ曲線のイージングを直感的に作成・編集し、そのまま C++17 ヘッダオンリーファイル (`.hpp`) として出力できるデスクトップツールです。

## 主な機能

- **Maya Graph Editor 風カーブエディタ**
  - キーフレームの追加・移動・複数選択（マーキー選択）・削除・軸ロック移動 (`Shift+ドラッグ`)・**コピー＆ペースト (`Ctrl+C`/`V`)**・**繰り返し複製**・**複数キー範囲スケール＆一括オフセット/整列**
  - 接線タイプ切替：`自動 (Auto)` / `スプライン (Spline)` / `リニア (Linear)` / `フラット (Flat)` / `ステップ (Stepped)` / `自由 (Free)`（ツールバー状態表示＆右クリックメニュー対応）
  - `分割 (Break)` / `統合 (Unify)`、`ウェイト有 (Weighted)` / `ウェイト無 (Non-Weighted)`
  - **比較用ゴーストカーブ（Buffer Curve）**、**他カーブ重ね表示**、**左右反転・上下反転・0〜1正規化**、**端点ロック**、**ドラッグ中の数値ツールチップ**
  - パン (`中ドラッグ` / `Alt+左ドラッグ`)・ズーム (`ホイール` / `Alt+右ドラッグ`)・全体表示 (`F` / `A`)
  - グリッドスナップ（`0.01 / 0.05 / 0.10 / 1F`）、時間軸フレーム表示切替 (`0F〜`)、速度グラフ表示、全ハンドル表示、Undo / Redo (`Ctrl+Z` / `Ctrl+Y`)
- **加減速計算・物理スプリング・数式・合成・自動簡略化**
  - **加減速計算**: 全体フレーム数・加減速タイミング（低フレーム優先非線形スライダー）・加減速量（10%基準）・適用区間指定・S字加減速・リアルタイム反映対応
  - **物理スプリング**: 剛性・減衰・質量・初速から物理バネ減衰カーブを解析計算してベジェキー化
  - **数式生成 & 2カーブ合成**: `1 - pow(1 - t, 3)` 等の数式からのカーブ生成、2カーブのブレンド／乗算／加算合成
  - **カーブ自動簡略化**: 大量キー（例：1Fごとの加減速カーブ）を許容誤差以内で少ない滑らかなベジェキーへ自動圧縮、選択キーの均等配置・スムージング
- **リアルタイムプレビュー & 解析表示**
  - 移動（残像＋**2カーブ同時比較ボール**）・拡大縮小・回転・不透明度・**縦移動・UI出現**・**任意画像 (PNG/JPG) プレビュー**
  - **2D 軌道プレビュー（Xカーブ × Yカーブ）** ＆ **全カーブ一斉比較再生ダイアログ**
  - **速度・加速度（2階微分）グラフ表示**、**オーバーシュート領域（0〜1外）強調表示**、**テーマ（ダーク／ハイコントラスト／ライト）＆文字サイズ切替**
  - **コマ送り（`←` / `→`）**・**FPS切替（60/30/24/無制限）**・`Space` キー再生/停止、プレビューサイズ `小／中／大` 切替
- **プリセット & プロジェクト管理**
  - 19種類の標準プリセット（**ミニ波形サムネイル＋検索フィルタ**）＋**お気に入りプリセット登録（★）**、**カーブのドラッグ並び替え**
  - `.json` / `.hpp` の**ドラッグ＆ドロップ読み込み**、**最近開いたファイル履歴**、未保存警告、**前回設定の自動記憶**、操作ガイド (`F1`)
- **C++17 / C++20 `.hpp`・Lua `.lua`・Unity・Unreal・CSS・CSV・PNG 出力**
  - **C++**: 外部依存ゼロ、`float` / `double` 切替、**C++20 `constexpr` 評価モード**、**`enum class CurveId` + `Evaluate(id, t)` ディスパッチ生成**
  - **Lua**: Lua 5.1〜5.4 / LuaJIT 互換の単体モジュール (`.lua`) を出力（`require("EasingCurves")` で即利用、Exact Bezier / LUT / 名前指定 `Evaluate(name, t)` / 再インポート対応）
  - **ベジェ厳密評価** と **LUT 配列** の両方または片方を選択出力、`.hpp` / `.lua` からの再インポート・リンク先自動上書き出力対応
  - **Unity `AnimationCurve` (.cs)**、**Unreal Engine `UCurveFloat` (.json)**、**CSS `cubic-bezier(...)` 取込／コピー**、**CSV 数値テーブル**、**PNG グラフ画像** 出力に対応

---

## 使い方（Windows）

### 1. 実行ファイルから起動（Python 不要）
リポジトリ直下の **`EasingCreate.exe`** をダブルクリックするだけで起動します。

### 2. 出力した `.hpp` を C++ で使う例
```cpp
#include "EasingCurves.hpp"

void Update(float t) {
    // 厳密な3次ベジェ評価（t は通常 0.0f ～ 1.0f）
    float v1 = Easing::EaseInOut(t);

    // 超高速な LUT 参照（線形補間付き）
    float v2 = Easing::EaseInOutLUT(t);
}
```

### 3. 出力した `.lua` を Lua で使う例
```lua
local Easing = require("EasingCurves")

local v1 = Easing.EaseInOut(t)            -- 厳密な3次ベジェ評価
local v2 = Easing.EaseInOutLUT(t)         -- 高速 LUT 参照（線形補間付き）
local v3 = Easing.Evaluate("EaseInOut", t) -- 名前指定呼び出し
```

### 基本操作ショートカット
| 操作 | 機能 |
| --- | --- |
| `中ドラッグ` / `Alt + 左ドラッグ` | ビュー移動（パン） |
| `ホイール` / `Alt + 右ドラッグ` | 拡大・縮小（`Shift+ホイール`: 縦のみ / `Ctrl+ホイール`: 横のみ） |
| `ダブルクリック` / `Shift + 左クリック` | キーフレーム追加 |
| `Delete` / `Backspace` | 選択キーフレーム削除 |
| `右クリック` | コンテキストメニュー（キー追加・削除・接線設定） |
| `Space` | アニメーション再生 / 一時停止 |
| `F` / `A` | 全体表示（フレーミング） |
| `Ctrl + Z` / `Ctrl + Y` | 元に戻す / やり直し |
| `Ctrl + E` | C++ (`.hpp`) を出力 |
| `上部ルーラードラッグ` | 再生ヘッドのスクラブ |
| `数値入力欄の左右ドラッグ` | マウスで数値増減（`Shift`: 微調整 / `Ctrl`: 高速 / クリックで直接入力） |
| `F1` | 操作ガイド・ショートカット一覧を表示 |
| ドラッグ＆ドロップ | `.json` / `.hpp` ファイルをウィンドウへ落として読み込み |

---

## 開発・ソースからの起動 / EXE ビルド

Python 3.10+ 環境で実行・ビルドする場合：

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

単体実行ファイル (`EasingCreate.exe`) を再ビルドする場合：

```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\build_exe.bat
```

テスト実行：

```powershell
.\.venv\Scripts\python.exe tests\test_easing.py
```

---

## ライセンス

[LICENSE](LICENSE)（MIT No Attribution / Copyright 2026 stella-apex）
