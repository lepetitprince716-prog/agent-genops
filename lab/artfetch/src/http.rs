use crate::model::{RawBlob, RawReceipt};
use futures_util::StreamExt;
use image::{DynamicImage, ImageDecoder, ImageFormat, ImageReader, Limits, metadata::Orientation};
use reqwest::redirect::Policy;
use reqwest::{Client, Response, StatusCode};
use sha2::{Digest, Sha256};
use std::collections::HashMap;
use std::io::Read;
use std::net::{Ipv4Addr, Ipv6Addr};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Condvar, Mutex, OnceLock};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use tokio::io::AsyncWriteExt;
use tokio::sync::Semaphore;
use url::{Host, Url};

static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

fn unix_secs_to_civil_utc(secs: u64) -> (i64, u64, u64, u64, u64, u64) {
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    let hour = rem / 3_600;
    let min = (rem % 3_600) / 60;
    let sec = rem % 60;
    let z = days.saturating_add(719_468);
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let y = (yoe as i64) + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = y + i64::from(month <= 2);
    (year, month, day, hour, min, sec)
}

pub fn unix_secs_to_rfc3339(secs: u64) -> String {
    let (year, month, day, hour, min, sec) = unix_secs_to_civil_utc(secs);
    format!("{year:04}-{month:02}-{day:02}T{hour:02}:{min:02}:{sec:02}Z")
}

pub fn now_utc_rfc3339() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    unix_secs_to_rfc3339(secs)
}

pub const MAX_INPUT_IMAGE_BYTES: u64 = 256 * 1024 * 1024;
pub const MAX_METADATA_CHUNK_BYTES: u64 = 16 * 1024 * 1024;
pub const MAX_DECODE_EDGE: u32 = 16_384;
pub const MAX_DECODE_PIXELS: u64 = 100_000_000;
pub const MAX_DECODE_ALLOC_BYTES: u64 = 512 * 1024 * 1024;

struct PixelDecodeBudget {
    in_use: Mutex<u64>,
    cv: Condvar,
}

impl PixelDecodeBudget {
    fn global() -> &'static Self {
        static BUDGET: OnceLock<PixelDecodeBudget> = OnceLock::new();
        BUDGET.get_or_init(|| PixelDecodeBudget {
            in_use: Mutex::new(0),
            cv: Condvar::new(),
        })
    }

    fn try_acquire(bytes: u64) -> Result<PixelDecodePermit, String> {
        if bytes > MAX_DECODE_ALLOC_BYTES {
            return Err(format!(
                "pixel work budget request ({bytes} bytes) exceeds hard limit ({MAX_DECODE_ALLOC_BYTES} bytes)"
            ));
        }
        let charge = bytes.max(1);
        let budget = Self::global();
        let mut guard = budget.in_use.lock().unwrap_or_else(|e| e.into_inner());
        while *guard > 0 && guard.saturating_add(charge) > MAX_DECODE_ALLOC_BYTES {
            guard = budget.cv.wait(guard).unwrap_or_else(|e| e.into_inner());
        }
        *guard = guard.saturating_add(charge);
        Ok(PixelDecodePermit { bytes: charge })
    }
}

pub struct PixelDecodePermit {
    bytes: u64,
}

impl PixelDecodePermit {
    pub fn reserved_bytes(&self) -> u64 {
        self.bytes
    }
}

pub fn current_decode_budget_in_use_bytes() -> u64 {
    let budget = PixelDecodeBudget::global();
    *budget.in_use.lock().unwrap_or_else(|e| e.into_inner())
}

pub fn try_acquire_pixel_work_permit(bytes: u64) -> Result<PixelDecodePermit, String> {
    PixelDecodeBudget::try_acquire(bytes)
}

pub fn acquire_pixel_work_permit(bytes: u64) -> Result<PixelDecodePermit, String> {
    try_acquire_pixel_work_permit(bytes)
}

impl Drop for PixelDecodePermit {
    fn drop(&mut self) {
        let budget = PixelDecodeBudget::global();
        let mut guard = budget.in_use.lock().unwrap_or_else(|e| e.into_inner());
        *guard = guard.saturating_sub(self.bytes);
        budget.cv.notify_all();
    }
}

pub fn image_decode_limits() -> Limits {
    let mut limits = Limits::default();
    limits.max_image_width = Some(MAX_DECODE_EDGE);
    limits.max_image_height = Some(MAX_DECODE_EDGE);
    limits.max_alloc = Some(MAX_DECODE_ALLOC_BYTES);
    limits
}

pub fn oriented_dimensions(width: u32, height: u32, orientation: u8) -> (u32, u32) {
    match orientation {
        5..=8 => (height, width),
        _ => (width, height),
    }
}

pub struct DecodedImage {
    pub image: DynamicImage,
    pub raw_width: u32,
    pub raw_height: u32,
    pub orientation: u8,
    _budget: PixelDecodePermit,
}

impl DecodedImage {
    pub fn budget_reserved_bytes(&self) -> u64 {
        self._budget.bytes
    }

    pub fn into_parts(self) -> (DynamicImage, PixelDecodePermit) {
        (self.image, self._budget)
    }
}

/// Worst-case simultaneous pixel working-buffer peak across decode, EXIF transpose,
/// RGBA8/RGB8 flattening, and image::imageops::resize (source + 16 B/px Rgba32F
/// intermediate + resized output at full channel depth + scanline encoder scratch).
pub fn estimated_decode_peak_bytes(width: u32, height: u32, total_bytes: u64) -> u64 {
    let pixels = u64::from(width).saturating_mul(u64::from(height));
    let frame_bytes = total_bytes.max(pixels.saturating_mul(4));
    let lanczos_intermediate = pixels.saturating_mul(16);
    let scanline_scratch = (total_bytes / u64::from(height).max(1))
        .saturating_mul(4)
        .max(4096);
    frame_bytes
        .saturating_mul(2)
        .saturating_add(lanczos_intermediate)
        .saturating_add(scanline_scratch)
}

pub fn read_bounded_image_bytes(path: &Path, max_bytes: u64) -> Result<Vec<u8>, String> {
    let file =
        std::fs::File::open(path).map_err(|e| format!("open {} failed: {e}", path.display()))?;
    if let Ok(meta) = file.metadata()
        && meta.len() > max_bytes
    {
        return Err(format!(
            "image file {} ({} bytes) exceeds max input size limit ({max_bytes} bytes)",
            path.display(),
            meta.len()
        ));
    }
    let mut bytes = Vec::new();
    let cap = max_bytes.saturating_add(1);
    file.take(cap)
        .read_to_end(&mut bytes)
        .map_err(|e| format!("read {} failed: {e}", path.display()))?;
    if (bytes.len() as u64) > max_bytes {
        return Err(format!(
            "image file {} exceeds max input size limit ({max_bytes} bytes)",
            path.display()
        ));
    }
    if bytes.is_empty() {
        return Err("empty image file".to_string());
    }
    Ok(bytes)
}

fn verify_metadata_chunk_limits(fmt: ImageFormat, bytes: &[u8]) -> Result<(), String> {
    match fmt {
        ImageFormat::WebP if bytes.len() >= 12 => {
            let mut pos = 12usize;
            let mut meta_total = 0u64;
            while pos + 8 <= bytes.len() {
                let tag = &bytes[pos..pos + 4];
                let chunk_len = u32::from_le_bytes([
                    bytes[pos + 4],
                    bytes[pos + 5],
                    bytes[pos + 6],
                    bytes[pos + 7],
                ]) as usize;
                pos += 8;
                let padded = chunk_len.saturating_add(chunk_len & 1);
                if pos.saturating_add(chunk_len) > bytes.len() {
                    return Err("truncated WebP chunk payload".to_string());
                }
                if matches!(tag, b"EXIF" | b"XMP " | b"ICCP") {
                    meta_total = meta_total.saturating_add(chunk_len as u64);
                    if meta_total > MAX_METADATA_CHUNK_BYTES {
                        return Err(format!(
                            "WebP metadata chunk {:?} ({meta_total} bytes total) exceeds metadata limit ({MAX_METADATA_CHUNK_BYTES} bytes)",
                            String::from_utf8_lossy(tag)
                        ));
                    }
                }
                pos = pos.saturating_add(padded);
            }
        }
        ImageFormat::Png if bytes.len() >= 8 => {
            let mut pos = 8usize;
            let mut meta_total = 0u64;
            while pos + 12 <= bytes.len() {
                let chunk_len = u32::from_be_bytes([
                    bytes[pos],
                    bytes[pos + 1],
                    bytes[pos + 2],
                    bytes[pos + 3],
                ]) as usize;
                let tag = &bytes[pos + 4..pos + 8];
                let next_pos = pos.saturating_add(12).saturating_add(chunk_len);
                if next_pos > bytes.len() {
                    return Err("truncated PNG chunk payload".to_string());
                }
                if matches!(tag, b"iCCP" | b"zTXt" | b"iTXt" | b"eXIf" | b"tEXt") {
                    meta_total = meta_total.saturating_add(chunk_len as u64);
                    if meta_total > MAX_METADATA_CHUNK_BYTES {
                        return Err(format!(
                            "PNG metadata chunk {:?} ({meta_total} bytes total) exceeds metadata limit ({MAX_METADATA_CHUNK_BYTES} bytes)",
                            String::from_utf8_lossy(tag)
                        ));
                    }
                }
                pos = next_pos;
                if tag == b"IEND" {
                    break;
                }
            }
        }
        ImageFormat::Jpeg if bytes.len() >= 2 => {
            let mut pos = 2usize;
            let mut meta_total = 0u64;
            while pos + 1 < bytes.len() {
                if bytes[pos] != 0xFF {
                    return Err("invalid JPEG marker alignment".to_string());
                }
                while pos < bytes.len() && bytes[pos] == 0xFF {
                    pos += 1;
                }
                if pos >= bytes.len() {
                    break;
                }
                let marker = bytes[pos];
                pos += 1;
                if marker == 0xD9 {
                    break;
                }
                if marker == 0x00 {
                    return Err("invalid JPEG stuffed byte 0xFF00 outside entropy scan".to_string());
                }
                // Standalone markers (TEM, RST0..RST7, SOI) carry no length field.
                if marker == 0x01 || (0xD0..=0xD8).contains(&marker) {
                    continue;
                }
                if pos + 2 > bytes.len() {
                    return Err("truncated JPEG segment header".to_string());
                }
                let seg_len = u16::from_be_bytes([bytes[pos], bytes[pos + 1]]) as usize;
                if seg_len < 2 || pos.saturating_add(seg_len) > bytes.len() {
                    return Err("invalid or truncated JPEG segment length".to_string());
                }
                let payload_len = (seg_len - 2) as u64;
                if marker == 0xFE || (0xE0..=0xEF).contains(&marker) {
                    meta_total = meta_total.saturating_add(payload_len);
                    if meta_total > MAX_METADATA_CHUNK_BYTES {
                        return Err(format!(
                            "JPEG metadata segment 0xFF{marker:02X} ({meta_total} bytes total) exceeds metadata limit ({MAX_METADATA_CHUNK_BYTES} bytes)"
                        ));
                    }
                }
                pos = pos.saturating_add(seg_len);
                // Advance through entropy-coded scan data after SOS so multi-scan and post-SOS
                // COM/APPn metadata segments up to EOI are also accounted for.
                if marker == 0xDA {
                    loop {
                        let Some(rel) = bytes[pos..].iter().position(|&b| b == 0xFF) else {
                            pos = bytes.len();
                            break;
                        };
                        pos += rel;
                        let ff_start = pos;
                        while pos < bytes.len() && bytes[pos] == 0xFF {
                            pos += 1;
                        }
                        if pos >= bytes.len() {
                            break;
                        }
                        let next = bytes[pos];
                        if next == 0x00 || (0xD0..=0xD7).contains(&next) {
                            pos += 1;
                            continue;
                        }
                        pos = ff_start;
                        break;
                    }
                }
            }
        }
        _ => {}
    }
    Ok(())
}

fn validate_decoder_budget(decoder: &impl ImageDecoder) -> Result<(u32, u32, u64), String> {
    let (width, height) = decoder.dimensions();
    if width == 0 || height == 0 {
        return Err("zero-dimension image".to_string());
    }
    if width > MAX_DECODE_EDGE || height > MAX_DECODE_EDGE {
        return Err(format!(
            "image dimensions {width}x{height} exceed max edge {MAX_DECODE_EDGE}"
        ));
    }
    let pixels = u64::from(width).saturating_mul(u64::from(height));
    if pixels > MAX_DECODE_PIXELS {
        return Err(format!(
            "image pixel count {pixels} ({width}x{height}) exceeds max pixel limit {MAX_DECODE_PIXELS}"
        ));
    }
    let total_bytes = decoder.total_bytes();
    if total_bytes > MAX_DECODE_ALLOC_BYTES {
        return Err(format!(
            "decoded image requires {total_bytes} bytes, exceeding memory limit {MAX_DECODE_ALLOC_BYTES}"
        ));
    }
    let peak_bytes = estimated_decode_peak_bytes(width, height, total_bytes);
    if peak_bytes > MAX_DECODE_ALLOC_BYTES {
        return Err(format!(
            "decoded image working buffer peak ({peak_bytes} bytes for {width}x{height}) exceeds memory limit {MAX_DECODE_ALLOC_BYTES}"
        ));
    }
    Ok((width, height, peak_bytes))
}

pub fn decode_image_bytes(bytes: &[u8], apply_orientation: bool) -> Result<DecodedImage, String> {
    if bytes.is_empty() {
        return Err("empty image file".to_string());
    }
    if (bytes.len() as u64) > MAX_INPUT_IMAGE_BYTES {
        return Err(format!(
            "image payload ({} bytes) exceeds max input size limit ({MAX_INPUT_IMAGE_BYTES} bytes)",
            bytes.len()
        ));
    }
    let fmt =
        image::guess_format(bytes).map_err(|e| format!("unrecognized image magic bytes: {e}"))?;
    verify_metadata_chunk_limits(fmt, bytes)?;
    let cursor = std::io::Cursor::new(bytes);
    let mut reader = ImageReader::with_format(cursor, fmt);
    reader.limits(image_decode_limits());
    let mut decoder = reader
        .into_decoder()
        .map_err(|e| format!("decode failed: {e}"))?;
    let (raw_width, raw_height, peak_bytes) = validate_decoder_budget(&decoder)?;
    let orient = decoder.orientation().unwrap_or(Orientation::NoTransforms);
    // Reserve full decode + RGBA/RGB conversion peak up front (non-nested).
    let permit = PixelDecodeBudget::try_acquire(peak_bytes)?;
    let mut img = DynamicImage::from_decoder(decoder).map_err(|e| format!("decode failed: {e}"))?;
    if apply_orientation && orient != Orientation::NoTransforms {
        img.apply_orientation(orient);
    }
    Ok(DecodedImage {
        image: img,
        raw_width,
        raw_height,
        orientation: orient.to_exif(),
        _budget: permit,
    })
}

pub fn decode_image_file_with_sha(
    path: &Path,
    apply_orientation: bool,
) -> Result<(DecodedImage, String), String> {
    let bytes = read_bounded_image_bytes(path, MAX_INPUT_IMAGE_BYTES)?;
    let sha256 = hex::encode(Sha256::digest(&bytes));
    let decoded = decode_image_bytes(&bytes, apply_orientation)
        .map_err(|e| format!("decode {} failed: {e}", path.display()))?;
    Ok((decoded, sha256))
}

pub fn decode_image_file(path: &Path, apply_orientation: bool) -> Result<DecodedImage, String> {
    let (decoded, _) = decode_image_file_with_sha(path, apply_orientation)?;
    Ok(decoded)
}

fn is_leap_year(year: i64) -> bool {
    (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0)
}

fn days_in_month(year: i64, month: u64) -> u64 {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if is_leap_year(year) {
                29
            } else {
                28
            }
        }
        _ => 0,
    }
}

fn parse_month_abbr(s: &str) -> Option<u64> {
    match s {
        "Jan" => Some(1),
        "Feb" => Some(2),
        "Mar" => Some(3),
        "Apr" => Some(4),
        "May" => Some(5),
        "Jun" => Some(6),
        "Jul" => Some(7),
        "Aug" => Some(8),
        "Sep" => Some(9),
        "Oct" => Some(10),
        "Nov" => Some(11),
        "Dec" => Some(12),
        _ => None,
    }
}

fn parse_two_digit_u64(s: &str) -> Option<u64> {
    if s.len() == 2 && s.bytes().all(|b| b.is_ascii_digit()) {
        s.parse::<u64>().ok()
    } else {
        None
    }
}

fn parse_hms_strict(s: &str) -> Option<(u64, u64, u64)> {
    let mut parts = s.split(':');
    let hour = parse_two_digit_u64(parts.next()?)?;
    let min = parse_two_digit_u64(parts.next()?)?;
    let sec = parse_two_digit_u64(parts.next()?)?;
    if parts.next().is_some() || hour > 23 || min > 59 || sec > 60 {
        return None;
    }
    Some((hour, min, sec))
}

fn civil_utc_to_unix_secs(
    year: i64,
    month: u64,
    day: u64,
    hour: u64,
    min: u64,
    sec: u64,
) -> Option<u64> {
    if !(1970..=9999).contains(&year) || day == 0 || day > days_in_month(year, month) {
        return None;
    }
    let y = year.checked_sub(i64::from(month <= 2))?;
    let era = y.div_euclid(400);
    let yoe = u64::try_from(y.rem_euclid(400)).ok()?;
    let mp = if month > 2 { month - 3 } else { month + 9 };
    let doy = (153 * mp + 2) / 5 + day - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era
        .checked_mul(146_097)?
        .checked_add(i64::try_from(doe).ok()?)?
        .checked_sub(719_468)?;
    let days_u64 = u64::try_from(days).ok()?;
    days_u64
        .checked_mul(86_400)?
        .checked_add(hour * 3_600 + min * 60 + sec)
}

fn parse_http_date_unix(s: &str, now_unix: u64) -> Option<u64> {
    const SHORT_DAYS: [&str; 7] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
    const LONG_DAYS: [&str; 7] = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ];
    if !s.is_ascii() {
        return None;
    }
    let b = s.as_bytes();

    // 1. IMF-fixdate (RFC 9110 §5.6.7): "Sun, 06 Nov 1994 08:49:37 GMT" (exact 29 bytes, single SP)
    if b.len() == 29
        && &s[3..5] == ", "
        && b[7] == b' '
        && b[11] == b' '
        && b[16] == b' '
        && &s[25..29] == " GMT"
    {
        if !SHORT_DAYS.contains(&&s[0..3]) {
            return None;
        }
        let day = parse_two_digit_u64(&s[5..7])?;
        let month = parse_month_abbr(&s[8..11])?;
        if !s[12..16].bytes().all(|c| c.is_ascii_digit()) {
            return None;
        }
        let year: i64 = s[12..16].parse().ok()?;
        let (hour, min, sec) = parse_hms_strict(&s[17..25])?;
        return civil_utc_to_unix_secs(year, month, day, hour, min, sec);
    }

    // 2. Obsolete RFC 850 format: "Sunday, 06-Nov-94 08:49:37 GMT" (single SP, 50-year sliding window)
    if !s.bytes().any(|c| c == b'\t' || c == b'\r' || c == b'\n') {
        let parts: Vec<&str> = s.split(' ').collect();
        if parts.len() == 4 && parts[3] == "GMT" {
            let wd = parts[0].strip_suffix(',')?;
            if !LONG_DAYS.contains(&wd) {
                return None;
            }
            let dmy: Vec<&str> = parts[1].split('-').collect();
            if dmy.len() != 3 {
                return None;
            }
            let day = parse_two_digit_u64(dmy[0])?;
            let month = parse_month_abbr(dmy[1])?;
            let yy = parse_two_digit_u64(dmy[2])? as i64;
            let (hour, min, sec) = parse_hms_strict(parts[2])?;
            let (now_y, now_mo, now_d, now_h, now_mi, now_s) = unix_secs_to_civil_utc(now_unix);
            let anniv_y = now_y.saturating_add(50);
            let anniv_d = now_d.min(days_in_month(anniv_y, now_mo));
            let anniv = (anniv_y, now_mo, anniv_d, now_h, now_mi, now_s);
            let century = (now_y / 100) * 100;
            let mut year = century + yy;
            if (year, month, day, hour, min, sec) > anniv {
                year -= 100;
            } else if (year + 100, month, day, hour, min, sec) <= anniv {
                year += 100;
            }
            if day == 0 || day > days_in_month(year, month) {
                return None;
            }
            if year < 1970 {
                return Some(0);
            }
            return civil_utc_to_unix_secs(year, month, day, hour, min, sec);
        }
    }

    // 3. Obsolete ANSI C asctime() format: "Sun Nov  6 08:49:37 1994" (exact 24 bytes)
    if b.len() == 24 && b[3] == b' ' && b[7] == b' ' && b[10] == b' ' && b[19] == b' ' {
        if !SHORT_DAYS.contains(&&s[0..3]) {
            return None;
        }
        let month = parse_month_abbr(&s[4..7])?;
        let day_field = &s[8..10];
        let day: u64 = if let Some(d1) = day_field.strip_prefix(' ') {
            if d1.len() == 1 && d1.bytes().all(|c| c.is_ascii_digit()) {
                d1.parse().ok()?
            } else {
                return None;
            }
        } else {
            parse_two_digit_u64(day_field)?
        };
        let (hour, min, sec) = parse_hms_strict(&s[11..19])?;
        if !s[20..24].bytes().all(|c| c.is_ascii_digit()) {
            return None;
        }
        let year: i64 = s[20..24].parse().ok()?;
        return civil_utc_to_unix_secs(year, month, day, hour, min, sec);
    }

    None
}

pub fn parse_retry_after(header_val: &str, now_unix: u64) -> Option<Duration> {
    let s = header_val.trim_matches(|c| c == ' ' || c == '\t');
    if !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()) {
        return s.parse::<u64>().ok().map(Duration::from_secs);
    }
    let target = parse_http_date_unix(s, now_unix)?;
    Some(Duration::from_secs(target.saturating_sub(now_unix)))
}

#[derive(Debug, Clone)]
pub struct VerifiedImageInfo {
    pub sha256: String,
    pub bytes: u64,
    pub width: u32,
    pub height: u32,
    pub format: String,
    pub ext: String,
    pub orientation: u8,
}

fn verify_container_tail(fmt: ImageFormat, bytes: &[u8]) -> Result<(), String> {
    match fmt {
        ImageFormat::Jpeg => {
            if bytes.len() < 4 || bytes[0] != 0xFF || bytes[1] != 0xD8 {
                return Err("invalid JPEG SOI header".to_string());
            }
            // Reject truncated JPEGs missing EOI (0xFF 0xD9) near the end.
            let tail_start = bytes.len().saturating_sub(64);
            let has_eoi = bytes[tail_start..].windows(2).any(|w| w == [0xFF, 0xD9]);
            if !has_eoi {
                return Err("truncated JPEG missing EOI marker".to_string());
            }
        }
        ImageFormat::Png => {
            if bytes.len() < 24 || &bytes[..8] != b"\x89PNG\r\n\x1a\n" {
                return Err("invalid PNG signature".to_string());
            }
            let tail_start = bytes.len().saturating_sub(64);
            let has_iend = bytes[tail_start..].windows(4).any(|w| w == b"IEND");
            if !has_iend {
                return Err("truncated PNG missing IEND chunk".to_string());
            }
        }
        ImageFormat::WebP => {
            if bytes.len() < 12 || &bytes[..4] != b"RIFF" || &bytes[8..12] != b"WEBP" {
                return Err("invalid WebP RIFF header".to_string());
            }
            let riff_size = u32::from_le_bytes([bytes[4], bytes[5], bytes[6], bytes[7]]) as usize;
            if bytes.len() < riff_size.saturating_add(8) {
                return Err("truncated WebP RIFF payload".to_string());
            }
        }
        ImageFormat::Bmp => {
            if bytes.len() < 14 || &bytes[..2] != b"BM" {
                return Err("invalid BMP header".to_string());
            }
        }
        other => {
            return Err(format!("unsupported static image format: {other:?}"));
        }
    }
    Ok(())
}

pub fn verify_and_decode_image_bytes(
    bytes: &[u8],
    apply_orientation: bool,
) -> Result<(VerifiedImageInfo, DecodedImage), String> {
    if bytes.is_empty() {
        return Err("empty image file".to_string());
    }
    if (bytes.len() as u64) > MAX_INPUT_IMAGE_BYTES {
        return Err(format!(
            "image payload ({} bytes) exceeds max input size limit ({MAX_INPUT_IMAGE_BYTES} bytes)",
            bytes.len()
        ));
    }
    let fmt =
        image::guess_format(bytes).map_err(|e| format!("unrecognized image magic bytes: {e}"))?;
    verify_container_tail(fmt, bytes)?;
    verify_metadata_chunk_limits(fmt, bytes)?;

    let cursor = std::io::Cursor::new(bytes);
    let mut reader = ImageReader::with_format(cursor, fmt);
    reader.limits(image_decode_limits());
    let mut decoder = reader
        .into_decoder()
        .map_err(|e| format!("corrupt image decode failure: {e}"))?;
    let (width, height, peak_bytes) = validate_decoder_budget(&decoder)?;
    let orient = decoder.orientation().unwrap_or(Orientation::NoTransforms);
    let permit = PixelDecodeBudget::try_acquire(peak_bytes)?;
    let mut img = DynamicImage::from_decoder(decoder)
        .map_err(|e| format!("corrupt image decode failure: {e}"))?;
    if apply_orientation && orient != Orientation::NoTransforms {
        img.apply_orientation(orient);
    }
    let (format_name, ext) = match fmt {
        ImageFormat::Jpeg => ("jpeg", "jpg"),
        ImageFormat::Png => ("png", "png"),
        ImageFormat::WebP => ("webp", "webp"),
        ImageFormat::Bmp => ("bmp", "bmp"),
        _ => return Err(format!("unsupported format {fmt:?}")),
    };
    let sha256 = hex::encode(Sha256::digest(bytes));
    let orient_code = orient.to_exif();
    let info = VerifiedImageInfo {
        sha256,
        bytes: bytes.len() as u64,
        width,
        height,
        format: format_name.to_string(),
        ext: ext.to_string(),
        orientation: orient_code,
    };
    let decoded = DecodedImage {
        image: img,
        raw_width: width,
        raw_height: height,
        orientation: orient_code,
        _budget: permit,
    };
    Ok((info, decoded))
}

pub fn verify_image_bytes(bytes: &[u8]) -> Result<VerifiedImageInfo, String> {
    let (info, _decoded) = verify_and_decode_image_bytes(bytes, false)?;
    Ok(info)
}

pub fn verify_image_file_with_max_bytes(
    path: &Path,
    max_bytes: u64,
) -> Result<VerifiedImageInfo, String> {
    let bytes = read_bounded_image_bytes(path, max_bytes)?;
    verify_image_bytes(&bytes)
}

pub fn verify_image_file(path: &Path) -> Result<VerifiedImageInfo, String> {
    verify_image_file_with_max_bytes(path, MAX_INPUT_IMAGE_BYTES)
}

struct TempFileGuard(Option<PathBuf>);
impl TempFileGuard {
    fn disarm(&mut self) {
        self.0 = None;
    }
}
impl Drop for TempFileGuard {
    fn drop(&mut self) {
        if let Some(p) = self.0.take() {
            let _ = std::fs::remove_file(p);
        }
    }
}

struct HostGate {
    sem: Arc<Semaphore>,
    blocked_until: Mutex<Option<Instant>>,
}

const DEFAULT_UA: &str = "artfetch/0.1 (multi-source illustration dataset tool)";

pub fn expand_tilde(path_str: &str) -> PathBuf {
    if let Some(rest) = path_str.strip_prefix("~/")
        && let Ok(home) = std::env::var("HOME")
    {
        return PathBuf::from(home).join(rest);
    }
    PathBuf::from(path_str)
}

pub fn load_env_file_defaults() -> HashMap<String, String> {
    let target = std::env::var("ARTFETCH_ENV_FILE")
        .map(|p| expand_tilde(&p))
        .unwrap_or_else(|_| expand_tilde("~/.config/artfetch/credentials.env"));
    let mut map = HashMap::new();
    let Ok(content) = std::fs::read_to_string(target) else {
        return map;
    };
    for raw_line in content.lines() {
        let mut line = raw_line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Some(stripped) = line.strip_prefix("export ") {
            line = stripped.trim();
        }
        let Some((k, v)) = line.split_once('=') else {
            continue;
        };
        let key = k.trim();
        let mut val = v.trim();
        if val.len() >= 2
            && ((val.starts_with('"') && val.ends_with('"'))
                || (val.starts_with('\'') && val.ends_with('\'')))
        {
            val = &val[1..val.len() - 1];
        }
        if !key.is_empty() {
            map.insert(key.to_string(), val.to_string());
        }
    }
    map
}

pub fn gelbooru_credentials() -> (Option<String>, Option<String>) {
    let defaults = load_env_file_defaults();
    let api_key = std::env::var("GELBOORU_API_KEY")
        .ok()
        .filter(|s| !s.is_empty())
        .or_else(|| {
            defaults
                .get("GELBOORU_API_KEY")
                .cloned()
                .filter(|s| !s.is_empty())
        });
    let user_id = std::env::var("GELBOORU_USER_ID")
        .ok()
        .filter(|s| !s.is_empty())
        .or_else(|| {
            defaults
                .get("GELBOORU_USER_ID")
                .cloned()
                .filter(|s| !s.is_empty())
        });
    (api_key, user_id)
}

/// What one response may cost. Body sizes count decoded bytes, after any
/// `Content-Encoding` has been undone, so a small compressed reply cannot
/// expand without bound.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct HttpLimits {
    pub max_text_bytes: u64,
    pub max_download_bytes: u64,
    pub max_redirects: usize,
}

impl Default for HttpLimits {
    fn default() -> Self {
        Self {
            max_text_bytes: 32 << 20,
            max_download_bytes: 256 << 20,
            max_redirects: 5,
        }
    }
}

/// Query keys whose values never appear in a log line or an error.
const SECRET_QUERY_KEYS: [&str; 11] = [
    "api_key",
    "apikey",
    "user_id",
    "token",
    "key",
    "access_token",
    "auth",
    "password",
    "passwd",
    "secret",
    "session",
];

fn is_local_v4(ip: Ipv4Addr) -> bool {
    let [a, b, ..] = ip.octets();
    ip.is_loopback()
        || ip.is_private()
        || ip.is_link_local()
        || ip.is_broadcast()
        || a == 0
        // RFC 6598 shared address space (carrier-grade NAT, overlay networks).
        || (a == 100 && (64..128).contains(&b))
}

fn is_local_v6(ip: Ipv6Addr) -> bool {
    if let Some(v4) = ip.to_ipv4_mapped() {
        return is_local_v4(v4);
    }
    let first = ip.segments()[0];
    ip.is_loopback()
        || ip.is_unspecified()
        // RFC 4193 unique-local and RFC 4291 link-local ranges.
        || (first & 0xfe00) == 0xfc00
        || (first & 0xffc0) == 0xfe80
}

/// True for `localhost` names and for loopback, private, link-local and
/// unspecified address literals. Names are not resolved.
fn is_local_host(url: &Url) -> bool {
    match url.host() {
        Some(Host::Domain(d)) => {
            let d = d.trim_end_matches('.').to_ascii_lowercase();
            d == "localhost" || d.ends_with(".localhost")
        }
        Some(Host::Ipv4(ip)) => is_local_v4(ip),
        Some(Host::Ipv6(ip)) => is_local_v6(ip),
        None => true,
    }
}

/// The rule for one redirect hop from `from` to `to`: http(s) only, never
/// from https down to http, and never from a public host to a local or
/// private address. Redirects between public hosts (an image host handing
/// off to its CDN) and between local hosts are allowed.
pub fn check_redirect(from: &Url, to: &Url) -> Result<(), String> {
    if !matches!(to.scheme(), "http" | "https") {
        return Err(format!("redirect to a {} URL refused", to.scheme()));
    }
    if from.scheme() == "https" && to.scheme() == "http" {
        return Err("redirect from https to http refused".to_string());
    }
    if !is_local_host(from) && is_local_host(to) {
        return Err(
            "redirect from a public host to a local or private address refused".to_string(),
        );
    }
    Ok(())
}

fn redirect_policy(max_redirects: usize) -> Policy {
    Policy::custom(move |attempt| {
        if attempt.previous().len() > max_redirects {
            return attempt.error(format!("more than {max_redirects} redirects"));
        }
        let verdict = match attempt.previous().last() {
            Some(from) => check_redirect(from, attempt.url()),
            None => Ok(()),
        };
        match verdict {
            Ok(()) => attempt.follow(),
            Err(why) => attempt.error(why),
        }
    })
}

/// A reqwest error as text without its URL, plus the chain of causes (which
/// carries the redirect refusal reasons above).
fn describe(e: reqwest::Error) -> String {
    let e = e.without_url();
    let mut text = e.to_string();
    let mut src = std::error::Error::source(&e);
    while let Some(s) = src {
        text.push_str(": ");
        text.push_str(&s.to_string());
        src = s.source();
    }
    text
}

enum BodyError {
    TooLarge,
    Read(reqwest::Error),
}

/// Reads a whole body, refusing it once more than `max` decoded bytes arrive.
async fn read_capped(resp: Response, max: u64) -> Result<Vec<u8>, BodyError> {
    if resp.content_length().is_some_and(|n| n > max) {
        return Err(BodyError::TooLarge);
    }
    let mut buf = Vec::new();
    let mut stream = resp.bytes_stream();
    while let Some(chunk) = stream.next().await {
        let chunk = chunk.map_err(BodyError::Read)?;
        if buf.len() as u64 + chunk.len() as u64 > max {
            return Err(BodyError::TooLarge);
        }
        buf.extend_from_slice(&chunk);
    }
    Ok(buf)
}

fn mib(n: u64) -> String {
    format!("{} MiB", n.div_ceil(1 << 20))
}

#[derive(Clone)]
pub struct HttpEngine {
    client: Client,
    limits: HttpLimits,
    per_host_limit: usize,
    host_gates: Arc<Mutex<HashMap<String, Arc<HostGate>>>>,
}

impl HttpEngine {
    pub fn new(per_host_limit: usize, timeout_secs: u64) -> Result<Self, String> {
        Self::with_limits(per_host_limit, timeout_secs, HttpLimits::default())
    }

    pub fn new_no_proxy(per_host_limit: usize, timeout_secs: u64) -> Result<Self, String> {
        Self::build_with_options(per_host_limit, timeout_secs, HttpLimits::default(), true)
    }

    pub fn with_limits(
        per_host_limit: usize,
        timeout_secs: u64,
        limits: HttpLimits,
    ) -> Result<Self, String> {
        Self::build_with_options(per_host_limit, timeout_secs, limits, false)
    }

    pub fn with_limits_no_proxy(
        per_host_limit: usize,
        timeout_secs: u64,
        limits: HttpLimits,
    ) -> Result<Self, String> {
        Self::build_with_options(per_host_limit, timeout_secs, limits, true)
    }

    fn build_with_options(
        per_host_limit: usize,
        timeout_secs: u64,
        limits: HttpLimits,
        disable_proxy: bool,
    ) -> Result<Self, String> {
        let mut builder = Client::builder()
            .user_agent(DEFAULT_UA)
            .timeout(Duration::from_secs(timeout_secs))
            .connect_timeout(Duration::from_secs(10))
            .pool_max_idle_per_host(4)
            .redirect(redirect_policy(limits.max_redirects));
        if disable_proxy {
            builder = builder.no_proxy();
        }
        let client = builder
            .build()
            .map_err(|e| format!("failed to build HTTP client: {}", describe(e)))?;
        Ok(Self {
            client,
            limits,
            per_host_limit: per_host_limit.max(1),
            host_gates: Arc::new(Mutex::new(HashMap::new())),
        })
    }

    fn host_gate(&self, url: &str) -> Arc<HostGate> {
        let host = Url::parse(url)
            .ok()
            .and_then(|u| u.host_str().map(str::to_ascii_lowercase))
            .unwrap_or_else(|| "default".to_string());
        let mut guard = self.host_gates.lock().expect("host mutex");
        guard
            .entry(host)
            .or_insert_with(|| {
                Arc::new(HostGate {
                    sem: Arc::new(Semaphore::new(self.per_host_limit)),
                    blocked_until: Mutex::new(None),
                })
            })
            .clone()
    }

    async fn wait_host_cooldown(gate: &HostGate) {
        loop {
            let wait_dur = {
                let guard = gate.blocked_until.lock().expect("cooldown mutex");
                guard.and_then(|until| until.checked_duration_since(Instant::now()))
            };
            match wait_dur {
                Some(d) if !d.is_zero() => tokio::time::sleep(d).await,
                _ => break,
            }
        }
    }

    async fn acquire_host_permit(
        gate: &HostGate,
    ) -> Result<tokio::sync::OwnedSemaphorePermit, String> {
        loop {
            Self::wait_host_cooldown(gate).await;
            let permit = gate
                .sem
                .clone()
                .acquire_owned()
                .await
                .map_err(|e| e.to_string())?;
            let still_cooling = {
                let guard = gate.blocked_until.lock().expect("cooldown mutex");
                guard.is_some_and(|until| until > Instant::now())
            };
            if still_cooling {
                drop(permit);
                continue;
            }
            return Ok(permit);
        }
    }

    fn note_retry_after(gate: &HostGate, resp: &Response) -> Option<Duration> {
        let raw = resp.headers().get("retry-after")?.to_str().ok()?;
        let now_unix = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        let delay = parse_retry_after(raw, now_unix)?;
        // Cap in-flight single-retry sleep to 30s; longer waits defer cleanly.
        let capped = delay.min(Duration::from_secs(30));
        let target = Instant::now() + capped;
        let mut guard = gate.blocked_until.lock().expect("cooldown mutex");
        *guard = Some(match *guard {
            Some(prev) if prev > target => prev,
            _ => target,
        });
        Some(delay)
    }

    fn should_retry(status: StatusCode) -> bool {
        status == StatusCode::TOO_MANY_REQUESTS
            || status == StatusCode::REQUEST_TIMEOUT
            || status.is_server_error()
    }

    /// The one way a URL is written into a log line or an error: user info
    /// and the values of credential-like query keys are replaced, and a URL
    /// that does not parse is not echoed at all.
    pub fn redact_url(raw: &str) -> String {
        let Ok(mut parsed) = Url::parse(raw) else {
            return "<unparseable URL>".to_string();
        };
        if !parsed.username().is_empty() || parsed.password().is_some() {
            let _ = parsed.set_password(None);
            let _ = parsed.set_username("REDACTED");
        }
        let is_secret = |k: &str| SECRET_QUERY_KEYS.contains(&k.to_ascii_lowercase().as_str());
        if parsed.query_pairs().any(|(k, _)| is_secret(&k)) {
            let clean_pairs: Vec<(String, String)> = parsed
                .query_pairs()
                .map(|(k, v)| {
                    let v = if is_secret(&k) {
                        "REDACTED".to_string()
                    } else {
                        v.into_owned()
                    };
                    (k.into_owned(), v)
                })
                .collect();
            parsed.query_pairs_mut().clear().extend_pairs(clean_pairs);
        }
        parsed.into()
    }

    pub async fn get_text(&self, url: &str) -> Result<String, String> {
        let gate = self.host_gate(url);
        let safe_url = Self::redact_url(url);
        let max = self.limits.max_text_bytes;
        let mut last_err = String::new();

        for attempt in 0..3u64 {
            if attempt > 0 {
                tokio::time::sleep(Duration::from_millis(350 * (1 << attempt))).await;
            }
            let permit = Self::acquire_host_permit(&gate).await?;
            let resp_res = self
                .client
                .get(url)
                .header("Accept", "application/json, text/html;q=0.9")
                .send()
                .await;
            match resp_res {
                Ok(resp) => {
                    let status = resp.status();
                    if status.is_success() {
                        let body_res = read_capped(resp, max).await;
                        drop(permit);
                        return match body_res {
                            Ok(body) => Ok(String::from_utf8_lossy(&body).into_owned()),
                            Err(BodyError::TooLarge) => Err(format!(
                                "response for {safe_url} exceeds the {} limit",
                                mib(max)
                            )),
                            Err(BodyError::Read(e)) => {
                                Err(format!("body read failed for {safe_url}: {}", describe(e)))
                            }
                        };
                    }
                    if status == StatusCode::TOO_MANY_REQUESTS
                        || status == StatusCode::SERVICE_UNAVAILABLE
                    {
                        let _ = Self::note_retry_after(&gate, &resp);
                    }
                    drop(permit);
                    last_err = format!("HTTP {} for {safe_url}", status.as_u16());
                    if !Self::should_retry(status) {
                        return Err(last_err);
                    }
                }
                Err(e) => {
                    drop(permit);
                    let redirect = e.is_redirect();
                    last_err = format!("request failed for {safe_url}: {}", describe(e));
                    if redirect {
                        return Err(last_err);
                    }
                }
            }
        }
        Err(last_err)
    }

    pub async fn post_json(
        &self,
        url: &str,
        payload: &serde_json::Value,
    ) -> Result<serde_json::Value, String> {
        let gate = self.host_gate(url);
        let safe_url = Self::redact_url(url);
        let max = self.limits.max_text_bytes;
        let mut last_err = String::new();

        for attempt in 0..3u64 {
            if attempt > 0 {
                tokio::time::sleep(Duration::from_millis(400 * (1 << attempt))).await;
            }
            let permit = Self::acquire_host_permit(&gate).await?;
            let resp_res = self.client.post(url).json(payload).send().await;
            match resp_res {
                Ok(resp) => {
                    let status = resp.status();
                    if status.is_success() {
                        let body_res = read_capped(resp, max).await;
                        drop(permit);
                        return match body_res {
                            Ok(body) => serde_json::from_slice(&body)
                                .map_err(|e| format!("JSON decode failed for {safe_url}: {e}")),
                            Err(BodyError::TooLarge) => Err(format!(
                                "response for {safe_url} exceeds the {} limit",
                                mib(max)
                            )),
                            Err(BodyError::Read(e)) => {
                                Err(format!("body read failed for {safe_url}: {}", describe(e)))
                            }
                        };
                    }
                    if status == StatusCode::TOO_MANY_REQUESTS
                        || status == StatusCode::SERVICE_UNAVAILABLE
                    {
                        let _ = Self::note_retry_after(&gate, &resp);
                    }
                    drop(permit);
                    last_err = format!("HTTP {} for {safe_url}", status.as_u16());
                    if !Self::should_retry(status) {
                        return Err(last_err);
                    }
                }
                Err(e) => {
                    drop(permit);
                    let redirect = e.is_redirect();
                    last_err = format!("POST error for {safe_url}: {}", describe(e));
                    if redirect {
                        return Err(last_err);
                    }
                }
            }
        }
        Err(last_err)
    }

    pub async fn download_atomic(
        &self,
        url: &str,
        referer: Option<&str>,
        dest: &Path,
    ) -> Result<String, String> {
        if dest.is_file() {
            let bytes = tokio::fs::read(dest)
                .await
                .map_err(|e| format!("failed reading existing {}: {e}", dest.display()))?;
            if !bytes.is_empty() {
                return Ok(hex::encode(Sha256::digest(&bytes)));
            }
        }

        let gate = self.host_gate(url);
        let max = self.limits.max_download_bytes;
        let too_large = |safe_url: &str| {
            format!(
                "download of {safe_url} exceeds the {} limit (--max-download-mib)",
                mib(max)
            )
        };
        let mut last_err = String::new();
        let safe_url = Self::redact_url(url);

        for attempt in 0..3u64 {
            if attempt > 0 {
                tokio::time::sleep(Duration::from_millis(500 * (1 << attempt))).await;
            }
            let permit = Self::acquire_host_permit(&gate).await?;
            let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
            let part_name = format!(
                ".{}.{}.{seq}.part",
                dest.file_name()
                    .and_then(|n| n.to_str())
                    .unwrap_or("download"),
                std::process::id()
            );
            let part_path = dest.with_file_name(part_name);
            let mut guard = TempFileGuard(Some(part_path.clone()));

            let mut req = self.client.get(url);
            if let Some(r) = referer.filter(|s| !s.is_empty()) {
                req = req.header("Referer", r);
            }
            match req.send().await {
                Ok(resp) => {
                    let status = resp.status();
                    if !status.is_success() {
                        if status == StatusCode::TOO_MANY_REQUESTS
                            || status == StatusCode::SERVICE_UNAVAILABLE
                        {
                            let _ = Self::note_retry_after(&gate, &resp);
                        }
                        drop(permit);
                        last_err = format!("HTTP {} downloading {}", status.as_u16(), safe_url);
                        if !Self::should_retry(status) {
                            return Err(last_err);
                        }
                        continue;
                    }
                    if resp.content_length().is_some_and(|n| n > max) {
                        drop(permit);
                        return Err(too_large(&safe_url));
                    }
                    let mut file = tokio::fs::OpenOptions::new()
                        .write(true)
                        .create_new(true)
                        .open(&part_path)
                        .await
                        .map_err(|e| format!("create {} failed: {e}", part_path.display()))?;
                    let mut hasher = Sha256::new();
                    let mut written = 0u64;
                    let mut stream = resp.bytes_stream();
                    let mut stream_ok = true;
                    while let Some(chunk_res) = stream.next().await {
                        match chunk_res {
                            Ok(chunk) => {
                                written += chunk.len() as u64;
                                if written > max {
                                    drop(file);
                                    drop(permit);
                                    return Err(too_large(&safe_url));
                                }
                                hasher.update(&chunk);
                                if let Err(e) = file.write_all(&chunk).await {
                                    last_err = format!("write failed: {e}");
                                    stream_ok = false;
                                    break;
                                }
                            }
                            Err(e) => {
                                last_err = format!("stream error on {safe_url}: {}", describe(e));
                                stream_ok = false;
                                break;
                            }
                        }
                    }
                    drop(permit);
                    if stream_ok {
                        file.flush()
                            .await
                            .map_err(|e| format!("flush failed: {e}"))?;
                        file.sync_all()
                            .await
                            .map_err(|e| format!("sync_all failed: {e}"))?;
                        drop(file);
                        tokio::fs::rename(&part_path, dest)
                            .await
                            .map_err(|e| format!("atomic rename failed: {e}"))?;
                        guard.disarm();
                        return Ok(hex::encode(hasher.finalize()));
                    }
                }
                Err(e) => {
                    drop(permit);
                    let redirect = e.is_redirect();
                    last_err = format!("download request failed for {safe_url}: {}", describe(e));
                    if redirect {
                        return Err(last_err);
                    }
                }
            }
        }
        Err(last_err)
    }

    pub async fn download_verified(
        &self,
        url: &str,
        referer: Option<&str>,
        pool_root: &Path,
        observation_id: &str,
    ) -> Result<RawReceipt, String> {
        let tmp_dir = pool_root.join("raw").join(".tmp");
        tokio::fs::create_dir_all(&tmp_dir)
            .await
            .map_err(|e| format!("mkdir {} failed: {e}", tmp_dir.display()))?;

        let gate = self.host_gate(url);
        let max = self.limits.max_download_bytes;
        let safe_url = Self::redact_url(url);
        let mut last_err = String::new();

        for attempt in 0..3u64 {
            if attempt > 0 {
                tokio::time::sleep(Duration::from_millis(500 * (1 << attempt))).await;
            }
            let permit = Self::acquire_host_permit(&gate).await?;
            let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
            let tmp_path = tmp_dir.join(format!("dl.{}.{seq}.part", std::process::id()));
            let mut guard = TempFileGuard(Some(tmp_path.clone()));

            let mut req = self.client.get(url);
            if let Some(r) = referer.filter(|s| !s.is_empty()) {
                req = req.header("Referer", r);
            }
            match req.send().await {
                Ok(resp) => {
                    let status = resp.status();
                    if status == StatusCode::PARTIAL_CONTENT {
                        drop(permit);
                        return Err(format!(
                            "refused unsolicited 206 Partial Content from {safe_url}"
                        ));
                    }
                    if !status.is_success() {
                        if status == StatusCode::TOO_MANY_REQUESTS
                            || status == StatusCode::SERVICE_UNAVAILABLE
                        {
                            let _ = Self::note_retry_after(&gate, &resp);
                        }
                        drop(permit);
                        last_err = format!("HTTP {} downloading {safe_url}", status.as_u16());
                        if !Self::should_retry(status) {
                            return Err(last_err);
                        }
                        continue;
                    }
                    if resp.content_length().is_some_and(|n| n > max) {
                        drop(permit);
                        return Err(format!(
                            "download of {safe_url} exceeds the {} limit (--max-download-mib)",
                            mib(max)
                        ));
                    }
                    let mut file = tokio::fs::OpenOptions::new()
                        .write(true)
                        .create_new(true)
                        .open(&tmp_path)
                        .await
                        .map_err(|e| format!("create {} failed: {e}", tmp_path.display()))?;
                    let mut written = 0u64;
                    let mut stream = resp.bytes_stream();
                    let mut stream_ok = true;
                    while let Some(chunk_res) = stream.next().await {
                        match chunk_res {
                            Ok(chunk) => {
                                written += chunk.len() as u64;
                                if written > max {
                                    drop(file);
                                    drop(permit);
                                    return Err(format!(
                                        "download of {safe_url} exceeds the {} limit (--max-download-mib)",
                                        mib(max)
                                    ));
                                }
                                if let Err(e) = file.write_all(&chunk).await {
                                    last_err = format!("write failed: {e}");
                                    stream_ok = false;
                                    break;
                                }
                            }
                            Err(e) => {
                                last_err = format!("stream error on {safe_url}: {}", describe(e));
                                stream_ok = false;
                                break;
                            }
                        }
                    }
                    drop(permit);
                    if !stream_ok {
                        continue;
                    }
                    if written == 0 {
                        return Err(format!("empty response body downloading {safe_url}"));
                    }
                    file.flush()
                        .await
                        .map_err(|e| format!("flush failed: {e}"))?;
                    file.sync_all()
                        .await
                        .map_err(|e| format!("sync_all failed: {e}"))?;
                    drop(file);

                    let verify_path = tmp_path.clone();
                    let info = tokio::task::spawn_blocking(move || verify_image_file(&verify_path))
                        .await
                        .map_err(|e| format!("verify join error: {e}"))??;

                    let shard = &info.sha256[..2];
                    let rel = format!("raw/{shard}/{}.{}", info.sha256, info.ext);
                    let final_path = pool_root.join(&rel);
                    if let Some(parent) = final_path.parent() {
                        tokio::fs::create_dir_all(parent)
                            .await
                            .map_err(|e| format!("mkdir {} failed: {e}", parent.display()))?;
                    }
                    let mut cache_hit = false;
                    if final_path.is_file() {
                        let check_path = final_path.clone();
                        let existing =
                            tokio::task::spawn_blocking(move || verify_image_file(&check_path))
                                .await
                                .map_err(|e| format!("verify existing join error: {e}"))?;
                        match existing {
                            Ok(ex) if ex.sha256 == info.sha256 => {
                                cache_hit = true;
                            }
                            _ => {
                                tokio::fs::rename(&tmp_path, &final_path)
                                    .await
                                    .map_err(|e| {
                                        format!("atomic replace corrupt blob failed: {e}")
                                    })?;
                                guard.disarm();
                            }
                        }
                    } else {
                        tokio::fs::rename(&tmp_path, &final_path)
                            .await
                            .map_err(|e| format!("atomic commit failed: {e}"))?;
                        guard.disarm();
                    }

                    let fetched_at = now_utc_rfc3339();
                    let (disp_w, disp_h) =
                        oriented_dimensions(info.width, info.height, info.orientation);
                    return Ok(RawReceipt {
                        observation_id: observation_id.to_string(),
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
                        fetched_at_utc: Some(fetched_at),
                        imported_at_utc: None,
                        cache_hit,
                    });
                }
                Err(e) => {
                    drop(permit);
                    let redirect = e.is_redirect();
                    last_err = format!("download request failed for {safe_url}: {}", describe(e));
                    if redirect {
                        return Err(last_err);
                    }
                }
            }
        }
        Err(last_err)
    }
}
