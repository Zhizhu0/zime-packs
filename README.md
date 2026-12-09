# zime-packs

**zime 输入法** 的统一扩展包仓库，收录可直接被 `zime-core` 加载引用的全部基础大词库、真实开源分类词典、热门游戏内部行话、双拼方案、数字符号映射、空间键盘布局与 N-gram 语言模型。

## 扩展包总览

| 目录 | 类型 | 已收录内容 |
| :--- | :--- | :--- |
| `configs/` | 引擎完整配置预设 | `default_config.json`（同步自 `zime-core` 默认配置） |
| `shuangpin/` | 双拼方案 (`ShuangpinScheme`) | `xiaohe.json`（小鹤）、`ziranma.json`（自然码）、`microsoft.json`（微软）、`sougou.json`（搜狗）、`abc.json`（智能ABC） |
| `mappings/numbers/` | 数字映射 (`number_map`) | `default_qwerty_top.json`（顶行 `q..p`）、`home_row.json`（主行 `a..;`） |
| `mappings/symbols/` | 符号映射 (`symbol_map`) | `default_symbols.json`（默认 55 符号全集）、`minimal_zh.json`（精简中文标点）、`programming.json`（编程高频符号） |
| `mappings/emoji/` | Emoji 候选映射 (`emoji`) | `emoji_zh.txt`（兼容 Rime-ice / OpenCC 格式的常用中文 Emoji 候选映射表） |
| `layouts/` | 空间键盘布局 (`KeyboardLayout`) | `qwerty_staggered.json`（桌面错排 QWERTY）、`mobile_qwerty.json`（手机 26 键 QWERTY）、`t9_numpad.json`（T9 九键小键盘布局 + `key_groups`） |
| `dicts/base/` | 基础与大规模核心词典 | 雾凇基础词库 `rime_ice_zh.tsv`（36.8 万）、雾凇扩展 `zh_ext_rime_ice.dict.yaml`（33.3 万）、腾讯大词频 `zh_tencent_rime_ice.dict.yaml`（98.2 万）、万象全量英文 `en_wanxiang.tsv`（7.0 万）及轻量核心词库 |
| `dicts/domains/` | 分类生活与专业领域词典包 | 16 个分类领域包（源自 THUOCL、万象拼音、雾凇拼音及政务公安、医药法律、金融、CS/AI 等专业术语，共约 20.7 万词条） |
| `dicts/games/` | 热门游戏内部行话词典包 | 按「品类通用层 `genres/`（9 包）」与「单款游戏专属层 `titles/`（22 包）」完全解耦，跨层严格零交集，按所玩游戏自由组合 |
| `dicts/demos/` | 示例外部词典包 | `dev_demo.txt`、`medical_demo.txt`、`trending_demo.txt` |
| `ngram/` | N-gram 语言模型与语料 | `corpus.txt`（预分词示例语料）；预训练二进制 `zh_trigram.bin`、`zh_char_trigram.bin` 通过 **GitHub Releases** 分发（不入 Git，原始大语料存放于 `ngram/raw/`） |
| `vocab/` | Phase 3 定制词表 | `zime_vocab_16k.json`（基于本仓库全量单字/符号/英文 BPE 确定性生成的 16K 词表） |
| `eval/` | Phase 3 黄金评测集与 Colab/Kaggle 管线 | `phase3_golden_raw.jsonl`、`phase3_golden_eval.jsonl`（120 条 6 维度黄金基准）、`phase3_qwen4_colab.ipynb`（Colab 教师评测）、`phase3_datagen_colab.ipynb`（Colab 云端一键造数）、`phase3_train_hybrid_colab.ipynb` / `phase3_train_hybrid_kaggle.ipynb`（83M 从零训练）与 `phase3_qwen35_prune_kaggle.ipynb`（`Qwen3.5-0.8B-Base` 16层瘦身+愈合+1:1 SFT） |
| `scripts/` | 导入、训练、校验与索引脚本 | `validate_and_index.py`（全量校验 + 生成 `manifest.json`）、`build_phase3_vocab.py`、`build_phase3_eval.py`、`import_local_dicts.py`、`ngram_trainer/` |

---

### 1. 基础与大规模词库 (`dicts/base/`)

适合配置在 `EngineConfig.zh_dicts` / `en_dicts` 中，首次编译为 `lexicon.zlex` 后即可零拷贝毫秒加载：

| 文件 | 词条数 | 说明 |
| :--- | ---: | :--- |
| `rime_ice_zh.tsv` | 368,883 | 雾凇拼音中文基础高频词库 |
| `zh_ext_rime_ice.dict.yaml` | 333,568 | 雾凇拼音中文长尾扩展大词库（带精准无调拼音与词频） |
| `zh_tencent_rime_ice.dict.yaml` | 982,151 | 腾讯大规模互联网中文词频补充词库 |
| `zh_lexicon.tsv` | 1,794 | 日常高频对话补充词库 |
| `en_wanxiang.tsv` | 70,647 | 万象开源全量英文词频词库（纯 ASCII 英文） |
| `en_common_ext.tsv` | 1,354 | 轻量级常用办公/开发英文词库 |
| `en_lexicon.tsv` | 198 | 极简核心英文词库 |

---

### 2. 生活与专业领域词典包 (`dicts/domains/`)

支持通过 `:packadd` 或 `dict_packs.packs` 按需热挂载：

| 文件 | 词条数 | 覆盖范围与数据来源 |
| :--- | ---: | :--- |
| `places_diming.dict.yaml` | 125,968 | 中国与世界各级地名（万象 `diming` + THUOCL 地名） |
| `people_celebrities.dict.yaml` | 32,449 | 古今中外历史与当代名人（万象 `mingren` + THUOCL 历史名人） |
| `entertainment_artists.dict.yaml` | 14,437 | 影视文娱与演艺明星（万象 `yiren`） |
| `food_cuisine.dict.yaml` | 8,959 | 饮食、菜品与常见食材（THUOCL 饮食词库） |
| `idioms_chengyu.dict.yaml` | 8,519 | 汉语成语与四字惯用语（THUOCL 成语词库） |
| `polyphone_fixes.dict.yaml` | 4,955 | 高频多音字消歧与常见异读短语（万象 `duoyin`/`cuoyin` + 雾凇 `others`） |
| `finance_economics.dict.yaml` | 3,991 | 金融、证券、宏观经济与财税会计（THUOCL 财经 + 现代证券混排术语） |
| `zh_en_mixed.dict.yaml` | 3,867 | 真实高频中英数混排、品牌与代码词（万象 `mixed` + 雾凇 `cn_en`/`en_ext`） |
| `car_auto.dict.yaml` | 1,794 | 汽车与新能源智能驾驶出行（THUOCL 汽车 + 新能源智驾热词） |
| `cs_ai_dev.dict.yaml` | 354 | 计算机科学、AI 大模型（LLM/Agent/RAG）、云原生与开发框架 |
| `gov_public_security.dict.yaml` | 296 | 政务服务（一网通办、放管服）、机关公文与公安警务实务（接处警、情指行一体化、一标三实、反诈、执法规范化等） |
| `basic_common_phrases.dict.yaml` | 291 | 现代办公、高频表达与日常中英混排短语 |
| `medicine_health.dict.yaml` | 241 | 临床常见疾病、常用药物、影像检验与医学混排词 |
| `internet_digital_acg.dict.yaml` | 214 | 互联网运营、消费电子数码硬件与流行热词 |
| `science_engineering.dict.yaml` | 173 | 数理化基础科学、半导体芯片、电子通信与新能源工程 |
| `law_compliance.dict.yaml` | 158 | 民商法、合同法、诉讼仲裁、劳动法、知产与数据合规 |

---

### 3. 热门游戏内部行话词典包 (`dicts/games/`)

采用 **两层解耦、严格零交集** 设计（手写词包均不编造假权重，避免干扰 `zime-core` 包内对数归一化与真实 3-gram 排序）：

- **`dicts/games/genres/`（品类通用层，9 个包）**：
  - `common.dict.yaml`（全游戏通用：排位/上分/连跪/挂机/演员/CD/Buff/BOSS战等）
  - `moba.dict.yaml`（MOBA 通用：对线/补刀/线权/越塔/开团/拉扯/反野/Gank/Carry 等）
  - `autochess.dict.yaml`（自走棋通用：追三/D牌/赌狗/吃利息/锁血/血入/天胡/发牌员等）
  - `fps.dict.yaml`（FPS 射击通用：干拉/架枪/预瞄/急停/压枪/背闪/单向烟/回防/Eco/Peek 等）
  - `extraction.dict.yaml`（搜打撤通用，与 `fps` 零交集：跑刀/鼠鼠/猛攻/夺舍/六套/大红/丢包撤/拉闸撤/护航等）
  - `battle_royale.dict.yaml`（战术竞技/吃鸡通用，与 `fps` 零交集：伏地魔/落地成盒/跑毒/决赛圈/空投/三级头/堵桥等）
  - `gacha.dict.yaml`（二次元抽卡通用：大小保底/双黄/专武/命座/排轴/速切/增伤拐/坐牢/双爆/零加一等）
  - `mmo.dict.yaml`（MMO 副本通用：团本/开荒/伐木/仇恨/奶妈/装等/金团/固定队/DPS/OT/Roll点等）
  - `soulslike_action.dict.yaml`（动作/魂系通用：弹反/无敌帧/削韧/处决/无伤/速通/轮椅流/逃课流/坐火等）

- **`dicts/games/titles/`（单款游戏专属层，22 个包，与所属大类严格 0 交集）**：
  - **MOBA / 自走棋**：`lol`（英雄联盟）、`honor_of_kings`（王者荣耀）、`dota2`（DOTA2）、`tft_jcc`（金铲铲之战/云顶之弈）
  - **FPS / 搜打撤 / 吃鸡**：`valorant`（无畏契约）、`cs2`（CS2 反恐精英）、`delta_force`（三角洲行动）、`arena_breakout_tarkov`（暗区突围/逃离塔科夫）、`pubg_peacekeeper`（绝地求生/和平精英）
  - **二次元抽卡**：`genshin`（原神）、`star_rail`（崩坏：星穹铁道）、`wuthering_waves`（鸣潮）、`zzz`（绝区零）、`arknights`（明日方舟）
  - **MMO / 动作魂系 / 沙盒 / 社交**：`naraka`（永劫无间）、`wow`（魔兽世界）、`ff14`（最终幻想14）、`monster_hunter`（怪物猎人）、`elden_ring`（艾尔登法环）、`black_myth_wukong`（黑神话：悟空）、`minecraft`（我的世界）、`sky_cotl`（光遇）

**组合加载示例**（只挂自己玩的游戏，无任何冗余重复）：

```text
# 例 1：玩《三角洲行动》 = FPS 通用 + 搜打撤通用 + 三角洲专属
:packadd /path/to/zime-packs/dicts/games/genres/fps.dict.yaml fps
:packadd /path/to/zime-packs/dicts/games/genres/extraction.dict.yaml extraction
:packadd /path/to/zime-packs/dicts/games/titles/delta_force.dict.yaml delta

# 例 2：玩《光·遇》 = 直接挂单游专属包
:packadd /path/to/zime-packs/dicts/games/titles/sky_cotl.dict.yaml sky
```

---

## 在 `zime-core` 中快速使用

### 1. 交互式热加载领域 / 游戏行话词典包

在 `zime-core` CLI 中直接加载任意词典包（不重建底层 `lexicon.zlex`）：

```text
:packadd /path/to/zime-packs/dicts/domains/polyphone_fixes.dict.yaml polyphone
:packadd /path/to/zime-packs/dicts/domains/zh_en_mixed.dict.yaml mixed
:packadd /path/to/zime-packs/dicts/domains/food_cuisine.dict.yaml food
:packadd /path/to/zime-packs/dicts/games/genres/fps.dict.yaml fps
:packadd /path/to/zime-packs/dicts/games/genres/extraction.dict.yaml extraction
:packadd /path/to/zime-packs/dicts/games/titles/delta_force.dict.yaml delta
:packs
```

### 2. 在 `EngineConfig` JSON 中持久化配置

- **基础词典**：将 `dicts/base/*` 配置到 `zh_dicts` / `en_dicts`（如搭配 `en_wanxiang.tsv` 显著增强英文混输体验）。
- **外部词典包**：将所需领域或游戏包路径加入 `dict_packs.packs` 数组。
- **双拼方案**：将 `shuangpin/*.json` 的内容填入 `custom_shuangpin` 字段。
- **数字/符号映射**：将 `mappings/numbers/*.json` 或 `mappings/symbols/*.json` 对应的 `number_map` / `symbol_map` 填入配置。
- **空间键盘布局**：将 `layouts/*.json` 的内容填入 `spatial.custom_layout` 字段。
- **N-gram 模型**：从本仓库 **GitHub Releases** 下载预训练的 `zh_trigram.bin` 与 `zh_char_trigram.bin` 放到 `ngram/` 目录（或用下方 `scripts/ngram_trainer/` 本地训练），并在配置中将 `lm_bin` / `char_lm_bin` 指向对应路径；`data/lexicon.zlex` 为纯本地派生缓存，由 `zime-core` 首次加载 `dicts/base/` 时自动编译生成（不再通过云端 Release 分发）。

## 校验、训练与维护

### 1. 离线重新训练 3-gram 语言模型

将大规模原始中文语料（如 `train_corpus_shuffled.txt`）放入 `ngram/raw/`（已加入 `.gitignore`，不入库）后，可直接运行同步自 `zime-core` 的零依赖 Rust 训练工具：

```powershell
# 训练词级 3-gram 模型 -> ngram/zh_trigram.bin (ZIME3G03)
cargo run --manifest-path scripts/ngram_trainer/Cargo.toml --release --bin train_lm -- --max-mb 350 --min-uni 5 --min-bi 3 --min-tri 3

# 训练字级 3-gram 模型 -> ngram/zh_char_trigram.bin (ZIME3G03)
cargo run --manifest-path scripts/ngram_trainer/Cargo.toml --release --bin train_char_lm -- --max-mb 350 --min-uni 5 --min-bi 3 --min-tri 3

# 如需将旧版 ZIME3G01/ZIME3G02 模型原地升级为 ZIME3G03
cargo run --manifest-path scripts/ngram_trainer/Cargo.toml --release --bin convert_lm_mmap
```

### 2. 全量格式校验与索引刷新

修改或新增任意扩展包（或重新训练 N-gram 模型）后，运行校验脚本检查格式并刷新 `manifest.json`：

```powershell
python scripts/validate_and_index.py
```

## 开源许可与致谢

- 本仓库整体采用 **[GNU GPL-3.0](LICENSE)** 协议开源。
- 仓库中包含清洗、整理自 **雾凇拼音（`iDvel/rime-ice`，GPL-3.0）**、**万象拼音（`amzxyz/rime-wanxiang`，CC BY 4.0）** 与 **THUOCL（`thunlp/THUOCL`，MIT）** 的衍生词典数据，完整署名、原协议文本及修改说明请参阅 **[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)**。

