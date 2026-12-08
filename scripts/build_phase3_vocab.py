#!/usr/bin/env python3
"""Build the ZIME Phase 3 16K (16,384) custom single-char-first vocabulary from zime-packs.

Layout (deterministic contiguous ID ranges for O(1) category checks & dynamic output head V_dyn):
  - [0 .. 32)         : Special control tokens (<PAD>, <BOS>, <EOS>, <UNK>, <PAGE>, <L>, <R>, <K>, <C>, <O>, ...)
  - [32 .. 288)       : 256 UTF-8 byte-fallback tokens (<0x00> .. <0xFF>), input-only fallback
  - [288 .. sym_end)  : ASCII digits/whitespace/punctuation, all zime-packs symbols & emojis
  - [sym_end .. zh_end): All CJK single characters covered by zime-packs (strict single-char)
  - [zh_end .. 16384) : English & code subwords (52 ASCII letters + deterministic BPE merges)

Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "vocab" / "zime_vocab_16k.json"
TARGET_VOCAB_SIZE = 16384

SPECIAL_TOKENS: list[str] = [
    "<PAD>",
    "<BOS>",
    "<EOS>",
    "<UNK>",
    "<PAGE>",
    "</PAGE>",
    "<L>",
    "</L>",
    "<R>",
    "</R>",
    "<K>",
    "</K>",
    "<C>",
    "</C>",
    "<O>",
    "</O>",
    "<SEP>",
    "<CAND>",
    "<NOISE>",
    "<CLEAN>",
]
SPECIAL_SLOTS = 32

EXTRA_SYMBOLS: list[str] = [
    # Whitespace & ASCII digits
    " ", "\n", "\t", "\r",
    "0", "1", "2", "3", "4", "5", "6", "7", "8", "9",
    # All printable ASCII punctuation/symbols
    "!", "\"", "#", "$", "%", "&", "'", "(", ")", "*", "+", ",", "-", ".", "/",
    ":", ";", "<", "=", ">", "?", "@", "[", "\\", "]", "^", "_", "`", "{", "|", "}", "~",
    # Common Chinese / fullwidth punctuation & typography
    "，", "。", "？", "！", "：", "；", "、", "（", "）", "“", "”", "‘", "’",
    "《", "》", "【", "】", "「", "」", "『", "』", "〈", "〉", "〔", "〕",
    "……", "——", "·", "～", "—", "…", "￥", "¥", "€", "£", "₩", "¢",
    "＋", "－", "×", "÷", "＝", "≠", "≈", "≤", "≥", "±", "∞", "√", "∑", "∏", "∫",
    "°", "℃", "℉", "‰", "％", "§", "№", "＃", "＆", "＠", "＊", "／", "＼",
    "→", "←", "↑", "↓", "↔", "⇒", "⇐", "⇔", "↗", "↘", "↙", "↖",
    "★", "☆", "●", "○", "◆", "◇", "■", "□", "▲", "△", "▼", "▽", "•", "‧",
    "✓", "✔", "✗", "✘", "✕", "✖", "©", "®", "™",
    "①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩",
    "Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "Ⅴ", "Ⅵ", "Ⅶ", "Ⅷ", "Ⅸ", "Ⅹ",
    "α", "β", "γ", "δ", "ε", "θ", "λ", "μ", "π", "σ", "τ", "φ", "ω", "Δ", "Ω",
    "　",
]

# High-value programming / identifier tokens seeded into English BPE corpus so code subwords stay strong
CODE_SEED_TERMS: list[tuple[str, int]] = [
    ("fn", 5000), ("pub", 5000), ("let", 5000), ("mut", 4000), ("const", 5000),
    ("struct", 5000), ("enum", 4000), ("impl", 4500), ("trait", 4000), ("match", 4000),
    ("return", 6000), ("async", 5000), ("await", 5000), ("import", 6000), ("export", 5000),
    ("from", 6000), ("class", 6000), ("def", 6000), ("self", 6000), ("None", 5000),
    ("True", 5000), ("False", 5000), ("true", 6000), ("false", 6000), ("null", 6000),
    ("undefined", 4500), ("function", 6000), ("interface", 4500), ("type", 6000),
    ("string", 6000), ("number", 5000), ("boolean", 4500), ("void", 4500), ("int", 6000),
    ("float", 5000), ("bool", 5000), ("char", 5000), ("usize", 4000), ("Vec", 4500),
    ("Option", 4500), ("Result", 4500), ("Some", 4500), ("Ok", 4500), ("Err", 4500),
    ("String", 5000), ("HashMap", 4000), ("HashSet", 3500), ("Arc", 4000), ("Mutex", 3500),
    ("println", 4000), ("format", 4500), ("unwrap", 3500), ("expect", 3500), ("clone", 4500),
    ("iter", 4000), ("collect", 4000), ("filter", 4000), ("map", 5000), ("reduce", 3500),
    ("config", 5500), ("context", 5500), ("engine", 5000), ("runtime", 5000), ("model", 5500),
    ("token", 5500), ("vocab", 4500), ("input", 5500), ("output", 5500), ("index", 5500),
    ("cache", 5000), ("buffer", 4500), ("stream", 4500), ("client", 5000), ("server", 5500),
    ("request", 5000), ("response", 5000), ("status", 5000), ("error", 6000), ("debug", 5000),
    ("info", 5000), ("warn", 4500), ("test", 6000), ("assert", 4500), ("build", 5500),
    ("deploy", 4500), ("docker", 4500), ("git", 5500), ("commit", 5000), ("branch", 4500),
    ("merge", 4500), ("push", 5000), ("pull", 5000), ("http", 5500), ("https", 5500),
    ("json", 5500), ("yaml", 4500), ("toml", 4000), ("html", 5000), ("css", 4500),
    ("sql", 5000), ("api", 6000), ("API", 6000), ("SDK", 5000), ("CLI", 5000),
    ("CPU", 5500), ("GPU", 5500), ("NPU", 4000), ("LLM", 5500), ("AI", 6500),
    ("IME", 5000), ("UTF", 4500), ("ASCII", 4500), ("Rust", 5500), ("Python", 5500),
    ("TypeScript", 4500), ("JavaScript", 4500), ("Windows", 5500), ("Linux", 5500),
    ("macOS", 4500), ("Android", 5000), ("iOS", 4500), ("GitHub", 5000), ("Google", 5500),
    ("Qwen", 4500), ("GPT", 5000), ("Claude", 4500), ("Gemini", 5000), ("ZIME", 5000),
    ("CUDA", 4500), ("ONNX", 4500), ("GGUF", 4500), ("PyTorch", 4500), ("NumPy", 4000),
    ("React", 4500), ("Vue", 4500), ("Node", 4500), ("Cargo", 4500), ("Pip", 4000),
]

ASCII_CAMEL_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|$)")


def is_cjk_char(ch: str) -> bool:
    cp = ord(ch)
    return (
        (0x4E00 <= cp <= 0x9FFF)
        or (0x3400 <= cp <= 0x4DBF)
        or (0x20000 <= cp <= 0x2A6DF)
        or (0xF900 <= cp <= 0xFAFF)
    )


def collect_symbols_and_emojis(root: Path) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []

    def add(tok: str) -> None:
        if tok and tok not in seen:
            seen.add(tok)
            out.append(tok)

    for s in EXTRA_SYMBOLS:
        add(s)

    # All symbol_map entries from zime-packs/mappings/symbols/*.json
    sym_dir = root / "mappings" / "symbols"
    if sym_dir.exists():
        for p in sorted(sym_dir.glob("*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            for arr in data.get("symbol_map", {}).values():
                for sym in arr:
                    if isinstance(sym, str) and not all(is_cjk_char(c) for c in sym):
                        add(sym)

    # All emojis from zime-packs/mappings/emoji/emoji_zh.txt (ordered by frequency then first appearance)
    emoji_path = root / "mappings" / "emoji" / "emoji_zh.txt"
    if emoji_path.exists():
        emoji_freq: Counter[str] = Counter()
        first_order: dict[str, int] = {}
        for line in emoji_path.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#") or "\t" not in line:
                continue
            _, rhs = line.split("\t", 1)
            for e in rhs.split():
                if e not in first_order:
                    first_order[e] = len(first_order)
                emoji_freq[e] += 1
        for e, _ in sorted(emoji_freq.items(), key=lambda kv: (-kv[1], first_order[kv[0]])):
            add(e)

    return out


def collect_zh_chars(root: Path, max_chars: int = 10000) -> list[str]:
    char_scores: Counter[str] = Counter()
    single_char_set: set[str] = set()

    for p in sorted((root / "dicts").rglob("*")):
        if not p.is_file() or p.suffix not in (".tsv", ".yaml", ".txt"):
            continue
        if "demos" in p.parts:
            continue
        is_base = "base" in p.parts
        in_yaml_head = False
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s == "---":
                in_yaml_head = True
                continue
            if s == "...":
                in_yaml_head = False
                continue
            if in_yaml_head:
                continue
            parts = s.split("\t")
            word = parts[0]
            if not word:
                continue
            weight = 1
            for col in parts[1:]:
                if col.isdigit():
                    weight = max(1, int(col))
                    break
            # Sublinear frequency boost so single-char & common words dominate without drowning rare valid chars
            w_score = int(1 + math.log1p(weight) * (10 if is_base else 3))
            if len(word) == 1 and is_cjk_char(word):
                single_char_set.add(word)
                char_scores[word] += w_score * 4
            else:
                for ch in word:
                    if is_cjk_char(ch):
                        char_scores[ch] += w_score

    # Sort deterministically: base single-char entries first by score, then other CJK chars by score, tie-break by codepoint
    ranked = sorted(
        char_scores.keys(),
        key=lambda ch: (0 if ch in single_char_set else 1, -char_scores[ch], ord(ch)),
    )
    return ranked[:max_chars]


def split_ascii_camel(word: str) -> list[str]:
    """Split an ASCII alphabetic string into camelCase / acronym segments."""
    return ASCII_CAMEL_RE.findall(word)


def collect_english_word_freqs(root: Path) -> Counter[str]:
    word_freqs: Counter[str] = Counter()

    # 1. Base English dictionaries
    for name, mult in [
        ("en_lexicon.tsv", 4),
        ("en_common_ext.tsv", 3),
        ("en_wanxiang.tsv", 1),
    ]:
        p = root / "dicts" / "base" / name
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = s.split("\t")
            word = parts[0]
            weight = 100
            for col in parts[1:]:
                if col.isdigit():
                    weight = max(1, int(col))
                    break
            score = max(1, int((1 + math.log1p(weight) * 10) * mult))
            for seg in split_ascii_camel(word):
                if len(seg) >= 2:
                    word_freqs[seg] += score
                    low = seg.lower()
                    if low != seg:
                        word_freqs[low] += max(1, score // 2)

    # 2. Mixed ZH-EN and CS/AI/Dev domain dictionaries
    for rel in [
        "dicts/domains/zh_en_mixed.dict.yaml",
        "dicts/domains/cs_ai_dev.dict.yaml",
        "dicts/domains/internet_digital_acg.dict.yaml",
        "dicts/domains/science_engineering.dict.yaml",
    ]:
        p = root / rel
        if not p.exists():
            continue
        in_yaml_head = False
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s == "---":
                in_yaml_head = True
                continue
            if s == "...":
                in_yaml_head = False
                continue
            if in_yaml_head:
                continue
            word = s.split("\t")[0]
            for seg in split_ascii_camel(word):
                if len(seg) >= 2:
                    word_freqs[seg] += 80

    # 3. Code & identifier seeds
    for term, score in CODE_SEED_TERMS:
        for seg in split_ascii_camel(term):
            if len(seg) >= 2:
                word_freqs[seg] += score

    # Keep only pure ASCII alphabetic segments with length >= 2
    cleaned: Counter[str] = Counter()
    for w, f in word_freqs.items():
        if len(w) >= 2 and w.isascii() and w.isalpha():
            cleaned[w] += f
    return cleaned


def train_deterministic_bpe(
    word_freqs: Counter[str],
    num_merges: int,
) -> tuple[list[str], list[list[str]]]:
    """Train deterministic BPE over ASCII alphabetic segments using a lazy max-heap + inverted index."""
    base_letters = [chr(c) for c in range(ord("a"), ord("z") + 1)] + [
        chr(c) for c in range(ord("A"), ord("Z") + 1)
    ]
    if num_merges <= 0:
        return base_letters, []

    # Represent each unique word as a mutable list of symbols
    words: list[list[str]] = []
    freqs: list[int] = []
    for w, f in sorted(word_freqs.items()):
        words.append(list(w))
        freqs.append(f)

    pair_counts: Counter[tuple[str, str]] = Counter()
    pair_to_words: dict[tuple[str, str], set[int]] = defaultdict(set)

    for wid, syms in enumerate(words):
        f = freqs[wid]
        for i in range(len(syms) - 1):
            pair = (syms[i], syms[i + 1])
            pair_counts[pair] += f
            pair_to_words[pair].add(wid)

    # Max-heap using (-count, pair) for deterministic tie-breaking
    heap: list[tuple[int, tuple[str, str]]] = [
        (-cnt, pair) for pair, cnt in pair_counts.items() if cnt > 0
    ]
    heapq.heapify(heap)

    vocab_tokens = list(base_letters)
    vocab_set = set(vocab_tokens)
    merges: list[list[str]] = []

    while len(merges) < num_merges and heap:
        neg_cnt, best_pair = heapq.heappop(heap)
        cur_cnt = pair_counts.get(best_pair, 0)
        if cur_cnt <= 0 or -neg_cnt != cur_cnt:
            continue

        a, b = best_pair
        merged = a + b
        if merged in vocab_set:
            pair_counts[best_pair] = 0
            continue

        merges.append([a, b])
        vocab_tokens.append(merged)
        vocab_set.add(merged)

        affected_wids = list(pair_to_words.pop(best_pair, ()))
        pair_counts[best_pair] = 0
        touched_pairs: set[tuple[str, str]] = set()

        for wid in affected_wids:
            syms = words[wid]
            if len(syms) < 2:
                continue
            f = freqs[wid]

            # Subtract old pairs for this word
            for i in range(len(syms) - 1):
                p = (syms[i], syms[i + 1])
                if p != best_pair:
                    pair_counts[p] -= f
                    touched_pairs.add(p)

            # Merge non-overlapping occurrences of (a, b) left-to-right
            new_syms: list[str] = []
            i = 0
            n = len(syms)
            while i < n:
                if i + 1 < n and syms[i] == a and syms[i + 1] == b:
                    new_syms.append(merged)
                    i += 2
                else:
                    new_syms.append(syms[i])
                    i += 1
            words[wid] = new_syms

            # Add new pairs for this word
            for i in range(len(new_syms) - 1):
                p = (new_syms[i], new_syms[i + 1])
                pair_counts[p] += f
                pair_to_words[p].add(wid)
                touched_pairs.add(p)

        for p in touched_pairs:
            cnt = pair_counts.get(p, 0)
            if cnt > 0:
                heapq.heappush(heap, (-cnt, p))

    return vocab_tokens, merges


class ZimeVocabTokenizer:
    """Reference Python implementation matching zime-core::phase3::ZimeTokenizer bit-for-bit."""

    def __init__(self, spec: dict):
        self.spec = spec
        self.tokens: list[str] = spec["tokens"]
        self.vocab_size: int = spec["vocab_size"]
        self.ranges: dict[str, list[int]] = spec["ranges"]
        self.byte_start: int = self.ranges["byte_fallback"][0]
        self.sym_start, self.sym_end = self.ranges["symbol"]
        self.zh_start, self.zh_end = self.ranges["zh_char"]
        self.en_start, self.en_end = self.ranges["en_subword"]

        self.token_to_id: dict[str, int] = {t: i for i, t in enumerate(self.tokens)}
        self.special_tokens: dict[str, int] = spec["special_tokens"]
        self.special_list = sorted(self.special_tokens.keys(), key=len, reverse=True)

        # Multi-char symbol/emoji trie (longest prefix match)
        self.multi_symbols: list[str] = sorted(
            [
                self.tokens[i]
                for i in range(self.sym_start, self.sym_end)
                if len(self.tokens[i]) > 1
            ],
            key=len,
            reverse=True,
        )
        self.multi_by_first: dict[str, list[str]] = defaultdict(list)
        for ms in self.multi_symbols:
            self.multi_by_first[ms[0]].append(ms)

        self.merge_ranks: dict[tuple[str, str], int] = {
            (a, b): rank for rank, (a, b) in enumerate(spec["bpe_merges"])
        }
        self._bpe_cache: dict[str, list[int]] = {}

    def _encode_ascii_segment(self, seg: str) -> list[int]:
        cached = self._bpe_cache.get(seg)
        if cached is not None:
            return cached
        if len(seg) == 1:
            res = [self.token_to_id[seg]]
            self._bpe_cache[seg] = res
            return res

        syms = list(seg)
        while len(syms) > 1:
            best_rank = None
            best_pair = None
            for i in range(len(syms) - 1):
                pair = (syms[i], syms[i + 1])
                rank = self.merge_ranks.get(pair)
                if rank is not None and (best_rank is None or rank < best_rank):
                    best_rank = rank
                    best_pair = pair
            if best_pair is None:
                break
            a, b = best_pair
            merged = a + b
            new_syms: list[str] = []
            i = 0
            n = len(syms)
            while i < n:
                if i + 1 < n and syms[i] == a and syms[i + 1] == b:
                    new_syms.append(merged)
                    i += 2
                else:
                    new_syms.append(syms[i])
                    i += 1
            syms = new_syms

        res = [self.token_to_id[s] for s in syms]
        self._bpe_cache[seg] = res
        return res

    def encode(self, text: str, allow_special: bool = True) -> list[int]:
        ids: list[int] = []
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]

            # 1. Special control tokens (only if starting with '<')
            if allow_special and ch == "<":
                matched_special = False
                for st in self.special_list:
                    if text.startswith(st, i):
                        ids.append(self.special_tokens[st])
                        i += len(st)
                        matched_special = True
                        break
                if matched_special:
                    continue

            # 2. Multi-char symbols / emojis (longest prefix match)
            candidates = self.multi_by_first.get(ch)
            if candidates:
                matched_multi = False
                for ms in candidates:
                    if text.startswith(ms, i):
                        ids.append(self.token_to_id[ms])
                        i += len(ms)
                        matched_multi = True
                        break
                if matched_multi:
                    continue

            # 3. Contiguous ASCII alphabetic runs -> camelCase split + BPE
            if ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
                j = i + 1
                while j < n and (("a" <= text[j] <= "z") or ("A" <= text[j] <= "Z")):
                    j += 1
                run = text[i:j]
                for seg in split_ascii_camel(run):
                    ids.extend(self._encode_ascii_segment(seg))
                i = j
                continue

            # 4. Single CJK char or single symbol/digit/punctuation/emoji
            tid = self.token_to_id.get(ch)
            if tid is not None and tid >= self.sym_start:
                ids.append(tid)
                i += 1
                continue

            # 5. UTF-8 byte fallback
            for b in ch.encode("utf-8"):
                ids.append(self.byte_start + b)
            i += 1

        return ids

    def decode(self, ids: list[int], skip_special: bool = False) -> str:
        out_parts: list[str] = []
        byte_buf = bytearray()

        def flush_bytes() -> None:
            if byte_buf:
                out_parts.append(byte_buf.decode("utf-8", errors="replace"))
                byte_buf.clear()

        for tid in ids:
            if tid < self.byte_start:
                flush_bytes()
                if not skip_special:
                    out_parts.append(self.tokens[tid])
            elif tid < self.sym_start:
                byte_buf.append(tid - self.byte_start)
            else:
                flush_bytes()
                out_parts.append(self.tokens[tid])

        flush_bytes()
        return "".join(out_parts)


def build_vocab(root: Path, target_size: int = TARGET_VOCAB_SIZE) -> dict:
    # 1. Special tokens [0 .. SPECIAL_SLOTS)
    specials = list(SPECIAL_TOKENS)
    while len(specials) < SPECIAL_SLOTS:
        specials.append(f"<RESERVED_{len(specials)}>")
    special_map = {tok: i for i, tok in enumerate(SPECIAL_TOKENS)}

    # 2. 256 UTF-8 byte-fallback tokens [32 .. 288)
    byte_tokens = [f"<0x{b:02X}>" for b in range(256)]

    # 3. Symbols, digits, punctuation & emojis
    symbols = collect_symbols_and_emojis(root)

    # 4. Chinese single characters (all CJK covered by zime-packs)
    zh_chars = collect_zh_chars(root, max_chars=10000)

    used_so_far = len(specials) + len(byte_tokens) + len(symbols) + len(zh_chars)
    en_budget = target_size - used_so_far
    if en_budget < 52:
        raise ValueError(
            f"Not enough budget for English subwords: used={used_so_far}, target={target_size}"
        )

    # 5. English & code BPE subwords filling remaining budget to exact target_size
    word_freqs = collect_english_word_freqs(root)
    num_merges = en_budget - 52
    en_tokens, bpe_merges = train_deterministic_bpe(word_freqs, num_merges=num_merges)

    if len(en_tokens) != en_budget:
        raise RuntimeError(
            f"BPE produced {len(en_tokens)} tokens, expected {en_budget}"
        )

    tokens = specials + byte_tokens + symbols + zh_chars + en_tokens
    assert len(tokens) == target_size, f"Expected {target_size}, got {len(tokens)}"
    assert len(set(tokens)) == target_size, "Duplicate tokens detected in vocabulary!"

    sym_start = len(specials) + len(byte_tokens)
    zh_start = sym_start + len(symbols)
    en_start = zh_start + len(zh_chars)

    spec = {
        "format": "zime-vocab-v1",
        "vocab_size": target_size,
        "ranges": {
            "special": [0, len(specials)],
            "byte_fallback": [len(specials), sym_start],
            "symbol": [sym_start, zh_start],
            "zh_char": [zh_start, en_start],
            "en_subword": [en_start, target_size],
        },
        "special_tokens": special_map,
        "stats": {
            "special_slots": len(specials),
            "byte_fallback": len(byte_tokens),
            "symbols_and_emojis": len(symbols),
            "zh_single_chars": len(zh_chars),
            "en_code_subwords": len(en_tokens),
            "bpe_merges": len(bpe_merges),
        },
        "tokens": tokens,
        "bpe_merges": bpe_merges,
    }
    return spec


def self_test(spec: dict) -> None:
    tok = ZimeVocabTokenizer(spec)
    samples = [
        "<PAGE>今天去医院做体检，顺便看看 ZimeEngine 和 camelCaseConfig 的代码。</PAGE>"
        "<L>下午去</L><R>吧</R><K>zotijn</K><C>坐体检<SEP>做体检</C><O>做体检<EOS>",
        "中英混输测试：Rust + Python 3.13 + HTTP/2 + 2026年12月8日，价格￥99.5！……——👀🔥",
        "fn decode_with_context(&self, input: &str) -> Vec<Candidate> { Ok(()) }",
        # Foreign scripts should round-trip losslessly via byte-fallback without <UNK>
        "Page contains Cyrillic Привет, Arabic مرحبا, Thai สวัสดี, Japanese こんにちは.",
    ]
    for s in samples:
        ids = tok.encode(s, allow_special=True)
        decoded = tok.decode(ids, skip_special=False)
        assert decoded == s, f"Round-trip mismatch!\n  orig: {s!r}\n  dec : {decoded!r}"

    # Verify strict single-char Chinese tokenization
    zh_ids = tok.encode("你好世界，做体检", allow_special=False)
    zh_start, zh_end = spec["ranges"]["zh_char"]
    cjk_tokens = [tok.tokens[i] for i in zh_ids if zh_start <= i < zh_end]
    assert cjk_tokens == ["你", "好", "世", "界", "做", "体", "检"], f"Unexpected CJK split: {cjk_tokens}"

    # Verify no byte-fallback used for normal Chinese + English + Emoji
    normal_ids = tok.encode("今天写Rust代码很开心🔥2026", allow_special=False)
    byte_start, byte_end = spec["ranges"]["byte_fallback"]
    assert all(not (byte_start <= i < byte_end) for i in normal_ids), "Unexpected byte fallback on normal text!"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ZIME Phase 3 16K custom vocabulary")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output vocab JSON path")
    parser.add_argument("--size", type=int, default=TARGET_VOCAB_SIZE, help="Target vocabulary size (default: 16384)")
    args = parser.parse_args()

    spec = build_vocab(ROOT, target_size=args.size)
    self_test(spec)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(spec, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    st = spec["stats"]
    print("=== ZIME PHASE 3 VOCABULARY BUILT & VERIFIED ===")
    print(f"Output: {args.out} ({args.out.stat().st_size / 1024:.1f} KB)")
    print(f"Total vocab_size   : {spec['vocab_size']}")
    print(f"  Special slots    : {st['special_slots']} {spec['ranges']['special']}")
    print(f"  Byte-fallback    : {st['byte_fallback']} {spec['ranges']['byte_fallback']}")
    print(f"  Symbols & Emojis : {st['symbols_and_emojis']} {spec['ranges']['symbol']}")
    print(f"  Chinese chars    : {st['zh_single_chars']} {spec['ranges']['zh_char']}")
    print(f"  EN/Code subwords : {st['en_code_subwords']} {spec['ranges']['en_subword']} ({st['bpe_merges']} merges)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
