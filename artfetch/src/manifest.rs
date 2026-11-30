use crate::family::cluster_manifest_families;
use crate::http::{now_utc_rfc3339, verify_image_file};
use crate::model::{IngestManifest, Observation, PageKey, RawBlob, RawReceipt};
use crate::safe_path::join_rel_under;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashSet};
use std::io::Write;
use std::path::{Path, PathBuf};

pub const INGEST_SCHEMA: &str = "artfetch.ingest/v1";
pub const FAMILY_ALGO_V1: &str = "artfetch.family/multiscale-v1";

pub fn empty_manifest(parent_snapshot_id: Option<String>) -> IngestManifest {
    let mut m = IngestManifest {
        schema: INGEST_SCHEMA.to_string(),
        snapshot_id: String::new(),
        parent_snapshot_id,
        family_algorithm: FAMILY_ALGO_V1.to_string(),
        observations: BTreeMap::new(),
        blobs: BTreeMap::new(),
        families: BTreeMap::new(),
        edges: Vec::new(),
    };
    m.snapshot_id = compute_snapshot_id(&m);
    m
}

pub fn compute_snapshot_id(manifest: &IngestManifest) -> String {
    let mut copy = manifest.clone();
    copy.snapshot_id.clear();
    let canonical = serde_json::to_vec(&copy).expect("IngestManifest serializable");
    hex::encode(Sha256::digest(&canonical))
}

pub fn load_manifest(path: &Path) -> Result<IngestManifest, String> {
    let raw = std::fs::read_to_string(path)
        .map_err(|e| format!("failed reading manifest {}: {e}", path.display()))?;
    let m: IngestManifest = serde_json::from_str(&raw)
        .map_err(|e| format!("invalid manifest JSON {}: {e}", path.display()))?;
    if m.schema != INGEST_SCHEMA {
        return Err(format!(
            "unsupported manifest schema {:?}; expected {:?}",
            m.schema, INGEST_SCHEMA
        ));
    }
    Ok(m)
}

pub fn write_manifest_atomic(path: &Path, manifest: &mut IngestManifest) -> Result<String, String> {
    manifest.schema = INGEST_SCHEMA.to_string();
    manifest.snapshot_id = compute_snapshot_id(manifest);
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("mkdir {} failed: {e}", parent.display()))?;
    }
    let payload = serde_json::to_string_pretty(manifest)
        .map_err(|e| format!("serialize manifest failed: {e}"))?
        + "\n";
    let file_sha = hex::encode(Sha256::digest(payload.as_bytes()));
    let tmp_name = format!(
        ".{}.{}.tmp",
        path.file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("INGEST_MANIFEST.json"),
        std::process::id()
    );
    let tmp_path = path.with_file_name(tmp_name);
    {
        let mut f = std::fs::File::create(&tmp_path)
            .map_err(|e| format!("create {} failed: {e}", tmp_path.display()))?;
        f.write_all(payload.as_bytes())
            .map_err(|e| format!("write {} failed: {e}", tmp_path.display()))?;
        f.sync_all()
            .map_err(|e| format!("sync {} failed: {e}", tmp_path.display()))?;
    }
    std::fs::rename(&tmp_path, path).map_err(|e| {
        format!(
            "rename {} -> {} failed: {e}",
            tmp_path.display(),
            path.display()
        )
    })?;
    Ok(file_sha)
}

pub fn derive_observation_id(
    page: Option<&PageKey>,
    rendition_key: &str,
    digest_or_fallback: &str,
) -> String {
    let mut h = Sha256::new();
    h.update(b"obs-v1\0");
    if let Some(pk) = page {
        h.update(pk.source_channel.as_bytes());
        h.update(b"\0");
        if let Some(auth) = pk.authority.as_deref() {
            h.update(auth.as_bytes());
        }
        h.update(b"\0");
        h.update(pk.source_post_id.as_bytes());
        h.update(b"\0");
        if let Some(pi) = pk.page_index {
            h.update(pi.to_string().as_bytes());
        }
        h.update(b"\0");
        if let Some(aid) = pk.attachment_id.as_deref() {
            h.update(aid.as_bytes());
        }
    }
    h.update(b"\0");
    h.update(rendition_key.as_bytes());
    h.update(b"\0");
    h.update(digest_or_fallback.as_bytes());
    let full = hex::encode(h.finalize());
    format!("obs_{}", &full[..24])
}

pub fn record_receipt(
    manifest: &mut IngestManifest,
    receipt: &RawReceipt,
    page: Option<PageKey>,
    source_url: Option<String>,
    post_rating: String,
    posted_at_utc: Option<String>,
    reported_md5: Option<String>,
    parent_id: Option<String>,
    batch_id: &str,
) {
    manifest
        .blobs
        .entry(receipt.blob.raw_sha256.clone())
        .or_insert_with(|| receipt.blob.clone());

    let obs = Observation {
        observation_id: receipt.observation_id.clone(),
        page,
        rendition_key: "original".to_string(),
        source_url,
        original_page: None,
        post_rating,
        posted_at_utc,
        fetched_at_utc: receipt.fetched_at_utc.clone(),
        imported_at_utc: receipt.imported_at_utc.clone(),
        raw_sha256: Some(receipt.blob.raw_sha256.clone()),
        reported_md5,
        parent_id,
        batch_id: batch_id.to_string(),
        outcome: if receipt.fetched_at_utc.is_some() {
            "committed".to_string()
        } else {
            "imported".to_string()
        },
    };
    manifest
        .observations
        .insert(receipt.observation_id.clone(), obs);
}

fn collect_local_images(
    root: &Path,
    dir: &Path,
    out: &mut Vec<PathBuf>,
    seen: &mut HashSet<PathBuf>,
) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    let mut sorted: Vec<(PathBuf, std::fs::FileType)> = entries
        .filter_map(|e| e.ok())
        .filter_map(|e| e.file_type().ok().map(|t| (e.path(), t)))
        .collect();
    sorted.sort_by(|a, b| a.0.cmp(&b.0));
    for (p, kind) in sorted {
        let Some(name) = p.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        if name.starts_with('.') {
            continue;
        }
        if kind.is_dir() {
            collect_local_images(root, &p, out, seen);
            continue;
        }
        let ext = p
            .extension()
            .and_then(|s| s.to_str())
            .unwrap_or("")
            .to_ascii_lowercase();
        if !matches!(ext.as_str(), "jpg" | "jpeg" | "png" | "webp" | "bmp") {
            continue;
        }
        let Ok(canon) = p.canonicalize() else {
            continue;
        };
        let is_file = if kind.is_symlink() {
            canon.starts_with(root) && canon.is_file()
        } else {
            kind.is_file()
        };
        if is_file && seen.insert(canon.clone()) {
            out.push(canon);
        }
    }
}

/// Imports local raw images into a content-addressed pool without inventing `fetched_at_utc`.
pub fn ingest_local_dir(
    in_dir: &Path,
    pool_root: &Path,
    batch_id: &str,
) -> Result<IngestManifest, String> {
    if !in_dir.is_dir() {
        return Err(format!("input dir does not exist: {}", in_dir.display()));
    }
    let root = in_dir
        .canonicalize()
        .map_err(|e| format!("canonicalize {} failed: {e}", in_dir.display()))?;
    let mut files = Vec::new();
    let mut seen = HashSet::new();
    collect_local_images(&root, &root, &mut files, &mut seen);

    let manifest_path = pool_root.join("INGEST_MANIFEST.json");
    let mut manifest = if manifest_path.is_file() {
        let prev = load_manifest(&manifest_path)?;
        let parent_id = prev.snapshot_id.clone();
        let mut next = prev;
        next.parent_snapshot_id = Some(parent_id);
        next
    } else {
        empty_manifest(None)
    };

    let imported_at = now_utc_rfc3339();
    for src in files {
        let info = verify_image_file(&src)?;
        let shard = &info.sha256[..2];
        let rel = format!("raw/{shard}/{}.{}", info.sha256, info.ext);
        let dest = join_rel_under(pool_root, Path::new(&rel))?;
        if let Some(parent) = dest.parent() {
            std::fs::create_dir_all(parent)
                .map_err(|e| format!("mkdir {} failed: {e}", parent.display()))?;
        }
        let mut cache_hit = false;
        if dest.is_file() {
            if let Ok(existing) = verify_image_file(&dest)
                && existing.sha256 == info.sha256
            {
                cache_hit = true;
            }
        }
        if !cache_hit {
            let tmp = dest.with_file_name(format!(
                ".{}.{}.tmp",
                dest.file_name().and_then(|s| s.to_str()).unwrap_or("blob"),
                std::process::id()
            ));
            std::fs::copy(&src, &tmp)
                .map_err(|e| format!("copy {} -> {} failed: {e}", src.display(), tmp.display()))?;
            std::fs::rename(&tmp, &dest)
                .map_err(|e| format!("rename {} failed: {e}", dest.display()))?;
        }

        let rel_src = src
            .strip_prefix(&root)
            .unwrap_or(&src)
            .display()
            .to_string();
        let obs_id = derive_observation_id(None, &format!("local:{rel_src}"), &info.sha256);
        let receipt = RawReceipt {
            observation_id: obs_id,
            blob: RawBlob {
                raw_sha256: info.sha256,
                raw_md5: None,
                raw_relpath: rel,
                raw_bytes: info.bytes,
                raw_width: info.width,
                raw_height: info.height,
                raw_format: info.format,
                orientation: info.orientation,
            },
            fetched_at_utc: None,
            imported_at_utc: Some(imported_at.clone()),
            cache_hit,
        };
        record_receipt(
            &mut manifest,
            &receipt,
            None,
            None,
            "unknown".to_string(),
            None,
            None,
            None,
            batch_id,
        );
    }

    cluster_manifest_families(pool_root, &mut manifest)?;
    write_manifest_atomic(&manifest_path, &mut manifest)?;
    Ok(manifest)
}
