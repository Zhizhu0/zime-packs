#!/usr/bin/env python3
"""Convert and import Rime-Ice, Wanxiang, and THUOCL dictionaries into zime-packs format.

All source paths are passed via CLI flags so no machine-specific paths are stored in the repository.
"""

from __future__ import annotations

import argparse
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Reuse exact zime-core rules from validate_and_index.py
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_and_index import (  # noqa: E402
    OPT_MIXED_SYMBOLS,
    VALID_SYLLABLES,
    classify_entry,
    is_cjk,
    is_context_space,
    normalize_syllable,
    parse_weight,
)

TONE_MAP = str.maketrans(
    {
        "ā": "a", "á": "a", "ǎ": "a", "à": "a",
        "ē": "e", "é": "e", "ě": "e", "è": "e",
        "ī": "i", "í": "i", "ǐ": "i", "ì": "i",
        "ō": "o", "ó": "o", "ǒ": "o", "ò": "o",
        "ū": "u", "ú": "u", "ǔ": "u", "ù": "u",
        "ǖ": "v", "ǘ": "v", "ǚ": "v", "ǜ": "v", "ü": "v",
        "ń": "n", "ň": "n", "ǹ": "n",
        "ḿ": "m",
    }
)


def strip_tones_pinyin(raw_py: str) -> list[str] | None:
    """Convert tone-marked pinyin (e.g. 'zhū mù láng mǎ' or 'lǜ sè') to zime-core ASCII syllables."""
    s = unicodedata.normalize("NFC", raw_py.strip()).lower()
    # Strip any auxiliary code after ';' if present
    tokens = []
    for tok in re.split(r"[\s'\-]+", s):
        if not tok:
            continue
        tok = tok.split(";", 1)[0]
        tok = tok.translate(TONE_MAP)
        # Decompose any remaining combining marks
        tok = "".join(c for c in unicodedata.normalize("NFD", tok) if unicodedata.category(c) != "Mn")
        tok = re.sub(r"[^a-z]", "", tok)
        if not tok:
            return None
        tok = normalize_syllable(tok)
        if tok not in VALID_SYLLABLES:
            return None
        tokens.append(tok)
    return tokens if tokens else None


def load_known_cjk_chars() -> set[str]:
    """Load single CJK chars supported by rime_ice_zh.tsv so auto-pinyin entries never get skipped."""
    chars: set[str] = set()
    p = ROOT / "dicts" / "base" / "rime_ice_zh.tsv"
    if not p.exists():
        return chars
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            w = s.split("\t", 1)[0]
            if len(w) == 1 and is_cjk(w):
                chars.add(w)
    return chars


def read_dict_lines(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff").splitlines()
    start = 0
    for i, l in enumerate(lines[:60]):
        if l.strip() == "...":
            start = i + 1
            break
    out = []
    for l in lines[start:]:
        s = l.strip()
        if not s or s.startswith("#"):
            continue
        out.append(s)
    return out


def write_dict_yaml(
    out_path: Path,
    name: str,
    comment: str,
    rows: list[tuple[str, str | None, int | None]],
) -> int:
    header = [
        "---",
        f"# {comment}",
        f"name: {name}",
        'version: "2026.11"',
        "sort: by_weight",
        "...",
    ]
    body: list[str] = []
    for word, py, weight in rows:
        if py and weight is not None:
            body.append(f"{word}\t{py}\t{weight}")
        elif py:
            body.append(f"{word}\t{py}")
        elif weight is not None:
            body.append(f"{word}\t{weight}")
        else:
            body.append(word)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(header + body) + "\n", encoding="utf-8")
    return len(body)


def is_valid_entry(word: str, py: str | None, known_chars: set[str]) -> bool:
    kind = classify_entry(word)
    if kind == "Unsupported":
        return False
    if kind == "PureChinese":
        cjk_chars = [c for c in word if not is_context_space(c)]
        if not (1 <= len(cjk_chars) <= 12):
            return False
        if py is not None:
            syls = py.split()
            return len(syls) == len(cjk_chars) and all(s in VALID_SYLLABLES for s in syls)
        # If no explicit pinyin, every char must exist in base lexicon so zime-core won't skip it
        return all(c in known_chars for c in cjk_chars)
    if kind == "PureEnglish":
        compact = "".join(c.lower() for c in word if not is_context_space(c))
        return 2 <= len(compact) <= 32
    if kind == "CodeCompound":
        return 2 <= len(word) <= 48
    if kind == "Mixed":
        cjk_chars = [c for c in word if is_cjk(c)]
        for c in word:
            if not (is_context_space(c) or is_cjk(c) or (c.isascii() and c.isalnum()) or c in OPT_MIXED_SYMBOLS):
                return False
        if py is not None:
            syls = py.split()
            return len(syls) == len(cjk_chars) and all(s in VALID_SYLLABLES for s in syls)
        return all(c in known_chars for c in cjk_chars)
    return False


def parse_wanxiang_zh(path: Path, known_chars: set[str], min_weight: int = 0) -> dict[str, tuple[str, int]]:
    """Return word -> (ascii_pinyin, max_weight) from a Wanxiang tone-marked dict."""
    entries: dict[str, tuple[str, int]] = {}
    for line in read_dict_lines(path):
        cols = [c.strip() for c in line.split("\t") if c.strip()]
        if len(cols) < 2:
            continue
        word = cols[0]
        if classify_entry(word) != "PureChinese":
            continue
        syls = strip_tones_pinyin(cols[1])
        if not syls:
            continue
        py = " ".join(syls)
        w_val = 100
        if len(cols) >= 3:
            pw = parse_weight(cols[2])
            if pw is not None:
                w_val = int(round(pw))
        if w_val < min_weight:
            continue
        if not is_valid_entry(word, py, known_chars):
            continue
        prev = entries.get(word)
        if prev is None or w_val > prev[1]:
            entries[word] = (py, w_val)
    return entries


def parse_thuocl(path: Path, known_chars: set[str], min_len: int = 2) -> list[tuple[str, None, int]]:
    entries: dict[str, int] = {}
    for line in read_dict_lines(path):
        parts = [p.strip() for p in re.split(r"\t+", line) if p.strip()]
        if not parts:
            continue
        word = parts[0].strip()
        if len(word) < min_len:
            continue
        w_val = 100
        if len(parts) >= 2:
            pw = parse_weight(parts[1])
            if pw is not None:
                w_val = int(round(pw))
        if not is_valid_entry(word, None, known_chars):
            continue
        if word not in entries or w_val > entries[word]:
            entries[word] = w_val
    rows = [(w, None, wt) for w, wt in entries.items()]
    rows.sort(key=lambda x: (-x[2], x[0]))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rime-dir", type=Path, required=True)
    ap.add_argument("--wanxiang-dir", type=Path, required=True)
    ap.add_argument("--thuocl-dir", type=Path, required=True)
    args = ap.parse_args()

    known_chars = load_known_cjk_chars()
    print(f"Loaded {len(known_chars)} known base CJK chars from rime_ice_zh.tsv")

    wx_dicts = args.wanxiang_dir / "dicts"
    rime_cn = args.rime_dir / "cn_dicts"
    rime_en = args.rime_dir / "en_dicts"

    # 1. Base English full lexicon from Wanxiang en.dict.yaml (pure English words with real freq)
    en_entries: dict[str, int] = {}
    en_src = wx_dicts / "en.dict.yaml"
    if en_src.exists():
        for line in read_dict_lines(en_src):
            cols = [c.strip() for c in line.split("\t") if c.strip()]
            if not cols:
                continue
            w = cols[0]
            # Keep clean pure ASCII alphabetic words (2..=32) for EngineConfig.en_dicts
            if not (2 <= len(w) <= 32 and w.isascii() and w.isalpha()):
                continue
            wl = w.lower()
            wt = 100
            if len(cols) >= 3:
                pw = parse_weight(cols[2])
                if pw is not None:
                    wt = max(1, int(round(pw)))
            elif len(cols) == 2:
                pw = parse_weight(cols[1])
                if pw is not None:
                    wt = max(1, int(round(pw)))
            if wl not in en_entries or wt > en_entries[wl]:
                en_entries[wl] = wt
    en_rows = sorted(en_entries.items(), key=lambda x: (-x[1], x[0]))
    out_en = ROOT / "dicts" / "base" / "en_wanxiang.tsv"
    with out_en.open("w", encoding="utf-8") as f:
        f.write("# word\tfreq\n")
        f.write("# 来源整理：万象拼音开源英文词频词库（清洗为纯 ASCII 英文词条，可直接配置在 EngineConfig.en_dicts 中）\n")
        for w, wt in en_rows:
            f.write(f"{w}\t{wt}\n")
    print(f"[base] en_wanxiang.tsv: {len(en_rows)} entries")

    # 2. Base extended Chinese dict from Rime-Ice ext.dict.yaml
    ext_src = rime_cn / "ext.dict.yaml"
    if ext_src.exists():
        ext_map: dict[tuple[str, str], int] = {}
        for line in read_dict_lines(ext_src):
            cols = [c.strip() for c in line.split("\t") if c.strip()]
            if len(cols) < 2:
                continue
            w = cols[0]
            syls = strip_tones_pinyin(cols[1])
            if not syls:
                continue
            py = " ".join(syls)
            wt = 100
            if len(cols) >= 3:
                pw = parse_weight(cols[2])
                if pw is not None:
                    wt = int(round(pw))
            if not is_valid_entry(w, py, known_chars):
                continue
            k = (w, py)
            if k not in ext_map or wt > ext_map[k]:
                ext_map[k] = wt
        ext_rows = [(w, py, wt) for (w, py), wt in sorted(ext_map.items(), key=lambda x: (-x[1], x[0][0]))]
        n = write_dict_yaml(
            ROOT / "dicts" / "base" / "zh_ext_rime_ice.dict.yaml",
            "zime_base_zh_ext_rime_ice",
            "ZIME 基础扩展大词库（来源整理：雾凇拼音 ext.dict.yaml，含标准无调拼音与词频）",
            ext_rows,
        )
        print(f"[base] zh_ext_rime_ice.dict.yaml: {n} entries")

    # 3. Base Tencent high-freq Chinese lexicon (from Rime-Ice tencent.dict.yaml, valid CJK only)
    tx_src = rime_cn / "tencent.dict.yaml"
    if tx_src.exists():
        tx_map: dict[str, int] = {}
        for line in read_dict_lines(tx_src):
            cols = [c.strip() for c in line.split("\t") if c.strip()]
            if not cols:
                continue
            w = cols[0]
            wt = 100
            if len(cols) >= 2:
                pw = parse_weight(cols[1])
                if pw is not None:
                    wt = int(round(pw))
            if classify_entry(w) != "PureChinese":
                continue
            if not is_valid_entry(w, None, known_chars):
                continue
            if w not in tx_map or wt > tx_map[w]:
                tx_map[w] = wt
        tx_rows = [(w, None, wt) for w, wt in sorted(tx_map.items(), key=lambda x: (-x[1], x[0]))]
        n = write_dict_yaml(
            ROOT / "dicts" / "base" / "zh_tencent_rime_ice.dict.yaml",
            "zime_base_zh_tencent",
            "ZIME 大规模互联网词频补充词库（来源整理：雾凇拼音 tencent.dict.yaml，已清洗不支持字符）",
            tx_rows,
        )
        print(f"[base] zh_tencent_rime_ice.dict.yaml: {n} entries")

    # 4. Polyphone & variant reading fixes (Wanxiang duoyin + cuoyin + Rime-Ice others)
    poly_map: dict[str, tuple[str, int]] = {}
    for fname, boost_base in [("duoyin.dict.yaml", 100), ("cuoyin.dict.yaml", 100)]:
        src = wx_dicts / fname
        if src.exists():
            for w, (py, wt) in parse_wanxiang_zh(src, known_chars).items():
                wt = max(wt, boost_base)
                if w not in poly_map or wt > poly_map[w][1]:
                    poly_map[w] = (py, wt)
    others_src = rime_cn / "others.dict.yaml"
    if others_src.exists():
        for line in read_dict_lines(others_src):
            cols = [c.strip() for c in line.split("\t") if c.strip()]
            if len(cols) < 2:
                continue
            w = cols[0]
            syls = strip_tones_pinyin(cols[1])
            if not syls:
                continue
            py = " ".join(syls)
            if not is_valid_entry(w, py, known_chars):
                continue
            if w not in poly_map:
                poly_map[w] = (py, 100)
    poly_rows = [(w, py, wt) for w, (py, wt) in sorted(poly_map.items(), key=lambda x: (-x[1][1], x[0]))]
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "polyphone_fixes.dict.yaml",
        "zime_polyphone_fixes",
        "ZIME 多音字消歧与常见异读短语词典包（来源整理：万象拼音 duoyin/cuoyin 与雾凇拼音 others）",
        poly_rows,
    )
    print(f"[domains] polyphone_fixes.dict.yaml: {n} entries")

    # 5. Mixed Chinese-English & code/brand terms (Wanxiang mixed + Rime-Ice cn_en + en_ext)
    mixed_map: dict[str, int] = {}
    for src_p, def_w in [
        (wx_dicts / "mixed.dict.yaml", 2000),
        (rime_en / "cn_en.txt", 3000),
        (rime_en / "en_ext.dict.yaml", 1500),
    ]:
        if not src_p.exists():
            continue
        for line in read_dict_lines(src_p):
            cols = [c.strip() for c in line.split("\t") if c.strip()]
            if not cols:
                continue
            w = cols[0]
            kind = classify_entry(w)
            if kind not in ("Mixed", "CodeCompound", "PureEnglish"):
                continue
            # Skip single-letter or pure-digit noise
            if not is_valid_entry(w, None, known_chars):
                continue
            wt = def_w
            if len(cols) >= 3:
                pw = parse_weight(cols[2])
                if pw is not None:
                    wt = max(1, int(round(pw)))
            elif len(cols) == 2:
                pw = parse_weight(cols[1])
                if pw is not None:
                    wt = max(1, int(round(pw)))
            if w not in mixed_map or wt > mixed_map[w]:
                mixed_map[w] = wt
    mixed_rows = [(w, None, wt) for w, wt in sorted(mixed_map.items(), key=lambda x: (-x[1], x[0]))]
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "zh_en_mixed.dict.yaml",
        "zime_zh_en_mixed",
        "ZIME 中英数混排与常见品牌/代码术语词典包（来源整理：万象拼音 mixed 与雾凇拼音 cn_en/en_ext）",
        mixed_rows,
    )
    print(f"[domains] zh_en_mixed.dict.yaml: {n} entries")

    # 6. Domain packs from Wanxiang + THUOCL
    # 6a. Places (diming): Wanxiang diming (with exact pinyin!) + THUOCL diming supplement
    diming_wx = parse_wanxiang_zh(wx_dicts / "diming.dict.yaml", known_chars)
    diming_rows: list[tuple[str, str | None, int | None]] = [
        (w, py, wt) for w, (py, wt) in diming_wx.items()
    ]
    seen_dm = set(diming_wx.keys())
    th_dm = args.thuocl_dir / "THUOCL_diming.txt"
    if th_dm.exists():
        for w, _, wt in parse_thuocl(th_dm, known_chars):
            if w not in seen_dm:
                seen_dm.add(w)
                diming_rows.append((w, None, wt))
    diming_rows.sort(key=lambda x: (-(x[2] or 0), x[0]))
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "places_diming.dict.yaml",
        "zime_places_diming",
        "ZIME 中国与世界地名词典包（来源整理：万象拼音 diming 与 THUOCL 地名词库）",
        diming_rows,
    )
    print(f"[domains] places_diming.dict.yaml: {n} entries")

    # 6b. Historical & contemporary figures (mingren): Wanxiang mingren + THUOCL lishimingren
    mr_wx = parse_wanxiang_zh(wx_dicts / "mingren.dict.yaml", known_chars)
    mr_rows: list[tuple[str, str | None, int | None]] = [(w, py, wt) for w, (py, wt) in mr_wx.items()]
    seen_mr = set(mr_wx.keys())
    th_mr = args.thuocl_dir / "THUOCL_lishimingren.txt"
    if th_mr.exists():
        for w, _, wt in parse_thuocl(th_mr, known_chars):
            if w not in seen_mr:
                seen_mr.add(w)
                mr_rows.append((w, None, wt))
    mr_rows.sort(key=lambda x: (-(x[2] or 0), x[0]))
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "people_celebrities.dict.yaml",
        "zime_people_celebrities",
        "ZIME 古今中外历史与当代名人词典包（来源整理：万象拼音 mingren 与 THUOCL 历史名人词库）",
        mr_rows,
    )
    print(f"[domains] people_celebrities.dict.yaml: {n} entries")

    # 6c. Entertainment artists (yiren)
    yr_wx = parse_wanxiang_zh(wx_dicts / "yiren.dict.yaml", known_chars)
    yr_rows = [(w, py, wt) for w, (py, wt) in sorted(yr_wx.items(), key=lambda x: (-x[1][1], x[0]))]
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "entertainment_artists.dict.yaml",
        "zime_entertainment_artists",
        "ZIME 影视文娱与演艺明星词典包（来源整理：万象拼音 yiren）",
        yr_rows,
    )
    print(f"[domains] entertainment_artists.dict.yaml: {n} entries")

    # 6d. Idioms (THUOCL_chengyu)
    cy_rows = parse_thuocl(args.thuocl_dir / "THUOCL_chengyu.txt", known_chars, min_len=3)
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "idioms_chengyu.dict.yaml",
        "zime_idioms_chengyu",
        "ZIME 汉语成语俗语词典包（来源整理：THUOCL 成语词库）",
        cy_rows,
    )
    print(f"[domains] idioms_chengyu.dict.yaml: {n} entries")

    # 6e. Food & cuisine (THUOCL_food + modern everyday food/snack/drink supplement)
    food_rows = parse_thuocl(args.thuocl_dir / "THUOCL_food.txt", known_chars, min_len=2)
    seen_food = {r[0] for r in food_rows}
    food_extras: list[tuple[str, str | None, int | None]] = [
        # 国民粉面 / 快餐 / 早餐 / 地方小吃
        ("兰州拉面", "lan zhou la mian", None),
        ("沙县小吃", "sha xian xiao chi", None),
        ("黄焖鸡米饭", "huang men ji mi fan", None),
        ("黄焖鸡", "huang men ji", None),
        ("隆江猪脚饭", "long jiang zhu jiao fan", None),
        ("柳州螺蛳粉", "liu zhou luo si fen", None),
        ("重庆小面", "chong qing xiao mian", None),
        ("山西刀削面", "shan xi dao xiao mian", None),
        ("油泼面", "you po mian", None),
        ("陕西油泼面", "shan xi you po mian", None),
        ("葱油拌面", "cong you ban mian", None),
        ("安徽板面", "an hui ban mian", None),
        ("河南烩面", "he nan hui mian", None),
        ("胡辣汤", "hu la tang", None),
        ("潼关肉夹馍", "tong guan rou jia mo", None),
        ("擀面皮", "gan mian pi", None),
        ("牛筋面", "niu jin mian", None),
        ("手抓饼", "shou zhua bing", None),
        ("酱香饼", "jiang xiang bing", None),
        ("杂粮煎饼", "za liang jian bing", None),
        ("梅干菜扣肉饼", "mei gan cai kou rou bing", None),
        ("流沙包", "liu sha bao", None),
        ("奶黄包", "nai huang bao", None),
        ("保定驴肉火烧", "bao ding lv rou huo shao", None),
        ("广东肠粉", "guang dong chang fen", None),
        ("冷锅串串", "leng guo chuan chuan", None),
        ("麻辣拌", "ma la ban", None),
        ("生滚粥", "sheng gun zhou", None),
        ("潮汕砂锅粥", "chao shan sha guo zhou", None),
        ("咸豆腐脑", "xian dou fu nao", None),
        ("甜豆腐脑", "tian dou fu nao", None),
        ("糖油粑粑", "tang you ba ba", None),
        ("长沙臭豆腐", "chang sha chou dou fu", None),
        ("东北烤冷面", "dong bei kao leng mian", None),
        ("新疆大盘鸡", "xin jiang da pan ji", None),
        ("新疆炒米粉", "xin jiang chao mi fen", None),
        ("红柳烤肉", "hong liu kao rou", None),
        ("鸭血粉丝汤", "ya xue fen si tang", None),
        ("杭州片儿川", "hang zhou pian er chuan", None),
        ("蟹黄面", "xie huang mian", None),
        ("秃黄油拌饭", "tu huang you ban fan", None),
        ("南昌拌粉", "nan chang ban fen", None),
        ("江西小炒", "jiang xi xiao chao", None),
        ("瓦香鸡", "wa xiang ji", None),
        ("牛肉拉面", "niu rou la mian", None),
        ("番茄牛腩面", "fan qie niu nan mian", None),
        ("红烧排骨面", "hong shao pai gu mian", None),
        ("四果汤", "si guo tang", None),
        ("潮汕牛肉丸", "chao shan niu rou wan", None),
        ("潮汕牛肉火锅", "chao shan niu rou huo guo", None),
        ("手锤牛肉丸", "shou chui niu rou wan", None),
        ("潮汕卤水", "chao shan lu shui", None),
        # 家常菜 / 地方名菜 / 火锅烧烤
        ("辣椒炒肉", "la jiao chao rou", None),
        ("擂椒皮蛋", "lei jiao pi dan", None),
        ("蒜蓉小龙虾", "suan rong xiao long xia", None),
        ("十三香小龙虾", "shi san xiang xiao long xia", None),
        ("辣炒蛤蜊", "la chao ga li", None),
        ("东北锅包肉", "dong bei guo bao rou", None),
        ("铁锅炖大鹅", "tie guo dun da e", None),
        ("西红柿炒鸡蛋", "xi hong shi chao ji dan", None),
        ("番茄炒蛋", "fan qie chao dan", None),
        ("干锅牛蛙", "gan guo niu wa", None),
        ("牛蛙火锅", "niu wa huo guo", None),
        ("美蛙鱼头", "mei wa yu tou", None),
        ("炭火蛙锅", "tan huo wa guo", None),
        ("巫山烤鱼", "wu shan kao yu", None),
        ("金汤肥牛", "jin tang fei niu", None),
        ("酸汤肥牛", "suan tang fei niu", None),
        ("凯里酸汤鱼", "kai li suan tang yu", None),
        ("野生菌火锅", "ye sheng jun huo guo", None),
        ("椰子鸡", "ye zi ji", None),
        ("胡椒猪肚鸡", "hu jiao zhu du ji", None),
        ("顺德鱼生", "shun de yu sheng", None),
        ("桑拿鸡", "sang na ji", None),
        ("广式早茶", "guang shi zao cha", None),
        ("深井烧鹅", "shen jing shao e", None),
        ("脆皮烧肉", "cui pi shao rou", None),
        ("虎皮凤爪", "hu pi feng zhua", None),
        ("上汤娃娃菜", "shang tang wa wa cai", None),
        ("铜锅涮肉", "tong guo shuan rou", None),
        ("九宫格火锅", "jiu gong ge huo guo", None),
        ("千层肚", "qian ceng du", None),
        ("响铃卷", "xiang ling juan", None),
        ("肥牛卷", "fei niu juan", None),
        ("冷吃兔", "leng chi tu", None),
        ("红糖冰粉", "hong tang bing fen", None),
        ("红糖糍粑", "hong tang ci ba", None),
        ("烤猪蹄", "kao zhu ti", None),
        ("烤榴莲", "kao liu lian", None),
        ("淀粉肠", "dian fen chang", None),
        ("火山石烤肠", "huo shan shi kao chang", None),
        ("现炸小酥肉", "xian zha xiao su rou", None),
        ("锅巴土豆", "guo ba tu dou", None),
        ("狼牙土豆", "lang ya tu dou", None),
        ("鸡蛋汉堡", "ji dan han bao", None),
        # 日韩 / 东南亚 / 西餐 / 烘焙
        ("豚骨拉面", "tun gu la mian", None),
        ("味噌拉面", "wei ceng la mian", None),
        ("寿喜烧", "shou xi shao", None),
        ("章鱼小丸子", "zhang yu xiao wan zi", None),
        ("韩式烤肉", "han shi kao rou", None),
        ("部队火锅", "bu dui huo guo", None),
        ("辣炒年糕", "la chao nian gao", None),
        ("韩式炸鸡", "han shi zha ji", None),
        ("雪花炸鸡", "xue hua zha ji", None),
        ("冬阴功汤", "dong yin gong tang", None),
        ("芒果糯米饭", "mang guo nuo mi fan", None),
        ("泰式奶茶", "tai shi nai cha", None),
        ("越南河粉", "yue nan he fen", None),
        ("海南鸡饭", "hai nan ji fan", None),
        ("西冷牛排", "xi leng niu pai", None),
        ("菲力牛排", "fei li niu pai", None),
        ("战斧牛排", "zhan fu niu pai", None),
        ("奶油蘑菇汤", "nai you mo gu tang", None),
        ("碱水包", "jian shui bao", None),
        ("恰巴塔", "qia ba ta", None),
        ("减脂餐", "jian zhi can", None),
        ("舒芙蕾", "shu fu lei", None),
        # 奶茶 / 咖啡 / 甜品 / 港式茶餐厅 / 零食饮品
        ("杨枝甘露", "yang zhi gan lu", None),
        ("芋泥波波", "yu ni bo bo", None),
        ("鸭屎香柠檬茶", "ya shi xiang ning meng cha", None),
        ("生椰拿铁", "sheng ye na tie", None),
        ("冰美式", "bing mei shi", None),
        ("美式咖啡", "mei shi ka fei", None),
        ("手冲咖啡", "shou chong ka fei", None),
        ("馥芮白", "fu rui bai", None),
        ("桂花拿铁", "gui hua na tie", None),
        ("抹茶拿铁", "mo cha na tie", None),
        ("厚乳拿铁", "hou ru na tie", None),
        ("双皮奶", "shuang pi nai", None),
        ("姜撞奶", "jiang zhuang nai", None),
        ("烧仙草", "shao xian cao", None),
        ("雪媚娘", "xue mei niang", None),
        ("毛巾卷", "mao jin juan", None),
        ("巴斯克蛋糕", "ba si ke dan gao", None),
        ("榴莲千层", "liu lian qian ceng", None),
        ("抹茶千层", "mo cha qian ceng", None),
        ("炒酸奶", "chao suan nai", None),
        ("冰火菠萝油", "bing huo bo luo you", None),
        ("港式奶茶", "gang shi nai cha", None),
        ("丝袜奶茶", "si wa nai cha", None),
        ("冻柠茶", "dong ning cha", None),
        ("鸳鸯奶茶", "yuan yang nai cha", None),
        ("咖喱鱼蛋", "ga li yu dan", None),
        ("榴莲班戟", "liu lian ban ji", None),
        ("流心奶黄月饼", "liu xin nai huang yue bing", None),
        ("魔芋爽", "mo yu shuang", None),
        ("自热火锅", "zi re huo guo", None),
        ("自热米饭", "zi re mi fan", None),
        ("柠檬凤爪", "ning meng feng zhua", None),
        ("无骨鸡爪", "wu gu ji zhua", None),
        ("虎皮鸡爪", "hu pi ji zhua", None),
        ("泡椒凤爪", "pao jiao feng zhua", None),
        ("精酿啤酒", "jing niang pi jiu", None),
        ("大窑汽水", "da yao qi shui", None),
    ]
    for w, py, wt in food_extras:
        if w not in seen_food:
            food_rows.append((w, py, wt))
            seen_food.add(w)
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "food_cuisine.dict.yaml",
        "zime_food_cuisine",
        "ZIME 饮食美食与食材菜品词典包（来源整理：THUOCL 饮食词库 + 常见现代美食小吃补充）",
        food_rows,
    )
    print(f"[domains] food_cuisine.dict.yaml: {n} entries")

    # 6f. Car & EV automotive (THUOCL_car + modern EV/smart-driving supplement)
    car_rows = parse_thuocl(args.thuocl_dir / "THUOCL_car.txt", known_chars, min_len=2)
    seen_car = {r[0] for r in car_rows}
    ev_extras: list[tuple[str, str | None, int]] = [
        ("新能源汽车", "xin neng yuan qi che", 900000),
        ("纯电动汽车", "chun dian dong qi che", 600000),
        ("插电混动", "cha dian hun dong", 550000),
        ("增程式电动车", "zeng cheng shi dian dong che", 500000),
        ("智能驾驶", "zhi neng jia shi", 750000),
        ("高阶智驾", "gao jie zhi jia", 500000),
        ("城市领航", "cheng shi ling hang", 420000),
        ("自动泊车", "zi dong bo che", 520000),
        ("代客泊车", "dai ke bo che", 420000),
        ("哨兵模式", "shao bing mo shi", 450000),
        ("抬头显示", "tai tou xian shi", 480000),
        ("空气悬架", "kong qi xuan jia", 460000),
        ("线控底盘", "xian kong di pan", 380000),
        ("一体压铸", "yi ti ya zhu", 420000),
        ("超充桩", "chao chong zhuang", 450000),
        ("换电站", "huan dian zhan", 480000),
        ("续航焦虑", "xu hang jiao lv", 450000),
        ("磷酸铁锂电池", "lin suan tie li dian chi", 460000),
        ("麒麟电池", "qi lin dian chi", 420000),
        ("刀片电池", "dao pian dian chi", 500000),
        ("蔚小理", "wei xiao li", 460000),
        ("问界", "wen jie", 520000),
        ("智界", "zhi jie", 420000),
        ("享界", "xiang jie", 400000),
        ("极氪", "ji ke", 520000),
        ("岚图", "lan tu", 420000),
        ("阿维塔", "a wei ta", 450000),
        ("深蓝汽车", "shen lan qi che", 420000),
        ("零跑汽车", "ling pao qi che", 440000),
        ("理想汽车", "li xiang qi che", 600000),
        ("小鹏汽车", "xiao peng qi che", 580000),
        ("蔚来汽车", "wei lai qi che", 580000),
        ("小米汽车", "xiao mi qi che", 620000),
        ("小米SU7", "xiao mi", 650000),
        ("问界M9", "wen jie", 600000),
        ("理想L9", "li xiang", 560000),
        ("极氪001", "ji ke", 540000),
        ("Model3", None, 600000),
        ("ModelY", None, 620000),
        ("NOA领航辅助", "ling hang fu zhu", 450000),
        ("HUD抬头显示", "tai tou xian shi", 460000),
        ("800V高压平台", "gao ya ping tai", 440000),
        ("OTA升级", "sheng ji", 520000),
        ("L2级辅助驾驶", "ji fu zhu jia shi", 440000),
    ]
    for w, py, wt in ev_extras:
        if w not in seen_car:
            seen_car.add(w)
            car_rows.append((w, py, wt))
    car_rows.sort(key=lambda x: (-(x[2] or 0), x[0]))
    n = write_dict_yaml(
        ROOT / "dicts" / "domains" / "car_auto.dict.yaml",
        "zime_car_auto",
        "ZIME 汽车与智能新能源出行词典包（来源整理：THUOCL 汽车词库 + 现代新能源智驾热词）",
        car_rows,
    )
    print(f"[domains] car_auto.dict.yaml: {n} entries")

    # 6g. Upgrade finance_economics.dict.yaml by merging existing curated modern terms + THUOCL_caijing
    fin_path = ROOT / "dicts" / "domains" / "finance_economics.dict.yaml"
    curated_fin: dict[str, tuple[str | None, int]] = {}
    if fin_path.exists():
        for line in read_dict_lines(fin_path):
            cols = [c.strip() for c in line.split("\t") if c.strip()]
            if not cols:
                continue
            w = cols[0]
            py = None
            wt = 80000
            if len(cols) == 2:
                pw = parse_weight(cols[1])
                if pw is not None:
                    wt = int(round(pw))
                else:
                    py = cols[1]
            elif len(cols) >= 3:
                py = cols[1]
                pw = parse_weight(cols[2])
                if pw is not None:
                    wt = int(round(pw))
            curated_fin[w] = (py, wt)
    fin_rows: list[tuple[str, str | None, int | None]] = [
        (w, py, wt) for w, (py, wt) in curated_fin.items()
    ]
    seen_fin = set(curated_fin.keys())
    th_cj = args.thuocl_dir / "THUOCL_caijing.txt"
    if th_cj.exists():
        for w, _, wt in parse_thuocl(th_cj, known_chars, min_len=2):
            if w not in seen_fin:
                seen_fin.add(w)
                fin_rows.append((w, None, wt))
    fin_rows.sort(key=lambda x: (-(x[2] or 0), x[0]))
    n = write_dict_yaml(
        fin_path,
        "zime_finance_economics",
        "ZIME 金融财经、宏观经济与证券财税词典包（来源整理：THUOCL 财经词库 + 现代证券量化/中英混排术语）",
        fin_rows,
    )
    print(f"[domains] finance_economics.dict.yaml (upgraded): {n} entries")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
