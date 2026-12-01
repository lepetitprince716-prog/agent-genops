use crate::decision::LoadedDecisionGate;
use crate::http::{
    MAX_INPUT_IMAGE_BYTES, VerifiedImageInfo, decode_image_file_with_sha,
    oriented_dimensions, read_bounded_image_bytes, verify_and_decode_image_bytes,
    verify_image_file,
};
use crate::manifest::{compute_snapshot_id, parse_manifest_bytes};
use crate::model::{
    EdgeDecision, ImageFreezeEntry, ImageFreezeManifest, RatingPolicy, RatingTier, StageFormat,
    WorkFamily, is_canonical_unknown_rating, is_valid_sha256_hex, normalize_rating_code,
};
use crate::safe_path::{FileName, join_rel_under, parse_export_prefix};
use image::{DynamicImage, GenericImageView, ImageFormat, RgbImage, imageops::FilterType};
use jpeg_encoder::{ColorType, Encoder, SamplingFactor};
use rayon::prelude::*;
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs::OpenOptions;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::LazyLock;
use std::sync::atomic::{AtomicU64, Ordering};

pub const IMAGE_FREEZE_SCHEMA: &str = "artfetch.image_freeze/v1";
pub const MAX_STAGE_FILENAME_BYTES: usize = 255;

static STAGE_TMP_SEQ: AtomicU64 = AtomicU64::new(1);

fn canonical_raw_format(raw_format: &str) -> Option<&'static str> {
    match raw_format.trim().to_ascii_lowercase().as_str() {
        "jpeg" | "jpg" => Some("jpeg"),
        "png" => Some("png"),
        "webp" => Some("webp"),
        "bmp" => Some("bmp"),
        _ => None,
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum StageAction {
    CopyRaw,
    EncodePng { target_wh: (u32, u32) },
    EncodeJpeg95 { target_wh: (u32, u32) },
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StageAssetPlan {
    pub orig_wh: (u32, u32),
    pub staged_wh: (u32, u32),
    pub display_wh: (u32, u32),
    pub source_format: String,
    pub output_ext: String,
    pub action: StageAction,
    pub transform_label: String,
    pub source_orientation: u8,
    pub staged_orientation: u8,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StagedAssetInfo {
    pub orig_wh: (u32, u32),
    pub staged_wh: (u32, u32),
    pub display_wh: (u32, u32),
    pub raw_sha256: String,
    pub staged_sha256: String,
    pub output_ext: String,
    pub transform_label: String,
    pub source_orientation: u8,
    pub staged_orientation: u8,
}

fn compute_resized_wh(orig_wh: (u32, u32), max_edge: Option<u32>) -> ((u32, u32), bool) {
    let Some(cap) = max_edge else {
        return (orig_wh, false);
    };
    let long_edge = orig_wh.0.max(orig_wh.1);
    if cap == 0 || long_edge <= cap {
        return (orig_wh, false);
    }
    let scale = f64::from(cap) / f64::from(long_edge);
    let nw = ((f64::from(orig_wh.0) * scale).round() as u32).max(1);
    let nh = ((f64::from(orig_wh.1) * scale).round() as u32).max(1);
    ((nw, nh), true)
}

fn plan_stage_transform_from_info(
    src_path: &Path,
    info: &VerifiedImageInfo,
    format: StageFormat,
    max_edge: Option<u32>,
) -> Result<StageAssetPlan, String> {
    let orig_wh = (info.width, info.height);
    let display_wh = oriented_dimensions(info.width, info.height, info.orientation);
    let (staged_wh, needs_resize) = compute_resized_wh(display_wh, max_edge);
    let needs_orient_bake = info.orientation != 1;

    match format {
        StageFormat::Preserve => {
            if needs_resize {
                return Err(format!(
                    "transform_required: {} ({}x{}) exceeds max_edge {:?}",
                    src_path.display(),
                    display_wh.0,
                    display_wh.1,
                    max_edge
                ));
            }
            Ok(StageAssetPlan {
                orig_wh,
                staged_wh: orig_wh,
                display_wh,
                source_format: info.format.clone(),
                output_ext: info.ext.clone(),
                action: StageAction::CopyRaw,
                transform_label: "raw_copy".to_string(),
                source_orientation: info.orientation,
                staged_orientation: info.orientation,
            })
        }
        StageFormat::Lossless => {
            if !needs_resize
                && !needs_orient_bake
                && matches!(info.format.as_str(), "jpeg" | "png" | "webp" | "bmp")
            {
                return Ok(StageAssetPlan {
                    orig_wh,
                    staged_wh: orig_wh,
                    display_wh,
                    source_format: info.format.clone(),
                    output_ext: info.ext.clone(),
                    action: StageAction::CopyRaw,
                    transform_label: "raw_copy".to_string(),
                    source_orientation: info.orientation,
                    staged_orientation: info.orientation,
                });
            }
            let transform_label = match (needs_orient_bake, needs_resize) {
                (true, true) => format!(
                    "bake_exif_orient_{}+resize_lanczos3_png:{}x{}",
                    info.orientation, staged_wh.0, staged_wh.1
                ),
                (true, false) => format!("bake_exif_orient_{}_png", info.orientation),
                (false, true) => format!("resize_lanczos3_png:{}x{}", staged_wh.0, staged_wh.1),
                (false, false) => "transcode_png".to_string(),
            };
            Ok(StageAssetPlan {
                orig_wh,
                staged_wh,
                display_wh: staged_wh,
                source_format: info.format.clone(),
                output_ext: "png".to_string(),
                action: StageAction::EncodePng {
                    target_wh: staged_wh,
                },
                transform_label,
                source_orientation: info.orientation,
                staged_orientation: 1,
            })
        }
        StageFormat::Jpeg95 => {
            if info.format == "jpeg" {
                if needs_resize || needs_orient_bake {
                    return Err(format!(
                        "would_reencode_jpeg: {} requires transform (resize={}, exif_orientation={}); use --stage-format lossless to emit lossless PNG instead of double-JPEG",
                        src_path.display(),
                        needs_resize,
                        info.orientation
                    ));
                }
                return Ok(StageAssetPlan {
                    orig_wh,
                    staged_wh: orig_wh,
                    display_wh,
                    source_format: info.format.clone(),
                    output_ext: "jpg".to_string(),
                    action: StageAction::CopyRaw,
                    transform_label: "raw_copy".to_string(),
                    source_orientation: info.orientation,
                    staged_orientation: info.orientation,
                });
            }
            if info.format == "webp" {
                return Err(format!(
                    "would_reencode_jpeg: refusing lossy jpeg95 transcode from webp {}",
                    src_path.display()
                ));
            }
            let transform_label = match (needs_orient_bake, needs_resize) {
                (true, true) => format!(
                    "bake_exif_orient_{}+resize_lanczos3_jpeg95_444:{}x{}",
                    info.orientation, staged_wh.0, staged_wh.1
                ),
                (true, false) => format!("bake_exif_orient_{}_jpeg95_444", info.orientation),
                (false, true) => {
                    format!("resize_lanczos3_jpeg95_444:{}x{}", staged_wh.0, staged_wh.1)
                }
                (false, false) => "encode_jpeg95_444".to_string(),
            };
            Ok(StageAssetPlan {
                orig_wh,
                staged_wh,
                display_wh: staged_wh,
                source_format: info.format.clone(),
                output_ext: "jpg".to_string(),
                action: StageAction::EncodeJpeg95 {
                    target_wh: staged_wh,
                },
                transform_label,
                source_orientation: info.orientation,
                staged_orientation: 1,
            })
        }
    }
}

pub fn plan_stage_transform(
    src_path: &Path,
    format: StageFormat,
    max_edge: Option<u32>,
) -> Result<StageAssetPlan, String> {
    let info = verify_image_file(src_path)?;
    plan_stage_transform_from_info(src_path, &info, format, max_edge)
}

fn write_exclusive_file(dest: &Path, bytes: &[u8]) -> Result<(), String> {
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(dest)
        .map_err(|e| {
            format!(
                "exclusive create {} failed (collision or existing file): {e}",
                dest.display()
            )
        })?;
    f.write_all(bytes)
        .map_err(|e| format!("write {} failed: {e}", dest.display()))?;
    f.sync_all()
        .map_err(|e| format!("sync {} failed: {e}", dest.display()))?;
    Ok(())
}

pub fn write_stage_asset(
    src_path: &Path,
    dest_dir: &Path,
    stem: &str,
    format: StageFormat,
    max_edge: Option<u32>,
) -> Result<StagedAssetInfo, String> {
    let checked_stem = parse_export_prefix(stem)?;
    // Single bounded read + single decode eliminates TOCTOU and redundant pixel buffers.
    let raw_bytes = read_bounded_image_bytes(src_path, MAX_INPUT_IMAGE_BYTES)?;
    let (info, decoded) = verify_and_decode_image_bytes(&raw_bytes, true)?;
    let plan = plan_stage_transform_from_info(src_path, &info, format, max_edge)?;
    let out_name = format!("{}.{}", checked_stem.as_str(), plan.output_ext);
    if out_name.len() > MAX_STAGE_FILENAME_BYTES {
        return Err(format!(
            "staged filename {:?} ({} bytes) exceeds {MAX_STAGE_FILENAME_BYTES}-byte filesystem limit",
            out_name,
            out_name.len()
        ));
    }
    let dest = FileName::parse(&out_name)?.path_in(dest_dir)?;

    let (decoded_img, decode_permit) = decoded.into_parts();
    let staged_sha = match plan.action {
        StageAction::CopyRaw => {
            drop(decoded_img);
            drop(decode_permit);
            let digest = info.sha256.clone();
            write_exclusive_file(&dest, &raw_bytes)?;
            digest
        }
        StageAction::EncodePng { target_wh } => {
            let out_img = if decoded_img.dimensions() != target_wh {
                let resized =
                    decoded_img.resize_exact(target_wh.0, target_wh.1, FilterType::Lanczos3);
                drop(decoded_img);
                resized
            } else {
                decoded_img
            };
            let mut buf = std::io::Cursor::new(Vec::new());
            out_img
                .write_to(&mut buf, ImageFormat::Png)
                .map_err(|e| format!("PNG encode failed: {e}"))?;
            drop(out_img);
            drop(decode_permit);
            let bytes = buf.into_inner();
            let digest = hex::encode(Sha256::digest(&bytes));
            write_exclusive_file(&dest, &bytes)?;
            digest
        }
        StageAction::EncodeJpeg95 { target_wh } => {
            let rgb = flatten_to_white_rgb(decoded_img);
            let final_rgb = if rgb.dimensions() != target_wh {
                let resized =
                    image::imageops::resize(&rgb, target_wh.0, target_wh.1, FilterType::Lanczos3);
                drop(rgb);
                resized
            } else {
                rgb
            };
            let (w, h) = final_rgb.dimensions();
            if w > u32::from(u16::MAX) || h > u32::from(u16::MAX) {
                return Err("image dimensions exceed JPEG u16 limit".to_string());
            }
            let mut encoded = Vec::with_capacity((w as usize) * (h as usize) / 2);
            let mut enc = Encoder::new(&mut encoded, 95);
            enc.set_sampling_factor(SamplingFactor::R_4_4_4);
            enc.encode(final_rgb.as_raw(), w as u16, h as u16, ColorType::Rgb)
                .map_err(|e| format!("JPEG95 encode failed: {e}"))?;
            drop(final_rgb);
            drop(decode_permit);
            let digest = hex::encode(Sha256::digest(&encoded));
            write_exclusive_file(&dest, &encoded)?;
            digest
        }
    };

    Ok(StagedAssetInfo {
        orig_wh: plan.orig_wh,
        staged_wh: plan.staged_wh,
        display_wh: plan.display_wh,
        raw_sha256: info.sha256,
        staged_sha256: staged_sha,
        output_ext: plan.output_ext,
        transform_label: plan.transform_label,
        source_orientation: plan.source_orientation,
        staged_orientation: plan.staged_orientation,
    })
}

struct StrUnionFind {
    parent: HashMap<String, String>,
}

impl StrUnionFind {
    fn new() -> Self {
        Self {
            parent: HashMap::new(),
        }
    }

    fn ensure(&mut self, key: &str) {
        if !self.parent.contains_key(key) {
            self.parent.insert(key.to_string(), key.to_string());
        }
    }

    fn find(&mut self, key: &str) -> String {
        self.ensure(key);
        let mut cur = key.to_string();
        while let Some(p) = self.parent.get(&cur) {
            if p == &cur {
                break;
            }
            cur = p.clone();
        }
        let root = cur;
        let mut node = key.to_string();
        while let Some(p) = self.parent.get(&node).cloned() {
            if p == root {
                break;
            }
            self.parent.insert(node, root.clone());
            node = p;
        }
        root
    }

    fn union(&mut self, a: &str, b: &str) {
        let ra = self.find(a);
        let rb = self.find(b);
        if ra != rb {
            if ra < rb {
                self.parent.insert(rb, ra);
            } else {
                self.parent.insert(ra, rb);
            }
        }
    }
}

fn verify_staged_directory_readback(
    staging_dir: &Path,
    entries: &[ImageFreezeEntry],
) -> Result<(), String> {
    let mut expected_by_split: HashMap<&str, HashMap<&str, &str>> = HashMap::new();
    expected_by_split.insert("train", HashMap::new());
    expected_by_split.insert("holdout", HashMap::new());
    for ent in entries {
        let split_map = expected_by_split
            .get_mut(ent.split.as_str())
            .ok_or_else(|| format!("unexpected split '{}' during readback check", ent.split))?;
        if split_map
            .insert(ent.image_relpath.as_str(), ent.image_sha256.as_str())
            .is_some()
        {
            return Err(format!(
                "duplicate staged filename {}/{} during readback check",
                ent.split, ent.image_relpath
            ));
        }
    }

    for split in ["train", "holdout"] {
        let split_dir = staging_dir.join(split);
        let expected = &expected_by_split[split];
        let mut actual_names: HashSet<String> = HashSet::new();
        for dir_entry in std::fs::read_dir(&split_dir)
            .map_err(|e| format!("readback readdir {} failed: {e}", split_dir.display()))?
        {
            let de = dir_entry.map_err(|e| format!("readback entry error: {e}"))?;
            let ft = de
                .file_type()
                .map_err(|e| format!("readback filetype error: {e}"))?;
            if !ft.is_file() {
                return Err(format!(
                    "readback found non-regular file in {split}: {}",
                    de.path().display()
                ));
            }
            let fname = de
                .file_name()
                .into_string()
                .map_err(|_| format!("non-UTF8 filename in {split}"))?;
            if !expected.contains_key(fname.as_str()) {
                return Err(format!(
                    "readback found unexpected file {split}/{fname} not in image_freeze.json"
                ));
            }
            actual_names.insert(fname);
        }
        if actual_names.len() != expected.len() {
            return Err(format!(
                "readback file count mismatch in {split}: disk has {}, manifest expects {}",
                actual_names.len(),
                expected.len()
            ));
        }
        for (&rel, &expected_sha) in expected {
            let p = split_dir.join(rel);
            let disk_bytes = std::fs::read(&p)
                .map_err(|e| format!("readback read {} failed: {e}", p.display()))?;
            let actual_sha = hex::encode(Sha256::digest(&disk_bytes));
            if actual_sha != expected_sha {
                return Err(format!(
                    "readback SHA-256 mismatch for {split}/{rel}: manifest has {expected_sha}, disk has {actual_sha}"
                ));
            }
        }
    }
    Ok(())
}

#[derive(Debug, Clone, Deserialize)]
pub struct SelectionRow {
    pub id: String,
    pub raw_sha256: String,
    pub work_family_id: String,
    pub decision: String,
    pub split: String,
    #[serde(default)]
    pub rating: Option<String>,
    #[serde(default)]
    pub signature_action: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct SelectionPayload {
    pub ingest_snapshot_sha256: String,
    #[serde(default)]
    pub holdout_lock_sha256: Option<String>,
    #[serde(default)]
    pub holdout_lock_path: Option<String>,
    pub approval_ref: String,
    pub entries: Vec<SelectionRow>,
    #[serde(default)]
    pub recurring_elements: Vec<String>,
}

fn reject_symlink_entry(path: &Path, label: &str) -> Result<(), String> {
    if path.as_os_str().is_empty() {
        return Ok(());
    }
    if let Ok(meta) = std::fs::symlink_metadata(path)
        && meta.file_type().is_symlink()
    {
        return Err(format!("refusing symlink for {label}: {}", path.display()));
    }
    Ok(())
}

/// Portable output ID shared by PLAN and RUN so case-insensitive and NFC/NFD filesystems
/// (e.g. macOS APFS, Windows NTFS, Linux ext4) always agree on validity and collision checks.
fn parse_portable_freeze_id(raw: &str) -> Result<String, String> {
    let checked = parse_export_prefix(raw)?;
    let s = checked.as_str();
    if s.ends_with('.') {
        return Err(format!(
            "{s:?} ends with '.'; portable freeze entry IDs may not have trailing dots"
        ));
    }
    if !s
        .bytes()
        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.'))
    {
        return Err(format!(
            "{s:?} contains non-portable or non-ASCII characters; freeze entry IDs must use ASCII [A-Za-z0-9._-]"
        ));
    }
    let upper_stem = s.split('.').next().unwrap_or(s).to_ascii_uppercase();
    if matches!(
        upper_stem.as_str(),
        "CON"
            | "PRN"
            | "AUX"
            | "NUL"
            | "COM1"
            | "COM2"
            | "COM3"
            | "COM4"
            | "COM5"
            | "COM6"
            | "COM7"
            | "COM8"
            | "COM9"
            | "LPT1"
            | "LPT2"
            | "LPT3"
            | "LPT4"
            | "LPT5"
            | "LPT6"
            | "LPT7"
            | "LPT8"
            | "LPT9"
    ) {
        return Err(format!(
            "{s:?} is a reserved OS filename; choose a portable freeze entry ID"
        ));
    }
    Ok(s.to_ascii_lowercase())
}

pub fn execute_freeze(
    manifest_path: &Path,
    selection_path: &Path,
    out_dir: &Path,
    format: StageFormat,
    max_edge: Option<u32>,
    run: bool,
) -> Result<Value, String> {
    let default_sfw = RatingPolicy::resolve(None, false)?;
    execute_freeze_with_policy(
        manifest_path,
        selection_path,
        out_dir,
        format,
        max_edge,
        &default_sfw,
        run,
    )
}

pub fn execute_freeze_with_policy(
    manifest_path: &Path,
    selection_path: &Path,
    out_dir: &Path,
    format: StageFormat,
    max_edge: Option<u32>,
    policy: &RatingPolicy,
    run: bool,
) -> Result<Value, String> {
    reject_symlink_entry(manifest_path, "manifest path")?;
    let pool_root = manifest_path
        .parent()
        .ok_or_else(|| format!("manifest has no parent dir: {}", manifest_path.display()))?;
    let effective_pool_root = if pool_root.as_os_str().is_empty() {
        Path::new(".")
    } else {
        pool_root
    };
    reject_symlink_entry(effective_pool_root, "pool root directory")?;
    reject_symlink_entry(selection_path, "selection path")?;

    // Single-read manifest buffer prevents TOCTOU between JSON parse and file-level SHA check.
    let manifest_bytes = std::fs::read(manifest_path)
        .map_err(|e| format!("failed reading manifest {}: {e}", manifest_path.display()))?;
    let manifest_file_sha = hex::encode(Sha256::digest(&manifest_bytes));
    let manifest = parse_manifest_bytes(&manifest_bytes, manifest_path)?;
    let expected_snap = compute_snapshot_id(&manifest);

    let sel_bytes = std::fs::read(selection_path)
        .map_err(|e| format!("read selection {} failed: {e}", selection_path.display()))?;
    let selection_sha = hex::encode(Sha256::digest(&sel_bytes));
    let sel: SelectionPayload = serde_json::from_slice(&sel_bytes)
        .map_err(|e| format!("invalid selection JSON {}: {e}", selection_path.display()))?;

    if sel.approval_ref.trim().is_empty() {
        return Err("selection.approval_ref must be non-empty before freezing".to_string());
    }
    if sel.ingest_snapshot_sha256 != expected_snap
        && sel.ingest_snapshot_sha256 != manifest_file_sha
    {
        return Err(format!(
            "selection.ingest_snapshot_sha256 ({}) does not match manifest snapshot ({expected_snap})",
            sel.ingest_snapshot_sha256
        ));
    }

    // Validate holdout_lock_sha256 format and verify read-back when holdout_lock_path is provided.
    let holdout_lock_verified: Option<bool> = match (
        sel.holdout_lock_sha256.as_deref(),
        sel.holdout_lock_path.as_deref(),
    ) {
        (None, Some(_)) => {
            return Err(
                "selection.holdout_lock_path requires selection.holdout_lock_sha256".to_string(),
            );
        }
        (Some(lock_sha), lock_path_opt) => {
            if !is_valid_sha256_hex(lock_sha) {
                return Err(format!(
                    "selection.holdout_lock_sha256 ({lock_sha:?}) must be a valid 64-character hex SHA-256"
                ));
            }
            if let Some(lp_str) = lock_path_opt {
                let lp = Path::new(lp_str);
                reject_symlink_entry(lp, "holdout lock path")?;
                let lock_bytes = std::fs::read(lp).map_err(|e| {
                    format!("failed reading holdout_lock_path {}: {e}", lp.display())
                })?;
                let actual_lock_sha = hex::encode(Sha256::digest(&lock_bytes));
                if !actual_lock_sha.eq_ignore_ascii_case(lock_sha) {
                    return Err(format!(
                        "holdout_lock_sha256 mismatch for {}: expected {lock_sha}, disk has {actual_lock_sha}",
                        lp.display()
                    ));
                }
                Some(true)
            } else {
                Some(false)
            }
        }
        (None, None) => None,
    };

    let kept_rows: Vec<&SelectionRow> = sel
        .entries
        .iter()
        .filter(|r| {
            r.decision.eq_ignore_ascii_case("keep") || r.decision.eq_ignore_ascii_case("approve")
        })
        .collect();
    if kept_rows.is_empty() {
        return Err("selection contains zero kept entries".to_string());
    }

    // Validate structural integrity of manifest.blobs, manifest.families, and manifest.edges.
    for (blob_key, blob) in &manifest.blobs {
        if !is_valid_sha256_hex(blob_key) || blob.raw_sha256 != *blob_key {
            return Err(format!(
                "inconsistent manifest: blob map key '{blob_key}' disagrees with raw_sha256 '{}'",
                blob.raw_sha256
            ));
        }
    }
    let mut manifest_family_by_sha: HashMap<&str, (&str, &WorkFamily)> = HashMap::new();
    let mut alias_owner: HashMap<&str, &str> = HashMap::new();
    let mut split_uf = StrUnionFind::new();
    for (wf_key, fam) in &manifest.families {
        if wf_key.trim().is_empty() || fam.work_family_id != *wf_key {
            return Err(format!(
                "inconsistent manifest: family key '{wf_key}' disagrees with work_family_id '{}'",
                fam.work_family_id
            ));
        }
        if fam.members.is_empty() {
            return Err(format!(
                "inconsistent manifest: family '{}' has zero members",
                fam.work_family_id
            ));
        }
        if let Some(lock) = fam.split_lock.as_deref()
            && !matches!(lock, "train" | "holdout")
        {
            return Err(format!(
                "inconsistent manifest: family '{}' has unsupported split_lock '{lock}'",
                fam.work_family_id
            ));
        }
        for alias in &fam.aliases {
            let a = alias.trim();
            if a.is_empty() {
                return Err(format!(
                    "inconsistent manifest: family '{}' contains empty alias",
                    fam.work_family_id
                ));
            }
            if manifest.families.contains_key(a) && a != fam.work_family_id {
                return Err(format!(
                    "inconsistent manifest: alias '{a}' on family '{}' collides with another work_family_id",
                    fam.work_family_id
                ));
            }
            if let Some(prev_owner) = alias_owner.insert(a, fam.work_family_id.as_str()) {
                return Err(format!(
                    "inconsistent manifest: alias '{a}' claimed by multiple families ('{prev_owner}' and '{}')",
                    fam.work_family_id
                ));
            }
        }
        let mut first_member: Option<&str> = None;
        let mut fam_member_shas: HashSet<&str> = HashSet::with_capacity(fam.members.len());
        for mem in &fam.members {
            if !manifest.blobs.contains_key(&mem.raw_sha256) {
                return Err(format!(
                    "inconsistent manifest: family '{}' references unknown blob raw_sha256 {}",
                    fam.work_family_id, mem.raw_sha256
                ));
            }
            if mem.work_family_id != fam.work_family_id {
                return Err(format!(
                    "inconsistent manifest: member {} carries work_family_id '{}' inside family '{}'",
                    mem.raw_sha256, mem.work_family_id, fam.work_family_id
                ));
            }
            if let Some((prev_wf, _)) = manifest_family_by_sha
                .insert(mem.raw_sha256.as_str(), (fam.work_family_id.as_str(), fam))
            {
                return Err(format!(
                    "inconsistent manifest: raw_sha256 {} belongs to multiple families ('{prev_wf}' and '{}')",
                    mem.raw_sha256, fam.work_family_id
                ));
            }
            fam_member_shas.insert(mem.raw_sha256.as_str());
            split_uf.ensure(&mem.raw_sha256);
            if let Some(first) = first_member {
                split_uf.union(first, &mem.raw_sha256);
            } else {
                first_member = Some(mem.raw_sha256.as_str());
            }
        }
        if !fam_member_shas.contains(fam.anchor_sha256.as_str()) {
            return Err(format!(
                "inconsistent manifest: family '{}' anchor_sha256 {} is not a member of that family",
                fam.work_family_id, fam.anchor_sha256
            ));
        }
        if !fam_member_shas.contains(fam.master_sha256.as_str()) {
            return Err(format!(
                "inconsistent manifest: family '{}' master_sha256 {} is not a member of that family",
                fam.work_family_id, fam.master_sha256
            ));
        }
    }

    // Build full-manifest connected components over all Accepted similarity/reviewed edges
    // (including unselected and warned intermediates) to block transitive cross-split leakage (G1),
    // and a second graph including unresolved Review edges so unreviewed links also fail closed.
    let mut non_rejected_uf = StrUnionFind::new();
    for fam in manifest.families.values() {
        let mut first_member: Option<&str> = None;
        for mem in &fam.members {
            non_rejected_uf.ensure(&mem.raw_sha256);
            if let Some(first) = first_member {
                non_rejected_uf.union(first, &mem.raw_sha256);
            } else {
                first_member = Some(mem.raw_sha256.as_str());
            }
        }
    }
    for edge in &manifest.edges {
        if !manifest.blobs.contains_key(&edge.left_sha256)
            || !manifest.blobs.contains_key(&edge.right_sha256)
        {
            return Err(format!(
                "inconsistent manifest: edge ({} <-> {}) references unknown blob SHA",
                edge.left_sha256, edge.right_sha256
            ));
        }
        if edge.decision == EdgeDecision::Accepted {
            split_uf.union(&edge.left_sha256, &edge.right_sha256);
            non_rejected_uf.union(&edge.left_sha256, &edge.right_sha256);
        } else if edge.decision == EdgeDecision::Review {
            non_rejected_uf.union(&edge.left_sha256, &edge.right_sha256);
        }
    }

    // Collect component-level split_lock constraints across both Accepted components
    // and Review-extended components so an unresolved Review edge to a locked split fails closed.
    let mut component_split_locks: HashMap<String, String> = HashMap::new();
    let mut non_rejected_split_locks: HashMap<String, HashSet<String>> = HashMap::new();
    for fam in manifest.families.values() {
        if let Some(lock) = fam.split_lock.as_deref() {
            for mem in &fam.members {
                let comp = split_uf.find(&mem.raw_sha256);
                if let Some(prev_lock) = component_split_locks.get(&comp)
                    && prev_lock != lock
                {
                    return Err(format!(
                        "inconsistent manifest: connected work component has conflicting split_lock values ('{prev_lock}' vs '{lock}')"
                    ));
                }
                component_split_locks.insert(comp, lock.to_string());
                let nr_comp = non_rejected_uf.find(&mem.raw_sha256);
                non_rejected_split_locks
                    .entry(nr_comp)
                    .or_default()
                    .insert(lock.to_string());
            }
        }
    }

    let mut obs_by_sha: HashMap<&str, Vec<(&str, &str)>> = HashMap::new();
    for obs in manifest.observations.values() {
        if let Some(sha) = obs.raw_sha256.as_deref() {
            obs_by_sha
                .entry(sha)
                .or_default()
                .push((obs.observation_id.as_str(), obs.post_rating.as_str()));
        }
    }

    let mut train_shas = HashSet::new();
    let mut holdout_shas = HashSet::new();
    let mut seen_shas_all = HashSet::new();
    let mut train_fams = HashSet::new();
    let mut holdout_fams = HashSet::new();
    let mut seen_ids_ci = HashSet::new();
    let mut auth_family_for_row: Vec<&str> = Vec::with_capacity(kept_rows.len());

    for row in &kept_rows {
        let id_key =
            parse_portable_freeze_id(&row.id).map_err(|e| format!("invalid entry id: {e}"))?;
        if !seen_ids_ci.insert(id_key) {
            return Err(format!(
                "duplicate or case-colliding entry id in selection: {}",
                row.id
            ));
        }
        let Some(blob) = manifest.blobs.get(&row.raw_sha256) else {
            return Err(format!(
                "raw_sha256 not found in manifest: {}",
                row.raw_sha256
            ));
        };
        if let Some(warn) = manifest.blob_warnings.get(&row.raw_sha256) {
            return Err(format!(
                "refusing to freeze unreadable pool blob {} ({}): {warn}",
                row.id, row.raw_sha256
            ));
        }
        // Validate pool blob relative path (refusing symlinks/traversal), disk-verified format/SHA,
        // transform plan, and final output filename byte length identically in both PLAN and RUN.
        let src_path = join_rel_under(effective_pool_root, Path::new(&blob.raw_relpath))?;
        let disk_info = verify_image_file(&src_path)?;
        if disk_info.sha256 != row.raw_sha256 {
            return Err(format!(
                "raw SHA mismatch for {}: manifest has {}, disk has {}",
                row.id, row.raw_sha256, disk_info.sha256
            ));
        }
        if canonical_raw_format(&blob.raw_format) != Some(disk_info.format.as_str()) {
            return Err(format!(
                "manifest raw_format mismatch for {} ({}): manifest has '{}', disk has '{}'",
                row.id, row.raw_sha256, blob.raw_format, disk_info.format
            ));
        }
        let disk_plan = plan_stage_transform_from_info(&src_path, &disk_info, format, max_edge)?;
        let planned_filename = format!("{}.{}", row.id, disk_plan.output_ext);
        if planned_filename.len() > MAX_STAGE_FILENAME_BYTES {
            return Err(format!(
                "invalid entry id: staged filename {:?} ({} bytes) exceeds {MAX_STAGE_FILENAME_BYTES}-byte filesystem limit",
                planned_filename,
                planned_filename.len()
            ));
        }
        if !seen_shas_all.insert(row.raw_sha256.clone()) {
            return Err(format!(
                "duplicate raw_sha256 in selection (split leak or duplicate entry): {}",
                row.raw_sha256
            ));
        }

        let Some(&(auth_wf, fam)) = manifest_family_by_sha.get(row.raw_sha256.as_str()) else {
            return Err(format!(
                "manifest has no authoritative work_family_id for {} ({})",
                row.id, row.raw_sha256
            ));
        };
        let sel_wf = row.work_family_id.trim();
        if sel_wf.is_empty() || (sel_wf != auth_wf && !fam.aliases.iter().any(|a| a == sel_wf)) {
            return Err(format!(
                "work_family_id mismatch for {} ({}): selection has '{}', manifest has '{auth_wf}'",
                row.id, row.raw_sha256, row.work_family_id
            ));
        }
        auth_family_for_row.push(auth_wf);

        // Strict G6 rating verification bound to the blob SHA:
        // Default SFW / Ecchi / MatureOnly reject unknown-only, malformed/empty, unrecognized,
        // forbidden, or zero-observation blobs. Canonical "unknown" is tolerated alongside a
        // qualifying observation for the same SHA (e.g. Danbooru general + Twitter unknown).
        if let Some(sel_rating) = row.rating.as_deref() {
            let norm = normalize_rating_code(sel_rating);
            if !policy.freeze_qualifies_rating(norm) {
                return Err(format!(
                    "rating policy ({}) refused entry {} ({}): selection rating '{}' (normalized '{norm}') is not permitted",
                    policy.tier.as_str(),
                    row.id,
                    row.raw_sha256,
                    sel_rating
                ));
            }
        }
        let obs_list = obs_by_sha
            .get(row.raw_sha256.as_str())
            .map(Vec::as_slice)
            .unwrap_or(&[]);
        let mut has_qualifying_evidence = policy.tier == RatingTier::All;
        for &(oid, raw_rating) in obs_list {
            let norm = normalize_rating_code(raw_rating);
            if norm == "unknown"
                && !is_canonical_unknown_rating(raw_rating)
                && policy.tier != RatingTier::All
            {
                return Err(format!(
                    "rating policy ({}) refused entry {} ({}): observation {} has malformed or unrecognized rating '{}'",
                    policy.tier.as_str(),
                    row.id,
                    row.raw_sha256,
                    oid,
                    raw_rating
                ));
            }
            if policy.freeze_forbids_rating(norm) {
                return Err(format!(
                    "rating policy ({}) refused entry {} ({}): observation {} has forbidden rating '{}' (normalized '{norm}')",
                    policy.tier.as_str(),
                    row.id,
                    row.raw_sha256,
                    oid,
                    raw_rating
                ));
            }
            if policy.freeze_qualifies_rating(norm) {
                has_qualifying_evidence = true;
            }
        }
        if !has_qualifying_evidence {
            return Err(format!(
                "rating policy ({}) refused entry {} ({}): missing qualifying rating evidence bound to raw_sha256 (unverified/unknown observations are not freeze-eligible)",
                policy.tier.as_str(),
                row.id,
                row.raw_sha256
            ));
        }

        let comp = split_uf.find(&row.raw_sha256);
        if let Some(locked_split) = component_split_locks.get(&comp)
            && locked_split != &row.split
        {
            return Err(format!(
                "split_lock violation for {} ({}): work component is locked to '{locked_split}', cannot assign to '{}'",
                row.id, row.raw_sha256, row.split
            ));
        }
        let nr_comp = non_rejected_uf.find(&row.raw_sha256);
        if let Some(nr_locks) = non_rejected_split_locks.get(&nr_comp)
            && let Some(conflict_lock) = nr_locks.iter().find(|l| l.as_str() != row.split.as_str())
        {
            return Err(format!(
                "split_lock violation via unresolved review edge for {} ({}): connected component has '{conflict_lock}' lock; resolve review edge to rejected before assigning to '{}'",
                row.id, row.raw_sha256, row.split
            ));
        }

        match row.split.as_str() {
            "train" => {
                train_shas.insert(row.raw_sha256.clone());
                train_fams.insert(auth_wf.to_string());
            }
            "holdout" => {
                holdout_shas.insert(row.raw_sha256.clone());
                holdout_fams.insert(auth_wf.to_string());
            }
            other => {
                return Err(format!("unsupported split '{other}' for entry {}", row.id));
            }
        }
    }

    if let Some(sha) = train_shas.intersection(&holdout_shas).next() {
        return Err(format!(
            "split leak: raw_sha256 {sha} appears in both train and holdout"
        ));
    }
    if let Some(fam) = train_fams.intersection(&holdout_fams).next() {
        return Err(format!(
            "split leak: work_family_id {fam} appears in both train and holdout"
        ));
    }
    for edge in &manifest.edges {
        if edge.decision != EdgeDecision::Accepted {
            continue;
        }
        let crosses = (train_shas.contains(&edge.left_sha256)
            && holdout_shas.contains(&edge.right_sha256))
            || (train_shas.contains(&edge.right_sha256)
                && holdout_shas.contains(&edge.left_sha256));
        if crosses {
            return Err(format!(
                "split leak: accepted similarity edge ({:?}) connects train and holdout ({} <-> {})",
                edge.reason, edge.left_sha256, edge.right_sha256
            ));
        }
    }
    let mut train_components: HashMap<String, String> = HashMap::new();
    for sha in &train_shas {
        let comp = split_uf.find(sha);
        train_components.entry(comp).or_insert_with(|| sha.clone());
    }
    for sha in &holdout_shas {
        let comp = split_uf.find(sha);
        if let Some(train_sha) = train_components.get(&comp) {
            return Err(format!(
                "split leak: train ({train_sha}) and holdout ({sha}) belong to the same connected work component via manifest families or accepted similarity edges"
            ));
        }
    }
    let mut train_non_rejected: HashMap<String, String> = HashMap::new();
    for sha in &train_shas {
        let comp = non_rejected_uf.find(sha);
        train_non_rejected
            .entry(comp)
            .or_insert_with(|| sha.clone());
    }
    for sha in &holdout_shas {
        let comp = non_rejected_uf.find(sha);
        if let Some(train_sha) = train_non_rejected.get(&comp) {
            return Err(format!(
                "split leak: train ({train_sha}) and holdout ({sha}) are linked by an unresolved review edge; resolve to accepted or rejected before freezing"
            ));
        }
    }

    if !run {
        return Ok(json!({
            "mode": "PLAN",
            "schema": IMAGE_FREEZE_SCHEMA,
            "stage_format": format.as_str(),
            "rating_tier": policy.tier.as_str(),
            "content_rating": policy.content_rating_label(),
            "holdout_lock_verified": holdout_lock_verified,
            "max_edge": max_edge,
            "train_count": train_shas.len(),
            "holdout_count": holdout_shas.len(),
            "out_dir": out_dir.display().to_string(),
        }));
    }

    if std::fs::symlink_metadata(out_dir).is_ok() {
        return Err(format!(
            "freeze output directory already exists (refusing overwrite): {}",
            out_dir.display()
        ));
    }
    let out_parent = out_dir
        .parent()
        .ok_or_else(|| format!("out_dir has no parent: {}", out_dir.display()))?;
    std::fs::create_dir_all(out_parent)
        .map_err(|e| format!("mkdir {} failed: {e}", out_parent.display()))?;
    let seq = STAGE_TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let staging_name = format!(
        ".{}.{}.{seq}.freeze_tmp",
        out_dir
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("version"),
        std::process::id()
    );
    let staging_dir = out_parent.join(staging_name);
    std::fs::create_dir_all(staging_dir.join("train"))
        .map_err(|e| format!("mkdir staging train failed: {e}"))?;
    std::fs::create_dir_all(staging_dir.join("holdout"))
        .map_err(|e| format!("mkdir staging holdout failed: {e}"))?;

    let mut freeze_entries = Vec::with_capacity(kept_rows.len());
    let mut staged_train_shas = HashSet::new();
    let mut staged_holdout_shas = HashSet::new();

    for (row, auth_wf) in kept_rows.iter().zip(auth_family_for_row.iter()) {
        let blob = &manifest.blobs[&row.raw_sha256];
        let src_path = join_rel_under(effective_pool_root, Path::new(&blob.raw_relpath))?;
        let split_dir = staging_dir.join(&row.split);
        let asset = write_stage_asset(&src_path, &split_dir, &row.id, format, max_edge)?;
        if asset.raw_sha256 != row.raw_sha256 {
            return Err(format!(
                "raw SHA mismatch for {}: manifest has {}, disk has {}",
                row.id, row.raw_sha256, asset.raw_sha256
            ));
        }
        if row.split == "train" {
            staged_train_shas.insert(asset.staged_sha256.clone());
        } else {
            staged_holdout_shas.insert(asset.staged_sha256.clone());
        }
        freeze_entries.push(ImageFreezeEntry {
            id: row.id.clone(),
            split: row.split.clone(),
            image_relpath: format!("{}.{}", row.id, asset.output_ext),
            image_sha256: asset.staged_sha256,
            raw_sha256: asset.raw_sha256,
            work_family_id: (*auth_wf).to_string(),
            staged_width: asset.staged_wh.0,
            staged_height: asset.staged_wh.1,
            display_width: Some(asset.display_wh.0),
            display_height: Some(asset.display_wh.1),
            staged_orientation: Some(asset.staged_orientation),
            stage_format: format,
            transform: asset.transform_label,
            source_orientation: Some(asset.source_orientation),
            signature_action: row.signature_action.clone(),
        });
    }

    if let Some(sha) = staged_train_shas.intersection(&staged_holdout_shas).next() {
        return Err(format!(
            "split leak: staged image_sha256 {sha} appears in both train and holdout"
        ));
    }

    // Mandatory post-write read-back check before writing image_freeze.json or publishing out_dir.
    verify_staged_directory_readback(&staging_dir, &freeze_entries)?;

    let freeze_doc = ImageFreezeManifest {
        schema: IMAGE_FREEZE_SCHEMA.to_string(),
        ingest_snapshot_sha256: sel.ingest_snapshot_sha256,
        selection_sha256: selection_sha,
        holdout_lock_sha256: sel.holdout_lock_sha256,
        holdout_lock_verified,
        entries: freeze_entries,
        recurring_elements: sel.recurring_elements,
    };
    let freeze_json = serde_json::to_string_pretty(&freeze_doc)
        .map_err(|e| format!("serialize image_freeze failed: {e}"))?
        + "\n";
    let freeze_path = staging_dir.join("image_freeze.json");
    write_exclusive_file(&freeze_path, freeze_json.as_bytes())?;

    std::fs::rename(&staging_dir, out_dir).map_err(|e| {
        format!(
            "atomic publish {} -> {} failed: {e}",
            staging_dir.display(),
            out_dir.display()
        )
    })?;

    Ok(json!({
        "mode": "RUN",
        "schema": IMAGE_FREEZE_SCHEMA,
        "stage_format": format.as_str(),
        "rating_tier": policy.tier.as_str(),
        "content_rating": policy.content_rating_label(),
        "holdout_lock_verified": holdout_lock_verified,
        "out_dir": out_dir.display().to_string(),
        "image_freeze": out_dir.join("image_freeze.json").display().to_string(),
        "entries": freeze_doc.entries.len(),
    }))
}

static PIXIV_FILENAME_RE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?:^|[^0-9])(\d{7,11})_p(\d+)(?:[^0-9]|$)").expect("valid regex")
});

const SFW_EXPLICIT_MAX: f64 = 0.15;
const SFW_QUESTIONABLE_MAX: f64 = 0.25;

const DEFECT_THRESHOLDS: &[(&str, f64)] = &[
    ("monochrome", 0.50),
    ("greyscale", 0.50),
    ("sketch", 0.45),
    ("lineart", 0.45),
    ("comic", 0.45),
    ("4koma", 0.45),
    ("multiple_views", 0.50),
];

const CENSOR_THRESHOLDS: &[(&str, f64)] = &[("mosaic_censoring", 0.40), ("bar_censoring", 0.40)];

pub fn extract_pixiv_id_from_filename(filename: &str) -> Option<(String, u32)> {
    let cap = PIXIV_FILENAME_RE.captures(filename)?;
    let page = cap[2].parse::<u32>().ok()?;
    Some((cap[1].to_string(), page))
}

pub fn flatten_to_white_rgb(img: DynamicImage) -> RgbImage {
    match img {
        DynamicImage::ImageRgb8(rgb) => rgb,
        DynamicImage::ImageLuma8(luma) => {
            let (w, h) = luma.dimensions();
            let mut rgb = RgbImage::new(w, h);
            for (src_px, dst_px) in luma.pixels().zip(rgb.pixels_mut()) {
                let y = src_px[0];
                dst_px[0] = y;
                dst_px[1] = y;
                dst_px[2] = y;
            }
            rgb
        }
        other => {
            let rgba = other.to_rgba8();
            let (w, h) = rgba.dimensions();
            let mut rgb = RgbImage::new(w, h);
            for (src_px, dst_px) in rgba.pixels().zip(rgb.pixels_mut()) {
                let a = u16::from(src_px[3]);
                let inv = 255u16.saturating_sub(a);
                dst_px[0] = (((u16::from(src_px[0]) * a) + (255 * inv) + 127) / 255) as u8;
                dst_px[1] = (((u16::from(src_px[1]) * a) + (255 * inv) + 127) / 255) as u8;
                dst_px[2] = (((u16::from(src_px[2]) * a) + (255 * inv) + 127) / 255) as u8;
            }
            rgb
        }
    }
}

pub fn compute_dhash64(img: &DynamicImage) -> u64 {
    let small = img
        .grayscale()
        .resize_exact(9, 8, FilterType::Lanczos3)
        .to_luma8();
    let mut bits = 0u64;
    for y in 0..8 {
        for x in 0..8 {
            let left = small.get_pixel(x, y)[0];
            let right = small.get_pixel(x + 1, y)[0];
            bits = (bits << 1) | u64::from(left < right);
        }
    }
    bits
}

pub fn hamming64(a: u64, b: u64) -> u32 {
    (a ^ b).count_ones()
}

#[derive(Debug, Clone)]
pub struct StagedJpegInfo {
    pub orig_wh: (u32, u32),
    pub staged_wh: (u32, u32),
    pub sha256: String,
}

pub fn write_training_jpeg(
    src_path: &Path,
    dest_path: &Path,
    max_edge: u32,
    quality: u8,
) -> Result<StagedJpegInfo, String> {
    write_training_jpeg_checked(src_path, None, dest_path, max_edge, quality)
}

pub fn write_training_jpeg_checked(
    src_path: &Path,
    expected_raw_sha256: Option<&str>,
    dest_path: &Path,
    max_edge: u32,
    quality: u8,
) -> Result<StagedJpegInfo, String> {
    let (decoded, actual_raw_sha) = decode_image_file_with_sha(src_path, true)?;
    if let Some(expected) = expected_raw_sha256
        && !actual_raw_sha.eq_ignore_ascii_case(expected)
    {
        return Err(format!(
            "source image changed on disk before export: {} (expected raw_sha256 {}, got {})",
            src_path.display(),
            expected,
            actual_raw_sha
        ));
    }
    let (decoded_img, _decode_permit) = decoded.into_parts();

    let orig_wh = decoded_img.dimensions();
    let rgb = flatten_to_white_rgb(decoded_img);
    let long_edge = orig_wh.0.max(orig_wh.1);
    let final_rgb = if long_edge > max_edge {
        let scale = f64::from(max_edge) / f64::from(long_edge);
        let nw = ((f64::from(orig_wh.0) * scale).round() as u32).max(1);
        let nh = ((f64::from(orig_wh.1) * scale).round() as u32).max(1);
        let resized = image::imageops::resize(&rgb, nw, nh, FilterType::Lanczos3);
        drop(rgb);
        resized
    } else {
        rgb
    };

    let staged_wh = final_rgb.dimensions();
    if staged_wh.0 > u32::from(u16::MAX) || staged_wh.1 > u32::from(u16::MAX) {
        return Err("image dimensions exceed JPEG u16 limit".to_string());
    }

    let mut encoded = Vec::with_capacity((staged_wh.0 as usize) * (staged_wh.1 as usize) / 2);
    let mut enc = Encoder::new(&mut encoded, quality);
    enc.set_sampling_factor(SamplingFactor::R_4_4_4);
    enc.encode(
        final_rgb.as_raw(),
        staged_wh.0 as u16,
        staged_wh.1 as u16,
        ColorType::Rgb,
    )
    .map_err(|e| format!("JPEG encode failed: {e}"))?;

    let digest = hex::encode(Sha256::digest(&encoded));
    let part_name = format!(
        ".{}.part",
        dest_path
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or("staged.jpg")
    );
    let part_path = dest_path.with_file_name(part_name);
    std::fs::write(&part_path, &encoded)
        .map_err(|e| format!("write {} failed: {e}", part_path.display()))?;
    std::fs::rename(&part_path, dest_path)
        .map_err(|e| format!("rename {} failed: {e}", dest_path.display()))?;

    Ok(StagedJpegInfo {
        orig_wh,
        staged_wh,
        sha256: digest,
    })
}

#[derive(Debug, Clone)]
pub struct LocalCandidate {
    pub path: PathBuf,
    pub raw_sha256: String,
    pub width: u32,
    pub height: u32,
    pub dhash: u64,
    pub pixiv_id: Option<String>,
    pub provenance_urls: Vec<String>,
    pub tagger_rating: Option<BTreeMap<String, f64>>,
    pub merged_paths: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RejectedFile {
    pub path: String,
    pub reasons: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DroppedDuplicate {
    pub path: String,
    pub duplicate_of: String,
    pub hamming_distance: u32,
}

pub fn evaluate_tagger_entry(
    entry: Option<&Value>,
    policy: &RatingPolicy,
    exclude_censored: bool,
    check_completion: bool,
) -> (bool, Vec<String>, Option<BTreeMap<String, f64>>) {
    let Some(obj) = entry else {
        return (false, vec!["tagger_missing_entry".to_string()], None);
    };
    if obj.get("ok").and_then(Value::as_bool) != Some(true) {
        let r = obj
            .get("reason")
            .and_then(Value::as_str)
            .unwrap_or("tagger_not_ok");
        return (false, vec![format!("tagger_failed:{r}")], None);
    }
    let exp = obj
        .pointer("/rating/explicit")
        .and_then(Value::as_f64)
        .unwrap_or(1.0);
    let quest = obj
        .pointer("/rating/questionable")
        .and_then(Value::as_f64)
        .unwrap_or(1.0);

    let mut reasons = Vec::new();
    let valid_prob = |v: f64| v.is_finite() && (0.0..=1.0).contains(&v);
    match policy.tier {
        RatingTier::Sfw => {
            if !valid_prob(exp)
                || !valid_prob(quest)
                || exp >= SFW_EXPLICIT_MAX
                || quest >= SFW_QUESTIONABLE_MAX
            {
                reasons.push("tagger_not_sfw".to_string());
            }
        }
        RatingTier::Ecchi => {
            if !valid_prob(exp) || exp >= SFW_EXPLICIT_MAX {
                reasons.push("tagger_explicit_exceeds_ecchi".to_string());
            }
        }
        RatingTier::MatureOnly => {
            if !valid_prob(exp)
                || !valid_prob(quest)
                || (exp < SFW_EXPLICIT_MAX && quest < SFW_QUESTIONABLE_MAX)
            {
                reasons.push("tagger_too_sfw_for_mature_only".to_string());
            }
        }
        RatingTier::All => {}
    }

    if let Some(gen_map) = obj.get("general").and_then(Value::as_object) {
        if check_completion {
            for (tag, thresh) in DEFECT_THRESHOLDS {
                if gen_map.get(*tag).and_then(Value::as_f64).unwrap_or(0.0) >= *thresh {
                    reasons.push(format!("tagger_defect:{tag}"));
                }
            }
        }
        if exclude_censored {
            for (tag, thresh) in CENSOR_THRESHOLDS {
                if gen_map.get(*tag).and_then(Value::as_f64).unwrap_or(0.0) >= *thresh {
                    reasons.push(format!("tagger_censored:{tag}"));
                }
            }
        }
    }

    let mut clean_r = BTreeMap::new();
    if let Some(rmap) = obj.get("rating").and_then(Value::as_object) {
        for (k, v) in rmap {
            if let Some(f) = v.as_f64() {
                clean_r.insert(k.clone(), (f * 10_000.0).round() / 10_000.0);
            }
        }
    }
    (reasons.is_empty(), reasons, Some(clean_r))
}

pub fn dedupe_by_dhash(
    mut candidates: Vec<LocalCandidate>,
    max_hamming: u32,
) -> (Vec<LocalCandidate>, Vec<DroppedDuplicate>) {
    candidates.sort_by(|a, b| {
        let area_a = u64::from(a.width) * u64::from(a.height);
        let area_b = u64::from(b.width) * u64::from(b.height);
        area_b.cmp(&area_a).then_with(|| a.path.cmp(&b.path))
    });

    let mut keepers: Vec<LocalCandidate> = Vec::new();
    let mut dropped: Vec<DroppedDuplicate> = Vec::new();

    for mut cand in candidates {
        let mut matched_idx = None;
        let mut matched_dist = u32::MAX;
        for (idx, kp) in keepers.iter().enumerate() {
            let dist = hamming64(cand.dhash, kp.dhash);
            if dist <= max_hamming {
                matched_idx = Some(idx);
                matched_dist = dist;
                break;
            }
        }
        if let Some(idx) = matched_idx {
            let p_str = cand.path.display().to_string();
            for u in cand.provenance_urls {
                if !keepers[idx].provenance_urls.contains(&u) {
                    keepers[idx].provenance_urls.push(u);
                }
            }
            keepers[idx].merged_paths.push(p_str.clone());
            dropped.push(DroppedDuplicate {
                path: p_str,
                duplicate_of: keepers[idx].path.display().to_string(),
                hamming_distance: matched_dist,
            });
        } else {
            cand.merged_paths = vec![cand.path.display().to_string()];
            keepers.push(cand);
        }
    }
    (keepers, dropped)
}

pub fn merge_manifest_atomic(manifest_path: &Path, new_records: &[Value]) -> Result<(), String> {
    let mut by_file: BTreeMap<String, Value> = BTreeMap::new();
    if let Ok(txt) = std::fs::read_to_string(manifest_path) {
        for line in txt.lines() {
            if let Ok(v) = serde_json::from_str::<Value>(line)
                && let Some(f) = v.get("file").and_then(Value::as_str)
            {
                by_file.insert(f.to_string(), v);
            }
        }
    }
    for rec in new_records {
        let Some(f) = rec.get("file").and_then(Value::as_str) else {
            continue;
        };
        let mut merged = rec.clone();
        if let Some(prev) = by_file.get(f) {
            for arr_key in ["all_seen_urls", "all_seen_sources"] {
                let mut combined: Vec<String> = Vec::new();
                for obj in [prev, rec] {
                    if let Some(arr) = obj.get(arr_key).and_then(Value::as_array) {
                        for s in arr.iter().filter_map(Value::as_str) {
                            if !combined.contains(&s.to_string()) {
                                combined.push(s.to_string());
                            }
                        }
                    }
                }
                if !combined.is_empty() {
                    if arr_key == "all_seen_sources" {
                        combined.sort();
                    }
                    merged[arr_key] = json!(combined);
                }
            }
        }
        by_file.insert(f.to_string(), merged);
    }
    let mut out_txt = String::new();
    for v in by_file.values() {
        out_txt.push_str(&serde_json::to_string(v).unwrap());
        out_txt.push('\n');
    }
    let part = manifest_path.with_file_name(".manifest.jsonl.part");
    std::fs::write(&part, out_txt).map_err(|e| format!("write manifest part failed: {e}"))?;
    std::fs::rename(&part, manifest_path).map_err(|e| format!("rename manifest failed: {e}"))?;
    Ok(())
}

#[derive(Debug, Clone)]
pub struct StageConfig {
    pub in_dirs: Vec<PathBuf>,
    pub out_dir: PathBuf,
    pub policy: RatingPolicy,
    pub exclude_censored: bool,
    pub allow_unpolished: bool,
    pub allow_unverified_sfw: bool,
    pub min_long_edge: u32,
    pub min_short_edge: u32,
    pub max_edge: u32,
    pub jpeg_quality: u8,
    pub dhash_max_dist: u32,
    pub prefix: String,
    pub trigger: Option<String>,
    pub tagger_json: Option<PathBuf>,
    pub decision_json: Option<PathBuf>,
    pub run: bool,
}

/// Every image file under the input root `root`. Directory links are never
/// followed, so a link cycle cannot make the walk loop or revisit a tree; a
/// file link counts only when its target resolves inside `root`.
fn collect_image_files(root: &Path, out: &mut Vec<PathBuf>, seen: &mut HashSet<PathBuf>) {
    let Ok(root) = root.canonicalize() else {
        return;
    };
    walk_image_files(&root, &root, out, seen);
}

fn walk_image_files(root: &Path, dir: &Path, out: &mut Vec<PathBuf>, seen: &mut HashSet<PathBuf>) {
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
            walk_image_files(root, &p, out, seen);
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

pub fn execute_stage(cfg: &StageConfig) -> Result<Value, String> {
    let prefix = parse_export_prefix(&cfg.prefix).map_err(|e| format!("--prefix {e}"))?;
    for d in &cfg.in_dirs {
        if !d.is_dir() {
            return Err(format!("--in-dir is not a directory: {}", d.display()));
        }
    }
    if cfg.run
        && cfg.out_dir.exists()
        && std::fs::read_dir(&cfg.out_dir)
            .map(|mut i| i.next().is_some())
            .unwrap_or(false)
    {
        return Err(format!(
            "--out-dir must be empty or non-existent: {}",
            cfg.out_dir.display()
        ));
    }

    let mut prov_map: HashMap<String, Value> = HashMap::new();
    for d in &cfg.in_dirs {
        let mf = d.join("manifest.jsonl");
        if let Ok(text) = std::fs::read_to_string(mf) {
            for line in text.lines() {
                if let Ok(row) = serde_json::from_str::<Value>(line)
                    && let Some(f) = row.get("file").and_then(Value::as_str)
                {
                    let base = Path::new(f)
                        .file_name()
                        .and_then(|s| s.to_str())
                        .unwrap_or(f)
                        .to_string();
                    prov_map.insert(base, row);
                }
            }
        }
    }

    let mut raw_files = Vec::new();
    let mut seen = HashSet::new();
    for d in &cfg.in_dirs {
        collect_image_files(d, &mut raw_files, &mut seen);
    }

    // Parallel decode + raw SHA-256 + dHash across all CPU cores via Rayon!
    let scanned_results: Vec<Result<LocalCandidate, RejectedFile>> = raw_files
        .par_iter()
        .map(|p| {
            let (decoded, raw_sha256) =
                decode_image_file_with_sha(p, true).map_err(|e| RejectedFile {
                    path: p.display().to_string(),
                    reasons: vec![format!("corrupt_image:{e}")],
                })?;

            let (w, h) = decoded.image.dimensions();
            let long_edge = w.max(h);
            let short_edge = w.min(h);
            let aspect = if h > 0 {
                f64::from(w) / f64::from(h)
            } else {
                0.0
            };
            let mut reasons = Vec::new();
            if long_edge < cfg.min_long_edge {
                reasons.push("low_resolution".to_string());
            }
            if short_edge < cfg.min_short_edge {
                reasons.push("short_edge_too_small".to_string());
            }
            if !(0.33..=3.0).contains(&aspect) {
                reasons.push("extreme_aspect_ratio".to_string());
            }

            let fname = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
            let prov = prov_map.get(fname);
            if cfg.exclude_censored
                && prov
                    .and_then(|v| v.get("censorship"))
                    .and_then(Value::as_str)
                    == Some("censored")
            {
                reasons.push("censored_manifest".to_string());
            }
            if !reasons.is_empty() {
                return Err(RejectedFile {
                    path: p.display().to_string(),
                    reasons,
                });
            }

            let dhash = compute_dhash64(&decoded.image);
            let px_id = extract_pixiv_id_from_filename(fname).map(|(id, _)| id);
            let mut urls = Vec::new();
            if let Some(pr) = prov {
                if let Some(arr) = pr.get("all_seen_urls").and_then(Value::as_array) {
                    for u in arr.iter().filter_map(Value::as_str) {
                        if !urls.contains(&u.to_string()) {
                            urls.push(u.to_string());
                        }
                    }
                }
                if let Some(su) = pr.get("source_url").and_then(Value::as_str)
                    && !urls.contains(&su.to_string())
                {
                    urls.push(su.to_string());
                }
            }
            if let Some(ref pid) = px_id {
                let pu = format!("https://www.pixiv.net/artworks/{pid}");
                if !urls.contains(&pu) {
                    urls.push(pu);
                }
            }

            Ok(LocalCandidate {
                path: p.clone(),
                raw_sha256,
                width: w,
                height: h,
                dhash,
                pixiv_id: px_id,
                provenance_urls: urls,
                tagger_rating: None,
                merged_paths: Vec::new(),
            })
        })
        .collect();

    let mut geom_passed = Vec::new();
    let mut rejected = Vec::new();
    for res in scanned_results {
        match res {
            Ok(c) => geom_passed.push(c),
            Err(r) => rejected.push(r),
        }
    }

    let mut tagger_passed = Vec::new();
    if let Some(ref tpath) = cfg.tagger_json {
        let raw_t = std::fs::read_to_string(tpath)
            .map_err(|e| format!("failed reading tagger JSON {}: {e}", tpath.display()))?;
        let tdoc: Value =
            serde_json::from_str(&raw_t).map_err(|e| format!("invalid tagger JSON: {e}"))?;
        let results_obj = tdoc.get("results").and_then(Value::as_object);

        for mut cand in geom_passed {
            let p_str = cand.path.display().to_string();
            let entry = results_obj.and_then(|m| m.get(&p_str));
            let (ok, reasons, ratings) = evaluate_tagger_entry(
                entry,
                &cfg.policy,
                cfg.exclude_censored,
                !cfg.allow_unpolished,
            );
            if ok {
                cand.tagger_rating = ratings;
                tagger_passed.push(cand);
            } else {
                rejected.push(RejectedFile {
                    path: p_str,
                    reasons,
                });
            }
        }
    } else {
        if cfg.policy.tier == RatingTier::Sfw && cfg.run && !cfg.allow_unverified_sfw {
            return Err(
                "SFW stage --run requires --tagger-json for visual rating verification (or pass --allow-unverified-sfw to label output as 'sfw_unverified')"
                    .to_string(),
            );
        }
        tagger_passed = geom_passed;
    }

    let loaded_decision = match &cfg.decision_json {
        Some(dpath) => Some(LoadedDecisionGate::load(dpath)?),
        None => None,
    };

    // Apply Decision API gate strictly by raw_sha256 BEFORE dHash deduplication so a
    // rejected larger variant can never displace an approved smaller variant.
    let mut decision_passed_count = 0usize;
    let mut decision_rejected_count = 0usize;
    let decision_passed = if let Some(ref gate) = loaded_decision {
        let mut kept_after_decision = Vec::with_capacity(tagger_passed.len());
        for cand in tagger_passed {
            let (ok, reasons) = gate.evaluate_sha(&cand.raw_sha256);
            if ok {
                decision_passed_count += 1;
                kept_after_decision.push(cand);
            } else {
                decision_rejected_count += 1;
                rejected.push(RejectedFile {
                    path: cand.path.display().to_string(),
                    reasons,
                });
            }
        }
        kept_after_decision
    } else {
        tagger_passed
    };

    let (keepers, dhash_dropped) = dedupe_by_dhash(decision_passed, cfg.dhash_max_dist);
    let content_tag = if cfg.policy.tier == RatingTier::Sfw && cfg.tagger_json.is_none() {
        "sfw_unverified"
    } else {
        cfg.policy.content_rating_label()
    };

    let decision_gate_summary = loaded_decision.as_ref().map(|g| {
        json!({
            "applied": true,
            "report_sha256": g.report_sha256,
            "provider": g.provider,
            "model": g.model,
            "passed_count": decision_passed_count,
            "rejected_count": decision_rejected_count,
        })
    });

    if !cfg.run {
        let mut plan = json!({
            "mode": "PLAN",
            "content_rating": content_tag,
            "rating_tier": cfg.policy.tier.as_str(),
            "out_dir": cfg.out_dir.display().to_string(),
            "scanned_files": raw_files.len(),
            "rejected_count": rejected.len(),
            "dhash_duplicates_dropped": dhash_dropped.len(),
            "keepers_count": keepers.len(),
            "tagger_applied": cfg.tagger_json.is_some(),
            "decision_applied": loaded_decision.is_some(),
        });
        if let Some(dg) = decision_gate_summary {
            plan["decision_gate"] = dg;
        }
        return Ok(plan);
    }

    std::fs::create_dir_all(&cfg.out_dir)
        .map_err(|e| format!("create_dir_all {} failed: {e}", cfg.out_dir.display()))?;

    // Parallel Lanczos3 resize + 4:4:4 JPEG encoding across all CPU cores!
    let encoded_results: Result<Vec<Value>, String> = keepers
        .par_iter()
        .enumerate()
        .map(|(i, kp)| {
            let idx = i + 1;
            let item_id = format!("{}_{idx:03}", prefix.as_str());
            let jpg_name = format!("{item_id}.jpg");
            let dest = FileName::parse(&jpg_name)?.path_in(&cfg.out_dir)?;
            let info = write_training_jpeg_checked(
                &kp.path,
                Some(&kp.raw_sha256),
                &dest,
                cfg.max_edge,
                cfg.jpeg_quality,
            )?;
            Ok(json!({
                "num_id": format!("#{idx:02}"),
                "id": item_id,
                "file": jpg_name,
                "sha256": info.sha256,
                "raw_sha256": kp.raw_sha256,
                "orig_wh": [info.orig_wh.0, info.orig_wh.1],
                "staged_wh": [info.staged_wh.0, info.staged_wh.1],
                "source_file": kp.path.file_name().and_then(|s| s.to_str()).unwrap_or(""),
                "pixiv_id": kp.pixiv_id,
                "tagger_rating": kp.tagger_rating,
                "provenance_urls": kp.provenance_urls,
            }))
        })
        .collect();

    let staged_entries = encoded_results?;
    let mut sha_lines = String::new();
    let mut skeleton_items = Vec::new();
    for entry in &staged_entries {
        let sha = entry.get("sha256").and_then(Value::as_str).unwrap_or("");
        let file = entry.get("file").and_then(Value::as_str).unwrap_or("");
        let id = entry.get("id").and_then(Value::as_str).unwrap_or("");
        sha_lines.push_str(&format!("{sha}  {file}\n"));
        skeleton_items.push(json!({ "id": id, "caption": "" }));
    }

    std::fs::write(cfg.out_dir.join("SHA256SUMS"), sha_lines)
        .map_err(|e| format!("write SHA256SUMS failed: {e}"))?;
    std::fs::write(
        cfg.out_dir.join("dataset_skeleton.json"),
        serde_json::to_string_pretty(&json!({
            "content_rating": content_tag,
            "items": skeleton_items,
        }))
        .unwrap()
            + "\n",
    )
    .map_err(|e| format!("write dataset_skeleton.json failed: {e}"))?;

    let trig_prefix = cfg
        .trigger
        .as_deref()
        .filter(|s| !s.is_empty())
        .map(|t| format!("{t}. "))
        .unwrap_or_default();
    std::fs::write(
        cfg.out_dir.join("prep_template.json"),
        serde_json::to_string_pretty(&json!({
            "content_rating": content_tag,
            "items": "dataset_skeleton.json",
            "source_dir": cfg.out_dir.display().to_string(),
            "dest_dir": format!("{}_prep", cfg.out_dir.display()),
            "caption_template": format!("{trig_prefix}Anime-style digital illustration. {{caption}}"),
            "image_ext": ".jpg",
        }))
        .unwrap()
            + "\n",
    )
    .map_err(|e| format!("write prep_template.json failed: {e}"))?;

    let mut manifest_doc = json!({
        "schema": "artfetch.staging_manifest/v1",
        "content_rating": content_tag,
        "rating_tier": cfg.policy.tier.as_str(),
        "preprocessing": {
            "max_edge_px": cfg.max_edge,
            "resampling": "Lanczos3",
            "format": "JPEG (.jpg)",
            "jpeg_quality": cfg.jpeg_quality,
            "chroma_subsampling": "4:4:4 (subsampling=0)"
        },
        "summary": {
            "scanned_files": raw_files.len(),
            "kept_count": staged_entries.len(),
            "rejected_count": rejected.len(),
            "dhash_duplicates_dropped": dhash_dropped.len(),
        },
        "kept": staged_entries,
        "dhash_dropped": dhash_dropped,
        "rejected": rejected,
    });
    if let Some(dg) = decision_gate_summary {
        manifest_doc["decision_gate"] = dg;
    }
    std::fs::write(
        cfg.out_dir.join("staging_manifest.json"),
        serde_json::to_string_pretty(&manifest_doc).unwrap() + "\n",
    )
    .map_err(|e| format!("write staging_manifest.json failed: {e}"))?;

    Ok(json!({
        "mode": "RUN",
        "content_rating": content_tag,
        "kept_count": staged_entries.len(),
        "out_dir": cfg.out_dir.display().to_string(),
        "manifest": cfg.out_dir.join("staging_manifest.json").display().to_string(),
        "prep_template": cfg.out_dir.join("prep_template.json").display().to_string(),
    }))
}
