"""Syntax / AST gate used before any auto-fix is returned to the user."""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

_NODE = shutil.which("node")

_TS_STRIP_SCRIPT = """
const { stripTypeScriptTypes } = require("node:module");
let source = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => { source += chunk; });
process.stdin.on("end", () => {
  try {
    process.stdout.write(stripTypeScriptTypes(source, { mode: "transform" }));
  } catch (error) {
    process.stderr.write(String(error && error.message ? error.message : error));
    process.exit(2);
  }
});
"""


def _concise_error(output: str) -> str:
    """Collapse a Node stack trace into the first ``SyntaxError`` line."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in lines:
        if line.startswith("SyntaxError"):
            return line
    return lines[0] if lines else "syntax error"


def _run_node_check(source: str, suffix: str = ".mjs") -> tuple[bool, str | None]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"snippet{suffix}"
        path.write_text(source, encoding="utf-8")
        result = subprocess.run(
            [_NODE, "--check", str(path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
    if result.returncode == 0:
        return True, None
    return False, _concise_error(result.stderr or result.stdout)


def _strip_typescript(source: str) -> tuple[str | None, str | None]:
    result = subprocess.run(
        [_NODE, "-e", _TS_STRIP_SCRIPT],
        input=source,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        return None, _concise_error(result.stderr or "TypeScript syntax error")
    return result.stdout, None


def _structural_check(source: str) -> tuple[bool, str | None]:
    """Balanced-delimiter fallback for environments without Node."""
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    quote: str | None = None
    escaped = False
    for char in source:
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'`":
            quote = char
        elif char in "([{":
            stack.append(char)
        elif char in ")]}":
            if not stack or stack.pop() != pairs[char]:
                return False, f"Unbalanced delimiter {char!r}"
    if quote:
        return False, "Unterminated string literal"
    if stack:
        return False, f"Unclosed delimiter {stack[-1]!r}"
    return True, None


def validate_syntax(code: str, language: str) -> tuple[bool, str | None]:
    """Return ``(True, None)`` when ``code`` parses, else ``(False, reason)``."""
    if not code.strip():
        return False, "Empty source"

    if language == "py":
        try:
            ast.parse(code)
        except SyntaxError as error:
            return False, f"{type(error).__name__}: {error}"
        return True, None

    if language in {"js", "ts"}:
        if _NODE is None:
            return _structural_check(code)
        if language == "ts":
            stripped, strip_error = _strip_typescript(code)
            if stripped is None:
                return False, strip_error
            return _run_node_check(stripped)
        return _run_node_check(code)

    return False, f"Unsupported language: {language}"


def syntax_error_feedback(code: str, language: str) -> str:
    """Human-readable feedback fed back into the model on a retry."""
    valid, error = validate_syntax(code, language)
    if valid:
        return ""
    return json.dumps({"language": language, "syntax_error": error})
