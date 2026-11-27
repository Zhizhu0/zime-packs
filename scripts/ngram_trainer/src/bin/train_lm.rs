use std::collections::HashMap;
use std::env;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::time::Instant;
use zime_ngram_trainer::{save_binary, BOS, CLASS_ENG, CLASS_NUM, CLASS_SYM, EOS, UNK};

fn is_cjk(c: char) -> bool {
    matches!(c as u32, 0x4E00..=0x9FFF | 0x3400..=0x4DBF)
}

fn normalize_symbol_char(c: char) -> Option<char> {
    match c {
        // 21 single-char Chinese punctuation & symbols from symbol_map[";"]
        '，' | '。' | '？' | '！' | '：' | '；' | '、' | '（' | '）' | '“' | '”' | '《' | '》'
        | '【' | '】' | '·' | '￥' | '‘' | '’' | '「' | '」' => Some(c),
        // All 32 printable ASCII symbols from symbol_map[";"]
        ',' | '.' | '?' | '!' | ':' | ';' | '(' | ')' | '[' | ']' | '{' | '}' | '<' | '>'
        | '"' | '\'' | '`' | '/' | '\\' | '_' | '-' | '+' | '=' | '@' | '#' | '$' | '%' | '&'
        | '*' | '|' | '~' | '^' => Some(c),
        // Common fullwidth / typographic variants normalized to their canonical symbol_map[";"] form
        '％' => Some('%'),
        '～' | '〜' => Some('~'),
        '－' | '–' => Some('-'),
        '／' => Some('/'),
        '・' | '•' => Some('·'),
        _ => None,
    }
}

fn is_kept_symbol_tok(tok: &str) -> bool {
    if tok == "……" || tok == "——" {
        return true;
    }
    let mut chars = tok.chars();
    match (chars.next(), chars.next()) {
        (Some(c), None) => normalize_symbol_char(c).is_some(),
        _ => false,
    }
}

fn is_sentence_end(tok: &str, next_is_alnum: bool) -> bool {
    match tok {
        "。" | "？" | "！" => true,
        "?" | "!" => !next_is_alnum,
        _ => false,
    }
}

#[derive(Default)]
struct CharTrieNode {
    children: Vec<(char, u32)>,
    logp: Option<f64>,
}

impl CharTrieNode {
    #[inline]
    fn find_child(&self, ch: char) -> Option<u32> {
        if self.children.len() <= 8 {
            for &(c, idx) in &self.children {
                if c == ch {
                    return Some(idx);
                }
            }
            None
        } else {
            self.children
                .binary_search_by_key(&ch, |&(c, _)| c)
                .ok()
                .map(|pos| self.children[pos].1)
        }
    }
}

/// High-speed Char-Trie Unigram-Viterbi Chinese word segmenter backed by Rime Ice frequencies.
struct ViterbiSegmenter {
    nodes: Vec<CharTrieNode>,
    root_map: HashMap<char, u32>,
    word_count: usize,
    max_word_len: usize,
    unk_char_logp: f64,
}

impl ViterbiSegmenter {
    fn from_dicts(paths: &[PathBuf]) -> Result<Self, String> {
        let mut raw_freqs: HashMap<String, u64> = HashMap::with_capacity(400_000);
        let mut max_word_len = 1usize;

        for path in paths {
            if !path.exists() {
                continue;
            }
            let file = File::open(path)
                .map_err(|e| format!("无法打开词库 {}: {}", path.display(), e))?;
            let is_yaml = path
                .file_name()
                .and_then(|n| n.to_str())
                .map(|n| n.ends_with(".yaml") || n.ends_with(".yml"))
                .unwrap_or(false);
            let mut in_body = !is_yaml;

            for line in BufReader::new(file).lines() {
                let line = match line {
                    Ok(l) => l,
                    Err(_) => continue,
                };
                let trimmed = line.trim();
                if is_yaml && !in_body {
                    if trimmed == "..." {
                        in_body = true;
                    }
                    continue;
                }
                if trimmed.is_empty() || trimmed.starts_with('#') {
                    continue;
                }
                let mut parts = trimmed.split('\t');
                let word = match parts.next() {
                    Some(w) if !w.trim().is_empty() => w.trim(),
                    _ => continue,
                };
                let _py = parts.next();
                let freq: u64 = parts
                    .next()
                    .and_then(|s| s.trim().parse().ok())
                    .unwrap_or(1000);
                if freq == 0 {
                    continue;
                }
                let clen = word.chars().count();
                // Keep core dictionary words (1..=4 chars) for clean, non-fragmented word-level 3-gram segmentation
                if clen == 0 || clen > 4 {
                    continue;
                }
                if clen > max_word_len {
                    max_word_len = clen;
                }
                let e = raw_freqs.entry(word.to_string()).or_insert(0);
                if freq > *e {
                    *e = freq;
                }
            }
        }

        if raw_freqs.is_empty() {
            return Err("未加载到任何分词词典词条，请检查 --dict 路径或仓库根目录".to_string());
        }

        let total: f64 = raw_freqs
            .values()
            .map(|&f| (f.max(1) as f64).powf(0.85))
            .sum::<f64>()
            .max(1.0);

        let mut seg = Self {
            nodes: vec![CharTrieNode::default()],
            root_map: HashMap::with_capacity(10_000),
            word_count: raw_freqs.len(),
            max_word_len,
            unk_char_logp: -22.0,
        };

        for (w, f) in raw_freqs {
            let p = ((f.max(1) as f64).powf(0.85) / total).max(1e-10);
            // Unbiased Unigram Viterbi (no artificial multi-char gluing bonus)
            seg.insert_word(&w, p.ln());
        }

        Ok(seg)
    }

    fn insert_word(&mut self, word: &str, logp: f64) {
        let mut chars = word.chars();
        let first = match chars.next() {
            Some(c) => c,
            None => return,
        };
        let mut cur = if let Some(&idx) = self.root_map.get(&first) {
            idx
        } else {
            let idx = self.nodes.len() as u32;
            self.nodes.push(CharTrieNode::default());
            self.root_map.insert(first, idx);
            idx
        };

        for ch in chars {
            if let Some(next) = self.nodes[cur as usize].find_child(ch) {
                cur = next;
            } else {
                let new_idx = self.nodes.len() as u32;
                self.nodes.push(CharTrieNode::default());
                let children = &mut self.nodes[cur as usize].children;
                match children.binary_search_by_key(&ch, |&(c, _)| c) {
                    Ok(pos) => children[pos].1 = new_idx,
                    Err(pos) => children.insert(pos, (ch, new_idx)),
                }
                cur = new_idx;
            }
        }

        self.nodes[cur as usize].logp = Some(logp);
    }

    fn segment_cjk_span(&self, chars: &[char], out: &mut Vec<String>) {
        let n = chars.len();
        if n == 0 {
            return;
        }
        let mut dp = vec![f64::NEG_INFINITY; n + 1];
        let mut back = vec![0usize; n + 1];
        dp[0] = 0.0;

        for i in 0..n {
            let base = dp[i];
            if base == f64::NEG_INFINITY {
                continue;
            }
            let first = chars[i];
            let mut cur = match self.root_map.get(&first) {
                Some(&idx) => idx,
                None => {
                    let score = base + self.unk_char_logp;
                    if score > dp[i + 1] {
                        dp[i + 1] = score;
                        back[i + 1] = i;
                    }
                    continue;
                }
            };

            let score1 = base + self.nodes[cur as usize].logp.unwrap_or(self.unk_char_logp);
            if score1 > dp[i + 1] {
                dp[i + 1] = score1;
                back[i + 1] = i;
            }

            let max_l = self.max_word_len.min(n - i);
            for l in 2..=max_l {
                match self.nodes[cur as usize].find_child(chars[i + l - 1]) {
                    Some(next) => {
                        cur = next;
                        if let Some(lp) = self.nodes[cur as usize].logp {
                            let score = base + lp;
                            if score > dp[i + l] {
                                dp[i + l] = score;
                                back[i + l] = i;
                            }
                        }
                    }
                    None => break,
                }
            }
        }

        let start_out = out.len();
        let mut cur = n;
        while cur > 0 {
            let prev = back[cur];
            let tok: String = chars[prev..cur].iter().collect();
            out.push(tok);
            cur = prev;
        }
        out[start_out..].reverse();
    }

    fn tokenize_line_to_sentences(&self, line: &str) -> Vec<Vec<String>> {
        let chars: Vec<char> = line.chars().collect();
        let n = chars.len();
        let mut sentences: Vec<Vec<String>> = Vec::new();
        let mut cur: Vec<String> = Vec::new();
        let mut i = 0;

        while i < n {
            let c = chars[i];
            if is_cjk(c) {
                let start = i;
                while i < n && is_cjk(chars[i]) {
                    i += 1;
                }
                self.segment_cjk_span(&chars[start..i], &mut cur);
            } else if c.is_ascii_digit() {
                while i < n && chars[i].is_ascii_digit() {
                    i += 1;
                }
                cur.push(CLASS_NUM.to_string());
            } else if c.is_ascii_alphabetic() {
                let start = i;
                while i < n && chars[i].is_ascii_alphabetic() {
                    i += 1;
                }
                if i - start >= 2 {
                    cur.push(CLASS_ENG.to_string());
                }
            } else if c == '…' {
                while i < n && chars[i] == '…' {
                    i += 1;
                }
                cur.push("……".to_string());
            } else if c == '—' {
                let mut run = 1;
                while i + run < n && chars[i + run] == '—' {
                    run += 1;
                }
                i += run;
                if run >= 2 {
                    cur.push("——".to_string());
                } else {
                    cur.push("-".to_string());
                }
            } else if c == '.' {
                let mut run = 1;
                while i + run < n && chars[i + run] == '.' {
                    run += 1;
                }
                i += run;
                if run >= 2 {
                    cur.push("……".to_string());
                } else {
                    cur.push(".".to_string());
                }
            } else if let Some(norm) = normalize_symbol_char(c) {
                let mut run = 1;
                while i + run < n && chars[i + run] == c {
                    run += 1;
                }
                let tok = if run >= 3 && (norm == '。' || norm == '·') {
                    "……".to_string()
                } else {
                    norm.to_string()
                };
                i += run;
                let next_is_alnum = i < n && chars[i].is_ascii_alphanumeric();
                let end_now = is_sentence_end(&tok, next_is_alnum);
                cur.push(tok);
                if end_now && !cur.is_empty() {
                    sentences.push(std::mem::take(&mut cur));
                }
            } else {
                i += 1;
            }
        }

        if !cur.is_empty() {
            sentences.push(cur);
        }
        sentences
    }
}

fn default_repo_root() -> PathBuf {
    // Allow running from either repo root or `scripts/ngram_trainer/`
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    if let Some(root) = manifest_dir.parent().and_then(|p| p.parent()) {
        if root.join("dicts").exists() && root.join("ngram").exists() {
            return root.to_path_buf();
        }
    }
    PathBuf::from(".")
}

fn print_usage() {
    eprintln!(
        "用法: train_lm [--corpus ngram/raw/train_corpus_shuffled.txt] [--out ngram/zh_trigram.bin] \
         [--dict dicts/base/rime_ice_zh.tsv] [--extra-corpus ngram/corpus.txt | --no-extra] \
         [--max-mb 350] [--min-uni 5] [--min-bi 3] [--min-tri 3] [--bi-cap 14000000] [--tri-cap 12000000]"
    );
}

fn main() {
    let repo_root = default_repo_root();
    let args: Vec<String> = env::args().skip(1).collect();
    let mut corpus_path = repo_root.join("ngram/raw/train_corpus_shuffled.txt");
    let mut out_path = repo_root.join("ngram/zh_trigram.bin");
    let mut extra_corpus: Option<PathBuf> = Some(repo_root.join("ngram/corpus.txt"));
    let mut custom_dicts: Vec<PathBuf> = Vec::new();
    let mut max_mb: usize = 350;
    let mut min_uni: u32 = 5;
    let mut min_bi: u32 = 3;
    let mut min_tri: u32 = 3;
    let mut prune_bi_cap: usize = 14_000_000;
    let mut prune_tri_cap: usize = 12_000_000;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "-h" | "--help" => {
                print_usage();
                return;
            }
            "--corpus" => {
                if let Some(p) = args.get(i + 1) {
                    corpus_path = PathBuf::from(p);
                }
                i += 2;
            }
            "--out" => {
                if let Some(p) = args.get(i + 1) {
                    out_path = PathBuf::from(p);
                }
                i += 2;
            }
            "--dict" => {
                if let Some(p) = args.get(i + 1) {
                    custom_dicts.push(PathBuf::from(p));
                }
                i += 2;
            }
            "--extra-corpus" => {
                extra_corpus = args.get(i + 1).map(PathBuf::from);
                i += 2;
            }
            "--no-extra" => {
                extra_corpus = None;
                i += 1;
            }
            "--max-mb" => {
                if let Some(v) = args.get(i + 1).and_then(|s| s.parse().ok()) {
                    max_mb = v;
                }
                i += 2;
            }
            "--min-uni" => {
                if let Some(v) = args.get(i + 1).and_then(|s| s.parse().ok()) {
                    min_uni = v;
                }
                i += 2;
            }
            "--min-bi" => {
                if let Some(v) = args.get(i + 1).and_then(|s| s.parse().ok()) {
                    min_bi = v;
                }
                i += 2;
            }
            "--min-tri" => {
                if let Some(v) = args.get(i + 1).and_then(|s| s.parse().ok()) {
                    min_tri = v;
                }
                i += 2;
            }
            "--bi-cap" => {
                if let Some(v) = args.get(i + 1).and_then(|s| s.parse().ok()) {
                    prune_bi_cap = v;
                }
                i += 2;
            }
            "--tri-cap" => {
                if let Some(v) = args.get(i + 1).and_then(|s| s.parse().ok()) {
                    prune_tri_cap = v;
                }
                i += 2;
            }
            _ => i += 1,
        }
    }

    if !corpus_path.exists() {
        eprintln!("错误: 找不到训练语料 {}", corpus_path.display());
        print_usage();
        std::process::exit(1);
    }

    let dict_paths = if custom_dicts.is_empty() {
        vec![
            repo_root.join("dicts/base/rime_ice_zh.tsv"),
            repo_root.join("dicts/base/zh_lexicon.tsv"),
        ]
    } else {
        custom_dicts
    };

    let t0 = Instant::now();
    println!("1. 加载雾凇词库构建 Char-Trie Unigram-Viterbi 分词器...");
    let seg = ViterbiSegmenter::from_dicts(&dict_paths).expect("加载分词词典失败");
    println!(
        "   分词词典加载完成: {} 词, {} Trie 节点 ({:.2}s)",
        seg.word_count,
        seg.nodes.len(),
        t0.elapsed().as_secs_f64()
    );

    let mut tok2id: HashMap<String, u32> = HashMap::with_capacity(250_000);
    let mut id2tok: Vec<String> = Vec::with_capacity(250_000);
    let mut uni: Vec<u32> = Vec::with_capacity(250_000);
    let mut bi: HashMap<(u32, u32), u32> = HashMap::with_capacity(3_000_000);
    let mut bi_denom: HashMap<u32, u32> = HashMap::with_capacity(250_000);
    let mut tri: HashMap<(u32, u32, u32), u32> = HashMap::with_capacity(4_000_000);
    let mut tri_denom: HashMap<(u32, u32), u32> = HashMap::with_capacity(3_000_000);

    let intern = |s: &str,
                  tok2id: &mut HashMap<String, u32>,
                  id2tok: &mut Vec<String>,
                  uni: &mut Vec<u32>|
     -> u32 {
        if let Some(&id) = tok2id.get(s) {
            return id;
        }
        let id = id2tok.len() as u32;
        id2tok.push(s.to_string());
        tok2id.insert(s.to_string(), id);
        uni.push(0);
        id
    };

    let bos_id = intern(BOS, &mut tok2id, &mut id2tok, &mut uni);
    let eos_id = intern(EOS, &mut tok2id, &mut id2tok, &mut uni);
    let _ = intern(CLASS_NUM, &mut tok2id, &mut id2tok, &mut uni);
    let _ = intern(CLASS_ENG, &mut tok2id, &mut id2tok, &mut uni);
    let _ = intern(CLASS_SYM, &mut tok2id, &mut id2tok, &mut uni);
    let _ = intern(UNK, &mut tok2id, &mut id2tok, &mut uni);

    let max_bytes = (max_mb as u64) * 1024 * 1024;
    let file = File::open(&corpus_path).expect("无法打开训练语料");
    let mut reader = BufReader::with_capacity(1 << 20, file);
    let mut line = String::new();
    let mut bytes_read: u64 = 0;
    let mut lines_read: u64 = 0;
    let mut sentences_cnt: u64 = 0;
    let mut total_tokens: u64 = 0;
    let mut seq: Vec<u32> = Vec::with_capacity(128);

    println!(
        "2. 流式分词并统计 3-gram（读取上限 {} MB: {}）...",
        max_mb,
        corpus_path.display()
    );

    let t_train = Instant::now();
    loop {
        line.clear();
        let n = reader.read_line(&mut line).expect("读取语料失败");
        if n == 0 {
            break;
        }
        bytes_read += n as u64;
        lines_read += 1;

        let trimmed = line.trim();
        if !trimmed.is_empty() {
            let sents = seg.tokenize_line_to_sentences(trimmed);
            for sent in sents {
                if sent.is_empty() {
                    continue;
                }
                sentences_cnt += 1;
                seq.clear();
                seq.push(bos_id);
                seq.push(bos_id);
                for tok in &sent {
                    seq.push(intern(tok, &mut tok2id, &mut id2tok, &mut uni));
                }
                seq.push(eos_id);

                for idx in 2..seq.len() {
                    let w0 = seq[idx - 2];
                    let w1 = seq[idx - 1];
                    let w2 = seq[idx];
                    uni[w2 as usize] = uni[w2 as usize].saturating_add(1);
                    total_tokens += 1;

                    let b = bi.entry((w1, w2)).or_insert(0);
                    *b = b.saturating_add(1);
                    let bd = bi_denom.entry(w1).or_insert(0);
                    *bd = bd.saturating_add(1);

                    let t = tri.entry((w0, w1, w2)).or_insert(0);
                    *t = t.saturating_add(1);
                    let td = tri_denom.entry((w0, w1)).or_insert(0);
                    *td = td.saturating_add(1);
                }
            }
        }

        if bi.len() > prune_bi_cap {
            bi.retain(|_, &mut c| c >= 2);
        }
        if tri.len() > prune_tri_cap {
            tri.retain(|_, &mut c| c >= 2);
        }

        if lines_read % 400_000 == 0 {
            println!(
                "   已处理 {:.1} MB | {} 句 | {} tokens | vocab={} bi={} tri={} ({:.1}s)",
                (bytes_read as f64) / (1024.0 * 1024.0),
                sentences_cnt,
                total_tokens,
                id2tok.len(),
                bi.len(),
                tri.len(),
                t_train.elapsed().as_secs_f64()
            );
        }

        if bytes_read >= max_bytes {
            break;
        }
    }

    if let Some(extra_path) = extra_corpus {
        if extra_path.exists() {
            if let Ok(extra_text) = std::fs::read_to_string(&extra_path) {
                for l in extra_text.lines() {
                    let t = l.trim();
                    if t.is_empty() || t.starts_with('#') {
                        continue;
                    }
                    let toks: Vec<&str> = t.split_whitespace().collect();
                    if toks.is_empty() {
                        continue;
                    }
                    seq.clear();
                    seq.push(bos_id);
                    seq.push(bos_id);
                    for tok in toks {
                        seq.push(intern(tok, &mut tok2id, &mut id2tok, &mut uni));
                    }
                    seq.push(eos_id);
                    for idx in 2..seq.len() {
                        let w0 = seq[idx - 2];
                        let w1 = seq[idx - 1];
                        let w2 = seq[idx];
                        uni[w2 as usize] = uni[w2 as usize].saturating_add(1);
                        total_tokens += 1;
                        *bi.entry((w1, w2)).or_insert(0) += 1;
                        *bi_denom.entry(w1).or_insert(0) += 1;
                        *tri.entry((w0, w1, w2)).or_insert(0) += 1;
                        *tri_denom.entry((w0, w1)).or_insert(0) += 1;
                    }
                }
            }
        }
    }

    println!(
        "3. 统计完成: {:.1} MB, {} 句, {} tokens ({:.2}s)。正在剪枝与重映射 ID...",
        (bytes_read as f64) / (1024.0 * 1024.0),
        sentences_cnt,
        total_tokens,
        t_train.elapsed().as_secs_f64()
    );

    let mut old_to_new: Vec<u32> = vec![u32::MAX; id2tok.len()];
    let mut new_vocab: Vec<String> = Vec::new();
    let mut new_uni: Vec<u32> = Vec::new();

    for (old_id, tok) in id2tok.iter().enumerate() {
        let is_special = old_id < 6 || is_kept_symbol_tok(tok);
        if is_special || uni[old_id] >= min_uni {
            let nid = new_vocab.len() as u32;
            old_to_new[old_id] = nid;
            new_vocab.push(tok.clone());
            new_uni.push(uni[old_id]);
        }
    }

    let mut kept_bi: Vec<(u32, u32, u32)> = Vec::new();
    let mut needed_bi_denoms: HashMap<u32, u32> = HashMap::new();
    for (&(w1, w2), &c) in &bi {
        if c >= min_bi {
            let nw1 = old_to_new[w1 as usize];
            let nw2 = old_to_new[w2 as usize];
            if nw1 != u32::MAX && nw2 != u32::MAX {
                kept_bi.push((nw1, nw2, c));
                needed_bi_denoms
                    .entry(nw1)
                    .or_insert_with(|| bi_denom.get(&w1).copied().unwrap_or(c));
            }
        }
    }

    let mut kept_tri: Vec<(u32, u32, u32, u32)> = Vec::new();
    let mut needed_tri_denoms: HashMap<(u32, u32), u32> = HashMap::new();
    for (&(w0, w1, w2), &c) in &tri {
        if c >= min_tri {
            let nw0 = old_to_new[w0 as usize];
            let nw1 = old_to_new[w1 as usize];
            let nw2 = old_to_new[w2 as usize];
            if nw0 != u32::MAX && nw1 != u32::MAX && nw2 != u32::MAX {
                kept_tri.push((nw0, nw1, nw2, c));
                needed_tri_denoms
                    .entry((nw0, nw1))
                    .or_insert_with(|| tri_denom.get(&(w0, w1)).copied().unwrap_or(c));
            }
        }
    }

    let bi_denoms_vec: Vec<(u32, u32)> = needed_bi_denoms.into_iter().collect();
    let tri_denoms_vec: Vec<(u32, u32, u32)> = needed_tri_denoms
        .into_iter()
        .map(|((w0, w1), d)| (w0, w1, d))
        .collect();

    println!(
        "   剪枝后: vocab={}, bigrams={}, trigrams={} (min_uni={}, min_bi={}, min_tri={})",
        new_vocab.len(),
        kept_bi.len(),
        kept_tri.len(),
        min_uni,
        min_bi,
        min_tri
    );

    save_binary(
        &out_path,
        &new_vocab,
        &new_uni,
        &kept_bi,
        &kept_tri,
        total_tokens,
        &bi_denoms_vec,
        &tri_denoms_vec,
    )
    .expect("保存二进制模型失败");

    let size_mb = std::fs::metadata(&out_path)
        .map(|m| (m.len() as f64) / (1024.0 * 1024.0))
        .unwrap_or(0.0);
    println!(
        "4. 已保存至 {} ({:.2} MB)，总耗时 {:.2}s！",
        out_path.display(),
        size_mb,
        t0.elapsed().as_secs_f64()
    );
}
