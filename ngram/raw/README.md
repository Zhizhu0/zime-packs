# Raw N-gram Training Corpora (`ngram/raw/`)

本目录用于存放大规模原始中文训练语料（例如 `train_corpus_shuffled.txt`，约 3.0 GB），供 `scripts/ngram_trainer/` 离线训练生成 `ngram/zh_trigram.bin`（词级 3-gram）与 `ngram/zh_char_trigram.bin`（字级 3-gram）。

> [!NOTE]
> `.gitignore` 已忽略 `ngram/raw/*`（仅保留本说明文件 `README.md`）以及训练产物 `ngram/*.bin`（预训练二进制模型改由 GitHub Releases 分发），均不会提交至 Git 仓库。

## 重新训练示例

在仓库根目录执行（默认自动读取 `ngram/raw/train_corpus_shuffled.txt` 与 `dicts/base/{rime_ice_zh,zh_lexicon}.tsv`）：

```powershell
# 1. 训练词级 3-gram 模型 -> ngram/zh_trigram.bin (ZIME3G03)
cargo run --manifest-path scripts/ngram_trainer/Cargo.toml --release --bin train_lm -- --max-mb 350 --min-uni 5 --min-bi 3 --min-tri 3

# 2. 训练字级 3-gram 模型 -> ngram/zh_char_trigram.bin (ZIME3G03)
cargo run --manifest-path scripts/ngram_trainer/Cargo.toml --release --bin train_char_lm -- --max-mb 350 --min-uni 5 --min-bi 3 --min-tri 3

# 3. 如有旧版 ZIME3G01/ZIME3G02 模型，原地升级为 ZIME3G03
cargo run --manifest-path scripts/ngram_trainer/Cargo.toml --release --bin convert_lm_mmap
```

也可通过 `--corpus <路径>`、`--out <路径>`、`--dict <词典路径>` 覆盖默认路径。训练完成后请运行 `python scripts/validate_and_index.py` 刷新 `manifest.json`。
