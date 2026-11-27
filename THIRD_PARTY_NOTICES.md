# Third-Party Notices & Attributions（第三方开源词库声明与致谢）

本仓库（`zime-packs`）整体采用 [GNU General Public License v3.0 (GPL-3.0)](LICENSE) 发布。仓库中部分基础与领域词典整理、清洗自以下优秀开源项目，在此完整保留上游版权、许可证声明及修改说明。

---

## 1. 雾凇拼音（rime-ice）

- **上游项目**：`iDvel/rime-ice`
- **项目地址**：https://github.com/iDvel/rime-ice
- **许可证**：GNU General Public License v3.0 (`GPL-3.0-only`) — 完整文本见仓库根目录 [LICENSE](LICENSE)
- **本仓库对应衍生文件**：
  - `dicts/base/rime_ice_zh.tsv`（源自 `cn_dicts/8105.dict.yaml` 与 `cn_dicts/base.dict.yaml`）
  - `dicts/base/zh_ext_rime_ice.dict.yaml`（源自 `cn_dicts/ext.dict.yaml`）
  - `dicts/base/zh_tencent_rime_ice.dict.yaml`（源自 `cn_dicts/tencent.dict.yaml`，注：该词表上游源自腾讯 AI Lab 开源词向量词表）
  - `dicts/domains/polyphone_fixes.dict.yaml`（部分条目合并自 `cn_dicts/others.dict.yaml`）
  - `dicts/domains/zh_en_mixed.dict.yaml`（部分条目合并自 `en_dicts/cn_en.txt` 与 `en_dicts/en_ext.dict.yaml`）
- **清洗与修改说明**：
  - 适配 `zime-core` 词典加载规范，过滤超出 `1..=12` 字或包含不支持字符（如特殊标点、扩展区字符）的词条；
  - 统一将拼音中的 `ü` 写作 `v`（`nue -> nve`、`lue -> lve`），去除重复词条并按词频排序；
  - 全部衍生文件继续以 **GPL-3.0** 协议开源发布。

---

## 2. 万象拼音（rime-wanxiang / rime-wanxiang-data）

- **上游作者 / 项目**：`amzxyz` — `amzxyz/rime-wanxiang` & `amzxyz/rime-wanxiang-data`
- **项目地址**：https://github.com/amzxyz/rime-wanxiang / https://github.com/amzxyz/rime-wanxiang-data
- **许可证**：[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
- **本仓库对应衍生文件**：
  - `dicts/base/en_wanxiang.tsv`（源自 `dicts/en.dict.yaml`）
  - `dicts/domains/places_diming.dict.yaml`（主体源自 `dicts/diming.dict.yaml`）
  - `dicts/domains/people_celebrities.dict.yaml`（主体源自 `dicts/mingren.dict.yaml`）
  - `dicts/domains/entertainment_artists.dict.yaml`（源自 `dicts/yiren.dict.yaml`）
  - `dicts/domains/polyphone_fixes.dict.yaml`（主体源自 `dicts/duoyin.dict.yaml` 与 `dicts/cuoyin.dict.yaml`）
  - `dicts/domains/zh_en_mixed.dict.yaml`（部分条目合并自 `dicts/mixed.dict.yaml`）
- **清洗与修改说明**：
  - 将原词库中的带声调拼音（如 `ā`、`ǘ`）去调转换为 `zime-core` 所需的纯小写无调 ASCII 拼音（`ü -> v`）；
  - 去除附加备注列与 `zime-core` 不支持的词条，去重并按词频重新排序；
  - 英文词库 `en_wanxiang.tsv` 仅保留长度 `2..=32` 的纯 ASCII 字母词并汇总最高词频。
- **免责与非背书声明**：本仓库对万象词库的格式适配与二次整理系独立行为，不代表原作者 `amzxyz` 对本项目或其衍生结果提供任何认可或背书；原始数据按“原样”提供，不附带任何担保。

---

## 3. THUOCL（清华大学开放中文词库）

- **上游作者 / 项目**：清华大学自然语言处理与社会人文计算实验室（THUNLP）— `thunlp/THUOCL`
- **项目地址**：https://github.com/thunlp/THUOCL
- **许可证**：MIT License（另注：THUNLP 官方文档说明该词库免费开放，若用于学术研究请按规范引用，如涉及企业商业用途建议联系 `thunlp@gmail.com` 确认授权）
- **本仓库对应衍生文件**：
  - `dicts/domains/idioms_chengyu.dict.yaml`（源自 `THUOCL_chengyu.txt`）
  - `dicts/domains/food_cuisine.dict.yaml`（源自 `THUOCL_food.txt`）
  - `dicts/domains/car_auto.dict.yaml`（主体源自 `THUOCL_car.txt`，并补充现代新能源与智能驾驶词条）
  - `dicts/domains/finance_economics.dict.yaml`（合并源自 `THUOCL_caijing.txt` 与现代证券/混排词条）
  - `dicts/domains/places_diming.dict.yaml`（补充合并自 `THUOCL_diming.txt`）
  - `dicts/domains/people_celebrities.dict.yaml`（补充合并自 `THUOCL_lishimingren.txt`）
- **清洗与修改说明**：
  - 去除 BOM 与多余空格，过滤长度超过 12 字或包含不支持符号的词条，转换为标准 Rime `.dict.yaml` 头部 + TSV 权重格式。
- **MIT 许可证文本**：

```text
MIT License

Copyright (c) THUNLP (Natural Language Processing Lab at Tsinghua University)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 4. 本仓库自建与整理内容

以下目录与文件为本仓库原创整理或从 `zime-core` 同步：

- `configs/`、`shuangpin/`、`mappings/`、`layouts/`、`scripts/`、`dicts/demos/`
- `dicts/games/`（热门游戏内部行话词典包，按 `genres/` 品类通用层与 `titles/` 单游专属层完全解耦）
- `dicts/domains/` 中自建专业术语包（`basic_common_phrases`、`cs_ai_dev`、`gov_public_security`、`medicine_health`、`law_compliance`、`science_engineering`、`internet_digital_acg`）
- `ngram/`（自训练词级/字级 3-gram 模型与示例语料）
