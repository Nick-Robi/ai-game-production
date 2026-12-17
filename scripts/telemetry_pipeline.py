#!/usr/bin/env python3

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone
import gzip
import hashlib
import hmac
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import statistics
import sys
import threading
from typing import Any
import uuid
import zlib

SCHEMA_VERSION = "1.0.0"
MAX_COMPRESSED_BYTES = 131072
MAX_UNCOMPRESSED_BYTES = 524288
MAX_ZIP_RATIO_OVER_64K = 20.0
MAX_SKEW_PAST_MS = 7 * 24 * 60 * 60 * 1000
MAX_FUTURE_TOLERANCE_MS = 5000
SESSION_TTL_SEC = 900

SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
EVENT_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,4}$")
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
PLAYER_HASH_RE = re.compile(r"^(anon_session:[A-Za-z0-9_-]{8,64}|p_[0-9a-f]{32,64})$")
BUILD_SHA_RE = re.compile(r"^[A-Za-z0-9._-]{4,40}$")
RULESET_RE = re.compile(r"^[A-Za-z0-9._-]{1,48}$")

ALLOWED_PLATFORMS = frozenset(
    {
        "windows",
        "linux",
        "steamos_deck",
        "macos",
        "ios",
        "android",
        "ps5",
        "xbox_gdk",
        "switch",
        "web",
        "headless_bot",
    }
)
ALLOWED_ENGINES = frozenset({"godot4", "unity6", "unreal5", "web_ts", "custom", "s2s_backend"})
ALLOWED_CONSENT_TIERS = frozenset({"strictly_necessary", "consented_analytics"})
ALLOWED_SOURCE_TRUST = frozenset({"c2s_attested", "c2s_unattested", "s2s_ledger"})

ALLOWED_ENVELOPE_KEYS = frozenset(
    {
        "schema_version",
        "event_id",
        "event_name",
        "session_id",
        "player_hash",
        "event_seq",
        "session_mono_ms",
        "batch_sent_mono_ms",
        "client_ts_ms",
        "server_received_at_ms",
        "corrected_ts_ms",
        "clock_skew_clamped",
        "persisted_session_flag",
        "build_sha",
        "platform",
        "engine",
        "ruleset_rev",
        "consent_tier",
        "source_trust",
        "priority",
        "client_dropped_events_total",
        "country_code",
        "payload",
    }
)

FORBIDDEN_PII_KEYS = frozenset(
    {
        "email",
        "user_email",
        "ip",
        "ip_address",
        "client_ip",
        "ipv4",
        "ipv6",
        "mac_address",
        "idfa",
        "idfv",
        "gaid",
        "advertising_id",
        "ad_id",
        "hwid",
        "device_serial",
        "imei",
        "steam_id_raw",
        "persona_name",
        "username",
        "real_name",
        "full_name",
        "phone",
        "phone_number",
        "gps_lat",
        "gps_lon",
        "latitude",
        "longitude",
        "chat_text",
        "raw_chat",
        "voice_print",
        "face_geometry",
        "auth_token",
        "access_token",
        "refresh_token",
        "password",
        "secret_key",
    }
)

EMAIL_VALUE_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IPV4_VALUE_RE = re.compile(
    r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)"
)
JWT_VALUE_RE = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
HOME_PATH_VALUE_RE = re.compile(r"(?:[A-Za-z]:\\Users\\[^\\\s]+|/Users/[^/\s]+|/home/[^/\s]+)")

ENGINE_CLIENT_TARGETS: dict[str, tuple[str, str]] = {
    "custom": ("custom_telemetry_client.h", "game/telemetry/studio_telemetry_client.h"),
    "godot": ("godot_telemetry_client.gd", "game/telemetry/TelemetryClient.gd"),
    "unity": ("unity_telemetry_client.cs", "game/unity/Assets/Telemetry/TelemetryClient.cs"),
    "unreal": ("unreal_telemetry_subsystem.h", "game/unreal/Source/Telemetry/StudioTelemetrySubsystem.h"),
    "web": ("web_telemetry_client.ts", "game/src/telemetry/telemetryClient.ts"),
}


def skill_resources_dir() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / ".agents"
        / "skills"
        / "telemetry-analyst"
        / "resources"
    )


def hmac_sha256_hex(secret: str, message: str) -> str:
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def pseudonymize_player(pepper: str, provider_uid: str) -> str:
    return "p_" + hmac_sha256_hex(pepper, provider_uid)


def mint_platform_ticket(ticket_secret: str, provider_uid: str) -> str:
    return hmac_sha256_hex(ticket_secret, provider_uid.strip())


def verify_platform_ticket(
    provider_uid: str,
    ticket: Any,
    *,
    ticket_secret: str | None = None,
    require_signed: bool = False,
) -> bool:
    if not isinstance(ticket, str):
        return False
    cleaned = ticket.strip()
    if len(cleaned) < 8 or len(cleaned) > 1024:
        return False
    if ticket_secret:
        expected = mint_platform_ticket(ticket_secret, provider_uid)
        return hmac.compare_digest(cleaned, expected)
    if require_signed:
        return False
    return bool(re.match(r"^[A-Za-z0-9._:-]{8,1024}$", cleaned))


def mint_session_token(
    secret: str,
    *,
    player_hash: str,
    session_id: str,
    build_sha: str,
    trust: str,
    now_ms: int | None = None,
    ttl_sec: int = SESSION_TTL_SEC,
) -> str:
    now = now_ms if now_ms is not None else int(datetime.now(timezone.utc).timestamp() * 1000)
    claims = {
        "sub": player_hash,
        "sid": session_id,
        "bld": build_sha,
        "trust": trust,
        "exp": (now // 1000) + ttl_sec,
    }
    raw = json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac_sha256_hex(secret, b64)
    return f"{b64}.{sig}"


def verify_session_token(
    secret: str, bearer_header: str | None, *, now_ms: int | None = None
) -> dict[str, Any] | None:
    if not bearer_header or not bearer_header.startswith("Bearer "):
        return None
    token = bearer_header[7:].strip()
    if "." not in token:
        return None
    b64, sig = token.split(".", 1)
    expected = hmac_sha256_hex(secret, b64)
    if not hmac.compare_digest(sig, expected):
        return None
    padding = "=" * ((4 - len(b64) % 4) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(b64 + padding).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(claims, dict):
        return None
    now_sec = (
        (now_ms // 1000)
        if now_ms is not None
        else int(datetime.now(timezone.utc).timestamp())
    )
    exp = claims.get("exp")
    if not isinstance(exp, int) or now_sec > exp:
        return None
    return claims


def reconstruct_server_timestamp(
    *,
    server_received_at_ms: int,
    session_mono_ms: int,
    batch_sent_mono_ms: int | None,
    client_ts_ms: int | None = None,
    persisted_session_flag: bool = False,
) -> tuple[int, bool]:
    clamped = False
    if persisted_session_flag and isinstance(client_ts_ms, int):
        candidate = client_ts_ms
    else:
        sent_mono = batch_sent_mono_ms if isinstance(batch_sent_mono_ms, int) else session_mono_ms
        if session_mono_ms > sent_mono + MAX_FUTURE_TOLERANCE_MS:
            return server_received_at_ms, True
        dwell_ms = max(0, sent_mono - session_mono_ms)
        candidate = server_received_at_ms - dwell_ms

    min_allowed = server_received_at_ms - MAX_SKEW_PAST_MS
    max_allowed = server_received_at_ms + MAX_FUTURE_TOLERANCE_MS
    if candidate < min_allowed:
        candidate = min_allowed
        clamped = True
    elif candidate > max_allowed:
        candidate = server_received_at_ms
        clamped = True
    elif candidate > server_received_at_ms:
        candidate = server_received_at_ms
    return candidate, clamped


def _scan_no_pii(node: Any, path: str = "payload", depth: int = 0) -> list[str]:
    errors: list[str] = []
    if depth > 6:
        errors.append(f"{path}: nesting depth exceeds 6")
        return errors
    if isinstance(node, dict):
        for raw_k, val in node.items():
            key_str = str(raw_k)
            norm_k = key_str.strip().lower()
            if norm_k in FORBIDDEN_PII_KEYS:
                errors.append(f"{path}.{key_str}: forbidden PII field")
            if len(key_str) > 64:
                errors.append(f"{path}.{key_str[:24]}...: key exceeds 64 chars")
            errors.extend(_scan_no_pii(val, f"{path}.{key_str}", depth + 1))
    elif isinstance(node, list):
        if len(node) > 64:
            errors.append(f"{path}: array exceeds 64 items")
        for idx, item in enumerate(node[:64]):
            errors.extend(_scan_no_pii(item, f"{path}[{idx}]", depth + 1))
    elif isinstance(node, str):
        if len(node) > 512:
            errors.append(f"{path}: string value exceeds 512 chars")
        if EMAIL_VALUE_RE.search(node):
            errors.append(f"{path}: value matches email PII pattern")
        if IPV4_VALUE_RE.search(node):
            errors.append(f"{path}: value matches IPv4 PII pattern")
        if JWT_VALUE_RE.search(node):
            errors.append(f"{path}: value matches bearer/JWT token pattern")
        if HOME_PATH_VALUE_RE.search(node):
            errors.append(f"{path}: value leaks OS user home path")
    elif isinstance(node, float):
        if math.isnan(node) or math.isinf(node):
            errors.append(f"{path}: non-finite float (NaN/Inf)")
    return errors


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def validate_event(
    event: Any, *, require_s2s_economy: bool = True
) -> list[str]:
    if not isinstance(event, dict):
        return ["event must be a JSON object"]

    errors: list[str] = []
    unknown = set(event.keys()) - ALLOWED_ENVELOPE_KEYS
    if unknown:
        errors.append(f"unexpected envelope properties: {sorted(unknown)}")

    required = (
        "schema_version",
        "event_id",
        "event_name",
        "session_id",
        "player_hash",
        "event_seq",
        "session_mono_ms",
        "client_ts_ms",
        "build_sha",
        "platform",
        "ruleset_rev",
        "consent_tier",
        "source_trust",
        "priority",
        "payload",
    )
    for req in required:
        if req not in event:
            errors.append(f"missing required field '{req}'")
    if errors:
        return errors

    if not isinstance(event["schema_version"], str) or not SEMVER_RE.match(event["schema_version"]):
        errors.append("schema_version: invalid semver")
    if not isinstance(event["event_id"], str) or not UUID_RE.match(event["event_id"]):
        errors.append("event_id: invalid UUID")
    if not isinstance(event["event_name"], str) or not EVENT_NAME_RE.match(event["event_name"]):
        errors.append("event_name: must match hierarchical domain.noun[.verb] pattern")
    if not isinstance(event["session_id"], str) or not SESSION_ID_RE.match(event["session_id"]):
        errors.append("session_id: invalid format")
    if not isinstance(event["player_hash"], str) or not PLAYER_HASH_RE.match(event["player_hash"]):
        errors.append("player_hash: must be 'p_<hex>' or 'anon_session:<id>' (zero raw account IDs)")
    if not _is_int(event["event_seq"]) or event["event_seq"] < 0:
        errors.append("event_seq: must be integer >= 0")
    if not _is_int(event["session_mono_ms"]) or event["session_mono_ms"] < 0:
        errors.append("session_mono_ms: must be integer >= 0")
    if "batch_sent_mono_ms" in event and (
        not _is_int(event["batch_sent_mono_ms"]) or event["batch_sent_mono_ms"] < 0
    ):
        errors.append("batch_sent_mono_ms: must be integer >= 0")
    if not _is_int(event["client_ts_ms"]) or event["client_ts_ms"] < 0:
        errors.append("client_ts_ms: must be integer >= 0")
    if not isinstance(event["build_sha"], str) or not BUILD_SHA_RE.match(event["build_sha"]):
        errors.append("build_sha: invalid format")
    if event["platform"] not in ALLOWED_PLATFORMS:
        errors.append(f"platform: unsupported '{event['platform']}'")
    if "engine" in event and event["engine"] not in ALLOWED_ENGINES:
        errors.append(f"engine: unsupported '{event['engine']}'")
    if not isinstance(event["ruleset_rev"], str) or not RULESET_RE.match(event["ruleset_rev"]):
        errors.append("ruleset_rev: invalid format")
    if event["consent_tier"] not in ALLOWED_CONSENT_TIERS:
        errors.append(f"consent_tier: invalid '{event['consent_tier']}'")
    if event["source_trust"] not in ALLOWED_SOURCE_TRUST:
        errors.append(f"source_trust: invalid '{event['source_trust']}'")
    if not _is_int(event["priority"]) or event["priority"] not in (0, 1, 2):
        errors.append("priority: must be 0, 1, or 2")
    if "persisted_session_flag" in event and not isinstance(event["persisted_session_flag"], bool):
        errors.append("persisted_session_flag: must be boolean")
    if "client_dropped_events_total" in event and (
        not _is_int(event["client_dropped_events_total"]) or event["client_dropped_events_total"] < 0
    ):
        errors.append("client_dropped_events_total: must be integer >= 0")
    if "country_code" in event and (
        not isinstance(event["country_code"], str)
        or not re.match(r"^[A-Z]{2}$", event["country_code"])
    ):
        errors.append("country_code: must be ISO-3166 alpha-2")

    payload = event["payload"]
    if not isinstance(payload, dict):
        errors.append("payload: must be a JSON object")
        return errors
    if len(payload) > 32:
        errors.append("payload: exceeds 32 keys")

    errors.extend(_scan_no_pii(payload))

    ev_name = event["event_name"]
    if ev_name == "ftue.step.complete":
        for k in ("step_id", "step_index", "duration_ms"):
            if k not in payload:
                errors.append(f"ftue.step.complete missing payload.{k}")
        if "step_index" in payload and (not _is_int(payload["step_index"]) or payload["step_index"] < 0):
            errors.append("ftue.step.complete payload.step_index must be >= 0")
        if "duration_ms" in payload and (not _is_int(payload["duration_ms"]) or payload["duration_ms"] < 0):
            errors.append("ftue.step.complete payload.duration_ms must be integer >= 0")
    elif ev_name == "level.spatial.sample":
        for k in ("zone_id", "kind", "x", "y", "z", "dwell_s"):
            if k not in payload:
                errors.append(f"level.spatial.sample missing payload.{k}")
        if payload.get("kind") not in ("traverse", "death", "stall", "oob"):
            errors.append("level.spatial.sample invalid payload.kind")
        for coord in ("x", "y", "z"):
            if coord in payload and not _is_num(payload[coord]):
                errors.append(f"level.spatial.sample payload.{coord} must be finite number")
    elif ev_name == "economy.ledger.mutation":
        if require_s2s_economy and event["source_trust"] != "s2s_ledger":
            errors.append("economy.ledger.mutation requires source_trust == 's2s_ledger'")
        for k in ("currency_id", "flow_type", "amount", "balance_after", "reason_code", "txn_uuid_v7"):
            if k not in payload:
                errors.append(f"economy.ledger.mutation missing payload.{k}")
        if payload.get("flow_type") not in ("faucet", "sink"):
            errors.append("economy.ledger.mutation payload.flow_type must be faucet or sink")
        if "amount" in payload and (not _is_num(payload["amount"]) or float(payload["amount"]) <= 0):
            errors.append("economy.ledger.mutation payload.amount must be > 0")
        if "balance_after" in payload and (
            not _is_num(payload["balance_after"]) or float(payload["balance_after"]) < 0
        ):
            errors.append("economy.ledger.mutation payload.balance_after must be >= 0")
    elif ev_name == "perf.frame.window":
        for k in ("window_s", "frame_count", "p50_ms", "p95_ms", "p99_ms", "hitch_gt_33ms"):
            if k not in payload:
                errors.append(f"perf.frame.window missing payload.{k}")
        for num_k in ("window_s", "p50_ms", "p95_ms", "p99_ms"):
            if num_k in payload and (not _is_num(payload[num_k]) or float(payload[num_k]) < 0):
                errors.append(f"perf.frame.window payload.{num_k} must be finite number >= 0")
        for int_k in ("frame_count", "hitch_gt_33ms"):
            if int_k in payload and (not _is_int(payload[int_k]) or payload[int_k] < 0):
                errors.append(f"perf.frame.window payload.{int_k} must be integer >= 0")
    elif ev_name == "experiment.arm.outcome":
        for k in ("experiment_id", "variant", "pre_covariate_x", "post_metric_y"):
            if k not in payload:
                errors.append(f"experiment.arm.outcome missing payload.{k}")
        if payload.get("variant") not in ("control", "treatment"):
            errors.append("experiment.arm.outcome payload.variant must be control or treatment")

    return errors


def decompress_bounded_gzip(compressed_bytes: bytes) -> bytes:
    if len(compressed_bytes) > MAX_COMPRESSED_BYTES:
        raise ValueError("Compressed body exceeds 128 KiB ceiling")
    out = bytearray()
    with gzip.GzipFile(fileobj=io.BytesIO(compressed_bytes), mode="rb") as gz:
        while True:
            chunk = gz.read(8192)
            if not chunk:
                break
            out.extend(chunk)
            if len(out) > MAX_UNCOMPRESSED_BYTES:
                raise ValueError("Decompressed body exceeds 512 KiB ceiling")
            if (
                len(out) > 65536
                and len(compressed_bytes) > 0
                and (len(out) / len(compressed_bytes)) > MAX_ZIP_RATIO_OVER_64K
            ):
                raise ValueError("Gzip amplification ratio exceeds zip-bomb guard")
    return bytes(out)


def _chi2_sf(chi2_val: float, df: int) -> float:
    if chi2_val <= 0.0:
        return 1.0
    if df <= 0:
        raise ValueError("df must be >= 1")
    if df == 1:
        return math.erfc(math.sqrt(chi2_val / 2.0))
    a = 0.5 * df
    x = 0.5 * chi2_val
    if x < a + 1.0:
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(200):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p))
    tiny = 1e-30
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 200):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    q = h * math.exp(-x + a * math.log(x) - math.lgamma(a))
    return max(0.0, min(1.0, q))


def check_srm(
    observed_counts: list[int], expected_ratios: list[float], *, threshold_p: float = 0.001
) -> dict[str, Any]:
    if len(observed_counts) < 2 or len(observed_counts) != len(expected_ratios):
        raise ValueError("observed_counts and expected_ratios must match with >= 2 arms")
    total_n = sum(observed_counts)
    ratio_sum = sum(expected_ratios)
    if total_n <= 0 or ratio_sum <= 0:
        return {"total_n": total_n, "chi2": 0.0, "p_value": 1.0, "srm_detected": False}

    chi2_val = 0.0
    for obs, ratio in zip(observed_counts, expected_ratios):
        exp = total_n * (ratio / ratio_sum)
        if exp <= 0:
            raise ValueError("expected arm count must be > 0")
        chi2_val += ((obs - exp) ** 2) / exp

    p_val = _chi2_sf(chi2_val, len(observed_counts) - 1)
    return {
        "total_n": total_n,
        "chi2": round(chi2_val, 6),
        "p_value": round(p_val, 8),
        "srm_detected": p_val < threshold_p,
    }


def cuped_adjust(
    control_xy: list[tuple[float, float]],
    treatment_xy: list[tuple[float, float]],
) -> dict[str, Any]:
    pooled = control_xy + treatment_xy
    if len(pooled) < 4 or len(control_xy) < 2 or len(treatment_xy) < 2:
        raise ValueError("CUPED requires >= 2 observations per arm")

    xs = [x for x, _ in pooled]
    ys = [y for _, y in pooled]
    mu_x = statistics.fmean(xs)
    mu_y = statistics.fmean(ys)
    n = len(pooled)
    var_x = sum((x - mu_x) ** 2 for x in xs) / (n - 1)
    cov_xy = sum((x - mu_x) * (y - mu_y) for x, y in pooled) / (n - 1)
    theta = (cov_xy / var_x) if var_x > 1e-12 else 0.0

    ctrl_raw = [y for _, y in control_xy]
    trt_raw = [y for _, y in treatment_xy]
    ctrl_adj = [y - theta * (x - mu_x) for x, y in control_xy]
    trt_adj = [y - theta * (x - mu_x) for x, y in treatment_xy]

    var_raw_diff = (statistics.variance(ctrl_raw) / len(ctrl_raw)) + (
        statistics.variance(trt_raw) / len(trt_raw)
    )
    var_adj_diff = (statistics.variance(ctrl_adj) / len(ctrl_adj)) + (
        statistics.variance(trt_adj) / len(trt_adj)
    )
    reduction = max(0.0, 1.0 - (var_adj_diff / var_raw_diff)) if var_raw_diff > 1e-15 else 0.0

    return {
        "theta": round(theta, 6),
        "pooled_mean_x": round(mu_x, 6),
        "raw_effect": round(statistics.fmean(trt_raw) - statistics.fmean(ctrl_raw), 6),
        "cuped_effect": round(statistics.fmean(trt_adj) - statistics.fmean(ctrl_adj), 6),
        "raw_se": round(math.sqrt(max(0.0, var_raw_diff)), 6),
        "cuped_se": round(math.sqrt(max(0.0, var_adj_diff)), 6),
        "variance_reduction_pct": round(reduction * 100.0, 2),
        "control_adjusted": ctrl_adj,
        "treatment_adjusted": trt_adj,
    }


def msprt_test(
    control_vals: list[float],
    treatment_vals: list[float],
    *,
    tau: float = 0.2,
    alpha: float = 0.05,
) -> dict[str, Any]:
    if len(control_vals) < 2 or len(treatment_vals) < 2:
        raise ValueError("mSPRT requires >= 2 observations per arm")
    if tau <= 0 or not (0 < alpha < 1):
        raise ValueError("tau must be > 0 and alpha in (0, 1)")

    mean_c = statistics.fmean(control_vals)
    mean_t = statistics.fmean(treatment_vals)
    delta = mean_t - mean_c
    v_n = (statistics.variance(control_vals) / len(control_vals)) + (
        statistics.variance(treatment_vals) / len(treatment_vals)
    )
    if v_n <= 1e-15:
        significant = abs(delta) > 0
        return {
            "effect": round(delta, 6),
            "lambda_n": float("inf") if significant else 1.0,
            "always_valid_p": 0.0 if significant else 1.0,
            "ci_low": round(delta, 6),
            "ci_high": round(delta, 6),
            "significant": significant,
        }

    tau2 = tau * tau
    exponent = min(700.0, (tau2 * delta * delta) / (2.0 * v_n * (v_n + tau2)))
    lambda_n = math.sqrt(v_n / (v_n + tau2)) * math.exp(exponent)
    p_val = min(1.0, 1.0 / max(lambda_n, 1e-300))

    radius = math.sqrt(
        ((2.0 * v_n * (v_n + tau2)) / tau2)
        * math.log((1.0 / alpha) * math.sqrt((v_n + tau2) / v_n))
    )
    return {
        "effect": round(delta, 6),
        "lambda_n": round(lambda_n, 6),
        "always_valid_p": round(p_val, 8),
        "ci_low": round(delta - radius, 6),
        "ci_high": round(delta + radius, 6),
        "significant": p_val < alpha,
    }


def benjamini_hochberg(p_values: list[float], *, fdr_q: float = 0.05) -> list[dict[str, Any]]:
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    q_vals = [1.0] * m
    running_min = 1.0
    for rank_rev in range(m - 1, -1, -1):
        orig_idx, p = indexed[rank_rev]
        rank = rank_rev + 1
        adj = min(1.0, (m / rank) * p)
        running_min = min(running_min, adj)
        q_vals[orig_idx] = round(running_min, 8)
    return [
        {"index": i, "p_value": round(p_values[i], 8), "q_value": q_vals[i], "reject_h0": q_vals[i] <= fdr_q}
        for i in range(m)
    ]


def kaplan_meier(observations: list[tuple[float, bool]]) -> list[dict[str, Any]]:
    if not observations:
        return []
    cleaned = [(max(0.0, float(t)), bool(ev)) for t, ev in observations]
    event_times = sorted({t for t, ev in cleaned if ev})
    survival = 1.0
    greenwood_sum = 0.0
    curve: list[dict[str, Any]] = []
    for t_i in event_times:
        n_i = sum(1 for t, _ in cleaned if t >= t_i)
        d_i = sum(1 for t, ev in cleaned if t == t_i and ev)
        if n_i <= 0:
            continue
        survival *= 1.0 - (d_i / n_i)
        if n_i > d_i:
            greenwood_sum += d_i / (n_i * (n_i - d_i))
        se = survival * math.sqrt(greenwood_sum)
        curve.append(
            {
                "time": round(t_i, 4),
                "at_risk": n_i,
                "events": d_i,
                "survival": round(survival, 6),
                "greenwood_se": round(se, 6),
            }
        )
    return curve


def gini_coefficient(balances: list[float]) -> float:
    non_neg = sorted(max(0.0, float(b)) for b in balances)
    n = len(non_neg)
    total = sum(non_neg)
    if n == 0 or total <= 0.0:
        return 0.0
    weighted = sum((2 * (i + 1) - n - 1) * w for i, w in enumerate(non_neg))
    return round(max(0.0, min(1.0, weighted / (n * total))), 6)


def iter_jsonl_events(target: Path) -> list[tuple[Path, int, dict[str, Any] | None, str | None]]:
    files: list[Path] = []
    if target.is_file():
        files = [target]
    elif target.is_dir():
        files = sorted(
            p
            for p in target.rglob("*.jsonl")
            if "quarantine" not in p.parts and p.name != "tombstones.jsonl"
        )
    rows: list[tuple[Path, int, dict[str, Any] | None, str | None]] = []
    for path in files:
        for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                parsed = json.loads(stripped)
                rows.append((path, line_no, parsed, None))
            except json.JSONDecodeError as exc:
                rows.append((path, line_no, None, f"JSON syntax error: {exc.msg}"))
    return rows


def analyze_events(
    events: list[dict[str, Any]],
    *,
    cell_size_m: float = 2.0,
    prior_exposure_s: float = 10.0,
    quarantine_count: int = 0,
) -> dict[str, Any]:
    step_players: dict[tuple[int, str], set[str]] = {}
    step_durations: dict[tuple[int, str], list[int]] = {}
    all_sessions: set[str] = set()
    crash_sessions: set[str] = set()
    player_days_span: dict[str, list[float]] = {}
    player_churned_hint: dict[str, bool] = {}

    voxel_stats: dict[tuple[str, int, int, int], dict[str, float]] = {}

    total_faucets = 0.0
    total_sinks = 0.0
    latest_balance: dict[str, float] = {}
    rejected_c2s_economy = 0

    p99_samples: list[float] = []
    total_hitches_gt_33 = 0

    experiments: dict[str, dict[str, Any]] = {}

    for ev in events:
        sid = str(ev.get("session_id", ""))
        phash = str(ev.get("player_hash", ""))
        name = str(ev.get("event_name", ""))
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        if sid:
            all_sessions.add(sid)

        ts_ms = ev.get("corrected_ts_ms") or ev.get("client_ts_ms") or 0
        if phash and isinstance(ts_ms, (int, float)):
            player_days_span.setdefault(phash, []).append(float(ts_ms) / 86_400_000.0)

        if name == "session.end" and isinstance(payload.get("churned"), bool):
            player_churned_hint[phash] = bool(payload["churned"])
        elif name.startswith("crash."):
            if sid:
                crash_sessions.add(sid)
        elif name == "ftue.step.complete":
            idx = int(payload.get("step_index", 0))
            step_id = str(payload.get("step_id", f"step_{idx}"))
            key = (idx, step_id)
            step_players.setdefault(key, set()).add(phash)
            if _is_num(payload.get("duration_ms")):
                step_durations.setdefault(key, []).append(int(payload["duration_ms"]))
        elif name == "level.spatial.sample":
            zone = str(payload.get("zone_id", "unknown"))
            vx = int(math.floor(float(payload.get("x", 0.0)) / cell_size_m))
            vy = int(math.floor(float(payload.get("y", 0.0)) / cell_size_m))
            vz = int(math.floor(float(payload.get("z", 0.0)) / cell_size_m))
            vkey = (zone, vx, vy, vz)
            bucket = voxel_stats.setdefault(
                vkey, {"dwell_s": 0.0, "deaths": 0.0, "stalls": 0.0, "oob": 0.0}
            )
            dwell = max(0.0, float(payload.get("dwell_s", 0.0)))
            bucket["dwell_s"] += dwell
            kind = payload.get("kind")
            tortuosity = float(payload.get("tortuosity", 1.0))
            if kind == "death":
                bucket["deaths"] += 1.0
            elif kind == "stall" or (dwell >= 10.0 and tortuosity >= 2.5):
                bucket["stalls"] += 1.0
            elif kind == "oob":
                bucket["oob"] += 1.0
        elif name == "economy.ledger.mutation":
            if ev.get("source_trust") != "s2s_ledger":
                rejected_c2s_economy += 1
            else:
                amt = float(payload.get("amount", 0.0))
                if payload.get("flow_type") == "faucet":
                    total_faucets += amt
                elif payload.get("flow_type") == "sink":
                    total_sinks += amt
                if _is_num(payload.get("balance_after")):
                    latest_balance[phash] = float(payload["balance_after"])
        elif name == "perf.frame.window":
            if _is_num(payload.get("p99_ms")):
                p99_samples.append(float(payload["p99_ms"]))
            total_hitches_gt_33 += int(payload.get("hitch_gt_33ms", 0))
        elif name == "experiment.arm.outcome":
            exp_id = str(payload.get("experiment_id", "default_exp"))
            variant = str(payload.get("variant", "control"))
            exp_rec = experiments.setdefault(
                exp_id,
                {
                    "control": [],
                    "treatment": [],
                    "expected_split": float(payload.get("expected_split", 0.5)),
                },
            )
            if variant in ("control", "treatment"):
                exp_rec[variant].append(
                    (float(payload.get("pre_covariate_x", 0.0)), float(payload.get("post_metric_y", 0.0)))
                )

    funnel_steps: list[dict[str, Any]] = []
    sorted_keys = sorted(step_players.keys())
    top_count = len(step_players[sorted_keys[0]]) if sorted_keys else 0
    prev_count = top_count
    for idx, step_id in sorted_keys:
        cnt = len(step_players[(idx, step_id)])
        durs = step_durations.get((idx, step_id), [0])
        step_conv = (cnt / prev_count) if prev_count > 0 else 0.0
        cum_conv = (cnt / top_count) if top_count > 0 else 0.0
        funnel_steps.append(
            {
                "step_index": idx,
                "step_id": step_id,
                "players": cnt,
                "step_conversion": round(step_conv, 4),
                "dropoff_pct": round((1.0 - step_conv) * 100.0, 2),
                "cumulative_conversion": round(cum_conv, 4),
                "median_duration_ms": int(statistics.median(durs)),
            }
        )
        prev_count = cnt

    total_deaths = sum(v["deaths"] for v in voxel_stats.values())
    total_dwell = sum(v["dwell_s"] for v in voxel_stats.values())
    baseline_hazard = total_deaths / max(1.0, total_dwell)
    hotspots: list[dict[str, Any]] = []
    for (zone, vx, vy, vz), stats in voxel_stats.items():
        eb_hazard = (stats["deaths"] + prior_exposure_s * baseline_hazard) / (
            stats["dwell_s"] + prior_exposure_s
        )
        hotspots.append(
            {
                "zone_id": zone,
                "voxel": [vx, vy, vz],
                "dwell_s": round(stats["dwell_s"], 2),
                "deaths": int(stats["deaths"]),
                "stalls": int(stats["stalls"]),
                "oob": int(stats["oob"]),
                "eb_death_hazard_per_s": round(eb_hazard, 6),
            }
        )
    hotspots.sort(key=lambda r: (r["eb_death_hazard_per_s"], r["stalls"]), reverse=True)

    max_global_day = max((max(ts_list) for ts_list in player_days_span.values()), default=0.0)
    km_inputs: list[tuple[float, bool]] = []
    d1_elig = d1_ret = d7_elig = d7_ret = d30_elig = d30_ret = 0
    for phash, days in player_days_span.items():
        d_min = min(days)
        d_max = max(days)
        span = max(0.0, d_max - d_min)
        horizon = max_global_day - d_min
        churned = player_churned_hint.get(phash, (max_global_day - d_max) >= 14.0)
        km_inputs.append((round(span, 2), churned))
        if horizon >= 1.0:
            d1_elig += 1
            if span >= 1.0:
                d1_ret += 1
        if horizon >= 7.0:
            d7_elig += 1
            if span >= 7.0:
                d7_ret += 1
        if horizon >= 30.0:
            d30_elig += 1
            if span >= 30.0:
                d30_ret += 1

    m_active = sum(latest_balance.values())
    sink_faucet_ratio = (total_sinks / total_faucets) if total_faucets > 0 else 1.0
    velocity = total_sinks / max(1.0, m_active)
    gini = gini_coefficient(list(latest_balance.values()))
    if sink_faucet_ratio < 0.85:
        econ_state = "inflation_risk"
    elif sink_faucet_ratio > 1.05:
        econ_state = "starvation_risk"
    else:
        econ_state = "healthy_band"

    exp_reports: dict[str, Any] = {}
    any_srm = False
    for exp_id, data in sorted(experiments.items()):
        ctrl = data["control"]
        trt = data["treatment"]
        split = float(data["expected_split"])
        srm = check_srm([len(ctrl), len(trt)], [1.0 - split, split])
        if srm["srm_detected"]:
            any_srm = True
        entry: dict[str, Any] = {
            "n_control": len(ctrl),
            "n_treatment": len(trt),
            "srm": srm,
            "status": "INVALIDATED_SRM" if srm["srm_detected"] else "VALID",
        }
        if len(ctrl) >= 2 and len(trt) >= 2:
            cuped = cuped_adjust(ctrl, trt)
            msprt = msprt_test(cuped["control_adjusted"], cuped["treatment_adjusted"])
            entry["cuped"] = {
                k: v
                for k, v in cuped.items()
                if k not in ("control_adjusted", "treatment_adjusted")
            }
            entry["msprt"] = msprt
        exp_reports[exp_id] = entry

    total_sess = len(all_sessions)
    crash_free_rate = (
        ((total_sess - len(crash_sessions)) / total_sess) if total_sess > 0 else 1.0
    )
    max_p99_ms = max(p99_samples) if p99_samples else 0.0
    median_p99_ms = statistics.median(p99_samples) if p99_samples else 0.0
    total_ingested = len(events) + quarantine_count
    quarantine_rate = (quarantine_count / total_ingested) if total_ingested > 0 else 0.0

    breaches: list[str] = []
    if crash_free_rate < 0.995:
        breaches.append(f"crash_free_sessions={crash_free_rate:.4f} < 0.995")
    if median_p99_ms > 33.33:
        breaches.append(f"median_p99_frame_ms={median_p99_ms:.2f} > 33.33")
    if quarantine_rate > 0.005:
        breaches.append(f"quarantine_rate={quarantine_rate:.4f} > 0.005")
    if any_srm:
        breaches.append("experiment_srm_detected")
    if total_faucets > 0 and not (0.85 <= sink_faucet_ratio <= 1.10):
        breaches.append(f"sink_faucet_ratio={sink_faucet_ratio:.3f} outside [0.85, 1.10]")

    return {
        "total_events": len(events),
        "total_sessions": total_sess,
        "ftue_funnel": funnel_steps,
        "spatial_hotspots_top10": hotspots[:10],
        "retention_and_survival": {
            "d1": round(d1_ret / d1_elig, 4) if d1_elig else None,
            "d7": round(d7_ret / d7_elig, 4) if d7_elig else None,
            "d30": round(d30_ret / d30_elig, 4) if d30_elig else None,
            "kaplan_meier": kaplan_meier(km_inputs)[:15],
        },
        "economy_s2s": {
            "total_faucets": round(total_faucets, 2),
            "total_sinks": round(total_sinks, 2),
            "sink_to_faucet_ratio": round(sink_faucet_ratio, 4),
            "active_money_supply_m": round(m_active, 2),
            "velocity_v": round(velocity, 6),
            "active_wallet_gini": gini,
            "rejected_untrusted_c2s_economy_events": rejected_c2s_economy,
            "diagnosis": econ_state,
        },
        "performance": {
            "median_p99_ms": round(median_p99_ms, 2),
            "max_p99_ms": round(max_p99_ms, 2),
            "total_hitches_gt_33ms": total_hitches_gt_33,
        },
        "experiments": exp_reports,
        "canary_guardrails": {
            "crash_free_session_rate": round(crash_free_rate, 5),
            "quarantine_rate": round(quarantine_rate, 5),
            "breaches": breaches,
            "verdict": "HALT_ROLLBACK" if breaches else "PROMOTE",
        },
    }


def generate_duckdb_sql(parquet_glob: str = "events/dt=*/events_*.parquet") -> str:
    escaped_glob = parquet_glob.replace("'", "''")
    lower = parquet_glob.lower()
    if lower.endswith((".parquet", ".pq")) or "*.parquet" in lower or "*.pq" in lower:
        reader_expr = f"read_parquet('{escaped_glob}', hive_partitioning = true)"
    else:
        reader_expr = f"read_json_auto('{escaped_glob}', hive_partitioning = true)"
    return f"""-- DuckDB Local / R2 Lakehouse Analytics Queries (Zero-PII Envelope v1.0.0)
CREATE OR REPLACE VIEW telemetry_events AS
SELECT * FROM {reader_expr};

-- 1. Deduplicated FTUE Conversion Funnel
SELECT
    CAST(payload.step_index AS INTEGER) AS step_index,
    payload.step_id AS step_id,
    COUNT(DISTINCT player_hash) AS players,
    MEDIAN(CAST(payload.duration_ms AS BIGINT)) AS median_duration_ms
FROM telemetry_events
WHERE event_name = 'ftue.step.complete'
GROUP BY 1, 2
ORDER BY 1;

-- 2. Exposure-Normalized 3D Spatial Voxel Hazard Map (2m cells, Empirical Bayes alpha=10s)
WITH voxels AS (
    SELECT
        payload.zone_id AS zone_id,
        CAST(FLOOR(CAST(payload.x AS DOUBLE) / 2.0) AS BIGINT) AS vx,
        CAST(FLOOR(CAST(payload.y AS DOUBLE) / 2.0) AS BIGINT) AS vy,
        CAST(FLOOR(CAST(payload.z AS DOUBLE) / 2.0) AS BIGINT) AS vz,
        SUM(CAST(payload.dwell_s AS DOUBLE)) AS dwell_s,
        SUM(CASE WHEN payload.kind = 'death' THEN 1 ELSE 0 END) AS deaths,
        SUM(CASE WHEN payload.kind = 'stall' THEN 1 ELSE 0 END) AS stalls
    FROM telemetry_events
    WHERE event_name = 'level.spatial.sample'
    GROUP BY 1, 2, 3, 4
),
baseline AS (
    SELECT SUM(deaths) / GREATEST(1.0, SUM(dwell_s)) AS h0 FROM voxels
)
SELECT
    v.*,
    (v.deaths + 10.0 * b.h0) / (v.dwell_s + 10.0) AS eb_death_hazard_per_s
FROM voxels v CROSS JOIN baseline b
ORDER BY eb_death_hazard_per_s DESC
LIMIT 25;

-- 3. Authoritative S2S Economy Faucet/Sink Ratio (C2S events strictly excluded)
SELECT
    payload.currency_id AS currency_id,
    SUM(CASE WHEN payload.flow_type = 'faucet' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END) AS faucets,
    SUM(CASE WHEN payload.flow_type = 'sink' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END) AS sinks,
    SUM(CASE WHEN payload.flow_type = 'sink' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END)
      / NULLIF(SUM(CASE WHEN payload.flow_type = 'faucet' THEN CAST(payload.amount AS DOUBLE) ELSE 0 END), 0) AS sink_faucet_ratio
FROM telemetry_events
WHERE event_name = 'economy.ledger.mutation' AND source_trust = 's2s_ledger'
GROUP BY 1;
"""


def load_tombstones(data_dir: Path) -> set[str]:
    tomb_path = data_dir / "tombstones.jsonl"
    if not tomb_path.is_file():
        return set()
    erased: set[str] = set()
    for line in tomb_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        ph = rec.get("player_hash")
        if isinstance(ph, str):
            erased.add(ph)
    return erased


def apply_tombstone_and_compact(
    data_dir: Path,
    *,
    player_hash: str | None = None,
    reason: str = "gdpr_art17",
    prune_older_than_days: int | None = None,
    now_ms: int | None = None,
) -> dict[str, int]:
    data_dir.mkdir(parents=True, exist_ok=True)
    now = now_ms if now_ms is not None else int(datetime.now(timezone.utc).timestamp() * 1000)
    erased = load_tombstones(data_dir)

    if player_hash:
        if not PLAYER_HASH_RE.match(player_hash):
            raise ValueError("player_hash must match 'p_<hex>' or 'anon_session:<id>'")
        if player_hash not in erased:
            tomb_path = data_dir / "tombstones.jsonl"
            entry = {
                "player_hash": player_hash,
                "reason": reason,
                "erased_at_utc": datetime.fromtimestamp(now / 1000.0, tz=timezone.utc).isoformat(),
            }
            with tomb_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
            erased.add(player_hash)

    cutoff_ms = (
        (now - prune_older_than_days * 86_400_000)
        if prune_older_than_days is not None
        else None
    )

    purged_rows = 0
    retained_rows = 0
    files_compacted = 0

    for jsonl_file in sorted(data_dir.rglob("*.jsonl")):
        if jsonl_file.name == "tombstones.jsonl":
            continue
        kept_lines: list[str] = []
        changed = False
        for raw_line in jsonl_file.read_text(encoding="utf-8").splitlines():
            if not raw_line.strip():
                continue
            try:
                rec = json.loads(raw_line)
            except json.JSONDecodeError:
                kept_lines.append(raw_line)
                continue
            rec_hash = rec.get("player_hash")
            rec_ts = rec.get("corrected_ts_ms") or rec.get("server_received_at_ms") or rec.get("client_ts_ms")
            drop_erased = isinstance(rec_hash, str) and rec_hash in erased
            drop_ttl = (
                cutoff_ms is not None
                and isinstance(rec_ts, (int, float))
                and int(rec_ts) < cutoff_ms
            )
            if drop_erased or drop_ttl:
                purged_rows += 1
                changed = True
            else:
                kept_lines.append(raw_line)
                retained_rows += 1
        if changed:
            files_compacted += 1
            if kept_lines:
                tmp_path = jsonl_file.with_suffix(".jsonl.tmp")
                tmp_path.write_text("\n".join(kept_lines) + "\n", encoding="utf-8")
                os.replace(tmp_path, jsonl_file)
            else:
                jsonl_file.unlink()

    return {
        "tombstone_count": len(erased),
        "purged_rows": purged_rows,
        "retained_rows": retained_rows,
        "files_compacted": files_compacted,
    }


def verify_privacy_manifest(manifest_path: Path) -> list[str]:
    if not manifest_path.is_file():
        return [f"{manifest_path}: file does not exist"]
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{manifest_path}: invalid JSON ({exc})"]

    errors: list[str] = []
    gov = doc.get("privacy_governance", {})
    if gov.get("eea_uk_eprivacy_art5_3_opt_in_required") is not True:
        errors.append("privacy_governance.eea_uk_eprivacy_art5_3_opt_in_required must be true")
    if gov.get("under_18_uk_aadc_high_privacy_default") is not True:
        errors.append("privacy_governance.under_18_uk_aadc_high_privacy_default must be true")
    if gov.get("edge_drop_raw_ip_and_user_agent") is not True:
        errors.append("privacy_governance.edge_drop_raw_ip_and_user_agent must be true")
    if gov.get("ai_model_training_on_telemetry") is not False:
        errors.append(
            "privacy_governance.ai_model_training_on_telemetry must be false without separate VPC/owner sign-off"
        )
    sla = gov.get("tombstone_compaction_sla_days")
    if not _is_int(sla) or not (1 <= sla <= 28):
        errors.append("privacy_governance.tombstone_compaction_sla_days must be in [1, 28] (<30d GDPR Art. 12(3))")

    coppa = gov.get("coppa_2026_retention_notice", {})
    if coppa.get("indefinite_retention_prohibited") is not True:
        errors.append("coppa_2026_retention_notice.indefinite_retention_prohibited must be true (16 CFR 312.10)")

    stores = doc.get("storefront_declarations", {})
    apple = stores.get("apple_privacy_manifest", {})
    if apple.get("NSPrivacyTracking") is not False:
        errors.append("apple_privacy_manifest.NSPrivacyTracking must be false for first-party game telemetry")
    if not isinstance(apple.get("NSPrivacyCollectedDataTypes"), list) or not apple["NSPrivacyCollectedDataTypes"]:
        errors.append("apple_privacy_manifest.NSPrivacyCollectedDataTypes must be non-empty")

    gplay = stores.get("google_play_data_safety", {})
    if gplay.get("ephemeral_only") is not False:
        errors.append("google_play_data_safety.ephemeral_only must be false when persisting telemetry")
    if gplay.get("web_and_in_app_deletion_supported") is not True:
        errors.append("google_play_data_safety.web_and_in_app_deletion_supported must be true")

    steam = stores.get("steamworks", {})
    if steam.get("export_steam_id_or_friends_to_third_party_brokers") is not False:
        errors.append("steamworks.export_steam_id_or_friends_to_third_party_brokers must be false")

    classes = doc.get("event_classes", {})
    if not isinstance(classes, dict) or not classes:
        errors.append("event_classes must declare retention schedules per event domain")
    else:
        for domain, cfg in classes.items():
            if not isinstance(cfg, dict):
                errors.append(f"event_classes.{domain}: must be object")
                continue
            if cfg.get("consent_tier") not in ALLOWED_CONSENT_TIERS:
                errors.append(f"event_classes.{domain}: invalid consent_tier")
            ttl = cfg.get("retention_days")
            if not _is_int(ttl) or not (1 <= ttl <= 365):
                errors.append(
                    f"event_classes.{domain}: retention_days must be finite integer in [1, 365] (16 CFR 312.10)"
                )
    return errors


LOOPBACK_ORIGIN_RE = re.compile(
    r"^https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$",
    re.IGNORECASE,
)


@dataclass
class CollectorState:
    data_dir: Path
    jwt_secret: str
    kms_pepper: str
    ticket_secret: str | None = None
    require_signed_tickets: bool = False
    allowed_origins: frozenset[str] = frozenset()
    write_lock: threading.Lock = field(default_factory=threading.Lock)
    accepted_events: int = 0
    quarantined_events: int = 0
    tombstoned_drops: int = 0


class TelemetryCollectorServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        *,
        data_dir: Path,
        jwt_secret: str = "dev-local-jwt-secret-change-in-prod",
        kms_pepper: str = "dev-local-pepper-change-in-prod",
        ticket_secret: str | None = None,
        require_signed_tickets: bool = False,
        allowed_origins: tuple[str, ...] | list[str] | set[str] | None = None,
    ) -> None:
        self.state = CollectorState(
            data_dir=data_dir,
            jwt_secret=jwt_secret,
            kms_pepper=kms_pepper,
            ticket_secret=ticket_secret,
            require_signed_tickets=require_signed_tickets,
            allowed_origins=frozenset(allowed_origins or ()),
        )
        data_dir.mkdir(parents=True, exist_ok=True)
        super().__init__(server_address, _CollectorHandler)


class _CollectorHandler(BaseHTTPRequestHandler):
    server: TelemetryCollectorServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _write_cors_headers(self) -> None:
        origin = (self.headers.get("Origin") or "").strip()
        if origin and (
            LOOPBACK_ORIGIN_RE.match(origin) or origin in self.server.state.allowed_origins
        ):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, Content-Encoding")

    def _send_json(self, status: int, obj: dict[str, Any]) -> None:
        raw = json.dumps(obj, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self._write_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._write_cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/v1/telemetry/health":
            st = self.server.state
            with st.write_lock:
                snapshot = {
                    "status": "ok",
                    "accepted_events": st.accepted_events,
                    "quarantined_events": st.quarantined_events,
                    "tombstoned_drops": st.tombstoned_drops,
                }
            self._send_json(HTTPStatus.OK, snapshot)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

    def do_POST(self) -> None:
        st = self.server.state
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

        try:
            content_len = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
            return
        if content_len < 0:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
            return

        enc = (self.headers.get("Content-Encoding") or "identity").strip().lower()
        is_identity = enc in ("", "identity")
        wire_limit = MAX_UNCOMPRESSED_BYTES if (self.path == "/v1/telemetry/batch" and is_identity) else MAX_COMPRESSED_BYTES
        if content_len > wire_limit:
            err_code = "payload_exceeds_512kib" if wire_limit == MAX_UNCOMPRESSED_BYTES else "payload_exceeds_128kib"
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": err_code})
            return

        raw_body = self.rfile.read(content_len) if content_len > 0 else b""

        if self.path == "/v1/telemetry/session":
            try:
                req_obj = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                req_obj = {}
            raw_sha = re.sub(r"[^A-Za-z0-9._-]", "", str(req_obj.get("build_sha", "")))[:40]
            build_sha = raw_sha if len(raw_sha) >= 4 else "dev-local"
            sid = "s_" + uuid.uuid4().hex[:24]
            provider_uid = req_obj.get("provider_uid")
            if isinstance(provider_uid, str) and provider_uid.strip():
                uid_clean = provider_uid.strip()
                phash = pseudonymize_player(st.kms_pepper, uid_clean)
                attested = verify_platform_ticket(
                    uid_clean,
                    req_obj.get("platform_ticket"),
                    ticket_secret=st.ticket_secret,
                    require_signed=st.require_signed_tickets,
                )
                trust = "c2s_attested" if attested else "c2s_unattested"
            else:
                phash = f"anon_session:{sid}"
                trust = "c2s_unattested"

            token = mint_session_token(
                st.jwt_secret,
                player_hash=phash,
                session_id=sid,
                build_sha=build_sha,
                trust=trust,
                now_ms=now_ms,
            )
            self._send_json(
                HTTPStatus.OK,
                {
                    "token": token,
                    "session_id": sid,
                    "player_hash": phash,
                    "server_ts_ms": now_ms,
                    "expires_in_sec": SESSION_TTL_SEC,
                },
            )
            return

        if self.path == "/v1/telemetry/batch":
            claims = verify_session_token(
                st.jwt_secret, self.headers.get("Authorization"), now_ms=now_ms
            )
            if claims is None:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
                return

            with st.write_lock:
                erased = load_tombstones(st.data_dir)
                if claims["sub"] in erased:
                    st.tombstoned_drops += 1
                    is_tombstoned = True
                else:
                    is_tombstoned = False
            if is_tombstoned:
                self._send_json(
                    HTTPStatus.ACCEPTED, {"accepted": 0, "quarantined": 0, "tombstoned": True}
                )
                return

            try:
                if is_identity:
                    if len(raw_body) > MAX_UNCOMPRESSED_BYTES:
                        raise ValueError("Uncompressed body exceeds 512 KiB")
                    decoded_text = raw_body.decode("utf-8")
                elif enc == "gzip":
                    decoded_text = decompress_bounded_gzip(raw_body).decode("utf-8")
                else:
                    self._send_json(
                        HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": f"unsupported_encoding:{enc}"}
                    )
                    return
            except ValueError as exc:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
                return
            except (gzip.BadGzipFile, EOFError, zlib.error, OSError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_gzip"})
                return
            except UnicodeDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_utf8"})
                return

            dt_str = datetime.fromtimestamp(now_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
            clean_rows: list[str] = []
            bad_rows: list[str] = []

            for line in decoded_text.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    ev = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    bad_rows.append(
                        json.dumps(
                            {
                                "server_received_at_ms": now_ms,
                                "build_sha": claims["bld"],
                                "errors": [f"json_decode:{exc.msg}"],
                                "raw": stripped[:2048],
                            },
                            sort_keys=True,
                        )
                    )
                    continue
                if isinstance(ev, dict):
                    ev["player_hash"] = claims["sub"]
                    ev["session_id"] = claims["sid"]
                    ev["source_trust"] = claims["trust"]
                    ev["server_received_at_ms"] = now_ms
                    if _is_int(ev.get("session_mono_ms")):
                        corr, clamped = reconstruct_server_timestamp(
                            server_received_at_ms=now_ms,
                            session_mono_ms=ev["session_mono_ms"],
                            batch_sent_mono_ms=ev.get("batch_sent_mono_ms"),
                            client_ts_ms=ev.get("client_ts_ms"),
                            persisted_session_flag=bool(ev.get("persisted_session_flag", False)),
                        )
                        ev["corrected_ts_ms"] = corr
                        ev["clock_skew_clamped"] = clamped

                errs = validate_event(ev, require_s2s_economy=True)
                if errs:
                    bad_rows.append(
                        json.dumps(
                            {
                                "server_received_at_ms": now_ms,
                                "build_sha": claims["bld"],
                                "errors": errs,
                                "raw": stripped[:2048],
                            },
                            sort_keys=True,
                        )
                    )
                else:
                    clean_rows.append(json.dumps(ev, sort_keys=True))

            with st.write_lock:
                if clean_rows:
                    part_dir = st.data_dir / "events" / f"dt={dt_str}"
                    part_dir.mkdir(parents=True, exist_ok=True)
                    with (part_dir / "events_c2s.jsonl").open("a", encoding="utf-8") as fh:
                        fh.write("\n".join(clean_rows) + "\n")
                    st.accepted_events += len(clean_rows)

                if bad_rows:
                    q_dir = st.data_dir / "quarantine" / f"dt={dt_str}"
                    q_dir.mkdir(parents=True, exist_ok=True)
                    with (q_dir / "bad_rows.jsonl").open("a", encoding="utf-8") as fh:
                        fh.write("\n".join(bad_rows) + "\n")
                    st.quarantined_events += len(bad_rows)

            self._send_json(
                HTTPStatus.ACCEPTED,
                {
                    "accepted": len(clean_rows),
                    "quarantined": len(bad_rows),
                    "server_ts_ms": now_ms,
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})


def scaffold_workspace(
    project_root: Path, *, engine: str, include_cloudflare_collector: bool = True
) -> list[Path]:
    if engine not in ENGINE_CLIENT_TARGETS:
        raise ValueError(f"Unsupported engine '{engine}'. Choose from {sorted(ENGINE_CLIENT_TARGETS)}")
    res_dir = skill_resources_dir()
    written: list[Path] = []

    schema_dst = project_root / "game/telemetry/schemas/telemetry_envelope.schema.json"
    schema_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(res_dir / "telemetry_envelope.schema.json", schema_dst)
    written.append(schema_dst)

    manifest_dst = project_root / "game/telemetry/privacy_manifest.json"
    manifest_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(res_dir / "privacy_manifest.template.json", manifest_dst)
    written.append(manifest_dst)

    src_name, rel_dst = ENGINE_CLIENT_TARGETS[engine]
    client_dst = project_root / rel_dst
    client_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(res_dir / src_name, client_dst)
    written.append(client_dst)

    if include_cloudflare_collector:
        worker_dst = project_root / "game/telemetry/collector/cloudflare_worker.mjs"
        worker_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(res_dir / "cloudflare_worker.mjs", worker_dst)
        written.append(worker_dst)

    return written


def generate_synthetic_fixture(
    *, players: int = 120, seed: int = 42, build_sha: str = "a1b2c3d4"
) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    base_ts_ms = 1_760_000_000_000
    pepper = "synthetic-ci-pepper"
    events: list[dict[str, Any]] = []
    ftue_steps = [
        (0, "boot_title"),
        (1, "calibrate_controls"),
        (2, "metric_gym_move"),
        (3, "first_encounter_clear"),
        (4, "hub_save_complete"),
    ]
    step_keep_probs = [1.0, 0.94, 0.89, 0.82, 0.91]

    for p_idx in range(players):
        phash = pseudonymize_player(pepper, f"acct:bot-{p_idx:05d}")
        sid = f"s_bot_{seed}_{p_idx:05d}"
        seq = 0
        mono_ms = 0
        install_ts = base_ts_ms + p_idx * 60_000

        def make_ev(
            ev_name: str,
            payload: dict[str, Any],
            *,
            ts_ms: int,
            mono: int,
            trust: str = "c2s_attested",
            consent: str = "consented_analytics",
            prio: int = 1,
        ) -> dict[str, Any]:
            nonlocal seq
            ev_id = str(uuid.UUID(int=rng.getrandbits(128), version=4))
            rec = {
                "schema_version": SCHEMA_VERSION,
                "event_id": ev_id,
                "event_name": ev_name,
                "session_id": sid,
                "player_hash": phash,
                "event_seq": seq,
                "session_mono_ms": mono,
                "batch_sent_mono_ms": mono + 250,
                "client_ts_ms": ts_ms,
                "corrected_ts_ms": ts_ms,
                "build_sha": build_sha,
                "platform": "steamos_deck" if p_idx % 4 == 0 else "windows",
                "engine": "godot4",
                "ruleset_rev": "0.1.0",
                "consent_tier": consent,
                "source_trust": trust,
                "priority": prio,
                "payload": payload,
            }
            seq += 1
            return rec

        completed_ftue = True
        for step_idx, step_id in ftue_steps:
            if rng.random() > step_keep_probs[step_idx]:
                completed_ftue = False
                break
            dur = rng.randint(4000, 28000)
            mono_ms += dur
            events.append(
                make_ev(
                    "ftue.step.complete",
                    {
                        "step_id": step_id,
                        "step_index": step_idx,
                        "duration_ms": dur,
                        "input_device": "gamepad" if p_idx % 2 == 0 else "kb_mouse",
                        "assist_active": p_idx % 7 == 0,
                    },
                    ts_ms=install_ts + mono_ms,
                    mono=mono_ms,
                )
            )

        events.append(
            make_ev(
                "level.spatial.sample",
                {
                    "zone_id": "gym_01",
                    "kind": "traverse",
                    "x": 2.1,
                    "y": 0.0,
                    "z": 1.4,
                    "dwell_s": 14.0,
                    "tortuosity": 1.2,
                },
                ts_ms=install_ts + mono_ms + 1000,
                mono=mono_ms + 1000,
                prio=2,
            )
        )
        at_chokepoint = rng.random() < 0.45
        events.append(
            make_ev(
                "level.spatial.sample",
                {
                    "zone_id": "gym_01",
                    "kind": "death" if at_chokepoint else "traverse",
                    "x": 12.6,
                    "y": 4.2,
                    "z": -8.3,
                    "dwell_s": 4.5,
                    "tortuosity": 1.5,
                },
                ts_ms=install_ts + mono_ms + 5000,
                mono=mono_ms + 5000,
                prio=2,
            )
        )

        earned = float(rng.randint(180, 260))
        spent = round(earned * rng.uniform(0.94, 1.02), 2)
        spent = min(earned, spent)
        bal = round(earned - spent + rng.uniform(20.0, 90.0), 2)
        events.append(
            make_ev(
                "economy.ledger.mutation",
                {
                    "currency_id": "shards",
                    "flow_type": "faucet",
                    "amount": earned,
                    "balance_after": round(bal + spent, 2),
                    "reason_code": "encounter_reward",
                    "txn_uuid_v7": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                },
                ts_ms=install_ts + mono_ms + 8000,
                mono=mono_ms + 8000,
                trust="s2s_ledger",
                consent="strictly_necessary",
                prio=0,
            )
        )
        events.append(
            make_ev(
                "economy.ledger.mutation",
                {
                    "currency_id": "shards",
                    "flow_type": "sink",
                    "amount": spent,
                    "balance_after": bal,
                    "reason_code": "bench_upgrade",
                    "txn_uuid_v7": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                },
                ts_ms=install_ts + mono_ms + 9000,
                mono=mono_ms + 9000,
                trust="s2s_ledger",
                consent="strictly_necessary",
                prio=0,
            )
        )

        p50 = round(rng.uniform(7.5, 11.2), 2)
        p95 = round(p50 + rng.uniform(2.0, 3.8), 2)
        p99 = round(p95 + rng.uniform(0.8, 2.2), 2)
        events.append(
            make_ev(
                "perf.frame.window",
                {
                    "window_s": 20.0,
                    "frame_count": 1200,
                    "p50_ms": p50,
                    "p95_ms": p95,
                    "p99_ms": p99,
                    "hitch_gt_33ms": 0,
                },
                ts_ms=install_ts + mono_ms + 20000,
                mono=mono_ms + 20000,
                prio=2,
            )
        )

        variant = "treatment" if (p_idx % 2 == 1) else "control"
        pre_x = rng.gauss(25.0, 6.0)
        lift = 2.5 if variant == "treatment" else 0.0
        post_y = 0.85 * pre_x + lift + rng.gauss(0.0, 2.2)
        events.append(
            make_ev(
                "experiment.arm.outcome",
                {
                    "experiment_id": "onboarding_pacing_v1",
                    "variant": variant,
                    "expected_split": 0.5,
                    "pre_covariate_x": round(pre_x, 4),
                    "post_metric_y": round(post_y, 4),
                },
                ts_ms=install_ts + mono_ms + 25000,
                mono=mono_ms + 25000,
            )
        )

        active_days = rng.choice([0, 1, 3, 7, 14, 21, 32]) if completed_ftue else rng.choice([0, 1])
        churned = active_days < 14 and (p_idx % 3 == 0)
        end_ts = install_ts + active_days * 86_400_000 + 3_600_000
        events.append(
            make_ev(
                "session.end",
                {"churned": churned, "days_since_install": active_days},
                ts_ms=end_ts,
                mono=mono_ms + 30000,
                prio=0,
            )
        )

    return events


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="telemetry_pipeline.py",
        description="Studio zero-PII game telemetry collection, validation, erasure, and analytics CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Scaffold schemas, privacy manifest, client emitter, and collector")
    p_init.add_argument("--engine", choices=sorted(ENGINE_CLIENT_TARGETS), required=True)
    p_init.add_argument("--project-root", type=Path, default=Path("."))
    p_init.add_argument("--no-cloudflare-worker", action="store_true")

    p_serve = sub.add_parser("serve", help="Run local/playtest zero-PII HTTP telemetry collector")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8787)
    p_serve.add_argument("--data-dir", type=Path, default=Path("local-data/telemetry"))
    p_serve.add_argument("--jwt-secret", default=os.environ.get("TELEMETRY_JWT_SECRET", "dev-local-jwt-secret"))
    p_serve.add_argument("--kms-pepper", default=os.environ.get("TELEMETRY_KMS_PEPPER", "dev-local-pepper"))
    p_serve.add_argument("--ticket-secret", default=os.environ.get("TELEMETRY_TICKET_SECRET"))
    p_serve.add_argument("--require-signed-tickets", action="store_true")

    p_val = sub.add_parser("validate", help="Validate JSONL event file or directory against schema & zero-PII rules")
    p_val.add_argument("target", type=Path)
    p_val.add_argument("--allow-c2s-economy", action="store_true")

    p_tomb = sub.add_parser("tombstone", help="Record GDPR/COPPA erasure tombstone and compact partitions")
    p_tomb.add_argument("--data-dir", type=Path, required=True)
    p_tomb.add_argument("--player-hash")
    p_tomb.add_argument("--reason", default="gdpr_art17")
    p_tomb.add_argument("--prune-older-than-days", type=int)

    p_sim = sub.add_parser("simulate", help="Generate deterministic synthetic PII-free telemetry JSONL")
    p_sim.add_argument("--output", type=Path, required=True)
    p_sim.add_argument("--players", type=int, default=120)
    p_sim.add_argument("--seed", type=int, default=42)

    p_ana = sub.add_parser("analyze", help="Run funnels, 3D heatmaps, survival, MV=PQ, CUPED/mSPRT, and guardrails")
    p_ana.add_argument("target", type=Path)
    p_ana.add_argument("--cell-size-m", type=float, default=2.0)
    p_ana.add_argument("--emit-duckdb-sql", action="store_true")
    p_ana.add_argument("--enforce-guardrails", action="store_true")

    p_priv = sub.add_parser("verify-privacy", help="Verify privacy_manifest.json compliance gates")
    p_priv.add_argument(
        "--manifest",
        type=Path,
        default=Path("game/telemetry/privacy_manifest.json"),
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "init":
        written = scaffold_workspace(
            args.project_root.resolve(),
            engine=args.engine,
            include_cloudflare_collector=not args.no_cloudflare_worker,
        )
        print(json.dumps({"scaffolded": [str(p) for p in written]}, indent=2))
        return 0

    if args.command == "serve":
        srv = TelemetryCollectorServer(
            (args.host, args.port),
            data_dir=args.data_dir.resolve(),
            jwt_secret=args.jwt_secret,
            kms_pepper=args.kms_pepper,
            ticket_secret=args.ticket_secret,
            require_signed_tickets=args.require_signed_tickets,
        )
        host, port = srv.server_address[:2]
        print(f"Telemetry collector listening on http://{host}:{port} -> {args.data_dir.resolve()}")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
        return 0

    if args.command == "validate":
        rows = iter_jsonl_events(args.target)
        if not rows:
            print(f"{args.target}: no JSONL events found", file=sys.stderr)
            return 1
        failures: list[str] = []
        for path, line_no, parsed, parse_err in rows:
            if parse_err:
                failures.append(f"{path}:{line_no}: {parse_err}")
                continue
            errs = validate_event(parsed, require_s2s_economy=not args.allow_c2s_economy)
            for err in errs:
                failures.append(f"{path}:{line_no}: {err}")
        if failures:
            for item in failures[:50]:
                print(item, file=sys.stderr)
            return 1
        print(f"Validated {len(rows)} telemetry events with 0 schema or PII errors")
        return 0

    if args.command == "tombstone":
        summary = apply_tombstone_and_compact(
            args.data_dir.resolve(),
            player_hash=args.player_hash,
            reason=args.reason,
            prune_older_than_days=args.prune_older_than_days,
        )
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0

    if args.command == "simulate":
        events = generate_synthetic_fixture(players=args.players, seed=args.seed)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            "\n".join(json.dumps(ev, sort_keys=True) for ev in events) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {len(events)} synthetic events to {args.output}")
        return 0

    if args.command == "analyze":
        if args.emit_duckdb_sql:
            print(generate_duckdb_sql(str(args.target)))
            return 0
        rows = iter_jsonl_events(args.target)
        valid_events = [parsed for _, _, parsed, err in rows if err is None and isinstance(parsed, dict)]
        q_count = 0
        if args.target.is_dir() and (args.target / "quarantine").is_dir():
            for qf in (args.target / "quarantine").rglob("*.jsonl"):
                q_count += sum(1 for ln in qf.read_text(encoding="utf-8").splitlines() if ln.strip())
        report = analyze_events(valid_events, cell_size_m=args.cell_size_m, quarantine_count=q_count)
        print(json.dumps(report, indent=2, sort_keys=True))
        if args.enforce_guardrails and report["canary_guardrails"]["verdict"] != "PROMOTE":
            return 2
        return 0

    if args.command == "verify-privacy":
        errs = verify_privacy_manifest(args.manifest)
        if errs:
            for e in errs:
                print(e, file=sys.stderr)
            return 1
        print(f"Privacy manifest verified: {args.manifest}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
