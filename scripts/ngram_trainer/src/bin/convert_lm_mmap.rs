use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Instant;
use zime_ngram_trainer::convert_to_v3;

fn default_repo_root() -> PathBuf {
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    if let Some(root) = manifest_dir.parent().and_then(|p| p.parent()) {
        if root.join("dicts").exists() && root.join("ngram").exists() {
            return root.to_path_buf();
        }
    }
    PathBuf::from(".")
}

fn main() {
    let repo_root = default_repo_root();
    let args: Vec<String> = env::args().skip(1).collect();
    let targets: Vec<PathBuf> = if args.is_empty() {
        vec![
            repo_root.join("ngram/zh_trigram.bin"),
            repo_root.join("ngram/zh_char_trigram.bin"),
        ]
    } else {
        args.into_iter().map(PathBuf::from).collect()
    };

    for path in targets {
        if !path.exists() {
            eprintln!("跳过不存在的文件: {}", path.display());
            continue;
        }
        let old_size = fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
        let tmp_path = path.with_extension("bin.v3tmp");
        let t0 = Instant::now();
        match convert_to_v3(&path, &tmp_path) {
            Ok((v, bi, tri, compact_u16)) => {
                let new_size = fs::metadata(&tmp_path).map(|m| m.len()).unwrap_or(0);
                if let Err(e) = fs::rename(&tmp_path, &path) {
                    let _ = fs::remove_file(&path);
                    fs::rename(&tmp_path, &path)
                        .unwrap_or_else(|e2| panic!("替换文件失败 ({} / {})", e, e2));
                }
                println!(
                    "✓ {} 已升级为 ZIME3G03 零堆词表 mmap CSR [{}] ({:.2} s) | vocab={} 2g={} 3g={} | {:.2} MB -> {:.2} MB",
                    path.display(),
                    if compact_u16 { "u16紧凑ID" } else { "u32ID" },
                    t0.elapsed().as_secs_f64(),
                    v,
                    bi,
                    tri,
                    old_size as f64 / (1024.0 * 1024.0),
                    new_size as f64 / (1024.0 * 1024.0),
                );
            }
            Err(e) => {
                let _ = fs::remove_file(&tmp_path);
                println!("跳过 {} ({})", path.display(), e);
            }
        }
    }
}
