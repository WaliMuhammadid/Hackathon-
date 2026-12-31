"""Deterministic logic review across the five mandatory failure modes.

Every issue carries a plain-English impact sentence so a non-technical
founder can understand it without reading the code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas import Finding, Severity

MAX_PER_RULE = 2

_JS_FUNCTION = re.compile(
    r"(?:async\s+)?(?:function\s+[A-Za-z_$][\w$]*|(?:const|let|var)\s+[A-Za-z_$][\w$]*\s*=\s*(?:async\s*)?\(|(?:const|let|var)\s+[A-Za-z_$][\w$]*\s*=\s*(?:async\s*)?[A-Za-z_$][\w$]*\s*=>|[A-Za-z_$][\w$]*\s*[:=]\s*(?:async\s*)?\([^)]*\)\s*=>)"
)
_JS_HANDLER_PREFIX = (
    r"(?:handle|on|submit|pay|checkout|purchase|place|confirm|buy|process|charge)"
    r"[A-Za-z0-9_$]*"
)
_JS_HANDLER = re.compile(
    rf"(?:"
    rf"(?:async\s+)?function\s+{_JS_HANDLER_PREFIX}\s*\("
    rf"|(?:const|let|var)\s+{_JS_HANDLER_PREFIX}\s*=\s*(?:async\s*)?(?:function\s*)?\("
    rf"|{_JS_HANDLER_PREFIX}\s*\([^)]*\)\s*(?::\s*[\w<>\[\]| ]+)?\s*\{{"
    rf")",
    re.IGNORECASE,
)
_PY_FUNCTION = re.compile(r"^(\s*)(?:async\s+)?def\s+[A-Za-z_]\w*\s*\(")
_PY_HANDLER = re.compile(
    r"^\s*(?:async\s+)?def\s+(?:handle|on|submit|pay|checkout|purchase|place|confirm|buy|process|charge)\w*\s*\(",
    re.IGNORECASE,
)

_EMPTY_GUARD = re.compile(
    r"length\s*(?:===|==|!==|!=|>|>=|<|<=)\s*0|Array\.isArray|isEmpty|\.length\s*\?|if\s+not\s+|if\s+len\(|\bnot\s+[A-Za-z_]",
    re.IGNORECASE,
)
_ZERO_GUARD = re.compile(
    r"(?:===|==|<=|<|>|>=|!=|!==)\s*0|0\s*(?:===|==|<=|<|>|>=|!=|!==)|isFinite|isNaN|Math\.max|Math\.abs|\bif\s+not\s+|\bmax\(",
    re.IGNORECASE,
)
_NETWORK_GUARD = re.compile(
    r"\btry\b|\.catch\s*\(|AbortController|\.timeout\s*=|timeout=|except\s+\w*Error|except\s+\w*Exception",
    re.IGNORECASE,
)
_TIMEOUT_GUARD = re.compile(r"AbortController|signal|timeout|\.catch\s*\(", re.IGNORECASE)
_DOUBLE_SUBMIT_GUARD = re.compile(
    r"isSubmitting|isLoading|isProcessing|inFlight|loading|pending|disabled|debounce|throttle|idempoten|useRef|lock|mutex|once\(",
    re.IGNORECASE,
)
_RACE_GUARD = re.compile(
    r"AbortController|abort\(|ignore\s*=|isMounted|cancel|cancelled|cleanup|clearTimeout|unsubscribe|requestId|sequence",
    re.IGNORECASE,
)
_DIVISION = re.compile(r"(?:[A-Za-z_$][\w$]*|\d|\)|\])\s*/\s*[A-Za-z_$][\w$]*")
_PARSE_NUMBER = re.compile(r"Number\s*\(|parseFloat\s*\(|parseInt\s*\(|\bfloat\s*\(|\bint\s*\(")
_QUANTITY_MATH = re.compile(r"(?:quantity|qty)\s*[*/+-]|[*/+-]\s*(?:quantity|qty)\b", re.IGNORECASE)
_NETWORK_CALL = re.compile(r"\bfetch\s*\(|\baxios[.\s(]|https?\.(?:get|post)\s*\(|\brequests\.(?:get|post)\s*\(|\bhttpx[.\s(]")
_TIMEOUT_CALL = re.compile(r"setTimeout\s*\(")
_SET_STATE = re.compile(r"\bset[A-Z]\w*\s*\(")
_AWAIT = re.compile(r"\bawait\b")
_STRING_LITERAL = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`')


@dataclass(frozen=True)
class Detection:
    """A single rule hit before auto-fix synthesis."""

    rule: str
    line: int
    snippet: str
    title: str
    plain_english_impact: str
    severity: Severity


def _block(lines: list[str], index: int, language: str) -> str:
    """Return the source of the function enclosing ``index`` (or the line itself)."""
    if language == "py":
        return _python_block(lines, index)
    return _js_block(lines, index)


def _js_block(lines: list[str], index: int) -> str:
    start = index
    for candidate in range(index, -1, -1):
        if _JS_FUNCTION.search(lines[candidate]) and "{" in "".join(lines[candidate:index + 1]):
            start = candidate
            break
    depth = 0
    opened = False
    collected: list[str] = []
    for line in lines[start:]:
        collected.append(line)
        for char in line:
            if char == "{":
                depth += 1
                opened = True
            elif char == "}":
                depth -= 1
        if opened and depth <= 0:
            break
    return "\n".join(collected) if opened else lines[index]


def _python_block(lines: list[str], index: int) -> str:
    start = index
    for candidate in range(index, -1, -1):
        if _PY_FUNCTION.match(lines[candidate]):
            start = candidate
            break
    indent = len(lines[start]) - len(lines[start].lstrip())
    collected = [lines[start]]
    for line in lines[start + 1:]:
        if line.strip() and (len(line) - len(line.lstrip())) <= indent:
            break
        collected.append(line)
    return "\n".join(collected)


def _code_only(line: str) -> str:
    """Drop string literals so URLs and labels never look like arithmetic."""
    return _STRING_LITERAL.sub('""', line)


def _detection(rule: str, line: int, snippet: str, title: str, impact: str,
               severity: Severity) -> Detection:
    return Detection(rule=rule, line=line, snippet=snippet.strip(), title=title,
                     plain_english_impact=impact, severity=severity)


def _detect_empty_state(lines: list[str], language: str) -> list[Detection]:
    found: list[Detection] = []
    seen_blocks: set[str] = set()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#")):
            continue
        block = _block(lines, index, language)
        if block in seen_blocks or _EMPTY_GUARD.search(block):
            continue
        produced = len(found)
        if re.search(r"\.reduce\s*\(|\breduce\s*\(", line):
            found.append(_detection(
                "empty_reduce", index + 1, block,
                "Empty list crashes the total",
                "If the cart is empty, the total calculation breaks instead of "
                "showing a warning and a total of zero.",
                "HIGH",
            ))
        elif re.search(r"\[\s*0\s*\]", line):
            found.append(_detection(
                "empty_index", index + 1, block,
                "Empty list crashes when reading the first item",
                "Opening the page with nothing in the cart crashes the screen "
                "instead of showing an empty state.",
                "HIGH",
            ))
        elif re.search(r"\.map\s*\(|\.forEach\s*\(", line):
            found.append(_detection(
                "empty_map", index + 1, block,
                "Empty list shows a blank or broken screen",
                "When there is nothing to show, the screen stays blank with no "
                "message telling the customer what happened.",
                "MEDIUM",
            ))
        if len(found) > produced:
            seen_blocks.add(block)
        if len(found) >= MAX_PER_RULE:
            break
    return found


def _detect_null_zero(lines: list[str], language: str) -> list[Detection]:
    found: list[Detection] = []
    seen_blocks: set[str] = set()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#")):
            continue
        block = _block(lines, index, language)
        if block in seen_blocks:
            continue
        produced = len(found)
        if _DIVISION.search(_code_only(line)) and not _ZERO_GUARD.search(block):
            found.append(_detection(
                "divide_by_zero", index + 1, block,
                "Divide-by-zero breaks the price calculation",
                "A zero quantity or zero total makes the price calculation show "
                "an impossible number instead of blocking the order.",
                "HIGH",
            ))
        elif _PARSE_NUMBER.search(line) and not _ZERO_GUARD.search(block):
            found.append(_detection(
                "nan_number", index + 1, block,
                "Bad number input becomes NaN",
                "If a customer types letters where a number belongs, the order "
                "total becomes an unusable value instead of showing a clear error.",
                "HIGH",
            ))
        elif _QUANTITY_MATH.search(_code_only(line)) and not _ZERO_GUARD.search(block):
            found.append(_detection(
                "negative_quantity", index + 1, block,
                "Negative quantity credits the customer",
                "Entering a negative quantity can lower the total below zero and "
                "give the customer money back instead of blocking checkout.",
                "CRITICAL",
            ))
        if len(found) > produced:
            seen_blocks.add(block)
        if len(found) >= MAX_PER_RULE:
            break
    return found


def _detect_network(lines: list[str], language: str) -> list[Detection]:
    found: list[Detection] = []
    seen_blocks: set[str] = set()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#")) or not _NETWORK_CALL.search(line):
            continue
        block = _block(lines, index, language)
        if block in seen_blocks:
            continue
        produced = len(found)
        if not _NETWORK_GUARD.search(block):
            found.append(_detection(
                "network_fetch", index + 1, block,
                "Network failure breaks the page",
                "If the customer's internet drops, the page breaks or hangs "
                "forever instead of showing a retry message.",
                "HIGH",
            ))
        elif not _TIMEOUT_GUARD.search(block):
            found.append(_detection(
                "network_timeout", index + 1, block,
                "Slow network hangs the page forever",
                "When the server is slow, the loading spinner never stops and "
                "the customer cannot tell whether the payment worked.",
                "HIGH",
            ))
        if len(found) > produced:
            seen_blocks.add(block)
        if len(found) >= MAX_PER_RULE:
            break
    return found


def _detect_duplicate_submit(lines: list[str], language: str) -> list[Detection]:
    found: list[Detection] = []
    seen_blocks: set[str] = set()
    handler = _PY_HANDLER if language == "py" else _JS_HANDLER
    for index, line in enumerate(lines):
        if not handler.search(line):
            continue
        block = _block(lines, index, language)
        if block in seen_blocks:
            continue
        produced = len(found)
        if not _NETWORK_CALL.search(block) and not re.search(r"\bawait\b|\bsubmit\w*\s*\(", block):
            continue
        if _DOUBLE_SUBMIT_GUARD.search(block):
            continue
        found.append(_detection(
            "duplicate_submit", index + 1, block,
            "Duplicate-click double charge",
            "Double-clicking the Pay button can charge the customer twice, "
            "because nothing stops the second click while the first payment runs.",
            "CRITICAL",
        ))
        if len(found) > produced:
            seen_blocks.add(block)
        if len(found) >= MAX_PER_RULE:
            break
    return found


def _detect_race_conditions(lines: list[str], language: str) -> list[Detection]:
    found: list[Detection] = []
    seen_blocks: set[str] = set()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#")):
            continue
        block = _block(lines, index, language)
        if block in seen_blocks or _RACE_GUARD.search(block):
            continue
        produced = len(found)
        if _TIMEOUT_CALL.search(line):
            found.append(_detection(
                "race_timer", index + 1, block,
                "Old timers overwrite fresh data",
                "A leftover timer from an earlier action can overwrite the newest "
                "data, so the screen shows outdated prices.",
                "MEDIUM",
            ))
        elif _AWAIT.search(line) and _SET_STATE.search(block):
            found.append(_detection(
                "race_async_state", index + 1, block,
                "Rapid actions show another item's data",
                "Switching items quickly can leave an older response on screen, "
                "so the customer sees another item's price.",
                "HIGH",
            ))
        if len(found) > produced:
            seen_blocks.add(block)
        if len(found) >= MAX_PER_RULE:
            break
    return found


def detect_issues(code: str, language: str) -> list[Detection]:
    """Run every failure-mode detector and return de-duplicated hits."""
    lines = code.splitlines()
    detectors = (
        _detect_empty_state,
        _detect_null_zero,
        _detect_network,
        _detect_duplicate_submit,
        _detect_race_conditions,
    )
    detections: list[Detection] = []
    seen: set[tuple[str, int]] = set()
    for detector in detectors:
        for detection in detector(lines, language):
            key = (detection.rule, detection.line)
            if key in seen:
                continue
            seen.add(key)
            detections.append(detection)
    return sorted(detections, key=lambda item: (item.line, item.rule))


def review_logic(code: str, language: str, filename: str) -> list[Finding]:
    """Detect logic flaws and attach validated auto-fixes."""
    from app.ai import autofix_synth

    return [autofix_synth.build_finding(hit, language, filename) for hit in detect_issues(code, language)]
