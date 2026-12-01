use crate::http::{decode_image_file, decode_image_file_with_sha, try_acquire_pixel_work_permit};
use crate::manifest::FAMILY_ALGO_V1;
use crate::model::{
    ClusterReason, CropFit, EdgeDecision, FamilyConfidence, FamilyEdge, FamilyMember,
    IngestManifest, MatchEvidence, WorkFamily,
};
use crate::safe_path::join_rel_under;
use crate::stage::flatten_to_white_rgb;
use image::{DynamicImage, GenericImageView, GrayImage, RgbImage, imageops::FilterType};
use rayon::prelude::*;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::f64::consts::PI;
use std::path::Path;
use std::sync::LazyLock;

const WORK_MAX_EDGE: u32 = 320;
const PYRAMID_LEVELS: usize = 9;

static DCT_COS_8X32: LazyLock<[[f64; 32]; 8]> = LazyLock::new(|| {
    let mut table = [[0.0f64; 32]; 8];
    for (u, row) in table.iter_mut().enumerate() {
        let alpha = if u == 0 {
            (1.0 / 32.0f64).sqrt()
        } else {
            (2.0 / 32.0f64).sqrt()
        };
        for (i, cell) in row.iter_mut().enumerate() {
            *cell = alpha * (((2 * i + 1) as f64) * (u as f64) * PI / 64.0).cos();
        }
    }
    table
});

#[derive(Debug, Clone)]
pub struct LocalKeypoint {
    pub x: f32,
    pub y: f32,
    pub scale_k: u8,
    pub desc: [f32; 64],
}

#[derive(Debug, Clone)]
pub struct ImageFingerprint {
    pub raw_sha256: String,
    pub orig_w: u32,
    pub orig_h: u32,
    pub work_w: u32,
    pub work_h: u32,
    pub trim_box: [u32; 4],
    pub trimmed_aspect: f64,
    pub dhash128: u128,
    pub phash63: u64,
    pub low_info: bool,
    pub gray_work: GrayImage,
    pub rgb_trim: RgbImage,
    pub gray_trim: GrayImage,
    pub keypoints: Vec<LocalKeypoint>,
}

fn luma_slice_std(vals: &[f32]) -> f32 {
    if vals.is_empty() {
        return 0.0;
    }
    let n = vals.len() as f32;
    let mean = vals.iter().sum::<f32>() / n;
    let var = vals.iter().map(|v| (v - mean) * (v - mean)).sum::<f32>() / n;
    var.sqrt()
}

fn zncc_slices(a: &[f32], b: &[f32]) -> Option<f32> {
    if a.len() != b.len() || a.is_empty() {
        return None;
    }
    let n = a.len() as f32;
    let ma = a.iter().sum::<f32>() / n;
    let mb = b.iter().sum::<f32>() / n;
    let mut num = 0.0f32;
    let mut da = 0.0f32;
    let mut db = 0.0f32;
    for (&va, &vb) in a.iter().zip(b.iter()) {
        let xa = va - ma;
        let xb = vb - mb;
        num += xa * xb;
        da += xa * xa;
        db += xb * xb;
    }
    let std_a = (da / n).sqrt();
    let std_b = (db / n).sqrt();
    if std_a < 12.0 || std_b < 12.0 {
        return None;
    }
    let denom = (da * db).sqrt();
    if denom <= 1e-6 {
        return None;
    }
    Some(num / denom)
}

fn trim_border_bbox(gray: &GrayImage) -> [u32; 4] {
    let (w, h) = gray.dimensions();
    if w < 8 || h < 8 {
        return [0, 0, w, h];
    }
    let mut corners = [
        gray.get_pixel(0, 0)[0],
        gray.get_pixel(w - 1, 0)[0],
        gray.get_pixel(0, h - 1)[0],
        gray.get_pixel(w - 1, h - 1)[0],
    ];
    corners.sort_unstable();
    let bg = (i32::from(corners[1]) + i32::from(corners[2])) / 2;

    let mut min_x = w;
    let mut min_y = h;
    let mut max_x = 0u32;
    let mut max_y = 0u32;
    let mut found = false;
    for y in 0..h {
        for x in 0..w {
            let v = i32::from(gray.get_pixel(x, y)[0]);
            if (v - bg).abs() > 8 {
                found = true;
                min_x = min_x.min(x);
                min_y = min_y.min(y);
                max_x = max_x.max(x);
                max_y = max_y.max(y);
            }
        }
    }
    if !found {
        return [0, 0, w, h];
    }
    let bw = max_x - min_x + 1;
    let bh = max_y - min_y + 1;
    if bw * 2 < w || bh * 2 < h {
        return [0, 0, w, h];
    }
    [min_x, min_y, bw, bh]
}

fn compute_dhash128(gray: &GrayImage) -> u128 {
    let h_img = image::imageops::resize(gray, 9, 8, FilterType::Lanczos3);
    let mut bits = 0u128;
    for y in 0..8 {
        for x in 0..8 {
            let l = h_img.get_pixel(x, y)[0];
            let r = h_img.get_pixel(x + 1, y)[0];
            bits = (bits << 1) | u128::from(l < r);
        }
    }
    let v_img = image::imageops::resize(gray, 8, 9, FilterType::Lanczos3);
    for y in 0..8 {
        for x in 0..8 {
            let t = v_img.get_pixel(x, y)[0];
            let b = v_img.get_pixel(x, y + 1)[0];
            bits = (bits << 1) | u128::from(t < b);
        }
    }
    bits
}

fn compute_phash63(gray: &GrayImage) -> u64 {
    let small = image::imageops::resize(gray, 32, 32, FilterType::Lanczos3);
    let cos = &*DCT_COS_8X32;
    let mut temp = [[0.0f64; 8]; 32];
    for (y, row) in temp.iter_mut().enumerate() {
        for (slot, cos_u) in row.iter_mut().zip(cos.iter()) {
            let mut sum = 0.0f64;
            for (x, &c) in cos_u.iter().enumerate() {
                sum += f64::from(small.get_pixel(x as u32, y as u32)[0]) * c;
            }
            *slot = sum;
        }
    }
    let mut ac = Vec::with_capacity(63);
    for (v, cos_v) in cos.iter().enumerate() {
        for u in 0..8 {
            if u == 0 && v == 0 {
                continue;
            }
            let sum: f64 = cos_v
                .iter()
                .zip(temp.iter())
                .map(|(&c, row)| c * row[u])
                .sum();
            ac.push(sum);
        }
    }
    let mut sorted = ac.clone();
    sorted.sort_by(|a, b| a.total_cmp(b));
    let median = sorted[31];
    let mut bits = 0u64;
    for val in ac {
        bits = (bits << 1) | u64::from(val > median);
    }
    bits
}

fn sample_bilinear(gray: &GrayImage, fx: f32, fy: f32) -> f32 {
    let (w, h) = gray.dimensions();
    let x0 = fx.floor().clamp(0.0, (w - 1) as f32) as u32;
    let y0 = fy.floor().clamp(0.0, (h - 1) as f32) as u32;
    let x1 = (x0 + 1).min(w - 1);
    let y1 = (y0 + 1).min(h - 1);
    let dx = (fx - x0 as f32).clamp(0.0, 1.0);
    let dy = (fy - y0 as f32).clamp(0.0, 1.0);
    let p00 = f32::from(gray.get_pixel(x0, y0)[0]);
    let p10 = f32::from(gray.get_pixel(x1, y0)[0]);
    let p01 = f32::from(gray.get_pixel(x0, y1)[0]);
    let p11 = f32::from(gray.get_pixel(x1, y1)[0]);
    let top = p00 + dx * (p10 - p00);
    let bot = p01 + dx * (p11 - p01);
    top + dy * (bot - top)
}

fn extract_pyramid_keypoints(gray_work: &GrayImage) -> Vec<LocalKeypoint> {
    let (base_w, base_h) = gray_work.dimensions();
    let mut out = Vec::new();
    for k in 0..PYRAMID_LEVELS {
        let scale = 2.0f64.powf(-(k as f64) / 4.0);
        let lw = ((f64::from(base_w) * scale).round() as u32).max(1);
        let lh = ((f64::from(base_h) * scale).round() as u32).max(1);
        if lw < 24 || lh < 24 {
            break;
        }
        let level_img = if k == 0 {
            gray_work.clone()
        } else {
            image::imageops::resize(gray_work, lw, lh, FilterType::Lanczos3)
        };
        let w = lw as usize;
        let h = lh as usize;
        let mut ixx = vec![0.0f32; w * h];
        let mut ixy = vec![0.0f32; w * h];
        let mut iyy = vec![0.0f32; w * h];

        for y in 1..(h - 1) {
            for x in 1..(w - 1) {
                let gx = 0.5
                    * (f32::from(level_img.get_pixel((x + 1) as u32, y as u32)[0])
                        - f32::from(level_img.get_pixel((x - 1) as u32, y as u32)[0]));
                let gy = 0.5
                    * (f32::from(level_img.get_pixel(x as u32, (y + 1) as u32)[0])
                        - f32::from(level_img.get_pixel(x as u32, (y - 1) as u32)[0]));
                let idx = y * w + x;
                ixx[idx] = gx * gx;
                ixy[idx] = gx * gy;
                iyy[idx] = gy * gy;
            }
        }

        let mut grid_best = [[(0.0f32, 0usize, 0usize); 6]; 6];
        let margin = 9usize;
        if w <= margin * 2 || h <= margin * 2 {
            continue;
        }
        let span_x = (w - margin * 2) as f32;
        let span_y = (h - margin * 2) as f32;

        for y in margin..(h - margin) {
            let cy = (((y - margin) as f32 * 6.0 / span_y).floor() as usize).min(5);
            for x in margin..(w - margin) {
                let cx = (((x - margin) as f32 * 6.0 / span_x).floor() as usize).min(5);
                let mut sxx = 0.0f32;
                let mut sxy = 0.0f32;
                let mut syy = 0.0f32;
                for dy in -2i32..=2 {
                    let yy = (y as i32 + dy) as usize;
                    for dx in -2i32..=2 {
                        let xx = (x as i32 + dx) as usize;
                        let idx = yy * w + xx;
                        sxx += ixx[idx];
                        sxy += ixy[idx];
                        syy += iyy[idx];
                    }
                }
                sxx /= 25.0;
                sxy /= 25.0;
                syy /= 25.0;
                let trace = sxx + syy;
                let diff = sxx - syy;
                let disc = (diff * diff + 4.0 * sxy * sxy).sqrt();
                let lmin = 0.5 * (trace - disc);
                if lmin < 16.0 {
                    continue;
                }
                let cur = grid_best[cy][cx];
                if lmin > cur.0 {
                    grid_best[cy][cx] = (lmin, x, y);
                }
            }
        }

        let inv_scale_x = f32::from(base_w as u16) / (lw as f32);
        let inv_scale_y = f32::from(base_h as u16) / (lh as f32);

        for row in &grid_best {
            for &(score, kx, ky) in row {
                if score < 16.0 {
                    continue;
                }
                let mut patch = [0.0f32; 64];
                for py in 0..8 {
                    let sy = ky as f32 - 8.0 + (py as f32) * (16.0 / 7.0);
                    for px in 0..8 {
                        let sx = kx as f32 - 8.0 + (px as f32) * (16.0 / 7.0);
                        patch[py * 8 + px] = sample_bilinear(&level_img, sx, sy);
                    }
                }
                let mean = patch.iter().sum::<f32>() / 64.0;
                let mut norm_sq = 0.0f32;
                for v in &mut patch {
                    *v -= mean;
                    norm_sq += *v * *v;
                }
                let norm = norm_sq.sqrt();
                if norm < 64.0 {
                    continue;
                }
                for v in &mut patch {
                    *v /= norm;
                }
                out.push(LocalKeypoint {
                    x: (kx as f32) * inv_scale_x,
                    y: (ky as f32) * inv_scale_y,
                    scale_k: k as u8,
                    desc: patch,
                });
            }
        }
    }
    out
}

pub fn fingerprint_from_owned_image(raw_sha256: &str, img: DynamicImage) -> ImageFingerprint {
    let (orig_w, orig_h) = img.dimensions();
    let rgb_full = flatten_to_white_rgb(img);
    let long_edge = orig_w.max(orig_h);
    let rgb_work = if long_edge > WORK_MAX_EDGE {
        let scale = f64::from(WORK_MAX_EDGE) / f64::from(long_edge);
        let nw = ((f64::from(orig_w) * scale).round() as u32).max(1);
        let nh = ((f64::from(orig_h) * scale).round() as u32).max(1);
        image::imageops::resize(&rgb_full, nw, nh, FilterType::Lanczos3)
    } else {
        rgb_full
    };
    let (work_w, work_h) = rgb_work.dimensions();
    let gray_work = DynamicImage::ImageRgb8(rgb_work.clone()).to_luma8();
    let trim_box = trim_border_bbox(&gray_work);
    let [tx, ty, tw, th] = trim_box;
    let gray_trim = image::imageops::crop_imm(&gray_work, tx, ty, tw, th).to_image();
    let rgb_trim = image::imageops::crop_imm(&rgb_work, tx, ty, tw, th).to_image();

    let all_luma: Vec<f32> = gray_trim.pixels().map(|p| f32::from(p[0])).collect();
    let low_info = luma_slice_std(&all_luma) < 8.0;
    let dhash128 = compute_dhash128(&gray_trim);
    let phash63 = compute_phash63(&gray_trim);
    let keypoints = if low_info {
        Vec::new()
    } else {
        extract_pyramid_keypoints(&gray_work)
    };

    ImageFingerprint {
        raw_sha256: raw_sha256.to_string(),
        orig_w,
        orig_h,
        work_w,
        work_h,
        trim_box,
        trimmed_aspect: f64::from(tw) / f64::from(th.max(1)),
        dhash128,
        phash63,
        low_info,
        gray_work,
        rgb_trim,
        gray_trim,
        keypoints,
    }
}

pub fn fingerprint_from_image(raw_sha256: &str, img: &DynamicImage) -> ImageFingerprint {
    fingerprint_from_owned_image(raw_sha256, img.clone())
}

pub fn fingerprint_file(raw_sha256: &str, path: &Path) -> Result<ImageFingerprint, String> {
    let (img, _decode_permit) = decode_image_file(path, true)?.into_parts();
    Ok(fingerprint_from_owned_image(raw_sha256, img))
}

pub fn fingerprint_file_verified(
    expected_sha256: &str,
    path: &Path,
) -> Result<ImageFingerprint, String> {
    let (decoded, actual_sha256) = decode_image_file_with_sha(path, true)?;
    if actual_sha256 != expected_sha256 {
        return Err(format!(
            "sha256 mismatch for {}: expected {expected_sha256}, disk has {actual_sha256}",
            path.display()
        ));
    }
    let (img, _decode_permit) = decoded.into_parts();
    Ok(fingerprint_from_owned_image(expected_sha256, img))
}

fn verify_full_frame(a: &ImageFingerprint, b: &ImageFingerprint) -> Option<MatchEvidence> {
    if a.low_info || b.low_info {
        return None;
    }
    let ratio_diff = (a.trimmed_aspect / b.trimmed_aspect.max(1e-6)).ln().abs();
    if ratio_diff > 0.03 {
        return None;
    }
    let d_dist = (a.dhash128 ^ b.dhash128).count_ones() as u8;
    let p_dist = (a.phash63 ^ b.phash63).count_ones() as u8;
    if d_dist > 12 || p_dist > 8 {
        return None;
    }

    let cw = a.gray_trim.width().min(b.gray_trim.width()).min(160);
    let ch = a.gray_trim.height().min(b.gray_trim.height()).min(160);
    if cw < 32 || ch < 32 {
        return None;
    }
    let ga = image::imageops::resize(&a.gray_trim, cw, ch, FilterType::Lanczos3);
    let gb = image::imageops::resize(&b.gray_trim, cw, ch, FilterType::Lanczos3);
    let ra = image::imageops::resize(&a.rgb_trim, cw, ch, FilterType::Lanczos3);
    let rb = image::imageops::resize(&b.rgb_trim, cw, ch, FilterType::Lanczos3);

    let mut textured = 0u16;
    let mut matched = 0u16;
    let mut xs = BTreeSet::new();
    let mut ys = BTreeSet::new();
    let mut rgb_diff_sum = 0.0f64;
    let mut rgb_count = 0u64;

    let mut y = 0;
    while y + 16 <= ch {
        let mut x = 0;
        while x + 16 <= cw {
            let mut va = Vec::with_capacity(256);
            let mut vb = Vec::with_capacity(256);
            for dy in 0..16 {
                for dx in 0..16 {
                    va.push(f32::from(ga.get_pixel(x + dx, y + dy)[0]));
                    vb.push(f32::from(gb.get_pixel(x + dx, y + dy)[0]));
                }
            }
            if let Some(z) = zncc_slices(&va, &vb) {
                textured += 1;
                if z >= 0.90 {
                    matched += 1;
                    xs.insert(x / 16);
                    ys.insert(y / 16);
                }
                for dy in 0..16 {
                    for dx in 0..16 {
                        let pa = ra.get_pixel(x + dx, y + dy);
                        let pb = rb.get_pixel(x + dx, y + dy);
                        for c in 0..3 {
                            rgb_diff_sum += (f64::from(pa[c]) - f64::from(pb[c])).abs();
                        }
                        rgb_count += 3;
                    }
                }
            }
            x += 16;
        }
        y += 16;
    }

    if textured < 4 || matched * 5 < textured * 4 || (xs.len() < 2 && ys.len() < 2) {
        return None;
    }
    let rgb_mad = if rgb_count > 0 {
        rgb_diff_sum / (rgb_count as f64)
    } else {
        255.0
    };
    if rgb_mad > 8.0 {
        return None;
    }

    Some(MatchEvidence {
        algorithm: FAMILY_ALGO_V1.to_string(),
        dhash_distance: Some(d_dist),
        phash_distance: Some(p_dist),
        fit: None,
        review_ref: None,
    })
}

fn dot64(a: &[f32; 64], b: &[f32; 64]) -> f32 {
    let mut s = 0.0f32;
    for i in 0..64 {
        s += a[i] * b[i];
    }
    s
}

fn fit_directional_crop(src: &ImageFingerprint, dst: &ImageFingerprint) -> Option<CropFit> {
    if src.keypoints.len() < 4 || dst.keypoints.len() < 4 {
        return None;
    }

    let mut src_by_k: [Vec<usize>; PYRAMID_LEVELS] = Default::default();
    let mut dst_by_k: [Vec<usize>; PYRAMID_LEVELS] = Default::default();
    for (i, kp) in src.keypoints.iter().enumerate() {
        src_by_k[kp.scale_k as usize].push(i);
    }
    for (j, kp) in dst.keypoints.iter().enumerate() {
        dst_by_k[kp.scale_k as usize].push(j);
    }

    // Mutual nearest neighbors per scale pair (ka, kb) with cos >= 0.93.
    let mut matches: Vec<(usize, usize, f32, f64)> = Vec::new();
    for (ka, s_idxs) in src_by_k.iter().enumerate() {
        if s_idxs.is_empty() {
            continue;
        }
        for (kb, d_idxs) in dst_by_k.iter().enumerate() {
            if d_idxs.is_empty() {
                continue;
            }
            let ratio_scale = 2.0f64.powf((kb as f64 - ka as f64) / 4.0);
            if !(0.22..=4.5).contains(&ratio_scale) {
                continue;
            }
            let mut best_for_s: Vec<(usize, f32)> = Vec::with_capacity(s_idxs.len());
            for &si in s_idxs {
                let mut best_j = usize::MAX;
                let mut best_c = -2.0f32;
                for &dj in d_idxs {
                    let c = dot64(&src.keypoints[si].desc, &dst.keypoints[dj].desc);
                    if c > best_c {
                        best_c = c;
                        best_j = dj;
                    }
                }
                best_for_s.push((best_j, best_c));
            }
            let mut best_for_d: Vec<(usize, f32)> = Vec::with_capacity(d_idxs.len());
            for &dj in d_idxs {
                let mut best_i = usize::MAX;
                let mut best_c = -2.0f32;
                for &si in s_idxs {
                    let c = dot64(&src.keypoints[si].desc, &dst.keypoints[dj].desc);
                    if c > best_c {
                        best_c = c;
                        best_i = si;
                    }
                }
                best_for_d.push((best_i, best_c));
            }
            for (pos_s, &si) in s_idxs.iter().enumerate() {
                let (dj, cos_val) = best_for_s[pos_s];
                if cos_val < 0.93 || dj == usize::MAX {
                    continue;
                }
                if let Ok(pos_d) = d_idxs.binary_search(&dj)
                    && best_for_d[pos_d].0 == si
                {
                    matches.push((si, dj, cos_val, ratio_scale));
                }
            }
        }
    }

    if matches.len() < 4 {
        return None;
    }

    let mut best_fit: Option<CropFit> = None;
    for &(si0, dj0, _, s0) in &matches {
        let a0 = &src.keypoints[si0];
        let b0 = &dst.keypoints[dj0];
        let tx0 = f64::from(b0.x) - s0 * f64::from(a0.x);
        let ty0 = f64::from(b0.y) - s0 * f64::from(a0.y);

        let mut rough: Vec<(usize, usize, f32)> = Vec::new();
        for &(si, dj, c, sm) in &matches {
            if (sm / s0).log2().abs() > 0.30 {
                continue;
            }
            let a = &src.keypoints[si];
            let b = &dst.keypoints[dj];
            let ex = s0 * f64::from(a.x) + tx0 - f64::from(b.x);
            let ey = s0 * f64::from(a.y) + ty0 - f64::from(b.y);
            if ex * ex + ey * ey <= 25.0 {
                rough.push((si, dj, c));
            }
        }
        if rough.len() < 4 {
            continue;
        }

        // Closed-form least-squares isotropic positive scale + translation.
        let n = rough.len() as f64;
        let mut ma_x = 0.0;
        let mut ma_y = 0.0;
        let mut mb_x = 0.0;
        let mut mb_y = 0.0;
        for &(si, dj, _) in &rough {
            ma_x += f64::from(src.keypoints[si].x);
            ma_y += f64::from(src.keypoints[si].y);
            mb_x += f64::from(dst.keypoints[dj].x);
            mb_y += f64::from(dst.keypoints[dj].y);
        }
        ma_x /= n;
        ma_y /= n;
        mb_x /= n;
        mb_y /= n;

        let mut num = 0.0;
        let mut den = 0.0;
        for &(si, dj, _) in &rough {
            let ax = f64::from(src.keypoints[si].x) - ma_x;
            let ay = f64::from(src.keypoints[si].y) - ma_y;
            let bx = f64::from(dst.keypoints[dj].x) - mb_x;
            let by = f64::from(dst.keypoints[dj].y) - mb_y;
            num += ax * bx + ay * by;
            den += ax * ax + ay * ay;
        }
        if den <= 1e-3 {
            continue;
        }
        let s = num / den;
        if !(0.15..=6.5).contains(&s) {
            continue;
        }
        let tx = mb_x - s * ma_x;
        let ty = mb_y - s * ma_y;

        let mut tight: Vec<(usize, usize, f32)> = Vec::new();
        for &(si, dj, c, _) in &matches {
            let a = &src.keypoints[si];
            let b = &dst.keypoints[dj];
            let ex = s * f64::from(a.x) + tx - f64::from(b.x);
            let ey = s * f64::from(a.y) + ty - f64::from(b.y);
            if ex * ex + ey * ey <= 16.0 {
                tight.push((si, dj, c));
            }
        }
        tight.sort_by(|u, v| {
            v.2.total_cmp(&u.2)
                .then_with(|| u.0.cmp(&v.0))
                .then_with(|| u.1.cmp(&v.1))
        });

        let mut indep: Vec<(usize, usize)> = Vec::new();
        for &(si, dj, _) in &tight {
            let a = &src.keypoints[si];
            let b = &dst.keypoints[dj];
            let far = indep.iter().all(|&(psi, pdj)| {
                let pa = &src.keypoints[psi];
                let pb = &dst.keypoints[pdj];
                let da2 = (a.x - pa.x).powi(2) + (a.y - pa.y).powi(2);
                let db2 = (b.x - pb.x).powi(2) + (b.y - pb.y).powi(2);
                da2 >= 144.0 && db2 >= 144.0
            });
            if far {
                indep.push((si, dj));
            }
        }
        if indep.len() < 4 {
            continue;
        }

        let (mut min_ax, mut max_ax) = (f32::MAX, f32::MIN);
        let (mut min_ay, mut max_ay) = (f32::MAX, f32::MIN);
        let (mut min_bx, mut max_bx) = (f32::MAX, f32::MIN);
        let (mut min_by, mut max_by) = (f32::MAX, f32::MIN);
        for &(si, dj) in &indep {
            let a = &src.keypoints[si];
            let b = &dst.keypoints[dj];
            min_ax = min_ax.min(a.x);
            max_ax = max_ax.max(a.x);
            min_ay = min_ay.min(a.y);
            max_ay = max_ay.max(a.y);
            min_bx = min_bx.min(b.x);
            max_bx = max_bx.max(b.x);
            min_by = min_by.min(b.y);
            max_by = max_by.max(b.y);
        }
        if (max_ax - min_ax) < 32.0
            || (max_ay - min_ay) < 32.0
            || (max_bx - min_bx) < 32.0
            || (max_by - min_by) < 32.0
        {
            continue;
        }

        // Overlap box in dst coordinates.
        let ox0 = tx.max(0.0).ceil() as u32;
        let oy0 = ty.max(0.0).ceil() as u32;
        let ox1 = (s * f64::from(src.work_w - 1) + tx)
            .min(f64::from(dst.work_w))
            .floor() as u32;
        let oy1 = (s * f64::from(src.work_h - 1) + ty)
            .min(f64::from(dst.work_h))
            .floor() as u32;
        if ox1 <= ox0 + 32 || oy1 <= oy0 + 32 {
            continue;
        }

        let mut textured_tiles = 0u16;
        let mut matched_tiles = 0u16;
        let mut cells: BTreeSet<(u32, u32)> = BTreeSet::new();
        let (mut tm_x0, mut tm_x1) = (u32::MAX, 0u32);
        let (mut tm_y0, mut tm_y1) = (u32::MAX, 0u32);

        let mut y = oy0;
        while y + 16 <= oy1 {
            let mut x = ox0;
            while x + 16 <= ox1 {
                let mut va = Vec::with_capacity(256);
                let mut vb = Vec::with_capacity(256);
                let mut inside = true;
                for dy in 0..16 {
                    let py = y + dy;
                    let sy = ((f64::from(py) - ty) / s) as f32;
                    if sy < 0.0 || sy > (src.work_h - 1) as f32 {
                        inside = false;
                        break;
                    }
                    for dx in 0..16 {
                        let px = x + dx;
                        let sx = ((f64::from(px) - tx) / s) as f32;
                        if sx < 0.0 || sx > (src.work_w - 1) as f32 {
                            inside = false;
                            break;
                        }
                        va.push(sample_bilinear(&src.gray_work, sx, sy));
                        vb.push(f32::from(dst.gray_work.get_pixel(px, py)[0]));
                    }
                    if !inside {
                        break;
                    }
                }
                if inside && let Some(z) = zncc_slices(&va, &vb) {
                    textured_tiles += 1;
                    if z >= 0.90 {
                        matched_tiles += 1;
                        tm_x0 = tm_x0.min(x);
                        tm_x1 = tm_x1.max(x + 16);
                        tm_y0 = tm_y0.min(y);
                        tm_y1 = tm_y1.max(y + 16);
                        cells.insert((x / 80, y / 80));
                    }
                }
                x += 16;
            }
            y += 16;
        }

        // Require both absolute spatial support and majority agreement across textured overlap tiles
        // so identical outer borders/frames around distinct inner artwork cannot falsely merge.
        if matched_tiles < 4
            || textured_tiles == 0
            || matched_tiles * 2 < textured_tiles
            || cells.len() < 2
            || tm_x1.saturating_sub(tm_x0) < 32
            || tm_y1.saturating_sub(tm_y0) < 32
        {
            continue;
        }

        let cand = CropFit {
            scale: (s * 10_000.0).round() / 10_000.0,
            tx: (tx * 100.0).round() / 100.0,
            ty: (ty * 100.0).round() / 100.0,
            inliers: indep.len() as u16,
            textured_tiles,
            matched_tiles,
            occupied_cells: cells.len() as u16,
            overlap_box: [
                ox0 as u16,
                oy0 as u16,
                (ox1 - ox0) as u16,
                (oy1 - oy0) as u16,
            ],
        };
        let replace = match &best_fit {
            None => true,
            Some(prev) => (cand.matched_tiles, cand.inliers) > (prev.matched_tiles, prev.inliers),
        };
        if replace {
            best_fit = Some(cand);
        }
    }

    best_fit
}

pub fn verify_pair_work_budget_bytes(a: &ImageFingerprint, b: &ImageFingerprint) -> u64 {
    let retained_a = (a.gray_trim.as_raw().len()
        + a.rgb_trim.as_raw().len()
        + a.gray_work.as_raw().len()) as u64;
    let retained_b = (b.gray_trim.as_raw().len()
        + b.rgb_trim.as_raw().len()
        + b.gray_work.as_raw().len()) as u64;
    let max_w = u64::from(a.gray_trim.width().max(b.gray_trim.width()));
    let cw = u64::from(a.gray_trim.width().min(b.gray_trim.width()).min(160));
    let ch = u64::from(a.gray_trim.height().min(b.gray_trim.height()).min(160));
    // Covers 16 B/px Rgba32F Lanczos3 intermediate + 4 resized targets (2x Luma8 + 2x Rgb8 = 8 B/px)
    // plus small Lanczos kernel/filter weight buffers.
    let resize_work = max_w
        .saturating_mul(ch)
        .saturating_mul(16)
        .saturating_add(cw.saturating_mul(ch).saturating_mul(8));
    let scratch = max_w.saturating_mul(4).max(4096);
    retained_a
        .saturating_add(retained_b)
        .saturating_add(resize_work)
        .saturating_add(scratch)
        .max(1)
}

pub fn verify_pair(a: &ImageFingerprint, b: &ImageFingerprint) -> Option<FamilyEdge> {
    let (left, right) = if a.raw_sha256 <= b.raw_sha256 {
        (a, b)
    } else {
        (b, a)
    };
    if left.raw_sha256 == right.raw_sha256 {
        return None;
    }

    let Ok(_pair_permit) =
        try_acquire_pixel_work_permit(verify_pair_work_budget_bytes(left, right))
    else {
        return None;
    };

    if let Some(ev) = verify_full_frame(left, right) {
        return Some(FamilyEdge {
            left_sha256: left.raw_sha256.clone(),
            right_sha256: right.raw_sha256.clone(),
            reason: ClusterReason::FullFrame,
            decision: EdgeDecision::Accepted,
            evidence: ev,
        });
    }

    let fit_ab = fit_directional_crop(left, right);
    let fit_ba = fit_directional_crop(right, left);
    let chosen = match (fit_ab, fit_ba) {
        (Some(f1), Some(f2)) => {
            if (f1.matched_tiles, f1.inliers) >= (f2.matched_tiles, f2.inliers) {
                Some(f1)
            } else {
                Some(f2)
            }
        }
        (Some(f), None) | (None, Some(f)) => Some(f),
        (None, None) => None,
    };

    chosen.map(|fit| FamilyEdge {
        left_sha256: left.raw_sha256.clone(),
        right_sha256: right.raw_sha256.clone(),
        reason: ClusterReason::RegisteredCrop,
        decision: EdgeDecision::Accepted,
        evidence: MatchEvidence {
            algorithm: FAMILY_ALGO_V1.to_string(),
            dhash_distance: Some((left.dhash128 ^ right.dhash128).count_ones() as u8),
            phash_distance: Some((left.phash63 ^ right.phash63).count_ones() as u8),
            fit: Some(fit),
            review_ref: None,
        },
    })
}

pub fn derive_family_id(anchor_sha256: &str) -> String {
    let mut h = Sha256::new();
    h.update(b"wf-v1\0");
    h.update(anchor_sha256.as_bytes());
    let hex_str = hex::encode(h.finalize());
    format!("wf_{}", &hex_str[..16])
}

fn canonical_pair(a: &str, b: &str) -> (String, String) {
    if a <= b {
        (a.to_string(), b.to_string())
    } else {
        (b.to_string(), a.to_string())
    }
}

/// Deterministic hub-based star clustering: every member of a visual family must have a direct
/// accepted edge to the family hub, preventing transitive A-B-C-D drift chains.
pub fn assign_families(
    fingerprints: &[ImageFingerprint],
    obs_by_sha: &BTreeMap<String, Vec<String>>,
) -> (BTreeMap<String, WorkFamily>, Vec<FamilyEdge>) {
    assign_families_with_reviewed(fingerprints, obs_by_sha, &[])
}

pub fn assign_families_with_reviewed(
    fingerprints: &[ImageFingerprint],
    obs_by_sha: &BTreeMap<String, Vec<String>>,
    reviewed_edges: &[FamilyEdge],
) -> (BTreeMap<String, WorkFamily>, Vec<FamilyEdge>) {
    let mut sorted_fps: Vec<&ImageFingerprint> = fingerprints.iter().collect();
    sorted_fps.sort_by(|a, b| a.raw_sha256.cmp(&b.raw_sha256));
    let fp_shas: BTreeSet<&str> = sorted_fps.iter().map(|fp| fp.raw_sha256.as_str()).collect();

    let mut reviewed_by_pair: BTreeMap<(String, String), FamilyEdge> = BTreeMap::new();
    for re in reviewed_edges {
        if re.reason == ClusterReason::ReviewedLink
            && re.left_sha256 != re.right_sha256
            && fp_shas.contains(re.left_sha256.as_str())
            && fp_shas.contains(re.right_sha256.as_str())
        {
            let (l, r) = canonical_pair(&re.left_sha256, &re.right_sha256);
            let mut normalized = re.clone();
            normalized.left_sha256 = l.clone();
            normalized.right_sha256 = r.clone();
            reviewed_by_pair.insert((l, r), normalized);
        }
    }

    let mut pairs = Vec::new();
    for i in 0..sorted_fps.len() {
        for j in (i + 1)..sorted_fps.len() {
            pairs.push((i, j));
        }
    }

    let auto_edges: Vec<FamilyEdge> = pairs
        .par_iter()
        .filter_map(|&(i, j)| verify_pair(sorted_fps[i], sorted_fps[j]))
        .collect();

    let mut edge_by_pair: BTreeMap<(String, String), FamilyEdge> = BTreeMap::new();
    for e in auto_edges {
        let key = canonical_pair(&e.left_sha256, &e.right_sha256);
        if reviewed_by_pair.contains_key(&key) {
            continue;
        }
        edge_by_pair.insert(key, e);
    }
    for (key, re) in reviewed_by_pair {
        edge_by_pair.insert(key, re);
    }
    let edges: Vec<FamilyEdge> = edge_by_pair.into_values().collect();

    let mut adj: BTreeMap<String, BTreeMap<String, &FamilyEdge>> = BTreeMap::new();
    let mut area_by_sha: BTreeMap<String, u64> = BTreeMap::new();
    let mut unassigned: BTreeSet<String> = BTreeSet::new();

    for fp in &sorted_fps {
        unassigned.insert(fp.raw_sha256.clone());
        area_by_sha.insert(
            fp.raw_sha256.clone(),
            u64::from(fp.orig_w) * u64::from(fp.orig_h),
        );
        adj.entry(fp.raw_sha256.clone()).or_default();
    }
    for e in &edges {
        if e.decision == EdgeDecision::Accepted {
            adj.entry(e.left_sha256.clone())
                .or_default()
                .insert(e.right_sha256.clone(), e);
            adj.entry(e.right_sha256.clone())
                .or_default()
                .insert(e.left_sha256.clone(), e);
        }
    }

    let mut families = BTreeMap::new();
    while !unassigned.is_empty() {
        // Pick the unassigned node explaining the most unassigned direct neighbors.
        let mut best_hub: Option<String> = None;
        let mut best_key: Option<(usize, u64, u64)> = None;
        for cand in &unassigned {
            let mut deg = 0usize;
            let mut weight = 0u64;
            if let Some(nbrs) = adj.get(cand) {
                for (nb, edge) in nbrs {
                    if unassigned.contains(nb) {
                        deg += 1;
                        let score = edge
                            .evidence
                            .fit
                            .as_ref()
                            .map(|f| u64::from(f.matched_tiles) * 100 + u64::from(f.inliers))
                            .unwrap_or(500);
                        weight += score;
                    }
                }
            }
            let area = *area_by_sha.get(cand).unwrap_or(&0);
            let key = (deg, area, weight);
            let better = match (&best_key, &best_hub) {
                (None, _) => true,
                (Some(prev_key), Some(prev_hub)) => {
                    key > *prev_key || (key == *prev_key && cand < prev_hub)
                }
                _ => true,
            };
            if better {
                best_key = Some(key);
                best_hub = Some(cand.clone());
            }
        }

        let hub = best_hub.unwrap();
        let mut direct_members: Vec<(String, ClusterReason)> = Vec::new();
        if let Some(nbrs) = adj.get(&hub) {
            for (nb, edge) in nbrs {
                if unassigned.contains(nb) {
                    direct_members.push((nb.clone(), edge.reason));
                }
            }
        }
        direct_members.sort_by(|a, b| a.0.cmp(&b.0));

        let mut all_shas = vec![hub.clone()];
        for (m, _) in &direct_members {
            all_shas.push(m.clone());
        }
        all_shas.sort();
        for s in &all_shas {
            unassigned.remove(s);
        }

        // Anchor is the smallest SHA in the family; master prefers highest pixel area,
        // then the family hub (explains all crops/reframes), then lexicographical SHA.
        let anchor_sha = all_shas[0].clone();
        let wf_id = derive_family_id(&anchor_sha);
        let master_sha = all_shas
            .iter()
            .max_by(|a, b| {
                let ka = (
                    area_by_sha.get(*a).copied().unwrap_or(0),
                    u8::from(*a == &hub),
                );
                let kb = (
                    area_by_sha.get(*b).copied().unwrap_or(0),
                    u8::from(*b == &hub),
                );
                ka.cmp(&kb).then_with(|| b.cmp(a))
            })
            .cloned()
            .unwrap_or_else(|| anchor_sha.clone());

        let is_singleton = all_shas.len() == 1;
        let reason_map: BTreeMap<String, ClusterReason> = direct_members.into_iter().collect();
        let members: Vec<FamilyMember> = all_shas
            .into_iter()
            .map(|sha| {
                let mut oids = obs_by_sha.get(&sha).cloned().unwrap_or_default();
                oids.sort();
                let (conf, reason) = if is_singleton {
                    (FamilyConfidence::Singleton, ClusterReason::NewWork)
                } else if sha == hub {
                    (
                        FamilyConfidence::VisualVerified,
                        ClusterReason::RegisteredCrop,
                    )
                } else {
                    (
                        FamilyConfidence::VisualVerified,
                        *reason_map
                            .get(&sha)
                            .unwrap_or(&ClusterReason::RegisteredCrop),
                    )
                };
                FamilyMember {
                    raw_sha256: sha,
                    work_family_id: wf_id.clone(),
                    observation_ids: oids,
                    family_confidence: conf,
                    cluster_reason: reason,
                }
            })
            .collect();

        families.insert(
            wf_id.clone(),
            WorkFamily {
                work_family_id: wf_id,
                anchor_sha256: anchor_sha,
                master_sha256: master_sha,
                members,
                split_lock: None,
                aliases: Vec::new(),
            },
        );
    }

    (families, edges)
}

pub fn cluster_manifest_families(
    pool_root: &Path,
    manifest: &mut IngestManifest,
) -> Result<(), String> {
    let mut obs_by_sha: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for (oid, obs) in &manifest.observations {
        if let Some(sha) = obs.raw_sha256.as_deref() {
            obs_by_sha
                .entry(sha.to_string())
                .or_default()
                .push(oid.clone());
        }
    }
    let prev_families = manifest.families.clone();
    let prev_edges = manifest.edges.clone();

    let blob_list: Vec<(String, String)> = manifest
        .blobs
        .iter()
        .map(|(sha, b)| (sha.clone(), b.raw_relpath.clone()))
        .collect();

    let fp_outcomes: Vec<(String, Result<ImageFingerprint, String>)> = blob_list
        .par_iter()
        .map(|(sha, rel)| {
            let res = join_rel_under(pool_root, Path::new(rel))
                .and_then(|full| fingerprint_file_verified(sha, &full));
            (sha.clone(), res)
        })
        .collect();

    let mut fps = Vec::with_capacity(fp_outcomes.len());
    let mut warnings: BTreeMap<String, String> = BTreeMap::new();
    for (sha, res) in fp_outcomes {
        match res {
            Ok(fp) => fps.push(fp),
            Err(err) => {
                eprintln!("warning: skipping unreadable or mismatched pool blob {sha}: {err}");
                warnings.insert(sha, format!("missing_or_unreadable: {err}"));
            }
        }
    }

    let (mut families, mut edges) = assign_families_with_reviewed(&fps, &obs_by_sha, &prev_edges);

    // Isolate unreadable/tampered blobs into deterministic singleton families so they never
    // disappear from the family map while remaining explicitly quarantined in blob_warnings.
    for sha in warnings.keys() {
        let mut oids = obs_by_sha.get(sha).cloned().unwrap_or_default();
        oids.sort();
        let wf_id = derive_family_id(sha);
        families.insert(
            wf_id.clone(),
            WorkFamily {
                work_family_id: wf_id.clone(),
                anchor_sha256: sha.clone(),
                master_sha256: sha.clone(),
                members: vec![FamilyMember {
                    raw_sha256: sha.clone(),
                    work_family_id: wf_id,
                    observation_ids: oids,
                    family_confidence: FamilyConfidence::Singleton,
                    cluster_reason: ClusterReason::NewWork,
                }],
                split_lock: None,
                aliases: Vec::new(),
            },
        );
    }

    // Preserve historical ReviewedLink edges and any prior non-Rejected edges touching quarantined
    // blobs so missing/tampered files or re-ingest never silently drop split protection.
    let mut existing_pairs: BTreeSet<(String, String)> = edges
        .iter()
        .map(|e| canonical_pair(&e.left_sha256, &e.right_sha256))
        .collect();
    for old_edge in prev_edges {
        if !manifest.blobs.contains_key(&old_edge.left_sha256)
            || !manifest.blobs.contains_key(&old_edge.right_sha256)
            || old_edge.left_sha256 == old_edge.right_sha256
        {
            continue;
        }
        let is_reviewed = old_edge.reason == ClusterReason::ReviewedLink;
        let touches_warned = old_edge.decision != EdgeDecision::Rejected
            && (warnings.contains_key(&old_edge.left_sha256)
                || warnings.contains_key(&old_edge.right_sha256));
        if is_reviewed || touches_warned {
            let (l, r) = canonical_pair(&old_edge.left_sha256, &old_edge.right_sha256);
            if existing_pairs.insert((l.clone(), r.clone())) {
                let mut preserved = old_edge;
                preserved.left_sha256 = l;
                preserved.right_sha256 = r;
                edges.push(preserved);
            }
        }
    }
    edges.sort_by(|a, b| {
        a.left_sha256
            .cmp(&b.left_sha256)
            .then_with(|| a.right_sha256.cmp(&b.right_sha256))
    });

    // Migrate split_lock and aliases from prior families cleanly.
    // Every fragment of a previously locked family inherits its split_lock (conflicting locks
    // fail closed). Each prior family's aliases and old work_family_id migrate uniquely to the
    // single canonical successor family (preferring anchor ownership, then largest overlap).
    let mut new_fam_by_sha: BTreeMap<String, String> = BTreeMap::new();
    for (wf_id, fam) in &families {
        for mem in &fam.members {
            new_fam_by_sha.insert(mem.raw_sha256.clone(), wf_id.clone());
        }
    }
    let active_wf_ids: BTreeSet<String> = families.keys().cloned().collect();
    let mut claimed_aliases: BTreeSet<String> = BTreeSet::new();
    let mut migrated_locks: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    let mut migrated_aliases: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();

    for prev_fam in prev_families.values() {
        let mut overlap_counts: BTreeMap<String, usize> = BTreeMap::new();
        for mem in &prev_fam.members {
            if let Some(new_wf) = new_fam_by_sha.get(&mem.raw_sha256) {
                *overlap_counts.entry(new_wf.clone()).or_insert(0) += 1;
            }
        }
        if overlap_counts.is_empty() {
            continue;
        }
        if let Some(lock) = prev_fam
            .split_lock
            .as_deref()
            .map(str::trim)
            .filter(|s| !s.is_empty())
        {
            for new_wf in overlap_counts.keys() {
                migrated_locks
                    .entry(new_wf.clone())
                    .or_default()
                    .insert(lock.to_string());
            }
        }
        let alias_owner = new_fam_by_sha
            .get(&prev_fam.anchor_sha256)
            .cloned()
            .or_else(|| {
                overlap_counts
                    .iter()
                    .max_by(|(wf_a, cnt_a), (wf_b, cnt_b)| {
                        cnt_a.cmp(cnt_b).then_with(|| wf_b.cmp(wf_a))
                    })
                    .map(|(wf, _)| wf.clone())
            });
        if let Some(owner_wf) = alias_owner {
            let mut candidates: Vec<String> = prev_fam.aliases.clone();
            if prev_fam.work_family_id != owner_wf {
                candidates.push(prev_fam.work_family_id.clone());
            }
            for alias in candidates {
                let clean = alias.trim();
                if clean.is_empty()
                    || clean == owner_wf
                    || active_wf_ids.contains(clean)
                    || !claimed_aliases.insert(clean.to_string())
                {
                    continue;
                }
                migrated_aliases
                    .entry(owner_wf.clone())
                    .or_default()
                    .insert(clean.to_string());
            }
        }
    }

    for (wf_id, locks) in &migrated_locks {
        if locks.len() > 1 {
            return Err(format!(
                "conflicting split_lock values {:?} across merged work family {wf_id}",
                locks
            ));
        }
        if let Some(lock) = locks.iter().next()
            && let Some(fam) = families.get_mut(wf_id)
        {
            fam.split_lock = Some(lock.clone());
        }
    }
    for (wf_id, aliases) in migrated_aliases {
        if let Some(fam) = families.get_mut(&wf_id) {
            fam.aliases = aliases.into_iter().collect();
        }
    }

    manifest.family_algorithm = FAMILY_ALGO_V1.to_string();
    manifest.families = families;
    manifest.edges = edges;
    manifest.blob_warnings = warnings;
    Ok(())
}
