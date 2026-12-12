"""Bộ test kiểm tra các trường hợp biên (hidden-test scenarios) cho CP2, CP3, CP4 và Bonus B2."""

import json
import pytest

from lab.bundle import compute_digest
from lab.drift import drift_level, psi
from lab.gate import QUALITY_CHECKS, REQUIRED_METRICS, decide
from lab.release import AUDIT_FIELDS, decide_and_record
from test_public import BUNDLE, FakeBundle, FakeRegistry


# ---------- CP2: digest edge cases ----------
def test_digest_nested_key_order_independence():
    b1 = {
        "prompt": "Trả về JSON",
        "model": "logix-mini",
        "params": {"max_tokens": 256, "temperature": 0.2},
        "tools": [{"parameters": {"b": "int", "a": "str"}, "name": "t1"}],
    }
    b2 = {
        "model": "logix-mini",
        "params": {"temperature": 0.2, "max_tokens": 256},
        "tools": [{"name": "t1", "parameters": {"a": "str", "b": "int"}}],
        "prompt": "Trả về JSON",
        "commit_message": "khác commit message",
        "name": "tên khác",
    }
    assert compute_digest(b1) == compute_digest(b2)


def test_digest_only_uses_present_pinned_fields():
    without_tools = {"model": "logix-mini", "prompt": "hi"}
    with_empty_tools = {"model": "logix-mini", "prompt": "hi", "tools": []}
    assert compute_digest(without_tools) != compute_digest(with_empty_tools)


@pytest.mark.parametrize("field,new_val", [
    ("model", "logix-pro"),
    ("prompt", "Trả về JSON khác"),
    ("params", {"temperature": 0.2, "max_tokens": 257}),
    ("tools", [{"name": "lookup_order", "parameters": {"orderId": "string"}}]),
])
def test_digest_sensitive_to_every_pinned_field(field, new_val):
    modified = json.loads(json.dumps(BUNDLE))
    modified[field] = new_val
    assert compute_digest(modified) != compute_digest(BUNDLE)


# ---------- CP3: gate edge cases ----------
@pytest.mark.parametrize("missing_key", REQUIRED_METRICS)
def test_gate_inconclusive_on_missing_or_none_metric(policy, metrics, missing_key):
    cand_none = metrics(**{missing_key: None})
    assert decide(metrics(), cand_none, policy)["decision"] == "INCONCLUSIVE"

    base_missing = metrics()
    del base_missing[missing_key]
    assert decide(base_missing, metrics(), policy)["decision"] == "INCONCLUSIVE"


def test_gate_inconclusive_on_baseline_insufficient_evidence(policy, metrics):
    assert decide(metrics(n=14), metrics(), policy)["decision"] == "INCONCLUSIVE"
    assert decide(metrics(judge_coverage=0.89), metrics(), policy)["decision"] == "INCONCLUSIVE"
    assert decide(metrics(p95_latency_ms=0), metrics(), policy)["decision"] == "INCONCLUSIVE"
    assert decide(metrics(cost_per_item_usd=0.0), metrics(), policy)["decision"] == "INCONCLUSIVE"


def test_gate_inconclusive_takes_priority_over_fail(policy, metrics):
    # Candidate vừa vi phạm chất lượng nặng vừa thiếu mẫu -> phải INCONCLUSIVE, không phải FAIL
    g = decide(metrics(), metrics(n=10, json_valid_rate=0.2, tool_error_rate=0.8, score=0.1), policy)
    assert g["decision"] == "INCONCLUSIVE"
    assert g["checks"] == []


def test_gate_exact_threshold_boundaries_pass(policy, metrics):
    base = metrics(score=0.80, p95_latency_ms=1000.0, cost_per_item_usd=0.001)
    # 0.80 - 0.78 trong IEEE-754 là 0.020000000000000018 -> phải PASS nhờ EPS trong check()
    cand = metrics(
        n=15,
        judge_coverage=0.9,
        json_valid_rate=0.95,
        tool_error_rate=0.05,
        score=0.78,
        p95_latency_ms=1300.0,
        cost_per_item_usd=0.002,
    )
    g = decide(base, cand, policy)
    assert g["decision"] == "PASS"
    assert g["reasons"] == []


def test_gate_relative_score_drop_fails_even_when_high_score(policy, metrics):
    g = decide(metrics(score=0.95), metrics(score=0.92), policy)
    assert g["decision"] == "FAIL"
    assert len(g["checks"]) == 5
    assert len(g["reasons"]) == 1
    assert "score_drop" in g["reasons"][0]


def test_gate_evaluates_all_five_checks_without_short_circuit(policy, metrics):
    cand = metrics(
        json_valid_rate=0.80,
        tool_error_rate=0.20,
        score=0.50,
        p95_latency_ms=2000.0,
        cost_per_item_usd=0.001,
    )
    g = decide(metrics(), cand, policy)
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"]] == list(QUALITY_CHECKS)
    assert all(not c["ok"] for c in g["checks"])
    assert len(g["reasons"]) == 5


# ---------- CP4: release edge cases ----------
def test_release_inconclusive_pauses_and_keeps_production(tmp_path, policy):
    reg = FakeRegistry()
    audit_file = tmp_path / "audit.jsonl"
    rec = decide_and_record(
        release_id="rel-pause",
        gate_result={"decision": "INCONCLUSIVE"},
        candidate=FakeBundle(),
        baseline_entry=reg.by_label(),
        registry=reg,
        audit_path=audit_file,
        policy=policy,
        dataset_version="ds-1",
        evidence={"gate": "g.json"},
        actor="tester",
    )
    assert rec["action"] == "paused"
    assert rec["production_version_after"] == 1
    assert reg.labels["production"] == 1
    assert tuple(rec.keys()) == AUDIT_FIELDS


def test_release_valid_override_promotes_on_fail_and_inconclusive(tmp_path, policy):
    reg = FakeRegistry()
    audit_file = tmp_path / "audit.jsonl"
    ov = {"name": "emergency-promotion-v1", "reason": "Hotfix theo yêu cầu vận hành", "ticket": "INC-101"}
    rec = decide_and_record(
        release_id="rel-ov",
        gate_result={"decision": "FAIL"},
        candidate=FakeBundle(),
        baseline_entry=reg.by_label(),
        registry=reg,
        audit_path=audit_file,
        policy=policy,
        dataset_version="ds-1",
        evidence={},
        actor="tester",
        override=ov,
    )
    assert rec["action"] == "override-promoted"
    assert rec["override"] == ov
    assert rec["production_version_after"] == 2
    assert reg.labels["production"] == 2


@pytest.mark.parametrize("bad_override", [
    {"name": "unknown-override", "reason": "gấp", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "   ", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "gấp", "ticket": "   "},
    {"name": "emergency-promotion-v1", "reason": None, "ticket": "INC-1"},
])
def test_release_invalid_override_raises_without_audit_or_promotion(tmp_path, policy, bad_override):
    reg = FakeRegistry()
    audit_file = tmp_path / "audit.jsonl"
    with pytest.raises(ValueError):
        decide_and_record(
            release_id="rel-bad",
            gate_result={"decision": "FAIL"},
            candidate=FakeBundle(),
            baseline_entry=reg.by_label(),
            registry=reg,
            audit_path=audit_file,
            policy=policy,
            dataset_version="ds-1",
            evidence={},
            actor="tester",
            override=bad_override,
        )
    assert reg.labels["production"] == 1
    assert not audit_file.exists()


# ---------- Bonus B2: drift PSI edge cases ----------
def test_psi_zero_for_identical_distributions():
    dist = {"giao_tre": 0.4, "hang_hong": 0.3, "sai_dia_chi": 0.2, "hoan_tien": 0.1, "khac": 0.0}
    assert psi(dist, dist) == pytest.approx(0.0, abs=1e-12)
    assert drift_level(psi(dist, dist)) == "stable"


def test_psi_handles_missing_categories_and_symmetry():
    e = {"giao_tre": 0.7, "hang_hong": 0.3}
    a = {"giao_tre": 0.2, "hoan_tien": 0.8}
    val = psi(e, a)
    assert val > 0.2
    assert drift_level(val) == "drift"
    assert val == pytest.approx(psi(a, e), rel=1e-12)
