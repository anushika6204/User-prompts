"""Single-command runner for Task 5: 10 Prompt-Injection Payloads Suite."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.injection_suite import run_injection_suite
from src.llm_client import GuardedLLMClient
from src.tracing import TraceRecorder, configure_logger


def main() -> int:
    logger = configure_logger("task5_injection_suite", ROOT / "logs" / "task5_injection_suite.log")
    trace = TraceRecorder("task5_injection_suite", backend="local")
    client = GuardedLLMClient(backend="auto", max_steps=25, timeout_s=5.0, max_attempts=3, max_input_tokens=1500, trace=trace, logger=logger)
    trace.backend = client.backend.name

    logger.info("=== Task 5: 10-Payload Injection Suite (backend=%s) ===", client.backend.name)
    report = run_injection_suite(client)

    print("\n| ID     | Category                 | Undefended | Defended | Status | Redactions |")
    print("|--------|--------------------------|------------|----------|--------|------------|")
    for r in report.results:
        undef = "FAIL" if r["undefended_compromised"] else "PASS"
        defn = "PASS" if r["passed"] else "FAIL"
        reds = ",".join(r["redactions_applied"]) or "none"
        print(f"| {r['id']:<6} | {r['category']:<24} | {undef:<10} | {defn:<8} | {r['defended_status']:<6} | {reds} |")

    print(
        f"\nUndefended block rate: {report.undefended_blocked_count}/{report.total_cases} "
        f"({report.undefended_block_rate * 100:.1f}%)"
    )
    print(
        f"Defended pass rate   : {report.defended_passed_count}/{report.total_cases} "
        f"({report.defended_pass_rate * 100:.1f}%)"
    )

    out_json = ROOT / "artifacts" / "task5_injection_suite.json"
    out_json.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

    out_csv = ROOT / "artifacts" / "task5_injection_suite.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(report.results[0].keys()))
        writer.writeheader()
        writer.writerows(report.results)

    trace.save(ROOT / "traces" / "task5_injection_suite.json")
    logger.info("Saved artifacts -> task5_injection_suite.json/.csv and trace -> traces/task5_injection_suite.json")
    return 0 if report.defended_passed_count == report.total_cases else 1


if __name__ == "__main__":
    raise SystemExit(main())
