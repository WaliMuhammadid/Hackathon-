"""Edge-case suite generation: at least 20 cases across all five groups."""

from __future__ import annotations

import re

from app.schemas import EdgeCase, EdgeCaseGroup

MINIMUM_EDGE_CASES = 20

GROUPS: tuple[EdgeCaseGroup, ...] = (
    "EMPTY",
    "NULL_ZERO",
    "NETWORK_DROP",
    "DOUBLE_CLICK",
    "AUTH_INPUT",
)

_TEMPLATES: dict[EdgeCaseGroup, list[tuple[str, str]]] = {
    "EMPTY": [
        (
            "The {entity} is empty and the customer presses {action}",
            "Show an empty-state message and keep the total at zero instead of crashing.",
        ),
        (
            "The {entity} page loads before any data arrives from {endpoint}",
            "Render a loading placeholder, then the empty state, with no error screen.",
        ),
        (
            "A search or filter returns zero matching items",
            "Show a 'no results' message and keep the previous totals untouched.",
        ),
        (
            "A required text field is submitted as an empty string",
            "Block the submission and highlight the field with a plain message.",
        ),
        (
            "The server returns an empty response body",
            "Treat it as no data, show the empty state, and do not throw an error.",
        ),
        (
            "Only whitespace is entered in a required field",
            "Trim the value, treat it as empty, and ask the customer to fill it in.",
        ),
    ],
    "NULL_ZERO": [
        (
            "Quantity is set to 0 before {action}",
            "Block the action and explain that at least one item is required.",
        ),
        (
            "Quantity is set to a negative number",
            "Reject the value and keep the total at or above zero.",
        ),
        (
            "The price arrives as null or undefined",
            "Show 'price unavailable' and disable {action}.",
        ),
        (
            "A total of 0 is used as a divisor in the price calculation",
            "Return 0 instead of Infinity or NaN.",
        ),
        (
            "A discount code lookup returns null",
            "Ignore the discount and keep the original total.",
        ),
        (
            "A number field receives letters or symbols",
            "Show a validation message and keep the last valid value.",
        ),
    ],
    "NETWORK_DROP": [
        (
            "The connection drops while {action} is in flight",
            "Stop the spinner, show a retry button, and never mark the order paid.",
        ),
        (
            "{endpoint} takes longer than 30 seconds to answer",
            "Time out after a few seconds and offer a safe retry.",
        ),
        (
            "{endpoint} responds with a 500 error",
            "Show a friendly error and keep the {entity} intact.",
        ),
        (
            "The response arrives but is not valid JSON",
            "Catch the parse error and show the retry message.",
        ),
        (
            "The customer goes offline and then comes back online",
            "Reconnect automatically and re-check the order status.",
        ),
        (
            "A retry is sent while the first request is still running",
            "Reuse one request and ignore the duplicate response.",
        ),
    ],
    "DOUBLE_CLICK": [
        (
            "The customer clicks {action} twice within 300 milliseconds",
            "Charge the card once and ignore the second click.",
        ),
        (
            "The customer presses Enter twice in the payment form",
            "Submit a single payment and disable the button after the first press.",
        ),
        (
            "A mobile customer taps twice on a slow connection",
            "Keep one request in flight and show a spinner while it runs.",
        ),
        (
            "The customer retries after a timeout that actually succeeded",
            "Reuse the idempotency key so the card is charged only once.",
        ),
        (
            "Two browser tabs submit the same {entity}",
            "Accept the first submission and reject the duplicate.",
        ),
        (
            "The customer refreshes the confirmation page and submits again",
            "Show the existing receipt instead of charging again.",
        ),
    ],
    "AUTH_INPUT": [
        (
            "The customer presses {action} without being logged in",
            "Redirect to sign-in and keep the {entity} for later.",
        ),
        (
            "The session expires in the middle of {action}",
            "Ask the customer to sign in again before completing the order.",
        ),
        (
            "A script tag is pasted into the name field",
            "Store and render it as plain text, never execute it.",
        ),
        (
            "A 10,000 character name is submitted",
            "Reject the input with a length message and keep the page stable.",
        ),
        (
            "A request is sent with another customer's {entity} id",
            "Return 'not allowed' and never reveal the other customer's data.",
        ),
        (
            "A request arrives with a tampered price or role field",
            "Ignore client-side values and recalculate them on the server.",
        ),
    ],
}


def build_context(code: str, filename: str) -> dict[str, str]:
    lowered = code.lower()
    entity = "cart" if "cart" in lowered else "order" if "order" in lowered else "form"
    handler = re.search(
        r"(?:function\s+|def\s+|const\s+)(handle[A-Za-z]*|on[A-Z][A-Za-z]*|submit[A-Za-z]*)",
        code,
    )
    feature = handler.group(1) if handler else filename.rsplit(".", 1)[0] or "checkout"
    action = "Pay" if re.search(r"pay|charge|checkout", lowered) else "Submit"
    endpoint = "/api/checkout" if "checkout" in lowered else "/api/orders"
    return {"entity": entity, "feature": feature, "action": action, "endpoint": endpoint}


def _canonical_cases(context: dict[str, str]) -> list[EdgeCase]:
    cases: list[EdgeCase] = []
    for group in GROUPS:
        for index, (scenario, expected) in enumerate(_TEMPLATES[group], start=1):
            cases.append(
                EdgeCase(
                    id=f"ec-{group.lower().replace('_', '-')}-{index:02d}",
                    group=group,
                    scenario=scenario.format(**context),
                    expected_behavior=expected.format(**context),
                )
            )
    return cases


def _next_unused(
    pool: list[EdgeCase],
    group: EdgeCaseGroup,
    seen_ids: set[str],
    seen_scenarios: set[str],
) -> EdgeCase | None:
    for case in pool:
        if case.group == group and case.id not in seen_ids and case.scenario.lower() not in seen_scenarios:
            return case
    return None


def ensure_contract(
    cases: list[EdgeCase],
    context: dict[str, str],
    minimum: int = MINIMUM_EDGE_CASES,
) -> list[EdgeCase]:
    """De-duplicate, backfill missing groups, and never return fewer than ``minimum``."""
    accepted: list[EdgeCase] = []
    seen_ids: set[str] = set()
    seen_scenarios: set[str] = set()
    for case in cases:
        scenario_key = case.scenario.strip().lower()
        if not scenario_key or case.id in seen_ids or scenario_key in seen_scenarios:
            continue
        seen_ids.add(case.id)
        seen_scenarios.add(scenario_key)
        accepted.append(case)

    pool = _canonical_cases(context)
    for group in GROUPS:
        if any(case.group == group for case in accepted):
            continue
        filler = _next_unused(pool, group, seen_ids, seen_scenarios)
        if filler is None:  # pragma: no cover - defensive
            raise ValueError(f"No unused edge case available for group {group}")
        seen_ids.add(filler.id)
        seen_scenarios.add(filler.scenario.lower())
        accepted.append(filler)

    for filler in pool:
        if len(accepted) >= minimum:
            break
        if filler.id in seen_ids or filler.scenario.lower() in seen_scenarios:
            continue
        seen_ids.add(filler.id)
        seen_scenarios.add(filler.scenario.lower())
        accepted.append(filler)

    if len(accepted) < minimum:  # pragma: no cover - defensive
        raise ValueError(f"Only {len(accepted)} unique edge cases available")
    return accepted


def generate_edge_cases(
    code: str,
    language: str,
    filename: str,
    minimum: int = MINIMUM_EDGE_CASES,
) -> list[EdgeCase]:
    """Build a tailored suite covering all five groups."""
    context = build_context(code, filename)
    return ensure_contract(_canonical_cases(context), context, minimum=minimum)
