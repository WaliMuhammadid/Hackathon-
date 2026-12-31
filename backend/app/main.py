"""FastAPI gateway.

Owned by Person 1 (Ameer Hussain). `/health` and `/scan` are wired to the AI
engine so the frontend can integrate today; `redactor.py`, `hunter.py`,
`gate.py` and `/webhook/github` plug into this file.
"""

from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai import run_ai_review
from app.schemas import Finding, ReadinessStatus, ScanRequest, ScanResponse, SummaryCounts

app = FastAPI(title="Production-Safe Vibe Code Reviewer", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _readiness(findings: list[Finding]) -> ReadinessStatus:
    """Placeholder until gate.py owns the readiness decision."""
    severities = {finding.severity for finding in findings}
    if "CRITICAL" in severities:
        return "RED"
    if severities & {"HIGH", "MEDIUM"}:
        return "YELLOW"
    return "GREEN"


@app.post("/scan", response_model=ScanResponse)
def scan(request: ScanRequest) -> ScanResponse:
    findings, edge_cases = run_ai_review(
        request.code, request.language, request.filename
    )
    return ScanResponse(
        scan_id=uuid4().hex,
        status=_readiness(findings),
        summary_counts=SummaryCounts(
            security=sum(1 for item in findings if item.category == "SECURITY"),
            logic=sum(1 for item in findings if item.category == "LOGIC"),
            edge_cases=len(edge_cases),
            critical=sum(1 for item in findings if item.severity == "CRITICAL"),
        ),
        findings=findings,
        edge_cases=edge_cases,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
