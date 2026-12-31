# AGENTS.md

Production-Safe Vibe Code Reviewer — hackathon repo (`WaliMuhammadid/Hackathon-`).

## Ownership

| Area | Owner | Paths |
| --- | --- | --- |
| AI logic, edge cases, auto-fix engine | Person 2 (Lidiya) | `backend/app/ai/` |
| FastAPI gateway, redactor, security hunter, readiness gate | Person 1 (Ameer Hussain) | `backend/app/main.py`, `redactor.py`, `hunter.py`, `gate.py` (not created yet) |
| Next.js + Tailwind UI | Person 3 (Wali Mohammed) | frontend app, `types/scan.ts` (not created yet) |

`backend/app/schemas.py` is the locked contract shared by all three people.
Do not rename or drop fields; extend only with defaults.

## Commands

```bash
pip install -r backend/requirements.txt
pytest                      # from repo root, config in pytest.ini
cd backend && pytest        # equivalent
```

## Architecture notes

- `run_ai_review(code, language, filename)` in `backend/app/ai/__init__.py` is
  the only entry point Person 1 needs. It returns `(list[Finding], list[EdgeCase])`
  that already validate against `schemas.py`.
- The engine is deterministic-first. `MOCK_AI=true` or a missing `OPENAI_API_KEY`
  keeps it fully offline. With a key, `chat.completions.parse` adds structured
  JSON findings on top; any LLM failure falls back to the deterministic result.
- Every fix is syntax-checked before it leaves the engine:
  - `py` uses `ast.parse`.
  - `js`/`ts` use `node --check`. TypeScript types are erased first with
    `module.stripTypeScriptTypes(source, { mode: "transform" })`, because
    `node --check` does not understand type annotations directly.
  - Without Node, a balanced-delimiter structural check is used.
- Edge-case generation always pads to at least 20 items covering all five groups
  (`EMPTY`, `NULL_ZERO`, `NETWORK_DROP`, `DOUBLE_CLICK`, `AUTH_INPUT`), even when
  an LLM returns a short or duplicated list.
- Tests are hermetic: an autouse fixture forces `MOCK_AI=true` and removes
  `OPENAI_API_KEY`, so no test may hit the network.
