mod common;

use artfetch::filter::{dedupe_cross_platform_items, dedupe_parent_items};
use artfetch::http::{HttpEngine, parse_retry_after, verify_image_file};
use artfetch::manifest::{ingest_local_dir, load_manifest};
use artfetch::model::{CandidateItem, StageFormat};
use artfetch::safe_path::{join_rel_under, parse_export_prefix};
use artfetch::stage::{execute_freeze, plan_stage_transform, write_stage_asset};
use common::{FakeServer, Reply};
use image::{DynamicImage, ImageFormat, Rgb, RgbImage};
use serde_json::json;
use std::io::Cursor;
use std::path::Path;
use std::time::Duration;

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

    // Shared work_family_id across train & holdout MUST be rejected.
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

    // Disjoint families freeze cleanly and preserve raw hashes.
    let ok_sel = root.path().join("ok_sel.json");
    std::fs::write(
        &ok_sel,
        serde_json::to_string_pretty(&json!({
            "ingest_snapshot_sha256": reloaded.snapshot_id,
            "holdout_lock_sha256": "lock_abc",
            "approval_ref": "review_002",
            "entries": [
                {"id": "tr_01", "raw_sha256": shas[0], "work_family_id": "wf_01", "decision": "keep", "split": "train"},
                {"id": "ho_01", "raw_sha256": shas[1], "work_family_id": "wf_02", "decision": "keep", "split": "holdout"}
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

#[test]
fn safe_path_rejects_hidden_prefixes_and_traversal() {
    assert!(parse_export_prefix(".hidden").is_err());
    assert!(parse_export_prefix("normal_prefix").is_ok());
    let root = tempfile::tempdir().unwrap();
    assert!(join_rel_under(root.path(), Path::new("../escape")).is_err());
    assert!(join_rel_under(root.path(), Path::new("raw/ab/file.png")).is_ok());
}
