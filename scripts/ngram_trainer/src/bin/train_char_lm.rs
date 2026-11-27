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

fn tokenize_chars_to_sentences(line: &str) -> Vec<Vec<String>> {
    let chars: Vec<char> = line.chars().collect();
    let n = chars.len();
    let mut sentences = Vec::new();
    let mut cur = Vec::new();
    let mut i = 0;

    while i < n {
        let c = chars[i];
        if is_cjk(c) {
            cur.push(c.to_string());
            i += 1;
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

fn default_repo_root() -> PathBuf {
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
        "用法: train_char_lm [--corpus ngram/raw/train_corpus_shuffled.txt] [--out ngram/zh_char_trigram.bin] \
         [--max-mb 350] [--min-uni 5] [--min-bi 3] [--min-tri 3] [--tri-cap 12000000]"
    );
}

fn main() {
    let repo_root = default_repo_root();
    let args: Vec<String> = env::args().skip(1).collect();
    let mut corpus_path = repo_root.join("ngram/raw/train_corpus_shuffled.txt");
    let mut out_path = repo_root.join("ngram/zh_char_trigram.bin");
    let mut max_mb: usize = 350;
    let mut min_uni: u32 = 5;
    let mut min_bi: u32 = 3;
    let mut min_tri: u32 = 3;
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

    let t0 = Instant::now();
    let mut tok2id: HashMap<String, u32> = HashMap::with_capacity(12_000);
    let mut id2tok: Vec<String> = Vec::with_capacity(12_000);
    let mut uni: Vec<u32> = Vec::with_capacity(12_000);
    let mut bi: HashMap<(u32, u32), u32> = HashMap::with_capacity(1_500_000);
    let mut bi_denom: HashMap<u32, u32> = HashMap::with_capacity(12_000);
    let mut tri: HashMap<(u32, u32, u32), u32> = HashMap::with_capacity(4_000_000);
    let mut tri_denom: HashMap<(u32, u32), u32> = HashMap::with_capacity(1_500_000);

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
    let mut seq: Vec<u32> = Vec::with_capacity(256);

    println!(
        "1. 流式统计字级 3-gram（读取上限 {} MB: {}）...",
        max_mb,
        corpus_path.display()
    );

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
            for sent in tokenize_chars_to_sentences(trimmed) {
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

        if tri.len() > prune_tri_cap {
            tri.retain(|_, &mut c| c >= 2);
        }

        if lines_read % 500_000 == 0 {
            println!(
                "   已处理 {:.1} MB | {} 句 | {} chars | vocab={} bi={} tri={} ({:.1}s)",
                (bytes_read as f64) / (1024.0 * 1024.0),
                sentences_cnt,
                total_tokens,
                id2tok.len(),
                bi.len(),
                tri.len(),
                t0.elapsed().as_secs_f64()
            );
        }

        if bytes_read >= max_bytes {
            break;
        }
    }

    println!(
        "2. 字级统计完成: {:.1} MB, {} 句, {} chars ({:.2}s)。正在剪枝保存...",
        (bytes_read as f64) / (1024.0 * 1024.0),
        sentences_cnt,
        total_tokens,
        t0.elapsed().as_secs_f64()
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
    .expect("保存字级二进制模型失败");

    let size_mb = std::fs::metadata(&out_path)
        .map(|m| (m.len() as f64) / (1024.0 * 1024.0))
        .unwrap_or(0.0);
    println!(
        "3. 已保存至 {} ({:.2} MB)，总耗时 {:.2}s！",
        out_path.display(),
        size_mb,
        t0.elapsed().as_secs_f64()
    );
}
