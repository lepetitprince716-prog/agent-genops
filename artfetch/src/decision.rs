use crate::http::{
    MAX_INPUT_IMAGE_BYTES, MAX_METADATA_CHUNK_BYTES, decode_image_file_with_sha,
    load_env_file_defaults, now_utc_rfc3339,
};
use crate::manifest::parse_manifest_bytes;
use crate::model::{is_canonical_unknown_rating, is_valid_sha256_hex, normalize_rating_code};
use crate::safe_path::join_rel_under;
use crate::stage::flatten_to_white_rgb;
use base64::Engine as _;
use base64::engine::general_purpose::STANDARD as B64;
use futures_util::StreamExt;
use image::{GenericImageView, imageops::FilterType};
use jpeg_encoder::{ColorType, Encoder, SamplingFactor};
use reqwest::Client;
use reqwest::redirect::Policy;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs::{File, OpenOptions};
use std::future::Future;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Component, Path, PathBuf};
use std::pin::Pin;
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use tokio::sync::{Notify, Semaphore};

pub const TRIAGE_REPORT_SCHEMA: &str = "artfetch.decision_triage/v1";
pub const DECISION_CACHE_VERSION: &str = "artfetch.decision_cache/v1";
pub const PREPROCESS_VERSION: &str = "preprocess_v1_jpeg85_444";
pub const BUILTIN_RUBRIC_VERSION: &str = "artfetch.rubric/v1";

pub const GEMINI_DECISION_ENDPOINT: &str =
    "https://generativelanguage.googleapis.com/v1beta/decisions";
pub const OPENROUTER_DECISION_ENDPOINT: &str = "https://openrouter.ai/api/alpha/decisions";

const MAX_QUESTIONS: usize = 64;
const MAX_CRITERIA: usize = 255;
const MAX_INSTRUCTION_BYTES: usize = 4096;
const MAX_CACHE_LINE_BYTES: usize = 1024 * 1024;
const PREP_MEMORY_BUDGET_MIB: usize = 512;
const MAX_RETRIES: u32 = 3;

const SFW_EXPLICIT_MAX: f64 = 0.25;
const SFW_QUESTIONABLE_MAX: f64 = 0.50;

static TMP_REPORT_SEQ: AtomicU64 = AtomicU64::new(1);

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DecisionProvider {
    Gemini,
    Openrouter,
}

impl DecisionProvider {
    pub fn parse_str(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().as_str() {
            "gemini" | "google" => Ok(Self::Gemini),
            "openrouter" => Ok(Self::Openrouter),
            other => Err(format!(
                "unsupported decision provider '{other}'; expected gemini or openrouter"
            )),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Gemini => "gemini",
            Self::Openrouter => "openrouter",
        }
    }

    pub fn default_model(&self) -> &'static str {
        match self {
            Self::Gemini => "gemini-decision-1",
            Self::Openrouter => "liquid/d1.3-ultra",
        }
    }

    pub fn endpoint(&self) -> &'static str {
        match self {
            Self::Gemini => GEMINI_DECISION_ENDPOINT,
            Self::Openrouter => OPENROUTER_DECISION_ENDPOINT,
        }
    }

    pub fn env_key_name(&self) -> &'static str {
        match self {
            Self::Gemini => "GEMINI_API_KEY",
            Self::Openrouter => "OPENROUTER_API_KEY",
        }
    }

    pub fn reports_cost_usd(&self) -> bool {
        matches!(self, Self::Openrouter)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ImageResolution {
    Low,
    Medium,
    High,
}

impl ImageResolution {
    pub fn parse_str(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().as_str() {
            "low" => Ok(Self::Low),
            "medium" => Ok(Self::Medium),
            "high" => Ok(Self::High),
            other => Err(format!(
                "unsupported resolution '{other}'; expected low, medium, or high"
            )),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Low => "low",
            Self::Medium => "medium",
            Self::High => "high",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RubricDomain {
    Anime,
    Painterly,
    Photo,
    Texture,
    General,
}

impl RubricDomain {
    pub fn parse_str(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().as_str() {
            "anime" => Ok(Self::Anime),
            "painterly" => Ok(Self::Painterly),
            "photo" => Ok(Self::Photo),
            "texture" => Ok(Self::Texture),
            "general" => Ok(Self::General),
            other => Err(format!(
                "unsupported domain '{other}'; expected anime, painterly, photo, texture, or general"
            )),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Anime => "anime",
            Self::Painterly => "painterly",
            Self::Photo => "photo",
            Self::Texture => "texture",
            Self::General => "general",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum SecondOpinionPolicy {
    Advisory,
    Veto,
    OverrideBlock,
}

impl SecondOpinionPolicy {
    pub fn parse_str(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().as_str() {
            "advisory" => Ok(Self::Advisory),
            "veto" => Ok(Self::Veto),
            "override-block" | "override_block" => Ok(Self::OverrideBlock),
            other => Err(format!(
                "unsupported second-opinion policy '{other}'; expected advisory, veto, or override-block"
            )),
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            Self::Advisory => "advisory",
            Self::Veto => "veto",
            Self::OverrideBlock => "override-block",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum QuestionSpec {
    Noul {
        instructions: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        true_description: Option<String>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        false_description: Option<String>,
    },
    Score {
        instructions: String,
        criteria: Vec<String>,
    },
    Choice {
        instructions: String,
        criteria: BTreeMap<String, String>,
    },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum NormalizedAnswer {
    Noul {
        noul: f64,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        confidence: Option<f64>,
    },
    Score {
        score: f64,
        max_level: usize,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        confidence: Option<f64>,
    },
    Choice {
        choice: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        confidence: Option<f64>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        probabilities: Option<BTreeMap<String, f64>>,
    },
    Refusal {
        #[serde(default, skip_serializing_if = "Option::is_none")]
        reason: Option<String>,
    },
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct UsageSummary {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub input_tokens: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub output_tokens: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub total_tokens: Option<u64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub cost_usd: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub served_by: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct GateThresholds {
    pub min_clean_prob: f64,
    pub max_watermark_prob: f64,
    pub max_unfinished_prob: f64,
    pub max_ai_prob: f64,
    pub min_composite: f64,
}

impl Default for GateThresholds {
    fn default() -> Self {
        Self {
            min_clean_prob: 0.38,
            max_watermark_prob: 0.35,
            max_unfinished_prob: 0.60,
            max_ai_prob: 0.35,
            min_composite: 0.62,
        }
    }
}

impl GateThresholds {
    pub fn validate(&self) -> Result<(), String> {
        for (name, val) in [
            ("--min-clean-prob", self.min_clean_prob),
            ("--max-watermark-prob", self.max_watermark_prob),
            ("--max-unfinished-prob", self.max_unfinished_prob),
            ("--max-ai-prob", self.max_ai_prob),
            ("--min-composite", self.min_composite),
        ] {
            if !val.is_finite() || !(0.0..=1.0).contains(&val) {
                return Err(format!("{name} must be a finite number in [0.0, 1.0]"));
            }
        }
        Ok(())
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RubricScores {
    pub decision_prob: f64,
    pub watermark_prob: f64,
    pub unfinished_prob: f64,
    pub ai_artifact_prob: f64,
    pub craft_score: f64,
    pub gallery_score: f64,
    pub composite_score: f64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub style_match_score: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub min_confidence: Option<f64>,
}

#[derive(Debug, Clone)]
pub enum TriageInput {
    Dirs(Vec<PathBuf>),
    Manifest(PathBuf),
}

#[derive(Debug, Clone)]
pub struct TriageConfig {
    pub input: TriageInput,
    pub out_path: PathBuf,
    pub provider: DecisionProvider,
    pub model: String,
    pub resolution: ImageResolution,
    pub max_edge: u32,
    pub domain: RubricDomain,
    pub domain_explicit: bool,
    pub target_style: Option<String>,
    pub questions_json: Option<PathBuf>,
    pub tagger_json: Option<PathBuf>,
    pub allow_unverified_sfw: bool,
    pub cache_path: Option<PathBuf>,
    pub concurrency: usize,
    pub timeout_secs: u64,
    pub max_calls: usize,
    pub max_cost_usd: Option<f64>,
    pub thresholds: GateThresholds,
    pub thresholds_explicit: bool,
    pub second_opinion_provider: Option<DecisionProvider>,
    pub second_opinion_model: Option<String>,
    pub second_opinion_policy: SecondOpinionPolicy,
    pub run: bool,
}

impl TriageConfig {
    pub fn validate(&self) -> Result<(), String> {
        if self.model.trim().is_empty() {
            return Err("--model must be non-empty".to_string());
        }
        if !(128..=2048).contains(&self.max_edge) {
            return Err("--max-edge must be in 128..=2048".to_string());
        }
        if !(1..=16).contains(&self.concurrency) {
            return Err("--concurrency must be in 1..=16".to_string());
        }
        if !(5..=120).contains(&self.timeout_secs) {
            return Err("--timeout-secs must be in 5..=120".to_string());
        }
        if self.max_calls == 0 {
            return Err("--max-calls must be at least 1".to_string());
        }
        if let Some(cost) = self.max_cost_usd
            && (!cost.is_finite() || cost <= 0.0)
        {
            return Err("--max-cost-usd must be a positive finite number".to_string());
        }
        self.thresholds.validate()?;

        match (&self.second_opinion_provider, &self.second_opinion_model) {
            (Some(_), None) | (None, Some(_)) => {
                return Err(
                    "--second-opinion-provider and --second-opinion-model must be provided together"
                        .to_string(),
                );
            }
            (Some(sp), Some(sm)) => {
                if sm.trim().is_empty() {
                    return Err("--second-opinion-model must be non-empty".to_string());
                }
                if *sp == self.provider && sm.trim() == self.model.trim() {
                    return Err(
                        "second-opinion (provider, model) must differ from primary (provider, model)"
                            .to_string(),
                    );
                }
            }
            (None, None) => {}
        }

        if self.resolution == ImageResolution::Medium
            && (self.provider == DecisionProvider::Openrouter
                || self.second_opinion_provider == Some(DecisionProvider::Openrouter))
        {
            return Err(
                "openrouter Decisions API supports --resolution low or high only (not medium)"
                    .to_string(),
            );
        }

        if self.questions_json.is_some() {
            if self.domain_explicit || self.target_style.is_some() || self.thresholds_explicit {
                return Err(
                    "--questions-json cannot be combined with --domain, --target-style, or built-in gate threshold flags"
                        .to_string(),
                );
            }
            if self.second_opinion_provider.is_some() {
                return Err(
                    "--questions-json custom annotation mode does not support built-in borderline second-opinion routing"
                        .to_string(),
                );
            }
        }

        if self.second_opinion_provider.is_some()
            && self.second_opinion_policy == SecondOpinionPolicy::OverrideBlock
            && self.tagger_json.is_none()
        {
            return Err(
                "--second-opinion-policy override-block requires --tagger-json local SFW verification"
                    .to_string(),
            );
        }

        if self.max_cost_usd.is_some() {
            let any_cost_provider = self.provider.reports_cost_usd()
                || self
                    .second_opinion_provider
                    .is_some_and(|p| p.reports_cost_usd());
            if !any_cost_provider {
                return Err(
                    "--max-cost-usd requires openrouter as primary or second-opinion provider (gemini does not return USD receipts)"
                        .to_string(),
                );
            }
        }

        match &self.input {
            TriageInput::Dirs(dirs) => {
                if dirs.is_empty() {
                    return Err("triage requires --in-dir or --manifest".to_string());
                }
                for d in dirs {
                    reject_restricted_lexical_path(d, "--in-dir")?;
                    if !d.is_dir() {
                        return Err(format!("--in-dir is not a directory: {}", d.display()));
                    }
                }
            }
            TriageInput::Manifest(m) => {
                reject_restricted_lexical_path(m, "--manifest")?;
                reject_symlink_entry(m, "--manifest")?;
                if !m.is_file() {
                    return Err(format!("--manifest is not a file: {}", m.display()));
                }
            }
        }

        if let Some(ref qp) = self.questions_json {
            reject_symlink_entry(qp, "--questions-json")?;
        }
        if let Some(ref tp) = self.tagger_json {
            reject_symlink_entry(tp, "--tagger-json")?;
        }

        reject_symlink_destination(&self.out_path, "--out")?;
        if let Some(ref cp) = self.cache_path {
            reject_symlink_destination(cp, "--cache")?;
        }

        self.check_path_aliases()?;
        Ok(())
    }

    fn check_path_aliases(&self) -> Result<(), String> {
        let out_norm = normalize_dest_path(&self.out_path)?;
        let cache_norm = match &self.cache_path {
            Some(p) => Some(normalize_dest_path(p)?),
            None => None,
        };
        if let Some(ref cn) = cache_norm
            && *cn == out_norm
        {
            return Err("--out and --cache must not refer to the same file".to_string());
        }

        let mut input_paths = Vec::new();
        match &self.input {
            TriageInput::Dirs(dirs) => {
                for d in dirs {
                    if let Ok(c) = d.canonicalize() {
                        input_paths.push(c);
                    }
                }
            }
            TriageInput::Manifest(m) => {
                if let Ok(c) = m.canonicalize() {
                    input_paths.push(c);
                }
            }
        }
        if let Some(ref tp) = self.tagger_json
            && let Ok(c) = tp.canonicalize()
        {
            input_paths.push(c);
        }
        if let Some(ref qp) = self.questions_json
            && let Ok(c) = qp.canonicalize()
        {
            input_paths.push(c);
        }

        for inp in &input_paths {
            if *inp == out_norm {
                return Err("--out must not overwrite an input path".to_string());
            }
            if cache_norm.as_ref() == Some(inp) {
                return Err("--cache must not overwrite an input path".to_string());
            }
        }
        Ok(())
    }
}

#[derive(Debug, Clone)]
pub struct TransportRequest {
    pub provider: DecisionProvider,
    pub endpoint: String,
    pub auth_header_name: &'static str,
    pub auth_header_value: String,
    pub body: Value,
    pub timeout: Duration,
}

#[derive(Debug, Clone)]
pub struct TransportResponse {
    pub status: u16,
    pub retry_after_secs: Option<u64>,
    pub ratelimit_reset_ms: Option<u64>,
    pub body: Vec<u8>,
}

#[derive(Debug, Clone)]
pub enum TransportError {
    Timeout,
    RedirectBlocked,
    BodyTooLarge,
    Network(String),
}

pub type TransportFuture<'a> =
    Pin<Box<dyn Future<Output = Result<TransportResponse, TransportError>> + Send + 'a>>;

pub trait DecisionTransport: Send + Sync {
    fn send<'a>(&'a self, req: TransportRequest) -> TransportFuture<'a>;
}

pub struct HttpDecisionTransport {
    client: Client,
    max_body_bytes: u64,
}

impl HttpDecisionTransport {
    pub fn new() -> Result<Self, String> {
        // Hardened API client: 0 redirects prevents credential forwarding on 3xx.
        let client = Client::builder()
            .user_agent("artfetch/0.1.0")
            .redirect(Policy::none())
            .build()
            .map_err(|e| format!("failed to build decision HTTP client: {e}"))?;
        Ok(Self {
            client,
            max_body_bytes: MAX_METADATA_CHUNK_BYTES,
        })
    }
}

impl DecisionTransport for HttpDecisionTransport {
    fn send<'a>(&'a self, req: TransportRequest) -> TransportFuture<'a> {
        let client = self.client.clone();
        let max_body = self.max_body_bytes;
        Box::pin(async move {
            let resp = client
                .post(&req.endpoint)
                .timeout(req.timeout)
                .header(req.auth_header_name, &req.auth_header_value)
                .header("content-type", "application/json")
                .json(&req.body)
                .send()
                .await
                .map_err(|e| {
                    if e.is_timeout() {
                        TransportError::Timeout
                    } else if e.is_redirect() {
                        TransportError::RedirectBlocked
                    } else {
                        TransportError::Network(redact_secret(
                            &e.to_string(),
                            &req.auth_header_value,
                        ))
                    }
                })?;

            let status = resp.status();
            if status.is_redirection() {
                return Err(TransportError::RedirectBlocked);
            }
            let retry_after_secs = resp
                .headers()
                .get("retry-after")
                .and_then(|v| v.to_str().ok())
                .and_then(|s| s.trim().parse::<u64>().ok());
            let ratelimit_reset_ms = resp
                .headers()
                .get("x-ratelimit-reset")
                .and_then(|v| v.to_str().ok())
                .and_then(|s| s.trim().parse::<u64>().ok());

            let mut out = Vec::new();
            let mut stream = resp.bytes_stream();
            while let Some(chunk) = stream.next().await {
                let bytes = chunk.map_err(|e| {
                    if e.is_timeout() {
                        TransportError::Timeout
                    } else {
                        TransportError::Network(redact_secret(
                            &e.to_string(),
                            &req.auth_header_value,
                        ))
                    }
                })?;
                if (out.len() as u64).saturating_add(bytes.len() as u64) > max_body {
                    return Err(TransportError::BodyTooLarge);
                }
                out.extend_from_slice(&bytes);
            }

            Ok(TransportResponse {
                status: status.as_u16(),
                retry_after_secs,
                ratelimit_reset_ms,
                body: out,
            })
        })
    }
}

pub fn resolve_provider_key(provider: DecisionProvider) -> Option<String> {
    let var_name = provider.env_key_name();
    if let Ok(val) = std::env::var(var_name) {
        let trimmed = val.trim();
        if !trimmed.is_empty() {
            return Some(trimmed.to_string());
        }
    }
    let defaults = load_env_file_defaults();
    defaults
        .get(var_name)
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
}

pub fn decision_provider_status() -> Value {
    let gemini = resolve_provider_key(DecisionProvider::Gemini).is_some();
    let openrouter = resolve_provider_key(DecisionProvider::Openrouter).is_some();
    json!({
        "gemini": {
            "configured": gemini,
            "env_var": DecisionProvider::Gemini.env_key_name(),
            "default_model": DecisionProvider::Gemini.default_model(),
        },
        "openrouter": {
            "configured": openrouter,
            "env_var": DecisionProvider::Openrouter.env_key_name(),
            "default_model": DecisionProvider::Openrouter.default_model(),
        }
    })
}

pub fn redact_secret(text: &str, secret: &str) -> String {
    let mut out = text.to_string();
    if !secret.is_empty() {
        out = out.replace(secret, "REDACTED");
        if let Some(bare) = secret.strip_prefix("Bearer ")
            && !bare.is_empty()
        {
            out = out.replace(bare, "REDACTED");
        }
    }
    out
}

fn is_restricted_component(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "nsfw" || lower == "_age_quarantine"
}

fn check_path_components(path: &Path, label: &str) -> Result<(), String> {
    for comp in path.components() {
        if let Component::Normal(os) = comp
            && let Some(s) = os.to_str()
            && is_restricted_component(s)
        {
            return Err(format!(
                "SFW cloud boundary violation: {label} contains restricted segment '{s}'"
            ));
        }
    }
    Ok(())
}

pub fn reject_restricted_lexical_path(path: &Path, label: &str) -> Result<(), String> {
    check_path_components(path, label)
}

pub fn assert_sfw_candidate_path(
    lexical_path: &Path,
    canonical_path: &Path,
    label: &str,
) -> Result<(), String> {
    check_path_components(lexical_path, label)?;
    check_path_components(canonical_path, label)?;
    Ok(())
}

fn reject_symlink_entry(path: &Path, label: &str) -> Result<(), String> {
    if let Ok(meta) = std::fs::symlink_metadata(path)
        && meta.file_type().is_symlink()
    {
        return Err(format!("refusing symlink for {label}"));
    }
    Ok(())
}

fn reject_symlink_destination(path: &Path, label: &str) -> Result<(), String> {
    reject_symlink_entry(path, label)?;
    if let Some(parent) = path.parent()
        && !parent.as_os_str().is_empty()
        && parent.exists()
    {
        reject_symlink_entry(parent, &format!("{label} parent directory"))?;
    }
    Ok(())
}

fn normalize_dest_path(path: &Path) -> Result<PathBuf, String> {
    if path.exists() {
        return path
            .canonicalize()
            .map_err(|e| format!("failed resolving destination path: {e}"));
    }
    let parent = match path.parent() {
        Some(p) if !p.as_os_str().is_empty() => p,
        _ => Path::new("."),
    };
    let canon_parent = if parent.exists() {
        parent
            .canonicalize()
            .map_err(|e| format!("failed resolving parent directory: {e}"))?
    } else {
        parent.to_path_buf()
    };
    let name = path
        .file_name()
        .ok_or_else(|| "destination path must include a file name".to_string())?;
    Ok(canon_parent.join(name))
}

pub fn build_builtin_questions(
    domain: RubricDomain,
    target_style: Option<&str>,
) -> BTreeMap<String, QuestionSpec> {
    let (unfinished_instr, craft_criteria): (&str, Vec<&str>) = match domain {
        RubricDomain::Anime => (
            "Is this image an unfinished rough sketch, uncolored monochrome lineart, multi-panel comic/4koma, character turnaround reference sheet, or multi-image collage rather than a single finished illustration?",
            vec![
                "Unusable: placeholder, severe blur, broken anatomy, or messy collage.",
                "Low craft: rough sketch, flat amateur shading, heavy compression, or awkward framing.",
                "Solid finished illustration: clean rendering, coherent lighting, and complete composition.",
                "Masterwork commercial illustration: crisp details, deliberate color/light harmony, and strong silhouette.",
            ],
        ),
        RubricDomain::Painterly => (
            "Is this image an unfinished wireframe/WIP draft, multi-panel collage, infographic, or UI screenshot rather than a complete painting or finished concept art? (Finished oil impasto, brushwork, and tonal monochrome studies count as finished, NOT unfinished.)",
            vec![
                "Unusable: placeholder, severe blur, screenshot, or heavily corrupted image.",
                "Low craft: rough unfinished study, muddy values, or weak composition.",
                "Solid finished painting or concept artwork with clear lighting and form.",
                "Museum or top commercial-grade painterly masterwork with rich texture, depth, and lighting.",
            ],
        ),
        RubricDomain::Photo => (
            "Is this image a multi-photo collage, screenshot, meme, infographic, or heavily bordered frame rather than a single clean photograph? (Intentional black-and-white photography and shallow depth-of-field bokeh are valid clean photographs, NOT defects.)",
            vec![
                "Unusable: severely out-of-focus subject, corrupted, screenshot, or heavy border collage.",
                "Snapshot quality: poor exposure, flat lighting, clutter, or heavy compression.",
                "Clean, well-exposed editorial or documentary photograph with crisp in-focus subject.",
                "Exceptional commercial or fine-art photograph with deliberate light, texture, and composition.",
            ],
        ),
        RubricDomain::Texture => (
            "Is this image a UI screenshot, diagram, multi-tile grid, or heavily watermarked preview rather than a clean high-resolution surface or material capture?",
            vec![
                "Unusable: blurry, upscaled smudge, watermarked preview, or UI capture.",
                "Low detail: soft micro-surface or noticeable compression artifacts.",
                "Clean sharp surface texture with clear physical material detail.",
                "Ultra-crisp macro/archival material capture with rich micro-frequency detail.",
            ],
        ),
        RubricDomain::General => (
            "Is this image an unfinished rough WIP sketch, multi-panel comic/collage, character reference sheet, infographic, or UI screenshot rather than a single finished visual artwork or photograph?",
            vec![
                "Unusable: placeholder, blurry upscale, screenshot, or broken visual.",
                "Low craft: rough WIP, flat/muddy rendering, or noisy snapshot.",
                "Solid finished artwork or photograph with clean detail and composition.",
                "Exceptional commercial/archival masterwork with crisp detail and cohesive lighting.",
            ],
        ),
    };

    let mut q = BTreeMap::new();
    q.insert(
        "clean_master".to_string(),
        QuestionSpec::Noul {
            instructions: format!(
                "For a high-resolution {} training and showcase dataset, is this image a single clean, finished, unwatermarked visual master suitable to keep without further cleanup?",
                domain.as_str()
            ),
            true_description: None,
            false_description: None,
        },
    );
    q.insert(
        "has_watermark_or_promo".to_string(),
        QuestionSpec::Noul {
            instructions: "Does this image contain any visible watermark, diagonal SAMPLE stamp, creator handle/URL overlay, Patreon/FANBOX promo bar, price sheet, magazine cover text, or overlaid UI chrome?".to_string(),
            true_description: None,
            false_description: None,
        },
    );
    q.insert(
        "is_unfinished_or_layout".to_string(),
        QuestionSpec::Noul {
            instructions: unfinished_instr.to_string(),
            true_description: None,
            false_description: None,
        },
    );
    q.insert(
        "has_ai_slop_artifacts".to_string(),
        QuestionSpec::Noul {
            instructions: "Does this image display clear AI-generation failure artifacts such as fused/extra fingers, melted or asymmetric eyes/accessories, garbled pseudo-text, incoherent warped background geometry, or generic over-smoothed plastic sheen?".to_string(),
            true_description: None,
            false_description: None,
        },
    );
    q.insert(
        "visual_craft".to_string(),
        QuestionSpec::Score {
            instructions:
                "Rate the overall visual completion, sharpness, and craft quality of this image."
                    .to_string(),
            criteria: craft_criteria.into_iter().map(String::from).collect(),
        },
    );
    q.insert(
        "gallery_appeal".to_string(),
        QuestionSpec::Score {
            instructions: "Rate how compelling, clean, and eye-catching this image would be as a public portfolio or model showcase sample.".to_string(),
            criteria: vec![
                "Poor showcase: obvious defects, clutter, watermark, or awkward crop.".to_string(),
                "Passable but generic or flat.".to_string(),
                "Strong clean showcase sample.".to_string(),
                "Standout hero showcase piece with memorable composition and lighting.".to_string(),
            ],
        },
    );
    if let Some(style) = target_style.map(str::trim).filter(|s| !s.is_empty()) {
        q.insert(
            "style_match".to_string(),
            QuestionSpec::Score {
                instructions: format!(
                    "How faithfully does this image match the target visual style: {style}?"
                ),
                criteria: vec![
                    "Off-style: clearly belongs to a different medium or aesthetic.".to_string(),
                    "Weak match: only superficial overlap with the target style.".to_string(),
                    "Good match: captures most defining visual traits of the target style."
                        .to_string(),
                    "Spot-on exemplar: quintessential match for the target style.".to_string(),
                ],
            },
        );
    }
    q
}

pub fn validate_questions(questions: &BTreeMap<String, QuestionSpec>) -> Result<(), String> {
    if questions.is_empty() {
        return Err("questions must be non-empty".to_string());
    }
    if questions.len() > MAX_QUESTIONS {
        return Err(format!(
            "questions count {} exceeds limit {MAX_QUESTIONS}",
            questions.len()
        ));
    }
    for (key, spec) in questions {
        let valid_key = !key.is_empty()
            && key.len() <= 64
            && key
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-');
        if !valid_key {
            return Err(format!(
                "invalid question key '{key}': must match ^[A-Za-z0-9_-]{{1,64}}$"
            ));
        }
        match spec {
            QuestionSpec::Noul {
                instructions,
                true_description,
                false_description,
            } => {
                validate_nonempty_bounded(instructions, &format!("question '{key}' instructions"))?;
                if let Some(td) = true_description {
                    validate_nonempty_bounded(td, &format!("question '{key}' true_description"))?;
                }
                if let Some(fd) = false_description {
                    validate_nonempty_bounded(fd, &format!("question '{key}' false_description"))?;
                }
            }
            QuestionSpec::Score {
                instructions,
                criteria,
            } => {
                validate_nonempty_bounded(instructions, &format!("question '{key}' instructions"))?;
                if criteria.len() < 2 || criteria.len() > MAX_CRITERIA {
                    return Err(format!(
                        "score question '{key}' requires 2..={MAX_CRITERIA} criteria levels"
                    ));
                }
                for (i, lvl) in criteria.iter().enumerate() {
                    validate_nonempty_bounded(lvl, &format!("question '{key}' criteria[{i}]"))?;
                }
            }
            QuestionSpec::Choice {
                instructions,
                criteria,
            } => {
                validate_nonempty_bounded(instructions, &format!("question '{key}' instructions"))?;
                if criteria.len() < 2 || criteria.len() > MAX_CRITERIA {
                    return Err(format!(
                        "choice question '{key}' requires 2..={MAX_CRITERIA} options"
                    ));
                }
                for (opt_k, opt_v) in criteria {
                    if opt_k.is_empty() || opt_k != opt_k.trim() || opt_k.len() > 64 {
                        return Err(format!(
                            "choice question '{key}' has invalid option key '{opt_k}'"
                        ));
                    }
                    validate_nonempty_bounded(
                        opt_v,
                        &format!("question '{key}' option '{opt_k}'"),
                    )?;
                }
            }
        }
    }
    Ok(())
}

fn validate_nonempty_bounded(text: &str, label: &str) -> Result<(), String> {
    if text.trim().is_empty() {
        return Err(format!("{label} must be non-empty"));
    }
    if text.len() > MAX_INSTRUCTION_BYTES {
        return Err(format!(
            "{label} exceeds {MAX_INSTRUCTION_BYTES} byte limit"
        ));
    }
    Ok(())
}

pub fn load_custom_questions(path: &Path) -> Result<BTreeMap<String, QuestionSpec>, String> {
    let raw =
        std::fs::read_to_string(path).map_err(|e| format!("failed reading questions JSON: {e}"))?;
    let val: Value =
        serde_json::from_str(&raw).map_err(|e| format!("invalid questions JSON: {e}"))?;
    let obj = val
        .as_object()
        .ok_or_else(|| "questions JSON root must be an object".to_string())?;
    let map_val = obj
        .get("questions")
        .and_then(Value::as_object)
        .unwrap_or(obj);

    let mut out = BTreeMap::new();
    for (k, v) in map_val {
        let qobj = v
            .as_object()
            .ok_or_else(|| format!("question '{k}' must be an object"))?;
        let qtype = qobj
            .get("type")
            .and_then(Value::as_str)
            .ok_or_else(|| format!("question '{k}' missing string 'type'"))?;
        let instructions = qobj
            .get("instructions")
            .and_then(Value::as_str)
            .ok_or_else(|| format!("question '{k}' missing string 'instructions'"))?
            .to_string();
        let spec = match qtype {
            "noul" => {
                let (td, fd) = if let Some(crit) = qobj.get("criteria").and_then(Value::as_object) {
                    let t = crit
                        .get("true_description")
                        .or_else(|| crit.get("true"))
                        .and_then(Value::as_str)
                        .map(String::from);
                    let f = crit
                        .get("false_description")
                        .or_else(|| crit.get("false"))
                        .and_then(Value::as_str)
                        .map(String::from);
                    (t, f)
                } else {
                    (
                        qobj.get("true_description")
                            .and_then(Value::as_str)
                            .map(String::from),
                        qobj.get("false_description")
                            .and_then(Value::as_str)
                            .map(String::from),
                    )
                };
                QuestionSpec::Noul {
                    instructions,
                    true_description: td,
                    false_description: fd,
                }
            }
            "score" => {
                let arr = qobj
                    .get("criteria")
                    .and_then(Value::as_array)
                    .ok_or_else(|| format!("score question '{k}' requires 'criteria' array"))?;
                let mut criteria = Vec::with_capacity(arr.len());
                for item in arr {
                    let s = item.as_str().ok_or_else(|| {
                        format!("score question '{k}' criteria entries must be strings")
                    })?;
                    criteria.push(s.to_string());
                }
                QuestionSpec::Score {
                    instructions,
                    criteria,
                }
            }
            "choice" => {
                let crit_obj = qobj
                    .get("criteria")
                    .and_then(Value::as_object)
                    .ok_or_else(|| format!("choice question '{k}' requires 'criteria' object"))?;
                let mut criteria = BTreeMap::new();
                for (ck, cv) in crit_obj {
                    let s = cv.as_str().ok_or_else(|| {
                        format!("choice question '{k}' option '{ck}' description must be a string")
                    })?;
                    criteria.insert(ck.clone(), s.to_string());
                }
                QuestionSpec::Choice {
                    instructions,
                    criteria,
                }
            }
            other => {
                return Err(format!("question '{k}' has unsupported type '{other}'"));
            }
        };
        out.insert(k.clone(), spec);
    }
    validate_questions(&out)?;
    Ok(out)
}

pub fn serialize_provider_request(
    provider: DecisionProvider,
    model: &str,
    image_b64: &str,
    resolution: ImageResolution,
    questions: &BTreeMap<String, QuestionSpec>,
) -> Result<Value, String> {
    if provider == DecisionProvider::Openrouter && resolution == ImageResolution::Medium {
        return Err("openrouter does not support image resolution 'medium'".to_string());
    }
    let mut q_map = Map::new();
    for (k, spec) in questions {
        let qv = match spec {
            QuestionSpec::Noul {
                instructions,
                true_description,
                false_description,
            } => {
                let mut obj = Map::new();
                obj.insert("type".to_string(), json!("noul"));
                obj.insert("instructions".to_string(), json!(instructions));
                if true_description.is_some() || false_description.is_some() {
                    let mut crit = Map::new();
                    match provider {
                        DecisionProvider::Gemini => {
                            if let Some(t) = true_description {
                                crit.insert("true_description".to_string(), json!(t));
                            }
                            if let Some(f) = false_description {
                                crit.insert("false_description".to_string(), json!(f));
                            }
                        }
                        DecisionProvider::Openrouter => {
                            if let Some(t) = true_description {
                                crit.insert("true".to_string(), json!(t));
                            }
                            if let Some(f) = false_description {
                                crit.insert("false".to_string(), json!(f));
                            }
                        }
                    }
                    obj.insert("criteria".to_string(), Value::Object(crit));
                }
                Value::Object(obj)
            }
            QuestionSpec::Score {
                instructions,
                criteria,
            } => json!({
                "type": "score",
                "instructions": instructions,
                "criteria": criteria,
            }),
            QuestionSpec::Choice {
                instructions,
                criteria,
            } => json!({
                "type": "choice",
                "instructions": instructions,
                "criteria": criteria,
            }),
        };
        q_map.insert(k.clone(), qv);
    }

    match provider {
        DecisionProvider::Gemini => Ok(json!({
            "model": model,
            "input": [{
                "type": "image",
                "data": image_b64,
                "mime_type": "image/jpeg",
                "resolution": resolution.as_str(),
            }],
            "questions": Value::Object(q_map),
        })),
        DecisionProvider::Openrouter => Ok(json!({
            "model": model,
            "state": [{
                "type": "image_url",
                "image_url": {
                    "url": format!("data:image/jpeg;base64,{image_b64}"),
                    "detail": resolution.as_str(),
                }
            }],
            "questions": Value::Object(q_map),
        })),
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum ClassifiedReply {
    Answered {
        answers: BTreeMap<String, NormalizedAnswer>,
        usage: UsageSummary,
    },
    Blocked {
        code: String,
    },
    AuthError,
    QuotaExhausted,
    Retryable {
        code: String,
        wait_hint_ms: Option<u64>,
    },
    Malformed {
        code: String,
    },
}

fn is_safety_token(raw: &str) -> bool {
    let lower = raw.to_ascii_lowercase();
    matches!(
        lower.as_str(),
        "safety"
            | "prohibited_content"
            | "blocklist"
            | "image_safety"
            | "content_blocked"
            | "moderation"
            | "content_filter"
    ) || lower.contains("prohibited_content")
        || lower.contains("image_safety")
        || lower.contains("content_blocked")
        || lower.contains("safety")
}

fn is_daily_quota_error(err: &Value) -> bool {
    if let Some(ls) = err
        .pointer("/metadata/limit_source")
        .and_then(Value::as_str)
        && ls.eq_ignore_ascii_case("openrouter_free_tier_daily")
    {
        return true;
    }
    if let Some(code) = err.get("code").and_then(Value::as_str)
        && code.to_ascii_lowercase().contains("quota_exceeded")
    {
        return true;
    }
    if let Some(status) = err.get("status").and_then(Value::as_str)
        && status.to_ascii_lowercase().contains("quota")
    {
        return true;
    }
    if let Some(msg) = err.get("message").and_then(Value::as_str) {
        let lower = msg.to_ascii_lowercase();
        if lower.contains("perday")
            || lower.contains("daily limit")
            || lower.contains("quota_exceeded")
        {
            return true;
        }
    }
    if let Some(details) = err.get("details").and_then(Value::as_array) {
        for d in details {
            if let Some(r) = d.get("reason").and_then(Value::as_str)
                && (r.to_ascii_lowercase().contains("quota") || r.contains("PerDay"))
            {
                return true;
            }
            if let Some(viols) = d.get("violations").and_then(Value::as_array) {
                for v in viols {
                    if let Some(qid) = v.get("quotaId").and_then(Value::as_str)
                        && qid.contains("PerDay")
                    {
                        return true;
                    }
                }
            }
        }
    }
    false
}

fn has_safety_error_signal(err: &Value) -> bool {
    if let Some(code) = err.get("code").and_then(Value::as_str)
        && is_safety_token(code)
    {
        return true;
    }
    if let Some(status) = err.get("status").and_then(Value::as_str)
        && is_safety_token(status)
    {
        return true;
    }
    if let Some(msg) = err.get("message").and_then(Value::as_str)
        && is_safety_token(msg)
    {
        return true;
    }
    if let Some(details) = err.get("details").and_then(Value::as_array) {
        for d in details {
            if let Some(r) = d.get("reason").and_then(Value::as_str)
                && is_safety_token(r)
            {
                return true;
            }
        }
    }
    false
}

fn openrouter_reset_wait_ms(err: &Value, header_reset_ms: Option<u64>, now_ms: u64) -> Option<u64> {
    let meta_reset = err
        .pointer("/metadata/headers/X-RateLimit-Reset")
        .or_else(|| err.pointer("/metadata/headers/x-ratelimit-reset"))
        .and_then(|v| {
            v.as_u64()
                .or_else(|| v.as_str().and_then(|s| s.trim().parse::<u64>().ok()))
        });
    let reset = meta_reset.or(header_reset_ms)?;
    reset.checked_sub(now_ms).filter(|&d| d > 0)
}

fn classify_error_status_and_body(
    status: u16,
    err_obj: Option<&Value>,
    retry_after_secs: Option<u64>,
    ratelimit_reset_ms: Option<u64>,
    now_ms: u64,
) -> ClassifiedReply {
    let embedded_code = err_obj
        .and_then(|e| e.get("code"))
        .and_then(Value::as_u64)
        .map(|c| c as u16);
    let eff_status = if (200..300).contains(&status) {
        embedded_code.unwrap_or(502)
    } else {
        status
    };

    if eff_status == 401 {
        return ClassifiedReply::AuthError;
    }
    if eff_status == 402 || err_obj.is_some_and(is_daily_quota_error) {
        return ClassifiedReply::QuotaExhausted;
    }
    if (eff_status == 400 || eff_status == 403) && err_obj.is_some_and(has_safety_error_signal) {
        return ClassifiedReply::Blocked {
            code: "safety_blocked".to_string(),
        };
    }
    if eff_status == 403 {
        return ClassifiedReply::AuthError;
    }

    if let Some(ls) = err_obj
        .and_then(|e| e.pointer("/metadata/limit_source"))
        .and_then(Value::as_str)
    {
        if ls.eq_ignore_ascii_case("upstream_provider_shared_pool") {
            return ClassifiedReply::Retryable {
                code: "upstream_busy".to_string(),
                wait_hint_ms: retry_after_secs.map(|s| s.saturating_mul(1000)),
            };
        }
        if ls.eq_ignore_ascii_case("openrouter_free_tier_per_minute") {
            return ClassifiedReply::Retryable {
                code: "rate_limited".to_string(),
                wait_hint_ms: openrouter_reset_wait_ms(
                    err_obj.unwrap(),
                    ratelimit_reset_ms,
                    now_ms,
                )
                .or_else(|| retry_after_secs.map(|s| s.saturating_mul(1000))),
            };
        }
    }

    if eff_status == 429 {
        let wait_hint_ms = retry_after_secs
            .map(|s| s.saturating_mul(1000))
            .or_else(|| {
                err_obj.and_then(|e| openrouter_reset_wait_ms(e, ratelimit_reset_ms, now_ms))
            });
        return ClassifiedReply::Retryable {
            code: "rate_limited".to_string(),
            wait_hint_ms,
        };
    }
    if matches!(eff_status, 500 | 502 | 503 | 504) {
        return ClassifiedReply::Retryable {
            code: format!("http_{eff_status}"),
            wait_hint_ms: retry_after_secs.map(|s| s.saturating_mul(1000)),
        };
    }
    ClassifiedReply::Malformed {
        code: format!("http_{eff_status}"),
    }
}

pub fn classify_and_normalize_response(
    provider: DecisionProvider,
    questions: &BTreeMap<String, QuestionSpec>,
    resp: &TransportResponse,
    now_ms: u64,
) -> ClassifiedReply {
    let parsed: Option<Value> = serde_json::from_slice(&resp.body).ok();

    if !(200..300).contains(&resp.status) {
        let err_obj = parsed.as_ref().and_then(|v| v.get("error").or(Some(v)));
        return classify_error_status_and_body(
            resp.status,
            err_obj,
            resp.retry_after_secs,
            resp.ratelimit_reset_ms,
            now_ms,
        );
    }

    let Some(doc) = parsed else {
        return ClassifiedReply::Malformed {
            code: "invalid_json".to_string(),
        };
    };

    if let Some(err_obj) = doc.get("error")
        && !err_obj.is_null()
    {
        return classify_error_status_and_body(
            resp.status,
            Some(err_obj),
            resp.retry_after_secs,
            resp.ratelimit_reset_ms,
            now_ms,
        );
    }

    if let Some(block) = doc
        .pointer("/prompt_feedback/block_reason")
        .and_then(Value::as_str)
        && !block.trim().is_empty()
    {
        return ClassifiedReply::Blocked {
            code: "safety_blocked".to_string(),
        };
    }

    let Some(ans_obj) = doc.get("answers").and_then(Value::as_object) else {
        return ClassifiedReply::Malformed {
            code: "missing_answers".to_string(),
        };
    };

    let mut normalized = BTreeMap::new();
    let mut any_refusal = false;

    for (key, spec) in questions {
        let Some(raw) = ans_obj.get(key).and_then(Value::as_object) else {
            return ClassifiedReply::Malformed {
                code: "missing_question_answer".to_string(),
            };
        };
        let raw_type = raw.get("type").and_then(Value::as_str);
        if raw_type == Some("refusal") {
            any_refusal = true;
            normalized.insert(
                key.clone(),
                NormalizedAnswer::Refusal {
                    reason: Some("question_refused".to_string()),
                },
            );
            continue;
        }
        let confidence = match raw.get("confidence") {
            None | Some(Value::Null) => None,
            Some(v) => match v.as_f64() {
                Some(f) if f.is_finite() && (0.0..=1.0).contains(&f) => Some(f),
                _ => {
                    return ClassifiedReply::Malformed {
                        code: "invalid_confidence".to_string(),
                    };
                }
            },
        };

        match spec {
            QuestionSpec::Noul { .. } => {
                if let Some(t) = raw_type
                    && t != "noul"
                {
                    return ClassifiedReply::Malformed {
                        code: "answer_type_mismatch".to_string(),
                    };
                }
                let Some(val) = raw.get("noul").and_then(Value::as_f64) else {
                    return ClassifiedReply::Malformed {
                        code: "missing_noul_value".to_string(),
                    };
                };
                if !val.is_finite() || !(0.0..=1.0).contains(&val) {
                    return ClassifiedReply::Malformed {
                        code: "noul_out_of_range".to_string(),
                    };
                }
                normalized.insert(
                    key.clone(),
                    NormalizedAnswer::Noul {
                        noul: val,
                        confidence,
                    },
                );
            }
            QuestionSpec::Score { criteria, .. } => {
                if let Some(t) = raw_type
                    && t != "score"
                {
                    return ClassifiedReply::Malformed {
                        code: "answer_type_mismatch".to_string(),
                    };
                }
                let max_level = criteria.len().saturating_sub(1);
                let Some(val) = raw.get("score").and_then(Value::as_f64) else {
                    return ClassifiedReply::Malformed {
                        code: "missing_score_value".to_string(),
                    };
                };
                if !val.is_finite() || !(0.0..=(max_level as f64)).contains(&val) {
                    return ClassifiedReply::Malformed {
                        code: "score_out_of_range".to_string(),
                    };
                }
                normalized.insert(
                    key.clone(),
                    NormalizedAnswer::Score {
                        score: val,
                        max_level,
                        confidence,
                    },
                );
            }
            QuestionSpec::Choice { criteria, .. } => {
                if let Some(t) = raw_type
                    && t != "choice"
                {
                    return ClassifiedReply::Malformed {
                        code: "answer_type_mismatch".to_string(),
                    };
                }
                let Some(chosen) = raw.get("choice").and_then(Value::as_str) else {
                    return ClassifiedReply::Malformed {
                        code: "missing_choice_value".to_string(),
                    };
                };
                if !criteria.contains_key(chosen) {
                    return ClassifiedReply::Malformed {
                        code: "unknown_choice_option".to_string(),
                    };
                }
                let probabilities = match raw.get("probabilities") {
                    None | Some(Value::Null) => None,
                    Some(Value::Object(pmap)) => {
                        let mut out_p = BTreeMap::new();
                        for (pk, pv) in pmap {
                            if !criteria.contains_key(pk) {
                                return ClassifiedReply::Malformed {
                                    code: "unknown_probability_option".to_string(),
                                };
                            }
                            let Some(pf) = pv.as_f64() else {
                                return ClassifiedReply::Malformed {
                                    code: "invalid_probability_value".to_string(),
                                };
                            };
                            if !pf.is_finite() || !(0.0..=1.0).contains(&pf) {
                                return ClassifiedReply::Malformed {
                                    code: "probability_out_of_range".to_string(),
                                };
                            }
                            out_p.insert(pk.clone(), pf);
                        }
                        Some(out_p)
                    }
                    Some(_) => {
                        return ClassifiedReply::Malformed {
                            code: "invalid_probabilities_shape".to_string(),
                        };
                    }
                };
                normalized.insert(
                    key.clone(),
                    NormalizedAnswer::Choice {
                        choice: chosen.to_string(),
                        confidence,
                        probabilities,
                    },
                );
            }
        }
    }

    if any_refusal {
        return ClassifiedReply::Blocked {
            code: "question_refused".to_string(),
        };
    }

    let usage_obj = doc.get("usage");
    let usage = match provider {
        DecisionProvider::Gemini => UsageSummary {
            input_tokens: usage_obj
                .and_then(|u| u.get("total_input_tokens"))
                .and_then(Value::as_u64),
            output_tokens: usage_obj
                .and_then(|u| u.get("total_output_tokens"))
                .and_then(Value::as_u64),
            total_tokens: usage_obj
                .and_then(|u| u.get("total_tokens"))
                .and_then(Value::as_u64),
            cost_usd: None,
            served_by: None,
        },
        DecisionProvider::Openrouter => {
            let input_tokens = usage_obj
                .and_then(|u| {
                    u.get("input_tokens")
                        .or_else(|| u.get("total_input_tokens"))
                })
                .and_then(Value::as_u64);
            let output_tokens = usage_obj
                .and_then(|u| {
                    u.get("output_tokens")
                        .or_else(|| u.get("total_output_tokens"))
                })
                .and_then(Value::as_u64);
            let total_tokens = usage_obj
                .and_then(|u| u.get("total_tokens"))
                .and_then(Value::as_u64)
                .or_else(|| match (input_tokens, output_tokens) {
                    (Some(i), Some(o)) => Some(i.saturating_add(o)),
                    _ => None,
                });
            let cost_usd = usage_obj
                .and_then(|u| u.get("cost"))
                .and_then(Value::as_f64)
                .filter(|c| c.is_finite() && *c >= 0.0);
            let served_by = doc
                .get("provider")
                .and_then(Value::as_str)
                .filter(|s| !s.trim().is_empty() && s.len() <= 64)
                .map(String::from);
            UsageSummary {
                input_tokens,
                output_tokens,
                total_tokens,
                cost_usd,
                served_by,
            }
        }
    };

    ClassifiedReply::Answered {
        answers: normalized,
        usage,
    }
}

pub fn compute_builtin_rubric(
    answers: &BTreeMap<String, NormalizedAnswer>,
    has_style: bool,
) -> Result<RubricScores, String> {
    let get_noul = |k: &str| -> Result<f64, String> {
        match answers.get(k) {
            Some(NormalizedAnswer::Noul { noul, .. }) if noul.is_finite() => Ok(*noul),
            _ => Err(format!("missing_or_invalid_{k}")),
        }
    };
    let get_score_norm = |k: &str| -> Result<f64, String> {
        match answers.get(k) {
            Some(NormalizedAnswer::Score {
                score, max_level, ..
            }) if score.is_finite() && *max_level > 0 => Ok(score / (*max_level as f64)),
            _ => Err(format!("missing_or_invalid_{k}")),
        }
    };

    let decision_prob = get_noul("clean_master")?;
    let watermark_prob = get_noul("has_watermark_or_promo")?;
    let unfinished_prob = get_noul("is_unfinished_or_layout")?;
    let ai_artifact_prob = get_noul("has_ai_slop_artifacts")?;
    let craft_score = get_score_norm("visual_craft")?;
    let gallery_score = get_score_norm("gallery_appeal")?;
    let style_match_score = if has_style {
        Some(get_score_norm("style_match")?)
    } else {
        None
    };

    let base_composite = 0.40 * craft_score
        + 0.25 * decision_prob
        + 0.15 * (1.0 - unfinished_prob)
        + 0.10 * (1.0 - ai_artifact_prob)
        + 0.10 * (1.0 - watermark_prob);
    let composite_score = match style_match_score {
        Some(s) => 0.75 * base_composite + 0.25 * s,
        None => base_composite,
    };

    let mut min_conf: Option<f64> = None;
    for ans in answers.values() {
        let c = match ans {
            NormalizedAnswer::Noul { confidence, .. }
            | NormalizedAnswer::Score { confidence, .. }
            | NormalizedAnswer::Choice { confidence, .. } => *confidence,
            NormalizedAnswer::Refusal { .. } => None,
        };
        if let Some(cf) = c {
            min_conf = Some(match min_conf {
                Some(prev) => prev.min(cf),
                None => cf,
            });
        }
    }

    Ok(RubricScores {
        decision_prob,
        watermark_prob,
        unfinished_prob,
        ai_artifact_prob,
        craft_score,
        gallery_score,
        composite_score,
        style_match_score,
        min_confidence: min_conf,
    })
}

pub fn evaluate_builtin_gate(
    rubric: &RubricScores,
    thresholds: &GateThresholds,
) -> (bool, Vec<String>) {
    let mut reasons = Vec::new();
    if rubric.decision_prob < thresholds.min_clean_prob {
        reasons.push("low_decision_prob".to_string());
    }
    if rubric.watermark_prob >= thresholds.max_watermark_prob {
        reasons.push("watermark_or_promo_text".to_string());
    }
    if rubric.unfinished_prob >= thresholds.max_unfinished_prob {
        reasons.push("unfinished_or_layout".to_string());
    }
    if rubric.ai_artifact_prob >= thresholds.max_ai_prob {
        reasons.push("suspected_ai_slop".to_string());
    }
    if rubric.composite_score < thresholds.min_composite {
        reasons.push("below_composite_threshold".to_string());
    }
    (reasons.is_empty(), reasons)
}

pub fn is_borderline_quality(rubric: &RubricScores, thresholds: &GateThresholds) -> bool {
    (0.20..=0.65).contains(&rubric.watermark_prob)
        || (rubric.decision_prob - thresholds.min_clean_prob).abs() <= 0.15
        || (rubric.composite_score - thresholds.min_composite).abs() <= 0.08
}

pub fn compute_cache_key(
    provider: DecisionProvider,
    model: &str,
    resolution: ImageResolution,
    max_edge: u32,
    questions: &BTreeMap<String, QuestionSpec>,
    raw_sha256: &str,
) -> String {
    let canonical_q = serde_json::to_string(questions).expect("QuestionSpec serializable");
    let mut hasher = Sha256::new();
    hasher.update(DECISION_CACHE_VERSION.as_bytes());
    hasher.update(b"\n");
    hasher.update(PREPROCESS_VERSION.as_bytes());
    hasher.update(b"\n");
    hasher.update(provider.as_str().as_bytes());
    hasher.update(b"\n");
    hasher.update(model.as_bytes());
    hasher.update(b"\n");
    hasher.update(resolution.as_str().as_bytes());
    hasher.update(b"\n");
    hasher.update(max_edge.to_string().as_bytes());
    hasher.update(b"\n");
    hasher.update(canonical_q.as_bytes());
    hasher.update(b"\n");
    hasher.update(raw_sha256.as_bytes());
    hex::encode(hasher.finalize())
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CacheRecord {
    pub schema: String,
    pub cache_key: String,
    pub raw_sha256: String,
    pub provider: DecisionProvider,
    pub model: String,
    pub resolution: ImageResolution,
    pub max_edge: u32,
    pub preprocess_version: String,
    pub recorded_at: String,
    pub answers: BTreeMap<String, NormalizedAnswer>,
    pub usage: UsageSummary,
}

struct CacheLock {
    _file: File,
}

fn acquire_cache_lock(cache_path: &Path) -> Result<CacheLock, String> {
    if let Some(parent) = cache_path.parent()
        && !parent.as_os_str().is_empty()
    {
        std::fs::create_dir_all(parent).map_err(|e| format!("create cache dir failed: {e}"))?;
    }
    let name = cache_path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("decision_cache.jsonl");
    let lock_path = cache_path.with_file_name(format!(".{name}.lock"));
    reject_symlink_entry(&lock_path, "cache lock file")?;
    let file = OpenOptions::new()
        .create(true)
        .truncate(false)
        .read(true)
        .write(true)
        .open(&lock_path)
        .map_err(|e| format!("open cache lock failed: {e}"))?;
    file.lock()
        .map_err(|e| format!("acquire cache lock failed: {e}"))?;
    Ok(CacheLock { _file: file })
}

/// Reads an append-only JSONL cache. When `repair_torn_tail` is true (only under
/// an exclusive lock in RUN mode), an incomplete trailing non-newline fragment
/// is truncated cleanly before appending; interior corruption always fails.
fn load_cache_records(
    cache_path: &Path,
    repair_torn_tail: bool,
) -> Result<HashMap<String, CacheRecord>, String> {
    if !cache_path.exists() {
        return Ok(HashMap::new());
    }
    reject_symlink_entry(cache_path, "--cache")?;
    let mut file = if repair_torn_tail {
        OpenOptions::new()
            .read(true)
            .write(true)
            .open(cache_path)
            .map_err(|e| format!("open cache for read/repair failed: {e}"))?
    } else {
        File::open(cache_path).map_err(|e| format!("open cache for read failed: {e}"))?
    };

    let mut raw = Vec::new();
    file.read_to_end(&mut raw)
        .map_err(|e| format!("read cache failed: {e}"))?;

    let mut valid_len = raw.len();
    let ends_with_nl = raw.ends_with(b"\n");
    let mut map = HashMap::new();

    let mut offset = 0usize;
    let mut line_no = 0usize;
    while offset < raw.len() {
        line_no += 1;
        let next_nl = raw[offset..].iter().position(|&b| b == b'\n');
        let (line_end, is_last_unterminated) = match next_nl {
            Some(rel) => (offset + rel, false),
            None => (raw.len(), true),
        };
        let slice = &raw[offset..line_end];
        if slice.len() > MAX_CACHE_LINE_BYTES {
            return Err(format!(
                "cache line {line_no} exceeds {MAX_CACHE_LINE_BYTES} byte limit"
            ));
        }
        let trimmed = std::str::from_utf8(slice).map(str::trim);
        if let Ok("") = trimmed {
            offset = if is_last_unterminated {
                raw.len()
            } else {
                line_end + 1
            };
            continue;
        }
        match trimmed
            .ok()
            .and_then(|s| serde_json::from_str::<CacheRecord>(s).ok())
        {
            Some(rec) if rec.schema == DECISION_CACHE_VERSION => {
                map.insert(rec.cache_key.clone(), rec);
                offset = if is_last_unterminated {
                    raw.len()
                } else {
                    line_end + 1
                };
            }
            _ => {
                if is_last_unterminated && !ends_with_nl {
                    valid_len = offset;
                    break;
                }
                return Err(format!(
                    "corrupted interior line {line_no} in decision cache"
                ));
            }
        }
    }

    if repair_torn_tail && valid_len < raw.len() {
        file.set_len(valid_len as u64)
            .map_err(|e| format!("truncate torn cache tail failed: {e}"))?;
        file.seek(SeekFrom::End(0))
            .map_err(|e| format!("seek cache failed: {e}"))?;
        file.sync_data()
            .map_err(|e| format!("sync repaired cache failed: {e}"))?;
    }

    Ok(map)
}

fn append_cache_record(cache_path: &Path, rec: &CacheRecord) -> Result<(), String> {
    let mut line = serde_json::to_string(rec).map_err(|e| format!("serialize cache row: {e}"))?;
    line.push('\n');
    let mut file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(cache_path)
        .map_err(|e| format!("open cache for append failed: {e}"))?;
    file.write_all(line.as_bytes())
        .map_err(|e| format!("write cache row failed: {e}"))?;
    file.flush()
        .map_err(|e| format!("flush cache row failed: {e}"))?;
    Ok(())
}

fn write_report_atomic_exclusive(dest: &Path, payload: &Value) -> Result<(), String> {
    reject_symlink_destination(dest, "--out")?;
    if let Some(parent) = dest.parent()
        && !parent.as_os_str().is_empty()
    {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("create output parent dir failed: {e}"))?;
    }
    let bytes = format!(
        "{}\n",
        serde_json::to_string_pretty(payload)
            .map_err(|e| format!("serialize triage report: {e}"))?
    );
    let seq = TMP_REPORT_SEQ.fetch_add(1, Ordering::Relaxed);
    let base = dest
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("triage_report.json");
    let tmp = dest.with_file_name(format!(".{base}.{}.{seq}.tmp", std::process::id()));
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp)
        .map_err(|e| format!("create temp report failed: {e}"))?;
    if let Err(e) = f.write_all(bytes.as_bytes()).and_then(|_| f.sync_all()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("write temp report failed: {e}"));
    }
    drop(f);
    if let Err(e) = std::fs::rename(&tmp, dest) {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("rename report failed: {e}"));
    }
    Ok(())
}

#[derive(Debug, Clone)]
struct CandidateSource {
    raw_sha256: String,
    rel_path: String,
    abs_path: PathBuf,
    expected_bytes: u64,
    eligibility: Eligibility,
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Eligibility {
    EligibleVerified,
    EligibleUnverifiedUserAsserted,
    Skipped {
        status: &'static str,
        reason: String,
    },
}

fn evaluate_tagger_sfw_strict(
    entry: Option<&Value>,
    expected_sha: &str,
) -> Result<bool, &'static str> {
    let Some(obj) = entry else {
        return Err("tagger_missing_entry");
    };
    if obj.get("ok").and_then(Value::as_bool) != Some(true) {
        return Err("tagger_not_ok");
    }
    if let Some(tag_sha) = obj
        .get("raw_sha256")
        .or_else(|| obj.get("sha256"))
        .and_then(Value::as_str)
        && !tag_sha.eq_ignore_ascii_case(expected_sha)
    {
        return Err("tagger_sha_mismatch");
    }
    let exp = obj
        .pointer("/rating/explicit")
        .and_then(Value::as_f64)
        .ok_or("tagger_missing_explicit")?;
    let quest = obj
        .pointer("/rating/questionable")
        .and_then(Value::as_f64)
        .ok_or("tagger_missing_questionable")?;
    if !exp.is_finite()
        || !quest.is_finite()
        || !(0.0..=1.0).contains(&exp)
        || !(0.0..=1.0).contains(&quest)
    {
        return Err("tagger_invalid_probability");
    }
    if exp >= SFW_EXPLICIT_MAX || quest >= SFW_QUESTIONABLE_MAX {
        return Ok(false);
    }
    Ok(true)
}

struct TaggerLookup {
    by_sha: HashMap<String, Value>,
    by_canon_path: HashMap<String, Value>,
}

impl TaggerLookup {
    fn load(path: &Path) -> Result<Self, String> {
        let raw = std::fs::read_to_string(path)
            .map_err(|e| format!("failed reading --tagger-json: {e}"))?;
        let doc: Value =
            serde_json::from_str(&raw).map_err(|e| format!("invalid --tagger-json: {e}"))?;
        let results = doc
            .get("results")
            .and_then(Value::as_object)
            .ok_or_else(|| "--tagger-json missing 'results' object".to_string())?;
        let mut by_sha = HashMap::new();
        let mut by_canon_path = HashMap::new();
        for (k, v) in results {
            if is_valid_sha256_hex(k) {
                by_sha.insert(k.to_ascii_lowercase(), v.clone());
            } else {
                by_canon_path.insert(k.clone(), v.clone());
                if let Ok(canon) = Path::new(k).canonicalize() {
                    by_canon_path.insert(canon.display().to_string(), v.clone());
                }
            }
            if let Some(sha) = v
                .get("raw_sha256")
                .or_else(|| v.get("sha256"))
                .and_then(Value::as_str)
                && is_valid_sha256_hex(sha)
            {
                by_sha.insert(sha.to_ascii_lowercase(), v.clone());
            }
        }
        Ok(Self {
            by_sha,
            by_canon_path,
        })
    }

    fn lookup(&self, raw_sha256: &str, canon_path: &Path) -> Option<&Value> {
        self.by_sha
            .get(&raw_sha256.to_ascii_lowercase())
            .or_else(|| self.by_canon_path.get(&canon_path.display().to_string()))
    }
}

fn collect_dir_images_strict(
    root_lexical: &Path,
    out: &mut Vec<(PathBuf, PathBuf, String)>,
    seen: &mut HashSet<PathBuf>,
) -> Result<(), String> {
    reject_restricted_lexical_path(root_lexical, "--in-dir")?;
    let canon_root = root_lexical
        .canonicalize()
        .map_err(|e| format!("canonicalize --in-dir failed: {e}"))?;
    assert_sfw_candidate_path(root_lexical, &canon_root, "--in-dir")?;
    walk_dir_strict(&canon_root, &canon_root, out, seen)
}

fn walk_dir_strict(
    canon_root: &Path,
    dir: &Path,
    out: &mut Vec<(PathBuf, PathBuf, String)>,
    seen: &mut HashSet<PathBuf>,
) -> Result<(), String> {
    let entries = std::fs::read_dir(dir)
        .map_err(|e| format!("read directory failed during SFW preflight: {e}"))?;
    let mut sorted = Vec::new();
    for entry in entries {
        let entry = entry.map_err(|e| format!("read dir entry failed: {e}"))?;
        let ft = entry
            .file_type()
            .map_err(|e| format!("stat entry failed: {e}"))?;
        sorted.push((entry.path(), ft));
    }
    sorted.sort_by(|a, b| a.0.cmp(&b.0));

    for (p, kind) in sorted {
        let Some(name) = p.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        if name.starts_with('.') {
            continue;
        }
        if is_restricted_component(name) {
            return Err(format!(
                "SFW cloud boundary violation: input tree contains restricted segment '{name}'"
            ));
        }
        if kind.is_dir() {
            walk_dir_strict(canon_root, &p, out, seen)?;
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
        let canon = p
            .canonicalize()
            .map_err(|e| format!("canonicalize image entry failed: {e}"))?;
        if kind.is_symlink() && !canon.starts_with(canon_root) {
            continue;
        }
        if !canon.is_file() {
            continue;
        }
        assert_sfw_candidate_path(&p, &canon, "candidate image")?;
        if seen.insert(canon.clone()) {
            let rel = canon
                .strip_prefix(canon_root)
                .unwrap_or(Path::new(name))
                .to_string_lossy()
                .replace('\\', "/");
            out.push((p, canon, rel));
        }
    }
    Ok(())
}

fn load_sidecar_vetos(root: &Path) -> HashSet<String> {
    let mut vetos = HashSet::new();
    let mf = root.join("manifest.jsonl");
    let Ok(text) = std::fs::read_to_string(mf) else {
        return vetos;
    };
    for line in text.lines() {
        let Ok(row) = serde_json::from_str::<Value>(line) else {
            continue;
        };
        let rating = row
            .get("rating")
            .or_else(|| row.get("post_rating"))
            .and_then(Value::as_str)
            .map(normalize_rating_code);
        let forbidden = matches!(rating, Some("explicit" | "questionable"));
        if !forbidden {
            continue;
        }
        if let Some(f) = row.get("file").and_then(Value::as_str) {
            let clean = f.trim_start_matches("./").replace('\\', "/");
            vetos.insert(clean.clone());
            if let Some(base) = Path::new(&clean).file_name().and_then(|s| s.to_str()) {
                vetos.insert(base.to_string());
            }
        }
        if let Some(sha) = row.get("sha256").and_then(Value::as_str)
            && is_valid_sha256_hex(sha)
        {
            vetos.insert(sha.to_ascii_lowercase());
        }
    }
    vetos
}

fn hash_file_bounded(path: &Path) -> Result<(String, u64), String> {
    reject_symlink_entry(path, "candidate image")?;
    let meta = std::fs::metadata(path).map_err(|e| format!("stat candidate failed: {e}"))?;
    if meta.len() > MAX_INPUT_IMAGE_BYTES {
        return Err("image file exceeds 256 MiB limit".to_string());
    }
    let mut f = File::open(path).map_err(|e| format!("open candidate failed: {e}"))?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 64 * 1024];
    let mut total = 0u64;
    loop {
        let n = f
            .read(&mut buf)
            .map_err(|e| format!("read candidate failed: {e}"))?;
        if n == 0 {
            break;
        }
        total = total.saturating_add(n as u64);
        if total > MAX_INPUT_IMAGE_BYTES {
            return Err("image file exceeds 256 MiB limit".to_string());
        }
        hasher.update(&buf[..n]);
    }
    Ok((hex::encode(hasher.finalize()), total))
}

fn discover_candidates(
    cfg: &TriageConfig,
    tagger: Option<&TaggerLookup>,
) -> Result<(Vec<CandidateSource>, String), String> {
    let mut candidates = Vec::new();
    let mut any_unverified_allowed = false;

    match &cfg.input {
        TriageInput::Manifest(mpath) => {
            let pool_root = mpath
                .parent()
                .filter(|p| !p.as_os_str().is_empty())
                .unwrap_or_else(|| Path::new("."));
            reject_symlink_entry(pool_root, "pool root")?;
            let canon_root = pool_root
                .canonicalize()
                .map_err(|e| format!("canonicalize pool root failed: {e}"))?;
            assert_sfw_candidate_path(pool_root, &canon_root, "pool root")?;

            let mbytes =
                std::fs::read(mpath).map_err(|e| format!("failed reading manifest: {e}"))?;
            let manifest = parse_manifest_bytes(&mbytes, mpath)?;

            let mut obs_by_sha: HashMap<&str, Vec<&str>> = HashMap::new();
            for obs in manifest.observations.values() {
                if let Some(ref sha) = obs.raw_sha256 {
                    obs_by_sha
                        .entry(sha.as_str())
                        .or_default()
                        .push(obs.post_rating.as_str());
                }
            }

            for (blob_key, blob) in &manifest.blobs {
                if !is_valid_sha256_hex(blob_key) || blob.raw_sha256 != *blob_key {
                    return Err(
                        "inconsistent manifest: blob key disagrees with raw_sha256".to_string()
                    );
                }
                let abs = join_rel_under(&canon_root, Path::new(&blob.raw_relpath))?;
                reject_symlink_entry(&abs, "manifest blob")?;
                let canon_blob = abs
                    .canonicalize()
                    .map_err(|e| format!("canonicalize manifest blob failed: {e}"))?;
                assert_sfw_candidate_path(
                    Path::new(&blob.raw_relpath),
                    &canon_blob,
                    "manifest blob",
                )?;
                let (disk_sha, disk_bytes) = hash_file_bounded(&canon_blob)?;
                if !disk_sha.eq_ignore_ascii_case(&blob.raw_sha256) {
                    return Err("manifest blob raw_sha256 mismatch on disk".to_string());
                }

                let mut veto_reason: Option<String> = None;
                let mut has_manifest_sfw = false;
                let obs_ratings = obs_by_sha
                    .get(blob.raw_sha256.as_str())
                    .map(Vec::as_slice)
                    .unwrap_or(&[]);
                for &raw_r in obs_ratings {
                    let norm = normalize_rating_code(raw_r);
                    if norm == "unknown" && !is_canonical_unknown_rating(raw_r) {
                        veto_reason = Some("sfw_boundary:manifest_malformed_rating".to_string());
                        break;
                    }
                    if matches!(norm, "explicit" | "questionable") {
                        veto_reason = Some(format!("sfw_boundary:manifest_rating_{norm}"));
                        break;
                    }
                    if matches!(norm, "general" | "sensitive") {
                        has_manifest_sfw = true;
                    }
                }

                let mut has_tagger_sfw = false;
                if veto_reason.is_none()
                    && let Some(t) = tagger
                {
                    match evaluate_tagger_sfw_strict(t.lookup(&disk_sha, &canon_blob), &disk_sha) {
                        Ok(true) => has_tagger_sfw = true,
                        Ok(false) => {
                            veto_reason = Some("sfw_boundary:tagger_not_sfw".to_string());
                        }
                        Err(code) => {
                            veto_reason = Some(format!("sfw_boundary:{code}"));
                        }
                    }
                }

                let eligibility = if let Some(reason) = veto_reason {
                    Eligibility::Skipped {
                        status: "skipped_rating",
                        reason,
                    }
                } else if has_manifest_sfw || has_tagger_sfw {
                    Eligibility::EligibleVerified
                } else if cfg.allow_unverified_sfw {
                    any_unverified_allowed = true;
                    Eligibility::EligibleUnverifiedUserAsserted
                } else {
                    Eligibility::Skipped {
                        status: "skipped_unverified",
                        reason: "sfw_boundary:missing_sfw_evidence".to_string(),
                    }
                };

                candidates.push(CandidateSource {
                    raw_sha256: disk_sha,
                    rel_path: blob.raw_relpath.replace('\\', "/"),
                    abs_path: canon_blob,
                    expected_bytes: disk_bytes,
                    eligibility,
                });
            }
        }
        TriageInput::Dirs(dirs) => {
            let mut seen = HashSet::new();
            let multi_root = dirs.len() > 1;
            for (root_idx, dir) in dirs.iter().enumerate() {
                let mut found = Vec::new();
                collect_dir_images_strict(dir, &mut found, &mut seen)?;
                let vetos = load_sidecar_vetos(dir);
                for (_lex, canon, rel) in found {
                    let (disk_sha, disk_bytes) = hash_file_bounded(&canon)?;
                    let rel_label = if multi_root {
                        format!("root{root_idx}/{rel}")
                    } else {
                        rel.clone()
                    };

                    let mut veto_reason: Option<String> = None;
                    let base = Path::new(&rel)
                        .file_name()
                        .and_then(|s| s.to_str())
                        .unwrap_or("");
                    if vetos.contains(&rel)
                        || vetos.contains(base)
                        || vetos.contains(&disk_sha.to_ascii_lowercase())
                    {
                        veto_reason = Some("sfw_boundary:sidecar_forbidden_rating".to_string());
                    }

                    let mut has_tagger_sfw = false;
                    if veto_reason.is_none()
                        && let Some(t) = tagger
                    {
                        match evaluate_tagger_sfw_strict(t.lookup(&disk_sha, &canon), &disk_sha) {
                            Ok(true) => has_tagger_sfw = true,
                            Ok(false) => {
                                veto_reason = Some("sfw_boundary:tagger_not_sfw".to_string());
                            }
                            Err(code) => {
                                veto_reason = Some(format!("sfw_boundary:{code}"));
                            }
                        }
                    }

                    let eligibility = if let Some(reason) = veto_reason {
                        Eligibility::Skipped {
                            status: "skipped_rating",
                            reason,
                        }
                    } else if has_tagger_sfw {
                        Eligibility::EligibleVerified
                    } else if cfg.allow_unverified_sfw {
                        any_unverified_allowed = true;
                        Eligibility::EligibleUnverifiedUserAsserted
                    } else {
                        Eligibility::Skipped {
                            status: "skipped_unverified",
                            reason: "sfw_boundary:missing_sfw_evidence".to_string(),
                        }
                    };

                    candidates.push(CandidateSource {
                        raw_sha256: disk_sha,
                        rel_path: rel_label,
                        abs_path: canon,
                        expected_bytes: disk_bytes,
                        eligibility,
                    });
                }
            }
        }
    }

    // Deterministic order before applying --max-calls.
    candidates.sort_by(|a, b| {
        a.raw_sha256
            .cmp(&b.raw_sha256)
            .then_with(|| a.rel_path.cmp(&b.rel_path))
    });

    let sfw_precheck = if any_unverified_allowed {
        "unverified_user_asserted".to_string()
    } else if tagger.is_some() {
        "verified_tagger".to_string()
    } else {
        "verified_manifest".to_string()
    };

    Ok((candidates, sfw_precheck))
}

fn prepare_encoded_image_sync(
    path: &Path,
    expected_sha256: &str,
    max_edge: u32,
) -> Result<String, String> {
    // Single-read decode + SHA verification prevents read-vs-upload TOCTOU.
    let (decoded, actual_sha) = decode_image_file_with_sha(path, true)?;
    if !actual_sha.eq_ignore_ascii_case(expected_sha256) {
        return Err("file content changed since SFW preflight".to_string());
    }
    let (img, _permit) = decoded.into_parts();
    let (w, h) = img.dimensions();
    let rgb = flatten_to_white_rgb(img);
    let long_edge = w.max(h);
    let final_rgb = if long_edge > max_edge {
        let scale = f64::from(max_edge) / f64::from(long_edge);
        let nw = ((f64::from(w) * scale).round() as u32).max(1);
        let nh = ((f64::from(h) * scale).round() as u32).max(1);
        let resized = image::imageops::resize(&rgb, nw, nh, FilterType::Lanczos3);
        drop(rgb);
        resized
    } else {
        rgb
    };
    let (fw, fh) = final_rgb.dimensions();
    if fw > u32::from(u16::MAX) || fh > u32::from(u16::MAX) {
        return Err("resized dimensions exceed JPEG u16 limit".to_string());
    }
    let mut encoded = Vec::with_capacity((fw as usize) * (fh as usize) / 2);
    let mut enc = Encoder::new(&mut encoded, 85);
    enc.set_sampling_factor(SamplingFactor::R_4_4_4);
    enc.encode(final_rgb.as_raw(), fw as u16, fh as u16, ColorType::Rgb)
        .map_err(|e| format!("JPEG encode failed: {e}"))?;
    Ok(B64.encode(&encoded))
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProviderOutcome {
    pub provider: DecisionProvider,
    pub model: String,
    pub status: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub gate_passed: Option<bool>,
    pub reasons: Vec<String>,
    pub cached: bool,
    pub latency_ms: u64,
    pub usage: UsageSummary,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub answers: Option<BTreeMap<String, NormalizedAnswer>>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub rubric: Option<RubricScores>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SecondaryOutcome {
    pub trigger_reason: String,
    #[serde(flatten)]
    pub outcome: ProviderOutcome,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TriageEntry {
    pub raw_sha256: String,
    pub rel_path: String,
    pub effective_status: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub effective_gate_passed: Option<bool>,
    pub effective_reasons: Vec<String>,
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub primary_blocked: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub primary: Option<ProviderOutcome>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub secondary: Option<SecondaryOutcome>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TriageSummary {
    pub total_scanned: usize,
    pub eligible: usize,
    pub skipped_rating: usize,
    pub skipped_unverified: usize,
    pub primary_cache_hits: usize,
    pub remote_attempts: usize,
    pub passed: usize,
    pub rejected: usize,
    pub blocked: usize,
    pub errors: usize,
    pub budget_skipped: usize,
    pub run_cost_usd: f64,
    pub cached_cost_usd: f64,
    pub unknown_cost_calls: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TriageReport {
    pub schema: String,
    pub generated_at: String,
    pub mode: String,
    pub rubric_mode: String,
    pub rubric_version: String,
    pub sfw_precheck: String,
    pub provider: DecisionProvider,
    pub model: String,
    pub resolution: ImageResolution,
    pub max_edge: u32,
    pub preprocess_version: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub thresholds: Option<GateThresholds>,
    pub summary: TriageSummary,
    pub entries: Vec<TriageEntry>,
}

struct InFlightSlot {
    done: Notify,
    result: Mutex<Option<Result<CacheRecord, String>>>,
}

struct SharedRunState {
    transport: Arc<dyn DecisionTransport>,
    keys: HashMap<DecisionProvider, String>,
    cache_path: Option<PathBuf>,
    cache_map: Mutex<HashMap<String, CacheRecord>>,
    cache_write_mu: Mutex<()>,
    inflight: Mutex<HashMap<String, Arc<InFlightSlot>>>,
    net_sem: Semaphore,
    prep_sem: Semaphore,
    prep_mem_sem: Semaphore,
    calls_used: AtomicUsize,
    max_calls: usize,
    run_cost_micro_usd: AtomicU64,
    max_cost_micro_usd: Option<u64>,
    unknown_cost_calls: AtomicUsize,
    abort_reason: Mutex<Option<&'static str>>,
    aborted: AtomicBool,
}

impl SharedRunState {
    fn reserve_attempt_slot(&self) -> Result<(), &'static str> {
        if self.aborted.load(Ordering::Acquire) {
            return Err(self
                .abort_reason
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .unwrap_or("aborted"));
        }
        if let Some(cap) = self.max_cost_micro_usd
            && self.run_cost_micro_usd.load(Ordering::Acquire) >= cap
        {
            return Err("cost_cap_reached");
        }
        let mut prev = self.calls_used.load(Ordering::Acquire);
        loop {
            if prev >= self.max_calls {
                return Err("max_calls_reached");
            }
            match self.calls_used.compare_exchange_weak(
                prev,
                prev + 1,
                Ordering::AcqRel,
                Ordering::Acquire,
            ) {
                Ok(_) => return Ok(()),
                Err(actual) => prev = actual,
            }
        }
    }

    fn record_cost(&self, provider: DecisionProvider, usage: &UsageSummary) {
        if !provider.reports_cost_usd() {
            return;
        }
        match usage.cost_usd {
            Some(c) if c.is_finite() && c >= 0.0 => {
                let micro = (c * 1_000_000.0).round() as u64;
                self.run_cost_micro_usd.fetch_add(micro, Ordering::AcqRel);
            }
            _ => {
                self.unknown_cost_calls.fetch_add(1, Ordering::AcqRel);
            }
        }
    }

    fn trigger_abort(&self, reason: &'static str) {
        let mut guard = self.abort_reason.lock().unwrap_or_else(|e| e.into_inner());
        if guard.is_none() {
            *guard = Some(reason);
        }
        self.aborted.store(true, Ordering::Release);
    }
}

fn now_epoch_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

struct InferSpec<'a> {
    provider: DecisionProvider,
    model: &'a str,
    resolution: ImageResolution,
    max_edge: u32,
    timeout: Duration,
    questions: &'a BTreeMap<String, QuestionSpec>,
    builtin: bool,
    has_style: bool,
    thresholds: &'a GateThresholds,
}

async fn infer_single_provider(
    state: &Arc<SharedRunState>,
    cand: &CandidateSource,
    spec: &InferSpec<'_>,
) -> ProviderOutcome {
    let provider = spec.provider;
    let model = spec.model;
    let resolution = spec.resolution;
    let max_edge = spec.max_edge;
    let timeout = spec.timeout;
    let questions = spec.questions;
    let builtin = spec.builtin;
    let has_style = spec.has_style;
    let thresholds = spec.thresholds;
    let cache_key = compute_cache_key(
        provider,
        model,
        resolution,
        max_edge,
        questions,
        &cand.raw_sha256,
    );

    if let Some(rec) = state
        .cache_map
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .get(&cache_key)
        .cloned()
    {
        return outcome_from_answers(
            provider,
            model,
            rec.answers,
            rec.usage,
            true,
            0,
            builtin,
            has_style,
            thresholds,
        );
    }

    // Coalesce concurrent misses for the same cache_key within this run.
    let (slot, is_owner) = {
        let mut inflight = state.inflight.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(existing) = inflight.get(&cache_key) {
            (Arc::clone(existing), false)
        } else {
            let created = Arc::new(InFlightSlot {
                done: Notify::new(),
                result: Mutex::new(None),
            });
            inflight.insert(cache_key.clone(), Arc::clone(&created));
            (created, true)
        }
    };

    if !is_owner {
        loop {
            let notified = slot.done.notified();
            if let Some(res) = slot
                .result
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .clone()
            {
                return match res {
                    Ok(rec) => outcome_from_answers(
                        provider,
                        model,
                        rec.answers,
                        rec.usage,
                        true,
                        0,
                        builtin,
                        has_style,
                        thresholds,
                    ),
                    Err(status) => failed_outcome(provider, model, &status, builtin, 0),
                };
            }
            notified.await;
        }
    }

    let finish_slot = |res: Result<CacheRecord, String>| {
        *slot.result.lock().unwrap_or_else(|e| e.into_inner()) = Some(res);
        state
            .inflight
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .remove(&cache_key);
        slot.done.notify_waiters();
    };

    let Some(api_key) = state.keys.get(&provider).cloned() else {
        finish_slot(Err("auth_error".to_string()));
        state.trigger_abort("auth_error");
        return failed_outcome(provider, model, "auth_error", builtin, 0);
    };

    // Bounded image prep: acquire input-byte permit & blocking worker permit, release BEFORE HTTP await.
    let mem_mib =
        ((cand.expected_bytes / (1024 * 1024)) as u32).clamp(1, PREP_MEMORY_BUDGET_MIB as u32);
    let image_b64 = {
        let Ok(_mem_permit) = state.prep_mem_sem.acquire_many(mem_mib).await else {
            finish_slot(Err("prep_error".to_string()));
            return failed_outcome(provider, model, "error", builtin, 0);
        };
        let Ok(_prep_permit) = state.prep_sem.acquire().await else {
            finish_slot(Err("prep_error".to_string()));
            return failed_outcome(provider, model, "error", builtin, 0);
        };
        let p = cand.abs_path.clone();
        let sha = cand.raw_sha256.clone();
        match tokio::task::spawn_blocking(move || prepare_encoded_image_sync(&p, &sha, max_edge))
            .await
        {
            Ok(Ok(b64)) => b64,
            _ => {
                finish_slot(Err("image_prep_failed".to_string()));
                return failed_outcome(provider, model, "image_prep_failed", builtin, 0);
            }
        }
    };

    let body = match serialize_provider_request(provider, model, &image_b64, resolution, questions)
    {
        Ok(v) => v,
        Err(_) => {
            finish_slot(Err("invalid_request".to_string()));
            return failed_outcome(provider, model, "error", builtin, 0);
        }
    };

    let (auth_name, auth_val) = match provider {
        DecisionProvider::Gemini => ("x-goog-api-key", api_key),
        DecisionProvider::Openrouter => ("authorization", format!("Bearer {api_key}")),
    };

    let start = Instant::now();
    for attempt in 0..=MAX_RETRIES {
        if let Err(stop_code) = state.reserve_attempt_slot() {
            let status = match stop_code {
                "max_calls_reached" | "cost_cap_reached" => "budget_skipped",
                "quota_exhausted" => "quota_exhausted",
                "auth_error" => "auth_error",
                _ => "budget_skipped",
            };
            finish_slot(Err(status.to_string()));
            return failed_outcome(
                provider,
                model,
                status,
                builtin,
                start.elapsed().as_millis() as u64,
            );
        }

        let req = TransportRequest {
            provider,
            endpoint: provider.endpoint().to_string(),
            auth_header_name: auth_name,
            auth_header_value: auth_val.clone(),
            body: body.clone(),
            timeout,
        };

        let reply = {
            let Ok(_net_permit) = state.net_sem.acquire().await else {
                finish_slot(Err("error".to_string()));
                return failed_outcome(provider, model, "error", builtin, 0);
            };
            state.transport.send(req).await
        };

        match reply {
            Ok(resp) => {
                let classified =
                    classify_and_normalize_response(provider, questions, &resp, now_epoch_ms());
                match classified {
                    ClassifiedReply::Answered { answers, usage } => {
                        state.record_cost(provider, &usage);
                        let rec = CacheRecord {
                            schema: DECISION_CACHE_VERSION.to_string(),
                            cache_key: cache_key.clone(),
                            raw_sha256: cand.raw_sha256.clone(),
                            provider,
                            model: model.to_string(),
                            resolution,
                            max_edge,
                            preprocess_version: PREPROCESS_VERSION.to_string(),
                            recorded_at: now_utc_rfc3339(),
                            answers: answers.clone(),
                            usage: usage.clone(),
                        };
                        state
                            .cache_map
                            .lock()
                            .unwrap_or_else(|e| e.into_inner())
                            .insert(cache_key.clone(), rec.clone());
                        if let Some(ref cpath) = state.cache_path {
                            let _wg = state
                                .cache_write_mu
                                .lock()
                                .unwrap_or_else(|e| e.into_inner());
                            let _ = append_cache_record(cpath, &rec);
                        }
                        finish_slot(Ok(rec));
                        return outcome_from_answers(
                            provider,
                            model,
                            answers,
                            usage,
                            false,
                            start.elapsed().as_millis() as u64,
                            builtin,
                            has_style,
                            thresholds,
                        );
                    }
                    ClassifiedReply::Blocked { .. } => {
                        finish_slot(Err("blocked".to_string()));
                        return failed_outcome(
                            provider,
                            model,
                            "blocked",
                            builtin,
                            start.elapsed().as_millis() as u64,
                        );
                    }
                    ClassifiedReply::AuthError => {
                        state.trigger_abort("auth_error");
                        finish_slot(Err("auth_error".to_string()));
                        return failed_outcome(
                            provider,
                            model,
                            "auth_error",
                            builtin,
                            start.elapsed().as_millis() as u64,
                        );
                    }
                    ClassifiedReply::QuotaExhausted => {
                        state.trigger_abort("quota_exhausted");
                        finish_slot(Err("quota_exhausted".to_string()));
                        return failed_outcome(
                            provider,
                            model,
                            "quota_exhausted",
                            builtin,
                            start.elapsed().as_millis() as u64,
                        );
                    }
                    ClassifiedReply::Retryable { code, wait_hint_ms } => {
                        if attempt == MAX_RETRIES {
                            finish_slot(Err(code.clone()));
                            return failed_outcome(
                                provider,
                                model,
                                &code,
                                builtin,
                                start.elapsed().as_millis() as u64,
                            );
                        }
                        let backoff_ms = (1000u64 << attempt).min(30_000);
                        let wait_ms = wait_hint_ms.unwrap_or(backoff_ms).max(backoff_ms);
                        if wait_ms > timeout.as_millis() as u64 {
                            finish_slot(Err("rate_limited".to_string()));
                            return failed_outcome(
                                provider,
                                model,
                                "rate_limited",
                                builtin,
                                start.elapsed().as_millis() as u64,
                            );
                        }
                        tokio::time::sleep(Duration::from_millis(wait_ms.min(5000))).await;
                    }
                    ClassifiedReply::Malformed { .. } => {
                        finish_slot(Err("malformed".to_string()));
                        return failed_outcome(
                            provider,
                            model,
                            "malformed",
                            builtin,
                            start.elapsed().as_millis() as u64,
                        );
                    }
                }
            }
            Err(err) => {
                if provider.reports_cost_usd() {
                    state.unknown_cost_calls.fetch_add(1, Ordering::AcqRel);
                }
                match err {
                    TransportError::RedirectBlocked => {
                        finish_slot(Err("redirect_blocked".to_string()));
                        return failed_outcome(
                            provider,
                            model,
                            "redirect_blocked",
                            builtin,
                            start.elapsed().as_millis() as u64,
                        );
                    }
                    TransportError::BodyTooLarge => {
                        finish_slot(Err("response_too_large".to_string()));
                        return failed_outcome(
                            provider,
                            model,
                            "malformed",
                            builtin,
                            start.elapsed().as_millis() as u64,
                        );
                    }
                    TransportError::Timeout | TransportError::Network(_) => {
                        let code = if matches!(err, TransportError::Timeout) {
                            "timeout"
                        } else {
                            "network_error"
                        };
                        if attempt == MAX_RETRIES {
                            finish_slot(Err(code.to_string()));
                            return failed_outcome(
                                provider,
                                model,
                                code,
                                builtin,
                                start.elapsed().as_millis() as u64,
                            );
                        }
                        let backoff_ms = (1000u64 << attempt).min(5000);
                        tokio::time::sleep(Duration::from_millis(backoff_ms)).await;
                    }
                }
            }
        }
    }

    finish_slot(Err("error".to_string()));
    failed_outcome(
        provider,
        model,
        "error",
        builtin,
        start.elapsed().as_millis() as u64,
    )
}

#[allow(clippy::too_many_arguments)]
fn outcome_from_answers(
    provider: DecisionProvider,
    model: &str,
    answers: BTreeMap<String, NormalizedAnswer>,
    usage: UsageSummary,
    cached: bool,
    latency_ms: u64,
    builtin: bool,
    has_style: bool,
    thresholds: &GateThresholds,
) -> ProviderOutcome {
    if !builtin {
        return ProviderOutcome {
            provider,
            model: model.to_string(),
            status: "ok".to_string(),
            gate_passed: None,
            reasons: Vec::new(),
            cached,
            latency_ms,
            usage,
            answers: Some(answers),
            rubric: None,
        };
    }
    match compute_builtin_rubric(&answers, has_style) {
        Ok(rubric) => {
            let (passed, reasons) = evaluate_builtin_gate(&rubric, thresholds);
            ProviderOutcome {
                provider,
                model: model.to_string(),
                status: "ok".to_string(),
                gate_passed: Some(passed),
                reasons,
                cached,
                latency_ms,
                usage,
                answers: Some(answers),
                rubric: Some(rubric),
            }
        }
        Err(_) => ProviderOutcome {
            provider,
            model: model.to_string(),
            status: "malformed".to_string(),
            gate_passed: Some(false),
            reasons: vec!["malformed_rubric_answers".to_string()],
            cached,
            latency_ms,
            usage,
            answers: Some(answers),
            rubric: None,
        },
    }
}

fn failed_outcome(
    provider: DecisionProvider,
    model: &str,
    status: &str,
    builtin: bool,
    latency_ms: u64,
) -> ProviderOutcome {
    let reason = match status {
        "blocked" => "safety_blocked",
        "budget_skipped" => "budget_skipped",
        "quota_exhausted" => "quota_exhausted",
        "auth_error" => "auth_error",
        "malformed" => "malformed_response",
        "redirect_blocked" => "redirect_blocked",
        "rate_limited" => "rate_limited",
        "timeout" => "timeout",
        "image_prep_failed" => "image_prep_failed",
        _ => "provider_error",
    };
    ProviderOutcome {
        provider,
        model: model.to_string(),
        status: status.to_string(),
        gate_passed: if builtin { Some(false) } else { None },
        reasons: vec![reason.to_string()],
        cached: false,
        latency_ms,
        usage: UsageSummary::default(),
        answers: None,
        rubric: None,
    }
}

pub async fn execute_triage(cfg: &TriageConfig) -> Result<Value, String> {
    let transport = Arc::new(HttpDecisionTransport::new()?);
    let mut keys = HashMap::new();
    if cfg.run {
        let primary_key = resolve_provider_key(cfg.provider).ok_or_else(|| {
            format!(
                "missing {} for provider '{}'",
                cfg.provider.env_key_name(),
                cfg.provider.as_str()
            )
        })?;
        keys.insert(cfg.provider, primary_key);
        if let Some(sp) = cfg.second_opinion_provider {
            let sec_key = resolve_provider_key(sp).ok_or_else(|| {
                format!(
                    "missing {} for second-opinion provider '{}'",
                    sp.env_key_name(),
                    sp.as_str()
                )
            })?;
            keys.insert(sp, sec_key);
        }
    }
    execute_triage_with_transport(cfg, transport, keys).await
}

pub async fn execute_triage_with_transport(
    cfg: &TriageConfig,
    transport: Arc<dyn DecisionTransport>,
    keys: HashMap<DecisionProvider, String>,
) -> Result<Value, String> {
    cfg.validate()?;

    let (questions, builtin, rubric_version) = match &cfg.questions_json {
        Some(qp) => (load_custom_questions(qp)?, false, "custom/v1".to_string()),
        None => (
            build_builtin_questions(cfg.domain, cfg.target_style.as_deref()),
            true,
            BUILTIN_RUBRIC_VERSION.to_string(),
        ),
    };
    validate_questions(&questions)?;
    let has_style = builtin
        && cfg
            .target_style
            .as_deref()
            .is_some_and(|s| !s.trim().is_empty());

    let tagger = match &cfg.tagger_json {
        Some(tp) => Some(TaggerLookup::load(tp)?),
        None => None,
    };

    let (candidates, sfw_precheck) = discover_candidates(cfg, tagger.as_ref())?;

    if !cfg.run {
        let cache_map = match &cfg.cache_path {
            Some(cp) => load_cache_records(cp, false)?,
            None => HashMap::new(),
        };
        let mut eligible = 0usize;
        let mut skipped_rating = 0usize;
        let mut skipped_unverified = 0usize;
        let mut primary_hits = 0usize;
        let mut unique_misses = HashSet::new();

        for c in &candidates {
            match c.eligibility {
                Eligibility::EligibleVerified | Eligibility::EligibleUnverifiedUserAsserted => {
                    eligible += 1;
                    let ck = compute_cache_key(
                        cfg.provider,
                        &cfg.model,
                        cfg.resolution,
                        cfg.max_edge,
                        &questions,
                        &c.raw_sha256,
                    );
                    if cache_map.contains_key(&ck) {
                        primary_hits += 1;
                    } else {
                        unique_misses.insert(ck);
                    }
                }
                Eligibility::Skipped { status, .. } => {
                    if status == "skipped_rating" {
                        skipped_rating += 1;
                    } else {
                        skipped_unverified += 1;
                    }
                }
            }
        }
        let primary_uncached_calls = unique_misses.len();
        let max_second_opinion_upper_bound = if cfg.second_opinion_provider.is_some() {
            eligible
        } else {
            0
        };
        return Ok(json!({
            "schema": TRIAGE_REPORT_SCHEMA,
            "mode": "PLAN",
            "rubric_mode": if builtin { "builtin_gate" } else { "custom_annotation" },
            "rubric_version": rubric_version,
            "sfw_precheck": sfw_precheck,
            "provider": cfg.provider,
            "model": cfg.model,
            "resolution": cfg.resolution,
            "max_edge": cfg.max_edge,
            "total_scanned": candidates.len(),
            "eligible_count": eligible,
            "skipped_rating_count": skipped_rating,
            "skipped_unverified_count": skipped_unverified,
            "primary_cache_hits": primary_hits,
            "primary_uncached_calls": primary_uncached_calls,
            "max_second_opinion_calls_upper_bound": max_second_opinion_upper_bound,
            "max_calls": cfg.max_calls,
            "capped_by_max_calls": primary_uncached_calls > cfg.max_calls,
        }));
    }

    let _cache_lock = match &cfg.cache_path {
        Some(cp) => Some(acquire_cache_lock(cp)?),
        None => None,
    };
    let initial_cache = match &cfg.cache_path {
        Some(cp) => load_cache_records(cp, true)?,
        None => HashMap::new(),
    };

    let state = Arc::new(SharedRunState {
        transport,
        keys,
        cache_path: cfg.cache_path.clone(),
        cache_map: Mutex::new(initial_cache),
        cache_write_mu: Mutex::new(()),
        inflight: Mutex::new(HashMap::new()),
        net_sem: Semaphore::new(cfg.concurrency),
        prep_sem: Semaphore::new(cfg.concurrency.min(4)),
        prep_mem_sem: Semaphore::new(PREP_MEMORY_BUDGET_MIB),
        calls_used: AtomicUsize::new(0),
        max_calls: cfg.max_calls,
        run_cost_micro_usd: AtomicU64::new(0),
        max_cost_micro_usd: cfg.max_cost_usd.map(|c| (c * 1_000_000.0).round() as u64),
        unknown_cost_calls: AtomicUsize::new(0),
        abort_reason: Mutex::new(None),
        aborted: AtomicBool::new(false),
    });

    let timeout = Duration::from_secs(cfg.timeout_secs);
    let questions_arc = Arc::new(questions);
    let cfg_clone = cfg.clone();

    let mut entries: Vec<TriageEntry> = futures_util::stream::iter(candidates)
        .map(|cand| {
            let st = Arc::clone(&state);
            let q = Arc::clone(&questions_arc);
            let c = cfg_clone.clone();
            async move {
                match &cand.eligibility {
                    Eligibility::Skipped { status, reason } => TriageEntry {
                        raw_sha256: cand.raw_sha256,
                        rel_path: cand.rel_path,
                        effective_status: (*status).to_string(),
                        effective_gate_passed: if builtin { Some(false) } else { None },
                        effective_reasons: vec![reason.clone()],
                        primary_blocked: false,
                        primary: None,
                        secondary: None,
                    },
                    Eligibility::EligibleVerified | Eligibility::EligibleUnverifiedUserAsserted => {
                        let primary_spec = InferSpec {
                            provider: c.provider,
                            model: &c.model,
                            resolution: c.resolution,
                            max_edge: c.max_edge,
                            timeout,
                            questions: &q,
                            builtin,
                            has_style,
                            thresholds: &c.thresholds,
                        };
                        let primary = infer_single_provider(&st, &cand, &primary_spec).await;

                        let primary_blocked = primary.status == "blocked";
                        let mut secondary: Option<SecondaryOutcome> = None;

                        if let (Some(sp), Some(sm)) =
                            (c.second_opinion_provider, c.second_opinion_model.as_deref())
                        {
                            let trigger = match c.second_opinion_policy {
                                SecondOpinionPolicy::Advisory | SecondOpinionPolicy::Veto => {
                                    // Safety blocks NEVER auto-forward under advisory or veto.
                                    if primary.status == "ok"
                                        && primary.rubric.as_ref().is_some_and(|r| {
                                            is_borderline_quality(r, &c.thresholds)
                                        })
                                    {
                                        Some("borderline_quality")
                                    } else {
                                        None
                                    }
                                }
                                SecondOpinionPolicy::OverrideBlock => {
                                    if primary.status == "blocked"
                                        && matches!(cand.eligibility, Eligibility::EligibleVerified)
                                    {
                                        Some("override_primary_block")
                                    } else {
                                        None
                                    }
                                }
                            };

                            if let Some(trig) = trigger {
                                let sec_spec = InferSpec {
                                    provider: sp,
                                    model: sm,
                                    resolution: c.resolution,
                                    max_edge: c.max_edge,
                                    timeout,
                                    questions: &q,
                                    builtin,
                                    has_style,
                                    thresholds: &c.thresholds,
                                };
                                let sec_out = infer_single_provider(&st, &cand, &sec_spec).await;
                                secondary = Some(SecondaryOutcome {
                                    trigger_reason: trig.to_string(),
                                    outcome: sec_out,
                                });
                            }
                        }

                        let (eff_status, eff_passed, eff_reasons) = resolve_effective_verdict(
                            &primary,
                            secondary.as_ref(),
                            c.second_opinion_policy,
                            builtin,
                        );

                        TriageEntry {
                            raw_sha256: cand.raw_sha256,
                            rel_path: cand.rel_path,
                            effective_status: eff_status,
                            effective_gate_passed: eff_passed,
                            effective_reasons: eff_reasons,
                            primary_blocked,
                            primary: Some(primary),
                            secondary,
                        }
                    }
                }
            }
        })
        .buffer_unordered(cfg.concurrency)
        .collect()
        .await;

    entries.sort_by(|a, b| {
        a.raw_sha256
            .cmp(&b.raw_sha256)
            .then_with(|| a.rel_path.cmp(&b.rel_path))
    });

    let mut summary = TriageSummary {
        total_scanned: entries.len(),
        eligible: 0,
        skipped_rating: 0,
        skipped_unverified: 0,
        primary_cache_hits: 0,
        remote_attempts: state.calls_used.load(Ordering::Acquire),
        passed: 0,
        rejected: 0,
        blocked: 0,
        errors: 0,
        budget_skipped: 0,
        run_cost_usd: (state.run_cost_micro_usd.load(Ordering::Acquire) as f64) / 1_000_000.0,
        cached_cost_usd: 0.0,
        unknown_cost_calls: state.unknown_cost_calls.load(Ordering::Acquire),
    };

    for e in &entries {
        if let Some(ref p) = e.primary {
            summary.eligible += 1;
            if p.cached {
                summary.primary_cache_hits += 1;
                if let Some(c) = p.usage.cost_usd {
                    summary.cached_cost_usd += c;
                }
            }
        }
        if let Some(ref s) = e.secondary
            && s.outcome.cached
            && let Some(c) = s.outcome.usage.cost_usd
        {
            summary.cached_cost_usd += c;
        }
        match e.effective_status.as_str() {
            "skipped_rating" => summary.skipped_rating += 1,
            "skipped_unverified" => summary.skipped_unverified += 1,
            "blocked" => summary.blocked += 1,
            "budget_skipped" => summary.budget_skipped += 1,
            "ok" => {
                if e.effective_gate_passed == Some(false) {
                    summary.rejected += 1;
                } else {
                    summary.passed += 1;
                }
            }
            _ => summary.errors += 1,
        }
    }

    let report = TriageReport {
        schema: TRIAGE_REPORT_SCHEMA.to_string(),
        generated_at: now_utc_rfc3339(),
        mode: "RUN".to_string(),
        rubric_mode: if builtin {
            "builtin_gate".to_string()
        } else {
            "custom_annotation".to_string()
        },
        rubric_version,
        sfw_precheck,
        provider: cfg.provider,
        model: cfg.model.clone(),
        resolution: cfg.resolution,
        max_edge: cfg.max_edge,
        preprocess_version: PREPROCESS_VERSION.to_string(),
        thresholds: if builtin {
            Some(cfg.thresholds.clone())
        } else {
            None
        },
        summary,
        entries,
    };

    let report_val =
        serde_json::to_value(&report).map_err(|e| format!("serialize report failed: {e}"))?;
    write_report_atomic_exclusive(&cfg.out_path, &report_val)?;

    if let Some(fatal) = *state.abort_reason.lock().unwrap_or_else(|e| e.into_inner()) {
        return Err(format!(
            "triage stopped early due to {fatal}; completed results written to {}",
            cfg.out_path.display()
        ));
    }

    Ok(report_val)
}

fn resolve_effective_verdict(
    primary: &ProviderOutcome,
    secondary: Option<&SecondaryOutcome>,
    policy: SecondOpinionPolicy,
    builtin: bool,
) -> (String, Option<bool>, Vec<String>) {
    match (policy, secondary) {
        (SecondOpinionPolicy::Advisory, _) | (_, None) => (
            primary.status.clone(),
            primary.gate_passed,
            primary.reasons.clone(),
        ),
        (SecondOpinionPolicy::Veto, Some(sec)) => {
            if primary.status != "ok" {
                return (
                    primary.status.clone(),
                    primary.gate_passed,
                    primary.reasons.clone(),
                );
            }
            if sec.outcome.status != "ok" {
                let mut reasons = primary.reasons.clone();
                reasons.push(format!("secondary_unavailable:{}", sec.outcome.status));
                return (
                    sec.outcome.status.clone(),
                    if builtin { Some(false) } else { None },
                    reasons,
                );
            }
            let p_pass = primary.gate_passed.unwrap_or(false);
            let s_pass = sec.outcome.gate_passed.unwrap_or(false);
            let mut reasons = primary.reasons.clone();
            for r in &sec.outcome.reasons {
                reasons.push(format!("secondary:{r}"));
            }
            ("ok".to_string(), Some(p_pass && s_pass), reasons)
        }
        (SecondOpinionPolicy::OverrideBlock, Some(sec)) => {
            if primary.status == "blocked" && sec.outcome.status == "ok" {
                (
                    "ok".to_string(),
                    sec.outcome.gate_passed,
                    sec.outcome.reasons.clone(),
                )
            } else {
                let mut reasons = primary.reasons.clone();
                if sec.outcome.status != "ok" {
                    reasons.push(format!("secondary_unavailable:{}", sec.outcome.status));
                }
                (primary.status.clone(), primary.gate_passed, reasons)
            }
        }
    }
}

/// Offline verified Decision report loader consumed by `stage --decision-json`.
#[derive(Debug, Clone)]
pub struct LoadedDecisionGate {
    pub report_sha256: String,
    pub provider: DecisionProvider,
    pub model: String,
    pub entries_by_sha: HashMap<String, (String, bool, Vec<String>)>,
}

impl LoadedDecisionGate {
    pub fn load(path: &Path) -> Result<Self, String> {
        reject_symlink_entry(path, "--decision-json")?;
        let bytes = std::fs::read(path)
            .map_err(|e| format!("failed reading --decision-json {}: {e}", path.display()))?;
        let report_sha256 = hex::encode(Sha256::digest(&bytes));
        let report: TriageReport = serde_json::from_slice(&bytes)
            .map_err(|e| format!("invalid --decision-json report: {e}"))?;

        if report.schema != TRIAGE_REPORT_SCHEMA {
            return Err(format!(
                "unsupported --decision-json schema '{}'; expected '{TRIAGE_REPORT_SCHEMA}'",
                report.schema
            ));
        }
        if report.mode != "RUN" {
            return Err(format!(
                "--decision-json requires a RUN report (got mode '{}')",
                report.mode
            ));
        }
        if report.rubric_mode != "builtin_gate" {
            return Err(format!(
                "--decision-json requires a builtin_gate report (got rubric_mode '{}')",
                report.rubric_mode
            ));
        }

        let mut entries_by_sha: HashMap<String, (String, bool, Vec<String>)> = HashMap::new();
        for entry in report.entries {
            if !is_valid_sha256_hex(&entry.raw_sha256) {
                return Err("invalid raw_sha256 in --decision-json report".to_string());
            }
            let key = entry.raw_sha256.to_ascii_lowercase();
            let passed =
                entry.effective_status == "ok" && entry.effective_gate_passed == Some(true);
            let tuple = (entry.effective_status, passed, entry.effective_reasons);
            if let Some(prev) = entries_by_sha.get(&key) {
                if prev.0 != tuple.0 || prev.1 != tuple.1 {
                    return Err(format!(
                        "conflicting --decision-json verdicts for raw_sha256 '{key}'"
                    ));
                }
            } else {
                entries_by_sha.insert(key, tuple);
            }
        }

        Ok(Self {
            report_sha256,
            provider: report.provider,
            model: report.model,
            entries_by_sha,
        })
    }

    pub fn evaluate_sha(&self, raw_sha256: &str) -> (bool, Vec<String>) {
        let key = raw_sha256.to_ascii_lowercase();
        let Some((status, passed, reasons)) = self.entries_by_sha.get(&key) else {
            return (false, vec!["decision_missing_entry".to_string()]);
        };
        if *passed && status == "ok" {
            return (true, Vec::new());
        }
        if status != "ok" {
            return (false, vec![format!("decision_status:{status}")]);
        }
        let prefixed = if reasons.is_empty() {
            vec!["decision:rejected".to_string()]
        } else {
            reasons.iter().map(|r| format!("decision:{r}")).collect()
        };
        (false, prefixed)
    }
}
