#!/usr/bin/env python3
"""Validate all zime-packs extension packs against zime-core rules and generate manifest.json."""

from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TEXT_HASH_SUFFIXES = {".json", ".yaml", ".yml", ".tsv", ".txt"}


def canonical_file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest (normalizing CRLF->LF for text files so Windows/Linux match)."""
    h = hashlib.sha256()
    if path.suffix.lower() in TEXT_HASH_SUFFIXES:
        data = path.read_bytes().replace(b"\r\n", b"\n")
        h.update(data)
    else:
        with path.open("rb") as f:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                h.update(chunk)
    return h.hexdigest()


def attach_file_hashes(manifest: dict) -> list[str]:
    """Attach canonical `sha256` and `size_bytes` for tracked local files.

    For `release_assets` (distributed via GitHub Releases and gitignored locally),
    an explicitly declared `sha256` is the authoritative release digest and is NEVER
    overwritten by a local file (which may be a stale build). Mismatches are returned
    as warnings so maintainers catch outdated local caches without corrupting manifest.json.
    """
    warnings: list[str] = []
    tracked_groups = [
        manifest["configs"],
        manifest["shuangpin"],
        manifest["mappings"]["numbers"],
        manifest["mappings"]["symbols"],
        manifest["mappings"]["emoji"],
        manifest["layouts"],
        manifest["dicts"]["base"],
        manifest["dicts"]["demos"],
        manifest["dicts"]["domains"],
        manifest["dicts"]["games"]["genres"],
        manifest["dicts"]["games"]["titles"],
        manifest["ngram"],
        manifest["vocab"],
        manifest["skins"],
    ]
    for arr in tracked_groups:
        for item in arr:
            rel = item.get("path")
            if not rel:
                continue
            p = ROOT / rel
            if p.is_file():
                item["size_bytes"] = p.stat().st_size
                item["sha256"] = canonical_file_sha256(p)

    for item in manifest["release_assets"]:
        rel = item.get("path")
        if not rel:
            continue
        p = ROOT / rel
        declared_sha = (item.get("sha256") or "").strip().lower()
        declared_size = item.get("size_bytes")
        if declared_sha:
            if p.is_file():
                local_size = p.stat().st_size
                local_sha = canonical_file_sha256(p)
                if local_sha != declared_sha or (
                    isinstance(declared_size, int) and declared_size > 0 and local_size != declared_size
                ):
                    warnings.append(
                        f"{rel}: local file ({local_size}B, sha256={local_sha[:12]}...) "
                        f"differs from declared release_assets ({declared_size}B, sha256={declared_sha[:12]}...); "
                        "keeping declared release digest in manifest.json"
                    )
            continue
        if p.is_file():
            item["size_bytes"] = p.stat().st_size
            item["sha256"] = canonical_file_sha256(p)
    return warnings

# Exact syllable list from zime-core/src/pinyin.rs
RAW_SYLLABLES = """
a ai an ang ao
ba bai ban bang bao bei ben beng bi bian biao bie bin bing bo bu
ca cai can cang cao ce cen ceng cha chai chan chang chao che chen cheng chi chong chou chu chua chuai chuan chuang chui chun chuo ci cong cou cu cuan cui cun cuo
da dai dan dang dao de dei den deng di dia dian diao die ding diu dong dou du duan dui dun duo
e ei en eng er
fa fan fang fei fen feng fo fou fu
ga gai gan gang gao ge gei gen geng gong gou gu gua guai guan guang gui gun guo
ha hai han hang hao he hei hen heng hong hou hu hua huai huan huang hui hun huo
ji jia jian jiang jiao jie jin jing jiong jiu ju juan jue jun
ka kai kan kang kao ke kei ken keng kong kou ku kua kuai kuan kuang kui kun kuo
la lai lan lang lao le lei leng li lia lian liang liao lie lin ling liu lo long lou lu luan lun luo lv lve
ma mai man mang mao me mei men meng mi mian miao mie min ming miu mo mou mu
na nai nan nang nao ne nei nen neng ni nian niang niao nie nin ning niu nong nou nu nuan nun nuo nv nve
o ou
pa pai pan pang pao pei pen peng pi pian piao pie pin ping po pou pu
qi qia qian qiang qiao qie qin qing qiong qiu qu quan que qun
ran rang rao re ren reng ri rong rou ru rua ruan rui run ruo
sa sai san sang sao se sen seng sha shai shan shang shao she shei shen sheng shi shou shu shua shuai shuan shuang shui shun shuo si song sou su suan sui sun suo
ta tai tan tang tao te tei teng ti tian tiao tie ting tong tou tu tuan tui tun tuo
wa wai wan wang wei wen weng wo wu
xi xia xian xiang xiao xie xin xing xiong xiu xu xuan xue xun
ya yan yang yao ye yi yin ying yo yong you yu yuan yue yun
za zai zan zang zao ze zei zen zeng zha zhai zhan zhang zhao zhe zhei zhen zheng zhi zhong zhou zhu zhua zhuai zhuan zhuang zhui zhun zhuo zi zong zou zu zuan zui zun zuo
"""

VALID_SYLLABLES = set(RAW_SYLLABLES.split())
CODE_CONNECTORS = set("/\\.-_:+@#")
OPT_MIXED_SYMBOLS = set(".-_/:+")


def normalize_syllable(s: str) -> str:
    s = s.strip().lower().replace("ü", "v")
    if s == "nue":
        return "nve"
    if s == "lue":
        return "lve"
    return s


def is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF)


def is_context_space(ch: str) -> bool:
    return ch in (" ", "\u00A0", "\u3000")


def is_code_connector(ch: str) -> bool:
    return ch in CODE_CONNECTORS


def classify_entry(word: str) -> str:
    trimmed = word.strip()
    if not trimmed:
        return "Unsupported"
    has_cjk = False
    has_alpha = False
    has_digit = False
    has_conn = False
    has_space = False
    has_other = False
    for ch in trimmed:
        if is_context_space(ch):
            has_space = True
        elif is_cjk(ch):
            has_cjk = True
        elif ch.isascii() and ch.isalpha():
            has_alpha = True
        elif ch.isascii() and ch.isdigit():
            has_digit = True
        elif is_code_connector(ch):
            has_conn = True
        else:
            has_other = True
    if has_other:
        return "Unsupported"
    if has_cjk and not has_alpha and not has_digit and not has_conn:
        return "PureChinese"
    if not has_cjk and has_alpha and not has_digit and not has_conn:
        return "PureEnglish"
    if not has_cjk and not has_space and has_alpha and (has_conn or has_digit):
        if all((c.isascii() and c.isalnum()) or is_code_connector(c) for c in trimmed):
            return "CodeCompound"
    if has_cjk or (has_alpha and (has_digit or has_conn)):
        return "Mixed"
    return "Unsupported"


def parse_weight(tok: str) -> float | None:
    t = tok.strip().rstrip("%")
    if not t:
        return None
    try:
        v = float(t)
        return v if math.isfinite(v) and v >= 0.0 else None
    except ValueError:
        return None


def validate_shuangpin(path: Path) -> tuple[dict, list[str]]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("name", "initials", "finals", "zero_initial"):
        if key not in data:
            errors.append(f"{path.name}: missing required key '{key}'")
            return {}, errors

    covered: set[str] = set()
    for seq, syl in data["zero_initial"].items():
        if len(seq) != 2:
            errors.append(f"{path.name}: zero_initial key '{seq}' must be 2 chars")
        ns = normalize_syllable(syl)
        if ns not in VALID_SYLLABLES:
            errors.append(f"{path.name}: zero_initial '{seq}' -> invalid syllable '{syl}'")
        else:
            covered.add(ns)

    for ik, init_str in data["initials"].items():
        if len(ik) != 1:
            errors.append(f"{path.name}: initial key '{ik}' must be 1 char")
        for fk, final_list in data["finals"].items():
            if len(fk) != 1:
                errors.append(f"{path.name}: final key '{fk}' must be 1 char")
            for fin in final_list:
                cand = normalize_syllable(f"{init_str}{fin}")
                if cand in VALID_SYLLABLES:
                    covered.add(cand)

    # Check coverage of all standard Mandarin syllables (excluding rare interjections like lo/yo/hm)
    ignored_rare = {"lo", "yo", "hm", "hng", "m", "n", "ng"}
    missing = sorted(VALID_SYLLABLES - covered - ignored_rare)
    # Note: some schemes like microsoft omit `ve` on `t` (putting `ve` on `v`), which covers nve/lve.
    # Let's check if any real syllable is missing.
    if missing:
        errors.append(f"{path.name}: missing syllables ({len(missing)}): {', '.join(missing[:15])}")

    meta = {
        "id": data["name"],
        "path": path.relative_to(ROOT).as_posix(),
        "covered_syllables": len(covered),
        "total_syllables": len(VALID_SYLLABLES),
    }
    return meta, errors


def validate_layout(path: Path) -> tuple[dict, list[str]]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("name", "unit_x", "unit_y", "keys"):
        if key not in data:
            errors.append(f"{path.name}: missing required key '{key}'")
            return {}, errors
    seen_keys: set[str] = set()
    for k in data["keys"]:
        for field in ("key", "x", "y", "width", "height"):
            if field not in k:
                errors.append(f"{path.name}: key entry missing '{field}'")
        ch = k.get("key", "")
        if len(ch) != 1:
            errors.append(f"{path.name}: key '{ch}' must be 1 char")
        if ch in seen_keys:
            errors.append(f"{path.name}: duplicate key '{ch}'")
        seen_keys.add(ch)
    meta = {
        "id": data["name"],
        "path": path.relative_to(ROOT).as_posix(),
        "key_count": len(data["keys"]),
    }
    return meta, errors


def validate_mapping(path: Path, map_field: str) -> tuple[dict, list[str]]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    if map_field not in data or not isinstance(data[map_field], dict):
        errors.append(f"{path.name}: missing or invalid '{map_field}'")
        return {}, errors
    if map_field == "number_map":
        for k, v in data[map_field].items():
            if len(k) != 1 or len(v) != 1 or not v.isdigit():
                errors.append(f"{path.name}: invalid number mapping '{k}' -> '{v}'")
    elif map_field == "symbol_map":
        for k, v in data[map_field].items():
            if not k or not isinstance(v, list) or not v:
                errors.append(f"{path.name}: invalid symbol mapping for key '{k}'")
    meta = {
        "id": data.get("name", path.stem),
        "path": path.relative_to(ROOT).as_posix(),
        "description": data.get("description", ""),
        "key_count": len(data[map_field]),
    }
    return meta, errors


def load_rime_word_readings() -> dict[str, set[str]]:
    readings: dict[str, set[str]] = {}
    rime_path = ROOT / "dicts" / "base" / "rime_ice_zh.tsv"
    if not rime_path.exists():
        return readings
    with rime_path.open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = s.split("\t")
            if len(parts) >= 2:
                readings.setdefault(parts[0], set()).add(parts[1].strip())
    return readings


def validate_dict_pack(
    path: Path,
    check_duplicates: bool = True,
    rime_readings: dict[str, set[str]] | None = None,
) -> tuple[dict, list[str]]:
    errors: list[str] = []
    text = path.read_text(encoding="utf-8").lstrip("\ufeff")
    lines = text.splitlines()

    start_idx = 0
    yaml_meta: dict[str, str] = {}
    first_non_empty = next(
        (i for i, l in enumerate(lines) if l.strip() and not l.strip().startswith("#")),
        None,
    )
    if first_non_empty is not None:
        first_line = lines[first_non_empty].strip()
        if first_line == "---" or first_line.startswith(("name:", "version:", "sort:")):
            for j in range(first_non_empty, len(lines)):
                s = lines[j].strip()
                if s == "...":
                    start_idx = j + 1
                    break
                if ":" in s and not s.startswith("#"):
                    k, v = s.split(":", 1)
                    yaml_meta[k.strip()] = v.strip().strip('"').strip("'")

    counts = {"PureChinese": 0, "PureEnglish": 0, "CodeCompound": 0, "Mixed": 0, "Unsupported": 0}
    seen_words: set[str] = set()
    total = 0

    for lineno, raw_line in enumerate(lines[start_idx:], start=start_idx + 1):
        trimmed = raw_line.strip()
        if not trimmed or trimmed.startswith("#"):
            continue
        cols = [c.strip() for c in trimmed.split("\t") if c.strip()]
        if not cols:
            continue
        total += 1
        word = cols[0]
        pinyin: str | None = None
        if len(cols) == 2:
            if parse_weight(cols[1]) is None:
                pinyin = cols[1]
        elif len(cols) >= 3:
            if parse_weight(cols[2]) is not None:
                pinyin = cols[1]
            elif parse_weight(cols[1]) is not None:
                pinyin = cols[2]
            else:
                pinyin = cols[1]

        if check_duplicates:
            if word in seen_words:
                errors.append(f"{path.name}:{lineno}: duplicate entry '{word}'")
            seen_words.add(word)

        kind = classify_entry(word)
        counts[kind] += 1
        if kind == "Unsupported":
            errors.append(f"{path.name}:{lineno}: unsupported entry '{word}'")
            continue

        if kind == "PureChinese":
            cjk_len = sum(1 for c in word if not is_context_space(c))
            if not (1 <= cjk_len <= 12):
                errors.append(f"{path.name}:{lineno}: PureChinese length {cjk_len} out of 1..=12 for '{word}'")
            if pinyin is not None:
                syls = [normalize_syllable(t) for t in pinyin.replace("'", " ").replace("-", " ").split() if t]
                if len(syls) != cjk_len:
                    errors.append(
                        f"{path.name}:{lineno}: pinyin syllable count {len(syls)} != {cjk_len} for '{word}' ({pinyin})"
                    )
                for s in syls:
                    if s not in VALID_SYLLABLES:
                        errors.append(f"{path.name}:{lineno}: invalid syllable '{s}' for '{word}'")
                if rime_readings and word in rime_readings:
                    norm_py = " ".join(syls)
                    if norm_py not in rime_readings[word]:
                        errors.append(
                            f"{path.name}:{lineno}: pinyin '{norm_py}' for '{word}' mismatches rime_ice {sorted(rime_readings[word])}"
                        )
        elif kind == "PureEnglish":
            compact = "".join(c.lower() for c in word if not is_context_space(c))
            if not (2 <= len(compact) <= 32):
                errors.append(f"{path.name}:{lineno}: PureEnglish len {len(compact)} out of 2..=32 for '{word}'")
        elif kind == "CodeCompound":
            if not (2 <= len(word) <= 48):
                errors.append(f"{path.name}:{lineno}: CodeCompound len {len(word)} out of 2..=48 for '{word}'")
        elif kind == "Mixed":
            cjk_len = sum(1 for c in word if is_cjk(c))
            bad_sym = [
                c
                for c in word
                if not is_context_space(c)
                and not is_cjk(c)
                and not (c.isascii() and c.isalnum())
                and c not in OPT_MIXED_SYMBOLS
            ]
            if bad_sym:
                errors.append(f"{path.name}:{lineno}: unsupported symbol {bad_sym} in Mixed phrase '{word}'")
            if pinyin is not None:
                syls = [normalize_syllable(t) for t in pinyin.replace("'", " ").replace("-", " ").split() if t]
                if len(syls) != cjk_len:
                    errors.append(
                        f"{path.name}:{lineno}: Mixed pinyin count {len(syls)} != CJK count {cjk_len} for '{word}' ({pinyin})"
                    )
                for s in syls:
                    if s not in VALID_SYLLABLES:
                        errors.append(f"{path.name}:{lineno}: invalid syllable '{s}' in Mixed '{word}'")

    meta = {
        "id": yaml_meta.get("name", path.stem.replace(".dict", "")),
        "path": path.relative_to(ROOT).as_posix(),
        "version": yaml_meta.get("version", ""),
        "entries": total,
        "breakdown": {k: v for k, v in counts.items() if v > 0},
        "size_bytes": path.stat().st_size,
    }
    return meta, errors


def extract_pack_words_and_extends(path: Path) -> tuple[set[str], list[str]]:
    """Extract all surface words and declared `# extends:` parent paths from a game pack."""
    text = path.read_text(encoding="utf-8").lstrip("\ufeff")
    lines = text.splitlines()
    extends: list[str] = []
    start_idx = 0
    for i, l in enumerate(lines[:60]):
        s = l.strip()
        if s.lower().startswith("# extends:"):
            raw = s.split(":", 1)[1]
            extends = [x.strip() for x in raw.split(",") if x.strip()]
        if s == "...":
            start_idx = i + 1
            break
    words: set[str] = set()
    for l in lines[start_idx:]:
        t = l.strip()
        if not t or t.startswith("#"):
            continue
        w = t.split("\t", 1)[0].strip()
        if w:
            words.add(w)
    return words, extends


def main() -> int:
    all_errors: list[str] = []
    manifest: dict = {
        "repository": "zime-packs",
        "version": "27.51",
        "configs": [],
        "shuangpin": [],
        "mappings": {"numbers": [], "symbols": [], "emoji": []},
        "layouts": [],
        "dicts": {"base": [], "demos": [], "domains": [], "games": {"genres": [], "titles": []}},
        "ngram": [],
        "vocab": [],
        "skins": [],
        "release_assets": [
            {
                "id": "zh_trigram",
                "path": "ngram/zh_trigram.bin",
                "format": "ZIME3G03",
                "distribution": "release",
                "title": "中文词级语言模型（推荐）",
                "description": "约 56.9 MB 中文词级三元语言模型，大幅提升整句语义理解与上下文消歧准确度。",
                "size_bytes": 56952844,
                "sha256": "46dbdfc5fdf48347d70f45557de3a782080710d6546b6ea29a64a5b1c27169cd",
            },
            {
                "id": "zh_char_trigram",
                "path": "ngram/zh_char_trigram.bin",
                "format": "ZIME3G03",
                "distribution": "release",
                "title": "中文字级语言模型（推荐）",
                "description": "约 47.7 MB 中文字级三元语言模型，显著优化多音字、词切分边界与生僻字排序。",
                "size_bytes": 47732022,
                "sha256": "34790ba922ffc3b586884e44060f44529434af9155d49e881c7f5f48f2f467ed",
            },
            {
                "id": "zime_nlm_14m_int8",
                "path": "models/zime_nlm_14m_int8.znlm",
                "format": "ZIMENLM1",
                "distribution": "release",
                "title": "端侧 14M v4.3 INT8 神经语言模型（推荐 · 极速）",
                "description": "约 13.0 MB 纯 Rust Hybrid DeltaNet+Attention 模型（5B 预训练 + 400M Stage-2 后训练，INT8 量化），极速低延迟生成 Tab ✦ 语境智能建议。",
                "size_bytes": 13675896,
                "sha256": "c2bec985dd263c8ce6ff9e1057083a5f4352fca7915fb2eea93a48c288e1f024",
            },
            {
                "id": "zime_nlm_14m_q4",
                "path": "models/zime_nlm_14m_q4.znlm",
                "format": "ZIMENLM1",
                "distribution": "release",
                "title": "端侧 14M v4.3 Q4_0 神经语言模型（超轻量）",
                "description": "约 8.3 MB 14M v4.3 Q4_0 分组 4-bit 量化模型，体积最小、适合低内存与移动端。",
                "size_bytes": 8699913,
                "sha256": "5cede51eff6b1512c940d0e852acbad878997419ab7b4a752f902151ad545d9b",
            },
            {
                "id": "zime_nlm_28m_int8",
                "path": "models/zime_nlm_28m_int8.znlm",
                "format": "ZIMENLM1",
                "distribution": "release",
                "title": "端侧 28M v4.2 INT8 神经语言模型（全精度增强）",
                "description": "约 27.1 MB 28M v4.2 INT8 全精度神经词图模型（5B 零重复预训练），上下文消歧能力最强，适合桌面端。",
                "size_bytes": 28403313,
                "sha256": "3ea26ed024afe370a9205e3b3a8ee6f89bb8611e60b6cb8981ef2da9d8e70a93",
            },
            {
                "id": "zime_nlm_28m_q4",
                "path": "models/zime_nlm_28m_q4.znlm",
                "format": "ZIMENLM1",
                "distribution": "release",
                "title": "端侧 28M v4.2 Q4_0 神经语言模型（常驻L3）",
                "description": "约 16.3 MB 28M v4.2 Q4_0 分组 4-bit 量化模型，常驻 24MB L3 缓存，兼具 28M 强消歧与轻量化体积。",
                "size_bytes": 17074909,
                "sha256": "7e04e66174cb929daf9d885579841ca6a8f765cfa1c8ff992bb1f36ef0249be2",
            },
        ],
    }

    # 1. Configs
    for p in sorted((ROOT / "configs").glob("*.json")):
        try:
            json.loads(p.read_text(encoding="utf-8"))
            manifest["configs"].append(
                {"id": p.stem, "path": p.relative_to(ROOT).as_posix(), "size_bytes": p.stat().st_size}
            )
        except Exception as exc:
            all_errors.append(f"{p.name}: invalid JSON ({exc})")

    # 2. Shuangpin schemes
    for p in sorted((ROOT / "shuangpin").glob("*.json")):
        meta, errs = validate_shuangpin(p)
        all_errors.extend(errs)
        if meta:
            manifest["shuangpin"].append(meta)

    # 3. Mappings
    for p in sorted((ROOT / "mappings" / "numbers").glob("*.json")):
        meta, errs = validate_mapping(p, "number_map")
        all_errors.extend(errs)
        if meta:
            manifest["mappings"]["numbers"].append(meta)
    for p in sorted((ROOT / "mappings" / "symbols").glob("*.json")):
        meta, errs = validate_mapping(p, "symbol_map")
        all_errors.extend(errs)
        if meta:
            manifest["mappings"]["symbols"].append(meta)
    emoji_dir = ROOT / "mappings" / "emoji"
    if emoji_dir.exists():
        for p in sorted(emoji_dir.glob("*.txt")):
            entry_cnt = 0
            with p.open("r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if s and not s.startswith("#") and "\t" in s:
                        entry_cnt += 1
            manifest["mappings"]["emoji"].append(
                {
                    "id": p.stem,
                    "path": p.relative_to(ROOT).as_posix(),
                    "entries": entry_cnt,
                    "size_bytes": p.stat().st_size,
                }
            )

    # 4. Layouts
    for p in sorted((ROOT / "layouts").glob("*.json")):
        meta, errs = validate_layout(p)
        all_errors.extend(errs)
        if meta:
            manifest["layouts"].append(meta)

    # 5. Base dicts (record metadata & basic check)
    for p in sorted((ROOT / "dicts" / "base").iterdir()):
        if not p.is_file():
            continue
        line_count = 0
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s and not s.startswith("#"):
                    line_count += 1
        manifest["dicts"]["base"].append(
            {
                "id": p.stem,
                "path": p.relative_to(ROOT).as_posix(),
                "entries": line_count,
                "size_bytes": p.stat().st_size,
            }
        )

    # 6. Demo, domain & game dict packs (full strict zime-core dict_pack + rime_ice reading validation)
    rime_readings = load_rime_word_readings()
    # Packs whose purpose includes alternate/dialect/special readings from Wanxiang/Rime-Ice
    skip_rime_cross_check = {
        "polyphone_fixes.dict.yaml",
        "places_diming.dict.yaml",
        "people_celebrities.dict.yaml",
        "entertainment_artists.dict.yaml",
    }
    for bucket in ("demos", "domains"):
        bucket_dir = ROOT / "dicts" / bucket
        if not bucket_dir.exists():
            continue
        for p in sorted(bucket_dir.iterdir()):
            if not p.is_file():
                continue
            use_rime = None if p.name in skip_rime_cross_check else rime_readings
            meta, errs = validate_dict_pack(p, check_duplicates=True, rime_readings=use_rime)
            all_errors.extend(errs)
            manifest["dicts"][bucket].append(meta)

    # 6b. Decoupled game packs (genres/ & titles/) with strict zero-overlap verification vs declared parents
    games_word_sets: dict[str, set[str]] = {}
    games_extends: dict[str, list[str]] = {}
    for sub in ("genres", "titles"):
        sub_dir = ROOT / "dicts" / "games" / sub
        if not sub_dir.exists():
            continue
        for p in sorted(sub_dir.iterdir()):
            if not p.is_file():
                continue
            meta, errs = validate_dict_pack(p, check_duplicates=True, rime_readings=rime_readings)
            all_errors.extend(errs)
            words, extends = extract_pack_words_and_extends(p)
            rel_key = f"{sub}/{p.stem.replace('.dict', '')}"
            games_word_sets[rel_key] = words
            games_extends[rel_key] = extends
            if extends:
                meta["extends"] = extends
            manifest["dicts"]["games"][sub].append(meta)

    for rel_key, parents in games_extends.items():
        my_words = games_word_sets[rel_key]
        for parent in parents:
            if parent not in games_word_sets:
                all_errors.append(f"dicts/games/{rel_key}: declared parent '{parent}' not found")
                continue
            overlap = sorted(my_words & games_word_sets[parent])
            if overlap:
                all_errors.append(
                    f"dicts/games/{rel_key}: {len(overlap)} overlapping entries with parent '{parent}': {', '.join(overlap[:10])}"
                )

    # 7. N-gram tracked corpora + local binary LM integrity check (release binaries stay gitignored)
    local_bins_checked: list[str] = []
    for p in sorted((ROOT / "ngram").iterdir()):
        if not p.is_file():
            continue
        if p.suffix == ".bin":
            magic = p.open("rb").read(8).decode("ascii", errors="replace")
            if not magic.startswith("ZIME3G"):
                all_errors.append(f"{p.name}: unexpected binary LM magic '{magic}'")
            else:
                local_bins_checked.append(f"{p.name} ({magic}, {p.stat().st_size / (1024 * 1024):.2f} MB)")
            continue
        manifest["ngram"].append(
            {
                "id": p.stem,
                "path": p.relative_to(ROOT).as_posix(),
                "size_bytes": p.stat().st_size,
            }
        )

    # 8. Phase 3 custom vocabularies
    vocab_dir = ROOT / "vocab"
    if vocab_dir.exists():
        for p in sorted(vocab_dir.glob("*.json")):
            try:
                vdata = json.loads(p.read_text(encoding="utf-8"))
                fmt = vdata.get("format")
                vsize = vdata.get("vocab_size")
                toks = vdata.get("tokens", [])
                ranges = vdata.get("ranges", {})
                if fmt != "zime-vocab-v1":
                    all_errors.append(f"{p.name}: unexpected vocab format '{fmt}'")
                elif not isinstance(vsize, int) or len(toks) != vsize:
                    all_errors.append(f"{p.name}: vocab_size={vsize} does not match len(tokens)={len(toks)}")
                elif len(set(toks)) != vsize:
                    all_errors.append(f"{p.name}: duplicate tokens detected")
                else:
                    manifest["vocab"].append(
                        {
                            "id": p.stem,
                            "path": p.relative_to(ROOT).as_posix(),
                            "format": fmt,
                            "vocab_size": vsize,
                            "ranges": ranges,
                            "size_bytes": p.stat().st_size,
                        }
                    )
            except Exception as exc:
                all_errors.append(f"{p.name}: invalid vocab JSON ({exc})")

    # 9. JSON-driven skin packages (auto-packed into skins/<id>.zskin for direct download)
    skins_dir = ROOT / "skins"
    if skins_dir.exists():
        import zipfile
        for sdir in sorted(skins_dir.iterdir()):
            if not sdir.is_dir():
                continue
            sj = sdir / "skin.json"
            if not sj.is_file():
                continue
            try:
                sdata = json.loads(sj.read_text(encoding="utf-8"))
                sid = sdata.get("id", "").strip()
                sname = sdata.get("name", "").strip()
                if not sid or not sname:
                    all_errors.append(f"skins/{sdir.name}/skin.json: missing id or name")
                    continue
                zpath = skins_dir / f"{sid}.zskin"
                with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for fp in sorted(sdir.rglob("*")):
                        if fp.is_file():
                            rel = fp.relative_to(sdir).as_posix()
                            zf.writestr(rel, fp.read_bytes())
                manifest["skins"].append(
                    {
                        "id": sid,
                        "name": sname,
                        "author": sdata.get("author", ""),
                        "version": sdata.get("version", "1.0.0"),
                        "description": sdata.get("description", ""),
                        "tags": sdata.get("tags", []),
                        "path": zpath.relative_to(ROOT).as_posix(),
                    }
                )
            except Exception as exc:
                all_errors.append(f"skins/{sdir.name}: invalid skin ({exc})")

    # Attach canonical SHA-256 and file sizes for cloud update detection
    hash_warnings = attach_file_hashes(manifest)

    # Write manifest.json
    manifest_path = ROOT / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("=== ZIME-PACKS VALIDATION SUMMARY ===")
    print(f"Configs:   {len(manifest['configs'])}")
    print(f"Shuangpin: {len(manifest['shuangpin'])}")
    print(f"Numbers:   {len(manifest['mappings']['numbers'])}")
    print(f"Symbols:   {len(manifest['mappings']['symbols'])}")
    print(f"Layouts:   {len(manifest['layouts'])}")
    print(f"Base dicts:{len(manifest['dicts']['base'])}")
    print(f"Demos:     {len(manifest['dicts']['demos'])}")
    print(f"Domains:   {len(manifest['dicts']['domains'])}")
    for d in manifest["dicts"]["domains"]:
        print(f"  - {d['id']}: {d['entries']} entries {d['breakdown']}")
    print(f"Games (genres): {len(manifest['dicts']['games']['genres'])}")
    for d in manifest["dicts"]["games"]["genres"]:
        print(f"  - {d['id']}: {d['entries']} entries {d['breakdown']}")
    print(f"Games (titles): {len(manifest['dicts']['games']['titles'])}")
    for d in manifest["dicts"]["games"]["titles"]:
        ext_str = f" extends={d['extends']}" if "extends" in d else ""
        print(f"  - {d['id']}: {d['entries']} entries{ext_str}")
    print(f"N-gram:    {len(manifest['ngram'])} (tracked) | Release assets: {len(manifest['release_assets'])}")
    print(f"Vocab:     {len(manifest['vocab'])}")
    if local_bins_checked:
        print(f"Local release binaries verified: {', '.join(local_bins_checked)}")
    if hash_warnings:
        print(f"\nWARNINGS ({len(hash_warnings)}):")
        for w in hash_warnings:
            print(f"  [WARN] {w}")
    print(f"Manifest written to: {manifest_path}")

    if all_errors:
        print(f"\nERRORS ({len(all_errors)}):")
        for e in all_errors:
            print(f"  [ERROR] {e}")
        return 1

    print("\nALL CHECKS PASSED WITH 0 ERRORS!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
