# Prompt Budget 中文快速開始

把程式碼交給 AI 前，先看哪些檔案能完整放進指定的 token 上限。可優先選擇出錯的測試或核心模組，超額的檔案會跳過，後面較小的檔案仍有機會放進去。

這是 gal111111 基於 Simon Willison 的 [files-to-prompt](https://github.com/simonw/files-to-prompt) 開發的獨立分支，採用 [Apache 2.0](LICENSE) 授權。套件名稱與指令均獨立。詳見 [英文文件](README.md) 和 [上游聲明](NOTICE)。

## 先預覽

需要 Python 3.10 或更新版本。在 macOS 或 Linux 執行以下指令。

```sh
git clone https://github.com/gal111111/files-to-prompt-budget.git
cd files-to-prompt-budget
python -m venv .venv
. .venv/bin/activate
python -m pip install .
prompt-budget files_to_prompt_budget -e py -m --focus 'packing.py' --max-tokens 1400 --dry-run
```

首次計數會下載 [tiktoken](https://github.com/openai/tiktoken) 詞表。之後可離線計算，無需 API 金鑰。預覽只顯示路徑、大小、token 用量與取捨結果。程式不會將原始碼上傳給模型。

## 產生檔案

```sh
prompt-budget files_to_prompt_budget -e py -m --focus 'packing.py' --max-tokens 1400 \
  -o review.md --manifest plan.json
```

- `review.md` 是可供檢查和複製的完整內容，`plan.json` 記錄每份檔案的取捨與最終用量。
- 預設使用 `o200k_base`，也支援 `--encoding cl100k_base`。其他模型的分詞方式可能不同。請為提問、工具和回答預留空間。
- 可重複指定 `--focus`，排在前面的規則優先。目錄掃描會讀取巢狀的 `.gitignore`，直接指定檔名則會略過目錄過濾規則。對外分享前請檢查內容。
