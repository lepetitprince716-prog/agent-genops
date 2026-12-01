use crate::family::cluster_manifest_families;
use crate::http::{VerifiedImageInfo, now_utc_rfc3339, oriented_dimensions, verify_image_file};
use crate::model::{
    IngestManifest, Observation, PageKey, RawBlob, RawReceipt, is_canonical_unknown_rating,
    normalize_rating_code,
};
use crate::safe_path::join_rel_under;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashSet};
use std::fs::OpenOptions;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

pub const INGEST_SCHEMA: &str = "artfetch.ingest/v1";
pub const FAMILY_ALGO_V1: &str = "artfetch.family/multiscale-v1";

static MANIFEST_TMP_SEQ: AtomicU64 = AtomicU64::new(1);

/// Exclusive OS-level file lock for serializing read-modify-write updates to a pool manifest.
/// Released automatically by the OS when dropped or if the process terminates abnormally.
pub struct PoolLock {
    _file: std::fs::File,
}

pub fn acquire_pool_lock(pool_root: &Path) -> Result<PoolLock, String> {
    std::fs::create_dir_all(pool_root)
        .map_err(|e| format!("mkdir {} failed: {e}", pool_root.display()))?;
    let lock_path = pool_root.join(".INGEST_MANIFEST.lock");
    let file = OpenOptions::new()
        .create(true)
        .truncate(false)
        .read(true)
        .write(true)
        .open(&lock_path)
        .map_err(|e| format!("open pool lock {} failed: {e}", lock_path.display()))?;
    file.lock()
        .map_err(|e| format!("acquire pool lock {} failed: {e}", lock_path.display()))?;
    Ok(PoolLock { _file: file })
}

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
        blob_warnings: BTreeMap::new(),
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

struct ExactJsonCursor<'a> {
    src: &'a str,
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> ExactJsonCursor<'a> {
    fn new(src: &'a str) -> Self {
        Self {
            src,
            bytes: src.as_bytes(),
            pos: 0,
        }
    }

    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len()
            && matches!(self.bytes[self.pos], b' ' | b'\t' | b'\r' | b'\n')
        {
            self.pos += 1;
        }
    }

    fn peek(&mut self) -> Option<u8> {
        self.skip_ws();
        self.bytes.get(self.pos).copied()
    }

    fn expect_byte(&mut self, want: u8) -> Result<(), String> {
        self.skip_ws();
        match self.bytes.get(self.pos) {
            Some(&b) if b == want => {
                self.pos += 1;
                Ok(())
            }
            _ => Err(format!("expected '{}' at byte {}", want as char, self.pos)),
        }
    }

    fn parse_string(&mut self) -> Result<String, String> {
        self.skip_ws();
        let start = self.pos;
        if self.bytes.get(self.pos) != Some(&b'"') {
            return Err(format!("expected string at byte {}", self.pos));
        }
        self.pos += 1;
        while self.pos < self.bytes.len() {
            match self.bytes[self.pos] {
                b'\\' => {
                    self.pos += 2;
                }
                b'"' => {
                    self.pos += 1;
                    return serde_json::from_str::<String>(&self.src[start..self.pos])
                        .map_err(|e| format!("invalid JSON string token: {e}"));
                }
                _ => {
                    self.pos += 1;
                }
            }
        }
        Err("unterminated JSON string".to_string())
    }

    fn parse_exact_f64(&mut self) -> Result<f64, String> {
        self.skip_ws();
        let start = self.pos;
        while self.pos < self.bytes.len()
            && matches!(
                self.bytes[self.pos],
                b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9'
            )
        {
            self.pos += 1;
        }
        let raw = &self.src[start..self.pos];
        let val = raw
            .parse::<f64>()
            .map_err(|e| format!("invalid exact f64 token {raw:?}: {e}"))?;
        if !val.is_finite() {
            return Err(format!("non-finite f64 token {raw:?}"));
        }
        Ok(val)
    }

    fn skip_value(&mut self, depth: usize) -> Result<(), String> {
        if depth > 128 {
            return Err("JSON nesting depth exceeded".to_string());
        }
        match self.peek() {
            Some(b'"') => {
                let _ = self.parse_string()?;
                Ok(())
            }
            Some(b'{') => {
                self.pos += 1;
                if self.peek() == Some(b'}') {
                    self.pos += 1;
                    return Ok(());
                }
                loop {
                    let _ = self.parse_string()?;
                    self.expect_byte(b':')?;
                    self.skip_value(depth + 1)?;
                    match self.peek() {
                        Some(b',') => self.pos += 1,
                        Some(b'}') => {
                            self.pos += 1;
                            return Ok(());
                        }
                        _ => return Err("malformed JSON object".to_string()),
                    }
                }
            }
            Some(b'[') => {
                self.pos += 1;
                if self.peek() == Some(b']') {
                    self.pos += 1;
                    return Ok(());
                }
                loop {
                    self.skip_value(depth + 1)?;
                    match self.peek() {
                        Some(b',') => self.pos += 1,
                        Some(b']') => {
                            self.pos += 1;
                            return Ok(());
                        }
                        _ => return Err("malformed JSON array".to_string()),
                    }
                }
            }
            Some(b't') => {
                if self.src[self.pos..].starts_with("true") {
                    self.pos += 4;
                    Ok(())
                } else {
                    Err("invalid JSON literal".to_string())
                }
            }
            Some(b'f') => {
                if self.src[self.pos..].starts_with("false") {
                    self.pos += 5;
                    Ok(())
                } else {
                    Err("invalid JSON literal".to_string())
                }
            }
            Some(b'n') => {
                if self.src[self.pos..].starts_with("null") {
                    self.pos += 4;
                    Ok(())
                } else {
                    Err("invalid JSON literal".to_string())
                }
            }
            Some(b'-' | b'0'..=b'9') => {
                while self.pos < self.bytes.len()
                    && matches!(
                        self.bytes[self.pos],
                        b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9'
                    )
                {
                    self.pos += 1;
                }
                Ok(())
            }
            _ => Err(format!("unexpected JSON token at byte {}", self.pos)),
        }
    }

    fn parse_fit_floats(&mut self) -> Result<Option<ExactFitFloats>, String> {
        if self.peek() == Some(b'n') {
            self.skip_value(0)?;
            return Ok(None);
        }
        self.expect_byte(b'{')?;
        let mut scale = None;
        let mut tx = None;
        let mut ty = None;
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Ok(Some((scale, tx, ty)));
        }
        loop {
            let key = self.parse_string()?;
            self.expect_byte(b':')?;
            match key.as_str() {
                "scale" => scale = Some(self.parse_exact_f64()?),
                "tx" => tx = Some(self.parse_exact_f64()?),
                "ty" => ty = Some(self.parse_exact_f64()?),
                _ => self.skip_value(1)?,
            }
            match self.peek() {
                Some(b',') => self.pos += 1,
                Some(b'}') => {
                    self.pos += 1;
                    return Ok(Some((scale, tx, ty)));
                }
                _ => return Err("malformed fit JSON object".to_string()),
            }
        }
    }

    fn parse_evidence_fit(&mut self) -> Result<Option<ExactFitFloats>, String> {
        self.expect_byte(b'{')?;
        let mut fit_vals = None;
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Ok(None);
        }
        loop {
            let key = self.parse_string()?;
            self.expect_byte(b':')?;
            if key == "fit" {
                fit_vals = self.parse_fit_floats()?;
            } else {
                self.skip_value(1)?;
            }
            match self.peek() {
                Some(b',') => self.pos += 1,
                Some(b'}') => {
                    self.pos += 1;
                    return Ok(fit_vals);
                }
                _ => return Err("malformed evidence JSON object".to_string()),
            }
        }
    }

    fn parse_edges_fits(&mut self) -> Result<Vec<Option<ExactFitFloats>>, String> {
        self.expect_byte(b'[')?;
        let mut out = Vec::new();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Ok(out);
        }
        loop {
            self.expect_byte(b'{')?;
            let mut edge_fit = None;
            if self.peek() == Some(b'}') {
                self.pos += 1;
            } else {
                loop {
                    let key = self.parse_string()?;
                    self.expect_byte(b':')?;
                    if key == "evidence" {
                        edge_fit = self.parse_evidence_fit()?;
                    } else {
                        self.skip_value(1)?;
                    }
                    match self.peek() {
                        Some(b',') => self.pos += 1,
                        Some(b'}') => {
                            self.pos += 1;
                            break;
                        }
                        _ => return Err("malformed edge JSON object".to_string()),
                    }
                }
            }
            out.push(edge_fit);
            match self.peek() {
                Some(b',') => self.pos += 1,
                Some(b']') => {
                    self.pos += 1;
                    return Ok(out);
                }
                _ => return Err("malformed edges JSON array".to_string()),
            }
        }
    }
}

type ExactFitFloats = (Option<f64>, Option<f64>, Option<f64>);

/// Restore bit-exact IEEE-754 f64 values on CropFit via Rust stdlib str::parse::<f64>(),
/// avoiding serde_json's default non-roundtrip float parser without altering Cargo.lock.
fn restore_exact_crop_fit_floats(
    bytes: &[u8],
    manifest: &mut IngestManifest,
) -> Result<(), String> {
    if !manifest.edges.iter().any(|e| e.evidence.fit.is_some()) {
        return Ok(());
    }
    let src = std::str::from_utf8(bytes).map_err(|e| format!("manifest UTF-8 error: {e}"))?;
    let mut cur = ExactJsonCursor::new(src);
    cur.expect_byte(b'{')?;
    let mut fits: Option<Vec<Option<ExactFitFloats>>> = None;
    if cur.peek() != Some(b'}') {
        loop {
            let key = cur.parse_string()?;
            cur.expect_byte(b':')?;
            if key == "edges" {
                fits = Some(cur.parse_edges_fits()?);
            } else {
                cur.skip_value(1)?;
            }
            match cur.peek() {
                Some(b',') => cur.pos += 1,
                Some(b'}') => break,
                _ => return Err("malformed manifest JSON object".to_string()),
            }
        }
    }
    if let Some(edge_fits) = fits {
        for (edge, maybe_fit) in manifest.edges.iter_mut().zip(edge_fits) {
            if let (Some(fit), Some((scale, tx, ty))) = (edge.evidence.fit.as_mut(), maybe_fit) {
                if let Some(v) = scale {
                    fit.scale = v;
                }
                if let Some(v) = tx {
                    fit.tx = v;
                }
                if let Some(v) = ty {
                    fit.ty = v;
                }
            }
        }
    }
    Ok(())
}

pub fn parse_manifest_bytes(bytes: &[u8], path: &Path) -> Result<IngestManifest, String> {
    let mut m: IngestManifest = serde_json::from_slice(bytes)
        .map_err(|e| format!("invalid manifest JSON {}: {e}", path.display()))?;
    if m.schema != INGEST_SCHEMA {
        return Err(format!(
            "unsupported manifest schema {:?}; expected {:?}",
            m.schema, INGEST_SCHEMA
        ));
    }
    restore_exact_crop_fit_floats(bytes, &mut m)
        .map_err(|e| format!("exact float parse failed for {}: {e}", path.display()))?;
    Ok(m)
}

pub fn load_manifest(path: &Path) -> Result<IngestManifest, String> {
    let raw = std::fs::read(path)
        .map_err(|e| format!("failed reading manifest {}: {e}", path.display()))?;
    parse_manifest_bytes(&raw, path)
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
    let seq = MANIFEST_TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp_name = format!(
        ".{}.{}.{seq}.tmp",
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

pub struct ReceiptMeta<'a> {
    pub page: Option<PageKey>,
    pub source_url: Option<String>,
    pub post_rating: String,
    pub posted_at_utc: Option<String>,
    pub reported_md5: Option<String>,
    pub parent_id: Option<String>,
    pub batch_id: &'a str,
}

pub fn record_receipt(manifest: &mut IngestManifest, receipt: &RawReceipt, meta: ReceiptMeta<'_>) {
    let ReceiptMeta {
        page,
        source_url,
        post_rating,
        posted_at_utc,
        reported_md5,
        parent_id,
        batch_id,
    } = meta;
    manifest
        .blobs
        .entry(receipt.blob.raw_sha256.clone())
        .or_insert_with(|| receipt.blob.clone());

    // Bind observation identity and rating inheritance strictly to raw_sha256:
    // if an existing observation_id recorded a different blob SHA, keep the prior audit record
    // intact and mint a distinct content-bound observation_id without inheriting the old rating.
    let (target_obs_id, same_sha_prev) = match manifest.observations.get(&receipt.observation_id) {
        Some(existing)
            if existing
                .raw_sha256
                .as_deref()
                .is_some_and(|prev_sha| prev_sha != receipt.blob.raw_sha256) =>
        {
            let content_obs_id = derive_observation_id(
                page.as_ref(),
                &format!("original:{}", receipt.blob.raw_sha256),
                &receipt.observation_id,
            );
            let prev_same = manifest
                .observations
                .get(&content_obs_id)
                .filter(|o| o.raw_sha256.as_deref() == Some(receipt.blob.raw_sha256.as_str()))
                .cloned();
            (content_obs_id, prev_same)
        }
        Some(existing) => (receipt.observation_id.clone(), Some(existing.clone())),
        None => (receipt.observation_id.clone(), None),
    };

    let effective_rating = match same_sha_prev.as_ref() {
        Some(existing)
            if existing.raw_sha256.as_deref() == Some(receipt.blob.raw_sha256.as_str())
                && is_canonical_unknown_rating(&post_rating)
                && normalize_rating_code(&existing.post_rating) != "unknown" =>
        {
            existing.post_rating.clone()
        }
        _ => post_rating,
    };
    let effective_fetched = receipt.fetched_at_utc.clone().or_else(|| {
        same_sha_prev
            .as_ref()
            .and_then(|p| p.fetched_at_utc.clone())
    });
    let effective_imported = receipt.imported_at_utc.clone().or_else(|| {
        same_sha_prev
            .as_ref()
            .and_then(|p| p.imported_at_utc.clone())
    });
    let effective_page = page.or_else(|| same_sha_prev.as_ref().and_then(|p| p.page.clone()));
    let effective_source_url =
        source_url.or_else(|| same_sha_prev.as_ref().and_then(|p| p.source_url.clone()));
    let effective_original_page = same_sha_prev.as_ref().and_then(|p| p.original_page.clone());
    let effective_posted =
        posted_at_utc.or_else(|| same_sha_prev.as_ref().and_then(|p| p.posted_at_utc.clone()));
    let effective_md5 =
        reported_md5.or_else(|| same_sha_prev.as_ref().and_then(|p| p.reported_md5.clone()));
    let effective_parent =
        parent_id.or_else(|| same_sha_prev.as_ref().and_then(|p| p.parent_id.clone()));

    let obs = Observation {
        observation_id: target_obs_id.clone(),
        page: effective_page,
        rendition_key: "original".to_string(),
        source_url: effective_source_url,
        original_page: effective_original_page,
        post_rating: effective_rating,
        posted_at_utc: effective_posted,
        fetched_at_utc: effective_fetched.clone(),
        imported_at_utc: effective_imported,
        raw_sha256: Some(receipt.blob.raw_sha256.clone()),
        reported_md5: effective_md5,
        parent_id: effective_parent,
        batch_id: batch_id.to_string(),
        outcome: if effective_fetched.is_some() {
            "committed".to_string()
        } else {
            "imported".to_string()
        },
    };
    manifest.observations.insert(target_obs_id, obs);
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

    // Verify all incoming files before mutating the pool so corrupt inputs or decode bombs
    // never leave orphaned blobs on disk.
    let mut verified_inputs: Vec<(PathBuf, VerifiedImageInfo)> = Vec::with_capacity(files.len());
    for src in files {
        let info = verify_image_file(&src)?;
        verified_inputs.push((src, info));
    }

    let _pool_lock = acquire_pool_lock(pool_root)?;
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
    let mut new_shas = HashSet::new();
    for (src, info) in verified_inputs {
        let shard = &info.sha256[..2];
        let rel = format!("raw/{shard}/{}.{}", info.sha256, info.ext);
        let dest = join_rel_under(pool_root, Path::new(&rel))?;
        if let Some(parent) = dest.parent() {
            std::fs::create_dir_all(parent)
                .map_err(|e| format!("mkdir {} failed: {e}", parent.display()))?;
        }
        let mut cache_hit = false;
        if dest.is_file()
            && let Ok(existing) = verify_image_file(&dest)
            && existing.sha256 == info.sha256
        {
            cache_hit = true;
        }
        if !cache_hit {
            let seq = MANIFEST_TMP_SEQ.fetch_add(1, Ordering::Relaxed);
            let tmp = dest.with_file_name(format!(
                ".{}.{}.{seq}.tmp",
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
        new_shas.insert(info.sha256.clone());
        let (disp_w, disp_h) = oriented_dimensions(info.width, info.height, info.orientation);
        let receipt = RawReceipt {
            observation_id: obs_id,
            blob: RawBlob {
                raw_sha256: info.sha256,
                raw_md5: None,
                raw_relpath: rel,
                raw_bytes: info.bytes,
                raw_width: info.width,
                raw_height: info.height,
                display_width: (info.orientation != 1).then_some(disp_w),
                display_height: (info.orientation != 1).then_some(disp_h),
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
            ReceiptMeta {
                page: None,
                source_url: None,
                post_rating: "unknown".to_string(),
                posted_at_utc: None,
                reported_md5: None,
                parent_id: None,
                batch_id,
            },
        );
    }

    cluster_manifest_families(pool_root, &mut manifest)?;
    for sha in &new_shas {
        if let Some(reason) = manifest.blob_warnings.get(sha) {
            return Err(format!(
                "newly ingested blob {sha} failed fingerprinting: {reason}"
            ));
        }
    }
    write_manifest_atomic(&manifest_path, &mut manifest)?;
    Ok(manifest)
}
