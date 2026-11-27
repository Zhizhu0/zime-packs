pub mod mmap;

use crate::mmap::{align_up, stable_hash_bytes, MmapFile};
use std::fs::File;
use std::io::{BufReader, BufWriter, Read, Write};
use std::path::Path;

pub const BOS: &str = "<s>";
pub const EOS: &str = "</s>";
pub const CLASS_NUM: &str = "<NUM>";
pub const CLASS_ENG: &str = "<ENG>";
pub const CLASS_SYM: &str = "<SYM>";
pub const UNK: &str = "<UNK>";

pub const NO_ID: u32 = u32::MAX;
const BIN_MAGIC_V1: &[u8; 8] = b"ZIME3G01";
const BIN_MAGIC_V2: &[u8; 8] = b"ZIME3G02";
const BIN_MAGIC_V3: &[u8; 8] = b"ZIME3G03";
const FLAG_COMPACT_U16_IDS: u32 = 1 << 0;

fn read_u16<R: Read>(r: &mut R) -> Result<u16, String> {
    let mut b = [0u8; 2];
    r.read_exact(&mut b).map_err(|e| e.to_string())?;
    Ok(u16::from_le_bytes(b))
}

fn read_u32<R: Read>(r: &mut R) -> Result<u32, String> {
    let mut b = [0u8; 4];
    r.read_exact(&mut b).map_err(|e| e.to_string())?;
    Ok(u32::from_le_bytes(b))
}

fn read_u64<R: Read>(r: &mut R) -> Result<u64, String> {
    let mut b = [0u8; 8];
    r.read_exact(&mut b).map_err(|e| e.to_string())?;
    Ok(u64::from_le_bytes(b))
}

/// Save pruned/trained 3-gram model in compact zero-copy / zero-heap CSR `mmap` format `ZIME3G03`.
/// Automatically enables `u16` compact ID mode when `vocab.len() <= 65535`.
/// Kept byte-for-byte compatible with `zime-core/src/lm.rs::TrigramLM::save_binary`.
#[allow(clippy::too_many_arguments)]
pub fn save_binary(
    path: &Path,
    vocab: &[String],
    unigram: &[u32],
    bigrams: &[(u32, u32, u32)],
    trigrams: &[(u32, u32, u32, u32)],
    total_tokens: u64,
    bigram_denoms: &[(u32, u32)],
    trigram_denoms: &[(u32, u32, u32)],
) -> Result<(), String> {
    let vocab_len = vocab.len();
    let compact_u16 = vocab_len <= u16::MAX as usize;

    // 1. Dense unigram & bigram_denom arrays indexed directly by u32 token ID (O(1))
    let mut dense_uni = vec![0u32; vocab_len];
    let mut active_uni_cnt: u32 = 0;
    for (i, &c) in unigram.iter().enumerate().take(vocab_len) {
        dense_uni[i] = c;
        if c > 0 {
            active_uni_cnt += 1;
        }
    }
    let mut dense_bi_denom = vec![0u32; vocab_len];
    for &(w1, d) in bigram_denoms {
        if (w1 as usize) < vocab_len {
            dense_bi_denom[w1 as usize] = d;
        }
    }

    // 2. Sort bigrams by (w1, w2) and build CSR row offsets
    let mut sorted_bi: Vec<(u32, u32, u32)> = bigrams
        .iter()
        .copied()
        .filter(|&(w1, w2, _)| (w1 as usize) < vocab_len && (w2 as usize) < vocab_len)
        .collect();
    sorted_bi.sort_unstable_by_key(|&(w1, w2, _)| (w1, w2));
    let mut bi_offsets = vec![0u32; vocab_len + 1];
    for &(w1, _, _) in &sorted_bi {
        bi_offsets[w1 as usize + 1] += 1;
    }
    for i in 1..=vocab_len {
        bi_offsets[i] += bi_offsets[i - 1];
    }

    // 3. Sort trigram_denoms by (w0, w1) and build CSR row offsets
    let mut sorted_td: Vec<(u32, u32, u32)> = trigram_denoms
        .iter()
        .copied()
        .filter(|&(w0, w1, _)| (w0 as usize) < vocab_len && (w1 as usize) < vocab_len)
        .collect();
    sorted_td.sort_unstable_by_key(|&(w0, w1, _)| (w0, w1));
    let mut td_offsets = vec![0u32; vocab_len + 1];
    for &(w0, _, _) in &sorted_td {
        td_offsets[w0 as usize + 1] += 1;
    }
    for i in 1..=vocab_len {
        td_offsets[i] += td_offsets[i - 1];
    }

    // 4. Sort trigrams by (w0, w1, w2) and build CSR row offsets
    let mut sorted_tri: Vec<(u32, u32, u32, u32)> = trigrams
        .iter()
        .copied()
        .filter(|&(w0, w1, w2, _)| {
            (w0 as usize) < vocab_len && (w1 as usize) < vocab_len && (w2 as usize) < vocab_len
        })
        .collect();
    sorted_tri.sort_unstable_by_key(|&(w0, w1, w2, _)| (w0, w1, w2));
    let mut tri_offsets = vec![0u32; vocab_len + 1];
    for &(w0, _, _, _) in &sorted_tri {
        tri_offsets[w0 as usize + 1] += 1;
    }
    for i in 1..=vocab_len {
        tri_offsets[i] += tri_offsets[i - 1];
    }

    // 5. Pack contiguous vocab UTF-8 blob + offsets + zero-heap open-addressing hash table
    let mut vocab_blob: Vec<u8> = Vec::with_capacity(vocab_len * 8);
    let mut vocab_offsets: Vec<u32> = Vec::with_capacity(vocab_len + 1);
    for tok in vocab {
        vocab_offsets.push(vocab_blob.len() as u32);
        vocab_blob.extend_from_slice(tok.as_bytes());
    }
    vocab_offsets.push(vocab_blob.len() as u32);

    let vocab_hash_cap = (vocab_len * 2).max(16).next_power_of_two();
    let hash_mask = vocab_hash_cap - 1;
    let mut vocab_hash = vec![NO_ID; vocab_hash_cap];
    for (id, tok) in vocab.iter().enumerate() {
        let mut slot = (stable_hash_bytes(tok.as_bytes()) as usize) & hash_mask;
        while vocab_hash[slot] != NO_ID {
            slot = (slot + 1) & hash_mask;
        }
        vocab_hash[slot] = id as u32;
    }

    let header_len: usize = 64;
    let vocab_end = header_len + vocab_blob.len();
    let tables_offset = align_up(vocab_end, 8);
    let pad_len = tables_offset - vocab_end;
    let flags: u32 = if compact_u16 { FLAG_COMPACT_U16_IDS } else { 0 };

    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            std::fs::create_dir_all(parent)
                .map_err(|e| format!("无法创建输出目录 {}: {}", parent.display(), e))?;
        }
    }

    let file =
        File::create(path).map_err(|e| format!("无法创建模型文件 {}: {}", path.display(), e))?;
    let mut w = BufWriter::with_capacity(1 << 20, file);

    // Header (64 bytes, 8-byte aligned)
    w.write_all(BIN_MAGIC_V3).map_err(|e| e.to_string())?;
    w.write_all(&total_tokens.to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&(vocab_len as u32).to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&(sorted_bi.len() as u32).to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&(sorted_tri.len() as u32).to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&(sorted_td.len() as u32).to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&(vocab_hash_cap as u32).to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&flags.to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&(vocab_blob.len() as u64).to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&(tables_offset as u64).to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&active_uni_cnt.to_le_bytes())
        .map_err(|e| e.to_string())?;
    w.write_all(&0u32.to_le_bytes())
        .map_err(|e| e.to_string())?;

    // Contiguous vocab blob + alignment padding
    w.write_all(&vocab_blob).map_err(|e| e.to_string())?;
    if pad_len > 0 {
        w.write_all(&[0u8; 8][..pad_len])
            .map_err(|e| e.to_string())?;
    }

    // Aligned u32 tables
    for &v in &vocab_offsets {
        w.write_all(&v.to_le_bytes()).map_err(|e| e.to_string())?;
    }
    for &v in &vocab_hash {
        w.write_all(&v.to_le_bytes()).map_err(|e| e.to_string())?;
    }
    for &c in &dense_uni {
        w.write_all(&c.to_le_bytes()).map_err(|e| e.to_string())?;
    }
    for &d in &dense_bi_denom {
        w.write_all(&d.to_le_bytes()).map_err(|e| e.to_string())?;
    }
    for &off in &bi_offsets {
        w.write_all(&off.to_le_bytes()).map_err(|e| e.to_string())?;
    }
    for &off in &td_offsets {
        w.write_all(&off.to_le_bytes()).map_err(|e| e.to_string())?;
    }
    for &off in &tri_offsets {
        w.write_all(&off.to_le_bytes()).map_err(|e| e.to_string())?;
    }

    if compact_u16 {
        for &(_, _, c) in &sorted_bi {
            w.write_all(&c.to_le_bytes()).map_err(|e| e.to_string())?;
        }
        for &(_, _, d) in &sorted_td {
            w.write_all(&d.to_le_bytes()).map_err(|e| e.to_string())?;
        }
        for &(_, w1, w2, _) in &sorted_tri {
            let packed: u32 = (w1 << 16) | w2;
            w.write_all(&packed.to_le_bytes())
                .map_err(|e| e.to_string())?;
        }
        for &(_, _, _, c) in &sorted_tri {
            w.write_all(&c.to_le_bytes()).map_err(|e| e.to_string())?;
        }
        for &(_, w2, _) in &sorted_bi {
            w.write_all(&(w2 as u16).to_le_bytes())
                .map_err(|e| e.to_string())?;
        }
        for &(_, w1, _) in &sorted_td {
            w.write_all(&(w1 as u16).to_le_bytes())
                .map_err(|e| e.to_string())?;
        }
    } else {
        for &(_, w2, c) in &sorted_bi {
            w.write_all(&w2.to_le_bytes()).map_err(|e| e.to_string())?;
            w.write_all(&c.to_le_bytes()).map_err(|e| e.to_string())?;
        }
        for &(_, w1, d) in &sorted_td {
            w.write_all(&w1.to_le_bytes()).map_err(|e| e.to_string())?;
            w.write_all(&d.to_le_bytes()).map_err(|e| e.to_string())?;
        }
        for &(_, w1, w2, c) in &sorted_tri {
            w.write_all(&w1.to_le_bytes()).map_err(|e| e.to_string())?;
            w.write_all(&w2.to_le_bytes()).map_err(|e| e.to_string())?;
            w.write_all(&c.to_le_bytes()).map_err(|e| e.to_string())?;
        }
    }

    w.flush().map_err(|e| e.to_string())?;
    Ok(())
}

/// Upgrade a `ZIME3G01` or `ZIME3G02` model file on disk into zero-heap `ZIME3G03` format.
pub fn convert_to_v3(src: &Path, dst: &Path) -> Result<(usize, usize, usize, bool), String> {
    let mut head = [0u8; 8];
    {
        let mut f = File::open(src)
            .map_err(|e| format!("无法打开源模型 {}: {}", src.display(), e))?;
        f.read_exact(&mut head).map_err(|e| e.to_string())?;
    }

    if &head == BIN_MAGIC_V3 {
        return Err("已经是 ZIME3G03 格式".to_string());
    } else if &head == BIN_MAGIC_V1 {
        let file = File::open(src)
            .map_err(|e| format!("无法打开源模型 {}: {}", src.display(), e))?;
        let mut r = BufReader::with_capacity(1 << 20, file);
        let mut magic = [0u8; 8];
        r.read_exact(&mut magic).map_err(|e| e.to_string())?;

        let total_tokens = read_u64(&mut r)?;
        let vocab_len = read_u32(&mut r)? as usize;
        let bigram_len = read_u32(&mut r)? as usize;
        let trigram_len = read_u32(&mut r)? as usize;
        let bi_denom_len = read_u32(&mut r)? as usize;
        let tri_denom_len = read_u32(&mut r)? as usize;

        let mut vocab = Vec::with_capacity(vocab_len);
        let mut unigram = Vec::with_capacity(vocab_len);
        let mut str_buf = Vec::with_capacity(64);
        for _ in 0..vocab_len {
            let slen = read_u16(&mut r)? as usize;
            str_buf.resize(slen, 0);
            r.read_exact(&mut str_buf).map_err(|e| e.to_string())?;
            let tok = String::from_utf8(str_buf.clone()).map_err(|e| e.to_string())?;
            let c = read_u32(&mut r)?;
            vocab.push(tok);
            unigram.push(c);
        }
        let mut bi_denoms = Vec::with_capacity(bi_denom_len);
        for _ in 0..bi_denom_len {
            bi_denoms.push((read_u32(&mut r)?, read_u32(&mut r)?));
        }
        let mut tri_denoms = Vec::with_capacity(tri_denom_len);
        for _ in 0..tri_denom_len {
            tri_denoms.push((read_u32(&mut r)?, read_u32(&mut r)?, read_u32(&mut r)?));
        }
        let mut bigrams = Vec::with_capacity(bigram_len);
        for _ in 0..bigram_len {
            bigrams.push((read_u32(&mut r)?, read_u32(&mut r)?, read_u32(&mut r)?));
        }
        let mut trigrams = Vec::with_capacity(trigram_len);
        for _ in 0..trigram_len {
            trigrams.push((
                read_u32(&mut r)?,
                read_u32(&mut r)?,
                read_u32(&mut r)?,
                read_u32(&mut r)?,
            ));
        }
        save_binary(
            dst,
            &vocab,
            &unigram,
            &bigrams,
            &trigrams,
            total_tokens,
            &bi_denoms,
            &tri_denoms,
        )?;
        return Ok((
            vocab_len,
            bigram_len,
            trigram_len,
            vocab_len <= u16::MAX as usize,
        ));
    } else if &head == BIN_MAGIC_V2 {
        let mmap = MmapFile::open_readonly(src)?;
        let bytes = mmap.as_bytes();
        if bytes.len() < 64 {
            return Err("ZIME3G02 文件过短".to_string());
        }
        let total_tokens = u64::from_le_bytes(bytes[8..16].try_into().unwrap());
        let vocab_len = u32::from_le_bytes(bytes[16..20].try_into().unwrap()) as usize;
        let bigram_len = u32::from_le_bytes(bytes[20..24].try_into().unwrap()) as usize;
        let trigram_len = u32::from_le_bytes(bytes[24..28].try_into().unwrap()) as usize;
        let tri_denom_len = u32::from_le_bytes(bytes[28..32].try_into().unwrap()) as usize;
        let tables_offset = u64::from_le_bytes(bytes[32..40].try_into().unwrap()) as usize;

        let mut vocab = Vec::with_capacity(vocab_len);
        let mut cursor = 64usize;
        for _ in 0..vocab_len {
            let slen = u16::from_le_bytes([bytes[cursor], bytes[cursor + 1]]) as usize;
            cursor += 2;
            let tok = std::str::from_utf8(&bytes[cursor..cursor + slen])
                .map_err(|e| e.to_string())?
                .to_string();
            cursor += slen;
            vocab.push(tok);
        }

        let mut off = tables_offset;
        let unigram = mmap.u32_slice(off, vocab_len)?.to_vec();
        off += vocab_len * 4;
        let dense_bi_denom = mmap.u32_slice(off, vocab_len)?;
        let bi_denoms: Vec<(u32, u32)> = dense_bi_denom
            .iter()
            .enumerate()
            .filter(|&(_, &d)| d > 0)
            .map(|(i, &d)| (i as u32, d))
            .collect();
        off += vocab_len * 4;
        let bi_offsets = mmap.u32_slice(off, vocab_len + 1)?;
        off += (vocab_len + 1) * 4;
        let bi_raw = mmap.u32_slice(off, bigram_len * 2)?;
        off += bigram_len * 2 * 4;
        let td_offsets = mmap.u32_slice(off, vocab_len + 1)?;
        off += (vocab_len + 1) * 4;
        let td_raw = mmap.u32_slice(off, tri_denom_len * 2)?;
        off += tri_denom_len * 2 * 4;
        let tri_offsets = mmap.u32_slice(off, vocab_len + 1)?;
        off += (vocab_len + 1) * 4;
        let tri_raw = mmap.u32_slice(off, trigram_len * 3)?;

        let mut bigrams = Vec::with_capacity(bigram_len);
        for w1 in 0..vocab_len {
            let lo = bi_offsets[w1] as usize;
            let hi = bi_offsets[w1 + 1] as usize;
            for pos in lo..hi {
                bigrams.push((w1 as u32, bi_raw[pos * 2], bi_raw[pos * 2 + 1]));
            }
        }
        let mut tri_denoms = Vec::with_capacity(tri_denom_len);
        for w0 in 0..vocab_len {
            let lo = td_offsets[w0] as usize;
            let hi = td_offsets[w0 + 1] as usize;
            for pos in lo..hi {
                tri_denoms.push((w0 as u32, td_raw[pos * 2], td_raw[pos * 2 + 1]));
            }
        }
        let mut trigrams = Vec::with_capacity(trigram_len);
        for w0 in 0..vocab_len {
            let lo = tri_offsets[w0] as usize;
            let hi = tri_offsets[w0 + 1] as usize;
            for pos in lo..hi {
                let b = pos * 3;
                trigrams.push((w0 as u32, tri_raw[b], tri_raw[b + 1], tri_raw[b + 2]));
            }
        }

        save_binary(
            dst,
            &vocab,
            &unigram,
            &bigrams,
            &trigrams,
            total_tokens,
            &bi_denoms,
            &tri_denoms,
        )?;
        return Ok((
            vocab_len,
            bigram_len,
            trigram_len,
            vocab_len <= u16::MAX as usize,
        ));
    }

    Err(format!("未知模型文件头: {}", src.display()))
}
