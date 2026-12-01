mod common;

use artfetch::filter::{dedupe_cross_platform_items, dedupe_parent_items};
use artfetch::http::{
    HttpEngine, MAX_DECODE_ALLOC_BYTES, MAX_METADATA_CHUNK_BYTES, acquire_pixel_work_permit,
    current_decode_budget_in_use_bytes, decode_image_file, estimated_decode_peak_bytes,
    parse_retry_after, try_acquire_pixel_work_permit, verify_and_decode_image_bytes,
    verify_image_bytes, verify_image_file, verify_image_file_with_max_bytes,
};
use artfetch::manifest::{
    ReceiptMeta, compute_snapshot_id, derive_observation_id, ingest_local_dir, load_manifest,
    parse_manifest_bytes, record_receipt, write_manifest_atomic,
};
use artfetch::model::{
    CandidateItem, ClusterReason, CropFit, EdgeDecision, FamilyEdge, IngestManifest, MatchEvidence,
    RatingPolicy, StageFormat,
};
use artfetch::safe_path::{join_rel_under, parse_export_prefix};
use artfetch::stage::{
    execute_freeze, execute_freeze_with_policy, plan_stage_transform, write_stage_asset,
};
use common::{FakeServer, Reply, artfetch_cmd_offline, make_zero_rgba_png};
use image::{DynamicImage, GenericImageView, ImageFormat, Rgb, RgbImage};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::io::Cursor;
use std::path::Path;
use std::time::{Duration, Instant};

fn mark_all_observations_rating(pool: &Path, rating: &str) -> IngestManifest {
    let mpath = pool.join("INGEST_MANIFEST.json");
    let mut m = load_manifest(&mpath).unwrap();
    for obs in m.observations.values_mut() {
        obs.post_rating = rating.to_string();
    }
    write_manifest_atomic(&mpath, &mut m).unwrap();
    m
}

fn assert_raw_unknown_sfw_refused(pool: &Path, root: &Path, tag: &str) {
    let mpath = pool.join("INGEST_MANIFEST.json");
    let raw_m = load_manifest(&mpath).unwrap();
    let fam = family_map(&raw_m);
    let sha = raw_m.blobs.keys().next().unwrap().clone();
    let sel = root.join(format!("sel_raw_unknown_{tag}.json"));
    std::fs::write(
        &sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": raw_m.snapshot_id,
            "approval_ref": format!("raw_unknown_{tag}"),
            "entries": [
                {"id": "tr_raw_01", "raw_sha256": sha, "work_family_id": fam[&sha], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err = execute_freeze(
        &mpath,
        &sel,
        &root.join(format!("ver_raw_unknown_{tag}")),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(
        err.contains("missing qualifying rating evidence"),
        "{tag}: expected raw unknown refusal, got: {err}"
    );
}

fn make_png_bytes(w: u32, h: u32, seed: u8) -> Vec<u8> {
    let mut img = RgbImage::new(w, h);
    for (x, y, px) in img.enumerate_pixels_mut() {
        *px = Rgb([
            ((x.wrapping_mul(3) + u32::from(seed)) % 256) as u8,
            ((y.wrapping_mul(5) + u32::from(seed) * 7) % 256) as u8,
            (((x ^ y) + u32::from(seed) * 13) % 256) as u8,
        ]);
    }
    let mut cur = Cursor::new(Vec::new());
    DynamicImage::ImageRgb8(img)
        .write_to(&mut cur, ImageFormat::Png)
        .unwrap();
    cur.into_inner()
}

fn make_jpeg_bytes(w: u32, h: u32, seed: u8) -> Vec<u8> {
    let mut img = RgbImage::new(w, h);
    for (x, y, px) in img.enumerate_pixels_mut() {
        *px = Rgb([
            ((x * 7 + u32::from(seed)) % 256) as u8,
            ((y * 11 + u32::from(seed) * 3) % 256) as u8,
            (((x + y) * 5) % 256) as u8,
        ]);
    }
    let mut cur = Cursor::new(Vec::new());
    DynamicImage::ImageRgb8(img)
        .write_to(&mut cur, ImageFormat::Jpeg)
        .unwrap();
    cur.into_inner()
}

#[test]
fn multipage_pixiv_post_never_collapses_in_parent_or_cross_platform_dedup() {
    let pages: Vec<CandidateItem> = (0..4u32)
        .map(|p| CandidateItem {
            id: format!("99990001_p{p}"),
            source: "pixiv".into(),
            rating: "general".into(),
            width: Some(1200 + p * 100),
            height: Some(1200 + p * 100),
            image_url: Some(format!(
                "https://i.pximg.net/img-original/img/2026/05/01/00/00/00/99990001_p{p}.png"
            )),
            source_url: Some("https://www.pixiv.net/artworks/99990001".into()),
            parent_id: Some("99990001".into()),
            page_index: Some(p),
            ..Default::default()
        })
        .collect();

    let after_parent = dedupe_parent_items(pages.clone());
    assert_eq!(after_parent.len(), 4, "multi-page pixiv post collapsed");

    let after_cross = dedupe_cross_platform_items(pages);
    assert_eq!(after_cross.len(), 4, "cross-platform dedup collapsed pages");
    let ids: Vec<&str> = after_cross.iter().map(|i| i.id.as_str()).collect();
    assert_eq!(
        ids,
        vec!["99990001_p0", "99990001_p1", "99990001_p2", "99990001_p3"]
    );
}

#[test]
fn lossless_preserve_and_jpeg95_never_double_encode_jpeg() {
    let dir = tempfile::tempdir().unwrap();
    let jpg_src = dir.path().join("orig.jpg");
    let jpg_bytes = make_jpeg_bytes(800, 600, 17);
    std::fs::write(&jpg_src, &jpg_bytes).unwrap();

    let png_src = dir.path().join("master.png");
    let png_bytes = make_png_bytes(1600, 1200, 42);
    std::fs::write(&png_src, &png_bytes).unwrap();

    // Small JPEG needing no transform stays byte-identical across all 3 formats.
    for (idx, fmt) in [
        StageFormat::Lossless,
        StageFormat::Preserve,
        StageFormat::Jpeg95,
    ]
    .into_iter()
    .enumerate()
    {
        let out_dir = dir.path().join(format!("out_jpg_{idx}"));
        std::fs::create_dir_all(&out_dir).unwrap();
        let asset = write_stage_asset(&jpg_src, &out_dir, "sample", fmt, Some(1024)).unwrap();
        assert_eq!(asset.staged_sha256, asset.raw_sha256);
        assert_eq!(asset.output_ext, "jpg");
        assert_eq!(
            std::fs::read(out_dir.join("sample.jpg")).unwrap(),
            jpg_bytes
        );
    }

    // JPEG needing downscale: Lossless emits PNG; Preserve and Jpeg95 refuse.
    let resize_out = dir.path().join("out_jpg_resize");
    std::fs::create_dir_all(&resize_out).unwrap();
    let resized = write_stage_asset(
        &jpg_src,
        &resize_out,
        "shrunk",
        StageFormat::Lossless,
        Some(400),
    )
    .unwrap();
    assert_eq!(resized.output_ext, "png");
    assert_eq!(resized.staged_wh, (400, 300));
    assert!(
        plan_stage_transform(&jpg_src, StageFormat::Preserve, Some(400))
            .unwrap_err()
            .contains("transform_required")
    );
    assert!(
        plan_stage_transform(&jpg_src, StageFormat::Jpeg95, Some(400))
            .unwrap_err()
            .contains("would_reencode_jpeg")
    );

    // Native PNG with no max_edge stays byte-identical in Lossless and Preserve.
    let png_out = dir.path().join("out_png_raw");
    std::fs::create_dir_all(&png_out).unwrap();
    let png_asset =
        write_stage_asset(&png_src, &png_out, "native", StageFormat::Lossless, None).unwrap();
    assert_eq!(png_asset.staged_sha256, png_asset.raw_sha256);
    assert_eq!(png_asset.orig_wh, (1600, 1200));
    assert_eq!(
        std::fs::read(png_out.join("native.png")).unwrap(),
        png_bytes
    );
}

#[tokio::test]
async fn verified_download_rejects_corrupt_bytes_and_commits_valid_png() {
    let valid_png = make_png_bytes(64, 48, 9);
    let mut trunc_jpg = make_jpeg_bytes(64, 48, 3);
    trunc_jpg.truncate(trunc_jpg.len() - 4);

    let srv = FakeServer::start(vec![
        ("/ok.png", Reply::ok(valid_png.clone())),
        ("/html.jpg", Reply::ok(b"<html>error page</html>".to_vec())),
        ("/trunc.jpg", Reply::ok(trunc_jpg)),
    ]);
    let eng = HttpEngine::new_no_proxy(2, 15).unwrap();
    let pool = tempfile::tempdir().unwrap();

    assert!(
        eng.download_verified(&srv.url("/html.jpg"), None, pool.path(), "obs_html")
            .await
            .is_err()
    );
    assert!(
        eng.download_verified(&srv.url("/trunc.jpg"), None, pool.path(), "obs_trunc")
            .await
            .is_err()
    );
    let tmp_left: Vec<_> = std::fs::read_dir(pool.path().join("raw/.tmp"))
        .unwrap()
        .collect();
    assert!(
        tmp_left.is_empty(),
        "temp files leaked after rejected downloads"
    );

    let r1 = eng
        .download_verified(&srv.url("/ok.png"), None, pool.path(), "obs_ok_1")
        .await
        .unwrap();
    assert!(!r1.cache_hit);
    assert_eq!(r1.blob.raw_width, 64);
    assert_eq!(r1.blob.raw_height, 48);
    assert_eq!(r1.blob.raw_format, "png");
    assert!(r1.fetched_at_utc.is_some());
    assert!(r1.imported_at_utc.is_none());
    let committed = pool.path().join(&r1.blob.raw_relpath);
    assert_eq!(
        verify_image_file(&committed).unwrap().sha256,
        r1.blob.raw_sha256
    );

    let r2 = eng
        .download_verified(&srv.url("/ok.png"), None, pool.path(), "obs_ok_2")
        .await
        .unwrap();
    assert!(r2.cache_hit);
    assert_eq!(r2.blob.raw_sha256, r1.blob.raw_sha256);
}

#[test]
fn retry_after_parses_seconds_and_http_date() {
    assert_eq!(
        parse_retry_after("12", 1_000),
        Some(Duration::from_secs(12))
    );
    // 1994-11-06T08:49:37Z == 784111777
    assert_eq!(
        parse_retry_after("Sun, 06 Nov 1994 08:49:37 GMT", 784_111_767),
        Some(Duration::from_secs(10))
    );
    assert_eq!(parse_retry_after("not-a-date", 1_000), None);
}

#[test]
fn local_ingest_and_freeze_enforce_approval_and_split_disjointness() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("inbox");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();

    std::fs::write(inbox.join("a.png"), make_png_bytes(120, 100, 1)).unwrap();
    std::fs::write(inbox.join("b.jpg"), make_jpeg_bytes(140, 100, 2)).unwrap();

    let manifest = ingest_local_dir(&inbox, &pool, "import_test").unwrap();
    assert_eq!(manifest.blobs.len(), 2);
    assert!(
        manifest
            .observations
            .values()
            .all(|o| o.fetched_at_utc.is_none() && o.imported_at_utc.is_some())
    );

    let mpath = pool.join("INGEST_MANIFEST.json");
    let raw_reloaded = load_manifest(&mpath).unwrap();
    assert_eq!(raw_reloaded.snapshot_id, manifest.snapshot_id);
    let raw_shas: Vec<String> = raw_reloaded.blobs.keys().cloned().collect();
    let raw_fam = family_map(&raw_reloaded);
    assert_ne!(raw_fam[&raw_shas[0]], raw_fam[&raw_shas[1]]);

    // Unverified local imports ("unknown" post_rating) MUST be refused by default SFW freeze (G6).
    let unverified_sel = root.path().join("unverified_sel.json");
    std::fs::write(
        &unverified_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": raw_reloaded.snapshot_id,
            "approval_ref": "review_unverified",
            "entries": [
                {"id": "tr_01", "raw_sha256": raw_shas[0], "work_family_id": raw_fam[&raw_shas[0]], "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": raw_shas[1], "work_family_id": raw_fam[&raw_shas[1]], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let unverified_err = execute_freeze(
        &mpath,
        &unverified_sel,
        &root.path().join("ver_unverified"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(
        unverified_err.contains("missing qualifying rating evidence"),
        "{unverified_err}"
    );

    // Once observations carry verified SFW rating evidence, enforce G2 and freeze cleanly.
    let reloaded = mark_all_observations_rating(&pool, "general");
    let shas: Vec<String> = reloaded.blobs.keys().cloned().collect();
    let fam_by_sha = family_map(&reloaded);
    assert_ne!(fam_by_sha[&shas[0]], fam_by_sha[&shas[1]]);

    // Forged work_family_id mismatching manifest MUST be rejected (G2).
    let bad_sel = root.path().join("bad_sel.json");
    std::fs::write(
        &bad_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": reloaded.snapshot_id,
            "approval_ref": "review_001",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": "wf_same", "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": shas[1], "work_family_id": "wf_same", "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err = execute_freeze(
        &mpath,
        &bad_sel,
        &root.path().join("ver_bad"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(err.contains("work_family_id"), "{err}");

    // Disjoint authoritative families freeze cleanly and preserve raw hashes.
    let ok_sel = root.path().join("ok_sel.json");
    let lock_sha = "a".repeat(64);
    std::fs::write(
        &ok_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": reloaded.snapshot_id,
            "holdout_lock_sha256": lock_sha,
            "approval_ref": "review_002",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": fam_by_sha[&shas[0]], "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": shas[1], "work_family_id": fam_by_sha[&shas[1]], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let ver_dir = root.path().join("ver_ok");
    let res = execute_freeze(&mpath, &ok_sel, &ver_dir, StageFormat::Lossless, None, true).unwrap();
    assert_eq!(res["entries"], 2);
    assert_eq!(res["holdout_lock_verified"], false);
    let freeze_doc: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(ver_dir.join("image_freeze.json")).unwrap())
            .unwrap();
    assert_eq!(freeze_doc["schema"], "artfetch.image_freeze/v1");
    assert_eq!(freeze_doc["holdout_lock_verified"], false);
    for ent in freeze_doc["entries"].as_array().unwrap() {
        assert_eq!(ent["image_sha256"], ent["raw_sha256"]);
        let split = ent["split"].as_str().unwrap();
        let rel = ent["image_relpath"].as_str().unwrap();
        assert!(ver_dir.join(split).join(rel).is_file());
    }
}

fn family_map(m: &IngestManifest) -> BTreeMap<String, String> {
    let mut out = BTreeMap::new();
    for fam in m.families.values() {
        for mem in &fam.members {
            out.insert(mem.raw_sha256.clone(), fam.work_family_id.clone());
        }
    }
    out
}

fn synth_textured_artwork(w: u32, h: u32, seed: u64) -> RgbImage {
    let mut img = RgbImage::new(w, h);
    let mut state = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ 0xBF58_476D_1CE4_E5B9;
    let mut next_u32 = || {
        state ^= state >> 12;
        state ^= state << 25;
        state ^= state >> 27;
        (state.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 32) as u32
    };
    let r_base = (next_u32() % 60) as i32 + 30;
    let g_base = (next_u32() % 60) as i32 + 30;
    let b_base = (next_u32() % 60) as i32 + 30;
    for (x, y, px) in img.enumerate_pixels_mut() {
        *px = Rgb([
            (r_base + ((x * 90 / w) as i32)).clamp(0, 255) as u8,
            (g_base + ((y * 90 / h) as i32)).clamp(0, 255) as u8,
            (b_base + (((x + y) * 50 / (w + h)) as i32)).clamp(0, 255) as u8,
        ]);
    }
    for _ in 0..140 {
        let rx = next_u32() % w.saturating_sub(24).max(1);
        let ry = next_u32() % h.saturating_sub(24).max(1);
        let rw = 12 + (next_u32() % 68);
        let rh = 12 + (next_u32() % 68);
        let col = Rgb([
            (next_u32() % 240) as u8 + 10,
            (next_u32() % 240) as u8 + 10,
            (next_u32() % 240) as u8 + 10,
        ]);
        let border = Rgb([
            255u8.saturating_sub(col[0]),
            255u8.saturating_sub(col[1]),
            255u8.saturating_sub(col[2]),
        ]);
        let x1 = (rx + rw).min(w);
        let y1 = (ry + rh).min(h);
        for y in ry..y1 {
            for x in rx..x1 {
                let on_edge = x < rx + 3 || x + 3 >= x1 || y < ry + 3 || y + 3 >= y1;
                img.put_pixel(x, y, if on_edge { border } else { col });
            }
        }
    }
    img
}

fn strip_panorama_crops(w: u32, h: u32, n: u32, step: u32, seed: u64) -> Vec<RgbImage> {
    let pano = synth_textured_artwork(step * (n - 1) + w, h, seed);
    (0..n)
        .map(|i| image::imageops::crop_imm(&pano, i * step, 0, w, h).to_image())
        .collect()
}

fn inject_exif_orientation(jpeg_bytes: &[u8], orientation: u8) -> Vec<u8> {
    assert!(jpeg_bytes.len() >= 2 && jpeg_bytes[0] == 0xFF && jpeg_bytes[1] == 0xD8);
    let tiff: [u8; 26] = [
        b'M',
        b'M',
        0x00,
        0x2A,
        0x00,
        0x00,
        0x00,
        0x08,
        0x00,
        0x01,
        0x01,
        0x12,
        0x00,
        0x03,
        0x00,
        0x00,
        0x00,
        0x01,
        0x00,
        orientation,
        0x00,
        0x00,
        0x00,
        0x00,
        0x00,
        0x00,
    ];
    let mut app1 = b"Exif\x00\x00".to_vec();
    app1.extend_from_slice(&tiff);
    let mut out = Vec::with_capacity(jpeg_bytes.len() + app1.len() + 4);
    out.extend_from_slice(&[0xFF, 0xD8, 0xFF, 0xE1]);
    out.extend_from_slice(&((app1.len() + 2) as u16).to_be_bytes());
    out.extend_from_slice(&app1);
    out.extend_from_slice(&jpeg_bytes[2..]);
    out
}

#[test]
fn g1_freeze_blocks_accepted_edge_crossing_star_families() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();
    for (i, crop) in strip_panorama_crops(560, 560, 4, 340, 4242)
        .into_iter()
        .enumerate()
    {
        DynamicImage::ImageRgb8(crop)
            .save_with_format(inbox.join(format!("crop{i}.png")), ImageFormat::Png)
            .unwrap();
    }

    let _ = ingest_local_dir(&inbox, &pool, "g1_batch").unwrap();
    assert_raw_unknown_sfw_refused(&pool, root.path(), "g1");
    let manifest = mark_all_observations_rating(&pool, "general");
    let fam = family_map(&manifest);
    assert_eq!(manifest.families.len(), 2);
    let crossing = manifest
        .edges
        .iter()
        .find(|e| {
            e.decision == EdgeDecision::Accepted && fam[&e.left_sha256] != fam[&e.right_sha256]
        })
        .expect("4-crop chain must yield an accepted edge straddling two star families");

    let sel_path = root.path().join("sel_cross.json");
    std::fs::write(
        &sel_path,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_g1",
            "entries": [
                {"id": "tr_01", "raw_sha256": crossing.left_sha256, "work_family_id": fam[&crossing.left_sha256], "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": crossing.right_sha256, "work_family_id": fam[&crossing.right_sha256], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();

    let err = execute_freeze(
        &pool.join("INGEST_MANIFEST.json"),
        &sel_path,
        &root.path().join("ver_cross"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(
        err.contains("split leak") && err.contains("accepted similarity edge"),
        "expected accepted-edge split leak refusal, got: {err}"
    );
    assert!(!root.path().join("ver_cross").exists());
}

#[test]
fn g2_freeze_rejects_forged_distinct_family_ids_for_same_manifest_family() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();
    for (i, crop) in strip_panorama_crops(560, 560, 2, 340, 4242)
        .into_iter()
        .enumerate()
    {
        DynamicImage::ImageRgb8(crop)
            .save_with_format(inbox.join(format!("crop{i}.png")), ImageFormat::Png)
            .unwrap();
    }

    let _ = ingest_local_dir(&inbox, &pool, "g2_batch").unwrap();
    assert_raw_unknown_sfw_refused(&pool, root.path(), "g2");
    let manifest = mark_all_observations_rating(&pool, "general");
    let fam = manifest
        .families
        .values()
        .find(|f| f.members.len() == 2)
        .expect("expected 2-member family");
    let (a, b) = (&fam.members[0].raw_sha256, &fam.members[1].raw_sha256);

    let forged_sel = root.path().join("forged.json");
    std::fs::write(
        &forged_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_g2",
            "entries": [
                {"id": "tr_01", "raw_sha256": a, "work_family_id": "wf_forged_x", "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": b, "work_family_id": "wf_forged_y", "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err = execute_freeze(
        &pool.join("INGEST_MANIFEST.json"),
        &forged_sel,
        &root.path().join("ver_forged"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(err.contains("work_family_id mismatch"), "{err}");

    // Even using the true manifest work_family_id across train & holdout is rejected.
    let true_sel = root.path().join("true_split_leak.json");
    std::fs::write(
        &true_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_g2b",
            "entries": [
                {"id": "tr_01", "raw_sha256": a, "work_family_id": fam.work_family_id, "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": b, "work_family_id": fam.work_family_id, "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err2 = execute_freeze(
        &pool.join("INGEST_MANIFEST.json"),
        &true_sel,
        &root.path().join("ver_leak"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(
        err2.contains("split leak") && err2.contains("work_family_id"),
        "{err2}"
    );
}

#[test]
fn g3_concurrent_process_ingest_preserves_all_entries_via_pool_lock() {
    let root = tempfile::tempdir().unwrap();
    let stub = root.path().join("stub");
    let in_a = root.path().join("in_a");
    let in_b = root.path().join("in_b");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&stub).unwrap();
    std::fs::create_dir_all(&in_a).unwrap();
    std::fs::create_dir_all(&in_b).unwrap();

    for i in 0..8u8 {
        std::fs::write(
            in_a.join(format!("a_{i:02}.png")),
            make_png_bytes(96, 96, i + 1),
        )
        .unwrap();
        std::fs::write(
            in_b.join(format!("b_{i:02}.png")),
            make_png_bytes(96, 96, i + 50),
        )
        .unwrap();
    }

    let mut c1 = artfetch_cmd_offline(&stub);
    c1.args([
        "stage",
        "--in-dir",
        in_a.to_str().unwrap(),
        "--out-dir",
        pool.to_str().unwrap(),
        "--ingest-only",
        "--run",
    ]);
    let mut c2 = artfetch_cmd_offline(&stub);
    c2.args([
        "stage",
        "--in-dir",
        in_b.to_str().unwrap(),
        "--out-dir",
        pool.to_str().unwrap(),
        "--ingest-only",
        "--run",
    ]);

    let child1 = c1
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    let child2 = c2
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    let out1 = child1.wait_with_output().unwrap();
    let out2 = child2.wait_with_output().unwrap();
    assert!(
        out1.status.success(),
        "child1 failed: {}",
        String::from_utf8_lossy(&out1.stderr)
    );
    assert!(
        out2.status.success(),
        "child2 failed: {}",
        String::from_utf8_lossy(&out2.stderr)
    );

    let final_manifest = load_manifest(&pool.join("INGEST_MANIFEST.json")).unwrap();
    assert_eq!(
        final_manifest.blobs.len(),
        16,
        "concurrent pool ingests lost blob entries"
    );
    assert_eq!(
        final_manifest.observations.len(),
        16,
        "concurrent pool ingests lost observation entries"
    );
}

#[test]
fn g4_missing_old_pool_blob_warns_without_blocking_new_ingest() {
    let root = tempfile::tempdir().unwrap();
    let in1 = root.path().join("in1");
    let in2 = root.path().join("in2");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&in1).unwrap();
    std::fs::create_dir_all(&in2).unwrap();

    std::fs::write(in1.join("old.png"), make_png_bytes(160, 160, 5)).unwrap();
    std::fs::write(in2.join("new.png"), make_png_bytes(160, 160, 88)).unwrap();

    let m1 = ingest_local_dir(&in1, &pool, "b1").unwrap();
    let old_sha = m1.blobs.keys().next().unwrap().clone();
    let old_rel = m1.blobs[&old_sha].raw_relpath.clone();
    std::fs::rename(pool.join(&old_rel), root.path().join("moved_away.png")).unwrap();

    let m2 = ingest_local_dir(&in2, &pool, "b2")
        .expect("new ingest must succeed even when an older unrelated pool blob is missing");
    assert_eq!(m2.blobs.len(), 2);
    assert_eq!(m2.observations.len(), 2);
    assert!(
        m2.blob_warnings.contains_key(&old_sha),
        "missing old blob must be recorded honestly in blob_warnings"
    );
    let new_sha = m2.blobs.keys().find(|s| *s != &old_sha).unwrap().clone();
    assert!(!m2.blob_warnings.contains_key(&new_sha));
    assert!(pool.join(&m2.blobs[&new_sha].raw_relpath).is_file());

    let reloaded = load_manifest(&pool.join("INGEST_MANIFEST.json")).unwrap();
    assert_eq!(reloaded.blobs.len(), 2);
    assert_eq!(reloaded.observations.len(), 2);
    assert!(reloaded.blob_warnings.contains_key(&old_sha));

    // Freeze must refuse the missing warned blob while accepting the healthy new blob.
    let fam = family_map(&reloaded);
    let bad_sel = root.path().join("freeze_missing.json");
    std::fs::write(
        &bad_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": reloaded.snapshot_id,
            "approval_ref": "review_g4",
            "entries": [
                {"id": "tr_old", "raw_sha256": old_sha, "work_family_id": fam[&old_sha], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err = execute_freeze(
        &pool.join("INGEST_MANIFEST.json"),
        &bad_sel,
        &root.path().join("ver_missing"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(err.contains("unreadable pool blob"), "{err}");
}

#[tokio::test]
async fn g5_decode_limits_reject_12000x12000_png_bomb_across_verify_download_and_ingest() {
    let root = tempfile::tempdir().unwrap();
    // Sanity check: the generator produces a valid PNG at small dimensions.
    let tiny_ok = root.path().join("tiny_ok.png");
    std::fs::write(&tiny_ok, make_zero_rgba_png(8, 8)).unwrap();
    let tiny_info = verify_image_file(&tiny_ok).expect("valid tiny PNG must verify");
    assert_eq!((tiny_info.width, tiny_info.height), (8, 8));

    // 12000x12000 all-zero RGBA PNG (~3.6 MB fixed-Huffman on disk, 576 MB decoded) MUST be rejected before alloc.
    let bomb_bytes = make_zero_rgba_png(12_000, 12_000);
    assert!(
        bomb_bytes.len() < 5_000_000,
        "bomb file should stay compact ({} bytes)",
        bomb_bytes.len()
    );
    let bomb_dir = root.path().join("bomb_in");
    std::fs::create_dir_all(&bomb_dir).unwrap();
    let bomb_path = bomb_dir.join("bomb.png");
    std::fs::write(&bomb_path, &bomb_bytes).unwrap();

    let verify_err = verify_image_file(&bomb_path).unwrap_err();
    assert!(
        verify_err.contains("pixel")
            || verify_err.contains("memory")
            || verify_err.contains("limit"),
        "expected decode budget rejection, got: {verify_err}"
    );

    let srv = FakeServer::start(vec![("/bomb.png", Reply::ok(bomb_bytes))]);
    let eng = HttpEngine::new_no_proxy(2, 15).unwrap();
    let dl_pool = root.path().join("dl_pool");
    assert!(
        eng.download_verified(&srv.url("/bomb.png"), None, &dl_pool, "obs_bomb")
            .await
            .is_err()
    );
    let tmp_left: Vec<_> = std::fs::read_dir(dl_pool.join("raw/.tmp"))
        .unwrap()
        .collect();
    assert!(tmp_left.is_empty(), "temp file leaked after bomb rejection");

    // Local ingest must also fail cleanly without copying any blob into pool/raw.
    let ingest_pool = root.path().join("ingest_pool");
    assert!(ingest_local_dir(&bomb_dir, &ingest_pool, "bomb_batch").is_err());
    assert!(
        !ingest_pool.join("raw").exists(),
        "bomb ingest must not leave raw blobs behind"
    );
}

#[test]
fn g6_freeze_enforces_rating_tier_and_rejects_invalid_tier() {
    let root = tempfile::tempdir().unwrap();
    let stub = root.path().join("stub");
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&stub).unwrap();
    std::fs::create_dir_all(&inbox).unwrap();
    std::fs::write(inbox.join("a.png"), make_png_bytes(120, 100, 11)).unwrap();
    std::fs::write(inbox.join("b.png"), make_png_bytes(140, 100, 22)).unwrap();

    let mut manifest = ingest_local_dir(&inbox, &pool, "g6_batch").unwrap();
    let obs_keys: Vec<String> = manifest.observations.keys().cloned().collect();
    manifest
        .observations
        .get_mut(&obs_keys[0])
        .unwrap()
        .post_rating = "explicit".to_string();
    manifest
        .observations
        .get_mut(&obs_keys[1])
        .unwrap()
        .post_rating = "nsfw".to_string();
    let mpath = pool.join("INGEST_MANIFEST.json");
    write_manifest_atomic(&mpath, &mut manifest).unwrap();

    let fam = family_map(&manifest);
    let shas: Vec<String> = manifest.blobs.keys().cloned().collect();
    let sel_path = root.path().join("sel.json");
    std::fs::write(
        &sel_path,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_g6",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": shas[1], "work_family_id": fam[&shas[1]], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();

    // Default SFW library call MUST refuse explicit/nsfw entries.
    let err = execute_freeze(
        &mpath,
        &sel_path,
        &root.path().join("ver_sfw_blocked"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(err.contains("rating policy"), "{err}");

    // Default SFW CLI call MUST fail.
    let out_sfw = artfetch_cmd_offline(&stub)
        .args([
            "stage",
            "--manifest",
            mpath.to_str().unwrap(),
            "--selection",
            sel_path.to_str().unwrap(),
            "--out-dir",
            root.path().join("ver_cli_sfw").to_str().unwrap(),
            "--run",
        ])
        .output()
        .unwrap();
    assert!(
        !out_sfw.status.success(),
        "default SFW freeze CLI must reject explicit/nsfw entries"
    );

    // Invalid --rating-tier MUST be rejected even in PLAN mode.
    let out_bad_tier = artfetch_cmd_offline(&stub)
        .args([
            "stage",
            "--manifest",
            mpath.to_str().unwrap(),
            "--selection",
            sel_path.to_str().unwrap(),
            "--out-dir",
            root.path().join("ver_bad_tier").to_str().unwrap(),
            "--rating-tier",
            "bogus_tier",
        ])
        .output()
        .unwrap();
    assert!(
        !out_bad_tier.status.success(),
        "invalid --rating-tier must be refused"
    );

    // Explicit --rating-tier all ALLOWS mature entries cleanly.
    let ver_all = root.path().join("ver_all");
    let all_policy = RatingPolicy::resolve(Some("all"), true).unwrap();
    let ok = execute_freeze_with_policy(
        &mpath,
        &sel_path,
        &ver_all,
        StageFormat::Lossless,
        None,
        &all_policy,
        true,
    )
    .unwrap();
    assert_eq!(ok["rating_tier"], "all");
    assert_eq!(ok["entries"], 2);
}

#[test]
fn g7_exif_orientation_recorded_and_applied_before_png_staging_and_resize() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();

    // Coded 64x32 image with a bright red square in top-left (0..20, 0..16), rest blue.
    // With EXIF orientation 6 (Rotate 90 CW), upright display is 32x64 with red square at TOP-RIGHT!
    let mut raw_img = RgbImage::from_pixel(64, 32, Rgb([20, 40, 220]));
    for y in 0..16 {
        for x in 0..20 {
            raw_img.put_pixel(x, y, Rgb([240, 20, 20]));
        }
    }
    let mut cur = Cursor::new(Vec::new());
    DynamicImage::ImageRgb8(raw_img)
        .write_to(&mut cur, ImageFormat::Jpeg)
        .unwrap();
    let oriented_bytes = inject_exif_orientation(&cur.into_inner(), 6);
    let rot_path = inbox.join("rot.jpg");
    std::fs::write(&rot_path, &oriented_bytes).unwrap();

    let info = verify_image_file(&rot_path).unwrap();
    assert_eq!(info.orientation, 6);
    assert_eq!((info.width, info.height), (64, 32));

    let manifest = ingest_local_dir(&inbox, &pool, "g7_batch").unwrap();
    let blob = manifest.blobs.values().next().unwrap();
    assert_eq!(blob.orientation, 6);

    // Resizing to max_edge=40 MUST apply Rotate90 first -> 20x40 upright PNG (not sideways 40x20).
    let stage_out = root.path().join("staged_resize");
    std::fs::create_dir_all(&stage_out).unwrap();
    let asset = write_stage_asset(
        &rot_path,
        &stage_out,
        "upright",
        StageFormat::Lossless,
        Some(40),
    )
    .unwrap();
    assert_eq!(asset.output_ext, "png");
    assert_eq!(asset.staged_wh, (20, 40));
    assert_eq!(asset.source_orientation, 6);
    assert!(asset.transform_label.contains("exif_orient_6"));

    let out_png = decode_image_file(&stage_out.join("upright.png"), false).unwrap();
    assert_eq!(out_png.image.dimensions(), (20, 40));
    let rgb = out_png.image.to_rgb8();
    let top_right = rgb.get_pixel(16, 4);
    let top_left = rgb.get_pixel(3, 4);
    assert!(
        top_right[0] > 180 && top_right[2] < 80,
        "expected rotated red block at top-right, got {top_right:?}"
    );
    assert!(
        top_left[2] > 160 && top_left[0] < 80,
        "expected blue background at top-left, got {top_left:?}"
    );

    // Freeze refuses raw unverified local import first, then records accurate upright dimensions once verified.
    assert_raw_unknown_sfw_refused(&pool, root.path(), "g7");
    let manifest = mark_all_observations_rating(&pool, "general");
    let blob = manifest.blobs.values().next().unwrap();
    assert_eq!(blob.display_width, Some(32));
    assert_eq!(blob.display_height, Some(64));
    let fam = family_map(&manifest);
    let sha = blob.raw_sha256.clone();
    let sel_path = root.path().join("sel_g7.json");
    std::fs::write(
        &sel_path,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_g7",
            "entries": [
                {"id": "rot_01", "raw_sha256": sha, "work_family_id": fam[&sha], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let ver_dir = root.path().join("ver_g7");
    execute_freeze(
        &pool.join("INGEST_MANIFEST.json"),
        &sel_path,
        &ver_dir,
        StageFormat::Lossless,
        Some(40),
        true,
    )
    .unwrap();
    let freeze_doc: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(ver_dir.join("image_freeze.json")).unwrap())
            .unwrap();
    let ent = &freeze_doc["entries"][0];
    assert_eq!(ent["staged_width"], 20);
    assert_eq!(ent["staged_height"], 40);
    assert_eq!(ent["display_width"], 20);
    assert_eq!(ent["display_height"], 40);
    assert_eq!(ent["source_orientation"], 6);
    assert_eq!(ent["staged_orientation"], 1);

    // Preserve mode keeps encoded 64x32 bytes while recording explicit display 32x64 and staged_orientation=6.
    let ver_preserve = root.path().join("ver_g7_preserve");
    execute_freeze(
        &pool.join("INGEST_MANIFEST.json"),
        &sel_path,
        &ver_preserve,
        StageFormat::Preserve,
        None,
        true,
    )
    .unwrap();
    let preserve_doc: serde_json::Value = serde_json::from_str(
        &std::fs::read_to_string(ver_preserve.join("image_freeze.json")).unwrap(),
    )
    .unwrap();
    let pent = &preserve_doc["entries"][0];
    assert_eq!(pent["staged_width"], 64);
    assert_eq!(pent["staged_height"], 32);
    assert_eq!(pent["display_width"], 32);
    assert_eq!(pent["display_height"], 64);
    assert_eq!(pent["source_orientation"], 6);
    assert_eq!(pent["staged_orientation"], 6);
}

#[test]
fn g8_retry_after_huge_or_malformed_year_never_panics() {
    for bad in [
        "Sun, 06 Nov 99999999999999 08:49:37 GMT",
        "Sun, 06 Nov 10000 08:49:37 GMT",
        "Sun, 06 Nov -1 08:49:37 GMT",
        "Sun, 06 Nov 1969 08:49:37 GMT",
        "Sun, 31 Feb 2026 08:49:37 GMT",
    ] {
        assert_eq!(
            parse_retry_after(bad, 0),
            None,
            "malformed Retry-After date {bad:?} must return None without panicking"
        );
    }
    // Past date saturates cleanly to 0s.
    assert_eq!(
        parse_retry_after("Sun, 06 Nov 1994 08:49:37 GMT", 900_000_000),
        Some(Duration::ZERO)
    );
}

#[tokio::test]
async fn g9_retry_after_cools_only_affected_host_and_delays_retry() {
    let srv_a = FakeServer::start_seq(vec![(
        "/throttled",
        vec![
            Reply::status(429, b"slow down".to_vec()).header("Retry-After", "2"),
            Reply::ok(b"recovered".to_vec()),
        ],
    )]);
    let srv_b = FakeServer::start(vec![("/fast", Reply::ok(b"fast_ok".to_vec()))]);
    let eng = HttpEngine::new_no_proxy(2, 15).unwrap();

    let url_a = srv_a.url("/throttled");
    // Use "localhost" for srv_b so its host gate is distinct from "127.0.0.1".
    let url_b = format!("http://localhost:{}/fast", srv_b.addr.port());

    let eng_a = eng.clone();
    let t0 = Instant::now();
    let task_a = tokio::spawn(async move {
        let body = eng_a.get_text(&url_a).await.unwrap();
        (body, t0.elapsed())
    });

    // Wait briefly so Host A has received the 429 and entered cooldown, then query Host B.
    tokio::time::sleep(Duration::from_millis(150)).await;
    let tb0 = Instant::now();
    let body_b = eng.get_text(&url_b).await.unwrap();
    let elapsed_b = tb0.elapsed();
    assert_eq!(body_b, "fast_ok");
    assert!(
        elapsed_b < Duration::from_millis(600),
        "Host B was blocked by Host A cooldown ({elapsed_b:?})"
    );

    let (body_a, elapsed_a) = task_a.await.unwrap();
    assert_eq!(body_a, "recovered");
    assert!(
        elapsed_a >= Duration::from_millis(1800),
        "Host A retry did not honor Retry-After: 2s cooldown ({elapsed_a:?})"
    );
    assert_eq!(srv_a.hits().len(), 2);
}

#[test]
fn safe_path_rejects_hidden_prefixes_and_traversal() {
    assert!(parse_export_prefix(".hidden").is_err());
    assert!(parse_export_prefix("normal_prefix").is_ok());
    let root = tempfile::tempdir().unwrap();
    assert!(join_rel_under(root.path(), Path::new("../escape")).is_err());
    assert!(join_rel_under(root.path(), Path::new("raw/ab/file.png")).is_ok());
}

#[test]
fn p0_g6_default_sfw_rejects_unverified_and_reingest_preserves_known_rating() {
    let root = tempfile::tempdir().unwrap();
    let stub = root.path().join("stub");
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&stub).unwrap();
    std::fs::create_dir_all(&inbox).unwrap();
    std::fs::write(inbox.join("a.png"), make_png_bytes(120, 100, 31)).unwrap();

    // --ingest-only rejects --rating-tier/--allow-mature and explicitly marks rating_unverified.
    let bad_cli = artfetch_cmd_offline(&stub)
        .args([
            "stage",
            "--in-dir",
            inbox.to_str().unwrap(),
            "--out-dir",
            pool.to_str().unwrap(),
            "--ingest-only",
            "--rating-tier",
            "sfw",
            "--run",
        ])
        .output()
        .unwrap();
    assert!(
        !bad_cli.status.success(),
        "--ingest-only with --rating-tier must be rejected"
    );

    let ok_cli = artfetch_cmd_offline(&stub)
        .args([
            "stage",
            "--in-dir",
            inbox.to_str().unwrap(),
            "--out-dir",
            pool.to_str().unwrap(),
            "--ingest-only",
            "--run",
        ])
        .output()
        .unwrap();
    assert!(
        ok_cli.status.success(),
        "plain --ingest-only failed: {}",
        String::from_utf8_lossy(&ok_cli.stderr)
    );
    let ingest_json: serde_json::Value = serde_json::from_slice(&ok_cli.stdout).unwrap();
    assert_eq!(ingest_json["rating_unverified"], true);

    let mpath = pool.join("INGEST_MANIFEST.json");
    let mut manifest = load_manifest(&mpath).unwrap();
    let sha = manifest.blobs.keys().next().unwrap().clone();
    let fam = family_map(&manifest);
    let wf = fam[&sha].clone();

    // Helper to attempt default SFW freeze (both PLAN and RUN) against current manifest.
    let assert_sfw_refused = |m: &IngestManifest, sel_rating: Option<&str>, label: &str| {
        let sel_path = root.path().join(format!("sel_{label}.json"));
        let mut row = json!({
            "id": "tr_01",
            "raw_sha256": sha,
            "work_family_id": wf,
            "decision": "keep",
            "split": "train"
        });
        if let Some(r) = sel_rating {
            row["rating"] = json!(r);
        }
        std::fs::write(
            &sel_path,
            serde_json::to_string_pretty(&json!({
                "ingest_snapshot_sha256": m.snapshot_id,
                "approval_ref": format!("review_{label}"),
                "entries": [row]
            }))
            .unwrap(),
        )
        .unwrap();
        for run in [false, true] {
            let err = execute_freeze(
                &mpath,
                &sel_path,
                &root.path().join(format!("out_{label}_{run}")),
                StageFormat::Lossless,
                None,
                run,
            )
            .unwrap_err();
            assert!(
                err.contains("rating policy"),
                "{label} (run={run}) expected rating policy refusal, got: {err}"
            );
        }
    };

    // 1. Raw local import ("unknown") refused.
    assert_sfw_refused(&manifest, None, "unknown");

    // 2. Empty "" and unrecognized "mystery" ratings refused.
    for (tag, val) in [("empty", ""), ("mystery", "mystery")] {
        for obs in manifest.observations.values_mut() {
            obs.post_rating = val.to_string();
        }
        write_manifest_atomic(&mpath, &mut manifest).unwrap();
        assert_sfw_refused(&manifest, None, tag);
    }

    // 3. Verified observation "general" + forbidden/unknown selection rating refused.
    for obs in manifest.observations.values_mut() {
        obs.post_rating = "general".to_string();
    }
    write_manifest_atomic(&mpath, &mut manifest).unwrap();
    assert_sfw_refused(&manifest, Some("unknown"), "sel_unknown");
    assert_sfw_refused(&manifest, Some("nsfw"), "sel_nsfw");

    // 4. Zero observations bound to blob SHA refused under default SFW.
    let saved_obs = manifest.observations.clone();
    manifest.observations.clear();
    write_manifest_atomic(&mpath, &mut manifest).unwrap();
    assert_sfw_refused(&manifest, Some("general"), "zero_obs");

    // 5. Re-ingest MUST preserve previously known "questionable" rating instead of resetting to "unknown".
    manifest.observations = saved_obs;
    for obs in manifest.observations.values_mut() {
        obs.post_rating = "questionable".to_string();
    }
    write_manifest_atomic(&mpath, &mut manifest).unwrap();
    let after_reingest = ingest_local_dir(&inbox, &pool, "reingest_batch").unwrap();
    assert!(
        after_reingest
            .observations
            .values()
            .all(|o| o.post_rating == "questionable"),
        "re-ingest clobbered known rating: {:?}",
        after_reingest.observations
    );
}

#[test]
fn p0_g1_unselected_and_warned_intermediates_still_block_endpoint_cross_split_and_review_edge() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();

    let mut crop_shas = Vec::new();
    for (i, crop) in strip_panorama_crops(560, 560, 4, 340, 4242)
        .into_iter()
        .enumerate()
    {
        let p = inbox.join(format!("crop{i}.png"));
        DynamicImage::ImageRgb8(crop)
            .save_with_format(&p, ImageFormat::Png)
            .unwrap();
        let digest = hex::encode(Sha256::digest(std::fs::read(&p).unwrap()));
        crop_shas.push(digest);
    }

    let _ = ingest_local_dir(&inbox, &pool, "chain_b1").unwrap();
    let manifest = mark_all_observations_rating(&pool, "general");
    let fam = family_map(&manifest);
    assert_eq!(manifest.families.len(), 2);
    let sha_a = &crop_shas[0];
    let sha_b = &crop_shas[1];
    let sha_c = &crop_shas[2];
    let sha_d = &crop_shas[3];
    assert_ne!(
        fam[sha_a], fam[sha_d],
        "endpoints A and D must sit in distinct star families"
    );

    // Selecting ONLY endpoints A=train and D=holdout (B, C unselected) MUST fail closed.
    let mpath = pool.join("INGEST_MANIFEST.json");
    let endpoint_sel = root.path().join("sel_endpoints.json");
    std::fs::write(
        &endpoint_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_endpoints",
            "entries": [
                {"id": "tr_a", "raw_sha256": sha_a, "work_family_id": fam[sha_a], "decision": "keep", "split": "train"},
                {"id": "ho_d", "raw_sha256": sha_d, "work_family_id": fam[sha_d], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let err = execute_freeze(
            &mpath,
            &endpoint_sel,
            &root.path().join(format!("ver_ep_{run}")),
            StageFormat::Lossless,
            None,
            run,
        )
        .unwrap_err();
        assert!(
            err.contains("split leak") && err.contains("connected work component"),
            "expected connected-component split leak refusal (run={run}), got: {err}"
        );
    }

    // Move intermediate C away and ingest an unrelated image -> C enters blob_warnings,
    // its prior accepted edges MUST remain preserved, and A=train / D=holdout STILL fails!
    let c_rel = manifest.blobs[sha_c].raw_relpath.clone();
    std::fs::rename(pool.join(&c_rel), root.path().join("moved_c.png")).unwrap();
    let extra_in = root.path().join("extra_in");
    std::fs::create_dir_all(&extra_in).unwrap();
    std::fs::write(extra_in.join("other.png"), make_png_bytes(160, 160, 99)).unwrap();
    let _ = ingest_local_dir(&extra_in, &pool, "chain_b2").unwrap();
    let m2 = mark_all_observations_rating(&pool, "general");
    assert!(m2.blob_warnings.contains_key(sha_c));
    let fam2 = family_map(&m2);

    let ep_after_warn = root.path().join("sel_ep_warn.json");
    std::fs::write(
        &ep_after_warn,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m2.snapshot_id,
            "approval_ref": "review_ep_warn",
            "entries": [
                {"id": "tr_a", "raw_sha256": sha_a, "work_family_id": fam2[sha_a], "decision": "keep", "split": "train"},
                {"id": "ho_d", "raw_sha256": sha_d, "work_family_id": fam2[sha_d], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err_warn = execute_freeze(
        &mpath,
        &ep_after_warn,
        &root.path().join("ver_ep_warn"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(
        err_warn.contains("split leak"),
        "missing intermediate C dropped transitive split protection: {err_warn}"
    );

    // Component-level split_lock enforcement: locking B's family to holdout blocks freezing A in train.
    let mut m3 = m2;
    let wf_b = fam2[sha_b].clone();
    m3.families.get_mut(&wf_b).unwrap().split_lock = Some("holdout".to_string());
    write_manifest_atomic(&mpath, &mut m3).unwrap();
    let lock_sel = root.path().join("sel_lock.json");
    std::fs::write(
        &lock_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m3.snapshot_id,
            "approval_ref": "review_lock",
            "entries": [
                {"id": "tr_a", "raw_sha256": sha_a, "work_family_id": fam2[sha_a], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err_lock = execute_freeze(
        &mpath,
        &lock_sel,
        &root.path().join("ver_lock"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(err_lock.contains("split_lock"), "{err_lock}");

    // Unresolved EdgeDecision::Review edge between unrelated works blocks cross-split freeze,
    // while explicitly resolving it to EdgeDecision::Rejected allows freezing cleanly.
    let other_sha = m3
        .blobs
        .keys()
        .find(|s| !crop_shas.contains(s))
        .unwrap()
        .clone();
    m3.families.get_mut(&wf_b).unwrap().split_lock = None;
    let (l, r) = if sha_d < &other_sha {
        (sha_d.clone(), other_sha.clone())
    } else {
        (other_sha.clone(), sha_d.clone())
    };
    m3.edges.push(FamilyEdge {
        left_sha256: l,
        right_sha256: r,
        reason: ClusterReason::ReviewedLink,
        decision: EdgeDecision::Review,
        evidence: MatchEvidence {
            algorithm: "manual_review".to_string(),
            dhash_distance: None,
            phash_distance: None,
            fit: None,
            review_ref: Some("rev_pending".to_string()),
        },
    });
    write_manifest_atomic(&mpath, &mut m3).unwrap();
    let rev_sel = root.path().join("sel_rev.json");
    std::fs::write(
        &rev_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m3.snapshot_id,
            "approval_ref": "review_edge",
            "entries": [
                {"id": "tr_d", "raw_sha256": sha_d, "work_family_id": fam2[sha_d], "decision": "keep", "split": "train"},
                {"id": "ho_o", "raw_sha256": other_sha, "work_family_id": fam2[&other_sha], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err_rev = execute_freeze(
        &mpath,
        &rev_sel,
        &root.path().join("ver_rev_block"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap_err();
    assert!(err_rev.contains("unresolved review edge"), "{err_rev}");

    m3.edges.last_mut().unwrap().decision = EdgeDecision::Rejected;
    write_manifest_atomic(&mpath, &mut m3).unwrap();
    std::fs::write(
        &rev_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m3.snapshot_id,
            "approval_ref": "review_edge_rejected",
            "entries": [
                {"id": "tr_d", "raw_sha256": sha_d, "work_family_id": fam2[sha_d], "decision": "keep", "split": "train"},
                {"id": "ho_o", "raw_sha256": other_sha, "work_family_id": fam2[&other_sha], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let ok = execute_freeze(
        &mpath,
        &rev_sel,
        &root.path().join("ver_rev_ok"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap();
    assert_eq!(ok["entries"], 2);
}

#[test]
fn p0_g4_tampered_blob_quarantined_and_reviewed_links_aliases_locks_preserved_on_reingest() {
    let root = tempfile::tempdir().unwrap();
    let in1 = root.path().join("in1");
    let in2 = root.path().join("in2");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&in1).unwrap();
    std::fs::create_dir_all(&in2).unwrap();

    DynamicImage::ImageRgb8(synth_textured_artwork(180, 180, 101))
        .save_with_format(in1.join("a.png"), ImageFormat::Png)
        .unwrap();
    DynamicImage::ImageRgb8(synth_textured_artwork(180, 180, 202))
        .save_with_format(in1.join("b.png"), ImageFormat::Png)
        .unwrap();
    let mut m1 = ingest_local_dir(&in1, &pool, "b1").unwrap();
    let shas: Vec<String> = m1.blobs.keys().cloned().collect();
    let (sha_a, sha_b) = (shas[0].clone(), shas[1].clone());
    assert_eq!(m1.families.len(), 2);

    // Add ReviewedLink Accepted edge, alias, and split_lock on A's family.
    let fam1 = family_map(&m1);
    let wf_a = fam1[&sha_a].clone();
    let wf_b = fam1[&sha_b].clone();
    m1.families
        .get_mut(&wf_a)
        .unwrap()
        .aliases
        .push("wf_legacy_alias".to_string());
    m1.families.get_mut(&wf_a).unwrap().split_lock = Some("holdout".to_string());
    m1.edges.push(FamilyEdge {
        left_sha256: sha_a.clone(),
        right_sha256: sha_b.clone(),
        reason: ClusterReason::ReviewedLink,
        decision: EdgeDecision::Accepted,
        evidence: MatchEvidence {
            algorithm: "manual_review".to_string(),
            dhash_distance: None,
            phash_distance: None,
            fit: None,
            review_ref: Some("rev_accept".to_string()),
        },
    });
    let mpath = pool.join("INGEST_MANIFEST.json");

    // Merging conflicting split_locks ("holdout" vs "train") MUST fail closed during re-cluster.
    let mut conflict_m = m1.clone();
    conflict_m.families.get_mut(&wf_b).unwrap().split_lock = Some("train".to_string());
    write_manifest_atomic(&mpath, &mut conflict_m).unwrap();
    let conflict_err = ingest_local_dir(&in1, &pool, "b1_conflict").unwrap_err();
    assert!(
        conflict_err.contains("conflicting split_lock"),
        "expected conflicting split_lock failure, got: {conflict_err}"
    );

    write_manifest_atomic(&mpath, &mut m1).unwrap();

    // Re-ingest same directory -> ReviewedLink, alias, and split_lock MUST all survive.
    let m2 = ingest_local_dir(&in1, &pool, "b1_reingest").unwrap();
    assert!(m2.blob_warnings.is_empty());
    assert!(
        m2.edges.iter().any(
            |e| e.reason == ClusterReason::ReviewedLink && e.decision == EdgeDecision::Accepted
        ),
        "re-ingest dropped ReviewedLink edge"
    );
    let fam2 = family_map(&m2);
    assert_eq!(
        fam2[&sha_a], fam2[&sha_b],
        "ReviewedLink Accepted edge must keep A and B in same family"
    );
    let merged_fam = &m2.families[&fam2[&sha_a]];
    assert_eq!(merged_fam.split_lock.as_deref(), Some("holdout"));
    assert!(
        merged_fam.aliases.iter().any(|a| a == "wf_legacy_alias"),
        "re-ingest dropped family alias: {:?}",
        merged_fam.aliases
    );

    // Tamper with B's blob on disk by replacing it with a DIFFERENT valid PNG, then ingest C.
    let b_disk = pool.join(&m2.blobs[&sha_b].raw_relpath);
    std::fs::write(&b_disk, make_png_bytes(160, 160, 200)).unwrap();
    std::fs::write(in2.join("c.png"), make_png_bytes(160, 160, 145)).unwrap();
    let m3 = ingest_local_dir(&in2, &pool, "b2").unwrap();
    assert!(
        m3.blob_warnings
            .get(&sha_b)
            .is_some_and(|w| w.contains("sha256 mismatch")),
        "tampered valid PNG at old blob path was not quarantined: {:?}",
        m3.blob_warnings
    );
    assert!(
        m3.edges.iter().any(|e| {
            e.decision == EdgeDecision::Accepted
                && ((e.left_sha256 == sha_a && e.right_sha256 == sha_b)
                    || (e.left_sha256 == sha_b && e.right_sha256 == sha_a))
        }),
        "prior accepted edge touching tampered blob was lost"
    );
}

#[test]
fn p0_new_case_colliding_ids_duplicate_shas_and_readback_integrity() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();
    std::fs::write(inbox.join("p1.png"), make_png_bytes(120, 100, 3)).unwrap();
    std::fs::write(inbox.join("p2.png"), make_png_bytes(120, 100, 91)).unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "case_batch").unwrap();
    let manifest = mark_all_observations_rating(&pool, "general");
    let mpath = pool.join("INGEST_MANIFEST.json");
    let shas: Vec<String> = manifest.blobs.keys().cloned().collect();
    let fam = family_map(&manifest);

    // 1. Case-colliding IDs ("Plate" vs "plate") MUST fail in both PLAN and RUN.
    let sel_ci = root.path().join("sel_ci.json");
    std::fs::write(
        &sel_ci,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_ci",
            "entries": [
                {"id": "Plate", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"},
                {"id": "plate", "raw_sha256": shas[1], "work_family_id": fam[&shas[1]], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let out = root.path().join(format!("ver_ci_{run}"));
        let err =
            execute_freeze(&mpath, &sel_ci, &out, StageFormat::Lossless, None, run).unwrap_err();
        assert!(err.contains("case-colliding"), "{err}");
        assert!(!out.exists());
    }

    // 2. Duplicate raw_sha256 in same split MUST fail in both PLAN and RUN (no PLAN/RUN count drift).
    let sel_dup = root.path().join("sel_dup_sha.json");
    std::fs::write(
        &sel_dup,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_dup_sha",
            "entries": [
                {"id": "dup_1", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"},
                {"id": "dup_2", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let out = root.path().join(format!("ver_dup_{run}"));
        let err =
            execute_freeze(&mpath, &sel_dup, &out, StageFormat::Lossless, None, run).unwrap_err();
        assert!(err.contains("duplicate raw_sha256"), "{err}");
        assert!(!out.exists());
    }

    // 3. write_stage_asset uses exclusive create (create_new) and refuses overwrite collisions.
    let single_dir = root.path().join("excl_out");
    std::fs::create_dir_all(&single_dir).unwrap();
    let src_p1 = inbox.join("p1.png");
    write_stage_asset(
        &src_p1,
        &single_dir,
        "same_stem",
        StageFormat::Lossless,
        None,
    )
    .unwrap();
    let excl_err = write_stage_asset(
        &src_p1,
        &single_dir,
        "same_stem",
        StageFormat::Lossless,
        None,
    )
    .unwrap_err();
    assert!(excl_err.contains("exclusive create"), "{excl_err}");

    // 4. Positive freeze passes post-write read-back check and matches disk file counts + SHA-256.
    let sel_ok = root.path().join("sel_ok.json");
    std::fs::write(
        &sel_ok,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_ok",
            "entries": [
                {"id": "plate_a", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"},
                {"id": "plate_b", "raw_sha256": shas[1], "work_family_id": fam[&shas[1]], "decision": "keep", "split": "holdout"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let ver_ok = root.path().join("ver_ok");
    execute_freeze(&mpath, &sel_ok, &ver_ok, StageFormat::Lossless, None, true).unwrap();
    let doc: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(ver_ok.join("image_freeze.json")).unwrap())
            .unwrap();
    assert_eq!(std::fs::read_dir(ver_ok.join("train")).unwrap().count(), 1);
    assert_eq!(
        std::fs::read_dir(ver_ok.join("holdout")).unwrap().count(),
        1
    );
    for ent in doc["entries"].as_array().unwrap() {
        let p = ver_ok
            .join(ent["split"].as_str().unwrap())
            .join(ent["image_relpath"].as_str().unwrap());
        let actual = hex::encode(Sha256::digest(std::fs::read(&p).unwrap()));
        assert_eq!(actual, ent["image_sha256"].as_str().unwrap());
    }
}

#[test]
fn p1_g2_inconsistent_manifest_and_plan_symlink_rejected_by_freeze() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();
    std::fs::write(inbox.join("a.png"), make_png_bytes(120, 100, 15)).unwrap();
    std::fs::write(inbox.join("b.png"), make_png_bytes(120, 100, 66)).unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "g2_inc").unwrap();
    let base = mark_all_observations_rating(&pool, "general");
    let mpath = pool.join("INGEST_MANIFEST.json");
    let shas: Vec<String> = base.blobs.keys().cloned().collect();
    let fam_ids: Vec<String> = base.families.keys().cloned().collect();

    let run_check = |m: &mut IngestManifest, expected_sub: &str| {
        write_manifest_atomic(&mpath, m).unwrap();
        let sel_path = root.path().join("sel_inc.json");
        std::fs::write(
            &sel_path,
            serde_json::to_string_pretty(&json!({
                "ingest_snapshot_sha256": m.snapshot_id,
                "approval_ref": "review_inc",
                "entries": [
                    {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": fam_ids[0], "decision": "keep", "split": "train"}
                ]
            }))
            .unwrap(),
        )
        .unwrap();
        let err = execute_freeze(
            &mpath,
            &sel_path,
            &root.path().join("ver_inc"),
            StageFormat::Lossless,
            None,
            false,
        )
        .unwrap_err();
        assert!(
            err.contains(expected_sub),
            "expected '{expected_sub}', got: {err}"
        );
    };

    // 1. Duplicate SHA belonging to two families.
    let mut dup_sha_m = base.clone();
    let mut extra_mem = dup_sha_m.families[&fam_ids[0]].members[0].clone();
    extra_mem.work_family_id = fam_ids[1].clone();
    dup_sha_m
        .families
        .get_mut(&fam_ids[1])
        .unwrap()
        .members
        .push(extra_mem);
    run_check(&mut dup_sha_m, "belongs to multiple families");

    // 2. Member carrying mismatched work_family_id inside family.
    let mut bad_mem_m = base.clone();
    bad_mem_m.families.get_mut(&fam_ids[0]).unwrap().members[0].work_family_id =
        "wf_wrong".to_string();
    run_check(&mut bad_mem_m, "carries work_family_id");

    // 3. Colliding alias shared across two families.
    let mut dup_alias_m = base.clone();
    dup_alias_m
        .families
        .get_mut(&fam_ids[0])
        .unwrap()
        .aliases
        .push("wf_shared".to_string());
    dup_alias_m
        .families
        .get_mut(&fam_ids[1])
        .unwrap()
        .aliases
        .push("wf_shared".to_string());
    run_check(&mut dup_alias_m, "claimed by multiple families");

    // 4. Symlink inside pool raw path rejected even in PLAN mode.
    #[cfg(unix)]
    {
        let mut sym_m = base.clone();
        let blob_rel = sym_m.blobs[&shas[0]].raw_relpath.clone();
        let target_file = root.path().join("outside.png");
        std::fs::rename(pool.join(&blob_rel), &target_file).unwrap();
        std::os::unix::fs::symlink(&target_file, pool.join(&blob_rel)).unwrap();
        run_check(&mut sym_m, "symlink");
    }
}

#[test]
fn p1_g5_oversized_input_and_webp_metadata_chunk_rejected() {
    let root = tempfile::tempdir().unwrap();
    let p = root.path().join("small.png");
    std::fs::write(&p, make_png_bytes(64, 64, 5)).unwrap();
    let err = verify_image_file_with_max_bytes(&p, 32).unwrap_err();
    assert!(err.contains("exceeds max input size limit"), "{err}");

    // Craft a RIFF WEBP buffer containing an oversized EXIF chunk (> MAX_METADATA_CHUNK_BYTES)
    // and assert verify_image_bytes rejects it before decoding.
    let exif_len = (MAX_METADATA_CHUNK_BYTES as usize) + 16;
    let riff_size = (4 + 8 + exif_len) as u32;
    let mut webp = Vec::with_capacity(12 + 8 + exif_len);
    webp.extend_from_slice(b"RIFF");
    webp.extend_from_slice(&riff_size.to_le_bytes());
    webp.extend_from_slice(b"WEBP");
    webp.extend_from_slice(b"EXIF");
    webp.extend_from_slice(&(exif_len as u32).to_le_bytes());
    webp.resize(webp.len() + exif_len, 0u8);

    let meta_err = verify_image_bytes(&webp).unwrap_err();
    assert!(meta_err.contains("exceeds metadata limit"), "{meta_err}");
}

#[test]
fn p1_g8_retry_after_strict_rfc9110_and_obsolete_http_dates() {
    for invalid in [
        "+2",
        "-5",
        "X 1 Jan 2024 0:0:0 GMT",
        "Sun, 6 Nov 1994 08:49:37 GMT",
        "Sun, 06 Nov 1994 8:49:37 GMT",
        "Sun, 06 Nov 1994 08:49:37 UTC",
    ] {
        assert_eq!(
            parse_retry_after(invalid, 0),
            None,
            "invalid Retry-After {invalid:?} must be rejected"
        );
    }
    // 1994-11-06T08:49:37Z == 784_111_777
    assert_eq!(
        parse_retry_after("Sunday, 06-Nov-94 08:49:37 GMT", 784_111_767),
        Some(Duration::from_secs(10))
    );
    assert_eq!(
        parse_retry_after("Sun Nov  6 08:49:37 1994", 784_111_767),
        Some(Duration::from_secs(10))
    );
    // RFC 850 2-digit year 00..=69 -> 2000..=2069 (2024-01-01T00:00:00Z == 1_704_067_200)
    assert_eq!(
        parse_retry_after("Monday, 01-Jan-24 00:00:00 GMT", 1_704_067_190),
        Some(Duration::from_secs(10))
    );
}

#[tokio::test]
async fn p1_g9_queued_same_host_request_honors_cooldown_after_permit_acquisition() {
    let srv = FakeServer::start_seq(vec![
        (
            "/first",
            vec![
                Reply::status(429, b"slow down".to_vec())
                    .header("Retry-After", "2")
                    .delay_ms(120),
                Reply::ok(b"first_ok".to_vec()),
            ],
        ),
        ("/second", vec![Reply::ok(b"second_ok".to_vec())]),
    ]);
    let eng = HttpEngine::new_no_proxy(1, 15).unwrap();
    let u1 = srv.url("/first");
    let u2 = srv.url("/second");

    let e1 = eng.clone();
    let e2 = eng.clone();
    let t0 = Instant::now();
    let h1 = tokio::spawn(async move {
        let body = e1.get_text(&u1).await.unwrap();
        (body, t0.elapsed())
    });
    tokio::time::sleep(Duration::from_millis(25)).await;
    let h2 = tokio::spawn(async move {
        let body = e2.get_text(&u2).await.unwrap();
        (body, t0.elapsed())
    });

    let (b1, d1) = h1.await.unwrap();
    let (b2, d2) = h2.await.unwrap();
    assert_eq!(b1, "first_ok");
    assert_eq!(b2, "second_ok");
    assert!(
        d1 >= Duration::from_millis(1800),
        "first request ignored Retry-After: 2 ({d1:?})"
    );
    assert!(
        d2 >= Duration::from_millis(1800),
        "queued same-host second request bypassed Retry-After cooldown after acquiring permit ({d2:?})"
    );
}

#[tokio::test]
async fn r3_p0_g6_same_url_changed_sha_does_not_inherit_rating_and_sources_missing_rating_unknown()
{
    // 1. Same URL returning PNG A then PNG B with incoming post_rating="unknown" MUST NOT
    // let PNG B inherit PNG A's audited "general" rating.
    let root = tempfile::tempdir().unwrap();
    let pool = root.path().join("pool");
    let png_a = make_png_bytes(100, 100, 11);
    let png_b = make_png_bytes(100, 100, 99);
    let srv = FakeServer::start_seq(vec![("/img.png", vec![Reply::ok(png_a), Reply::ok(png_b)])]);
    let eng = HttpEngine::new_no_proxy(2, 15).unwrap();
    let url = srv.url("/img.png");
    let obs_id = derive_observation_id(None, "original", &url);

    let r1 = eng
        .download_verified(&url, None, &pool, &obs_id)
        .await
        .unwrap();
    let mut manifest = artfetch::manifest::empty_manifest(None);
    record_receipt(
        &mut manifest,
        &r1,
        ReceiptMeta {
            page: None,
            source_url: Some(url.clone()),
            post_rating: "unknown".to_string(),
            posted_at_utc: None,
            reported_md5: None,
            parent_id: None,
            batch_id: "fetch_1",
        },
    );
    // Reviewer approves PNG A as "general".
    manifest.observations.get_mut(&obs_id).unwrap().post_rating = "general".to_string();
    artfetch::family::cluster_manifest_families(&pool, &mut manifest).unwrap();
    let mpath = pool.join("INGEST_MANIFEST.json");
    write_manifest_atomic(&mpath, &mut manifest).unwrap();

    // Same URL now serves a different valid PNG (r2.blob.raw_sha256 != r1.blob.raw_sha256).
    let r2 = eng
        .download_verified(&url, None, &pool, &obs_id)
        .await
        .unwrap();
    assert_ne!(r1.blob.raw_sha256, r2.blob.raw_sha256);
    record_receipt(
        &mut manifest,
        &r2,
        ReceiptMeta {
            page: None,
            source_url: Some(url.clone()),
            post_rating: "unknown".to_string(),
            posted_at_utc: None,
            reported_md5: None,
            parent_id: None,
            batch_id: "fetch_2",
        },
    );
    artfetch::family::cluster_manifest_families(&pool, &mut manifest).unwrap();
    write_manifest_atomic(&mpath, &mut manifest).unwrap();

    assert_eq!(manifest.blobs.len(), 2);
    assert_eq!(
        manifest.observations.len(),
        2,
        "changing blob SHA at same URL must preserve old observation and mint a new content-bound observation"
    );
    let obs_a = manifest
        .observations
        .values()
        .find(|o| o.raw_sha256.as_deref() == Some(r1.blob.raw_sha256.as_str()))
        .unwrap();
    let obs_b = manifest
        .observations
        .values()
        .find(|o| o.raw_sha256.as_deref() == Some(r2.blob.raw_sha256.as_str()))
        .unwrap();
    assert_eq!(obs_a.post_rating, "general");
    assert_eq!(obs_b.post_rating, "unknown");

    let fam = family_map(&manifest);
    let sel_b = root.path().join("sel_b.json");
    std::fs::write(
        &sel_b,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_b",
            "entries": [
                {"id": "tr_b", "raw_sha256": r2.blob.raw_sha256, "work_family_id": fam[&r2.blob.raw_sha256], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let err = execute_freeze(
            &mpath,
            &sel_b,
            &root.path().join(format!("ver_b_{run}")),
            StageFormat::Lossless,
            None,
            run,
        )
        .unwrap_err();
        assert!(
            err.contains("missing qualifying rating evidence"),
            "new SHA inherited old SHA rating (run={run}): {err}"
        );
    }

    // 2. Cross-end rating consistency on same SHA:
    // general + canonical "unknown" passes, while general + empty "" or typo "mystery" fails closed.
    let mut r1_dup = r1.clone();
    r1_dup.observation_id = "obs_extra_unknown".to_string();
    record_receipt(
        &mut manifest,
        &r1_dup,
        ReceiptMeta {
            page: None,
            source_url: None,
            post_rating: "unknown".to_string(),
            posted_at_utc: None,
            reported_md5: None,
            parent_id: None,
            batch_id: "fetch_extra",
        },
    );
    write_manifest_atomic(&mpath, &mut manifest).unwrap();
    let sel_a = root.path().join("sel_a.json");
    std::fs::write(
        &sel_a,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": manifest.snapshot_id,
            "approval_ref": "review_a",
            "entries": [
                {"id": "tr_a", "raw_sha256": r1.blob.raw_sha256, "work_family_id": fam[&r1.blob.raw_sha256], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    execute_freeze(
        &mpath,
        &sel_a,
        &root.path().join("ver_a_ok"),
        StageFormat::Lossless,
        None,
        false,
    )
    .unwrap();

    for bad_rating in ["", "mystery_typo"] {
        manifest
            .observations
            .get_mut("obs_extra_unknown")
            .unwrap()
            .post_rating = bad_rating.to_string();
        write_manifest_atomic(&mpath, &mut manifest).unwrap();
        std::fs::write(
            &sel_a,
            serde_json::to_string_pretty(&json!({
                "ingest_snapshot_sha256": manifest.snapshot_id,
                "approval_ref": "review_a_bad",
                "entries": [
                    {"id": "tr_a", "raw_sha256": r1.blob.raw_sha256, "work_family_id": fam[&r1.blob.raw_sha256], "decision": "keep", "split": "train"}
                ]
            }))
            .unwrap(),
        )
        .unwrap();
        let err = execute_freeze(
            &mpath,
            &sel_a,
            &root.path().join("ver_a_bad"),
            StageFormat::Lossless,
            None,
            false,
        )
        .unwrap_err();
        assert!(
            err.contains("malformed or unrecognized rating"),
            "bad rating {bad_rating:?} alongside general should fail closed: {err}"
        );
    }

    // 3. Pixiv & ArtStation connectors record "unknown" when rating metadata is omitted.
    #[cfg(unix)]
    {
        let bin = root.path().join("bin");
        std::fs::create_dir_all(&bin).unwrap();
        let pix_json = root.path().join("pix.json");
        let art_json = root.path().join("art.json");
        std::fs::write(
            &pix_json,
            r#"[
                [3, "https://img.example.invalid/111_p0.jpg", {"id": 111, "num": 0, "create_date": "2026-01-01"}],
                [3, "https://img.example.invalid/222_p0.jpg", {"id": 222, "num": 0, "x_restrict": 0, "create_date": "2026-01-01"}]
            ]"#,
        )
        .unwrap();
        std::fs::write(
            &art_json,
            r#"[
                [3, "https://img.example.invalid/a1.jpg", {"hash_id": "h1", "created_at": "2026-01-01", "asset": {"id": 1, "asset_type": "image", "has_image": true}}],
                [3, "https://img.example.invalid/a2.jpg", {"hash_id": "h2", "adult_content": false, "created_at": "2026-01-01", "asset": {"id": 2, "asset_type": "image", "has_image": true}}],
                [3, "https://img.example.invalid/a3.jpg", {"hash_id": "h3", "adult_content": false, "admin_adult_content": false, "created_at": "2026-01-01", "asset": {"id": 3, "asset_type": "image", "has_image": true}}]
            ]"#,
        )
        .unwrap();
        common::write_stub(
            &bin,
            "gallery-dl",
            &format!(
                "case \"$*\" in *artstation*) cat '{}';; *) cat '{}';; esac",
                art_json.display(),
                pix_json.display()
            ),
        );
        let pix_out = artfetch_cmd_offline(&bin)
            .args(["probe", "--source", "pixiv", "--target", "12345"])
            .output()
            .unwrap();
        assert!(pix_out.status.success());
        let pix_doc = common::stdout_json(&pix_out);
        let pix_items = pix_doc["items"].as_array().unwrap();
        assert_eq!(pix_items[0]["rating"], "unknown");
        assert_eq!(pix_items[1]["rating"], "general");

        let art_out = artfetch_cmd_offline(&bin)
            .args(["probe", "--source", "artstation", "--target", "someone"])
            .output()
            .unwrap();
        assert!(art_out.status.success());
        let art_doc = common::stdout_json(&art_out);
        let art_items = art_doc["items"].as_array().unwrap();
        assert_eq!(art_items[0]["rating"], "unknown");
        assert_eq!(art_items[1]["rating"], "unknown");
        assert_eq!(art_items[2]["rating"], "general");
    }
}

#[test]
fn r3_p0_g1_review_edge_single_end_holdout_lock_and_root_manifest_symlinks() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();
    DynamicImage::ImageRgb8(synth_textured_artwork(180, 180, 301))
        .save_with_format(inbox.join("a.png"), ImageFormat::Png)
        .unwrap();
    DynamicImage::ImageRgb8(synth_textured_artwork(180, 180, 402))
        .save_with_format(inbox.join("b.png"), ImageFormat::Png)
        .unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "r3_g1").unwrap();
    let mut m = mark_all_observations_rating(&pool, "general");
    assert_eq!(m.families.len(), 2);
    let shas: Vec<String> = m.blobs.keys().cloned().collect();
    let (sha_a, sha_b) = (shas[0].clone(), shas[1].clone());
    let fam = family_map(&m);
    let wf_a = fam[&sha_a].clone();
    let wf_b = fam[&sha_b].clone();

    // Lock A as holdout and connect A --Review-- B; selecting ONLY B=train MUST fail in PLAN & RUN.
    m.families.get_mut(&wf_a).unwrap().split_lock = Some("holdout".to_string());
    m.edges.push(FamilyEdge {
        left_sha256: sha_a.clone(),
        right_sha256: sha_b.clone(),
        reason: ClusterReason::ReviewedLink,
        decision: EdgeDecision::Review,
        evidence: MatchEvidence {
            algorithm: "manual_review".to_string(),
            dhash_distance: None,
            phash_distance: None,
            fit: None,
            review_ref: Some("rev_single_lock".to_string()),
        },
    });
    let mpath = pool.join("INGEST_MANIFEST.json");
    write_manifest_atomic(&mpath, &mut m).unwrap();

    let sel_b_train = root.path().join("sel_b_train.json");
    std::fs::write(
        &sel_b_train,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m.snapshot_id,
            "approval_ref": "rev_b_train",
            "entries": [
                {"id": "tr_b", "raw_sha256": sha_b, "work_family_id": wf_b, "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let out = root.path().join(format!("ver_rev_lock_{run}"));
        let err = execute_freeze(&mpath, &sel_b_train, &out, StageFormat::Lossless, None, run)
            .unwrap_err();
        assert!(
            err.contains("split_lock violation via unresolved review edge"),
            "run={run}: {err}"
        );
        assert!(!out.exists());
    }

    // Resolving the edge to Rejected allows selecting B=train cleanly.
    m.edges.last_mut().unwrap().decision = EdgeDecision::Rejected;
    write_manifest_atomic(&mpath, &mut m).unwrap();
    std::fs::write(
        &sel_b_train,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m.snapshot_id,
            "approval_ref": "rev_b_train_ok",
            "entries": [
                {"id": "tr_b", "raw_sha256": sha_b, "work_family_id": wf_b, "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    execute_freeze(
        &mpath,
        &sel_b_train,
        &root.path().join("ver_rej_ok"),
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap();

    // Explicit symlink for manifest path or pool root directory MUST fail in both PLAN and RUN.
    #[cfg(unix)]
    {
        let sym_manifest = pool.join("SYMLINK_MANIFEST.json");
        std::os::unix::fs::symlink(&mpath, &sym_manifest).unwrap();
        for run in [false, true] {
            let err = execute_freeze(
                &sym_manifest,
                &sel_b_train,
                &root.path().join(format!("ver_sym_m_{run}")),
                StageFormat::Lossless,
                None,
                run,
            )
            .unwrap_err();
            assert!(err.contains("symlink"), "manifest symlink run={run}: {err}");
        }

        let sym_pool = root.path().join("symlink_pool");
        std::os::unix::fs::symlink(&pool, &sym_pool).unwrap();
        for run in [false, true] {
            let err = execute_freeze(
                &sym_pool.join("INGEST_MANIFEST.json"),
                &sel_b_train,
                &root.path().join(format!("ver_sym_p_{run}")),
                StageFormat::Lossless,
                None,
                run,
            )
            .unwrap_err();
            assert!(
                err.contains("symlink"),
                "pool root symlink run={run}: {err}"
            );
        }
    }
}

#[test]
fn r3_p1_g2_blob_key_anchor_master_and_holdout_lock_validation() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();
    DynamicImage::ImageRgb8(synth_textured_artwork(180, 180, 501))
        .save_with_format(inbox.join("a.png"), ImageFormat::Png)
        .unwrap();
    DynamicImage::ImageRgb8(synth_textured_artwork(180, 180, 602))
        .save_with_format(inbox.join("b.png"), ImageFormat::Png)
        .unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "r3_g2").unwrap();
    let base = mark_all_observations_rating(&pool, "general");
    let mpath = pool.join("INGEST_MANIFEST.json");
    let shas: Vec<String> = base.blobs.keys().cloned().collect();
    let fam = family_map(&base);
    let wf0 = fam[&shas[0]].clone();

    let assert_manifest_err = |m: &mut IngestManifest, needle: &str| {
        write_manifest_atomic(&mpath, m).unwrap();
        let sel = root.path().join("sel_g2_fk.json");
        std::fs::write(
            &sel,
            serde_json::to_string_pretty(&json!({
                "ingest_snapshot_sha256": m.snapshot_id,
                "approval_ref": "g2_fk",
                "entries": [
                    {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": wf0, "decision": "keep", "split": "train"}
                ]
            }))
            .unwrap(),
        )
        .unwrap();
        let err = execute_freeze(
            &mpath,
            &sel,
            &root.path().join("ver_g2_fk"),
            StageFormat::Lossless,
            None,
            false,
        )
        .unwrap_err();
        assert!(err.contains(needle), "expected {needle:?}, got: {err}");
    };

    // 1. Blob map key disagrees with internal blob.raw_sha256.
    let mut bad_blob = base.clone();
    bad_blob.blobs.get_mut(&shas[1]).unwrap().raw_sha256 = shas[0].clone();
    assert_manifest_err(&mut bad_blob, "blob map key");

    // 2. anchor_sha256 points to another family's member.
    let mut bad_anchor = base.clone();
    bad_anchor.families.get_mut(&wf0).unwrap().anchor_sha256 = shas[1].clone();
    assert_manifest_err(&mut bad_anchor, "anchor_sha256");

    // 3. master_sha256 points to another family's member.
    let mut bad_master = base.clone();
    bad_master.families.get_mut(&wf0).unwrap().master_sha256 = shas[1].clone();
    assert_manifest_err(&mut bad_master, "master_sha256");

    // Restore clean manifest and validate holdout_lock_sha256 + holdout_lock_path read-back.
    let mut clean = base;
    write_manifest_atomic(&mpath, &mut clean).unwrap();

    let bad_lock_sel = root.path().join("sel_bad_lock.json");
    std::fs::write(
        &bad_lock_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": clean.snapshot_id,
            "holdout_lock_sha256": "not-a-sha",
            "approval_ref": "g2_lock_bad",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": wf0, "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let err_lock = execute_freeze(
        &mpath,
        &bad_lock_sel,
        &root.path().join("ver_lock_bad"),
        StageFormat::Lossless,
        None,
        false,
    )
    .unwrap_err();
    assert!(err_lock.contains("64-character hex SHA-256"), "{err_lock}");

    let lock_file = root.path().join("EVAL_PROTOCOL_LOCKED.json");
    let lock_bytes = br#"{"lock_state":"locked","unseen_holdouts":[]}"#;
    std::fs::write(&lock_file, lock_bytes).unwrap();
    let real_lock_sha = hex::encode(Sha256::digest(lock_bytes));

    let mismatch_lock_sel = root.path().join("sel_mismatch_lock.json");
    std::fs::write(
        &mismatch_lock_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": clean.snapshot_id,
            "holdout_lock_sha256": "f".repeat(64),
            "holdout_lock_path": lock_file.display().to_string(),
            "approval_ref": "g2_lock_mismatch",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": wf0, "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    assert!(
        execute_freeze(
            &mpath,
            &mismatch_lock_sel,
            &root.path().join("ver_lock_mm"),
            StageFormat::Lossless,
            None,
            false,
        )
        .unwrap_err()
        .contains("holdout_lock_sha256 mismatch")
    );

    let ok_lock_sel = root.path().join("sel_ok_lock.json");
    std::fs::write(
        &ok_lock_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": clean.snapshot_id,
            "holdout_lock_sha256": real_lock_sha,
            "holdout_lock_path": lock_file.display().to_string(),
            "approval_ref": "g2_lock_ok",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": wf0, "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let ver_ok = root.path().join("ver_lock_ok");
    let res = execute_freeze(
        &mpath,
        &ok_lock_sel,
        &ver_ok,
        StageFormat::Lossless,
        None,
        true,
    )
    .unwrap();
    assert_eq!(res["holdout_lock_verified"], true);
}

#[test]
fn r3_p1_g5_jpeg_cumulative_metadata_limit_rejected() {
    let base_jpg = make_jpeg_bytes(16, 16, 7);
    assert_eq!(&base_jpg[0..2], &[0xFF, 0xD8]);
    // Inject repeated COM (0xFF 0xFE) segments totaling > MAX_METADATA_CHUNK_BYTES (16 MiB).
    let seg_payload = 60_000usize;
    let count = ((MAX_METADATA_CHUNK_BYTES as usize) / seg_payload) + 2;
    let mut bloated = Vec::with_capacity(base_jpg.len() + count * (seg_payload + 4));
    bloated.extend_from_slice(&[0xFF, 0xD8]);
    let seg_len = (seg_payload + 2) as u16;
    let mut one_seg = Vec::with_capacity(seg_payload + 4);
    one_seg.extend_from_slice(&[0xFF, 0xFE]);
    one_seg.extend_from_slice(&seg_len.to_be_bytes());
    one_seg.resize(seg_payload + 4, b'A');
    for _ in 0..count {
        bloated.extend_from_slice(&one_seg);
    }
    bloated.extend_from_slice(&base_jpg[2..]);

    let err = verify_image_bytes(&bloated).unwrap_err();
    assert!(
        err.contains("JPEG metadata segment") && err.contains("exceeds metadata limit"),
        "expected JPEG metadata cap rejection, got: {err}"
    );
}

#[test]
fn r3_p1_g8_rfc850_sliding_50_year_window_and_strict_whitespace() {
    // 2070-01-01T00:00:00Z == 3_155_760_000
    let y2070 = 3_155_760_000u64;
    assert_eq!(
        parse_retry_after("Wednesday, 01-Jan-70 00:00:02 GMT", y2070),
        Some(Duration::from_secs(2))
    );
    // Relative to 2026-11-30T00:00:00Z (1_795_996_800), year 70 is 2070 (44 yrs ahead, <= 50), not 1970.
    let d_2026 = parse_retry_after("Wednesday, 01-Jan-70 00:00:02 GMT", 1_795_996_800).unwrap();
    assert!(
        d_2026 > Duration::from_secs(86_400 * 365 * 40),
        "2070 RFC 850 date relative to 2026 must be future, got {d_2026:?}"
    );
    // Reject non-canonical extra internal spaces or tabs in all 3 date formats.
    for bad_ws in [
        "Sun,  06 Nov 1994 08:49:37 GMT",
        "Sun,\t06 Nov 1994 08:49:37 GMT",
        "Sunday,  06-Nov-94 08:49:37 GMT",
        "Sunday,\t06-Nov-94 08:49:37 GMT",
        "Sun  Nov  6 08:49:37 1994",
        "Sun Nov   6 08:49:37 1994",
    ] {
        assert_eq!(
            parse_retry_after(bad_ws, 784_111_767),
            None,
            "extra whitespace {bad_ws:?} must be rejected"
        );
    }
}

#[test]
fn r3_p1_cli_mutual_exclusion_and_p2_portable_unicode_id_parity() {
    let root = tempfile::tempdir().unwrap();
    let stub = root.path().join("stub");
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&stub).unwrap();
    std::fs::create_dir_all(&inbox).unwrap();
    std::fs::write(inbox.join("a.png"), make_png_bytes(120, 100, 17)).unwrap();
    std::fs::write(inbox.join("b.png"), make_png_bytes(120, 100, 83)).unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "r3_cli").unwrap();
    let m = mark_all_observations_rating(&pool, "general");
    let mpath = pool.join("INGEST_MANIFEST.json");
    let shas: Vec<String> = m.blobs.keys().cloned().collect();
    let fam = family_map(&m);

    // 1. CLI --ingest-only combined with --manifest/--selection MUST be refused even with --rating-tier/--allow-mature.
    let valid_sel = root.path().join("sel_valid.json");
    std::fs::write(
        &valid_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m.snapshot_id,
            "approval_ref": "r3_cli_mutex",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let ver_mutex = root.path().join("ver_mutex");
    for extra_flag in ["--rating-tier", "--allow-mature"] {
        let mut args = vec![
            "stage",
            "--ingest-only",
            "--manifest",
            mpath.to_str().unwrap(),
            "--selection",
            valid_sel.to_str().unwrap(),
            "--out-dir",
            ver_mutex.to_str().unwrap(),
        ];
        if extra_flag == "--rating-tier" {
            args.extend(["--rating-tier", "sfw"]);
        } else {
            args.push("--allow-mature");
        }
        let out = artfetch_cmd_offline(&stub).args(&args).output().unwrap();
        assert!(
            !out.status.success(),
            "--ingest-only with --manifest/--selection ({extra_flag}) must fail"
        );
        let stderr = String::from_utf8_lossy(&out.stderr);
        assert!(stderr.contains("conflicting flags"), "{stderr}");
    }

    // 2. P2: NFC ("Caf\u{00e9}") and NFD ("Cafe\u{0301}") must get identical refusal in BOTH PLAN and RUN.
    let unicode_sel = root.path().join("sel_unicode.json");
    std::fs::write(
        &unicode_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m.snapshot_id,
            "approval_ref": "r3_unicode",
            "entries": [
                {"id": "Caf\u{00e9}", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"},
                {"id": "Cafe\u{0301}", "raw_sha256": shas[1], "work_family_id": fam[&shas[1]], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let out = root.path().join(format!("ver_uni_{run}"));
        let err = execute_freeze(&mpath, &unicode_sel, &out, StageFormat::Lossless, None, run)
            .unwrap_err();
        assert!(err.contains("non-ASCII"), "run={run}: {err}");
        assert!(!out.exists());
    }
}

#[test]
fn r4_p1_g5_post_sos_jpeg_metadata_flood_and_grayscale_peak_budget() {
    // 1. Build a valid baseline JPEG, then splice >16 MiB of COM (0xFF 0xFE) segments AFTER SOS
    // and right BEFORE EOI (0xFF 0xD9). The JPEG metadata walker must scan past SOS to EOI.
    let img = RgbImage::from_pixel(32, 32, Rgb([120, 160, 200]));
    let mut base_jpg = Vec::new();
    DynamicImage::ImageRgb8(img)
        .write_to(&mut Cursor::new(&mut base_jpg), ImageFormat::Jpeg)
        .unwrap();
    assert!(base_jpg.len() >= 4 && base_jpg.ends_with(&[0xFF, 0xD9]));
    let body_without_eoi = &base_jpg[..base_jpg.len() - 2];

    // Control: a small 64-byte post-SOS COM segment before EOI stays accepted.
    let mut small_post_sos = Vec::from(body_without_eoi);
    small_post_sos.extend_from_slice(&[0xFF, 0xFE]);
    small_post_sos.extend_from_slice(&(66u16).to_be_bytes());
    small_post_sos.resize(small_post_sos.len() + 64, b'A');
    small_post_sos.extend_from_slice(&[0xFF, 0xD9]);
    assert!(verify_image_bytes(&small_post_sos).is_ok());

    // Flood: 270 x 64 KiB = ~17.3 MiB (> 16 MiB) post-SOS COM segments MUST be rejected.
    let mut flood_jpg = Vec::with_capacity(base_jpg.len() + 270 * 65_530);
    flood_jpg.extend_from_slice(body_without_eoi);
    let com_payload_len = 65_500usize;
    let com_seg_len = (com_payload_len + 2) as u16;
    for _ in 0..270 {
        flood_jpg.extend_from_slice(&[0xFF, 0xFE]);
        flood_jpg.extend_from_slice(&com_seg_len.to_be_bytes());
        flood_jpg.resize(flood_jpg.len() + com_payload_len, b'Z');
    }
    flood_jpg.extend_from_slice(&[0xFF, 0xD9]);
    let err = verify_image_bytes(&flood_jpg).unwrap_err();
    assert!(
        err.contains("JPEG metadata segment 0xFFFE") && err.contains("exceeds metadata limit"),
        "expected post-SOS COM flood rejection, got: {err}"
    );

    // 2. 512x512 grayscale (L8) PNG must reserve >= 1,835,008 bytes (covers RGBA8 + RGB8 peak),
    // not naive 2 * 262,144 = 524,288 bytes.
    let gray = image::GrayImage::from_pixel(512, 512, image::Luma([128u8]));
    let mut gray_png = Vec::new();
    DynamicImage::ImageLuma8(gray)
        .write_to(&mut Cursor::new(&mut gray_png), ImageFormat::Png)
        .unwrap();
    let (_info, decoded) = verify_and_decode_image_bytes(&gray_png, false).unwrap();
    assert_eq!(
        decoded.budget_reserved_bytes(),
        estimated_decode_peak_bytes(512, 512, 512 * 512)
    );
    assert!(
        decoded.budget_reserved_bytes() >= 1_835_008,
        "L8 512x512 reserved only {} bytes (< 1,835,008 RGBA+RGB peak)",
        decoded.budget_reserved_bytes()
    );
}

#[test]
fn r4_p1_g8_rfc850_exact_50th_anniversary_three_point_check() {
    // now = 2026-11-30T12:00:00Z == 1_796_040_000
    // exact 50th anniversary = 2076-11-30T12:00:00Z (18,263 days = 1,577,923,200 seconds ahead)
    let now_2026 = 1_796_040_000u64;
    assert_eq!(
        parse_retry_after("Monday, 30-Nov-76 11:59:59 GMT", now_2026),
        Some(Duration::from_secs(1_577_923_199))
    );
    assert_eq!(
        parse_retry_after("Monday, 30-Nov-76 12:00:00 GMT", now_2026),
        Some(Duration::from_secs(1_577_923_200))
    );
    // 1 second past the 50th anniversary rolls back 100 years to 1976-11-30T12:00:01Z -> 0s wait.
    assert_eq!(
        parse_retry_after("Monday, 30-Nov-76 12:00:01 GMT", now_2026),
        Some(Duration::from_secs(0))
    );

    // Century-wrap check: now = 2076-11-30T12:00:00Z == 3_373_963_200
    let now_2076 = 3_373_963_200u64;
    assert!(
        parse_retry_after("Thursday, 01-Jan-05 00:00:00 GMT", now_2076).unwrap()
            > Duration::from_secs(86_400 * 365 * 28),
        "2105 must be interpreted as future relative to 2076"
    );
    // 2076-11-30 -> 2126-11-30 spans 50 years with 11 leap days (2100 is NOT a leap year):
    // 18,261 days * 86,400 = 1,577,750,400 seconds.
    assert_eq!(
        parse_retry_after("Saturday, 30-Nov-26 12:00:00 GMT", now_2076),
        Some(Duration::from_secs(1_577_750_400))
    );
    assert_eq!(
        parse_retry_after("Saturday, 30-Nov-26 12:00:01 GMT", now_2076),
        Some(Duration::from_secs(0))
    );
}

#[test]
fn r4_p2_staged_filename_255_byte_limit_plan_and_run_parity() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();
    std::fs::write(inbox.join("img.png"), make_png_bytes(120, 100, 41)).unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "r4_p2").unwrap();
    let m = mark_all_observations_rating(&pool, "general");
    let mpath = pool.join("INGEST_MANIFEST.json");
    let sha = m.blobs.keys().next().unwrap().clone();
    let fam = family_map(&m);

    // 251-char ASCII ID + ".png" (4 bytes) == 255 bytes -> MUST succeed in BOTH PLAN and RUN.
    let id_251 = "a".repeat(251);
    let sel_ok = root.path().join("sel_251.json");
    std::fs::write(
        &sel_ok,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m.snapshot_id,
            "approval_ref": "r4_p2_251",
            "entries": [
                {"id": id_251, "raw_sha256": sha, "work_family_id": fam[&sha], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    let out_ok = root.path().join("ver_251");
    assert!(execute_freeze(&mpath, &sel_ok, &out_ok, StageFormat::Lossless, None, false).is_ok());
    assert!(execute_freeze(&mpath, &sel_ok, &out_ok, StageFormat::Lossless, None, true).is_ok());
    assert!(out_ok.join("train").join(format!("{id_251}.png")).is_file());

    // 252-char ASCII ID + ".png" (4 bytes) == 256 bytes -> MUST fail identically in BOTH PLAN and RUN.
    let id_252 = "b".repeat(252);
    let sel_too_long = root.path().join("sel_252.json");
    std::fs::write(
        &sel_too_long,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m.snapshot_id,
            "approval_ref": "r4_p2_252",
            "entries": [
                {"id": id_252, "raw_sha256": sha, "work_family_id": fam[&sha], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let out_bad = root.path().join(format!("ver_252_{run}"));
        let err = execute_freeze(
            &mpath,
            &sel_too_long,
            &out_bad,
            StageFormat::Lossless,
            None,
            run,
        )
        .unwrap_err();
        assert!(
            err.contains("255-byte filesystem limit"),
            "run={run}: expected 255-byte filename rejection, got: {err}"
        );
        assert!(!out_bad.exists());
    }
}

#[test]
fn r5_p1_g5_resize_peak_budget_covers_float_intermediate_and_permit_lifetime() {
    let gray = image::GrayImage::from_pixel(512, 512, image::Luma([128u8]));
    let mut gray_png = Vec::new();
    DynamicImage::ImageLuma8(gray)
        .write_to(&mut Cursor::new(&mut gray_png), ImageFormat::Png)
        .unwrap();

    let (_info, decoded) = verify_and_decode_image_bytes(&gray_png, false).unwrap();
    let expected_peak = estimated_decode_peak_bytes(512, 512, 512 * 512);
    assert_eq!(decoded.budget_reserved_bytes(), expected_peak);
    // Must cover Rgba32F 512x511 resize intermediate (~4.97 MiB) + full write_stage_asset peak (~5.76 MiB).
    assert!(
        expected_peak >= 5_758_190,
        "L8 512x512 peak reservation {expected_peak} does not cover full Lanczos3 resize heap peak"
    );

    // Moving pixels via into_parts() MUST keep the budget permit live until processing finishes.
    let (img, permit) = decoded.into_parts();
    assert!(
        current_decode_budget_in_use_bytes() >= expected_peak,
        "budget permit released prematurely while image pixels remain live"
    );
    let rgb = artfetch::stage::flatten_to_white_rgb(img);
    let _resized = image::imageops::resize(&rgb, 511, 511, image::imageops::FilterType::Lanczos3);
    assert!(
        current_decode_budget_in_use_bytes() >= expected_peak,
        "budget permit dropped before resize completed"
    );
    drop(permit);
}

#[test]
fn r5_p1_l2_exact_f64_roundtrip_530_and_cli_plan_run_parity() {
    let root = tempfile::tempdir().unwrap();
    let stub = root.path().join("stub");
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&stub).unwrap();
    std::fs::create_dir_all(&inbox).unwrap();
    std::fs::write(inbox.join("a.png"), make_png_bytes(120, 100, 51)).unwrap();
    std::fs::write(inbox.join("b.png"), make_png_bytes(120, 100, 97)).unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "r5_f64").unwrap();
    let base = mark_all_observations_rating(&pool, "general");
    let shas: Vec<String> = base.blobs.keys().cloned().collect();
    let fam = family_map(&base);

    // Build 530 finite f64 values: 10 exact edge cases + 520 deterministic finite bit patterns.
    let mut vals: Vec<f64> = vec![
        0.9999999999999999,
        1e-34,
        -0.0,
        0.0,
        1e-5,
        -1e-6,
        1e16,
        1.234e-6,
        f64::MIN_POSITIVE,
        5e-324,
    ];
    let mut rng_state = 0x9E37_79B9_7F4A_7C15u64;
    while vals.len() < 530 {
        rng_state ^= rng_state << 13;
        rng_state ^= rng_state >> 7;
        rng_state ^= rng_state << 17;
        let bits = rng_state;
        let f = f64::from_bits(bits);
        if f.is_finite() {
            vals.push(f);
        }
    }
    assert_eq!(vals.len(), 530);

    // Verify 530/530 bit-exact f64 and snapshot_id roundtrip through JSON write + parse_manifest_bytes.
    let mpath = pool.join("INGEST_MANIFEST.json");
    for (idx, &val) in vals.iter().enumerate() {
        let mut m = base.clone();
        m.edges = vec![FamilyEdge {
            left_sha256: shas[0].clone(),
            right_sha256: shas[1].clone(),
            reason: ClusterReason::RegisteredCrop,
            decision: EdgeDecision::Rejected,
            evidence: MatchEvidence {
                algorithm: "artfetch.family/multiscale-v1".to_string(),
                dhash_distance: None,
                phash_distance: None,
                fit: Some(CropFit {
                    scale: 1.0006,
                    tx: val,
                    ty: val,
                    inliers: 16,
                    textured_tiles: 20,
                    matched_tiles: 12,
                    occupied_cells: 8,
                    overlap_box: [0, 0, 100, 100],
                }),
                review_ref: None,
            },
        }];
        let expected_snap = compute_snapshot_id(&m);
        m.snapshot_id = expected_snap.clone();
        let raw_json = serde_json::to_vec(&m).unwrap();
        let reparsed = parse_manifest_bytes(&raw_json, &mpath).unwrap();
        let fit = reparsed.edges[0].evidence.fit.as_ref().unwrap();
        assert_eq!(
            fit.ty.to_bits(),
            val.to_bits(),
            "case #{idx} ({val:?}) lost precision on reparse (got {:?})",
            fit.ty
        );
        assert_eq!(
            compute_snapshot_id(&reparsed),
            expected_snap,
            "case #{idx} ({val:?}) snapshot_id drifted on reparse"
        );
    }

    // Real CLI PLAN and RUN on Astra's exact failing cases: 0.9999999999999999 and 1e-34 -> 0/0.
    for (tag, val) in [
        ("near_one", 0.9999999999999999_f64),
        ("tiny_e34", 1e-34_f64),
    ] {
        let mut m = base.clone();
        m.edges = vec![FamilyEdge {
            left_sha256: shas[0].clone(),
            right_sha256: shas[1].clone(),
            reason: ClusterReason::RegisteredCrop,
            decision: EdgeDecision::Rejected,
            evidence: MatchEvidence {
                algorithm: "artfetch.family/multiscale-v1".to_string(),
                dhash_distance: None,
                phash_distance: None,
                fit: Some(CropFit {
                    scale: 1.0,
                    tx: 0.0,
                    ty: val,
                    inliers: 16,
                    textured_tiles: 20,
                    matched_tiles: 12,
                    occupied_cells: 8,
                    overlap_box: [0, 0, 100, 100],
                }),
                review_ref: None,
            },
        }];
        write_manifest_atomic(&mpath, &mut m).unwrap();
        let sel = root.path().join(format!("sel_{tag}.json"));
        std::fs::write(
            &sel,
            serde_json::to_string_pretty(&json!({
                "ingest_snapshot_sha256": m.snapshot_id,
                "approval_ref": format!("r5_f64_{tag}"),
                "entries": [
                    {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": fam[&shas[0]], "decision": "keep", "split": "train"}
                ]
            }))
            .unwrap(),
        )
        .unwrap();
        let out_dir = root.path().join(format!("ver_{tag}"));
        let plan_out = artfetch_cmd_offline(&stub)
            .args([
                "stage",
                "--manifest",
                mpath.to_str().unwrap(),
                "--selection",
                sel.to_str().unwrap(),
                "--out-dir",
                out_dir.to_str().unwrap(),
            ])
            .output()
            .unwrap();
        assert!(
            plan_out.status.success(),
            "PLAN failed for {tag} ({val:?}): {}",
            String::from_utf8_lossy(&plan_out.stderr)
        );
        let run_out = artfetch_cmd_offline(&stub)
            .args([
                "stage",
                "--manifest",
                mpath.to_str().unwrap(),
                "--selection",
                sel.to_str().unwrap(),
                "--out-dir",
                out_dir.to_str().unwrap(),
                "--run",
            ])
            .output()
            .unwrap();
        assert!(
            run_out.status.success(),
            "RUN failed for {tag} ({val:?}): {}",
            String::from_utf8_lossy(&run_out.stderr)
        );
    }
}

#[test]
fn r5_p2_mislabeled_manifest_format_webp_as_png_plan_and_run_parity() {
    let root = tempfile::tempdir().unwrap();
    let inbox = root.path().join("in");
    let pool = root.path().join("pool");
    std::fs::create_dir_all(&inbox).unwrap();

    // Write a real lossless WebP file into inbox and ingest it.
    let img = RgbImage::from_pixel(96, 96, Rgb([90, 140, 210]));
    let mut webp_bytes = Vec::new();
    DynamicImage::ImageRgb8(img)
        .write_to(&mut Cursor::new(&mut webp_bytes), ImageFormat::WebP)
        .unwrap();
    std::fs::write(inbox.join("real.webp"), &webp_bytes).unwrap();

    let _ = ingest_local_dir(&inbox, &pool, "r5_webp").unwrap();
    let mut m = mark_all_observations_rating(&pool, "general");
    let mpath = pool.join("INGEST_MANIFEST.json");
    let sha = m.blobs.keys().next().unwrap().clone();
    let fam = family_map(&m);
    assert_eq!(m.blobs[&sha].raw_format, "webp");

    // Mislabel manifest raw_format as "png" while leaving real WebP bytes/SHA untouched and recomputing snapshot_id.
    m.blobs.get_mut(&sha).unwrap().raw_format = "png".to_string();
    write_manifest_atomic(&mpath, &mut m).unwrap();

    // 251-char ID would be 255 B as .png vs 256 B as .webp; BOTH PLAN and RUN MUST reject identically (1/1).
    let id_251 = "w".repeat(251);
    let sel = root.path().join("sel_mislabeled.json");
    std::fs::write(
        &sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": m.snapshot_id,
            "approval_ref": "r5_mislabeled_webp",
            "entries": [
                {"id": id_251, "raw_sha256": sha, "work_family_id": fam[&sha], "decision": "keep", "split": "train"}
            ]
        }))
        .unwrap(),
    )
    .unwrap();
    for run in [false, true] {
        let out = root.path().join(format!("ver_mis_{run}"));
        let err = execute_freeze(&mpath, &sel, &out, StageFormat::Lossless, None, run).unwrap_err();
        assert!(
            err.contains("raw_format mismatch"),
            "run={run}: expected raw_format mismatch refusal, got: {err}"
        );
        assert!(!out.exists());
    }
}

#[test]
fn r6_p1_g5_resize_branches_and_verify_pair_budget_accounting() {
    let root = tempfile::tempdir().unwrap();
    let gray = image::GrayImage::from_pixel(512, 512, image::Luma([128u8]));
    let src_l8 = root.path().join("l8_512.png");
    DynamicImage::ImageLuma8(gray)
        .save_with_format(&src_l8, ImageFormat::Png)
        .unwrap();

    // Both Lossless PNG resize and Jpeg95 resize branches must complete cleanly with source
    // pixel buffers dropped before permit release.
    let out_png = root.path().join("out_png");
    let out_jpg = root.path().join("out_jpg");
    std::fs::create_dir_all(&out_png).unwrap();
    std::fs::create_dir_all(&out_jpg).unwrap();
    let info_png = write_stage_asset(
        &src_l8,
        &out_png,
        "l8_resized",
        StageFormat::Lossless,
        Some(511),
    )
    .unwrap();
    assert_eq!(info_png.staged_wh, (511, 511));
    assert_eq!(info_png.output_ext, "png");
    let info_jpg = write_stage_asset(
        &src_l8,
        &out_jpg,
        "l8_resized",
        StageFormat::Jpeg95,
        Some(511),
    )
    .unwrap();
    assert_eq!(info_jpg.staged_wh, (511, 511));
    assert_eq!(info_jpg.output_ext, "jpg");

    // verify_pair_work_budget_bytes accounts for retained fingerprint pixels + 4-way Lanczos3 buffers.
    let p_a = root.path().join("pair_a.png");
    let p_b = root.path().join("pair_b.png");
    let bytes_a = make_png_bytes(256, 256, 77);
    let mut img_b = image::load_from_memory(&bytes_a).unwrap().to_rgb8();
    // Perturb 1 pixel slightly so SHA differs while FullFrame match succeeds.
    img_b.put_pixel(0, 0, Rgb([1, 2, 3]));
    let mut bytes_b = Vec::new();
    DynamicImage::ImageRgb8(img_b)
        .write_to(&mut Cursor::new(&mut bytes_b), ImageFormat::Png)
        .unwrap();
    std::fs::write(&p_a, &bytes_a).unwrap();
    std::fs::write(&p_b, &bytes_b).unwrap();
    let sha_a = hex::encode(Sha256::digest(&bytes_a));
    let sha_b = hex::encode(Sha256::digest(&bytes_b));
    let fp_a = artfetch::family::fingerprint_file_verified(&sha_a, &p_a).unwrap();
    let fp_b = artfetch::family::fingerprint_file_verified(&sha_b, &p_b).unwrap();
    let pair_budget = artfetch::family::verify_pair_work_budget_bytes(&fp_a, &fp_b);
    assert!(
        pair_budget >= 1_000_000,
        "verify_pair work budget {pair_budget} too small to cover retained fingerprints + resize intermediates"
    );
    let edge = artfetch::family::verify_pair(&fp_a, &fp_b).expect("expected FullFrame match");
    assert_eq!(edge.reason, ClusterReason::FullFrame);
    assert_eq!(edge.decision, EdgeDecision::Accepted);
    assert!(
        pair_budget >= 1_515_616,
        "256x256 verify_pair work budget {pair_budget} must cover measured 1,515,616 B heap peak"
    );
}

#[test]
fn r7_p1_g5_rgb16_rgba16_resize_budget_exactness_and_oversized_permit_rejection() {
    let root = tempfile::tempdir().unwrap();

    // 1. RGBA8, RGB16, and RGBA16 512x512 lossless PNGs must reserve >= full stage resize heap peak.
    let rgba8 = image::RgbaImage::from_pixel(512, 512, image::Rgba([90, 120, 150, 255]));
    let mut rgba8_png = Vec::new();
    DynamicImage::ImageRgba8(rgba8)
        .write_to(&mut Cursor::new(&mut rgba8_png), ImageFormat::Png)
        .unwrap();
    let (_info8, dec8) = verify_and_decode_image_bytes(&rgba8_png, false).unwrap();
    assert!(
        dec8.budget_reserved_bytes() >= 6_287_593,
        "RGBA8 512x512 reserved {} (< 6,287,593 measured full stage peak)",
        dec8.budget_reserved_bytes()
    );
    drop(dec8);

    let rgb16 = image::ImageBuffer::<image::Rgb<u16>, Vec<u16>>::from_pixel(
        512,
        512,
        image::Rgb([1000, 2000, 3000]),
    );
    let mut rgb16_png = Vec::new();
    DynamicImage::ImageRgb16(rgb16)
        .write_to(&mut Cursor::new(&mut rgb16_png), ImageFormat::Png)
        .unwrap();
    let (_info16, dec16) = verify_and_decode_image_bytes(&rgb16_png, false).unwrap();
    assert!(
        dec16.budget_reserved_bytes() >= 7_342_315,
        "RGB16 512x512 reserved {} (< 7,342,315 measured full stage peak)",
        dec16.budget_reserved_bytes()
    );
    drop(dec16);

    let rgba16 = image::ImageBuffer::<image::Rgba<u16>, Vec<u16>>::from_pixel(
        512,
        512,
        image::Rgba([1000, 2000, 3000, 65535]),
    );
    let mut rgba16_png = Vec::new();
    DynamicImage::ImageRgba16(rgba16)
        .write_to(&mut Cursor::new(&mut rgba16_png), ImageFormat::Png)
        .unwrap();
    let (_infoa16, deca16) = verify_and_decode_image_bytes(&rgba16_png, false).unwrap();
    assert!(
        deca16.budget_reserved_bytes() >= 8_388_848,
        "RGBA16 512x512 reserved {} (< 8,388,848 measured full stage peak)",
        deca16.budget_reserved_bytes()
    );
    drop(deca16);

    // End-to-end write_stage_asset lossless resize on RGB16 & RGBA16 succeeds cleanly.
    let src_rgb16 = root.path().join("rgb16_512.png");
    let src_rgba16 = root.path().join("rgba16_512.png");
    std::fs::write(&src_rgb16, &rgb16_png).unwrap();
    std::fs::write(&src_rgba16, &rgba16_png).unwrap();
    let out_dir = root.path().join("out_16bit");
    std::fs::create_dir_all(&out_dir).unwrap();
    let st16 = write_stage_asset(
        &src_rgb16,
        &out_dir,
        "rgb16_511",
        StageFormat::Lossless,
        Some(511),
    )
    .unwrap();
    assert_eq!(st16.staged_wh, (511, 511));
    assert_eq!(st16.output_ext, "png");
    let sta16 = write_stage_asset(
        &src_rgba16,
        &out_dir,
        "rgba16_511",
        StageFormat::Lossless,
        Some(511),
    )
    .unwrap();
    assert_eq!(sta16.staged_wh, (511, 511));
    assert_eq!(sta16.output_ext, "png");

    // 2. Oversized budget requests MUST be explicitly rejected (NEVER silently clamped to cap).
    let err_over = try_acquire_pixel_work_permit(MAX_DECODE_ALLOC_BYTES + 1)
        .err()
        .expect("MAX_DECODE_ALLOC_BYTES + 1 must fail");
    assert!(
        err_over.contains("exceeds hard limit"),
        "unexpected err: {err_over}"
    );
    let err_max = try_acquire_pixel_work_permit(u64::MAX)
        .err()
        .expect("u64::MAX must fail");
    assert!(
        err_max.contains("exceeds hard limit"),
        "unexpected err: {err_max}"
    );
    let err_alias = acquire_pixel_work_permit(MAX_DECODE_ALLOC_BYTES + 1)
        .err()
        .expect("acquire_pixel_work_permit must also reject oversized requests");
    assert!(
        err_alias.contains("exceeds hard limit"),
        "unexpected err: {err_alias}"
    );

    // 3. Zero-byte request still reserves 1 byte and releases cleanly on drop.
    let p_zero = try_acquire_pixel_work_permit(0).unwrap();
    assert_eq!(p_zero.reserved_bytes(), 1);
    drop(p_zero);
}
