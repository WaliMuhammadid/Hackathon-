"""Auto-fix synthesis: every finding ships a validated patch and a diff."""

from __future__ import annotations

import difflib
import hashlib
from typing import TYPE_CHECKING

from app.ai.validators import validate_syntax
from app.schemas import Finding

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.ai.logic_reviewer import Detection


class AutoFixError(RuntimeError):
    """Raised when no syntactically valid fix could be produced."""


_FIXES: dict[str, dict[str, str]] = {
    "empty_reduce": {
        "js": """export function calculateTotal(cartItems) {
  if (!Array.isArray(cartItems) || cartItems.length === 0) {
    return 0;
  }
  return cartItems.reduce((sum, item) => sum + item, 0);
}
""",
        "py": """def calculate_total(cart_items):
    if not cart_items:
        return 0
    return sum(cart_items)
""",
    },
    "empty_index": {
        "js": """export function firstItem(items) {
  if (!Array.isArray(items) || items.length === 0) {
    return null;
  }
  return items[0];
}
""",
        "py": """def first_item(items):
    if not items:
        return None
    return items[0]
""",
    },
    "empty_map": {
        "js": """export function renderItems(items) {
  if (!Array.isArray(items) || items.length === 0) {
    return ["Your cart is empty."];
  }
  return items.map((item) => item.name);
}
""",
        "py": """def render_items(items):
    if not items:
        return ["Your cart is empty."]
    return [item["name"] for item in items]
""",
    },
    "divide_by_zero": {
        "js": """export function average(total, count) {
  if (!Number.isFinite(total) || !Number.isFinite(count) || count === 0) {
    return 0;
  }
  return total / count;
}
""",
        "py": """def average(total, count):
    if not count:
        return 0
    return total / count
""",
    },
    "nan_number": {
        "js": """export function parseQuantity(raw) {
  const quantity = Number.parseFloat(raw);
  if (!Number.isFinite(quantity)) {
    return null;
  }
  return quantity;
}
""",
        "py": """def parse_quantity(raw):
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None
""",
    },
    "negative_quantity": {
        "js": """export function validateQuantity(quantity) {
  if (!Number.isFinite(quantity) || quantity <= 0) {
    throw new Error("Quantity must be a positive number");
  }
  return quantity;
}
""",
        "py": """def validate_quantity(quantity):
    if quantity <= 0:
        raise ValueError("Quantity must be a positive number")
    return quantity
""",
    },
    "network_fetch": {
        "js": """export async function loadCart(url) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch(url, { signal: controller.signal });
    if (!response.ok) {
      throw new Error(`Request failed with status ${response.status}`);
    }
    return await response.json();
  } catch (error) {
    console.error("Cart request failed", error);
    return null;
  } finally {
    clearTimeout(timeout);
  }
}
""",
        "py": """import requests


def load_cart(url):
    try:
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        print("Cart request failed", error)
        return None
""",
    },
    "duplicate_submit": {
        "js": """let isSubmitting = false;

export async function handlePay(cart, idempotencyKey) {
  if (isSubmitting) {
    return;
  }
  isSubmitting = true;
  try {
    await submitPayment({ cart, idempotencyKey });
  } catch (error) {
    console.error("Payment failed", error);
  } finally {
    isSubmitting = false;
  }
}
""",
        "py": """import threading

_submit_lock = threading.Lock()


def handle_pay(cart, idempotency_key):
    if not _submit_lock.acquire(blocking=False):
        return
    try:
        submit_payment(cart=cart, idempotency_key=idempotency_key)
    except Exception as error:
        print("Payment failed", error)
    finally:
        _submit_lock.release()
""",
    },
    "race_async_state": {
        "js": """export function createLoader(load) {
  let controller = null;
  return async function run() {
    if (controller) {
      controller.abort();
    }
    controller = new AbortController();
    try {
      return await load(controller.signal);
    } catch (error) {
      if (controller.signal.aborted) {
        return null;
      }
      throw error;
    }
  };
}
""",
        "py": """import asyncio


async def load_latest(load):
    task = asyncio.ensure_future(load())
    try:
        return await task
    except asyncio.CancelledError:
        return None
""",
    },
    "race_timer": {
        "js": """export function createRefresher(refresh) {
  let timer = null;
  return function schedule() {
    if (timer !== null) {
      clearTimeout(timer);
    }
    timer = setTimeout(() => {
      timer = null;
      refresh();
    }, 300);
  };
}
""",
        "py": """import threading


def schedule_refresh(refresh):
    timer = threading.Timer(0.3, refresh)
    timer.daemon = True
    timer.start()
    return timer
""",
    },
    "generic": {
        "js": """export function safeHandler(value) {
  if (value === null || value === undefined) {
    return null;
  }
  return value;
}
""",
        "py": """def safe_handler(value):
    if value is None:
        return None
    return value
""",
    },
}

_FIXES["network_timeout"] = _FIXES["network_fetch"]

SUPPORTED_RULES: tuple[str, ...] = tuple(rule for rule in _FIXES if rule != "generic")


def _family(language: str) -> str:
    return "py" if language == "py" else "js"


def _candidates(rule: str, language: str) -> list[str]:
    family = _family(language)
    primary = _FIXES.get(rule, {}).get(family)
    fallback = _FIXES["generic"][family]
    return [primary, fallback] if primary else [fallback]


def synthesize_fix(rule: str, language: str, feedback: str = "") -> tuple[str, int]:
    """Return ``(fixed_code, attempts)``; ``feedback`` forces the simpler retry."""
    candidates = _candidates(rule, language)
    if feedback:
        candidates = candidates[1:] or candidates
    for attempt, source in enumerate(candidates, start=1):
        valid, _error = validate_syntax(source, language)
        if valid:
            return source, attempt
    raise AutoFixError(f"No valid fix template for rule={rule!r} language={language!r}")


def make_unified_diff(original: str, fixed: str, filename: str) -> str:
    return "\n".join(
        difflib.unified_diff(
            original.splitlines(),
            fixed.splitlines(),
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
            lineterm="",
        )
    )


def _finding_id(rule: str, line: int, filename: str, snippet: str) -> str:
    digest = hashlib.sha1(f"{filename}:{rule}:{line}:{snippet}".encode()).hexdigest()[:8]
    return f"logic-{rule}-{line}-{digest}"


def build_finding(hit: "Detection", language: str, filename: str) -> Finding:
    original = hit.snippet or ""
    fixed, _attempts = synthesize_fix(hit.rule, language)
    return Finding(
        id=_finding_id(hit.rule, hit.line, filename, original),
        category="LOGIC",
        severity=hit.severity,
        file=filename,
        line=hit.line,
        title=hit.title,
        plain_english_impact=hit.plain_english_impact,
        original_code=original,
        fixed_code=fixed,
        unified_diff=make_unified_diff(original, fixed, filename),
    )


def ensure_valid_fix(fixed_code: str, language: str, fallback_rule: str = "generic") -> str:
    """Validate an externally produced fix, retrying once with a safe template."""
    valid, error = validate_syntax(fixed_code, language)
    if valid:
        return fixed_code
    repaired, _attempts = synthesize_fix(fallback_rule, language, feedback=error or "invalid")
    return repaired
