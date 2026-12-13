<p align="center">
  <img src="assets/app_icon.png" alt="EasingCreate Icon" width="96" />
</p>

# EasingCreate

Maya の Graph Editor 風の GUI でマルチポイント・ベジェ曲線のイージングを直感的に作成・編集し、そのまま C++17 ヘッダオンリーファイル (`.hpp`) として出力できるデスクトップツールです。

## 主な機能

- **Maya Graph Editor 風カーブエディタ**
  - キーフレームの追加・移動・複数選択（マーキー選択）・削除・軸ロック移動 (`Shift+ドラッグ`)
  - 接線タイプ切替：`自動 (Auto)` / `スプライン (Spline)` / `リニア (Linear)` / `フラット (Flat)` / `ステップ (Stepped)` / `自由 (Free)`
  - `分割 (Break)` / `統合 (Unify)`、`ウェイト有 (Weighted)` / `ウェイト無 (Non-Weighted)`
  - パン (`中ドラッグ` / `Alt+左ドラッグ`)・ズーム (`ホイール` / `Alt+右ドラッグ`)・全体表示 (`F` / `A`)
  - グリッドスナップ、速度（微分）グラフ表示、全ハンドル表示、Undo / Redo (`Ctrl+Z` / `Ctrl+Y`)
- **加減速計算（フレームベース自動生成）**
  - 「全体フレーム数」「加減速タイミング（Xフレームごと）」「加減速量（`+XX%` 加速 / `-XX%` 減速）」からカーブを自動計算
  - 乗算（毎回倍率で変化）／加算（毎回一定量で変化）、補間タイプ選択、リアルタイム反映チェックボックス対応
- **リアルタイムプレビュー**
  - 移動（残像付き）・拡大縮小・回転・不透明度を同時プレビュー、再生ヘッドのスクラブ同期
  - 表示サイズ `小`（右パネル）／`中`（グラフ下ワイド）／`大`（ウィンドウ下部全幅）切替対応
- **19種類のプリセット & 複数カーブ管理**
  - Quad / Cubic / Expo / Back / Bounce / Elastic / Anticipation & Overshoot / Pulse / Stepped 等を収録
  - プロジェクト内に複数カーブを保持し、1つの `.hpp` にまとめて出力可能
- **C++17 ヘッダオンリー (`.hpp`) 出力 & 再インポート**
  - 外部依存ゼロ（標準ライブラリ `<algorithm>`, `<array>`, `<cmath>`, `<cstddef>` のみ）
  - **ベジェ厳密評価 (`EvaluateBezier`)** と **LUT 配列 (`EvaluateLUT`)** の両方または片方を選択出力
  - `.hpp` 末尾に JSON メタデータを埋め込むことで、ツールから `.hpp` を直接再読み込みして再編集可能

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

### 基本操作ショートカット
| 操作 | 機能 |
| --- | --- |
| `中ドラッグ` / `Alt + 左ドラッグ` | ビュー移動（パン） |
| `ホイール` / `Alt + 右ドラッグ` | 拡大・縮小（`Shift+ホイール`: 縦のみ / `Ctrl+ホイール`: 横のみ） |
| `ダブルクリック` / `Shift + 左クリック` | キーフレーム追加 |
| `Delete` / `Backspace` | 選択キーフレーム削除 |
| `F` / `A` | 全体表示（フレーミング） |
| `Ctrl + Z` / `Ctrl + Y` | 元に戻す / やり直し |
| `Ctrl + E` | C++ (`.hpp`) を出力 |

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

[LICENSE](LICENSE)（MIT No Attribution / Copyright 2026 Spica Tools）
