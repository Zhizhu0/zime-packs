# zime-packs

**zime 输入法** 的统一扩展包仓库，收录可直接被 `zime-core` 加载引用的全部基础与专业扩展资源。

## 扩展包总览

| 目录 | 类型 | 已收录内容 |
| :--- | :--- | :--- |
| `configs/` | 引擎完整配置预设 | `default_config.json`（同步自 `zime-core` 默认配置） |
| `shuangpin/` | 双拼方案 (`ShuangpinScheme`) | `xiaohe.json`（小鹤）、`ziranma.json`（自然码）、`microsoft.json`（微软）、`sougou.json`（搜狗）、`abc.json`（智能ABC） |
| `mappings/numbers/` | 数字映射 (`number_map`) | `default_qwerty_top.json`（顶行 `q..p`）、`home_row.json`（主行 `a..;`） |
| `mappings/symbols/` | 符号映射 (`symbol_map`) | `default_symbols.json`（默认 55 符号全集）、`minimal_zh.json`（精简中文标点）、`programming.json`（编程高频符号） |
| `layouts/` | 空间键盘布局 (`KeyboardLayout`) | `qwerty_staggered.json`（桌面错排 QWERTY）、`mobile_qwerty.json`（手机 26 键 QWERTY） |
| `dicts/base/` | 基础核心词典 | `rime_ice_zh.tsv`（36.8 万雾凇中文词频）、`zh_lexicon.tsv`（中文日常高频补充）、`en_lexicon.tsv`（核心英文词库）、`en_common_ext.tsv`（扩展基础英文常用词库） |
| `dicts/demos/` | 示例外部词典包 | `dev_demo.txt`、`medical_demo.txt`、`trending_demo.txt`（同步自 `zime-core`） |
| `dicts/domains/` | 基础与专业领域词典包 | 见下表（共 7 个包，1,634 条词条，全部通过 `zime-core` 实测 **0 跳过**） |
| `ngram/` | N-gram 语言模型与语料 | `zh_trigram.bin`（词级 3-gram `ZIME3G03`）、`zh_char_trigram.bin`（字级 3-gram `ZIME3G03`）、`corpus.txt`（预分词示例语料） |
| `scripts/` | 维护与校验脚本 | `validate_and_index.py`（格式/拼音/双拼覆盖率校验 + 自动生成 `manifest.json`） |

### 领域与基础词典包清单 (`dicts/domains/`)

| 文件 | 包名 (`id`) | 词条数 | 覆盖范围 |
| :--- | :--- | ---: | :--- |
| `basic_common_phrases.dict.yaml` | `zime_basic_common_phrases` | 291 | 高频四字成语、惯用语、现代办公与日常中英混排词 |
| `cs_ai_dev.dict.yaml` | `zime_cs_ai_dev` | 354 | 计算机科学、AI 大模型（LLM/Agent/RAG）、云原生、主流语言框架与代码复合词 |
| `medicine_health.dict.yaml` | `zime_medicine_health` | 241 | 临床常见疾病、药理学常用药、影像检验项目与医学中英混排词 |
| `finance_economics.dict.yaml` | `zime_finance_economics` | 203 | 证券交易、基金量化、宏观经济、财报会计税务与金融缩写词 |
| `law_compliance.dict.yaml` | `zime_law_compliance` | 158 | 民商法、合同法、公司法、诉讼仲裁、劳动法、知识产权与数据合规 |
| `science_engineering.dict.yaml` | `zime_science_engineering` | 173 | 数理化基础科学、半导体芯片、电子电路通信、机器人与新能源 |
| `internet_digital_acg.dict.yaml` | `zime_internet_digital_acg` | 214 | 互联网产品运营、消费电子数码硬件、游戏电竞与网络流行热词 |

## 在 `zime-core` 中快速使用

### 1. 交互式热加载领域词典包

在 `zime-core` CLI 中直接加载任意词典包（不重建底层 `lexicon.zlex`）：

```text
:packadd /path/to/zime-packs/dicts/domains/basic_common_phrases.dict.yaml basic
:packadd /path/to/zime-packs/dicts/domains/cs_ai_dev.dict.yaml cs_ai
:packadd /path/to/zime-packs/dicts/domains/medicine_health.dict.yaml medicine
:packs
```

### 2. 在 `EngineConfig` JSON 中持久化配置

- **词典包**：将路径加入 `dict_packs.packs` 数组，或将 `dicts/base/*` 加入 `zh_dicts` / `en_dicts`。
- **双拼方案**：将 `shuangpin/*.json` 的内容填入 `custom_shuangpin` 字段。
- **数字/符号映射**：将 `mappings/numbers/*.json` 或 `mappings/symbols/*.json` 对应的 `number_map` / `symbol_map` 填入配置。
- **空间键盘布局**：将 `layouts/*.json` 的内容填入 `spatial.custom_layout` 字段。
- **N-gram 模型**：将 `lm_bin` / `char_lm_bin` 指向 `ngram/zh_trigram.bin` 与 `ngram/zh_char_trigram.bin`。

## 校验与维护

修改或新增任意扩展包后，运行校验脚本检查格式并刷新 `manifest.json`：

```powershell
python scripts/validate_and_index.py
```
