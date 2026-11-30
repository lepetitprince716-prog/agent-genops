mod common;

use artfetch::filter::{dedupe_cross_platform_items, dedupe_parent_items};
use artfetch::http::{HttpEngine, decode_image_file, parse_retry_after, verify_image_file};
use artfetch::manifest::{ingest_local_dir, load_manifest, write_manifest_atomic};
use artfetch::model::{CandidateItem, EdgeDecision, IngestManifest, RatingPolicy, StageFormat};
use artfetch::safe_path::{join_rel_under, parse_export_prefix};
use artfetch::stage::{
    execute_freeze, execute_freeze_with_policy, plan_stage_transform, write_stage_asset,
};
use common::{FakeServer, Reply, artfetch_cmd_offline, make_zero_rgba_png};
use image::{DynamicImage, GenericImageView, ImageFormat, Rgb, RgbImage};
use serde_json::json;
use std::collections::BTreeMap;
use std::io::Cursor;
use std::path::Path;
use std::time::{Duration, Instant};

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
    let eng = HttpEngine::new(2, 15).unwrap();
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
    let reloaded = load_manifest(&mpath).unwrap();
    assert_eq!(reloaded.snapshot_id, manifest.snapshot_id);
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
    std::fs::write(
        &ok_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": reloaded.snapshot_id,
            "holdout_lock_sha256": "lock_abc",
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
    let freeze_doc: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(ver_dir.join("image_freeze.json")).unwrap())
            .unwrap();
    assert_eq!(freeze_doc["schema"], "artfetch.image_freeze/v1");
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

    let manifest = ingest_local_dir(&inbox, &pool, "g1_batch").unwrap();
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

    let manifest = ingest_local_dir(&inbox, &pool, "g2_batch").unwrap();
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
    let eng = HttpEngine::new(2, 15).unwrap();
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

    // Freeze records accurate upright dimensions and source_orientation metadata.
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
    assert_eq!(ent["source_orientation"], 6);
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
    let eng = HttpEngine::new(2, 15).unwrap();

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
