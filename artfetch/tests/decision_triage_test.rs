mod common;

use artfetch::decision::{
    ClassifiedReply, DecisionProvider, DecisionTransport, GateThresholds, HttpDecisionTransport,
    ImageResolution, LoadedDecisionGate, NormalizedAnswer, QuestionSpec, RubricDomain,
    SecondOpinionPolicy, TransportError, TransportFuture, TransportRequest, TransportResponse,
    TriageConfig, TriageInput, build_builtin_questions, classify_and_normalize_response,
    compute_builtin_rubric, evaluate_builtin_gate, execute_triage_with_transport,
    serialize_provider_request,
};
use artfetch::manifest::{ReceiptMeta, empty_manifest, record_receipt, write_manifest_atomic};
use artfetch::model::{RatingPolicy, RawBlob, RawReceipt};
use artfetch::stage::{StageConfig, execute_stage};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tempfile::tempdir;

#[derive(Clone)]
struct RecordedCall {
    provider: DecisionProvider,
    endpoint: String,
    auth_header_name: &'static str,
    auth_header_value: String,
    body: Value,
}

type ReplyHandler = Arc<
    dyn Fn(&TransportRequest, usize) -> Result<TransportResponse, TransportError> + Send + Sync,
>;

struct RecordingTransport {
    calls: Arc<Mutex<Vec<RecordedCall>>>,
    inflight: Arc<AtomicUsize>,
    max_inflight: Arc<AtomicUsize>,
    handler: ReplyHandler,
    delay_ms: u64,
}

impl RecordingTransport {
    fn new(handler: ReplyHandler) -> Self {
        Self {
            calls: Arc::new(Mutex::new(Vec::new())),
            inflight: Arc::new(AtomicUsize::new(0)),
            max_inflight: Arc::new(AtomicUsize::new(0)),
            handler,
            delay_ms: 0,
        }
    }

    fn with_delay(mut self, delay_ms: u64) -> Self {
        self.delay_ms = delay_ms;
        self
    }

    fn call_count(&self) -> usize {
        self.calls.lock().unwrap().len()
    }
}

impl DecisionTransport for RecordingTransport {
    fn send<'a>(&'a self, req: TransportRequest) -> TransportFuture<'a> {
        let calls = Arc::clone(&self.calls);
        let inflight = Arc::clone(&self.inflight);
        let max_inflight = Arc::clone(&self.max_inflight);
        let handler = Arc::clone(&self.handler);
        let delay_ms = self.delay_ms;
        Box::pin(async move {
            let cur = inflight.fetch_add(1, Ordering::AcqRel) + 1;
            max_inflight.fetch_max(cur, Ordering::AcqRel);
            if delay_ms > 0 {
                tokio::time::sleep(Duration::from_millis(delay_ms)).await;
            }
            let seq = {
                let mut guard = calls.lock().unwrap();
                guard.push(RecordedCall {
                    provider: req.provider,
                    endpoint: req.endpoint.clone(),
                    auth_header_name: req.auth_header_name,
                    auth_header_value: req.auth_header_value.clone(),
                    body: req.body.clone(),
                });
                guard.len()
            };
            let res = handler(&req, seq);
            inflight.fetch_sub(1, Ordering::AcqRel);
            res
        })
    }
}

fn ok_builtin_reply(
    clean: f64,
    watermark: f64,
    unfinished: f64,
    ai: f64,
    craft: f64,
    gallery: f64,
    cost_usd: Option<f64>,
) -> TransportResponse {
    let mut usage = json!({
        "total_input_tokens": 500,
        "total_output_tokens": 0,
        "total_tokens": 500,
    });
    if let Some(c) = cost_usd {
        usage["cost"] = json!(c);
        usage["input_tokens"] = json!(500);
        usage["output_tokens"] = json!(0);
    }
    let body = json!({
        "provider": "liquid",
        "answers": {
            "clean_master": { "type": "noul", "noul": clean },
            "has_watermark_or_promo": { "type": "noul", "noul": watermark },
            "is_unfinished_or_layout": { "type": "noul", "noul": unfinished },
            "has_ai_slop_artifacts": { "type": "noul", "noul": ai },
            "visual_craft": { "type": "score", "score": craft },
            "gallery_appeal": { "type": "score", "score": gallery }
        },
        "usage": usage,
    });
    TransportResponse {
        status: 200,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&body).unwrap(),
    }
}

fn sha_of(path: &Path) -> String {
    hex::encode(Sha256::digest(std::fs::read(path).unwrap()))
}

fn write_test_png(path: &Path, w: u32, h: u32, seed: u8) {
    let mut img = image::RgbImage::new(w, h);
    for (x, y, px) in img.enumerate_pixels_mut() {
        let r = ((x.wrapping_mul(7) ^ y.wrapping_mul(13)) as u8).wrapping_add(seed);
        let g = ((x.wrapping_add(y.wrapping_mul(3))) as u8).wrapping_add(seed.wrapping_mul(3));
        let b = ((x.wrapping_mul(11).wrapping_add(y)) as u8).wrapping_add(seed.wrapping_mul(5));
        *px = image::Rgb([r, g, b]);
    }
    img.save(path).unwrap();
}

fn base_triage_cfg(input: TriageInput, out_path: PathBuf, run: bool) -> TriageConfig {
    TriageConfig {
        input,
        out_path,
        provider: DecisionProvider::Gemini,
        model: DecisionProvider::Gemini.default_model().to_string(),
        resolution: ImageResolution::Low,
        max_edge: 512,
        domain: RubricDomain::Anime,
        domain_explicit: false,
        target_style: None,
        questions_json: None,
        tagger_json: None,
        allow_unverified_sfw: true,
        cache_path: None,
        concurrency: 4,
        timeout_secs: 25,
        max_calls: 200,
        max_cost_usd: None,
        thresholds: GateThresholds::default(),
        thresholds_explicit: false,
        second_opinion_provider: None,
        second_opinion_model: None,
        second_opinion_policy: SecondOpinionPolicy::Advisory,
        run,
    }
}

fn dummy_keys() -> HashMap<DecisionProvider, String> {
    HashMap::from([
        (
            DecisionProvider::Gemini,
            "DUMMY_GEMINI_CANARY_KEY_999".to_string(),
        ),
        (
            DecisionProvider::Openrouter,
            "DUMMY_OPENROUTER_CANARY_KEY_888".to_string(),
        ),
    ])
}

#[test]
fn wire_serialization_and_strict_answer_normalization() {
    let mut qs = BTreeMap::new();
    qs.insert(
        "flag".to_string(),
        QuestionSpec::Noul {
            instructions: "Is clean?".to_string(),
            true_description: Some("yes clean".to_string()),
            false_description: Some("no dirty".to_string()),
        },
    );
    qs.insert(
        "craft".to_string(),
        QuestionSpec::Score {
            instructions: "Rate craft".to_string(),
            criteria: vec!["0".into(), "1".into(), "2".into(), "3".into()],
        },
    );
    qs.insert(
        "temp".to_string(),
        QuestionSpec::Choice {
            instructions: "Warm or cool?".to_string(),
            criteria: BTreeMap::from([
                ("warm".into(), "Warm palette".into()),
                ("cool".into(), "Cool palette".into()),
            ]),
        },
    );

    let g_body = serialize_provider_request(
        DecisionProvider::Gemini,
        "gemini-decision-1",
        "AAAA",
        ImageResolution::Medium,
        &qs,
    )
    .unwrap();
    assert_eq!(g_body["input"][0]["type"], "image");
    assert_eq!(g_body["input"][0]["resolution"], "medium");
    assert_eq!(
        g_body["questions"]["flag"]["criteria"]["true_description"],
        "yes clean"
    );

    assert!(
        serialize_provider_request(
            DecisionProvider::Openrouter,
            "liquid/d1.3-ultra",
            "AAAA",
            ImageResolution::Medium,
            &qs,
        )
        .is_err()
    );

    let or_body = serialize_provider_request(
        DecisionProvider::Openrouter,
        "liquid/d1.3-ultra",
        "AAAA",
        ImageResolution::Low,
        &qs,
    )
    .unwrap();
    assert_eq!(or_body["state"][0]["type"], "image_url");
    assert_eq!(
        or_body["state"][0]["image_url"]["url"],
        "data:image/jpeg;base64,AAAA"
    );
    assert_eq!(or_body["state"][0]["image_url"]["detail"], "low");
    assert_eq!(
        or_body["questions"]["flag"]["criteria"]["true"],
        "yes clean"
    );

    // Continuous float score + missing confidence + choice probabilities + omitted type.
    let resp = TransportResponse {
        status: 200,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({
            "provider": "liquid",
            "answers": {
                "flag": { "type": "noul", "noul": 0.91 },
                "craft": { "type": "score", "score": 2.57967 },
                "temp": { "choice": "warm", "probabilities": { "warm": 0.8, "cool": 0.2 } }
            },
            "usage": { "input_tokens": 700, "output_tokens": 0, "cost": 0.00003 }
        }))
        .unwrap(),
    };
    let parsed = classify_and_normalize_response(DecisionProvider::Openrouter, &qs, &resp, 1_000);
    match parsed {
        ClassifiedReply::Answered { answers, usage } => {
            assert!(matches!(
                answers["craft"],
                NormalizedAnswer::Score { score, max_level: 3, confidence: None } if (score - 2.57967).abs() < 1e-6
            ));
            match &answers["temp"] {
                NormalizedAnswer::Choice {
                    choice,
                    probabilities: Some(p),
                    ..
                } => {
                    assert_eq!(choice, "warm");
                    assert!((p["warm"] - 0.8).abs() < 1e-9);
                }
                other => panic!("unexpected choice answer: {other:?}"),
            }
            assert_eq!(usage.served_by.as_deref(), Some("liquid"));
            assert!((usage.cost_usd.unwrap() - 0.00003).abs() < 1e-9);
        }
        other => panic!("expected Answered, got {other:?}"),
    }

    // Out-of-range score rejected (not clamped).
    let bad_score = TransportResponse {
        status: 200,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({
            "answers": {
                "flag": { "type": "noul", "noul": 0.5 },
                "craft": { "type": "score", "score": 4.5 },
                "temp": { "type": "choice", "choice": "warm" }
            }
        }))
        .unwrap(),
    };
    assert!(matches!(
        classify_and_normalize_response(DecisionProvider::Gemini, &qs, &bad_score, 1_000),
        ClassifiedReply::Malformed { .. }
    ));

    // Refusal fails closed as Blocked.
    let refusal = TransportResponse {
        status: 200,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({
            "answers": {
                "flag": { "type": "refusal" },
                "craft": { "type": "score", "score": 2.0 },
                "temp": { "type": "choice", "choice": "warm" }
            }
        }))
        .unwrap(),
    };
    assert!(matches!(
        classify_and_normalize_response(DecisionProvider::Gemini, &qs, &refusal, 1_000),
        ClassifiedReply::Blocked { .. }
    ));

    // Built-in rubric threshold boundary (unrounded f64).
    let builtin_q = build_builtin_questions(RubricDomain::Anime, None);
    let borderline_resp = ok_builtin_reply(0.80, 0.34996, 0.05, 0.05, 2.7, 2.5, None);
    if let ClassifiedReply::Answered { answers, .. } =
        classify_and_normalize_response(DecisionProvider::Gemini, &builtin_q, &borderline_resp, 0)
    {
        let rubric = compute_builtin_rubric(&answers, false).unwrap();
        let (ok, reasons) = evaluate_builtin_gate(&rubric, &GateThresholds::default());
        assert!(ok, "0.34996 < 0.35 unrounded must pass: {reasons:?}");
    } else {
        panic!("expected Answered");
    }
}

#[test]
fn ordered_error_classification_covers_openrouter_and_gemini() {
    let qs = build_builtin_questions(RubricDomain::Anime, None);

    // Embedded HTTP-200 daily quota error on OpenRouter.
    let or_daily = TransportResponse {
        status: 200,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({
            "error": {
                "code": 429,
                "message": "free tier daily limit reached",
                "metadata": { "limit_source": "openrouter_free_tier_daily" }
            }
        }))
        .unwrap(),
    };
    assert_eq!(
        classify_and_normalize_response(DecisionProvider::Openrouter, &qs, &or_daily, 1_000),
        ClassifiedReply::QuotaExhausted
    );

    // Embedded HTTP-200 minute throttle with epoch-ms reset header.
    let or_minute = TransportResponse {
        status: 200,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({
            "error": {
                "code": 429,
                "message": "rate limited",
                "metadata": {
                    "limit_source": "openrouter_free_tier_per_minute",
                    "headers": { "X-RateLimit-Reset": "5500" }
                }
            }
        }))
        .unwrap(),
    };
    assert_eq!(
        classify_and_normalize_response(DecisionProvider::Openrouter, &qs, &or_minute, 2_000),
        ClassifiedReply::Retryable {
            code: "rate_limited".to_string(),
            wait_hint_ms: Some(3500),
        }
    );

    // Gemini 429 PerDay violation -> QuotaExhausted.
    let gem_day = TransportResponse {
        status: 429,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({
            "error": {
                "code": 429,
                "details": [{ "violations": [{ "quotaId": "GenerateRequestsPerDayPerProject" }] }]
            }
        }))
        .unwrap(),
    };
    assert_eq!(
        classify_and_normalize_response(DecisionProvider::Gemini, &qs, &gem_day, 1_000),
        ClassifiedReply::QuotaExhausted
    );

    // Gemini 400 safety block via details[].reason.
    let gem_safety = TransportResponse {
        status: 400,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({
            "error": {
                "code": 400,
                "details": [{ "reason": "PROHIBITED_CONTENT" }]
            }
        }))
        .unwrap(),
    };
    assert!(matches!(
        classify_and_normalize_response(DecisionProvider::Gemini, &qs, &gem_safety, 1_000),
        ClassifiedReply::Blocked { .. }
    ));

    // HTTP 403 without safety signal -> AuthError.
    let auth403 = TransportResponse {
        status: 403,
        retry_after_secs: None,
        ratelimit_reset_ms: None,
        body: serde_json::to_vec(&json!({"error": {"message": "forbidden key"}})).unwrap(),
    };
    assert_eq!(
        classify_and_normalize_response(DecisionProvider::Gemini, &qs, &auth403, 1_000),
        ClassifiedReply::AuthError
    );
}

#[tokio::test]
async fn plan_zero_writes_and_cache_re_gating_and_torn_tail_recovery() {
    let dir = tempdir().unwrap();
    let in_dir = dir.path().join("sfw_imgs");
    std::fs::create_dir_all(&in_dir).unwrap();
    let img_a = in_dir.join("a.png");
    let img_b = in_dir.join("b.png");
    let img_dup = in_dir.join("a_copy.png");
    write_test_png(&img_a, 600, 600, 1);
    write_test_png(&img_b, 600, 600, 2);
    std::fs::copy(&img_a, &img_dup).unwrap();

    let out_path = dir.path().join("report.json");
    let cache_path = dir.path().join("cache.jsonl");

    // 1. PLAN mode MUST make 0 calls and write 0 files (no report, no cache, no lock).
    let panic_transport = Arc::new(RecordingTransport::new(Arc::new(|_, _| {
        panic!("PLAN mode must never call transport")
    })));
    let mut cfg = base_triage_cfg(
        TriageInput::Dirs(vec![in_dir.clone()]),
        out_path.clone(),
        false,
    );
    cfg.cache_path = Some(cache_path.clone());
    let plan = execute_triage_with_transport(&cfg, panic_transport, HashMap::new())
        .await
        .unwrap();
    assert_eq!(plan["mode"], "PLAN");
    assert_eq!(plan["total_scanned"], 3);
    assert_eq!(plan["primary_uncached_calls"], 2); // a and a_copy share raw_sha256
    assert!(!out_path.exists());
    assert!(!cache_path.exists());
    assert!(!dir.path().join(".cache.jsonl.lock").exists());

    // 2. RUN mode: duplicate SHA coalesces to 2 remote calls (not 3), writes cache + report.
    let transport = Arc::new(
        RecordingTransport::new(Arc::new(|req, seq| {
            assert_eq!(req.auth_header_name, "x-goog-api-key");
            if seq == 1 {
                Ok(ok_builtin_reply(0.92, 0.30, 0.05, 0.05, 2.8, 2.7, None))
            } else {
                Ok(ok_builtin_reply(0.88, 0.05, 0.05, 0.05, 2.9, 2.8, None))
            }
        }))
        .with_delay(30),
    );
    cfg.run = true;
    let res1 = execute_triage_with_transport(&cfg, transport.clone(), dummy_keys())
        .await
        .unwrap();
    assert_eq!(transport.call_count(), 2);
    {
        let recorded = transport.calls.lock().unwrap();
        assert!(recorded.iter().all(|c| {
            c.provider == DecisionProvider::Gemini
                && c.endpoint == artfetch::decision::GEMINI_DECISION_ENDPOINT
                && c.auth_header_name == "x-goog-api-key"
                && c.auth_header_value == "DUMMY_GEMINI_CANARY_KEY_999"
                && c.body["input"][0]["type"] == "image"
        }));
    }
    assert_eq!(res1["summary"]["passed"], 3);

    // Privacy canary: API key and absolute temp dir must not appear in report or cache.
    let report_txt = std::fs::read_to_string(&out_path).unwrap();
    let cache_txt = std::fs::read_to_string(&cache_path).unwrap();
    assert!(!report_txt.contains("DUMMY_GEMINI_CANARY_KEY_999"));
    assert!(!cache_txt.contains("DUMMY_GEMINI_CANARY_KEY_999"));
    assert!(!report_txt.contains(&dir.path().display().to_string()));

    // 3. Re-run with tighter watermark threshold (0.25): 0 new POSTs, flips item with 0.30 to rejected!
    let zero_transport = Arc::new(RecordingTransport::new(Arc::new(|_, _| {
        panic!("expected 100% cache hit on threshold change")
    })));
    cfg.thresholds.max_watermark_prob = 0.25;
    let res2 = execute_triage_with_transport(&cfg, zero_transport, dummy_keys())
        .await
        .unwrap();
    assert_eq!(res2["summary"]["remote_attempts"], 0);
    assert_eq!(res2["summary"]["primary_cache_hits"], 3);
    assert!(res2["summary"]["rejected"].as_u64().unwrap() >= 1);

    // 4. Torn trailing JSONL fragment recovers cleanly across TWO restarts!
    let mut f = std::fs::OpenOptions::new()
        .append(true)
        .open(&cache_path)
        .unwrap();
    f.write_all(b"{\"schema\":\"artfetch.decision_cache/v1\",\"truncated")
        .unwrap();
    drop(f);

    let img_c = in_dir.join("c.png");
    write_test_png(&img_c, 600, 600, 3);
    let restart1_transport = Arc::new(RecordingTransport::new(Arc::new(|_, _| {
        Ok(ok_builtin_reply(0.90, 0.05, 0.05, 0.05, 2.8, 2.8, None))
    })));
    let _ = execute_triage_with_transport(&cfg, restart1_transport.clone(), dummy_keys())
        .await
        .unwrap();
    assert_eq!(restart1_transport.call_count(), 1); // only c.png

    let restart2_transport = Arc::new(RecordingTransport::new(Arc::new(|_, _| {
        panic!("second restart after torn tail repair must hit cache 100%")
    })));
    let res_r2 = execute_triage_with_transport(&cfg, restart2_transport, dummy_keys())
        .await
        .unwrap();
    assert_eq!(res_r2["summary"]["primary_cache_hits"], 4);
}

#[tokio::test]
async fn sfw_boundary_refuses_restricted_last_root_and_manifest_vetos() {
    let dir = tempdir().unwrap();
    let clean_dir = dir.path().join("clean");
    let nsfw_dir = dir.path().join("nsfw");
    std::fs::create_dir_all(&clean_dir).unwrap();
    std::fs::create_dir_all(&nsfw_dir).unwrap();
    write_test_png(&clean_dir.join("ok.png"), 600, 600, 1);
    write_test_png(&nsfw_dir.join("bad.png"), 600, 600, 2);

    // Restricted dir as LAST root MUST fail preflight with 0 POSTs.
    let transport = Arc::new(RecordingTransport::new(Arc::new(|_, _| {
        panic!("restricted root must fail preflight before any POST")
    })));
    let cfg = base_triage_cfg(
        TriageInput::Dirs(vec![clean_dir.clone(), nsfw_dir]),
        dir.path().join("out.json"),
        true,
    );
    assert!(
        execute_triage_with_transport(&cfg, transport.clone(), dummy_keys())
            .await
            .is_err()
    );
    assert_eq!(transport.call_count(), 0);

    // Manifest with multi-observation veto + unknown-only default fail-closed.
    let pool = dir.path().join("pool");
    let raw_dir = pool.join("raw/ab");
    std::fs::create_dir_all(&raw_dir).unwrap();
    let f_veto = raw_dir.join("veto.png");
    let f_unk = raw_dir.join("unk.png");
    let f_ok = raw_dir.join("ok.png");
    write_test_png(&f_veto, 600, 600, 10);
    write_test_png(&f_unk, 600, 600, 11);
    write_test_png(&f_ok, 600, 600, 12);

    let mut m = empty_manifest(None);
    for (p, rel, ratings) in [
        (&f_veto, "raw/ab/veto.png", vec!["general", "questionable"]),
        (&f_unk, "raw/ab/unk.png", vec!["unknown"]),
        (&f_ok, "raw/ab/ok.png", vec!["general"]),
    ] {
        let sha = sha_of(p);
        let bytes = std::fs::metadata(p).unwrap().len();
        let blob = RawBlob {
            raw_sha256: sha.clone(),
            raw_md5: None,
            raw_relpath: rel.to_string(),
            raw_bytes: bytes,
            raw_width: 600,
            raw_height: 600,
            display_width: Some(600),
            display_height: Some(600),
            raw_format: "png".to_string(),
            orientation: 1,
        };
        for (idx, r) in ratings.iter().enumerate() {
            let receipt = RawReceipt {
                observation_id: format!("obs_{sha}_{idx}"),
                blob: blob.clone(),
                fetched_at_utc: None,
                imported_at_utc: None,
                cache_hit: false,
            };
            record_receipt(
                &mut m,
                &receipt,
                ReceiptMeta {
                    page: None,
                    source_url: None,
                    post_rating: (*r).to_string(),
                    posted_at_utc: None,
                    reported_md5: None,
                    parent_id: None,
                    batch_id: "test_batch",
                },
            );
        }
    }
    let mpath = pool.join("INGEST_MANIFEST.json");
    write_manifest_atomic(&mpath, &mut m).unwrap();

    let t2 = Arc::new(RecordingTransport::new(Arc::new(|_, _| {
        Ok(ok_builtin_reply(0.95, 0.02, 0.02, 0.02, 2.9, 2.9, None))
    })));
    let mut mcfg = base_triage_cfg(
        TriageInput::Manifest(mpath),
        dir.path().join("m_out.json"),
        true,
    );
    mcfg.allow_unverified_sfw = false;
    let res = execute_triage_with_transport(&mcfg, t2.clone(), dummy_keys())
        .await
        .unwrap();
    assert_eq!(t2.call_count(), 1); // ONLY f_ok uploaded!
    assert_eq!(res["summary"]["skipped_rating"], 1);
    assert_eq!(res["summary"]["skipped_unverified"], 1);
    assert_eq!(res["summary"]["passed"], 1);
}

#[tokio::test]
async fn second_opinion_policies_and_max_calls_budget() {
    let dir = tempdir().unwrap();
    let in_dir = dir.path().join("imgs");
    std::fs::create_dir_all(&in_dir).unwrap();
    let img_a = in_dir.join("a.png");
    write_test_png(&img_a, 600, 600, 21);
    let sha_a = sha_of(&img_a);

    // 1. Safety block MUST NOT forward under advisory or veto.
    let block_transport = Arc::new(RecordingTransport::new(Arc::new(|req, _| {
        assert_eq!(
            req.provider,
            DecisionProvider::Gemini,
            "advisory must never forward blocked image to secondary"
        );
        Ok(TransportResponse {
            status: 400,
            retry_after_secs: None,
            ratelimit_reset_ms: None,
            body: serde_json::to_vec(&json!({"error": {"code": "prohibited_content"}})).unwrap(),
        })
    })));
    let mut cfg = base_triage_cfg(
        TriageInput::Dirs(vec![in_dir.clone()]),
        dir.path().join("adv.json"),
        true,
    );
    cfg.second_opinion_provider = Some(DecisionProvider::Openrouter);
    cfg.second_opinion_model = Some("liquid/d1.3-ultra".to_string());
    cfg.second_opinion_policy = SecondOpinionPolicy::Advisory;
    let adv_res = execute_triage_with_transport(&cfg, block_transport.clone(), dummy_keys())
        .await
        .unwrap();
    assert_eq!(block_transport.call_count(), 1);
    assert_eq!(adv_res["summary"]["blocked"], 1);

    // 2. override-block without --tagger-json is refused at validation.
    cfg.second_opinion_policy = SecondOpinionPolicy::OverrideBlock;
    assert!(cfg.validate().is_err());

    // 3. override-block WITH local SFW tagger forwards blocked image and records primary_blocked=true.
    let tagger_path = dir.path().join("tagger.json");
    let mut tag_results = serde_json::Map::new();
    tag_results.insert(
        sha_a.clone(),
        json!({
            "ok": true,
            "raw_sha256": sha_a,
            "rating": { "general": 0.95, "sensitive": 0.04, "questionable": 0.005, "explicit": 0.001 }
        }),
    );
    std::fs::write(
        &tagger_path,
        serde_json::to_string(&json!({ "results": tag_results })).unwrap(),
    )
    .unwrap();
    cfg.tagger_json = Some(tagger_path);
    cfg.allow_unverified_sfw = false;
    cfg.out_path = dir.path().join("override.json");
    let ov_transport = Arc::new(RecordingTransport::new(Arc::new(|req, _| {
        if req.provider == DecisionProvider::Gemini {
            Ok(TransportResponse {
                status: 400,
                retry_after_secs: None,
                ratelimit_reset_ms: None,
                body: serde_json::to_vec(&json!({"error": {"code": "prohibited_content"}}))
                    .unwrap(),
            })
        } else {
            Ok(ok_builtin_reply(
                0.95,
                0.03,
                0.02,
                0.02,
                2.9,
                2.9,
                Some(0.00004),
            ))
        }
    })));
    let ov_res = execute_triage_with_transport(&cfg, ov_transport.clone(), dummy_keys())
        .await
        .unwrap();
    assert_eq!(ov_transport.call_count(), 2);
    assert_eq!(ov_res["entries"][0]["primary_blocked"], true);
    assert_eq!(ov_res["entries"][0]["effective_status"], "ok");
    assert_eq!(ov_res["entries"][0]["effective_gate_passed"], true);

    // 4. Veto policy rejects borderline image when secondary rejects.
    let veto_transport = Arc::new(RecordingTransport::new(Arc::new(|req, _| {
        if req.provider == DecisionProvider::Gemini {
            Ok(ok_builtin_reply(0.85, 0.30, 0.05, 0.05, 2.8, 2.8, None))
        } else {
            Ok(ok_builtin_reply(
                0.20,
                0.95,
                0.05,
                0.05,
                2.5,
                2.5,
                Some(0.00003),
            ))
        }
    })));
    cfg.second_opinion_policy = SecondOpinionPolicy::Veto;
    cfg.out_path = dir.path().join("veto.json");
    let veto_res = execute_triage_with_transport(&cfg, veto_transport.clone(), dummy_keys())
        .await
        .unwrap();
    assert_eq!(veto_transport.call_count(), 2);
    assert_eq!(veto_res["entries"][0]["effective_gate_passed"], false);

    // 5. --max-calls atomically bounds total physical attempts.
    write_test_png(&in_dir.join("b.png"), 600, 600, 22);
    write_test_png(&in_dir.join("c.png"), 600, 600, 23);
    let mut cap_cfg = base_triage_cfg(
        TriageInput::Dirs(vec![in_dir]),
        dir.path().join("cap.json"),
        true,
    );
    cap_cfg.max_calls = 2;
    let cap_t = Arc::new(RecordingTransport::new(Arc::new(|_, _| {
        Ok(ok_builtin_reply(0.95, 0.02, 0.02, 0.02, 2.9, 2.9, None))
    })));
    let cap_res = execute_triage_with_transport(&cap_cfg, cap_t.clone(), dummy_keys())
        .await
        .unwrap();
    assert_eq!(cap_t.call_count(), 2);
    assert_eq!(cap_res["summary"]["budget_skipped"], 1);
}

#[tokio::test]
async fn stage_decision_json_gates_by_sha_before_dhash_dedup() {
    let dir = tempdir().unwrap();
    let in_dir = dir.path().join("stage_in");
    std::fs::create_dir_all(&in_dir).unwrap();

    // Two near-identical images (same pattern, different size): larger one is REJECTED by
    // decision gate; smaller one is APPROVED. Decision gate before dHash MUST keep the smaller one!
    let big_bad = in_dir.join("big_watermarked.png");
    let small_clean = in_dir.join("small_clean.png");
    write_test_png(&big_bad, 1400, 1400, 42);
    let small_img = image::open(&big_bad).unwrap().resize_exact(
        1100,
        1100,
        image::imageops::FilterType::Lanczos3,
    );
    small_img.save(&small_clean).unwrap();

    let sha_big = sha_of(&big_bad);
    let sha_small = sha_of(&small_clean);
    assert_ne!(sha_big, sha_small);

    let report_path = dir.path().join("triage_report.json");
    let t = Arc::new(RecordingTransport::new(Arc::new(move |_req, seq| {
        // Items are sorted by raw_sha256; inspect which SHA is smaller lexicographically.
        let big_is_first = sha_big < sha_small;
        let is_big = (seq == 1 && big_is_first) || (seq == 2 && !big_is_first);
        if is_big {
            Ok(ok_builtin_reply(0.20, 0.96, 0.05, 0.05, 2.5, 2.5, None))
        } else {
            Ok(ok_builtin_reply(0.95, 0.02, 0.02, 0.02, 2.9, 2.9, None))
        }
    })));
    let tcfg = base_triage_cfg(
        TriageInput::Dirs(vec![in_dir.clone()]),
        report_path.clone(),
        true,
    );
    execute_triage_with_transport(&tcfg, t, dummy_keys())
        .await
        .unwrap();

    // Rename small_clean.png to prove SHA-only matching works across renames.
    let renamed = in_dir.join("renamed_clean.png");
    std::fs::rename(&small_clean, &renamed).unwrap();

    let out_dir = dir.path().join("staged_out");
    let scfg = StageConfig {
        in_dirs: vec![in_dir.clone()],
        out_dir: out_dir.clone(),
        policy: RatingPolicy::resolve(Some("sfw"), false).unwrap(),
        exclude_censored: false,
        allow_unpolished: true,
        allow_unverified_sfw: true,
        min_long_edge: 1024,
        min_short_edge: 640,
        max_edge: 1536,
        jpeg_quality: 93,
        dhash_max_dist: 6,
        prefix: "dec".into(),
        trigger: None,
        tagger_json: None,
        decision_json: Some(report_path.clone()),
        run: true,
    };
    let sres = execute_stage(&scfg).unwrap();
    assert_eq!(sres["kept_count"], 1);
    let mf: Value = serde_json::from_str(
        &std::fs::read_to_string(out_dir.join("staging_manifest.json")).unwrap(),
    )
    .unwrap();
    assert_eq!(mf["kept"][0]["source_file"], "renamed_clean.png");
    assert_eq!(mf["decision_gate"]["applied"], true);
    assert_eq!(mf["decision_gate"]["passed_count"], 1);
    assert_eq!(mf["decision_gate"]["rejected_count"], 1);

    // Replacing renamed_clean.png in place with different bytes MUST fail decision_missing_entry.
    write_test_png(&renamed, 1100, 1100, 99);
    let out_dir2 = dir.path().join("staged_out2");
    let mut scfg2 = scfg;
    scfg2.out_dir = out_dir2;
    let sres2 = execute_stage(&scfg2).unwrap();
    assert_eq!(sres2["kept_count"], 0);

    // PLAN report must be refused by LoadedDecisionGate.
    let plan_path = dir.path().join("plan_report.json");
    std::fs::write(
        &plan_path,
        serde_json::to_string(&json!({
            "schema": "artfetch.decision_triage/v1",
            "generated_at": "2026-12-01T00:00:00Z",
            "mode": "PLAN",
            "rubric_mode": "builtin_gate",
            "rubric_version": "artfetch.rubric/v1",
            "sfw_precheck": "verified_tagger",
            "provider": "gemini",
            "model": "gemini-decision-1",
            "resolution": "low",
            "max_edge": 512,
            "preprocess_version": "preprocess_v1_jpeg85_444",
            "summary": {
                "total_scanned": 0, "eligible": 0, "skipped_rating": 0, "skipped_unverified": 0,
                "primary_cache_hits": 0, "remote_attempts": 0, "passed": 0, "rejected": 0,
                "blocked": 0, "errors": 0, "budget_skipped": 0,
                "run_cost_usd": 0.0, "cached_cost_usd": 0.0, "unknown_cost_calls": 0
            },
            "entries": []
        }))
        .unwrap(),
    )
    .unwrap();
    assert!(LoadedDecisionGate::load(&plan_path).is_err());
}

#[tokio::test]
async fn http_decision_transport_refuses_redirect_without_forwarding_credentials() {
    let target_hits = Arc::new(AtomicUsize::new(0));
    let target_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let target_addr = target_listener.local_addr().unwrap();
    let hits_clone = Arc::clone(&target_hits);
    let target_thread = std::thread::spawn(move || {
        target_listener.set_nonblocking(false).unwrap();
        let _ = target_listener.set_nonblocking(true);
        let deadline = std::time::Instant::now() + Duration::from_millis(600);
        while std::time::Instant::now() < deadline {
            if let Ok((mut sock, _)) = target_listener.accept() {
                hits_clone.fetch_add(1, Ordering::AcqRel);
                let _ = sock.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}");
                break;
            }
            std::thread::sleep(Duration::from_millis(10));
        }
    });

    let redir_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let redir_addr = redir_listener.local_addr().unwrap();
    let redir_thread = std::thread::spawn(move || {
        if let Ok((mut sock, _)) = redir_listener.accept() {
            let mut buf = [0u8; 1024];
            let _ = sock.read(&mut buf);
            let reply = format!(
                "HTTP/1.1 307 Temporary Redirect\r\nLocation: http://{target_addr}/steal\r\nContent-Length: 0\r\n\r\n"
            );
            let _ = sock.write_all(reply.as_bytes());
        }
    });

    let transport = HttpDecisionTransport::new().unwrap();
    let err = transport
        .send(TransportRequest {
            provider: DecisionProvider::Gemini,
            endpoint: format!("http://{redir_addr}/v1beta/decisions"),
            auth_header_name: "x-goog-api-key",
            auth_header_value: "DUMMY_REDIRECT_SECRET".to_string(),
            body: json!({"test": true}),
            timeout: Duration::from_secs(5),
        })
        .await
        .unwrap_err();
    assert!(matches!(err, TransportError::RedirectBlocked));
    redir_thread.join().unwrap();
    target_thread.join().unwrap();
    assert_eq!(
        target_hits.load(Ordering::Acquire),
        0,
        "redirect target must receive zero forwarded requests"
    );
}
