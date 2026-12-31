"""Locked data contract shared by the API gateway, AI engine and UI.

These models are the single source of truth for the JSON returned by
``POST /scan`` and consumed by the Next.js frontend (``types/scan.ts``).
"""

from typing import Literal

from pydantic import BaseModel, Field

ReadinessStatus = Literal["RED", "YELLOW", "GREEN"]
FindingCategory = Literal["SECURITY", "LOGIC", "EDGE_CASE"]
Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
EdgeCaseGroup = Literal[
    "EMPTY", "NULL_ZERO", "NETWORK_DROP", "DOUBLE_CLICK", "AUTH_INPUT"
]


class Finding(BaseModel):
    id: str
    category: FindingCategory
    severity: Severity
    file: str
    line: int = Field(ge=1)
    title: str
    plain_english_impact: str
    original_code: str
    fixed_code: str
    unified_diff: str


class EdgeCase(BaseModel):
    id: str
    group: EdgeCaseGroup
    scenario: str
    expected_behavior: str


class ScanRequest(BaseModel):
    code: str
    language: Literal["ts", "js", "py"]
    filename: str = "snippet.ts"
    pr_url: str | None = None


class SummaryCounts(BaseModel):
    security: int = 0
    logic: int = 0
    edge_cases: int = 0
    critical: int = 0


class ScanResponse(BaseModel):
    scan_id: str
    status: ReadinessStatus
    summary_counts: SummaryCounts
    findings: list[Finding]
    edge_cases: list[EdgeCase]
