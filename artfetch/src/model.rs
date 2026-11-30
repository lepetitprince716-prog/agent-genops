use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashSet};

pub const ALL_SOURCES: &[&str] = &[
    "twitter",
    "bluesky",
    "danbooru",
    "gelbooru",
    "safebooru_org",
    "tbib",
    "yandere",
    "konachan",
    "e621",
    "pixiv",
    "ehentai",
    "artstation",
    "mastodon",
];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RatingTier {
    Sfw,
    Ecchi,
    MatureOnly,
    All,
}

impl RatingTier {
    pub fn parse_str(value: &str) -> Result<Self, String> {
        match value.trim().to_ascii_lowercase().as_str() {
            "sfw" => Ok(Self::Sfw),
            "ecchi" => Ok(Self::Ecchi),
            "mature" | "mature_only" | "nsfw_only" => Ok(Self::MatureOnly),
            "all" => Ok(Self::All),
            other => Err(format!(
                "unsupported rating tier '{other}'; expected sfw, ecchi, mature_only, or all"
            )),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Sfw => "sfw",
            Self::Ecchi => "ecchi",
            Self::MatureOnly => "nsfw_only",
            Self::All => "all",
        }
    }
}

#[derive(Debug, Clone)]
pub struct RatingPolicy {
    pub tier: RatingTier,
    pub allow_mature: bool,
    pub probe_ratings: HashSet<&'static str>,
}

impl RatingPolicy {
    pub fn resolve(rating_tier: Option<&str>, allow_mature: bool) -> Result<Self, String> {
        let tier = match rating_tier {
            None => {
                if allow_mature {
                    RatingTier::All
                } else {
                    RatingTier::Sfw
                }
            }
            Some(raw) => {
                let parsed = RatingTier::parse_str(raw)?;
                if parsed == RatingTier::Sfw && allow_mature {
                    return Err(
                        "conflicting flags: --rating-tier sfw cannot be combined with --allow-mature"
                            .to_string(),
                    );
                }
                parsed
            }
        };

        let probe_ratings: HashSet<&'static str> = match tier {
            RatingTier::Sfw => ["general", "sensitive", "unknown"].into_iter().collect(),
            RatingTier::Ecchi => ["general", "sensitive", "questionable", "unknown"]
                .into_iter()
                .collect(),
            RatingTier::MatureOnly => ["questionable", "explicit", "unknown"]
                .into_iter()
                .collect(),
            RatingTier::All => [
                "general",
                "sensitive",
                "questionable",
                "explicit",
                "unknown",
            ]
            .into_iter()
            .collect(),
        };

        Ok(Self {
            tier,
            allow_mature: tier != RatingTier::Sfw,
            probe_ratings,
        })
    }

    pub fn content_rating_label(&self) -> &'static str {
        if self.allow_mature { "mature" } else { "sfw" }
    }

    pub fn freeze_qualifies_rating(&self, normalized: &str) -> bool {
        match self.tier {
            RatingTier::Sfw => matches!(normalized, "general" | "sensitive"),
            RatingTier::Ecchi => matches!(normalized, "general" | "sensitive" | "questionable"),
            RatingTier::MatureOnly => matches!(normalized, "questionable" | "explicit"),
            RatingTier::All => true,
        }
    }

    pub fn freeze_forbids_rating(&self, normalized: &str) -> bool {
        match self.tier {
            RatingTier::Sfw => matches!(normalized, "questionable" | "explicit"),
            RatingTier::Ecchi => normalized == "explicit",
            RatingTier::MatureOnly => matches!(normalized, "general" | "sensitive"),
            RatingTier::All => false,
        }
    }
}

pub fn normalize_rating_code(raw: &str) -> &'static str {
    match raw.trim().to_ascii_lowercase().as_str() {
        "g" | "general" | "safe" | "sfw" => "general",
        "s" | "sensitive" => "sensitive",
        "q" | "questionable" | "ecchi" => "questionable",
        "e" | "explicit" | "nsfw" | "r18" | "r-18" | "r_18" | "mature" | "adult" => "explicit",
        _ => "unknown",
    }
}

pub fn is_canonical_unknown_rating(raw: &str) -> bool {
    raw.trim().eq_ignore_ascii_case("unknown")
}

pub fn is_valid_sha256_hex(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit())
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct CandidateItem {
    pub id: String,
    pub source: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub created_at: Option<String>,
    pub rating: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub width: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub height: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub file_ext: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub file_size: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub md5: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub score: Option<i64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub fav_count: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub image_url: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub source_url: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub parent_id: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub category: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub filecount: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub avg_kb_per_file: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub inferred_source_year: Option<i32>,
    #[serde(default)]
    pub is_backfill_suspect: bool,
    #[serde(default)]
    pub is_ai: bool,
    #[serde(default)]
    pub censorship: String,
    #[serde(default)]
    pub is_finished_candidate: bool,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub reject_reasons: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub all_seen_sources: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub all_seen_urls: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub tags: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub page_index: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub attachment_id: Option<String>,
    #[serde(skip)]
    pub raw_tags: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
pub struct PageKey {
    pub source_channel: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub authority: Option<String>,
    pub source_post_id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub page_index: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub attachment_id: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RawBlob {
    pub raw_sha256: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub raw_md5: Option<String>,
    pub raw_relpath: String,
    pub raw_bytes: u64,
    pub raw_width: u32,
    pub raw_height: u32,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub display_width: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub display_height: Option<u32>,
    pub raw_format: String,
    pub orientation: u8,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Observation {
    pub observation_id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub page: Option<PageKey>,
    pub rendition_key: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub source_url: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub original_page: Option<PageKey>,
    pub post_rating: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub posted_at_utc: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fetched_at_utc: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub imported_at_utc: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub raw_sha256: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub reported_md5: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub parent_id: Option<String>,
    pub batch_id: String,
    pub outcome: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FamilyConfidence {
    Exact,
    PageVerified,
    VisualVerified,
    Reviewed,
    Singleton,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ClusterReason {
    SameBytes,
    SamePage,
    FullFrame,
    RegisteredCrop,
    ReviewedLink,
    NewWork,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EdgeDecision {
    Accepted,
    Review,
    Rejected,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CropFit {
    pub scale: f64,
    pub tx: f64,
    pub ty: f64,
    pub inliers: u16,
    pub textured_tiles: u16,
    pub matched_tiles: u16,
    pub occupied_cells: u16,
    pub overlap_box: [u16; 4],
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MatchEvidence {
    pub algorithm: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub dhash_distance: Option<u8>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub phash_distance: Option<u8>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fit: Option<CropFit>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub review_ref: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FamilyMember {
    pub raw_sha256: String,
    pub work_family_id: String,
    pub observation_ids: Vec<String>,
    pub family_confidence: FamilyConfidence,
    pub cluster_reason: ClusterReason,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct FamilyEdge {
    pub left_sha256: String,
    pub right_sha256: String,
    pub reason: ClusterReason,
    pub decision: EdgeDecision,
    pub evidence: MatchEvidence,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WorkFamily {
    pub work_family_id: String,
    pub anchor_sha256: String,
    pub master_sha256: String,
    pub members: Vec<FamilyMember>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub split_lock: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub aliases: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RawReceipt {
    pub observation_id: String,
    pub blob: RawBlob,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub fetched_at_utc: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub imported_at_utc: Option<String>,
    pub cache_hit: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum StageFormat {
    Lossless,
    Preserve,
    Jpeg95,
}

impl StageFormat {
    pub fn parse_str(value: &str) -> Result<Self, String> {
        match value.trim().to_ascii_lowercase().as_str() {
            "lossless" => Ok(Self::Lossless),
            "preserve" => Ok(Self::Preserve),
            "jpeg95" => Ok(Self::Jpeg95),
            other => Err(format!(
                "unsupported stage format '{other}'; expected lossless, preserve, or jpeg95"
            )),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Lossless => "lossless",
            Self::Preserve => "preserve",
            Self::Jpeg95 => "jpeg95",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct IngestManifest {
    pub schema: String,
    pub snapshot_id: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub parent_snapshot_id: Option<String>,
    pub family_algorithm: String,
    pub observations: BTreeMap<String, Observation>,
    pub blobs: BTreeMap<String, RawBlob>,
    pub families: BTreeMap<String, WorkFamily>,
    pub edges: Vec<FamilyEdge>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    pub blob_warnings: BTreeMap<String, String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ImageFreezeEntry {
    pub id: String,
    pub split: String,
    pub image_relpath: String,
    pub image_sha256: String,
    pub raw_sha256: String,
    pub work_family_id: String,
    pub staged_width: u32,
    pub staged_height: u32,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub display_width: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub display_height: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub staged_orientation: Option<u8>,
    pub stage_format: StageFormat,
    pub transform: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub source_orientation: Option<u8>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub signature_action: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ImageFreezeManifest {
    pub schema: String,
    pub ingest_snapshot_sha256: String,
    pub selection_sha256: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub holdout_lock_sha256: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub holdout_lock_verified: Option<bool>,
    pub entries: Vec<ImageFreezeEntry>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub recurring_elements: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArtistCounts {
    pub danbooru_total: u64,
    pub danbooru_sfw: u64,
    pub danbooru_mature: u64,
    pub danbooru_sfw_ratio: Option<f64>,
    pub gelbooru_total: Option<u64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArtistProfile {
    pub schema: String,
    pub content_rating: String,
    pub query: String,
    pub canonical_tag: Option<String>,
    pub alias_from: Option<String>,
    pub other_names: Vec<String>,
    pub counts: ArtistCounts,
    pub resolved_targets: BTreeMap<String, String>,
    pub manual_or_browser_urls: Vec<String>,
}
