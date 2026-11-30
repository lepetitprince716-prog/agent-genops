use artfetch::family::{assign_families, fingerprint_from_image, verify_pair};
use artfetch::model::{ClusterReason, EdgeDecision};
use image::{DynamicImage, Rgb, RgbImage, imageops::FilterType};
use std::collections::BTreeMap;

/// Deterministic richly-textured synthetic artwork (high-frequency non-periodic corners & shapes)
/// so local multi-scale crop registration can be verified offline with zero external assets.
fn synth_artwork(w: u32, h: u32, seed: u64) -> RgbImage {
    let mut img = RgbImage::new(w, h);
    let mut state = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ 0xBF58_476D_1CE4_E5B9;
    let mut next_u32 = || {
        state ^= state >> 12;
        state ^= state << 25;
        state ^= state >> 27;
        (state.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 32) as u32
    };

    // Base soft gradient distinct per seed
    let r_base = (next_u32() % 60) as i32 + 30;
    let g_base = (next_u32() % 60) as i32 + 30;
    let b_base = (next_u32() % 60) as i32 + 30;
    for (x, y, px) in img.enumerate_pixels_mut() {
        let r = (r_base + ((x * 90 / w) as i32)).clamp(0, 255) as u8;
        let g = (g_base + ((y * 90 / h) as i32)).clamp(0, 255) as u8;
        let b = (b_base + (((x + y) * 50 / (w + h)) as i32)).clamp(0, 255) as u8;
        *px = Rgb([r, g, b]);
    }

    // Stamp 140 crisp contrasting rectangles & diagonal bars to produce rich corner keypoints.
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

#[test]
fn multipage_four_distinct_compositions_stay_four_families() {
    let fps: Vec<_> = (0..4u64)
        .map(|i| {
            let img = DynamicImage::ImageRgb8(synth_artwork(640, 640, 100 + i * 37));
            fingerprint_from_image(&format!("sha_page_{i:02}"), &img)
        })
        .collect();
    let obs = BTreeMap::new();
    let (families, edges) = assign_families(&fps, &obs);
    assert!(
        edges.is_empty(),
        "expected 0 false edges across 4 distinct pages, got {edges:?}"
    );
    assert_eq!(families.len(), 4);
}

#[test]
fn three_variant_edges_form_two_families_and_are_order_invariant() {
    let master_a = synth_artwork(640, 880, 701);
    // Variant A1: tight bust/upper crop resized back up to similar size.
    let crop_a1_raw = image::imageops::crop_imm(&master_a, 80, 60, 440, 560).to_image();
    let crop_a1 = image::imageops::resize(&crop_a1_raw, 520, 662, FilterType::Lanczos3);
    // Variant A2: horizontal 16:9 recomposition taking a wide middle band of master A.
    let crop_a2_raw = image::imageops::crop_imm(&master_a, 20, 220, 600, 340).to_image();
    let crop_a2 = image::imageops::resize(&crop_a2_raw, 720, 408, FilterType::Lanczos3);

    let master_b = synth_artwork(700, 700, 919);
    // Variant B1: tight square crop from master B.
    let crop_b1_raw = image::imageops::crop_imm(&master_b, 120, 100, 460, 460).to_image();
    let crop_b1 = image::imageops::resize(&crop_b1_raw, 560, 560, FilterType::Lanczos3);

    let fp_a = fingerprint_from_image("sha_a_master", &DynamicImage::ImageRgb8(master_a));
    let fp_a1 = fingerprint_from_image("sha_a_crop1", &DynamicImage::ImageRgb8(crop_a1));
    let fp_a2 = fingerprint_from_image("sha_a_wide2", &DynamicImage::ImageRgb8(crop_a2));
    let fp_b = fingerprint_from_image("sha_b_master", &DynamicImage::ImageRgb8(master_b));
    let fp_b1 = fingerprint_from_image("sha_b_crop1", &DynamicImage::ImageRgb8(crop_b1));

    // Verify all 3 intended variant pairs match and cross-master pair does not.
    let e_a1 = verify_pair(&fp_a, &fp_a1).expect("master_a <-> crop_a1 must match");
    assert_eq!(e_a1.decision, EdgeDecision::Accepted);
    assert_eq!(e_a1.reason, ClusterReason::RegisteredCrop);
    let e_a2 = verify_pair(&fp_a, &fp_a2).expect("master_a <-> crop_a2 must match");
    assert_eq!(e_a2.decision, EdgeDecision::Accepted);
    let e_b1 = verify_pair(&fp_b, &fp_b1).expect("master_b <-> crop_b1 must match");
    assert_eq!(e_b1.decision, EdgeDecision::Accepted);
    assert!(verify_pair(&fp_a, &fp_b).is_none());

    let obs = BTreeMap::new();
    let forward = vec![
        fp_a.clone(),
        fp_a1.clone(),
        fp_a2.clone(),
        fp_b.clone(),
        fp_b1.clone(),
    ];
    let reversed = vec![fp_b1, fp_a2, fp_b, fp_a1, fp_a];

    let (fam_fwd, _) = assign_families(&forward, &obs);
    let (fam_rev, _) = assign_families(&reversed, &obs);

    assert_eq!(
        fam_fwd.len(),
        2,
        "expected 2 families (3+2), got {fam_fwd:?}"
    );
    let mut sizes: Vec<usize> = fam_fwd.values().map(|f| f.members.len()).collect();
    sizes.sort_unstable();
    assert_eq!(sizes, vec![2, 3]);
    assert_eq!(
        fam_fwd, fam_rev,
        "family assignment must be invariant to input order"
    );
}

#[test]
fn flat_white_bordered_distinct_artworks_do_not_false_merge() {
    let mut white_1 = RgbImage::from_pixel(600, 600, Rgb([255, 255, 255]));
    let mut white_2 = RgbImage::from_pixel(600, 600, Rgb([255, 255, 255]));
    let inner_1 = synth_artwork(180, 180, 11);
    let inner_2 = synth_artwork(180, 180, 22);
    image::imageops::overlay(&mut white_1, &inner_1, 210, 210);
    image::imageops::overlay(&mut white_2, &inner_2, 210, 210);

    let fp1 = fingerprint_from_image("sha_w1", &DynamicImage::ImageRgb8(white_1));
    let fp2 = fingerprint_from_image("sha_w2", &DynamicImage::ImageRgb8(white_2));
    assert!(
        verify_pair(&fp1, &fp2).is_none(),
        "distinct illustrations on heavy white background falsely merged"
    );
}
