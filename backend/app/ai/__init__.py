"""Person 2 AI trust layer.

``run_ai_review`` is the single entry point Person 1 calls from ``POST /scan``.
It always returns schema-valid, syntax-checked results: the deterministic
engine runs first, and an optional OpenAI structured-output pass adds extra
findings on top. If the model is unavailable, slow, or malformed, the
deterministic result is returned unchanged (``MOCK_AI=true`` forces this).
"""

from __future__ import annotations

import asyncio
import logging
import os

from pydantic import BaseModel

from app.ai.autofix_synth import ensure_valid_fix, make_unified_diff
from app.ai.edge_case_gen import (
    MINIMUM_EDGE_CASES,
    build_context,
    ensure_contract,
    generate_edge_cases,
)
from app.ai.logic_reviewer import review_logic
from app.schemas import EdgeCase, Finding

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-4o-mini"

_SYSTEM_PROMPT = """You review redacted source code for a pre-launch safety scan.
Report only real defects from these five failure modes: empty state,
null/zero/negative values, network drop or timeout, duplicate submits, and
race conditions. Rules:
- category must be LOGIC or EDGE_CASE.
- plain_english_impact: 1-2 short sentences, no jargon, written for a
  non-technical founder.
- fixed_code must be a self-contained, syntactically valid patch for the
  submitted language and must not change unrelated behaviour.
- edge_cases must contain at least 20 items spread across EMPTY, NULL_ZERO,
  NETWORK_DROP, DOUBLE_CLICK and AUTH_INPUT.
"""


class AIReviewPayload(BaseModel):
    """Structured-output envelope: strict JSON, no markdown prose."""

    findings: list[Finding]
    edge_cases: list[EdgeCase]


def mock_mode() -> bool:
    return os.getenv("MOCK_AI", "").strip().lower() in {"1", "true", "yes", "on"}


def llm_enabled() -> bool:
    return not mock_mode() and bool(os.getenv("OPENAI_API_KEY", "").strip())


def _llm_review(code: str, language: str, filename: str) -> AIReviewPayload | None:
    if not llm_enabled():
        return None
    try:
        from openai import OpenAI

        client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        response = client.chat.completions.parse(
            model=os.getenv("OPENAI_MODEL", DEFAULT_MODEL),
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"filename: {filename}\nlanguage: {language}\n\n{code}",
                },
            ],
            response_format=AIReviewPayload,
            temperature=0,
        )
        payload = response.choices[0].message.parsed
    except Exception as error:  # network, quota, refusal, malformed JSON
        logger.warning("LLM review unavailable, using deterministic engine: %s", error)
        return None
    return payload


def normalize_finding(finding: Finding, language: str, filename: str) -> Finding:
    """Repair an externally produced finding so it is always shippable."""
    fixed_code = ensure_valid_fix(finding.fixed_code, language)
    diff = finding.unified_diff.strip() or make_unified_diff(
        finding.original_code, fixed_code, filename
    )
    return finding.model_copy(
        update={
            "file": finding.file or filename,
            "category": "LOGIC" if finding.category == "SECURITY" else finding.category,
            "line": max(1, finding.line),
            "fixed_code": fixed_code,
            "unified_diff": diff,
        }
    )


def _merge_findings(
    primary: list[Finding], extra: list[Finding], language: str, filename: str
) -> list[Finding]:
    merged = list(primary)
    seen = {(item.title.strip().lower(), item.line) for item in primary}
    seen_ids = {item.id for item in primary}
    for finding in extra:
        key = (finding.title.strip().lower(), finding.line)
        if key in seen or finding.id in seen_ids:
            continue
        seen.add(key)
        seen_ids.add(finding.id)
        merged.append(normalize_finding(finding, language, filename))
    return sorted(merged, key=lambda item: (item.line, item.id))


def run_ai_review(
    code: str, language: str, filename: str
) -> tuple[list[Finding], list[EdgeCase]]:
    """Return ``(findings, edge_cases)`` for a single snippet."""
    findings = review_logic(code, language, filename)
    edge_cases = generate_edge_cases(code, language, filename)

    payload = _llm_review(code, language, filename)
    if payload is not None:
        findings = _merge_findings(findings, payload.findings, language, filename)
        edge_cases = ensure_contract(
            list(payload.edge_cases) + edge_cases,
            build_context(code, filename),
            minimum=MINIMUM_EDGE_CASES,
        )

    return findings, edge_cases


async def run_ai_review_async(
    code: str, language: str, filename: str
) -> tuple[list[Finding], list[EdgeCase]]:
    """Async wrapper so FastAPI can await the CPU/network work off-loop."""
    return await asyncio.to_thread(run_ai_review, code, language, filename)


__all__ = [
    "AIReviewPayload",
    "llm_enabled",
    "mock_mode",
    "normalize_finding",
    "run_ai_review",
    "run_ai_review_async",
]
