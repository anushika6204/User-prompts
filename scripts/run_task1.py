"""Single-command runner for Task 1: Strict Template Engine."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.template_engine import (
    DEFAULT_SUMMARY_TEMPLATE,
    EmptyVariableError,
    InvalidPlaceholderError,
    MissingVariableError,
    UnexpectedVariableError,
    render,
)
from src.tracing import TraceRecorder, configure_logger


def main() -> int:
    logger = configure_logger("task1_template_engine", ROOT / "logs" / "task1_template_engine.log")
    trace = TraceRecorder("task1_template_engine", backend="local")

    logger.info("=== Task 1: Strict Template Engine ===")
    ok = render(DEFAULT_SUMMARY_TEMPLATE, n=3, data="Customer order #4821 arrived late with a cracked mug.")
    trace.record("result", "render_success", "ok", input_tokens=ok.token_count, metadata={"placeholders": list(ok.placeholders)})
    logger.info("SUCCESS render | placeholders=%s tokens=%d chars=%d", ok.placeholders, ok.token_count, ok.char_count)
    print("\n--- Rendered Prompt ---\n" + ok.rendered + "\n-----------------------")

    failure_cases = [
        ("missing_var", lambda: render(DEFAULT_SUMMARY_TEMPLATE, n=3), MissingVariableError),
        ("unexpected_var", lambda: render(DEFAULT_SUMMARY_TEMPLATE, n=3, data="hi", extra="boom"), UnexpectedVariableError),
        ("empty_var", lambda: render(DEFAULT_SUMMARY_TEMPLATE, n=3, data="   "), EmptyVariableError),
        ("brace_format_syntax", lambda: render("Summarise {data} in {n} bullets", n=3, data="hi"), InvalidPlaceholderError),
        ("malformed_dollar", lambda: render("Summarise $123 in $n bullets", n=3), InvalidPlaceholderError),
    ]
    results = []
    for name, fn, expected_exc in failure_cases:
        try:
            fn()
            logger.error("UNEXPECTED PASS for %s", name)
            return 1
        except expected_exc as exc:
            logger.info("EXPECTED FAILURE [%s]: %s: %s", name, type(exc).__name__, exc)
            trace.record("result", name, "blocked", metadata={"error": type(exc).__name__, "message": str(exc)})
            results.append({"case": name, "error": type(exc).__name__, "message": str(exc), "passed": True})

    out_json = ROOT / "artifacts" / "task1_template_engine.json"
    out_json.write_text(json.dumps({"success_sample": ok.rendered, "failure_cases": results}, indent=2), encoding="utf-8")
    trace.save(ROOT / "traces" / "task1_template_engine.json")
    logger.info("Saved artifact -> %s and trace -> traces/task1_template_engine.json", out_json.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
