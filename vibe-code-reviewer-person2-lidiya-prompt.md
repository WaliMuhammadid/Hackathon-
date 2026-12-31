# Person 2 (Lidiya) Build Prompt — Production-Safe Vibe Code Reviewer

> **Repository:** `https://github.com/WaliMuhammadid/Hackathon-` (Greenfield / Not started yet)  
> **Role:** Person 2 (Lidiya) — AI Logic, Edge-Case & Auto-Fix Engine (`backend/app/ai/`)  
> **Team Integration:**  
> - **Person 1 (Ameer Hussain):** FastAPI gateway (`/health`, `/scan`, `/webhook/github`), secret redactor (`redactor.py`), deterministic security hunter (`hunter.py`), readiness gate (`gate.py`)  
> - **Person 3 (Wali Mohammed):** Next.js 14+ App Router + TypeScript + Tailwind UI (`types/scan.ts`)

---

## Copy-Paste Agent Prompt

```text
You are an expert Python & AI systems engineer helping Lidiya (Person 2) build her part of the "Production-Safe Vibe Code Reviewer" in an empty/greenfield repository:
Repository: https://github.com/WaliMuhammadid/Hackathon-

Note: Nothing has been started in this repo yet. You are scaffolding the Python backend foundation for Lidiya (Person 2) so she can build, run, and test her AI engine standalone right now, while keeping clean boundaries for Ameer Hussain (Person 1 — FastAPI gateway, secret redactor, security hunter, readiness gate) and Wali Mohammed (Person 3 — Next.js + Tailwind UI).

---

### Step 1: Scaffold the Project Layout
Create this exact structure (leave clean placeholders or omit Person 1's files so there are no merge conflicts, except for the shared `schemas.py` contract):

backend/
├── requirements.txt
├── .env.example
├── app/
│   ├── __init__.py
│   ├── schemas.py              # Locked Pydantic v2 contract shared with Person 1 & Person 3
│   └── ai/
│       ├── __init__.py         # Exposes run_ai_review(code, language, filename)
│       ├── logic_reviewer.py   # Analyzes redacted code across 5 mandatory failure modes
│       ├── edge_case_gen.py    # Generates >= 20 structured EdgeCase items across 5 groups
│       ├── autofix_synth.py    # Produces original_code, fixed_code, unified_diff per finding
│       └── validators.py       # Syntax/AST check (ast.parse for Python; JS/TS syntax check)
└── tests/
    ├── __init__.py
    ├── samples/
    │   └── checkout_double_charge.ts   # Day-1 buggy vibe-code sample
    └── test_person2_ai.py              # Day-1 verification & quality gate tests

---

### Step 2: Shared Locked Data Contract (`backend/app/schemas.py`)
Implement these exact Pydantic v2 models so they match Wali Mohammed's TypeScript interfaces (`types/scan.ts`) and Ameer Hussain's FastAPI `/scan` endpoint:

- `ReadinessStatus`: `Literal['RED', 'YELLOW', 'GREEN']`
- `FindingCategory`: `Literal['SECURITY', 'LOGIC', 'EDGE_CASE']`
- `Severity`: `Literal['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']`
- `EdgeCaseGroup`: `Literal['EMPTY', 'NULL_ZERO', 'NETWORK_DROP', 'DOUBLE_CLICK', 'AUTH_INPUT']`
- `Finding`:
  - `id: str`
  - `category: FindingCategory` (Person 2 emits `'LOGIC'` or `'EDGE_CASE'`)
  - `severity: Severity`
  - `file: str`
  - `line: int`
  - `title: str` (e.g., `"Duplicate-click double charge"`)
  - `plain_english_impact: str` (1–2 short sentences, zero jargon, understandable by a non-technical founder)
  - `original_code: str`
  - `fixed_code: str`
  - `unified_diff: str`
- `EdgeCase`:
  - `id: str`
  - `group: EdgeCaseGroup`
  - `scenario: str` (e.g., `"User clicks Pay twice within 300ms"`)
  - `expected_behavior: str`
- `ScanRequest`:
  - `code: str`
  - `language: Literal['ts', 'js', 'py']`
  - `filename: str = "snippet.ts"`
  - `pr_url: str | None = None`
- `SummaryCounts`:
  - `security: int = 0`
  - `logic: int = 0`
  - `edge_cases: int = 0`
  - `critical: int = 0`
- `ScanResponse`:
  - `scan_id: str`
  - `status: ReadinessStatus`
  - `summary_counts: SummaryCounts`
  - `findings: list[Finding]`
  - `edge_cases: list[EdgeCase]`

---

### Step 3: Build Person 2's AI Trust Layer (`backend/app/ai/`)

Use the `openai` Python SDK with **Strict JSON Schema Mode / Structured Outputs** (`response_format` with `strict: true` or Pydantic parsing) so FastAPI and TypeScript never fail on markdown-wrapped LLM prose. Also support a deterministic offline/mock mode (`MOCK_AI=true` or when `OPENAI_API_KEY` is unset) so unit tests run reliably without burning API credits.

#### 1. `logic_reviewer.py` — Five Mandatory Failure Modes
Analyze `(code: str, language: str, filename: str)` across all 5 failure modes:
1. **Empty State**: Empty arrays `[]`, empty strings `""`, missing fallback UI, or 0-length guards.
   - *Example impact:* `"Submitting an empty cart crashes the total calculation instead of showing a warning."`
2. **Null / 0 / Negative**: Division by zero, negative quantities/prices, missing nullish checks.
   - *Example impact:* `"Entering -1 quantity credits the user's balance instead of blocking checkout."`
3. **Network Drop / Timeout**: `fetch`/API calls without `try/catch`, timeout, or retry/abort handling.
   - *Example impact:* `"If the user's internet drops mid-payment, the spinner hangs forever."`
4. **Duplicate Requests**: Submit/Pay handlers missing loading lock, debounce, or idempotency key.
   - *Example impact:* `"Double-clicking the Pay button can charge the customer twice."`
5. **Race Conditions**: Async state updates overwriting newer data or stale closures.
   - *Example impact:* `"Rapidly switching tabs can display another item's price."`

**Zero-Jargon Rule:** Every `plain_english_impact` must be 1–2 short sentences understandable by a non-technical founder.

#### 2. `edge_case_gen.py` — 20+ Edge-Case Suite Contract
- Emit **at least 20 distinct `EdgeCase` objects** per scan, distributed across all 5 groups: `EMPTY`, `NULL_ZERO`, `NETWORK_DROP`, `DOUBLE_CLICK`, and `AUTH_INPUT`.
- Each item must have a unique `id`, a concrete `scenario` tailored to the submitted code, and a clear `expected_behavior`.
- Include a defensive validation/padding guard so it never returns fewer than 20 items or skips any of the 5 groups.

#### 3. `validators.py` — Syntax / AST Validation Gate
- Implement `validate_syntax(code: str, language: str) -> tuple[bool, str | None]`:
  - **Python (`py`)**: Validate with `ast.parse(code)`. Return `(True, None)` on success or `(False, str(SyntaxError))` on failure.
  - **JS / TS (`js`, `ts`)**: Validate syntax using `node --check` (or `esprima` / TypeScript compiler if available, with a clean balanced-delimiter & structural syntax fallback if Node is unavailable).

#### 4. `autofix_synth.py` — AST-Validated Auto-Fix Synthesis
- For each finding, produce `original_code`, `fixed_code`, and `unified_diff`:
  - `original_code`: exact buggy snippet from the submitted code.
  - `fixed_code`: clean, minimal patch fixing the flaw (e.g., loading lock + idempotency key, null/0 guard, `try/catch` + `AbortController` timeout).
  - Run `validators.validate_syntax(fixed_code, language)` before returning. **If invalid syntax is generated, retry generation once** with the syntax error feedback; never return broken syntax.
  - Generate `unified_diff` deterministically using Python's `difflib.unified_diff`.

#### 5. Orchestrator (`backend/app/ai/__init__.py`)
Expose `run_ai_review(code: str, language: str, filename: str) -> tuple[list[Finding], list[EdgeCase]]` (and an async wrapper if needed) so Person 1 can call it directly from `POST /scan` once `main.py` is built.

---

### Step 4: Day 1 Verification & Quality Gate
1. Create `backend/tests/samples/checkout_double_charge.ts` containing a realistic buggy vibe-coded checkout/payment handler (missing loading lock/idempotency key, missing empty-cart/negative-quantity guard, and unguarded `fetch`).
2. Create `backend/tests/test_person2_ai.py` that verifies:
   - `logic_reviewer.py` flags the duplicate-click / double-charge bug with a plain-English `plain_english_impact`.
   - `autofix_synth.py` + `validators.py` produces syntax-valid `fixed_code` (with a loading lock / idempotency fix) and a non-empty `unified_diff`.
   - `edge_case_gen.py` emits `>= 20` distinct `EdgeCase` items covering all 5 groups (`EMPTY`, `NULL_ZERO`, `NETWORK_DROP`, `DOUBLE_CLICK`, `AUTH_INPUT`).
   - All outputs validate cleanly against `Finding` and `EdgeCase` in `backend/app/schemas.py`.
3. Install dependencies in a virtual environment or test runner, run `pytest`, and confirm all tests pass. Provide a concise summary of created files and test results.
```
