"""Day-1 verification and quality gate for Person 2's AI trust layer."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.ai import (
    AIReviewPayload,
    llm_enabled,
    normalize_finding,
    run_ai_review,
)
from app.ai.autofix_synth import SUPPORTED_RULES, synthesize_fix
from app.ai.edge_case_gen import (
    GROUPS,
    build_context,
    ensure_contract,
    generate_edge_cases,
)
from app.ai.logic_reviewer import detect_issues, review_logic
from app.ai.validators import validate_syntax
from app.schemas import EdgeCase, Finding, ScanResponse, SummaryCounts

FILENAME = "checkout_double_charge.ts"
SAMPLE_CODE = (Path(__file__).parent / "samples" / FILENAME).read_text(encoding="utf-8")

JARGON = re.compile(
    r"idempot|async|await|promise|fetch|setstate|race condition|nan|null|undefined|"
    r"===|=>|\w+\(",
    re.IGNORECASE,
)

PY_SAMPLE = """\
import requests


def calculate_total(items):
    return sum(item["price"] for item in items)


def handle_pay(cart, quantity):
    total = calculate_total(cart) / quantity
    response = requests.post("/api/checkout", json={"total": total})
    return response.json()
"""


@pytest.fixture(autouse=True)
def _offline_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the suite hermetic: no test may reach the OpenAI API by accident."""
    monkeypatch.setenv("MOCK_AI", "true")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


@pytest.fixture(scope="module")
def sample_findings() -> list[Finding]:
    return review_logic(SAMPLE_CODE, "ts", FILENAME)


def _double_charge(finding: Finding) -> bool:
    return "double charge" in finding.title.lower()


def test_detects_duplicate_click_double_charge(sample_findings: list[Finding]) -> None:
    matches = [item for item in sample_findings if item.severity == "CRITICAL" and _double_charge(item)]
    assert matches, f"no double-charge finding in {[f.title for f in sample_findings]}"

    finding = matches[0]
    assert finding.category == "LOGIC"
    assert finding.file == FILENAME
    assert 1 <= finding.line <= len(SAMPLE_CODE.splitlines())
    assert "Pay" in finding.plain_english_impact or "pay" in finding.plain_english_impact


def test_every_impact_is_plain_english(sample_findings: list[Finding]) -> None:
    for finding in sample_findings:
        impact = finding.plain_english_impact.strip()
        assert impact, finding.id
        assert len(re.findall(r"[.!?](\s|$)", impact)) <= 2, impact
        assert not JARGON.search(impact), impact
        assert len(impact.split()) <= 40, impact


def test_all_five_failure_modes_are_covered() -> None:
    rules = {hit.rule for hit in detect_issues(SAMPLE_CODE, "ts")}
    assert {
        "empty_reduce",
        "divide_by_zero",
        "network_fetch",
        "duplicate_submit",
        "race_async_state",
    } <= rules


def test_every_fix_is_syntax_valid_with_non_empty_diff(sample_findings: list[Finding]) -> None:
    assert sample_findings
    for finding in sample_findings:
        valid, error = validate_syntax(finding.fixed_code, "ts")
        assert valid, f"{finding.id}: {error}"
        assert finding.original_code.strip()
        assert finding.fixed_code.strip() != finding.original_code.strip()
        assert finding.unified_diff.startswith(f"--- a/{FILENAME}")
        assert finding.unified_diff.startswith("--- a/") and "@@" in finding.unified_diff


def test_double_charge_fix_locks_submission(sample_findings: list[Finding]) -> None:
    finding = next(item for item in sample_findings if _double_charge(item))
    assert "isSubmitting" in finding.fixed_code
    assert "idempotencyKey" in finding.fixed_code
    assert "finally" in finding.fixed_code


def test_edge_cases_meet_contract() -> None:
    cases = generate_edge_cases(SAMPLE_CODE, "ts", FILENAME)
    assert len(cases) >= 20
    assert {case.group for case in cases} == set(GROUPS)
    assert len({case.id for case in cases}) == len(cases)
    assert len({case.scenario for case in cases}) == len(cases)
    assert all(case.expected_behavior.strip() for case in cases)
    assert any("cart" in case.scenario.lower() for case in cases)


def test_edge_case_padding_backfills_missing_groups() -> None:
    thin = EdgeCase(
        id="only-empty",
        group="EMPTY",
        scenario="The cart is empty",
        expected_behavior="Show a warning.",
    )
    padded = ensure_contract([thin, thin], build_context(SAMPLE_CODE, FILENAME))
    assert len(padded) >= 20
    assert {case.group for case in padded} == set(GROUPS)
    assert len({case.scenario for case in padded}) == len(padded)


def test_outputs_validate_against_locked_schema() -> None:
    findings, cases = run_ai_review(SAMPLE_CODE, "ts", FILENAME)
    assert findings and cases
    for finding in findings:
        assert Finding.model_validate(finding.model_dump()) == finding
        assert Finding.model_validate_json(finding.model_dump_json()) == finding
        assert finding.category in {"LOGIC", "EDGE_CASE"}
        assert finding.severity in {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
    for case in cases:
        assert EdgeCase.model_validate(case.model_dump()) == case
        assert case.group in GROUPS


def test_python_language_path_produces_valid_fixes() -> None:
    findings, cases = run_ai_review(PY_SAMPLE, "py", "checkout.py")
    assert findings
    for finding in findings:
        valid, error = validate_syntax(finding.fixed_code, "py")
        assert valid, f"{finding.id}: {error}"
    assert len(cases) >= 20
    assert {case.group for case in cases} == set(GROUPS)


@pytest.mark.parametrize(
    ("language", "code", "expected"),
    [
        ("py", "def f():\n    return 1\n", True),
        ("py", "def f(:\n    pass\n", False),
        ("ts", "export const total: number = 1;\n", True),
        ("ts", "export const total: number = ;\n", False),
        ("js", "export const total = 1;\n", True),
        ("js", "export const total = ;\n", False),
    ],
)
def test_validator_gate(language: str, code: str, expected: bool) -> None:
    valid, error = validate_syntax(code, language)
    assert valid is expected
    assert (error is None) is expected


def test_invalid_generated_fix_is_repaired() -> None:
    broken = Finding(
        id="llm-broken",
        category="LOGIC",
        severity="HIGH",
        file=FILENAME,
        line=7,
        title="Broken fix",
        plain_english_impact="The fix does not compile.",
        original_code="const total = price / quantity;",
        fixed_code="export const broken = ;",
        unified_diff="",
    )
    repaired = normalize_finding(broken, "ts", FILENAME)
    valid, error = validate_syntax(repaired.fixed_code, "ts")
    assert valid, error
    assert repaired.unified_diff.strip()


def test_llm_payload_merges_without_duplicates_and_repairs_fixes(monkeypatch: pytest.MonkeyPatch) -> None:
    findings, _cases = run_ai_review(SAMPLE_CODE, "ts", FILENAME)
    duplicate = findings[0].model_copy(update={"id": "llm-duplicate"})
    extra = Finding(
        id="llm-extra",
        category="LOGIC",
        severity="HIGH",
        file=FILENAME,
        line=11,
        title="Unchecked response status",
        plain_english_impact="A failed server reply looks like a successful order.",
        original_code="const receipt = await response.json();",
        fixed_code="export const broken = ;",
        unified_diff="",
    )
    payload = AIReviewPayload(findings=[duplicate, extra], edge_cases=[])
    monkeypatch.setattr("app.ai._llm_review", lambda *args, **kwargs: payload)

    merged, cases = run_ai_review(SAMPLE_CODE, "ts", FILENAME)
    ids = [item.id for item in merged]
    assert len(ids) == len(set(ids))
    assert "llm-extra" in ids
    assert "llm-duplicate" not in ids
    repaired = next(item for item in merged if item.id == "llm-extra")
    assert validate_syntax(repaired.fixed_code, "ts")[0]
    assert len(cases) >= 20
    assert {case.group for case in cases} == set(GROUPS)


def test_offline_mode_is_default_and_never_needs_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("MOCK_AI", raising=False)
    assert llm_enabled() is False

    findings, cases = run_ai_review(SAMPLE_CODE, "ts", FILENAME)
    assert findings
    assert len(cases) >= 20


def test_mock_mode_disables_llm_even_with_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOCK_AI", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    assert llm_enabled() is False


RULE_SNIPPETS = {
    "empty_reduce": "function total(items) { return items.reduce((a, b) => a + b, 0); }",
    "empty_index": "function first(items) { return items[0]; }",
    "empty_map": "function render(items) { return items.map((item) => item.name); }",
    "divide_by_zero": "function avg(total, count) { return total / count; }",
    "nan_number": "function parse(raw) { return Number(raw); }",
    "negative_quantity": "function total(price, quantity) { return price * quantity; }",
    "network_fetch": "async function load() { const r = await fetch('/api'); return r.json(); }",
    "network_timeout": (
        "async function load() { try { const r = await fetch('/api'); return r.json(); } "
        "catch (error) { return null; } }"
    ),
    "duplicate_submit": "async function handlePay(cart) { await fetch('/api/pay', { method: 'POST' }); }",
    "race_async_state": (
        "function useThing(setX) { async function load() { "
        "const d = await fetch('/api'); setX(d); } load(); }"
    ),
    "race_timer": "function refresh() { setTimeout(() => doThing(), 300); }",
}


def _is_rule(finding: Finding, rule: str) -> bool:
    return finding.id.startswith(f"logic-{rule}-")


@pytest.mark.parametrize("rule", sorted(RULE_SNIPPETS))
def test_each_rule_is_detected_with_a_valid_fix(rule: str) -> None:
    snippet = RULE_SNIPPETS[rule]
    rules = {hit.rule for hit in detect_issues(snippet, "ts")}
    assert rule in rules, f"{rule} not detected, got {rules}"

    findings = [item for item in review_logic(snippet, "ts", "snippet.ts") if _is_rule(item, rule)]
    assert findings, rule
    for finding in findings:
        valid, error = validate_syntax(finding.fixed_code, "ts")
        assert valid, f"{rule}: {error}"
        assert finding.unified_diff.strip()


@pytest.mark.parametrize("rule", SUPPORTED_RULES)
@pytest.mark.parametrize("language", ["ts", "js", "py"])
def test_fix_templates_are_syntax_valid(rule: str, language: str) -> None:
    fixed, attempts = synthesize_fix(rule, language)
    assert attempts == 1
    valid, error = validate_syntax(fixed, language)
    assert valid, f"{rule}/{language}: {error}"


def test_scan_response_round_trips_through_gateway_schema() -> None:
    findings, cases = run_ai_review(SAMPLE_CODE, "ts", FILENAME)
    response = ScanResponse(
        scan_id="scan-1",
        status="RED",
        summary_counts=SummaryCounts(
            logic=len(findings),
            edge_cases=len(cases),
            critical=sum(1 for item in findings if item.severity == "CRITICAL"),
        ),
        findings=findings,
        edge_cases=cases,
    )
    assert ScanResponse.model_validate_json(response.model_dump_json()) == response
    assert response.summary_counts.edge_cases >= 20
